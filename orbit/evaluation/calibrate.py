"""Fit and validate the PCAG commit calibration on development data.

    python -m orbit.evaluation.calibrate            # writes orbit/models/pcag_calibration.json
                                                     # and reports/calibration_cv.json

Procedure (no label ever reaches the agent at run time):

1. Run ORBIT on every dev request with commits disabled, recording at each word the gate's
   evidence pattern and whether the unique candidate at that moment equals the target.
   Only moments that pass the hard WAIT conditions are recorded; each (request, pattern)
   pair counts once (its first occurrence), so long requests do not dominate.
2. Estimate P(correct | pattern) by histogram binning with a Wilson lower bound.
3. 5-fold cross-validation over requests: fit on 4 folds, run the *official evaluator* on the
   held-out fold for each threshold, and pool the held-out results. This gives an honest
   estimate of wrong commits and score for every operating point (risk-coverage curve).
4. Compare calibration methods (binned, Platt/sigmoid, Platt+isotonic) by held-out Brier score
   and ECE on the recorded moments.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

from ..config import DEFAULT_CALIBRATION, PROJECT_ROOT, OrbitConfig
from ..decision.commit_policy import evidence_bucket, hard_wait_reasons
from ..prediction.confidence_calibration import (
    BucketCalibrator, PlattCalibrator, expected_calibration_error, isotonic_fit, wilson_lower,
)
from .harness import agent_class, load_requests, official


def collect(requests: list[dict], config: OrbitConfig) -> list[dict]:
    """Gate-eligible moments with their evidence pattern and correctness label."""
    ev = official()
    cfg = config.with_overrides(commit_enabled=False)
    cls = agent_class(cfg, keep_trace=True)
    tools = ev.Tools()
    agent = cls(tools)
    rows = []
    for req in requests:
        tools.searches = 0
        agent.start(req["id"])
        for w in req["words"]:
            agent.observe(w)
        agent.finish()
        n = len(req["words"])
        for st in agent.trace:
            f = st.features
            if hard_wait_reasons(f, cfg):
                continue
            rows.append({
                "id": req["id"], "t": st.word_index + 1, "n": n, "bucket": evidence_bucket(f),
                "correct": f.candidate == req["target"], "tags": req.get("tags", []),
                "x": [float(f.modification_seen), float(f.closing == "strong"), float(f.closing == "weak"),
                      float(f.stable_words >= 1), float(f.sentence_end_after_value), float(f.oov_after_value),
                      min(f.stable_words, 4) / 4, f.known_slots / 5, f.min_slot_conf],
            })
    return rows


def first_per_bucket(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        key = (r["id"], r["bucket"])
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def fit(rows: list[dict], z: float = 1.645) -> BucketCalibrator:
    cal = BucketCalibrator(z=z)
    for r in first_per_bucket(rows):
        cal.add(r["bucket"], r["correct"])
    return cal


def folds(ids: list[str], k: int = 5, seed: int = 13) -> list[set]:
    ids = sorted(ids)
    random.Random(seed).shuffle(ids)
    return [set(ids[i::k]) for i in range(k)]


def cross_validate(requests, rows, thresholds, base_cfg: OrbitConfig, k=5, seed=13) -> dict:
    ev = official()
    parts = folds([r["id"] for r in requests], k, seed)
    out = {}
    for thr in thresholds:
        pooled = []
        for test in parts:
            cal = fit([r for r in rows if r["id"] not in test], base_cfg.wilson_z)
            cfg = base_cfg.with_overrides(commit_threshold=thr)
            reqs = [r for r in requests if r["id"] in test]
            res, _ = ev.run(agent_class(cfg, cal), reqs)
            pooled += res
        s = ev.summarise(pooled)
        commits = sum(1 for r in pooled if r["commits"])
        out[str(thr)] = {
            "score": round(s["score"], 3), "accuracy": round(s["accuracy"], 4),
            "wrong_commits": s["wrong_commits"], "early_share": round(s["early_share"], 4),
            "coverage": round(commits / len(pooled), 4),
            "risk": round(s["wrong_commits"] / commits, 4) if commits else 0.0,
            "searches": round(s["searches"], 3),
        }
    return out


def compare_methods(rows: list[dict], k: int = 5, seed: int = 13) -> dict:
    """Held-out Brier / ECE of three calibrators on first-per-bucket moments."""
    data = first_per_bucket(rows)
    parts = folds(sorted({r["id"] for r in data}), k, seed)
    preds = defaultdict(list)
    ys = []
    for test in parts:
        tr = [r for r in data if r["id"] not in test]
        te = [r for r in data if r["id"] in test]
        cal = fit(tr)
        platt = PlattCalibrator().fit([r["x"] for r in tr], [int(r["correct"]) for r in tr])
        iso = isotonic_fit([platt.predict_one(r["x"]) for r in tr], [int(r["correct"]) for r in tr])

        def iso_pred(s):
            for thr, p in iso:
                if s <= thr:
                    return p
            return iso[-1][1]

        for r in te:
            ys.append(int(r["correct"]))
            preds["binned"].append(cal.prob(r["bucket"]))
            preds["binned_lower_bound"].append(cal.lower(r["bucket"]))
            ps = platt.predict_one(r["x"])
            preds["platt"].append(ps)
            preds["platt_isotonic"].append(iso_pred(ps))
    out = {}
    for m, p in preds.items():
        brier = sum((pi - yi) ** 2 for pi, yi in zip(p, ys)) / len(ys)
        out[m] = {"brier": round(brier, 5), "ece": round(expected_calibration_error(p, ys), 5)}
    out["n_moments"] = len(ys)
    out["base_rate_correct"] = round(sum(ys) / len(ys), 4)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", default=None)
    ap.add_argument("--out", default=str(DEFAULT_CALIBRATION))
    ap.add_argument("--report", default=str(PROJECT_ROOT / "reports" / "calibration_cv.json"))
    ap.add_argument("--thresholds", default="0.8,0.85,0.9,0.93,0.95,0.96,0.97,0.98,0.99")
    args = ap.parse_args(argv)

    requests = load_requests(args.data)
    base = OrbitConfig()
    rows = collect(requests, base)
    cal = fit(rows, base.wilson_z)
    cal.meta = {"data": Path(args.data).name if args.data else "dev.jsonl", "requests": len(requests),
                "moments": len(rows), "counting": "first occurrence per (request, pattern)"}
    cal.save(args.out)

    table = {b: {"correct": k, "total": n, "p_laplace": round((k + 1) / (n + 2), 4),
                 "wilson_lower": round(wilson_lower(k, n, base.wilson_z), 4)}
             for b, (k, n) in sorted(cal.table.items(), key=lambda kv: -kv[1][1])}
    thresholds = [float(x) for x in args.thresholds.split(",")]
    cv = cross_validate(requests, rows, thresholds, base)
    methods = compare_methods(rows)
    report = {"pattern_table": table, "cross_validation_5fold": cv, "calibration_methods": methods}
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("evidence pattern            correct/total   P(laplace)  Wilson LB")
    for b, d in table.items():
        print(f"  {b:26} {d['correct']:5}/{d['total']:<5}     {d['p_laplace']:.3f}      {d['wilson_lower']:.3f}")
    print("\n5-fold CV (held-out folds scored by the official evaluator):")
    print("  threshold  score   wrong  coverage  risk    earliness")
    for thr, d in cv.items():
        print(f"  {thr:9}  {d['score']:6.2f}  {d['wrong_commits']:5}  {d['coverage']:.3f}    {d['risk']:.3f}   {d['early_share']:.3%}")
    print("\ncalibration methods (held-out):", json.dumps(methods))
    print(f"\nwrote {args.out} and {args.report}")


if __name__ == "__main__":
    main()
