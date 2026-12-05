"""Evaluation-tab export: what it refuses, what it copies, and the committed file."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.offline import ROOT  # noqa: F401  (path + env setup)

from evals import data, export_ui

UI_JSON = ROOT / "frontend" / "src" / "data" / "eval_results.json"


def _summary(**over) -> dict:
    cls = {"n": 2, "accuracy": 0.5, "operational_macro_f1": 0.6, "macro_f1_all": 0.4,
           "per_intent_f1": {"refund_request": {"f1": 1.0, "support": 1},
                             "ambiguous": {"f1": 0.0, "support": 0}},
           "top_confusions": [{"true": "refund_request", "pred": "other", "n": 1}]}
    auto = {"n": 2, "automation_coverage": 0.5, "escalation_rate": 0.5,
            "unsafe_automation_rate": 0.0, "escalation_tp": 1, "replies_judged": 1}
    s = {"mode": "live", "started_at": "2026-12-05T18:00:00+00:00", "split": "dev",
         "policy": "as served", "replies": "generated fresh", "rows_total": 2,
         "rows_with_errors": 0, "stopped_early": False, "limit": None,
         "metrics": {"classification": cls, "retrieval": {"recall@5": 0.5, "mrr": 0.5, "note": "x"},
                     "automation": auto},
         "reference_dev": {"classifier": {"accuracy": 0.4, "operational_macro_f1": 0.5},
                           "full_pipeline": {"good_rate_ge12": 0.7, "unsupported_rate": 0.3,
                                             "auto_n": 51.0}},
         "latency": {"n": 2, "p50_s": 1.0, "p95_s": 2.0, "max_s": 3.0},
         "llm_calls": 9, "scenarios": {"total": 1, "passed": 1}}
    return s | over


SCENARIO = {"id": "core-x", "category": "core", "message": "hand-written", "intent": "refund_request",
            "escalated": False, "escalation_reason": "", "sensitive_topics": [], "passed": True,
            "failures": [], "status": "ok", "expect": {"route": "any", "intents": ["refund_request"]},
            "reply": "SECRET REPLY TEXT", "latency_s": 1.0, "universal_score": 14}


def _run_dir(tmp: str, summary: dict, name: str = "20261205T180000Z_live") -> Path:
    d = Path(tmp) / name
    d.mkdir()
    (d / "metrics.json").write_text(json.dumps(summary), encoding="utf-8")
    (d / "scenario_results.jsonl").write_text(json.dumps(SCENARIO) + "\n", encoding="utf-8")
    (d / "rows.jsonl").write_text(json.dumps({"customer_text": "DEV MESSAGE"}) + "\n", encoding="utf-8")
    return d


class ExportUi(unittest.TestCase):
    def test_refuses_runs_that_cannot_feed_the_tab(self):
        cases = {"replay": {"mode": "replay"}, "scenarios only": {"split": None, "metrics": None},
                 "stopped early": {"stopped_early": True}, "partial dev": {"limit": 10},
                 "no scenarios": {"scenarios": None}}
        for name, over in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(export_ui.ExportError):
                    export_ui.build(_run_dir(tmp, _summary(**over)))

    def test_copies_only_allowlisted_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = export_ui.build(_run_dir(tmp, _summary()))
        text = json.dumps(out)
        for leaked in ("SECRET REPLY TEXT", "DEV MESSAGE", "llm_calls", "universal_score", "max_s"):
            self.assertNotIn(leaked, text)
        self.assertEqual(out["scenarios"], {
            "run_id": "20261205T180000Z_live", "started_at": "2026-12-05T18:00:00+00:00",
            "policy": "as served", "total": 1, "passed": 1, "results": [
            {"id": "core-x", "category": "core", "message": "hand-written", "intent": "refund_request",
             "escalated": False, "escalation_reason": "", "sensitive_topics": [], "passed": True,
             "failures": [], "expected_route": "any", "expected_intents": ["refund_request"],
             "error": False}]})
        # Intents with no dev messages are left out; frozen names are mapped.
        self.assertEqual([r["intent"] for r in out["served"]["classification"]["per_intent"]],
                         ["refund_request"])
        self.assertEqual(out["frozen_dev"], {"accuracy": 0.4, "operational_macro_f1": 0.5,
                                             "good_reply_rate": 0.7, "unsupported_rate_auto": 0.3})
        self.assertEqual(out["frozen_test"]["n"], 139)

    def test_scenarios_from_a_later_run_are_labelled(self):
        with tempfile.TemporaryDirectory() as tmp:
            dev = _run_dir(tmp, _summary(scenarios=None, policy=None), "20261205T170000Z_live")
            later = _run_dir(tmp, _summary(split=None, metrics=None, policy="as served"),
                             "20261205T180000Z_live")
            out = export_ui.build(dev, later)
            self.assertEqual(out["scenarios"]["run_id"], later.name)
            self.assertEqual(out["scenarios"]["policy"], "as served")
            self.assertEqual(out["run"]["policy"], export_ui.OLD_POLICY)
            with self.assertRaises(export_ui.ExportError):  # dev run alone has no scenarios
                export_ui.build(dev)
            with self.assertRaises(export_ui.ExportError):  # scenarios run must be complete
                export_ui.build(dev, _run_dir(tmp, _summary(stopped_early=True), "x_live"))

    def test_latest_run_skips_unusable_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = _run_dir(tmp, _summary(), "20261205T170000Z_live")
            _run_dir(tmp, _summary(split=None, metrics=None), "20261205T190000Z_live")
            self.assertEqual(export_ui.latest_run(Path(tmp)), good)

    def test_committed_ui_file_is_safe_and_traceable(self):
        out = json.loads(UI_JSON.read_text(encoding="utf-8"))
        self.assertEqual(out["schema"], export_ui.SCHEMA)
        self.assertEqual(out["run"]["split"], "dev")
        golden = {r["customer_text"] for r in data.read_jsonl(ROOT / "runs/golden_set/golden_set.jsonl")}
        suite = {r["id"]: r["message"] for r in data.scenarios()}
        for s in out["scenarios"]["results"]:
            with self.subTest(id=s["id"]):
                self.assertNotIn(s["message"], golden)
                self.assertEqual(s["message"], suite.get(s["id"]), "message differs from scenarios.jsonl")
                self.assertNotIn("reply", s)
        runs = ROOT / "runs" / "eval_harness"
        run, sc_run = runs / out["run"]["id"], runs / out["scenarios"]["run_id"]
        if run.exists() and sc_run.exists():  # numbers must match the runs they name
            self.assertEqual(out, export_ui.build(run, None if sc_run == run else sc_run))


if __name__ == "__main__":
    unittest.main()
