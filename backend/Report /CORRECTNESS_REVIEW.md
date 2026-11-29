# Separate Groq evaluation and human correctness review

Offline lesson judging now requires **JUDGE_GROQ_API_KEY**. It does not reuse
GROQ_API_KEY or LLM_API_KEY. Put the new credential in the existing blank slot in
`backend/.env`; keep generation credentials as they are. The API endpoint stays
`https://api.groq.com/openai/v1`; a separate key does not require a different URL.
Optional judge model override: `JUDGE_PRIMARY_MODEL=openai/gpt-oss-120b`.
This change applies to the offline lesson judge, not live written-answer grading.

## Files prepared from your nine saved lessons

- `evaluation_results/correctness_review/human_correctness_review.md`: readable
  inputs, complete saved outputs and review checklist for every sample.
- `evaluation_results/correctness_review/human_correctness.csv`: blank human
  scores, compatible with the existing agreement report.
- `evaluation_results/correctness_review/dataset.jsonl`: separate copy for adding
  independently checked reference passages/provenance. Original pilot files are preserved.

## Run the evaluation yourself

From `backend/`, after adding the new key:

```bash
../.venv/bin/python -m llm_judge.cli models --providers groq
```

First have a reviewer check sources and fill each sample's `reference_evidence`
in the review dataset. Each reference can contain `source` (URL or book/page),
`passage`, `verified_by` and `verified_at`. Provide enough evidence for material
claims, flashcards and quiz keys; a topic name or a second generated answer is
not verified evidence. Reference presence is checked by code; authenticity and
sufficiency still require independent review.

The human should fill `score_factual_correctness` (1–5, blank for insufficient
evidence) and `comment` in the CSV without seeing the AI scores. The worksheet
contains the rubric; other metric scores are optional. Human ratings and source
evidence are separate: filling a score cell does not attach references to a dataset.

Then run:

```bash
../.venv/bin/python evaluate_correctness.py
```

The script uses only the primary Groq judge and the separate evaluation key,
defaults to two assessments per lesson, and creates
`evaluation_results/correctness_review/groq_results/` with JSONL/CSV scores,
report, summary and charts. It stops before inference if any sample lacks
reference evidence. It requires a fresh output directory; for another experiment
use `--output-dir evaluation_results/correctness_review/groq_results_v2`.

To compare those AI ratings with independently completed human scores:

```bash
../.venv/bin/python -m llm_judge.cli report --dataset evaluation_results/correctness_review/dataset.jsonl --results evaluation_results/correctness_review/groq_results/per_sample.jsonl --output-dir evaluation_results/correctness_review/comparison --human-ratings evaluation_results/correctness_review/human_correctness.csv
```

The report calculates weighted kappa on available pairs. Scores generated with
Groq are AI judgments, not human testing. No new API evaluation or human scores
were generated during setup.

For ordinary lesson-quality judging before references are available, use the
existing CLI with a fresh output directory; correctness will remain N/A:

```bash
../.venv/bin/python -m llm_judge.cli run --dataset evaluation_results/correctness_review/dataset.jsonl --output-dir evaluation_results/correctness_review/quality_only --judges primary --repetitions 2
```
