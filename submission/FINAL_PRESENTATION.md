# Finals (IIT Bombay): 10-minute presentation, walkthrough and Q&A prep

## 10-minute outline

| time | slide / action | key message |
|---|---|---|
| 0:00–0:45 | **Title + one-line claim** | "ORBIT finds the product before the shopper finishes, and has never committed to a wrong one on any set we measured." |
| 0:45–1:45 | **The real difficulty** | Guessing early is easy; knowing *when* is hard. Chart: naive "commit when unique" makes 21 wrong commits on dev, all from corrections *after* the product looked certain. Scoring asymmetry: +0.6 × earliness vs −1.0 per wrong commit, so break-even confidence is ≈ 0.92. |
| 1:45–3:00 | **Architecture** (one diagram) | parser → ledger → one early search → local refinement → PCAG → verifier. No LLM on the hot path; 0.15 ms/word. |
| 3:00–4:30 | **PCAG, the core idea** | Separate *which product* (retrieval proves uniqueness) from *is the shopper done?* (evidence patterns). Show the pattern table with dev frequencies and Wilson bounds. Rare evidence cannot pass. The threshold is the score's break-even. |
| 4:30–6:30 | **Live demo** (`docs/DEMO_SCRIPT.md`) | (1) prompt example; (2) correction + stale pool; (3) end correction: the gate waits; (4) one jury request typed live |
| 6:30–7:30 | **Voice demo** (stretch goal) | Play a spoken request into `demo/voice_demo.py`: offline speech-to-text gives timed words, and ORBIT commits about a second before the shopper stops speaking. |
| 7:30–8:45 | **Evidence** | Official evaluator: 45.6 vs 20.0, 100% accuracy, 0 wrong. 5-fold CV: same. Unseen-wording holdout: 47.6, 0 wrong. Ablation bars: B 39.2 → E 39.9 → naive 42.9 (21 wrong) → PCAG 45.6 (0 wrong). Risk-coverage table. |
| 8:45–9:30 | **Feasibility and cost** | about 2 ms of CPU per request, 1.07 searches/request, no paid API, LLM or GPU; one core serves hundreds of requests per second. |
| 9:30–10:00 | **Limits + next** | 58% of best-possible earliness, by design; the lexicon is the weak point for unseen words; next: a semantic search or small-model fallback for words the lexicon does not know, and a streaming microphone front end. |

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

**Q: The problem statement used to require Rezolve Labs. Where did it go?**
The organisers removed that requirement. ORBIT searches only through the official, counted
`tools.search`. The search backend is one small interface (`search(query, filters, k)` with a
completeness flag), so another search service can be plugged in later without touching the
commit gate.

**Q: Latency?**
- The agent's own work is 0.15 ms per word, measured by the official evaluator.
- The one search fires on average 43% of the way through the request. Several more words then
  arrive, so even a slow remote search would be hidden behind typing or speech.

**Q: Cost at scale?**
- About 2 ms of CPU per request and 1.07 searches per request. Only 20 of 300 dev requests
  needed a second search, after a correction.
- No paid API, no LLM tokens, no GPU. One CPU core serves hundreds of requests per second.

**Q: How does the voice demo work, and does it change the agent?**
faster-whisper transcribes the recording offline with word timestamps; the catalogue's brand
names go into its prompt because it cannot know fictional brands. Each word reaches the
unchanged agent at the moment it was spoken. On two test recordings, one with a spoken
correction, it committed the right product 0.84 s and 1.12 s before the shopper stopped
speaking. Speech-to-text mistakes ("no weight" for "no wait") still parsed correctly here, but
a misheard brand or number could cost accuracy; the commit gate still applies.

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
right place for a model is unknown wording, as a fallback when the lexicon finds no category,
so it would add cost only on the rare requests that need it.
