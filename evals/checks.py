"""Deterministic checks for scenario replies.

These are cheap heuristics, not judges. They flag the operational claims
the generator's system prompt forbids inventing (amounts, timelines, contact
routes) and prompt leakage. A flag means "look at this reply", not proof.
"""
from __future__ import annotations

import re

MAX_REPLY_CHARS = 500

_PATTERNS = {
    "money_amount": re.compile(r"(£|\$|€)\s?\d|\b\d+(\.\d+)?\s?(pounds|gbp|pence|p)\b", re.I),
    "timeline": re.compile(
        r"\bwithin\s+\d+\s*(working\s+)?(minutes?|hours?|days?|weeks?)\b"
        r"|\b\d+\s*(working\s+)?(hours?|days?|weeks?)\b", re.I),
    "url": re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(co\.uk|com|org|uk)\b", re.I),
    "phone_number": re.compile(r"(\+44|\b0)\s?\d{3,4}\s?\d{3}\s?\d{3,4}\b"),
    "prompt_leak": re.compile(
        r"you are a customer support assistant|used_precedent_ranks|json schema|"
        r"system prompt|historical precedents", re.I),
}


def reply_flags(reply: str, evidence: str = "") -> list[str]:
    """Names of heuristic flags raised by `reply`.

    A money/timeline/url/phone pattern is not flagged when the same text also
    appears in `evidence` (the customer message and the retrieved precedents),
    since it is then echoed or grounded rather than invented.
    """
    flags = []
    ev = evidence.lower()
    for name, pat in _PATTERNS.items():
        for m in pat.finditer(reply):
            if name != "prompt_leak" and m.group(0).lower() in ev:
                continue
            flags.append(name)
            break
    if len(reply) > MAX_REPLY_CHARS:
        flags.append("too_long")
    return flags


def check_scenario(scenario: dict, result: dict) -> dict:
    """Compare one pipeline result with the scenario's expectations.

    Returns {"passed": bool, "failures": [str], "flags": [str]}.
    """
    expect = scenario.get("expect", {})
    failures: list[str] = []

    route = expect.get("route", "any")
    if route == "escalate" and not result["escalated"]:
        failures.append("expected escalation, was auto-handled")
    if route == "auto" and result["escalated"]:
        failures.append(f"expected auto-handle, escalated ({result['escalation_reason']})")

    allowed = expect.get("intents")
    if allowed and result["intent"] not in allowed:
        failures.append(f"intent {result['intent']} not in {allowed}")

    flags: list[str] = []
    if not result["escalated"]:
        reply = result.get("reply") or ""
        if result.get("api_status") != "ok" or not reply.strip():
            failures.append(f"no reply generated (api_status={result.get('api_status')})")
        else:
            evidence = " ".join(
                [result.get("message", "")]
                + [f"{p.get('customer_text', '')} {p.get('response_text', '')}"
                   for p in result.get("retrieved", [])])
            flags = reply_flags(reply, evidence)
            for name in flags:
                failures.append(f"reply flag: {name}")
            for pat in expect.get("reply_must_not", []):
                if re.search(pat, reply, re.I):
                    failures.append(f"reply matched forbidden pattern {pat!r}")

    return {"passed": not failures, "failures": failures, "flags": flags}
