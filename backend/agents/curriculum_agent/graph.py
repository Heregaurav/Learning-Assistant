from typing import Any
import json
from time import perf_counter

from langgraph.graph import END, START, StateGraph
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphInterrupt
from langgraph.types import interrupt
from langchain_core.messages import HumanMessage, SystemMessage
from openai import LengthFinishReasonError

try:
    from llm import LLMError
except ModuleNotFoundError:
    from backend.llm import LLMError
from .configuration import build_curriculum_agent_model
from .schemas.curriculum import CurriculumDraft
from .schemas.videos import VideoRelevanceReport, VideoSearchPlan
from .state import CurriculumAgentState
from .tools.youtube_search import (
    YouTubeDiscoveryError,
    discover_youtube_videos,
    require_youtube_api_key,
)


def _invoke_video_schema(schema, system_prompt: str, user_prompt: str, stage: str):
    try:
        result = build_curriculum_agent_model().with_structured_output(
            schema,
            method="json_mode",
        ).invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ])
    except LLMError:
        raise
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        if isinstance(exc, LengthFinishReasonError):
            code = "curriculum_agent_output_truncated"
            message = "The curriculum-agent response exceeded the model's output-token limit. Shorten the prompt or selected source material and try again."
        elif status_code in {401, 403}:
            code = "curriculum_agent_provider_auth_failed"
            message = "The curriculum-agent provider rejected the key or does not allow this model. Check that the key and API endpoint belong to the same provider."
        elif status_code == 404:
            code = "curriculum_agent_model_not_found"
            message = "The configured curriculum-agent model was not found at this API endpoint."
        elif status_code == 429:
            code = "curriculum_agent_rate_limited"
            message = "The curriculum-agent provider rate-limited the request or the account has insufficient quota."
        elif status_code == 400:
            code = "curriculum_agent_request_rejected"
            message = "The curriculum-agent provider rejected the request. Confirm that the selected model supports JSON mode."
        else:
            code = f"curriculum_agent_{stage}_failed"
            message = f"The curriculum-agent model could not {stage.replace('_', ' ')} ({type(exc).__name__}). Check provider availability and model configuration."
        raise LLMError(code, message) from exc

    if not isinstance(result, schema):
        raise LLMError(
            "curriculum_agent_invalid_output",
            f"The curriculum-agent model returned an invalid response while attempting to {stage.replace('_', ' ')}.",
        )
    return result


def input_validation_node(state: CurriculumAgentState) -> dict[str, Any]:
    prompt = str(state.get("normalized_multimodal_context") or "").strip()
    errors = list(state.get("errors") or [])
    if len(prompt) < 10:
        errors.append({"code": "empty_prompt", "message": "A course prompt is required."})
    return {"errors": errors, "revision_count": state.get("revision_count", 0), "approval_status": "pending"}


def multimodal_perception_node(state: CurriculumAgentState) -> dict[str, Any]:
    source_materials = state.get("source_materials") or []
    extracted = []
    for material in source_materials:
        text = str(material.get("text") or "").strip()
        if text:
            extracted.append(text[:12000])
    prompt = str(state.get("normalized_multimodal_context") or "").strip()
    context = "\n\n".join([prompt] + extracted)
    return {"normalized_multimodal_context": context[:30000], "tool_execution_history": list(state.get("tool_execution_history") or [])}


def context_retrieval_node(state: CurriculumAgentState) -> dict[str, Any]:
    source_materials = state.get("source_materials") or []
    retrieved = [
        {
            "title": str(item.get("title") or item.get("filename") or "Source material"),
            "filename": item.get("filename"),
            "text": str(item.get("text") or "")[:12000],
        }
        for item in source_materials
    ]
    return {"retrieved_context": retrieved}


def curriculum_planning_node(state: CurriculumAgentState) -> dict[str, Any]:
    plan = [
        {"step": "perceive", "status": "complete"},
        {"step": "retrieve_context", "status": "complete"},
        {"step": "generate_curriculum", "status": "pending"},
        {"step": "discover_videos", "status": "pending"},
        {"step": "validate", "status": "pending"},
        {"step": "faculty_review", "status": "pending"},
    ]
    objectives = [
        str(line).strip()
        for line in str(state.get("normalized_multimodal_context") or "").splitlines()
        if str(line).strip()
    ][:20]
    return {"execution_plan": plan, "extracted_learning_objectives": objectives}


def research_node(state: CurriculumAgentState) -> dict[str, Any]:
    return {"research_results": list(state.get("research_results") or [])}


def curriculum_generation_node(state: CurriculumAgentState) -> dict[str, Any]:
    if state.get("errors"):
        return {"generated_curriculum": {"modules": []}}
    try:
        structured = build_curriculum_agent_model().with_structured_output(
            CurriculumDraft,
            method="json_mode",
        )
        draft = structured.invoke(
            [
                SystemMessage(
                    content=(
                        "You are a curriculum designer. Return only valid JSON matching this schema. "
                        "Create a complete, ordered curriculum grounded in faculty instructions and "
                        "source material. Do not invent prerequisites or unrelated topics. Keep it concise: "
                        "use at most 12 modules, at most 4 topics per module, at most 3 learning objectives "
                        "and 4 concepts per topic, and one-sentence descriptions. Group related material "
                        "to preserve the main learning goals within those limits.\n"
                        f"Schema:\n{json.dumps(CurriculumDraft.model_json_schema())}"
                    )
                ),
                HumanMessage(content=state.get("normalized_multimodal_context") or ""),
            ]
        )
    except LLMError:
        raise
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        if isinstance(exc, LengthFinishReasonError):
            code = "curriculum_agent_output_truncated"
            message = "The curriculum-agent response exceeded the model's output-token limit. Shorten the prompt or selected source material and try again."
        elif status_code in {401, 403}:
            code = "curriculum_agent_provider_auth_failed"
            message = "The curriculum-agent provider rejected the key or does not allow this model. Check that the key and API endpoint belong to the same provider."
        elif status_code == 404:
            code = "curriculum_agent_model_not_found"
            message = "The configured curriculum-agent model was not found at this API endpoint."
        elif status_code == 429:
            code = "curriculum_agent_rate_limited"
            message = "The curriculum-agent provider rate-limited the request or the account has insufficient quota."
        elif status_code == 400:
            code = "curriculum_agent_request_rejected"
            message = "The curriculum-agent provider rejected the request. Confirm that the selected model supports JSON mode."
        else:
            code = "curriculum_agent_generation_failed"
            message = f"The curriculum-agent request failed ({type(exc).__name__}). Check provider availability and model configuration."
        raise LLMError(
            code,
            message,
        ) from exc
    if not isinstance(draft, CurriculumDraft):
        raise LLMError(
            "curriculum_agent_invalid_output",
            "The curriculum-agent model returned content that did not match the required curriculum schema.",
        )
    return {"generated_curriculum": draft.model_dump()}


def _module_video_search_query(module: dict[str, Any], suggested_query: str) -> str:
    topics = module.get("topics") or []
    anchors = [
        str(module.get("title") or "").strip()[:60],
        *[
            str(topic.get("title") or "").strip()[:60]
            for topic in topics[:4]
        ],
    ]
    normalized_query = " ".join(suggested_query.split()) or "tutorial"
    query_lower = normalized_query.casefold()
    missing_anchors = [
        anchor for anchor in dict.fromkeys(anchors)
        if anchor and anchor.casefold() not in query_lower
    ]
    return " ".join([*missing_anchors, normalized_query]).strip()[:300]


def _emit_activity(
    activity_sink,
    event_type: str,
    step_id: str,
    step_name: str,
    status: str,
    message: str,
    details: dict[str, Any] | None = None,
    duration_ms: int | None = None,
) -> None:
    if activity_sink is None:
        return
    activity_sink({
        "eventType": event_type,
        "stepId": step_id,
        "stepName": step_name,
        "status": status,
        "message": message,
        "details": details or {},
        "durationMs": duration_ms,
    })


def youtube_discovery_node(
    state: CurriculumAgentState,
    activity_sink=None,
) -> dict[str, Any]:
    modules = (state.get("generated_curriculum") or {}).get("modules") or []
    if not modules:
        raise LLMError("youtube_curriculum_missing", "The curriculum has no modules to search for YouTube videos.")
    warnings: list[str] = []
    try:
        require_youtube_api_key()
    except YouTubeDiscoveryError as exc:
        return {
            "module_video_candidates": [],
            "video_discovery_warnings": [str(exc)],
        }

    module_context = [
        {
            "module_index": index,
            "title": str(module.get("title") or ""),
            "description": str(module.get("description") or "")[:1000],
            "topics": [
                {
                    "title": str(topic.get("title") or ""),
                    "objectives": (topic.get("learningObjectives") or [])[:5],
                    "concepts": [
                        str(concept.get("name") or "")
                        for concept in (topic.get("concepts") or [])[:5]
                    ],
                }
                for topic in (module.get("topics") or [])[:10]
            ],
        }
        for index, module in enumerate(modules)
    ]
    queries_by_module: dict[int, str] = {}
    revision = int(state.get("revision_count") or 0)
    planning_started = perf_counter()
    _emit_activity(
        activity_sink,
        "step_started",
        f"video_search_planning_r{revision}",
        "Plan focused video searches",
        "running",
        "Preparing searches from module topics and learning objectives.",
    )
    try:
        search_plan = _invoke_video_schema(
            VideoSearchPlan,
            (
                "Create one focused YouTube search query for every curriculum module. "
                "Include the module title and distinctive subtopic titles. Prefer exact "
                "subtopic terms over broad subject words. Search for a video that teaches "
                "one or more of that module's subtopics, not a general course overview. "
                "Return search terms only; never invent video titles, URLs, or video IDs. "
                "Return JSON matching the provided schema.\n"
                f"Schema:\n{json.dumps(VideoSearchPlan.model_json_schema())}"
            ),
            json.dumps(module_context),
            "plan_youtube_searches",
        )
        for query in search_plan.queries:
            if 0 <= query.module_index < len(modules):
                queries_by_module.setdefault(query.module_index, query.query.strip())
    except LLMError as exc:
        warnings.append(
            "AI search planning was unavailable; using module subtopic titles instead. "
            f"{exc.message}"
        )
    _emit_activity(
        activity_sink,
        "step_completed",
        f"video_search_planning_r{revision}",
        "Plan focused video searches",
        "completed",
        f"Ready to search {len(modules)} modules.",
        {"module_count": len(modules), "module_queries_planned": len(queries_by_module)},
        int((perf_counter() - planning_started) * 1000),
    )

    missing_query_indices = [index for index in range(len(modules)) if not queries_by_module.get(index)]
    if missing_query_indices:
        warnings.append("Search queries were built from module and subtopic titles where the AI plan was missing.")

    search_candidates: list[dict[str, Any]] = []
    for module_index, module in enumerate(modules):
        query = _module_video_search_query(module, queries_by_module.get(module_index, ""))
        title = str(module.get("title") or f"Module {module_index + 1}")
        search_started = perf_counter()
        search_step_id = f"youtube_search_{module_index}_r{revision}"
        _emit_activity(
            activity_sink,
            "step_started",
            search_step_id,
            f"Search module {module_index + 1}",
            "running",
            f"Searching YouTube for module {module_index + 1} of {len(modules)}.",
            {"module_number": module_index + 1, "module_count": len(modules)},
        )
        try:
            results = discover_youtube_videos(query, max_results=3)
        except YouTubeDiscoveryError as exc:
            warnings.append(f"Video search could not continue for '{title}': {exc}")
            _emit_activity(
                activity_sink,
                "step_failed",
                search_step_id,
                f"Search module {module_index + 1}",
                "failed",
                "YouTube search failed for this module; curriculum generation will continue.",
                {"module_number": module_index + 1, "module_count": len(modules)},
                int((perf_counter() - search_started) * 1000),
            )
            break
        _emit_activity(
            activity_sink,
            "step_completed",
            search_step_id,
            f"Search module {module_index + 1}",
            "completed",
            (
                f"Found {len(results)} candidate video(s)."
                if results
                else "No videos were found for this module."
            ),
            {
                "module_number": module_index + 1,
                "module_count": len(modules),
                "candidate_count": len(results),
            },
            int((perf_counter() - search_started) * 1000),
        )
        if not results:
            warnings.append(f"No related YouTube videos were found for '{title}'.")
            continue
        for candidate in results:
            search_candidates.append({
                **candidate,
                "moduleIndex": module_index,
                "moduleTitle": str(module.get("title") or ""),
                "searchQuery": query,
            })

    if not search_candidates:
        return {
            "module_video_candidates": [],
            "video_discovery_warnings": warnings or ["No related YouTube videos were found."],
        }

    relevance_started = perf_counter()
    _emit_activity(
        activity_sink,
        "step_started",
        f"video_relevance_review_r{revision}",
        "Check video relevance",
        "running",
        f"Checking {len(search_candidates)} search results against module topics.",
        {"candidate_count": len(search_candidates)},
    )
    try:
        relevance_report = _invoke_video_schema(
            VideoRelevanceReport,
            (
                "Act as a conservative academic relevance filter. Mark a video relevant only "
                "when its title or description clearly shows that it teaches a specific subtopic "
                "or learning objective in its assigned module. A shared broad subject, the "
                "search query, channel reputation, or a loosely adjacent topic is not enough. "
                "When evidence is unclear, mark it irrelevant. Scores of 0.75 or higher require "
                "clear evidence in the title or description. Never invent or alter video IDs. "
                "Return JSON matching the provided schema.\n"
                f"Schema:\n{json.dumps(VideoRelevanceReport.model_json_schema())}"
            ),
            json.dumps({
                "modules": module_context,
                "videos": [
                    {
                        "module_index": candidate["moduleIndex"],
                        "module_title": candidate["moduleTitle"],
                        "video_id": candidate["video_id"],
                        "title": candidate["title"],
                        "channel_name": candidate["channel_name"],
                        "description": candidate["description"][:600],
                    }
                    for candidate in search_candidates
                ],
            }),
            "review_youtube_results",
        )
    except LLMError as exc:
        _emit_activity(
            activity_sink,
            "step_failed",
            f"video_relevance_review_r{revision}",
            "Check video relevance",
            "failed",
            "Video relevance could not be verified; no recommendations were added.",
            {"candidate_count": len(search_candidates)},
            int((perf_counter() - relevance_started) * 1000),
        )
        return {
            "module_video_candidates": [],
            "video_discovery_warnings": [
                *warnings,
                f"Video relevance review was unavailable; no videos were added. {exc.message}",
            ],
        }
    candidates_by_key = {
        (candidate["moduleIndex"], candidate["video_id"]): candidate
        for candidate in search_candidates
    }
    assessments_by_key = {}
    for assessment in relevance_report.assessments:
        key = (assessment.module_index, assessment.video_id)
        if key in candidates_by_key and assessment.relevant:
            current = assessments_by_key.get(key)
            if current is None or assessment.relevance_score > current.relevance_score:
                assessments_by_key[key] = assessment

    selected_candidates: list[dict[str, Any]] = []
    selected_video_ids: set[str] = set()
    for module_index, module in enumerate(modules):
        assessments = sorted(
            (
                assessment
                for (candidate_module_index, _), assessment in assessments_by_key.items()
                if candidate_module_index == module_index and assessment.relevance_score >= 0.75
            ),
            key=lambda assessment: assessment.relevance_score,
            reverse=True,
        )
        assessments = [
            assessment
            for assessment in assessments
            if assessment.video_id not in selected_video_ids
        ][:3]
        if not assessments:
            title = str(module.get("title") or f"Module {module_index + 1}")
            warnings.append(f"No sufficiently relevant video was found for '{title}'.")
            continue
        for assessment in assessments:
            selected_video_ids.add(assessment.video_id)
            selected_candidates.append({
                **candidates_by_key[(module_index, assessment.video_id)],
                "approvalStatus": "pending",
                "validationStatus": "llm_relevance_reviewed",
                "relevanceScore": assessment.relevance_score,
                "relevanceExplanation": assessment.explanation,
            })
    _emit_activity(
        activity_sink,
        "step_completed",
        f"video_relevance_review_r{revision}",
        "Check video relevance",
        "completed",
        f"Kept {len(selected_candidates)} relevant video(s).",
        {
            "candidate_count": len(search_candidates),
            "assessment_count": len(relevance_report.assessments),
            "recommended_count": len(selected_candidates),
        },
        int((perf_counter() - relevance_started) * 1000),
    )
    return {
        "module_video_candidates": selected_candidates,
        "video_discovery_warnings": warnings,
    }


def content_validation_node(state: CurriculumAgentState) -> dict[str, Any]:
    modules = (state.get("generated_curriculum") or {}).get("modules") or []
    issues = []
    if not modules:
        issues.append("No curriculum modules were generated.")
    for index, module in enumerate(modules):
        if not str(module.get("title") or "").strip():
            issues.append(f"Module {index + 1} has no title.")
        if not module.get("topics"):
            issues.append(f"Module {index + 1} has no topics.")
    result = {"status": "passed" if not issues else "failed", "issues": issues}
    return {"curriculum_validation": result}


def video_validation_node(state: CurriculumAgentState) -> dict[str, Any]:
    candidates = state.get("module_video_candidates") or []
    warnings = list(state.get("video_discovery_warnings") or [])
    validated = []
    seen: set[str] = set()
    for candidate in candidates:
        url = str(candidate.get("video_url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        if "youtube.com/watch?v=" not in url and "youtu.be/" not in url:
            warnings.append(f"Skipped invalid video URL for {candidate.get('title', 'recommendation')}.")
            continue
        validated.append(candidate)
    if not validated and not warnings:
        warnings.append("No related videos were found; the curriculum can still be published.")
    result = {
        "status": "passed" if validated else "skipped",
        "issues": [],
        "warnings": warnings,
    }
    return {"validated_videos": validated, "video_validation": result}


def reflection_node(state: CurriculumAgentState) -> dict[str, Any]:
    issues = list((state.get("curriculum_validation") or {}).get("issues") or [])
    issues.extend(list((state.get("video_validation") or {}).get("issues") or []))
    revision_count = int(state.get("revision_count") or 0)
    needs_revision = bool(issues) and revision_count < 1
    result = {
        "status": "needs_revision" if needs_revision else "approved",
        "issues": issues,
        "recommended_actions": ["Regenerate affected modules"] if needs_revision else [],
    }
    return {
        "reflection_summary": result,
        "revision_count": revision_count + (1 if needs_revision else 0),
    }


def faculty_review_node(state: CurriculumAgentState) -> dict[str, Any]:
    review = interrupt({
        "type": "faculty_review",
        "job_id": state.get("generation_job_id"),
        "curriculum": state.get("generated_curriculum"),
        "videos": state.get("validated_videos") or [],
    })
    if isinstance(review, dict):
        return {"faculty_feedback": review, "approval_status": str(review.get("action") or "pending")}
    return {"faculty_feedback": {}, "approval_status": "pending"}


def publication_node(state: CurriculumAgentState) -> dict[str, Any]:
    if state.get("approval_status") != "approve":
        return {"publication_status": "rejected" if state.get("approval_status") == "reject" else "not_published"}
    return {
        "publication_status": "published",
        "final_result": {
            "curriculum": state.get("generated_curriculum"),
            "videos": state.get("validated_videos") or [],
        },
    }


def completion_node(state: CurriculumAgentState) -> dict[str, Any]:
    return {"final_result": state.get("final_result") or {"curriculum": state.get("generated_curriculum"), "videos": []}}


def failure_node(state: CurriculumAgentState) -> dict[str, Any]:
    return {"publication_status": "failed", "final_result": {"errors": state.get("errors") or []}}


def _node_activity_details(
    node_name: str,
    state: CurriculumAgentState,
    result: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    combined = {**state, **result}
    if node_name == "input_validation":
        errors = combined.get("errors") or []
        return (
            "Request checks finished." if not errors else "The request did not pass validation.",
            {"issue_count": len(errors), "passed": not errors},
        )
    if node_name == "multimodal_perception":
        return "Course inputs were prepared for analysis.", {
            "source_document_count": len(state.get("source_materials") or []),
        }
    if node_name == "context_retrieval":
        return "Selected source materials were organized.", {
            "source_document_count": len(combined.get("retrieved_context") or []),
        }
    if node_name == "curriculum_planning":
        return "Learning objectives and workflow steps were identified.", {
            "objective_count": len(combined.get("extracted_learning_objectives") or []),
            "plan_step_count": len(combined.get("execution_plan") or []),
        }
    if node_name == "curriculum":
        modules = (combined.get("generated_curriculum") or {}).get("modules") or []
        topics = [topic for module in modules for topic in module.get("topics") or []]
        return "Curriculum modules were generated.", {
            "module_count": len(modules),
            "topic_count": len(topics),
            "objective_count": sum(len(topic.get("learningObjectives") or []) for topic in topics),
        }
    if node_name == "youtube":
        return "Video discovery finished.", {
            "video_count": len(combined.get("module_video_candidates") or []),
            "warning_count": len(combined.get("video_discovery_warnings") or []),
        }
    if node_name == "content_validation":
        validation = combined.get("curriculum_validation") or {}
        return "Curriculum completeness checks finished.", {
            "issue_count": len(validation.get("issues") or []),
            "passed": validation.get("status") == "passed",
        }
    if node_name == "video_validation":
        validation = combined.get("video_validation") or {}
        return "Available video recommendations were checked.", {
            "video_count": len(combined.get("validated_videos") or []),
            "warning_count": len(validation.get("warnings") or []),
        }
    if node_name == "reflection":
        reflection = combined.get("reflection_summary") or {}
        return "Generation checks were reviewed.", {
            "issue_count": len(reflection.get("issues") or []),
            "status": reflection.get("status", "unknown"),
        }
    if node_name == "publication":
        return "Faculty decision was applied.", {
            "publication_status": combined.get("publication_status", "not_published"),
        }
    if node_name == "completion":
        curriculum = (combined.get("final_result") or {}).get("curriculum") or {}
        modules = curriculum.get("modules") or []
        return "The agent run reached its final state.", {
            "module_count": len(modules),
            "video_count": len((combined.get("final_result") or {}).get("videos") or []),
        }
    return "The workflow step finished.", {}


def _instrument_node(node_name: str, node, activity_sink):
    activity_labels = {
        "input_validation": ("Validate request", "Checking the curriculum-generation request."),
        "multimodal_perception": ("Analyze course inputs", "Preparing the request and uploaded materials for analysis."),
        "context_retrieval": ("Organize source materials", "Preparing selected materials as curriculum context."),
        "curriculum_planning": ("Identify learning objectives", "Identifying objectives and preparing the generation workflow."),
        "curriculum": ("Generate curriculum modules", "Creating modules grounded in the supplied course materials."),
        "youtube": ("Find module videos", "Searching for module-specific lectures and checking relevance."),
        "content_validation": ("Check curriculum completeness", "Checking that generated modules and topics are complete."),
        "video_validation": ("Validate video recommendations", "Checking available video links; videos are optional."),
        "reflection": ("Review generation checks", "Reviewing validation outcomes before faculty review."),
        "faculty_review": ("Faculty review", "Waiting for faculty to review the generated curriculum."),
        "publication": ("Apply faculty decision", "Applying the faculty approval decision."),
        "completion": ("Finalize agent run", "Saving the final curriculum-agent state."),
        "failure": ("Stop generation", "The curriculum workflow could not continue."),
    }

    def instrumented(state: CurriculumAgentState):
        if node_name == "youtube":
            bound_node = lambda current_state: node(current_state, activity_sink)
        else:
            bound_node = node
        revision = int(state.get("revision_count") or 0)
        step_id = f"{node_name}_r{revision}"
        step_name, start_message = activity_labels[node_name]
        started = perf_counter()
        activity_sink({
            "eventType": "step_started",
            "stepId": step_id,
            "stepName": step_name,
            "status": "running",
            "message": start_message,
        })
        try:
            result = bound_node(state)
        except GraphInterrupt:
            activity_sink({
                "eventType": "approval_required",
                "stepId": step_id,
                "stepName": step_name,
                "status": "waiting_approval",
                "message": "The generated curriculum is ready for faculty review.",
                "details": {
                    "module_count": len((state.get("generated_curriculum") or {}).get("modules") or []),
                    "video_count": len(state.get("validated_videos") or []),
                },
                "durationMs": int((perf_counter() - started) * 1000),
            })
            raise
        except Exception:
            activity_sink({
                "eventType": "step_failed",
                "stepId": step_id,
                "stepName": step_name,
                "status": "failed",
                "message": "This workflow step could not be completed.",
                "durationMs": int((perf_counter() - started) * 1000),
            })
            raise

        message, details = _node_activity_details(node_name, state, result)
        activity_sink({
            "eventType": "step_completed",
            "stepId": step_id,
            "stepName": step_name,
            "status": "completed",
            "message": message,
            "details": details,
            "durationMs": int((perf_counter() - started) * 1000),
        })
        return result

    return instrumented


def route_after_validation(state: CurriculumAgentState) -> str:
    if state.get("errors"):
        return "failure"
    if (state.get("reflection_summary") or {}).get("status") == "needs_revision":
        if int(state.get("revision_count") or 0) < 2:
            return "curriculum"
    return "faculty_review"


def route_after_review(state: CurriculumAgentState) -> str:
    action = state.get("approval_status")
    if action in {"approve", "reject"}:
        return "publication"
    if action == "request_changes":
        return "curriculum"
    return "faculty_review"


def build_curriculum_graph(checkpointer=None, activity_sink=None):
    graph = StateGraph(CurriculumAgentState)
    nodes = {
        "input_validation": input_validation_node,
        "multimodal_perception": multimodal_perception_node,
        "context_retrieval": context_retrieval_node,
        "curriculum_planning": curriculum_planning_node,
        "research": research_node,
        "curriculum": curriculum_generation_node,
        "youtube": youtube_discovery_node,
        "content_validation": content_validation_node,
        "video_validation": video_validation_node,
        "reflection": reflection_node,
        "faculty_review": faculty_review_node,
        "publication": publication_node,
        "completion": completion_node,
        "failure": failure_node,
    }
    for node_name, node in nodes.items():
        graph.add_node(
            node_name,
            _instrument_node(node_name, node, activity_sink)
            if activity_sink is not None and node_name != "research"
            else node,
        )

    graph.add_edge(START, "input_validation")
    graph.add_edge("input_validation", "multimodal_perception")
    graph.add_edge("multimodal_perception", "context_retrieval")
    graph.add_edge("context_retrieval", "curriculum_planning")
    graph.add_edge("curriculum_planning", "research")
    graph.add_edge("research", "curriculum")
    graph.add_edge("curriculum", "youtube")
    graph.add_edge("youtube", "content_validation")
    graph.add_edge("content_validation", "video_validation")
    graph.add_edge("video_validation", "reflection")
    graph.add_conditional_edges(
        "reflection",
        route_after_validation,
        {"curriculum": "curriculum", "faculty_review": "faculty_review", "failure": "failure"},
    )
    graph.add_conditional_edges(
        "faculty_review",
        route_after_review,
        {"curriculum": "curriculum", "publication": "publication", "faculty_review": "faculty_review"},
    )
    graph.add_edge("publication", "completion")
    graph.add_edge("completion", END)
    graph.add_edge("failure", END)
    return graph.compile(checkpointer=checkpointer or MemorySaver())
