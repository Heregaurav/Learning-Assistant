from __future__ import annotations

import csv
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dataset import read_dataset
from .judge import evaluate_sample, model_catalog
from .rubric import METRIC_IDS, RUBRIC_VERSION


def configured_judges() -> dict[str, dict[str, str]]:
    return {
        "primary": {
            "provider": "groq",
            "model": os.getenv("JUDGE_PRIMARY_MODEL", "openai/gpt-oss-120b"),
        },
        "secondary": {
            "provider": os.getenv("JUDGE_SECONDARY_PROVIDER", "ollama"),
            "model": os.getenv("JUDGE_SECONDARY_MODEL", "llama3:latest"),
        },
    }


def verify_judges(judges: dict[str, dict[str, str]]) -> dict[str, Any]:
    available = {}
    for judge_id, config in judges.items():
        catalog = model_catalog(config["provider"])
        models = [item.get("id") for item in catalog]
        selected_metadata = next(
            (item for item in catalog if item.get("id") == config["model"]),
            None,
        )
        available[judge_id] = {
            **config,
            "available": config["model"] in models,
            "model_metadata": selected_metadata,
        }
    return available


def _read_existing(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def _write_results_csv(records: list[dict[str, Any]], path: Path) -> None:
    fieldnames = [
        "sample_id", "judge_id", "provider", "model_requested", "model_returned",
        "model_version", "rubric_version", "repetition", "temperature", "status",
        "evaluated_at", "issues", "usage", "rate_limit_headers", "error",
    ]
    fieldnames.extend(f"{metric}_{part}" for metric in METRIC_IDS for part in ("score", "explanation"))
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            row = {key: record.get(key) for key in fieldnames}
            row["issues"] = json.dumps(record.get("issues", []), ensure_ascii=True)
            for metric in METRIC_IDS:
                rating = record.get("scores", {}).get(metric, {})
                row[f"{metric}_score"] = rating.get("score")
                row[f"{metric}_explanation"] = rating.get("explanation")
            writer.writerow(row)


def run_evaluation(
    dataset_path: str | Path,
    output_dir: str | Path,
    *,
    judges: dict[str, dict[str, str]],
    repetitions: int = 2,
    temperature: float = 0,
    request_delay: float = 0.2,
    max_samples: int | None = None,
    resume: bool = True,
) -> list[dict[str, Any]]:
    if repetitions < 1:
        raise ValueError("Repetitions must be at least one.")
    samples = read_dataset(dataset_path)
    if max_samples is not None:
        samples = samples[:max_samples]
    availability = verify_judges(judges)
    unavailable = [judge_id for judge_id, item in availability.items() if not item["available"]]
    if unavailable:
        details = ", ".join(f"{name}={availability[name]['model']}" for name in unavailable)
        raise RuntimeError(f"Configured judge model is not listed by its provider: {details}")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    results_path = destination / "per_sample.jsonl"
    records = _read_existing(results_path) if resume else []
    completed = {
        (row.get("sample_id"), row.get("judge_id"), row.get("repetition"))
        for row in records
        if row.get("status") == "ok"
    }
    run_config = {
        "rubric_version": RUBRIC_VERSION,
        "dataset_path": str(Path(dataset_path)),
        "dataset_sample_count": len(samples),
        "judges": {
            **(
                json.loads((destination / "run_config.json").read_text(encoding="utf-8")).get("judges", {})
                if resume and (destination / "run_config.json").exists()
                else {}
            ),
            **availability,
        },
        "repetitions": repetitions,
        "temperature": temperature,
        "request_delay_seconds": request_delay,
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    (destination / "run_config.json").write_text(
        json.dumps(run_config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    with results_path.open("a" if resume else "w", encoding="utf-8") as sink:
        for sample in samples:
            for judge_id, config in judges.items():
                for repetition in range(1, repetitions + 1):
                    key = (sample["sample_id"], judge_id, repetition)
                    if key in completed:
                        continue
                    try:
                        record = evaluate_sample(
                            sample,
                            judge_id=judge_id,
                            provider=config["provider"],
                            model=config["model"],
                            repetition=repetition,
                            temperature=temperature,
                        )
                        record["model_metadata"] = availability[judge_id]["model_metadata"]
                    except Exception as exc:
                        record = {
                            "sample_id": sample["sample_id"],
                            "judge_id": judge_id,
                            "provider": config["provider"],
                            "model_requested": config["model"],
                            "model_returned": None,
                            "model_version": None,
                            "model_metadata": availability[judge_id]["model_metadata"],
                            "rubric_version": RUBRIC_VERSION,
                            "repetition": repetition,
                            "temperature": temperature,
                            "status": "error",
                            "evaluated_at": datetime.now(timezone.utc).isoformat(),
                            "scores": {},
                            "issues": [],
                            "usage": None,
                            "rate_limit_headers": {},
                            "error": {"type": type(exc).__name__, "message": str(exc)[:500]},
                        }
                    sink.write(json.dumps(record, ensure_ascii=True, sort_keys=True) + "\n")
                    sink.flush()
                    records.append(record)
                    completed.add(key)
                    if request_delay:
                        time.sleep(request_delay)

    records.sort(key=lambda row: (row.get("sample_id", ""), row.get("judge_id", ""), row.get("repetition", 0)))
    _write_results_csv(records, destination / "per_sample.csv")
    return records