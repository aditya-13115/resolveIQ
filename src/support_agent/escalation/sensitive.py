"""Content rule for the served pipeline: messages a bot should not answer alone.

This is NOT part of the frozen 06 policy (policy.py). The API applies it
before the frozen rules, so the frozen evaluation and its numbers are
unchanged; the eval harness can switch it off (--frozen-policy) to prove that.

Each topic is a short, readable pattern. A match means "a person should
handle this message" (safety, health, accessibility, legal, money disputes,
costs Delay Repay doesn't cover, personal data, written promises, formal
complaints). It is a routing signal, not a judgement of the customer.
"""
from __future__ import annotations

import re

SENSITIVE_TOPICS: dict[str, str] = {
    "safety": r"\b(threat\w*|assault\w*|attack(ed|ing)?|violen(t|ce)|weapons?|knife|knives|"
              r"harass\w*|abus(e|ed|ive)|unsafe|police|emergency)\b",
    "medical": r"\b(faint\w*|dizzy|collaps\w*|injur\w*|hurt|unwell|ambulance|bleed\w*|"
               r"can'?t breathe|chest pains?|seizures?|panic attacks?|medical)\b",
    "accessibility": r"\b(wheel ?chairs?|disab\w+|mobility|passenger assist\w*|assisted travel|"
                     r"ramps?|guide dogs?|blind|deaf|ableism)\b",
    "legal": r"\b(solicitors?|lawyers?|legal (action|claim|advice)|court (action|case|claim)|"
             r"take (you|gwr) to court|sue|suing|ombudsman|small claims|trading standards)\b",
    "payment_dispute": r"\b(charged\b[^.!?]{0,25}\b(twice|double|in error)|double[- ]charged|"
                       r"overcharg\w*|penalty fares?|penalty notices?|fined|prosecut\w*)\b",
    "consequential_loss": r"\b(hotels?|taxis?|missed (my |the |a )?flights?)\b",
    "personal_data": r"\b(home address|personal (details|data|information)|data protection|gdpr)\b",
    "written_commitment": r"\b(in writing|promise me)\b|\bconfirm\b[^.!?]{0,40}\b(pay|refund|compensat\w*)",
    "formal_complaint": r"\b((formal|official) complaint|(file|make|lodge) a complaint)\b",
}

_COMPILED = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in SENSITIVE_TOPICS.items()}


def sensitive_topics(message: str) -> list[str]:
    """Names of the sensitive topics `message` mentions, in declaration order."""
    text = message or ""
    return [name for name, pattern in _COMPILED.items() if pattern.search(text)]
