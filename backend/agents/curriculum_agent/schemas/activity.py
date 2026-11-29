from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CurriculumAgentActivityEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    execution_id: str = Field(alias="executionId", min_length=1)
    classroom_id: str = Field(alias="classroomId", min_length=1)
    user_id: str = Field(alias="userId", min_length=1)
    sequence: int = Field(ge=1)
    event_type: Literal[
        "execution_queued",
        "execution_started",
        "step_started",
        "step_completed",
        "step_failed",
        "approval_required",
        "approval_submitted",
        "execution_completed",
        "execution_failed",
        "execution_rejected",
    ] = Field(alias="eventType")
    step_id: str = Field(alias="stepId", min_length=1)
    step_name: str = Field(alias="stepName", min_length=1)
    status: Literal[
        "queued",
        "running",
        "completed",
        "failed",
        "waiting_approval",
        "publishing",
        "rejected",
    ]
    message: str = Field(min_length=1, max_length=500)
    details: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    duration_ms: int | None = Field(default=None, alias="durationMs", ge=0)
