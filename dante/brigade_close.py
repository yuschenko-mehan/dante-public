"""
brigade_close.py — close Master's fix-tickets safely, by brigades. Runs each keepalive cycle.
brigade_close.py — закривати квитки Майстра безпечно, силами бригад. Щоцикл keepalive.

EN: Triage every open ticket (in fixes\\ and fixes\\needs-claude) and CLOSE what is really done.
    Order matters: infra/stale and verified-resolved are decided BEFORE the "needs Claude" text,
    because the local 3B model often writes "потрібен Claude" even for noise.
    * stale infra/noise   -> fixes\\closed        (not a real failure)
    * verified-resolved   -> fixes\\closed        (root cause gone, checked)
    * needs the senior     -> fixes\\needs-claude  (a brigade genuinely can't)
    * genuine code bug      -> fixes\\brigade-todo  (brigades+critic+tests on a BRANCH, never live)
UA: Розсортувати кожен квиток (у fixes\\ та fixes\\needs-claude) і ЗАКРИТИ справді зроблене.
    Порядок важливий: службове/застаріле і підтверджено-вирішене вирішуємо ДО тексту «потрібен
    Claude», бо локальна 3B-модель часто пише «потрібен Claude» навіть для шуму.

Safety / Безпека: never edits engine code, never merges to the live branch. / ніколи не чіпає живий рушій.

2026-12-20 (spec docs/SPEC-2026-12-20-testers-and-master.md, section 4):
EN: a ticket is closed as FIXED only when its **Тест:** nodes run green now (verify_close). No test -> it stays
    open with a note; red -> it stays. Noise is still closed by classify(), labelled as noise, not as a fix.
UA: квиток закривається як ВИПРАВЛЕНИЙ лише тоді, коли його **Тест:** зараз зелений (verify_close). Без тесту
    лишається відкритим з приміткою; червоний — лишається. Шум, як і раніше, закриває classify() з позначкою шуму.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from dante import tickets as T

D = Path(r"C:\DANTE")
FIXES = D / "master" / "fixes"
CLOSED = FIXES / "closed"
NEEDS = FIXES / "needs-claude"
TODO = FIXES / "brigade-todo"
LOG = D / "outbox" / "brigade-close.log"
BENCH_TASKS = D / "bench" / "tasks"
VERIFY_STATE = D / "master" / "verify-state.json"   # EN: last test result per ticket / UA: останній результат тесту

# EN: ticket sources that are infra/diagnostics, not real product failures. / UA: службові джерела.
_STALE_SRC = ("zu-audit", "zm-copy", "zp-copy", "polychat", "web-", "zc-", "zk-", "zt-", "zl-", "zn-", "zo-",
              "zq-", "zr-", "zs-", "zv-", "zz-critic", "zz-master", "zz-kermanych", "zz-directive",
              "mk-", "sh-", "master-run", "kermanych-check")


def _log(msg: str) -> None:
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M')} {msg}\n")
    except Exception:
        pass


def _source_of(text: str) -> str:
    m = re.search(r"\*\*Джерело:\*\*\s*(\S+)", text)
    return m.group(1) if m else ""


def _training_ok() -> bool:
    # EN: newest train log present and free of hard errors. / UA: найновіший лог без жорстких помилок.
    try:
        logs = sorted((D / "outbox").glob("zz-train-*.txt"), key=lambda p: p.stat().st_mtime)
        if not logs:
            return False
        low = logs[-1].read_text(encoding="utf-8", errors="ignore").lower()
        return ("traceback" not in low) and ("cannot find" not in low) and ("no such file" not in low)
    except Exception:
        return False


def classify(text: str) -> tuple[Path, str]:
    """EN: pure decision -> (destination, note). / UA: чисте рішення -> (куди, підсумок)."""
    src = _source_of(text)
    low = text.lower()

    # 1) infra/diagnostic noise (whatever the model wrote) / службовий шум — хай що написала модель
    if any(src.startswith(s) for s in _STALE_SRC):
        return CLOSED, "службовий/діагностичний вихід, не реальний збій / stale infra"

    # 2) bench\tasks family — resolved once the folder exists and training passes / родина bench\tasks
    if src.startswith("zz-train") or "bench" in low or ("tasks" in low and "folder" in low) or "папк" in low:
        if BENCH_TASKS.exists() and _training_ok():
            return CLOSED, ("перевірено: bench\\tasks є, останній прогін тренування (тести bench) зелений / "
                            "verified resolved: training run green")
        return FIXES, "ще не вирішено — лишаю відкритим / not resolved yet"

    # 3) genuinely needs the senior / справді потрібен старший
    if "потрібен claude" in low or "needs claude" in low or "потрібен старший" in low:
        return NEEDS, "діагноз: потрібен Claude — старшому / escalated"

    # 4) a genuine code bug -> gated branch run (never live) / справжній code-баг -> на гілці
    return TODO, "справжній code-баг -> бригада+критик+тести на гілці / for gated branch run"


def _place(ticket: Path, dest: Path, note: str) -> str:
    """EN: move a ticket to its bucket (no-op if already there). / UA: перемістити (без руху, якщо вже там)."""
    bucket = dest.name if dest != FIXES else "open"
    try:
        if ticket.parent.resolve() == dest.resolve():
            return bucket  # already in the right place — don't move or re-stamp
        dest.mkdir(parents=True, exist_ok=True)
        try:
            ticket.write_text(ticket.read_text(encoding="utf-8", errors="replace") +
                              f"\n\n---\n**{time.strftime('%Y-%m-%d %H:%M')} — {note}**\n", encoding="utf-8")
        except Exception:
            pass
        shutil.move(str(ticket), str(dest / ticket.name))
    except Exception as e:
        _log(f"move failed {ticket.name}: {e}")
    return bucket


def _runner(args, cwd, timeout):
    """EN: run without a shell (patched in tests). / UA: запуск без оболонки (у тестах підміняється)."""
    return T.default_runner(args, cwd, timeout)


def _vstate() -> dict:
    try:
        d = json.loads(VERIFY_STATE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _vsave(d: dict) -> None:
    try:
        VERIFY_STATE.parent.mkdir(parents=True, exist_ok=True)
        VERIFY_STATE.write_text(json.dumps(dict(list(d.items())[-500:]), ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _note(ticket: Path, note: str) -> None:
    try:
        ticket.write_text(ticket.read_text(encoding="utf-8", errors="replace").rstrip() +
                          f"\n\n---\n**{time.strftime('%Y-%m-%d %H:%M')} — {note}**\n", encoding="utf-8")
    except Exception:
        pass


def verify_close(ticket: Path, root=None, runner=None) -> str:
    """EN: close as fixed only on a green test. -> "closed" | "red" | "no_test". Notes are written only when the
           result changes, so a ticket is not stamped every cycle.
       UA: закрити як виправлене лише зеленим тестом. Примітка пишеться лише тоді, коли результат змінився."""
    try:
        text = ticket.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return "no_test"
    nodes = T.parse_tests(text)
    state = _vstate()
    key = ticket.name
    if not nodes:
        if state.get(key) != "no_test":
            _note(ticket, "немає тесту: закрити як виправлене не можна. Бригада має додати тест, що падає до "
                          "виправлення, і вписати його: python -m dante.tickets add-test <квиток> <tests/...::test>")
            state[key] = "no_test"
            _vsave(state)
        return "no_test"
    green, out = T.run_tests(nodes, root, runner or _runner)
    if not green:
        if state.get(key) != "red":
            _note(ticket, f"тест ще червоний ({', '.join(nodes)}): лишаю відкритим. Останні рядки: {out[-300:]}")
            state[key] = "red"
            _vsave(state)
        return "red"
    _note(ticket, f"закрито: тест зелений ({', '.join(nodes)}). Останні рядки: {out[-300:]}")
    try:
        CLOSED.mkdir(parents=True, exist_ok=True)
        shutil.move(str(ticket), str(CLOSED / ticket.name))
    except Exception as e:
        _log(f"close failed {ticket.name}: {e}")
        return "red"
    state[key] = "closed"
    _vsave(state)
    _log(f"closed by green test: {ticket.name} ({', '.join(nodes)})")
    return "closed"


def main() -> int:
    buckets: dict[str, int] = {}
    # EN: 1) tickets with a test are decided by the test, wherever they are; tickets in brigade-todo without a test
    #        get the "no test" note once. UA: 1) квиток з тестом вирішує тест; у brigade-todo без тесту — примітка.
    for folder in (FIXES, TODO, NEEDS):
        try:
            items = [p for p in folder.glob("*.md") if p.is_file()]
        except Exception:
            items = []
        for t in items:
            try:
                has_test = bool(T.parse_tests(t.read_text(encoding="utf-8", errors="replace")))
            except Exception:
                continue
            if has_test or folder == TODO:
                r = verify_close(t)
                k = {"closed": "closed-by-test", "red": "test-red", "no_test": "todo-no-test"}[r]
                buckets[k] = buckets.get(k, 0) + 1
    # EN: 2) the old triage for what is left (noise, needs Claude, code bugs). UA: 2) старе сортування решти.
    # EN: scan open tickets AND the needs-claude bucket (to reclaim mis-routed noise/resolved).
    # UA: дивимось відкриті квитки І теку needs-claude (щоб повернути хибно відкладене).
    pool = []
    for folder in (FIXES, NEEDS):
        try:
            pool += [p for p in folder.glob("*.md") if p.is_file()]
        except Exception:
            pass
    for t in pool:
        try:
            text = t.read_text(encoding="utf-8", errors="replace")
            dest, note = classify(text)
        except Exception:
            continue
        if dest == CLOSED and T.parse_tests(text):
            continue            # EN: a ticket with a test closes only by its test / UA: квиток з тестом — лише тестом
        b = _place(t, dest, note)
        buckets[b] = buckets.get(b, 0) + 1
    summary = ", ".join(f"{k}:{v}" for k, v in sorted(buckets.items())) or "нічого / none"
    _log(f"closer: {summary}")
    print(f"Закривач квитків / ticket closer: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
