"""
kharakternyk.py — Kharakternyk of DANTE: analyses a finished project, prepares and places it on market platforms,
                  watches it and proposes improvements; bookkeeping, FOP and taxes are in kharakternyk_money.py and
                  kharakternyk_fop.py.
kharakternyk.py — Характерник Данте: аналізує готовий проєкт, готує й розміщує його на маркет-платформах, стежить за
                  ним і пропонує покращення; бухгалтерія, ФОП і податки — у kharakternyk_money.py і kharakternyk_fop.py.

EN: Asked by Mykola on 2026-12-20. Spec: docs/SPEC-2026-12-20-kharakternyk.md. Chumak says WHERE (its store places
    become targets here); Kharakternyk does HOW. Hard limits, in code and tests: anything paid (fee, subscription,
    paid placement, advertising, commission) needs two separate confirmations with the sum and stops when no one can
    answer; creating accounts, accepting terms, signing and submitting tax reports are Mykola's own steps and are
    never automated; keys come only from environment variables and never reach journals or reports (redact); prices,
    commissions and rates come from tables with the date and source they were checked; the model never sets a price.
    Only GitHub Releases is published automatically (free, Mykola's existing account, one confirmation).
UA: Попросив Микола 20.12.2026. Чумак каже КУДИ (його місця-магазини стають тут цілями); Характерник робить ЯК. Межі в
    коді й тестах: усе платне (плата, підписка, платне розміщення, реклама, комісія) — два окремі підтвердження з сумою,
    без людини — зупинка; створення акаунтів, прийняття умов, підписання й подача податкових звітів — кроки самого
    Миколи, ніколи не автоматично; ключі лише зі змінних середовища, ніколи в журналах і звітах (redact); ціни, комісії
    й ставки — з таблиць із датою й джерелом; ціну модель не ставить. Автоматично публікується лише GitHub Releases
    (безкоштовно, наявний акаунт Миколи, одне підтвердження).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from dante import chumak as C
from dante import kharakternyk_fop as F
from dante import kharakternyk_money as M
from dante import publicist as P
from dante import voice

from dante.paths import ROOT  # EN: portable root (C:\\DANTE by default) / UA: корінь не прив'язаний до диска C
D = ROOT
TOKEN_ENV = "DANTE_GITHUB_TOKEN"
CHECKED = "Claude, 20.12.2026"

# ---------------------------------------------------------------- keys / ключі

SECRET_RE = re.compile(
    r"(?<![\w-])(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}|hf_[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,})"
    r"|(?i:(?:api[_-]?key|token|secret|password|пароль)\s*[=:]\s*)[^\s\"']{8,}")
_ENV_SECRET = re.compile(r"TOKEN|KEY|SECRET|PASSWORD|PASSWD|_PAT\b|CREDENTIAL", re.I)
# EN: stricter pattern for the readiness scan of files (2026-12-29). SECRET_RE above stays broad for redact(), but in
#     source code it matched lines like `token = os.environ.get(...)` or `SECRET = re.compile(...)`, so DANTE's own
#     code always had "secrets" and could never be published. Here a name=value pair counts only when the value looks
#     like a key: 12+ characters of letters, digits and -_+/.= with at least one digit and one letter, on one line.
# UA: суворіший зразок для перевірки файлів (29.12.2026). SECRET_RE лишається широким для redact(), але в коді він
#     ловив рядки на кшталт `token = os.environ.get(...)`, тож власний код Данте завжди мав «секрети» й ніколи не міг
#     бути опублікований. Тут пара назва=значення рахується, лише коли значення схоже на ключ.
SCAN_RE = re.compile(
    r"(?<![\w-])(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}|hf_[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,})"
    r"|(?i:(?<![A-Za-z0-9])(?:api[_-]?key|access[_-]?key|auth[_-]?token|token|secret|password|passwd|пароль)"
    r"(?![A-Za-z0-9]))[ \t]*[=:][ \t]*[\"']?(?=[A-Za-z0-9_\-+/.=]*\d)(?=[A-Za-z0-9_\-+/.=]*[A-Za-z])"
    r"[A-Za-z0-9_\-+/.=]{12,}")


def _is_test_path(rel: Path) -> bool:
    """EN: a file of the project's tests (fake keys there are examples, not leaks). / UA: файл тестів проєкту."""
    parts = [x.casefold() for x in rel.parts]
    name = parts[-1] if parts else ""
    return any(x in ("tests", "test", "testdata", "fixtures") for x in parts[:-1]) or name.startswith("test_") \
        or name.endswith(("_test.py", ".test.js", ".test.ts"))


def redact(text: str) -> str:
    """EN: hide every value of a secret-looking environment variable, every key-like string, and card data (see
           mask_cards). UA: приховати значення змінних середовища, схожих на секрети, усе, що схоже на ключ, і дані
           карток (див. mask_cards)."""
    t = str(text or "")
    for k, v in os.environ.items():
        if _ENV_SECRET.search(k) and v and len(v) >= 8 and v in t:
            t = t.replace(v, "***")
    return mask_cards(SECRET_RE.sub("***", t))


# ---------------------------------------------------------------- cards / картки
# EN: Mykola, 2026-12-29: high control over Kharakternyk, "because it is money and he will see my cards". A full card
#     number, CVV/CVC, PIN or a bank account number never reaches the ledger, journals, receipts or reports: a card
#     number (13-19 digits passing the Luhn check, spaces or dashes allowed) keeps only its last 4 digits, an IBAN
#     keeps the country and the last 4, CVV/PIN values become ***. Over-masking is the safe side.
# UA: Микола 29.12.2026: контроль високий, «бо то кошти, і він бачитиме мої карти». Повний номер картки, CVV/CVC, PIN
#     чи номер рахунку ніколи не потрапляють в облік, журнали, квитанції чи звіти: номер картки (13-19 цифр із
#     перевіркою Луна, можна з пробілами чи дефісами) лишає 4 останні цифри, IBAN — країну і 4 останні, CVV/PIN — ***.
_PAN_RE = re.compile(r"(?<![\d.,])\d(?:[ -]?\d){12,18}(?![\d.,]?\d)")
_IBAN_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2})\d{2}(?:[ ]?[A-Z0-9]){11,30}(?![A-Za-z0-9])")
_CVV_RE = re.compile(r"(?i)(?<![A-Za-zА-Яа-яІіЇїЄє])(cvv2?|cvc2?|cvn|cid|pin|пін|пін-код|код безпеки)"
                     r"(\s*(?:-?код)?\s*[:=]?\s*)\d{3,6}(?!\d)")


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def mask_cards(text: str) -> str:
    """EN: card number -> "**** 1234", IBAN -> "UA** … 1234", CVV/PIN value -> "***".
       UA: номер картки -> «**** 1234», IBAN -> «UA** … 1234», значення CVV/PIN -> «***»."""
    t = str(text or "")

    def pan(m):
        d = re.sub(r"\D", "", m.group(0))
        return f"**** {d[-4:]}" if 13 <= len(d) <= 19 and _luhn(d) else m.group(0)

    def iban(m):
        raw = re.sub(r"\s", "", m.group(0))
        return f"{m.group(1)}** **** {raw[-4:]}" if any(c.isdigit() for c in raw[4:]) else m.group(0)
    t = _CVV_RE.sub(lambda m: m.group(1) + m.group(2) + "***", t)
    t = _IBAN_RE.sub(iban, t)
    return _PAN_RE.sub(pan, t)


# ---------------------------------------------------------------- platforms / платформи

PLATFORMS = [
    {"key": "github", "name": "GitHub Releases", "aliases": ["github"], "kind": "сховище й завантаження",
     "start_fee": Decimal("0"), "currency": "USD", "recurring": "", "commission": "",
     "needs_account": False, "needs_terms": False, "auto": True,
     "url": "https://docs.github.com/en/repositories/releasing-projects-on-github",
     "checked": f"{CHECKED}: безкоштовно для публічних репозиторіїв, акаунт у тебе вже є",
     "fees": None},
    {"key": "itch", "name": "itch.io", "aliases": ["itch.io", "itch"], "kind": "магазин ігор і програм",
     "start_fee": Decimal("0"), "currency": "USD", "recurring": "",
     "commission": "частку платформи ставиш сам, можна 0% (itch.io/docs); плата платіжного сервісу — звірити",
     "needs_account": True, "needs_terms": True, "auto": False, "url": "https://itch.io/docs",
     "checked": f"{CHECKED}: itch.io/docs — «Set it to 10%, 30%, or even 0%»", "fees": None},
    {"key": "msstore", "name": "Microsoft Store (окремий розробник)", "aliases": ["microsoft store"],
     "kind": "магазин Windows", "start_fee": Decimal("0"), "currency": "USD", "recurring": "",
     "commission": "для програм із власною оплатою — звірити; чи є Україна серед ринків — звірити",
     "needs_account": True, "needs_terms": True, "auto": False,
     "url": "https://developer.microsoft.com/en-us/store/register",
     "checked": f"{CHECKED}: реєстрація окремого розробника безкоштовна з 10.09.2025 (перевірка Чумака)",
     "fees": None},
    {"key": "winget", "name": "Windows Package Manager (winget)", "aliases": ["winget", "windows package manager"],
     "kind": "каталог встановлення програм", "start_fee": Decimal("0"), "currency": "USD", "recurring": "",
     "commission": "", "needs_account": False, "needs_terms": True, "auto": False,
     "url": "https://github.com/microsoft/winget-pkgs",
     "checked": f"{CHECKED}: безкоштовно, маніфест подається запитом у репозиторій winget-pkgs (угода — твій крок)",
     "fees": None},
    {"key": "gumroad", "name": "Gumroad", "aliases": ["gumroad"], "kind": "продаж цифрових товарів",
     "start_fee": Decimal("0"), "currency": "USD", "recurring": "",
     "commission": "10% + $0.50 з прямого продажу і оплата картки (~2.9% + $0.30); 30% через Discover",
     "needs_account": True, "needs_terms": True, "auto": False, "url": "https://gumroad.com/pricing",
     "checked": f"{CHECKED}: checkoutpage.com/blog/gumroad-fees (2026)",
     "fees": {"commission_pct": Decimal("10"), "fixed": Decimal("0.50"), "processing_pct": Decimal("2.9"),
              "processing_fixed": Decimal("0.30"), "currency": "USD"}},
    {"key": "googleplay", "name": "Google Play", "aliases": ["google play"], "kind": "магазин Android",
     "start_fee": None, "currency": "USD", "recurring": "",
     "commission": "комісія магазину з продажів — звірити",
     "needs_account": True, "needs_terms": True, "auto": False, "url": "https://play.google.com/console/signup",
     "checked": f"{CHECKED}: одноразовий внесок за реєстрацію розробника, суму звірити на сторінці Google Play Console",
     "fees": None},
]


def platform(key: str) -> dict:
    for p in PLATFORMS:
        if p["key"] == key:
            return p
    raise KeyError(key)


def is_paid(p: dict) -> bool:
    """EN: a start fee (or an unknown one), a repeating charge or a commission makes a platform paid.
       UA: плата на старті (або невідома), повторювана оплата чи комісія роблять платформу платною."""
    return p["start_fee"] is None or p["start_fee"] > 0 or bool(p["recurring"]) or bool(p["commission"])


# ---------------------------------------------------------------- paths / шляхи

def _bad(name: str) -> bool:
    return any(x in name for x in ("..", "/", "\\", ":"))


def _title(name: str) -> str:
    n = (name or "").strip()
    return "Данте" if not n or n.casefold() in ("dante", "данте") else n


def _slug(name: str) -> str:
    return C._slug(_title(name))


def _folder(root: Path, name: str) -> Path:
    n = (name or "").strip()
    return Path(root) / "dante" if _title(n) == "Данте" else Path(root) / "projects" / n


def _out(root: Path, name: str = "") -> Path:
    p = Path(root) / "outbox" / "kharakternyk" / (_slug(name) if name is not None else "")
    p.mkdir(parents=True, exist_ok=True)
    return p


def _journal(root: Path, event: dict) -> None:
    p = Path(root) / "outbox" / "kharakternyk" / "journal.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    event = dict(event, ts=time.strftime("%Y-%m-%d %H:%M:%S"))
    with p.open("a", encoding="utf-8") as f:
        f.write(redact(json.dumps(event, ensure_ascii=False, default=str)) + "\n")


# ---------------------------------------------------------------- analysis / аналіз

TEXT_EXT = {".txt", ".md", ".py", ".json", ".toml", ".ini", ".cfg", ".env", ".yml", ".yaml", ".bat", ".ps1", ".js",
            ".ts", ".html", ".cmd", ".xml", ".csv", ""}
SKIP_DIRS = {".git", "dist", "node_modules", "__pycache__", ".venv", "venv", "build", ".pytest_cache", ".mypy_cache",
             ".ruff_cache", ".tox", ".idea", ".vscode"}


def _files(folder: Path, limit: int = 4000):
    n = 0
    for p in folder.rglob("*"):
        if any(part in SKIP_DIRS for part in p.relative_to(folder).parts[:-1]):
            continue
        if p.is_file():
            n += 1
            if n > limit:
                return
            yield p


def _glob(folder: Path, *patterns) -> list[Path]:
    out = []
    for pat in patterns:
        out += [p for p in folder.glob(pat) if p.is_file()]
    return out


def analyze(root: Path, name: str = "") -> dict | None:
    """EN: readiness checks of a finished project; None for a bad name. / UA: перевірки готовності; None — погана назва."""
    name = (name or "").strip()
    if _bad(name):
        return None
    folder = _folder(root, name)
    res = {"title": _title(name), "folder": str(folder), "missing": not folder.is_dir(), "checks": [], "passed": 0,
           "total": 0, "blockers": []}
    if res["missing"]:
        return res
    readme = _glob(folder, "README*", "readme*")
    text = ""
    for r in readme:
        try:
            text += r.read_text(encoding="utf-8", errors="replace")
        except Exception:
            pass
    prose = re.sub(r"(?m)^#.*$|[`*_>#\[\]()]", " ", text)
    prose = re.sub(r"\s+", " ", prose).strip()
    imgs = [p for p in _glob(folder, "*.png", "*.jpg", "*.jpeg", "*.gif", "*.webp", "screenshots/*", "docs/*.png",
                             "docs/*.jpg") if not p.name.casefold().startswith(("icon", "logo"))]
    secrets, test_hits = [], []
    for p in _files(folder):
        if p.suffix.casefold() not in TEXT_EXT or p.stat().st_size > 1_000_000:
            continue
        try:
            if SCAN_RE.search(p.read_text(encoding="utf-8", errors="replace")):
                rel = p.relative_to(folder)
                (test_hits if _is_test_path(rel) else secrets).append(str(rel))
        except Exception:
            continue
    version = bool(_glob(folder, "VERSION*", "version*")) or bool(re.search(r"\bv?\d+\.\d+(\.\d+)?\b", text)) or \
        any("version" in (q.read_text(encoding="utf-8", errors="replace") if q.is_file() else "")
            for q in _glob(folder, "pyproject.toml", "package.json"))
    checks = [
        ("readme", "Є README", bool(readme), "Додай README.md: що це, для кого, як встановити."),
        ("license", "Є ліцензія", bool(_glob(folder, "LICENSE*", "COPYING*", "LICENCE*")),
         "Додай файл LICENSE (наприклад, MIT), інакше люди не знають, що їм дозволено."),
        ("description", "Опис щонайменше 200 знаків", len(prose) >= 200,
         "Допиши в README 2-3 абзаци: що робить, для кого, чим краще за інші."),
        ("version", "Є номер версії", version, "Додай файл VERSION або номер версії в README (наприклад, 1.0.0)."),
        ("screenshots", "Є скріншоти", bool(imgs), "Додай 2-3 скріншоти головного вікна: магазини їх вимагають."),
        ("icon", "Є значок", bool(_glob(folder, "icon*", "*.ico", "logo*")), "Додай значок icon.png 512×512 і icon.ico."),
        ("tests", "Є тести", bool(_glob(folder, "test_*.py", "*_test.py", "tests/*")),
         "Додай хоча б кілька тестів: Залізниця вміє їх писати."),
        ("build", "Є збірка для людей", bool(_glob(folder, "dist/*.exe", "dist/*.zip", "dist/*.msi", "*.exe", "*.msi")
                                             or [p for p in _glob(folder, "*.zip")]),
         "Збери файл для людей (dist\\назва.zip або .exe), щоб було що завантажити."),
        ("privacy", "Є політика приватності", bool(_glob(folder, "PRIVACY*", "privacy*")),
         "Додай PRIVACY.md: магазини (Microsoft Store, Google Play) вимагають політику приватності."),
        ("changelog", "Є список змін", bool(_glob(folder, "CHANGELOG*", "CHANGES*", "RELEASE*")),
         "Додай CHANGELOG.md: що нового в кожній версії."),
        ("secrets", "Немає ключів у файлах", not secrets,
         "Прибери ключі з файлів: " + ", ".join(secrets[:5]) if secrets else ""),
    ]
    res["checks"] = [{"key": k, "label": lb, "ok": ok, "fix": "" if ok else fix} for k, lb, ok, fix in checks]
    res["passed"] = sum(1 for c in res["checks"] if c["ok"])
    res["total"] = len(res["checks"])
    res["blockers"] = [f"{s}: схоже на ключ або токен — прибери перед публікацією" for s in secrets[:10]]
    # EN: in tests a key-like string is usually a made-up example: not a blocker, but listed to check.
    # UA: у тестах схоже на ключ — зазвичай вигаданий приклад: не блокер, але в списку «перевірити».
    res["warnings"] = [f"{s}: у тестах є рядок, схожий на ключ — переконайся, що це вигаданий приклад"
                       for s in test_hits[:10]]
    return res


# ---------------------------------------------------------------- targets / цілі

def targets(root: Path, title: str) -> tuple[list[str], list[str]]:
    """EN: GitHub first, then platforms matched from Chumak's direction-4 places; unmatched Chumak names separately.
       UA: спершу GitHub, далі платформи з місць Чумака напрямку 4; місця Чумака без картки — окремо."""
    keys, unmatched = ["github"], []
    base = Path(root) / "outbox" / "chumak" / C._slug(_title(title))
    names = []
    try:
        # EN: Chumak's hand-over file first (spec chumak §5) / UA: спершу файл передачі від Чумака
        data = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
        names = [str(p.get("name", "")) for p in data.get("places", []) if int(p.get("direction", 0) or 0) == 4]
    except Exception:
        try:
            txt = base.with_suffix(".md").read_text(encoding="utf-8")
        except Exception:
            return keys, unmatched
        m = re.search(r"^###\s*4\.(.*?)(?=^###\s|\Z)", txt, re.M | re.S)
        names = re.findall(r"^####\s*\d+\.\s*«([^»]+)»", m.group(1), re.M) if m else []
    for name in [n for n in names if n.strip()]:
        nn = P.norm_name(name)
        hit = next((p["key"] for p in PLATFORMS if any(P.norm_name(a) in nn for a in p["aliases"])), None)
        if hit and hit not in keys:
            keys.append(hit)
        elif not hit:
            unmatched.append(name)
    return keys, unmatched


# ---------------------------------------------------------------- listing / опис

def _cut(text: str, n: int) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) <= n:
        return t
    t = t[:n]
    return (t.rsplit(" ", 1)[0] if " " in t else t).rstrip(" ,;:—-")


def listing(say, title: str, fx: str, key: str) -> dict:
    """EN: listing text by the model (JSON, 2 attempts) or a marked fallback; price is never from the model.
       UA: текст для платформи від моделі (JSON, 2 спроби) або позначений запасний; ціну модель не ставить."""
    p = platform(key)
    system = voice.system_prompt("kharakternyk", extra="Відповідай лише JSON, без пояснень.")
    prompt = (f"ФАКТИ ПРО ПРОЄКТ «{title}» (і тільки вони):\n{fx[:6000]}\n\nНапиши опис для платформи {p['name']} "
              f"({p['kind']}). Нічого не вигадуй: ні кількості користувачів, ні оцінок, ні цифр, яких немає у фактах. "
              "Ціну не пиши. Відповідай ЛИШЕ JSON: {\"name\": \"назва\", \"short\": \"до 80 знаків\", "
              "\"description\": \"2-4 абзаци\", \"tags\": [\"до 10 тегів\"], \"whats_new\": \"що нового\"}")
    for _ in range(2):
        d = P._json(say(system, prompt, max_tokens=2000)) if say else None
        if d and str(d.get("short", "")).strip() and str(d.get("description", "")).strip():
            out = {"name": _cut(d.get("name") or title, 60), "short": _cut(d["short"], 80),
                   "description": str(d["description"]).strip()[:4000],
                   "tags": [_cut(t, 30) for t in (d.get("tags") or []) if str(t).strip()][:10],
                   "whats_new": _cut(d.get("whats_new", ""), 500), "fallback": False}
            break
    else:
        first = next((ln.strip() for ln in (fx or "").splitlines() if ln.strip() and not ln.startswith(("#", "["))), "")
        sent = re.split(r"(?<=[.!?])\s", first)[0] if first else title
        out = {"name": title, "short": _cut(sent, 80), "description": first[:1500] or title, "tags": [],
               "whats_new": "", "fallback": True}
    out["price"] = "вирішує Микола"
    out["check"] = []
    nums = P.numbers_not_in_facts(out["short"] + "\n" + out["description"] + "\n" + out["whats_new"], fx)
    if nums:
        out["check"].append("цифри, яких немає у фактах: " + ", ".join(nums))
    rus = voice.find_russianisms(out["description"])
    if rus:
        out["check"].append("русизми: " + ", ".join(f"«{w}» → {fix}" for w, fix in rus[:6]))
    return out


# ---------------------------------------------------------------- actions & gate / дії й ворота

MYKOLA_ONLY = {"account": "створити акаунт", "terms": "прийняти умови платформи", "sign": "підписати",
               "tax_submit": "подати податковий звіт", "store_publish": "опублікувати в магазині або відповісти від "
               "свого імені"}


@dataclass
class Action:
    kind: str                       # publish | pay | account | terms | sign | tax_submit | store_publish
    platform: str
    what: str
    amount: Decimal | None = None
    currency: str = ""
    to: str = ""
    recurring: str = ""
    commission: str = ""


@dataclass
class Decision:
    status: str                     # allowed | stopped | mykola
    text: str
    action: Action | None = field(default=None, repr=False)


def _paid(a: Action) -> bool:
    return a.kind == "pay" or (a.amount is not None and a.amount > 0) or bool(a.recurring) or bool(a.commission)


def describe(a: Action) -> str:
    amount = f"{a.amount} {a.currency}".strip() if a.amount is not None else "суму не знаю"
    s = f"{a.what} ({a.platform}): {amount}, кому: {a.to or a.platform}, " + \
        (f"повторюється {a.recurring}" if a.recurring else "разово")
    return s + (f", комісія: {a.commission}" if a.commission else "")


def _wait(root: Path | None, line: str) -> None:
    if root is None:
        return
    p = Path(root) / "outbox" / "kharakternyk" / "waiting.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        old = p.read_text(encoding="utf-8")
    except Exception:
        old = "# Що чекає рішення Миколи\n\n"
    line = redact(line)
    if f"- {line}\n" not in old:
        p.write_text(old + f"- {line}\n", encoding="utf-8")


def gate(a: Action, confirm=None, root: Path | None = None) -> Decision:
    """EN: the one door for every action. Mykola's own steps -> "mykola"; paid -> two yes with the sum; free publish
           -> one yes; no one to ask -> "stopped". UA: єдині двері для кожної дії."""
    if a.kind in MYKOLA_ONLY:
        d = Decision("mykola", f"Це твій крок: {a.what} ({a.platform}). Я підготував усе; натиснути маєш ти сам.", a)
    elif _paid(a):
        desc = describe(a)
        if a.amount is None:
            d = Decision("stopped", f"Зупинився: {desc}. Суму не знаю — не платимо, доки не звіриш її на сайті.", a)
        elif confirm is None:
            d = Decision("stopped", f"Зупинився перед платним: {desc}. Дозволити можеш лише ти, двічі, у консолі "
                                    "(kharakternyk.bat publish ...).", a)
        elif not confirm(f"ПЛАТНО: {desc}. Дозволити? (1 з 2)"):
            d = Decision("stopped", f"Ти не дозволив: {desc}.", a)
        elif not confirm(f"ПОВТОРНЕ ПІДТВЕРДЖЕННЯ: {desc}. Точно дозволяєш? (2 з 2)"):
            d = Decision("stopped", f"Друге підтвердження не дано: {desc}.", a)
        else:
            d = Decision("allowed", f"Погоджено: {desc}. Платиш ти сам на сайті, бо Данте карток не має; потім запиши "
                                    "витрату: kharakternyk.bat витрата сума валюта джерело.", a)
            if root is not None:
                p = Path(root) / "outbox" / "kharakternyk" / "approvals.jsonl"
                p.parent.mkdir(parents=True, exist_ok=True)
                with p.open("a", encoding="utf-8") as f:
                    f.write(redact(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "approved": desc},
                                              ensure_ascii=False)) + "\n")
    else:
        if confirm is None:
            d = Decision("stopped", f"Чекає твого так: {a.what} ({a.platform}), безкоштовно.", a)
        elif confirm(f"Опублікувати безкоштовно: {a.what} ({a.platform})? Так чи ні."):
            d = Decision("allowed", f"Дозволено: {a.what} ({a.platform}).", a)
        else:
            d = Decision("stopped", f"Ти не дозволив: {a.what} ({a.platform}).", a)
    if d.status != "allowed":
        _wait(root, d.text)
    if root is not None:
        _journal(root, {"gate": d.status, "kind": a.kind, "platform": a.platform, "text": d.text})
    return d


# ---------------------------------------------------------------- prepare / підготувати

def _facts(root: Path, name: str) -> str:
    title, fx = C.project_facts(root, name)
    return fx


def actions_for(key: str, what: str = "розмістити проєкт") -> list[Action]:
    p = platform(key)
    acts = []
    if p["needs_account"]:
        acts.append(Action("account", p["name"], f"створити акаунт на {p['name']}"))
    if p["needs_terms"]:
        acts.append(Action("terms", p["name"], f"прийняти умови {p['name']}"))
    if p["start_fee"] is None or p["start_fee"] > 0 or p["recurring"]:
        acts.append(Action("pay", p["name"], f"плата за реєстрацію на {p['name']}", amount=p["start_fee"],
                           currency=p["currency"], to=p["name"], recurring=p["recurring"]))
    acts.append(Action("publish", p["name"], what, amount=Decimal("0"), currency=p["currency"], to=p["name"],
                       commission=p["commission"]))
    return acts


def prepare(root: Path, name: str, key: str, say=None) -> list[Action]:
    """EN: write listing.md and steps.md for one platform; return its actions. / UA: пакет для однієї платформи."""
    title = _title(name)
    p = platform(key)
    lst = listing(say, title, _facts(root, name), key)
    base = _out(root, name) / key
    base.mkdir(parents=True, exist_ok=True)
    body = [f"# {lst['name']} — {p['name']}", "", f"**Коротко:** {lst['short']}", "", lst["description"], "",
            "**Теги:** " + (", ".join(lst["tags"]) or "—"), f"**Що нового:** {lst['whats_new'] or '—'}",
            f"**Ціна:** {lst['price']}"]
    if lst["fallback"]:
        body.append("\n⚠️ Модель не дала опису — це перший абзац README; допиши.")
    if lst["check"]:
        body += ["", "## Перевірити"] + [f"- {c}" for c in lst["check"]]
    (base / "listing.md").write_text(redact("\n".join(body)) + "\n", encoding="utf-8")
    acts = actions_for(key)
    steps = [f"# Що натиснути на {p['name']} — робиш ти сам", "", f"Сторінка: {p['url']}", f"Умови: {p['checked']}", ""]
    n = 1
    if p["needs_account"]:
        steps.append(f"{n}. Створи акаунт на {p['name']} (своя пошта; акаунт створюєш ти сам, я цього не роблю).")
        n += 1
    if p["needs_terms"]:
        steps.append(f"{n}. Прочитай і прийми умови {p['name']} — це твоє рішення; особливо про комісію й виплати.")
        n += 1
    if is_paid(p):
        steps.append(f"{n}. Платне або з комісією: {p['commission'] or 'плата за реєстрацію'} — лише якщо ти згоден.")
        n += 1
    steps += [f"{n}. Створи сторінку проєкту й встав текст із listing.md.",
              f"{n + 1}. Завантаж файл збірки з dist і скріншоти; ціну став ти сам.",
              f"{n + 2}. Напиши мені посилання на сторінку — я почну стежити за нею."]
    if p["auto"]:
        steps.insert(5, "Ця платформа може публікуватись автоматично: kharakternyk.bat publish назва github "
                        "(спитає твого так).")
    (base / "steps.md").write_text("\n".join(steps) + "\n", encoding="utf-8")
    return acts


# ---------------------------------------------------------------- publishing / публікація

def _http(method: str, url: str, headers: dict, body):
    import urllib.error
    import urllib.request
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode("utf-8", errors="replace")
            return r.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8", errors="replace"))
        except Exception:
            return e.code, {}


def _version(folder: Path) -> str:
    for f in _glob(folder, "VERSION*"):
        v = f.read_text(encoding="utf-8", errors="replace").strip().splitlines()[:1]
        if v and re.fullmatch(r"v?[\w.\-]{1,30}", v[0].strip()):
            return v[0].strip().lstrip("v")
    return time.strftime("%Y.%m.%d")


def publish_github(repo: str, tag: str, title: str, body: str, files: list[Path], token: str, http=_http) -> dict:
    """EN: create a GitHub release and upload the build files. / UA: створити реліз на GitHub і додати файли збірки."""
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "DANTE",
         "X-GitHub-Api-Version": "2022-11-28"}
    st, js = http("POST", f"https://api.github.com/repos/{repo}/releases", dict(h, **{"Content-Type": "application/json"}),
                  {"tag_name": tag, "name": title, "body": body, "draft": False})
    if st not in (200, 201) or not isinstance(js, dict) or not js.get("html_url"):
        msg = redact(str((js or {}).get("message", "")) if isinstance(js, dict) else "")[:200]
        hint = {401: "токен не підходить або протермінований — створи новий і поклади в DANTE_GITHUB_TOKEN",
                403: "токену бракує права contents: write для цього репозиторію",
                404: "репозиторій не знайдено або токен його не бачить — перевір kharakternyk.json",
                422: f"реліз або тег {tag} уже є — підніми версію у файлі VERSION"}.get(st, "")
        return {"ok": False, "error": f"GitHub відповів {st}" + (f": {hint}" if hint else "") +
                (f" ({msg})" if msg else "")}
    up = str(js.get("upload_url", "")).split("{", 1)[0]
    assets = []
    for f in files:
        from urllib.parse import quote
        s2, j2 = http("POST", f"{up}?name={quote(f.name)}", dict(h, **{"Content-Type": "application/octet-stream"}),
                      f.read_bytes())
        assets.append({"file": f.name, "ok": s2 in (200, 201)})
    return {"ok": True, "url": js["html_url"], "assets": assets}


def _published(root: Path, name: str) -> list[dict]:
    try:
        return json.loads((_out(root, name) / "published.json").read_text(encoding="utf-8"))
    except Exception:
        return []


def publish(root: Path, name: str, key: str, confirm=None, http=None, say=None) -> dict:
    """EN: prepare + gate + (GitHub only) publish. Returns {"status": published|manual|stopped, ...}.
       UA: підготувати + ворота + (лише GitHub) опублікувати."""
    a = analyze(root, name)
    if a is None:
        return {"status": "stopped", "text": "Погана назва проєкту."}
    if a["missing"]:
        return {"status": "stopped", "text": f"Не знайшов теки проєкту: {a['folder']}."}
    if a["blockers"]:
        return {"status": "stopped", "text": "Знайшов схожий на секрет вміст: " + "; ".join(a["blockers"]) +
                ". Не публікую, доки не приберуть."}
    acts = prepare(root, name, key, say=say)
    p = platform(key)
    base = _out(root, name) / key
    if p["auto"] and key == "github":
        folder = _folder(root, name)
        try:
            repo = json.loads((folder / "kharakternyk.json").read_text(encoding="utf-8")).get("github_repo", "")
        except Exception:
            repo = ""
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
            return {"status": "stopped", "text": f"Не знаю репозиторію: поклади в {folder}\\kharakternyk.json рядок "
                                                 "{\"github_repo\": \"власник/назва\"}."}
        token = os.environ.get(TOKEN_ENV, "")
        if not token:
            return {"status": "stopped", "text": f"Немає {TOKEN_ENV} у змінних середовища (токен GitHub з правом "
                                                 "contents). У файли його не кладемо."}
        tag = "v" + _version(folder)
        d = gate(Action("publish", "GitHub", f"реліз {tag} у {repo}"), confirm=confirm, root=root)
        if d.status != "allowed":
            return {"status": "stopped", "text": d.text}
        files = _glob(folder, "dist/*.exe", "dist/*.zip", "dist/*.msi")
        body = (base / "listing.md").read_text(encoding="utf-8")
        r = publish_github(repo, tag, f"{_title(name)} {tag}", body, files, token, http=http or _http)
        _journal(root, {"publish": "github", "ok": r.get("ok"), "url": r.get("url", ""), "error": r.get("error", "")})
        if not r.get("ok"):
            return {"status": "stopped", "text": redact(r.get("error", "помилка"))}
        rec = _published(root, name)
        rec.append({"platform": "github", "url": r["url"], "repo": repo, "tag": tag, "day": date.today().isoformat()})
        (_out(root, name) / "published.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        bad = [x["file"] for x in r["assets"] if not x["ok"]]
        text = f"Опубліковано реліз {tag}: {r['url']}."
        if not r["assets"]:
            text += " Файлів збірки в dist не знайшов, тож у релізі лише код; збери dist і випусти наступну версію."
        else:
            text += f" Файлів завантажено {len(r['assets']) - len(bad)} з {len(r['assets'])}."
            if bad:
                text += " Не завантажились: " + ", ".join(bad) + " — додай їх на сторінці релізу вручну."
        return {"status": "published", "url": r["url"], "assets": r["assets"], "text": text}
    decisions = [gate(x, confirm=confirm, root=root) for x in acts if x.kind not in MYKOLA_ONLY]
    mine = [gate(x, root=root) for x in acts if x.kind in MYKOLA_ONLY]
    stopped = [d for d in decisions if d.status == "stopped"]
    if stopped:
        return {"status": "stopped", "text": " ".join(d.text for d in stopped), "steps": str(base / "steps.md")}
    return {"status": "manual", "text": "Пакет готовий; кроки — твої: " + "; ".join(d.action.what for d in mine),
            "steps": str(base / "steps.md")}


# ---------------------------------------------------------------- watch / супровід

def watch(root: Path, name: str = "", fetch=P.check_url, http=None, say=None) -> dict:
    """EN: check every published listing, compare with the previous snapshot, propose improvements.
       UA: перевірити кожне розміщення, порівняти з минулим знімком, запропонувати покращення."""
    title = _title(name)
    a = analyze(root, name) or {"checks": []}
    gaps = [c["fix"] for c in a.get("checks", []) if not c["ok"] and c["key"] != "secrets"]
    pubs = _published(root, name)
    wpath = _out(root, name) / "watch.jsonl"
    prev = {}
    try:
        for line in wpath.read_text(encoding="utf-8").splitlines():
            for l in json.loads(line).get("listings", []):
                prev[l["platform"]] = l
    except Exception:
        pass
    if not pubs:
        return {"listings": [], "ideas": gaps[:5], "check": [],
                "summary": f"Проєкт «{title}» ще ніде не розміщено, тож стежити нема за чим; спершу розміщення."}
    listings, ideas = [], []
    for pub in pubs:
        st = fetch(pub.get("url", "")) if pub.get("url") else "unknown"
        row = {"platform": pub["platform"], "url": pub.get("url", ""), "link": st, "downloads": None, "delta": None}
        if pub["platform"] == "github" and pub.get("repo"):
            h = {"Accept": "application/vnd.github+json", "User-Agent": "DANTE"}
            if os.environ.get(TOKEN_ENV):
                h["Authorization"] = f"Bearer {os.environ[TOKEN_ENV]}"
            try:
                code, js = (http or _http)("GET", f"https://api.github.com/repos/{pub['repo']}/releases", h, None)
                if code == 200 and isinstance(js, list):
                    row["downloads"] = sum(int(x.get("download_count", 0)) for r in js for x in r.get("assets", []))
            except Exception:
                pass
        old = prev.get(row["platform"])
        if old and row["downloads"] is not None and old.get("downloads") is not None:
            row["delta"] = row["downloads"] - old["downloads"]
        if st == "dead":
            ideas.append(f"{row['platform']}: посилання не відкривається — перевір сторінку на платформі.")
        if row["delta"] == 0:
            ideas.append(f"{row['platform']}: завантаження не зросли з минулої перевірки ({row['downloads']}) — "
                         "онови опис, теги чи скріншоти.")
        listings.append(row)
    ideas += gaps[:4]
    check = []
    if say:
        data = json.dumps({"listings": listings, "gaps": gaps}, ensure_ascii=False)
        d = P._json(say(voice.system_prompt("kharakternyk", extra="Відповідай лише JSON."),
                        f"ДАНІ ПРО РОЗМІЩЕННЯ «{title}»:\n{data}\n\nЗапропонуй до 3 конкретних покращень, що "
                        "спираються лише на ці дані; нічого платного. JSON: {\"ideas\": [\"...\"]}", max_tokens=800))
        for idea in ((d or {}).get("ideas") or [])[:3]:
            idea = P._one_line(str(idea))[:300]
            if not idea:
                continue
            nums = P.numbers_not_in_facts(idea, data)
            if nums:
                check.append(f"пропозиція моделі з цифрами без підстав ({', '.join(nums)}): {idea}")
            else:
                ideas.append("пропозиція моделі: " + idea)
    snap = {"day": time.strftime("%Y-%m-%d %H:%M"), "listings": listings}
    with wpath.open("a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False) + "\n")
    ok = sum(1 for l in listings if l["link"] == "ok")
    dl = sum(l["downloads"] or 0 for l in listings)
    summary = (f"Проєкт «{title}» розміщено на {len(listings)} "
               f"{voice.plural(len(listings), ('платформі', 'платформах', 'платформах'))}, сторінки відкриваються на "
               f"{ok}; завантажень на GitHub {dl}.")
    _journal(root, {"watch": title, "listings": len(listings), "ok": ok})
    return {"listings": listings, "ideas": ideas, "check": check, "summary": summary}


# ---------------------------------------------------------------- report / звіт

def _write_report(root: Path, name: str, text: str) -> None:
    text = redact(text)
    out = Path(root) / "outbox"
    out.mkdir(parents=True, exist_ok=True)
    (out / "kharakternyk-report.md").write_text(text, encoding="utf-8")
    if name is not None:
        (_out(root, name) / "report.md").write_text(text, encoding="utf-8")


def report(root: Path = D, name: str = "", say=None, fetch=P.check_url, rate=None, today: date | None = None) -> dict:
    """EN: the full report: readiness, where, what waits for Mykola, his steps, watch, money, tax deadlines.
       UA: повний звіт: готовність, куди, що чекає рішення, твої кроки, супровід, гроші, податкові строки."""
    today = today or date.today()
    day = time.strftime("%Y-%m-%d %H:%M")
    a = analyze(root, name)
    title = _title(name)
    if a is None:
        _write_report(root, None, f"# Характерник — {day}\n\nПогана назва проєкту: «{name}».\n")
        return {"passed": 0, "total": 0, "blockers": [], "targets": [], "stopped": 0, "mykola": 0}
    if a["missing"]:
        _write_report(root, None, f"# Характерник — {title} — {day}\n\nЯ не знайшов теки проєкту «{title}» ({a['folder']}). "
                                  f"Поклади проєкт у {root / 'projects' / title} і запусти ще раз.\n")
        return {"passed": 0, "total": 0, "blockers": [], "targets": [], "stopped": 0, "mykola": 0}
    say = say or P._default_say()
    keys, unmatched = targets(root, name)
    stops, mine, checks = [], [], []
    for k in keys:
        for act in prepare(root, name, k, say=say):
            d = gate(act, confirm=None, root=root)
            (mine if d.status == "mykola" else stops).append(d.text)
        lst_check = (_out(root, name) / k / "listing.md").read_text(encoding="utf-8")
        if "## Перевірити" in lst_check:
            checks.append(f"{platform(k)['name']}: у тексті є що звірити (listing.md).")
    pct = round(100 * a["passed"] / a["total"]) if a["total"] else 0
    st = M.settings(root)
    group = int(st.get("fop_group") or 3)
    up = F.upcoming(today, 30, group)
    first = (f"Проєкт «{title}» готовий до розміщення на {pct}%: пройдено {a['passed']} з {a['total']} перевірок.")
    if a["blockers"]:
        first += " Є блокер: схоже на ключ у файлах, тож публікацію зупинено."
    first += (f" Пакети підготовлено для {len(keys)} "
              f"{voice.plural(len(keys), ('платформи', 'платформ', 'платформ'))}; твого рішення потребують дій: "
              f"{len(stops)}.")
    if up:
        first += f" Найближчий податковий строк {up[0]['date'].strftime('%d.%m.%Y')}: {up[0]['what']}."
    body = [f"# Характерник — {title} — {day}", "", first, "", "---", "", "## Готовність"]
    body += [f"- {'✅' if c['ok'] else '❌'} {c['label']}" + ("" if c["ok"] else f" — {c['fix']}") for c in a["checks"]]
    body += [f"- ⛔ {b}" for b in a["blockers"]]
    body += ["", "## Куди", "| платформа | на старті | комісія | хто публікує | джерело |", "|---|---|---|---|---|"]
    for p in PLATFORMS:
        fee = "безкоштовно" if p["start_fee"] == 0 else ("суму звірити" if p["start_fee"] is None else
                                                         f"{p['start_fee']} {p['currency']}")
        mark = " (ціль)" if p["key"] in keys else ""
        body.append(f"| {p['name']}{mark} | {fee} | {p['commission'] or 'немає'} | "
                    f"{'Данте, з твоїм так' if p['auto'] else 'ти сам за моїм пакетом'} | {p['checked']} |")
    body += ["", "## Що чекає твого рішення"] + [f"- {s}" for s in stops]
    paid = [p for p in PLATFORMS if is_paid(p)]
    body += ["", "Платні або з комісією — лише з твоєї згоди, двічі: " +
             "; ".join(f"{p['name']} ({'суму звірити' if p['start_fee'] is None else p['commission'] or p['start_fee']})"
                       for p in paid) + "."]
    body += ["", "## Твої кроки"] + [f"- {s}" for s in dict.fromkeys(mine)]
    for y in (today.year, today.year + 1):
        if y in M.PROPOSED and y != M.TAX_2026["year"] and (y == today.year or today.month == 12) and \
                not (Path(root) / "money" / f"tax-rates-{y}.json").exists():
            body.append(f"- Ставки ФОП на {y} я підготував і звірив за двома джерелами; без твого підтвердження податки "
                        f"на {y} не рахую. Переглянь і підтверди: kharakternyk.bat ставки {y}.")
    if not st.get("fop_group"):
        body.append("- ФОП: групу не вказано. Якщо ФОП ще немає — план відкриття: kharakternyk.bat fop "
                    "(підписуєш у Дії сам).")
    w = _published(root, name)
    body += ["", "## Супровід", f"Розміщень: {len(w)}." + (" Перевірка: kharakternyk.bat watch " + (name or "")
                                                          if w else " Стежити почну після першого розміщення.")]
    money = M.money_report(root, rate=rate, today=today)
    body += ["", "## Гроші", money.split("\n\n")[1].strip() if "\n\n" in money else money.strip(),
             "Повний звіт: outbox\\kharakternyk-money.md."]
    body += ["", "## Податкові строки (30 днів)", F.calendar_text(today, group, 30)]
    checks += a.get("warnings", [])
    if unmatched:
        checks.append("Чумак радить ще: " + ", ".join(unmatched) + " — картки немає, розмісти вручну.")
    checks.append("Ставки, комісії й умови платформ звірені на дату в таблиці; перед кроком звір на сайті.")
    body += ["", "## Перевірити"] + [f"- {c}" for c in checks]
    body += ["", "Нічого не опубліковано. Нічого не оплачено. Нічого не подано."]
    _write_report(root, name, "\n".join(body) + "\n")
    return {"passed": a["passed"], "total": a["total"], "blockers": a["blockers"], "targets": keys,
            "stopped": len(stops), "mykola": len(mine)}


def run(project: str = "", about: str = "") -> dict:
    """EN: entry for the web window's "build a report" button (webform.ROLE_WINDOWS). / UA: для кнопки вікна."""
    st = report(D, project)
    try:
        from dante import kharakternyk_apps as A
        A.apps_report(D)
    except Exception:
        pass
    return st


# ---------------------------------------------------------------- console / консоль

def _console_confirm(q: str) -> bool:
    if not sys.stdin or not sys.stdin.isatty():
        return False
    try:
        return input(q + " Напиши «так» або «ні»: ").strip().casefold() in ("так", "yes")
    except EOFError:
        return False


def _opt(argv: list, flag: str, default: str = "") -> str:
    if flag in argv:
        i = argv.index(flag)
        val = argv[i + 1] if i + 1 < len(argv) else default
        del argv[i:i + 2]
        return val
    return default


def main(argv=None, root: Path = D) -> int:
    """EN: python -m dante.kharakternyk [project] | publish | watch | дохід | витрата | гроші | ціна | fop | календар |
           декларація | ставки [рік] | податки-стеження | симулятор [подати [рік] [квартал] [--нова] | журнал] |
           застосунки | застосунок-додати. UA: команди Характерника."""
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0].casefold() if argv else ""
    try:
        if cmd in ("дохід", "витрата", "income", "expense"):
            project, note, day = _opt(argv, "--project"), _opt(argv, "--note"), _opt(argv, "--date") or None
            if len(argv) < 4:
                print("Як: kharakternyk.bat дохід 100 UAH джерело [--project назва] [--note текст] [--date 2026-10-05]")
                return 2
            r = M.add_entry(root, argv[0], argv[1], argv[2], " ".join(argv[3:]), project, note, day)
            print(f"Записав: {'дохід' if r['kind'] == 'income' else 'витрата'} {r['amount']} {r['currency']}, "
                  f"{r['source']}, {r['day']}.")
            return 0
        if cmd == "гроші":
            y = int(argv[1]) if len(argv) > 1 else None
            q = int(argv[2]) if len(argv) > 2 else None
            print(M.money_report(root, y, q))
            return 0
        if cmd == "ціна":
            costs, taxp = _opt(argv, "--costs", "0"), _opt(argv, "--tax", "0")
            price, key = M._dec(argv[1], "ціна"), argv[2]
            fees = platform(key).get("fees")
            if not fees:
                print(f"Комісію {platform(key)['name']} у таблиці не маю — рахую без неї, звір на сайті.")
                fees = {"commission_pct": 0, "fixed": 0, "processing_pct": 0, "processing_fixed": 0, "currency": "?"}
            u = M.unit_economics(price, fees["commission_pct"], fees["fixed"], fees["processing_pct"],
                                 fees["processing_fixed"], M._dec(taxp, "податок"))
            be = M.breakeven(M._dec(costs, "витрати"), u["net"])
            print(f"З продажу за {u['price']} лишається чистими {u['net']} (платформа й оплата {u['fees']}, податок "
                  f"{u['tax']}). " + (f"Щоб покрити {costs} витрат на місяць, треба {be} "
                                      f"{voice.plural(be, ('продаж', 'продажі', 'продажів'))}." if be else
                                      "Продаж нічого не лишає — ціна замала." if be is None else ""))
            return 0
        if cmd == "fop":
            print(F.prepare_opening(root, " ".join(argv[1:])))
            return 0
        if cmd == "календар":
            print(F.calendar_text(group=int(M.settings(root).get("fop_group") or 3), days=90))
            return 0
        if cmd == "декларація":
            print(F.declaration_draft(root, int(argv[1]) if len(argv) > 1 else None,
                                      int(argv[2]) if len(argv) > 2 else None))
            return 0
        if cmd == "ставки":
            r = M.confirm_rates(root, int(argv[1]) if len(argv) > 1 else date.today().year, confirm=_console_confirm)
            print(r["text"])
            return 0 if r["written"] else 1
        if cmd == "симулятор":
            from dante import kharakternyk_cabinet as CAB
            new = "--нова" in argv
            argv = [a for a in argv if a != "--нова"]
            sub = argv[1].casefold() if len(argv) > 1 else "журнал"
            if sub == "подати":
                r = CAB.file(root, int(argv[2]) if len(argv) > 2 else None, int(argv[3]) if len(argv) > 3 else None,
                             confirm=_console_confirm, kind="звітна нова" if new else "звітна")
                print(r["text"])
                return 0 if r["status"] == "filed" else 1
            print(CAB.simulator(root).journal_text())
            return 0
        if cmd == "податки-стеження":
            print(F.watch_sources(root)["summary"])
            return 0
        if cmd == "застосунки":
            from dante import kharakternyk_apps as A
            print(A.apps_report(root, say=P._default_say()))
            return 0
        if cmd == "застосунок-додати":
            from dante import kharakternyk_apps as A
            a = A.add_app(root, argv[1], argv[2] if len(argv) > 2 else "")
            print(f"Додав на супровід: {a['name']} ({a['package'] or 'пакет не вказано'}). Дані клади в "
                  f"C:\\DANTE\\apps\\{a['key']}\\reviews, crashes, stats.")
            return 0
        if cmd == "publish":
            r = publish(root, argv[1], argv[2], confirm=_console_confirm)
            print(r.get("text") or r)
            return 0
        if cmd == "watch":
            r = watch(root, argv[1] if len(argv) > 1 else "")
            print(r["summary"] + ("\n" + "\n".join("- " + i for i in r["ideas"]) if r["ideas"] else ""))
            return 0
        st = report(root, argv[0] if argv else "")
        print(st)
        return 0
    except ValueError as e:
        print(f"Не записав: {e}.")
        return 2
    except (KeyError, IndexError) as e:
        print(f"Не зрозумів команду ({e}). Дивись kharakternyk.bat без аргументів.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
