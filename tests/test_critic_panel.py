"""Tests for the critic panel gate (pure logic, no network). / Тести гейта панелі критиків."""
import unittest

from dante.critic_panel import panel_pass, review


class _StubLLM:
    # EN: returns a fixed critic JSON. / UA: повертає сталий JSON критика.
    def __init__(self, score):
        self.score = score

    def complete(self, system, user, **kw):
        class R:
            pass
        r = R()
        r.content = '{"score": %s, "issues": ["note"], "JSON": 1}' % self.score
        return r


class PanelPass(unittest.TestCase):
    def test_median_passes(self):
        self.assertTrue(panel_pass([8, 8, 9]))
        self.assertTrue(panel_pass([7, 9, 9]))  # median 9

    def test_two_of_three_passes(self):
        self.assertTrue(panel_pass([8, 8, 2]))  # two >= 8 even if median < 8

    def test_fails_when_weak(self):
        self.assertFalse(panel_pass([7, 7, 7]))
        self.assertFalse(panel_pass([]))

    def test_never_requires_ten(self):
        self.assertTrue(panel_pass([8, 8, 8]))  # eights pass; 10 is NOT required

    def test_review_counts_and_verdict(self):
        out = review("task", "diff", [_StubLLM(9), _StubLLM(9), _StubLLM(3)])
        self.assertEqual(len(out["scores"]), 3)
        self.assertTrue(out["passed"])  # 9,9 -> two of three


if __name__ == "__main__":
    unittest.main()
