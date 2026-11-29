"""Audit saved evaluation artifacts without database access or inference calls.

Run from the repository root: python presentation_assets/audit_llm_evaluation.py
"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from llm_judge.dataset import _lesson_checks, read_dataset
from llm_judge.judge import validate_judge_payload
from llm_judge.report import build_summary


def audit():
    source = ROOT / "backend/evaluation_results"
    samples = read_dataset(source / "dataset.jsonl")
    records = [json.loads(line) for line in (source / "per_sample.jsonl").read_text().splitlines() if line.strip()]
    human = list(csv.DictReader((source / "human_ratings.csv").open(newline="")))
    rebuilt = build_summary(records, samples, source / "human_ratings.csv")
    saved = json.loads((source / "summary.json").read_text())
    fields = (
        "dataset_sample_count", "strata", "records_total", "records_successful",
        "records_failed", "metric_summaries", "repeat_consistency",
        "model_comparisons", "human_agreement", "output_integrity",
    )
    summary_matches = {field: saved[field] == rebuilt[field] for field in fields}
    invalid = []
    for record in records:
        if record.get("status") == "ok":
            try:
                validate_judge_payload({"metrics": record["scores"], "issues": record["issues"]})
            except ValueError as exc:
                invalid.append({"sample_id": record["sample_id"], "judge_id": record["judge_id"], "error": str(exc)})
    integrity_matches = all(_lesson_checks(sample["output"]) == sample["output_checks"] for sample in samples)
    successful = [record for record in records if record.get("status") == "ok"]
    identities = [(r["sample_id"], r["judge_id"], r["repetition"]) for r in successful]
    usages = {}
    for judge in sorted({r["judge_id"] for r in successful}):
        selected = [r for r in successful if r["judge_id"] == judge]
        usages[judge] = {key: sum((r.get("usage") or {}).get(key, 0) or 0 for r in selected) for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    output = {
        "scope": "Local artifact audit; no database, provider availability, billing, or human verification performed.",
        "dataset_samples": len(samples),
        "strata": dict(Counter(s["stratum"] for s in samples)),
        "generator_counts": dict(Counter(f"{s['generator']['provider']}:{s['generator']['model']}" for s in samples)),
        "record_counts": dict(Counter(f"{r['judge_id']}:{r['status']}" for r in records)),
        "human_rows": len(human),
        "filled_human_scores": sum(bool((value or "").strip()) for row in human for key, value in row.items() if key.startswith("score_")),
        "samples_with_reference_evidence": sum(bool(s.get("reference_evidence")) for s in samples),
        "saved_summary_matches_recomputed": summary_matches,
        "saved_integrity_matches_recomputed": integrity_matches,
        "invalid_successful_payloads": invalid,
        "duplicate_successful_sample_judge_repetition_keys": len(identities) - len(set(identities)),
        "usage_successful_responses_only": usages,
        "historical_primary_cost_estimate_usd": usages.get("primary", {}).get("prompt_tokens", 0) * 0.00000015 + usages.get("primary", {}).get("completion_tokens", 0) * 0.0000006,
        "last_run_config": {key: json.loads((source / "run_config.json").read_text()).get(key) for key in ("dataset_sample_count", "repetitions", "started_at")},
        "recomputed_summary": {key: rebuilt[key] for key in fields},
    }
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0 if all(summary_matches.values()) and integrity_matches and not invalid and len(identities) == len(set(identities)) else 1


if __name__ == "__main__":
    raise SystemExit(audit())
