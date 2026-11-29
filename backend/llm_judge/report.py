from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from .dataset import read_dataset
from .rubric import METRIC_IDS, METRIC_RUBRICS, PASS_THRESHOLD, RUBRIC_VERSION
from .runner import _write_results_csv


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * percentile
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def bootstrap_mean_ci(values: list[float], seed: int = 20261105, iterations: int = 4000) -> list[float] | None:
    if not values:
        return None
    randomizer = random.Random(seed)
    estimates = [mean(randomizer.choices(values, k=len(values))) for _ in range(iterations)]
    return [_percentile(estimates, 0.025), _percentile(estimates, 0.975)]


def weighted_cohen_kappa(first: list[int], second: list[int], categories: int = 5) -> float | None:
    if len(first) != len(second) or not first:
        return None
    if any(value < 1 or value > categories for value in first + second):
        return None
    first_counts = Counter(first)
    second_counts = Counter(second)
    total = len(first)
    observed = 0.0
    expected = 0.0
    for left in range(1, categories + 1):
        for right in range(1, categories + 1):
            weight = 1 - ((left - right) / (categories - 1)) ** 2
            observed += sum(a == left and b == right for a, b in zip(first, second)) / total * weight
            expected += first_counts[left] / total * second_counts[right] / total * weight
    if math.isclose(1 - expected, 0):
        return None
    return (observed - expected) / (1 - expected)


def _successful(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [record for record in records if record.get("status") == "ok"]


def _scores_by_sample(records: list[dict[str, Any]], judge_id: str, metric: str) -> dict[str, list[tuple[int, int]]]:
    grouped: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for record in records:
        if record.get("status") != "ok" or record.get("judge_id") != judge_id:
            continue
        score = record.get("scores", {}).get(metric, {}).get("score")
        if isinstance(score, int) and not isinstance(score, bool):
            grouped[record["sample_id"]].append((int(record.get("repetition", 0)), score))
    return grouped


def _mean_per_sample(records: list[dict[str, Any]], judge_id: str, metric: str) -> dict[str, float]:
    return {
        sample_id: mean(score for _, score in sorted(repetitions))
        for sample_id, repetitions in _scores_by_sample(records, judge_id, metric).items()
        if repetitions
    }


def _metric_summaries(records: list[dict[str, Any]]) -> dict[str, Any]:
    judge_ids = sorted({record.get("judge_id", "unknown") for record in records})
    summaries = {}
    consistency = {}
    for judge_id in judge_ids:
        summaries[judge_id] = {}
        consistency[judge_id] = {}
        judge_records = [record for record in records if record.get("judge_id") == judge_id]
        for metric in METRIC_IDS:
            grouped = _scores_by_sample(records, judge_id, metric)
            sample_means = [mean(score for _, score in values) for values in grouped.values() if values]
            raw_ratings = [
                record.get("scores", {}).get(metric, {}).get("score")
                for record in judge_records
                if record.get("status") == "ok"
            ]
            values = [value for value in raw_ratings if isinstance(value, int) and not isinstance(value, bool)]
            distribution = {str(score): values.count(score) for score in range(1, 6)}
            na_count = sum(value is None for value in raw_ratings)
            consistency_pairs = [
                sorted(items)[:2]
                for items in grouped.values()
                if len({repetition for repetition, _ in items}) >= 2
            ]
            consistency_scores = [(pair[0][1], pair[1][1]) for pair in consistency_pairs if len(pair) == 2]
            summaries[judge_id][metric] = {
                "label": METRIC_RUBRICS[metric]["label"],
                "n_samples_scored": len(sample_means),
                "n_ratings": len(values),
                "n_not_applicable": na_count,
                "mean": mean(sample_means) if sample_means else None,
                "confidence_interval_95": bootstrap_mean_ci(sample_means),
                "distribution": distribution,
                "pass_threshold": PASS_THRESHOLD,
                "pass_rate": sum(value >= PASS_THRESHOLD for value in sample_means) / len(sample_means) if sample_means else None,
            }
            consistency[judge_id][metric] = {
                "method": "quadratic-weighted Cohen's kappa, first two repeats per sample",
                "n_paired_samples": len(consistency_scores),
                "weighted_kappa": weighted_cohen_kappa(
                    [pair[0] for pair in consistency_scores],
                    [pair[1] for pair in consistency_scores],
                ),
            }
    return {"metrics": summaries, "repeat_consistency": consistency}


def _model_comparisons(records: list[dict[str, Any]]) -> dict[str, Any]:
    judge_ids = sorted({record.get("judge_id", "unknown") for record in _successful(records)})
    comparisons = {}
    for left_index, left in enumerate(judge_ids):
        for right in judge_ids[left_index + 1:]:
            metric_results = {}
            for metric in METRIC_IDS:
                left_scores = _mean_per_sample(records, left, metric)
                right_scores = _mean_per_sample(records, right, metric)
                shared = sorted(set(left_scores) & set(right_scores))
                differences = [right_scores[sample_id] - left_scores[sample_id] for sample_id in shared]
                metric_results[metric] = {
                    "n_paired_samples": len(shared),
                    "mean_difference_right_minus_left": mean(differences) if differences else None,
                    "paired_bootstrap_ci_95": bootstrap_mean_ci(differences, seed=20261105 + left_index + len(metric)),
                }
            comparisons[f"{right}_minus_{left}"] = metric_results
    return comparisons


def _load_human_ratings(path: str | Path | None) -> dict[str, dict[str, int]]:
    ratings: dict[str, dict[str, int]] = defaultdict(dict)
    if path is None:
        return ratings
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            sample_id = (row.get("sample_id") or "").strip()
            if not sample_id:
                continue
            for metric in METRIC_IDS:
                raw = (row.get(f"score_{metric}") or "").strip()
                if not raw:
                    continue
                score = int(raw)
                if score < 1 or score > 5:
                    raise ValueError(f"Human score for {metric} must be 1-5 or blank.")
                ratings[sample_id][metric] = score
    return ratings


def _human_agreement(records: list[dict[str, Any]], path: str | Path | None) -> dict[str, Any]:
    ratings = _load_human_ratings(path)
    result = {}
    for judge_id in sorted({record.get("judge_id", "unknown") for record in _successful(records)}):
        result[judge_id] = {}
        for metric in METRIC_IDS:
            model_scores = _mean_per_sample(records, judge_id, metric)
            paired = [
                (math.floor(model_scores[sample_id] + 0.5), human[sample_id][metric])
                for sample_id, human in ratings.items()
                if sample_id in model_scores and metric in human
            ]
            result[judge_id][metric] = {
                "method": "quadratic-weighted Cohen's kappa; model repeats averaged then rounded",
                "n_paired_samples": len(paired),
                "weighted_kappa": weighted_cohen_kappa(
                    [pair[0] for pair in paired], [pair[1] for pair in paired]
                ),
            }
    return result


def write_human_template(dataset_path: str | Path, destination: str | Path) -> None:
    samples = read_dataset(dataset_path)
    fields = ["sample_id", "topic", "difficulty", "input", "output_json", "verified_reference_json"]
    fields += [f"score_{metric}" for metric in METRIC_IDS]
    fields.append("comment")
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=fields)
        writer.writeheader()
        for sample in samples:
            writer.writerow({
                "sample_id": sample["sample_id"],
                "topic": sample.get("task", {}).get("topic", ""),
                "difficulty": sample.get("task", {}).get("difficulty", ""),
                "input": sample["input"],
                "output_json": json.dumps(sample["output"], ensure_ascii=True),
                "verified_reference_json": json.dumps(sample.get("reference_evidence", []), ensure_ascii=True),
            })


def _load_results(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def _example(sample: dict[str, Any], score: float, kind: str) -> dict[str, Any]:
    explanation = sample.get("output", {}).get("explanation", {})
    return {
        "sample_id": sample["sample_id"],
        "kind": kind,
        "topic": sample.get("task", {}).get("topic"),
        "mean_scores": {"pedagogical_quality": score},
        "output_excerpt": str(explanation.get("overview", ""))[:700],
    }


def build_summary(records: list[dict[str, Any]], samples: list[dict[str, Any]], human_ratings_path: str | Path | None = None) -> dict[str, Any]:
    stats = _metric_summaries(records)
    sample_by_id = {sample["sample_id"]: sample for sample in samples}
    examples = {}
    for judge_id in sorted(stats["metrics"]):
        ranked = sorted(_mean_per_sample(records, judge_id, "pedagogical_quality").items(), key=lambda item: (item[1], item[0]))
        example_count = min(3, len(ranked) // 2) if len(ranked) > 1 else len(ranked)
        examples[judge_id] = {
            "lowest_scoring": [
                _example(sample_by_id[sample_id], score, "low")
                for sample_id, score in ranked[:example_count] if sample_id in sample_by_id
            ],
            "highest_scoring": [
                _example(sample_by_id[sample_id], score, "high")
                for sample_id, score in ranked[-example_count:][::-1] if sample_id in sample_by_id
            ],
        }
    errors = [record for record in records if record.get("status") != "ok"]
    issue_counts = Counter(issue for record in _successful(records) for issue in record.get("issues", []))
    return {
        "rubric_version": RUBRIC_VERSION,
        "dataset_sample_count": len(samples),
        "strata": dict(Counter(sample.get("stratum", "unclassified") for sample in samples)),
        "records_total": len(records),
        "records_successful": len(_successful(records)),
        "records_failed": len(errors),
        "metric_summaries": stats["metrics"],
        "judge_models": {},
        "repeat_consistency": stats["repeat_consistency"],
        "model_comparisons": _model_comparisons(records),
        "human_agreement": _human_agreement(records, human_ratings_path),
        "human_ratings_file": str(human_ratings_path) if human_ratings_path else None,
        "issue_counts": dict(issue_counts),
        "output_integrity": {
            "lesson_schema_valid": sum(bool(sample.get("output_checks", {}).get("lesson_schema_valid")) for sample in samples),
            "quiz_answer_keys_valid": sum(bool(sample.get("output_checks", {}).get("quiz_answer_keys_valid")) for sample in samples),
        },
        "examples": examples,
    }


def _format(value: Any) -> str:
    if value is None:
        return "N/A"
    return f"{value:.3f}" if isinstance(value, float) else str(value)


def _write_markdown(summary: dict[str, Any], destination: Path) -> None:
    lines = [
        "# LLM-as-a-Judge Evaluation Results", "",
        f"Rubric: `{summary['rubric_version']}`",
        f"Real dataset examples: {summary['dataset_sample_count']}",
        f"Strata: {json.dumps(summary['strata'], sort_keys=True)}",
        f"Judge records: {summary['records_successful']} successful; {summary['records_failed']} failed",
        "", "## Judge Models", "",
        "| Judge | Provider | Model ID | Model metadata |",
        "|---|---|---|---|",
    ]
    for judge_id, model in summary.get("judge_models", {}).items():
        lines.append(
            f"| {judge_id} | {model.get('provider', 'N/A')} | `{model.get('model', 'N/A')}` | "
            f"`{json.dumps(model.get('model_metadata'), sort_keys=True)}` |"
        )
    lines += ["", "## Metric Summary", "", "| Judge | Metric | N | Mean (95% bootstrap CI) | Pass rate (score >= 4) | N/A |", "|---|---|---:|---|---:|---:|"]
    for judge_id, metrics in summary["metric_summaries"].items():
        for metric, item in metrics.items():
            ci = item["confidence_interval_95"]
            ci_text = "N/A" if ci is None else f"[{_format(ci[0])}, {_format(ci[1])}]"
            lines.append(f"| {judge_id} | {item['label']} | {item['n_samples_scored']} | {_format(item['mean'])} {ci_text} | {_format(item['pass_rate'])} | {item['n_not_applicable']} |")
    lines += ["", "## Repeat Consistency", "", "Quadratic-weighted Cohen's kappa between the first two repeats; N/A where fewer than two paired scores exist.", "", "| Judge | Metric | Paired samples | Weighted kappa |", "|---|---|---:|---:|"]
    for judge_id, metrics in summary["repeat_consistency"].items():
        for metric, item in metrics.items():
            lines.append(f"| {judge_id} | {metric} | {item['n_paired_samples']} | {_format(item['weighted_kappa'])} |")
    lines += ["", "## Judge Comparison", "", "Positive paired differences favor the right-hand judge in the comparison key. Confidence intervals resample paired samples.", ""]
    for comparison, metrics in summary["model_comparisons"].items():
        lines += [f"### {comparison}", "", "| Metric | N paired | Mean score difference (95% CI) |", "|---|---:|---|"]
        for metric, item in metrics.items():
            ci = item["paired_bootstrap_ci_95"]
            ci_text = "N/A" if ci is None else f"[{_format(ci[0])}, {_format(ci[1])}]"
            lines.append(f"| {metric} | {item['n_paired_samples']} | {_format(item['mean_difference_right_minus_left'])} {ci_text} |")
        lines.append("")
    lines += ["## Human Agreement", ""]
    if summary["human_ratings_file"] is None:
        lines.append("No human rating file was supplied. Human agreement is not measured; no values are imputed.")
    else:
        lines += ["Quadratic-weighted Cohen's kappa against human ratings (model repeats averaged and rounded).", "", "| Judge | Metric | Paired samples | Weighted kappa |", "|---|---|---:|---:|"]
        for judge_id, metrics in summary["human_agreement"].items():
            for metric, item in metrics.items():
                lines.append(f"| {judge_id} | {metric} | {item['n_paired_samples']} | {_format(item['weighted_kappa'])} |")
    lines += ["", "## Failure Analysis", "", f"Output schema valid: {summary['output_integrity']['lesson_schema_valid']}/{summary['dataset_sample_count']}; quiz answer keys valid: {summary['output_integrity']['quiz_answer_keys_valid']}/{summary['dataset_sample_count']}."]
    if summary["issue_counts"]:
        lines.append(f"Judge-reported issue labels: `{json.dumps(summary['issue_counts'], sort_keys=True)}`.")
    if summary["records_failed"]:
        lines.append("Some judge calls failed; see `per_sample.jsonl` for error types and retry with the runner's resume behavior.")
    lines += ["", "## High- and Low-Scoring Examples", "", "These are excerpts from real persisted outputs. Pedagogical quality is the ranking dimension; excerpts are not independent correctness validation.", ""]
    for judge_id, groups in summary["examples"].items():
        lines.append(f"### {judge_id}")
        for label in ("highest_scoring", "lowest_scoring"):
            for item in groups.get(label, []):
                lines.append(f"- {label.replace('_', ' ').title()} `{item['sample_id']}` ({item['topic']}), score {_format(item['mean_scores']['pedagogical_quality'])}: {item['output_excerpt']}")
        lines.append("")
    lines += ["## Interpretation Limits", "", "Scores are judgments of persisted outputs under this rubric, not proof of factual truth or learning gains. Factual correctness is N/A without independently verified references. Human agreement is N/A until human ratings are supplied. Dataset size and difficulty imbalance constrain generalization.", ""]
    destination.write_text("\n".join(lines), encoding="utf-8")


def create_visualizations(summary_path: str | Path, output_dir: str | Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    summary = json.loads(Path(summary_path).read_text(encoding="utf-8"))
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    judges = summary["metric_summaries"]
    judge_ids = list(judges)
    if not judge_ids:
        return []
    labels = [METRIC_RUBRICS[metric]["label"] for metric in METRIC_IDS]
    paths = []

    fig, axis = plt.subplots(figsize=(11, 6))
    width = 0.8 / max(len(judge_ids), 1)
    positions = list(range(len(METRIC_IDS)))
    for index, judge_id in enumerate(judge_ids):
        means = [judges[judge_id][metric]["mean"] for metric in METRIC_IDS]
        errors = []
        for metric in METRIC_IDS:
            interval = judges[judge_id][metric]["confidence_interval_95"]
            average = judges[judge_id][metric]["mean"]
            errors.append((max(average - interval[0], 0), max(interval[1] - average, 0)) if interval and average is not None else (0, 0))
        bar_positions = [position - 0.4 + width / 2 + index * width for position in positions]
        axis.bar(
            bar_positions,
            [value if value is not None else float("nan") for value in means], width, label=judge_id,
            yerr=[[item[0] for item in errors], [item[1] for item in errors]], capsize=3,
        )
        for position, value in zip(bar_positions, means):
            if value is None:
                axis.text(position, 0.12, "N/A", ha="center", va="bottom", fontsize=8, rotation=90)
    axis.set_xticks(positions, labels, rotation=18, ha="right")
    axis.set_ylabel("Mean score (1-5), sample averages")
    axis.set_ylim(0, 5.5)
    axis.set_title("Judge Scores with 95% Bootstrap Confidence Intervals")
    axis.legend()
    fig.tight_layout()
    path = destination / "metric_means.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    paths.append(path)

    fig, axes = plt.subplots(len(judge_ids), 1, figsize=(10, max(4, 3 * len(judge_ids))), squeeze=False)
    for axis, judge_id in zip(axes[:, 0], judge_ids):
        bottoms = [0.0] * len(METRIC_IDS)
        empty_metrics = []
        for score in range(1, 6):
            heights = []
            for metric in METRIC_IDS:
                distribution = judges[judge_id][metric]["distribution"]
                total = sum(distribution.values())
                heights.append(distribution[str(score)] / total if total else 0)
            axis.bar(range(len(METRIC_IDS)), heights, bottom=bottoms, label=str(score))
            bottoms = [bottom + height for bottom, height in zip(bottoms, heights)]
        for index, metric in enumerate(METRIC_IDS):
            if sum(judges[judge_id][metric]["distribution"].values()) == 0:
                empty_metrics.append(index)
        for index in empty_metrics:
            axis.text(index, 0.04, "N/A", ha="center", va="bottom", fontsize=9, rotation=90)
        axis.set_xticks(range(len(METRIC_IDS)), [metric.replace("_", "\n") for metric in METRIC_IDS])
        axis.set_ylim(0, 1)
        axis.set_ylabel("Share of ratings")
        axis.set_title(f"Score distributions: {judge_id}")
        axis.legend(title="Score", ncol=5, loc="upper right")
    fig.tight_layout()
    path = destination / "score_distributions.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    paths.append(path)
    return paths


def build_reports(
    results_path: str | Path,
    dataset_path: str | Path,
    output_dir: str | Path,
    human_ratings_path: str | Path | None = None,
) -> dict[str, Any]:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    records = _load_results(results_path)
    samples = read_dataset(dataset_path)
    summary = build_summary(records, samples, human_ratings_path)
    config_path = Path(results_path).parent / "run_config.json"
    run_config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    for judge_id, model in run_config.get("judges", {}).items():
        summary["judge_models"][judge_id] = {
            "provider": model.get("provider"),
            "model": model.get("model"),
            "model_metadata": model.get("model_metadata"),
        }
    for record in records:
        if record.get("judge_id") not in summary["judge_models"]:
            summary["judge_models"][record["judge_id"]] = {
                "provider": record.get("provider"),
                "model": record.get("model_requested"),
                "model_metadata": record.get("model_metadata"),
            }
    summary_path = destination / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_markdown(summary, destination / "report.md")
    _write_results_csv(records, destination / "per_sample.csv")
    summary["visualizations"] = [str(path) for path in create_visualizations(summary_path, destination)]
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary