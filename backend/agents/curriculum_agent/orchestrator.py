import os
import uuid
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
from typing import Any
from time import perf_counter

from langgraph.types import Command

_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="curriculum-agent")

try:
    from database import current_session, session_scope
    from persistence import db
    from document_processor.service import DocumentProcessingService
    from document_processor.parser import UnsupportedDocumentError
    from llm import LLMError
except ModuleNotFoundError:
    from backend.database import current_session, session_scope
    from backend.persistence import db
    from backend.document_processor.service import DocumentProcessingService
    from backend.document_processor.parser import UnsupportedDocumentError
    from backend.llm import LLMError
from .activity import (
    CurriculumActivityReporter,
    clear_activity_events,
    get_activity_events,
)
from .graph import build_curriculum_graph

logger = logging.getLogger(__name__)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CurriculumAgentOrchestrator:
    @contextmanager
    def _graph(self, activity_sink=None):
        database_url = os.getenv("DATABASE_URL", "").strip()
        if not database_url:
            raise LLMError(
                "database_unavailable",
                "Set DATABASE_URL to enable persistent curriculum-agent execution.",
            )
        dsn = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
        from langgraph.checkpoint.postgres import PostgresSaver

        with PostgresSaver.from_conn_string(dsn) as checkpointer:
            checkpointer.setup()
            yield build_curriculum_graph(checkpointer, activity_sink)

    def _step(self, job_id: str, step_type: str, input_metadata: dict, status: str = "running"):
        step_id = f"astep_{uuid.uuid4().hex[:12]}"
        record = {
            "_id": step_id,
            "generationJobId": job_id,
            "stepType": step_type,
            "toolName": step_type,
            "inputMetadata": input_metadata,
            "outputMetadata": None,
            "executionStatus": status,
            "retryCount": 0,
            "errorMessage": None,
            "startedAt": now_iso(),
            "completedAt": now_iso() if status != "running" else None,
        }
        db.agent_execution_steps.insert_one(record)
        return step_id

    def _complete_step(self, step_id: str, output_metadata: dict, status: str = "completed"):
        db.agent_execution_steps.update_one(
            {"_id": step_id},
            {"$set": {
                "outputMetadata": output_metadata,
                "executionStatus": status,
                "completedAt": now_iso(),
            }},
        )

    def _read_source_materials(self, classroom_id: str, material_ids: list[str]) -> list[dict]:
        sources = []
        for material_id in material_ids:
            material = db.classroom_materials.find_one({
                "_id": material_id,
                "classroomId": classroom_id,
            })
            if not material:
                raise LLMError(
                    "agent_source_not_found",
                    "One of the selected source materials is not available in this classroom.",
                )
            source = {
                "materialId": material_id,
                "title": material.get("title") or material.get("filename") or "Source material",
                "filename": material.get("filename"),
                "text": "",
                "metadata": {},
            }
            storage_path = material.get("storagePath")
            if not storage_path:
                raise LLMError(
                    "agent_source_unavailable",
                    f"Source material {source['title']} has no stored file.",
                )
            path = Path(storage_path)
            try:
                content = path.read_bytes()
                parsed = DocumentProcessingService.process_uploaded_document(
                    filename=material.get("filename") or path.name,
                    content_type=material.get("fileType") or "application/octet-stream",
                    file_bytes=content,
                    source_name=material.get("filename") or path.name,
                )
                source["text"] = DocumentProcessingService.build_context_for_llm(parsed, max_words=12000)
                source["metadata"] = DocumentProcessingService.document_metadata(parsed)
            except (FileNotFoundError, UnsupportedDocumentError, ValueError) as exc:
                raise LLMError(
                    "agent_source_processing_failed",
                    f"Could not process {source['title']}. This agent currently accepts PDF, DOCX, PPTX, TXT, and Markdown files.",
                ) from exc
            sources.append(source)
        return sources

    def start(
        self,
        classroom_id: str,
        faculty_id: str,
        prompt: str,
        material_ids: list[str],
        background: bool = False,
    ) -> dict:
        job_id = f"agent_{uuid.uuid4().hex[:16]}"
        now = now_iso()
        job = {
            "_id": job_id,
            "classroomId": classroom_id,
            "curriculumId": None,
            "createdBy": faculty_id,
            "status": "queued" if background else "running",
            "currentStage": "queued" if background else "input_validation",
            "inputMetadata": {
                "promptLength": len(prompt),
                "model": os.getenv("CURRICULUM_AGENT_MODEL", "gpt-4.1-mini"),
                "sourceMaterialIds": material_ids,
            },
            "executionPlan": [],
            "executionState": {},
            "generatedOutput": None,
            "validationResult": None,
            "errorDetails": None,
            "createdAt": now,
            "updatedAt": now,
            "completedAt": None,
        }
        db.agent_generation_jobs.insert_one(job)
        reporter = CurriculumActivityReporter(job_id, classroom_id, faculty_id)
        if background:
            reporter({
                "eventType": "execution_queued",
                "stepId": "execution",
                "stepName": "Curiosity AI",
                "status": "queued",
                "message": "Curriculum generation is queued.",
            })
            current_session().commit()
            _executor.submit(
                self._run_generation_background,
                classroom_id,
                faculty_id,
                prompt,
                material_ids,
                job_id,
            )
            return self.get_job(classroom_id, job_id)
        step_id = self._step(job_id, "langgraph_generation", {"promptLength": len(prompt)})
        reporter({
            "eventType": "execution_started",
            "stepId": "execution",
            "stepName": "Curiosity AI",
            "status": "running",
            "message": "Curriculum generation has started.",
        })
        return self._run_generation(
            classroom_id,
            faculty_id,
            prompt,
            material_ids,
            job_id,
            step_id,
            reporter,
        )

    def _run_generation_background(
        self,
        classroom_id: str,
        faculty_id: str,
        prompt: str,
        material_ids: list[str],
        job_id: str,
    ) -> None:
        with session_scope():
            step_id = None
            reporter = None
            try:
                step_id = self._step(job_id, "langgraph_generation", {"promptLength": len(prompt)})
                reporter = CurriculumActivityReporter(job_id, classroom_id, faculty_id)
                db.agent_generation_jobs.update_one(
                    {"_id": job_id},
                    {"$set": {"status": "running", "currentStage": "input_validation", "updatedAt": now_iso()}},
                )
                reporter({
                    "eventType": "execution_started",
                    "stepId": "execution",
                    "stepName": "Curiosity AI",
                    "status": "running",
                    "message": "Curriculum generation has started.",
                })
                self._run_generation(
                    classroom_id,
                    faculty_id,
                    prompt,
                    material_ids,
                    job_id,
                    step_id,
                    reporter,
                )
            except Exception as exc:
                error = {
                    "code": getattr(exc, "code", "agent_failed"),
                    "message": str(getattr(exc, "message", exc)),
                }
                db.agent_generation_jobs.update_one(
                    {"_id": job_id},
                    {"$set": {
                        "status": "failed",
                        "currentStage": "failure",
                        "errorDetails": error,
                        "updatedAt": now_iso(),
                        "completedAt": now_iso(),
                    }},
                )
                if step_id:
                    db.agent_execution_steps.update_one(
                        {"_id": step_id},
                        {"$set": {"executionStatus": "failed", "errorMessage": error["message"], "completedAt": now_iso()}},
                    )
                if reporter:
                    try:
                        reporter({
                            "eventType": "execution_failed",
                            "stepId": "execution",
                            "stepName": "Curiosity AI",
                            "status": "failed",
                            "message": "The curriculum workflow could not start.",
                        })
                    except Exception:
                        logger.exception("Could not persist curriculum-agent setup failure activity.")
                logger.exception("Curriculum-agent background execution failed during setup.")

    def _run_generation(
        self,
        classroom_id: str,
        faculty_id: str,
        prompt: str,
        material_ids: list[str],
        job_id: str,
        step_id: str,
        reporter: CurriculumActivityReporter,
    ):
        try:
            if material_ids:
                document_started = perf_counter()
                reporter({
                    "eventType": "step_started",
                    "stepId": "source_documents",
                    "stepName": "Read uploaded documents",
                    "status": "running",
                    "message": "Extracting curriculum context from the selected source documents.",
                    "details": {"document_count": len(material_ids)},
                })
            try:
                source_materials = self._read_source_materials(classroom_id, material_ids)
            except Exception:
                if material_ids:
                    reporter({
                        "eventType": "step_failed",
                        "stepId": "source_documents",
                        "stepName": "Read uploaded documents",
                        "status": "failed",
                        "message": "The selected source documents could not be processed.",
                        "details": {"document_count": len(material_ids)},
                        "durationMs": int((perf_counter() - document_started) * 1000),
                    })
                raise
            if material_ids:
                extensions = sorted({
                    str((source.get("metadata") or {}).get("extension") or "").lower()
                    for source in source_materials
                    if (source.get("metadata") or {}).get("extension")
                })
                reporter({
                    "eventType": "step_completed",
                    "stepId": "source_documents",
                    "stepName": "Read uploaded documents",
                    "status": "completed",
                    "message": "Uploaded documents were processed.",
                    "details": {
                        "document_count": len(source_materials),
                        "file_types": extensions,
                    },
                    "durationMs": int((perf_counter() - document_started) * 1000),
                })
            db.agent_generation_jobs.update_one(
                {"_id": job_id},
                {"$set": {"currentStage": "multimodal_perception", "updatedAt": now_iso()}},
            )
            state = {
                "generation_job_id": job_id,
                "classroom_id": classroom_id,
                "faculty_id": faculty_id,
                "source_materials": source_materials,
                "normalized_multimodal_context": prompt,
                "revision_count": 0,
                "tool_execution_history": [],
            }
            with self._graph(reporter) as graph:
                result = graph.invoke(state, {"configurable": {"thread_id": job_id}})
            interrupts = getattr(result, "get", lambda *_: None)("__interrupt__", None)
            if interrupts:
                status = "review_required"
            elif result.get("publication_status") == "failed":
                status = "failed"
            elif result.get("publication_status") in {"published", "rejected", "not_published"}:
                status = "completed"
            else:
                status = "review_required"
            output = {
                "curriculum": result.get("generated_curriculum") or {"modules": []},
                "videos": result.get("validated_videos") or [],
                "reflection": result.get("reflection_summary") or {},
            }
            db.agent_generation_jobs.update_one(
                {"_id": job_id},
                {"$set": {
                    "status": status,
                    "currentStage": "faculty_review" if status == "review_required" else "completion",
                    "executionPlan": result.get("execution_plan") or [],
                    "executionState": {
                        "approvalStatus": result.get("approval_status"),
                        "publicationStatus": result.get("publication_status"),
                    },
                    "generatedOutput": output,
                    "validationResult": {
                        "curriculum": result.get("curriculum_validation"),
                        "video": result.get("video_validation"),
                    },
                    "updatedAt": now_iso(),
                    "completedAt": None if status == "review_required" else now_iso(),
                }},
            )
            self._save_video_drafts(job_id, classroom_id, faculty_id, output["curriculum"], output["videos"])
            self._complete_step(step_id, {"status": status, "moduleCount": len(output["curriculum"].get("modules", []))})
            if status == "failed":
                reporter({
                    "eventType": "execution_failed",
                    "stepId": "execution",
                    "stepName": "Curiosity AI",
                    "status": "failed",
                    "message": "The curriculum workflow could not complete its validation.",
                })
            elif status == "completed":
                reporter({
                    "eventType": "execution_completed",
                    "stepId": "execution",
                    "stepName": "Curiosity AI",
                    "status": "completed",
                    "message": "Curriculum generation completed.",
                })
            return self.get_job(classroom_id, job_id)
        except (LLMError, Exception) as exc:
            error = {
                "code": getattr(exc, "code", "agent_failed"),
                "message": str(getattr(exc, "message", exc)),
            }
            db.agent_generation_jobs.update_one(
                {"_id": job_id},
                {"$set": {
                    "status": "failed",
                    "currentStage": "failure",
                    "errorDetails": error,
                    "updatedAt": now_iso(),
                    "completedAt": now_iso(),
                }},
            )
            db.agent_execution_steps.update_one(
                {"_id": step_id},
                {"$set": {"executionStatus": "failed", "errorMessage": str(exc), "completedAt": now_iso()}},
            )
            reporter({
                "eventType": "execution_failed",
                "stepId": "execution",
                "stepName": "Curiosity AI",
                "status": "failed",
                "message": "The curriculum workflow could not be completed. Review the error and try again.",
                "details": {"error_code": error["code"]},
            })
            return self.get_job(classroom_id, job_id)

    def _save_video_drafts(self, job_id: str, classroom_id: str, faculty_id: str, curriculum: dict, videos: list[dict]):
        modules = curriculum.get("modules") or []
        for candidate in videos:
            module_index = int(candidate.get("moduleIndex") or 0)
            module_title = candidate.get("moduleTitle") or ""
            module = modules[module_index] if 0 <= module_index < len(modules) else None
            module_id = module.get("_id") if isinstance(module, dict) else None
            if not module_id:
                module_id = f"draft_module_{module_index}_{module_title[:30]}"
            video_url = candidate.get("video_url")
            if not video_url:
                continue
            existing = db.agent_video_references.find_one({
                "classroomId": classroom_id,
                "moduleId": module_id,
                "videoUrl": video_url,
                "generationJobId": job_id,
            })
            if existing:
                continue
            now = now_iso()
            db.agent_video_references.insert_one({
                "_id": f"avideo_{uuid.uuid4().hex[:12]}",
                "classroomId": classroom_id,
                "curriculumId": None,
                "moduleId": module_id,
                "videoId": candidate.get("video_id"),
                "videoUrl": video_url,
                "title": candidate.get("title") or "",
                "channelName": candidate.get("channel_name"),
                "thumbnailUrl": candidate.get("thumbnail_url"),
                "duration": None,
                "description": candidate.get("description"),
                "sourceType": "AI_RECOMMENDED",
                "discoveryMetadata": {
                    "moduleIndex": module_index,
                    "moduleTitle": module_title,
                    "searchQuery": candidate.get("searchQuery"),
                    "relevanceExplanation": candidate.get("relevanceExplanation"),
                },
                "relevanceScore": candidate.get("relevanceScore"),
                "validationStatus": "metadata_only",
                "approvalStatus": "pending",
                "publicationStatus": "draft",
                "createdBy": faculty_id,
                "generationJobId": job_id,
                "publishedAt": None,
                "createdAt": now,
                "updatedAt": now,
            })

    def get_job(self, classroom_id: str, job_id: str) -> dict:
        job = db.agent_generation_jobs.find_one({"_id": job_id, "classroomId": classroom_id})
        if not job:
            return {"id": job_id, "status": "not_found"}
        job = dict(job)
        job["id"] = job.pop("_id")
        job["videos"] = list(db.agent_video_references.find({"generationJobId": job_id, "classroomId": classroom_id}))
        for video in job["videos"]:
            video["id"] = video.pop("_id", None)
        job["steps"] = list(db.agent_execution_steps.find({"generationJobId": job_id}))
        for step in job["steps"]:
            step["id"] = step.pop("_id", None)
        status = job.get("status")
        if status in {"queued", "running", "changes_requested", "publishing"}:
            job["activityEvents"] = get_activity_events(job_id)
        else:
            clear_activity_events(
                job_id,
                preserve_sequence=status == "review_required",
            )
            job["activityEvents"] = []
        return job

    def get_latest_job(self, classroom_id: str) -> dict:
        job = db.agent_generation_jobs.find_one(
            {"classroomId": classroom_id},
            sort=[("createdAt", -1)],
        )
        if not job:
            return {"status": "not_found"}
        return self.get_job(classroom_id, job["_id"])

    def delete_draft(self, classroom_id: str, job_id: str, faculty_id: str) -> dict:
        job = db.agent_generation_jobs.find_one({
            "_id": job_id,
            "classroomId": classroom_id,
            "createdBy": faculty_id,
        })
        if not job:
            return {"status": "not_found"}
        if job.get("status") != "review_required":
            return {"status": "not_deletable"}
        if db.agent_video_references.find_one({
            "generationJobId": job_id,
            "classroomId": classroom_id,
            "publicationStatus": "published",
        }):
            return {"status": "not_deletable"}

        query = {
            "_id": job_id,
            "classroomId": classroom_id,
            "createdBy": faculty_id,
            "status": "review_required",
        }
        deleted = db.agent_generation_jobs.delete_one(query)
        if not deleted.deleted_count:
            job = db.agent_generation_jobs.find_one({
                "_id": job_id,
                "classroomId": classroom_id,
                "createdBy": faculty_id,
            })
            return {"status": "not_found" if not job else "not_deletable"}

        db.agent_video_references.delete_many({
            "generationJobId": job_id,
            "classroomId": classroom_id,
            "publicationStatus": "draft",
        })
        db.agent_execution_steps.delete_many({"generationJobId": job_id})
        clear_activity_events(job_id)
        return {"status": "deleted", "id": job_id}

    def get_activity_batch(
        self,
        classroom_id: str,
        job_id: str,
        after_sequence: int,
        limit: int = 100,
    ) -> dict[str, Any] | None:
        job = db.agent_generation_jobs.find_one({
            "_id": job_id,
            "classroomId": classroom_id,
        })
        if not job:
            return None
        status = job.get("status", "running")
        terminal = status in {
            "review_required",
            "completed",
            "published",
            "rejected",
            "failed",
            "changes_requested",
        }
        return {
            "status": status,
            "events": get_activity_events(job_id, after_sequence, None if terminal else limit),
        }

    @staticmethod
    def clear_activity(job_id: str, preserve_sequence: bool = False) -> None:
        clear_activity_events(job_id, preserve_sequence)

    def review(self, classroom_id: str, job_id: str, faculty_id: str, action: str, feedback: str, modules: list[dict] | None, video_decisions: list[dict]) -> dict:
        job = db.agent_generation_jobs.find_one({"_id": job_id, "classroomId": classroom_id, "createdBy": faculty_id})
        if not job:
            return {"status": "not_found"}
        if action not in {"approve", "reject", "request_changes"}:
            return {"status": "invalid_action"}
        reporter = CurriculumActivityReporter(job_id, classroom_id, faculty_id)
        reporter({
            "eventType": "approval_submitted",
            "stepId": "faculty_review",
            "stepName": "Faculty review",
            "status": "rejected" if action == "reject" else "completed",
            "message": {
                "approve": "Faculty review is complete. Publication is starting.",
                "reject": "Faculty rejected the curriculum draft.",
                "request_changes": "Faculty review is complete. The agent is updating the draft.",
            }[action],
            "details": {"action": action},
        })

        generated = dict(job.get("generatedOutput") or {})
        curriculum = generated.get("curriculum") or {"modules": []}
        if modules is not None:
            curriculum = {"modules": modules}
            generated["curriculum"] = curriculum

        for decision in video_decisions:
            video_updates = {
                "approvalStatus": "approved" if decision["approved"] else "rejected",
                "updatedAt": now_iso(),
            }
            decision_title = str(decision.get("title") or "").strip()
            if decision_title:
                video_updates["title"] = decision_title
            db.agent_video_references.update_one(
                {"generationJobId": job_id, "classroomId": classroom_id, "videoUrl": decision["videoUrl"]},
                {"$set": video_updates},
            )

        db.agent_generation_jobs.update_one(
            {"_id": job_id},
            {"$set": {
                "status": "publishing" if action == "approve" else ("changes_requested" if action == "request_changes" else "rejected"),
                "currentStage": "publication" if action == "approve" else "faculty_review",
                "generatedOutput": generated,
                "executionState": {"facultyAction": action, "feedback": feedback},
                "updatedAt": now_iso(),
            }},
        )

        with self._graph(reporter) as graph:
            graph_result = graph.invoke(
                Command(resume={"action": action, "feedback": feedback, "modules": modules, "videoDecisions": video_decisions}),
                {"configurable": {"thread_id": job_id}},
            )
            if action == "approve" and graph_result.get("publication_status") != "published":
                raise LLMError(
                    "curriculum_agent_resume_failed",
                    "The paused curriculum graph did not reach publication after approval.",
                )

        if action == "approve":
            self._publish(classroom_id, job_id, faculty_id, curriculum)
            db.agent_generation_jobs.update_one(
                {"_id": job_id},
                {"$set": {
                    "status": "published",
                    "currentStage": "completion",
                    "completedAt": now_iso(),
                    "updatedAt": now_iso(),
                    "executionState": {"approvalStatus": "approved", "publicationStatus": "published"},
                }},
            )
            reporter({
                "eventType": "execution_completed",
                "stepId": "execution",
                "stepName": "Curiosity AI",
                "status": "completed",
                "message": "The approved curriculum was published.",
            })
        elif action == "reject":
            reporter({
                "eventType": "execution_rejected",
                "stepId": "execution",
                "stepName": "Curiosity AI",
                "status": "rejected",
                "message": "The curriculum draft was rejected.",
            })
        elif getattr(graph_result, "get", lambda *_: None)("__interrupt__", None):
            output = {
                "curriculum": graph_result.get("generated_curriculum") or {"modules": []},
                "videos": graph_result.get("validated_videos") or [],
                "reflection": graph_result.get("reflection_summary") or {},
            }
            db.agent_generation_jobs.update_one(
                {"_id": job_id},
                {"$set": {
                    "status": "review_required",
                    "currentStage": "faculty_review",
                    "generatedOutput": output,
                    "executionPlan": graph_result.get("execution_plan") or [],
                    "validationResult": {
                        "curriculum": graph_result.get("curriculum_validation"),
                        "video": graph_result.get("video_validation"),
                    },
                    "updatedAt": now_iso(),
                }},
            )
            self._save_video_drafts(job_id, classroom_id, faculty_id, output["curriculum"], output["videos"])
        return self.get_job(classroom_id, job_id)

    def _publish(self, classroom_id: str, job_id: str, faculty_id: str, curriculum: dict):
        existing_modules = list(db.classroom_modules.find({"classroomId": classroom_id}))
        existing_modules.sort(key=lambda module: module.get("position", 0))
        modules_by_title = {
            str(module.get("title") or "").strip().casefold(): module
            for module in existing_modules
            if str(module.get("title") or "").strip()
        }
        module_ids_by_index: dict[int, str] = {}
        module_position = max((module.get("position", -1) for module in existing_modules), default=-1) + 1

        for module_index, draft_module in enumerate(curriculum.get("modules") or []):
            title = str(draft_module.get("title") or "").strip()
            if not title:
                continue
            module = modules_by_title.get(title.casefold())
            if module is None:
                module_id = f"module_{uuid.uuid4().hex[:12]}"
                module = {
                    "_id": module_id,
                    "classroomId": classroom_id,
                    "title": title,
                    "description": str(draft_module.get("description") or "").strip(),
                    "position": module_position,
                    "createdAt": now_iso(),
                    "updatedAt": now_iso(),
                }
                db.classroom_modules.insert_one(module)
                modules_by_title[title.casefold()] = module
                module_position += 1
            module_id = str(module["_id"])
            module_ids_by_index[module_index] = module_id

            existing_topics = list(db.classroom_curriculum_topics.find({
                "classroomId": classroom_id,
                "moduleId": module_id,
            }))
            topics_by_title = {
                str(topic.get("title") or "").strip().casefold(): topic
                for topic in existing_topics
                if str(topic.get("title") or "").strip()
            }
            topic_position = max((topic.get("position", -1) for topic in existing_topics), default=-1) + 1
            for draft_topic in draft_module.get("topics") or []:
                topic_title = str(draft_topic.get("title") or "").strip()
                if not topic_title:
                    continue
                topic = topics_by_title.get(topic_title.casefold())
                topic_values = {
                    "description": str(draft_topic.get("description") or "").strip(),
                    "learningObjectives": draft_topic.get("learningObjectives") or [],
                    "prerequisites": draft_topic.get("prerequisites") or [],
                    "concepts": draft_topic.get("concepts") or [],
                    "materials": draft_topic.get("materials") or [],
                    "published": True,
                    "updatedAt": now_iso(),
                }
                if topic:
                    db.classroom_curriculum_topics.update_one(
                        {"_id": topic["_id"]},
                        {"$set": topic_values},
                    )
                else:
                    topic_id = f"topic_{uuid.uuid4().hex[:12]}"
                    topic = {
                        "_id": topic_id,
                        "classroomId": classroom_id,
                        "moduleId": module_id,
                        "title": topic_title,
                        **topic_values,
                        "position": topic_position,
                        "createdAt": now_iso(),
                    }
                    db.classroom_curriculum_topics.insert_one(topic)
                    topics_by_title[topic_title.casefold()] = topic
                    topic_position += 1

        approved_videos = list(db.agent_video_references.find({
            "generationJobId": job_id,
            "classroomId": classroom_id,
            "approvalStatus": "approved",
        }))
        for candidate in approved_videos:
            metadata = candidate.get("discoveryMetadata") or {}
            module_title = str(metadata.get("moduleTitle") or "").strip()
            module = modules_by_title.get(module_title.casefold())
            module_id = str(module["_id"]) if module else None
            if module_id is None:
                module_index = metadata.get("moduleIndex")
                try:
                    module_index = int(module_index)
                except (TypeError, ValueError):
                    module_index = None
                module_id = module_ids_by_index.get(module_index) if module_index is not None else None
            if module_id is not None:
                db.agent_video_references.update_one(
                    {"_id": candidate["_id"]},
                    {"$set": {"moduleId": module_id, "updatedAt": now_iso()}},
                )
            video_url = str(candidate.get("videoUrl") or "").strip()
            if not video_url:
                continue
            existing_lecture = db.classroom_lectures.find_one({
                "classroomId": classroom_id,
                "videoUrl": video_url,
            })
            if existing_lecture:
                db.classroom_lectures.update_one(
                    {"_id": existing_lecture["_id"]},
                    {"$set": {
                        "moduleId": module_id,
                        "sourceType": "AI_RECOMMENDED",
                        "generationJobId": job_id,
                        "updatedAt": now_iso(),
                    }},
                )
                continue

            lecture_id = f"lec_{uuid.uuid4().hex[:12]}"
            db.classroom_lectures.insert_one({
                "_id": lecture_id,
                "classroomId": classroom_id,
                "title": candidate.get("title") or str(metadata.get("moduleTitle") or "Curriculum video"),
                "description": candidate.get("description") or "AI-recommended curriculum resource",
                "videoUrl": video_url,
                "platform": "youtube",
                "embedUrl": f"https://www.youtube.com/embed/{candidate.get('videoId')}" if candidate.get("videoId") else "",
                "durationSeconds": 0,
                "completionThreshold": 100,
                "position": len(list(db.classroom_lectures.find({"classroomId": classroom_id}))) + 1,
                "trackingSupported": True,
                "sourceType": "AI_RECOMMENDED",
                "moduleId": module_id,
                "generationJobId": job_id,
                "createdBy": faculty_id,
                "createdAt": now_iso(),
                "updatedAt": now_iso(),
            })

        classroom = db.classrooms.find_one({"_id": classroom_id}) or {}
        db.classrooms.update_one(
            {"_id": classroom_id},
            {"$set": {
                "curriculumStatus": "published",
                "curriculumVersion": int(classroom.get("curriculumVersion", 0)) + 1,
                "updatedAt": now_iso(),
            }},
        )
        db.agent_video_references.update_many(
            {"generationJobId": job_id, "classroomId": classroom_id, "approvalStatus": "approved"},
            {"$set": {"publicationStatus": "published", "publishedAt": now_iso(), "updatedAt": now_iso()}},
        )
