# ORBIT Commerce
### Online Retrieval with Belief-Informed Intent Tracking
**IIT Bombay Techfest 2026–27 · AgentX · Challenge 1: Anticipatory Commerce**

**Team StarDust** (Team ID TM-B2F0E8953BB): Abhishek Kumar Singh (leader), Abhinav Rai, Gaurav Singh Rajpoot, Naman Singh

> Predict early. Search intelligently. Maintain intent. Commit conservatively.

ORBIT reads a shopping request one word at a time and keeps a structured, correction-aware
reading of what the shopper wants. It fetches a candidate pool with **one early search** and
narrows it locally as words arrive. It commits to a product only when a **calibrated gate** says
the shopper's requirements are final. The gate is the *Prefix-Stable Candidate Agreement Gate*
(PCAG).

## Results (official `evaluate.py`, unmodified)

| dataset | requests | baseline score | **ORBIT score** | accuracy | wrong commits | earliness | searches/req |
|---|---|---|---|---|---|---|---|
| dev.jsonl | 300 | 20.0 | **45.6** | 1.000 | **0** | 9.5% (best possible 16.3%) | 1.07 |
| dev, 5-fold CV (out-of-sample gate) | 300 | 20.0 | **45.6** | 1.000 | **0** | 9.5% | 1.07 |
| challenge C (synthetic holdout, unseen wording, created after tuning and never used for fixes) | 300 | 12.9 | **47.6** | 1.000 | **0** | 13.0% | 1.09 |

Latency is 0.15 ms per word on a laptop CPU, with no LLM call on the hot path.
Full details: [reports/benchmark_report.md](reports/benchmark_report.md) · machine-readable:
[reports/results.json](reports/results.json) · per-request official log (the Round 1 "outputs on
the dev set"): [reports/dev_results.jsonl](reports/dev_results.jsonl).

**Honest caveats.**

- The lexicon was written while reading dev, so dev filter accuracy is optimistic.
- The challenge sets are synthetic and were written by the same team, so they test robustness but cannot stand in for the hidden set.
- The PCAG calibration table is fit on dev. The cross-validated row is the out-of-sample estimate.

## Quick start (Python ≥ 3.9, standard library only)

```bash
# score ORBIT with the official evaluator (writes the per-request log)
cd starter_kit
python evaluate.py --agent ../orbit_agent.py --log ../reports/dev_results.jsonl
cd ..

# watch it think, word by word
python -m orbit.trace "black running shoes no wait white size 9 under 2500 for my brother"

# live demo dashboard (no installs) -> http://localhost:8765
python demo/server.py

# tests (unittest; pytest also works)
python -m unittest discover -s tests

# full reproducible benchmark: calibration + CV, ablations, all datasets, report
python -m orbit.evaluation.calibrate
python -m orbit.evaluation.ablation
python -m orbit.evaluation.benchmark_runner
```

## Voice demo (stretch goal: speech-to-text)

```bash
python demo/voice_demo.py request.wav     # or: --mic 6 to record 6 seconds
```

A spoken request is transcribed offline by faster-whisper (Whisper "base", CPU) with word
timestamps. The catalogue's brand names are given to the recogniser as a prompt, because it
cannot know fictional brands. Each recognised word is handed to ORBIT the moment it was
spoken. The script prints when ORBIT committed, in seconds before the shopper stopped
speaking. On two test recordings it committed 0.84 s and 1.12 s before the end, including one
with a spoken correction ("size M, no wait, grey"), and both answers were correct. This needs
`pip install faster-whisper` and the Whisper model; the agent itself still needs nothing.

## How it works

```
word ─► Incremental parser ─► Intent ledger ─► Search orchestrator ─► Hybrid ranker
        (lexicon, numbers,     (corrections,     (one early pooled       (hard filters,
         Hindi, pending)        late, negation)    search, local refine,   RRF fusion)
                                                   invalidation, budget)
                                                          │ counted (official search)
                                                          ▼
        observe() ◄── PCAG commit gate ◄── candidate stability + evidence pattern
        finish()  ◄── final verifier (every hard constraint re-checked on the full request)
```

1. **Incremental parsing.** Each word triggers a re-read of the prefix with a catalogue-aware lexicon: synonyms, spoken numbers in English and Hindi, sizes, budgets and brands. The parser also flags *unfinished* prefixes such as "forty …", "casual …", "no wait …".
2. **Correction-aware ledger.** A value that follows a correction marker replaces the old one and is logged. A bare value after a marker inherits the corrected slot ("size eight, actually six"). Negations become exclusions. Corrections invalidate stale search pools.
3. **Early retrieval.** As soon as the category and one more slot are known, one search fetches every matching product. On dev that happens 43% of the way through a request on average, the median pool is 10 products, and it is complete in 98.7% of requests. Later words filter that pool locally, so 280 of 300 dev requests use exactly one search.
4. **PCAG commit gate.**
   - It waits while more than one candidate remains or a value is unfinished.
   - Otherwise it maps the moment to an evidence pattern: a correction or late addition already resolved, a wrap-up phrase, a stable candidate, or a candidate that just became unique.
   - It commits only if the Wilson lower bound of that pattern's calibrated P(correct) reaches 0.92.
5. **Final verification.** The committed (or best) product is re-checked against every constraint in the full request.

More: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · research basis: [docs/RESEARCH_NOTES.md](docs/RESEARCH_NOTES.md).

## Repository map

| path | what |
|---|---|
| `orbit_agent.py` | entry point for `evaluate.py` (`Agent` class) |
| `orbit/intent/` | tokenizer, spoken numbers, incremental parser, slot schema, intent ledger |
| `orbit/prediction/` | multi-hypothesis view, calibration (binned + Wilson, Platt, isotonic, ECE) |
| `orbit/retrieval/` | search backend (official search), search orchestrator, hybrid ranker |
| `orbit/decision/` | candidate stability, PCAG commit policy, final verifier |
| `orbit/evaluation/` | calibration + CV, ablations, benchmark runner, challenge-set generator |
| `orbit/models/pcag_calibration.json` | calibration table used at run time |
| `demo/` | live dashboard (standard-library server + one HTML page), voice demo |
| `tests/` | 67 unit and end-to-end tests; `tests/data/` challenge sets |
| `reports/` | benchmark report, results, ablations, CV, official per-request logs |
| `submission/` | abstract, architecture note, demo video and its script, presentation and Q&A prep |
| `starter_kit/` | the official kit, unmodified |

## Configuration

Every tunable lives in `orbit/config.py` and can be overridden with `ORBIT_<NAME>` environment
variables, for example:

- `ORBIT_COMMIT_THRESHOLD=0.95`
- `ORBIT_MAX_SEARCHES_PER_REQUEST=2` (the tunable wasted-search limit)

## Rules compliance

- The agent sees only the words received so far; a test checks for leakage.
- It never reads `dev.jsonl` at run time.
- It reads `catalogue.csv` only to build vocabulary: which values exist, which sizes go with which category, and which categories a brand sells.
- Every product lookup goes through a counted search.
- The official evaluator and search are untouched.
