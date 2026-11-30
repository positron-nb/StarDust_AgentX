"""Final verification of the answer against the complete request."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..intent.slot_schema import FILTER_SLOTS, IntentState
from ..retrieval.hybrid_ranker import violations


@dataclass
class VerificationReport:
    final: str | None
    committed: str | None
    kept_commit: bool
    checks: dict = field(default_factory=dict)       # slot -> {"want", "got", "ok"}
    violations: list[str] = field(default_factory=list)
    n_candidates: int = 0
    source: str | None = None
    relaxed: list[str] = field(default_factory=list)
    note: str = ""


def check_product(p: dict, state: IntentState) -> dict:
    out = {}
    for s in FILTER_SLOTS:
        sv = state.slots[s]
        if sv.known:
            out[s] = {"want": sv.value, "got": p.get(s), "ok": str(p.get(s, "")).lower() == str(sv.value).lower()}
    mp = state.slots["max_price"]
    if mp.known:
        out["max_price"] = {"want": f"<= {mp.value}", "got": p.get("price"), "ok": p.get("price", 10**9) <= mp.value}
    for s, vals in state.exclusions.items():
        for v in vals:
            out[f"not_{s}"] = {"want": f"not {v}", "got": p.get(s), "ok": p.get(s) != v}
    return out


class FinalVerifier:
    def __init__(self, min_conf: float = 0.0):
        self.min_conf = min_conf

    def verify(self, state: IntentState, committed: dict | None, ranked: list[dict],
               source_report: dict | None = None) -> VerificationReport:
        src = source_report or {}
        if committed is not None and not violations(committed, state, self.min_conf):
            ids = {p["product_id"] for p in ranked}
            note = "committed product re-checked against the full request"
            if ranked and committed["product_id"] not in ids:
                note += " (not in final candidate list)"
            return VerificationReport(committed["product_id"], committed["product_id"], True,
                                      check_product(committed, state), [], len(ranked), src.get("source"),
                                      src.get("relaxed", []), note)
        if not ranked:
            return VerificationReport(None, committed["product_id"] if committed else None, False,
                                      source=src.get("source"),
                                      note=src.get("source") or "no product satisfies the request")
        best = ranked[0]
        v = violations(best, state, self.min_conf)
        note = "best verified candidate" if not v else "closest candidate after relaxing constraints"
        if committed is not None:
            note += "; earlier commit no longer matches the request"
        return VerificationReport(best["product_id"], committed["product_id"] if committed else None, False,
                                  check_product(best, state), v, len(ranked), src.get("source"),
                                  src.get("relaxed", []), note)
