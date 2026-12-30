"""
chumak.py — Chumak of DANTE: where in Ukraine and in the world a project can be realised (support programmes, grants,
            accelerators, stores, customers), how to earn from it, and a step-by-step plan.
chumak.py — Чумак Данте: де в Україні й у світі реалізувати проєкт (програми підтримки, гранти, акселератори,
            магазини, замовники), як на ньому заробити, і план дій по кроках.

EN: Asked by Mykola on 2026-12-20. Spec: docs/SPEC-2026-12-20-chumak.md. The Publicist answers "where to TELL about
    DANTE"; Chumak answers "where to REALISE a project and get money, buyers, partners", for DANTE or any project in
    C:\\DANTE\\projects. It reuses the Publicist's link checker, repeat removal and block parser and the voice of DANTE,
    and does not offer places that are already in the Publicist report. Honest like the Publicist: every place has its
    link opened, what the model does not know is "перевірити", and nothing is submitted or paid anywhere.
    Standard library only; the model and the link checker are passed in, so the tests run without network.
UA: Попросив Микола 20.12.2026. Публіцист відповідає «де РОЗПОВІСТИ про Данте»; Чумак — «де РЕАЛІЗУВАТИ проєкт і
    отримати гроші, покупців, партнерів», для Данте або будь-якого проєкту в C:\\DANTE\\projects. Перевикористовує
    перевірку посилань, прибирання повторів і розбір блоків Публіциста та голос Данте, і не пропонує місць, які вже є
    у звіті Публіциста. Чесно, як Публіцист: кожне посилання відкривається, чого модель не знає — «перевірити»,
    нічого нікуди не подається і не оплачується. Лише стандартна бібліотека; модель і перевірку посилань
    передають ззовні, тож тести працюють без мережі.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from dante import publicist as P
from dante import voice

from dante.paths import ROOT  # EN: portable root (C:\\DANTE by default) / UA: корінь не прив'язаний до диска C
D = ROOT

# EN: five directions; 1 is Ukraine, 2-5 are the world. / UA: п'ять напрямків; 1 — Україна, 2-5 — світ.
DIRECTIONS = [
    (1, "Україна: державні й міжнародні програми підтримки, гранти, конкурси для українців"),
    (2, "світ: гранти й фонди з грошима, доступні заявникам з України"),
    (3, "акселератори й інкубатори без плати за участь"),
    (4, "магазини й канали продажу, де можна почати безкоштовно"),
    (5, "замовники, партнери, конкурси й хакатони з призами"),
]
PER_DIRECTION = 4
TOTAL = 20
ENOUGH = 15                                  # EN/UA: fewer -> one more round / менше — ще один раунд

FIELDS = [
    ("where", "Куди"),
    ("gives", "Що дає"),
    ("who", "Хто може подаватись"),
    ("cost", "Скільки коштує участь"),
    ("deadline", "Дедлайн"),
    ("fit", "Чому підходить цьому проєкту"),
    ("risks", "Ризики"),
    ("next", "Наступний крок"),
]
STAGES = ("ідея", "прототип", "працює", "є користувачі", "є продажі")
_STAGE_PROOF = {"є користувачі": r"користувач|клієнт|покупц", "є продажі": r"продаж|дохід|виручк|ліценз"}
_NEGATION = re.compile(r"\bнема\w*|\bпоки\b|\bще не\b|\bне має\b", re.I)

# EN: places Claude found by web search on 2026-12-20. The model gets them as hints and takes only those that fit;
#     the links are still opened on every run, and the conditions must be checked on the site.
# UA: місця, які Claude знайшов пошуком 20.12.2026. Модель отримує їх як підказки й бере лише ті, що підходять;
#     посилання все одно відкриваються на кожному запуску, а умови треба звірити на сайті.
KNOWN = [
    {"name": "Власна справа (мікрогранти на свою справу)", "country": "Україна", "direction": 1,
     "url": "https://diia.gov.ua/services/zapochatkuvannia-ta-masshtabuvannia-vlasnoi-spravy",
     "note": "з 01.01.2026 до 100 тис. грн за реєстрацію ФОП і більше за нові робочі місця (сайт Кабміну); "
             "подача через Дію або центр зайнятості"},
    {"name": "Український фонд стартапів, програма Startup EDGE", "country": "Україна", "direction": 1, "url": "",
     "note": "гранти до 20 або 40 тис. євро для Deep Tech, Green Tech, EdTech; друга хвиля мала дедлайн "
             "20.03.2026 (Forbes Україна); офіційний сайт знайти й звірити наступну хвилю"},
    {"name": "NLnet (фонди NGI Zero)", "country": "Нідерланди", "direction": 2, "url": "https://nlnet.nl/funding.html",
     "note": "гранти на відкрите ПЗ, дедлайни кожні два місяці, найближчий 03.01.2027; увага: робота, здебільшого "
             "згенерована мовними моделями, за правилами NLnet 2026 не приймається"},
    {"name": "Sovereign Tech Fund", "country": "Німеччина", "direction": 2, "url": "https://sovereign.tech/programs/fund",
     "note": "лише для усталених відкритих технологій, від яких залежать інші проєкти, кошторис від 50 000 євро; "
             "для нових прототипів не підходить"},
    {"name": "EIC Accelerator (Horizon Europe)", "country": "ЄС", "direction": 2,
     "url": "https://eic.ec.europa.eu/eic-funding-opportunities/eic-accelerator_en",
     "note": "Україна асоційована з Horizon Europe; програма для глибоких технологій (deep tech) і компаній, "
             "1 квітня 2026 ЄС оголосив посилену підтримку українських інноваторів"},
    {"name": "Microsoft Store для окремих розробників", "country": "міжнародне", "direction": 4,
     "url": "https://developer.microsoft.com/en-us/store/register",
     "note": "реєстрація окремого розробника безкоштовна з 10.09.2025, близько 200 ринків; чи є серед них Україна "
             "— перевірити; програми (не ігри) можуть мати власну оплату й лишати 100% доходу"},
]
KNOWN_CHECKED = "Claude знайшов пошуком 20.12.2026"
AI_RISK = ("Проєкти, зібрані за допомогою ШІ: частина фондів не приймає роботу, здебільшого згенеровану моделями "
           "(так пише NLnet у 2026); перед заявкою прочитай правила кожного місця про ШІ.")
KNOWN_DATE = "2026-12-20"                    # EN/UA: when KNOWN was checked / коли перевірено KNOWN
KNOWN_MAX_AGE = 60                           # EN/UA: days; older hints are marked / днів; старші підказки позначено


# EN: honesty guards (2026-12-29) live in dante/chumak_guard.py; imported here so C.limits etc. keep working.
# UA: запобіжники чесності (29.12.2026) — у dante/chumak_guard.py; імпорт тут, тож C.limits тощо працюють.
from dante.chumak_guard import (RISKY, _limits_block, _today, dates_in, limits, overclaims,  # noqa: E402,F401
                                past_dates)


def known_note(k: dict, today=None) -> str:
    """EN: a KNOWN note with marks for passed deadlines and for old hints. / UA: примітка KNOWN з позначками."""
    import datetime
    note, t = k["note"], _today(today)
    gone = past_dates(note, t, context=True)
    if gone:
        note += f" [ПЕРЕВІРИТИ: дата {', '.join(gone)} уже минула — шукай нову хвилю чи дедлайн]"
    age = (t - datetime.date.fromisoformat(KNOWN_DATE)).days
    if age > KNOWN_MAX_AGE:
        note += f" [підказці {age} днів — умови могли змінитися]"
    return note


def _in_ukraine(c: dict) -> bool:
    return c.get("direction") == 1 or "україн" in str(c.get("country", "")).casefold()


def _activity(root: Path, text: str) -> None:
    """EN: what Chumak is doing now (the dashboard's agents list reads outbox\\activity\\chumak.txt) — also when
           started from chumak.bat or daily_agents, not only from the web window.
       UA: чим Чумак зайнятий зараз (список агентів у веб-панелі читає outbox\\activity\\chumak.txt) — і коли його
           запущено з chumak.bat чи daily_agents, а не лише з вікна."""
    try:
        act = Path(root) / "outbox" / "activity"
        act.mkdir(parents=True, exist_ok=True)
        (act / "chumak.txt").write_text(text[:200], encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------- project / проєкт

def project_facts(root: Path = D, name: str = "", about: str = "") -> tuple[str, str]:
    """EN: (title, facts) of the project. DANTE by default (the Publicist's fact base); otherwise the files of
           root\\projects\\<name>. A name that leaves the projects folder is refused -> ("", "").
       UA: (назва, факти) проєкту. Типово Данте (база фактів Публіциста); інакше файли root\\projects\\<назва>.
           Назва, що виходить за теку projects, не приймається -> ("", "")."""
    name = (name or "").strip()
    if not name or name.casefold() in ("dante", "данте"):
        fx = P.facts(root)
        title = "Данте"
    else:
        if ".." in name or "/" in name or "\\" in name or ":" in name:
            return "", ""
        title, parts = name, []
        folder = root / "projects" / name
        if folder.is_dir():
            files = sorted({*folder.glob("README*"), *folder.glob("*.md"), *folder.glob("task*.txt"),
                            *folder.glob("spec*")})
            for f in files:
                if f.is_file():
                    try:
                        parts.append(f"[{f.name}]\n" + f.read_text(encoding="utf-8", errors="replace")[:6000])
                    except Exception:
                        pass
        fx = "\n\n".join(parts)[:9000]
    if about.strip():
        fx = (fx + "\n\n" if fx else "") + "Опис автора: " + about.strip()[:3000]
    return title, fx


def publicist_names(root: Path = D) -> set:
    """EN: normalised names of the places in the Publicist report (not offered again).
       UA: нормалізовані назви місць зі звіту Публіциста (не пропонуються вдруге)."""
    try:
        txt = (root / "outbox" / "publicist-report.md").read_text(encoding="utf-8", errors="replace")
    except Exception:
        return set()
    return {P.norm_name(n) for n in re.findall(r"^#{1,4}\s*\d{1,2}\.\s*«([^»]+)»", txt, re.M)}


def publicist_urls(root: Path = D) -> set:
    """EN: link keys of the places in the Publicist report (2026-12-29: a renamed place is still a repeat).
       UA: ключі посилань місць зі звіту Публіциста (29.12.2026: місце під іншою назвою — теж повтор)."""
    try:
        txt = (root / "outbox" / "publicist-report.md").read_text(encoding="utf-8", errors="replace")
    except Exception:
        return set()
    return {P._url_key(u.rstrip(".;:")) for u in re.findall(r"^\*\*Посилання:\*\*\s*(https?://\S+)", txt, re.M)}


def _known_for(c: dict) -> dict | None:
    nk, uk = P.norm_name(c.get("name", "")), P._url_key(c.get("url", ""))
    for k in KNOWN:
        if P.norm_name(k["name"]) == nk or (uk and k["url"] and P._url_key(k["url"]) == uk):
            return k
    return None


# ---------------------------------------------------------------- profile / профіль

def _profile_prompt(title: str, fx: str) -> str:
    return (f"ФАКТИ ПРО ПРОЄКТ «{title}» (і тільки вони):\n{fx[:8000]}{_limits_block(fx)}\n\n"
            "Опиши проєкт як бізнес: що це, для кого, яку проблему розв'язує, на якій він стадії і як на ньому можна "
            "чесно заробити (2-5 способів: продаж, підписка, пожертви, грант, замовлення, послуги тощо). Чого немає у "
            "фактах — не вигадуй, клади в unknown.\n\nВідповідай ЛИШЕ JSON: {\"what\": \"одне речення\", "
            "\"who\": \"хто купує або користується\", \"problem\": \"яку проблему розв'язує\", \"stage\": "
            f"\"одне з: {', '.join(STAGES)}\", \"ways\": [{{\"way\": \"спосіб\", \"how\": \"як саме\", "
            "\"plus\": \"плюс\", \"minus\": \"мінус\"}], \"unknown\": [\"чого не знаємо\"]}")


def _stage_supported(stage: str, fx: str) -> bool:
    pat = _STAGE_PROOF.get(stage)
    if not pat:
        return True
    for sent in re.split(r"[.!?\n]+", fx or ""):
        if re.search(pat, sent, re.I) and not _NEGATION.search(sent):
            return True
    return False


def _profile_from(d: dict | None, fx: str) -> dict | None:
    if not d or not str(d.get("what", "")).strip() or not isinstance(d.get("ways"), list):
        return None
    ways = []
    for w in d["ways"]:
        if isinstance(w, dict) and str(w.get("way", "")).strip():
            ways.append({k: P._one_line(str(w.get(k, "")))[:300] for k in ("way", "how", "plus", "minus")})
    if not ways:
        return None
    stage = str(d.get("stage", "")).strip().casefold()
    if stage not in STAGES:
        stage = f"[ПЕРЕВІРИТИ: стадію — модель написала «{stage[:40]}»]"
    elif not _stage_supported(stage, fx):
        stage = f"[ПЕРЕВІРИТИ: стадію — модель написала «{stage}», а у фактах цього немає]"
    prof = {k: P._one_line(str(d.get(k, "")))[:400] for k in ("what", "who", "problem")}
    prof.update(stage=stage, ways=ways[:5],
                unknown=[P._one_line(str(x))[:200] for x in d.get("unknown") or [] if str(x).strip()][:8])
    shown = json.dumps({k: prof[k] for k in ("what", "who", "problem", "ways")}, ensure_ascii=False)
    prof["numbers"] = P.numbers_not_in_facts(shown, fx)
    prof["claims"] = overclaims(shown, fx)
    return prof


def profile(say, fx: str, title: str = "проєкт") -> dict | None:
    """EN: who it is for, the problem, the stage and 2-5 ways to earn (model, JSON, up to 2 attempts).
           A stage with users or sales that the facts do not support is marked; numbers not in the facts are listed.
           Words that promise more than the facts (2026-12-29: medicine, guarantees, profit) get one more attempt
           that names them; the profile with fewer such words wins, and what is left is listed in "claims".
       UA: для кого, проблема, стадія і 2-5 способів заробітку (модель, JSON, до 2 спроб). Стадію з користувачами
           чи продажами без підтвердження у фактах позначено; цифри, яких немає у фактах, — у переліку. Слова, що
           обіцяють більше за факти (29.12.2026: медицина, гарантії, прибуток), дають ще одну спробу з їх переліком;
           перемагає профіль з меншою кількістю таких слів, решта — у "claims"."""
    system = voice.system_prompt("chumak", extra="Відповідай лише JSON, без пояснень.")
    best, ask = None, _profile_prompt(title, fx)
    for _ in range(2):
        prof = _profile_from(P._json(say(system, ask, max_tokens=2000)), fx)
        if prof is None:
            continue
        if best is None or len(prof["claims"]) < len(best["claims"]):
            best = prof
        if not best["claims"]:
            break
        ask = (_profile_prompt(title, fx) + "\n\nПопередня відповідь обіцяла більше, ніж кажуть факти: "
               + ", ".join(f"«{w}»" for w in best["claims"]) + ". Опиши проєкт лише тим, що є у фактах, без цих слів.")
    return best


# ---------------------------------------------------------------- places / місця

def _places_prompt(title: str, fx: str, prof: dict | None, n: int, ban: list[str], today=None) -> str:
    dirs = "\n".join(f"{i}) {d}" for i, d in DIRECTIONS)
    known = "\n".join(f"- {k['name']} ({k['country']}; напрямок {k['direction']}; {k['url'] or 'посилання знайти'}): "
                      f"{known_note(k, today)}" for k in KNOWN)
    who = f"\nПРОФІЛЬ: {json.dumps(prof, ensure_ascii=False)[:1500]}" if prof else ""
    banned = ("\nЦІ МІСЦЯ ВЖЕ Є АБО ВІДКИНУТІ, НЕ ПРОПОНУЙ ЇХ: " + "; ".join(ban[:80])) if ban else ""
    return (f"ФАКТИ ПРО ПРОЄКТ «{title}» (і тільки вони):\n{fx[:6000]}{_limits_block(fx)}{who}\n\n"
            f"Запропонуй {n} РІЗНИХ місць, де цей проєкт можна реалізувати: отримати гроші, покупців, партнерів чи "
            f"замовників. Лише ті, що діють зараз і доступні з України. Розподіли між напрямками:\n{dirs}\n\n"
            f"Відомі місця, які Claude знайшов пошуком 20.12.2026 (візьми ті, що підходять саме цьому проєкту, з тими "
            f"самими посиланнями):\n{known}\n\nПосилання давай лише те, яке знаєш напевно (головна сторінка краще, "
            "ніж вигадана глибока); якщо не знаєш — порожній рядок. upfront_fee = true, якщо треба платити за заявку, "
            "участь чи реєстрацію; equity = true, якщо місце бере частку в проєкті." + banned +
            '\n\nВідповідай ЛИШЕ JSON: {"places": [{"name": "назва", "country": "країна або «міжнародне»", '
            '"direction": 1-5, "kind": "грант/програма/акселератор/магазин/замовник/конкурс", '
            '"gives": "гроші/покупці/менторство/замовлення", "url": "https://...", "upfront_fee": false, '
            '"equity": false}]}')


def _truthy(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().casefold() in ("true", "1", "так", "yes", "да")


def clean_places(rows) -> list[dict]:
    """EN: the model's rows -> normalised places; rows without a name are dropped.
       UA: рядки моделі -> нормалізовані місця; рядки без назви відкидаються."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not str(r.get("name", "")).strip():
            continue
        try:
            d = int(r.get("direction", 0))
        except Exception:
            d = 0
        url = str(r.get("url", "")).strip()[:300]
        out.append({"name": str(r["name"]).strip()[:120], "country": str(r.get("country", "")).strip()[:60],
                    "direction": d if 1 <= d <= len(DIRECTIONS) else 0, "kind": str(r.get("kind", "")).strip()[:40],
                    "gives": str(r.get("gives", "")).strip()[:80],
                    "url": url if url.startswith(("http://", "https://")) else "",
                    "upfront_fee": _truthy(r.get("upfront_fee", False)), "equity": _truthy(r.get("equity", False))})
    return out


def plan_places(say, title: str, fx: str, prof: dict | None, n: int = 30, ban: list[str] | None = None,
                today=None) -> list[dict]:
    """EN: candidate places from the model (JSON), up to 2 attempts. / UA: кандидати від моделі (JSON), до 2 спроб."""
    system = voice.system_prompt("chumak", extra="Відповідай лише JSON, без пояснень.")
    for _ in range(2):
        d = P._json(say(system, _places_prompt(title, fx, prof, n, ban or [], today), max_tokens=4000))
        out = clean_places((d or {}).get("places"))
        if out:
            return out
    return []


def select_places(cands: list[dict], links: dict, pub_names: set, total: int = TOTAL, per: int = PER_DIRECTION,
                  pub_urls: set | None = None):
    """EN: remove repeats, closed, paid-to-start, already-in-the-Publicist and dead-link places; up to `per` per
           direction first, then fill up to `total`; working links first. Returns (chosen, rejected[(name, why)]).
       UA: прибрати повтори, закриті, платні на старті, наявні у Публіциста й мертві посилання; спершу до `per` на
           напрямок, потім добір до `total`; спершу робочі посилання."""
    seen_n, seen_u, rejected, alive = set(), set(), [], []
    for c in cands:
        nk, uk = P.norm_name(c["name"]), P._url_key(c.get("url", ""))
        if nk in seen_n or (uk and uk in seen_u):
            rejected.append((c["name"], "повтор"))
            continue
        seen_n.add(nk)
        if uk:
            seen_u.add(uk)
        if P.is_closed(c["name"], c.get("url", "")):
            rejected.append((c["name"], "відомо, що закрите"))
        elif c.get("upfront_fee"):
            rejected.append((c["name"], "платне на старті (твоє правило: лише безкоштовне)"))
        elif nk in pub_names or (uk and uk in (pub_urls or set())):
            rejected.append((c["name"], "уже є у звіті Публіциста (там — щоб розповісти про проєкт)"))
        elif c.get("url") and links.get(c["url"].rstrip(".;:")) == "dead":
            rejected.append((c["name"], "посилання не відкрилось"))
        else:
            st = links.get(c["url"].rstrip(".;:"), "unknown") if c.get("url") else "none"
            alive.append(dict(c, link=st))
    rank = {"ok": 0, "unknown": 1, "none": 2}
    alive.sort(key=lambda c: rank.get(c["link"], 3))
    chosen, counts = [], {}
    for c in alive:
        if len(chosen) >= total:
            break
        if counts.get(c["direction"], 0) < per:
            chosen.append(c)
            counts[c["direction"]] = counts.get(c["direction"], 0) + 1
    for c in alive:
        if len(chosen) >= total:
            break
        if c not in chosen:
            chosen.append(c)
    chosen.sort(key=lambda c: c["direction"] or 99)
    return chosen, rejected


# ---------------------------------------------------------------- blocks / блоки

def _block_prompt(title: str, fx: str, group: list[tuple[int, dict]]) -> str:
    lines = "\n".join(f"{n}. «{v['name']}» ({v['country'] or '?'}; {v['kind'] or '?'}; "
                      f"{v.get('url') or 'посилання невідоме'})" for n, v in group)
    fmt = "\n".join(f"**{label}:** ..." for _, label in FIELDS)
    return (f"ФАКТИ ПРО ПРОЄКТ «{title}» (і тільки вони):\n{fx[:7000]}{_limits_block(fx)}\n\nОпиши РІВНО ці місця, з тими самими номерами "
            f"й назвами:\n{lines}\n\nДля кожного — блок рівно в такому вигляді (кожен пункт в один рядок):\n"
            f"## N. «Назва» (країна)\n{fmt}\n\nЩо в пунктах: «Куди» — назва, країна, посилання; «Що дає» — гроші (сума, "
            "якщо знаєш напевно), покупців, менторство чи замовлення; «Хто може подаватись» — чи можна з України, "
            "яка форма (ФОП, компанія, особа), вимоги до проєкту; «Скільки коштує участь» — чи безкоштовно, чи бере "
            "частку чи комісію; «Дедлайн» — дата або «перевірити»; «Чому підходить цьому проєкту» — чесно, з фактів; "
            "«Ризики» — і що підготувати; «Наступний крок» — одна конкретна дія автора. Чого не знаєш напевно — "
            "пиши «перевірити». Нічого про проєкт не описуй як уже зроблене, якщо цього немає у фактах. Без вступу.")


def detail(say, title: str, fx: str, chosen: list[dict]) -> dict:
    """EN: blocks in groups of five; missing points are asked for once more.
       UA: блоки групами по п'ять; пропущені пункти дописуються ще раз."""
    system = voice.system_prompt("chumak", extra="Зараз ти пишеш блоки звіту для автора. Формат — суворо як у "
                                                 "завданні.")
    numbered = list(enumerate(chosen, 1))
    items: dict = {}
    for i in range(0, len(numbered), 5):
        group = numbered[i:i + 5]
        got = P.parse_blocks(say(system, _block_prompt(title, fx, group), max_tokens=6000), FIELDS)
        for n, _v in group:
            if n in got:
                items[n] = got[n]
    weak = [(n, v) for n, v in numbered if P.missing_fields(items.get(n), FIELDS)]
    if weak:
        prev = "\n\n".join(render_place(n, v, items.get(n), {}) for n, v in weak[:10])
        ask = (_block_prompt(title, fx, weak[:10]) + "\n\nПопередня спроба пропустила пункти (позначені "
               "[ПЕРЕВІРИТИ: модель не дала цей пункт]). Дай ці блоки повністю, усі пункти:\n\n" + prev[:8000])
        got = P.parse_blocks(say(system, ask, max_tokens=6000), FIELDS)
        for n, _v in weak:
            if n in got and len(P.missing_fields(got[n], FIELDS)) < len(P.missing_fields(items.get(n), FIELDS)):
                items[n] = got[n]
    return items


def render_place(n: int, place: dict, item: dict | None, links: dict, today=None) -> str:
    """EN: one place in a fixed format; a passed deadline is marked (2026-12-29).
       UA: одне місце у сталому вигляді; минулий дедлайн позначено (29.12.2026)."""
    head = f"#### {n}. «{place['name']}»" + (f" ({place['country']})" if place.get("country") else "")
    f = (item or {}).get("fields", {})
    out = [head]
    for key, label in FIELDS:
        val = P._one_line(f.get(key, "")) or "[ПЕРЕВІРИТИ: модель не дала цей пункт]"
        out.append(f"- **{label}:** {P.mark_dead_links(val, links)}")
        if key == "where":
            url = place.get("url", "")
            out.append(f"- **Посилання:** {url} ({P.LINK_MARK.get(place.get('link'), '❓ не вдалося перевірити')})"
                       if url else "- **Посилання:** немає — знайти офіційний сайт")
    gone = past_dates(f.get("deadline", ""), today)
    if gone:
        out.append(f"- **⚠️ Дедлайн, схоже, минув:** {', '.join(gone)} — перевір, чи є наступний набір.")
    if place.get("equity"):
        out.append("- **⚠️ Бере частку в проєкті:** перед підписанням прочитай умови, скільки й за що.")
    k = _known_for(place)
    if k:
        out.append(f"- **{KNOWN_CHECKED}:** {known_note(k, today)}")
    miss = P.missing_fields(item, FIELDS)
    if miss:
        out.append("- **⚠️ Неповно:** бракує — " + ", ".join(miss))
    return "\n".join(out)


# ---------------------------------------------------------------- plan / план

def plan_steps(say, fx: str, chosen: list[dict], items: dict, title: str = "проєкт") -> list[dict]:
    """EN: 3-7 steps {do, place, done_when}; wrong place numbers -> 0; fewer than 3 valid steps -> built from the
           places' "next step". UA: 3-7 кроків; хибні номери місць -> 0; менше 3 кроків -> з «Наступний крок» місць."""
    brief = "\n".join(f"{n}. {v['name']} — {P._one_line(items.get(n, {}).get('fields', {}).get('next', ''))[:160]}"
                      for n, v in enumerate(chosen, 1))
    d = P._json(say(voice.system_prompt("chumak", extra="Відповідай лише JSON."),
                    f"ФАКТИ ПРО ПРОЄКТ «{title}»:\n{fx[:3000]}{_limits_block(fx)}\n\nМІСЦЯ:\n{brief}\n\nСклади план дій автора: 3-7 кроків "
                    "по черзі, від найпростішого й найкориснішого, без дат. Кожен крок — одна дія; place — номер місця "
                    "або 0. JSON: {\"steps\": [{\"do\": \"дія\", \"place\": 0, \"done_when\": \"як зрозуміти, що "
                    "зроблено\"}]}", max_tokens=1500))
    steps = []
    rows = (d or {}).get("steps")
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not str(r.get("do", "")).strip():
            continue
        try:
            n = int(r.get("place", 0))
        except Exception:
            n = 0
        steps.append({"do": P._one_line(str(r["do"]))[:300], "place": n if 1 <= n <= len(chosen) else 0,
                      "done_when": P._one_line(str(r.get("done_when", "")))[:200]})
        if len(steps) == 7:
            break
    if len(steps) >= 3:
        return steps
    out = []
    for n, _v in enumerate(chosen, 1):
        nxt = P._one_line(items.get(n, {}).get("fields", {}).get("next", ""))
        if nxt:
            out.append({"do": nxt[:300], "place": n, "done_when": ""})
        if len(out) == 5:
            break
    return out


# ---------------------------------------------------------------- report / звіт

def summary(title: str, chosen: list[dict], steps: list[dict]) -> str:
    """EN: 1-3 honest sentences, conclusion first. / UA: 1-3 чесні речення, висновок першим."""
    k = len(chosen)
    if not k:
        return f"Для проєкту «{title}» цього разу жодного місця не знайшов: моделі не відповіли або всі пропозиції відпали."
    ua = sum(1 for c in chosen if _in_ukraine(c))
    ok = sum(1 for c in chosen if c.get("link") == "ok")
    s = (f"Для проєкту «{title}» знайшов {k} {voice.plural(k, ('місце', 'місця', 'місць'))} для реалізації: "
         f"в Україні {ua}, у світі {k - ua}.")
    s += f" Посилання відкриваються у {ok} з {k}" + (f", ще {k - ok} перевірити не вдалося." if k - ok else ".")
    if steps:
        s += f" Перший крок: {steps[0]['do'].rstrip('.')}."
    s += " Суми, умови й дедлайни пропонує модель, тож перед подачею звір їх на сайті місця."
    return s


def _slug(title: str) -> str:
    return "dante" if title == "Данте" else P._slug(title)


HANDOFF_VERSION = 1
HANDOFF_NOTE = ("Розміщення на платформах, супровід, бухгалтерія й розрахунки грошей — справа Характерника "
                "(окрема роль, 20.12.2026). Чумак лише знаходить місця й складає план; усе платне — тільки за "
                "згодою автора.")


def _write(root: Path, title: str, text: str, data: dict | None = None) -> None:
    out = root / "outbox"
    (out / "chumak").mkdir(parents=True, exist_ok=True)
    (out / "chumak" / f"{_slug(title)}.md").write_text(text, encoding="utf-8")
    (out / "chumak-report.md").write_text(text, encoding="utf-8")
    if data is not None:
        # EN: the hand-over point for Kharakternyk (placement, follow-up, bookkeeping), machine-readable.
        # UA: точка передачі Характернику (розміщення, супровід, бухгалтерія), у машинному вигляді.
        (out / "chumak" / f"{_slug(title)}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")


def handoff_data(title: str, project: str, day: str, prof: dict | None, chosen: list[dict], items: dict,
                 steps: list[dict], fx: str = "", today=None) -> dict:
    """EN: what the next role needs: the profile, every place with its link status and points, the plan.
           Model text stays marked as proposals ("checked": false) except the link status.
       UA: що потрібно наступній ролі: профіль, кожне місце зі станом посилання й пунктами, план.
           Текст моделі лишається пропозицією ("checked": false), перевірено лише посилання."""
    places = []
    for n, c in enumerate(chosen, 1):
        k = _known_for(c)
        places.append({"n": n, "name": c["name"], "country": c.get("country", ""), "direction": c["direction"],
                       "kind": c.get("kind", ""), "url": c.get("url", ""), "link": c.get("link", "none"),
                       "equity": bool(c.get("equity")), "known_note": known_note(k, today) if k else "",
                       "fields": {key: P._one_line(items.get(n, {}).get("fields", {}).get(key, ""))
                                  for key, _ in FIELDS},
                       "deadline_passed": past_dates(items.get(n, {}).get("fields", {}).get("deadline", ""), today),
                       "checked": False})
    return {"version": HANDOFF_VERSION, "made_by": "chumak", "made_at": day, "project": project or "dante",
            "title": title, "profile": prof, "places": places, "steps": steps, "next_role": "kharakternyk",
            # EN/UA: 2026-12-29, additive (version stays 1) / додано, версія та сама
            "limits": limits(fx), "claims_not_in_facts": _report_claims(prof, items, steps, fx),
            "note": HANDOFF_NOTE}


def _report_claims(prof: dict | None, items: dict, steps: list[dict], fx: str) -> list[str]:
    """EN: risky words in everything the model wrote about the project. / UA: ризиковані слова в усьому тексті моделі."""
    parts = [json.dumps({k: prof.get(k) for k in ("what", "who", "problem", "ways")}, ensure_ascii=False)] if prof else []
    parts += [it.get("fields", {}).get(k, "") for it in items.values() for k in ("fit", "gives", "next")]
    parts += [s.get("do", "") for s in steps]
    return overclaims("\n".join(parts), fx)


def _no_places(root: Path, title: str, day: str) -> None:
    """EN: the models gave no places: say so on top of the latest report and keep the previous text below it
           (2026-12-29: before, nothing was written and the window still showed the old report as if it were new).
       UA: моделі не дали місць: сказати про це над останнім звітом і лишити попередній текст під ним
           (29.12.2026: раніше нічого не писалось, і вікно показувало старий звіт, ніби новий)."""
    latest = Path(root) / "outbox" / "chumak-report.md"
    try:
        old = latest.read_text(encoding="utf-8", errors="replace")
    except Exception:
        old = ""
    old = re.sub(r"^> ⚠️ .*?\n\n", "", old, flags=re.S) if old.startswith("> ⚠️ ") else old
    note = (f"> ⚠️ {day}: новий звіт для «{title}» не вийшов — безкоштовні моделі не дали жодного місця (немає "
            "відповіді або ліміт). Спробуй ще раз пізніше." + (" Нижче — попередній звіт." if old.strip() else "") + "\n\n")
    try:
        latest.parent.mkdir(parents=True, exist_ok=True)
        latest.write_text(note + old, encoding="utf-8")
    except Exception:
        pass


def report(project: str = "", about: str = "", say=None, fetch=P.check_url, root: Path = D,
           today=None) -> dict | None:
    """EN: build and write outbox\\chumak\\<project>.md (+ chumak-report.md). Returns stats, or None when the model
           gave no places. UA: зібрати й записати звіт. Повертає підсумок або None, якщо модель не дала місць."""
    st = _report(project, about, say, fetch, root, _today(today))
    if st is None:
        _activity(root, "моделі не дали місць; попередній звіт лишився")
    else:
        _activity(root, f"звіт готовий: {st['places']} {voice.plural(st['places'], ('місце', 'місця', 'місць'))}")
    return st


def _report(project: str, about: str, say, fetch, root: Path, today) -> dict | None:
    title, fx = project_facts(root, project, about)
    day = time.strftime("%Y-%m-%d %H:%M")
    empty = {"places": 0, "ukraine": 0, "world": 0, "links_ok": 0, "incomplete": 0, "rejected": 0}
    if not title:
        print("chumak: bad project name / погана назва проєкту")
        return empty
    if not fx.strip():
        _write(root, title, f"# Чумак — {title} — {day}\n\nМісць не шукав: не знайшов теки проєкту «{title}» у "
                            f"projects і опису від автора. Запусти: chumak.bat {title} --about \"кілька речень про "
                            "проєкт: що це, для кого, що вже працює\".\n")
        return empty
    say = say or P._default_say()
    _activity(root, f"шукає, де реалізувати «{title}»")
    prof = profile(say, fx, title)
    cands = plan_places(say, title, fx, prof, today=today)
    if not cands:
        _no_places(root, title, day)
        return None
    pub, pub_u = publicist_names(root), publicist_urls(root)
    links = P.check_links([c["url"] for c in cands if c.get("url")], fetch=fetch)
    chosen, rejected = select_places(cands, links, pub, pub_urls=pub_u)
    if len(chosen) < ENOUGH:
        more = plan_places(say, title, fx, prof, n=TOTAL - len(chosen) + 8,
                           ban=[c["name"] for c in cands] + sorted(pub), today=today)
        if more:
            links.update(P.check_links([c["url"] for c in more if c.get("url")], fetch=fetch))
            chosen, rejected = select_places(cands + more, links, pub, pub_urls=pub_u)
    items = detail(say, title, fx, chosen)
    extra = [u for it in items.values() for v in it.get("fields", {}).values() for u in P.URL_RE.findall(v)]
    links.update(P.check_links([u for u in extra if u.rstrip(".;:") not in links], fetch=fetch))
    steps = plan_steps(say, fx, chosen, items, title) if chosen else []

    body = [f"# Чумак — {title} — {day}", "", summary(title, chosen, steps), "", "---", "", "## Що це і для кого"]
    if prof:
        body += [f"- **Що:** {prof['what']}", f"- **Для кого:** {prof['who'] or 'перевірити'}",
                 f"- **Яку проблему розв'язує:** {prof['problem'] or 'перевірити'}", f"- **Стадія:** {prof['stage']}"]
        lim = limits(fx)
        if lim:
            body += ["- **Чим проєкт не є (з фактів):** " + " ".join(x.rstrip(".") + "." for x in lim)]
        if prof.get("claims"):
            body += ["- **⚠️ Опис обіцяє більше за факти:** " + ", ".join(f"«{w}»" for w in prof["claims"]) +
                     " — цього немає у фактах про проєкт; виправ опис, перш ніж кудись подавати."]
        body += ["", "## Як заробити"]
        body += [f"{i}. **{w['way']}:** {w['how'] or '—'}. Плюс: {w['plus'] or '—'}. Мінус: {w['minus'] or '—'}."
                 for i, w in enumerate(prof["ways"], 1)]
    else:
        body += ["Модель не дала профілю проєкту, тож цей розділ порожній.", "", "## Як заробити",
                 "Способів заробітку модель не дала; перевір місця нижче."]
    body += ["", "## Де реалізувати"]
    for d, label in DIRECTIONS + [(0, "інше")]:
        group = [(n, c) for n, c in enumerate(chosen, 1) if c["direction"] == d]
        if group:
            body += ["", f"### {d}. {label[:1].upper() + label[1:]}" if d else "### Інше", ""]
            body += [render_place(n, c, items.get(n), links, today) + "\n" for n, c in group]
    body += ["## План дій", "Кроки по черзі, без дат. Кожен робиш ти; я нічого не подаю і не оплачую.", ""]
    for i, s in enumerate(steps, 1):
        where = f" (місце №{s['place']} «{chosen[s['place'] - 1]['name']}»)" if s["place"] else ""
        body.append(f"{i}. {s['do'].rstrip('.')}{where}." + (f" Зроблено, коли: {s['done_when']}" if s["done_when"] else ""))
    if not steps:
        body.append("Плану немає: модель не дала кроків.")
    risks = []
    if prof and prof["unknown"]:
        risks.append("Невідомо: " + "; ".join(prof["unknown"]) + ".")
    eq = [c["name"] for c in chosen if c.get("equity")]
    if eq:
        risks.append("Беруть частку в проєкті: " + ", ".join(eq) + ".")
    risks.append(AI_RISK)
    body += ["", "## Ризики"] + [f"- {r}" for r in risks]
    check = ["Суми, умови, дедлайни і безкоштовність пропонує модель: звір їх на сайті кожного місця."]
    if prof and prof["numbers"]:
        check.append("Цифри, яких немає у фактах про проєкт: " + ", ".join(prof["numbers"]) + ".")
    unk = sum(1 for c in chosen if c.get("link") != "ok")
    if unk:
        check.append(f"Посилань, які не вдалося перевірити або немає: {unk}.")
    weak = sum(1 for n in range(1, len(chosen) + 1) if P.missing_fields(items.get(n), FIELDS))
    if weak:
        check.append(f"Неповних описів: {weak}.")
    gone = [chosen[n - 1]["name"] for n in range(1, len(chosen) + 1)
            if past_dates(items.get(n, {}).get("fields", {}).get("deadline", ""), today)]
    if gone:
        check.append("Дедлайн, схоже, минув: " + ", ".join(gone) + " — шукай наступний набір або відкинь.")
    claims = _report_claims(prof, items, steps, fx)
    if claims:
        check.append("Слова, яких немає у фактах про проєкт (звіт може обіцяти зайве — медицину, гарантії, прибуток): "
                     + ", ".join(f"«{w}»" for w in claims) + ".")
    text_so_far = "\n".join(body)
    rus = voice.find_russianisms(text_so_far)
    if rus:
        check.append("Русизми в тексті моделі: " + ", ".join(f"«{w}» → {fix}" for w, fix in rus[:8]) + ".")
    body += ["", "## Перевірити"] + [f"- {c}" for c in check]
    if rejected:
        body += ["", "### Відкинуто", ""] + [f"- {name} — {why}" for name, why in rejected[:40]]
    body += ["", "## Далі", HANDOFF_NOTE + f" Дані для нього: outbox\\chumak\\{_slug(title)}.json."]
    body += ["", f"Посилання перевірені {day} запитом до сайту. Решту пише модель — це пропозиції, а не перевірені "
                 "факти. Нічого нікуди не подано і не оплачено."]
    _write(root, title, "\n".join(body) + "\n",
           handoff_data(title, project, day, prof, chosen, items, steps, fx, today))
    return {"places": len(chosen), "ukraine": sum(1 for c in chosen if _in_ukraine(c)),
            "world": sum(1 for c in chosen if not _in_ukraine(c)),
            "links_ok": sum(1 for c in chosen if c.get("link") == "ok"), "incomplete": weak, "rejected": len(rejected)}


def main(argv=None) -> int:
    """EN: python -m dante.chumak [project] [--about "text"]. / UA: python -m dante.chumak [проєкт] [--about "опис"].
       EN: python -m dante.chumak --play <project|path>: Google Play readiness (dante/chumak_play.py), no model.
       UA: python -m dante.chumak --play <проєкт|шлях>: готовність до Google Play (dante/chumak_play.py), без моделі."""
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--play" in argv:
        from dante import chumak_play
        argv.remove("--play")
        return chumak_play.main(argv)
    about = ""
    if "--about" in argv:
        i = argv.index("--about")
        about = argv[i + 1] if i + 1 < len(argv) else ""
        del argv[i:i + 2]
    project = argv[0] if argv else ""
    st = report(project=project, about=about)
    if st is None:
        print("chumak: no places from the models / моделі не дали місць; попередній звіт лишився")
        return 1
    print(st)
    print(f"chumak: report / звіт: {D / 'outbox' / 'chumak-report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
