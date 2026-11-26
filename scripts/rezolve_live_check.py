"""Live Rezolve verification: real API calls, real latency, real credits.

    python scripts/rezolve_live_check.py --limit 30

1. Sends three semantic searches (full request, partial request, filtered) and prints the raw
   result ids, hasMore, hitCount and latency.
2. Runs ORBIT with backend=rezolve on the first N dev requests through the official evaluator
   (each Rezolve call is counted with tools.record_search) and compares with backend=local.
3. Writes reports/rezolve_live_check.json. That file - not the offline benchmark - is the
   evidence of the live integration.

Refuses to run without REZOLVE_API_KEY and REZOLVE_KB_ID.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from orbit.config import OrbitConfig  # noqa: E402
from orbit.evaluation.harness import agent_class, load_requests, official  # noqa: E402
from orbit.retrieval.rezolve_client import RezolveClient, RezolveError, RezolveSettings  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=30)
    a = ap.parse_args(argv)
    s = RezolveSettings.from_env()
    if not s.configured:
        print("REZOLVE_API_KEY and REZOLVE_KB_ID are required (see docs/REZOLVE_SETUP.md). Nothing was sent.")
        return 2
    client = RezolveClient(s)
    probes = [("black running shoes size nine under two thousand", {}),
              ("black running", {}),
              ("running shoes", {"category": "running shoes", "colour": "black", "size": "9", "max_price": 4000})]
    out = {"probes": [], "settings": {"base_url": s.base_url, "search_path": s.search_path}}
    for q, f in probes:
        try:
            r = client.search(q, f, limit=5, use_cache=False)
            out["probes"].append({"query": q, "filters": f, "ids": r.ids, "has_more": r.has_more,
                                  "hit_count": r.hit_count, "latency_ms": round(r.latency_ms, 1)})
            print(f"{q!r} {f} -> {r.ids} hasMore={r.has_more} ({r.latency_ms:.0f} ms)")
        except RezolveError as e:
            out["probes"].append({"query": q, "filters": f, "error": str(e)})
            print("FAILED:", e)
    ev = official()
    reqs = load_requests()[: a.limit]
    for backend in ("rezolve", "local"):
        t0 = time.perf_counter()
        res, per_word = ev.run(agent_class(OrbitConfig(backend=backend)), reqs)
        s_ = ev.summarise(res)
        out[backend] = {k: round(v, 4) if isinstance(v, float) else v for k, v in s_.items()}
        out[backend]["wall_s"] = round(time.perf_counter() - t0, 2)
        out[backend]["ms_per_word_mean"] = round(1000 * sum(per_word) / len(per_word), 2)
        print(backend, json.dumps(out[backend]))
    out["usage_probe_client"] = client.usage()
    path = ROOT / "reports" / "rezolve_live_check.json"
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
