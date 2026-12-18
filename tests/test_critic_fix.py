"""The critic's notes go back into the loop; the passing version is never lost (Claude, 2026-12-18).
Зауваження критика повертаються в цикл; робоча версія ніколи не губиться. Без мережі."""
import dataclasses
import sys
from pathlib import Path

from dante.audit import AuditLog
from dante.config import Settings
from dante.llm import LLMResponse
from dante.loop import run_task
from dante.workspace import Workspace

TEST = f'"{sys.executable}" -m unittest discover -s tests'
V1 = "=== FILE: calc.py ===\ndef add(a, b):\n    return a + b\n=== END FILE ==="
V2 = '=== FILE: calc.py ===\ndef add(a, b):\n    """Sum / Сума."""\n    return a + b\n=== END FILE ==='
BAD = "=== FILE: calc.py ===\ndef add(a, b):\n    return a - b\n=== END FILE ==="


class FakeLLM:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def complete(self, system, user):
        self.calls.append((system, user))
        return LLMResponse(self.answers.pop(0), "fake:m", 1, 1, 0.0)


def project(tmp_path):
    p = tmp_path / "p"
    (p / "tests").mkdir(parents=True)
    (p / "tests" / "test_calc.py").write_text(
        "import unittest\nfrom calc import add\nclass T(unittest.TestCase):\n"
        "    def test(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
    return p


def run(tmp_path, llm, rounds=1):
    s = dataclasses.replace(Settings(), critic_fix_rounds=rounds)
    p = project(tmp_path)
    res = run_task("Write calc.add", TEST, Workspace(p, ("tests",)), llm, s, AuditLog(tmp_path / "audit"),
                   read_only_files=["tests/test_calc.py"], critic=True)
    return res, (p / "calc.py").read_text(encoding="utf-8")


def test_low_score_is_improved(tmp_path):
    llm = FakeLLM([V1, '{"score": 5, "issues": ["no docstring"]}', V2, '{"score": 9, "issues": []}'])
    res, code = run(tmp_path, llm)
    assert res.success and res.critic_score == 9.0 and '"""Sum' in code
    assert "no docstring" in llm.calls[2][1]


def test_red_tests_after_fix_restore_passing_version(tmp_path):
    llm = FakeLLM([V1, '{"score": 5, "issues": ["rename"]}', BAD])
    res, code = run(tmp_path, llm)
    assert res.success and res.critic_score == 5.0 and "a + b" in code


def test_worse_score_restores_passing_version(tmp_path):
    llm = FakeLLM([V1, '{"score": 6, "issues": ["x"]}', V2, '{"score": 4, "issues": ["y"]}'])
    res, code = run(tmp_path, llm)
    assert res.success and res.critic_score == 6.0 and res.critic_issues == ["x"] and '"""Sum' not in code


def test_good_score_or_no_issues_means_no_extra_call(tmp_path):
    llm = FakeLLM([V1, '{"score": 9, "issues": ["tiny"]}'])
    run(tmp_path, llm)
    assert len(llm.calls) == 2
    llm = FakeLLM([V1, '{"score": 3, "issues": []}'])
    run(tmp_path / "b", llm)
    assert len(llm.calls) == 2


def test_failed_task_is_saved_and_reported(tmp_path):
    llm = FakeLLM([BAD, BAD, BAD])
    p = project(tmp_path)
    res = run_task("Write calc.add", TEST, Workspace(p, ("tests",)), llm, Settings(), AuditLog(tmp_path / "audit"),
                   read_only_files=["tests/test_calc.py"])
    assert not res.success and not (p / "calc.py").exists()
    assert res.failed_patch and (p / res.failed_patch / "calc.py.txt").read_text(encoding="utf-8").count("a - b") == 1
    rep = res.report()
    assert rep.startswith("Перевірено: тести запускались і не пройшли")
    assert "Не вийшло: задачу не виконано за 3 спроби" in rep and res.failed_patch in rep


def test_success_report_is_honest(tmp_path):
    llm = FakeLLM([V1, '{"score": 9, "issues": []}'])
    res, _ = run(tmp_path, llm)
    rep = res.report()
    assert rep.startswith("Зроблено: змінено файли: calc.py") and "тести пройшли" in rep and "9/10" in rep
