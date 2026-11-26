"""Hindi-English code-mixed requests (stretch goal), kept separate so they cannot mask English regressions."""
import unittest

from helpers import filters, run_agent
from orbit.config import OrbitConfig
from orbit.intent.incremental_parser import IncrementalParser


class HinglishTests(unittest.TestCase):
    def test_prompt_examples(self):
        self.assertEqual(filters("kaale running shoes chahiye")["colour"], "black")
        self.assertEqual(filters("white wale shoes")["colour"], "white")
        self.assertEqual(filters("kurta 2000 ke andar")["max_price"], 2000)
        self.assertEqual(filters("sneakers size nau")["size"], "9")
        f = filters("Nike ke sports shoes")              # unknown brand: not invented
        self.assertIsNone(f["brand"])
        self.assertEqual(filters("black kurta nahi, white chahiye")["colour"], "white")

    def test_dev_style_requests(self):
        cases = {
            "mujhe gulabi Mehrin dress XS saadhe teen hazaar tak chahiye":
                {"category": "dresses", "colour": "pink", "size": "XS", "brand": "Mehrin", "max_price": 3500},
            "bhaiya, dikhao navy denims size 32, from Northweft pandrah sau se kam chahiye":
                {"category": "jeans", "colour": "navy", "size": "32", "brand": "Northweft", "max_price": 1500},
            "mere liye blue jogging shoes budget Rs. 4000, das number milega?":
                {"category": "running shoes", "colour": "blue", "size": "10", "brand": None, "max_price": 4000},
            "kya aapke paas black trackpants Zentrail ka M size nahi, small, 1700 se kam hai kya?":
                {"category": "track pants", "colour": "black", "size": "S", "brand": "Zentrail", "max_price": 1700},
        }
        for text, gold in cases.items():
            self.assertEqual(filters(text), gold, text)

    def test_hindi_function_words_are_not_numbers(self):
        f = filters("ek Carrafel navy blue backpack below 1500 chahiye")
        self.assertEqual(f["max_price"], 1500)
        self.assertEqual(f["brand"], "Carrafel")

    def test_english_unchanged_when_hinglish_disabled(self):
        p = IncrementalParser(config=OrbitConfig(enable_hinglish=False))
        st = p.parse("black Pacevo running shoes size 9 under 4000".split())
        self.assertEqual(st.reported_filters()["colour"], "black")
        self.assertIsNone(p.parse("kaala kurta".split()).reported_filters()["colour"])

    def test_end_to_end_code_mixed(self):
        r = run_agent("bhaiya, dikhao Strydo hoodie in navy, nahi, in olive green, size M below 1.5k dikhao na")
        self.assertEqual(r["agent"].report.checks["colour"]["got"], "olive")
        self.assertTrue(all(c[1] == r["final"] for c in r["commits"]))


if __name__ == "__main__":
    unittest.main()
