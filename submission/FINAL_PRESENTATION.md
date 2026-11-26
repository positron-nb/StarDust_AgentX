# Finals (IIT Bombay): 10-minute presentation, walkthrough and Q&A prep

## 10-minute outline

| time | slide / action | key message |
|---|---|---|
| 0:00–0:45 | **Title + one-line claim** | "ORBIT finds the product before the shopper finishes, and has never committed to a wrong one on any set we measured." |
| 0:45–1:45 | **The real difficulty** | Guessing early is easy; knowing *when* is hard. Chart: naive "commit when unique" makes 21 wrong commits on dev, all from corrections *after* the product looked certain. Scoring asymmetry: +0.6 × earliness vs −1.0 per wrong commit, so break-even confidence is ≈ 0.92. |
| 1:45–3:00 | **Architecture** (one diagram) | parser → ledger → one early search (Rezolve) → local refinement → PCAG → verifier. No LLM on the hot path; 0.15 ms/word. |
| 3:00–4:30 | **PCAG, the core idea** | Separate *which product* (retrieval proves uniqueness) from *is the shopper done?* (evidence patterns). Show the pattern table with dev frequencies and Wilson bounds. Rare evidence cannot pass. The threshold is the score's break-even. |
| 4:30–6:30 | **Live demo** (`docs/DEMO_SCRIPT.md`) | (1) prompt example; (2) correction + stale pool; (3) end correction: the gate waits; (4) one jury request typed live |
| 6:30–7:30 | **Rezolve Labs** | Semantic Product Search as the search backend over a Managed Knowledge Retrieval KB; `hasMore` = pool completeness for the gate; every call counted. Show `reports/rezolve_live_check.json` if live; otherwise say it is code-complete and awaiting credentials. |
| 7:30–8:45 | **Evidence** | Official evaluator: 45.6 vs 20.0, 100% accuracy, 0 wrong. 5-fold CV: same. Unseen-wording holdout: 47.6, 0 wrong. Ablation bars: B 39.2 → E 39.9 → naive 42.9 (21 wrong) → PCAG 45.6 (0 wrong). Risk-coverage table. |
| 8:45–9:30 | **Feasibility and cost** | ≈1.07 Rezolve credits/request; one CPU core; standard-library Python; latency hidden because the search fires 43% into the request. |
| 9:30–10:00 | **Limits + next** | 58% of best-possible earliness, by design; the lexicon is the weak point for unseen words, and Rezolve semantic search is the remedy; next: Conversational Product Finder for ambiguous categories, voice front end. |

## Technical walkthrough (code tour, if asked)

1. `orbit_agent.py` → `orbit/pipeline.py`: `observe()` runs the whole loop in about 30 lines.
2. `orbit/intent/incremental_parser.py`: `_scan` (longest match + numbers), `_assign` (slots,
   corrections, negation, late constraints), `_pending` (what is unfinished and whether it can
   *change* a slot or only *add* one).
3. `orbit/retrieval/search_orchestrator.py`: `step()` (trigger, invalidation, pool), `final()`
   (verification search, relaxation).
4. `orbit/decision/commit_policy.py`: `hard_wait_reasons`, `evidence_bucket`, `CommitPolicy.decide`.
5. `orbit/evaluation/calibrate.py`: how the table is learned, the CV, the method comparison.
6. `tests/test_pipeline.py::test_no_future_leakage`: the proof that no future words are used.

## Likely jury questions and honest answers

**Q: Isn't the gate just hand-written rules?**
At τ = 0.92 the calibrated gate picks exactly the same patterns as the rule "a correction
already resolved, or a wrap-up phrase", and the scores are identical. The calibration adds
three things:
- the choice is measured (101/101, 77/77, 51/51 vs 183/204 for "just became unique");
- it is tunable to a risk appetite (risk-coverage table: τ = 0.85 adds 4.7 percentage points
  of earliness but makes 17 wrong commits, and the score falls from 45.6 to 42.7);
- it reports a real probability.

We kept the evidence patterns coarse on purpose. With 300 requests, a learned model with many
features would overfit.

**Q: Why not commit as soon as the product is unique? You'd get more earliness.**
On dev, naive commits score 42.9 with 21 wrong commits. PCAG scores 45.6 with 0. Every wrong
commit costs as much as about ten requests' worth of maximum earliness. And the organisers say
the weights may still change, which raises the cost of being aggressive.

**Q: Your dev accuracy is 100%. Isn't that overfitting?**
The lexicon was written while reading dev, so dev filter accuracy is optimistic, and we say so.
That's why we built synthetic sets with wording deliberately absent from dev:
- The first runs on these sets exposed two parser bugs, which we fixed and documented.
- A final 300-request holdout generated after tuning scored 47.6 at 100% accuracy with 0 wrong
  commits.
- These sets were written by us, so the hidden set may still contain words we don't know.
  An unknown word after the last value blocks commits (the `+oov` pattern), and the final
  answer falls back to ranked search, so failures cost earliness or accuracy, not wrong commits.

**Q: Where is the Rezolve integration, really?**
- `orbit/retrieval/rezolve_client.py` (HTTP client with timeout, retries, validation, caching,
  usage log), `backends.py` (`RezolveBackend`, counted with `tools.record_search`), and
  `scripts/rezolve_setup.py` (knowledge-base creation and catalogue upload).
- The API shape follows the organisers' starter-kit README.
- If live credentials have arrived: show `reports/rezolve_live_check.json`. If not, say it
  plainly. The offline numbers use the official local search, and the unit tests use a fake
  transport that is not evidence of live use.

**Q: Why Semantic Product Search and not Conversational Product Finder?**
The gate needs the *set* of candidates and whether it is complete (`hasMore`). A finder that
returns a recommendation hides exactly the information PCAG calibrates on. Semantic search also
covers words our lexicon doesn't know. The finder is our planned addition for requests that
stay ambiguous at the end, as a second opinion before final verification.

**Q: Latency with a network call?**
- The agent's own work is 0.15 ms per word, measured by the official evaluator.
- The one Rezolve call fires on average 43% of the way through the request. Several more words
  then arrive, so a few hundred ms of network latency is hidden behind typing or speech.
- The 4 s timeout and local fallback bound the worst case.

**Q: Cost at scale?**
- About 1.07 searches per request, 1,070 credits per thousand requests. Only 20 of 300 dev
  requests needed a second search, after a correction.
- No LLM tokens, no GPU, and one CPU core handles thousands of words per second.
- The credit price was still to be confirmed by the organisers.

**Q: What happens with a correction after you've committed?**
The commit can't be taken back; the score counts it as wrong. That is why PCAG waits. The final
verifier still returns the corrected product, so accuracy is protected. On every set we ran,
this happened zero times. A structural risk remains if a shopper corrects *after* a wrap-up
phrase ("…for my dad. sorry, size ten"). That never occurs on dev, and we name it as the main
residual risk.

**Q: Hindi-English?**
- Colours (kaala, laal, gulabi, bhura, safed), numbers (saadhe teen hazaar, pandrah sau, dhai
  hazaar, das number), price postpositions (tak, se kam, ke andar), correction words (nahi,
  matlab) and late markers (aur haan, ek aur baat).
- Hindi words that double as English or articles ("ek", "do") count as numbers only next to a
  scale word.
- Code-mixed dev requests: 100% accuracy. Without the Hindi layer, overall dev accuracy drops to
  98.0%, and accuracy on synthetic sets A and B falls to 83% and 78%.

**Q: How do you limit wasted searches?**
- One pooled search, then local refinement.
- Searches are triggered only by informative prefixes, duplicates come from a cache, and the
  pool is invalidated only when a correction makes it stale.
- `max_searches_per_request` is the tunable cap (sweep: 1 → 45.2, 2–5 → 45.6).

**Q: Could an LLM do better?**
On this catalogue the deterministic parser already reaches full filter accuracy on dev and the
synthetic sets. An LLM per word would add latency and cost with nothing measurable to gain. The
right place for a model is unknown wording, and Rezolve's semantic search covers that without
adding per-word cost.
