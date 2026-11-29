from typing import Any, TypedDict


class CurriculumAgentState(TypedDict, total=False):
    generation_job_id: str
    classroom_id: str
    curriculum_id: str | None
    faculty_id: str
    source_materials: list[dict[str, Any]]
    normalized_multimodal_context: str
    extracted_learning_objectives: list[str]
    prerequisite_concepts: list[str]
    execution_plan: list[dict[str, Any]]
    retrieved_context: list[dict[str, Any]]
    research_results: list[dict[str, Any]]
    generated_curriculum: dict[str, Any]
    module_video_candidates: list[dict[str, Any]]
    video_discovery_warnings: list[str]
    validated_videos: list[dict[str, Any]]
    curriculum_validation: dict[str, Any]
    video_validation: dict[str, Any]
    reflection_summary: dict[str, Any]
    revision_count: int
    tool_execution_history: list[dict[str, Any]]
    faculty_feedback: dict[str, Any]
    approval_status: str
    publication_status: str
    errors: list[dict[str, Any]]
    final_result: dict[str, Any]
