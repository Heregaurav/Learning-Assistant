"""Run reference-backed lesson evaluation using the separate Groq judge key.

Run from backend/: python evaluate_correctness.py --help
"""

import argparse
import json
from pathlib import Path

from llm_judge.cli import _load_environment
from llm_judge.dataset import read_dataset
from llm_judge.report import build_reports
from llm_judge.runner import configured_judges, run_evaluation


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("evaluation_results/correctness_review/dataset.jsonl"))
    parser.add_argument("--output-dir", type=Path, default=Path("evaluation_results/correctness_review/groq_results"))
    parser.add_argument("--repetitions", type=int, default=2)
    args = parser.parse_args(argv)
    _load_environment()
    samples = read_dataset(args.dataset)
    if not samples:
        parser.error("The dataset is empty.")
    missing = [sample["sample_id"] for sample in samples if not sample.get("reference_evidence")]
    if missing:
        parser.error(
            f"{len(missing)} sample(s) lack verified references. Add independently checked source passages "
            "and provenance to reference_evidence before running correctness evaluation. "
            "A second Groq model's opinion is not verified reference evidence."
        )
    # Require a new result directory to avoid mixing this experiment with old runs.
    if (args.output_dir / "per_sample.jsonl").exists():
        parser.error("Choose a fresh --output-dir; results already exist in this directory.")
    run_evaluation(
        args.dataset, args.output_dir,
        judges={"primary": configured_judges()["primary"]},
        repetitions=args.repetitions, resume=False,
    )
    summary = build_reports(args.output_dir / "per_sample.jsonl", args.dataset, args.output_dir)
    print(json.dumps({
        "report": str(args.output_dir / "report.md"),
        "successful": summary["records_successful"],
        "failed": summary["records_failed"],
        "notice": "AI judgments only. Have humans independently fill human_correctness.csv before comparing agreement.",
    }, indent=2))
    return 1 if summary["records_failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
