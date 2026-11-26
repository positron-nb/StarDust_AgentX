# Rezolve Labs capabilities used by ORBIT

| # | capability | where | what it does in ORBIT | status at submission |
|---|---|---|---|---|
| 1 | **Semantic Product Search** (`POST /product-discovery/search`) | `orbit/retrieval/rezolve_client.py` (`RezolveClient.search`), `orbit/retrieval/backends.py` (`RezolveBackend`) | Serves every early search on a partial request (canonical query from the understood slots + hard filters, `limit` 50) and the final verification search. `hasMore = false` tells the PCAG gate the candidate pool is complete. Each call is reported to the evaluator with `tools.record_search(1)`. | code-complete; **not yet verified live** (credentials pending) |
| 2 | **Managed Knowledge Retrieval** (knowledge base + document upload) | `scripts/rezolve_setup.py`, `RezolveClient.create_knowledge_base / upload_document / document_status` | Holds `catalogue.csv` so Semantic Product Search can query it; `availableFilters` is checked against the filters ORBIT sends. | code-complete; **not yet verified live** |

Considered and not used (yet): Conversational Product Finder (planned as a second opinion for
requests still ambiguous at the end; see the presentation Q&A) and Live Transcription (voice
stretch goal; Challenge 1 is text-only).

Live evidence is produced by `python scripts/rezolve_live_check.py` and saved to
`reports/rezolve_live_check.json`. Until that file exists from a real run, no live Rezolve
result is claimed anywhere in this submission.
