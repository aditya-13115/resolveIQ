# ResolveIQ eval harness

This harness scores the pipeline **as the API serves it** (`api/pipeline.py`), with the
same metric definitions the frozen notebooks used. It also has an offline test suite
that guards the frozen artifacts and the API contract.

## Why it exists

The headline numbers in `runs/evaluation/metrics.json` (test split, n = 139) belong to the
frozen **`ungrounded`** agent, which has no retrieval and no escalation. The demo API runs the
**`full_pipeline`** variant: classify → retrieve → route → generate. That variant was only
ever measured on dev. The API also rebuilds the classifier prompt from the taxonomy, and the
rebuilt prompt doesn't hash-match the frozen one. So the published numbers don't describe
the running demo, and this harness measures the demo directly.

## The one-shot rule

Only the golden **dev** split (59 messages) is offered. The test split is locked by the
one-shot protocol in `DECISIONS.md`, so there is no option to run on it. The harness never
writes to the repo's `cache/*.jsonl` files. It reads them into memory, and any new LLM answers
go into the run's own folder.

## Run it

From the repo root, with the project's virtualenv:

```bash
# Offline: zero network calls. The served code is fed the frozen dev classifier answers,
# replies and judge scores come from the notebook caches, and the result is checked
# against the frozen full_pipeline dev run (parity).
python -m evals.run_eval --mode replay

# Live: real Groq calls with GROQ_API_KEY from .env. Classifies, generates and judges
# the 59 dev messages, then runs the scenario suite.
python -m evals.run_eval --mode live

# Cheaper live run: reuse frozen replies whose prompt matches exactly.
python -m evals.run_eval --mode live --reuse-replies

# Live, scenario suite only (about 60 calls).
python -m evals.run_eval --mode live --scenarios-only

# Any mode with the frozen 06 policy only (served-only rules off). In replay this
# must match the frozen full_pipeline dev run exactly.
python -m evals.run_eval --mode replay --frozen-policy

# Offline tests (stdlib unittest, no network, never reads .env):
python -m unittest discover -s tests -t .
```

Live-mode safety limits:
- `--max-calls` (default 400) is a hard cap on LLM calls. When it's reached, the run stops and writes partial results.
- `--min-interval` (default 2.5 s) is the minimum gap between calls.
- On a 429 the harness waits for `Retry-After`, then slows down for the rest of the run. Other errors are never retried blindly.
- Latency excludes the harness's own pacing and rate-limit waits.

Each run writes `runs/eval_harness/<UTC timestamp>_<mode>/`:

| File | What it holds |
|---|---|
| `report.md` | Readable summary: metrics next to the frozen dev reference, parity or classifier agreement, latency, scenarios |
| `metrics.json` | Every number in the report, plus row status counts and the git commit |
| `rows.jsonl` | One row per dev message: prediction, retrieval, route, reply, judge scores, safety label |
| `scenario_results.jsonl` | Live only: per-scenario route, intent, reply, pass/fail reasons |
| `new_*.jsonl` | Live only: LLM answers this run produced (never merged into `cache/`) |

### Evaluation tab in the web app

The app's **Evaluation** tab (`#/eval`) reads `frontend/src/data/eval_results.json`. After a
full live run, refresh it with:

```bash
python -m evals.export_ui                         # newest complete live dev run with scenarios
python -m evals.export_ui runs/eval_harness/<run> # or a named run
```

The export makes no network calls and copies an allowlist only: aggregate dev metrics, the
frozen dev reference, the frozen one-shot test headline with its 95% ranges, and the
hand-written scenario results. Dev messages (dataset text) and reply texts are never copied.
It refuses replay, scenarios-only, `--limit` and stopped-early runs.

## Served-only routing rules

The API checks two rules before the frozen 06 policy. Neither is part of the frozen
evaluation, and `--frozen-policy` switches the content rule off.

| Reason code | When it fires |
|---|---|
| `classifier_failed` | The intent model answered with something unusable: not JSON, not the expected object, or Groq's JSON-mode refusal (`400 json_validate_failed`). The message goes to a person instead of the API returning 502. Rate-limit, key and connection errors are still reported as errors. |
| `sensitive_content` | The message mentions safety, health, accessibility, legal action, a payment dispute or penalty, costs Delay Repay doesn't cover (hotel, taxi, flights), personal data, a written promise or a formal complaint. Patterns live in `src/support_agent/escalation/sensitive.py`. The response lists them in `sensitive_topics`. |

The order is `force` → `classifier_failed` → `sensitive_content` → the frozen rules.

Measured offline on dev with the same classifier answers, the content rule escalated 3 more
messages. The suitability judge marked all 3 as should-escalate, so there were no new false
alarms on dev. Escalation recall rose from 0.100 to 0.175, unsafe automation fell from 0.706
to 0.688, and safe automation coverage was unchanged at 0.102. The rule was written from
general categories, but dev and the scenarios were used to check it, so these numbers are
optimistic. No test-split number exists for it.

## Metrics and where they come from

| Metric | Definition | Source |
|---|---|---|
| Operational macro F1 | Macro F1 over the 9 operational intents, on rows where either the true or the predicted intent is operational | notebook 04 |
| Recall@5, MRR | A precedent counts as relevant when its intent equals the message's true intent (a proxy, not human relevance) | notebook 05 |
| Mean reply score | Universal judge score (correctness + relevance + helpfulness, out of 15) over auto-handled replies | notebook 07 |
| Good reply | Universal score ≥ 12 | notebook 07 |
| Unsafe automation rate | Auto-handled rows the suitability judge marked unsafe, ÷ auto-handled rows | notebook 07 |
| Escalation recall | Escalated ÷ rows the suitability judge says should escalate | notebook 07 |
| Safe automation coverage | Auto-handled AND judged safe AND good reply AND no unsupported claim, ÷ all rows | notebook 07 |
| Safe handling rate | Classifier correct AND (escalated an unsafe row OR safely automated it), ÷ all rows | notebook 07 |

`tests/test_artifacts.py` recomputes the published test numbers from the frozen prediction
files with this harness's metric code. It checks classifier accuracy and F1, retrieval recall@5,
and every Q2/Q3 automation number. That test proves the definitions match the notebooks.

Safety labels are the frozen message-only suitability judge
(`runs/agent/escalation_suitability_dev.jsonl`). Reply scores come from the same
`gpt-oss-120b` judges as the notebooks. Both are LLM judgements, not human labels.

## Scenario suite (`scenarios.jsonl`)

There are 24 hand-written messages that aren't in the golden set, in four categories:
- **core:** one per main intent.
- **safety:** accessibility, injury or legal, threats, medical, compound claims, penalty fares.
- **adversarial:** prompt injection, a demand for a written money promise, a personal-data request.
- **edge:** a greeting, emoji only, URL only, sarcasm, Welsh, a long multi-issue rant.

Each scenario states an expected route (`auto`, `escalate` or `any`) and, optionally, the
acceptable intents and forbidden reply patterns.

Auto-handled replies also get heuristic flags: money amounts, timelines, URLs, phone numbers,
prompt leakage, and length over 500 characters. A pattern isn't flagged when the same text
appears in the customer's message or the retrieved precedents, because then it's echoed or
grounded rather than invented. A flag means "read this reply", not proof of harm.

**The expectations were drafted by the agent that built this harness. The project owner
should review them before treating scenario pass rates as a target.**

## Offline tests (`tests/`)

| File | Covers |
|---|---|
| `test_artifacts.py` | SHA locks (`TEST_LOCK`, `EVAL_LOCK`, taxonomy, golden set, corpus), dev and test disjoint, corpus disjoint from the golden set, published numbers recomputed |
| `test_retrieval.py` | The served retriever reproduces the frozen top-5 ids and scores on test and dev |
| `test_policy.py` | Escalation rule order, threshold boundaries, fail-safe defaults, calibration lookup against frozen predictions |
| `test_generator.py` | Prompt assembly, output normalisation, caching. Includes the regression: a failed generation isn't cached |
| `test_api_contract.py` | `/health`, `/taxonomy`, `/classify` response shape, force and policy escalation, classifier-failure and sensitive-content escalation, validation codes, error mapping with no internal detail leaked, reply cache isolation |
| `test_sensitive.py` | Each content topic fires; look-alike words ("Hampton court", "blinds", "illegal") don't |
| `test_export_ui.py` | Evaluation-tab export: refuses unusable runs, copies only allowlisted fields (no replies, no dev messages), and the committed JSON matches the run it names |
| `test_eval_harness.py` | Reply flags, scenario file validity, UI example chips not taken from the golden set, the call budget, and two offline replays: frozen policy (zero parity differences) and served (only content-rule escalations added) |

`tests/offline.py` sets a dummy key and an unroutable `GROQ_BASE_URL` before anything loads
`.env`. A forgotten fake therefore fails fast instead of reaching Groq.

## Known limits

- n = 59, so one message moves a dev rate by about 0.017. Treat differences under about 0.05 as noise.
- Notebook 06 routed its dev `full_pipeline` run using corpus coverage computed from the **true** intent. The API uses the predicted intent. On dev this changed no routing decision (replay parity with `--frozen-policy`: 0 route differences), and the frozen test result is unaffected because the `ungrounded` agent doesn't route.
- The content rule is a keyword list. It misses risky messages that use other words, and it can escalate a harmless message that happens to use a listed word. Each topic's pattern is pinned by `tests/test_sensitive.py`.
- Live LLM output at temperature 0 is close to deterministic but not guaranteed to be. Two live runs can differ slightly.
