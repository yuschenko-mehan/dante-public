"""
webform.py — DANTE's single friendly web dashboard (Win11): chat + status + reports + file drop.
webform.py — єдиний дружній веб-дашборд Данте (Win11): чат + стан + звіти + закидання файлів.

EN: ONE local page (127.0.0.1, token in C:\\DANTE\\web-token.txt, own origin only). Talk to Kermanych, see live status, Master tickets,
    Publicist, Commandant, Release, training, "what we need from you", and DROP A FILE: images are
    described by the vision model (reader-with-eyes), text files show their first lines.
UA: ОДНА локальна сторінка (127.0.0.1, токен у C:\\DANTE\\web-token.txt, лише власне джерело). Розмова з Керманичем, стан, квитки Майстра,
    Публіцист, Комендант, Реліз, навчання, «що від тебе треба», і ЗАКИДАННЯ ФАЙЛУ: зображення
    описує модель зору (читач-з-очима), текстові — показують перші рядки.

Port auto-fallback (47951..47955) so a stuck port never blocks the dashboard; the chosen port is
written to outbox/web-port.txt for the launcher. / Автофолбек порту; обраний порт — у web-port.txt.

Safety: local only; never money/passwords/email/deletion. / Локально; ніколи гроші/паролі/пошта/видалення.
"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from dante.paths import ROOT

HOST = "127.0.0.1"
PORTS = [48100, 48101, 48102, 48103, 48104, 48105, 48106, 48107, 48108, 48109]  # EN: 47951+48080 held by stuck zombie pythonw; fresh range / UA: 47951 і 48080 тримають залиплі процеси — беремо чистий діапазон
D = ROOT
INBOX, OUTBOX, FIXES = D / "inbox", D / "outbox", D / "master" / "fixes"
UPLOAD_DIR = INBOX / "files"
REPO_URL = "https://github.com/yuschenko-mehan/dante-public"
MAX_UPLOAD = 12 * 1024 * 1024

# ---------------------------------------------------------------- request guard (audit 18.12)
# EN: before 19.12 ANY website open in the author's browser could POST here (no token, no Origin check):
#     a hidden form could add a "model" with base_url of the attacker and key_env=GROQ_API_KEY, and the
#     model check then sent the Groq key there. Now: (1) Host must be 127.0.0.1/localhost (DNS rebinding),
#     (2) a browser Origin must be this page (or the «Писар» extension on /api/pisar/*),
#     (3) every POST and every /api/pisar/* call needs the token from C:\DANTE\web-token.txt
#     (the page itself gets it in <meta name="dante-token">; other sites cannot read the page).
# UA: до 19.12 БУДЬ-ЯКИЙ сайт у браузері автора міг слати сюди POST (без токена й перевірки джерела):
#     прихована форма могла додати «модель» з адресою зловмисника і key_env=GROQ_API_KEY, а перевірка
#     моделі відсилала туди ключ Groq. Тепер: (1) Host лише 127.0.0.1/localhost (захист від DNS rebinding),
#     (2) Origin браузера — лише ця сторінка (або розширення «Писар» на /api/pisar/*),
#     (3) кожен POST і кожен /api/pisar/* — з токеном з C:\DANTE\web-token.txt
#     (сторінка отримує його в <meta name="dante-token">; чужі сайти прочитати сторінку не можуть).
TOKEN_FILE = D / "web-token.txt"
TOKEN_HEADER = "X-Dante-Token"
_TOKEN = {"v": ""}


def load_or_make_token(path: Path | None = None) -> str:
    """EN: read the web token (>= 24 chars) or make and save a new one. / UA: прочитати токен або створити."""
    import secrets
    path = Path(path) if path else TOKEN_FILE
    try:
        t = path.read_text(encoding="utf-8").strip()
        if len(t) >= 24:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(32)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(t + "\n", encoding="utf-8")
    except OSError:
        pass  # EN: token still works for this run / UA: токен працює хоча б у цьому запуску
    return t


def read_token(path: Path | None = None) -> str:
    """EN: for local tools (testers): the saved token or "". / UA: для локальних інструментів: токен або ""."""
    try:
        return (Path(path) if path else TOKEN_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _own_origins(port: int) -> set[str]:
    return {f"http://127.0.0.1:{port}", f"http://localhost:{port}", f"http://[::1]:{port}"}


def request_allowed(method: str, path: str, headers, token: str, port: int) -> tuple[bool, str]:
    """EN: decide if a request may run. Returns (ok, reason). Pure: easy to test.
    UA: вирішити, чи можна виконати запит. Повертає (так/ні, причина). Без побічних дій — легко тестувати."""
    import hmac
    get = (lambda k: (headers.get(k) or "").strip())
    host = get("Host").lower()
    own_hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
    if host not in own_hosts:
        return False, "bad host"
    route = path.split("?", 1)[0]
    pisar = route.startswith("/api/pisar/")
    origin = get("Origin")
    extension = origin.startswith("chrome-extension://")
    if origin and origin not in _own_origins(port) and not (extension and pisar):
        return False, "foreign origin"
    given = get(TOKEN_HEADER)
    good = bool(token) and bool(given) and hmac.compare_digest(given.encode(), token.encode())
    if good:
        return True, "token"
    if method == "GET" and not pisar:
        # EN: read-only pages and status: other sites cannot read the answer (no CORS, Host checked).
        # UA: лише читання: чужі сайти відповідь не прочитають (без CORS, Host перевірено).
        return True, "read-only"
    if pisar and extension:
        # EN: old «Писар» (before 0.1.6) sends no token; a browser never lets a website fake this Origin.
        # UA: старий «Писар» (до 0.1.6) без токена; сайт не може підробити такий Origin у браузері.
        return True, "pisar extension"
    return False, "no token"




def _read(p: Path, limit: int = 4000) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")[-limit:]
    except Exception:
        return ""


def _head(p: Path, limit: int = 40000) -> str:
    """EN: the START of a file (the summary is on top). / UA: ПОЧАТОК файлу (підсумок зверху)."""
    try:
        return p.read_text(encoding="utf-8", errors="replace")[:limit]
    except Exception:
        return ""


def _first(paths, limit=4000) -> str:
    for p in paths:
        t = _read(p, limit)
        if t.strip():
            return t
    return ""


def _count(folder: Path, suffix: str) -> int:
    try:
        return sum(1 for _ in folder.glob(f"*{suffix}"))
    except Exception:
        return 0


def _age(path: Path) -> str:
    try:
        secs = time.time() - path.stat().st_mtime
    except Exception:
        return "—"
    if secs < 90:
        return f"{int(secs)} с тому"
    if secs < 5400:
        return f"{int(secs // 60)} хв тому"
    return f"{int(secs // 3600)} год тому"


def _archant_paused() -> bool:
    # EN: is this node withholding resources from the Archant? / UA: чи вузол на паузі підтримки Арханта?
    try:
        from dante import archant
        return archant.paused()
    except Exception:
        return False


def status_data() -> dict:
    hb = OUTBOX / "pult.heartbeat"
    try:
        alive = (time.time() - hb.stat().st_mtime) < 180
    except Exception:
        alive = False
    tr = sorted(OUTBOX.glob("zz-train-*.txt"), key=lambda x: x.stat().st_mtime) if OUTBOX.exists() else []
    activity = {
        "Навчання": _age(tr[-1]) if tr else "—",
        "Публіцист": _age(OUTBOX / "publicist-report.md") if (OUTBOX / "publicist-report.md").exists() else "—",
        "Комендант": _age(OUTBOX / "commandant-report.md") if (OUTBOX / "commandant-report.md").exists() else "—",
        "Майстер": _age(FIXES.parent / "seen.json") if (FIXES.parent / "seen.json").exists() else "—",
        "Keepalive": _age(OUTBOX / "keepalive.log") if (OUTBOX / "keepalive.log").exists() else "—",
    }
    return {
        "engine": "живий" if alive else "мовчить",
        "net": (_read(OUTBOX / "net.status", 40).strip() or "?"),
        "queued": _count(INBOX, ".json"),
        "running": _count(OUTBOX, ".running"),
        "tickets_open": _count(FIXES, ".md"),
        "tickets_closed": _count(FIXES / "closed", ".md"),
        "released": (OUTBOX / "release-published.flag").exists(),
        "heartbeat": _age(hb),
        "activity": activity,
        "archant_paused": _archant_paused(),
        # EN: this node IS the Archant — no "pause support" button here (only ants have it).
        # UA: цей вузол І Є архант — кнопки «призупинити підтримку» тут немає (вона лише в мурах).
        "is_archant": (D / "is-archant.flag").exists(),
        "hierarchy": _hierarchy(),
    }


def _hierarchy() -> dict:
    """EN: who is who: this node's role and which Archant it supports (C:\\DANTE\\archant.json on an ant).
       UA: хто є хто: роль вузла і якого Арханта він підтримує (C:\\DANTE\\archant.json на мурасі)."""
    role = "архант" if (D / "is-archant.flag").exists() else "мураха"
    cfg = {}
    try:
        cfg = json.loads((D / "archant.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    link = False
    if cfg.get("url"):
        try:
            import urllib.request
            urllib.request.urlopen(cfg["url"].rstrip("/") + "/api/status", timeout=4)
            link = True
        except Exception:
            link = False
    return {"role": role, "node": os.environ.get("COMPUTERNAME", "?"), "archant": cfg.get("name", ""),
            "archant_url": cfg.get("url", ""), "link": link}


DEFAULT_FOR_YOU = (
    "• Коли зручно — перезавантаж ПК: один залиплий старий процес тримає порт 48080 і не вбивається "
    "без прав адміна. Поки що це не заважає — веб працює на чистому порту (див. адресу у вікні).\n"
    "• Флешку з ключами на робочий ПК — для хмарних моделей на ноуті (Князь).\n"
    f"• Запустити {D / 'INSTALL-DANTE-SELFHEAL.cmd'} від адміністратора — закріпити самолікування.\n"
    "• Відновити повний набір bench\\tasks (зараз міряється лише 1 задача 'add').\n"
    "• Підтвердити, якщо потрібні платні моделі (MiniMax та ін.) — вони вимкнені за замовчуванням."
)


def _age_s(p) -> float | None:
    # EN: seconds since a file last changed (None if missing). / UA: скільки секунд тому змінювався файл.
    try:
        return time.time() - Path(p).stat().st_mtime
    except Exception:
        return None


def _fmt_age(sec) -> str:
    if sec is None:
        return ""
    sec = int(sec)
    if sec < 90:
        return f"{sec} с тому"
    if sec < 5400:
        return f"{sec // 60} хв тому"
    if sec < 172800:
        return f"{sec // 3600} год тому"
    return f"{sec // 86400} дн тому"


ACT = OUTBOX / "activity"   # EN: agents' self-reports / UA: самозвіти агентів


def report_activity(key: str, text: str) -> None:
    """EN: an agent says what it is doing right now (shown live in the monitors).
       UA: агент повідомляє, чим зайнятий зараз (видно в моніторах наживо)."""
    try:
        ACT.mkdir(parents=True, exist_ok=True)
        (ACT / f"{key}.txt").write_text(text[:200], encoding="utf-8")
    except Exception:
        pass


def _scan_files() -> list[tuple[str, str, float]]:
    # EN: one cheap listing per request (name, folder, mtime). / UA: один дешевий перелік файлів на запит.
    import os
    files = []
    for base in (OUTBOX, ACT, D / "evidence", D / "master", D / "dante", D / "projects"):
        try:
            with os.scandir(base) as it:
                for e in it:
                    if e.is_file():
                        files.append((e.name.lower(), base.name.lower(), e.stat().st_mtime))
        except Exception:
            pass
    return files


def _newest_age(files, patterns) -> float | None:
    import fnmatch
    best = None
    for name, folder, mt in files:
        for pat in patterns:
            pat = pat.lower()
            fold, _, fpat = pat.rpartition("/")
            if (not fold or fold == folder) and fnmatch.fnmatch(name, fpat):
                best = mt if best is None or mt > best else best
    return None if best is None else time.time() - best


# EN: every role of the DANTE team: key, name, signal-file patterns, "fresh" window (s), what it does.
# UA: кожна роль команди ДАНТЕ: ключ, назва, шаблони сигнальних файлів, вікно «свіжості» (с), що робить.
ROLES = [
    ("critic",     "Критик (панель 3 суддів)",      ["*critic*", "*krytyk*", "*review*"],        7200,  "судить якість, гейт тестів"),
    ("kermanych",  "Керманич (розмова з тобою)",     ["activity/kermanych.txt", "kermanych*"],    3600,  "чекає твого питання"),
    ("planner",    "Планувальник / нарада",          ["*plan*", "*council*", "*narada*"],         7200,  "розкладає задачі на кроки"),
    ("railway",    "Залізниця (потяг + естафета)",   ["activity/railway.txt", "train-report.md"], 7200,  "везе задачі бэклогу"),
    ("writer",     "Писар (вебчати через CDP)",       ["*writer*", "*pysar*", "*scribe*", "*cdp*"], 7200, "пише у вебчати ШІ"),
    ("vision",     "Читач / Зір",                    ["activity/vision.txt", "*vision*", "*eye*"], 7200,  "читає екран і картинки"),
    ("scout",      "Розвідник моделей",              ["models.json", "*model*watch*", "*scout*"],  90000, "шукає нові безкоштовні моделі"),
    ("training",   "Навчання",                       ["zz-train-*.txt"],                          2400,  "прогін на задачах бенчу"),
    ("testers",    "Тестувальники (3 ШІ)",           ["testers-report.md"],                       4000,  "тикають веб, ловлять брак"),
    ("publicist",  "Публіцист / Комендант",          ["publicist-report.md", "commandant-report.md"], 90000, "звіти й чистка (щодня)"),
    ("chumak",     "Чумак (де реалізувати проєкт)",   ["activity/chumak.txt", "chumak-report.md"], 90000, "шукає, де реалізувати проєкт, і складає план"),
    ("kharakternyk", "Характерник (розміщення, гроші, ФОП)", ["activity/kharakternyk.txt", "kharakternyk-report.md",
                                                            "kharakternyk-money.md"], 90000,
     "розміщує проєкт, супровід застосунків, облік і податки; платне — лише з твоєї згоди"),
]
# EN: roles still in the backlog (built by the railway) — shown so nothing is invisible.
# UA: ролі ще в бэклозі (будує залізниця) — показуємо, щоб нічого не було невидимим.
PLANNED = [
    ("historian",   "Архіваріус-історик",   ["history.md", "projects/historian.py"]),
    ("bench",       "Доглядач бенчу",       ["bench_keeper*"]),
    ("keyguard",    "Безпечник / сторож ключів", ["keyguard*"]),
    ("dispatch",    "Диспетчер естафети",   ["relay_dispatch*"]),
    ("editor",      "Перекладач-редактор",  ["doc_editor*"]),
    ("radist",      "Радист (звук/радіо/ультразвук для точних вимірів)", ["radist*"]),
    ("cad_trainer", "Тренер Зору на САПР (DXF/Autodesk, OpenSCAD)", ["cad_trainer*", "vision-cad-bench*"]),
    ("arduino_lab", "Arduino-лабораторія", ["arduino_lab*", "*.ino"]),
    ("scan3d",      "3D з камери (Зір + Писар)", ["scan3d*", "*.stl"]),
]


def monitors_data() -> dict:
    """EN: per-role live monitor — every agent of the team, who is active and what it's doing, by signal
       freshness + self-reports (no idle blind spots). / UA: живий монітор КОЖНОЇ ролі команди."""
    files = _scan_files()
    hb = _age_s(OUTBOX / "pult.heartbeat")
    ka = _age_s(OUTBOX / "keepalive.log")          # keepalive launches master/brigades/testers each cycle
    ka_on = ka is not None and ka < 1200
    rows = []
    try:
        pend = len(list((D / "inbox").glob("*.json")))
        runn = len(list(OUTBOX.glob("*.running")))
        pdoing = f"виконує {runn}, у черзі {pend}" if (runn or pend) else "очікує задач"
    except Exception:
        pdoing = ""
    rows.append({"key": "pult", "name": "Пульт (черга задач)", "running": (hb is not None and hb < 200), "doing": pdoing, "age": _fmt_age(hb)})
    rows.append({"key": "web", "name": "Веб-панель", "running": True, "doing": "обслуговує панель", "age": ""})
    rows.append({"key": "keepalive", "name": "Сторож (keepalive)", "running": ka_on, "doing": "тримає службу живою", "age": _fmt_age(ka)})
    rows.append({"key": "master", "name": "Майстер (діагноз)", "running": ka_on, "doing": "сканує логи, ставить діагноз", "age": _fmt_age(ka)})
    rows.append({"key": "brigades", "name": "Бригади (квитки)", "running": ka_on, "doing": "закривають квитки Майстра", "age": _fmt_age(ka)})
    for key, name, pats, fresh, doing in ROLES:
        a = _newest_age(files, pats)
        rows.append({"key": key, "name": name, "running": (a is not None and a < fresh), "doing": doing, "age": _fmt_age(a)})
    for key, name, pats in PLANNED:
        a = _newest_age(files, pats)
        draft = D / "projects" / key                 # EN: the railway builds drafts here / UA: тут чернетки залізниці
        if draft.is_dir():
            try:
                a = min((_age_s(f) for f in draft.iterdir() if f.is_file()), default=a)
            except Exception:
                pass
            doing = f"є чернетка (projects\\{key}) — чекає критика й інтегратора"
        else:
            doing = "є" if a is not None else "у бэклозі — збудує залізниця"
        rows.append({"key": key, "name": name, "running": False, "doing": doing, "age": _fmt_age(a)})
    # EN: honest notes for roles that are not wired into the engine yet. / UA: чесно — що ще не вбудовано.
    for r in rows:
        if r["key"] == "writer" and not r["running"]:
            r["doing"] = "код Писаря відновлено (tools\\writer, ChatGPT/DeepSeek/Gemini/Qwen/Mistral); працює, коли відкритий Chrome Данте (порт 9333) з твоїм входом у чати"
        if r["key"] == "training":
            r["doing"] = "прогін бенчу — поки 1 задача 'add'; новий бенч на 12 задач готовий у projects\\bench, чекає Інтегратора"
    # EN: a fresh self-report (outbox\activity\<key>.txt, < 1 h) wins: that's what the agent does NOW.
    # UA: свіжий самозвіт (outbox\activity\<key>.txt, < 1 год) — це те, чим агент зайнятий ЗАРАЗ.
    for r in rows:
        try:
            af = ACT / f"{r['key']}.txt"
            a = _age_s(af)
            if a is not None and a < 3600:
                r["doing"] = af.read_text(encoding="utf-8", errors="ignore").strip()[:110]
                r["running"] = r["running"] or a < 600
                r["age"] = _fmt_age(a)
        except Exception:
            pass
    return {"agents": rows}


def reports_data() -> dict:
    train = sorted(OUTBOX.glob("zz-train-*.txt"), key=lambda p: p.stat().st_mtime) if OUTBOX.exists() else []
    return {
        "publicist": _first([D / "proby" / "publicist" / "publicist-report.md", OUTBOX / "publicist-report.md"])
                     or "Публіцист ще не лишив звіту.",
        "commandant": _first([OUTBOX / "commandant-report.md", D / "proby" / "commandant-report.md"])
                      or "Комендант ще не лишив звіту.",
        "release": (f"Опубліковано: {REPO_URL}\n" + _read(OUTBOX / "release-autopilot.log", 600))
                   if (OUTBOX / "release-published.flag").exists() else "Реліз ще не публікувався автопілотом.",
        "train": _read(train[-1], 1200) if train else "Навчання ще не лишило логів.",
        "beam": _read(OUTBOX / "dante-promin.md", 3000) or "Проміня ще немає.",
        "testers": _read(OUTBOX / "testers-report.md", 2500) or "Тестувальники ще не лишили звіту.",
        # EN/UA: Chumak, 2026-12-20 / Чумак, 20.12.2026
        "chumak": _head(OUTBOX / "chumak-report.md", 40000) or "Чумак ще не лишив звіту. Запуск: chumak.bat [проєкт].",
        # EN/UA: Kharakternyk, 2026-12-20 / Характерник, 20.12.2026
        "kharakternyk": _head(OUTBOX / "kharakternyk-report.md", 40000)
        or "Характерник ще не лишив звіту. Запуск: kharakternyk.bat [проєкт].",
        "railway": _read(OUTBOX / "train-report.md", 3500) or "Залізниця ще не зробила жодного рейсу.",
        "selfheal": "\n".join(_read(OUTBOX / "self-heal-report.md", 200000).splitlines()[-40:]) or "Самолікування ще не звітувало.",
        "for_you": _first([D / "controller" / "for-author.md", D / "controller" / "for-claude.md"]) or DEFAULT_FOR_YOU,
    }


# ---------------------------------------------------------------- models: connect + check
# EN: web "Моделі" card: list every provider, check them all, add a new free model (key typed by the author
#     into this LOCAL page goes straight to keys.txt and is never shown back). Paid models: never from web.
# UA: картка «Моделі»: усі провайдери, перевірка всіх, додати нову безкоштовну модель (ключ автор вводить
#     у ЛОКАЛЬНУ сторінку — він іде одразу в keys.txt і ніколи не показується назад). Платні — не з вебу.
MCHK = OUTBOX / "models-check.json"
_CHECKING = {"on": False}


def _mload() -> dict:
    try:
        return json.loads(MCHK.read_text(encoding="utf-8"))
    except Exception:
        return {}


def models_data() -> dict:
    from dante.config import load_settings
    from dante import railway
    chk = _mload()
    rows = []
    try:
        s = load_settings()
        act = {p.name for p in s.active_providers()}
        for p in s.providers:
            try:
                has_key = bool(p.api_key)
            except Exception:
                has_key = False
            try:
                rest = not railway.is_open(p.name)
            except Exception:
                rest = False
            c = chk.get(p.name, {})
            rows.append({"name": p.name, "model": p.model, "paid": bool(p.paid), "key": has_key,
                         "active": p.name in act, "rest": rest,
                         "check": c.get("res", "ще не перевірялась"), "ok": c.get("ok"), "when": c.get("when", "")})
    except Exception as e:
        return {"models": [], "error": str(e)[:200], "checking": _CHECKING["on"]}
    return {"models": rows, "checking": _CHECKING["on"]}


def _check_one(p, s) -> dict:
    from dante.llm import OpenAICompatibleLLM
    t = time.time()
    try:
        r = OpenAICompatibleLLM(p, s).complete("Answer with one word.", "Say: OK", max_tokens=400,
                                               timeout_s=45, retries=1)
        txt = (r.content or "").strip()
        return {"ok": bool(txt), "res": (f"✅ відповіла за {time.time()-t:.1f}с" if txt else "⚠️ порожня відповідь"),
                "when": time.strftime("%H:%M")}
    except Exception as e:
        m = str(e)
        kind = "квота/ліміт" if any(x in m for x in ("402", "429", "quota", "rate")) else type(e).__name__
        return {"ok": False, "res": f"❌ {kind}: {m[:80]}", "when": time.strftime("%H:%M")}


def check_models(only: str = "") -> str:
    """EN: background check of every free provider (or one). / UA: фонова перевірка всіх безкоштовних (чи однієї)."""
    if _CHECKING["on"]:
        return "Перевірка вже йде."
    import threading

    def run():
        _CHECKING["on"] = True
        try:
            from dante.config import load_settings
            s = load_settings()
            chk = _mload()
            for p in s.providers:
                if p.paid or (only and p.name != only):
                    continue
                report_activity("scout", f"перевіряю модель {p.name}")
                chk[p.name] = _check_one(p, s)
                try:
                    MCHK.write_text(json.dumps(chk, ensure_ascii=False, indent=1), encoding="utf-8")
                except Exception:
                    pass
            okn = sum(1 for v in chk.values() if v.get("ok"))
            report_activity("scout", f"перевірка моделей: {okn}/{len(chk)} відповідають")
        finally:
            _CHECKING["on"] = False
    threading.Thread(target=run, daemon=True).start()
    return "Перевіряю " + (only or "усі безкоштовні моделі") + " — результат з'явиться в таблиці."


def _host(url: str) -> str:
    from urllib.parse import urlparse
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def key_host_ok(key_env: str, base_url: str, providers=None) -> bool:
    """EN: may a model at base_url use the EXISTING key key_env? Only if a known provider already sends
       that key to the same host (or nobody uses that key name yet).
    UA: чи може модель на base_url брати НАЯВНИЙ ключ key_env? Лише якщо відомий постачальник уже шле
       цей ключ на ту саму адресу (або цим іменем ключа ще ніхто не користується)."""
    if providers is None:
        try:
            from dante.config import load_settings
            providers = load_settings().providers
        except Exception:
            return False   # EN: unsure -> refuse / UA: не впевнені -> ні
    hosts = {_host(getattr(p, "base_url", "")) for p in providers if getattr(p, "api_key_env", "") == key_env}
    if not hosts:
        return True
    return _host(base_url) in hosts


def add_model(d: dict) -> str:
    from dante import models_hub
    from dante.config import KEYS_FILE, MODELS_FILE
    name = str(d.get("name", "")).strip().lower()
    key_env = str(d.get("key_env", "")).strip().upper() or (re.sub(r"[^A-Z0-9]", "_", name.upper()) + "_API_KEY")
    key = str(d.get("key", "")).strip()
    needs_key = not str(d.get("base_url", "")).startswith(("http://localhost", "http://127.0.0.1"))
    entry = {"name": name, "base_url": str(d.get("base_url", "")).strip(), "model": str(d.get("model", "")).strip(),
             "key_env": key_env if needs_key else "", "needs_key": needs_key, "paid": False,
             "note": "додано з веб-панелі"}
    if needs_key and not key and not key_host_ok(key_env, entry["base_url"]):
        # EN: an existing key (e.g. GROQ_API_KEY) is never sent to a NEW host from the web: type the key itself.
        # UA: наявний ключ (напр. GROQ_API_KEY) з вебу ніколи не йде на НОВУ адресу: введіть сам ключ.
        return (f"Не додано: ключ {key_env} уже належить іншій адресі. Щоб не віддати його чужому сайту, "
                "впишіть ключ для цієї моделі в поле «ключ» або назвіть key_env інакше.")
    try:
        models_hub.upsert(MODELS_FILE, entry)
    except ValueError as e:
        return f"Не додано: {e} (назва — малі латинські літери/цифри/дефіс; адреса https://…/v1)"
    if key and needs_key:
        try:
            models_hub.set_key(KEYS_FILE, key_env, key)
        except ValueError as e:
            return f"Модель додано, але ключ не збережено: {e}"
    check_models(name)
    return f"Модель {name} додано як безкоштовну" + (f", ключ збережено в keys.txt як {key_env}" if key else "") + ". Перевіряю…"


# ---------------------------------------------------------------- publicist conversation
# EN: separate long conversation with the Publicist (25+ A4 pages of memory). The core module and the
#     evidence collector are built by the Railway (projects\publicist_chat, projects\evidence); the web only
#     loads them once their tests are green. Read-only: secrets are refused and masked by the module.
# UA: окрема довга розмова з Публіцистом (25+ сторінок А4 пам'яті). Ядро і Збирач доказів будує Залізниця
#     (projects\publicist_chat, projects\evidence); веб лише підвантажує їх, коли тести зелені. Лише читання.
PUB_HIST = OUTBOX / "publicist-chat.jsonl"


def _load_draft(key: str, mod: str):
    import importlib.util
    f = D / "projects" / key / f"{mod}.py"
    if not f.exists():
        return None
    spec = importlib.util.spec_from_file_location(mod, f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _best_complete():
    """EN: big-context free model that passed the latest check (gemini first). / UA: модель з великим контекстом."""
    from dante.config import load_settings
    from dante.llm import OpenAICompatibleLLM
    s = load_settings()
    chk = _mload()
    provs = [p for p in s.active_providers() if not p.paid]
    provs.sort(key=lambda p: (0 if "gemini" in p.name else 1, 0 if chk.get(p.name, {}).get("ok") else 1))

    def complete(system: str, user: str) -> str:
        last = ""
        for p in provs[:6]:
            try:
                r = OpenAICompatibleLLM(p, s).complete(system, user, max_tokens=4000, timeout_s=180, retries=1)
                if (r.content or "").strip():
                    return r.content.strip() + f"\n\n— модель: {p.name}"
            except Exception as e:
                last = str(e)[:120]
        return "Жодна модель зараз не відповіла: " + last
    return complete


def _publicist_chat_module():
    """EN: the built-in, tested dante.publicist_chat first; the Railway draft only if the built-in cannot load.
       UA: спершу вбудований і перевірений тестами dante.publicist_chat; чернетка Залізниці — лише якщо він не вантажиться."""
    try:
        from dante import publicist_chat
        return publicist_chat
    except Exception:
        return _load_draft("publicist_chat", "publicist_chat")


def publicist_ask(q: str) -> str:
    if not q:
        return "Напиши питання Публіцисту."
    try:
        pc = _publicist_chat_module()
    except Exception as e:
        return f"Модуль розмови ще з помилкою (будує Залізниця): {type(e).__name__}"
    if pc is None:
        return "Залізниця ще будує модуль розмови з Публіцистом (projects\\publicist_chat) — він з'явиться тут автоматично."
    ev = ""
    try:
        evm = _load_draft("evidence", "evidence")
        if evm is None:  # EN: built-in collector when the Railway draft is absent / UA: вбудований збирач
            from dante import evidence as evm
        ev = evm.collect(D, max_chars=60000)
    except Exception:
        ev = ""
    # EN: always include the real reports + an index of readable evidence files (the model asked for invented paths).
    # UA: завжди додаємо справжні звіти + перелік файлів-доказів (модель просила вигадані шляхи).
    names = ("self-heal-report.md", "train-report.md", "testers-report.md", "fleet-report.md", "publicist-report.md")
    ev = (ev or "") + "\n\n" + "\n\n".join(f"## outbox/{n}\n" + _read(OUTBOX / n, 5000) for n in names)
    ev = (f"ФАЙЛИ-ДОКАЗИ, які можна просити рядком [READ: шлях] (шляхи відносно {D}): "
          + ", ".join(f"outbox/{n}" for n in names) + ", outbox/train-status.json, outbox/evidence-pack.md, "
          "train/backlog.json, projects/<проєкт>/*.py\n\n" + ev)
    ev = ("ПРАВИЛО АВТОРА: коли питають про просування — щонайменше 20 пропозицій по всьому світу, ОБОВ'ЯЗКОВО безкоштовні для України (без внеску за подачу/публікацію/участь або з офіційним звільненням для українських авторів чи заявників — вказати яке), для кожної: куди саме, ЩО САМЕ подати, "
          "ВИМОГИ (формат і обсяг, мова, хто може подаватись, дедлайн або «перевірити», потрібні документи), ЧОМУ САМЕ ТАМ (аналіз), ризики, наступний крок; посилайся на файли-докази.\n\n") + ev
    report_activity("publicist", "розмовляє з автором")
    base = _best_complete()

    def complete(system: str, user: str) -> str:
        # EN: evidence pack goes in front of the conversation (not in front of a language rewrite).
        # UA: збірник доказів — перед розмовою (але не перед переписуванням мовою).
        if system.startswith("Перепиши"):
            return base(system, user)
        return base(system, ev[:60000] + "\n\n=== Розмова ===\n" + user)
    try:
        return pc.ask(q, complete, D, PUB_HIST, evidence_text=ev)
    except TypeError:
        return pc.ask(q, complete, D, PUB_HIST)     # EN: Railway-built API (no evidence_text) / UA: API від Залізниці


def publicist_history() -> list:
    try:
        pc = _publicist_chat_module()
        if not pc:
            return []
        loader = getattr(pc, "load", None) or getattr(pc, "load_history")
        return loader(PUB_HIST)[-60:]
    except Exception:
        return []


# ---------------------------------------------------------------- role windows (2026-12-20)
# EN: a separate window and conversation for a role (Chumak now; Kharakternyk adds one more entry). Spec:
#     docs/SPEC-2026-12-20-chumak.md §6. Same security as the dashboard: token, Origin, Host (request_allowed).
# UA: окреме вікно й розмова для ролі (зараз Чумак; Характерник додасть ще один запис). Безпека та сама,
#     що й у веб-панелі: токен, Origin, Host.
ROLE_WINDOWS = {
    "chumak": {
        "title": "Чумак", "icon": "🐂", "about": "де в Україні й у світі реалізувати проєкт і як на ньому заробити",
        "module": "dante.chumak_chat", "hist": "chumak-chat.jsonl", "report": "chumak-report.md",
        "run": "dante.chumak:report",
        "hello": ("Я Чумак: шукаю, де в Україні й у світі реалізувати проєкт, і складаю план кроків. Спитай, де "
                  "взяти грант чи кому продати, або збери новий звіт кнопкою нижче. Нічого не подаю й не оплачую."),
        "placeholder": "Питання Чумаку… (Enter — надіслати)",
    },
    # EN/UA: Kharakternyk, 2026-12-20 / Характерник, 20.12.2026
    "kharakternyk": {
        "title": "Характерник", "icon": "🗡️",
        "about": "розміщення на платформах, супровід застосунків, облік, ФОП і податки; платне — лише з твоєї згоди",
        "module": "dante.kharakternyk_chat", "hist": "kharakternyk-chat.jsonl", "report": "kharakternyk-report.md",
        "run": "dante.kharakternyk:run",
        "hello": ("Я Характерник: готую й розміщую проєкти, стежу за застосунками, веду облік, ФОП і податки. Суми "
                  "рахує код і перевіряє двічі; платне — лише з твоєї згоди; підписуєш і подаєш ти сам. Спитай про "
                  "гроші, строки чи відгуки або збери новий звіт кнопкою нижче."),
        "placeholder": "Питання Характернику… (Enter — надіслати)",
    },
}
_ROLE_RUNS: dict = {}
_ROLE_LOCK = threading.Lock()


def _role_module(key: str):
    import importlib
    return importlib.import_module(ROLE_WINDOWS[key]["module"])


def role_ask(key: str, q: str) -> str:
    cfg = ROLE_WINDOWS.get(key)
    if not cfg:
        return "Немає такого вікна."
    mod = _role_module(key)
    if not (q or "").strip():
        return mod.ask("", None, D, OUTBOX / cfg["hist"])
    ev = mod.evidence(D)
    report_activity(key, "розмовляє з автором")
    base = _best_complete()

    def complete(system: str, user: str) -> str:
        if system.startswith("Перепиши"):
            return base(system, user)
        return base(system, ev[:60000] + "\n\n=== Розмова ===\n" + user)
    return mod.ask(q, complete, D, OUTBOX / cfg["hist"])


def role_history(key: str) -> list:
    cfg = ROLE_WINDOWS.get(key)
    if not cfg:
        return []
    try:
        return _role_module(key).load(OUTBOX / cfg["hist"])[-60:]
    except Exception:
        return []


def role_report(key: str) -> str:
    cfg = ROLE_WINDOWS.get(key)
    if not cfg:
        return ""
    return _head(OUTBOX / cfg["report"], 40000) or f"{cfg['title']} ще не лишив звіту."


def role_running(key: str) -> bool:
    t = _ROLE_RUNS.get(key)
    return bool(t and t.is_alive())


def role_run(key: str, data: dict) -> str:
    """EN: start the role's report in the background; a second press while it runs only says so.
       UA: запустити звіт ролі у фоні; повторне натискання, поки він іде, лише про це каже."""
    cfg = ROLE_WINDOWS.get(key)
    if not cfg:
        return "Немає такого вікна."
    project = str((data or {}).get("project", "")).strip()[:80]
    about = str((data or {}).get("about", "")).strip()[:3000]
    if project and not re.fullmatch(r"[\w .-]+", project) or ".." in project:
        return "Не запускаю: назва проєкту — лише літери, цифри, пробіл, крапка, дефіс, як тека в projects кореня Данте."
    with _ROLE_LOCK:
        if role_running(key):
            return f"Уже збираю звіт {cfg['title']}а; коли закінчу, він з'явиться у вікні."
        import importlib
        mod_name, fn_name = cfg["run"].split(":")

        def work():
            try:
                report_activity(key, "збирає звіт" + (f" для {project}" if project else ""))
                getattr(importlib.import_module(mod_name), fn_name)(project=project, about=about)
            except Exception as e:
                report_activity(key, f"звіт не вийшов: {type(e).__name__}")
            else:
                report_activity(key, "звіт готовий")
        t = threading.Thread(target=work, daemon=True)
        _ROLE_RUNS[key] = t
        t.start()
    return (f"Почав збирати звіт для «{project or 'Данте'}». Це довго, бо працюють безкоштовні моделі; "
            "звіт з'явиться в цьому вікні.")


def projects_data() -> dict:
    """EN: projects window — registry built by the Railway (projects\\projects), real-data fallback until then.
       UA: вікно проєктів — реєстр будує Залізниця; до того показуємо реальні дані з тек і контрольних точок."""
    try:
        pr = _load_draft("projects", "projects_registry")
    except Exception:
        pr = None
    if pr is not None:
        try:
            items = pr.scan(D / "projects", D / "relay", D / "train" / "backlog.json")
            # EN: self-heal fix_* drafts are not projects — show them as one counter. / UA: fix_* — лише лічильник.
            fixes = [i for i in items if str(i.get("id", "")).startswith("fix_")]
            items = [i for i in items if i not in fixes]
            if fixes:
                items.append({"id": f"самолікування: {len(fixes)} чернеток-виправлень", "status": "див. картку 🩺", "files": []})
            return {"items": items, "holders": pr.holders(D / "train" / "roles-registry.json"),
                    "conflicts": pr.conflicts(items), "source": "реєстр (Залізниця)"}
        except Exception as e:
            pass
    items = []
    for f in sorted((D / "projects").glob("*")) if (D / "projects").exists() else []:
        if not f.is_dir():
            continue
        st = "невідомо"
        try:
            cp = json.loads((D / "relay" / f.name / "checkpoint.json").read_text(encoding="utf-8"))
            st = f"{cp.get('status')} · кроків {len(cp.get('done', {}))}"
        except Exception:
            pass
        items.append({"id": f.name, "status": st, "files": [x.name for x in f.iterdir() if x.is_file()][:8]})
    return {"items": items, "holders": {}, "conflicts": [], "source": "теки projects (реєстр ще будує Залізниця)"}


def tickets_list(n=14):
    try:
        return [p.name for p in sorted(FIXES.glob("*.md"))[-n:]]
    except Exception:
        return []


def ask_kermanych(msg: str) -> str:
    report_activity("kermanych", "думає над: " + msg[:70])
    try:
        from dante.kermanych import solve
        ans = solve(msg) or "(порожня відповідь)"
        report_activity("kermanych", "відповів на: " + msg[:60])
        return ans
    except Exception as e:
        report_activity("kermanych", "помилка: " + str(e)[:80])
        return f"Керманич недоступний / unavailable: {e}"


def save_upload(name: str, data: str) -> str:
    """EN: save a dropped file; image -> vision describe, text -> first lines. / UA: зберегти файл; зобр.->зір, текст->рядки."""
    safe = (re.sub(r"[^A-Za-z0-9._-]", "_", name or "file")[:80]) or "file"
    raw = base64.b64decode((data or "").split(",")[-1])
    if len(raw) > MAX_UPLOAD:
        return f"Файл завеликий (> {MAX_UPLOAD // (1024*1024)} МБ)."
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / (time.strftime("%Y%m%d-%H%M%S-") + safe)
    dest.write_bytes(raw)
    note = f"Збережено: {dest}"
    low = safe.lower()
    if low.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")):
        try:  # EN: reader-with-eyes / UA: читач-з-очима
            from dante.vision import look
            report_activity("vision", "дивиться на: " + dest.name)
            note += "\n\n👁️ Зір:\n" + look(str(dest), "Опиши стисло, що на зображенні; якщо є текст — наведи його.")
        except Exception as e:
            note += f"\n(зір недоступний: {e})"
    elif low.endswith((".txt", ".md", ".py", ".json", ".csv", ".html", ".toml", ".cfg", ".ini", ".log", ".yaml", ".yml")):
        try:
            note += "\n\nПерші рядки:\n" + dest.read_text(encoding="utf-8", errors="replace")[:1500]
        except Exception:
            pass
    return note


# EN/UA: demo mode (docs/DEMO.md) / демо-режим
from dante.demo_js import FETCH_JS, DEMO_JS  # noqa: E402

PAGE = r"""<!doctype html><html lang="uk"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="dante-token" content="__DANTE_TOKEN__"><title>Данте</title><style>
:root{--bg:#f3f3f3;--card:#fff;--ink:#1b1b1b;--sub:#5b5b5b;--accent:#0067c0;--line:#e5e5e5;--me:#d8ecff;--ok:#0f7b0f;--warn:#b10e1c}
@media(prefers-color-scheme:dark){:root{--bg:#1f1f1f;--card:#2b2b2b;--ink:#f3f3f3;--sub:#b5b5b5;--accent:#4cc2ff;--line:#3a3a3a;--me:#1f3a52;--ok:#6ccb5f;--warn:#ff99a4}}
*{box-sizing:border-box}body{margin:0;font-family:'Segoe UI Variable','Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--ink)}
.wrap{max-width:1000px;margin:0 auto;padding:16px}h1{font-size:22px;font-weight:650;margin:2px 0}.sub{color:var(--sub);font-size:13px;margin:0 0 12px}
.bar{display:flex;gap:8px;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 12px;font-size:13px}
.pill{padding:3px 11px;border-radius:999px;border:1px solid var(--line)}.pill.ok{color:var(--ok)}.pill.warn{color:var(--warn)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}@media(max-width:720px){.grid{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}.card.full{grid-column:1/-1}
.card h3{margin:0 0 8px;font-size:15px}.md{font-size:13px;max-height:420px;overflow:auto}.md table{border-collapse:collapse;width:100%;margin:6px 0}.md th,.md td{border:1px solid var(--line);padding:4px 6px;vertical-align:top;text-align:left}.md h1,.md h2,.md h3{font-size:14px;margin:8px 0 4px}.md pre{background:rgba(127,127,127,.12);padding:6px;border-radius:6px}.mt td,.mt th{font-size:12px}
.card pre{white-space:pre-wrap;font:inherit;font-size:13px;margin:0;max-height:240px;overflow:auto}
.chat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin-top:12px;min-height:150px;max-height:300px;overflow:auto}
.msg{margin:8px 0;padding:10px 12px;border-radius:12px;white-space:pre-wrap;line-height:1.4}.msg.me{background:var(--me);margin-left:48px}.msg.d{border:1px solid var(--line);margin-right:48px}
.row{display:flex;gap:8px;margin-top:8px}textarea{flex:1;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink);resize:vertical;min-height:52px}
button{font:inherit;font-weight:600;padding:10px 18px;border:0;border-radius:12px;background:var(--accent);color:#fff;cursor:pointer}
#drop{border:2px dashed var(--line);border-radius:14px;padding:14px;text-align:center;color:var(--sub);margin-top:12px;cursor:pointer}#drop.hot{border-color:var(--accent);color:var(--accent)}
a{color:var(--accent)}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--ok);margin-right:5px;animation:pulse 1.6s infinite}.dot.off{background:var(--warn);animation:none}
@keyframes pulse{0%{opacity:1}50%{opacity:.25}100%{opacity:1}}
.act{display:flex;gap:14px;flex-wrap:wrap}.act span{font-size:13px}
.arch{background:#8a6d00}.arch.paused{background:var(--warn)}
.mon{display:flex;flex-direction:column;gap:6px}.monrow{font-size:13px;display:flex;align-items:center;gap:8px}
.monrow .dot{animation:none;flex:0 0 auto}.dot.on{background:#2ea043}.dot.off{background:#6e7681}
.demo-btn{background:#7a3db8;padding:6px 14px;font-size:13px;vertical-align:middle}
.demo-hl{outline:3px solid #ff8c00!important;outline-offset:3px;box-shadow:0 0 0 7px rgba(255,140,0,.28)!important;border-radius:10px;transition:outline .2s}
#demo-panel{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);width:min(760px,96vw);z-index:9999;background:var(--card);color:var(--ink);border:2px solid #7a3db8;border-radius:16px;padding:10px 14px;box-shadow:0 8px 30px rgba(0,0,0,.25)}
#demo-panel .row{margin-top:8px;flex-wrap:wrap}#demo-panel button{padding:7px 12px;font-size:13px}#demo-exit{background:var(--warn)}
#demo-cap{font-size:14px;line-height:1.4}#demo-cap b{color:#7a3db8}#demo-res{font-size:12px;color:var(--sub);margin-top:4px}
body.demo-on .wrap{padding-bottom:170px}
</style></head><body data-page="main"><div class="wrap">
<h1>Данте <button id="demo-start" class="demo-btn" onclick="demoStart()" title="Данте сам покаже, як ним користуватися: покроково, у пісочниці">🎬 Демо</button></h1><p class="sub">Дружній пульт · локально · пиши запит (Enter) або кинь файл</p>
<div class="bar" id="bar">завантаження…</div>
<div class="row" id="archrow" style="margin-top:10px"><button id="arch" class="arch" onclick="toggleArchant()">…</button><span class="sub" id="archinfo" style="align-self:center"></span></div>
<div class="sub" id="hier" style="margin-top:6px"></div>
<div class="chat" id="chat"></div>
<div class="row"><textarea id="in" placeholder="Напиши Данте… (Enter — надіслати)"></textarea><button id="btn-send" onclick="send()">Надіслати</button><button id="btn-railway" onclick="toRailway()" title="Віддати задачу на код Залізниці (хмарні ШІ + додаткові потяги)">🚂 Залізниці</button></div>
<div id="drop">📎 Кинь сюди файл (зображення — опише зором; текст — покаже вміст) або клікни</div>
<input type="file" id="file" style="display:none">
<div class="grid">
  <div class="card full"><h3>🖥 Монітори агентів</h3><div class="mon" id="monitors">…</div></div>
  <div class="card full"><h3>🧠 Моделі ШІ (підключення і перевірка)</h3><div id="models">…</div>
   <div class="row" style="margin-top:8px"><button id="btn-models-check" onclick="chkModels()">Перевірити всі</button><span class="sub" id="mstate"></span></div>
   <details style="margin-top:8px"><summary>➕ Підключити нову безкоштовну модель</summary>
   <div class="row" style="flex-wrap:wrap;gap:6px;margin-top:6px"><input id="m_name" placeholder="назва (напр. mistral-free)"><input id="m_url" placeholder="адреса API (https://…/v1)" size="34"><input id="m_model" placeholder="модель (id)"><input id="m_key" type="password" placeholder="ключ (лише ти вводиш)" autocomplete="off"><button id="btn-model-add" onclick="addModel()">Додати і перевірити</button></div>
   <p class="sub">Ключ іде одразу в keys.txt і назад не показується. Платні моделі тут не вмикаються — лише з твого окремого дозволу.</p></details></div>
  <div class="card full"><h3>⚡ Активність</h3><div class="act" id="activity">…</div></div>
  <div class="card full"><h3>📌 Що від тебе треба</h3><div class="md" id="for_you">…</div></div>
  <div class="card full"><h3>🩺 Самолікування (що зламалось → що Данте зробив → результат)</h3><div class="md" id="selfheal">…</div></div>
  <div class="card full"><h3>📁 Вікно проєктів</h3><div class="md" id="projects">…</div></div>
  <div class="card full"><h3>💬 Розмова з Публіцистом (окремо, довга пам'ять, з доказами)</h3><div class="chat md" id="pchat" style="max-height:520px"></div>
   <div class="row"><textarea id="pin" placeholder="Питання Публіцисту… (Enter — надіслати). Він читає все, крім секретів, і показує файли-докази."></textarea><button id="btn-psend" onclick="psend()">Спитати</button></div></div>
  <div class="card full"><h3>📣 Публіцист</h3><div class="md" id="publicist">…</div></div>
  <div class="card full"><h3>🐂 Чумак (де реалізувати проєкт і як заробити) · <a href="/role/chumak" target="_blank" rel="noopener">відкрити вікно й розмову</a></h3><div class="md" id="chumak">…</div></div>
  <div class="card full"><h3>🗡️ Характерник (розміщення, гроші, ФОП, податки) · <a href="/role/kharakternyk" target="_blank" rel="noopener">відкрити вікно й розмову</a></h3><div class="md" id="kharakternyk">…</div></div>
  <div class="card"><h3>🛡️ Комендант</h3><div class="md" id="commandant">…</div></div>
  <div class="card"><h3>🚀 Реліз</h3><div class="md" id="release">…</div></div>
  <div class="card full"><h3>🎓 Навчання</h3><div class="md" id="train">…</div></div>
  <div class="card full"><h3>🚂 Залізниця (останній рейс)</h3><div class="md" id="railway">…</div></div>
  <div class="card full"><h3>🧪 Тестувальники</h3><div class="md" id="testers">…</div></div>
  <div class="card full"><h3>🔧 Квитки Майстра</h3><pre id="tickets">…</pre></div>
  <div class="card full"><h3>🌅 Ранковий промінь</h3><div class="md" id="beam">…</div></div>
</div></div><script>
__FETCH_JS__
const chat=document.getElementById('chat'),inp=document.getElementById('in'),drop=document.getElementById('drop'),file=document.getElementById('file');
function add(t,w){const d=document.createElement('div');d.className='msg '+(w||'d');d.textContent=t;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;return d;}
async function send(){const m=inp.value.trim();if(!m)return;const saved=inp.value;inp.value='';add(m,'me');const x=add('Керманич думає…','d');
 try{const r=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({msg:m})});x.textContent=(await r.json()).answer||'(порожньо)';}catch(e){x.textContent='Помилка: '+e;inp.value=saved;}}
async function toRailway(){const m=inp.value.trim();if(!m)return;const saved=inp.value;inp.value='';add('🚂 '+m,'me');const x=add('Віддаю Залізниці…','d');
 try{const r=await fetch('/api/train',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:m})});x.textContent=(await r.json()).answer||'(порожньо)';}catch(e){x.textContent='Помилка: '+e;inp.value=saved;}}
inp.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send();}});
function upload(f){if(!f)return;const fr=new FileReader();add('⬆ '+f.name,'me');const x=add('Читаю файл…','d');
 fr.onload=async()=>{try{const r=await fetch('/api/upload',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:f.name,data:fr.result})});x.textContent=(await r.json()).note||'готово';}catch(e){x.textContent='Помилка: '+e;}};fr.readAsDataURL(f);}
drop.onclick=()=>file.click();file.onchange=e=>upload(e.target.files[0]);
drop.ondragover=e=>{e.preventDefault();drop.classList.add('hot');};drop.ondragleave=()=>drop.classList.remove('hot');
drop.ondrop=e=>{e.preventDefault();drop.classList.remove('hot');upload(e.dataTransfer.files[0]);};
let archPaused=false;
function renderArch(){const b=document.getElementById('arch'),i=document.getElementById('archinfo');
 if(archPaused){b.textContent='▶ Відновити підтримку арханта';b.classList.add('paused');i.textContent='Пауза: важкі фонові процеси зупинені — батарея береться. Данте й чат працюють.';}
 else{b.textContent='⏸ Призупинити підтримку арханта';b.classList.remove('paused');i.textContent='Підтримка увімкнена. Натисни, щоб зупинити віддачу ресурсів (економія батареї).';}}
async function toggleArchant(){try{const r=await fetch('/api/archant',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({paused:!archPaused})});archPaused=(await r.json()).paused;renderArch();}catch(e){}}
async function refresh(){try{const j=await(await fetch('/api/status')).json();
 archPaused=!!j.archant_paused;renderArch();document.getElementById('archrow').style.display=j.is_archant?'none':'';
 if(j.hierarchy){const h=j.hierarchy;document.getElementById('hier').innerHTML='🏛 Ієрархія: цей вузол <b>'+esc(h.node)+'</b> — <b>'+h.role+'</b>'+(h.role=='архант'?' (центр; мурахи підключаються до нього)':(h.archant_url?' · підтримую арханта <b>'+esc(h.archant||h.archant_url)+'</b> · зв\'язок: '+(h.link?'✅ є':'❌ немає (потрібен Tailscale)'):' · <b>архант не підключений</b> — працюю автономно (мурашник через Tailscale ще не налаштовано)'));}
 document.getElementById('bar').innerHTML='<span class="pill '+(j.engine=='живий'?'ok':'warn')+'"><span class="dot'+(j.engine=='живий'?'':' off')+'"></span>рушій: '+j.engine+'</span><span class="pill">мережа: '+j.net+'</span><span class="pill">у черзі: '+j.queued+'</span><span class="pill">працює: '+j.running+'</span><span class="pill">квитки: '+j.tickets_open+'/'+j.tickets_closed+'</span><span class="pill '+(j.released?'ok':'')+'">реліз: '+(j.released?'опубл.':'—')+'</span>';
 if(j.activity){document.getElementById('activity').innerHTML=Object.entries(j.activity).map(([k,v])=>'<span><b>'+k+':</b> '+v+'</span>').join('');}}catch(e){}
 try{const r=await(await fetch('/api/reports')).json();for(const k of ['for_you','publicist','chumak','kharakternyk','commandant','release','train','beam','testers','railway','selfheal'])if(document.getElementById(k))document.getElementById(k).innerHTML=md(r[k]||'—');
  const t=await(await fetch('/api/tickets')).json();document.getElementById('tickets').textContent=(t.items||[]).join('\n')||'Відкритих квитків немає.';}catch(e){}}
function esc(t){return t.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function inl(t){return esc(t).replace(/&lt;br\s*\/?&gt;/gi,'<br>').replace(/\*\*(.+?)\*\*/g,'<b>$1</b>').replace(/`([^`]+)`/g,'<code>$1</code>');}
function md(src){const L=String(src).split('\n');let h='',i=0;while(i<L.length){let l=L[i];
 if(l.startsWith('```')){let b=[];i++;while(i<L.length&&!L[i].startsWith('```')){b.push(L[i]);i++;}i++;h+='<pre>'+esc(b.join('\n'))+'</pre>';continue;}
 if(/^\s*\|/.test(l)){let rows=[];while(i<L.length&&/^\s*\|/.test(L[i])){rows.push(L[i]);i++;}
  let t='<table>';rows.forEach((r,n)=>{if(/^\s*\|[\s:|-]+\|?\s*$/.test(r))return;const c=r.trim().replace(/^\||\|$/g,'').split('|');const tg=n==0?'th':'td';t+='<tr>'+c.map(x=>'<'+tg+'>'+inl(x.trim())+'</'+tg+'>').join('')+'</tr>';});h+=t+'</table>';continue;}
 let m=l.match(/^(#{1,4})\s+(.*)/);if(m){h+='<h3>'+inl(m[2])+'</h3>';i++;continue;}
 if(/^\s*[-*•]\s+/.test(l)){h+='<div>• '+inl(l.replace(/^\s*[-*•]\s+/,''))+'</div>';i++;continue;}
 h+=l.trim()?'<div>'+inl(l)+'</div>':'<div style="height:6px"></div>';i++;}return h;}
async function models(){try{const j=await(await fetch('/api/models')).json();document.getElementById('mstate').textContent=j.checking?'⏳ перевірка йде…':'';
 document.getElementById('models').innerHTML='<table class="mt md"><tr><th>модель</th><th>id</th><th>ключ</th><th>стан</th><th>перевірка</th></tr>'+(j.models||[]).map(m=>'<tr><td><b>'+esc(m.name)+'</b></td><td>'+esc(m.model)+'</td><td>'+(m.key?'є':'—')+'</td><td>'+(m.paid?'💰 платна (вимкн.)':m.rest?'⏸ відпочиває (квота)':m.active?'🟢 у роботі':'⚪ неактивна')+'</td><td>'+esc(m.check)+(m.when?' · '+m.when:'')+'</td></tr>').join('')+'</table>'+(j.error?'<p>'+esc(j.error)+'</p>':'');}catch(e){}}
async function chkModels(){const r=await(await fetch('/api/models/check',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})).json();document.getElementById('mstate').textContent=r.answer;}
async function addModel(){const g=id=>document.getElementById(id).value.trim();const body={name:g('m_name'),base_url:g('m_url'),model:g('m_model'),key:g('m_key')};
 document.getElementById('m_key').value='';const r=await(await fetch('/api/models/add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();document.getElementById('mstate').textContent=r.answer;models();}
const pchat=document.getElementById('pchat'),pin=document.getElementById('pin');
function padd(t,w){const d=document.createElement('div');d.className='msg '+(w||'d');d.innerHTML=md(t);pchat.appendChild(d);pchat.scrollTop=pchat.scrollHeight;return d;}
async function psend(){const m=pin.value.trim();if(!m)return;const saved=pin.value;pin.value='';padd(m,'me');const x=padd('Публіцист читає докази й думає…','d');
 try{const r=await fetch('/api/publicist/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({msg:m})});x.innerHTML=md((await r.json()).answer||'(порожньо)');}catch(e){x.textContent='Помилка: '+e;pin.value=saved;}}
pin.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();psend();}});
async function phist(){try{const j=await(await fetch('/api/publicist/history')).json();(j.items||[]).forEach(it=>padd(it.text||'',it.role=='user'?'me':'d'));if(!(j.items||[]).length)padd('Окрема розмова з Публіцистом. Пам\'ять — до 25+ сторінок А4. Він має право читати все (крім ключів) і дає шляхи до файлів-доказів.','d');}catch(e){}}
async function projects(){try{const j=await(await fetch('/api/projects')).json();document.getElementById('projects').innerHTML='<p class="sub">джерело: '+esc(j.source||'')+'</p><table><tr><th>проєкт</th><th>стан</th><th>файли</th></tr>'+(j.items||[]).map(p=>'<tr><td><b>'+esc(p.id)+'</b></td><td>'+esc(String(p.status))+'</td><td>'+esc((p.files||[]).join(', '))+'</td></tr>').join('')+'</table>'+((j.conflicts||[]).length?'<p>⚠️ можливі конфлікти: '+esc(j.conflicts.join('; '))+'</p>':'');}catch(e){}}
async function monitors(){try{const m=await(await fetch('/api/monitors')).json();const el=document.getElementById('monitors');el.innerHTML=(m.agents||[]).map(a=>`<div class="monrow"><span class="dot ${a.running?'on':'off'}"></span><b>${a.name}</b> — ${a.doing||(a.running?'працює':'простій')}${a.age?' · '+a.age:''}</div>`).join('');}catch(e){}}
add('Данте тут. Став запит, кинь файл або дивись звіти нижче.','d');refresh();monitors();models();phist();projects();setInterval(projects,30000);setInterval(refresh,15000);setInterval(monitors,10000);setInterval(models,20000);
__DEMO_JS__
</script></body></html>"""
PAGE = PAGE.replace("__FETCH_JS__", FETCH_JS).replace("__DEMO_JS__", DEMO_JS)


def _between(text: str, start: str, end: str, fallback: str) -> str:
    try:
        i = text.index(start)
        return text[i:text.index(end, i)]
    except ValueError:
        return fallback


# EN: the window reuses the dashboard's styles and markdown renderer (one copy). / UA: стилі й md() з панелі.
_PAGE_CSS = _between(PAGE, "<style>", "</style>", "<style>") + "</style>"
_PAGE_MD = _between(PAGE, "function esc(", "async function models(",
                    "function esc(t){return String(t);}function md(t){return esc(t);}")

ROLE_PAGE = r"""<!doctype html><html lang="uk"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="dante-token" content="__DANTE_TOKEN__">
<title>Данте — __TITLE__</title>__CSS__</head><body data-page="role" data-role="__KEY__"><div class="wrap">
<h1>__ICON__ __TITLE__ <button id="demo-start" class="demo-btn" onclick="demoStart()" title="Данте сам покаже, як ним користуватися: покроково, у пісочниці">🎬 Демо</button></h1><p class="sub">__ABOUT__ · <a href="/">повернутись до Данте</a></p>
<div class="grid">
 <div class="card full"><h3>💬 Розмова</h3><div class="chat md" id="rchat" style="max-height:560px"></div>
  <div class="row"><textarea id="rin" placeholder="__PLACEHOLDER__"></textarea><button id="btn-rsend" onclick="rsend()">Спитати</button></div></div>
 <div class="card full"><h3>📋 Зібрати новий звіт</h3>
  <div class="row" style="flex-wrap:wrap"><input id="rproj" placeholder="проєкт (порожньо — сам Данте)" size="28">
  <input id="rabout" placeholder="коротко: що це і для кого (необов'язково)" size="48"><button id="btn-rrun" onclick="rrun()">Зібрати звіт</button></div>
  <p class="sub" id="rstate"></p></div>
 <div class="card full"><h3>📄 Останній звіт</h3><div class="md" id="rrep" style="max-height:900px">…</div></div>
</div></div><script>
__FETCH_JS__
const HELLO=__HELLO__;
__MD__
const rchat=document.getElementById('rchat'),rin=document.getElementById('rin');
function radd(t,w){const d=document.createElement('div');d.className='msg '+(w||'d');d.innerHTML=md(t);rchat.appendChild(d);rchat.scrollTop=rchat.scrollHeight;return d;}
async function rsend(){const m=rin.value.trim();if(!m)return;const saved=rin.value;rin.value='';radd(m,'me');const x=radd('Думаю і читаю звіт…','d');
 try{const r=await fetch('/api/role/__KEY__/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({msg:m})});x.innerHTML=md((await r.json()).answer||'(порожньо)');}catch(e){x.textContent='Помилка: '+e;rin.value=saved;}}
rin.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();rsend();}});
async function rhist(){try{const j=await(await fetch('/api/role/__KEY__/history')).json();(j.items||[]).forEach(it=>radd(it.text||'',it.role=='user'?'me':'d'));if(!(j.items||[]).length)radd(HELLO,'d');}catch(e){}}
async function rrep(){try{const j=await(await fetch('/api/role/__KEY__/report')).json();document.getElementById('rrep').innerHTML=md(j.text||'—');}catch(e){}}
async function rrun(){const b={project:document.getElementById('rproj').value.trim(),about:document.getElementById('rabout').value.trim()};
 try{const r=await fetch('/api/role/__KEY__/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});document.getElementById('rstate').textContent=(await r.json()).answer||'';}catch(e){document.getElementById('rstate').textContent='Помилка: '+e;}}
rhist();rrep();setInterval(rrep,30000);
__DEMO_JS__
</script></body></html>"""
ROLE_PAGE = ROLE_PAGE.replace("__FETCH_JS__", FETCH_JS).replace("__DEMO_JS__", DEMO_JS)


def role_page(key: str, token: str) -> str | None:
    """EN: the window of a role, or None for an unknown key. / UA: вікно ролі або None для невідомого ключа."""
    cfg = ROLE_WINDOWS.get(key)
    if not cfg:
        return None
    import html
    page = ROLE_PAGE
    for k, v in (("__CSS__", _PAGE_CSS), ("__MD__", _PAGE_MD), ("__KEY__", key),
                 ("__HELLO__", json.dumps(cfg["hello"], ensure_ascii=False).replace("<", "\\u003c")),
                 ("__TITLE__", html.escape(cfg["title"])), ("__ICON__", html.escape(cfg["icon"])),
                 ("__ABOUT__", html.escape(cfg["about"])), ("__PLACEHOLDER__", html.escape(cfg["placeholder"])),
                 ("__DANTE_TOKEN__", token)):
        page = page.replace(k, v)
    return page


_ROLE_PATH = re.compile(r"^/(api/)?role/([a-z_]{1,30})(?:/(history|report|ask|run))?$")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        # EN: no framing by other sites, no token in Referer / UA: без вбудовування чужими сайтами, токен не в Referer
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _guard(self, method: str) -> bool:
        """EN: True if allowed; otherwise answer 403 and return False. / UA: True — можна; інакше 403."""
        port = self.server.server_address[1]
        ok, why = request_allowed(method, self.path, self.headers, _TOKEN["v"] or load_or_make_token(), port)
        self._why = why
        if not ok:
            self._send(403, f"forbidden: {why}".encode("utf-8"), "text/plain; charset=utf-8")
        return ok

    def _demo(self, method: str, data, sid: str):
        """EN: a request of a demo tab: answered by the sandbox (dante/demo.py), NEVER by the real handlers.
        UA: запит демо-вкладки: відповідає пісочниця (dante/demo.py), НІКОЛИ не справжні обробники."""
        from dante import demo
        if getattr(self, "_why", "") != "token":
            return self._send(403, b"forbidden: demo needs token", "text/plain; charset=utf-8")
        code, obj = demo.handle(method, self.path, data, sid, ROLE_WINDOWS)
        return self._json(obj, code)

    def do_GET(self):
        if not self._guard("GET"):
            return
        demo_sid = (self.headers.get("X-Dante-Demo") or "").strip()
        if demo_sid:
            return self._demo("GET", {}, demo_sid)
        if self.path.startswith("/api/pisar/"):
            return self._pisar_get()
        if self.path.split("?", 1)[0] in ("/", "/index.html"):
            tk = _TOKEN["v"] or load_or_make_token()
            self._send(200, PAGE.replace("__DANTE_TOKEN__", tk).encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/status":
            self._json(status_data())
        elif self.path == "/api/reports":
            self._json(reports_data())
        elif self.path == "/api/tickets":
            self._json({"items": tickets_list()})
        elif self.path == "/api/monitors":
            self._json(monitors_data())
        elif self.path == "/api/models":
            self._json(models_data())
        elif self.path == "/api/projects":
            self._json(projects_data())
        elif self.path == "/api/publicist/history":
            self._json({"items": publicist_history()})
        elif _ROLE_PATH.match(self.path.split("?", 1)[0]):
            m = _ROLE_PATH.match(self.path.split("?", 1)[0])
            api, key, what = m.group(1), m.group(2), m.group(3)
            if key not in ROLE_WINDOWS or (api and what not in ("history", "report")) or (not api and what):
                return self._send(404, b"not found", "text/plain")
            if not api:
                page = role_page(key, _TOKEN["v"] or load_or_make_token())
                return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            if what == "history":
                return self._json({"items": role_history(key)})
            return self._json({"text": role_report(key), "running": role_running(key)})
        else:
            self._send(404, b"not found", "text/plain")

    def _pisar_get(self):
        # EN: endpoints for the «Писар» extension in the author's own Chrome. / UA: для розширення «Писар».
        from urllib.parse import urlparse, parse_qs
        from dante import pisar_bridge as pb
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/pisar/next":
            sites = [x for x in q.get("sites", q.get("site", "")).split(",") if x]
            pb.seen(sites)
            report_activity("writer", "розширення «Писар» на зв'язку: " + ", ".join(sites))
            for site in sites:
                t = pb.next_task(site)
                if t:
                    report_activity("writer", f"Писар пише в {site}")
                    return self._json(t)
            return self._json({})
        if u.path == "/api/pisar/cleanup":
            return self._json({"items": pb.due_for_cleanup(float(q.get("keep_days", "3")))})
        if u.path == "/api/pisar/stats":
            return self._json(pb.stats())
        return self._json({"error": "unknown"})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
        except (TypeError, ValueError):
            n = 0
        if n > MAX_UPLOAD * 2:   # EN: base64 of 12 MB + JSON / UA: base64 від 12 МБ + JSON
            self.close_connection = True
            return self._send(413, b"too large", "text/plain")
        try:   # EN: read the body first, even for a 403 (Windows resets unread sockets) / UA: спершу дочитати тіло
            raw = self.rfile.read(n) if n > 0 else b""
        except Exception:
            raw = b""
        if not self._guard("POST"):
            return
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            data = {}
        demo_sid = (self.headers.get("X-Dante-Demo") or "").strip()
        if demo_sid:   # EN/UA: demo tab -> sandbox only / демо-вкладка -> лише пісочниця
            return self._demo("POST", data, demo_sid)
        if self.path == "/api/demo/start":
            from dante import demo
            sb = demo.start()
            return self._json({"sid": sb.sid, "answer": "Демо почалось у тимчасовій пісочниці."})
        if self.path == "/api/ask":
            self._json({"answer": ask_kermanych(str(data.get("msg", "")).strip())})
        elif self.path == "/api/train":
            # EN: hand a coding task straight to the Railway. / UA: віддати задачу на код прямо Залізниці.
            try:
                from dante.kermanych import to_railway
                self._json({"answer": to_railway(str(data.get("text", "")).strip())})
            except Exception as e:
                self._json({"answer": f"Залізниця недоступна: {e}"})
        elif self.path == "/api/pisar/result":
            from dante import pisar_bridge as pb
            self._json({"ok": pb.put_result(str(data.get("id", "")), str(data.get("text", "")),
                                            str(data.get("url", "")), str(data.get("error", "")))})
        elif self.path == "/api/pisar/archived":
            from dante import pisar_bridge as pb
            pb.mark_archived(str(data.get("url", "")), bool(data.get("ok", True)), str(data.get("note", "")))
            report_activity("writer", "Прибиральник архівував чат Данте")
            self._json({"ok": True})
        elif self.path == "/api/pisar/ask":
            from dante import pisar_bridge as pb
            try:
                self._json({"answer": pb.ask(str(data.get("site", "chatgpt")), str(data.get("prompt", "")),
                                             float(data.get("timeout", 240)))})
            except Exception as e:
                self._json({"answer": "", "error": str(e)[:200]})
        elif self.path == "/api/publicist/ask":
            try:
                self._json({"answer": publicist_ask(str(data.get("msg", "")).strip())})
            except Exception as e:
                self._json({"answer": f"Помилка Публіциста: {type(e).__name__}: {str(e)[:150]}"})
        elif _ROLE_PATH.match(self.path.split("?", 1)[0]):
            m = _ROLE_PATH.match(self.path.split("?", 1)[0])
            api, key, what = m.group(1), m.group(2), m.group(3)
            if not api or key not in ROLE_WINDOWS or what not in ("ask", "run"):
                return self._send(404, b"not found", "text/plain")
            try:
                if what == "ask":
                    self._json({"answer": role_ask(key, str(data.get("msg", "")).strip())})
                else:
                    self._json({"answer": role_run(key, data if isinstance(data, dict) else {})})
            except Exception as e:
                self._json({"answer": f"Помилка: {type(e).__name__}: {str(e)[:150]}"})
        elif self.path == "/api/models/check":
            self._json({"answer": check_models(str(data.get("name", "")).strip())})
        elif self.path == "/api/models/add":
            try:
                self._json({"answer": add_model(data)})
            except Exception as e:
                self._json({"answer": f"Помилка: {type(e).__name__}"})
        elif self.path == "/api/upload":
            try:
                self._json({"note": save_upload(str(data.get("name", "")), str(data.get("data", "")))})
            except Exception as e:
                self._json({"note": f"Помилка завантаження: {e}"}, 200)
        elif self.path == "/api/archant":
            # EN: ON/OFF switch for this node's support of the Archant (saves laptop battery).
            # UA: вимикач підтримки Арханта цим вузлом (береже батарею ноута).
            try:
                from dante import archant
                st = archant.set_paused(bool(data.get("paused", False)), "веб-кнопка / web button")
                self._json({"paused": bool(st.get("paused", False))})
            except Exception as e:
                self._json({"paused": False, "error": str(e)})
        else:
            self._send(404, b"not found", "text/plain")


class ExclusiveServer(ThreadingHTTPServer):
    """EN: Windows lets several processes LISTEN on one port with SO_REUSEADDR — zombie webs on 48100 kept old code
       answering at random (seen 15.12: 3 listeners). Exclusive bind: a busy port is skipped, never shared.
       UA: Windows дає кільком процесам слухати один порт із SO_REUSEADDR — залиплі веби на 48100 відповідали
       старим кодом навмання (15.12: 3 слухачі). Виключна прив'язка: зайнятий порт пропускаємо, не ділимо."""
    allow_reuse_address = False

    def server_bind(self):
        import socket
        ex = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if ex is not None:
            self.socket.setsockopt(socket.SOL_SOCKET, ex, 1)
        super().server_bind()


def _port_busy(port: int) -> bool:
    import socket
    with socket.socket() as so:
        so.settimeout(1)
        return so.connect_ex((HOST, port)) == 0


def main(demo: bool = False) -> int:
    """EN: demo=True (or --demo): own free port, port file untouched, browser opens /?demo=1 (docs/DEMO.md).
    UA: demo=True (або --demo): свій вільний порт, файл порту не чіпаємо, браузер відкриває /?demo=1."""
    import sys
    demo = demo or "--demo" in sys.argv
    srv = None
    chosen = None
    for port in PORTS:
        if _port_busy(port):
            continue          # EN: someone (maybe a zombie) already answers there / UA: там уже хтось відповідає
        try:
            srv = ExclusiveServer((HOST, port), H)
            chosen = port
            break
        except OSError:
            continue
    if srv is None:
        return 1  # EN: no free port in range / UA: немає вільного порту
    _TOKEN["v"] = load_or_make_token()
    if not demo:   # EN: a demo server must not steal the real dashboard's port file / UA: демо не чіпає файл порту
        try:
            (OUTBOX).mkdir(parents=True, exist_ok=True)
            (OUTBOX / "web-port.txt").write_text(str(chosen), encoding="ascii")
        except Exception:
            pass
    url = f"http://{HOST}:{chosen}/"
    if demo:
        url += "?demo=1"
    if "--open" in sys.argv or demo:
        import webbrowser
        webbrowser.open(url)
    print(f"DANTE web dashboard on {url}  (Ctrl+C — stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
