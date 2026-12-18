"""tools_loop.py — the model may READ/LIST/GREP/RUN before it writes, like Claude (Claude, 2026-12-18).
tools_loop.py — модель може READ/LIST/GREP/RUN, перш ніж писати, як Claude. Без мережі."""
import dataclasses
import sys
from pathlib import Path

from dante import tools_loop as TL
from dante.audit import AuditLog
from dante.config import Settings
from dante.llm import LLMResponse
from dante.loop import run_task
from dante.workspace import Workspace

TEST = f'"{sys.executable}" -m unittest discover -s tests'


class FakeLLM:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def complete(self, system, user):
        self.calls.append((system, user))
        return LLMResponse(self.answers.pop(0), "fake:m", 10, 5, 0.0)


def project(tmp_path):
    p = tmp_path / "p"
    (p / "tests").mkdir(parents=True)
    (p / "tests" / "test_calc.py").write_text(
        "import unittest\nfrom calc import add\nclass T(unittest.TestCase):\n"
        "    def test(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
    (p / "helpers.py").write_text("SECRET_NAME = 'add'\n", encoding="utf-8")
    return p


def test_parse_actions_and_final_answer():
    assert TL.parse_actions("ACTION: READ a.py\naction: grep def \\w+\nACTION: RUN") == \
        [("READ", "a.py"), ("GREP", "def \\w+"), ("RUN", "")]
    assert TL.parse_actions("=== FILE: a.py ===\nACTION: READ b.py\n=== END FILE ===") == []
    assert len(TL.parse_actions("\n".join(f"ACTION: READ f{i}" for i in range(9)))) == 4


def test_actions_stay_inside_the_project(tmp_path):
    ws = Workspace(project(tmp_path), ("tests",))
    assert "SECRET_NAME" in TL.run_action("READ", "helpers.py", ws, None)
    assert "outside the project" in TL.run_action("READ", "../../etc/passwd", ws, None)
    assert "test_calc.py" in TL.run_action("READ", "tests/test_calc.py", ws, None)   # protected = readable
    assert "helpers.py" in TL.run_action("LIST", ".", ws, None)
    assert "outside the project" in TL.run_action("LIST", "..", ws, None)
    assert "helpers.py:1" in TL.run_action("GREP", "SECRET_", ws, None)
    assert "bad regular expression" in TL.run_action("GREP", "(", ws, None)
    assert "not available" in TL.run_action("RUN", "", ws, None)


def test_complete_with_tools_runs_actions_then_returns_files(tmp_path):
    ws = Workspace(project(tmp_path), ("tests",))
    llm = FakeLLM(["I need to look first.\nACTION: READ tests/test_calc.py\nACTION: GREP SECRET",
                   "=== FILE: calc.py ===\ndef add(a, b):\n    return a + b\n=== END FILE ==="])
    trace = TL.ToolsTrace()
    resp = TL.complete_with_tools(llm, "sys", "TASK", ws, trace=trace)
    assert resp.content.startswith("=== FILE: calc.py")
    assert trace.actions == ["READ tests/test_calc.py", "GREP SECRET"] and trace.rounds == 1
    assert "assertEqual(add(2, 3), 5)" in llm.calls[1][1] and "helpers.py:1" in llm.calls[1][1]
    assert trace.prompt_tokens == 20


def test_rounds_are_limited(tmp_path):
    ws = Workspace(project(tmp_path), ("tests",))
    llm = FakeLLM(["ACTION: LIST ."] * 3 + ["=== FILE: calc.py ===\ndef add(a, b):\n    return a + b\n=== END FILE ==="])
    resp = TL.complete_with_tools(llm, "sys", "TASK", ws, max_rounds=3)
    assert len(llm.calls) == 4 and "Now answer with the file blocks only." in llm.calls[3][1]
    assert resp.content.startswith("=== FILE")


def test_run_task_agentic_looks_runs_and_passes(tmp_path):
    p = project(tmp_path)
    llm = FakeLLM(["ACTION: READ tests/test_calc.py\nACTION: RUN",
                   "=== FILE: calc.py ===\ndef add(a, b):\n    return a + b\n=== END FILE ==="])
    s = dataclasses.replace(Settings(), agentic=True)
    res = run_task("Write calc.add", TEST, Workspace(p, ("tests",)), llm, s, AuditLog(tmp_path / "audit"))
    assert res.success and res.tool_actions == ["READ tests/test_calc.py", "RUN"]
    assert "YOU MAY LOOK BEFORE YOU WRITE" in llm.calls[0][0]
    assert "RUN (exit code" in llm.calls[1][1]          # the model saw the real failing check
    assert res.prompt_tokens == 20


def test_run_task_without_agentic_is_unchanged(tmp_path):
    llm = FakeLLM(["=== FILE: calc.py ===\ndef add(a, b):\n    return a + b\n=== END FILE ==="])
    res = run_task("Write calc.add", TEST, Workspace(project(tmp_path), ("tests",)), llm, Settings(),
                   AuditLog(tmp_path / "audit"))
    assert res.success and len(llm.calls) == 1 and "YOU MAY LOOK" not in llm.calls[0][0]


def test_load_settings_turns_agentic_and_critic_fix_on(tmp_path, monkeypatch):
    from dante import config
    monkeypatch.setenv("DANTE_NO_ROUTING", "1")
    s = config.load_settings(tmp_path / "none.toml", tmp_path / "models.json")
    assert s.agentic is True and s.critic_fix_rounds == 1
    assert Settings().agentic is None and Settings().critic_fix_rounds is None
