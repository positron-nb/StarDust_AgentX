# Rezolve Labs setup and live verification

ORBIT uses two Rezolve Labs capabilities:

| capability | role in ORBIT | code |
|---|---|---|
| Managed Knowledge Retrieval | holds `catalogue.csv` in a knowledge base | `scripts/rezolve_setup.py`, `RezolveClient.create_knowledge_base / upload_document / document_status` |
| Semantic Product Search | every early search and the final verification search | `RezolveClient.search`, `RezolveBackend` (`orbit/retrieval/`) |

## Current status (23 Nov 2026)

* **Not verified live.** Rezolve Labs sign-in is invitation-only, and no API key or credit
  coupon was available while ORBIT was built. The authenticated API reference could not be read.
* **Source of the API shape:** the organisers' starter-kit README, Rezolve edition:
  - base `https://api.rezolvelabs.com/api/v1`, header `X-API-KEY`;
  - `POST /developer-platform/knowledge-bases`;
  - `POST …/{kb}/documents` (multipart `file`);
  - `GET …/{kb}/documents/{doc}` (`status`, `availableFilters`);
  - `POST /product-discovery/search` with `knowledgeBaseId`, `query`, `filters` (equals, or `price_lte` / `_gte` for ranges) and `limit`;
  - the response returns ids equal to the catalogue `product_id`, plus `hitCount` and `hasMore`.

  Every path and header is overridable in `.env`, in case the authenticated reference differs.
* Offline tests use a fake transport (`tests/test_retrieval.py`). They check request shape,
  retries, validation and search counting. **They are not evidence of live integration.**

## Steps

1. Create the team's Rezolve Labs account (invite email) and redeem the credit coupon.
2. Create an API key in the Rezolve console.
3. Copy the environment template, then put the key in `.env`:

   ```bash
   cp .env.example .env
   ```

   Set `REZOLVE_API_KEY=...` in `.env`. Never commit `.env`; it is already in `.gitignore`.
4. Load the catalogue:

   ```bash
   python scripts/rezolve_setup.py
   ```

   This creates a knowledge base, uploads `starter_kit/catalogue.csv`, waits for status `ready`,
   prints `availableFilters`, and appends `REZOLVE_KB_ID` to `.env`. Check that `availableFilters`
   includes `category, colour, size, brand, price`.
5. Verify live:

   ```bash
   python scripts/rezolve_live_check.py --limit 30
   ```

   It sends three probe searches: the full request, the partial request "black running", and a
   filtered search. Then it runs ORBIT with `backend=rezolve` and with `backend=local` on 30 dev
   requests through the official evaluator, and writes `reports/rezolve_live_check.json`
   (ids, `hasMore`, latency, scores, searches, credits). **This file is the evidence for the
   architecture note and the demo.**
6. Run anything with Rezolve:
   - `ORBIT_BACKEND=rezolve python -m orbit.trace "…"`
   - `python demo/server.py` (the header turns green and says "Rezolve … (live)")
   - `cd starter_kit && ORBIT_BACKEND=rezolve python evaluate.py --agent ../orbit_agent.py`

## What to check on the first live run

* Results must carry the catalogue `product_id` as `id`. If they don't, set the id field in
  `RezolveClient.parse_search_response`.
* If results do not echo the catalogue columns, `RezolveBackend` reads attributes of the
  *returned* ids from the local product file (it never discovers products there). If they do
  echo them, nothing is read locally.
* `hasMore` must be `false` when all matches fit in `limit`. The gate relies on this to know a
  pool is complete. If `limit` is capped below 50, set `ORBIT_POOL_K` to that cap.
* Latency: the call is made at the first informative prefix (43% into the request on average),
  so up to a few hundred ms is hidden behind the rest of the typing.

## Cost

One credit per semantic search, per the starter-kit README. ORBIT averages 1.07 searches per
request on dev (worst case 1 + `max_searches_per_request`), so 1,000 shopper requests cost
about 1,070 credits. The per-credit price and the coupon amount were "to be confirmed" by the
organisers at build time.
