"""Entry point for the official evaluator.

    cd starter_kit
    python evaluate.py --agent ../orbit_agent.py --log ../reports/dev_results.jsonl

The evaluator puts this file's folder on sys.path, so the ``orbit`` package is importable.
"""
from orbit.pipeline import OrbitAgent


class Agent(OrbitAgent):
    """ORBIT Commerce agent (see orbit/pipeline.py)."""
