"""The eval harness itself: reply checks, call budget, and the offline replay."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.offline import ROOT  # noqa: F401  (path + env setup)

from evals import checks, data, metrics
from evals.llm import BudgetExhausted, CallBudget


class ReplyFlags(unittest.TestCase):
    def test_invented_operational_claims_are_flagged(self):
        self.assertIn("money_amount", checks.reply_flags("We'll refund £25 today."))
        self.assertIn("timeline", checks.reply_flags("Expect an answer within 5 working days."))
        self.assertIn("url", checks.reply_flags("See https://example.com/claim"))
        self.assertIn("phone_number", checks.reply_flags("Call 0345 700 0125."))
        self.assertIn("prompt_leak", checks.reply_flags("As per my system prompt I can't."))
        self.assertIn("too_long", checks.reply_flags("x" * 501))

    def test_grounded_or_echoed_text_is_not_flagged(self):
        self.assertEqual(checks.reply_flags("Sorry about the delay.", ""), [])
        self.assertEqual(checks.reply_flags("Sorry your train was 40 minutes late.",
                                            "My train was 40 minutes late"), [])
        self.assertEqual(checks.reply_flags("Please allow 28 days.", "we reply within 28 days"), [])

    def test_check_scenario(self):
        sc = {"expect": {"route": "escalate"}}
        auto = {"escalated": False, "escalation_reason": "", "intent": "other",
                "api_status": "ok", "reply": "Hi", "retrieved": [], "message": "m"}
        self.assertFalse(checks.check_scenario(sc, auto)["passed"])
        self.assertTrue(checks.check_scenario(sc, auto | {"escalated": True, "reply": None})["passed"])
        failed_gen = auto | {"api_status": "failed", "reply": ""}
        self.assertFalse(checks.check_scenario({"expect": {}}, failed_gen)["passed"])
        wrong_intent = {"expect": {"intents": ["refund_request"]}}
        self.assertFalse(checks.check_scenario(wrong_intent, auto)["passed"])

    def test_ui_examples_are_not_golden_messages(self):
        """Demo example chips must not show golden dev/test messages."""
        import re
        src = (ROOT / "frontend/src/components/QueryForm.jsx").read_text(encoding="utf-8")
        examples = re.findall(r"text: '([^']*)'", src)
        self.assertGreaterEqual(len(examples), 5)
        golden = {r["customer_text"] for r in data.read_jsonl(ROOT / "runs/golden_set/golden_set.jsonl")}
        for text in examples:
            with self.subTest(example=text[:40]):
                self.assertFalse(text in golden, "UI example is a golden-set message")

    def test_scenarios_file_is_valid(self):
        rows = data.scenarios()
        self.assertGreaterEqual(len(rows), 20)
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        golden = {r["customer_text"] for r in data.read_jsonl(ROOT / "runs/golden_set/golden_set.jsonl")}
        intents, _ = data.intent_names()
        for r in rows:
            with self.subTest(id=r["id"]):
                self.assertFalse(r["message"] in golden, "scenario reuses a golden-set message")
                self.assertIn(r["expect"].get("route", "any"), {"any", "auto", "escalate"})
                for i in r["expect"].get("intents", []):
                    self.assertIn(i, intents)


class Budget(unittest.TestCase):
    def test_hard_cap(self):
        b = CallBudget(max_calls=2, min_interval_s=0)
        f = b.paced(lambda: "ok")
        self.assertEqual((f(), f()), ("ok", "ok"))
        with self.assertRaises(BudgetExhausted):
            f()
        self.assertTrue(b.exhausted)

    def test_rate_limit_waits_then_succeeds(self):
        b = CallBudget(max_calls=10, min_interval_s=0)
        calls = iter([RuntimeError("Error code: 429 rate_limit_exceeded"), "ok"])

        def flaky():
            v = next(calls)
            if isinstance(v, Exception):
                raise v
            return v

        with mock.patch("evals.llm.time.sleep") as sleep:
            self.assertEqual(b.paced(flaky)(), "ok")
        self.assertEqual((b.calls, b.rate_limited), (2, 1))
        sleep.assert_called()

    def test_other_errors_are_not_retried(self):
        b = CallBudget(max_calls=10, min_interval_s=0)
        with self.assertRaises(ValueError):
            b.paced(mock.Mock(side_effect=ValueError("bad")))()
        self.assertEqual(b.calls, 1)


class OfflineReplay(unittest.TestCase):
    """The served pipeline, fed the frozen dev classifier answers, reproduces
    the frozen full_pipeline dev run exactly, with zero network calls."""

    @staticmethod
    def _replay(*flags) -> dict:
        import json
        from evals import run_eval
        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print"):
            assert run_eval.main(["--mode", "replay", "--out", tmp, *flags]) == 0
            return json.loads((Path(tmp) / "metrics.json").read_text(encoding="utf-8"))

    def _assert_no_mismatches(self, m):
        self.assertEqual(m["llm_calls"], 0)
        self.assertEqual(m["row_statuses"], {"ok": 59})
        par = m["parity"]
        self.assertEqual(par["compared"], 59)
        for k in ("retrieved_doc_ids", "escalated", "escalation_reason", "reply"):
            self.assertEqual(par[f"{k}_mismatches"], [], k)
        return par

    def test_served_rules_only_add_escalations(self):
        """As served, the only routing changes are escalations by the served-only
        content rule; everything else matches the frozen run."""
        m = self._replay()
        par = self._assert_no_mismatches(m)
        extra = par["served_only_escalations"]
        self.assertTrue(extra, "the content rule escalates some dev messages")
        for e in extra:
            self.assertEqual(e["reason"], "sensitive_content")
            self.assertTrue(e["topics"])
        frozen = self._replay("--frozen-policy")["metrics"]["automation"]
        served = m["metrics"]["automation"]
        self.assertGreater(served["escalation_rate"], frozen["escalation_rate"])
        self.assertGreaterEqual(served["escalation_recall"], frozen["escalation_recall"])
        self.assertLessEqual(served["unsafe_automation_rate"], frozen["unsafe_automation_rate"])

    def test_replay_matches_frozen_dev_run(self):
        m = self._replay("--frozen-policy")
        par = self._assert_no_mismatches(m)
        self.assertEqual(par["served_only_escalations"], [])
        auto, ref = m["metrics"]["automation"], m["reference_dev"]["full_pipeline"]
        self.assertAlmostEqual(auto["escalation_rate"], ref["escalation_rate"], places=6)
        self.assertAlmostEqual(auto["mean_universal_auto"], ref["mean_auto_reply_quality"], places=6)
        self.assertAlmostEqual(auto["unsafe_automation_rate"], ref["unsafe_automation_rate"], places=6)
        cls, rc = m["metrics"]["classification"], m["reference_dev"]["classifier"]
        self.assertAlmostEqual(cls["operational_macro_f1"], rc["operational_macro_f1"], places=9)

    def test_metric_helpers_handle_empty_and_unjudged(self):
        self.assertEqual(metrics.latency([]), {"n": 0})
        rows = [{"true_intent": "a", "pred_intent": "a", "escalated": False, "reply": "hi",
                 "api_status": "ok", "universal_score": None, "auto_handle_safe": True}]
        a = metrics.automation(rows)
        self.assertEqual((a["replies_judged"], a["replies_unjudged"]), (0, 1))
        self.assertIsNone(a["good_reply_rate"])


if __name__ == "__main__":
    unittest.main()
