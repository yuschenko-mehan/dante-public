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
"""
from __future__ import annotations

import re
import shutil
import time
from pathlib import Path
from dante.paths import ROOT

D = ROOT
FIXES = D / "master" / "fixes"
CLOSED = FIXES / "closed"
NEEDS = FIXES / "needs-claude"
TODO = FIXES / "brigade-todo"
LOG = D / "outbox" / "brigade-close.log"
BENCH_TASKS = D / "bench" / "tasks"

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
            return CLOSED, "перевірено: bench\\tasks є, тренування проходить / verified resolved"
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


def main() -> int:
    buckets: dict[str, int] = {}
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
            dest, note = classify(t.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        b = _place(t, dest, note)
        buckets[b] = buckets.get(b, 0) + 1
    summary = ", ".join(f"{k}:{v}" for k, v in sorted(buckets.items())) or "нічого / none"
    _log(f"closer: {summary}")
    print(f"Закривач квитків / ticket closer: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
