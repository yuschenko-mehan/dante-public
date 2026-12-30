"""
demo.py — the sandbox behind the self-running demo of DANTE's web dashboard ("пульт").
demo.py — пісочниця за самостійним демо веб-панелі Данте («пульта»).

EN: The demo (button «🎬 Демо» on the dashboard, or ``/?demo=1``, or ``python -m dante web --demo``) drives the
    REAL page: the same buttons, fields and JavaScript handlers a person presses. Every request of a demo tab
    carries the header ``X-Dante-Demo: <session id>``; the web server sends such requests HERE and never to the
    real handlers. This module keeps each demo session in its own temporary folder (tempfile), answers with
    canned replies (no AI model, no network), runs the demo task's test for real inside that folder, and deletes
    the folder at the end. The author's real folders (inbox, outbox, projects, keys) are never read or written.
UA: Демо (кнопка «🎬 Демо» на панелі, або ``/?demo=1``, або ``python -m dante web --demo``) керує СПРАВЖНЬОЮ
    сторінкою: ті самі кнопки, поля й обробники JavaScript, що натискає людина. Кожен запит демо-вкладки несе
    заголовок ``X-Dante-Demo: <ід сесії>``; веб-сервер передає такі запити СЮДИ й ніколи — справжнім
    обробникам. Цей модуль тримає кожну демо-сесію в окремій тимчасовій теці (tempfile), відповідає
    підставними відповідями (без моделей ШІ, без мережі), справді запускає тест демо-задачі в цій теці й
    наприкінці видаляє теку. Справжні теки автора (inbox, outbox, projects, ключі) не читаються й не пишуться.

Docs / документ: docs/DEMO.md
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

PREFIX = "dante-demo-"
MAX_AGE = 3600          # EN: a forgotten demo tab is cleaned after an hour / UA: забута демо-вкладка — прибрати за годину
MAX_SESSIONS = 4
MAX_UPLOAD = 2 * 1024 * 1024
HEADER = "X-Dante-Demo"
PROJECT = "demo-suma"

_SESSIONS: dict = {}
_LOCK = threading.Lock()

# ---------------------------------------------------------------- canned data / підставні дані
# EN: what a model "wrote" for the demo task. It is real code and its test really runs in the sandbox.
# UA: те, що «написала модель» для демо-задачі. Це справжній код, і його тест справді запускається в пісочниці.
CANNED_CODE = '''"""Demo task / демо-задача: suma(chysla) — сума чисел у списку."""


def suma(chysla):
    """EN: sum of numbers; an empty list gives 0. UA: сума чисел; порожній список дає 0."""
    total = 0
    for x in chysla:
        if not isinstance(x, (int, float)) or isinstance(x, bool):
            raise TypeError(f"не число: {x!r}")
        total += x
    return total
'''

CANNED_TEST = '''import unittest

from solution import suma


class SumaTest(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(suma([1, 2, 3]), 6)

    def test_empty(self):
        self.assertEqual(suma([]), 0)

    def test_negative_and_float(self):
        self.assertAlmostEqual(suma([-1, 2.5]), 1.5)

    def test_not_a_number(self):
        with self.assertRaises(TypeError):
            suma([1, "два"])


if __name__ == "__main__":
    unittest.main()
'''

NOTE = "_(підставна відповідь демо: моделі ШІ не викликаються)_"


def kermanych_answer(msg: str) -> str:
    low = (msg or "").lower()
    if "suma" in low or "сум" in low:
        return ("Беру завдання «suma». План:\n"
                "1. Роль «Залізниця» (код) напише функцію й тест і запустить їх у пісочниці.\n"
                "2. Роль «Чумак» підкаже, де такий приклад стане в пригоді.\n"
                "Натисни «🚂 Залізниці», щоб поставити задачу в чергу.\n" + NOTE)
    return (f"Справжній Керманич відповів би тут на «{(msg or '').strip()[:120]}». У демо відповідь "
            "підставна.\n" + NOTE)


def role_answer(title: str, msg: str) -> str:
    return (f"{title}: для навчального проєкту «{PROJECT}» найпростіше — показати його в портфоліо на GitHub "
            "і в навчальних матеріалах для школярів. Платити нічого не треба; подаєш і публікуєш лише ти сам.\n"
            f"(Питання було: «{(msg or '').strip()[:120]}».)\n" + NOTE)


def role_report_text(title: str, project: str, about: str, tests_ok: bool | None) -> str:
    test_line = {True: "тести пройдено ✅", False: "тести не пройшли ❌", None: "тести ще не запускались"}[tests_ok]
    return (f"# {title} — звіт для «{project}» (демо)\n\n"
            f"Що це: {about or 'навчальний приклад'}.\n\n"
            "| Де | Навіщо | Скільки коштує |\n|---|---|---|\n"
            "| GitHub (портфоліо) | показати код і тести | безкоштовно |\n"
            "| Навчальний курс | задача для учнів | безкоштовно |\n\n"
            f"Стан коду: {test_line}.\n\n" + NOTE + "\n")


# ---------------------------------------------------------------- sessions / сесії
class Sandbox:
    def __init__(self) -> None:
        self.sid = secrets.token_urlsafe(18)
        self.dir = Path(tempfile.mkdtemp(prefix=PREFIX))
        self.created = time.time()
        self.archant_paused = False
        self.tests_ok: bool | None = None
        for sub in ("inbox/files", "outbox", "projects", "relay", "train"):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)
        (self.dir / "DEMO-SANDBOX.txt").write_text(
            "Тимчасова пісочниця демо Данте. Видаляється наприкінці демо.\n", encoding="utf-8")

    # -- small file helpers / дрібні помічники
    def p(self, rel: str) -> Path:
        return self.dir / rel

    def read(self, rel: str, default: str = "") -> str:
        try:
            return self.p(rel).read_text(encoding="utf-8")
        except OSError:
            return default

    def write(self, rel: str, text: str) -> None:
        f = self.p(rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def jload(self, rel: str, default):
        try:
            return json.loads(self.read(rel))
        except (ValueError, TypeError):
            return default

    def jsave(self, rel: str, obj) -> None:
        self.write(rel, json.dumps(obj, ensure_ascii=False, indent=1))

    def hist(self, name: str) -> list:
        return self.jload(f"outbox/{name}.json", [])

    def hist_add(self, name: str, role: str, text: str) -> None:
        h = self.hist(name)
        h.append({"role": role, "text": text, "ts": time.strftime("%H:%M:%S")})
        self.jsave(f"outbox/{name}.json", h)

    def activity(self, key: str, text: str) -> None:
        a = self.jload("outbox/activity.json", {})
        a[key] = text
        self.jsave("outbox/activity.json", a)


def _purge_locked(now: float) -> None:
    for sid, sb in list(_SESSIONS.items()):
        if now - sb.created > MAX_AGE:
            shutil.rmtree(sb.dir, ignore_errors=True)
            _SESSIONS.pop(sid, None)
    while len(_SESSIONS) >= MAX_SESSIONS:
        oldest = min(_SESSIONS.values(), key=lambda s: s.created)
        shutil.rmtree(oldest.dir, ignore_errors=True)
        _SESSIONS.pop(oldest.sid, None)
    # EN: folders left by a server that was killed mid-demo / UA: теки, лишені сервером, убитим посеред демо
    try:
        live = {sb.dir.resolve() for sb in _SESSIONS.values()}
        for d in Path(tempfile.gettempdir()).glob(PREFIX + "*"):
            if d.is_dir() and d.resolve() not in live and now - d.stat().st_mtime > MAX_AGE:
                shutil.rmtree(d, ignore_errors=True)
    except OSError:
        pass


def start() -> Sandbox:
    with _LOCK:
        _purge_locked(time.time())
        sb = Sandbox()
        _SESSIONS[sb.sid] = sb
        return sb


def get(sid: str) -> Sandbox | None:
    with _LOCK:
        sb = _SESSIONS.get(sid or "")
        if sb and time.time() - sb.created > MAX_AGE:
            shutil.rmtree(sb.dir, ignore_errors=True)
            _SESSIONS.pop(sb.sid, None)
            return None
        return sb


def cleanup(sid: str) -> dict:
    with _LOCK:
        sb = _SESSIONS.pop(sid or "", None)
    if not sb:
        return {"removed": False, "answer": "Демо-сесії вже немає — прибирати нічого."}
    shutil.rmtree(sb.dir, ignore_errors=True)
    gone = not sb.dir.exists()
    return {"removed": gone, "answer": ("Пісочницю демо видалено: тимчасові файли, черга, звіти й розмови демо "
                                        "прибрано." if gone else f"Не вдалося видалити {sb.dir}.")}


# ---------------------------------------------------------------- views / дані для сторінки
def status(sb: Sandbox) -> dict:
    backlog = sb.jload("train/backlog.json", [])
    act = {"Режим": "демо (пісочниця, без моделей ШІ)"}
    act.update(sb.jload("outbox/activity.json", {}))
    return {
        "engine": "демо-пісочниця", "net": "не використовується (демо)",
        "queued": len(backlog), "running": 0, "tickets_open": 0, "tickets_closed": 0, "released": False,
        "heartbeat": "—", "activity": act, "archant_paused": sb.archant_paused, "is_archant": False,
        "hierarchy": None, "demo": True,
    }


def reports(sb: Sandbox) -> dict:
    d = "Демо: тут буде звіт, коли роль попрацює (у демо — лише підставні дані)."
    return {
        "for_you": "Демо: від тебе нічого не треба — Данте сам показує, як ним користуватися. Кнопка «✖ Вийти з "
                   "демо» внизу повертає справжню панель.",
        "publicist": d, "commandant": d, "release": "Демо: реліз не публікується.", "train": d,
        "beam": d, "testers": d, "selfheal": d,
        "chumak": sb.read("outbox/chumak-report.md") or "Демо: Чумак ще не лишив звіту.",
        "kharakternyk": sb.read("outbox/kharakternyk-report.md") or "Демо: Характерник ще не лишив звіту.",
        "railway": sb.read("outbox/train-report.md") or "Демо: Залізниця ще не зробила жодного рейсу.",
    }


def monitors(sb: Sandbox) -> dict:
    a = sb.jload("outbox/activity.json", {})
    return {"agents": [
        {"name": "Керманич (демо)", "running": False, "doing": a.get("kermanych", "чекає запиту"), "age": ""},
        {"name": "Залізниця (демо)", "running": False, "doing": a.get("railway", "простій"), "age": ""},
        {"name": "Чумак (демо)", "running": False, "doing": a.get("chumak", "простій"), "age": ""},
    ]}


def models() -> dict:
    return {"models": [{"name": "підставна-модель-демо", "model": "demo/canned", "key": False, "paid": False,
                        "rest": False, "active": True, "check": "демо: моделі не викликаються", "when": ""}],
            "checking": False}


def projects(sb: Sandbox) -> dict:
    items = []
    for f in sorted(sb.p("projects").glob("*")):
        if not f.is_dir():
            continue
        cp = sb.jload(f"relay/{f.name}/checkpoint.json", {})
        st = f"{cp.get('status', 'нове')} · кроків {len(cp.get('done', {}))}" if cp else "нове"
        items.append({"id": f.name, "status": st, "files": sorted(x.name for x in f.iterdir() if x.is_file())[:8]})
    return {"items": items, "holders": {}, "conflicts": [], "source": "пісочниця демо (тимчасова тека)"}


# ---------------------------------------------------------------- actions / дії
def train(sb: Sandbox, text: str) -> str:
    text = (text or "").strip()
    if not text:
        return "Порожня задача — нічого не ставлю в чергу."
    backlog = sb.jload("train/backlog.json", [])
    backlog.append({"id": PROJECT, "text": text[:2000], "ts": time.strftime("%H:%M:%S")})
    sb.jsave("train/backlog.json", backlog)
    sb.activity("railway", "задача в черзі")
    return (f"Поставив у чергу Залізниці задачу «{PROJECT}» (у черзі: {len(backlog)}). "
            "Залізниця візьме її сама.\n" + NOTE)


def engine(sb: Sandbox) -> dict:
    """EN: the Railway takes the first queued task: the canned 'model' code and test go to the sandbox project
       and the test REALLY runs there. UA: Залізниця бере першу задачу з черги: підставний «код моделі» й тест
       лягають у проєкт пісочниці, і тест СПРАВДІ запускається там."""
    backlog = sb.jload("train/backlog.json", [])
    if not backlog:
        return {"ok": False, "answer": "Черга порожня: спершу натисни «🚂 Залізниці»."}
    task = backlog.pop(0)
    proj = sb.p(f"projects/{task.get('id') or PROJECT}")
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "TASK.md").write_text(task.get("text", "") + "\n", encoding="utf-8")
    (proj / "solution.py").write_text(CANNED_CODE, encoding="utf-8")
    (proj / "test_solution.py").write_text(CANNED_TEST, encoding="utf-8")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    try:
        r = subprocess.run([sys.executable, "-m", "unittest", "-v"], cwd=str(proj), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=90, env=env)
        out, ok = (r.stdout or "") + (r.stderr or ""), r.returncode == 0
    except (OSError, subprocess.TimeoutExpired) as e:
        out, ok = f"Не вдалося запустити тест: {e}", False
    sb.tests_ok = ok
    sb.jsave("train/backlog.json", backlog)
    sb.jsave(f"relay/{proj.name}/checkpoint.json",
             {"status": "готово" if ok else "тести впали", "done": {"код": True, "тести": ok}})
    tail = "\n".join(out.strip().splitlines()[-12:])
    sb.write("outbox/train-report.md",
             f"# Рейс Залізниці (демо): {proj.name}\n\n"
             f"Задача: {task.get('text', '')[:300]}\n\n"
             f"Результат тестів: {'✅ пройдено' if ok else '❌ не пройдено'}\n\n```\n{tail}\n```\n\n"
             "Код написала підставна «модель» демо; тест запущено справді, у тимчасовій теці.\n")
    sb.activity("railway", "рейс завершено: " + ("тести пройдено" if ok else "тести впали"))
    return {"ok": ok, "answer": f"Залізниця виконала «{proj.name}»: " + ("тести пройдено ✅" if ok else
                                                                         "тести не пройшли ❌"), "output": tail}


def upload(sb: Sandbox, name: str, data: str) -> str:
    safe = re.sub(r"\.{2,}", "_", re.sub(r"[^A-Za-z0-9._-]", "_", name or "file"))[:80].lstrip(".") or "file"
    try:
        raw = base64.b64decode((data or "").split(",")[-1])
    except (ValueError, TypeError):
        return "Не вдалося прочитати файл."
    if len(raw) > MAX_UPLOAD:
        return f"У демо файл до {MAX_UPLOAD // (1024 * 1024)} МБ."
    dest = sb.p("inbox/files") / (time.strftime("%Y%m%d-%H%M%S-") + safe)
    dest.write_bytes(raw)
    note = f"Збережено в пісочниці демо: inbox/files/{dest.name}"
    low = safe.lower()
    if low.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")):
        note += "\n\n👁️ Зір: у демо модель зору не викликається."
    else:
        note += "\n\nПерші рядки:\n" + raw.decode("utf-8", "replace")[:1500]
    return note


def role_run(sb: Sandbox, key: str, title: str, data: dict) -> str:
    project = str((data or {}).get("project", "")).strip()[:80]
    about = str((data or {}).get("about", "")).strip()[:3000]
    if project and not re.fullmatch(r"[\w .-]+", project) or ".." in project:
        return "Не запускаю: назва проєкту — лише літери, цифри, пробіл, крапка, дефіс."
    sb.write(f"outbox/{key}-report.md", role_report_text(title, project or "Данте", about, sb.tests_ok))
    sb.activity(key, "звіт готовий")
    return f"Почав і вже зібрав звіт для «{project or 'Данте'}» (демо: підставні дані, без моделей)."


# ---------------------------------------------------------------- router / маршрутизатор
_ROLE = re.compile(r"^/api/role/([a-z_]{1,30})/(history|report|ask|run)$")


def handle(method: str, path: str, data: dict, sid: str, roles: dict) -> tuple[int, dict]:
    """EN: answer one request of a demo tab. Never falls back to the real handlers.
    UA: відповісти на запит демо-вкладки. Ніколи не передає справжнім обробникам."""
    route = path.split("?", 1)[0]
    if route == "/api/demo/cleanup" and method == "POST":
        return 200, cleanup(sid)
    sb = get(sid)
    if sb is None:
        return 410, {"error": "Демо-сесія завершена або не існує.", "answer": "Демо завершено."}
    data = data if isinstance(data, dict) else {}
    m = _ROLE.match(route)
    if method == "GET":
        if route == "/api/status":
            return 200, status(sb)
        if route == "/api/reports":
            return 200, reports(sb)
        if route == "/api/tickets":
            return 200, {"items": []}
        if route == "/api/monitors":
            return 200, monitors(sb)
        if route == "/api/models":
            return 200, models()
        if route == "/api/projects":
            return 200, projects(sb)
        if route == "/api/publicist/history":
            return 200, {"items": sb.hist("publicist")}
        if m and m.group(1) in roles and m.group(2) == "history":
            return 200, {"items": sb.hist(m.group(1))}
        if m and m.group(1) in roles and m.group(2) == "report":
            title = roles[m.group(1)]["title"]
            return 200, {"text": sb.read(f"outbox/{m.group(1)}-report.md") or f"Демо: {title} ще не лишив звіту.",
                         "running": False}
        if route == "/api/demo/info":
            return 200, {"sid_ok": True, "age_s": int(time.time() - sb.created)}
        return 404, {"error": "у демо такого немає"}
    if method != "POST":
        return 405, {"error": "метод"}
    msg = str(data.get("msg", "")).strip()
    if route == "/api/ask":
        sb.activity("kermanych", "відповів (підставна відповідь)")
        return 200, {"answer": kermanych_answer(msg)}
    if route == "/api/train":
        return 200, {"answer": train(sb, str(data.get("text", "")))}
    if route == "/api/demo/engine":
        return 200, engine(sb)
    if route == "/api/upload":
        return 200, {"note": upload(sb, str(data.get("name", "")), str(data.get("data", "")))}
    if route == "/api/publicist/ask":
        if not msg:
            return 200, {"answer": "Напиши питання."}
        ans = "Публіцист: у демо я лише показую, де буде відповідь з доказами.\n" + NOTE
        sb.hist_add("publicist", "user", msg)
        sb.hist_add("publicist", "assistant", ans)
        return 200, {"answer": ans}
    if route == "/api/models/check":
        return 200, {"answer": "Демо: перевірка моделей не виконується — у мережу нічого не йде."}
    if route == "/api/models/add":
        return 200, {"answer": "Демо: моделі не додаються, ключі не зберігаються (поле ключа очищено)."}
    if route == "/api/archant":
        sb.archant_paused = bool(data.get("paused", False))
        return 200, {"paused": sb.archant_paused, "note": "демо: справжній перемикач не змінено"}
    if m and m.group(1) in roles and m.group(2) == "ask":
        title = roles[m.group(1)]["title"]
        if not msg:
            return 200, {"answer": roles[m.group(1)].get("hello", "Напиши питання.")}
        ans = role_answer(title, msg)
        sb.hist_add(m.group(1), "user", msg)
        sb.hist_add(m.group(1), "assistant", ans)
        sb.activity(m.group(1), "відповів у розмові")
        return 200, {"answer": ans}
    if m and m.group(1) in roles and m.group(2) == "run":
        return 200, {"answer": role_run(sb, m.group(1), roles[m.group(1)]["title"], data)}
    return 404, {"error": "у демо такого немає"}
