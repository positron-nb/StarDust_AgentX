"""Catalogue-aware vocabulary.

The README allows reading ``catalogue.csv`` to build vocabularies; at run time products are
only ever looked up through counted searches. This module therefore keeps *vocabulary*
(which values exist for each filter, which sizes belong to which category, which categories a
brand sells) and curated synonym tables, never per-product records.

Synonym tables are hand-written from general shopping language (English, Indian English and
common Hindi-English code-mixing). Each entry carries a strength: 1.0 for the catalogue's own
spelling, lower for looser synonyms, so the parser's confidence reflects how direct the evidence is.
"""
from __future__ import annotations

import csv
import os
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .config import PROJECT_ROOT

# --------------------------------------------------------------------------------------
# Curated synonym tables: phrase -> (canonical value, strength)
# --------------------------------------------------------------------------------------

CATEGORY_SYNONYMS: dict[str, list[tuple[str, float]]] = {
    "running shoes": [
        ("running shoes", 1.0), ("running shoe", 1.0), ("runners", 0.95), ("runner shoes", 0.95),
        ("running sneakers", 0.95), ("running sneaker", 0.95), ("jogging shoes", 0.95),
        ("jogging shoe", 0.95), ("running trainers", 0.95), ("road running shoes", 0.95),
        ("marathon shoes", 0.9), ("racing shoes", 0.85), ("jogging sneakers", 0.9),
        ("trail running shoes", 0.9), ("trail shoes", 0.85), ("sports running shoes", 0.9),
    ],
    "sneakers": [
        ("sneakers", 1.0), ("sneaker", 1.0), ("casual sneakers", 0.97), ("casual shoes", 0.95),
        ("casual shoe", 0.95), ("kicks", 0.85), ("lifestyle shoes", 0.85), ("lifestyle sneakers", 0.9),
        ("street shoes", 0.8), ("canvas shoes", 0.8), ("everyday sneakers", 0.9),
    ],
    "sandals": [
        ("sandals", 1.0), ("sandal", 1.0), ("slides", 0.95), ("slide", 0.9), ("sliders", 0.9),
        ("floaters", 0.95), ("floater", 0.95), ("flip flops", 0.9), ("flip-flops", 0.9),
        ("flipflops", 0.9), ("slippers", 0.85), ("chappals", 0.9), ("chappal", 0.9),
    ],
    "t-shirts": [
        ("t-shirts", 1.0), ("t-shirt", 1.0), ("tshirts", 1.0), ("tshirt", 1.0), ("t shirt", 1.0),
        ("t shirts", 1.0), ("tee", 0.95), ("tees", 0.95), ("tee shirt", 0.95), ("tee-shirt", 0.95),
        ("polo", 0.8), ("polo tshirt", 0.9), ("polo t-shirt", 0.9), ("round neck", 0.75),
    ],
    "shirts": [
        ("shirts", 1.0), ("shirt", 1.0), ("casual shirt", 0.97), ("casual shirts", 0.97),
        ("formal shirt", 0.95), ("button down", 0.85), ("button-down", 0.85), ("button down shirt", 0.95),
    ],
    "jeans": [
        ("jeans", 1.0), ("jean", 0.95), ("denims", 0.95), ("denim", 0.9), ("pair of jeans", 1.0),
        ("denim jeans", 1.0), ("denim pants", 0.9),
    ],
    "dresses": [
        ("dresses", 1.0), ("dress", 1.0), ("frock", 0.9), ("gown", 0.8), ("one piece", 0.85),
        ("one-piece", 0.85), ("maxi dress", 0.95), ("midi dress", 0.95),
    ],
    "kurtas": [("kurtas", 1.0), ("kurta", 1.0), ("kurti", 0.9), ("kurtis", 0.9)],
    "hoodies": [
        ("hoodies", 1.0), ("hoodie", 1.0), ("hooded sweatshirt", 0.97), ("hooded sweatshirts", 0.97),
        ("sweatshirt", 0.85), ("sweatshirts", 0.85), ("hoody", 0.95), ("pullover hoodie", 0.95),
    ],
    "jackets": [
        ("jackets", 1.0), ("jacket", 1.0), ("bomber jacket", 0.95), ("windcheater", 0.85),
        ("bomber", 0.8), ("puffer jacket", 0.95), ("denim jacket", 0.9), ("coat", 0.75),
    ],
    "track pants": [
        ("track pants", 1.0), ("trackpants", 1.0), ("track pant", 1.0), ("trackpant", 1.0),
        ("joggers", 0.95), ("jogger", 0.9), ("jogger pants", 0.95), ("sweatpants", 0.9),
        ("track bottoms", 0.9), ("lowers", 0.8), ("trackies", 0.85),
    ],
    "backpacks": [
        ("backpacks", 1.0), ("backpack", 1.0), ("rucksack", 0.95), ("rucksacks", 0.95),
        ("bag pack", 0.95), ("bagpack", 0.95), ("bag packs", 0.95), ("school bag", 0.85),
        ("laptop bag", 0.85), ("college bag", 0.85), ("daypack", 0.9), ("bag", 0.75), ("bags", 0.75),
    ],
    "caps": [("caps", 1.0), ("cap", 1.0), ("baseball cap", 0.97), ("hat", 0.75), ("hats", 0.75)],
    "headphones": [
        ("headphones", 1.0), ("headphone", 1.0), ("headset", 0.95), ("headsets", 0.95),
        ("earphones", 0.8), ("over ear headphones", 1.0), ("over-ear headphones", 1.0),
        ("wireless headphones", 0.97), ("earbuds", 0.7),
    ],
    "watches": [
        ("watches", 1.0), ("watch", 1.0), ("wrist watch", 0.97), ("wristwatch", 0.97),
        ("wrist watches", 0.97), ("wristwatches", 0.97), ("ghadi", 0.9), ("timepiece", 0.85),
    ],
    "wallets": [
        ("wallets", 1.0), ("wallet", 1.0), ("purse", 0.75), ("billfold", 0.9), ("card holder", 0.8),
    ],
}

# Category words that are genuinely ambiguous: the multi-hypothesis engine keeps several
# readings alive instead of forcing one.
AMBIGUOUS_CATEGORY: dict[str, dict[str, float]] = {
    "shoes": {"sneakers": 0.5, "running shoes": 0.5},
    "shoe": {"sneakers": 0.5, "running shoes": 0.5},
    "sports shoes": {"running shoes": 0.6, "sneakers": 0.4},
    "sport shoes": {"running shoes": 0.6, "sneakers": 0.4},
    "training shoes": {"running shoes": 0.6, "sneakers": 0.4},
    "trainers": {"running shoes": 0.55, "sneakers": 0.45},
    "footwear": {"sneakers": 0.4, "running shoes": 0.4, "sandals": 0.2},
    "pants": {"track pants": 0.6, "jeans": 0.4},
    "trousers": {"track pants": 0.5, "jeans": 0.5},
    "top": {"t-shirts": 0.6, "shirts": 0.4},
    "tops": {"t-shirts": 0.6, "shirts": 0.4},
    "sweater": {"hoodies": 0.6, "jackets": 0.4},
}

COLOUR_SYNONYMS: dict[str, list[tuple[str, float]]] = {
    "navy": [("navy", 1.0), ("navy blue", 1.0), ("navy-blue", 1.0), ("dark blue", 0.85), ("midnight blue", 0.85)],
    "blue": [("blue", 1.0), ("sky blue", 0.9), ("light blue", 0.9), ("royal blue", 0.9), ("neela", 0.9),
             ("neeli", 0.9), ("neele", 0.9), ("nila", 0.85), ("aasmani", 0.85)],
    "white": [("white", 1.0), ("off white", 0.85), ("off-white", 0.85), ("safed", 0.9), ("safaid", 0.9),
              ("sufaid", 0.9)],
    "red": [("red", 1.0), ("laal", 0.9), ("lal", 0.85), ("scarlet", 0.85), ("crimson", 0.8)],
    "grey": [("grey", 1.0), ("gray", 1.0), ("charcoal", 0.85), ("ash grey", 0.95), ("dark grey", 0.9),
             ("light grey", 0.9), ("dark gray", 0.9), ("light gray", 0.9), ("slate", 0.75), ("grey colour", 1.0)],
    "black": [("black", 1.0), ("kaala", 0.9), ("kaali", 0.9), ("kaale", 0.9), ("kala", 0.85),
              ("kali", 0.8), ("kale", 0.8), ("jet black", 1.0)],
    "beige": [("beige", 1.0), ("cream", 0.85), ("khaki", 0.75), ("sand", 0.7), ("nude", 0.7)],
    "olive": [("olive", 1.0), ("olive green", 1.0), ("army green", 0.85), ("military green", 0.85)],
    "green": [("green", 1.0), ("hara", 0.9), ("hari", 0.85), ("hare", 0.85), ("dark green", 0.9),
              ("light green", 0.9), ("emerald", 0.8), ("mint", 0.75), ("bottle green", 0.85)],
    "brown": [("brown", 1.0), ("bhura", 0.9), ("bhoora", 0.9), ("bhure", 0.9), ("chocolate", 0.8),
              ("coffee", 0.8), ("dark brown", 0.9)],
    "maroon": [("maroon", 1.0), ("burgundy", 0.9), ("wine", 0.8), ("mehroon", 0.9), ("maroon red", 0.95)],
    "yellow": [("yellow", 1.0), ("peela", 0.9), ("peeli", 0.9), ("peele", 0.9), ("mustard", 0.85)],
    "pink": [("pink", 1.0), ("gulabi", 0.9), ("rose", 0.75), ("baby pink", 0.95), ("light pink", 0.95)],
    "gold": [("gold", 1.0), ("golden", 0.97), ("sunehra", 0.9), ("sunehri", 0.9)],
    "silver": [("silver", 1.0), ("silvery", 0.9), ("chandi", 0.85), ("chaandi", 0.85)],
    "tan": [("tan", 1.0), ("camel", 0.8), ("tan brown", 0.95)],
}

# Size words. Letter sizes are matched separately (they need context to be safe).
SIZE_WORDS: dict[str, list[tuple[str, float]]] = {
    "XS": [("extra small", 1.0), ("x small", 0.95), ("x-small", 0.95), ("xsmall", 0.95)],
    "S": [("small", 0.97)],
    "M": [("medium", 0.97)],
    "L": [("large", 0.97)],
    "XL": [("extra large", 1.0), ("x large", 0.95), ("x-large", 0.95), ("xlarge", 0.95)],
    "XXL": [("double xl", 1.0), ("double extra large", 1.0), ("xx large", 0.95), ("xx-large", 0.95),
            ("2xl", 1.0), ("extra extra large", 1.0), ("double x l", 0.95)],
}
LETTER_SIZES = {"xs": "XS", "s": "S", "m": "M", "l": "L", "xl": "XL", "xxl": "XXL", "2xl": "XXL"}

# Keywords that introduce or follow a size value.
SIZE_PRE = ["size", "sz", "uk", "uk size", "size uk", "waist", "waist size", "number", "shoe size"]
SIZE_POST = ["size", "uk", "waist", "number", "sized", "size wala", "number ka", "number wala"]

# Price keywords (max price unless stated otherwise).
PRICE_PRE_MAX = [
    "under", "below", "within", "max", "maximum", "budget", "upto", "up to", "less than",
    "not more than", "no more than", "not over", "not above", "not exceeding", "at most",
    "cheaper than", "lower than", "max budget", "budget of", "under rs", "below rs", "price under",
    "price below", "in the range of", "range", "around", "about", "approx", "approximately",
    "for under", "for less than", "for below", "for within", "for max", "for around", "costing",
    "costing under", "priced under", "my budget is", "budget is",
]
PRICE_APPROX = {"around", "about", "approx", "approximately", "range", "in the range of", "for around"}
PRICE_PRE_MIN = ["above", "over", "more than", "at least", "minimum", "starting from", "starting at"]
PRICE_POST = [
    "tak", "se kam", "ke andar", "ke neeche", "ke niche", "se neeche", "ke under", "rupees",
    "rupee", "rs", "rs.", "inr", "bucks", "max", "or less", "or below", "and below", "and under",
    "ka budget", "budget", "ke budget", "tak ka", "tak ki", "/-",
]
CURRENCY = ["rs", "rs.", "inr", "₹", "rupees"]

# Correction markers: the next value replaces an earlier one.
CORRECTION_MARKERS = [
    "no wait", "no no", "no no no", "nope", "oops", "sorry", "wait", "actually", "rather",
    "or rather", "instead", "make that", "make it", "change that to", "change it to", "change to",
    "change that", "i mean", "i meant", "scratch that", "on second thought", "on second thoughts",
    "my bad", "my mistake", "correction", "not that", "let me change", "switch to", "switch that to",
    "sorry i meant", "wait i meant", "i said wrong", "nahi", "nahi nahi", "matlab", "galti se",
    "no", "err", "rather make it", "make that one",
]
# Words that can *start* a correction or a late constraint and need one more word to tell.
AMBIGUOUS_STARTERS = {"make", "i", "or", "change", "one", "oh", "and", "ek", "aur", "it", "has"}

# Late-constraint markers: a new filter follows after the request sounded complete.
LATE_MARKERS = [
    "also", "oh and", "oh", "and also", "plus", "one more thing", "btw", "by the way",
    "additionally", "and make sure", "make sure", "make sure it's", "make sure its", "make sure it is",
    "it has to be", "has to be", "it should be", "should be", "must be", "it must be",
    "aur haan", "aur", "ek aur baat", "bhi", "and", "oh and it has to be", "and it has to be",
    "and it should be", "one last thing", "last thing", "and also make sure",
]

# Negation: the next value is excluded rather than required.
NEGATION_MARKERS = ["not", "except", "excluding", "other than", "anything but", "but not", "avoid", "without", "but no"]

# Hindi words (used to switch code-mixed handling off for the ablation).
HINDI_WORDS = {
    "neela", "neeli", "neele", "nila", "aasmani", "safed", "safaid", "sufaid", "laal", "lal",
    "kaala", "kaali", "kaale", "kala", "kali", "kale", "hara", "hari", "hare", "bhura", "bhoora",
    "bhure", "mehroon", "peela", "peeli", "peele", "gulabi", "sunehra", "sunehri", "chandi",
    "chaandi", "chappal", "chappals", "ghadi", "nahi", "matlab", "aur", "bhi",
}

# Disfluencies (neutral, appear anywhere).
DISFLUENCIES = {"um", "umm", "uh", "uhh", "hmm", "hmmm", "er", "erm", "ah", "like", "uhm", "basically", "so", "ok", "okay", "well"}

# Words that signal the shopper is wrapping up (suffix phrases). Only used *after* the
# candidate is already unique; they are evidence, not proof, that no correction follows.
CLOSING_WORDS = {
    "please", "pls", "plz", "thanks", "thank", "thankyou", "thx", "ty", "if", "need", "nothing",
    "as", "asap", "urgently", "urgent", "today", "tomorrow", "week", "weekend", "gift", "wedding",
    "office", "gym", "party", "college", "school", "trip", "travel", "dad", "mom", "mother",
    "father", "brother", "sister", "friend", "wife", "husband", "son", "daughter", "myself",
    "my", "chahiye", "milega", "milegi", "milenge", "dikhao", "batao", "hai", "kya", "na",
    "diwali", "birthday", "anniversary", "daily", "everyday", "work", "festival", "occasion",
    "flashy", "too", "this", "soon", "quickly", "available", "stock",
}

# Neutral glue words that carry no slot information.
NEUTRAL = {
    "i", "i'd", "i'm", "im", "id", "want", "looking", "look", "show", "get", "find", "can", "could",
    "you", "do", "have", "any", "hey", "hi", "hello", "the", "a", "an", "of", "with", "me",
    "colour", "color", "in", "by", "from", "only", "brand", "ka", "ki", "ke", "wala", "wale", "wali",
    "mein", "some", "pair", "is", "there", "got", "something", "for", "it", "its", "it's", "that",
    "one", "would", "like", "to", "buy", "purchase", "order", "need", "bhaiya", "bhai", "mujhe",
    "mere", "liye", "aapke", "paas", "ek", "please", "kindly", "shade", "made", "make", "sure",
    "be", "should", "must", "has", "the", "and", "or", "but", "are", "am", "we", "us", "our",
    "your", "yours", "rang", "jaisa", "type", "kind", "style", "new", "good", "nice", "cool",
    "great", "best", "cheap", "affordable", "few", "options", "option", "show", "dikha", "do",
}

# Words that *open a slot* and therefore leave the request mid-phrase.
SLOT_OPENERS = {"in": "colour", "by": "brand", "from": "brand", "only": "brand", "for": None}

# Hindi number words that are unsafe to read as numbers on their own (they double as English
# or Hindi function words); they count only next to a scale word or a size keyword.
HINDI_UNSAFE_NUMBERS = {"ek", "do", "teen", "che", "das", "bees", "char", "saat"}


def _find_catalogue() -> Path:
    env = os.environ.get("ORBIT_CATALOGUE")
    if env and Path(env).exists():
        return Path(env)
    mod = sys.modules.get("search")
    p = getattr(mod, "CATALOGUE_PATH", None) if mod else None
    if p and Path(p).exists():
        return Path(p)
    p = PROJECT_ROOT / "starter_kit" / "catalogue.csv"
    if p.exists():
        return p
    raise FileNotFoundError("catalogue.csv not found; set ORBIT_CATALOGUE")


@dataclass
class Lexicon:
    categories: list[str]
    colours: list[str]
    brands: list[str]
    sizes: list[str]
    sizes_by_category: dict[str, set[str]]
    categories_by_brand: dict[str, set[str]]
    price_range: tuple[int, int]
    # phrase (tuple of lowercase tokens) -> list of (kind, value, strength)
    phrases: dict[tuple[str, ...], list[tuple[str, object, float]]] = field(default_factory=dict)
    # every proper prefix of a phrase, to detect "mid-phrase" states
    phrase_prefixes: set[tuple[str, ...]] = field(default_factory=set)
    max_phrase_len: int = 1

    def size_system(self, category: str | None) -> set[str] | None:
        if not category:
            return None
        return self.sizes_by_category.get(category)

    def category_has_sizes(self, category: str | None) -> bool:
        s = self.size_system(category)
        return bool(s) and s != {""}

    def brand_category(self, brand: str | None) -> str | None:
        """The single category a brand sells, if it sells only one."""
        if not brand:
            return None
        cats = self.categories_by_brand.get(brand, set())
        return next(iter(cats)) if len(cats) == 1 else None


def _add(phr: dict, key: tuple[str, ...], item: tuple[str, object, float]) -> None:
    lst = phr.setdefault(key, [])
    if item not in lst:
        lst.append(item)


def tokenize_phrase(text: str) -> tuple[str, ...]:
    return tuple(text.lower().split())


@lru_cache(maxsize=4)
def load_lexicon(path: str | None = None, hinglish: bool = True) -> Lexicon:
    cat_path = Path(path) if path else _find_catalogue()
    with open(cat_path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    categories = sorted({r["category"] for r in rows})
    colours = sorted({r["colour"] for r in rows})
    brands = sorted({r["brand"] for r in rows})
    sizes = sorted({r["size"] for r in rows if r["size"]})
    sbc: dict[str, set[str]] = defaultdict(set)
    cbb: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        sbc[r["category"]].add(r["size"])
        cbb[r["brand"]].add(r["category"])
    prices = [int(r["price"]) for r in rows]
    lex = Lexicon(categories, colours, brands, sizes, dict(sbc), dict(cbb), (min(prices), max(prices)))

    ph = lex.phrases
    # categories: catalogue spelling + curated synonyms
    for cat in categories:
        _add(ph, tokenize_phrase(cat), ("category", cat, 1.0))
        for syn, s in CATEGORY_SYNONYMS.get(cat, []):
            if not hinglish and syn in HINDI_WORDS:
                continue
            _add(ph, tokenize_phrase(syn), ("category", cat, s))
    for word, dist in AMBIGUOUS_CATEGORY.items():
        _add(ph, tokenize_phrase(word), ("category_ambiguous", dist, 0.5))
    for col in colours:
        _add(ph, tokenize_phrase(col), ("colour", col, 1.0))
        for syn, s in COLOUR_SYNONYMS.get(col, []):
            if not hinglish and syn in HINDI_WORDS:
                continue
            _add(ph, tokenize_phrase(syn), ("colour", col, s))
    for b in brands:
        _add(ph, tokenize_phrase(b), ("brand", b, 1.0))
        _add(ph, tokenize_phrase(b + "'s"), ("brand", b, 1.0))
        _add(ph, tokenize_phrase(b.replace(" ", "")), ("brand", b, 0.95))
    for size, words in SIZE_WORDS.items():
        for w, s in words:
            _add(ph, tokenize_phrase(w), ("size", size, s))
    for w in SIZE_PRE:
        _add(ph, tokenize_phrase(w), ("size_pre", None, 1.0))
    for w in SIZE_POST:
        _add(ph, tokenize_phrase(w), ("size_post", None, 1.0))
    for w in PRICE_PRE_MAX:
        _add(ph, tokenize_phrase(w), ("price_pre", "approx" if w in PRICE_APPROX else "max", 1.0))
    for w in PRICE_PRE_MIN:
        _add(ph, tokenize_phrase(w), ("price_pre", "min", 1.0))
    for w in PRICE_POST:
        if not hinglish and w.split()[0] in ("tak", "se", "ke", "ka"):
            continue
        _add(ph, tokenize_phrase(w), ("price_post", None, 1.0))
    for w in ("rs", "rs.", "inr", "₹"):
        _add(ph, tokenize_phrase(w), ("currency", None, 1.0))
    for w in CORRECTION_MARKERS:
        if not hinglish and w.split()[0] in HINDI_WORDS | {"galti"}:
            continue
        _add(ph, tokenize_phrase(w), ("correction", None, 1.0))
    for w in LATE_MARKERS:
        if not hinglish and (w.split()[0] in HINDI_WORDS or w.startswith("ek ")):
            continue
        _add(ph, tokenize_phrase(w), ("late", None, 1.0))
    for w in NEGATION_MARKERS:
        _add(ph, tokenize_phrase(w), ("negation", None, 1.0))
    # "nothing too flashy", "not more than" etc. are resolved by longest match.
    _add(ph, ("nothing",), ("closing", None, 1.0))

    lex.max_phrase_len = max(len(k) for k in ph)
    for k in ph:
        for i in range(1, len(k)):
            lex.phrase_prefixes.add(k[:i])
    return lex
