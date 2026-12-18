"""verify_guard.py — a repaired test may not lose checks; long test output is condensed (Claude, 2026-12-18).
verify_guard.py — відремонтований тест не може втратити перевірки; довгий вивід тестів стискається."""
from dante.verify_guard import condense_output, count_checks, count_tests, guard_test_rewrite

OLD = """import pytest
import m

def test_a():
    assert m.f(1) == 2
    assert m.f(0) == 1

def test_b():
    with pytest.raises(ValueError):
        m.f(-1)
"""


def test_counts():
    assert count_checks(OLD) == 3 and count_tests(OLD) == 2


def test_weakened_test_is_refused():
    weaker = OLD.replace("    assert m.f(0) == 1\n", "")
    ok, why = guard_test_rewrite(OLD, weaker)
    assert not ok and "перевірок стало менше" in why
    fewer = OLD.split("def test_b")[0]
    ok, why = guard_test_rewrite(OLD, fewer)
    assert not ok and "тестових функцій стало менше" in why


def test_fixed_expectation_is_accepted():
    ok, _ = guard_test_rewrite(OLD, OLD.replace("== 2", "== 3"))
    assert ok


def test_no_old_test_or_empty_new():
    assert guard_test_rewrite("", "x")[0] and not guard_test_rewrite(OLD, "  ")[0]


def test_condense_keeps_errors_and_tail():
    noise = "\n".join(f"line {i} ok" for i in range(2000))
    text = "start\nTraceback (most recent call last):\nE   AssertionError: 3 != 2\n" + noise + "\nFAILED test_x.py::test_a"
    out = condense_output(text, 1500)
    assert len(out) <= 1700 and "AssertionError: 3 != 2" in out and out.endswith("FAILED test_x.py::test_a")
    assert condense_output("short", 100) == "short"
