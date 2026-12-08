"""Tests for parallel wagons (deterministic results). / Тести паралельних вагонів."""
import unittest

from dante.wagons import run_wagons


class Wagons(unittest.TestCase):
    def test_all_jobs_run(self):
        out = run_wagons([1, 2, 3], lambda x: x * 2, max_workers=3)
        self.assertEqual(out, {0: 2, 1: 4, 2: 6})

    def test_empty(self):
        self.assertEqual(run_wagons([], lambda x: x), {})

    def test_failure_is_captured(self):
        def worker(x):
            if x == 2:
                raise ValueError("boom")
            return x

        out = run_wagons([1, 2], worker, max_workers=2)
        self.assertEqual(out[0], 1)
        self.assertEqual(out[1][0], "ERR")
        self.assertIn("boom", out[1][1])


if __name__ == "__main__":
    unittest.main()
