"""Candidate trajectory across prefixes (the "prefix stability" half of PCAG)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TrajectoryPoint:
    word_index: int
    word: str
    leader: str | None
    n_candidates: int | None
    unique: bool


@dataclass
class StabilityTracker:
    trajectory: list[TrajectoryPoint] = field(default_factory=list)
    leader: str | None = None
    leader_since: int | None = None       # word index where the current leader took over
    unique_since: int | None = None       # word index since which the leader is the only candidate
    leader_changes: int = 0

    def reset(self) -> None:
        self.trajectory.clear()
        self.leader = None
        self.leader_since = None
        self.unique_since = None
        self.leader_changes = 0

    def update(self, t: int, word: str, ranked: list[dict] | None) -> TrajectoryPoint:
        leader = ranked[0]["product_id"] if ranked else None
        unique = ranked is not None and len(ranked) == 1
        if leader != self.leader:
            if self.leader is not None:
                self.leader_changes += 1
            self.leader = leader
            self.leader_since = t if leader is not None else None
            self.unique_since = t if unique else None
        elif unique and self.unique_since is None:
            self.unique_since = t
        elif not unique:
            self.unique_since = None
        pt = TrajectoryPoint(t, word, leader, len(ranked) if ranked is not None else None, unique)
        self.trajectory.append(pt)
        return pt

    def stable_words(self, t: int) -> int:
        """Words received since the leader became the unique candidate (0 = just now)."""
        return t - self.unique_since if self.unique_since is not None else -1
