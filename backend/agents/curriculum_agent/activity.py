from threading import Lock
from typing import Any

try:
    from database import current_session
except ModuleNotFoundError:
    from backend.database import current_session

from .schemas.activity import CurriculumAgentActivityEvent

_activity_lock = Lock()
_activity_events: dict[str, list[dict[str, Any]]] = {}
_activity_sequences: dict[str, int] = {}
_MAX_EVENTS_PER_RUN = 500


def get_activity_events(
    execution_id: str,
    after_sequence: int = 0,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    with _activity_lock:
        events = [
            dict(event)
            for event in _activity_events.get(execution_id, [])
            if event["sequence"] > after_sequence
        ]
    return events[:limit] if limit is not None else events


def clear_activity_events(execution_id: str, preserve_sequence: bool = False) -> None:
    with _activity_lock:
        _activity_events.pop(execution_id, None)
        if not preserve_sequence:
            _activity_sequences.pop(execution_id, None)


class CurriculumActivityReporter:
    def __init__(self, execution_id: str, classroom_id: str, user_id: str):
        self.execution_id = execution_id
        self.classroom_id = classroom_id
        self.user_id = user_id

    def __call__(self, values: dict[str, Any]) -> dict[str, Any]:
        with _activity_lock:
            sequence = _activity_sequences.get(self.execution_id, 0) + 1
            event = CurriculumAgentActivityEvent.model_validate({
                **values,
                "executionId": self.execution_id,
                "classroomId": self.classroom_id,
                "userId": self.user_id,
                "sequence": sequence,
            })
            data = event.model_dump(by_alias=True, mode="json")
            events = _activity_events.setdefault(self.execution_id, [])
            events.append(data)
            if len(events) > _MAX_EVENTS_PER_RUN:
                del events[:len(events) - _MAX_EVENTS_PER_RUN]
            _activity_sequences[self.execution_id] = sequence
        current_session().commit()
        return data
