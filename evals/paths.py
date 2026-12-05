"""Repository paths used by the eval harness. Importing this puts src/ on sys.path."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
for p in (ROOT, SRC):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

GOLDEN = ROOT / "runs" / "golden_set" / "golden_set.jsonl"
CLASSIFIER_DEV_PREDS = ROOT / "runs" / "classifier" / "llm_zeroshot" / "predictions_dev.jsonl"
SUITABILITY = {
    "dev": ROOT / "runs" / "agent" / "escalation_suitability_dev.jsonl",
    "test": ROOT / "runs" / "agent" / "escalation_suitability_test.jsonl",
}
FROZEN_FULL_PIPELINE_DEV = ROOT / "runs" / "agent" / "full_pipeline" / "dev_replies.jsonl"
END_TO_END_TEST = ROOT / "runs" / "evaluation" / "end_to_end_test.jsonl"
FROZEN_METRICS = ROOT / "runs" / "evaluation" / "metrics.json"
INTENTS_YAML = ROOT / "configs" / "intents.yaml"

# Read-only caches written by notebooks 06 (generation, judges). The harness
# loads them into memory and never appends to them.
GEN_CACHE = ROOT / "cache" / "generated_replies.jsonl"
JUDGE_CACHE = ROOT / "cache" / "judge_scores.jsonl"

SCENARIOS = Path(__file__).resolve().parent / "scenarios.jsonl"
RUNS_OUT = ROOT / "runs" / "eval_harness"
