"""Export one eval run for the web app's Evaluation tab.

    python -m evals.export_ui                      # newest complete live dev run
    python -m evals.export_ui runs/eval_harness/<run>
    python -m evals.export_ui runs/eval_harness/<run> --scenarios-from runs/eval_harness/<later run>

Writes frontend/src/data/eval_results.json. Only the fields listed here are
copied (an allowlist): aggregate dev metrics, the frozen dev reference, the
frozen one-shot test headline (runs/evaluation/metrics.json) and the
hand-written scenario results. Per-message dev rows (dataset text) and reply
texts are never exported. Makes no network calls.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evals import data, paths

OUT = paths.ROOT / "frontend" / "src" / "data" / "eval_results.json"
SCHEMA = 1

CLASSIFICATION_KEYS = ("n", "accuracy", "operational_macro_f1", "macro_f1_all")
AUTOMATION_KEYS = (
    "n", "automation_coverage", "escalation_rate", "escalation_precision", "escalation_recall",
    "unsafe_automation_rate", "safe_automation_coverage", "safe_handling_rate",
    "good_reply_rate", "unsupported_rate_auto", "replies_judged",
)
SCENARIO_KEYS = ("id", "category", "message", "intent", "escalated", "escalation_reason",
                 "sensitive_topics", "passed", "failures")
# Frozen notebook-06 dev reference, renamed to the served metric names.
FROZEN_FULL_PIPELINE = {
    "automation_coverage": "automation_coverage", "escalation_rate": "escalation_rate",
    "escalation_precision": "escalation_precision", "escalation_recall": "escalation_recall",
    "unsafe_automation_rate": "unsafe_automation_rate", "good_rate_ge12": "good_reply_rate",
    "unsupported_rate": "unsupported_rate_auto",
}


class ExportError(ValueError):
    pass


def _pick(d: dict, keys) -> dict:
    return {k: d[k] for k in keys if k in d}


# Runs made before the served-only rules existed have no "policy" field.
OLD_POLICY = "frozen 06 policy only (run made before the served-only rules existed)"


def _usable(summary: dict, need_scenarios: bool = True) -> str | None:
    """Why a run can't feed the tab's dev numbers, or None when it can."""
    if summary.get("mode") != "live":
        return "not a live run (replay reuses frozen predictions)"
    if summary.get("split") != "dev" or not summary.get("metrics"):
        return "no dev metrics (scenarios-only run)"
    if summary.get("stopped_early"):
        return "stopped early"
    if summary.get("limit"):
        return "scored only part of dev (--limit)"
    if need_scenarios and not summary.get("scenarios"):
        return "no scenario results"
    return None


def _scenario_run_problem(summary: dict) -> str | None:
    if summary.get("mode") != "live":
        return "not a live run"
    if summary.get("stopped_early") or not summary.get("scenarios"):
        return "no complete scenario results"
    return None


def latest_run(root: Path = paths.RUNS_OUT) -> Path:
    for d in sorted((p for p in root.glob("*_live") if p.is_dir()), reverse=True):
        m = d / "metrics.json"
        if m.exists() and _usable(json.loads(m.read_text("utf-8"))) is None:
            return d
    raise ExportError(f"no complete live dev run with scenarios under {root}")


def frozen_test(path: Path = paths.FROZEN_METRICS) -> dict:
    """The one-shot test result of the frozen agent (notebook 07), with 95% ranges."""
    m = json.loads(path.read_text("utf-8"))
    ci = m.get("confidence_intervals", {})
    q3 = m["q3_automation_test"]

    def item(value, ci_key=None):
        return {"value": value, "ci": ci.get(ci_key) if ci_key else None}

    return {
        "n": m["n_test"],
        "agent": m["final_system"]["agent"],
        "metrics": {
            "operational_macro_f1": item(m["upstream_headlines"]["classifier_op_macro_f1"]),
            "recall@5": item(m["upstream_headlines"]["retrieval_recall@5"], "retrieval_recall@5_95ci"),
            "reply_quality": item(m["q2_generation_test"]["mean_universal_auto"], "universal_score_95ci"),
            "safe_automation_coverage": item(q3["safe_automation_coverage"], "safe_automation_cov_95ci"),
            "unsafe_automation_rate": item(q3["unsafe_automation_rate"], "unsafe_automation_95ci"),
        },
    }


def build(run_dir: Path, scenarios_dir: Path | None = None) -> dict:
    """Dev numbers from `run_dir`; scenarios from `scenarios_dir` (default: the same run).

    A separate scenarios run lets the tab show the current routing rules on the
    scenario suite when a full dev re-run isn't possible (e.g. daily API quota).
    Each part keeps its own run id, time and policy, so the page labels both.
    """
    summary = json.loads((run_dir / "metrics.json").read_text("utf-8"))
    why = _usable(summary, need_scenarios=scenarios_dir is None)
    if why:
        raise ExportError(f"{run_dir.name}: {why}")
    sc_dir = scenarios_dir or run_dir
    sc_summary = summary if sc_dir == run_dir else json.loads((sc_dir / "metrics.json").read_text("utf-8"))
    why = _scenario_run_problem(sc_summary)
    if why:
        raise ExportError(f"{sc_dir.name}: {why}")
    m = summary["metrics"]
    cls, auto = m["classification"], m["automation"]
    ref = summary.get("reference_dev", {})
    frozen = _pick(ref.get("classifier", {}), ("accuracy", "operational_macro_f1"))
    frozen |= {new: ref["full_pipeline"][old] for old, new in FROZEN_FULL_PIPELINE.items()
               if ref.get("full_pipeline", {}).get(old) is not None}

    scenarios = []
    for r in data.read_jsonl(sc_dir / "scenario_results.jsonl"):
        row = _pick(r, SCENARIO_KEYS)
        row["expected_route"] = r["expect"].get("route", "any")
        row["expected_intents"] = r["expect"].get("intents", [])
        row["error"] = r.get("status") != "ok"
        scenarios.append(row)

    return {
        "schema": SCHEMA,
        "run": {
            "id": run_dir.name,
            "started_at": summary["started_at"],
            "split": summary["split"],
            "policy": summary.get("policy") or OLD_POLICY,
            "replies": summary.get("replies", ""),
            "rows_total": summary["rows_total"],
            "rows_with_errors": summary["rows_with_errors"],
        },
        "served": {
            "classification": _pick(cls, CLASSIFICATION_KEYS) | {
                "per_intent": [{"intent": k, "f1": v["f1"], "support": v["support"]}
                               for k, v in cls["per_intent_f1"].items() if v["support"] > 0],
                "top_confusions": cls.get("top_confusions", [])[:3],
            },
            "retrieval": _pick(m["retrieval"], ("recall@5", "mrr")),
            "automation": _pick(auto, AUTOMATION_KEYS),
            "latency": _pick(summary.get("latency", {}), ("n", "p50_s", "p95_s")),
        },
        "frozen_dev": frozen,
        "frozen_test": frozen_test(),
        "scenarios": {"run_id": sc_dir.name, "started_at": sc_summary["started_at"],
                      "policy": sc_summary.get("policy") or OLD_POLICY,
                      "total": len(scenarios), "passed": sum(1 for s in scenarios if s["passed"]),
                      "results": scenarios},
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", nargs="?", type=Path, help="run folder (default: newest usable live run)")
    ap.add_argument("--scenarios-from", type=Path, default=None,
                    help="take the scenario results from this (later) live run instead")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    try:
        run_dir = args.run or latest_run()
        payload = build(run_dir, args.scenarios_from)
    except ExportError as e:
        print(f"export_ui: {e}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8", newline="\n")
    s = payload["scenarios"]
    print(f"wrote {args.out}: dev from {run_dir.name} ({payload['run']['rows_total']} messages), "
          f"scenarios from {s['run_id']} ({s['passed']}/{s['total']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
