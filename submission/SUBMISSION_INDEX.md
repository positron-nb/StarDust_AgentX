# Team StarDust: AgentX Round 1 submission

**Challenge:** 1, Anticipatory Commerce (IIT Bombay Techfest 2026–27, AgentX)

**Team ID:** TM-B2F0E8953BB

**Team StarDust:** Abhishek Kumar Singh (team leader), Abhinav Rai, Gaurav Singh Rajpoot, Naman Singh

**Project:** ORBIT Commerce (Online Retrieval with Belief-Informed Intent Tracking)

## Deliverables in this folder

| deliverable | where |
|---|---|
| Abstract (max 500 words) | [01 Abstract](https://docs.google.com/document/d/1qNOq80rzLVRnmAnLM2pgLs_TM9phPh7CP2Fjb96Do3w/edit) |
| Architecture note (1 page) | [02 Architecture Note](https://docs.google.com/document/d/1njxZkhDRRV6fLbhiKPpOFSCOenNHJBXWK0LYBmemeJg/edit) |
| 3-minute demo video | [03 Demo Video](https://drive.google.com/file/d/1Lg8sy4ItwWOE5YyFH2WoBKC09ntUCh-2/view) |
| Outputs on the public dev set | [04 Dev Set Outputs](https://drive.google.com/drive/folders/1Zs9oyVPjqmxA3JvkQHphbwdeZEt5pfL-) (official per-request log, evaluator output, benchmark report, results.json) |
| Source code | [05 ORBIT Commerce source code (final, 30 Nov).zip](https://drive.google.com/file/d/1f66Q1fXB6Qa4OaphmNXZKMm5h53Czs_p/view) |
| Code repository link | [github.com/positron-nb/StarDust_AgentX](https://github.com/positron-nb/StarDust_AgentX) |

## Results on the public dev set

All numbers come from the official, unmodified `evaluate.py` (300 requests):

| metric | baseline | ORBIT |
|---|---|---|
| score | 20.0 | 45.6 |
| accuracy | 0.527 | 1.000 |
| wrong commits | 0 | 0 |
| earliness | 0% | 9.5% of the request (best possible 16.3%) |
| searches per request | 1.53 | 1.07 |
| latency | – | 0.15 ms per word |

The commit gate is calibrated on dev, so this dev score is partly in-sample. Five-fold
cross-validation of the gate also gives 45.6 with zero wrong commits. The benchmark report also
covers ablations, parameter sweeps, and synthetic requests with wording not found in dev.

## How to reproduce

The code needs Python 3.9 or later and nothing else installed. From the project folder:

```
cd starter_kit
python evaluate.py --agent ../orbit_agent.py --log ../reports/dev_results.jsonl
```

The file `dev_results.jsonl` in "04 Dev Set Outputs" is the per-request log written by that
command, and `official_evaluate_dev_stdout.txt` is its printed summary.

## Search, models and stretch goals

ORBIT needs no paid API, LLM or GPU. Every search goes through the official, counted
`tools.search`. Stretch goals delivered: Hindi-English code-mixed requests, a tunable limit on
wasted searches (`max_searches_per_request`), and a voice demo that uses offline speech-to-text
(faster-whisper) to stream a spoken request into ORBIT word by word (`demo/voice_demo.py`).
