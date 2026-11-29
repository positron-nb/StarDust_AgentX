"""Search backend. Every search is counted by the evaluator's tools.

ORBIT searches through the official ``tools.search`` (exact filters + keyword ranking over the
catalogue). The backend sits behind one small interface (``search(query, filters, k)`` returning a
``SearchResult`` with a completeness flag), so a different search service can be plugged in
without touching the orchestrator or the commit gate.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

PRODUCT_FIELDS = ("product_id", "title", "brand", "category", "colour", "size", "price", "description")


@dataclass
class SearchResult:
    products: list[dict]
    complete: bool              # True if every matching product is in `products`
    backend: str
    latency_ms: float
    k: int
    error: str | None = None
    raw_ids: list[str] = field(default_factory=list)


class LocalBackend:
    """The official local search, counted by the evaluator's ``tools.search``."""
    name = "local"

    def __init__(self, tools):
        self.tools = tools

    def search(self, query: str, filters: dict, k: int) -> SearchResult:
        t0 = time.perf_counter()
        hits = self.tools.search(query=query, filters=filters, k=k)
        ms = 1000 * (time.perf_counter() - t0)
        prods = []
        for rank, h in enumerate(hits):
            p = {f: h.get(f) for f in PRODUCT_FIELDS}
            p["lexical_score"] = h.get("score", 0)
            p["rank_local"] = rank
            prods.append(p)
        return SearchResult(prods, complete=len(hits) < k, backend=self.name, latency_ms=ms, k=k,
                            raw_ids=[p["product_id"] for p in prods])


def make_backend(tools, mode: str = "local") -> LocalBackend:
    return LocalBackend(tools)
