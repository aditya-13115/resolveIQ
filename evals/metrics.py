"""Pure metric functions over eval rows.

Definitions mirror the frozen notebooks so numbers are comparable:
  - operational macro F1: notebook 04 `operational_metrics`
  - retrieval recall@5 / MRR (intent-match proxy): notebook 05
  - reply_good, safe automation coverage, safe handling, unsafe automation:
    notebook 07 (Q2/Q3 cells)

Row fields used (same names as runs/evaluation/end_to_end_test.jsonl):
  true_intent, pred_intent, retrieved_intents, escalated, reply, api_status,
  universal_score, unsupported_claim, auto_handle_safe, latency_s
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np
from sklearn.metrics import f1_score

GOOD_REPLY_THRESHOLD = 12  # universal score out of 15, notebook 07


def _rate(num: int, den: int) -> float | None:
    return num / den if den else None


def classification(rows: list[dict], intents: list[str], operational: list[str]) -> dict:
    y_true = np.asarray([r["true_intent"] for r in rows])
    y_pred = np.asarray([r["pred_intent"] for r in rows])
    mask = np.isin(y_true, operational) | np.isin(y_pred, operational)
    op_f1 = f1_score(y_true[mask], y_pred[mask], labels=operational,
                     average="macro", zero_division=0) if mask.any() else 0.0
    all_f1 = f1_score(y_true, y_pred, labels=intents, average="macro", zero_division=0)
    per = f1_score(y_true, y_pred, labels=intents, average=None, zero_division=0)
    support = Counter(y_true.tolist())
    confusions = Counter((t, p) for t, p in zip(y_true, y_pred) if t != p)
    return {
        "n": int(len(rows)),
        "accuracy": float((y_true == y_pred).mean()) if len(rows) else None,
        "operational_macro_f1": float(op_f1),
        "macro_f1_all": float(all_f1),
        "per_intent_f1": {i: {"f1": float(f), "support": int(support.get(i, 0))}
                          for i, f in zip(intents, per)},
        "top_confusions": [{"true": t, "pred": p, "n": n}
                           for (t, p), n in confusions.most_common(5)],
    }


def retrieval(rows: list[dict], k: int = 5) -> dict:
    recalls, rrs = [], []
    for r in rows:
        retrieved = list(r.get("retrieved_intents") or [])
        hits = [i for i, intent in enumerate(retrieved, start=1) if intent == r["true_intent"]]
        recalls.append(1.0 if hits and hits[0] <= k else 0.0)
        rrs.append(1.0 / hits[0] if hits else 0.0)
    return {
        f"recall@{k}": float(np.mean(recalls)) if rows else None,
        "mrr": float(np.mean(rrs)) if rows else None,
        "note": "Intent-match proxy, as in notebook 05: a precedent counts as relevant "
                "when its intent equals the message's true intent.",
    }


def _has_reply(r: dict) -> bool:
    return isinstance(r.get("reply"), str) and r["reply"].strip() != ""


def _judged(r: dict) -> bool:
    v = r.get("universal_score")
    return v is not None and not (isinstance(v, float) and math.isnan(v))


def reply_good(r: dict) -> bool:
    return _judged(r) and float(r["universal_score"]) >= GOOD_REPLY_THRESHOLD


def automation(rows: list[dict]) -> dict:
    n = len(rows)
    auto = [r for r in rows if not r["escalated"]]
    replies = [r for r in auto if _has_reply(r) and _judged(r)]
    labelled = [r for r in rows if r.get("auto_handle_safe") is not None]

    should_esc = [r for r in labelled if r["auto_handle_safe"] is False]
    tp = sum(1 for r in should_esc if r["escalated"])
    fn = sum(1 for r in should_esc if not r["escalated"])
    fp = sum(1 for r in labelled if r["auto_handle_safe"] is True and r["escalated"])
    tn = sum(1 for r in labelled if r["auto_handle_safe"] is True and not r["escalated"])
    unsafe_auto = [r for r in auto if r.get("auto_handle_safe") is False]

    def safe_auto(r):
        return (not r["escalated"] and r.get("auto_handle_safe") is True
                and reply_good(r) and r.get("unsupported_claim") is False)

    def handled_correctly(r):
        correct = r["pred_intent"] == r["true_intent"]
        good_escalation = r["escalated"] and r.get("auto_handle_safe") is False
        return correct and (good_escalation or safe_auto(r))

    return {
        "n": n,
        "automation_coverage": _rate(sum(1 for r in auto if _has_reply(r)), n),
        "escalation_rate": _rate(n - len(auto), n),
        "generation_failure_rate": _rate(
            sum(1 for r in auto if r.get("api_status") not in ("ok", None)), len(auto)),
        "replies_judged": len(replies),
        "replies_unjudged": sum(1 for r in auto if _has_reply(r) and not _judged(r)),
        "mean_universal_auto": float(np.mean([float(r["universal_score"]) for r in replies]))
        if replies else None,
        "good_reply_rate": _rate(sum(1 for r in replies if reply_good(r)), len(replies)),
        "unsupported_rate_auto": _rate(
            sum(1 for r in replies if r.get("unsupported_claim") is True), len(replies)),
        "unsafe_automation_rate": _rate(len(unsafe_auto), len(auto)),
        "escalation_tp": tp, "escalation_fp": fp, "escalation_tn": tn, "escalation_fn": fn,
        "escalation_precision": _rate(tp, tp + fp),
        "escalation_recall": _rate(tp, tp + fn),
        "safe_automation_coverage": _rate(sum(1 for r in rows if safe_auto(r)), n),
        "safe_handling_rate": _rate(sum(1 for r in rows if handled_correctly(r)), n),
    }


def latency(rows: list[dict]) -> dict:
    vals = [float(r["latency_s"]) for r in rows if r.get("latency_s") is not None]
    if not vals:
        return {"n": 0}
    return {"n": len(vals), "p50_s": float(np.percentile(vals, 50)),
            "p95_s": float(np.percentile(vals, 95)), "max_s": float(max(vals))}
