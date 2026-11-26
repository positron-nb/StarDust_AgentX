import unittest

from orbit.config import OrbitConfig
from orbit.decision.commit_policy import CommitPolicy, GateFeatures, evidence_bucket, hard_wait_reasons
from orbit.prediction.confidence_calibration import BucketCalibrator, isotonic_fit, wilson_lower


def feats(**kw):
    base = dict(word_index=8, n_candidates=1, pool_complete=True, candidate="P1", hard_ok=True, change_pending=[],
                add_pending=[], modification_seen=False, closing=None, oov_after_value=False, stable_words=0,
                sentence_end_after_value=False, known_slots=4, min_slot_conf=0.97)
    base.update(kw)
    return GateFeatures(**base)


CAL = BucketCalibrator(table={"closing": [80, 80], "modification": [100, 100], "stable": [68, 73],
                              "fresh": [180, 200], "closing_for": [50, 50]})


class WilsonTests(unittest.TestCase):
    def test_bounds(self):
        self.assertAlmostEqual(wilson_lower(100, 100), 100 / (100 + 1.645 ** 2), places=3)
        self.assertLess(wilson_lower(5, 5), wilson_lower(100, 100))
        self.assertEqual(wilson_lower(0, 0), 0.0)

    def test_isotonic_monotone(self):
        steps = isotonic_fit([0.1, 0.2, 0.3, 0.4], [1, 0, 1, 1])
        probs = [p for _, p in steps]
        self.assertEqual(probs, sorted(probs))


class BucketTests(unittest.TestCase):
    def test_priority(self):
        self.assertEqual(evidence_bucket(feats(modification_seen=True, closing="strong")), "modification")
        self.assertEqual(evidence_bucket(feats(closing="strong")), "closing")
        self.assertEqual(evidence_bucket(feats(closing="weak")), "closing_for")
        self.assertEqual(evidence_bucket(feats(stable_words=2)), "stable")
        self.assertEqual(evidence_bucket(feats(stable_words=2, sentence_end_after_value=True)), "stable_after_period")
        self.assertEqual(evidence_bucket(feats()), "fresh")
        self.assertEqual(evidence_bucket(feats(closing="strong", oov_after_value=True)), "closing+oov")


class GateTests(unittest.TestCase):
    def policy(self, **kw):
        return CommitPolicy(OrbitConfig(**kw), CAL)

    def test_commits_on_strong_evidence(self):
        self.assertTrue(self.policy().decide(feats(closing="strong")).commit)
        self.assertTrue(self.policy().decide(feats(modification_seen=True)).commit)

    def test_waits_on_weak_evidence(self):
        d = self.policy().decide(feats(stable_words=3))
        self.assertFalse(d.commit)
        self.assertTrue(any("lower bound" in r for r in d.reasons))
        self.assertFalse(self.policy().decide(feats()).commit)

    def test_hard_conditions_override_evidence(self):
        p = self.policy()
        for kw in [dict(n_candidates=2), dict(pool_complete=False), dict(hard_ok=False),
                   dict(change_pending=["change:correction"]), dict(n_candidates=None)]:
            d = p.decide(feats(closing="strong", modification_seen=True, **kw))
            self.assertFalse(d.commit, kw)
            self.assertTrue(hard_wait_reasons(feats(**kw), OrbitConfig()), kw)

    def test_unseen_pattern_waits(self):
        self.assertFalse(self.policy().decide(feats(closing="strong", oov_after_value=True)).commit)

    def test_threshold_is_tunable(self):
        self.assertTrue(self.policy(commit_threshold=0.85).decide(feats(stable_words=1)).commit)
        self.assertFalse(self.policy(commit_threshold=0.99).decide(feats(closing="strong")).commit)

    def test_probability_is_calibrated_frequency(self):
        d = self.policy().decide(feats(stable_words=1))
        self.assertAlmostEqual(d.probability, (68 + 1) / (73 + 2), places=4)
        self.assertEqual(d.evidence, (68, 73))


if __name__ == "__main__":
    unittest.main()
