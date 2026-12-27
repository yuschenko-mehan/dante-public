"""
console.py — DANTE's single interactive terminal (talk, status, build).
console.py — єдиний інтерактивний термінал Данте (розмова, стан, збірка).

EN: ONE window the author types into. A real console REPL (stdin), so typing
    works — unlike the Tkinter fields and the web panel, which were unreliable.
    Free text goes to the local Kermanych (answers like a chat). Short commands
    show status / reports / tickets / queue, or hand a project to the builder.
UA: ОДНЕ вікно, куди автор пише. Справжній консольний цикл (stdin) — друк
    працює, на відміну від Tkinter-полів і веб-пульта. Вільний текст іде до
    Місцевого Керманича (відповідає як у чаті). Короткі команди показують стан /
    звіти / квитки / чергу або віддають проєкт на збірку рушієві.

Safety / Безпека:
    EN: This console never touches money, passwords, email or deletion. It reads
        status files, talks to the LOCAL model, and queues only build jobs the
        author confirms with ТАК. The builder still runs behind the critic+tests.
    UA: Консоль ніколи не чіпає гроші, паролі, пошту, видалення. Читає файли
        стану, говорить з ЛОКАЛЬНОЮ моделлю і ставить у чергу лише збірки, які
        автор підтвердив словом ТАК. Рушій і далі працює за критиком+тестами.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from dante.paths import ROOT

# --- paths / шляхи -----------------------------------------------------------
D = ROOT
INBOX = D / "inbox"
OUTBOX = D / "outbox"
FIXES = D / "master" / "fixes"
PROMIN = OUTBOX / "dante-promin.md"


def _say(text: str) -> None:
    # EN: print without ever crashing on a weird console codepage.
    # UA: друк, що не падає на дивному кодуванні консолі.
    try:
        print(text)
    except Exception:
        print(text.encode("ascii", "replace").decode("ascii"))


def _read(path: Path, limit: int = 4000) -> str:
    # EN: read a text file defensively; empty string if missing/unreadable.
    # UA: захищене читання тексту; порожньо, якщо файлу нема.
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-limit:]
    except Exception:
        return ""


def _count(folder: Path, suffix: str) -> int:
    try:
        return sum(1 for p in folder.glob(f"*{suffix}"))
    except Exception:
        return 0


def _age(path: Path) -> str:
    # EN: human "how long ago" for a file's mtime. / UA: «як давно» за mtime.
    try:
        secs = time.time() - path.stat().st_mtime
    except Exception:
        return "—"
    if secs < 90:
        return f"{int(secs)} с тому"
    if secs < 5400:
        return f"{int(secs // 60)} хв тому"
    return f"{int(secs // 3600)} год тому"


# --- commands / команди ------------------------------------------------------
def cmd_status() -> None:
    """EN: one-glance health. / UA: стан однією горстю."""
    hb = OUTBOX / "pult.heartbeat"
    try:  # EN: fresh heartbeat (<2 min) = engine alive. / UA: свіже серцебиття = рушій живий.
        alive = "живий" if (time.time() - hb.stat().st_mtime < 120) else "МОВЧИТЬ"
    except Exception:
        alive = "немає / none"
    net = _read(OUTBOX / "net.status", 40).strip() or "?"
    queued = _count(INBOX, ".json")
    running = _count(OUTBOX, ".running")
    tickets = _count(FIXES, ".md")
    train = sorted(OUTBOX.glob("zz-train-*.txt"))
    last_train = _age(train[-1]) if train else "—"
    _say("── СТАН ДАНТЕ / DANTE STATUS ──────────────────────────────")
    _say(f"  Пульт / engine     : {alive}   (серцебиття {_age(hb)})")
    _say(f"  Мережа / network   : {net}")
    _say(f"  У черзі / queued   : {queued} завдань")
    _say(f"  Працює / running   : {running}")
    _say(f"  Квитки Майстра     : {tickets}  (на виправлення)")
    _say(f"  Навчання / train   : останнє {last_train}")
    _say("───────────────────────────────────────────────────────────")


def cmd_report() -> None:
    """EN: the morning beam, if any. / UA: ранковий промінь, якщо є."""
    text = _read(PROMIN, 6000).strip()
    _say(text if text else "Проміня ще немає. Дам, щойно керманич його напише / no beam yet.")


def cmd_tickets() -> None:
    """EN: open fix-tickets from Master. / UA: відкриті квитки Майстра."""
    try:
        items = sorted(FIXES.glob("*.md"))
    except Exception:
        items = []
    if not items:
        _say("Квитків нема / no tickets.")
        return
    _say(f"Квитки Майстра / Master tickets: {len(items)}")
    for p in items[-12:]:
        _say(f"  • {p.name}  ({_age(p)})")


def cmd_jobs() -> None:
    """EN: what's queued / running now. / UA: що в черзі / виконується."""
    q = sorted(INBOX.glob("*.json"))
    r = sorted(OUTBOX.glob("*.running"))
    _say(f"У черзі / queued: {len(q)}")
    for p in q[:12]:
        _say(f"  → {p.name}")
    _say(f"Виконується / running: {len(r)}")
    for p in r[:12]:
        _say(f"  ⟳ {p.stem}  ({_age(p)})")


def cmd_models() -> None:
    """EN: local models known to Dante. / UA: локальні моделі Данте."""
    try:
        data = json.loads(_read(D / "dante" / "models.json", 8000) or "[]")
        names = [m.get("name", m) if isinstance(m, dict) else m
                 for m in (data if isinstance(data, list) else data.get("models", []))]
        _say("Моделі / models: " + (", ".join(str(n) for n in names) if names else "—"))
    except Exception as e:
        _say(f"Не прочитав моделі / can't read models: {e}")


def _queue(name: str, command: str, lane: str = "build", timeout: int = 5400) -> None:
    # EN: drop a job for the engine (pult) to run. / UA: кладемо завдання рушієві.
    job = {"kind": "cmd", "lane": lane, "owner": "console", "timeout": timeout, "command": command}
    (INBOX / name).write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")


def cmd_build(arg: str) -> None:
    """EN: hand a project to the builder: `збірка <папка> | <ціль>`.
       UA: віддати проєкт рушієві: `збірка <папка> | <ціль>`."""
    if "|" not in arg:
        _say("Формат / format:  збірка C:\\шлях\\до\\проєкту | що зробити словами")
        return
    folder, goal = (s.strip() for s in arg.split("|", 1))
    if not folder or not goal:
        _say("Треба і папку, і ціль / need both folder and goal.")
        return
    if not Path(folder).is_dir():
        _say(f"Нема такої папки / no such folder: {folder}")
        return
    _say(f"Збірка / build:\n  папка/folder: {folder}\n  ціль/goal   : {goal}")
    try:
        ok = input("Підтвердити? Введіть ТАК / type ТАК to confirm: ").strip().upper()
    except EOFError:
        ok = ""
    if ok not in ("ТАК", "YES"):
        _say("Скасовано / cancelled.")
        return
    # EN: plan (critic improves it) then do, all in the project folder, behind tests.
    # UA: план (критик покращує) і виконати, у папці проєкту, за тестами.
    g = goal.replace('"', "'")
    repo = D / "dante"
    command = (f'set PYTHONPATH={repo} && cd /d "{repo}" && '
               f'python -m dante plan --project "{folder}" --goal "{g}" --yes && '
               f'python -m dante do --project "{folder}"')
    stamp = time.strftime("zc-build-%Y%m%d-%H%M%S.json")
    _queue(stamp, command)
    _say(f"Поставив у чергу / queued: {stamp}. Стеж командою  стан  і  черга.")


def cmd_help() -> None:
    _say(__doc__.strip().splitlines()[0])
    _say("Команди / commands (введи слово і Enter):")
    _say("  стан       — здоров'я системи / system health")
    _say("  звіт       — ранковий промінь / morning beam")
    _say("  квитки     — що Майстер подав на виправлення / Master tickets")
    _say("  черга      — черга і що виконується / queue & running")
    _say("  моделі     — локальні моделі / local models")
    _say("  збірка <папка> | <ціль>  — віддати проєкт рушієві / build a project")
    _say("  довідка    — ця підказка / this help")
    _say("  вихід      — закрити / quit")
    _say("Будь-який інший текст — питання Керманичу (відповідає як у чаті).")
    _say("Any other text goes to Kermanych and he answers like a chat.")


# EN: word -> handler. Ukrainian first, English/alias after. / UA: слово -> дія.
_COMMANDS = {
    "стан": lambda a: cmd_status(), "status": lambda a: cmd_status(),
    "звіт": lambda a: cmd_report(), "report": lambda a: cmd_report(),
    "квитки": lambda a: cmd_tickets(), "tickets": lambda a: cmd_tickets(),
    "черга": lambda a: cmd_jobs(), "jobs": lambda a: cmd_jobs(),
    "моделі": lambda a: cmd_models(), "models": lambda a: cmd_models(),
    "збірка": cmd_build, "build": cmd_build,
    "довідка": lambda a: cmd_help(), "help": lambda a: cmd_help(), "?": lambda a: cmd_help(),
}


def _talk(msg: str) -> None:
    # EN: free text -> local Kermanych (lazy import so the console starts instantly).
    # UA: вільний текст -> Місцевий Керманич (лінивий імпорт для миттєвого старту).
    try:
        from dante.kermanych import solve
    except Exception as e:
        _say(f"Керманич недоступний / Kermanych unavailable: {e}")
        return
    _say("Керманич думає… / thinking…")
    try:
        _say(solve(msg))
    except Exception as e:
        _say(f"Керманич помилка / error: {e}")


def main() -> int:
    """EN: the REPL. / UA: цикл читання-відповіді."""
    import sys
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # Ukrainian in/out
        except Exception:
            pass
    _say("Данте тут. Пиши запит або команду. «довідка» — список. «вихід» — вийти.")
    _say("DANTE is here. Type a request or command. 'довідка' = help, 'вихід' = quit.")
    while True:
        try:
            line = input("\nДанте> ").strip()
        except (EOFError, KeyboardInterrupt):
            _say("\nБувай / bye.")
            return 0
        if not line:
            continue
        low = line.lower()
        if low in ("вихід", "вийти", "exit", "quit", "q"):
            _say("Бувай / bye.")
            return 0
        head, _, rest = line.partition(" ")
        handler = _COMMANDS.get(head.lower())
        if handler:
            try:
                handler(rest.strip())
            except Exception as e:
                _say(f"Помилка команди / command error: {e}")
        else:
            _talk(line)  # EN: not a command -> ask Kermanych / UA: не команда -> до керманича


if __name__ == "__main__":
    raise SystemExit(main())
