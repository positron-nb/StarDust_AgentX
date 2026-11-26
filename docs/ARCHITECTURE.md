# ORBIT architecture

ORBIT is a small, deterministic, measurable pipeline. There is no LLM on the hot path: every
word is processed in about 0.15 ms on a laptop CPU, and the only network dependency is the
search backend. Each component maps to one module.

```
                 ┌──────────────────────── observe(word) ────────────────────────┐
 word ─► A. Incremental parser ─► B. Intent ledger ─► D. Search orchestrator ─► F. Hybrid ranker
         intent/incremental_parser  intent/intent_ledger  retrieval/search_       retrieval/hybrid_ranker
         + tokenizer, numbers,      (what changed, why,   orchestrator            (hard filters, RRF)
           lexicon (Hindi too)       invalidations)        │ one pooled search      │
                                                           ▼                        ▼
                                             E. Backend: Rezolve Semantic     G. Stability tracker
                                                Product Search (counted via      decision/candidate_stability
                                                record_search) or official            │
                                                tools.search                          ▼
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

## E. Rezolve Labs integration (`orbit/retrieval/rezolve_client.py`, `backends.py`, `scripts/`)

* **Managed Knowledge Retrieval**: `scripts/rezolve_setup.py` creates a knowledge base, uploads
  `catalogue.csv`, polls until the document is ready, and stores `REZOLVE_KB_ID`.
* **Semantic Product Search**: `RezolveBackend.search` sends
  `POST /product-discovery/search {knowledgeBaseId, query, filters, limit}`. Filters are mapped:
  `max_price` → `price_lte`, and a plain value means equals. Each call is reported with
  `tools.record_search(1)`, so the evaluator charges it like any search. `hasMore` tells the
  orchestrator whether the pool is complete, which is the same contract the gate needs.
  Result ids are the catalogue `product_id`s. If a result does not echo the catalogue columns,
  attributes of the *returned* id are read from the local product file; this reads details of a
  product already retrieved and never discovers products.
* **Engineering**: secrets come from `.env` / environment only; 4 s timeout; bounded retries with
  backoff on 429/5xx; response-shape validation; per-request cache; call log with latency and an
  estimated credit count; automatic fallback to the official local search, which is also counted.
* **Status**: the API shape comes from the organisers' starter-kit README (Rezolve edition)
  and is configurable by environment variable. It has **not** been exercised live, because no
  credentials were available. `scripts/rezolve_live_check.py` produces the live evidence once
  a key exists.
* **Why Semantic Product Search, not Conversational Product Finder.** PCAG needs a candidate
  *set*, and knowing whether that set is complete, at the moment of decision. A finder that
  returns a recommendation would hide the information the gate calibrates on. Semantic search
  also covers unseen wording, the main weakness of a lexicon. The finder is the natural next
  step for genuinely ambiguous requests (see the presentation Q&A).

## F. Hybrid ranking (`orbit/retrieval/hybrid_ranker.py`)

Hard constraints (explicit category, colour, size, brand, budget, exclusions, and category
hypotheses) remove candidates outright. Survivors are ordered by Reciprocal Rank Fusion of the
Rezolve semantic rank, the local keyword rank, and a soft-evidence rank (agreement with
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
never depends on the commit being right. If nothing satisfies all constraints, constraints are
relaxed from least to most certain.

## J. Benchmarking (`orbit/evaluation/`)

`harness.py` imports the official `run`, `score_one` and `summarise`; nothing re-implements
scoring. `calibrate.py` handles calibration and CV, `ablation.py` the variants A–G and parameter
sweeps, `benchmark_runner.py` produces `results.json` and the report, and `challenge_gen.py`
generates unseen-wording stress sets.

## K. Demo (`demo/`)

`python demo/server.py` serves a single page that streams a request word by word into a live
`OrbitAgent`. It shows intent with evidence, the ledger, the counted searches, the candidates,
the PCAG decision with its calibrated probability and threshold, and the final verification.
