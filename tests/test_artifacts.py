"""Frozen artifacts: SHA locks hold, splits are disjoint, reported numbers trace back.

These guard the one-shot protocol in DECISIONS.md: if any frozen input or
locked prediction file changes, a test here fails.
"""
from __future__ import annotations

import hashlib
import json
import unittest

from tests.offline import ROOT

from evals import data, metrics


def sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def jload(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


class FrozenInputs(unittest.TestCase):
    def test_taxonomy_golden_corpus_hashes(self):
        agent = jload("runs/agent/chosen_agent.json")
        self.assertEqual(sha("configs/intents.yaml"),
                         (ROOT / "runs/taxonomy/intents.yaml.sha256").read_text().strip())
        self.assertEqual(sha("configs/intents.yaml"), agent["taxonomy_sha256"])
        self.assertEqual(sha("runs/golden_set/golden_set.jsonl"),
                         (ROOT / "runs/golden_set/golden_set.sha256").read_text().strip())
        self.assertEqual(sha("runs/golden_set/golden_set.jsonl"), agent["golden_sha256"])
        self.assertEqual(sha("evaluation/golden_set.jsonl"), agent["golden_sha256"],
                         "promoted copy in evaluation/ must match the frozen golden set")
        self.assertEqual(sha("runs/retrieval/corpus.jsonl"),
                         (ROOT / "runs/retrieval/corpus.sha256").read_text().strip())
        self.assertEqual(sha("runs/retrieval/corpus.jsonl"), agent["corpus_sha256"])
        self.assertEqual(sha("runs/classifier/chosen.json"), agent["classifier_sha256"])
        self.assertEqual(sha("runs/retrieval/chosen_retriever.json"), agent["retriever_sha256"])

    def test_test_locks(self):
        cls = jload("runs/classifier/TEST_LOCK.json")
        self.assertEqual(sha("runs/classifier/chosen.json"), cls["chosen_sha"])
        self.assertEqual(sha("runs/classifier/predictions_test.jsonl"), cls["test_preds_sha256"])

        ret = jload("runs/retrieval/TEST_LOCK.json")
        self.assertEqual(sha("runs/retrieval/chosen_retriever.json"), ret["chosen_sha"])
        self.assertEqual(sha("runs/retrieval/predictions_test.jsonl"), ret["predictions_sha256"])

        agent = jload("runs/agent/TEST_LOCK.json")
        self.assertEqual(sha("runs/agent/chosen_agent.json"), agent["chosen_agent_sha"])
        self.assertEqual(sha("runs/agent/predictions_test.jsonl"), agent["predictions_sha256"])

    def test_eval_lock(self):
        lock = jload("runs/agent/EVAL_LOCK.json")["artifacts"]
        files = {
            "chosen_agent": "runs/agent/chosen_agent.json",
            "predictions_test": "runs/agent/predictions_test.jsonl",
            "test_lock": "runs/agent/TEST_LOCK.json",
            "escalation_suitability_test": "runs/agent/escalation_suitability_test.jsonl",
            "universal_scores_test": "runs/agent/universal_scores_test.jsonl",
            "final_metrics": "runs/agent/final_metrics.json",
        }
        for name, rel in files.items():
            with self.subTest(artifact=name):
                self.assertEqual(sha(rel), lock[name])

    def test_splits_are_disjoint_and_sized(self):
        rows = data.read_jsonl(ROOT / "runs/golden_set/golden_set.jsonl")
        dev = {r["root_id"] for r in rows if r["split"] == "dev"}
        test = {r["root_id"] for r in rows if r["split"] == "test"}
        self.assertEqual((len(dev), len(test)), (59, 139))
        self.assertFalse(dev & test)
        corpus = {r["doc_id"] for r in data.read_jsonl(ROOT / "runs/retrieval/corpus.jsonl")}
        self.assertFalse(corpus & (dev | test), "retrieval corpus must not contain golden roots")


class ReportedNumbersTrace(unittest.TestCase):
    """The harness's metric code recomputes the frozen headline numbers.

    This validates evals/metrics.py against notebooks 04 and 07, so a live
    eval run is scored by the same definitions as the published results.
    """

    def test_classifier_test_metrics(self):
        intents, operational = data.intent_names()
        rows = data.read_jsonl(ROOT / "runs/classifier/predictions_test.jsonl")
        got = metrics.classification(rows, intents, operational)
        final = jload("runs/classifier/final_metrics.json")
        self.assertAlmostEqual(got["accuracy"], final["overall"]["accuracy"], places=9)
        self.assertAlmostEqual(got["macro_f1_all"], final["overall"]["macro_f1"], places=9)
        self.assertAlmostEqual(got["operational_macro_f1"], final["operational"]["macro_f1"], places=9)

    def test_end_to_end_test_metrics(self):
        rows = data.read_jsonl(ROOT / "runs/evaluation/end_to_end_test.jsonl")
        got = metrics.automation(rows)
        m = jload("runs/evaluation/metrics.json")
        q2, q3 = m["q2_generation_test"], m["q3_automation_test"]
        self.assertAlmostEqual(got["mean_universal_auto"], q2["mean_universal_auto"], places=9)
        self.assertAlmostEqual(got["unsupported_rate_auto"], q2["unsupported_rate_auto"], places=9)
        self.assertAlmostEqual(got["automation_coverage"], q3["automation_coverage"], places=9)
        self.assertAlmostEqual(got["safe_automation_coverage"], q3["safe_automation_coverage"], places=9)
        self.assertAlmostEqual(got["unsafe_automation_rate"], q3["unsafe_automation_rate"], places=9)
        self.assertAlmostEqual(got["safe_handling_rate"], m["pipeline_success"]["safe_handling_rate"], places=9)
        self.assertEqual((got["escalation_tp"], got["escalation_fp"], got["escalation_tn"],
                          got["escalation_fn"]),
                         (q3["escalation_tp"], q3["escalation_fp"], q3["escalation_tn"],
                          q3["escalation_fn"]))

    def test_retrieval_test_recall(self):
        corpus = {int(r["doc_id"]): r["intent"]
                  for r in data.read_jsonl(ROOT / "runs/retrieval/corpus.jsonl")}
        rows = [{"true_intent": r["true_intent"],
                 "retrieved_intents": [corpus[int(d)] for d in r["top_ids"]]}
                for r in data.read_jsonl(ROOT / "runs/retrieval/predictions_test.jsonl")]
        got = metrics.retrieval(rows)
        final = jload("runs/retrieval/final_metrics.json")["metrics"]
        self.assertAlmostEqual(got["recall@5"], final["recall@5"], places=9)


if __name__ == "__main__":
    unittest.main()
