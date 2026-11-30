"""Early-search orchestration.

Policy: *retrieve once, refine locally*.

* An early search fires as soon as the prefix is informative enough (a category plus at least
  one more confident slot by default) and fetches a candidate pool of up to ``pool_k`` products
  under the filters known so far.
* If the pool came back with fewer than ``pool_k`` products it is complete, so every later
  constraint ("size 9", "under 2000") is applied to the pool locally, with no new search.
* A pool stays valid while the intent only *narrows* it. If a correction changes a filter the
  pool was fetched with (colour black -> white), or a budget is raised, the pool is invalidated
  and the next informative prefix triggers a fresh search.
* Identical searches within a request are served from a per-request cache; a configurable
  ``max_searches_per_request`` bounds early searching. The final verification search at
  ``finish()`` is always allowed because accuracy is worth far more than one search.

Every search goes through the evaluator's counted ``tools.search``.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from ..config import OrbitConfig
from ..intent.slot_schema import IntentState
from .backends import SearchResult
from .hybrid_ranker import filter_candidates, rank


@dataclass
class Pool:
    products: list[dict]
    filters: dict
    query: str
    complete: bool
    word_index: int
    search_no: int
    backend: str


@dataclass
class SearchEvent:
    word_index: int
    prefix: str
    query: str
    filters: dict
    k: int
    n_results: int
    complete: bool
    reason: str
    backend: str
    latency_ms: float
    cache_hit: bool
    changed_candidates: bool | None = None
    error: str | None = None


def canonical_query(state: IntentState, words: list[str]) -> str:
    """A compact query from the understood slots, falling back to the raw words."""
    parts = []
    for s in ("colour", "brand", "category"):
        v = state.slots[s].value
        if v:
            parts.append(str(v))
    if not state.slots["category"].value and state.category_hypotheses:
        parts.append(max(state.category_hypotheses, key=state.category_hypotheses.get))
    if not parts:
        parts = [w.strip(",.?!") for w in words]
    return " ".join(parts)


class SearchOrchestrator:
    def __init__(self, backend, config: OrbitConfig):
        self.backend = backend
        self.cfg = config
        self.reset()

    def reset(self) -> None:
        self.pool: Pool | None = None
        self.events: list[SearchEvent] = []
        self.searches = 0
        self.invalidations: list[dict] = []
        self._cache: dict[str, SearchResult] = {}
        self._last_ids: tuple | None = None

    # ------------------------------------------------------------------------------
    def covers(self, pool: Pool | None, state: IntentState) -> bool:
        """True if `pool` contains every product the current intent could select."""
        if pool is None:
            return False
        cur = state.filters(self.cfg.filter_min_confidence)
        for k, v in pool.filters.items():
            if k == "max_price":
                if cur.get("max_price") is None or cur["max_price"] > v:
                    return False
            elif str(cur.get(k, "")).lower() != str(v).lower():
                return False
        return True

    def _search_filters(self, state: IntentState) -> dict:
        f = state.filters(self.cfg.filter_min_confidence)
        if self.cfg.pool_filter_mode == "category":
            f = {k: v for k, v in f.items() if k == "category"}
        return f

    def _ready(self, state: IntentState) -> bool:
        if any(p.startswith("change") for p in state.pending):
            return False
        f = state.filters(self.cfg.filter_min_confidence)
        if "category" not in f:
            return False
        return len(f) >= self.cfg.min_slots_for_search

    def _run(self, state: IntentState, words: list[str], filters: dict, k: int, reason: str) -> SearchResult:
        query = canonical_query(state, words)
        key = json.dumps([query, sorted(filters.items()), k])
        t0 = time.perf_counter()
        cache_hit = key in self._cache
        if cache_hit:
            res = self._cache[key]
        else:
            res = self.backend.search(query, filters, k)
            self._cache[key] = res
            self.searches += 1
        self.events.append(SearchEvent(
            word_index=state.n_words - 1, prefix=" ".join(words), query=query, filters=dict(filters), k=k,
            n_results=len(res.products), complete=res.complete, reason=reason, backend=res.backend,
            latency_ms=res.latency_ms if not cache_hit else 1000 * (time.perf_counter() - t0),
            cache_hit=cache_hit, error=res.error))
        return res

    # ------------------------------------------------------------------------------
    def step(self, state: IntentState, words: list[str]) -> list[dict] | None:
        """Maybe search; return the candidates consistent with the current intent (or None)."""
        cfg = self.cfg
        if self.pool is not None and not self.covers(self.pool, state):
            self.invalidations.append({"word_index": state.n_words - 1, "pool_filters": dict(self.pool.filters),
                                       "now": state.filters(cfg.filter_min_confidence)})
            self.pool = None
        need = self.pool is None
        if self.pool is not None and not self.pool.complete:
            # a truncated pool can be refreshed once more filters are known
            need = set(self._search_filters(state)) - set(self.pool.filters) != set()
        if need and cfg.early_search and self._ready(state) and self.searches < cfg.max_searches_per_request:
            filters = self._search_filters(state)
            reason = "first informative prefix" if not self.events else (
                "pool invalidated by a correction" if self.invalidations else "refine truncated pool")
            res = self._run(state, words, filters, cfg.pool_k, reason)
            self.pool = Pool(res.products, filters, self.events[-1].query, res.complete,
                             state.n_words - 1, self.searches, res.backend)
        if self.pool is None:
            return None
        cands = filter_candidates(self.pool.products, state, cfg.filter_min_confidence)
        ids = tuple(sorted(p["product_id"] for p in cands))
        if self.events and self.events[-1].changed_candidates is None:
            self.events[-1].changed_candidates = ids != self._last_ids
        self._last_ids = ids
        return cands

    # ------------------------------------------------------------------------------
    def final(self, state: IntentState, words: list[str]) -> tuple[list[dict], dict]:
        """Candidates for the complete request, ranked; with a verification report."""
        cfg = self.cfg
        text = " ".join(words)
        report = {"source": None, "relaxed": []}
        if not state.known_slots() and not state.category_hypotheses and not any(state.exclusions.values()):
            report["source"] = "the request names no product attribute"
            return [], report               # a search would only return an arbitrary product
        if self.pool is not None and self.covers(self.pool, state) and self.pool.complete:
            cands = filter_candidates(self.pool.products, state, cfg.filter_min_confidence)
            report["source"] = "early pool (no new search)"
            if cands:
                return rank(cands, state, text), report
        # without a single category the search runs on the other filters; category hypotheses
        # ("shoes" -> running shoes or sneakers) are applied locally by filter_candidates
        filters = state.filters(cfg.filter_min_confidence)
        res = self._run(state, words, filters, 10, "final verification")
        cands = filter_candidates(res.products, state, cfg.filter_min_confidence)
        report["source"] = "final search"
        if cands:
            return rank(cands, state, text), report
        # Nothing satisfies every constraint: relax the budget first, then size, brand and colour;
        # the category goes last. Explicit exclusions ("not Pacevo") are never relaxed.
        order = [s for s in ("max_price", "size", "brand", "colour", "category") if s in filters]
        relaxed = dict(filters)
        fallback = None
        for s in order[:3]:                     # at most 3 relaxation searches
            relaxed.pop(s, None)
            report["relaxed"].append(s)
            res = self._run(state, words, relaxed, 10, f"relaxed without {s}")
            kept = [p for p in res.products if not any(p.get(k) in v for k, v in state.exclusions.items() if v)]
            if kept:
                return rank(kept, state, text), report
            fallback = fallback or res.products
        return (rank(fallback, state, text) if fallback else []), report
