"""Multi-hypothesis view of the shopper's intent.

For every slot the engine returns a distribution instead of a single guess:

* slots the shopper has stated: the parsed value with its evidence strength, the remainder
  spread over the values still possible among the retrieved candidates;
* slots not stated yet: the empirical distribution of that attribute over the candidates that
  are consistent with everything said so far (what the shopper is *likely* to say next);
* the product itself: uniform over consistent candidates, so P(top product) = 1/|candidates|.

Probabilities are derived from counts over retrieved candidates and parser evidence, never
hard-coded.
"""
from __future__ import annotations

from collections import Counter

from ..intent.slot_schema import FILTER_SLOTS, IntentState


def slot_hypotheses(state: IntentState, candidates: list[dict] | None, top: int = 3) -> dict:
    out = {}
    for s in FILTER_SLOTS + ("max_price",):
        sv = state.slots[s]
        if s == "category" and sv.value is None and state.category_hypotheses:
            dist = dict(state.category_hypotheses)
        elif sv.known:
            dist = {sv.value: round(sv.confidence, 3)}
            rest = 1 - sv.confidence
            if rest > 0.01 and candidates and s != "max_price":
                others = Counter(p.get(s) for p in candidates if p.get(s) != sv.value)
                z = sum(others.values())
                for v, c in others.most_common(top - 1):
                    dist[v] = round(rest * c / z, 3)
        elif candidates and s != "max_price":
            cnt = Counter(p.get(s) or "-" for p in candidates)
            z = sum(cnt.values())
            dist = {v: round(c / z, 3) for v, c in cnt.most_common(top)}
        else:
            dist = {}
        out[s] = {"stated": sv.known, "distribution": dist}
    return out


def product_posterior(candidates: list[dict] | None) -> dict[str, float]:
    if not candidates:
        return {}
    p = 1.0 / len(candidates)
    return {c["product_id"]: p for c in candidates}
