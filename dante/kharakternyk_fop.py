"""
kharakternyk_fop.py — FOP part of Kharakternyk: opening a FOP, the tax calendar and reminders, declaration drafts,
                      notes for income from abroad, watching the official sources.
kharakternyk_fop.py — ФОП-частина Характерника: відкриття ФОП, податковий календар і нагадування, чернетки
                      декларацій, нотатки про дохід з-за кордону, стеження за офіційними джерелами.

EN: Spec docs/SPEC-2026-12-20-kharakternyk.md §11. The law requires Mykola's own signature (Diia.Pidpys or a qualified
    e-signature) for registering a FOP and for every declaration, so this module prepares everything up to the
    signature and stops with "what to sign and where". Dates are computed in code twice (two ways) and every item
    keeps its source and "check" mark; holidays are not known to the code, only weekends. No personal data is stored.
UA: Закон вимагає підпису самого Миколи (Дія.Підпис або КЕП) для реєстрації ФОП і кожної декларації, тож модуль готує
    все до підпису і зупиняється з описом, що підписати й де. Дати рахуються в коді двічі (двома способами), кожен
    пункт має джерело й позначку «звірити»; свят код не знає, лише вихідні. Особистих даних не зберігаємо.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from dante import kharakternyk_money as M

from dante.paths import ROOT  # EN: portable root (C:\\DANTE by default) / UA: корінь не прив'язаний до диска C
D = ROOT

DIIA_FOP = "https://diia.gov.ua/services/reyestraciya-fop"
SRC_G3 = M.TAX_2026["sources"]["deadlines group 3: declaration 40 days, payment 10 days after"]
SRC_G12 = M.TAX_2026["sources"]["deadlines groups 1, 2: single tax and military by the 20th of the current month"]
SRC_ESV = "Закон про ЄСВ, ст. 9: за себе — до 20 числа місяця після кварталу (звірити)"
SRC_YEAR = "ПКУ п. 49.18.3: річна декларація — 60 днів після року (звірити: брошура ДПС посилається на річний строк)"

# EN: official sources watched for changes (a change is a signal to check, never a rate).
# UA: офіційні джерела, за якими стежимо (зміна — сигнал звірити, а не нова ставка).
SOURCES = [
    ("https://zakon.rada.gov.ua/laws/show/2755-17", "Податковий кодекс України"),
    ("https://zakon.rada.gov.ua/laws/show/2464-17", "Закон про збір та облік єдиного внеску (ЄСВ)"),
]

WORLD = [
    "Дохід в іноземній валюті ФОП рахує в гривнях за офіційним курсом НБУ на день надходження (так рахує облік "
    "Характерника; звірити з чинною редакцією ПКУ).",
    "Іноземні платформи можуть попросити податкову форму (наприклад, W-8BEN для платформ зі США), щоб застосувати "
    "договір про уникнення подвійного оподаткування; заповнює й підписує її Микола сам, звірити умови на платформі.",
    "Хто сплачує ПДВ чи податок з продажу покупця в іншій країні, залежить від платформи (деякі магазини роблять це "
    "самі як посередник); звірити на сторінці кожної платформи перед розміщенням.",
    "Для виплат з-за кордону потрібен валютний рахунок ФОП; комісії банку й платіжних сервісів записуй як витрати; "
    "умови звірити в банку.",
]


# ---------------------------------------------------------------- opening / відкриття

def opening_plan(about: str = "") -> list[dict]:
    """EN: steps to open a FOP; `who` is Характерник (prepared) or Микола (signs, submits). / UA: кроки відкриття ФОП."""
    return [
        {"what": "Підготувати опис діяльності й підібрати КВЕД для програм: 62.01 «Комп'ютерне програмування», "
                 "58.29 «Видання іншого програмного забезпечення» (звірити в класифікаторі КВЕД перед поданням)",
         "who": "Характерник", "check": True},
        {"what": "Порівняти групи єдиного податку для твого доходу (kharakternyk.bat гроші) і запропонувати групу; "
                 "для продажу програм через платформи зазвичай розглядають 3 групу (звірити обмеження щодо видів "
                 "діяльності й покупців)", "who": "Характерник", "check": True},
        {"what": f"Відкрити послугу «Реєстрація ФОП» у Дії ({DIIA_FOP}), вписати свої дані, обрати КВЕД і одразу "
                 "подати заяву на єдиний податок; державна реєстрація безкоштовна (звірити на сторінці послуги)",
         "who": "Микола", "check": True},
        {"what": "Підписати заяву своїм Дія.Підписом або КЕП і подати — цього за тебе не робить ніхто, це вимога "
                 "закону", "who": "Микола", "check": False},
        {"what": "Відкрити рахунок ФОП у банку, а для виплат із платформ — валютний рахунок (умови й комісії звірити "
                 "в банку)", "who": "Микола", "check": True},
        {"what": "Після реєстрації: записати групу й ставку в money\\settings.json (fop_group, для 1-2 груп ще "
                 "single_tax_month від місцевої ради), увімкнути нагадування строків (kharakternyk.bat календар)",
         "who": "Характерник", "check": False},
    ]


def prepare_opening(root: Path = D, about: str = "") -> str:
    """EN: outbox\\kharakternyk\\fop\\opening.md with placeholders, no personal data. / UA: план відкриття без особистих даних."""
    steps = opening_plan(about)
    lines = ["# Відкриття ФОП — план Характерника", "",
             "Я готую все до підпису; підписуєш і подаєш ти сам у Дії — це вимога закону. Реєстрація ФОП "
             "безкоштовна (звірити на сторінці послуги).", ""]
    if about.strip():
        lines += [f"Діяльність зі слів автора: {about.strip()[:500]}", ""]
    lines += ["## Кроки"]
    for i, s in enumerate(steps, 1):
        lines.append(f"{i}. **{s['who']}:** {s['what']}" + (" — звірити." if s["check"] else "."))
    lines += ["", "## Дані, які впишеш сам (я їх не зберігаю)",
              "- ПІБ: [впишеш сам у Дії]", "- ІПН (РНОКПП): [впишеш сам у Дії]",
              "- Адреса реєстрації: [впишеш сам у Дії]", "- Контактний телефон і пошта: [впишеш сам у Дії]", "",
              "## Що натиснути, коли будеш готовий",
              f"1. Відкрий {DIIA_FOP} і увійди.", "2. Обери КВЕД зі списку вище і групу єдиного податку.",
              "3. Перевір дані й натисни підписати своїм Дія.Підписом або КЕП.",
              "4. Напиши мені «ФОП відкрито, група N» — я запишу групу й почну рахувати строки."]
    text = "\n".join(lines) + "\n"
    out = Path(root) / "outbox" / "kharakternyk" / "fop"
    out.mkdir(parents=True, exist_ok=True)
    (out / "opening.md").write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------- calendar / календар

def _workday(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _plus(d: date, n: int) -> date:
    """EN: add n days two independent ways; disagreement is a bug -> raise. / UA: двома способами; розбіжність — помилка."""
    a = d + timedelta(days=n)
    b = d
    for _ in range(n):
        b = date.fromordinal(b.toordinal() + 1)
    if a != b:
        raise ValueError("дати не збіглися — розрахунок зупинено")
    return a


def _q_end(year: int, q: int) -> date:
    return {1: date(year, 3, 31), 2: date(year, 6, 30), 3: date(year, 9, 30), 4: date(year, 12, 31)}[q]


def tax_calendar(year: int, group: int = 3) -> list[dict]:
    """EN: deadlines falling in `year` for FOP groups 1-3. / UA: строки, що припадають на `year`, для груп 1-3."""
    out = []

    def item(kind, q, y, d, what, src):
        out.append({"kind": kind, "quarter": q, "year": y, "date": _workday(d), "what": what, "who": "Микола",
                    "source": src, "check": True})
    if group == 3:
        for q, y in ((4, year - 1), (1, year), (2, year), (3, year)):
            raw = _plus(_q_end(y, q), 40)
            item("declaration", q, y, raw, f"подати декларацію ФОП 3 групи за {q} квартал {y} (підписуєш сам)", SRC_G3)
            item("payment", q, y, _plus(raw, 10), f"сплатити єдиний податок і військовий збір за {q} квартал {y}",
                 SRC_G3)
    elif group in (1, 2):
        item("declaration", 4, year - 1, _plus(date(year - 1, 12, 31), 60),
             f"подати річну декларацію ФОП {group} групи за {year - 1} (підписуєш сам)", SRC_YEAR)
        for m in range(1, 13):
            item("monthly", (m - 1) // 3 + 1, year, date(year, m, 20),
                 f"сплатити єдиний податок і військовий збір за {m:02d}.{year} (авансом)", SRC_G12)
    else:
        return []
    for q, y, d in ((4, year - 1, date(year, 1, 20)), (1, year, date(year, 4, 20)), (2, year, date(year, 7, 20)),
                    (3, year, date(year, 10, 20))):
        item("esv", q, y, d, f"сплатити ЄСВ за себе за {q} квартал {y}", SRC_ESV)
    out.sort(key=lambda x: x["date"])
    return out


def upcoming(today: date | None = None, days: int = 45, group: int = 3) -> list[dict]:
    """EN: deadlines within `days`, with days_left. / UA: строки в межах `days`, з кількістю днів, що лишились."""
    today = today or date.today()
    out = []
    for y in (today.year, today.year + 1):
        for c in tax_calendar(y, group):
            left = (c["date"] - today).days
            if 0 <= left <= days:
                out.append(dict(c, days_left=left))
    out.sort(key=lambda x: x["date"])
    return out


def calendar_text(today: date | None = None, group: int = 3, days: int = 45) -> str:
    up = upcoming(today, days, group)
    if not up:
        return f"Найближчі {days} днів податкових строків для {group} групи немає."
    return "\n".join(f"- {c['date'].strftime('%d.%m.%Y')} (за {c['days_left']} дн.): {c['what']} — джерело: "
                     f"{c['source']}; звірити." for c in up)


# ---------------------------------------------------------------- declaration / декларація

def declaration_draft(root: Path = D, year: int | None = None, quarter: int | None = None, rate=None,
                      today: date | None = None) -> str:
    """EN: a declaration draft with numbers to check; Mykola signs and submits. / UA: чернетка декларації; подає Микола."""
    today = today or date.today()
    if year is None or quarter is None:
        prev = today.replace(day=1) - timedelta(days=1)
        year, quarter = prev.year, (prev.month - 1) // 3 + 1
    rate = rate or M.default_rate(root)
    st = M.settings(root)
    group = int(st.get("fop_group") or 3)
    rows = M.entries(root)
    qs = M.quarter_summary(rows, year, quarter, rate)
    cum = M.quarter_summary(rows, year, quarter, rate, upto=True)
    lines = [f"# Чернетка декларації ФОП {group} групи — {quarter} квартал {year}", "",
             "Це ЧЕРНЕТКА з цифрами для звірки. Ти підписуєш і подаєш сам в Електронному кабінеті платника "
             "(cabinet.tax.gov.ua) своїм Дія.Підписом або КЕП: це вимога закону.", ""]
    if not st.get("fop_group"):
        lines += ["Групу ФОП не вказано (money\\settings.json), тож чернетка для 3 групи.", ""]
    if group == 3:
        est = M.tax_estimate(qs["income_uah"], 3, 3, vat=bool(st.get("vat")), year=year, root=root, today=today)
        lines += ["## Цифри", f"- Дохід за {quarter} квартал: {M._fmt(qs['income_uah'])} грн",
                  f"- Дохід наростаючим підсумком з початку {year}: {M._fmt(cum['income_uah'])} грн "
                  "(декларація 3 групи подається наростаючим підсумком; номери рядків звір у формі в кабінеті)"]
    else:
        est = M.tax_estimate(cum["income_uah"], 12, group, year=year, root=root, today=today,
                             local_month=Decimal(str(st["single_tax_month"])) if st.get("single_tax_month") else None)
        lines += ["## Цифри", f"- Дохід за {year} (річна декларація): {M._fmt(cum['income_uah'])} грн"]
    lines += [f"- **{est['label']}**"]
    if est["total"] is not None:
        lines += [f"- Єдиний податок: {M._fmt(est['single_tax'])} грн",
                  f"- Військовий збір: {M._fmt(est['military'])} грн",
                  f"- ЄСВ мінімальний (у додатку до річної декларації): {M._fmt(est['esv'])} грн",
                  "- Суми перевірено двома незалежними способами."]
    lines += [f"- {n}" for n in est["notes"]]
    miss = qs["missing_rate"] + [r for r in cum["missing_rate"] if r not in qs["missing_rate"]]
    if miss:
        lines += ["", "## Не пораховано (курс не знайдено)"] + [f"- {r['day']} {r['amount']} {r['currency']}"
                                                              for r in miss]
    cal = [c for c in tax_calendar(year + (1 if quarter == 4 else 0), group)
           if c["kind"] in ("declaration", "payment") and c["quarter"] == quarter and c["year"] == year]
    lines += ["", "## Строки"] + [f"- {c['date'].strftime('%d.%m.%Y')}: {c['what']} ({c['source']}; звірити)"
                                  for c in cal]
    lines += ["", "## Що натиснути", "1. Увійди в Електронний кабінет платника своїм Дія.Підписом або КЕП.",
              "2. Створи декларацію платника єдиного податку за цей період, впиши цифри вище.",
              "3. Звір їх зі своїми виписками банку, підпиши й надішли. Збережи квитанцію.",
              "4. Сплати податки до строку й напиши мені — я позначу сплату в обліку.",
              "", "Ти підписуєш і подаєш сам; я лише рахую й нагадую."]
    text = "\n".join(lines) + "\n"
    out = Path(root) / "outbox" / "kharakternyk" / "fop"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"declaration-{year}-Q{quarter}.md").write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------- watching sources / стеження за джерелами

def _fetch_text(url: str) -> str:
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (DANTE)"}),
                                timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")


def _fingerprint(text: str) -> str:
    m = re.search(r"Редакція від\s+(\d{2}\.\d{2}\.\d{4})", text or "")
    if m:
        return "edition:" + m.group(1)
    body = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", text or "", flags=re.S | re.I)
    return "sha256:" + hashlib.sha256(re.sub(r"\s+", " ", body).strip().encode("utf-8")).hexdigest()[:16]


def watch_sources(root: Path = D, fetch_text=_fetch_text, today: date | None = None) -> dict:
    """EN: compare the fingerprint of each official source with the previous run; a change sets last_change, which
           stops tax estimates until the rates are checked again (money\\tax-rates.json "checked").
       UA: порівняти відбиток кожного офіційного джерела з попереднім; зміна ставить last_change, і оцінки податків
           зупиняються, доки ставки не звірено знову."""
    today = today or date.today()
    p = Path(root) / "money" / "tax-watch.json"
    try:
        state = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        state = {}
    prints = state.get("prints", {})
    checked, changed, failed = [], [], []
    for url, name in SOURCES:
        try:
            fp = _fingerprint(fetch_text(url))
        except Exception:
            failed.append(url)
            continue
        # EN: a law page normally carries "Редакція від dd.mm.yyyy". If the date was there last time and is gone now
        #     (a robot check or a half-loaded page), that is not a change of the law: count it as "did not open".
        # UA: сторінка закону зазвичай має «Редакція від». Якщо минулого разу дата була, а тепер немає (перевірка на
        #     робота чи недовантажена сторінка), це не зміна закону, а «не відкрилось».
        old = prints.get(url, "")
        if old.startswith("edition:") and not fp.startswith("edition:"):
            failed.append(url)
            continue
        checked.append(url)
        if old and old != fp:
            changed.append(url)
        prints[url] = fp
    state["prints"] = prints
    state["last_run"] = today.isoformat()
    if changed:
        state["last_change"] = today.isoformat()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    if changed:
        names = ", ".join(n for u, n in SOURCES if u in changed)
        summary = (f"Змінилось офіційне джерело: {names}, тож звір ставки й строки; коли звіриш, підтверди їх командою "
                   f"kharakternyk.bat ставки {today.year} (або онови money\\tax-rates.json). До того я не рахую податки.")
    elif failed and not checked:
        summary = "Офіційні джерела не відкрились — перевірю наступного разу."
    else:
        summary = f"Офіційні джерела без змін ({len(checked)} з {len(SOURCES)} перевірено)."
    return {"checked": checked, "changed": changed, "failed": failed, "summary": summary}
