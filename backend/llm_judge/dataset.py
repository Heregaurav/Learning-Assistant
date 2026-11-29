from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_engine
from models import Lesson
from orm_models import LearningSession


DATASET_VERSION = "curiosity-real-sessions-1.0"


def _lesson_checks(output: dict[str, Any]) -> dict[str, Any]:
    try:
        Lesson.model_validate(output)
        lesson_schema_valid = True
    except Exception:
        lesson_schema_valid = False
    quiz = output.get("quiz") if isinstance(output.get("quiz"), list) else []
    answer_keys_valid = bool(quiz) and all(
        isinstance(item, dict)
        and isinstance(item.get("options"), list)
        and item.get("correctAnswer") in item.get("options", [])
        for item in quiz
    )
    return {
        "lesson_schema_valid": lesson_schema_valid,
        "quiz_answer_keys_valid": answer_keys_valid,
        "quiz_question_count": len(quiz),
    }


def sample_from_session(row: LearningSession) -> dict[str, Any] | None:
    task_input = row.input if isinstance(row.input, dict) else {}
    output = row.learningContent if isinstance(row.learningContent, dict) else None
    source_text = task_input.get("content")
    if not output or not isinstance(source_text, str) or not source_text.strip():
        return None

    digest = hashlib.sha256(str(row.id).encode("utf-8")).hexdigest()[:16]
    difficulty = str(row.difficulty or "unspecified").lower()
    stratum = {
        "beginner": "easy",
        "intermediate": "medium",
        "advanced": "difficult",
    }.get(difficulty, "unclassified")
    return {
        "dataset_version": DATASET_VERSION,
        "sample_id": f"session-{digest}",
        "stratum": stratum,
        "task": {
            "topic": row.topic,
            "difficulty": difficulty,
            "source": row.source,
        },
        "input": source_text,
        "output": output,
        "reference_evidence": [],
        "reference_policy": "No independently verified reference evidence was stored with this session.",
        "output_checks": _lesson_checks(output),
        "generator": {
            "provider": row.provider,
            "model": row.model,
        },
        "created_at": row.createdAt.isoformat() if row.createdAt else None,
    }


def export_dataset(path: str | Path, limit: int | None = None) -> list[dict[str, Any]]:
    statement = (
        select(LearningSession)
        .where(
            LearningSession.input.is_not(None),
            LearningSession.learningContent.is_not(None),
        )
        .order_by(LearningSession.createdAt.asc().nullsfirst(), LearningSession.id.asc())
    )
    if limit is not None:
        statement = statement.limit(limit)
    with Session(get_engine()) as db_session:
        rows = db_session.scalars(statement).all()

    samples = [sample for row in rows if (sample := sample_from_session(row)) is not None]
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "".join(json.dumps(sample, ensure_ascii=True, sort_keys=True) + "\n" for sample in samples),
        encoding="utf-8",
    )
    manifest = {
        "dataset_version": DATASET_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": len(samples),
        "sample_ids": [sample["sample_id"] for sample in samples],
        "source": "PostgreSQL learning_sessions; no generated or synthetic samples added",
    }
    target.with_suffix(target.suffix + ".manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return samples


def read_dataset(path: str | Path) -> list[dict[str, Any]]:
    samples = []
    with Path(path).open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            sample = json.loads(line)
            if not isinstance(sample, dict) or not sample.get("sample_id"):
                raise ValueError(f"Invalid dataset record on line {line_number}.")
            if not isinstance(sample.get("output"), dict) or not isinstance(sample.get("input"), str):
                raise ValueError(f"Missing input or output on line {line_number}.")
            samples.append(sample)
    return samples