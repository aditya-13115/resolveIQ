"""The retriever the API serves reproduces the frozen retrieval benchmark."""
from __future__ import annotations

import unittest

from tests.offline import ROOT

from api.pipeline import Pipeline
from evals import data


class ServedRetrieverMatchesFrozen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipeline = Pipeline(root=ROOT)  # loads artifacts only; no network
        cls.golden = {int(r["root_id"]): r["customer_text"]
                      for r in data.read_jsonl(ROOT / "runs/golden_set/golden_set.jsonl")}

    def _check_split(self, rel: str):
        frozen = data.read_jsonl(ROOT / rel)
        self.assertTrue(frozen)
        for r in frozen:
            with self.subTest(root_id=r["root_id"]):
                k = len(r["top_ids"])
                hits = self.pipeline.retriever.retrieve(self.golden[int(r["root_id"])], k=k)
                self.assertEqual([int(d) for d, _ in hits], [int(d) for d in r["top_ids"]])
                for (_, s), fs in zip(hits, r["top_scores"]):
                    self.assertAlmostEqual(float(s), float(fs), places=6)

    def test_test_split_top_k_identical(self):
        self._check_split("runs/retrieval/predictions_test.jsonl")

    def test_dev_split_top_k_identical(self):
        self._check_split("runs/retrieval/tfidf/predictions_dev.jsonl")


if __name__ == "__main__":
    unittest.main()
