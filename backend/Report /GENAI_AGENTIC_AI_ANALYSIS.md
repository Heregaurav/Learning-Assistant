# CURIOSITY: GenAI and Agentic AI implementation analysis

Source review date: 4 November 2026. This report describes the checked-out source, including local changes. It focuses on AI behavior and the infrastructure that directly supports it. Existing architecture and interview documents were cross-checked; source code controls the conclusions. Provider availability, live model quality, and deployed behavior were not verified. Suitability explanations and alternative designs are engineering assessments inferred from the implementation, not claims about the author's undocumented original intentions.

## 1. Accurate project positioning

**CURIOSITY is a structured GenAI learning assistant with an evidence-driven, rules-based adaptive learning workflow.** It generates lessons, flashcards, quizzes, curriculum drafts, targeted revision, fresh retest questions, and written-answer evaluations. Python policies decide learning progression and revision actions; LLMs produce educational content and evaluate written answers.

The strongest interview description is:

> I built a GenAI learning platform with a persisted adaptive revision workflow. I use LLMs for structured educational content and rubric-based evaluation, while Python rules control assessment grading, prerequisite checks, revision state, and progression. The workflow observes saved assessment evidence, creates targeted revision, and reassesses learners through retests.

| Concept | Actual implementation | Boundary |
|---|---|---|
| Lesson generation | Implemented | Topic/notes → structured lesson JSON |
| Multiple LLM providers | Implemented | Explicit provider/model selection, no automatic failover |
| Structured output | Implemented | JSON mode, normalization, Pydantic validation; no strict provider JSON Schema contract |
| Document grounding | Implemented | Extraction/OCR → chunking → leading excerpt → prompt |
| Embeddings/vector retrieval | Missing | No embedding calls, vector index, semantic ranking, or reranker |
| Adaptive planning | Implemented through rules | Prerequisites, evidence thresholds, task states, next-action recommendation |
| Autonomous remediation | Bounded | Revision can be generated automatically after grading; learner actions drive completion and retest |
| LLM tool/function calling | Missing | No tool schemas, `tools=`, `tool_calls`, or tool-result messages |
| ReAct/LLM planning loop | Missing | No model-generated action plan or repeated model/tool observation loop |
| Persistent memory | Implemented as application state | Lessons, evidence, revision tasks, attempts, learning paths |
| Conversational memory | Not integrated | Standalone tutor-reply helper exists without a route/caller |
| Multi-agent collaboration | Missing | No independent agents, supervisor/worker protocol, or agent handoffs |
| Streaming | Application-stage SSE | No provider token streaming |
| Knowledge graph | Curriculum/evidence graph | No GraphRAG or graph-based context retrieval |

## 2. High-level architecture and complete data flow

```mermaid
flowchart TD
    U[Topic, notes, document, syllabus, or assessment answer]
    API[FastAPI AI handlers<br/>backend/main.py]
    C[Context assembly<br/>official topic, objectives, materials, learner state]
    D[Document processing<br/>extract text, optional OCR, chunk, select excerpt]
    P[Adaptive policy<br/>backend/adaptive.py and mastery.py]
    L[Generation adapter<br/>backend/llm.py]
    E[Written answer evaluator<br/>backend/evaluation.py]
    V[JSON parsing, normalization<br/>Pydantic validation]
    DB[(PostgreSQL<br/>lessons, evidence, tasks, paths)]
    G[Configured Groq, Gemini,<br/>or OpenRouter endpoint]
    O[Lesson, revision, retest,<br/>curriculum draft, or evaluation]
    U --> API
    API --> C
    API --> D
    D --> C
    DB --> P
    P --> C
    C --> L
    API --> E
    L --> G
    E --> G
    G --> V
    V --> API
    API --> DB
    API --> O
    DB --> C
```

The main execution paths are:

1. **Personal learning:** input → `learn()` or `learn_stream()` → `generate_lesson()` → validated lesson → saved session/topic → returned lesson.
2. **Document learning:** upload → `learn_document()` → parsing/OCR → excerpt selection → source-grounded prompt → `generate_lesson()` → saved excerpt, metadata, and lesson.
3. **Classroom learning:** selected published topic → authorization and prerequisite check → official curriculum plus adaptive context → `generate_lesson()` → approved concept filtering → saved classroom session.
4. **Adaptive remediation:** submitted quiz answers → deterministic grading → saved learning event → revision task orchestration → generated revision → learner completion → fresh retest → grading → mastered or another revision cycle.
5. **Written evaluation:** saved student submission → teacher-triggered AI evaluation → rubric/context prompt → validated score/feedback → saved evaluation → learning evidence → possible revision task.
6. **Curriculum drafting:** syllabus → AI-generated modules/topics → teacher applies typed draft → teacher explicitly publishes.

These are function calls within one application. Different prompt roles do not establish multiple collaborating agents.

## 3. Low-level component map

| Component and source | Important functions/classes | AI responsibility |
|---|---|---|
| [Generation adapter](backend/llm.py) | `client`, `generate_lesson`, `generate_curriculum`, `generate_retest_quiz`, `refine_lesson` | Provider calls, prompts, response repair |
| [AI orchestration](backend/main.py) | `learn`, `learn_document`, `learn_stream`, `complete`, `_orchestrate_classroom_assessment` | Context, persistence, workflow transitions |
| [Adaptive policy](backend/adaptive.py) | `build_adaptive_path`, `revision_task_specs`, `_assessment_signals` | Next actions and revision scopes |
| [Mastery](backend/mastery.py) | `summarize_evidence`, `build_student_progress` | Evidence filtering, latest score, coverage |
| [Deterministic grading](backend/assessment.py) | `grade_quiz` | Saved answer key → trustworthy outcome |
| [LLM grading](backend/evaluation.py) | `AnswerEvaluation`, `evaluate_written_answer`, `validate_answer_evaluation` | Rubric-based written-answer assessment |
| [Output contracts](backend/models.py) | `Lesson`, `QuizQuestion`, `LearnIn`, curriculum models | Typed request/response structures |
| [Document parser](backend/document_processor/parser.py) | `parse_document`, `_extract_from_pdf`, `_ocr_pdf` | Source text extraction |
| [Document chunker](backend/document_processor/chunker.py) | `chunk_text`, `select_context_chunks` | Bounded excerpt preparation |
| [Document service](backend/document_processor/service.py) | `build_context_for_llm`, `document_metadata` | Extraction-to-prompt boundary |
| [State schema](backend/orm_models.py) | `LearningSession`, `LearningEvent`, `LearningPath`, `AdaptiveTask` | Durable AI artifacts and workflow memory |
| [Persistence](backend/persistence.py) | `Collection.update_one`, `_query_rows` | SQLAlchemy storage behind collection-style methods |
| [Database lifecycle](backend/database.py) | `session_scope`, `current_session`, `session_factory` | Transactions and request/stream sessions |
| [AI client transport](frontend/src/lib/api.ts) | `learnStream`, `learnDocument`, `refineSession`, revision/retest helpers | Request cancellation, SSE decoding, AI error display |

## 4. LLM integration and structured generation

### 4.1 Provider abstraction

**What and why:** A shared adapter lets different configured inference services support the same educational workflows without duplicating request construction.

**Implementation:** `backend/llm.py:87–138`, `PROVIDERS` and `client()`.

1. Look up the provider configuration and reject unknown providers.
2. Read its API key from the environment. Groq also accepts `LLM_API_KEY`.
3. Create an `OpenAI` SDK client against an OpenAI-compatible endpoint with a 60-second timeout.
4. Cache the client in `_clients` by provider.
5. Validate model identifiers against each provider's allowlist in generation functions.
6. Send chat-completion requests using the selected provider and model.

| Provider | Configured default model identifier | Endpoint handling |
|---|---|---|
| Groq | `qwen/qwen3.8-27b` | `LLM_BASE_URL` environment variable is passed to the client |
| Gemini | `gemini-flash-lite-latest` | Configured Google OpenAI-compatible endpoint |
| OpenRouter | `meta-llama/llama-3.3-70b-instruct:free` | Configured OpenRouter endpoint; referer/title headers |

These identifiers are source configuration, not a claim that they are currently available remotely.

**Suitability and trade-offs:** The common protocol keeps the adapter small. Native SDKs could expose provider-specific features more precisely but would require more integration code. There is no health-based router, automatic failover, model benchmark, or cost-based selection.

**Concrete configuration issue:** Although `PROVIDERS['groq']['base_url']` contains a Groq URL, `client()` passes only `os.getenv('LLM_BASE_URL')` for Groq. The configured URL is not used as a fallback. Missing that variable can make routing differ from the intended Groq endpoint. Also, request models default to a Groq model string: selecting another provider without an appropriate model can fail allowlist validation.

### 4.2 Prompt design

**What and why:** Prompts define educational scope and output structure so one response can populate a complete study artifact.

**Implementation:** `SYSTEM`, `QUIZ_SYSTEM`, `RETEST_SYSTEM`, `REFINE_SYSTEM`, and `CURRICULUM_SYSTEM` in `backend/llm.py:23–81`.

| Prompt | Instructions | Why suitable / limit |
|---|---|---|
| `SYSTEM` | JSON lesson; sections, eight flashcards, eight quiz items, study blocks; difficulty; factual fidelity | One request produces related learning artifacts; many constraints can compete |
| `QUIZ_SYSTEM` | Eight distinct topic-specific MCQs | Separate generation when the first response has inadequate quiz content |
| `RETEST_SYSTEM` | Three fresh questions; avoid prior questions; use supplied concepts | Focused reassessment; semantic novelty is not guaranteed |
| `REFINE_SYSTEM` | Return the full edited lesson and preserve correct facts | Stateless artifact editing; full-lesson regeneration costs tokens |
| `CURRICULUM_SYSTEM` | Ordered modules/topics, descriptions, objectives, concepts, prerequisites | Useful teacher draft; prerequisite consistency still needs validation |

Prompts restrict chart creation to explicit comparable numeric values. `_normalize_blocks()` checks chart shape and numeric conversion, but does not prove values exist in the source. Similarly, asking for faithful answers is a behavior instruction, not a factual verification mechanism.

These are instruction prompts without few-shot examples, prompt version tracking, or an automated prompt-comparison harness.

### 4.3 Lesson generation, step by step

**Location:** `backend/llm.py:349`, `generate_lesson()`; contracts in `backend/models.py:7–57`.

1. Validate provider/model.
2. Construct a system message and user message containing difficulty and input.
3. Call chat completions with `temperature=0.2`, `max_tokens=3000`, and JSON-object mode.
4. Reject an empty response and remove surrounding Markdown fences if present.
5. Parse JSON. Malformed initial JSON raises `invalid_json`; it is not automatically repaired.
6. `_quiz_needs_generation()` checks whether at least eight quiz entries exist or whether every question matches a generic fallback prefix. If needed, issue a separate quiz-generation call.
7. `_repair_lesson()` normalizes sections, flashcards, quiz questions, and study blocks.
8. Validate the repaired artifact with `Lesson.model_validate()`.
9. If Pydantic validation fails, make one additional schema-repair request using the original input and previous output, then parse, normalize, and validate again.
10. Return a `Lesson`, or a typed `LLMError`.

```mermaid
flowchart TD
    A[Validate provider and model] --> B[Build system and user messages]
    B --> C[Request JSON lesson]
    C --> D{Nonempty valid JSON?}
    D -- No --> X[Typed error]
    D -- Yes --> E{Quiz needs generation?}
    E -- Yes --> F[Request dedicated quiz]
    E -- No --> G[Normalize lesson]
    F --> G
    G --> H{Pydantic valid?}
    H -- Yes --> I[Return Lesson]
    H -- No --> J[One schema-repair request]
    J --> K[Parse, normalize, validate]
    K --> I
    K -- Failure --> X
```

**Why this approach:** JSON mode plus application validation is portable across configured providers. A strict JSON Schema output contract could reduce repair work, but would need compatible provider/model support. Separate quiz regeneration repairs one deficient artifact without regenerating everything.

**Important limitations:**

- JSON-object mode does not enforce the full lesson schema.
- `_normalize_flashcards()` pads to eight with generic cards. `_normalize_quiz()` can insert placeholder options and replace an invalid answer with the first available option. Shape repair can change educational meaning.
- Exact eight-item counts and three-to-five sections are mainly prompt instructions. Pydantic only requires nonempty arrays and at least two options; the normalizers impose some additional limits.
- The quiz adequacy check detects only simple structural/generic patterns, not correctness, diversity, difficulty, or coverage.
- Initial non-object JSON can cause an unhandled `.get()` failure before normalization. Some normalizers also assume list-shaped fields.
- A lesson can require up to three application-level completion calls: initial generation, dedicated quiz, and schema repair. This is bounded repair, not an agent planning loop.
- The lesson prompt asks for the whole result within 1,000 output tokens, while the request allows 3,000. Eight MCQs plus eight flashcards and explanations make that prompt target tight.

### 4.4 Context management and response persistence

**What and why:** Each request reconstructs relevant context from saved data rather than depending on a provider-side conversation.

**Locations:** `learn()` at `backend/main.py:1741`; `learn_document():1790`; `learn_stream():1890`; `refine():2269`.

| Workflow | Context sent | Context saved/reused | Limitation |
|---|---|---|---|
| Personal lesson | Topic/notes plus difficulty | Input, lesson, provider/model, evaluation state | Previous personal lessons are not automatically conversational context |
| Classroom lesson | Official topic, module, objectives, concepts, prerequisites, inline materials, current path state | Generated prompt, classroom/topic/module IDs, lesson, concept scope | Links appear as URL strings; their contents are not fetched |
| Active classroom revision | Up to five active tasks and up to three missed-question texts per task | Persistent revision tasks | Character/token budget is not globally enforced |
| Document lesson | Title, instructions, selected source excerpt | Excerpt, source metadata, lesson | Later sections can be absent from the excerpt |
| Refinement | Full saved lesson plus edit request | Overwrites saved lesson | No conversation history or artifact version history |
| Personal retest | Saved source plus last 30 distinct prior-question texts | New session with cumulative old/new quiz | No semantic duplicate check |
| Adaptive retest | Focused revision prompt plus prior adaptive questions | Task-linked retest session | Prior adaptive question history is unbounded |

**Suitability:** Explicit context is easy to inspect and replay. Persistent application memory is useful here because the important history is assessment evidence and revision state. Vector memory or long chat histories would add complexity without replacing the need for authoritative scores and task states.

## 5. Classroom grounding, curriculum drafting, and refinement

### 5.1 Classroom learning

**Locations:** `classroom_topic_learning_context()` at `backend/main.py:719`, `render_classroom_learning_prompt():733`, and `learn_stream():1890`.

1. Validate membership/access and require a published classroom topic.
2. Load the curriculum and this learner's events and active revision tasks.
3. Call `build_adaptive_path()` and locate the selected topic.
4. Reject a topic with unmet prerequisites before calling the LLM.
5. Render official topic details, approved inline materials, and the selected path item's status/reason/mastery.
6. Append official concept names as exact quiz mapping identifiers and bounded active revision summaries.
7. Generate the lesson.
8. Remove model-provided concept mappings that are not official concept names.
9. Save the generated lesson with classroom/module/topic context.

**Why suitable:** The model handles explanation quality while the server enforces access and prerequisite decisions. Prompt-only prerequisite enforcement would be easier to bypass. However, topic adherence and source fidelity remain mostly prompt instructions; there is no semantic response checker.

Concept identifiers are **names**, not opaque stable concept IDs. Renaming or ambiguity can affect mappings. `curriculumConceptId` exists on `LearnIn` but is not used to narrow the generation flow.

### 5.2 AI curriculum drafts and teacher control

**Locations:** `generate_curriculum()` at `backend/llm.py:449`; `generate_classroom_curriculum_route()` at `backend/main.py:2413`; `apply_classroom_curriculum_draft_route():2430`; `publish_classroom_curriculum():700`.

1. Only the classroom owner can request generation through the generation route.
2. Send the syllabus with the curriculum prompt, temperature `0.15`, and a 3,500-token output limit.
3. Parse JSON and require a nonempty `modules` list.
4. Return a draft for review; generation itself does not publish curriculum.
5. Applying the draft uses typed request models, creates ordered modules/topics, and marks new topics unpublished.
6. An authorized teacher publishes through a separate operation.

**Why suitable:** Human review limits unwanted changes to the authoritative curriculum. Direct automatic publishing would be faster but would give unverified model output control over the learning path. Generation only checks the top-level module list; there is no comprehensive generated prerequisite graph validation or cycle detection in this AI path.

### 5.3 Lesson refinement

**Locations:** `refine_lesson()` at `backend/llm.py:570`; `refine()` at `backend/main.py:2269`.

The model receives the current lesson and requested change with temperature `0.25` and a 3,500-token limit. Returned non-null top-level keys are merged into the previous artifact; explanation dictionaries are merged separately. The combined artifact is normalized and validated, then saved.

**Why suitable:** Full artifact regeneration preserves one consistent contract and supports edits across explanation, cards, quiz, and blocks. JSON patches or section-specific editing would reduce output cost but require more merge/conflict rules.

**Current issue:** Document refinement first generates and saves a generic refinement, then makes another call using the original saved lesson plus source excerpt and saves again. It costs two calls. If the second call fails, the first save is executed before the error; whether it becomes durable depends on transaction rollback. Refinement can also change an already completed session's quiz without versioning its earlier answer key. Treat assessment artifact immutability as unfinished.

## 6. Agentic behavior: what the code actually controls

### 6.1 Autonomy, planning, reasoning, and tool selection

**What and why:** The adaptive workflow decides which learning action follows measured performance. Keeping those decisions deterministic makes progression explainable and testable.

| Capability | Implementation | Interpretation |
|---|---|---|
| Receive task | Lesson, completion, revision, and retest API calls | Event/request-driven task entry |
| Observe environment | Load published curriculum, learning events, task history | Persisted observations |
| Plan next action | `build_adaptive_path()` | Rule-derived recommendation, not an LLM-authored plan |
| Identify weakness | `grade_quiz()` and `revision_task_specs()` | Question/concept outcomes, topic fallback |
| Select operation | Python branches invoke generation/grading functions | Fixed workflow operations, not model-selected tools |
| Execute | `generate_lesson()` or `generate_retest_quiz()` | Bounded content-generation action |
| Process result | Validate artifacts, grade retest, update tasks/events | Explicit observation-to-state transition |
| Repeat | Failed retest → pending revision → new revision/retest | Continues across learner/API actions |
| Terminate | Mark task `mastered`; derive curriculum completion | Threshold-based completion |

There is no application-visible chain-of-thought, plan trace, reflection agent, planner/executor separation, or dynamic tool discovery. The code cannot establish what internal reasoning a remote model performs.

### 6.2 Adaptive policy details

**Location:** `backend/adaptive.py:13`, `build_adaptive_path()`.

1. Keep active tasks with states `pending`, `ready`, `failed`, `revision_complete`, `generating_retest`, or `retest_available`.
2. Build topic summaries from sufficiently covered assessment events; classroom quizzes need at least two questions.
3. Compute performance trend and historical missed-question IDs.
4. Mark a topic `locked` if a known prerequisite has no score or score `<=85`.
5. Otherwise, active revision tasks take precedence and produce `revision_needed`.
6. With no qualified mastery evidence, choose `available`, or `practice` when attempted work lacked coverage.
7. Scores `<=85` require revision; a declining trend also requires revision.
8. Otherwise mark the topic `completed`.
9. Recommend the first revision-needed topic, then practice, then available, then completed.
10. Set `curriculumComplete` only when there are topics and every item is completed.

**Suitability:** A transparent prerequisite/threshold policy is appropriate for an explainable learning MVP. A learned recommender or LLM planner could personalize more dimensions but would require training/evaluation and stronger controls around progression.

**Policy nuances:**

- `REVISION_SCORE` and `ADVANCE_SCORE` both equal 85. The later `score <= ADVANCE_SCORE` branch cannot be reached after the earlier `score <= REVISION_SCORE` branch.
- Missing/unresolved prerequisite IDs are ignored by the known-topic check rather than automatically blocking progression.
- `_assessment_signals()` examines the last three scores in input iteration order, not an explicitly timestamp-sorted sequence. Reliable chronological trend is not guaranteed by these callers.
- `weakQuestionIds` is a set of historical misses, not a count proving repeated misses; some user-facing wording says “repeatedly.”

### 6.3 Mastery and evidence memory

**Location:** `backend/mastery.py:16`, `summarize_evidence()`, and `build_student_progress():75`.

1. Accept only complete/faculty-graded evidence with numeric scores in `[0,100]`.
2. Deduplicate by evidence identity.
3. Select the latest valid event using occurrence/creation time where available.
4. Round its score and classify: `>=86` strong, `>=60` developing, otherwise needs improvement.
5. Return unknown/insufficient when no evidence exists.
6. In student progress, separate topic coverage from mastery and require at least two mapped questions for concept-level mastery evidence.

**Why suitable:** The latest observation reflects improvement or regression quickly and avoids counting retried submissions as extra learning evidence. A rolling average would be smoother but slower to reflect a recent change; Bayesian knowledge tracing would model uncertainty more deeply but is absent.

**Do not overclaim:** `MINIMUM_EVIDENCE=1`, so one valid assessment can yield `confidence='high'`. The code does not require two assessments for high confidence, despite one test's name and some explanatory wording. `ASSESSMENT_WEIGHTS` is defined but unused by `summarize_evidence()`. Personal topic progress in `complete()` separately averages completed session scores; classroom mastery uses latest qualified evidence.

### 6.4 Persistent state and concurrency

**Locations:** `backend/orm_models.py`, especially `LearningEvent:303`, `LearningPath:340`, and `AdaptiveTask:351`; `backend/persistence.py:430–528`.

| State | Purpose |
|---|---|
| Learning session | Input, provider/model, generated lesson, submitted answers, grading results, orchestration status |
| Learning event | Student/classroom/topic scope, score, coverage, question/concept outcomes, source identity |
| Adaptive task | Target concepts, missed questions, revision content, generation state/token, retest state, attempt history |
| Learning path | Saved derived path for one classroom/student; recomputed from evidence/tasks |

The storage backend is PostgreSQL with relational scopes and JSONB artifacts. Collection-like calls such as `db.adaptive_tasks.update_one()` are a SQLAlchemy compatibility layer, not evidence of runtime MongoDB storage.

Revision task IDs hash classroom, learner, topic, and sorted concept scope. Learning event IDs derive from the source session/submission. Adaptive retest IDs derive from task plus attempt number. These identities support reuse and deduplication.

`update_one()` selects existing rows with `FOR UPDATE`, applies state changes, and flushes. Generation uses status predicates and claim tokens to suppress duplicate calls. **Claims are not separately committed job leases:** they participate in request transactions, which can retain locks through slow provider calls. Missing-row upserts and external calls still need integration/concurrency testing; this does not establish exactly-once provider execution under all failures.

## 7. Actual agent execution flow, end to end

### 7.1 Observe, act, reassess

**Locations:** `complete()` at `backend/main.py:2030`; `_orchestrate_classroom_assessment():825`; `_prepare_revision_task():788`; revision/retest handlers at `970–1143`.

1. **Receive:** The learner submits answers for an owned saved session.
2. **Validate and observe:** `grade_quiz()` reads the saved answer key and official concept scope. Unknown question IDs/options are rejected; unanswered questions score zero.
3. **Save evidence:** Conditional session completion stores answers/results. A deterministic learning event records the assessment outcome. Duplicate identical completion can return the previous result or resume pending orchestration; conflicting answers are rejected.
4. **Decide scope:** `revision_task_specs()` groups missed mapped questions by concept. If no missed question has a mapping, it creates a topic-level fallback task.
5. **Plan action:** Orchestration can close an active weakness when sufficiently covered results pass, or create/reopen a targeted revision task.
6. **Claim execution:** `_prepare_revision_task()` conditionally marks generation in progress and attaches a token and start time.
7. **Execute:** `_generate_revision_content()` builds a prompt using official materials, targeted concepts, objectives, and missed-question text. It calls `generate_lesson()` and stores explanation, cards, and blocks; the generated quiz is discarded for this revision artifact.
8. **Process observation:** Success makes the task ready. Failure records a generation error and keeps the assessment evidence available within the workflow.
9. **Wait for learner:** `complete_adaptive_revision()` requires ready revision content and saves `revision_complete`.
10. **Select next operation:** `create_adaptive_retest()` requires persisted revision completion, reuses an existing unfinished retest, or claims a new attempt.
11. **Execute retest generation:** Generate three questions, compare with earlier adaptive question texts, filter concept mappings to task scope, assign new IDs, and save a task-linked session.
12. **Reassess:** The learner submits that quiz through the same grading path.
13. **Repeat or stop:** A concept task passes only when every target concept has at least two mapped questions and score `>85`; a topic fallback needs at least two total questions and score `>85`. Otherwise regenerate revision and continue. Passing sets `mastered`.

```mermaid
flowchart TD
    A[Learner submits saved quiz answers] --> B[Grade against saved answer key]
    B --> C[Save assessment event and results]
    C --> D{Sufficient evidence resolves active weakness?}
    D -- Yes --> M[Mark matching task mastered]
    D -- No --> E[Create or reopen concept/topic revision]
    E --> F[Claim generation and request focused lesson]
    F --> G{Generation succeeds?}
    G -- No --> H[Failed task with error]
    H --> I[Explicit retry; recover stale claim when eligible]
    I --> F
    G -- Yes --> J[Ready revision content]
    J --> K[Learner completes revision]
    K --> L[Claim or reuse retest attempt]
    L --> N[Generate and save three fresh questions]
    N --> O[Learner submits retest]
    O --> P[Grade and save new evidence]
    P --> Q{Score over 85 and sufficient mapped coverage?}
    Q -- Yes --> M
    Q -- No --> E
    M --> R[Recompute next action and prerequisite availability]
```

This is a persisted feedback loop across requests. It does not run unattended until the curriculum is complete. There is no global adaptive attempt budget, deadline, or escalation policy; personal topic retests separately have a three-retest cap.

### 7.2 Recovery and edge cases

- Generation failures store `generationError` and status `failed` rather than making failed generation a successful learning assessment.
- Revision and retest endpoints have two-minute stale-generation handling. Recovery occurs when the endpoint is called; no scheduler sweeps stale tasks.
- Adaptive retest generation reuses unfinished sessions and handles concurrent claims. Exact text matching rejects repeats from prior adaptive retests; semantic paraphrases and within-batch duplicates are not comprehensively checked.
- Adaptive prior-question collection is scoped to `adaptiveTaskId`, so it does not include the original ordinary lesson quiz. The weak-question prompt can still mention original missed questions, but explicit duplicate rejection only covers collected prior adaptive questions.
- With only three retest questions, `>85` effectively requires all three correct for topic-level passing. Concept-level passing also depends on mapping at least two questions to each target.
- When missed questions contain both mapped and unmapped items, `revision_task_specs()` returns mapped concept tasks and does not create a second topic fallback for the remaining unmapped misses.

## 8. RAG, embeddings, document processing, and graph boundaries

### 8.1 What is implemented

**Purpose:** Turn source documents into bounded model context so generated lessons can use user-provided material.

**Locations:** `backend/document_processor/parser.py`, `chunker.py`, `service.py`; `learn_document()` at `backend/main.py:1790`.

1. Validate extension, nonempty bytes, and a 12 MB maximum. Accepted learning-document extensions are PDF, DOCX, TXT, Markdown, and PPTX.
2. Write a temporary file with the original extension.
3. Extract text according to format:
   - TXT/Markdown: UTF-8, with Latin-1 fallback.
   - DOCX: nonempty paragraphs via `python-docx`; tables are not explicitly extracted.
   - PPTX: open the ZIP and extract slide text from XML using a regex. The implementation does not use the installed `python-pptx` package for extraction.
   - PDF: `pypdf` page text extraction.
4. If PDF extraction produces no text at all, render pages at scale 2 using `pypdfium2` and run RapidOCR.
5. OCR handles at most 20 pages, keeps text lines with confidence at least `0.3`, caches the OCR engine, and returns a warning if pages were omitted.
6. Normalize whitespace and calculate metadata.
7. `chunk_text()` groups paragraphs around a 2,200-character target and splits long paragraphs by sentence. Return at most 12 chunks.
8. `select_context_chunks()` takes the first five chunks, preserving document order.
9. `build_context_for_llm()` joins the selected chunks and slices to `max_words`, default 3,000.
10. Inject the excerpt into a source-of-truth prompt, generate a lesson, and persist the excerpt plus document metadata.
11. Delete the parser temporary file in `finally`.

```mermaid
flowchart LR
    A[Upload] --> B[Validate extension and size]
    B --> C[Extract native text]
    C --> D{PDF has no extracted text?}
    D -- Yes --> E[OCR first 20 pages]
    D -- No --> F[Normalize]
    E --> F
    F --> G[Paragraph/sentence chunks]
    G --> H[First five chunks]
    H --> I[Slice to 3000 characters]
    I --> J[Inject excerpt into prompt]
    J --> K[Generate and validate lesson]
    K --> L[Save lesson, excerpt, metadata]
```

### 8.2 What this means for RAG claims

This implements document-grounded generation and source-context injection. It does **not** implement a query-conditioned retrieval system. There is no embedding model, embedding dimension, vector database, similarity metric, metadata-filtered search, BM25 search, hybrid retrieval, reranking, index refresh, or retrieved passage citation flow.

`select_context_chunks()` has no query parameter and performs no relevance scoring. It always favors the beginning. The `max_words` variable is misleading: Python string slicing limits **characters**, not words or tokens. A 3,000-character excerpt can contain only part of the second ordinary-sized chunk, despite selecting five.

The paragraph target is not a hard maximum: a single sentence longer than the target remains oversized. There is no overlap, tokenizer-based boundary, page/section attribution in chunks, or chunk persistence.

**Why the current approach can be suitable:** It is simple and avoids embedding/indexing cost for short uploads. **Trade-off:** Long or mixed-content documents can lose relevant later sections. Query-aware lexical or semantic retrieval would be a future extension, not something to claim as delivered.

Mixed native/scanned PDFs are a further limit: OCR runs only if the entire native extraction is empty, so scanned pages can be skipped when some other pages already yield text.

### 8.3 Classroom files and graphs are separate

- `upload_classroom_material()` at `backend/main.py:2679` stores classroom files and metadata. It does not call document parsing, chunking, or indexing. A stored classroom PDF is not automatically available as extracted LLM context.
- Topic `materials` are inline note/link objects injected directly into prompts. Those are distinct from uploaded `classroom_materials` records.
- Lecture metadata/playback handling in `backend/video_helper.py` and `main.py` does not implement transcription, audiovisual understanding, or lecture RAG.
- `classroom_knowledge_graph()` at `backend/main.py:1157` builds topic/concept nodes and contains/prerequisite edges from curriculum and evidence. It supports learning-state visualization, not graph retrieval for generation. Three-dimensional display vectors are not semantic embeddings.

## 9. Written-answer evaluation

**What and why:** Open-ended answers need qualitative feedback beyond deterministic MCQ equality checks. The LLM applies the teacher's rubric and returns a machine-readable result.

**Locations:** `backend/evaluation.py:10–103`; `evaluate_classroom_submission()` at `backend/main.py:1471`; `_record_written_assessment_evidence():1307`.

1. An authorized classroom editor selects a saved assessment/submission.
2. Load question instructions, answer, rubric, expected answer, max marks, expected concepts, topic description/objectives, and inline material text.
3. Build a system prompt that explicitly treats student answers as untrusted content and instructs the model to use only supplied assessment context.
4. Serialize assessment inputs into a JSON user message.
5. Call the selected evaluator model with temperature `0`, a 1,200-token limit, and JSON mode. Provider/model come from evaluation environment settings or defaults.
6. Parse output and validate `AnswerEvaluation`, which forbids extra keys.
7. Reject scores above maximum marks, unknown concept keys, and concept percentages outside `[0,100]`.
8. Save `aiEvaluation` and evaluation status on the submission.
9. Record a deterministic submission-based learning event and trigger revision for weak outcomes.

**Why suitable:** An LLM can handle varied written explanations while validation restricts the result to expected scoring domains. MCQ grading remains deterministic because it has an exact saved answer key. Rubric grading could alternatively be entirely faculty-driven, trading automation for human effort.

**Limits:** Temperature zero is not proof of repeatability or grading accuracy. The implementation has no judge calibration, inter-rater agreement measure, rubric-quality evaluation, or second-model review. Written events have `coverage=False` and one result per scored concept, so they can trigger remediation without independently proving classroom topic/concept mastery. An AI evaluation is separate from faculty grading/release; it is not automatically a final published grade.

This is written text evaluation. There is no handwriting recognition route feeding these answers; document PDF OCR is a separate feature.

## 10. Production behavior, strengths, and unfinished work

The following are source-level findings and engineering implications, not claims of measured production performance.

| Area | Implemented behavior | Limitation / sensible next change |
|---|---|---|
| Provider errors | `LLMError` codes for missing key, timeout, rate/quota limit, bad JSON/schema, empty response, connection/provider failures | Error coverage differs by call path; some unexpected shape errors escape |
| HTTP errors | Most handlers map timeout to 504 and other LLM errors to 502 | No app-level retry-after policy or caller quota semantics |
| Retries | One lesson schema-repair call; explicit revision/retest retries | No application-controlled exponential backoff, circuit breaker, or failover. SDK retry defaults are not explicitly configured |
| Streaming | SSE `understanding`, `building`, `ready`, then full lesson | No `stream=True` at provider; `building` is emitted after generation finishes |
| Stream persistence | Dedicated SQLAlchemy session; explicit commit before final success payload; rollback/close on failure | Only `LLMError` becomes an SSE error event; access/prerequisite HTTP exceptions or DB failures inside the generator can break the stream |
| Cancellation | Browser AbortControllers and SSE reader | No explicit propagation that cancels an in-progress synchronous provider call |
| Latency | Client caching, one combined lesson call, cached OCR engine, retest/revision reuse | Repair calls, two-call document refinement, and synchronous OCR/LLM work extend requests |
| Scalability | PostgreSQL pooling, indexed student/topic state, relational scopes | No durable job queue, distributed worker pool, global inference semaphore, or backpressure policy |
| Database locking | Conditional row updates and `FOR UPDATE` | Provider calls can occur while request transactions/locks remain open |
| Memory/token control | Bounded output tokens, initial input limits, document excerpt, bounded task summaries, personal retest question cap | No tokenizer/context-budget allocator; adaptive history/materials/full refinements can grow |
| Caching | Reused provider clients, OCR engine, existing revision/retest artifacts | No prompt-result cache or semantic answer cache |
| Cost accounting | Fixed output limits per function | No token-usage storage, per-user budget, cost attribution, or latency dashboard |
| Authorization | Owned sessions; classroom membership/published-topic checks; editor-only evaluation; official concept filtering | Semantic correctness and rubric fairness remain outside authorization guarantees |
| Prompt injection | Evaluator labels answer untrusted; task prompts constrain classroom/source scope | Most document/learner/material content shares user-message space with instructions; no dedicated injection detection or output groundedness check |
| Upload safety | Extension/size limits; parser temporary cleanup; limited OCR pages | File is read before size validation; MIME validation condition does not reject mismatched MIME for an already allowed extension; no robust magic-byte validation |
| Privacy | Provider credentials read server-side; learner/classroom scopes | Notes, answers, and excerpts are sent to external providers; no PII redaction, consent/retention policy, or encrypted-artifact workflow implemented here |
| Quality evaluation | Domain tests and mocked provider responses | No source-faithfulness benchmark, quiz correctness benchmark, groundedness scorer, or retrieval evaluation |

### Specific implementation priorities

1. Fix Groq URL fallback and make provider/model defaults consistent. This prevents configuration-dependent misrouting/rejection.
2. Replace meaning-changing answer-key/option repair with regeneration or rejection for assessment artifacts.
3. Remove the duplicate document-refinement call and version or freeze quizzes once assessed.
4. Sort assessment signals chronologically and align confidence messaging with the actual one-assessment policy.
5. Move slow generation into durable jobs with short claim transactions, committed leases, bounded retries, and explicit time/cost budgets.
6. Handle all relevant stream exceptions as structured events; distinguish browser cancellation from provider cancellation.
7. Introduce token-aware source selection and passage provenance. Add query-aware retrieval if long-document use requires it.
8. Measure groundedness, answer-key correctness, concept mapping, rubric grading agreement, latency, and token cost before claiming production quality.

## 11. Tests and verification evidence

The source includes meaningful AI-domain tests:

| Test file | Relevant behavior |
|---|---|
| `backend/tests/test_assessment.py` | Saved-key grading, question IDs, concept mappings |
| `backend/tests/test_adaptive.py` | Prerequisites, adaptive decisions, completion |
| `backend/tests/test_adaptive_signals.py` | Declining-score and weak-question signals |
| `backend/tests/test_mastery.py` | Unknown evidence, deduplication, topic/concept evidence thresholds |
| `backend/tests/test_evaluation.py` | Written-evaluation prompt and validation with mocked provider |
| `backend/tests/test_classrooms.py` | Curriculum draft control, classroom prompts, task idempotency, retest claims, failed generation, revision cycle |
| `backend/tests/test_postgres_persistence.py` | Real PostgreSQL transaction/concurrency contracts, including commit before streamed success |

Executed during review:

```text
backend/.venv/bin/python -m pytest \
  backend/tests/test_assessment.py \
  backend/tests/test_adaptive.py \
  backend/tests/test_adaptive_signals.py \
  backend/tests/test_mastery.py \
  backend/tests/test_evaluation.py -q

20 passed in 0.47s
```

A separate targeted classroom run passed **16 tests**, with 39 deselected, in 0.93 seconds. It covered curriculum generation/draft application, the curriculum prompt, passing and failed retests, regular-assessment resolution, weakness reopening, unfinished retest reuse, concurrent retest claims, revision-completion requirements, assessment/task idempotency, pending-orchestration resume, revision generation claims/failure, unmapped topic fallback, and saved written-evaluation evidence. **Total completed checks: 36 passed.**

A broader run including the classroom suite made partial progress and stalled; it was interrupted, so the complete suite is not reported as passing. PostgreSQL integration tests require an isolated `TEST_DATABASE_URL`; they were inspected but not run against the project database. No live provider inference or real end-to-end document/OCR quality evaluation was performed. Mock-based tests prove local contracts, not remote model accuracy.

## 12. Interview preparation: concise first-person answers

### Project and architecture

**1. What did you build?**

I built CURIOSITY, a GenAI learning assistant that converts topics, notes, and uploaded documents into structured lessons, flashcards, and quizzes. Its classroom workflow uses saved assessment evidence to generate targeted revision and retests.

**2. Explain the AI architecture end to end.**

I assemble source and learner context in FastAPI, call a configured model through a shared adapter, parse and validate structured output, and save the artifact. Quiz completion produces evidence that my Python policy uses to recommend progression or generate revision.

**3. What is your division of responsibility between code and LLMs?**

I use LLMs for language generation and rubric-based written evaluation. I keep ownership checks, answer-key grading, prerequisite enforcement, state transitions, and mastery thresholds in deterministic Python code.

**4. Is this an autonomous agent?**

I describe it as a bounded adaptive workflow. It automatically turns assessment weaknesses into revision tasks, but learners initiate lessons, complete revision, and request retests. I have not implemented an LLM that independently chooses tools or runs an open-ended plan.

**5. Why did you use a rules-based planner?**

I wanted learning progression to be explainable and testable. The policy uses prerequisites, evidence coverage, active revision tasks, and a strict score threshold, so I can explain why a topic is locked or needs revision.

**6. Do you use multiple agents?**

I use several specialized generation functions and prompts, but they are not independent collaborating agents. There is no supervisor, handoff protocol, agent message bus, or multi-agent execution runtime.

### Generation and context

**7. How do you integrate multiple providers?**

I keep provider keys, model allowlists, and endpoints in one adapter and use OpenAI-compatible chat completions. Selection is explicit. I have not implemented automatic provider failover or health-based routing.

**8. How do you enforce structured output?**

I request JSON-object mode, parse the response, normalize known variations, and validate a Pydantic lesson model. If validation fails, I allow one schema-repair call. JSON mode alone does not enforce my full schema.

**9. What happens if the quiz is missing?**

I check its count and a simple generic-question pattern. If it is inadequate, I make a dedicated quiz-generation request before normalizing and validating the lesson. That is a bounded recovery path, not a planning loop.

**10. What weakness exists in your repair strategy?**

Some repair code fills generic flashcards or substitutes options and answer keys. That can produce valid JSON without educational correctness. I would regenerate or reject defective assessment questions instead of changing their meaning locally.

**11. How do you manage context and memory?**

I reconstruct context from persisted artifacts: source excerpts, official topic details, assessment events, and active revision summaries. That is application memory. I do not maintain an integrated conversational history or semantic vector memory.

**12. How do you prevent hallucinations?**

I instruct the model to stay faithful to notes or approved materials, restrict official concept mappings, and validate structure. Those controls reduce some risks but do not prove factual grounding. I have not implemented source entailment checks or citation validation.

**13. How do you control tokens?**

I set per-function output limits, restrict initial input size, truncate document context, and bound some revision summaries and question history. The current document cutoff uses characters, and I do not yet have a tokenizer-based context budget.

**14. How does refinement work?**

I send the saved lesson and requested edit, merge returned fields with the previous artifact, normalize it, and validate it. I would improve the current document path because it makes two calls, and I would version quizzes to protect historical assessment integrity.

### Documents and retrieval

**15. Did you implement RAG?**

I implemented document extraction, chunking, and source excerpt injection. I have not implemented query-aware retrieval, embeddings, or a vector database, so I present it as document-grounded generation rather than a semantic RAG system.

**16. How do you process a scanned PDF?**

I first try native PDF text extraction. If it produces no text, I render up to twenty pages with PDFium and run RapidOCR, then normalize and chunk the text. Mixed text/scanned PDFs remain a limitation because OCR is triggered only when all native extraction is empty.

**17. How are chunks selected?**

I group paragraphs toward a 2,200-character target with sentence splitting, retain up to twelve chunks, and select the first five. The final prompt excerpt is sliced to 3,000 characters. There is no query-based ranking or overlap.

**18. Are classroom uploads automatically retrieved by the model?**

No. Classroom uploads are stored as files and metadata. My AI prompts use inline topic notes and link strings; uploaded classroom files are not automatically parsed or indexed for generation.

**19. Is your knowledge graph GraphRAG?**

No. I construct topic and concept nodes with prerequisite relationships and learning evidence for visualization. The graph is not queried to retrieve generation context.

### Adaptive execution and evaluation

**20. Walk through a failed quiz.**

I grade against the saved key, save the event, group missed mapped questions by concept, and create a deterministic revision task. I generate focused revision, require learner completion, then generate a fresh retest. Passing sufficient coverage marks the task mastered; otherwise I reopen revision.

**21. What counts as passing a targeted retest?**

I require a score strictly above 85. For a concept-scoped task, every target concept needs at least two mapped questions above that threshold. For an unmapped topic fallback, I require at least two total questions and a score above 85.

**22. How do you calculate mastery?**

For classroom mastery, I deduplicate valid evidence and use the latest qualified assessment score. Concept mastery requires at least two mapped questions in the qualifying event. Personal topic progress separately averages completed sessions; I do not use the declared assessment weights in classroom mastery.

**23. Does high confidence require repeated assessments?**

Not in the current implementation. The minimum evidence constant is one, so one valid result can be labeled high confidence. I would align that label with a stronger evidence policy before describing it as statistically supported confidence.

**24. Why grade MCQs without an LLM?**

The saved quiz already has an exact answer key, so deterministic comparison is faster, cheaper, and reproducible. I use an LLM only when the answer is open-ended and needs interpretation against a rubric.

**25. How do you validate LLM grading?**

I validate scores against maximum marks, restrict concept keys to expected concepts, require concept percentages in range, and reject extra fields. That validates the output contract. I still need calibration against human grading to assess scoring quality.

**26. How do you prevent duplicate work?**

I use deterministic event/task identities, conditional completion updates, generation claims, and unfinished retest reuse. The persistence layer locks existing rows during updates. These controls reduce duplicates, but I do not claim exactly-once external inference across crashes and transaction failures.

**27. How does the workflow recover after generation fails?**

I record failure state and an error code on the task. A later request can retry, and the generation endpoints detect claims older than two minutes. Recovery is request-triggered; I have not implemented a durable worker or automatic recovery scheduler.

### Production engineering

**28. Do you stream tokens?**

I stream SSE progress stages and then the completed lesson. Provider calls currently return a full completion, so this improves progress visibility without providing token-by-token output or reducing model generation time.

**29. What are the main latency risks?**

Synchronous provider requests, OCR, bounded repair calls, and repeated full-lesson output dominate latency. Document refinement currently adds a redundant call. I have not measured production latency percentiles.

**30. How would you scale the AI workflow?**

I would move long generation into durable jobs, commit short-lived claim leases, enforce concurrency and token budgets, and store provider usage and latency. That would avoid tying request transactions and row locks to slow inference.

**31. How do you defend against prompt injection?**

My evaluator explicitly treats student text as untrusted, and my server enforces classroom permissions and concept scope independently. Most source fidelity still relies on prompts, so I would add clearer data boundaries, output grounding checks, and adversarial evaluation.

**32. What did your tests prove?**

The focused runs passed thirty-six tests covering deterministic grading, adaptive policies, mastery, evaluator contracts, and selected classroom revision/retest workflows. They did not prove live model correctness, provider availability, document OCR quality, or the full PostgreSQL workflow.

**33. What are your most important unfinished AI features?**

I have not implemented semantic retrieval, LLM tool calling, multi-agent collaboration, token streaming, or a production job system. My immediate priorities are reliable assessment artifacts, consistent provider routing, immutable quiz history, and measured generation/evaluation quality.

## 13. Source anchors for walkthroughs

Use these entry points when explaining the project live:

| Walkthrough | Entry points |
|---|---|
| One complete generated lesson | `backend/main.py:1741` → `backend/llm.py:349` → `backend/models.py:52` |
| Classroom-aware lesson | `backend/main.py:1890` → `719` / `733` → `backend/adaptive.py:13` → `backend/llm.py:349` |
| Uploaded document | `backend/main.py:1790` → `backend/document_processor/parser.py:180` → `service.py:27` → `chunker.py:8` / `51` |
| Adaptive revision cycle | `backend/main.py:2030` → `backend/assessment.py:10` → `backend/main.py:825` → `788` / `772` → `999` → `1014` |
| Mastery calculation | `backend/mastery.py:16` and `75`; path policy `backend/adaptive.py:13` |
| Written-answer evaluation | `backend/main.py:1471` → `backend/evaluation.py:38` → `21` → `backend/main.py:1307` |
| Curriculum human review | `backend/main.py:2413` → `backend/llm.py:449` → `backend/main.py:2430` → `700` |
| SSE lifecycle | `backend/main.py:1890` and `frontend/src/lib/api.ts:496` |
| Durable state | `backend/orm_models.py:303`, `340`, `351`; `backend/persistence.py:483` |
| Unintegrated tutor helper | `backend/llm.py:490` and request model `backend/models.py:208`; no application caller/route found |
