"""ORBIT live demo server (standard library only).

    python demo/server.py            # then open http://localhost:8765

The page streams a request word by word into a real ``OrbitAgent``; every panel shows the
agent's actual state: parsed intent, ledger, searches (counted by the official ``Tools``),
candidates from the catalogue, the PCAG decision and the final verification.

Backend: local official search by default; if REZOLVE_API_KEY and REZOLVE_KB_ID are set
(.env), searches go to Rezolve Labs Semantic Product Search and the header says so.
"""
from __future__ import annotations

import json
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "starter_kit"))

import evaluate  # noqa: E402  official Tools (search counting)

from orbit.config import OrbitConfig  # noqa: E402
from orbit.pipeline import OrbitAgent  # noqa: E402
from orbit.retrieval.backends import RezolveBackend  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
SESSIONS: dict[str, tuple[OrbitAgent, object]] = {}
LOCK = threading.Lock()

EXAMPLES = [
    {"label": "Prompt example", "text": "black Pacevo running shoes size nine under four thousand for my brother"},
    {"label": "Correction + stale pool", "text": "hey do you have any black Urbanyx hoodie size M, no wait, grey under 1100 for the gym"},
    {"label": "Late constraint", "text": "show me Sonquil headphones under 7,500, also, in blue for my brother"},
    {"label": "End correction (gate waits)", "text": "I need Pacevo navy tshirt medium, below eight hundred. no, change that to large"},
    {"label": "Hindi-English", "text": "mujhe gulabi Mehrin dress XS saadhe teen hazaar tak chahiye please"},
    {"label": "Brand correction", "text": "hey, do you have any Northweft, or rather Tanaro black pair of jeans 32 waist, under twenty five hundred for my brother"},
    {"label": "Negation", "text": "white running shoes size 9 but not Kudova for my brother"},
    {"label": "Price correction", "text": "Pacevo maroon hoodie size M under 2000, no, under 1500 for office"},
    {"label": "Dev request (plain)", "text": "hi, I want Loomsy navy blue casual sneakers within forty five hundred, size 7 if you have it"},
]


def product_view(p: dict | None) -> dict | None:
    if not p:
        return None
    keys = ("product_id", "title", "brand", "category", "colour", "size", "price", "fused_score")
    return {k: p.get(k) for k in keys}


def step_view(agent: OrbitAgent, out: dict, n_events_before: int, n_inval_before: int) -> dict:
    st = agent.trace[-1]
    s = st.state
    cands = st.candidates
    d = st.decision
    return {
        "word_index": st.word_index, "word": st.word, "prefix": " ".join(agent.words),
        "intent": {k: v.as_dict() for k, v in s.slots.items()},
        "exclusions": {k: sorted(v) for k, v in s.exclusions.items() if v},
        "category_hypotheses": s.category_hypotheses,
        "pending": s.pending,
        "hypotheses": st.hypotheses,
        "ledger": [vars(e) for e in st.ledger],
        "search_count": agent.orch.searches,
        "search_budget": agent.cfg.max_searches_per_request,
        "new_searches": [vars(e) for e in agent.orch.events[n_events_before:]],
        "invalidated": len(agent.orch.invalidations) > n_inval_before,
        "pool": None if agent.orch.pool is None else {"filters": agent.orch.pool.filters, "size": len(agent.orch.pool.products),
                                                      "complete": agent.orch.pool.complete, "backend": agent.orch.pool.backend},
        "n_candidates": None if cands is None else len(cands),
        "candidates": [product_view(c) for c in (cands or [])[:8]],
        "leader": agent.stability.leader,
        "stable_words": agent.stability.stable_words(st.word_index),
        "trajectory": [vars(p) for p in agent.stability.trajectory],
        "decision": {"commit": "commit" in out, "probability": d.probability, "lower_bound": d.lower_bound,
                     "bucket": d.bucket, "reasons": d.reasons, "evidence": list(d.evidence),
                     "threshold": agent.cfg.commit_threshold},
        "committed": st.committed, "commit_word": agent.commit_word,
        "latency_ms": round(st.latency_ms, 3),
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            data = (STATIC / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif self.path == "/api/info":
            tools = evaluate.Tools()
            agent = OrbitAgent(tools, keep_trace=True)
            live = isinstance(agent.backend, RezolveBackend)
            self._json({"backend": "Rezolve Labs Semantic Product Search (live)" if live else
                        "Official local search (offline; Rezolve not configured)",
                        "rezolve_live": live, "config": vars(agent.cfg),
                        "calibration": agent.policy.cal.table, "examples": EXAMPLES})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        body = self._body()
        if self.path == "/api/start":
            sid = uuid.uuid4().hex[:10]
            tools = evaluate.Tools()
            cfg = OrbitConfig.from_env()
            if "commit_threshold" in body:
                cfg = cfg.with_overrides(commit_threshold=float(body["commit_threshold"]))
            agent = OrbitAgent(tools, config=cfg, keep_trace=True)
            agent.start(sid)
            with LOCK:
                SESSIONS[sid] = (agent, tools)
            self._json({"session": sid})
        elif self.path == "/api/observe":
            agent, tools = SESSIONS[body["session"]]
            ne, ni = len(agent.orch.events), len(agent.orch.invalidations)
            out = agent.observe(str(body["word"]))
            self._json(step_view(agent, out, ne, ni))
        elif self.path == "/api/finish":
            agent, tools = SESSIONS.pop(body["session"])
            ne = len(agent.orch.events)
            final = agent.finish()
            rep = agent.report
            prod = agent.final_product()
            usage = agent.backend.client.usage() if isinstance(agent.backend, RezolveBackend) else None
            self._json({"final": final, "product": product_view(prod) if prod else None,
                        "report": vars(rep) if rep else None, "searches": agent.orch.searches,
                        "new_searches": [vars(e) for e in agent.orch.events[ne:]],
                        "commit_word": agent.commit_word, "committed": agent.committed["product_id"] if agent.committed else None,
                        "rezolve_usage": usage})
        else:
            self._json({"error": "not found"}, 404)


def main(port: int = 8765):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"ORBIT demo on http://localhost:{port}")
    srv.serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
