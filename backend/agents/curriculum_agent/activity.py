from typing import Any
from uuid import uuid4

from sqlalchemy import func, select

try:
    from database import current_session
    from orm_models import AgentExecutionEvent, AgentGenerationJob
except ModuleNotFoundError:
    from backend.database import current_session
    from backend.orm_models import AgentExecutionEvent, AgentGenerationJob

from .schemas.activity import CurriculumAgentActivityEvent


def get_activity_events(
    execution_id: str,
    after_sequence: int = 0,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    statement = (
        select(AgentExecutionEvent)
        .where(AgentExecutionEvent.generationJobId == execution_id)
        .where(AgentExecutionEvent.sequence > after_sequence)
        .order_by(AgentExecutionEvent.sequence)
    )
    if limit is not None:
        statement = statement.limit(limit)
    rows = current_session().scalars(statement).all()
    events = [
        {
            "executionId": row.generationJobId,
            "classroomId": row.classroomId,
            "userId": row.createdBy,
            "sequence": row.sequence,
            "eventType": row.eventType,
            "stepId": row.stepId,
            "stepName": row.stepName,
            "status": row.status,
            "message": row.message,
            "details": dict(row.details or {}),
            "timestamp": row.timestamp.isoformat(),
            "durationMs": row.durationMs,
        }
        for row in rows
    ]
    return events


class CurriculumActivityReporter:
    def __init__(self, execution_id: str, classroom_id: str, user_id: str):
        self.execution_id = execution_id
        self.classroom_id = classroom_id
        self.user_id = user_id

    def __call__(self, values: dict[str, Any]) -> dict[str, Any]:
        session = current_session()
        session.execute(
            select(AgentGenerationJob.id)
            .where(AgentGenerationJob.id == self.execution_id)
            .with_for_update()
        ).scalar_one()
        previous_sequence = session.scalar(
            select(func.max(AgentExecutionEvent.sequence)).where(
                AgentExecutionEvent.generationJobId == self.execution_id
            )
        )
        event = CurriculumAgentActivityEvent.model_validate({
            **values,
            "executionId": self.execution_id,
            "classroomId": self.classroom_id,
            "userId": self.user_id,
            "sequence": (previous_sequence or 0) + 1,
        })
        data = event.model_dump(by_alias=True, mode="json")
        session.add(AgentExecutionEvent(
            id=uuid4().hex,
            generationJobId=event.execution_id,
            classroomId=event.classroom_id,
            createdBy=event.user_id,
            sequence=event.sequence,
            eventType=event.event_type,
            stepId=event.step_id,
            stepName=event.step_name,
            status=event.status,
            message=event.message,
            details=event.details,
            timestamp=event.timestamp,
            durationMs=event.duration_ms,
        ))
        session.commit()
        return data
