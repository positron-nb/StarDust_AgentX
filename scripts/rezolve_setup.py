"""One-time Rezolve Labs setup: load the catalogue into a knowledge base (Managed Knowledge Retrieval).

    1. Create a Rezolve Labs account and redeem the team credit coupon.
    2. Put your key in .env:            REZOLVE_API_KEY=...
    3. python scripts/rezolve_setup.py  # creates the KB, uploads catalogue.csv, waits until ready,
                                        # and appends REZOLVE_KB_ID=... to .env

Endpoints follow the organisers' starter-kit README (Rezolve edition); override them with
REZOLVE_BASE_URL / REZOLVE_KB_PATH if the authenticated API reference differs.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from orbit.lexicon import _find_catalogue  # noqa: E402
from orbit.retrieval.rezolve_client import RezolveClient, RezolveError, RezolveSettings  # noqa: E402


def main() -> int:
    s = RezolveSettings.from_env()
    if not s.api_key:
        print("REZOLVE_API_KEY is not set (put it in .env). Nothing was sent.")
        return 2
    client = RezolveClient(s)
    if s.knowledge_base_id:
        print(f"REZOLVE_KB_ID already set ({s.knowledge_base_id}); delete it from .env to create a new one.")
        return 0
    try:
        kb = client.create_knowledge_base("ORBIT PS1 catalogue")
        print("knowledge base:", kb)
        doc = client.upload_document(kb, _find_catalogue())
        print("document:", doc)
        t0 = time.time()
        while time.time() - t0 < 180:
            st = client.document_status(kb, doc)
            status = str(st.get("status", "")).lower()
            print("  status:", status or st)
            if status == "ready":
                print("availableFilters:", st.get("availableFilters"))
                break
            if status in ("failed", "error"):
                print("upload failed:", st.get("error"))
                return 1
            time.sleep(3)
        else:
            print("timed out waiting for the document; check the Rezolve console")
            return 1
    except RezolveError as e:
        print("Rezolve call failed:", e)
        return 1
    env = ROOT / ".env"
    with open(env, "a", encoding="utf-8") as fh:
        fh.write(f"\nREZOLVE_KB_ID={kb}\n")
    print(f"wrote REZOLVE_KB_ID to {env}")
    print("usage:", client.usage())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
