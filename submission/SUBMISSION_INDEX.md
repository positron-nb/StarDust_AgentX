# Team StarDust: AgentX Round 1 submission

**Challenge:** 1, Anticipatory Commerce (IIT Bombay Techfest 2026–27, AgentX)

**Team ID:** TM-B2F0E8953BB

**Team StarDust:** Abhishek Kumar Singh (team leader), Abhinav Rai, Gaurav Singh Rajpoot, Naman Singh

**Project:** ORBIT Commerce (Online Retrieval with Belief-Informed Intent Tracking)

## Deliverables in this folder

| deliverable | where |
|---|---|
| Abstract (max 500 words) | [01 Abstract](https://docs.google.com/document/d/1qNOq80rzLVRnmAnLM2pgLs_TM9phPh7CP2Fjb96Do3w/edit) |
| Architecture note, including the Rezolve Labs capabilities used | [02 Architecture Note](https://docs.google.com/document/d/1njxZkhDRRV6fLbhiKPpOFSCOenNHJBXWK0LYBmemeJg/edit) |
| List of Rezolve Labs capabilities used | [03 Rezolve Labs Capabilities Used](https://docs.google.com/document/d/1DMVqM3DAt6t1zlCN1hzZgweWiHdAgpntMDAwqOeDEl0/edit) |
| Outputs on the public dev set | [04 Dev Set Outputs](https://drive.google.com/drive/folders/1Zs9oyVPjqmxA3JvkQHphbwdeZEt5pfL-) (official per-request log, evaluator output, benchmark report, results.json) |
| Source code | [05 ORBIT Commerce source code.zip](https://drive.google.com/file/d/1CE6zJeMr7aMUDSQ3JF4KWo9RYTTdQ1tc/view) |
| Code repository link | [github.com/positron-nb/StarDust_AgentX](https://github.com/positron-nb/StarDust_AgentX) |
| 3-minute demo video | to be added |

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

## Rezolve Labs status

ORBIT uses Rezolve Labs Semantic Product Search, over a Managed Knowledge Retrieval knowledge
base holding the catalogue, as its search backend. The integration is code-complete. It has not
yet been verified against the live service, because the team's Rezolve Labs credentials were
not available when this folder was prepared. All results above use the official local search.
