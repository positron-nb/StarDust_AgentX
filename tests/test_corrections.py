"""Correction, negation and late-constraint handling (the ledger)."""
import unittest

from helpers import filters, parse, run_agent
from orbit.intent.incremental_parser import IncrementalParser
from orbit.intent.intent_ledger import IntentLedger


class CorrectionParsing(unittest.TestCase):
    def test_colour_correction_with_dash(self):
        st = parse("black running shoes — no wait, white")
        self.assertEqual(st.value("colour"), "white")
        self.assertTrue(st.slots["colour"].corrected)
        self.assertEqual(st.slots["colour"].history[-1].old, "black")
        self.assertEqual(st.corrections, 1)

    def test_brand_correction(self):
        st = parse("white running shoes by Strydo, actually Pacevo")
        self.assertEqual(st.value("brand"), "Pacevo")
        self.assertEqual(st.value("colour"), "white")          # unrelated slot preserved

    def test_price_correction(self):
        self.assertEqual(filters("shirt under 3000, no, under 2000")["max_price"], 2000)
        self.assertEqual(filters("shirt under 3000, no, 2000")["max_price"], 2000)

    def test_bare_value_inherits_corrected_slot(self):
        self.assertEqual(filters("olive size eight actually six slides")["size"], "6")
        self.assertEqual(filters("maroon size M, oops, XS kurta")["size"], "XS")

    def test_category_correction(self):
        self.assertEqual(filters("navy Loomsy shirt size M, no, change that to dress")["category"], "dresses")

    def test_many_markers(self):
        for marker in ["no wait,", "sorry,", "oops,", "actually,", "make that", "I mean", "I meant", "or rather",
                       "no no,", "scratch that,", "nahi,", "matlab", "wait, I meant", "no, change that to"]:
            st = parse(f"jacket in black {marker} white")
            self.assertEqual(st.value("colour"), "white", marker)
            self.assertTrue(st.slots["colour"].corrected, marker)

    def test_postfix_instead(self):
        st = parse("black running shoes, white instead")
        self.assertEqual(st.value("colour"), "white")
        self.assertEqual(st.pending, [])

    def test_negation_is_exclusion_not_requirement(self):
        st = parse("running shoes size 9 but not Strydo")
        self.assertIsNone(st.value("brand"))
        self.assertIn("Strydo", st.exclusions["brand"])
        self.assertEqual(st.value("size"), "9")

    def test_not_more_than_is_a_price(self):
        st = parse("kurta not more than 700")
        self.assertEqual(st.value("max_price"), 700)
        self.assertFalse(st.exclusions["brand"])

    def test_filler_before_no_more_than_is_not_a_correction(self):
        st = parse("kurta uh no more than 1000 beige")
        self.assertEqual(st.value("max_price"), 1000)
        self.assertEqual(st.corrections, 0)

    def test_late_constraint_counted(self):
        st = parse("Strydo runners size 11 UK, and in blue")
        self.assertEqual(st.value("colour"), "blue")
        self.assertEqual(st.late_constraints, 1)


class LedgerTests(unittest.TestCase):
    def test_ledger_records_correction_and_invalidation(self):
        p, ledger = IncrementalParser(), IntentLedger()
        entries = []
        for w in "black running shoes no wait white".split():
            entries += ledger.update(p.push(w), w)
        corr = [e for e in entries if e.kind == "correction"]
        self.assertEqual(len(corr), 1)
        self.assertEqual((corr[0].slot, corr[0].old, corr[0].new), ("colour", "black", "white"))
        self.assertTrue(corr[0].invalidates)

    def test_lower_budget_does_not_invalidate(self):
        p, ledger = IncrementalParser(), IntentLedger()
        entries = []
        for w in "shirt under 3000, no, under 2000".split():
            entries += ledger.update(p.push(w), w)
        price = [e for e in entries if e.slot == "max_price" and e.kind == "correction"]
        self.assertTrue(price and not price[-1].invalidates)


class EndToEndCorrections(unittest.TestCase):
    def test_stale_pool_is_invalidated_and_research_happens(self):
        r = run_agent("hey do you have any black Urbanyx hoodie no wait grey size M under 1100")
        orch = r["agent"].orch
        self.assertTrue(orch.invalidations, "colour correction should invalidate the black pool")
        self.assertEqual(orch.pool.filters.get("colour"), "grey")
        self.assertEqual(r["agent"].report.checks["colour"]["got"], "grey")

    def test_no_commit_on_outdated_intent(self):
        # dev-0040: the product is unique at "medium" but the shopper changes the size at the end
        r = run_agent("I need Pacevo navy tshirt medium, below eight hundred. no, change that to large")
        # nothing is committed while the stale "medium" reading holds (words 1-11) ...
        self.assertTrue(all(t > 11 for t, _ in r["commits"]))
        # ... and anything committed after the correction is the corrected product
        self.assertTrue(all(pid == r["final"] for _, pid in r["commits"]))
        self.assertEqual(r["agent"].report.checks["size"]["got"], "L")

    def test_end_correction_after_closing_is_still_answered_correctly(self):
        r = run_agent("Loomsy maroon dress size M, for under two thousand. sorry, I meant size S")
        self.assertEqual(r["agent"].report.checks["size"]["got"], "S")


if __name__ == "__main__":
    unittest.main()
