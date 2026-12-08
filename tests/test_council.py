"""Tests for the pre-execution council (no network). / Тести наради перед виконанням."""
import unittest

from dante.council import deliberate


class _StubLLM:
    # EN: when merging (user text has the '---' separator) return MERGED, else own text.
    # UA: при зводі (у тексті є '---') повертає MERGED, інакше свій текст.
    def __init__(self, text):
        self.text = text

    def complete(self, system, user, **kw):
        class R:
            pass
        r = R()
        r.content = "MERGED" if "---" in user else self.text
        return r


class Council(unittest.TestCase):
    def test_three_voices_merge(self):
        self.assertEqual(deliberate("goal", [_StubLLM("a"), _StubLLM("b"), _StubLLM("c")]), "MERGED")

    def test_single_voice_passthrough(self):
        self.assertEqual(deliberate("goal", [_StubLLM("only")]), "only")

    def test_empty_when_no_models(self):
        self.assertEqual(deliberate("goal", []), "")


if __name__ == "__main__":
    unittest.main()
