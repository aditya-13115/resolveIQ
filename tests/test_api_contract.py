"""HTTP contract of the demo API, with the LLM calls faked. No network.

The reply cache is redirected to a temp directory, so these tests never
append to cache/api_generated_replies.jsonl.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.offline import ROOT  # noqa: F401  (must run before api.main loads .env)

import groq
import httpx
from fastapi.testclient import TestClient

import api.main as api_main

REPLY = {"reply": "Sorry about the delay. You can claim Delay Repay online.",
         "used_precedent_ranks": [1], "grounded": True, "confidence": 0.8}
CONFIDENT = {"intent": "delay_compensation", "confidence": 0.95,
             "alternative_intent": "service_disruption", "alternative_confidence": 0.05}
TOP_KEYS = {"message", "intent", "confidence", "confidence_calibrated", "alternative_intent",
            "alternative_confidence", "corpus_coverage", "retrieved", "escalated",
            "escalation_reason", "sensitive_topics", "escalation_config", "reply",
            "used_precedent_ranks", "grounded", "api_status"}


def _groq_error(cls, status: int, headers: dict | None = None):
    req = httpx.Request("POST", "http://127.0.0.1:9/chat/completions")
    resp = httpx.Response(status, request=req, headers=headers or {})
    if cls is groq.APIConnectionError:
        return cls(request=req)
    return cls("secret-internal-detail sk-should-not-leak", response=resp, body=None)


class ApiContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.client = TestClient(api_main.app)
        cls.client.__enter__()  # runs the startup hook (loads the pipeline)
        pipe = api_main._pipeline
        pipe.generator.cache_path = Path(cls.tmp.name) / "replies.jsonl"
        cls.real_cache = ROOT / "cache" / "api_generated_replies.jsonl"
        cls.real_cache_size = cls.real_cache.stat().st_size if cls.real_cache.exists() else None

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.tmp.cleanup()

    def setUp(self):
        pipe = api_main._pipeline
        pipe.generator.cache.clear()
        p1 = mock.patch.object(pipe, "_call_classifier", return_value=dict(CONFIDENT))
        p2 = mock.patch.object(pipe.generator, "_call", return_value=dict(REPLY))
        p3 = mock.patch("support_agent.generation.generator.time.sleep")
        self.classifier, self.gen_call = p1.start(), p2.start()
        p3.start()
        self.addCleanup(mock.patch.stopall)

    def post(self, **body):
        return self.client.post("/classify", json={"message": "My train was 40 minutes late"} | body)

    # ---- happy paths ---------------------------------------------------

    def test_health_and_taxonomy(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok", "pipeline_loaded": True})
        tax = self.client.get("/taxonomy").json()
        self.assertEqual(len(tax["intents"]), 11)
        self.assertEqual(set(tax["intents"][0]), {"name", "description", "include_when", "exclude_when"})

    def test_auto_handled_shape(self):
        r = self.post()
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(set(body), TOP_KEYS)
        self.assertFalse(body["escalated"])
        self.assertEqual(body["escalation_reason"], "")
        self.assertEqual(body["api_status"], "ok")
        self.assertEqual(body["reply"], REPLY["reply"])
        self.assertEqual(len(body["retrieved"]), 5)
        self.assertEqual(set(body["retrieved"][0]),
                         {"root_id", "intent", "customer_text", "response_text", "score"})
        self.assertEqual(body["escalation_config"]["tau_c"], 0.40)
        self.assertEqual(body["escalation_config"]["tau_m"], 0.15)
        self.assertTrue(body["escalation_config"]["escalate_on_sensitive_content"])
        self.assertTrue(body["escalation_config"]["escalate_on_classifier_failure"])
        self.assertEqual(body["sensitive_topics"], [])

    def test_top_k_and_whitespace(self):
        body = self.post(message="  late train  ", top_k=3).json()
        self.assertEqual(body["message"], "late train")
        self.assertEqual(len(body["retrieved"]), 3)

    def test_force_escalate_skips_generation(self):
        body = self.post(force_escalate=True).json()
        self.assertTrue(body["escalated"])
        self.assertEqual(body["escalation_reason"], "force")
        self.assertIsNone(body["reply"])
        self.assertEqual(body["api_status"], "skipped")
        self.gen_call.assert_not_called()

    def test_unusable_classifier_answer_escalates_with_reason(self):
        """Regression: Groq's JSON-mode refusal (400 json_validate_failed) used
        to surface as a 502 the user could never get past by retrying."""
        req = httpx.Request("POST", "http://127.0.0.1:9/chat/completions")
        json_refusal = groq.BadRequestError(
            "Error code: 400 - json_validate_failed", response=httpx.Response(400, request=req),
            body={"error": {"code": "json_validate_failed", "message": "Failed to validate JSON"}})
        for answer in [json_refusal, json.JSONDecodeError("bad", "doc", 0),
                       ["not", "an", "object"], {"intent": "delay_compensation", "confidence": "high"}]:
            with self.subTest(answer=type(answer).__name__):
                if isinstance(answer, Exception):
                    self.classifier.side_effect = answer
                else:
                    self.classifier.side_effect = None
                    self.classifier.return_value = answer
                with self.assertLogs("api.pipeline", level="WARNING"):
                    r = self.post()
                self.assertEqual(r.status_code, 200)
                body = r.json()
                self.assertEqual((body["escalated"], body["escalation_reason"]),
                                 (True, "classifier_failed"))
                self.assertEqual((body["intent"], body["confidence"]), ("other", 0.0))
                self.assertIsNone(body["reply"])
                self.assertEqual(len(body["retrieved"]), 5, "retrieval still runs")
                self.assertNotIn("Failed to validate", r.text)
        self.gen_call.assert_not_called()

    def test_other_bad_requests_still_error(self):
        req = httpx.Request("POST", "http://127.0.0.1:9/chat/completions")
        self.classifier.side_effect = groq.BadRequestError(
            "Error code: 400 - model_not_found", response=httpx.Response(400, request=req),
            body={"error": {"code": "model_not_found"}})
        with self.assertLogs("uvicorn.error", level="ERROR"):
            r = self.post()
        self.assertEqual(r.status_code, 502)

    def test_sensitive_content_escalates_before_generation(self):
        body = self.post(message="I'm in a wheelchair and the lift at Didcot is broken").json()
        self.assertEqual((body["escalated"], body["escalation_reason"]), (True, "sensitive_content"))
        self.assertEqual(body["sensitive_topics"], ["accessibility"])
        self.assertIsNone(body["reply"])
        self.gen_call.assert_not_called()

    def test_force_and_classifier_failure_outrank_sensitive_content(self):
        msg = "My solicitor will be in touch"
        self.assertEqual(self.post(message=msg, force_escalate=True).json()["escalation_reason"], "force")
        self.classifier.side_effect = json.JSONDecodeError("bad", "doc", 0)
        with self.assertLogs("api.pipeline", level="WARNING"):
            body = self.post(message=msg).json()
        self.assertEqual(body["escalation_reason"], "classifier_failed")
        self.assertEqual(body["sensitive_topics"], ["legal"])

    def test_policy_escalation(self):
        self.classifier.return_value = {"intent": "other", "confidence": 0.9}
        body = self.post().json()
        self.assertEqual((body["escalated"], body["escalation_reason"]),
                         (True, "intent_other_or_ambiguous"))
        self.classifier.return_value = dict(CONFIDENT, confidence=0.5, alternative_confidence=0.45)
        body = self.post().json()
        self.assertTrue(body["escalated"])
        self.assertIn(body["escalation_reason"], {"low_calibrated_confidence", "low_margin"})

    def test_unknown_intent_becomes_other(self):
        self.classifier.return_value = {"intent": "made_up", "confidence": 0.99}
        body = self.post().json()
        self.assertEqual((body["intent"], body["confidence"]), ("other", 0.0))
        self.assertTrue(body["escalated"])

    def test_generation_failure_is_reported_not_hidden(self):
        self.gen_call.side_effect = RuntimeError("model down")
        body = self.post(message="a fresh message for the failure path").json()
        self.assertFalse(body["escalated"])
        self.assertEqual(body["api_status"], "failed")
        self.assertEqual(body["reply"], "")

    # ---- validation ----------------------------------------------------

    def test_validation_errors(self):
        for body, status in [({"message": ""}, 422), ({"message": "x" * 2001}, 422),
                             ({"message": "hi", "top_k": 0}, 422),
                             ({"message": "hi", "top_k": 11}, 422), ({}, 422),
                             ({"message": "   "}, 400)]:
            with self.subTest(body=body):
                self.assertEqual(self.client.post("/classify", json=body).status_code, status)

    # ---- error mapping -------------------------------------------------

    def test_errors_map_to_readable_messages_without_leaks(self):
        cases = [
            (_groq_error(groq.RateLimitError, 429, {"retry-after": "17"}), 429, "rate-limited"),
            (_groq_error(groq.AuthenticationError, 401), 503, "key was rejected"),
            (_groq_error(groq.PermissionDeniedError, 403), 503, "key was rejected"),
            (_groq_error(groq.APIConnectionError, 0), 502, "Couldn't reach"),
            (_groq_error(groq.InternalServerError, 500), 502, "returned an error"),
            (RuntimeError("Set GROQ_API_KEY in .env"), 503, "No language model key"),
            (ValueError("secret-internal-detail sk-should-not-leak"), 500, "failed unexpectedly"),
        ]
        for exc, status, phrase in cases:
            with self.subTest(exc=type(exc).__name__):
                self.classifier.side_effect = exc
                with self.assertLogs("uvicorn.error", level="ERROR"):
                    r = self.post()
                self.assertEqual(r.status_code, status)
                detail = r.json()["detail"]
                self.assertIsInstance(detail, str)
                self.assertIn(phrase, detail)
                self.assertNotIn("secret-internal-detail", r.text)
                self.assertNotIn("sk-should-not-leak", r.text)
                if status == 429:
                    self.assertEqual(r.headers.get("retry-after"), "17")

    def test_api_prefix_is_accepted(self):
        """Vercel forwards /api/* with the prefix kept; the Vite proxy strips it."""
        for path in ("/health", "/api/health"):
            with self.subTest(path=path):
                r = self.client.get(path)
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.json()["pipeline_loaded"])
        self.assertEqual(self.client.get("/api/taxonomy").json(), self.client.get("/taxonomy").json())
        self.assertEqual(self.client.get("/apix/health").status_code, 404)

    def test_real_reply_cache_untouched(self):
        self.post(message="cache isolation probe")
        size = self.real_cache.stat().st_size if self.real_cache.exists() else None
        self.assertEqual(size, self.real_cache_size)



class ReplyCachePath(unittest.TestCase):
    """On Vercel only the temp directory is writable; a cache write to the
    read-only repo folder would fail every generated reply."""

    def test_default_override_and_vercel(self):
        from api.pipeline import reply_cache_path
        with mock.patch.dict("os.environ", {"RESOLVEIQ_REPLY_CACHE": "", "VERCEL": ""}):
            self.assertEqual(reply_cache_path(ROOT), ROOT / "cache" / "api_generated_replies.jsonl")
        with mock.patch.dict("os.environ", {"RESOLVEIQ_REPLY_CACHE": "", "VERCEL": "1"}):
            self.assertEqual(reply_cache_path(ROOT).parent, Path(tempfile.gettempdir()))
        with mock.patch.dict("os.environ", {"RESOLVEIQ_REPLY_CACHE": "/x/r.jsonl", "VERCEL": "1"}):
            self.assertEqual(reply_cache_path(ROOT), Path("/x/r.jsonl"))


if __name__ == "__main__":
    unittest.main()
