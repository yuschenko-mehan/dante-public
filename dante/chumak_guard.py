"""
chumak_guard.py — Chumak's honesty guards: the project's own limits, words that promise more than the facts, dates.
chumak_guard.py — запобіжники чесності Чумака: обмеження проєкту, слова, що обіцяють більше за факти, дати.

EN: Added 2026-12-29 (spec docs/SPEC-2026-12-20-chumak.md §7). On the PC (21.12) Chumak described TerraCode, a research
    tool, as an engine of "personalised phytotherapy protocols", and its hints carried deadlines that pass. Standard
    library only, no model, no network.
UA: Додано 29.12.2026. На ПК (21.12) Чумак описав TerraCode, дослідницький інструмент, як рушій «персоналізованих
    фітотерапевтичних протоколів», а в підказках були дедлайни, що минають. Лише стандартна бібліотека, без моделі й
    мережі.
"""
from __future__ import annotations

import re

from dante import publicist as P

# EN: on the PC (21.12) Chumak described TerraCode, a research tool, as an engine of "personalised phytotherapy
#     protocols". So: the project's own limits from the facts go into every prompt, and words that promise more
#     than the facts (medicine, guarantees, certification, profit) are found and shown for checking.
# UA: на ПК (21.12) Чумак описав TerraCode, дослідницький інструмент, як рушій «персоналізованих фітотерапевтичних
#     протоколів». Тому обмеження проєкту з фактів ідуть у кожне питання до моделі, а слова, що обіцяють більше за
#     факти (медицина, гарантії, сертифікати, прибуток), знаходяться й показуються для перевірки.

_LIMIT_RE = re.compile(r"\bне є\b|\bне замінює|\bне призначен|\bне для\b|\bне лікує|\bне ставить діагноз|"
                       r"\bлише\s+(?:для\s+)?досліджен|\bлише дослідницьк|\bтільки\s+(?:для\s+)?досліджен|"
                       r"\bтільки дослідницьк|\bпоки нема|\bще не\b|\bnot\s+(?:a|an|intended|for|medical)\b|"
                       r"\bresearch[- ]only\b|\bfor research\b|\bdoes not\b|\bis not\b", re.I)
RISKY = ("лікуван", "лікує", "вилікув", "терапі", "терапевт", "фітотерап", "діагноз", "діагност", "клінічн",
         "медичн", "пацієнт", "протокол", "персоналізован", "дозуван", "гарантован", "гарантує", "гарантія",
         "сертифікован", "сертифікат", "ліцензован", "затверджен", "схвален", "прибутков", "пасивн", "мільйон",
         "treat", "therap", "diagnos", "clinical", "medical", "patient", "personaliz", "personalis", "guarantee",
         "certified", "approved", "profitab")
_WORD_RE = re.compile(r"[^\W\d_][\w'’ʼ-]*")


def limits(fx: str, n: int = 6) -> list[str]:
    """EN: up to `n` sentences of the facts that say what the project is NOT or does not have yet.
       UA: до `n` речень з фактів, які кажуть, чим проєкт НЕ є або чого в нього ще немає."""
    out = []
    for sent in re.split(r"(?<=[.!?])\s+|\n+", fx or ""):
        s = P._one_line(sent).strip(" -*#>")
        if 8 <= len(s) and _LIMIT_RE.search(s) and s not in out:
            out.append(s[:300])
        if len(out) == n:
            break
    return out


def _limits_block(fx: str) -> str:
    lim = limits(fx)
    if not lim:
        return ""
    return ("\n\nОБМЕЖЕННЯ З ФАКТІВ (не суперечь їм, не обіцяй більшого, не описуй проєкт як медичний, фінансовий чи "
            "сертифікований, якщо цього немає у фактах):\n" + "\n".join(f"- {x}" for x in lim))


def overclaims(text: str, fx: str) -> list[str]:
    """EN: words of `text` that start like a RISKY stem while no word of the facts does (a promise without a basis).
       UA: слова `text`, що починаються з ризикованої основи, якої немає в жодному слові фактів (обіцянка без
           підстави)."""
    fact_words = {w.casefold() for w in _WORD_RE.findall(fx or "")}
    out = []
    for w in _WORD_RE.findall(text or ""):
        low = w.casefold()
        stem = next((s for s in RISKY if low.startswith(s)), None)
        if stem and not any(f.startswith(stem) for f in fact_words) and low not in {x.casefold() for x in out}:
            out.append(w)
        if len(out) == 10:
            break
    return out


# EN/UA: dates "03.01.2027", "2027-01-03", "3 січня 2027", "January 3, 2027" / дати в цих видах
_MONTHS = {m: i for i, ms in enumerate((
    ("січня", "january", "jan"), ("лютого", "february", "feb"), ("березня", "march", "mar"),
    ("квітня", "april", "apr"), ("травня", "may"), ("червня", "june", "jun"), ("липня", "july", "jul"),
    ("серпня", "august", "aug"), ("вересня", "september", "sep", "sept"), ("жовтня", "october", "oct"),
    ("листопада", "november", "nov"), ("грудня", "december", "dec")), 1) for m in ms}
_DATE_RES = (
    (re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](20\d\d)\b"), lambda m: (int(m[3]), int(m[2]), int(m[1]))),
    (re.compile(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})\b"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"\b(\d{1,2})\s+([^\W\d_]+)\.?,?\s+(20\d\d)\b"),
     lambda m: (int(m[3]), _MONTHS.get(m[2].casefold(), 0), int(m[1]))),
    (re.compile(r"\b([^\W\d_]+)\.?\s+(\d{1,2}),?\s+(20\d\d)\b"),
     lambda m: (int(m[3]), _MONTHS.get(m[1].casefold(), 0), int(m[2]))),
)
_DEADLINE_CTX = re.compile(r"дедлайн|до\s*$|найближч|подач|прийом|хвил|закінч|триває до|deadline|until\s*$|by\s*$|"
                           r"closes|due", re.I)


def _today(today=None):
    import datetime
    return today or datetime.date.today()


def dates_in(text: str) -> list[tuple]:
    """EN: [(date, "as written", start)] for every date in the text. / UA: усі дати в тексті."""
    import datetime
    out = []
    for rx, parts in _DATE_RES:
        for m in rx.finditer(text or ""):
            try:
                y, mo, d = parts(m)
                out.append((datetime.date(y, mo, d), m.group(0), m.start()))
            except (ValueError, TypeError):
                continue
    return sorted(out, key=lambda x: x[2])


def past_dates(text: str, today=None, context: bool = False) -> list[str]:
    """EN: dates of the text that are already past. With `context`, only dates that follow a deadline word within
           40 characters (so "з 01.01.2026", a start date, is not a passed deadline).
       UA: дати тексту, що вже минули. З `context` — лише ті, перед якими за 40 знаків є слово про дедлайн (тож
           «з 01.01.2026», дата початку, не є минулим дедлайном)."""
    t, out = _today(today), []
    for d, raw, start in dates_in(text):
        if d < t and (not context or _DEADLINE_CTX.search((text or "")[max(0, start - 40):start])) and raw not in out:
            out.append(raw)
    return out
