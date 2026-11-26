"""Ablation study and parameter sweeps, scored by the official evaluator.

    python -m orbit.evaluation.ablation            # writes reports/ablation_results.json

Variants (each adds one component to the previous):

  A  official baseline (waits for the full request)
  B  incremental rule parser, no correction handling, no Hindi, search at finish only, no commits
  C  B + early retrieval (one pooled search, local refinement)
  D  C with Rezolve Semantic Product Search as the backend -> requires live credentials (not run offline)
  E  full parser (correction-aware ledger, Hindi-English) + early retrieval, no commits
  F  E + calibrated confidence *without* PCAG evidence (one pooled bucket)  / naive uniqueness gate
  G  complete ORBIT: E + PCAG (prefix-stability evidence patterns + calibrated lower bound)

The PCAG calibration table is fit on dev, so dev numbers for F/G are in-sample; the honest
estimate is the 5-fold CV in reports/calibration_cv.json, and the challenge sets (wording not in
dev) give an out-of-distribution check.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..config import PROJECT_ROOT, OrbitConfig
from ..prediction.confidence_calibration import BucketCalibrator
from .calibrate import collect, first_per_bucket
from .harness import by_tag, evaluate_config, load_requests, official

OFF = dict(commit_enabled=False)


def pooled_calibrator(requests) -> BucketCalibrator:
    rows = first_per_bucket(collect(requests, OrbitConfig()))
    ids_seen, cal = set(), BucketCalibrator()
    for r in rows:                         # one moment per request: its first eligible one
        if r["id"] in ids_seen:
            continue
        ids_seen.add(r["id"])
        cal.add("any", r["correct"])
    return cal


def row(name, desc, s, tags=None):
    d = {"variant": name, "description": desc, "score": round(s["score"], 2), "accuracy": round(s["accuracy"], 4),
         "wrong_commits": s["wrong_commits"], "early_share": round(s["early_share"], 4),
         "early_words": round(s["early_words"], 3), "searches": round(s["searches"], 3), "wasted": round(s["wasted"], 3)}
    if tags:
        d["by_tag"] = {t: {"accuracy": round(v["accuracy"], 4), "wrong": v["wrong_commits"],
                           "early_share": round(v["early_share"], 4), "score": round(v["score"], 2)} for t, v in tags.items()}
    return d


def run_variants(requests, calib_requests) -> list[dict]:
    ev = official()
    out = []
    res = ev.run(ev.BaselineAgent, requests)[0]
    out.append(row("A", "official baseline", ev.summarise(res), by_tag(res)))
    basic = OrbitConfig(enable_corrections=False, enable_hinglish=False, enable_fuzzy_brands=False,
                        early_search=False, **OFF)
    variants = [
        ("B", "incremental rule parser (no corrections/Hindi), search at finish", basic),
        ("C", "B + early retrieval with local pool refinement", basic.with_overrides(early_search=True)),
        ("E", "full parser (correction ledger + Hindi) + early retrieval, no commits", OrbitConfig(**OFF)),
        ("F-naive", "E + commit as soon as one candidate remains (p = 1/|C|)", OrbitConfig(naive_gate=True)),
    ]
    for name, desc, cfg in variants:
        s, res, _ = evaluate_config(cfg, requests)
        out.append(row(name, desc, s, by_tag(res)))
    s, res, _ = evaluate_config(OrbitConfig(pcag_evidence=False), requests, pooled_calibrator(calib_requests))
    out.append(row("F-calib", "E + calibrated confidence without PCAG evidence (one pooled bucket)", s, by_tag(res)))
    s, res, _ = evaluate_config(OrbitConfig(rule_only_gate=True), requests)
    out.append(row("G-rule", "E + PCAG evidence rules, no calibration", s, by_tag(res)))
    s, res, _ = evaluate_config(OrbitConfig(), requests)
    out.append(row("G", "complete ORBIT (PCAG, calibrated Wilson lower bound >= 0.92)", s, by_tag(res)))
    for name, desc, kw in [
        ("G-noCorr", "G without correction handling (last mention wins, no markers)", dict(enable_corrections=False)),
        ("G-noHindi", "G without Hindi-English normalisation", dict(enable_hinglish=False)),
    ]:
        s, res, _ = evaluate_config(OrbitConfig(**kw), requests)
        out.append(row(name, desc, s, by_tag(res)))
    out.append({"variant": "D", "description": "C with Rezolve Semantic Product Search backend",
                "status": "not run offline: needs REZOLVE_API_KEY + REZOLVE_KB_ID (see docs/REZOLVE_SETUP.md)"})
    return out


def sweeps(requests) -> dict:
    grid = {
        "max_searches_per_request": [1, 2, 3, 5],
        "pool_k": [10, 20, 50, 100],
        "min_slots_for_search": [1, 2, 3, 4],
        "pool_filter_mode": ["all", "category"],
        "min_stable_words": [0, 1, 2],
        "filter_min_confidence": [0.5, 0.6, 0.8],
    }
    out = {}
    for param, values in grid.items():
        out[param] = []
        for v in values:
            s, _, _ = evaluate_config(OrbitConfig(**{param: v}), requests)
            out[param].append({"value": v, "score": round(s["score"], 2), "accuracy": round(s["accuracy"], 4),
                               "wrong_commits": s["wrong_commits"], "early_share": round(s["early_share"], 4),
                               "searches": round(s["searches"], 3), "wasted": round(s["wasted"], 3)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(PROJECT_ROOT / "reports" / "ablation_results.json"))
    a = ap.parse_args(argv)
    dev = load_requests()
    datasets = {"dev": dev}
    for name in ("challenge_a", "challenge_b_holdout"):
        p = PROJECT_ROOT / "tests" / "data" / f"{name}.jsonl"
        if p.exists():
            datasets[name] = load_requests(p)
    report = {"variants": {}, "sweeps_dev": None}
    for name, reqs in datasets.items():
        report["variants"][name] = run_variants(reqs, dev)
    report["sweeps_dev"] = sweeps(dev)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, rows in report["variants"].items():
        print(f"\n== {name}")
        print("  variant    score   acc    wrong  early   searches  description")
        for r in rows:
            if "score" not in r:
                print(f"  {r['variant']:9}  {r['status']}")
                continue
            print(f"  {r['variant']:9} {r['score']:6.2f}  {r['accuracy']:.3f}  {r['wrong_commits']:5}  "
                  f"{r['early_share']:6.1%}  {r['searches']:5.2f}     {r['description']}")
    print("\n== sweeps (dev)")
    for param, rows in report["sweeps_dev"].items():
        print(f"  {param}: " + "  ".join(f"{r['value']}->{r['score']:.2f}/w{r['wrong_commits']}/s{r['searches']:.2f}" for r in rows))
    print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
