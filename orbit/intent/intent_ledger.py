"""Correction-aware intent ledger.

The parser re-reads the prefix at every word; the ledger compares consecutive readings and
keeps an append-only log of what changed at which word and why. It is what the commit gate,
the search orchestrator and the demo use to answer "what did the shopper just change?".
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .slot_schema import SLOTS, IntentState


@dataclass
class LedgerEntry:
    word_index: int
    word: str
    slot: str
    old: object
    new: object
    kind: str            # new | correction | late | revision | refinement | exclusion | removed
    invalidates: bool    # an earlier search/candidate may now be stale


@dataclass
class IntentLedger:
    entries: list[LedgerEntry] = field(default_factory=list)
    _prev: dict = field(default_factory=dict)
    _prev_excl: dict = field(default_factory=dict)

    def reset(self) -> None:
        self.entries.clear()
        self._prev = {}
        self._prev_excl = {}

    def update(self, state: IntentState, word: str) -> list[LedgerEntry]:
        t = state.n_words - 1
        new_entries = []
        cur = {s: state.slots[s].value if state.slots[s].known else None for s in SLOTS}
        for s in SLOTS:
            old, new = self._prev.get(s), cur[s]
            if old == new:
                continue
            if old is None:
                kind = "late" if any(e.get("type") == "late" and e.get("slot") == s for e in state.events) else "new"
                inval = False
            elif new is None:
                kind, inval = "removed", True
            else:
                sv = state.slots[s]
                if sv.history and sv.history[-1].reason == "correction":
                    kind = "correction"
                elif "change:number" in state.pending or t == sv.word_index:
                    kind = "refinement"       # e.g. "forty" -> "forty five hundred"
                else:
                    kind = "revision"
                inval = True
                if s == "max_price" and new is not None and old is not None and new < old:
                    inval = False             # a lower budget only narrows the pool
            new_entries.append(LedgerEntry(t, word, s, old, new, kind, inval))
        for s, vals in state.exclusions.items():
            added = vals - self._prev_excl.get(s, set())
            for v in sorted(added):
                new_entries.append(LedgerEntry(t, word, s, None, f"not {v}", "exclusion", False))
        self._prev = cur
        self._prev_excl = {s: set(v) for s, v in state.exclusions.items()}
        self.entries.extend(new_entries)
        return new_entries

    @property
    def corrections(self) -> list[LedgerEntry]:
        return [e for e in self.entries if e.kind == "correction"]
