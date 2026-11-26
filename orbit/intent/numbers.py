"""Spoken-number parsing for prices and sizes, in English and Hindi.

    "forty five hundred"          -> 4500
    "one thousand five hundred"   -> 1500
    "twenty three hundred"        -> 2300
    "saadhe teen hazaar"          -> 3500
    "pandrah sau"                 -> 1500
    "dhai hazaar"                 -> 2500
    "4" "thousand"                -> 4000

``match_number`` reads the longest number phrase starting at a token and also says whether the
phrase could still grow with the next word ("forty" may become "forty five hundred"), which
the commit gate treats as an unfinished value.
"""
from __future__ import annotations

from dataclasses import dataclass

from .tokenizer import Token

EN_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60,
           "seventy": 70, "eighty": 80, "ninety": 90}
EN_SCALES = {"hundred": 100, "thousand": 1000, "k": 1000, "grand": 1000, "lakh": 100000, "lac": 100000}

HI_UNITS = {
    "ek": 1, "do": 2, "teen": 3, "chaar": 4, "char": 4, "paanch": 5, "panch": 5, "chhe": 6,
    "chhah": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "gyaarah": 11,
    "barah": 12, "baarah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "pandra": 15, "solah": 16,
    "satrah": 17, "satra": 17, "atharah": 18, "athara": 18, "unnis": 19, "bees": 20, "pachees": 25,
    "pachchees": 25, "pachis": 25, "tees": 30, "paintees": 35, "chaalis": 40, "chalis": 40,
    "pachaas": 50, "pachas": 50,
}
HI_SCALES = {"sau": 100, "hazaar": 1000, "hazar": 1000, "hajar": 1000, "hazzar": 1000}
HI_FRACTIONS = {"dedh": 1.5, "dhai": 2.5, "dhaai": 2.5, "adhai": 2.5, "dhaee": 2.5}
HI_MODIFIERS = {"saadhe": 0.5, "sadhe": 0.5, "saade": 0.5, "sawa": 0.25, "savaa": 0.25, "paune": -0.25}
# Hindi words that are also common function words: only numbers next to a scale word.
HI_UNSAFE = {"ek", "do", "teen", "che", "das", "bees", "char", "saat", "tees"}

ALL_NUMBER_WORDS = set(EN_UNITS) | set(EN_TENS) | set(EN_SCALES) | set(HI_UNITS) | set(HI_SCALES) \
    | set(HI_FRACTIONS) | set(HI_MODIFIERS)


@dataclass
class NumberMatch:
    value: float
    length: int            # number of tokens consumed
    open_ended: bool       # the phrase could continue with the next word
    spoken: bool           # written in words rather than digits
    currency: bool = False


def _is_scale(norm: str) -> bool:
    return norm in EN_SCALES or norm in HI_SCALES


def match_number(tokens: list[Token], i: int, hinglish: bool = True) -> NumberMatch | None:
    """Longest number phrase starting at tokens[i] (None if tokens[i] is not a number)."""
    n = len(tokens)
    t = tokens[i]
    # ---- digits, possibly followed by a scale word ("4 thousand", "2 hazaar")
    if t.number is not None:
        val, j = t.number, i + 1
        if j < n and tokens[j].norm in ("thousand", "k", "hazaar", "hazar", "grand", "lakh"):
            val *= EN_SCALES.get(tokens[j].norm, 1000) if tokens[j].norm in EN_SCALES else 1000
            j += 1
        elif j < n and tokens[j].norm in ("hundred", "sau") and val < 100:
            val *= 100
            j += 1
        # a bare small digit at the end of the prefix may still get a scale word
        open_ended = (j == n and val < 100 and not t.clause_end)
        return NumberMatch(val, j - i, open_ended, False, t.currency)

    # ---- Hindi: [saadhe|sawa|paune] unit scale  |  dedh/dhai scale  |  unit sau
    if hinglish and (t.norm in HI_UNITS or t.norm in HI_FRACTIONS or t.norm in HI_MODIFIERS):
        j = i
        mod = 0.0
        if tokens[j].norm in HI_MODIFIERS:
            mod = HI_MODIFIERS[tokens[j].norm]
            j += 1
            if j >= n:
                return NumberMatch(0, j - i, True, True)
        if j < n and tokens[j].norm in HI_FRACTIONS:
            base = HI_FRACTIONS[tokens[j].norm]
            j += 1
        elif j < n and tokens[j].norm in HI_UNITS:
            base = HI_UNITS[tokens[j].norm]
            j += 1
        elif j < n and tokens[j].number is not None:
            base = tokens[j].number
            j += 1
        else:
            return None
        if j < n and tokens[j].norm in HI_SCALES:
            val = (base + mod) * HI_SCALES[tokens[j].norm]
            j += 1
            return NumberMatch(val, j - i, False, True)
        if j < n and tokens[j].norm in EN_SCALES:
            val = (base + mod) * EN_SCALES[tokens[j].norm]
            j += 1
            return NumberMatch(val, j - i, j == n, True)
        # no scale word: unsafe words are not numbers; safe ones may still be waiting
        if j == n:
            return NumberMatch(base + mod, j - i, True, True)
        if tokens[i].norm in HI_UNSAFE or mod or tokens[j - 1].norm in HI_FRACTIONS:
            # "das number" (size 10) is handled by the parser via the size keyword
            if j < n and tokens[j].norm == "number":
                return NumberMatch(base, j - i, False, True)
            return None
        return NumberMatch(base + mod, j - i, False, True)

    # ---- English words: classic total/current accumulation
    if t.norm in EN_UNITS or t.norm in EN_TENS or (t.norm in EN_SCALES and t.norm not in ("k", "grand")):
        total, current, j = 0, 0, i
        last_kind = None
        while j < n:
            w = tokens[j].norm
            if w in EN_UNITS:
                if last_kind in ("unit",):
                    break                       # "five six" is two numbers
                current += EN_UNITS[w]
                last_kind = "unit"
            elif w in EN_TENS:
                if last_kind in ("unit", "tens"):
                    break
                current += EN_TENS[w]
                last_kind = "tens"
            elif w == "hundred":
                current = (current or 1) * 100
                last_kind = "hundred"
            elif w in ("thousand", "grand", "lakh", "lac"):
                total += (current or 1) * EN_SCALES[w]
                current = 0
                last_kind = "thousand"
            elif w == "and" and last_kind in ("hundred", "thousand") and j + 1 < n and \
                    (tokens[j + 1].norm in EN_UNITS or tokens[j + 1].norm in EN_TENS):
                pass
            else:
                break
            # a clause boundary after this word ends the number
            if tokens[j].clause_end and tokens[j].trail.strip("'\""):
                j += 1
                return NumberMatch(total + current, j - i, False, True)
            j += 1
        if j == i:
            return None
        open_ended = j == n           # the next word could extend it
        return NumberMatch(total + current, j - i, open_ended, True)
    return None
