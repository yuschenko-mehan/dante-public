"""Spec 2026-12-20 §3: the Critic pass mark lives in ONE place; Mykola's decision is 10 of 10 (Claude).
Специфікація 20.12.2026 §3: поріг Критика в ОДНОМУ місці; рішення Миколи — лише 10 з 10. Без мережі."""
import dataclasses
import os
import sys
from pathlib import Path
from unittest import mock

from dante import config, critic_panel
from dante.audit import AuditLog
from dante.config import Settings
from dante.llm import LLMResponse
from dante.loop import run_task
from dante.workspace import Workspace


def _load(tmp_path, toml=""):
    p = tmp_path / "dante.toml"
    if toml:
        p.write_text(toml, encoding="utf-8")
    with mock.patch.dict(os.environ, {"DANTE_NO_ROUTING": "1"}):
        return config.load_settings(p, models_path=tmp_path / "models.json")


def test_author_decision_is_ten():
    assert config.AUTHOR_CRITIC_PASS_SCORE == 10.0


def test_real_runs_get_ten(tmp_path):
    s = _load(tmp_path)
    assert s.critic_pass_score is None          # load_settings adds no new field (old test compares it)
    assert config.critic_pass_mark(s) == 10.0


def test_toml_overrides_in_one_place(tmp_path):
    s = _load(tmp_path, "critic_pass_score = 9\n")
    assert config.critic_pass_mark(s) == 9.0


def test_bare_settings_keep_old_mark_for_old_tests():
    assert Settings().critic_pass_score is None
    assert config.critic_pass_mark(Settings()) == critic_panel.THRESHOLD == 8.0
    assert config.critic_pass_mark(None) == 8.0


def test_panel_with_ten():
    assert critic_panel.panel_pass([10, 10, 9], threshold=10)       # two of three gave 10
    assert not critic_panel.panel_pass([10, 9, 9], threshold=10)
    assert not critic_panel.panel_pass([9, 9, 9], threshold=10)


def test_docstring_no_longer_says_never_ten():
    doc = critic_panel.__doc__
    assert "NEVER requires 10/10" not in doc and "НІКОЛИ не вимагає 10/10" not in doc
    assert "10" in doc


# ---- the loop uses the setting / цикл бере значення з налаштування ----

TEST = f'"{sys.executable}" -m unittest discover -s tests'
V1 = "=== FILE: calc.py ===\ndef add(a, b):\n    return a + b\n=== END FILE ==="
V2 = '=== FILE: calc.py ===\ndef add(a, b):\n    """Sum / Сума."""\n    return a + b\n=== END FILE ==='


class FakeLLM:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def complete(self, system, user):
        self.calls.append((system, user))
        return LLMResponse(self.answers.pop(0), "fake:m", 1, 1, 0.0)


def _run(tmp_path, llm, **kw):
    s = dataclasses.replace(Settings(), critic_fix_rounds=1, **kw)
    p = tmp_path / "p"
    (p / "tests").mkdir(parents=True)
    (p / "tests" / "test_calc.py").write_text(
        "import unittest\nfrom calc import add\nclass T(unittest.TestCase):\n"
        "    def test(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
    return run_task("Write calc.add", TEST, Workspace(p, ("tests",)), llm, s, AuditLog(tmp_path / "audit"),
                    read_only_files=["tests/test_calc.py"], critic=True)


def test_nine_with_issues_gets_another_attempt_at_ten(tmp_path):
    llm = FakeLLM([V1, '{"score": 9, "issues": ["no docstring"]}', V2, '{"score": 10, "issues": []}'])
    res = _run(tmp_path, llm, critic_pass_score=10.0)
    assert res.success and res.critic_score == 10.0 and len(llm.calls) == 4


def test_real_run_settings_ask_for_ten_in_the_loop(tmp_path):
    llm = FakeLLM([V1, '{"score": 9, "issues": ["no docstring"]}', V2, '{"score": 10, "issues": []}'])
    res = _run(tmp_path, llm, planner_always=False)   # any value from load_settings marks a real run
    assert res.critic_score == 10.0 and len(llm.calls) == 4


def test_nine_is_enough_at_old_mark(tmp_path):
    llm = FakeLLM([V1, '{"score": 9, "issues": ["tiny"]}'])
    res = _run(tmp_path, llm)
    assert res.success and len(llm.calls) == 2


def test_panel_in_loop_gets_the_mark(tmp_path):
    seen = {}

    def fake_review(task, diff, llms, threshold=critic_panel.THRESHOLD, k=3):
        seen["threshold"] = threshold
        return {"scores": [10, 10, 10], "median": 10.0, "passed": True, "issues": [], "unreadable": 0}
    llm = FakeLLM([V1])
    with mock.patch.object(critic_panel, "review", fake_review):
        res = _run(tmp_path, llm, critic_panel=True, critic_pass_score=10.0)
    assert res.success and seen["threshold"] == 10.0


def test_train_gate_gets_the_mark(monkeypatch, tmp_path):
    from dante import train
    seen = {}

    def fake_review(task, diff, llms, threshold=critic_panel.THRESHOLD, k=3):
        seen["threshold"] = threshold
        return {"scores": [], "median": 0.0, "passed": False, "issues": [], "unreadable": 0}
    monkeypatch.setattr(critic_panel, "review", fake_review)
    monkeypatch.setattr(train, "PROJ", tmp_path / "projects")
    monkeypatch.setattr(train, "OUT", tmp_path / "outbox")
    monkeypatch.setattr(train.railway, "open_tracks", lambda tracks, k=0: [])
    s = dataclasses.replace(Settings(), critic_pass_score=10.0)
    train.critic_gate(s, [], {"id": "t", "steps": [{"out": "m.py"}]}, set())
    assert seen["threshold"] == 10.0
