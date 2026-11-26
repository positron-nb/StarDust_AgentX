"""Runtime configuration for ORBIT.

Every tunable used by the agent lives here, so experiments (ablations, threshold sweeps)
change one object instead of editing code. Values can be overridden with environment
variables named ``ORBIT_<FIELD>`` (upper case), e.g. ``ORBIT_MAX_SEARCHES_PER_REQUEST=2``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CALIBRATION = Path(__file__).resolve().parent / "models" / "pcag_calibration.json"


@dataclass(frozen=True)
class OrbitConfig:
    # ---- search orchestration -------------------------------------------------------
    # Hard cap on searches per request (local + external). The evaluator charges
    # 0.02 per search beyond the first, so the cap bounds the worst-case penalty.
    max_searches_per_request: int = 3
    # Size of the candidate pool fetched by an early search. If a search returns
    # exactly this many products, the pool is treated as possibly truncated.
    pool_k: int = 50
    # Minimum number of confidently-known slots (category counts as one) before the
    # first early search is allowed. Category is always required unless a brand implies it.
    min_slots_for_search: int = 2
    # Which known slots go into the pool search: "all" (every confident slot) or
    # "category" (category only; the rest is applied locally to the pool).
    pool_filter_mode: str = "all"
    # Slots below this confidence are not used as hard search filters.
    filter_min_confidence: float = 0.6
    # Disable early searching entirely (ablation: search only at finish()).
    early_search: bool = True

    # ---- commit policy (PCAG) -------------------------------------------------------
    commit_enabled: bool = True
    # Commit when the calibrated lower bound on P(correct) reaches this value.
    commit_threshold: float = 0.92
    # Use the Wilson lower bound of each evidence bucket instead of its point estimate.
    use_lower_bound: bool = True
    # z for the Wilson bound (1.645 = one-sided 95%).
    wilson_z: float = 1.645
    # Minimum stable words for the unique candidate before a commit is considered.
    min_stable_words: int = 0
    # Path to the calibration table produced by orbit.evaluation.calibrate.
    calibration_path: str = str(DEFAULT_CALIBRATION)
    # Rule-only gate (ablation): commit on uniqueness + closing signal, no calibration.
    rule_only_gate: bool = False
    # Naive gate (ablation): commit as soon as the candidate is unique.
    naive_gate: bool = False
    # Use PCAG evidence patterns (stability / closing / modification). False = one pooled
    # calibration bucket for every eligible moment (ablation "calibration only").
    pcag_evidence: bool = True

    # ---- parser -----------------------------------------------------------------------
    enable_hinglish: bool = True
    enable_corrections: bool = True        # ablation: last-mention-wins without markers
    enable_fuzzy_brands: bool = True

    # ---- backend ----------------------------------------------------------------------
    # "local" (official tools.search), "rezolve" (Rezolve Labs semantic product search,
    # counted via tools.record_search), or "auto" (rezolve if configured, else local).
    backend: str = "auto"

    def with_overrides(self, **kw) -> "OrbitConfig":
        return replace(self, **kw)

    @classmethod
    def from_env(cls, base: "OrbitConfig | None" = None) -> "OrbitConfig":
        cfg = base or cls()
        updates = {}
        for f in fields(cls):
            env = os.environ.get(f"ORBIT_{f.name.upper()}")
            if env is None:
                continue
            cur = getattr(cfg, f.name)
            if isinstance(cur, bool):
                updates[f.name] = env.strip().lower() in ("1", "true", "yes", "on")
            elif isinstance(cur, int):
                updates[f.name] = int(env)
            elif isinstance(cur, float):
                updates[f.name] = float(env)
            else:
                updates[f.name] = env
        return replace(cfg, **updates) if updates else cfg
