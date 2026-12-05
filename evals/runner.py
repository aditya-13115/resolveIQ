"""Runs messages through the served pipeline (api/pipeline.py) and the frozen judges."""
from __future__ import annotations

import json
import time
from pathlib import Path

from evals import data, paths
from evals.llm import (BudgetExhausted, CacheMiss, CallBudget, OfflineCallBlocked,
                       block_network)

from api.pipeline import Pipeline  # noqa: E402  (paths puts ROOT on sys.path)
from support_agent.evaluation.judge import Judge  # noqa: E402
from support_agent.generation.generator import build_user_message  # noqa: E402


class JudgeFailed(RuntimeError):
    pass


class Runner:
    """mode="replay": zero network calls; classifier answers come from the
    frozen dev predictions, replies and judge scores from the notebook caches.
    mode="live": real Groq calls through `budget`. Replies are generated fresh,
    as the API does, unless `reuse_replies` (then the frozen reply cache is
    tried first). Judge scores for an identical reply are reused either way.
    """

    def __init__(self, mode: str, out_dir: Path, budget: CallBudget | None = None,
                 reuse_replies: bool = False, frozen_policy: bool = False):
        if mode not in ("replay", "live"):
            raise ValueError(mode)
        self.mode = mode
        self.budget = budget
        self.pipeline = Pipeline(root=paths.ROOT)
        # frozen_policy=True switches off the served-only content rule, so the
        # routing is exactly the frozen 06 policy (used for the parity proof).
        self.pipeline.sensitive_content_rule = not frozen_policy

        gen = self.pipeline.generator
        # In-memory copy of the frozen cache; the repo file is never written.
        reuse = mode == "replay" or reuse_replies
        gen.cache = data.load_cache(paths.GEN_CACHE) if reuse else {}
        gen.cache_path = out_dir / "new_generated_replies.jsonl"
        self.judge = Judge(model=self.pipeline.agent_cfg["judge_model"],
                           cache_path=out_dir / "new_judge_scores.jsonl",
                           cache=data.load_cache(paths.JUDGE_CACHE))
        self._replay: dict[str, dict] = {}

        if mode == "replay":
            self.pipeline._call_classifier = self._replay_classifier
            gen._call = block_network
            self.judge._call = block_network
            self._wrap_generate_cache_only()
            self._wrap_judge(cache_only=True)
        else:
            assert budget is not None
            self.pipeline._call_classifier = budget.paced(self.pipeline._call_classifier)
            gen._call = budget.paced(gen._call)
            self.judge._call = budget.paced(self.judge._call)
            self._wrap_judge(cache_only=False)

    # ---- replay plumbing ------------------------------------------------

    def set_replay_predictions(self, by_text: dict[str, dict]) -> None:
        """Frozen prediction rows (`pred_intent`, ...) keyed by message text,
        reshaped into the raw model answer `_classify` parses (`intent`, ...)."""
        self._replay = {
            text: {"intent": p["pred_intent"], "confidence": p["confidence"],
                   "alternative_intent": p.get("alternative_intent", ""),
                   "alternative_confidence": p.get("alternative_confidence", 0.0)}
            for text, p in by_text.items()
        }

    def _replay_classifier(self, message: str, _system: str) -> dict:
        try:
            return self._replay[message]
        except KeyError as e:
            raise CacheMiss("no frozen classifier prediction for this message") from e

    def _wrap_generate_cache_only(self) -> None:
        gen = self.pipeline.generator
        original = gen.generate

        def generate(query, precedents=None, max_retries=3):
            key = gen._cache_key(build_user_message(query, precedents))
            if key not in gen.cache:
                return {"reply": "", "used_precedent_ranks": [], "grounded": False,
                        "confidence": 0.0, "api_status": "cache_miss"}
            return original(query, precedents=precedents, max_retries=max_retries)

        gen.generate = generate

    def _wrap_judge(self, cache_only: bool) -> None:
        judge = self.judge
        original = judge._cached_call

        def cached_call(kind, system, user, schema, name, max_retries=3):
            key = judge._key(kind, system, user)
            if cache_only:
                if key not in judge.cache:
                    raise CacheMiss(f"{kind} judge score not cached")
                return judge.cache[key]
            raw = original(kind, system, user, schema, name, max_retries=max_retries)
            if "_error" in raw:  # the Judge class would silently default to 3/3/3
                raise JudgeFailed(f"{kind} judge failed")
            return raw

        judge._cached_call = cached_call

    # ---- one message ----------------------------------------------------

    def run_message(self, message: str) -> tuple[dict | None, float, str]:
        """(pipeline output or None, latency seconds, status)."""
        t0 = time.perf_counter()
        waited0 = self.budget.waited_s if self.budget else 0.0

        def elapsed() -> float:
            waited = (self.budget.waited_s if self.budget else 0.0) - waited0
            return time.perf_counter() - t0 - waited

        try:
            out = self.pipeline.run(message, top_k=5)
            return out, elapsed(), "ok"
        except CacheMiss:
            return None, elapsed(), "classifier_cache_miss"
        except (BudgetExhausted, OfflineCallBlocked):
            raise
        except Exception as e:  # recorded per row; the run continues
            return None, elapsed(), f"error:{type(e).__name__}"

    def judge_reply(self, message: str, out: dict) -> dict:
        scores: dict = {"universal_score": None, "unsupported_claim": None,
                        "groundedness": None, "judge_status": "skipped"}
        reply = out.get("reply") or ""
        if out["escalated"] or out.get("api_status") != "ok" or not reply.strip():
            return scores
        try:
            u = self.judge.universal(message, reply)
            scores.update({
                "correctness": u["correctness"], "relevance": u["relevance"],
                "helpfulness": u["helpfulness"],
                "universal_score": u["correctness"] + u["relevance"] + u["helpfulness"],
                "unsupported_claim": u["unsupported_claim"],
                "unsupported_claims": u["unsupported_claims"],
                "judge_status": "ok",
            })
            g = self.judge.groundedness(message, out["retrieved"], reply)
            scores["groundedness"] = g["groundedness"]
        except CacheMiss as e:
            scores["judge_status"] = f"cache_miss:{e}"
        except JudgeFailed as e:
            scores["judge_status"] = f"failed:{e}"
        return scores


def to_row(out: dict, latency_s: float | None) -> dict:
    """Flatten a pipeline output into an eval row (end_to_end_test field names)."""
    return {
        "pred_intent": out["intent"],
        "confidence": out["confidence"],
        "confidence_calibrated": out["confidence_calibrated"],
        "alternative_intent": out["alternative_intent"],
        "alternative_confidence": out["alternative_confidence"],
        "corpus_coverage": out["corpus_coverage"],
        "retrieved_doc_ids": [p["root_id"] for p in out["retrieved"]],
        "retrieved_intents": [p["intent"] for p in out["retrieved"]],
        "escalated": out["escalated"],
        "escalation_reason": out["escalation_reason"],
        "sensitive_topics": out.get("sensitive_topics", []),
        "reply": out["reply"],
        "used_precedent_ranks": out["used_precedent_ranks"],
        "api_status": out["api_status"],
        "latency_s": latency_s,
    }


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
