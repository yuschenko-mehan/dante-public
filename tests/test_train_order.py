"""Railway: criteria-first tasks find their main module; old code-first tasks work as before (Claude, 2026-12-18).
Залізниця: задачі «спершу критерії» знаходять головний модуль; старі задачі працюють як раніше."""
from dante import train


def test_main_step_new_order():
    task = {"main": "t.py", "steps": [{"id": "spec", "kind": "spec", "out": "spec_t.md"},
                                      {"id": "tests", "out": "test_t.py"}, {"id": "code", "out": "t.py"}]}
    assert train.main_step(task)["id"] == "code"


def test_main_step_without_main_key_skips_spec_and_tests():
    task = {"steps": [{"id": "spec", "kind": "spec", "out": "s.md"}, {"id": "tests", "out": "test_x.py"},
                      {"id": "code", "out": "x.py"}]}
    assert train.main_step(task)["out"] == "x.py"


def test_main_step_old_order_is_first_step():
    assert train.main_step(train.DEFAULT_TASKS[0])["out"] == "historian.py"


def test_markdown_dependencies_are_not_fenced_as_python():
    assert train._fence("spec_x.md") == "" and train._fence("x.py") == "python"
