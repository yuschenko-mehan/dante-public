# EN: tests for Publicist articles + Critic (no network: the model is replaced).
# UA: тести статей Публіциста й Критика (без мережі: модель підмінено).
import unittest
from unittest import mock
from dante import daily_agents as da

REP = "# Звіт\n\n1. Місце А (ЄС)\n1) Вимоги: 800 слів, англійська\n\n2. Місце Б\nвимоги\n\n## РЕЙТИНГ\n1. Місце А\n"


class T(unittest.TestCase):
    def test_split(self):
        it = da.split_report(REP)
        self.assertEqual([i["n"] for i in it], [1, 2])
        self.assertIn("800 слів", it[0]["text"])

    def test_critic_bad_json_is_unknown(self):
        with mock.patch.object(da, "_model_say", return_value="не json"):
            self.assertEqual(da.critic_check("x", "f")["verdict"], "unknown")

    def test_fix_then_ok(self):
        seq = iter(["# A\nвигадка 1000 користувачів", '{"verdict":"fix","unsupported":["1000 користувачів"]}',
                    "# A\nчесний текст", '{"verdict":"ok","unsupported":[]}'])
        with mock.patch.object(da, "_model_say", side_effect=lambda *a, **k: next(seq)):
            r = da.write_article({"n": 1, "title": "А", "text": "вимоги"}, "факти")
        self.assertTrue(r["fixed"])
        self.assertTrue(r["status"].startswith("✅"))
        self.assertIn("чесний", r["text"])


if __name__ == "__main__":
    unittest.main()
