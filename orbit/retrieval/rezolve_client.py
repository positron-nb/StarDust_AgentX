"""Rezolve Labs client: Managed Knowledge Retrieval + Semantic Product Search.

API shape (base URL, paths, ``X-API-KEY`` header, request/response fields) is taken from the
organisers' starter-kit README for this challenge (the Rezolve edition of the kit):

    POST {base}/developer-platform/knowledge-bases                      {"name": ...}  -> data.id
    POST {base}/developer-platform/knowledge-bases/{kb}/documents       multipart "file"  -> data.id
    GET  {base}/developer-platform/knowledge-bases/{kb}/documents/{doc}  -> status, availableFilters
    POST {base}/product-discovery/search
         {"knowledgeBaseId", "query", "filters": {"category": ..., "price_lte": ...}, "limit"}
         -> results (each result's id is the catalogue product_id), hitCount, hasMore

STATUS: NOT VERIFIED AGAINST THE LIVE SERVICE. The authenticated API reference was not
available while this was written (rezolvelabs.com is invitation-only). Every path and field
name is therefore configurable through environment variables, responses are validated
defensively, and the agent falls back to the official local search if a call fails. Do not
present offline results as evidence of a live Rezolve integration.

Standard library only (urllib), so the agent still runs with "nothing to install".
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("orbit.rezolve")


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines); never overrides real environment variables."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class RezolveSettings:
    api_key: str | None = None
    base_url: str = "https://api.rezolvelabs.com/api/v1"
    knowledge_base_id: str | None = None
    search_path: str = "/product-discovery/search"
    kb_path: str = "/developer-platform/knowledge-bases"
    auth_header: str = "X-API-KEY"
    timeout_s: float = 4.0
    max_retries: int = 2
    backoff_s: float = 0.4

    @classmethod
    def from_env(cls, dotenv: Path | None = None) -> "RezolveSettings":
        if dotenv is None:
            dotenv = Path(__file__).resolve().parents[2] / ".env"
        _load_dotenv(dotenv)
        e = os.environ.get
        return cls(
            api_key=e("REZOLVE_API_KEY") or e("REZOLVE_KEY"),
            base_url=e("REZOLVE_BASE_URL", cls.base_url).rstrip("/"),
            knowledge_base_id=e("REZOLVE_KB_ID"),
            search_path=e("REZOLVE_SEARCH_PATH", cls.search_path),
            kb_path=e("REZOLVE_KB_PATH", cls.kb_path),
            auth_header=e("REZOLVE_AUTH_HEADER", cls.auth_header),
            timeout_s=float(e("REZOLVE_TIMEOUT_S", cls.timeout_s)),
            max_retries=int(e("REZOLVE_MAX_RETRIES", cls.max_retries)),
        )

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.knowledge_base_id)


class RezolveError(RuntimeError):
    pass


@dataclass
class SearchResponse:
    ids: list[str]
    items: list[dict]
    has_more: bool | None
    hit_count: int | None
    latency_ms: float
    raw: dict = field(repr=False, default_factory=dict)


@dataclass
class CallRecord:
    endpoint: str
    status: int | None
    latency_ms: float
    ok: bool
    request_id: str
    error: str | None = None


class RezolveClient:
    """Thin, defensive HTTP client with timeout, bounded retries, caching and usage logging."""

    def __init__(self, settings: RezolveSettings | None = None, transport=None):
        self.s = settings or RezolveSettings.from_env()
        self._transport = transport or self._urllib_transport
        self.calls: list[CallRecord] = []
        self._cache: dict[str, SearchResponse] = {}

    # -- transport --------------------------------------------------------------------
    def _urllib_transport(self, method: str, url: str, headers: dict, body: bytes | None, timeout: float):
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def _headers(self, content_type: str | None = "application/json") -> dict:
        if not self.s.api_key:
            raise RezolveError("REZOLVE_API_KEY is not set")
        h = {self.s.auth_header: self.s.api_key, "Accept": "application/json"}
        if content_type:
            h["Content-Type"] = content_type
        return h

    def _request(self, method: str, path: str, payload: dict | None = None,
                 body: bytes | None = None, content_type: str | None = "application/json") -> dict:
        url = self.s.base_url + path
        data = body if body is not None else (json.dumps(payload).encode() if payload is not None else None)
        last_err = None
        for attempt in range(self.s.max_retries + 1):
            rid = uuid.uuid4().hex[:8]
            t0 = time.perf_counter()
            try:
                status, raw = self._transport(method, url, self._headers(content_type), data, self.s.timeout_s)
            except Exception as e:  # network error, timeout
                ms = 1000 * (time.perf_counter() - t0)
                self.calls.append(CallRecord(path, None, ms, False, rid, repr(e)))
                last_err = RezolveError(f"{method} {path} failed: {e!r}")
                time.sleep(self.s.backoff_s * (2 ** attempt))
                continue
            ms = 1000 * (time.perf_counter() - t0)
            ok = 200 <= status < 300
            self.calls.append(CallRecord(path, status, ms, ok, rid, None if ok else raw[:200].decode("utf-8", "replace")))
            log.info("rezolve %s %s -> %s in %.0f ms", method, path, status, ms)
            if ok:
                try:
                    return json.loads(raw.decode("utf-8")) if raw else {}
                except json.JSONDecodeError as e:
                    raise RezolveError(f"non-JSON response from {path}") from e
            if status in (429, 500, 502, 503, 504) and attempt < self.s.max_retries:
                time.sleep(self.s.backoff_s * (2 ** attempt))
                last_err = RezolveError(f"{path} HTTP {status}")
                continue
            raise RezolveError(f"{method} {path} HTTP {status}: {raw[:200]!r}")
        raise last_err or RezolveError(f"{method} {path} failed")

    # -- Managed Knowledge Retrieval: load the catalogue into a knowledge base ----------
    def create_knowledge_base(self, name: str) -> str:
        out = self._request("POST", self.s.kb_path, {"name": name})
        kb = (out.get("data") or {}).get("id") if isinstance(out.get("data"), dict) else out.get("id")
        if not kb:
            raise RezolveError(f"no knowledge-base id in response: {out}")
        return str(kb)

    def upload_document(self, kb_id: str, path: Path) -> str:
        boundary = "----orbit" + uuid.uuid4().hex
        content = Path(path).read_bytes()
        body = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{Path(path).name}\"\r\n"
            f"Content-Type: text/csv\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
        out = self._request("POST", f"{self.s.kb_path}/{kb_id}/documents", body=body,
                            content_type=f"multipart/form-data; boundary={boundary}")
        doc = (out.get("data") or {}).get("id") if isinstance(out.get("data"), dict) else out.get("id")
        if not doc:
            raise RezolveError(f"no document id in response: {out}")
        return str(doc)

    def document_status(self, kb_id: str, doc_id: str) -> dict:
        out = self._request("GET", f"{self.s.kb_path}/{kb_id}/documents/{doc_id}")
        return out.get("data", out) if isinstance(out.get("data"), dict) else out

    # -- Semantic Product Search ------------------------------------------------------
    @staticmethod
    def map_filters(filters: dict | None) -> dict:
        """ORBIT filters -> Rezolve filters (plain value = equals; ranges use _lte/_gte)."""
        out = {}
        for k, v in (filters or {}).items():
            if v is None:
                continue
            if k == "max_price":
                out["price_lte"] = v
            elif k == "min_price":
                out["price_gte"] = v
            else:
                out[k] = v
        return out

    def search(self, query: str, filters: dict | None = None, limit: int = 10,
               use_cache: bool = True) -> SearchResponse:
        if not self.s.knowledge_base_id:
            raise RezolveError("REZOLVE_KB_ID is not set")
        payload = {"knowledgeBaseId": self.s.knowledge_base_id, "query": query or "",
                   "filters": self.map_filters(filters), "limit": int(limit)}
        key = json.dumps(payload, sort_keys=True)
        if use_cache and key in self._cache:
            return self._cache[key]
        t0 = time.perf_counter()
        out = self._request("POST", self.s.search_path, payload)
        ms = 1000 * (time.perf_counter() - t0)
        resp = self.parse_search_response(out, ms)
        if use_cache:
            self._cache[key] = resp
        return resp

    @staticmethod
    def parse_search_response(out: dict, latency_ms: float = 0.0) -> SearchResponse:
        data = out.get("data", out) if isinstance(out, dict) else {}
        if isinstance(data, list):
            results, meta = data, out
        else:
            results = data.get("results") or data.get("items") or out.get("results") or []
            meta = data
        if not isinstance(results, list):
            raise RezolveError(f"unexpected search response shape: {str(out)[:200]}")
        items, ids = [], []
        for r in results:
            if not isinstance(r, dict):
                continue
            pid = r.get("id") or r.get("product_id") or (r.get("metadata") or {}).get("product_id")
            if not pid:
                continue
            ids.append(str(pid))
            items.append(r)
        has_more = meta.get("hasMore") if isinstance(meta, dict) else None
        hit_count = meta.get("hitCount") if isinstance(meta, dict) else None
        return SearchResponse(ids, items, has_more, hit_count, latency_ms, out)

    def usage(self) -> dict:
        lat = [c.latency_ms for c in self.calls]
        return {
            "calls": len(self.calls),
            "ok": sum(c.ok for c in self.calls),
            "errors": sum(not c.ok for c in self.calls),
            "mean_latency_ms": sum(lat) / len(lat) if lat else None,
            "estimated_credits": sum(1 for c in self.calls if c.ok and c.endpoint == self.s.search_path),
        }
