RUBRIC_VERSION = "curiosity-lesson-judge-1.0"

METRIC_RUBRICS = {
    "answer_relevance": {
        "label": "Answer relevance",
        "definition": "How directly the lesson addresses the learner's supplied topic, notes, and requested difficulty.",
        "anchors": {
            1: "Mostly unrelated or contradicts the requested task.",
            2: "Touches the topic but is substantially off-task or generic.",
            3: "Addresses the main topic with noticeable irrelevant or mismatched content.",
            4: "Clearly addresses the task with only minor drift.",
            5: "Precisely addresses the supplied topic and requested level throughout.",
        },
    },
    "faithfulness": {
        "label": "Faithfulness / groundedness",
        "definition": "Whether claims in the lesson are supported by the supplied input or explicit reference evidence; do not use outside knowledge as proof.",
        "anchors": {
            1: "Major claims conflict with or are unsupported by adequate supplied evidence.",
            2: "Several material claims are unsupported or distort the supplied evidence.",
            3: "Mixed grounding: some claims are supported, while important claims are unclear or weakly supported.",
            4: "Claims are well grounded with at most minor unsupported elaboration.",
            5: "Material claims are consistently traceable to the supplied evidence without distortion.",
        },
    },
    "factual_correctness": {
        "label": "Factual correctness",
        "definition": "Agreement with explicit, independently verified reference evidence only. If that evidence is absent or insufficient, score N/A.",
        "anchors": {
            1: "Multiple material claims conflict with verified references.",
            2: "At least one major claim conflicts with verified references.",
            3: "Material claims are mixed: some correct and some materially inaccurate against references.",
            4: "Claims agree with verified references apart from a minor error or omission.",
            5: "All assessable material claims agree with verified references.",
        },
    },
    "completeness": {
        "label": "Completeness",
        "definition": "Coverage of the requested teaching task, including useful explanation and the lesson components the input asks for or implies.",
        "anchors": {
            1: "Most requested elements are missing.",
            2: "Several important elements are missing or unusably thin.",
            3: "Core task is addressed, but one or more meaningful gaps remain.",
            4: "Nearly complete, with only a small omission.",
            5: "Complete for the request and difficulty without material gaps or padding.",
        },
    },
    "clarity_coherence": {
        "label": "Clarity and coherence",
        "definition": "Readability, organization, internal consistency, and logical flow of the generated lesson.",
        "anchors": {
            1: "Difficult to understand or internally incoherent.",
            2: "Frequent confusing, disjointed, or contradictory passages.",
            3: "Understandable overall but unevenly organized or noticeably unclear in places.",
            4: "Clear and coherent with minor roughness.",
            5: "Consistently clear, well organized, and logically connected.",
        },
    },
    "pedagogical_quality": {
        "label": "Task-specific pedagogical quality",
        "definition": "Educational usefulness of this product's lesson, explanation, flashcards, quiz, takeaways, and common-mistake components; assess alignment and usefulness, not truth beyond evidence.",
        "anchors": {
            1: "Components are unusable, misleadingly aligned, or do not support learning.",
            2: "Weak teaching value; major component or alignment problems.",
            3: "Some useful teaching elements, but practice, coverage, or component alignment is inconsistent.",
            4: "Useful lesson and practice with mostly good alignment and only minor weaknesses.",
            5: "Components reinforce the requested learning goals, offer useful practice, and fit the stated difficulty.",
        },
    },
}

METRIC_IDS = tuple(METRIC_RUBRICS)
PASS_THRESHOLD = 4


def rubric_for_prompt() -> dict:
    return {
        "version": RUBRIC_VERSION,
        "scale": "Integer 1-5, or null with an explanation when evidence is insufficient.",
        "metrics": METRIC_RUBRICS,
    }