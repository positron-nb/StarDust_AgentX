"""Search orchestration and ranking."""
import unittest

from helpers import evaluate, parse
from orbit.config import OrbitConfig
from orbit.retrieval.backends import LocalBackend
from orbit.retrieval.hybrid_ranker import rank, violations
from orbit.retrieval.search_orchestrator import SearchOrchestrator


class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.tools = evaluate.Tools()
        self.orch = SearchOrchestrator(LocalBackend(self.tools), OrbitConfig())

    def feed(self, text):
        words, cands = [], None
        from orbit.intent.incremental_parser import IncrementalParser
        p = IncrementalParser()
        for w in text.split():
            words.append(w)
            cands = self.orch.step(p.push(w), words)
        return p.state, cands

    def test_no_search_before_informative_prefix(self):
        self.feed("hi I want black")
        self.assertEqual(self.tools.searches, 0)

    def test_single_search_then_local_refinement(self):
        state, cands = self.feed("black Pacevo running shoes size 9 under 4000")
        self.assertEqual(self.tools.searches, 1)
        self.assertTrue(self.orch.pool.complete)
        self.assertTrue(all(not violations(c, state) for c in cands))

    def test_correction_invalidates_pool(self):
        self.feed("black Urbanyx hoodie no wait grey")
        self.assertEqual(self.tools.searches, 2)
        self.assertEqual(len(self.orch.invalidations), 1)

    def test_budget_cap(self):
        orch = SearchOrchestrator(LocalBackend(self.tools), OrbitConfig(max_searches_per_request=1))
        self.orch = orch
        self.feed("black Urbanyx hoodie no wait grey")
        self.assertEqual(self.tools.searches, 1)

    def test_duplicate_search_is_cached(self):
        state = parse("black Pacevo running shoes")
        words = "black Pacevo running shoes".split()
        self.orch._run(state, words, {"category": "running shoes"}, 10, "t")
        self.orch._run(state, words, {"category": "running shoes"}, 10, "t")
        self.assertEqual(self.tools.searches, 1)
        self.assertTrue(self.orch.events[-1].cache_hit)

    def test_relaxation_drops_budget_before_category(self):
        # the catalogue has no black size-9 running shoe under 1500; keep the category, relax the budget
        state = parse("kaala jogging shoes nau number pandrah sau se kam")
        ranked, rep = self.orch.final(state, "kaala jogging shoes nau number pandrah sau se kam".split())
        self.assertEqual(ranked[0]["category"], "running shoes")
        self.assertEqual(rep["relaxed"][0], "max_price")

    def test_relaxation_never_breaks_an_exclusion(self):
        # the only black size-9 running shoe is a Pacevo; "not Pacevo" must still hold
        text = "black running shoes size 9 but not Pacevo under 6000 please"
        ranked, _ = self.orch.final(parse(text), text.split())
        self.assertTrue(ranked)
        self.assertNotEqual(ranked[0]["brand"], "Pacevo")

    def test_no_attribute_no_search(self):
        for text in ("hello", "I want something nice for my mom", "no wait"):
            ranked, rep = self.orch.final(parse(text), text.split())
            self.assertEqual(ranked, [])
        self.assertEqual(self.tools.searches, 0)

    def test_final_relaxation_finds_something(self):
        state = parse("purple Pacevo running shoes")   # 'purple' is not a catalogue colour
        ranked, rep = self.orch.final(state, "purple Pacevo running shoes".split())
        self.assertTrue(ranked)


class RankerTests(unittest.TestCase):
    def test_hard_constraints(self):
        st = parse("black Pacevo running shoes size 9 under 4000 but not Strydo")
        ok = {"category": "running shoes", "colour": "black", "brand": "Pacevo", "size": "9", "price": 3999}
        self.assertEqual(violations(ok, st), [])
        self.assertIn("max_price", violations(dict(ok, price=4001), st))
        self.assertIn("size", violations(dict(ok, size="10"), st))

    def test_rrf_prefers_agreement(self):
        st = parse("black running shoes")
        a = {"product_id": "A", "category": "running shoes", "colour": "black", "rank_local": 0, "rank_other": 0, "price": 1}
        b = {"product_id": "B", "category": "running shoes", "colour": "black", "rank_local": 1, "rank_other": 5, "price": 1}
        self.assertEqual(rank([b, a], st)[0]["product_id"], "A")


if __name__ == "__main__":
    unittest.main()
