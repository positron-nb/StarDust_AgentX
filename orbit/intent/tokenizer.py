"""Word normalisation for streamed shopping requests.

The evaluator streams the request as whitespace-separated words with their punctuation
attached ("hundred,", "0.8k.", "₹1,500", "milega?"). Punctuation is information: a comma or a
full stop often marks where a correction or a late constraint begins, so it is kept beside the
normalised form instead of being thrown away.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_LEAD = "\"'([{¿¡"
_TRAIL = ",.;:!?)]}\"'…"
_DASHES = {"-", "—", "–", "--", "..."}
_NUM_RE = re.compile(r"^(\d+(?:,\d{2,3})*(?:\.\d+)?)(k|rs|inr|/-|rupees)?$")


@dataclass(frozen=True)
class Token:
    idx: int            # position of the word in the request (0-based)
    raw: str
    norm: str           # lower-case, outer punctuation removed ('' for pure punctuation)
    lead: str = ""
    trail: str = ""
    currency: bool = False          # had a ₹ / Rs prefix glued on
    number: float | None = None     # numeric value if the token is a written number ("1.5k")

    @property
    def sentence_end(self) -> bool:
        return any(c in self.trail for c in ".!?")

    @property
    def clause_end(self) -> bool:
        return any(c in self.trail for c in ",;:.!?") or self.norm == ""


def parse_numeric(text: str) -> tuple[float | None, bool]:
    """'7,500' -> 7500, '0.8k' -> 800, '₹1500' -> 1500 (currency=True)."""
    t = text.lower()
    currency = False
    for pre in ("₹", "rs.", "rs", "inr"):
        if t.startswith(pre) and len(t) > len(pre) and t[len(pre)].isdigit():
            t, currency = t[len(pre):], True
            break
    m = _NUM_RE.match(t)
    if not m:
        return None, currency
    val = float(m.group(1).replace(",", ""))
    suf = m.group(2)
    if suf == "k":
        val *= 1000
    if suf in ("rs", "inr", "/-", "rupees"):
        currency = True
    return val, currency


def normalise_word(idx: int, raw: str) -> Token:
    s = raw.strip()
    if s in _DASHES or not any(ch.isalnum() for ch in s):
        return Token(idx, raw, "", "", s)
    lead = ""
    while s and s[0] in _LEAD:
        lead += s[0]
        s = s[1:]
    currency = False
    if s.startswith("₹"):
        currency = True
        s = s[1:]
    trail = ""
    while s and (s[-1] in _TRAIL or s[-1] in "-—–") and not s.endswith("/-"):
        # keep a decimal point inside numbers such as "0.8k." -> "0.8k" + "."
        trail = s[-1] + trail
        s = s[:-1]
    norm = s.lower()
    num, cur2 = parse_numeric(norm)
    if num is not None:
        currency = currency or cur2
    # possessives: "Pacevo's" -> "pacevo's" is matched by the lexicon directly
    return Token(idx, raw, norm, lead, trail, currency, num)


def tokenize(words: list[str]) -> list[Token]:
    return [normalise_word(i, w) for i, w in enumerate(words)]
