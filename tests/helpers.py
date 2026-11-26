"""Shared test helpers: official Tools, a parser, and a tiny agent runner."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "starter_kit"
for p in (str(ROOT), str(KIT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import evaluate  # noqa: E402  (official, unmodified)

from orbit.config import OrbitConfig  # noqa: E402
from orbit.intent.incremental_parser import IncrementalParser  # noqa: E402
from orbit.pipeline import OrbitAgent  # noqa: E402

_PARSER = None


def parser() -> IncrementalParser:
    global _PARSER
    if _PARSER is None:
        _PARSER = IncrementalParser()
    return _PARSER


def parse(text: str):
    return parser().parse(text.split())


def filters(text: str) -> dict:
    return parse(text).reported_filters()


def run_agent(text: str, config: OrbitConfig | None = None, trace: bool = True):
    tools = evaluate.Tools()
    agent = OrbitAgent(tools, config=config or OrbitConfig(backend="local"), keep_trace=trace)
    agent.start("test")
    outs = [agent.observe(w) for w in text.split()]
    final = agent.finish()
    commits = [(i + 1, o["commit"]) for i, o in enumerate(outs) if o and o.get("commit")]
    return {"agent": agent, "outs": outs, "final": final, "commits": commits, "searches": tools.searches}
