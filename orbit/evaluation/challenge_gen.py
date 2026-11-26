"""Synthetic robustness set with wording deliberately different from dev.jsonl.

    python -m orbit.evaluation.challenge_gen --seed 1 --n 200 --out tests/data/challenge_a.jsonl

Requests are rendered from the catalogue: a product is sampled, enough of its attributes are
chosen to make it the only match, and the attributes are phrased with a wide pool of
synonyms, number formats, Hindi-English code-mixing, new correction markers, new
late-constraint openers and new wrap-up phrases. The output follows dev.jsonl's schema
(id, text, words, filters, target, tags), so the official evaluator scores it unchanged:

    python starter_kit/evaluate.py --agent orbit_agent.py --data tests/data/challenge_a.jsonl

This is a stress test written by the same team that wrote the parser, so it is NOT a
substitute for the hidden set; it measures robustness to phrasing the parser was not tuned on.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

from ..lexicon import _find_catalogue

GREET = ["", "", "hello,", "hey there,", "good evening,", "can I get", "please show me", "I am searching for",
         "help me find", "want to buy", "do you sell", "any chance you have", "looking to buy", "I would like",
         "could you show me", "mujhe chahiye", "zara dikhao", "need"]
CAT = {
    "running shoes": ["running shoes", "runners", "jogging shoes", "running sneakers", "running trainers", "road running shoes"],
    "sneakers": ["sneakers", "casual sneakers", "casual shoes", "everyday sneakers", "lifestyle sneakers"],
    "sandals": ["sandals", "slides", "floaters", "flip flops", "sliders", "chappals"],
    "t-shirts": ["t-shirt", "tee", "tshirt", "tee shirt", "t shirt"],
    "shirts": ["shirt", "casual shirt", "button down shirt", "formal shirt"],
    "jeans": ["jeans", "denims", "pair of jeans", "denim jeans"],
    "dresses": ["dress", "frock", "one piece dress"],
    "kurtas": ["kurta", "kurti"],
    "hoodies": ["hoodie", "hooded sweatshirt", "hoody", "sweatshirt"],
    "jackets": ["jacket", "bomber jacket", "jacket"],
    "track pants": ["track pants", "trackpants", "joggers", "jogger pants", "sweatpants", "track bottoms"],
    "backpacks": ["backpack", "rucksack", "bag pack", "school bag", "laptop bag", "daypack"],
    "caps": ["cap", "baseball cap"],
    "headphones": ["headphones", "headset", "over-ear headphones", "wireless headphones"],
    "watches": ["watch", "wrist watch", "wristwatch", "timepiece"],
    "wallets": ["wallet", "billfold"],
}
COL = {
    "navy": ["navy", "navy blue", "dark blue"], "grey": ["grey", "gray", "charcoal grey"], "olive": ["olive", "olive green", "army green"],
    "gold": ["gold", "golden"], "maroon": ["maroon", "burgundy", "wine coloured"], "beige": ["beige", "cream"],
    "black": ["black", "kaala", "jet black"], "white": ["white", "safed"], "red": ["red", "laal"], "blue": ["blue", "neela", "sky blue"],
    "green": ["green", "hara"], "yellow": ["yellow", "peela", "mustard"], "pink": ["pink", "gulabi"], "brown": ["brown", "bhura"],
    "silver": ["silver"], "tan": ["tan"],
}
COL_TPL = ["{c}", "{c}", "in {c}", "{c} coloured", "{c} colour", "in {c} colour"]
BRAND_TPL = ["{b}", "by {b}", "from {b}", "{b} brand", "only {b}", "{b} ka", "made by {b}", "{b} wala"]
NUM_WORDS = {6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven"}
HI_NUM = {6: "chhe", 7: "saat", 8: "aath", 9: "nau", 10: "das"}
LETTER = {"XS": ["XS", "extra small", "size XS"], "S": ["S", "small", "size S", "S size"],
          "M": ["M", "medium", "size M", "M size", "size medium"], "L": ["L", "large", "size L", "large size"],
          "XL": ["XL", "extra large", "size XL", "XL size"], "XXL": ["XXL", "double XL", "2XL", "size XXL"]}
PRICE_TPL = ["under {d}", "below ₹{d}", "less than {k}", "within {c}", "max {d}", "budget {d}", "up to {d}",
             "not more than {d}", "no more than {d}", "{d} or less", "at most {d}", "under {w}", "below {w}",
             "₹{c} max", "under rs. {d}", "for less than {k}", "{d} tak", "{d} se kam", "price under {d}",
             "my budget is {d}", "cheaper than {d}", "under {d} rupees"]
CORR = ["no wait,", "sorry,", "actually,", "I mean", "make that", "scratch that,", "on second thought,", "correction,",
        "or rather", "hmm no,", "my bad,", "change it to", "nahi,", "matlab"]
LATE = ["oh and", "also,", "one more thing,", "plus", "by the way,", "and it should be", "make sure it's", "aur haan,",
        "ek aur baat,", "btw"]
SUFFIX = ["", "", "", "for my sister", "for my mom", "for college", "for daily use", "as a birthday gift", "for a party",
          "need it urgently", "if available", "if in stock", "thanks a lot", "please", "for the trip", "for diwali",
          "for work", "for the weekend", "thank you so much"]
FILLERS = ["um", "uh", "hmm", "like"]


def en_number(v: int) -> str | None:
    units = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
             "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
    tens = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}
    if v % 100:
        return None
    h = v // 100
    if h < 20:
        return f"{units[h]} hundred" if h % 10 else f"{units[h // 10]} thousand"
    if h % 10 == 0:
        return f"{units[h // 10]} thousand" if h // 10 < 20 else None
    return f"{tens[h // 10]} {units[h % 10]} hundred" if h // 10 in tens else f"{units[h // 10]} thousand {units[h % 10]} hundred"


def price_phrase(rng, v: int) -> str:
    k = f"{v / 1000:g}k"
    c = f"{v:,}"
    w = en_number(v) or str(v)
    return rng.choice(PRICE_TPL).format(d=v, k=k, c=c, w=w)


def size_phrase(rng, cat: str, size: str) -> str:
    if size in LETTER:
        return rng.choice(LETTER[size])
    n = int(size)
    if cat == "jeans":
        return rng.choice([f"waist {n}", f"{n} waist", f"size {n}", f"waist size {n}"])
    opts = [f"size {n}", f"UK {n}", f"{n} UK", f"uk size {n}", f"size {NUM_WORDS.get(n, n)}"]
    if n in HI_NUM:
        opts.append(f"{HI_NUM[n]} number")
    return rng.choice(opts)


def other_value(rng, catalogue, slot, cur, cat):
    vals = sorted({p[slot] for p in catalogue if p["category"] == cat and p[slot] and p[slot] != cur})
    return rng.choice(vals) if vals else None


def generate(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    with open(_find_catalogue(), newline="", encoding="utf-8") as fh:
        cat = list(csv.DictReader(fh))
    for p in cat:
        p["price"] = int(p["price"])

    def matches(f):
        out = []
        for p in cat:
            if any(f.get(k) is not None and p[k] != f[k] for k in ("category", "colour", "size", "brand")):
                continue
            if f.get("max_price") is not None and p["price"] > f["max_price"]:
                continue
            out.append(p)
        return out

    out = []
    while len(out) < n:
        p = rng.choice(cat)
        f = {"category": p["category"], "colour": p["colour"], "size": None, "brand": None, "max_price": None}
        if p["size"] and rng.random() < 0.85:
            f["size"] = p["size"]
        if rng.random() < 0.8:
            f["brand"] = p["brand"]
        if rng.random() < 0.7:
            f["max_price"] = int(-(-p["price"] // 500) * 500)
        m = matches(f)
        if len(m) != 1:
            for k in ("brand", "size", "max_price"):
                if f[k] is None:
                    f[k] = {"brand": p["brand"], "size": p["size"] or None,
                            "max_price": int(-(-p["price"] // 100) * 100)}[k]
                    m = matches(f)
                    if len(m) == 1:
                        break
        if len(m) != 1 or m[0]["product_id"] != p["product_id"]:
            continue
        slots = [k for k in ("colour", "brand", "category", "size", "max_price") if f[k] is not None]
        rng.shuffle(slots)
        if "category" in slots and slots.index("category") > 3:
            slots.remove("category")
            slots.insert(rng.randint(0, 2), "category")

        def render(k, v):
            if k == "category":
                return rng.choice(CAT[v])
            if k == "colour":
                return rng.choice(COL_TPL).format(c=rng.choice(COL[v]))
            if k == "brand":
                return rng.choice(BRAND_TPL).format(b=v)
            if k == "size":
                return size_phrase(rng, f["category"], v)
            return price_phrase(rng, v)

        tags = []
        parts = [render(k, f[k]) for k in slots]
        mode = rng.random()
        if mode < 0.2:                                   # correction
            k = rng.choice([s for s in slots if s in ("colour", "brand", "size")] or slots)
            wrongv = other_value(rng, cat, k, f[k], f["category"]) if k != "max_price" else None
            if wrongv:
                i = slots.index(k)
                if rng.random() < 0.5:                    # mid-request: right after the wrong value
                    parts[i] = f"{render(k, wrongv)}, {rng.choice(CORR)} {render(k, f[k])}"
                else:                                     # at the end of the request
                    parts[i] = render(k, wrongv)
                    parts.append(f"{rng.choice(CORR)} {render(k, f[k])}")
                tags.append("correction")
        elif mode < 0.35 and len(slots) > 2:              # late constraint
            k = rng.choice([s for s in slots if s != "category"])
            i = slots.index(k)
            late = parts.pop(i)
            parts.append(f"{rng.choice(LATE)} {late}")
            tags.append("late_constraint")
        for _ in range(rng.choice([0, 0, 1])):
            parts.insert(rng.randint(1, len(parts)), rng.choice(FILLERS))
        text = " ".join(x for x in [rng.choice(GREET), ", ".join(parts) if rng.random() < 0.4 else " ".join(parts),
                                    rng.choice(SUFFIX)] if x)
        if any(w in text.split() for w in ("kaala", "safed", "laal", "neela", "hara", "peela", "gulabi", "bhura",
                                          "ka", "wala", "tak", "kam", "number", "nahi,", "matlab", "haan,", "baat,",
                                          "mujhe", "zara")):
            tags.append("code_mixed")
        out.append({"id": f"chal-{seed}-{len(out) + 1:04d}", "text": text, "words": text.split(),
                    "filters": f, "target": p["product_id"], "tags": tags})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    rows = generate(a.n, a.seed)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} requests to {a.out}")


if __name__ == "__main__":
    main()
