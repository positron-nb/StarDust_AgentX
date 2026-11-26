# ORBIT Commerce: architecture note (1 page)

**Rezolve Labs capabilities used**

1. **Semantic Product Search** (`POST /product-discovery/search`) is the search backend for
   every early search and the final verification. `hasMore` tells the gate whether a pool is
   complete.
2. **Managed Knowledge Retrieval** (knowledge base + document upload) holds `catalogue.csv`.

Status: the integration is code-complete. It has not yet been verified live, because team
credentials were pending at submission. Offline runs use the official local search, and every
search on either path is counted by the evaluator.

Flow per word: Parser → Ledger → Orchestrator (one counted Rezolve Semantic Product Search, then local refinement) → Ranker → Stability tracker → PCAG gate → commit or wait. At finish(): Final verifier → product_id.

1. **Incremental input processing.** Every word re-reads the prefix, so the reading is a pure
   function of the words received and nothing leaks from the future. A catalogue-aware lexicon
   covers categories, colours, brands, size systems, synonyms, and Hindi-English terms. Spoken
   numbers are parsed ("forty five hundred", "saadhe teen hazaar"), and a number's role (size
   vs budget) comes from its keywords. Unfinished prefixes are flagged ("casual…", "forty…",
   "no wait…").
2. **Intent prediction and correction-aware state.** Each slot carries value, confidence,
   explicit/inferred status, evidence text, a corrected flag and a history.
   - A value after a correction marker replaces the old one; a bare value inherits the
     corrected slot ("size eight, actually six").
   - "not X" becomes an exclusion. Ambiguous words keep several category hypotheses.
   - The ledger logs every change and flags results it makes stale.
3. **Search orchestration.** Once the category plus one more slot is known (43% into the
   request on average), one search fetches the full candidate pool: limit 50, complete when
   `hasMore` is false or fewer than 50 come back. Later words filter the pool locally. A
   correction to a filter the pool was fetched with invalidates it and triggers a re-search.
   There is a per-request cache and a configurable early-search budget (default 3). On dev:
   1.07 searches per request.
4. **Candidate ranking.** Hard constraints (explicit slots, budget, exclusions) remove
   candidates. Survivors are ordered by Reciprocal Rank Fusion of the Rezolve semantic rank,
   the local keyword rank and a soft-evidence rank. Ids are always catalogue `product_id`s.
5. **Confidence calibration.** At each word where exactly one verified candidate remains, the
   moment is classed as `modification`, `closing`, `closing_for`, `stable` or `fresh`
   (+`oov`). P(correct | pattern) is measured on dev with commits switched off. Binned
   calibration beat Platt and isotonic on held-out ECE.
6. **Commit decision (PCAG).**
   - Hard WAIT conditions: not exactly one candidate, a truncated pool, a constraint broken,
     or an unfinished value.
   - Otherwise COMMIT iff the pattern's one-sided 95% Wilson lower bound is ≥ 0.92, the
     official score's break-even point.

   | pattern | dev | lower bound | commits |
   |---|---|---|---|
   | modification | 101/101 | 0.974 | yes |
   | closing | 77/77 | 0.966 | yes |
   | closing_for | 51/51 | 0.950 | yes |
   | stable | 68/73 | 0.866 | no |
   | fresh | 183/204 | 0.857 | no |

7. **Final verification.** The full request is re-parsed. The committed product is re-checked
   against every constraint and replaced by the best verified candidate if it fails, with
   least-certain constraints relaxed only if nothing fits.

**Results.** Official evaluator on dev: score 45.6 against the baseline's 20.0, accuracy 100%
against 52.7%, 0 wrong commits, and earliness of 9.5% of the request (best possible 16.3%).
Five-fold CV gives 45.6 with 0 wrong commits. On a synthetic holdout with unseen wording, ORBIT
scores 47.6, at 100% accuracy and 0 wrong commits. Latency is 0.15 ms per word, with no LLM and
no GPU.
