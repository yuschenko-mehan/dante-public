"""
kharakternyk_apps.py — app maintenance by Kharakternyk: Poruch, PolyChat, ЖДУН 1 and every next app.
kharakternyk_apps.py — супровід застосунків Характерником: Poruch, PolyChat, ЖДУН 1 і всі наступні.

EN: Spec docs/SPEC-2026-12-20-kharakternyk.md §14. Mykola, 2026-12-20: "maintenance of these three and of all next
    apps". The list lives in C:\\DANTE\\apps\\apps.json and grows with add_app. Data comes from free exports Mykola
    downloads from Google Play Console into C:\\DANTE\\apps\\<app>\\reviews|crashes|stats (CSV, also UTF-16 as Play
    exports them) — nothing is invented when there is no data. Reviews: summary and reply DRAFTS (Mykola publishes);
    crash reports: grouped, new groups become Master's fix tickets (master\\fixes, same format as master.submit_fix)
    and task texts for the Railway; installs; an update plan and reminders with "what to press in Play Console".
    Publishing updates, replying to reviews, the signing key, the store terms and anything paid are Mykola's.
UA: Микола 20.12.2026: «супровід і цих трьох, і всіх наступних застосунків». Список — C:\\DANTE\\apps\\apps.json,
    поповнюється add_app. Дані — з безкоштовних вивантажень, які Микола завантажує з Play Console у
    C:\\DANTE\\apps\\<застосунок>\\reviews|crashes|stats (CSV, також UTF-16); без даних нічого не вигадуємо. Відгуки —
    зведення й ЧЕРНЕТКИ відповідей (публікує Микола); збої — групуються, нові стають квитками Майстра й текстами задач
    для Залізниці; встановлення; план оновлень і нагадування «що натиснути в Play Console». Публікація оновлень,
    відповіді на відгуки, ключ підпису, умови магазину й усе платне — робить Микола.
"""
from __future__ import annotations

import csv
import io
import json
import re
import time
from datetime import date
from pathlib import Path

from dante import publicist as P
from dante import voice

from dante.paths import ROOT  # EN: portable root (C:\\DANTE by default) / UA: корінь не прив'язаний до диска C
D = ROOT
DEFAULT_APPS = [
    {"key": "poruch", "name": "Poruch"},
    {"key": "polychat", "name": "PolyChat"},
    {"key": "zhdun-1", "name": "ЖДУН 1"},
]
REPLY_MAX = 350                      # EN/UA: Play Console reply limit (to check) / ліміт відповіді (звірити)
OLD_UPDATE_DAYS = 60
PKG_RE = re.compile(r"^[a-zA-Z][\w]*(\.[a-zA-Z_][\w]*)+$")
_TRANSLIT = dict(zip("абвгґдеєжзиіїйклмнопрстуфхцчшщьюя",
                     ["a", "b", "v", "h", "g", "d", "e", "ie", "zh", "z", "y", "i", "i", "i", "k", "l", "m", "n", "o",
                      "p", "r", "s", "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "iu", "ia"]))


# ---------------------------------------------------------------- list of apps / список застосунків

def _key(name: str) -> str:
    s = "".join(_TRANSLIT.get(c, c) for c in name.casefold())
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "app"


def _apps_path(root: Path) -> Path:
    return Path(root) / "apps" / "apps.json"


def _blank(a: dict) -> dict:
    return {"key": a["key"], "name": a["name"], "store": a.get("store", "googleplay"), "package": a.get("package", ""),
            "version": a.get("version", ""), "last_update": a.get("last_update", "")}


def load_apps(root: Path = D) -> list[dict]:
    """EN: the apps under maintenance; the first call writes the three known apps to apps.json for Mykola to edit.
       UA: застосунки на супроводі; перший виклик записує три відомі в apps.json, щоб Микола міг їх доповнити."""
    p = _apps_path(root)
    try:
        rows = json.loads(p.read_text(encoding="utf-8"))
        return [_blank(r) for r in rows if isinstance(r, dict) and r.get("key") and r.get("name")]
    except Exception:
        rows = [_blank(a) for a in DEFAULT_APPS]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        return rows


def add_app(root: Path, name: str, package: str = "", store: str = "googleplay") -> dict:
    """EN: add the next app (no duplicates). / UA: додати наступний застосунок (без повторів)."""
    name = (name or "").strip()[:60]
    if not name:
        raise ValueError("назва застосунку порожня")
    if package and not PKG_RE.match(package):
        raise ValueError(f"«{package}» не схоже на назву пакета (як ua.poruch.app)")
    apps = load_apps(root)
    key = _key(name)
    for a in apps:
        if a["key"] == key:
            if package and not a["package"]:
                a["package"] = package
            break
    else:
        apps.append(_blank({"key": key, "name": name, "package": package, "store": store}))
    _apps_path(root).write_text(json.dumps(apps, ensure_ascii=False, indent=1), encoding="utf-8")
    return next(a for a in apps if a["key"] == key)


# ---------------------------------------------------------------- reading exports / читання вивантажень

def read_table(path: Path) -> list[dict]:
    """EN: a CSV export (UTF-16 with BOM as Play exports it, or UTF-8) -> rows with lower-case headers.
       UA: CSV-вивантаження (UTF-16 з BOM, як дає Play, або UTF-8) -> рядки з заголовками в нижньому регістрі."""
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        rows.append({(k or "").strip().casefold(): (v or "").strip() for k, v in r.items()})
    return rows


def _col(row: dict, *keys, avoid: tuple = ()) -> str | None:
    for k in keys:
        for h in row:
            if k in h and not any(a in h for a in avoid):
                return h
    return None


def _files(root: Path, key: str, kind: str, pats=("*.csv",)) -> list[Path]:
    d = Path(root) / "apps" / key / kind
    out = []
    for p in pats:
        out += sorted(d.glob(p))
    return out


def reviews(root: Path, key: str) -> dict | None:
    """EN: reviews summary from reviews\\*.csv; None without data. / UA: зведення відгуків; None без даних."""
    rows = []
    for f in _files(root, key, "reviews"):
        try:
            rows += read_table(f)
        except Exception:
            continue
    if not rows:
        return None
    c_star = _col(rows[0], "star rating", "rating", "оцінка", "stars")
    c_text = _col(rows[0], "review text", "text", "текст", avoid=("reply",))
    c_date = _col(rows[0], "review submit date", "submit date", "date", "дата", avoid=("reply", "millis"))
    c_reply = _col(rows[0], "developer reply text", "reply text", "відповідь")
    c_lang = _col(rows[0], "language", "мова")
    stars, unanswered, total = {i: 0 for i in range(1, 6)}, [], 0
    for r in rows:
        try:
            s = int(float(r.get(c_star, "") or 0))
        except ValueError:
            continue
        if not 1 <= s <= 5:
            continue
        stars[s] += 1
        total += s
        if s <= 2 and not (r.get(c_reply) or "").strip() and (r.get(c_text) or "").strip():
            unanswered.append({"stars": s, "text": r.get(c_text, "")[:1000], "date": (r.get(c_date) or "")[:10],
                               "lang": r.get(c_lang, "") if c_lang else ""})
    n = sum(stars.values())
    return {"count": n, "avg": round(total / n, 2) if n else None, "stars": stars, "unanswered": unanswered}


def draft_replies(say, app_name: str, items: list[dict]) -> list[dict]:
    """EN: reply DRAFTS (model) for unanswered low reviews; promises with numbers not in the review are flagged.
       UA: ЧЕРНЕТКИ відповідей (модель) на негативні відгуки без відповіді; обіцянки з цифрами без підстав позначено."""
    if not say or not items:
        return []
    items = items[:10]
    lst = "\n".join(f"{i}. ({it['stars']}★, мова {it['lang'] or '?'}) {it['text'][:500]}" for i, it in enumerate(items, 1))
    d = P._json(say(voice.system_prompt("kharakternyk", extra="Відповідай лише JSON."),
                    f"Відгуки на застосунок «{app_name}» без відповіді:\n{lst}\n\nНапиши ЧЕРНЕТКУ відповіді на кожен: "
                    f"мовою відгуку, до {REPLY_MAX} знаків, ввічливо, без обіцянок дат і цифр, яких немає у відгуку. "
                    "JSON: {\"replies\": [{\"n\": 1, \"text\": \"...\"}]}", max_tokens=1500))
    out = []
    for r in (d or {}).get("replies") or []:
        try:
            n = int(r.get("n", 0))
        except Exception:
            continue
        if not 1 <= n <= len(items) or not str(r.get("text", "")).strip():
            continue
        text = P._one_line(str(r["text"]))[:REPLY_MAX]
        nums = P.numbers_not_in_facts(text, items[n - 1]["text"])
        out.append({"n": n, "review": items[n - 1]["text"][:200], "text": text,
                    "check": ("цифри чи дати, яких немає у відгуку: " + ", ".join(nums)) if nums else ""})
    return out


_SIG = re.compile(r"(Exception|Error|SIGSEGV|SIGABRT|SIGBUS|ANR\b|Crash|FATAL)", re.I)


def _norm_sig(line: str) -> str:
    s = re.sub(r"0x[0-9a-fA-F]+", "0x?", line.strip())
    s = re.sub(r"\d+", "N", s)
    return s[:200]


def crashes(root: Path, key: str) -> list[dict]:
    """EN: crash groups {signature, count, sample} from crashes\\*.csv|*.txt, most frequent first.
       UA: групи збоїв із crashes\\*.csv|*.txt, найчастіші першими."""
    groups: dict = {}

    def add(sig_line: str, sample: str, n: int = 1):
        sig = _norm_sig(sig_line)
        g = groups.setdefault(sig, {"signature": sig, "count": 0, "sample": sample[:1500]})
        g["count"] += n
    for f in _files(root, key, "crashes", ("*.csv", "*.txt", "*.log")):
        try:
            if f.suffix.casefold() == ".csv":
                rows = read_table(f)
                if not rows:
                    continue
                c_sig = _col(rows[0], "exception", "crash", "cluster", "issue", "error", "збій")
                c_n = _col(rows[0], "count", "events", "users", "кількість")
                for r in rows:
                    if c_sig and r.get(c_sig):
                        try:
                            n = int(float(r.get(c_n, "1") or 1)) if c_n else 1
                        except ValueError:
                            n = 1
                        add(r[c_sig], r[c_sig], n)
            else:
                text = f.read_text(encoding="utf-8", errors="replace")
                for block in re.split(r"\n\s*\n", text):
                    lines = [ln for ln in block.splitlines() if ln.strip()]
                    if lines:
                        sig = next((ln for ln in lines if _SIG.search(ln)), lines[0])
                        add(sig, block)
        except Exception:
            continue
    return sorted(groups.values(), key=lambda g: -g["count"])


def file_tickets(root: Path, key: str, groups: list[dict]) -> list[str]:
    """EN: new crash groups -> Master's fix tickets (once per group). / UA: нові групи збоїв -> квитки Майстра (раз)."""
    seen_p = Path(root) / "apps" / key / "seen-crashes.json"
    try:
        seen = set(json.loads(seen_p.read_text(encoding="utf-8")))
    except Exception:
        seen = set()
    fixes = Path(root) / "master" / "fixes"
    made = []
    for i, g in enumerate(groups, 1):
        if g["signature"] in seen:
            continue
        fixes.mkdir(parents=True, exist_ok=True)
        tid = time.strftime("%Y%m%d-%H%M%S") + f"-{i}"
        name = f"{tid}-app-{key}.md"
        (fixes / name).write_text(
            f"# Квиток-виправлення {tid}\n**Джерело:** app:{key} (збій застосунку, {g['count']} разів)\n\n"
            f"**Підпис збою:** {g['signature']}\n\n**Приклад:**\n```\n{g['sample']}\n```\n\n"
            "**Від Характерника:** з вивантаження Play Console; перевір на пристрої, потім задача Залізниці "
            "(критерії → тести → код).\n\n"
            "**Правило:** виправляти лише через бригаду+критик (тести зелені, не гірше за еталон).\n", encoding="utf-8")
        seen.add(g["signature"])
        made.append(name)
    seen_p.parent.mkdir(parents=True, exist_ok=True)
    seen_p.write_text(json.dumps(sorted(seen), ensure_ascii=False), encoding="utf-8")
    return made


def installs(root: Path, key: str) -> dict | None:
    """EN: installs from stats\\*.csv; None without data. / UA: встановлення зі stats\\*.csv; None без даних."""
    per_day: dict = {}
    for f in _files(root, key, "stats"):
        try:
            rows = read_table(f)
        except Exception:
            continue
        if not rows:
            continue
        c_d = _col(rows[0], "date", "дата")
        c_i = _col(rows[0], "install", "встановлен", avoid=("uninstall", "видален"))
        if not c_d or not c_i:
            continue
        for r in rows:
            try:
                per_day[r[c_d][:10]] = per_day.get(r[c_d][:10], 0) + int(float(r[c_i] or 0))
            except (ValueError, KeyError):
                continue
    if not per_day:
        return None
    last = max(per_day)
    return {"total": sum(per_day.values()), "last_day": last, "last": per_day[last]}


# ---------------------------------------------------------------- plan / план

PLAY_STEPS = [
    "Збери підписаний пакет AAB на своєму ПК: ключ підпису тримаєш лише ти (у Play Console — Play App Signing; звірити).",
    "Play Console → застосунок → розділ випусків (Production або тестування) → створити випуск і завантажити AAB.",
    "Встав опис змін із чернетки нижче й перевір його.",
    "Почни розгортання (можна частину користувачів) — це натискаєш ти сам.",
    "Напиши мені номер версії — я запишу дату оновлення й стежитиму за збоями.",
]


def update_plan(app: dict, rv: dict | None, cr: list[dict], today: date | None = None) -> list[str]:
    """EN: what to do next for one app. / UA: що робити далі з одним застосунком."""
    today = today or date.today()
    plan = []
    if not app.get("package"):
        plan.append("Впиши назву пакета в apps\\apps.json (як ua.poruch.app), щоб я не плутав вивантаження.")
    for g in cr[:3]:
        plan.append(f"Виправити збій ({g['count']} разів): {g['signature'][:120]} — квиток Майстра.")
    if rv and rv["unanswered"]:
        plan.append(f"Відповісти на {len(rv['unanswered'])} негативних відгуків (чернетки нижче; публікуєш сам).")
    if app.get("last_update"):
        try:
            days = (today - date.fromisoformat(app["last_update"])).days
            if days > OLD_UPDATE_DAYS:
                plan.append(f"Останнє оновлення {days} днів тому — варто випустити оновлення.")
        except ValueError:
            plan.append("Дата останнього оновлення в apps.json нечитна — впиши як 2026-12-01.")
    if not plan:
        plan.append("Нічого термінового: стежу далі.")
    return plan


# ---------------------------------------------------------------- report / звіт

def apps_report(root: Path = D, say=None, today: date | None = None, railway=None) -> str:
    """EN: outbox\\kharakternyk-apps.md for every app; new crash groups become tickets; Mykola's steps to waiting.md.
       UA: звіт про кожен застосунок; нові збої — квитки; кроки Миколи — у waiting.md."""
    from dante import kharakternyk as K
    today = today or date.today()
    apps = load_apps(root)
    parts, tickets, unanswered, no_data = [], 0, 0, 0
    for app in apps:
        rv, cr, ins = reviews(root, app["key"]), crashes(root, app["key"]), installs(root, app["key"])
        new = file_tickets(root, app["key"], cr) if cr else []
        tickets += len(new)
        if railway and new:
            for g in cr[:len(new)]:
                railway(f"Виправити збій застосунку {app['name']}: {g['signature']}")
        if rv:
            unanswered += len(rv["unanswered"])
        drafts = draft_replies(say, app["name"], rv["unanswered"]) if rv else []
        sec = [f"## {app['name']}" + (f" ({app['package']})" if app["package"] else "")]
        if not (rv or cr or ins):
            no_data += 1
            sec.append(f"Поки даних немає: вивантаж CSV з Play Console (відгуки, збої, статистику; назви меню звірити) у "
                       f"C:\\DANTE\\apps\\{app['key']}\\reviews, ...\\crashes, ...\\stats.")
        if rv:
            sec.append(f"- Відгуки: {rv['count']}, середня оцінка {rv['avg']}, без відповіді негативних "
                       f"{len(rv['unanswered'])}. Зірки: " + ", ".join(f"{k}★ {v}" for k, v in rv["stars"].items()))
        if cr:
            sec.append(f"- Збої: {len(cr)} груп, нових квитків Майстру {len(new)}.")
            sec += [f"  - {g['count']}× {g['signature'][:150]}" for g in cr[:5]]
        if ins:
            sec.append(f"- Встановлення: {ins['total']} за вивантаженням, останній день {ins['last_day']}: {ins['last']}.")
        sec += ["", "**План:**"] + [f"{i}. {p}" for i, p in enumerate(update_plan(app, rv, cr, today), 1)]
        if drafts:
            sec += ["", "**Чернетки відповідей (публікуєш сам у Play Console):**"]
            for dr in drafts:
                sec.append(f"- На «{dr['review'][:80]}»: {dr['text']}" + (f" ⚠️ {dr['check']}" if dr["check"] else ""))
        need_store = bool(drafts) or any("Виправити" in p or "оновлення" in p for p in update_plan(app, rv, cr, today))
        if need_store:
            K.gate(K.Action("store_publish", "Google Play", f"{app['name']}: опублікувати оновлення або відповіді"),
                   root=root)
        parts.append("\n".join(sec))
    n = len(apps)
    head = (f"На супроводі {n} {voice.plural(n, ('застосунок', 'застосунки', 'застосунків'))}: "
            + ", ".join(a["name"] for a in apps) + f". Нових квитків Майстру {tickets}, негативних відгуків без "
            f"відповіді {unanswered}" + (f", без даних {no_data}." if no_data else "."))
    text = "\n".join([f"# Характерник — застосунки — {today.isoformat()}", "", head, "", "---", ""] +
                     ["\n\n".join(parts), "", "## Що натиснути в Play Console (робиш ти сам)"] +
                     [f"{i}. {s}" for i, s in enumerate(PLAY_STEPS, 1)] +
                     ["", "Публікацію оновлень, відповіді на відгуки, ключ підпису, умови магазину й усе платне робиш "
                          "ти сам. Відповіді вище — чернетка; публікуєш сам."]) + "\n"
    text = K.redact(text)
    out = Path(root) / "outbox"
    out.mkdir(parents=True, exist_ok=True)
    (out / "kharakternyk-apps.md").write_text(text, encoding="utf-8")
    return text
