# ORBIT Commerce: Online Retrieval with Belief-Informed Intent Tracking

Team StarDust (TM-B2F0E8953BB) · AgentX Challenge 1: Anticipatory Commerce

**Problem.** Shopping assistants wait for the shopper to finish, then search. A good salesperson
walks to the shelf halfway through "black running shoes, size nine, under two thousand…", but
only commits once sure. Guessing early is easy; knowing when a guess is safe is not. On the
AgentX dev set, committing as soon as one product fits the words so far makes 21 wrong commits
in 300 requests, because shoppers correct themselves after the product already looks certain
("…medium, below eight hundred. no, change that to large").

**Innovation: the Prefix-Stable Candidate Agreement Gate (PCAG).** ORBIT separates *what* the
shopper wants from *whether they have finished saying it*.

- Retrieval makes uniqueness verifiable: exactly one catalogue product satisfies every
  constraint heard so far.
- PCAG classifies that moment into evidence patterns: a correction already resolved, a
  wrap-up phrase, a stable candidate, or a candidate that just became unique.
- It commits only when the pattern's 95% Wilson lower bound on P(correct), measured on
  development data, clears 0.92, the official score's break-even point.

Every confidence ORBIT reports is a measured frequency, not a heuristic.

**Technical approach.**

- **Incremental parser.** Catalogue-aware synonyms; English and Hindi spoken numbers
  ("forty five hundred", "saadhe teen hazaar"); detection of unfinished values ("forty…",
  "no wait…").
- **Correction-aware ledger.** Tracks replacements, negations and late constraints, and
  invalidates stale searches.
- **Early search.** On average 43% into the request, one search fetches the complete candidate
  pool; later words refine it locally.
- **Final verification.** Every constraint of the full request is re-checked, so a stale commit
  is never the answer.

**Voice demo (stretch goal).** Offline speech-to-text (faster-whisper) turns a spoken request
into timed words that stream into ORBIT. On test recordings, including a spoken correction, it
committed the right product 0.8–1.1 seconds before the shopper stopped speaking.

**Results (official evaluate.py, dev).**

| | baseline | ORBIT |
|---|---|---|
| score | 20.0 | 45.6 |
| accuracy | 52.7% | 100% |
| wrong commits | 0 | 0 |
| searches per request | 1.53 | 1.07 |

Five-fold cross-validation of the gate also gives 45.6 with zero wrong commits. On 300 synthetic
requests with unseen wording, generated after tuning and never used for fixes, ORBIT scores 47.6 (100%
accuracy, zero wrong commits). Earliness reaches 58% of the best possible; the rest needs
commits before the shopper signals completion, which our data shows is unsafe.

**Impact.** Products appear while the shopper is still talking or typing, but never the wrong
one. This suits voice and chat commerce in Indian code-mixed English.

**Feasibility and cost.** Standard-library Python with no paid API, no LLM and no GPU. A request
takes about 2 ms of CPU (0.15 ms per word), so one core serves hundreds of requests per second.
The search cost is about 1.07 searches per request, and serving cost is essentially that of
one small server.

**Build summary.** About 3,500 lines of Python, 67 tests, a live dashboard, a voice demo, and a
reproducible benchmark that drives the unmodified official evaluator.
