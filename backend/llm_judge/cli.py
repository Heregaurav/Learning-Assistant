from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from .dataset import export_dataset
from .judge import list_models
from .report import build_reports, create_visualizations, write_human_template
from .runner import configured_judges, run_evaluation


DEFAULT_OUTPUT = Path("evaluation_results")


def _load_environment() -> None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Offline LLM-as-a-judge evaluation for persisted Curiosity lessons.")
    commands = parser.add_subparsers(dest="command", required=True)

    export = commands.add_parser("export", help="Export genuine persisted lesson inputs and outputs as JSONL.")
    export.add_argument("--output", type=Path, default=DEFAULT_OUTPUT / "dataset.jsonl")
    export.add_argument("--limit", type=int)

    models = commands.add_parser("models", help="Check the current Groq and Ollama model catalogs.")
    models.add_argument("--providers", nargs="+", choices=("groq", "ollama"), default=("groq", "ollama"))

    run = commands.add_parser("run", help="Judge a saved dataset; original model outputs are read-only.")
    run.add_argument("--dataset", type=Path, default=DEFAULT_OUTPUT / "dataset.jsonl")
    run.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    run.add_argument("--judges", nargs="+", choices=("primary", "secondary"), default=("primary", "secondary"))
    run.add_argument("--repetitions", type=int, default=2)
    run.add_argument("--temperature", type=float, default=0)
    run.add_argument("--request-delay", type=float, default=0.2)
    run.add_argument("--max-samples", type=int)
    run.add_argument("--no-resume", action="store_true")

    report = commands.add_parser("report", help="Rebuild aggregate JSON/CSV/Markdown and plots from saved judge results.")
    report.add_argument("--dataset", type=Path, default=DEFAULT_OUTPUT / "dataset.jsonl")
    report.add_argument("--results", type=Path, default=DEFAULT_OUTPUT / "per_sample.jsonl")
    report.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    report.add_argument("--human-ratings", type=Path)

    template = commands.add_parser("human-template", help="Create a blinded human-rating CSV with no judge scores.")
    template.add_argument("--dataset", type=Path, default=DEFAULT_OUTPUT / "dataset.jsonl")
    template.add_argument("--output", type=Path, default=DEFAULT_OUTPUT / "human_ratings.csv")

    visualize = commands.add_parser("visualize", help="Regenerate PNG charts from summary.json.")
    visualize.add_argument("--summary", type=Path, default=DEFAULT_OUTPUT / "summary.json")
    visualize.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    _load_environment()
    try:
        if args.command == "export":
            samples = export_dataset(args.output, limit=args.limit)
            print(json.dumps({
                "dataset": str(args.output),
                "count": len(samples),
                "strata": {stratum: sum(sample["stratum"] == stratum for sample in samples) for stratum in sorted({sample["stratum"] for sample in samples})},
                "notice": "Export contains real learner input and generated output. Handle and share it as private educational data.",
            }, indent=2))
            return 0
        if args.command == "models":
            results = {}
            judges = configured_judges()
            for provider in args.providers:
                try:
                    available = list_models(provider)
                    selected = [
                        {"judge_id": judge_id, **config, "listed": config["model"] in available}
                        for judge_id, config in judges.items() if config["provider"] == provider
                    ]
                    results[provider] = {"catalog_model_count": len(available), "selected_models": selected}
                except Exception as exc:
                    results[provider] = {"error": type(exc).__name__, "message": str(exc)[:300]}
            print(json.dumps(results, indent=2))
            return 0
        if args.command == "run":
            judges = configured_judges()
            selected = {judge_id: judges[judge_id] for judge_id in args.judges}
            records = run_evaluation(
                args.dataset,
                args.output_dir,
                judges=selected,
                repetitions=args.repetitions,
                temperature=args.temperature,
                request_delay=args.request_delay,
                max_samples=args.max_samples,
                resume=not args.no_resume,
            )
            summary = build_reports(
                args.output_dir / "per_sample.jsonl",
                args.dataset,
                args.output_dir,
            )
            print(json.dumps({
                "records": len(records),
                "successful": summary["records_successful"],
                "failed": summary["records_failed"],
                "report": str(args.output_dir / "report.md"),
            }, indent=2))
            return 0 if summary["records_successful"] else 1
        if args.command == "report":
            summary = build_reports(args.results, args.dataset, args.output_dir, args.human_ratings)
            print(json.dumps({"summary": str(args.output_dir / "summary.json"), "report": str(args.output_dir / "report.md"), "records_successful": summary["records_successful"]}, indent=2))
            return 0
        if args.command == "human-template":
            write_human_template(args.dataset, args.output)
            print(f"Created blank human-rating template: {args.output}")
            return 0
        if args.command == "visualize":
            paths = create_visualizations(args.summary, args.output_dir)
            print("\n".join(str(path) for path in paths))
            return 0
    except Exception as exc:
        print(f"Evaluation command failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())