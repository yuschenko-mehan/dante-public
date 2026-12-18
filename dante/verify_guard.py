"""
verify_guard.py — keeps the checks honest: tests may not be weakened to turn red into green; test output is condensed.
verify_guard.py — тримає перевірку чесною: тести не можна послабити, щоб червоне стало зеленим; вивід тестів стислий.

EN: When a model "repairs" a test, it is easy to make it pass by deleting asserts. Claude never does that; DANTE now
    refuses a rewritten test that has fewer checks or fewer test functions than before (unless the old test did not
    even import). condense_output() keeps the lines a model needs to fix a failure (errors, asserts, the tail).
UA: Коли модель «ремонтує» тест, найлегше зробити його зеленим, видаливши перевірки. Claude так не робить; тепер і Данте
    не приймає переписаний тест, у якому менше перевірок або менше тестових функцій, ніж було.
    condense_output() лишає рядки, потрібні моделі для виправлення (помилки, assert, кінець виводу).
"""
from __future__ import annotations

import re

_CHECK = re.compile(r"^\s*(assert\b|self\.assert\w+\(|with\s+pytest\.raises\b|pytest\.raises\()", re.M)
_TEST_FN = re.compile(r"^\s*(async\s+)?def\s+test_\w+\s*\(", re.M)
_KEY_LINE = re.compile(r"(Traceback|Error\b|Error:|Exception|assert|FAILED|failed|ERROR|E\s{2,}|panicked|"
                       r"error\[|expected|помилк)", re.I)


def count_checks(src: str) -> int:
    """EN: number of checks in a test file. / UA: кількість перевірок у файлі тестів."""
    return len(_CHECK.findall(src or ""))


def count_tests(src: str) -> int:
    """EN: number of test functions. / UA: кількість тестових функцій."""
    return len(_TEST_FN.findall(src or ""))


def guard_test_rewrite(old: str, new: str) -> tuple[bool, str]:
    """EN: may the rewritten test replace the old one? Returns (accepted, reason in Ukrainian).
       UA: чи можна замінити старий тест переписаним? Повертає (прийнято, причина українською)."""
    if not (old or "").strip():
        return True, "старого тесту не було"
    if not (new or "").strip():
        return False, "новий тест порожній"
    oc, nc = count_checks(old), count_checks(new)
    ot, nt = count_tests(old), count_tests(new)
    if nt < ot:
        return False, f"тестових функцій стало менше ({ot} → {nt})"
    if nc < oc:
        return False, f"перевірок стало менше ({oc} → {nc})"
    return True, f"перевірок {oc} → {nc}, тестів {ot} → {nt}"


def condense_output(text: str, limit: int = 3500) -> str:
    """EN: the useful part of a long test output: key error lines from the start + the tail, within `limit`.
       UA: корисна частина довгого виводу тестів: ключові рядки помилок з початку + кінець, у межах `limit`."""
    t = text or ""
    if len(t) <= limit:
        return t
    lines = t.splitlines()
    keys, used = [], 0
    for ln in lines:
        if _KEY_LINE.search(ln):
            ln = ln[:300]
            if used + len(ln) > limit // 2:
                break
            keys.append(ln)
            used += len(ln) + 1
    tail = t[-(limit - used - 80):]
    return ("KEY LINES / КЛЮЧОВІ РЯДКИ:\n" + "\n".join(keys) +
            "\n... [output shortened / вивід скорочено] ...\n" + tail)
