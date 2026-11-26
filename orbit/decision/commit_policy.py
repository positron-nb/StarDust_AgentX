"""Prefix-Stable Candidate Agreement Gate (PCAG): commit now, or wait?

Two layers, applied at every word:

1. **Hard WAIT conditions** (never learned, never overridden):
   * retrieval has not produced exactly one candidate that satisfies every hard constraint
     (or the candidate pool might be truncated);
   * the prefix ends mid-value: an open correction ("no wait ..."), an unfinished number
     ("forty ..."), a phrase whose completion changes a slot ("casual ...", "extra ...");
   * the candidate has not survived the minimum stability window.

2. **Calibrated evidence gate**. The moment is mapped to an evidence pattern:

   ``modification``   a correction or late constraint has already been resolved
   ``closing``        a wrap-up word after the last value ("please", "if you have it", "for my dad")
   ``closing_for``    "for ..." after the last value (opens a suffix or a budget, never a correction)
   ``stable``         unique for >= 1 word with no sentence break since the last value
   ``stable_after_period``  as above but a sentence ended after the value (". no, change ...")
   ``fresh``          the candidate became unique on this very word
   (+``oov`` when a word the parser could not read appeared after the last value)

   P(commit is correct | pattern) is estimated on development data (see
   ``orbit.evaluation.calibrate``). The gate commits when the one-sided Wilson lower bound of
   that probability reaches ``commit_threshold``. Unseen patterns have no evidence and wait.

The evidence patterns encode *why* a later change is unlikely: shoppers correct the value they
just said or append a correction when the request sounds finished, so a wrap-up phrase, or a
correction that has already happened, is evidence that the requirements are now final.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..config import OrbitConfig
from ..intent.slot_schema import IntentState
from ..lexicon import CLOSING_WORDS
from ..prediction.confidence_calibration import BucketCalibrator
from ..retrieval.hybrid_ranker import violations


@dataclass
class GateFeatures:
    word_index: int
    n_candidates: int | None
    pool_complete: bool
    candidate: str | None
    hard_ok: bool
    change_pending: list[str]
    add_pending: list[str]
    modification_seen: bool
    closing: str | None              # "strong" | "weak" | None
    oov_after_value: bool
    stable_words: int
    sentence_end_after_value: bool
    known_slots: int
    min_slot_conf: float


@dataclass
class Decision:
    commit: bool
    probability: float               # calibrated P(correct) of the evidence pattern
    lower_bound: float
    bucket: str
    reasons: list[str] = field(default_factory=list)
    evidence: tuple[int, int] = (0, 0)


def closing_signal(state: IntentState) -> tuple[str | None, bool]:
    """Wrap-up evidence after the last slot value: ('strong'|'weak'|None, oov_seen)."""
    oov = False
    for tk in state.tokens[state.last_value_index + 1:]:
        if not tk.norm:
            continue
        if tk.idx in state.unknown_indices:
            oov = True
            return None, oov
        if tk.norm in CLOSING_WORDS:
            return "strong", oov
        if tk.norm == "for":
            return "weak", oov
    return None, oov


def build_features(state: IntentState, candidates: list[dict] | None, pool_complete: bool,
                   stable_words: int, min_conf: float) -> GateFeatures:
    cand = candidates[0] if candidates and len(candidates) == 1 else None
    closing, oov = closing_signal(state)
    if not oov:
        oov = any(i > state.last_value_index for i in state.unknown_indices)
    known = [state.slots[s] for s in state.known_slots()]
    return GateFeatures(
        word_index=state.n_words - 1,
        n_candidates=len(candidates) if candidates is not None else None,
        pool_complete=pool_complete,
        candidate=cand["product_id"] if cand else None,
        hard_ok=bool(cand) and not violations(cand, state, min_conf),
        change_pending=[p for p in state.pending if p.startswith("change")],
        add_pending=[p for p in state.pending if p.startswith("add")],
        modification_seen=(state.corrections + state.late_constraints) > 0,
        closing=closing,
        oov_after_value=oov,
        stable_words=stable_words,
        sentence_end_after_value=any(i >= state.last_value_index for i in state.sentence_end_indices),
        known_slots=len(known),
        min_slot_conf=min((s.confidence for s in known), default=0.0),
    )


def evidence_bucket(f: GateFeatures) -> str:
    if f.modification_seen:
        b = "modification"
    elif f.closing == "strong":
        b = "closing"
    elif f.closing == "weak":
        b = "closing_for"
    elif f.stable_words >= 1 and not f.sentence_end_after_value:
        b = "stable"
    elif f.stable_words >= 1:
        b = "stable_after_period"
    else:
        b = "fresh"
    return b + ("+oov" if f.oov_after_value else "")


def hard_wait_reasons(f: GateFeatures, cfg: OrbitConfig) -> list[str]:
    r = []
    if f.n_candidates is None:
        r.append("no candidate pool yet")
    elif f.n_candidates != 1:
        r.append(f"{f.n_candidates} candidates remain")
    if f.n_candidates == 1 and not f.pool_complete:
        r.append("candidate pool may be truncated")
    if f.candidate and not f.hard_ok:
        r.append("candidate breaks a hard constraint")
    if f.change_pending:
        r.append("unfinished: " + ", ".join(f.change_pending))
    if f.n_candidates == 1 and f.stable_words < cfg.min_stable_words:
        r.append(f"stable for {max(f.stable_words, 0)} < {cfg.min_stable_words} words")
    return r


class CommitPolicy:
    def __init__(self, config: OrbitConfig, calibrator: BucketCalibrator | None = None):
        self.cfg = config
        self.cal = calibrator or BucketCalibrator.load(config.calibration_path, z=config.wilson_z)

    def decide(self, f: GateFeatures) -> Decision:
        cfg = self.cfg
        bucket = evidence_bucket(f) if cfg.pcag_evidence else "any"
        p = self.cal.prob(bucket)
        lb = self.cal.lower(bucket)
        reasons = hard_wait_reasons(f, cfg)
        if not cfg.commit_enabled:
            return Decision(False, p, lb, bucket, reasons + ["commits disabled"], self.cal.counts(bucket))
        if cfg.naive_gate:
            ok = f.n_candidates == 1 and f.pool_complete and f.hard_ok
            return Decision(ok, p, lb, bucket, [] if ok else reasons, self.cal.counts(bucket))
        if reasons:
            return Decision(False, p, lb, bucket, reasons, self.cal.counts(bucket))
        if cfg.rule_only_gate:
            ok = f.modification_seen or (f.closing is not None and not f.oov_after_value)
            return Decision(ok, p, lb, bucket, [] if ok else [f"rule gate: {bucket}"], self.cal.counts(bucket))
        score = lb if cfg.use_lower_bound else p
        if score >= cfg.commit_threshold:
            return Decision(True, p, lb, bucket, [], self.cal.counts(bucket))
        k, n = self.cal.counts(bucket)
        return Decision(False, p, lb, bucket,
                        [f"evidence '{bucket}': {k}/{n} correct on dev, lower bound {lb:.3f} < {cfg.commit_threshold}"],
                        (k, n))
