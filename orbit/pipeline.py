"""ORBIT agent: the evaluator-facing pipeline.

    words ──► IncrementalParser ──► IntentLedger ──► SearchOrchestrator ──► HybridRanker
                                                         │ (Rezolve / local, counted)
                                                         ▼
               observe() ◄── CommitPolicy (PCAG) ◄── StabilityTracker
               finish()  ◄── FinalVerifier (full-request check)

Implements the starter kit's agent contract: ``start``, ``observe`` (returns None, or
{"commit": id, "filters": {...}, "confidence": p}), and ``finish``.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .config import OrbitConfig
from .decision.candidate_stability import StabilityTracker
from .decision.commit_policy import CommitPolicy, Decision, build_features
from .decision.final_verifier import FinalVerifier, VerificationReport
from .intent.incremental_parser import IncrementalParser
from .intent.intent_ledger import IntentLedger
from .intent.slot_schema import IntentState
from .prediction.confidence_calibration import BucketCalibrator
from .prediction.hypothesis_engine import product_posterior, slot_hypotheses
from .retrieval.backends import make_backend
from .retrieval.hybrid_ranker import rank
from .retrieval.search_orchestrator import SearchOrchestrator


@dataclass
class StepTrace:
    word_index: int
    word: str
    state: IntentState
    ledger: list
    candidates: list[dict] | None
    decision: Decision
    committed: str | None
    searches_so_far: int
    latency_ms: float
    hypotheses: dict = field(default_factory=dict)
    features: object = None


class OrbitAgent:
    """Online Retrieval with Belief-Informed Intent Tracking."""

    def __init__(self, tools, config: OrbitConfig | None = None, calibrator: BucketCalibrator | None = None,
                 keep_trace: bool = False):
        self.cfg = config or OrbitConfig.from_env()
        self.tools = tools
        self.parser = IncrementalParser(config=self.cfg)
        self.backend = make_backend(tools, self.cfg.backend)
        self.orch = SearchOrchestrator(self.backend, self.cfg)
        self.stability = StabilityTracker()
        self.policy = CommitPolicy(self.cfg, calibrator)
        self.verifier = FinalVerifier(self.cfg.filter_min_confidence)
        self.ledger = IntentLedger()
        self.keep_trace = keep_trace
        self.start(None)

    # ------------------------------------------------------------------------------
    def start(self, request_id) -> None:
        self.request_id = request_id
        self.words: list[str] = []
        self.parser.reset()
        self.orch.reset()
        self.stability.reset()
        self.ledger.reset()
        self.committed: dict | None = None
        self.commit_word: int | None = None
        self.trace: list[StepTrace] = []
        self.report: VerificationReport | None = None
        self.state = IntentState()

    def observe(self, word: str):
        t0 = time.perf_counter()
        self.words.append(word)
        t = len(self.words) - 1
        state = self.parser.push(word)
        self.state = state
        changes = self.ledger.update(state, word)
        cands = self.orch.step(state, self.words)
        ranked = rank(cands, state, " ".join(self.words)) if cands is not None else None
        self.stability.update(t, word, ranked)
        pool_complete = bool(self.orch.pool and self.orch.pool.complete)
        feats = build_features(state, ranked, pool_complete, self.stability.stable_words(t),
                               self.cfg.filter_min_confidence)
        decision = self.policy.decide(feats)
        out = {"filters": state.reported_filters(), "confidence": round(decision.probability, 4)}
        if decision.commit and self.committed is None and ranked:
            self.committed = ranked[0]
            self.commit_word = t
            out["commit"] = ranked[0]["product_id"]
        if self.keep_trace:
            self.trace.append(StepTrace(
                t, word, state, changes, ranked, decision,
                self.committed["product_id"] if self.committed else None, self.orch.searches,
                1000 * (time.perf_counter() - t0), slot_hypotheses(state, ranked), feats))
        return out

    def finish(self):
        state = self.parser.finalize() if self.words else IntentState()
        self.state = state
        ranked, src = self.orch.final(state, self.words)
        self.final_ranked = ranked
        self.report = self.verifier.verify(state, self.committed, ranked, src)
        return self.report.final

    def final_product(self) -> dict | None:
        """Catalogue record of the final answer (from the searches already made)."""
        if self.report is None or self.report.final is None:
            return None
        if self.committed and self.committed["product_id"] == self.report.final:
            return self.committed
        return next((p for p in getattr(self, "final_ranked", []) if p["product_id"] == self.report.final), None)

    # convenience for demos ------------------------------------------------------------
    def run(self, text: str, request_id: str = "demo") -> dict:
        self.start(request_id)
        outs = [self.observe(w) for w in text.split()]
        final = self.finish()
        return {"outputs": outs, "final": final, "commit_word": self.commit_word,
                "searches": self.orch.searches, "trace": self.trace, "report": self.report}


# The evaluator imports a class called Agent.
Agent = OrbitAgent

__all__ = ["OrbitAgent", "Agent", "product_posterior"]
