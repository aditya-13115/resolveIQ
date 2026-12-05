"""Read-only loaders for frozen artifacts and caches."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from evals import paths


def read_jsonl(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_cache(path: Path) -> dict:
    """{key: response} from a notebook cache file; unreadable lines are skipped."""
    cache: dict = {}
    if not path.exists():
        return cache
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
                cache[r["key"]] = r["response"]
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
    return cache


def golden_split(split: str) -> list[dict]:
    rows = [r for r in read_jsonl(paths.GOLDEN) if r["split"] == split]
    if not rows:
        raise ValueError(f"No golden rows for split {split!r}")
    return rows


def suitability_labels(split: str) -> dict[int, bool]:
    """Frozen escalation-suitability judge labels (message-only judge) by root_id."""
    return {int(r["root_id"]): bool(r["auto_handle_safe"])
            for r in read_jsonl(paths.SUITABILITY[split])}


def frozen_classifier_dev() -> dict[int, dict]:
    return {int(r["root_id"]): r for r in read_jsonl(paths.CLASSIFIER_DEV_PREDS)}


def intent_names() -> tuple[list[str], list[str]]:
    """(all intents, operational intents) in taxonomy order."""
    tax = yaml.safe_load(paths.INTENTS_YAML.read_bytes())
    names = [i["name"] for i in tax["intents"]]
    return names, [n for n in names if n not in ("other", "ambiguous")]


def scenarios() -> list[dict]:
    return read_jsonl(paths.SCENARIOS)
