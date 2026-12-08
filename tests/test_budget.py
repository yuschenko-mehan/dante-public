"""Tests for cloud budget + escalation (temp state file, no network). / Тести ліміту й ескалації."""
import tempfile
import unittest
from pathlib import Path

from dante.budget import CloudBudget, should_escalate


class Budget(unittest.TestCase):
    def test_cap_then_block(self):
        with tempfile.TemporaryDirectory() as d:
            b = CloudBudget(limit=2, state=Path(d) / "b.json")
            self.assertTrue(b.allow())
            self.assertTrue(b.allow())
            self.assertFalse(b.allow())  # cap reached
            self.assertEqual(b.remaining(), 0)

    def test_escalation_rule(self):
        self.assertFalse(should_escalate(2, 3))
        self.assertTrue(should_escalate(3, 3))
        self.assertTrue(should_escalate(4, 3))


if __name__ == "__main__":
    unittest.main()
