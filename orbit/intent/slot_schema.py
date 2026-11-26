"""Structured intent state produced from a request prefix."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SLOTS = ("category", "colour", "size", "brand", "max_price")
FILTER_SLOTS = ("category", "colour", "size", "brand")


@dataclass
class SlotChange:
    word_index: int
    old: Any
    new: Any
    reason: str          # "correction" | "revision" | "late" | "new"


@dataclass
class SlotValue:
    value: Any = None
    confidence: float = 0.0
    status: str = "unknown"        # unknown | explicit | inferred | pending
    evidence: str = ""             # the words that produced the value
    word_index: int = -1           # word where the value was (last) set
    corrected: bool = False
    hard: bool = True              # hard constraint (filter) vs soft preference
    history: list[SlotChange] = field(default_factory=list)

    @property
    def known(self) -> bool:
        return self.value is not None and self.status in ("explicit", "inferred")

    def as_dict(self) -> dict:
        return {
            "value": self.value, "confidence": round(self.confidence, 3), "status": self.status,
            "evidence": self.evidence, "word_index": self.word_index, "corrected": self.corrected,
            "hard": self.hard,
            "history": [vars(h) for h in self.history],
        }


@dataclass
class IntentState:
    """Everything the parser knows after a prefix of the request."""
    n_words: int = 0
    slots: dict[str, SlotValue] = field(default_factory=lambda: {s: SlotValue() for s in SLOTS})
    min_price: SlotValue = field(default_factory=SlotValue)
    exclusions: dict[str, set] = field(default_factory=lambda: {"brand": set(), "colour": set(), "category": set()})
    category_hypotheses: dict[str, float] = field(default_factory=dict)
    # why the prefix is unfinished (empty list = nothing pending)
    pending: list[str] = field(default_factory=list)
    corrections: int = 0                  # completed corrections
    late_constraints: int = 0             # completed late constraints
    events: list[dict] = field(default_factory=list)
    last_value_index: int = -1            # word index of the latest slot value
    closing_indices: list[int] = field(default_factory=list)   # words that signal wrap-up
    unknown_indices: list[int] = field(default_factory=list)   # words the parser could not read
    sentence_end_indices: list[int] = field(default_factory=list)
    tokens: list = field(default_factory=list)

    # -- convenience ---------------------------------------------------------------
    def value(self, slot: str):
        return self.slots[slot].value

    def filters(self, min_conf: float = 0.0) -> dict:
        """Hard filters for search (only confident, non-pending values)."""
        out = {}
        for s in SLOTS:
            sv = self.slots[s]
            if sv.known and sv.hard and sv.confidence >= min_conf:
                out[s] = sv.value
        return out

    def reported_filters(self) -> dict:
        """Best current reading in the evaluator's gold format (None when not mentioned).

        Includes values still pending (a half-spoken number); those are reported but not
        used as search filters until they are finished.
        """
        return {s: self.slots[s].value if (self.slots[s].known or self.slots[s].status == "pending") else None
                for s in SLOTS}

    def known_slots(self, min_conf: float = 0.0) -> list[str]:
        return [s for s in SLOTS if self.slots[s].known and self.slots[s].confidence >= min_conf]

    def confidence(self) -> float:
        """Mean confidence over known slots (used for reporting only)."""
        ks = [self.slots[s].confidence for s in SLOTS if self.slots[s].known]
        return sum(ks) / len(ks) if ks else 0.0

    def as_dict(self) -> dict:
        return {
            "n_words": self.n_words,
            "slots": {s: v.as_dict() for s, v in self.slots.items()},
            "exclusions": {k: sorted(v) for k, v in self.exclusions.items() if v},
            "category_hypotheses": {k: round(v, 3) for k, v in self.category_hypotheses.items()},
            "pending": list(self.pending),
            "corrections": self.corrections,
            "late_constraints": self.late_constraints,
            "events": self.events,
        }
