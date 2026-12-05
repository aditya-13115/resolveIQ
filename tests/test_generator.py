"""Reply generator: prompt assembly, output normalisation, caching. No network."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.offline import ROOT  # noqa: F401  (path + env setup)

from support_agent.generation.generator import Generator, build_user_message

OK = {"reply": "Sorry about that.", "used_precedent_ranks": [1], "grounded": True, "confidence": 0.7}


class UserMessage(unittest.TestCase):
    def test_ungrounded_has_no_precedent_block(self):
        self.assertEqual(build_user_message("late train"), "Customer message:\nlate train")
        self.assertEqual(build_user_message("late train", []), "Customer message:\nlate train")

    def test_grounded_lists_ranked_precedents(self):
        msg = build_user_message("late", [{"intent": "delay_compensation",
                                           "customer_text": "c1", "response_text": "r1"}])
        self.assertIn("Historical precedents (most relevant first):", msg)
        self.assertIn("[1] (intent=delay_compensation)", msg)
        self.assertIn("Customer: c1", msg)
        self.assertIn("Brand:    r1", msg)


class Normalise(unittest.TestCase):
    def test_clamps_and_filters(self):
        out = Generator._normalize({"reply": "  hi  ", "used_precedent_ranks": [0, "2", "x", 3],
                                    "grounded": 1, "confidence": 7})
        self.assertEqual(out, {"reply": "hi", "used_precedent_ranks": [2, 3], "grounded": True,
                               "confidence": 1.0, "api_status": "ok"})

    def test_bad_types(self):
        out = Generator._normalize({"used_precedent_ranks": "1", "confidence": "high"})
        self.assertEqual((out["reply"], out["used_precedent_ranks"], out["confidence"]), ("", [], 0.0))


class Caching(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache_file = Path(self.tmp.name) / "replies.jsonl"
        self.gen = Generator(model="openai/gpt-oss-20b", cache_path=self.cache_file)
        sleep = mock.patch("support_agent.generation.generator.time.sleep")
        self.addCleanup(sleep.stop)
        sleep.start()

    def tearDown(self):
        self.tmp.cleanup()

    def test_success_is_cached_and_persisted(self):
        with mock.patch.object(self.gen, "_call", return_value=OK) as call:
            first = self.gen.generate("late train")
            second = self.gen.generate("late train")
        self.assertEqual(call.call_count, 1)
        self.assertEqual(first, second)
        self.assertEqual(first["api_status"], "ok")
        lines = self.cache_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["response"]["reply"], "Sorry about that.")

    def test_failure_is_not_cached(self):
        """Regression: a failed generation used to be cached in memory, so the
        same message kept returning an empty reply until the API restarted."""
        with mock.patch.object(self.gen, "_call", side_effect=RuntimeError("boom")) as call:
            failed = self.gen.generate("late train", max_retries=2)
        self.assertEqual(failed["api_status"], "failed")
        self.assertEqual(failed["reply"], "")
        self.assertEqual(call.call_count, 2)
        self.assertFalse(self.cache_file.exists(), "a failure must not be persisted")

        with mock.patch.object(self.gen, "_call", return_value=OK) as call:
            retried = self.gen.generate("late train")
        self.assertEqual(call.call_count, 1, "the next request must reach the model again")
        self.assertEqual(retried["api_status"], "ok")

    def test_grounded_and_ungrounded_are_different_cache_entries(self):
        with mock.patch.object(self.gen, "_call", return_value=OK) as call:
            self.gen.generate("late train")
            self.gen.generate("late train", precedents=[{"intent": "x", "customer_text": "c",
                                                         "response_text": "r"}])
        self.assertEqual(call.call_count, 2)


if __name__ == "__main__":
    unittest.main()
