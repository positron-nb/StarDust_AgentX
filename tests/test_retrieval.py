"""Search orchestration, ranking and the Rezolve adapter.

The Rezolve tests use an in-memory fake transport. They check request construction, response
validation, retries and search counting; they are NOT evidence of a live Rezolve integration.
"""
import json
import unittest

from helpers import evaluate, parse, run_agent
from orbit.config import OrbitConfig
from orbit.retrieval.backends import LocalBackend, RezolveBackend
from orbit.retrieval.hybrid_ranker import filter_candidates, rank, violations
from orbit.retrieval.rezolve_client import RezolveClient, RezolveError, RezolveSettings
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
        a = {"product_id": "A", "category": "running shoes", "colour": "black", "rank_local": 0, "rank_rezolve": 0, "price": 1}
        b = {"product_id": "B", "category": "running shoes", "colour": "black", "rank_local": 1, "rank_rezolve": 5, "price": 1}
        self.assertEqual(rank([b, a], st)[0]["product_id"], "A")


class FakeTransport:
    """Returns scripted responses; records requests."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, method, url, headers, body, timeout):
        self.requests.append((method, url, headers, json.loads(body) if body else None))
        status, payload = self.responses.pop(0)
        return status, json.dumps(payload).encode()


class RezolveAdapterTests(unittest.TestCase):
    def settings(self):
        return RezolveSettings(api_key="test-key", knowledge_base_id="kb-1", max_retries=1, backoff_s=0)

    def test_request_shape_and_filter_mapping(self):
        t = FakeTransport([(200, {"data": {"results": [{"id": "P0063"}], "hitCount": 1, "hasMore": False}})])
        c = RezolveClient(self.settings(), transport=t)
        r = c.search("black running shoes", {"category": "running shoes", "max_price": 4000}, limit=5)
        method, url, headers, body = t.requests[0]
        self.assertEqual(method, "POST")
        self.assertTrue(url.endswith("/product-discovery/search"))
        self.assertEqual(headers["X-API-KEY"], "test-key")
        self.assertEqual(body["filters"], {"category": "running shoes", "price_lte": 4000})
        self.assertEqual(body["knowledgeBaseId"], "kb-1")
        self.assertEqual(r.ids, ["P0063"])
        self.assertFalse(r.has_more)

    def test_retry_then_success(self):
        t = FakeTransport([(503, {}), (200, {"results": [{"product_id": "P0001"}]})])
        c = RezolveClient(self.settings(), transport=t)
        self.assertEqual(c.search("q", {}, 3).ids, ["P0001"])
        self.assertEqual(len(c.calls), 2)

    def test_bad_shape_raises(self):
        t = FakeTransport([(200, {"data": {"results": "oops"}})])
        with self.assertRaises(RezolveError):
            RezolveClient(self.settings(), transport=t).search("q", {}, 3)

    def test_backend_counts_every_external_call_and_falls_back(self):
        tools = evaluate.Tools()
        t = FakeTransport([(500, {}), (500, {})])
        backend = RezolveBackend(tools, RezolveClient(self.settings(), transport=t))
        res = backend.search("black running shoes", {"category": "running shoes", "colour": "black"}, 50)
        self.assertEqual(res.backend, "local-fallback")
        self.assertEqual(tools.searches, 2)       # 1 external (recorded) + 1 local fallback
        self.assertTrue(res.products)

    def test_backend_hydrates_ids(self):
        tools = evaluate.Tools()
        t = FakeTransport([(200, {"data": {"results": [{"id": "P0063", "score": 0.9}], "hasMore": False}})])
        backend = RezolveBackend(tools, RezolveClient(self.settings(), transport=t))
        res = backend.search("q", {}, 5)
        self.assertEqual(res.products[0]["product_id"], "P0063")
        self.assertEqual(res.products[0]["category"], "running shoes")
        self.assertEqual(tools.searches, 1)
        self.assertTrue(res.complete)


if __name__ == "__main__":
    unittest.main()
