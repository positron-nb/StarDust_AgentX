"""Bridge to the official evaluator: imports its Tools, run, score_one and summarise.

Nothing here re-implements scoring. Experiments construct agent classes with different
configurations and hand them to ``evaluate.run``; the numbers are the evaluator's.
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

from ..config import PROJECT_ROOT, OrbitConfig

KIT = PROJECT_ROOT / "starter_kit"


def official():
    """The official evaluate module (from the starter kit, unmodified)."""
    if str(KIT) not in sys.path:
        sys.path.insert(0, str(KIT))
    return importlib.import_module("evaluate")


def load_requests(path: str | Path | None = None) -> list[dict]:
    path = Path(path) if path else KIT / "dev.jsonl"
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def agent_class(config: OrbitConfig, calibrator=None, keep_trace: bool = False):
    from ..pipeline import OrbitAgent

    class ConfiguredAgent(OrbitAgent):
        def __init__(self, tools):
            super().__init__(tools, config=config, calibrator=calibrator, keep_trace=keep_trace)

    ConfiguredAgent.__name__ = "ConfiguredOrbitAgent"
    return ConfiguredAgent


def evaluate_config(config: OrbitConfig, requests: list[dict], calibrator=None) -> tuple[dict, list[dict], list[float]]:
    ev = official()
    results, per_word = ev.run(agent_class(config, calibrator), requests)
    return ev.summarise(results), results, per_word


def by_tag(results: list[dict]) -> dict:
    ev = official()
    tags = sorted({t for r in results for t in r["tags"]}) + ["plain"]
    out = {}
    for tag in tags:
        rows = [r for r in results if (tag in r["tags"]) or (tag == "plain" and not r["tags"])]
        if rows:
            out[tag] = ev.summarise(rows)
    return out
