import json, os, re
from dotenv import load_dotenv
from openai import APIError, OpenAI, APITimeoutError, APIConnectionError, RateLimitError
from pydantic import ValidationError
try:
    from models import Lesson, QuizQuestion
except ModuleNotFoundError:
    from backend.models import Lesson, QuizQuestion

load_dotenv()


class LLMError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def rate_limit_error() -> LLMError:
    return LLMError(
        "provider_rate_limited",
        "The AI provider is rate limiting requests or the account has run out of quota. Wait briefly or check the provider account.",
    )


SYSTEM = """You are a careful teacher. Turn the learner's topic or notes into a study lesson.
Return ONLY one valid JSON object. No markdown, no code fences, no extra text.
The output must match this exact structure with no missing keys:
{
  "topic": "string",
  "explanation": {
    "overview": "string",
    "sections": [
      {"title": "string", "content": "string", "examples": ["string"]}
    ],
    "keyTakeaways": ["string"],
    "commonMistakes": ["string"]
  },
  "flashcards": [
    {"id": "string", "question": "string", "answer": "string"}
  ],
  "quiz": [
    {"id": "string", "question": "string", "options": ["string", "string", "string", "string"], "correctAnswer": "string", "explanation": "string", "conceptIds": []}
    ],
    "blocks": [
        {"kind":"card","title":"...","body":"..."},
        {"kind":"checklist","title":"...","items":["..."]},
        {"kind":"chart","title":"...","labels":["..."],"values":[1]}
    ]
}
Rules:
- use exactly the keys above; do not omit any field
- 3-5 sections, 8 flashcards, 8 quiz questions
- every quiz question must have 4 options and exactly one correct answer copied exactly from options
- each flashcard must include an id
- each quiz question must include id, question, options, correctAnswer, explanation
- when the input supplies official curriculum concept identifiers, include conceptIds on each question using only those exact identifiers; use an empty list when no reliable mapping exists
- explanation.keyTakeaways and explanation.commonMistakes are required arrays
- adapt depth to the requested difficulty
- keep answers faithful to the user's notes; do not invent facts
- create a chart only when the provided input contains at least two explicit, comparable numeric values; use a precise title with units when available, and never invent statistics or projections to populate a chart. If the source has no comparable numbers, use a card or checklist instead.
- every quiz question must be specific to the user's topic or notes, never generic filler
- keep every field concise so the complete response, including all 8 quiz questions, fits within 1000 output tokens
- output valid JSON only, with no commentary or markdown"""

REFINE_SYSTEM = """Edit the supplied study lesson according to the learner's request.
Return the complete lesson as one valid JSON object with the same keys: topic, explanation, flashcards, quiz, blocks.
Preserve correct existing facts unless the request explicitly changes them. Keep the flashcard and quiz schemas valid.
Blocks may be kind card, checklist, or chart. Return JSON only, without markdown."""

QUIZ_SYSTEM = """Create exactly 8 concise quiz questions from the learner's topic or notes.
Return ONLY one JSON object in this shape:
{"quiz":[{"id":"q-1","question":"...","options":["...","...","...","..."],"correctAnswer":"...","explanation":"..."}]}
Every question must test a different, topic-specific fact or idea from the input.
Use exactly 4 distinct options per question and copy correctAnswer exactly from options.
Keep each explanation short. Do not use generic filler or repeat the topic name as a question.
Return valid JSON only."""

RETEST_SYSTEM = """Create exactly 3 new quiz questions from the learner's topic or notes.
Return ONLY one JSON object in this shape:
{"quiz":[{"id":"retest-1","question":"...","options":["...","...","...","..."],"correctAnswer":"...","explanation":"...","conceptIds":[]}]}
Every question must test a different topic-specific fact or idea and must not repeat the supplied existing questions.
Use exactly 4 distinct options per question and copy correctAnswer exactly from options.
Use only the exact official concept identifiers supplied in the request, and leave conceptIds empty when a question cannot be confidently mapped.
Keep each explanation short. Return valid JSON only."""
CURRICULUM_SYSTEM = """You are a curriculum designer. Return only JSON with this shape:
{"modules":[{"title":"...","description":"...","topics":[{"title":"...","description":"...","learningObjectives":["..."],"prerequisites":["topic title"],"concepts":[{"name":"...","description":"...","prerequisites":["concept name"]}]}]}]}
Create an ordered, complete curriculum from the teacher's syllabus. Give each module a concise description of 1-2 sentences that explains its scope and how it fits the course progression. Include a modest, syllabus-proportional set of specific topics under each module, with brief topic descriptions, focused learning objectives, and relevant concepts. Keep the curriculum useful but not over-detailed; do not add filler or split material into excessive modules or topics. Do not invent unrelated material. Use prerequisite topic titles only when supported by the syllabus."""

PROVIDERS = {
    "groq": {
        "key": "GROQ_API_KEY",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "qwen/qwen3.8-27b",
        "models": {"qwen/qwen3.8-27b", "allam-2-7b", "openai/gpt-oss-20b"},
    },
    "gemini": {
        "key": "GEMINI_API_KEY",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "default_model": "gemini-flash-lite-latest",
        "models": {"gemini-flash-lite-latest"},
    },
    "openrouter": {
        "key": "OPENROUTER_API_KEY",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "models": {"meta-llama/llama-3.3-70b-instruct:free"},
    },
}

_clients = {}


def client(provider: str) -> OpenAI:
    if provider not in PROVIDERS:
        raise LLMError("llm_failed", "Unsupported LLM provider.")
    if provider not in _clients:
        config = PROVIDERS[provider]
        api_key = os.getenv(config["key"])
        if provider == "groq":
            api_key = api_key or os.getenv("LLM_API_KEY")
        if not api_key:
            raise LLMError(
                "missing_api_key",
                f"Set {config['key']} in backend/.env to use this provider.",
            )
        base_url = (
            os.getenv("LLM_BASE_URL") if provider == "groq" else config["base_url"]
        )
        headers = (
            {
                "HTTP-Referer": "http://localhost:5173",
                "X-Title": "AI Learning Assistant",
            }
            if provider == "openrouter"
            else None
        )
        _clients[provider] = OpenAI(
            api_key=api_key, base_url=base_url, timeout=60, default_headers=headers
        )
    return _clients[provider]


def _normalize_section(section, index):
    if not isinstance(section, dict):
        return {
            "title": f"Section {index + 1}",
            "content": "Key ideas for this topic.",
            "examples": [],
        }
    examples = section.get("examples") or []
    if not isinstance(examples, list):
        examples = []
    return {
        "title": str(section.get("title") or f"Section {index + 1}"),
        "content": str(
            section.get("content")
            or section.get("overview")
            or "Key ideas for this topic."
        ),
        "examples": [str(x) for x in examples[:3] if str(x).strip()],
    }


def _normalize_flashcards(cards, topic):
    normalized = []
    if isinstance(cards, list):
        for i, card in enumerate(cards[:8], start=1):
            if isinstance(card, dict):
                question = str(
                    card.get("question") or f"What is an important fact about {topic}?"
                )
                answer = str(
                    card.get("answer") or "This concept helps explain the topic."
                )
                normalized.append(
                    {
                        "id": str(card.get("id") or f"card-{i}"),
                        "question": question,
                        "answer": answer,
                    }
                )
    while len(normalized) < 8:
        idx = len(normalized) + 1
        normalized.append(
            {
                "id": f"card-{idx}",
                "question": f"What is a key idea related to {topic}?",
                "answer": "It is an important concept that helps explain the topic in a simple way.",
            }
        )
    return normalized[:8]


def _normalize_quiz(quiz, topic):
    normalized = []
    if isinstance(quiz, list):
        for i, q in enumerate(quiz[:8], start=1):
            if isinstance(q, dict):
                options = q.get("options") or []
                if not isinstance(options, list):
                    options = []
                clean_options = []
                for option in options:
                    normalized_option = str(option).strip()
                    if normalized_option and normalized_option not in clean_options:
                        clean_options.append(normalized_option)
                correct = str(
                    q.get("correctAnswer")
                    or (clean_options[0] if clean_options else "Option 1")
                )
                if correct not in clean_options:
                    correct = clean_options[0] if clean_options else "Option 1"
                if correct not in clean_options[:4]:
                    clean_options = clean_options[:3] + [correct]
                else:
                    clean_options = clean_options[:4]
                option_number = 1
                while len(clean_options) < 4:
                    candidate = f"Option {option_number}"
                    option_number += 1
                    if candidate not in clean_options:
                        clean_options.append(candidate)
                normalized.append(
                    {
                        "id": str(q.get("id") or f"q-{i}"),
                        "question": str(
                            q.get("question")
                            or f"Which statement best matches {topic}?"
                        ),
                        "options": clean_options[:4],
                        "correctAnswer": correct,
                        "explanation": str(
                            q.get("explanation")
                            or "This answer is correct because it matches the core idea."
                        ),
                        "conceptIds": [
                            str(value).strip()
                            for value in q.get("conceptIds", [])
                            if str(value).strip()
                        ] if isinstance(q.get("conceptIds", []), list) else [],
                    }
                )
    return normalized[:8]


def _normalize_blocks(blocks):
    normalized = []
    if not isinstance(blocks, list):
        return normalized
    for block in blocks[:6]:
        if not isinstance(block, dict) or block.get("kind") not in {"card", "chart", "checklist"}:
            continue
        kind = block["kind"]
        title = str(block.get("title") or "Study aid")
        body = str(block.get("body") or "").strip() or None
        items = [str(item) for item in (block.get("items") or []) if str(item).strip()][:8]
        labels = [str(label) for label in (block.get("labels") or []) if str(label).strip()][:8]
        values = []
        for value in (block.get("values") or [])[:8]:
            try:
                values.append(float(value))
            except (TypeError, ValueError):
                continue
        if kind == "card" and not body:
            continue
        if kind == "checklist" and not items:
            continue
        if kind == "chart" and (not labels or len(labels) != len(values)):
            continue
        normalized.append({"kind": kind, "title": title, "body": body, "items": items, "labels": labels, "values": values})
    return normalized


def _quiz_needs_generation(quiz) -> bool:
    if not isinstance(quiz, list) or len(quiz) < 8:
        return True
    questions = [
        str(item.get("question", "")) for item in quiz if isinstance(item, dict)
    ]
    return len(questions) < 8 or all(
        question.startswith("Which statement best") for question in questions
    )


def _repair_lesson(data, topic_hint):
    if not isinstance(data, dict):
        raise ValueError("lesson payload is not an object")

    explanation = (
        data.get("explanation") if isinstance(data.get("explanation"), dict) else {}
    )
    sections = (
        explanation.get("sections")
        if isinstance(explanation.get("sections"), list)
        else []
    )
    normalized_sections = [_normalize_section(s, i) for i, s in enumerate(sections[:5])]
    if not normalized_sections:
        overview = str(
            explanation.get("overview") or data.get("overview") or topic_hint
        )
        normalized_sections = [
            {"title": "Overview", "content": overview, "examples": []}
        ]

    overview = str(
        explanation.get("overview")
        or data.get("overview")
        or " ".join(s["content"] for s in normalized_sections[:2])
    )
    key_takeaways = (
        explanation.get("keyTakeaways")
        if isinstance(explanation.get("keyTakeaways"), list)
        and explanation.get("keyTakeaways")
        else [s["content"] for s in normalized_sections[:3]]
    )
    common_mistakes = (
        explanation.get("commonMistakes")
        if isinstance(explanation.get("commonMistakes"), list)
        else [
            "Confusing the main idea with a detail.",
            "Forgetting to connect the concept to an example.",
        ]
    )

    repaired = {
        "topic": str(data.get("topic") or topic_hint),
        "explanation": {
            "overview": overview,
            "sections": normalized_sections,
            "keyTakeaways": [str(x) for x in key_takeaways[:5] if str(x).strip()],
            "commonMistakes": [str(x) for x in common_mistakes[:5] if str(x).strip()],
        },
        "flashcards": _normalize_flashcards(
            data.get("flashcards"), str(data.get("topic") or topic_hint)
        ),
        "quiz": _normalize_quiz(data.get("quiz"), str(data.get("topic") or topic_hint)),
        "blocks": _normalize_blocks(data.get("blocks")),
    }
    if not repaired["explanation"]["keyTakeaways"]:
        repaired["explanation"]["keyTakeaways"] = [
            "This lesson covers the core concept clearly."
        ]
    if not repaired["explanation"]["commonMistakes"]:
        repaired["explanation"]["commonMistakes"] = [
            "Mixing up the main idea with a detail."
        ]
    return repaired


def generate_lesson(
    content: str, difficulty: str, provider: str = "groq", model: str | None = None
) -> Lesson:
    config = PROVIDERS.get(provider)
    model = model or (config["default_model"] if config else None)
    if not config or model not in config["models"]:
        raise LLMError("llm_failed", "Unsupported model for the selected provider.")
    attempts = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Difficulty: {difficulty}\nInput:\n{content}"},
    ]

    def request(messages, max_tokens=3000):
        try:
            return client(provider).chat.completions.create(
                model=model,
                temperature=0.2,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
                messages=messages,
            )
        except APITimeoutError:
            raise LLMError("timeout", "The model took too long to respond.")
        except RateLimitError:
            raise rate_limit_error()
        except APIConnectionError:
            raise LLMError("llm_failed", "Could not reach the LLM provider.")
        except LLMError:
            raise
        except Exception:
            raise LLMError("llm_failed", "The LLM provider returned an error.")

    try:
        r = request(attempts)
    except LLMError:
        raise

    raw = (r.choices[0].message.content or "").strip() if r.choices else ""
    if not raw:
        raise LLMError("empty", "The model returned nothing.")
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise LLMError("invalid_json", "The model returned invalid JSON.")

    if _quiz_needs_generation(data.get("quiz")):
        try:
            quiz_response = request(
                [
                    {"role": "system", "content": QUIZ_SYSTEM},
                    {"role": "user", "content": f"Topic or notes:\n{content}"},
                ]
            )
            quiz_raw = (
                (quiz_response.choices[0].message.content or "").strip()
                if quiz_response.choices
                else ""
            )
            quiz_data = json.loads(
                re.sub(r"^```(?:json)?\s*|\s*```$", "", quiz_raw).strip()
            )
            data["quiz"] = (
                quiz_data.get("quiz") if isinstance(quiz_data, dict) else None
            )
        except (json.JSONDecodeError, TypeError, ValueError):
            raise LLMError(
                "bad_schema", "The model did not return topic-specific quiz questions."
            )

    try:
        payload = _repair_lesson(data, content.strip()[:80])
        return Lesson.model_validate(payload)


    except ValidationError:
        repair = (
            "Return ONLY a corrected JSON object that exactly matches the schema and includes every required field: "
            "topic, explanation.overview, explanation.sections with title/content/examples, explanation.keyTakeaways, "
            "explanation.commonMistakes, flashcards with id/question/answer, quiz with id/question/options/correctAnswer/explanation. "
            "Do not include markdown."
            f"\n\nInput: {content}\nDifficulty: {difficulty}\nPrevious output:\n{raw}"
        )
        try:
            r2 = request(
                [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": repair},
                ]
            )
            raw2 = (r2.choices[0].message.content or "").strip() if r2.choices else ""
            raw2 = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw2).strip()
            data2 = json.loads(raw2)
            payload2 = _repair_lesson(data2, content.strip()[:80])
            return Lesson.model_validate(payload2)
        except Exception:
            raise LLMError("bad_schema", "The JSON did not match the lesson schema.")


def generate_curriculum(prompt: str, provider: str = "groq", model: str | None = None) -> dict:
    config = PROVIDERS.get(provider)
    model = model or (config["default_model"] if config else None)
    if not config or model not in config["models"]:
        raise LLMError("llm_failed", "Unsupported model for the selected provider.")
    try:
        response = client(provider).chat.completions.create(
            model=model,
            temperature=0.15,
            max_tokens=3500,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": CURRICULUM_SYSTEM},
                {"role": "user", "content": prompt},
            ],
        )
        raw = (
            response.choices[0].message.content or ""
        ).strip() if response.choices else ""
        if not raw:
            raise ValueError("The provider returned an empty curriculum draft.")
        data = json.loads(raw)
        modules = data.get("modules") if isinstance(data, dict) else None
        if not isinstance(modules, list) or not modules:
            raise ValueError("No curriculum modules returned.")
        return {"modules": modules}
    except (APITimeoutError, APIConnectionError, RateLimitError) as exc:
        if isinstance(exc, APITimeoutError):
            raise LLMError("timeout", "The model took too long to respond.")
        if isinstance(exc, RateLimitError):
            raise rate_limit_error()
        raise LLMError("llm_failed", "Could not reach the LLM provider.")
    except APIError as exc:
        raise LLMError(
            "llm_failed",
            "The AI provider rejected the curriculum request. Check the selected model and provider settings.",
        ) from exc
    except (json.JSONDecodeError, TypeError, ValueError):
        raise LLMError("bad_schema", "The model returned an invalid curriculum draft.")


def generate_classroom_tutor_reply(
    messages: list[dict[str, str]], provider: str = "groq", model: str | None = None
) -> str:
    config = PROVIDERS.get(provider)
    selected_model = model or (config["default_model"] if config else None)
    if not config or selected_model not in config["models"]:
        raise LLMError("llm_failed", "Unsupported model for the selected provider.")
    try:
        response = client(provider).chat.completions.create(
            model=selected_model,
            temperature=0.25,
            max_tokens=900,
            messages=messages,
        )
    except APITimeoutError:
        raise LLMError("timeout", "The tutor took too long to respond.")
    except RateLimitError:
        raise rate_limit_error()
    except APIConnectionError:
        raise LLMError("llm_failed", "Could not reach the AI provider.")
    except LLMError:
        raise
    except Exception:
        raise LLMError("llm_failed", "The AI provider could not answer this question.")
    text = response.choices[0].message.content.strip() if response.choices and response.choices[0].message.content else ""
    if not text:
        raise LLMError("empty", "The tutor returned an empty answer.")
    return text[:6000]


def generate_retest_quiz(
    content: str,
    existing_questions: list[str],
    provider: str,
    model: str,
) -> list[QuizQuestion]:
    config = PROVIDERS.get(provider)
    if not config or model not in config["models"]:
        raise LLMError("llm_failed", "Unsupported model for the selected provider.")

    try:
        response = client(provider).chat.completions.create(
            model=model,
            temperature=0.35,
            max_tokens=1200,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": RETEST_SYSTEM},
                {
                    "role": "user",
                    "content": (
                        f"Topic or notes:\n{content}\n\n"
                        f"Existing questions to avoid:\n{existing_questions}"
                    ),
                },
            ],
        )
    except APITimeoutError:
        raise LLMError("timeout", "The model took too long to respond.")
    except RateLimitError:
        raise rate_limit_error()
    except APIConnectionError:
        raise LLMError("llm_failed", "Could not reach the LLM provider.")
    except LLMError:
        raise
    except Exception:
        raise LLMError("llm_failed", "The LLM provider returned an error.")

    raw = (response.choices[0].message.content or "").strip() if response.choices else ""
    try:
        data = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip())
        quiz = data.get("quiz") if isinstance(data, dict) else None
        normalized = _normalize_quiz(quiz, content[:80])[:3]
        if len(normalized) != 3:
            raise ValueError("expected three questions")
        return [QuizQuestion.model_validate(question) for question in normalized]
    except (json.JSONDecodeError, TypeError, ValueError, ValidationError):
        raise LLMError("bad_schema", "The model did not return three valid quiz questions.")


def refine_lesson(
    lesson: dict, prompt: str, provider: str, model: str
) -> Lesson:
    config = PROVIDERS.get(provider)
    if not config or model not in config["models"]:
        raise LLMError("llm_failed", "Unsupported model for the selected provider.")
    try:
        response = client(provider).chat.completions.create(
            model=model,
            temperature=0.25,
            max_tokens=3500,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": REFINE_SYSTEM},
                {
                    "role": "user",
                    "content": f"Current lesson:\n{json.dumps(lesson)}\n\nEdit request:\n{prompt}",
                },
            ],
        )
    except APITimeoutError:
        raise LLMError("timeout", "The model took too long to respond.")
    except RateLimitError:
        raise rate_limit_error()
    except APIConnectionError:
        raise LLMError("llm_failed", "Could not reach the LLM provider.")
    except LLMError:
        raise
    except Exception:
        raise LLMError("llm_failed", "The LLM provider returned an error.")
    raw = (response.choices[0].message.content or "").strip() if response.choices else ""
    try:
        data = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip())
        if not isinstance(data, dict):
            raise ValueError("refinement response was not an object")
        merged = dict(lesson)
        merged.update({key: value for key, value in data.items() if value is not None})
        if isinstance(lesson.get("explanation"), dict) and isinstance(
            data.get("explanation"), dict
        ):
            merged["explanation"] = {
                **lesson["explanation"],
                **data["explanation"],
            }
        payload = _repair_lesson(merged, str(lesson.get("topic") or "Study topic"))
        return Lesson.model_validate(payload)
    except (json.JSONDecodeError, TypeError, ValueError, ValidationError):
        raise LLMError("bad_schema", "The refined lesson had an unexpected format.")
