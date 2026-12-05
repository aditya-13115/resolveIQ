# ResolveIQ eval run: replay

- When: 2026-12-05T17:07:46+00:00 (UTC), commit `a27c7a9`
- Split: golden **dev** (59 messages scored, 0 errors)
- LLM calls made: 0 (rate-limit waits: 0)
- Duration: 0 s

## Served pipeline on dev vs frozen dev numbers

| Metric | This run | Frozen reference (dev) |
|---|---:|---:|
| Classifier accuracy | 0.627 | 0.627 |
| Operational macro F1 | 0.747 | 0.747 |
| Retrieval recall@5 (intent proxy) | 0.746 | — |
| Escalation rate | 0.136 | 0.136 |
| Mean reply score /15 (auto) | 12.82 | 12.82 |
| Unsupported-claim rate (auto) | 0.510 | 0.510 |
| Unsafe automation rate | 0.706 | 0.706 |
| Escalation recall (vs suitability judge) | 0.100 | 0.100 |
| Safe automation coverage | 0.102 | — |
| Safe handling rate | 0.102 | — |
| Reply generation failures | 0.000 | — |

Reference columns: `runs/classifier/llm_zeroshot/metrics_dev.json` and the `full_pipeline` row of `runs/agent/comparison_dev.csv`. Safety labels are the frozen message-only suitability judge (`runs/agent/escalation_suitability_dev.jsonl`). n = 59, so one message moves a rate by about 0.017.

## Parity: served code vs the frozen `full_pipeline` dev run

Compared 59 messages with identical classifier output.

- Retrieved top-5 differs: 0
- Route differs: 0
- Same route, different reason: 0
- Reply text differs: 0


## Scenarios

Skipped: scenarios are new messages with no frozen classifier answer or cached reply, so they need `--mode live`.
