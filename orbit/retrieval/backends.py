"""Search backends. Every search, local or external, is counted by the evaluator's tools.

* ``LocalBackend``  - the official ``tools.search`` (exact filters + keyword ranking).
* ``RezolveBackend`` - Rezolve Labs Semantic Product Search over a knowledge base holding the
  catalogue; each call is reported with ``tools.record_search(1)``. If a call fails, the same
  request is answered by the local backend (and that search is counted too).
"""
from __future__ import annotations

import csv
import logging
import time
from dataclasses import dataclass, field

from .rezolve_client import RezolveClient, RezolveError, RezolveSettings

log = logging.getLogger("orbit.backend")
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


class RezolveBackend:
    """Rezolve Semantic Product Search with local fallback."""
    name = "rezolve"

    def __init__(self, tools, client: RezolveClient | None = None, catalogue_path: str | None = None):
        self.tools = tools
        self.client = client or RezolveClient()
        self.fallback = LocalBackend(tools)
        self._details: dict[str, dict] | None = None
        self._catalogue_path = catalogue_path
        self.failures = 0

    def _detail(self, pid: str) -> dict | None:
        """Attributes of a product that a Rezolve search already returned.

        Used only when the search response does not echo the catalogue columns; it reads
        attributes of an id we were given, it never discovers products.
        """
        if self._details is None:
            from ..lexicon import _find_catalogue
            path = self._catalogue_path or _find_catalogue()
            with open(path, newline="", encoding="utf-8") as fh:
                self._details = {r["product_id"]: dict(r, price=int(r["price"])) for r in csv.DictReader(fh)}
        return self._details.get(pid)

    def _hydrate(self, item: dict, pid: str) -> dict | None:
        src = dict(item)
        for nested in ("metadata", "fields", "attributes", "document", "data"):
            if isinstance(item.get(nested), dict):
                src.update(item[nested])
        if all(src.get(f) is not None for f in ("category", "colour", "brand", "price")):
            p = {f: src.get(f) for f in PRODUCT_FIELDS}
            p["product_id"] = pid
            p["size"] = str(p.get("size") or "")
            try:
                p["price"] = int(float(p["price"]))
            except (TypeError, ValueError):
                return self._detail(pid)
            return p
        d = self._detail(pid)
        return dict(d) if d else None

    def search(self, query: str, filters: dict, k: int) -> SearchResult:
        self.tools.record_search(1)            # every external call counts
        try:
            resp = self.client.search(query, filters, limit=k)
        except RezolveError as e:
            self.failures += 1
            log.warning("Rezolve search failed (%s); falling back to local search", e)
            res = self.fallback.search(query, filters, k)
            res.error = str(e)
            res.backend = "local-fallback"
            return res
        prods = []
        for rank, (pid, item) in enumerate(zip(resp.ids, resp.items)):
            p = self._hydrate(item, pid)
            if p is None:
                continue
            p["rank_rezolve"] = rank
            p["rezolve_score"] = item.get("score")
            prods.append(p)
        complete = (resp.has_more is False) if resp.has_more is not None else len(resp.ids) < k
        return SearchResult(prods, complete, self.name, resp.latency_ms, k, raw_ids=resp.ids)


def make_backend(tools, mode: str = "auto"):
    mode = (mode or "auto").lower()
    if mode == "local":
        return LocalBackend(tools)
    settings = RezolveSettings.from_env()
    if mode == "rezolve" or (mode == "auto" and settings.configured):
        if not settings.configured:
            log.warning("backend=rezolve requested but REZOLVE_API_KEY / REZOLVE_KB_ID are missing; using local")
            return LocalBackend(tools)
        return RezolveBackend(tools, RezolveClient(settings))
    return LocalBackend(tools)
