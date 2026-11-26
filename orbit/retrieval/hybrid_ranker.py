"""Constraint filtering and rank fusion over retrieved candidates.

Hard constraints (explicit category / colour / size / brand / budget / exclusions) remove
candidates outright. Among the survivors, Reciprocal Rank Fusion (Cormack et al., 2009)
combines the ranks produced by each retrieval source (Rezolve semantic rank, local keyword
rank) with a soft-evidence rank (how well the product matches low-confidence slots and the
request text). Product ids are always the catalogue's own ``product_id``.
"""
from __future__ import annotations

import re

from ..intent.slot_schema import FILTER_SLOTS, IntentState

RRF_K = 60


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def violations(p: dict, state: IntentState, min_conf: float = 0.0) -> list[str]:
    """Hard constraints of the current intent that product p breaks."""
    out = []
    for s in FILTER_SLOTS:
        sv = state.slots[s]
        if sv.known and sv.hard and sv.confidence >= min_conf:
            if str(p.get(s, "")).lower() != str(sv.value).lower():
                out.append(s)
    mp = state.slots["max_price"]
    if mp.known and mp.confidence >= min_conf and p.get("price") is not None and p["price"] > mp.value:
        out.append("max_price")
    if state.min_price.value is not None and p.get("price") is not None and p["price"] < state.min_price.value:
        out.append("min_price")
    for s, vals in state.exclusions.items():
        if vals and p.get(s) in vals:
            out.append(f"excluded_{s}")
    if state.slots["category"].value is None and state.category_hypotheses:
        if p.get("category") not in state.category_hypotheses:
            out.append("category_hypothesis")
    return out


def filter_candidates(products: list[dict], state: IntentState, min_conf: float = 0.0) -> list[dict]:
    return [p for p in products if not violations(p, state, min_conf)]


def rank(products: list[dict], state: IntentState, request_text: str = "") -> list[dict]:
    """Order candidates by RRF over the available rankings."""
    if not products:
        return []
    q = _tokens(request_text)
    soft = []
    for p in products:
        score = 0.0
        for s in FILTER_SLOTS:
            sv = state.slots[s]
            if sv.value is not None and str(p.get(s, "")).lower() == str(sv.value).lower():
                score += sv.confidence
        if state.category_hypotheses:
            score += state.category_hypotheses.get(p.get("category"), 0.0)
        words = _tokens(" ".join(str(p.get(f, "")) for f in ("title", "description")))
        score += 0.05 * len(q & words)
        soft.append(score)
    order_soft = sorted(range(len(products)), key=lambda i: (-soft[i], products[i].get("price") or 0))
    rank_soft = {i: r for r, i in enumerate(order_soft)}
    fused = []
    for i, p in enumerate(products):
        s = 1.0 / (RRF_K + rank_soft[i])
        if p.get("rank_rezolve") is not None:
            s += 1.0 / (RRF_K + p["rank_rezolve"])
        if p.get("rank_local") is not None:
            s += 1.0 / (RRF_K + p["rank_local"])
        fused.append((s, soft[i], i))
    fused.sort(key=lambda x: (-x[0], -x[1], x[2]))
    out = []
    for s, sf, i in fused:
        p = dict(products[i])
        p["fused_score"] = round(s, 5)
        p["soft_score"] = round(sf, 3)
        out.append(p)
    return out
