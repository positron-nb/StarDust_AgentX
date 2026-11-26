import unittest

from helpers import filters, parse
from orbit.intent.numbers import match_number
from orbit.intent.tokenizer import tokenize


class NumberTests(unittest.TestCase):
    def num(self, text):
        m = match_number(tokenize(text.split()), 0)
        return m.value if m else None

    def test_english_numbers(self):
        self.assertEqual(self.num("forty five hundred"), 4500)
        self.assertEqual(self.num("one thousand five hundred"), 1500)
        self.assertEqual(self.num("twenty three hundred"), 2300)
        self.assertEqual(self.num("fifteen hundred"), 1500)
        self.assertEqual(self.num("two thousand five hundred"), 2500)
        self.assertEqual(self.num("one thousand one hundred"), 1100)

    def test_digit_formats(self):
        for text, v in [("7,500", 7500), ("0.8k", 800), ("1.5k", 1500), ("4k", 4000), ("₹1,500", 1500),
                        ("3.7k.", 3700), ("4 thousand", 4000)]:
            self.assertEqual(self.num(text), v, text)

    def test_hindi_numbers(self):
        self.assertEqual(self.num("saadhe teen hazaar"), 3500)
        self.assertEqual(self.num("pandrah sau"), 1500)
        self.assertEqual(self.num("dhai hazaar"), 2500)
        self.assertEqual(self.num("satrah sau"), 1700)
        self.assertEqual(self.num("paanch hazaar"), 5000)
        self.assertIsNone(self.num("ek Carrafel"))       # "ek" is an article here
        self.assertIsNone(self.num("do you"))            # "do" is English here


class SlotTests(unittest.TestCase):
    def test_example_request(self):
        f = filters("black Pacevo running shoes size nine under four thousand please")
        self.assertEqual(f, {"category": "running shoes", "colour": "black", "size": "9", "brand": "Pacevo",
                             "max_price": 4000})

    def test_category_synonyms(self):
        cases = {"runners": "running shoes", "jogging shoes": "running shoes", "running sneakers": "running shoes",
                 "casual shoes": "sneakers", "slides": "sandals", "floaters": "sandals", "tee": "t-shirts",
                 "t shirt": "t-shirts", "denims": "jeans", "pair of jeans": "jeans", "hooded sweatshirt": "hoodies",
                 "joggers": "track pants", "trackpants": "track pants", "rucksack": "backpacks",
                 "bag pack": "backpacks", "headset": "headphones", "wrist watch": "watches", "casual shirt": "shirts"}
        for text, cat in cases.items():
            self.assertEqual(filters(f"black {text}")["category"], cat, text)

    def test_colour_synonyms(self):
        for text, col in {"navy blue": "navy", "olive green": "olive", "gray": "grey", "golden": "gold",
                          "kaala": "black", "laal": "red", "gulabi": "pink", "bhura": "brown"}.items():
            self.assertEqual(filters(f"{text} kurta")["colour"], col, text)

    def test_sizes(self):
        cases = [("t-shirt size M", "M"), ("t-shirt M size", "M"), ("t-shirt medium", "M"),
                 ("t-shirt extra small", "XS"), ("t-shirt extra large", "XL"), ("t-shirt double XL", "XXL"),
                 ("t-shirt 2XL", "XXL"), ("jeans 32 waist", "32"), ("jeans waist 28", "28"),
                 ("running shoes UK 9", "9"), ("running shoes 9 UK", "9"), ("running shoes size eleven", "11"),
                 ("sneakers das number", "10")]
        for text, size in cases:
            self.assertEqual(filters(text)["size"], size, text)

    def test_prices(self):
        cases = [("under 2000", 2000), ("below ₹1,500", 1500), ("not more than 700", 700), ("max 0.7k", 700),
                 ("within forty five hundred", 4500), ("budget saadhe teen hazaar", 3500), ("2000 tak", 2000),
                 ("1700 se kam", 1700), ("less than Rs. 3000", 3000), ("up to 2,500", 2500),
                 ("no more than 1000", 1000)]
        for text, price in cases:
            self.assertEqual(filters(f"shirt {text}")["max_price"], price, text)

    def test_size_then_price_separated_by_comma(self):
        f = filters("sneakers within forty five hundred, size 7 if you have it")
        self.assertEqual((f["size"], f["max_price"]), ("7", 4500))

    def test_number_does_not_swallow_category(self):
        f = filters("under fifteen hundred one piece dress")
        self.assertEqual((f["max_price"], f["category"]), (1500, "dresses"))

    def test_brand_two_words_and_fuzzy(self):
        self.assertEqual(filters("Kesar Loom kurta")["brand"], "Kesar Loom")
        self.assertEqual(filters("Pacevos tee")["brand"], "Pacevo")

    def test_brand_implies_category_is_inferred_not_explicit(self):
        st = parse("Sonquil in blue")
        self.assertEqual(st.slots["category"].value, "headphones")
        self.assertEqual(st.slots["category"].status, "inferred")

    def test_ambiguous_category_keeps_hypotheses(self):
        st = parse("black shoes size 9")
        self.assertIsNone(st.slots["category"].value)
        self.assertEqual(set(st.category_hypotheses), {"running shoes", "sneakers"})


class PendingTests(unittest.TestCase):
    def assertPending(self, text, prefix):
        st = parse(text)
        self.assertTrue(any(p.startswith(prefix) for p in st.pending), (text, st.pending))

    def test_unfinished_phrases(self):
        self.assertPending("black casual", "change:phrase")
        self.assertPending("t-shirt extra", "change:phrase")
        self.assertPending("navy t", "change:phrase")

    def test_unfinished_numbers(self):
        self.assertPending("shirt under forty", "change:number")
        self.assertPending("shirt under two thousand", "change:number")
        self.assertPending("shirt under", "change:price_value")

    def test_open_correction(self):
        self.assertPending("black running shoes no wait", "change:correction")

    def test_finished_prefix_has_no_change_pending(self):
        st = parse("black Pacevo running shoes size 9 under 4000")
        self.assertFalse([p for p in st.pending if p.startswith("change")])


if __name__ == "__main__":
    unittest.main()
