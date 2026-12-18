# EN: tests for the built-in Publicist conversation (memory, evidence files, secrets, voice). No network.
# UA: тести вбудованої розмови з Публіцистом (пам'ять, файли-докази, секрети, голос). Без мережі.
import json
import tempfile
import unittest
from pathlib import Path

from dante import publicist_chat as C


class Chat(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "DANTE"
        (self.root / "outbox").mkdir(parents=True)
        (self.root / "outbox" / "train-report.md").write_text("Прийнято 3 задачі.", encoding="utf-8")
        (self.root / "keys.txt").write_text("GEMINI_API_KEY=AIza" + "x" * 35, encoding="utf-8")
        (self.root.parent / "outside.txt").write_text("чуже", encoding="utf-8")
        self.hist = self.root / "outbox" / "publicist-chat.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_loop_answers_from_the_file(self):
        seen, systems = [], []

        def complete(system, user):
            seen.append(user)
            systems.append(system)
            if "ФАЙЛИ, ЯКІ ТИ ПРОСИВ" in user:
                return "Залізниця прийняла 3 задачі, це видно в outbox/train-report.md.\n\n— модель: gem"
            return "[READ: outbox/train-report.md]"
        a = C.ask("Що зробила Залізниця?", complete, self.root, self.hist)
        self.assertTrue(a.startswith("Залізниця прийняла 3 задачі"))
        self.assertTrue(a.endswith("— модель: gem"))
        self.assertIn("Прийнято 3 задачі.", seen[1])
        self.assertIn("Публіцист Данте", systems[0])
        self.assertIn("Висновок", systems[0].replace("висновок", "Висновок"))

    def test_files_outside_and_keys_are_refused(self):
        self.assertIn("поза межами", C.read_file(self.root, "../outside.txt"))
        self.assertIn("ключами", C.read_file(self.root, "keys.txt"))
        self.assertIn("файлу немає", C.read_file(self.root, "outbox/none.md"))
        self.assertEqual(C.read_file(self.root, r"C:\DANTE\outbox\train-report.md"), "Прийнято 3 задачі.")

    def test_secrets_are_masked_in_answer_and_history(self):
        key = "sk-" + "a" * 30
        a = C.ask(f"мій ключ {key}, що з ним?", lambda s, u: f"Не показую ключ {key}.", self.root, self.hist)
        self.assertNotIn(key, a)
        self.assertNotIn(key, self.hist.read_text(encoding="utf-8"))

    def test_invented_path_is_marked(self):
        a = C.ask("Де докази?", lambda s, u: "Дивись outbox/train-report.md і outbox/vigadka.md.",
                  self.root, self.hist)
        self.assertIn("Файлу «outbox/vigadka.md» на диску немає", a)
        self.assertNotIn("train-report.md» на диску немає", a)

    def test_memory_and_history(self):
        self.hist.write_text(json.dumps({"role": "user", "content": "старе питання"}, ensure_ascii=False) + "\n"
                             + "зламаний рядок\n", encoding="utf-8")
        got = []
        C.ask("нове питання", lambda s, u: got.append(u) or "Відповідь.", self.root, self.hist)
        self.assertIn("Автор: старе питання", got[0])
        h = C.load(self.hist)
        self.assertEqual([m["role"] for m in h], ["user", "user", "assistant"])
        long = [{"role": "user", "text": "х" * 1000}] * 10
        self.assertLessEqual(len(C.memory(long, limit=3000)), 3100)

    def test_russian_answer_is_rewritten_once(self):
        calls = []

        def complete(system, user):
            calls.append(system)
            if system.startswith("Перепиши"):
                return "Так, це можна зробити."
            return "Конечно, это можно сделать сейчас."
        a = C.ask("Можна?", complete, self.root, self.hist)
        self.assertEqual(a, "Так, це можна зробити.")
        self.assertEqual(sum(s.startswith("Перепиши") for s in calls), 1)

    def test_filler_is_cleaned_and_empty_question(self):
        a = C.ask("Як справи з публікаціями?", lambda s, u: "Звісно, публікацій поки немає.", self.root, self.hist)
        self.assertEqual(a, "Публікацій поки немає.")
        self.assertEqual(C.ask("  ", lambda s, u: "x", self.root, self.hist), "Напиши питання Публіцисту.")


if __name__ == "__main__":
    unittest.main()
