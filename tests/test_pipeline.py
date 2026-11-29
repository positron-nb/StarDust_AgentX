"""End-to-end checks through the official evaluator (unmodified)."""
import unittest

from helpers import ROOT, evaluate, run_agent
from orbit.config import OrbitConfig
from orbit.evaluation.harness import agent_class, load_requests


class ContractTests(unittest.TestCase):
    def test_observe_and_finish_contract(self):
        r = run_agent("black Pacevo running shoes size nine under four thousand please")
        for o in r["outs"]:
            self.assertIsInstance(o, dict)
            self.assertIn("filters", o)
            self.assertTrue(0.0 <= o["confidence"] <= 1.0)
        self.assertIsInstance(r["final"], str)
        self.assertTrue(r["final"].startswith("P"))

    def test_commits_once_and_early(self):
        r = run_agent("hi, I want Loomsy navy blue casual sneakers within forty five hundred, size 7 if you have it")
        self.assertEqual(len(r["commits"]), 1)
        self.assertLess(r["commits"][0][0], 18)
        self.assertEqual(r["commits"][0][1], r["final"])

    def test_no_future_leakage(self):
        """The decision at word t depends only on words 1..t."""
        text = "show me olive Urbanyx size 6 UK slides not more than seven hundred nothing too flashy"
        full = run_agent(text)["outs"]
        words = text.split()
        for t in (4, 8, 12):
            prefix = run_agent(" ".join(words[:t]))["outs"]
            self.assertEqual(prefix, full[:t])


class VoiceDemoTests(unittest.TestCase):
    def test_timeline_from_timed_words(self):
        """The voice demo's ORBIT loop, fed timed words as speech-to-text would produce them."""
        import sys
        sys.path.insert(0, str(ROOT / "demo"))
        from voice_demo import run
        words = "black Pacevo running shoes size 9 under 4000 for my brother".split()
        timed = [(w, 0.5 * i, 0.5 * i + 0.4) for i, w in enumerate(words)]
        res = run(timed)
        commits = [e["commit"] for e in res["timeline"] if e["commit"]]
        self.assertEqual(commits, [res["final"]])
        self.assertEqual(res["commit_word"], "for")
        self.assertGreater(res["seconds_before_end"], 0)
        self.assertEqual(res["searches"], 1)


class OfficialBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reqs = load_requests()
        cls.res, _ = evaluate.run(agent_class(OrbitConfig(backend="local")), cls.reqs)
        cls.base, _ = evaluate.run(evaluate.BaselineAgent, cls.reqs)
        cls.s, cls.b = evaluate.summarise(cls.res), evaluate.summarise(cls.base)

    def test_accuracy_not_below_baseline(self):
        self.assertGreaterEqual(self.s["accuracy"], self.b["accuracy"])

    def test_zero_wrong_commits_on_dev(self):
        self.assertEqual(self.s["wrong_commits"], 0)

    def test_commits_early(self):
        self.assertGreater(self.s["early_share"], 0.05)

    def test_search_economy(self):
        self.assertLess(self.s["wasted"], 0.25)

    def test_challenge_set_if_present(self):
        p = ROOT / "tests" / "data" / "challenge_a.jsonl"
        if not p.exists():
            self.skipTest("challenge set not generated")
        res, _ = evaluate.run(agent_class(OrbitConfig(backend="local")), load_requests(p))
        s = evaluate.summarise(res)
        self.assertGreaterEqual(s["accuracy"], 0.98)
        self.assertLessEqual(s["wrong_commits"], 1)


if __name__ == "__main__":
    unittest.main()
