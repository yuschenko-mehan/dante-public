"""Critic improves the plan on approval, and never makes it worse. Claude, 01.12.2026
Критик покращує план при погодженні і ніколи не робить його гіршим."""
import json
import tempfile
import unittest
from pathlib import Path

from dante.llm import FakeLLM
from dante.planner import Plan, Step, improve_plan


def _plan():
    return Plan(goal="калькулятор", summary="s", steps=[
        Step(1, "Додати функцію", "додати add", ["calc.py"], "python -m unittest"),
        Step(2, "Документація", "README", ["README.md"], "python -m unittest"),
    ])


def _answer(steps, changes=("додав тести",), score=9):
    return json.dumps({"score": score, "changes": list(changes), "summary": "кращий",
                       "steps": steps}, ensure_ascii=False)


GOOD = [
    {"title": "Додати функцію", "description": "add з перевіркою типів", "files": ["calc.py"], "check": "python -m unittest"},
    {"title": "Тести", "description": "тести add", "files": ["test_calc.py"], "check": "python -m unittest"},
    {"title": "Документація", "description": "README", "files": ["README.md"], "check": "python -m unittest"},
]


class PlanCritic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "calc.py").write_text("x = 1\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_critic_improves(self):
        new, changes = improve_plan(_plan(), self.root, FakeLLM([_answer(GOOD)]))
        self.assertEqual(len(new.steps), 3)
        self.assertEqual(new.goal, "калькулятор")
        self.assertIn("додав тести", changes)
        self.assertEqual([s.id for s in new.steps], [1, 2, 3])

    def test_dropping_steps_keeps_original(self):
        p = Plan("g", "s", [Step(i, f"t{i}", "d", [], "python -m unittest") for i in range(1, 7)])
        new, changes = improve_plan(p, self.root, FakeLLM([_answer(GOOD[:1])]))
        self.assertIs(new, p)
        self.assertTrue(changes)

    def test_garbage_keeps_original(self):
        p = _plan()
        new, changes = improve_plan(p, self.root, FakeLLM(["ні", "знову ні", "ще ні"]))  # 3 garbage answers = improve_plan's 3 attempts / 3 спроби
        self.assertIs(new, p)
        self.assertIn("непридатна", changes[0])

    def test_weak_check_retried(self):
        weak = [dict(GOOD[0], check="python -c import calc")]
        new, _ = improve_plan(_plan(), self.root, FakeLLM([_answer(weak), _answer(GOOD)]))
        self.assertEqual(len(new.steps), 3)

    def test_no_change_reported(self):
        same = [{"title": s.title, "description": s.description, "files": s.files, "check": s.check}
                for s in _plan().steps]
        new, changes = improve_plan(_plan(), self.root, FakeLLM([_answer(same, changes=())]))
        self.assertEqual(len(new.steps), 2)
        self.assertIn("не знайшов", changes[0])


if __name__ == "__main__":
    unittest.main()
