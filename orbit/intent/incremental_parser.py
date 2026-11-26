"""Incremental intent parser.

Each call to ``push(word)`` re-reads the prefix received so far and returns an ``IntentState``.
Re-reading the whole prefix (at most ~25 words) keeps the parser a pure function of the words
actually received: no future word can leak into an earlier prediction, and corrections are
resolved by the same rules whether they arrive mid-request or at the end.

Pipeline for a prefix:

1. ``tokenize``: normalise words, keep punctuation as boundary information.
2. ``_scan``: longest-match against the catalogue-aware lexicon (categories, colours,
   brands, sizes, price/size keywords, correction / late-constraint / negation markers) and
   spoken-number phrases (English and Hindi).
3. ``_assign``: walk the matched items left to right and fill slots. A value after a
   correction marker replaces the earlier value and is recorded as a correction; a bare
   value after a marker ("size eight, actually six") inherits the corrected slot.
4. ``_pending``: decide whether the prefix ends mid-phrase ("casual ...", "forty ...",
   "no wait ...") so the commit gate can wait for the next word.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..config import OrbitConfig
from ..lexicon import (
    CLOSING_WORDS, DISFLUENCIES, LETTER_SIZES, NEUTRAL, Lexicon, load_lexicon,
)
from .numbers import ALL_NUMBER_WORDS, match_number
from .slot_schema import SLOTS, IntentState, SlotChange, SlotValue
from .tokenizer import Token, tokenize

VALUE_KINDS = {"category", "colour", "brand", "size", "category_ambiguous"}
MARKER_KINDS = {"correction", "late", "negation"}


@dataclass
class Item:
    start: int                 # first token index
    end: int                   # one past the last token index
    kind: str                  # primary reading
    value: object
    strength: float
    text: str
    open_ended: bool = False
    currency: bool = False
    alts: tuple = ()           # every (kind, value, strength) reading of the span

    @property
    def kinds(self) -> set:
        return {a[0] for a in self.alts} or {self.kind}

    def alt(self, kind: str):
        for a in self.alts:
            if a[0] == kind:
                return a
        return None


def _edit1(a: str, b: str) -> bool:
    """True if a and b are within edit distance 1."""
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = sum(x != y for x, y in zip(a, b))
        if diff == 1:
            return True
        # adjacent transposition
        idx = [k for k, (x, y) in enumerate(zip(a, b)) if x != y]
        return len(idx) == 2 and idx[1] == idx[0] + 1 and a[idx[0]] == b[idx[1]] and a[idx[1]] == b[idx[0]]
    if len(a) > len(b):
        a, b = b, a
    i = j = 0
    skipped = False
    while i < len(a) and j < len(b):
        if a[i] != b[j]:
            if skipped:
                return False
            skipped = True
            j += 1
        else:
            i += 1
            j += 1
    return True


class IncrementalParser:
    def __init__(self, lexicon: Lexicon | None = None, config: OrbitConfig | None = None):
        self.config = config or OrbitConfig()
        self.lex = lexicon or load_lexicon(hinglish=self.config.enable_hinglish)
        self.words: list[str] = []
        self.state = IntentState()
        # prefix -> set of (kind, value) reachable by extending it
        self._ext: dict[tuple[str, ...], set] = {}
        for phrase, entries in self.lex.phrases.items():
            for k in range(1, len(phrase)):
                s = self._ext.setdefault(phrase[:k], set())
                for kind, value, _ in entries:
                    s.add((kind, repr(value)))
        self._brand_lc = {b.lower(): b for b in self.lex.brands}

    # ------------------------------------------------------------------------------
    def reset(self) -> None:
        self.words = []
        self.state = IntentState()

    def push(self, word: str) -> IntentState:
        self.words.append(word)
        self.state = self.parse(self.words)
        return self.state

    def finalize(self) -> IntentState:
        """Reading of the complete request: nothing can be pending any more."""
        self.state = self.parse(self.words, final=True)
        return self.state

    # ------------------------------------------------------------------------------
    def parse(self, words: list[str], final: bool = False) -> IntentState:
        tokens = tokenize(words)
        self._tokens = tokens
        items, unknown, closing = self._scan(tokens)
        self._items = items
        state = IntentState(n_words=len(words))
        state.tokens = tokens
        state.unknown_indices = unknown
        state.sentence_end_indices = [t.idx for t in tokens if t.sentence_end]
        self._assign(items, tokens, state)
        state.closing_indices = [i for i in closing if i > state.last_value_index]
        self._infer(state)
        if final:
            return state
        self._pending(tokens, items, state)
        if "change:number" in state.pending:
            # an unfinished spoken number ("under four ...") is not yet a usable value
            for slot in ("max_price", "size"):
                sv = state.slots[slot]
                if sv.word_index == len(tokens) - 1 and sv.status == "explicit":
                    sv.status = "pending"
        return state

    # ------------------------------------------------------------------------------
    def _scan(self, tokens: list[Token]):
        lex = self.lex
        norms = [t.norm for t in tokens]
        n = len(tokens)
        items: list[Item] = []
        unknown: list[int] = []
        closing: list[int] = []
        i = 0
        while i < n:
            t = tokens[i]
            if not t.norm:
                i += 1
                continue
            # longest lexicon phrase (skipping pure-punctuation tokens is not allowed:
            # "black — no wait, white" must keep the dash as a boundary)
            best_len, best_entries = 0, None
            for L in range(min(lex.max_phrase_len, n - i), 0, -1):
                key = tuple(norms[i:i + L])
                if "" in key:
                    continue
                if key in lex.phrases:
                    best_len, best_entries = L, lex.phrases[key]
                    break
            num = None
            if t.number is not None or t.norm in ALL_NUMBER_WORDS:
                num = match_number(tokens, i, self.config.enable_hinglish)
                # a number must not swallow the start of a phrase ("fifteen hundred | one piece dress")
                if num is not None and num.length > 1:
                    for j in range(i + 1, i + num.length):
                        if any(tuple(norms[j:j + L]) in lex.phrases for L in range(2, lex.max_phrase_len + 1)):
                            num = match_number(tokens[:j], i, self.config.enable_hinglish)
                            break
            if num is not None and num.length >= best_len and num.value > 0:
                items.append(Item(i, i + num.length, "number", num.value, 1.0,
                                  " ".join(x.raw for x in tokens[i:i + num.length]),
                                  open_ended=num.open_ended, currency=num.currency))
                i += num.length
                continue
            if num is not None and num.value == 0 and num.open_ended and best_len <= num.length:
                # a Hindi modifier ("saadhe") waiting for its number
                items.append(Item(i, i + num.length, "number", 0, 1.0, t.raw, open_ended=True))
                i += num.length
                continue
            if best_entries:
                text = " ".join(x.raw for x in tokens[i:i + best_len])
                kind, value, strength = best_entries[0]
                items.append(Item(i, i + best_len, kind, value, strength, text, alts=tuple(best_entries)))
                if any(k == "closing" for k, _, _ in best_entries):
                    closing.append(i)
                i += best_len
                continue
            # letter sizes: "XS", "M", "2XL"; single letters only when written in capitals
            if t.norm in LETTER_SIZES:
                raw_core = t.raw.strip(",.;:!?\"'()")
                if len(t.norm) > 1 or raw_core.isupper():
                    items.append(Item(i, i + 1, "size", LETTER_SIZES[t.norm], 0.97, t.raw))
                    i += 1
                    continue
                items.append(Item(i, i + 1, "size_letter_lc", LETTER_SIZES[t.norm], 0.7, t.raw))
                i += 1
                continue
            # fuzzy brand match ("Pacevos", "Strido")
            if self.config.enable_fuzzy_brands and len(t.norm) >= 5 and t.norm.isalpha() \
                    and t.norm not in NEUTRAL and t.norm not in CLOSING_WORDS:
                hits = [b for lc, b in self._brand_lc.items() if " " not in lc and _edit1(t.norm, lc)]
                if len(hits) == 1:
                    items.append(Item(i, i + 1, "brand", hits[0], 0.8, t.raw))
                    i += 1
                    continue
            if t.norm in CLOSING_WORDS:
                closing.append(i)
            elif t.norm in DISFLUENCIES or t.norm in NEUTRAL:
                pass
            else:
                unknown.append(i)
            i += 1
        return items, unknown, closing

    # ------------------------------------------------------------------------------
    def _assign(self, items: list[Item], tokens: list[Token], state: IntentState) -> None:
        cfg = self.config
        expect: str | None = None          # "size" | "price_max" | "price_min" | "price_approx"
        corr_pending = False
        corr_slot: str | None = None
        late_pending = False
        neg_pending = False
        last_slot: str | None = None
        last_value_end = -1
        n_items = len(items)
        role_of: dict[int, str] = {}

        def set_slot(slot: str, value, strength: float, it: Item, how: str = "explicit"):
            nonlocal corr_pending, late_pending, neg_pending, last_slot, expect, last_value_end
            if neg_pending and slot in ("brand", "colour", "category"):
                state.exclusions[slot].add(value)
                state.events.append({"word": it.start, "type": "exclusion", "slot": slot, "value": value})
                neg_pending = False
                last_value_end = it.end
                state.last_value_index = max(state.last_value_index, it.end - 1)
                return
            neg_pending = False
            sv: SlotValue = state.slots[slot]
            old = sv.value
            if corr_pending and cfg.enable_corrections:
                reason = "correction"
            elif late_pending:
                reason = "late"
            elif old is None:
                reason = "new"
            else:
                reason = "revision"
            if old is not None and old != value:
                sv.history.append(SlotChange(it.start, old, value, reason))
                if reason == "correction":
                    sv.corrected = True
                state.events.append({"word": it.start, "type": reason, "slot": slot, "old": old, "new": value})
            elif old is None:
                state.events.append({"word": it.start, "type": reason, "slot": slot, "old": None, "new": value})
            if reason == "correction" and old is not None and old != value:
                state.corrections += 1        # only a real replacement counts as a correction
            if late_pending and reason == "late":
                state.late_constraints += 1
            sv.value = value
            sv.confidence = strength
            sv.status = how
            sv.evidence = it.text
            sv.word_index = it.end - 1
            corr_pending = False
            late_pending = False
            expect = None
            last_slot = slot
            last_value_end = it.end
            state.last_value_index = max(state.last_value_index, it.end - 1)

        for k, it in enumerate(items):
            nxt = items[k + 1] if k + 1 < n_items else None
            prv = items[k - 1] if k > 0 else None
            kinds = it.kinds

            # ---- values ------------------------------------------------------------
            if it.kind == "number":
                if it.value <= 0:
                    continue
                role = self._number_role(it, nxt, expect, corr_pending, corr_slot, state)
                role_of[k] = role or ""
                if role == "size":
                    v = it.value
                    size = str(int(v)) if float(v).is_integer() else None
                    if size and size in self.lex.sizes:
                        strong = expect == "size" or self._size_post_follows(nxt, it)
                        set_slot("size", size, 0.97 if strong else 0.75, it)
                elif role in ("price_max", "price_approx"):
                    conf = 0.97 if role == "price_max" else 0.8
                    if expect is None and not it.currency and not self._price_post_follows(nxt, it):
                        conf = 0.7          # a bare number read as a budget
                    set_slot("max_price", int(round(it.value)), conf, it)
                elif role == "price_min":
                    state.min_price = SlotValue(int(round(it.value)), 0.9, "explicit", it.text, it.end - 1)
                    expect = None
                continue
            if it.kind == "category":
                set_slot("category", it.value, it.strength, it)
                state.category_hypotheses = {it.value: 1.0}
                continue
            if it.kind == "category_ambiguous":
                if state.slots["category"].value is None or corr_pending:
                    if corr_pending:
                        state.slots["category"] = SlotValue(history=state.slots["category"].history)
                    state.category_hypotheses = dict(it.value)
                    state.events.append({"word": it.start, "type": "ambiguous_category", "slot": "category",
                                         "hypotheses": dict(it.value)})
                    last_value_end = it.end
                    state.last_value_index = max(state.last_value_index, it.end - 1)
                    corr_pending = False
                continue
            if it.kind in ("colour", "brand", "size"):
                set_slot(it.kind, it.value, it.strength, it)
                continue
            if it.kind == "size_letter_lc":
                if expect == "size" or self._size_post_follows(nxt, it) or (corr_pending and corr_slot == "size"):
                    set_slot("size", it.value, 0.9, it)
                continue

            # ---- markers -----------------------------------------------------------
            if "correction" in kinds:
                if it.text.lower().strip(",.") == "instead" and last_value_end == it.start:
                    # postfix correction: "white instead" -- the value already arrived
                    if last_slot:
                        state.slots[last_slot].corrected = True
                        state.corrections += 1
                    continue
                if not cfg.enable_corrections:
                    continue
                if not corr_pending:
                    corr_slot = last_slot
                corr_pending = True
                late_pending = False
                expect = None
                continue
            if "late" in kinds:
                # bare "and"/"aur" only opens a late constraint after a clause break
                weak = it.text.lower().strip(",.") in ("and", "aur", "plus") and                     (it.start == 0 or not tokens[it.start - 1].clause_end)
                if not corr_pending and not weak:
                    late_pending = True
                continue
            if "negation" in kinds:
                neg_pending = True
                continue
            if "closing" in kinds:
                continue

            # ---- keywords that open or close a value --------------------------------
            if kinds & {"size_pre", "size_post"}:
                after_size = self._joined(prv, it) if prv is not None else False
                after_size = after_size and (role_of.get(k - 1) == "size" or prv.kind in ("size", "size_letter_lc"))
                if after_size or "size_pre" not in kinds:
                    continue          # post-position ("M size", "9 UK", "32 waist"): already assigned
                expect = "size"
                continue
            if kinds & {"price_pre", "price_post", "currency"}:
                after_number = prv is not None and self._joined(prv, it) and role_of.get(k - 1, "").startswith("price")
                if after_number and kinds & {"price_post", "currency"}:
                    continue          # "2000 tak", "1000 rupees", "2000 max"
                if "price_pre" in kinds:
                    pre = it.alt("price_pre")[1]
                    expect = {"max": "price_max", "min": "price_min", "approx": "price_approx"}[pre]
                elif "currency" in kinds and expect not in ("price_max", "price_min", "price_approx"):
                    expect = "price_max"
                continue

        if corr_pending:
            state.pending.append("change:correction")
        if neg_pending:
            state.pending.append("change:negation")
        if late_pending:
            state.pending.append("add:late")
        if expect == "size":
            state.pending.append("add:size_value")
        elif expect in ("price_max", "price_min", "price_approx"):
            state.pending.append("change:price_value")

    def _joined(self, it: Item, nxt: Item | None) -> bool:
        """nxt directly follows it with no clause punctuation in between."""
        return nxt is not None and nxt.start == it.end and not self._tokens[it.end - 1].clause_end

    def _size_post_follows(self, nxt: Item | None, it: Item) -> bool:
        return self._joined(it, nxt) and bool(nxt.kinds & {"size_post"})

    def _price_post_follows(self, nxt: Item | None, it: Item) -> bool:
        return self._joined(it, nxt) and bool(nxt.kinds & {"price_post", "currency"})

    def _items_after(self, it: Item) -> Item | None:
        for x in self._items:
            if x.start >= it.end:
                return x
        return None

    def _valid_size(self, v: float, state: IntentState) -> bool:
        if not float(v).is_integer() or v >= 100:
            return False
        sizes = self.lex.size_system(state.slots["category"].value) or set(self.lex.sizes)
        return str(int(v)) in sizes or str(int(v)) in self.lex.sizes

    def _number_role(self, it: Item, nxt, expect, corr_pending, corr_slot, state) -> str | None:
        v = it.value
        size_ok = self._valid_size(v, state)
        if self._size_post_follows(nxt, it) and size_ok:
            return "size"
        if expect == "size" and size_ok:
            return "size"
        if self._price_post_follows(nxt, it) and "price_pre" in nxt.kinds:
            # "max"/"budget" are pre or post: "2000 max" vs "size nine max 6.5k"
            after = self._items_after(nxt)
            if after is not None and after.kind == "number":
                nxt = None
        if self._price_post_follows(nxt, it) or it.currency:
            return "price_max" if expect != "price_min" else "price_min"
        if expect == "size" and size_ok:
            return "size"
        if expect in ("price_max", "price_min", "price_approx"):
            return expect
        if corr_pending and corr_slot in ("size", "max_price"):
            if corr_slot == "size" and size_ok:
                return "size"
            if corr_slot == "max_price":
                return "price_max"
        # bare number: decide by magnitude and the category's size system
        if size_ok and v < 50:
            return "size"
        if v >= 100:
            return "price_max"
        return None

    # ------------------------------------------------------------------------------
    def _infer(self, state: IntentState) -> None:
        """Soft inferences: category from a single-category brand; size validity."""
        cat = state.slots["category"]
        brand = state.slots["brand"].value
        if cat.value is None and state.category_hypotheses and brand:
            allowed = self.lex.categories_by_brand.get(brand, set())
            hyp = {c: p for c, p in state.category_hypotheses.items() if c in allowed}
            z = sum(hyp.values())
            if z > 0:
                state.category_hypotheses = {c: p / z for c, p in hyp.items()}
        if cat.value is None and state.category_hypotheses:
            top, p = max(state.category_hypotheses.items(), key=lambda kv: kv[1])
            if p >= 0.9:
                cat.value, cat.confidence, cat.status = top, 0.85 * p, "inferred"
                cat.evidence = "category hypothesis"
        if cat.value is None and brand:
            only = self.lex.brand_category(brand)
            if only:
                cat.value, cat.confidence, cat.status = only, 0.9, "inferred"
                cat.evidence = f"{brand} sells only {only}"
                state.category_hypotheses = {only: 1.0}
        # a size that does not exist for the category is not a usable filter
        size = state.slots["size"]
        if size.value is not None and cat.value is not None:
            system = self.lex.size_system(cat.value)
            if system is not None and size.value not in system:
                size.hard = False
                size.confidence *= 0.3

    # ------------------------------------------------------------------------------
    def _pending(self, tokens: list[Token], items: list[Item], state: IntentState) -> None:
        n = len(tokens)
        if not n:
            return
        norms = [t.norm for t in tokens]
        last = tokens[-1]
        # an unfinished number at the very end ("forty", "two thousand", "saadhe")
        if items and items[-1].kind == "number" and items[-1].end == n and items[-1].open_ended:
            # sizes ("size nine") do not grow; prices do ("two thousand" -> "two thousand five hundred")
            v = items[-1].value
            is_size = state.slots["size"].word_index == n - 1 and state.slots["max_price"].word_index != n - 1
            tens = tokens[-1].norm in ("twenty", "thirty", "forty", "fourty", "fifty", "sixty", "seventy", "eighty", "ninety")
            if not is_size or tens or v == 0:
                state.pending.append("change:number")
        # the prefix ends inside a longer lexicon phrase whose completion means something else
        if last.norm and not last.clause_end:
            for L in range(1, min(self.lex.max_phrase_len, n)):
                tail = tuple(norms[n - L:])
                if "" in tail or tail not in self._ext:
                    continue
                current = {(it.kind, repr(it.value)) for it in items if it.start == n - L and it.end == n}
                ext = self._ext[tail]
                if ext - current:
                    kinds = {k for k, _ in ext - current}
                    if kinds & {"category", "colour", "brand", "size", "category_ambiguous", "correction", "negation"}:
                        state.pending.append(f"change:phrase:{' '.join(tail)}")
                    else:
                        state.pending.append(f"add:phrase:{' '.join(tail)}")
                    break
        # a slot opener at the end ("in", "by", "from", "only", "for")
        if last.norm in ("in", "by", "from", "only", "for", "under", "below", "size") and not last.clause_end:
            state.pending.append(f"add:opener:{last.norm}")
