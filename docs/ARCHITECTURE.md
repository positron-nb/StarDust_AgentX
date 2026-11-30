# ORBIT architecture

ORBIT is a small, deterministic, measurable pipeline. There is no LLM on the hot path: every
word is processed in about 0.15 ms on a laptop CPU, and nothing needs a network connection.
Each component maps to one module.

```
                 ┌──────────────────────── observe(word) ────────────────────────┐
 word ─► A. Incremental parser ─► B. Intent ledger ─► D. Search orchestrator ─► F. Hybrid ranker
         intent/incremental_parser  intent/intent_ledger  retrieval/search_       retrieval/hybrid_ranker
         + tokenizer, numbers,      (what changed, why,   orchestrator            (hard filters, RRF)
           lexicon (Hindi too)       invalidations)        │ one pooled search      │
                                                           ▼                        ▼
                                             E. Backend: official             G. Stability tracker
                                                tools.search (counted)           decision/candidate_stability
                                                                                      │
                                                                                      ▼
 C. Hypothesis engine (prediction/hypothesis_engine) ───────────────► H. PCAG commit policy
                                                                        decision/commit_policy
                                                                        + prediction/confidence_calibration
                                                                              │
                                                     {"commit": id, "filters": …, "confidence": p}
 finish() ─► D. final search / pool ─► I. Final verifier (decision/final_verifier) ─► product_id
```

## A. Incremental intent understanding (`orbit/intent/`)

* **Tokenizer** keeps punctuation beside each word. Commas and full stops matter: ". no, change
  that to …" and ", oh, and …" start at clause boundaries.
* **Lexicon** (`orbit/lexicon.py`) is built from `catalogue.csv`'s *vocabulary*: 16 categories,
  16 colours, 18 brands, the size system of each category, and the categories each brand sells.
  On top of that sit curated synonyms, each with a strength. Examples: runners and jogging shoes →
  running shoes; slides and floaters → sandals; joggers → track pants; rucksack and bag pack →
  backpacks; navy blue → navy; golden → gold; kaala → black; gulabi → pink. It also covers price,
  size, correction, late-constraint and negation markers. Ambiguous words ("shoes", "pants",
  "trainers") produce several category hypotheses instead of one guess.
* **Spoken numbers** in English ("forty five hundred", "one thousand five hundred") and Hindi
  ("saadhe teen hazaar", "pandrah sau", "dhai hazaar") are parsed. Hindi function words that
  double as numbers ("ek", "do") count as numbers only next to a scale word.
* **Slot assignment** walks the matched items. A number's role (size or price) comes from the
  keywords around it ("size 9", "32 waist", "2000 tak", "₹1,500") and the category's size
  system. Each slot records value, confidence, status (explicit / inferred), evidence text, word
  index, a corrected flag, hard-vs-soft, and its change history.
* **Pending detection** marks a prefix that ends mid-value. Each pending item has a type:
  - `change:*` can change a slot: "casual …", "extra …", "forty …", "no wait …", "under …".
  - `add:*` can only add a constraint: "for …", "by …", "oh and …".
  Only `change` pendings block a commit, because an *added* constraint cannot change a candidate that is already unique.
* The parser re-reads the whole prefix at every word, so it is a pure function of the words
  received. No future word can leak into an earlier prediction, and a unit test checks this.

## B. Correction-aware intent ledger

* A value after a correction marker ("no wait", "oops", "actually", "I meant", "make that",
  "or rather", "nahi", "matlab", …) replaces the earlier value and is logged as a correction. A
  correction counts only if it actually replaced a value.
* A bare value after a marker inherits the corrected slot, so "size eight, actually six" sets size 6.
* "not Strydo" / "except black" become exclusions, never requirements. "not more than" is a price.
* Late constraints ("also", "oh, and", "one more thing", "aur haan", …) are recorded as such.
* The ledger diffs consecutive readings. It marks entries that invalidate earlier results; a
  lower budget does not invalidate, because it only narrows. Unrelated slots are preserved.

## C. Multi-hypothesis prediction (`orbit/prediction/hypothesis_engine.py`)

For each slot the engine gives a distribution, built from parser evidence plus the empirical
distribution over candidates consistent with everything said so far. This is what the shopper
is likely to say next. The product posterior is uniform over consistent candidates. No
probability is hard-coded.

## D. Early retrieval and search orchestration (`orbit/retrieval/search_orchestrator.py`)

*Retrieve once, refine locally.*

| mechanism | behaviour |
|---|---|
| prefix-aware trigger | search when the category plus ≥1 more confident slot are known and nothing that could change a slot is pending |
| pool | `k = 50`; fewer results than `k` means the pool is complete, so later constraints are applied locally with no new search |
| invalidation | the pool is dropped when a filter it was fetched with changes (a correction) or a budget rises |
| refresh | a truncated pool is re-fetched once more filters are known |
| dedup / cache | identical searches within a request are served from cache and not re-sent |
| budget | `max_searches_per_request` (default 3) caps early searches; the final verification search is always allowed |
| telemetry | every search records word index, prefix, query, filters, k, results, completeness, reason, backend, latency, cache hit, and whether it changed the candidate set |

On dev: 1.07 searches per request (wasted 0.07; 280 requests use exactly one search, 20 use two, mostly after a correction invalidated the pool). The first search fires on average 43% of the way through the request; its median pool is 10 products and it is complete in 98.7% of requests.

## E. Search backend (`orbit/retrieval/backends.py`)

* Every search goes through the official `tools.search`, so the evaluator counts it.
* The backend is one small interface: `search(query, filters, k)` returns the products and a
  `complete` flag (fewer than `k` results means every match is in the pool). The gate relies on
  that flag to know a candidate pool is complete.
* Because the interface is that small, another search service (a semantic or vector search,
  say) can be added without touching the orchestrator or the commit gate. The ranker already
  fuses any extra source's ranks (`rank_<source>`).

## F. Hybrid ranking (`orbit/retrieval/hybrid_ranker.py`)

Hard constraints (explicit category, colour, size, brand, budget, exclusions, and category
hypotheses) remove candidates outright. Survivors are ordered by Reciprocal Rank Fusion of the
official search's keyword rank (plus any other source's rank) and a soft-evidence rank (agreement with
low-confidence slots and the request text). Ties go to the cheaper product, as in the official
search.

## G + H. Prefix-Stable Candidate Agreement Gate (PCAG) (`orbit/decision/`)

**Hard WAIT conditions** are never learned and can never be overridden:

- not exactly one candidate;
- the pool may be truncated;
- the candidate breaks a hard constraint;
- a `change` pending is open;
- the stability window is not met.

**Evidence pattern** of an eligible moment, from these signals:

- a correction or late constraint already resolved (`modification`);
- a wrap-up word after the last value (`closing`, or `closing_for` for "for …");
- the candidate unique for ≥1 word with no sentence break (`stable`);
- the candidate unique only as of this word (`fresh`);
- an unreadable word since the last value (`+oov`).

**Calibration** (`python -m orbit.evaluation.calibrate`):

1. Run ORBIT on dev with commits off and label every eligible moment by whether its unique candidate is the target. Count each (request, pattern) pair once.
2. Estimate P(correct | pattern) by histogram binning with Laplace smoothing.
3. Commit when the one-sided 95% **Wilson lower bound** ≥ 0.92.

Using the bound rather than the point estimate is a selective-prediction risk control: a pattern
seen a handful of times cannot clear the bar. The threshold 0.92 is the break-even point of the
official score, since a correct commit gains ≈ 0.6 × (words saved / n) and a wrong one loses 1.0.
It sits in the middle of the zero-wrong-commit plateau (0.90–0.93) of the 5-fold
cross-validation.

| pattern (dev) | correct/total | Wilson LB | commits? |
|---|---|---|---|
| modification | 101/101 | 0.974 | yes |
| closing | 77/77 | 0.966 | yes |
| closing_for | 51/51 | 0.950 | yes |
| stable | 68/73 | 0.866 | no |
| fresh | 183/204 | 0.857 | no |

Naive "commit when one candidate remains" gives 21 wrong commits on dev, all caused by
corrections that arrive after the product already looked unique. PCAG gives 0 and keeps about 58% of
the best possible earliness (9.5% of 16.3%). At τ = 0.92 the calibrated gate selects the same patterns as the
plain rule "modification or wrap-up". The calibration's value is that this choice is backed by
data, tunable (a risk-coverage curve is in the report), and reported as a probability with
every observation.

## I. Final verification (`orbit/decision/final_verifier.py`)

At `finish()` the full request is parsed. The committed product is re-checked against every
hard constraint, and if it fails, the best verified candidate is returned instead. Accuracy
never depends on the commit being right. If nothing satisfies all constraints, the budget is
relaxed first, then size, brand and colour, with the category last; an explicit exclusion
("not Pacevo") is never relaxed. A request that names no product attribute at all gets no
search and no answer, rather than an arbitrary product.

## J. Benchmarking (`orbit/evaluation/`)

`harness.py` imports the official `run`, `score_one` and `summarise`; nothing re-implements
scoring. `calibrate.py` handles calibration and CV, `ablation.py` the variants A–G and parameter
sweeps, `benchmark_runner.py` produces `results.json` and the report, and `challenge_gen.py`
generates unseen-wording stress sets.

## K. Demo (`demo/`)

`python demo/server.py` serves a single page that streams a request word by word into a live
`OrbitAgent`. It shows intent with evidence, the ledger, the counted searches, the candidates,
the PCAG decision with its calibrated probability and threshold, and the final verification.

## L. Voice demo (`demo/voice_demo.py`, stretch goal)

A spoken request is transcribed offline by faster-whisper with word timestamps. The catalogue's
fictional brand names go into the recogniser's prompt. Each word is passed to `OrbitAgent.observe`
at the moment it was spoken, so the output shows how many seconds before the end of speech ORBIT
committed. The agent itself is unchanged; speech-to-text is only a different source of words.

