"""Confidence calibration for the commit decision.

The commit gate never multiplies ad-hoc scores and calls the result a probability. Instead
each eligible moment is mapped to an *evidence pattern* (bucket), and the probability that a
commit in that pattern is correct is estimated from development data:

* ``BucketCalibrator``: histogram binning (Zadrozny & Elkan, 2001) with a Laplace-smoothed
  point estimate and a one-sided Wilson lower bound. Committing on the lower bound rather than
  the point estimate is a selective-prediction risk control (Geifman & El-Yaniv, 2017; 2019):
  a pattern seen only a few times cannot clear a strict threshold.
* ``PlattCalibrator`` (logistic / sigmoid) and ``isotonic_fit`` (pool-adjacent-violators) are
  implemented for comparison in the calibration experiment; with ~300 requests and a handful of
  binary evidence features the binned estimator was the most stable (see reports/).

Standard library only.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path


def wilson_lower(k: int, n: int, z: float = 1.645) -> float:
    if n <= 0:
        return 0.0
    p = k / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centre - margin) / denom)


@dataclass
class BucketCalibrator:
    table: dict[str, list[int]] = field(default_factory=dict)   # bucket -> [correct, total]
    z: float = 1.645
    meta: dict = field(default_factory=dict)

    def add(self, bucket: str, correct: bool) -> None:
        c = self.table.setdefault(bucket, [0, 0])
        c[0] += int(correct)
        c[1] += 1

    def prob(self, bucket: str) -> float:
        k, n = self.table.get(bucket, [0, 0])
        return (k + 1) / (n + 2)

    def lower(self, bucket: str) -> float:
        k, n = self.table.get(bucket, [0, 0])
        return wilson_lower(k, n, self.z)

    def counts(self, bucket: str) -> tuple[int, int]:
        k, n = self.table.get(bucket, [0, 0])
        return k, n

    def to_json(self) -> dict:
        return {"method": "bucketed Laplace + Wilson lower bound", "z": self.z,
                "table": self.table, "meta": self.meta}

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.to_json(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path, z: float | None = None) -> "BucketCalibrator":
        p = Path(path)
        if not p.exists():
            return cls(z=z or 1.645)
        d = json.loads(p.read_text(encoding="utf-8"))
        return cls(table={k: list(v) for k, v in d.get("table", {}).items()},
                   z=z if z is not None else d.get("z", 1.645), meta=d.get("meta", {}))


class PlattCalibrator:
    """Logistic regression on binary evidence features (sigmoid calibration)."""

    def __init__(self, l2: float = 1.0, lr: float = 0.1, epochs: int = 400):
        self.l2, self.lr, self.epochs = l2, lr, epochs
        self.w: list[float] = []
        self.b = 0.0

    def fit(self, X: list[list[float]], y: list[int]) -> "PlattCalibrator":
        d = len(X[0]) if X else 0
        self.w = [0.0] * d
        self.b = 0.0
        n = len(X)
        for _ in range(self.epochs):
            gw = [0.0] * d
            gb = 0.0
            for xi, yi in zip(X, y):
                p = self.predict_one(xi)
                e = p - yi
                for j in range(d):
                    gw[j] += e * xi[j]
                gb += e
            for j in range(d):
                self.w[j] -= self.lr * (gw[j] / n + self.l2 * self.w[j] / n)
            self.b -= self.lr * gb / n
        return self

    def predict_one(self, x: list[float]) -> float:
        z = self.b + sum(wj * xj for wj, xj in zip(self.w, x))
        return 1 / (1 + math.exp(-max(-30, min(30, z))))


def isotonic_fit(scores: list[float], y: list[int]) -> list[tuple[float, float]]:
    """Pool-adjacent-violators: returns (score threshold, calibrated probability) steps."""
    pts = sorted(zip(scores, y))
    blocks = [[s, float(t), 1] for s, t in pts]       # [max score, sum y, count]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][1] / blocks[i][2] > blocks[i + 1][1] / blocks[i + 1][2]:
            blocks[i] = [blocks[i + 1][0], blocks[i][1] + blocks[i + 1][1], blocks[i][2] + blocks[i + 1][2]]
            del blocks[i + 1]
            i = max(i - 1, 0)
        else:
            i += 1
    return [(b[0], b[1] / b[2]) for b in blocks]


def expected_calibration_error(probs: list[float], y: list[int], bins: int = 10) -> float:
    """ECE (Guo et al., 2017)."""
    if not probs:
        return 0.0
    total, err = len(probs), 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(probs) if (lo < p <= hi) or (b == 0 and p == 0)]
        if not idx:
            continue
        conf = sum(probs[i] for i in idx) / len(idx)
        acc = sum(y[i] for i in idx) / len(idx)
        err += len(idx) / total * abs(conf - acc)
    return err
