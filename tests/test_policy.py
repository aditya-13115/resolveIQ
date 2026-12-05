"""Escalation policy: rule order, thresholds and calibration lookup."""
from __future__ import annotations

import unittest

from tests.offline import ROOT  # noqa: F401  (path setup)

import pandas as pd

from support_agent.escalation.policy import EscalationConfig, calibrate_confidence, decide

CFG = EscalationConfig(tau_c=0.40, tau_m=0.15)


def row(**over):
    base = {"pred_intent": "delay_compensation", "confidence": 0.9,
            "confidence_calibrated": 0.8, "alternative_confidence": 0.1,
            "corpus_coverage": 1}
    return base | over


class Decide(unittest.TestCase):
    def test_clean_row_is_auto_handled(self):
        self.assertEqual(decide(row(), CFG), (False, ""))

    def test_rules_fire_in_declared_order(self):
        # Every rule would fire; the first declared one must win.
        bad = row(pred_intent="other", corpus_coverage=0,
                  confidence_calibrated=0.1, confidence=0.5, alternative_confidence=0.45)
        self.assertEqual(decide(bad, CFG), (True, "intent_other_or_ambiguous"))
        self.assertEqual(decide(bad | {"pred_intent": "refund_request"}, CFG),
                         (True, "corpus_coverage_zero"))
        self.assertEqual(decide(bad | {"pred_intent": "refund_request", "corpus_coverage": 1}, CFG),
                         (True, "low_calibrated_confidence"))
        self.assertEqual(decide(bad | {"pred_intent": "refund_request", "corpus_coverage": 1,
                                       "confidence_calibrated": 0.9}, CFG),
                         (True, "low_margin"))

    def test_ambiguous_escalates(self):
        self.assertEqual(decide(row(pred_intent="ambiguous"), CFG), (True, "intent_other_or_ambiguous"))

    def test_threshold_boundaries_are_inclusive_for_auto(self):
        self.assertFalse(decide(row(confidence_calibrated=0.40), CFG)[0])
        self.assertTrue(decide(row(confidence_calibrated=0.3999), CFG)[0])
        self.assertFalse(decide(row(confidence=0.65, alternative_confidence=0.50), CFG)[0])
        self.assertTrue(decide(row(confidence=0.64, alternative_confidence=0.50), CFG)[0])

    def test_rules_can_be_switched_off(self):
        lax = EscalationConfig(tau_c=0.0, tau_m=-1.0, escalate_on_other_or_ambiguous=False,
                               escalate_on_zero_coverage=False)
        self.assertEqual(decide(row(pred_intent="other", corpus_coverage=0), lax), (False, ""))

    def test_missing_fields_fail_safe(self):
        # Missing confidences default to 0.0, which escalates.
        self.assertTrue(decide({"pred_intent": "refund_request"}, CFG)[0])


class Calibrate(unittest.TestCase):
    def test_nearest_bin_lookup(self):
        table = pd.DataFrame({"mean_conf": [0.3, 0.6, 0.9], "emp_acc": [0.1, 0.5, 0.8]})
        self.assertEqual(calibrate_confidence(0.62, table), 0.5)
        self.assertEqual(calibrate_confidence(0.99, table), 0.8)

    def test_bad_input_is_zero(self):
        table = pd.DataFrame({"mean_conf": [0.5], "emp_acc": [0.5]})
        self.assertEqual(calibrate_confidence(None, table), 0.0)
        self.assertEqual(calibrate_confidence("x", table), 0.0)
        self.assertEqual(calibrate_confidence(float("nan"), table), 0.0)

    def test_frozen_reliability_table_reproduces_agent_predictions(self):
        table = pd.read_csv(ROOT / "runs/classifier/reliability_for_escalation.csv")
        import json
        with open(ROOT / "runs/agent/predictions_test.jsonl", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                self.assertAlmostEqual(calibrate_confidence(r["confidence"], table),
                                       r["confidence_calibrated"], places=9)


if __name__ == "__main__":
    unittest.main()
