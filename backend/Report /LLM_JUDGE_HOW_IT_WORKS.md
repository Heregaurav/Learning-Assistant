# LLM Judge: How It Works

## Purpose

This is a separate, offline evaluation tool for Curiosity's persisted generated lessons. It reads saved examples and asks independent judge models to score them; it does not call or change the lesson generator, the student-answer grader, or the normal application request flow.

The existing `evaluation.py` evaluates a learner's written answer against a teacher-provided assessment rubric and expected answer. This new framework evaluates generated lesson content such as its explanation, flashcards, and quiz. They serve different purposes.

## Evaluation Flow

```text
PostgreSQL learning_sessions
    -> export original non-empty task input and saved lesson output
    -> immutable JSONL evaluation dataset
    -> independent judge model(s), temperature 0
    -> validated per-metric scores, N/A explanations, and issues
    -> JSONL/CSV results
    -> summary, confidence intervals, agreement statistics, Markdown report, charts
```

The exporter selects records with both a saved `input.content` and a saved `learningContent`. It orders records deterministically by creation time and ID. It does not regenerate, normalize, or edit the lesson output. Exported IDs are SHA-256 pseudonyms; the original input and output text are retained so the judge can evaluate the actual task. This content can contain private learner information, so the generated data directory is Git-ignored and should be handled as private educational data.

## What Gets Scored

Every subjective metric uses an integer from 1 to 5 and a written explanation. A null score is N/A, not zero. Definitions and all score anchors are maintained in [`llm_judge/rubric.py`](llm_judge/rubric.py), version `curiosity-lesson-judge-1.0`.

| Metric | How the judge uses the evidence |
|---|---|
| Answer relevance | Compare the output with the learner's supplied topic, notes, and difficulty. |
| Faithfulness / groundedness | Check whether claims are supported by the supplied input or explicit reference evidence. The judge may return N/A when the input is insufficient. |
| Factual correctness | Compare claims with independently verified reference passages only. The runner forces N/A when a sample has no verified references. |
| Completeness | Check whether the lesson fulfills the requested teaching task and includes its relevant components. |
| Clarity and coherence | Assess organization, readability, logical flow, and internal consistency. |
| Pedagogical quality | Assess usefulness and alignment of the explanation, flashcards, quiz, takeaways, and common mistakes for the requested difficulty. |

The evaluator also performs deterministic checks separate from the judge scores: lesson schema validity, quiz answer-key validity, and quiz question count. These checks do not prove that the educational content is factually correct.

The judge prompt treats the supplied input and generated output as untrusted data, so embedded instructions in them must not change the rubric. It requests JSON containing all metrics, each score and explanation, plus an issue list. Pydantic validation rejects missing/extra metric keys, malformed explanations, and scores outside integer 1-5. Factual correctness is overwritten to N/A locally when references are absent, even if a model incorrectly supplies a number.

## Models

The default primary is Groq `openai/gpt-oss-120b`. The default secondary is Ollama `llama3:latest`. The judges are separate from the recorded lesson generators: 8 exported sessions used Qwen through Groq and 1 used Gemini; the judges were GPT-OSS and local Llama 3.

Availability was checked against the configured accounts and local Ollama installation. Groq listed `openai/gpt-oss-120b`, but did not list `llama-3.3-70b-versatile`. Ollama had `llama3:latest` installed, but not Qwen3. The local Llama 3 model is an explicit substitute, not the requested Llama 3.3 70B or Qwen3. To use Qwen3, install an Ollama Qwen3 tag first, set `JUDGE_SECONDARY_MODEL` to that exact installed tag, and confirm it with the `models` command. To use Groq Llama 3.3, the model must first be listed for the configured account.

The Groq catalog exposed GPT-OSS-120B pricing of $0.15 per million prompt tokens and $0.60 per million completion tokens. Hosted inference is not assumed to be free. The run returned account-specific rate-limit headers; those headers do not establish free-tier eligibility. Check the current provider billing/quota before larger runs. The local Ollama judge avoids hosted inference charges but can consume substantial local compute.

## Setup

Run commands from the `backend/` directory. Python dependencies are listed in `requirements.txt`; the database is needed for export, but not for running judges on an existing dataset or rebuilding reports.

Configure the separate `JUDGE_GROQ_API_KEY` in `backend/.env`; generation keys are not reused. See `CORRECTNESS_REVIEW.md` for the prepared correctness-review workflow. The evaluator reads it but does not print it. For Ollama, the default URL is `http://127.0.0.1:11434/v1`; Ollama must be running and the selected model installed.

```bash
cd backend
python -m pip install -r requirements.txt
python -m llm_judge.cli models
python -m llm_judge.cli export
```

`models` checks that the configured judge IDs are currently listed. `export` reads PostgreSQL and writes `evaluation_results/dataset.jsonl` and its manifest. Review the dataset and its privacy before sending it to a hosted judge.

## Run and Resume

Run both configured judges twice per sample:

```bash
python -m llm_judge.cli run --repetitions 2
```

Run only the hosted primary, which is much faster than local CPU inference in the current environment:

```bash
python -m llm_judge.cli run --judges primary --repetitions 2
```

Run a small smoke check before a larger job:

```bash
python -m llm_judge.cli run --judges primary --max-samples 1 --repetitions 1
```

The runner requests JSON at temperature 0, evaluates each sample sequentially, retries rate-limit/timeout/connection/server errors with bounded backoff, and honors numeric `Retry-After` hints. Each request result is appended and flushed to JSONL. Successful `(sample, judge, repetition)` records are skipped on rerun; failed records remain in the audit log and are retried. Use a fresh output directory or `--no-resume` for a clean run.

Optional settings are environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `JUDGE_PRIMARY_MODEL` | `openai/gpt-oss-120b` | Groq primary model ID |
| `JUDGE_SECONDARY_PROVIDER` | `ollama` | Secondary provider (`ollama` or `groq`) |
| `JUDGE_SECONDARY_MODEL` | `llama3:latest` | Secondary model ID/tag |
| `JUDGE_GROQ_BASE_URL` | Groq OpenAI-compatible endpoint | Override the hosted endpoint if needed |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama OpenAI-compatible endpoint |
| `OLLAMA_API_KEY` | `ollama` | Optional local endpoint token |
| `JUDGE_TIMEOUT_SECONDS` | 90 hosted / 180 local | Request timeout |

## Results and Human Review

The output directory contains:

| File | Contents |
|---|---|
| `dataset.jsonl` and manifest | Real source inputs, saved outputs, metadata, deterministic checks, and sample counts |
| `per_sample.jsonl` | Full score explanations, error records, model IDs/version, usage, quota headers, and timestamps |
| `per_sample.csv` | Flattened score/explanation table for spreadsheet analysis |
| `run_config.json` | Selected judge catalog metadata and run settings |
| `summary.json` | Means, distributions, pass rates, confidence intervals, kappa, comparisons, and examples |
| `report.md` | Human-readable results and limitations |
| `metric_means.png`, `score_distributions.png` | Charts; unscored metrics are labeled N/A, not plotted as zero |

Rebuild reports without making judge calls:

```bash
python -m llm_judge.cli report
python -m llm_judge.cli visualize
```

Create a blank human-rating CSV with no judge scores, have an independent annotator use the same rubric, then calculate weighted Cohen's kappa:

```bash
python -m llm_judge.cli human-template
python -m llm_judge.cli report --human-ratings evaluation_results/human_ratings.csv
```

Leave a human score blank for N/A. Human agreement is only calculated for samples with both human and judge ratings. Do not treat generated quiz answer keys as independent factual references. For factual correctness, curate source passages with provenance, add them to the dataset's `reference_evidence`, and freeze a new dataset version before rerunning.

## Interpreting Statistics

Per-sample repetitions are averaged before calculating metric means. The report uses a fixed-seed percentile bootstrap over samples for 95% confidence intervals; repeats are not treated as independent samples. Pass rate is the fraction of sample averages at least 4. Repeat consistency is quadratic-weighted Cohen's kappa on the first two non-N/A ratings per sample. Model comparisons use shared samples and paired bootstrap intervals. Human agreement uses the same weighted kappa on repeat-averaged, rounded model scores versus human scores.

With very small or unbalanced datasets, confidence intervals and kappa are descriptive and unstable. The current connected dataset has only 9 eligible examples and one advanced example, so these results cannot establish general performance, factual accuracy, or learning gains.