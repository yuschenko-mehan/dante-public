"""
publicist.py — the Publicist of DANTE, rebuilt to write the way Claude writes: plan first, check facts and links,
               check the text against the venue's requirements, fix, and say honestly what is not verified.
publicist.py — Публіцист Данте, перебудований так, як пише Claude: спершу план, далі перевірка фактів і посилань,
               перевірка тексту за вимогами місця, доробка і чесний підсумок того, що не перевірено.

EN: Two jobs.
    1) report(): >= 20 FREE-for-Ukraine venues worldwide. The model first proposes candidates as JSON, DANTE removes
       repeats and closed venues and opens every link, then the model writes the 7-point block only for the venues that
       survived; missing points are repaired once; the report opens with 1-3 honest sentences for the author.
    2) write_all(): for every venue a ready text. Requirements (language, length, kind) are read from the venue block,
       the model writes an outline, then the text; mechanical checks (length, language, russianisms, hype words,
       numbers that are not in the facts, title) + the Critic (another model) decide; up to 2 revisions; the best
       version is kept; a "check before submitting" list is always appended.
    Nothing is ever submitted anywhere: the author decides. Standard library only; the model and the link checker
    are passed in, so the tests run without network.
UA: Дві роботи.
    1) report(): щонайменше 20 БЕЗКОШТОВНИХ для України місць по світу. Модель спершу пропонує кандидатів у JSON,
       Данте прибирає повтори й закриті місця та відкриває кожне посилання, а модель пише блок із 7 пунктів лише
       для місць, що лишились; пропущені пункти дописуються один раз; звіт починається з 1-3 чесних речень.
    2) write_all(): на кожне місце готовий текст. Вимоги (мова, обсяг, вид) береться з блоку місця, модель пише
       план, потім текст; механічні перевірки (обсяг, мова, русизми, слова-перебільшення, цифри, яких немає у
       фактах, заголовок) + Критик (інша модель) вирішують; до 2 доробок; лишається найкраща версія; блок
       «Перед подачею перевірити» додається завжди.
    Нічого нікуди не подається: вирішує автор. Лише стандартна бібліотека; модель і перевірку посилань передають
    ззовні, тож тести працюють без мережі.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from dante import voice

from dante.paths import ROOT  # EN: portable root (C:\\DANTE by default) / UA: корінь не прив'язаний до диска C
D = ROOT
OUT = D / "outbox"
ART = OUT / "publicist-articles"
REPORT = OUT / "publicist-report.md"

# EN: four regions of five (the author's rule 2026-12-16: >= 20 worldwide). / UA: чотири напрямки по п'ять.
REGIONS = [
    (1, "Україна, ЄС, США, Велика Британія, Азія (журнали, медіа, програми підтримки)"),
    (2, "міжнародні фонди й гранти на open-source та ШІ"),
    (3, "журнали й архіви відкритого доступу без APC, конференції з безкоштовною участю чи грантами на участь"),
    (4, "спільноти, конкурси, хакатони, медіа й технічні блоги"),
]
PER_REGION = 5
TOTAL = 20

# EN: venues the author already learned are closed (lesson 2026-12-15). / UA: місця, про які відомо, що закриті.
CLOSED = ("oscon", "opensource.com")

FIELDS = [
    ("where", "Куди"),
    ("what", "Що подати"),
    ("req", "Вимоги"),
    ("free", "Чому безкоштовно для України"),
    ("why", "Чому саме там"),
    ("risks", "Ризики"),
    ("next", "Наступний крок"),
]
NOT_YET = ("Статей, публікацій, грантів, користувачів-клієнтів і нагород у проєкту ПОКИ НЕМАЄ.")
SHORT_FACTS = ("ДАНТЕ — безкоштовний самовідновлюваний оркестратор для Windows; керує багатьма безкоштовними ШІ; "
               "естафета потягів між моделями з обходом вичерпаних квот; бригади, критик, тестувальники, Майстер; "
               "публічний репозиторій github.com/yuschenko-mehan/dante-public; двомовний EN+UA. " + NOT_YET)


# ---------------------------------------------------------------- helpers / допоміжне

def _default_say():
    from dante.daily_agents import _model_say
    return _model_say


def _json(text: str) -> dict | None:
    """EN: first JSON object in a model answer (balanced braces). / UA: перший JSON-об'єкт у відповіді моделі."""
    from dante.critic import _extract_first_json
    raw = _extract_first_json(text or "")
    try:
        d = json.loads(raw) if raw else None
    except Exception:
        d = None
    return d if isinstance(d, dict) else None


def norm_name(name: str) -> str:
    """EN: name for comparing repeats ("«Hacker News»" == "hacker news"). / UA: назва для пошуку повторів."""
    s = (name or "").casefold()
    s = re.sub(r"[«»\"'`*_()\[\]]", " ", s)
    s = re.sub(r"[^\w]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _url_key(url: str) -> str:
    u = re.sub(r"^https?://(www\.)?", "", (url or "").strip().casefold())
    return u.rstrip("/")


def is_closed(name: str, url: str = "") -> bool:
    t = f"{name} {url}".casefold()
    return any(c in t for c in CLOSED)


def facts(root: Path = D) -> str:
    """EN: the fact base: README + AI-CONTROL + the newest release note + what DANTE does NOT have yet.
       UA: база фактів: README + AI-CONTROL + найсвіжіший реліз + чого в Данте ще НЕМАЄ."""
    parts = []
    repo = root / "dante"
    for p in (repo / "README.md", repo / "AI-CONTROL.md"):
        try:
            parts.append(p.read_text(encoding="utf-8")[:9000])
        except Exception:
            pass
    try:
        rel = sorted(repo.glob("RELEASE-*.md"), key=lambda p: p.stat().st_mtime)
        if rel:
            parts.append("Останній реліз:\n" + rel[-1].read_text(encoding="utf-8")[:3000])
    except Exception:
        pass
    if not parts:
        return SHORT_FACTS
    parts.append("Публічний репозиторій: github.com/yuschenko-mehan/dante-public. " + NOT_YET)
    return "\n\n".join(parts)


# ---------------------------------------------------------------- links / посилання

URL_RE = re.compile(r"https?://[^\s)\]>»\"'<,]+")


def check_url(url: str, timeout: int = 12) -> str:
    """EN: "ok" (opens), "dead" (404/410/no such site) or "unknown" (blocked, slow, server error).
       UA: "ok" (відкривається), "dead" (404/410/немає сайту) або "unknown" (блокує, повільно, помилка сервера)."""
    url = (url or "").rstrip(".;:")
    if not url.startswith(("http://", "https://")):
        return "unknown"
    headers = {"User-Agent": "Mozilla/5.0 (link check)"}
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return "ok" if r.status < 400 else "unknown"
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return "dead"
            if method == "HEAD" and e.code in (400, 403, 405, 501):
                continue                           # EN/UA: some sites refuse HEAD / деякі сайти не приймають HEAD
            return "unknown"
        except urllib.error.URLError as e:
            reason = str(getattr(e, "reason", e)).lower()
            if "name or service not known" in reason or "getaddrinfo" in reason or "nodename" in reason:
                return "dead"
            return "unknown"
        except Exception:
            return "unknown"
    return "unknown"


def check_links(urls, fetch=check_url, limit: int = 80) -> dict:
    """EN: {url: status} for unique urls, 8 at once. / UA: {посилання: стан}, по 8 одночасно."""
    uniq = []
    for u in urls:
        u = (u or "").rstrip(".;:")
        if u and u not in uniq:
            uniq.append(u)
    uniq = uniq[:limit]
    if not uniq:
        return {}
    from concurrent.futures import ThreadPoolExecutor

    def one(u):
        try:
            return fetch(u)
        except Exception:
            return "unknown"
    with ThreadPoolExecutor(max_workers=8) as ex:
        return dict(zip(uniq, ex.map(one, uniq)))


LINK_MARK = {"ok": "✅ відкривається", "dead": "❌ не відкрилось — перевірити", "unknown": "❓ не вдалося перевірити"}


def mark_dead_links(text: str, links: dict) -> str:
    """EN: put a visible mark after every dead link in a text. / UA: позначити кожне мертве посилання в тексті."""
    def rep(m):
        u = m.group(0)
        return u + " [ПОСИЛАННЯ НЕ ВІДКРИЛОСЬ — перевірити]" if links.get(u.rstrip(".;:")) == "dead" else u
    return URL_RE.sub(rep, text or "")


# ---------------------------------------------------------------- report: plan / звіт: план

def _plan_prompt(fx: str, n: int, ban: list[str]) -> str:
    regions = "\n".join(f"{i}) {r}" for i, r in REGIONS)
    banned = ("\nЦІ МІСЦЯ ВЖЕ Є АБО ВІДКИНУТІ, НЕ ПРОПОНУЙ ЇХ: " + "; ".join(ban[:80])) if ban else ""
    return (f"ФАКТИ ПРО ДАНТЕ (і тільки вони):\n{fx[:6000]}\n\n"
            f"Запропонуй {n} РІЗНИХ місць по всьому світу, де варто розповісти про ДАНТЕ. Лише ті, що діють зараз, і "
            "лише БЕЗКОШТОВНІ для України: без внеску за подачу, публікацію (APC) чи участь, або з офіційним "
            "звільненням для українських авторів чи заявників. Розподіли між напрямками приблизно порівну:\n"
            f"{regions}\n\nПосилання давай лише те, яке знаєш напевно (головна сторінка краще, ніж вигадана глибока); "
            "якщо не знаєш — порожній рядок." + banned +
            '\n\nВідповідай ЛИШЕ JSON: {"venues": [{"name": "назва", "country": "країна або «міжнародне»", '
            '"region": 1-4, "kind": "журнал/грант/конференція/спільнота/медіа/конкурс", "url": "https://..."}]}')


def plan_venues(say, fx: str, n: int = 30, ban: list[str] | None = None) -> list[dict]:
    """EN: candidate venues from the model (JSON), up to 2 attempts. / UA: кандидати від моделі (JSON), до 2 спроб."""
    system = voice.system_prompt("publicist", extra="Відповідай лише JSON, без пояснень.")
    for _ in range(2):
        d = _json(say(system, _plan_prompt(fx, n, ban or []), max_tokens=4000))
        rows = (d or {}).get("venues")
        if isinstance(rows, list):
            out = []
            for r in rows:
                if not isinstance(r, dict) or not str(r.get("name", "")).strip():
                    continue
                try:
                    reg = int(r.get("region", 0))
                except Exception:
                    reg = 0
                out.append({"name": str(r["name"]).strip()[:120], "country": str(r.get("country", "")).strip()[:60],
                            "region": reg if 1 <= reg <= len(REGIONS) else 0,
                            "kind": str(r.get("kind", "")).strip()[:40], "url": str(r.get("url", "")).strip()[:300]})
            if out:
                return out
    return []


def select_venues(cands: list[dict], links: dict, total: int = TOTAL, per_region: int = PER_REGION):
    """EN: remove repeats, closed venues and dead links; keep the regions balanced; working links first.
       UA: прибрати повтори, закриті місця й мертві посилання; тримати баланс напрямків; спершу робочі посилання.
       Returns (chosen, rejected[(name, why)])."""
    seen_n, seen_u, rejected, alive = set(), set(), [], []
    for c in cands:
        nk, uk = norm_name(c["name"]), _url_key(c.get("url", ""))
        if nk in seen_n or (uk and uk in seen_u):
            rejected.append((c["name"], "повтор"))
            continue
        seen_n.add(nk)
        if uk:
            seen_u.add(uk)
        if is_closed(c["name"], c.get("url", "")):
            rejected.append((c["name"], "відомо, що закрите"))
            continue
        st = links.get(c.get("url", "").rstrip(".;:"), "none") if c.get("url") else "none"
        if st == "dead":
            rejected.append((c["name"], "посилання не відкрилось"))
            continue
        alive.append(dict(c, link=st))
    rank = {"ok": 0, "unknown": 1, "none": 2}
    alive.sort(key=lambda c: rank.get(c["link"], 3))          # EN/UA: stable: model order kept inside a rank
    chosen, counts = [], {}
    for c in alive:
        if len(chosen) >= total:
            break
        if counts.get(c["region"], 0) < per_region:
            chosen.append(c)
            counts[c["region"]] = counts.get(c["region"], 0) + 1
    for c in alive:                                           # EN/UA: fill up if a region was short / добрати
        if len(chosen) >= total:
            break
        if c not in chosen:
            chosen.append(c)
    order = {r: i for i, (r, _) in enumerate(REGIONS)}
    chosen.sort(key=lambda c: order.get(c["region"], 99))
    return chosen, rejected


# ---------------------------------------------------------------- report: blocks / звіт: блоки

def _block_prompt(fx: str, group: list[tuple[int, dict]]) -> str:
    lines = "\n".join(f"{n}. «{v['name']}» ({v['country'] or '?'}; {v['kind'] or '?'}; {v.get('url') or 'посилання невідоме'})"
                      for n, v in group)
    fmt = "\n".join(f"**{label}:** ..." for _, label in FIELDS)
    return (f"ФАКТИ ПРО ДАНТЕ (і тільки вони):\n{fx[:8000]}\n\nОпиши РІВНО ці місця, з тими самими номерами й назвами:\n"
            f"{lines}\n\nДля кожного — блок рівно в такому вигляді (кожен пункт в один рядок, без вкладених списків):\n"
            f"## N. «Назва» (країна)\n{fmt}\n\nЩо в пунктах: «Куди» — назва, країна, посилання; «Що подати» — стаття, "
            "заявка, демо чи доповідь і кут подачі; «Вимоги» — формат і обсяг, мова, хто може подаватись, дедлайн "
            "(або «перевірити»), документи; «Чому безкоштовно для України» — яке саме звільнення чи чому немає внеску; "
            "«Чому саме там» — чим ДАНТЕ відповідає тематиці й аудиторії, який шанс; «Ризики» — і що підготувати; "
            "«Наступний крок» — одна конкретна дія автора. Чого не знаєш напевно (дедлайн, сума, безкоштовність) — "
            "пиши «перевірити». Нічого про ДАНТЕ не описуй як уже зроблене, якщо цього немає у фактах. Без вступу.")


_HEAD_RE = re.compile(r"^\s*#{0,4}\s*(?:\*\*)?(\d{1,2})\.\s+(.+?)(?:\*\*)?\s*$")


def parse_blocks(md: str, fields: list | None = None) -> dict:
    """EN: {n: {"title", "fields": {key: text}}} from the model's blocks. `fields` = [(key, label)], the Publicist's
           FIELDS by default (Chumak passes its own, 2026-12-20).
       UA: розбір блоків моделі. `fields` = [(ключ, назва)], типово FIELDS Публіциста (Чумак передає свої, 20.12.2026)."""
    items, cur = {}, None
    labels = {label.casefold(): key for key, label in (fields or FIELDS)}
    for line in (md or "").splitlines():
        m = _HEAD_RE.match(line)
        # EN: a header is "## N." or "**N." (or the first numbered line); "2. ..." inside a point is a continuation.
        # UA: заголовок — «## N.» чи «**N.» (або перший нумерований рядок); «2. ...» всередині пункту — продовження.
        if (m and int(m.group(1)) not in items
                and (cur is None or line.lstrip().startswith(("#", "**")) or re.match(r"^\s*\d{1,2}\.\s+«", line))):
            cur = {"title": m.group(2).strip(), "fields": {}}
            items[int(m.group(1))] = cur
            continue
        if cur is None:
            continue
        fm = re.match(r"^\s*(?:[-*]|\d{1,2}[.)])?\s*\*{0,2}([^:*]{3,60}?)\*{0,2}\s*:\s*\*{0,2}\s*(.*)$", line)
        found = fm.group(1).strip().casefold() if fm else ""
        key = next((k for lab, k in labels.items() if found.startswith(lab)), None) if found else None
        if key:
            cur["fields"][key] = fm.group(2).strip()
            cur["_last"] = key
        elif line.strip() and cur.get("_last"):
            k = cur["_last"]                                   # EN/UA: a wrapped line joins its point
            cur["fields"][k] = (cur["fields"][k] + "; " + line.strip(" -*")).strip("; ")
    for it in items.values():
        it.pop("_last", None)
    return items


def missing_fields(item: dict | None, fields: list | None = None) -> list[str]:
    f = (item or {}).get("fields", {})
    return [label for key, label in (fields or FIELDS) if len(f.get(key, "").strip()) < 3]


def _one_line(t: str) -> str:
    return re.sub(r"\s*\n\s*", "; ", (t or "").strip())


def render_item(n: int, venue: dict, item: dict | None, links: dict) -> str:
    """EN: one venue in a fixed format (each point on one line, so split_report and the web read it safely).
       UA: одне місце у сталому вигляді (кожен пункт в один рядок, тож split_report і веб читають його надійно)."""
    title = f"«{venue['name']}»" + (f" ({venue['country']})" if venue.get("country") else "")
    f = (item or {}).get("fields", {})
    out = [f"## {n}. {title}"]
    for key, label in FIELDS:
        val = _one_line(f.get(key, "")) or "[ПЕРЕВІРИТИ: модель не дала цей пункт]"
        out.append(f"**{label}:** {mark_dead_links(val, links)}")
        if key == "where":
            url = venue.get("url", "")
            out.append(f"**Посилання:** {url} ({LINK_MARK.get(venue.get('link'), '❓ не вдалося перевірити')})"
                       if url else "**Посилання:** немає — знайти офіційний сайт")
    miss = missing_fields(item)
    if miss:
        out.append("**⚠️ Неповно:** бракує — " + ", ".join(miss))
    return "\n".join(out)


def detail(say, fx: str, chosen: list[dict]) -> dict:
    """EN: 7-point blocks in groups of five; missing points are asked for once more.
       UA: блоки з 7 пунктів групами по п'ять; пропущені пункти дописуються ще раз."""
    system = voice.system_prompt("publicist", extra="Зараз ти пишеш блоки звіту для автора. Формат — суворо як у "
                                                    "завданні.")
    numbered = list(enumerate(chosen, 1))
    items: dict = {}
    for i in range(0, len(numbered), 5):
        group = numbered[i:i + 5]
        got = parse_blocks(say(system, _block_prompt(fx, group), max_tokens=6000))
        for n, _v in group:
            if n in got:
                items[n] = got[n]
    weak = [(n, v) for n, v in numbered if missing_fields(items.get(n))]
    if weak:
        prev = "\n\n".join(render_item(n, v, items.get(n), {}) for n, v in weak[:10])
        ask = (_block_prompt(fx, weak[:10]) + "\n\nПопередня спроба пропустила пункти (позначені "
               "[ПЕРЕВІРИТИ: модель не дала цей пункт]). Дай ці блоки повністю, усі 7 пунктів:\n\n" + prev[:8000])
        got = parse_blocks(say(system, ask, max_tokens=6000))
        for n, _v in weak:
            if n in got and len(missing_fields(got[n])) < len(missing_fields(items.get(n))):
                items[n] = got[n]
    return items


def rating(say, chosen: list[dict], items: dict) -> list[tuple[int, str]]:
    """EN: top-5 from the model (validated); fallback — complete venues with working links.
       UA: топ-5 від моделі (з перевіркою); запасний — повні пункти з робочими посиланнями."""
    brief = "\n".join(f"{n}. {v['name']} — {_one_line(items.get(n, {}).get('fields', {}).get('why', ''))[:200]}"
                      for n, v in enumerate(chosen, 1))
    d = _json(say(voice.system_prompt("publicist", extra="Відповідай лише JSON."),
                  f"Місця для подачі про ДАНТЕ:\n{brief}\n\nОбери топ-5 за шансом на успіх і користю для ДАНТЕ. "
                  'JSON: {"top": [{"n": номер, "why": "одне речення чому"}]}', max_tokens=1200))
    top = []
    for r in (d or {}).get("top", []) if isinstance((d or {}).get("top"), list) else []:
        try:
            n = int(r.get("n"))
        except Exception:
            continue
        if 1 <= n <= len(chosen) and n not in [t[0] for t in top]:
            top.append((n, _one_line(str(r.get("why", "")))[:240] or "—"))
        if len(top) == 5:
            break
    if len(top) < 5:
        for n, v in enumerate(chosen, 1):
            if len(top) == 5:
                break
            if n not in [t[0] for t in top] and not missing_fields(items.get(n)):
                top.append((n, "повний опис" + (", посилання відкривається" if v.get("link") == "ok" else "")))
    return top


def summary(chosen: list[dict], items: dict, rejected: list) -> str:
    """EN: 1-3 honest sentences for the author, conclusion first. / UA: 1-3 чесні речення, висновок першим."""
    k = len(chosen)
    if not k:
        return "Цього разу жодного місця не знайшов: моделі не відповіли або всі пропозиції відпали."
    ok = sum(1 for c in chosen if c.get("link") == "ok")
    unk = k - ok
    weak = sum(1 for n in range(1, k + 1) if missing_fields(items.get(n)))
    dead = sum(1 for _, why in rejected if why == "посилання не відкрилось")
    s = (f"Знайшов {k} {voice.plural(k, ('місце', 'місця', 'місць'))} для розповіді про Данте, "
         f"усі заявлені як безкоштовні для України.")
    s2 = f" Посилання відкриваються у {ok} з {k}"
    s2 += f", ще {unk} перевірити не вдалося" if unk else ""
    s2 += f"; {dead} {voice.plural(dead, ('місце', 'місця', 'місць'))} з мертвими посиланнями я прибрав." if dead else "."
    s3 = (f" Неповних описів: {weak}." if weak else "")
    s4 = " Безкоштовність і дедлайни пропонує модель, тож перед подачею їх треба звірити на сайті місця."
    return s + s2 + s3 + s4


def report(say=None, fetch=check_url, root: Path = D, out: Path | None = None) -> dict | None:
    """EN: build and write publicist-report.md. Returns stats, or None when the model gave no plan (caller falls back).
       UA: зібрати й записати publicist-report.md. Повертає підсумок або None, якщо модель не дала плану."""
    say = say or _default_say()
    out = out or (root / "outbox")
    fx = facts(root)
    cands = plan_venues(say, fx, n=30)
    if not cands:
        return None
    links = check_links([c["url"] for c in cands if c.get("url")], fetch=fetch)
    chosen, rejected = select_venues(cands, links)
    if len(chosen) < TOTAL:                                   # EN/UA: one more round for the missing ones / ще раунд
        more = plan_venues(say, fx, n=TOTAL - len(chosen) + 8,
                           ban=[c["name"] for c in cands] + [r[0] for r in rejected])
        if more:
            links.update(check_links([c["url"] for c in more if c.get("url")], fetch=fetch))
            chosen, rejected = select_venues(cands + more, links)
    items = detail(say, fx, chosen)
    extra_urls = [u for it in items.values() for v in it.get("fields", {}).values() for u in URL_RE.findall(v)]
    links.update(check_links([u for u in extra_urls if u.rstrip(".;:") not in links], fetch=fetch))
    top = rating(say, chosen, items) if chosen else []
    day = time.strftime("%Y-%m-%d %H:%M")
    body = [f"# Публіцист / Publicist — {day}", "", summary(chosen, items, rejected), "", "---", ""]
    body += [render_item(n, v, items.get(n), links) + "\n" for n, v in enumerate(chosen, 1)]
    if top:
        body += ["## РЕЙТИНГ топ-5", ""] + [f"{i}. **{chosen[n - 1]['name']}** (№{n}) — {why}"
                                             for i, (n, why) in enumerate(top, 1)] + [""]
    if rejected:
        body += ["### Відкинуто", ""] + [f"- {name} — {why}" for name, why in rejected[:40]] + [""]
    body += [f"Посилання перевірені {day} запитом до сайту. Решту (вимоги, безкоштовність, дедлайни) пише модель — "
             "це пропозиції, а не перевірені факти. Нічого нікуди не подано."]
    out.mkdir(parents=True, exist_ok=True)
    (out / "publicist-report.md").write_text("\n".join(body) + "\n", encoding="utf-8")
    return {"venues": len(chosen), "links_ok": sum(1 for c in chosen if c.get("link") == "ok"),
            "incomplete": sum(1 for n in range(1, len(chosen) + 1) if missing_fields(items.get(n))),
            "rejected": len(rejected)}


# ---------------------------------------------------------------- articles: requirements and checks
# ---------------------------------------------------------------- статті: вимоги й перевірки

_POST_WORDS = ("пост", "допис", "tweet", "reddit", "hacker news", "show hn", "mastodon", "linkedin", "x.com", "твіт")


def parse_requirements(text: str) -> dict:
    """EN: language, length and kind of text from the venue block. / UA: мова, обсяг і вид тексту з блоку місця."""
    t = (text or "").casefold()
    lang = "uk"
    m = re.search(r"мов\w*[^\n.;]{0,40}?(англ|english|укр|ukrain)", t)
    if m:
        lang = "en" if m.group(1) in ("англ", "english") else "uk"
    elif re.search(r"англійськ|english", t) and not re.search(r"українськ", t):
        lang = "en"
    kind = "post" if any(w in t for w in _POST_WORDS) else (
        "application" if re.search(r"заявк|application|proposal", t) else "article")
    lo, hi = (80, 400) if kind == "post" else (600, 1200)
    r = re.search(r"(\d[\d\s]{1,6})\s*(?:–|-|—|до)\s*(\d[\d\s]{1,6})\s*(слів|words|знак|символ|characters)", t)
    one = re.search(r"(?:до|не більше|max(?:imum)?|up to)\s*(\d[\d\s]{1,6})\s*(слів|words|знак|символ|characters)", t)
    single = re.search(r"(\d[\d\s]{1,6})\s*(слів|words|знак|символ|characters)", t)

    def words(n: str, unit: str) -> int:
        v = int(re.sub(r"\s", "", n))
        return round(v / 6.5) if unit.startswith(("знак", "символ", "char")) else v
    if r:
        lo, hi = words(r.group(1), r.group(3)), words(r.group(2), r.group(3))
    elif one:
        hi = words(one.group(1), one.group(2))
        lo = min(lo, int(hi * 0.6))
    elif single:
        v = words(single.group(1), single.group(2))
        lo, hi = int(v * 0.8), int(v * 1.2)
    if lo > hi:
        lo, hi = hi, lo
    return {"lang": lang, "min_words": max(20, lo), "max_words": max(40, hi), "kind": kind}


CHECKLIST = "Перед подачею перевірити:"
_HYPE = re.compile(r"(революційн\w*|унікальн\w*|найкращ\w*|перш\w+ у світі|світового рівня|проривн\w*|ідеальн\w*|"
                   r"не має аналогів|revolutionary|groundbreaking|world[- ]class|best[- ]in[- ]class|first[- ]ever|"
                   r"game[- ]chang\w*|unparalleled|unique in the world)", re.I)
_NUM = re.compile(r"(?<![\w.,/])(\d{1,3}(?:[ \u00a0]\d{3})+|\d+(?:[.,]\d+)?)(\s*%)?")
_PLACEHOLDER = re.compile(r"\[ПЕРЕВІРИТИ[^\]]*\]", re.I)


def _body(text: str) -> str:
    """EN: the text without the checklist, placeholders, links and header comments. / UA: текст без службового."""
    t = re.split(re.escape(CHECKLIST), text or "", maxsplit=1)[0]
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = _PLACEHOLDER.sub(" ", t)
    return URL_RE.sub(" ", t)


def numbers_not_in_facts(text: str, fx: str, allowed: str = "") -> list[str]:
    """EN: numbers in the text (>= 10, or any percent) that appear nowhere in the facts — a sign of invention.
       Years 1990-2035 are allowed. UA: цифри в тексті (>= 10 або відсотки), яких немає у фактах, — ознака вигадки."""
    known = set()
    for src in (fx or "", allowed or ""):
        for m in _NUM.finditer(src):
            known.add(re.sub(r"[\s\u00a0]", "", m.group(1)).replace(",", "."))
    body = re.sub(r"(?m)^\s*\d{1,2}[.)]\s", " ", _body(text))          # EN/UA: list numbering is not a fact
    bad = []
    for m in _NUM.finditer(body):
        v = re.sub(r"[\s\u00a0]", "", m.group(1)).replace(",", ".")
        pct = bool(m.group(2))
        try:
            f = float(v)
        except ValueError:
            continue
        if not pct and (f < 10 or (1990 <= f <= 2035 and f.is_integer())):
            continue
        if v not in known:
            shown = m.group(0).strip()
            if shown not in bad:
                bad.append(shown)
    return bad


def word_count(text: str) -> int:
    t = re.sub(r"(?m)^#+\s*", "", _body(text))
    return len(re.findall(r"[\w'’-]+", t))


def check_article(text: str, req: dict, fx: str = "", allowed: str = "") -> list[tuple[str, str]]:
    """EN: mechanical problems of a ready text: [(code, plain-language detail)]. [] = fine.
       Codes: empty, no_title, too_short, too_long, wrong_language, russian_letters, russianisms, hype,
       numbers_not_in_facts, no_checklist (the last one is fixed automatically, the rest go back to the model).
       UA: механічні проблеми готового тексту: [(код, пояснення простими словами)]. [] = усе гаразд."""
    t = (text or "").strip()
    if not t:
        return [("empty", "Текст порожній.")]
    out = []
    first = next((ln for ln in t.splitlines() if ln.strip()), "")
    if not first.lstrip().startswith("# "):
        out.append(("no_title", "Текст має починатися з рядка «# Заголовок»."))
    n = word_count(t)
    lo, hi = req.get("min_words", 600), req.get("max_words", 1200)
    if n < lo * 0.9:
        out.append(("too_short", f"Обсяг {n} слів, а потрібно {lo}–{hi}."))
    elif n > hi * 1.1:
        out.append(("too_long", f"Обсяг {n} слів, а потрібно {lo}–{hi}: скороти без втрати фактів."))
    cyr, lat = voice._letters(_body(t))
    total = cyr + lat
    if total >= 40:
        if req.get("lang") == "en" and cyr > 0.2 * total:
            out.append(("wrong_language", "Місце вимагає англійську, а текст переважно не англійською."))
        if req.get("lang") == "uk" and cyr < 0.6 * total:
            out.append(("wrong_language", "Місце вимагає українську, а текст переважно не українською."))
    if req.get("lang") == "uk":
        if voice._RUSSIAN_ONLY.search(_body(t)):
            out.append(("russian_letters", "У тексті є російські літери (ы, э, ъ, ё)."))
        rus = voice.find_russianisms(_body(t))
        if rus:
            out.append(("russianisms", "Русизми: " + "; ".join(f"«{w}» → {fix}" for w, fix in rus[:10]) + "."))
    hype = sorted({m.group(1).lower() for m in _HYPE.finditer(_body(t))})
    if hype:
        out.append(("hype", "Перебільшення без доказів: " + ", ".join(hype[:8]) + "."))
    nums = numbers_not_in_facts(t, fx, allowed)
    if nums:
        out.append(("numbers_not_in_facts", "Цифри, яких немає у фактах: " + ", ".join(nums[:10]) +
                    ". Прибери їх або заміни на [ПЕРЕВІРИТИ: ...]."))
    if CHECKLIST.casefold() not in t.casefold():
        out.append(("no_checklist", "Немає блоку «Перед подачею перевірити:»."))
    return out


AUTO_FIXED = {"no_checklist"}


def ensure_checklist(text: str, req: dict, venue_title: str, dead_links: list[str]) -> str:
    """EN: always end with a concrete "check before submitting" list (keeps the model's one and adds what is missing).
       UA: завжди закінчувати конкретним списком «Перед подачею перевірити» (лишає список моделі й додає бракуюче)."""
    t = (text or "").rstrip()
    must = [f"дедлайн, шаблон і правила подачі на сайті місця «{venue_title}»",
            "що подача й публікація справді безкоштовні для заявників з України",
            f"обсяг ({word_count(t)} слів; вимога {req['min_words']}–{req['max_words']}) і мову "
            f"({'англійська' if req['lang'] == 'en' else 'українська'})"]
    holes = sorted({m.group(0) for m in _PLACEHOLDER.finditer(t)})
    must += [f"заповнити {h}" for h in holes[:10]]
    must += [f"посилання {u} не відкрилось — знайти правильне" for u in dead_links[:5]]
    if CHECKLIST.casefold() in t.casefold():
        tail = re.split(re.escape(CHECKLIST), t, maxsplit=1, flags=re.I)[1].casefold()
        add = [m for m in must if m.split(" ", 2)[-1][:25].casefold() not in tail]
        return t + ("\n" + "\n".join(f"- {m}" for m in add) if add else "") + "\n"
    return t + f"\n\n---\n\n**{CHECKLIST}**\n" + "\n".join(f"- {m}" for m in must) + "\n"


# ---------------------------------------------------------------- articles: writing / статті: написання

def plan_article(say, item: dict, fx: str, req: dict) -> dict | None:
    """EN: outline before writing (as Claude plans): thesis, audience, sections, which facts to use.
       UA: план перед письмом (як планує Claude): головна думка, аудиторія, розділи, які факти брати."""
    d = _json(say(voice.system_prompt("writer", extra="Зараз лише план, відповідай лише JSON."),
                  f"ФАКТИ ПРО ДАНТЕ:\n{fx[:10000]}\n\nМІСЦЕ І ВИМОГИ:\n№{item['n']}. {item['title']}\n{item['text'][:3000]}\n\n"
                  f"Вид тексту: {req['kind']}; мова: {'англійська' if req['lang'] == 'en' else 'українська'}; "
                  f"обсяг {req['min_words']}–{req['max_words']} слів.\nСклади план тексту. JSON: {{\"title\": \"...\", "
                  "\"thesis\": \"головна думка одним реченням\", \"audience\": \"хто читає і що їм важливо\", "
                  "\"sections\": [\"розділ: що в ньому\"], \"facts\": [\"факти з ФАКТІВ, на які спираємось\"], "
                  "\"unknown\": [\"чого немає у фактах і треба позначити [ПЕРЕВІРИТИ]\"]}", max_tokens=1500))
    if d and isinstance(d.get("sections"), list) and d["sections"]:
        return d
    return None


def critic(say, text: str, fx: str, req: dict, avoid: str = "") -> dict:
    """EN: a different model checks facts AND fit to the venue. / UA: інша модель перевіряє факти І відповідність місцю."""
    raw = say("Ти — суворий Критик. Перевіряєш текст про ДАНТЕ: кожне фактичне твердження — лише за наданими "
              "ФАКТАМИ, і чи текст відповідає вимогам місця. Відповідай ЛИШЕ JSON.",
              f"ФАКТИ:\n{fx[:14000]}\n\nВИМОГИ МІСЦЯ: мова {req['lang']}, обсяг {req['min_words']}–{req['max_words']} слів, "
              f"вид {req['kind']}.\n\nТЕКСТ:\n{text[:14000]}\n\nПоверни JSON: {{\"verdict\": \"ok\" або \"fix\", "
              "\"unsupported\": [твердження, яких немає у фактах або які їм суперечать — вигадані цифри, користувачі, "
              "нагороди, публікації, партнери, функції], \"style\": [що заважає подачі: немає головної думки на "
              "початку, вода, повтори, не та структура для цього місця], \"notes\": \"коротко\"}}. Плани, подані як "
              "плани, і позначки [ПЕРЕВІРИТИ] — не помилка.", max_tokens=1500, avoid=avoid)
    d = _json(raw)
    if not d or d.get("verdict") not in ("ok", "fix"):
        return {"verdict": "unknown", "unsupported": [], "style": [], "notes": "Критик не відповів у форматі"}
    d["unsupported"] = [str(x) for x in d.get("unsupported") or [] if str(x).strip()][:20]
    d["style"] = [str(x) for x in d.get("style") or [] if str(x).strip()][:10]
    return d


def _score(issues: list, v: dict) -> int:
    return (sum(1 for c, _ in issues if c not in AUTO_FIXED) + 2 * len(v.get("unsupported", []))
            + (1 if v.get("verdict") == "fix" and not v.get("unsupported") and v.get("style") else 0))


def _write_prompt(item: dict, fx: str, req: dict, plan: dict | None) -> str:
    p = (f"ФАКТИ ПРО ДАНТЕ (і тільки вони):\n{fx[:14000]}\n\nМІСЦЕ І ВИМОГИ:\n№{item['n']}. {item['title']}\n"
         f"{item['text'][:4000]}\n\nНапиши ГОТОВИЙ текст ({req['kind']}) про ДАНТЕ саме для цього місця. Мова: "
         f"{'англійська' if req['lang'] == 'en' else 'українська'}. Обсяг: {req['min_words']}–{req['max_words']} слів. "
         "Почни з рядка «# Заголовок». Наприкінці — блок «Перед подачею перевірити:».")
    if plan:
        p += "\n\nПЛАН (тримайся його):\n" + json.dumps(plan, ensure_ascii=False)[:3000]
    return p


def _revise_prompt(base: str, text: str, issues: list, v: dict) -> str:
    probs = [d for c, d in issues if c not in AUTO_FIXED]
    probs += [f"Немає у фактах: {x} — прибери або заміни на [ПЕРЕВІРИТИ: ...]" for x in v.get("unsupported", [])]
    probs += [f"Подача: {x}" for x in v.get("style", [])]
    return (base + "\n\nПОПЕРЕДНЯ ВЕРСІЯ мала проблеми. Виправ УСІ, решту лиши як є:\n" +
            "\n".join(f"- {p}" for p in probs) + f"\n\nПОПЕРЕДНЯ ВЕРСІЯ:\n{text[:9000]}")


def write_article(item: dict, fx: str, say=None, rounds: int = 2, fetch=check_url) -> dict:
    """EN: requirements -> outline -> text -> checks + Critic -> up to `rounds` revisions -> best version + checklist.
       UA: вимоги -> план -> текст -> перевірки + Критик -> до `rounds` доробок -> найкраща версія + список перевірки."""
    say = say or _default_say()
    req = parse_requirements(item.get("title", "") + "\n" + item.get("text", ""))
    allowed = item.get("title", "") + "\n" + item.get("text", "")
    plan = plan_article(say, item, fx, req)
    who: list = []
    base = _write_prompt(item, fx, req, plan)
    sys_w = voice.system_prompt("writer")
    text = say(sys_w, base, max_tokens=6000, who=who)
    writer = who[0] if who else ""
    if not text:
        return {"n": item["n"], "title": item["title"], "status": "❌ не написано", "text": "", "issues": [],
                "critic": {}, "fixed": False, "writer": "", "plan": plan, "rounds": 0}
    best = None
    used = 0
    for r in range(rounds + 1):
        issues = check_article(text, req, fx, allowed)
        v = critic(say, text, fx, req, avoid=writer)
        sc = _score(issues, v)
        if best is None or sc < best[0]:
            best = (sc, text, issues, v)
        if sc == 0 and v["verdict"] != "fix":
            break
        if r == rounds:
            break
        t2 = say(sys_w, _revise_prompt(base, text, issues, v), max_tokens=6000)
        if not t2:
            break
        text, used = t2, used + 1
    _sc, text, issues, v = best
    links = check_links(URL_RE.findall(text), fetch=fetch)
    dead = [u for u, s in links.items() if s == "dead"]
    text = ensure_checklist(mark_dead_links(text, links), req, item["title"], dead)
    issues = [i for i in check_article(text, req, fx, allowed) if i[0] not in AUTO_FIXED]
    if v["unsupported"]:
        status = "⚠️ Критик: є непідтверджене"
    elif issues:
        status = "⚠️ Не за вимогами: " + "; ".join(c for c, _ in issues)
    elif v["verdict"] == "unknown":
        status = "⚠️ Критик не дав вердикту — перевірити вручну"
    else:
        status = "✅ Достовірно і за вимогами"
    return {"n": item["n"], "title": item["title"], "status": status, "fixed": used > 0, "writer": writer,
            "critic": v, "issues": issues, "plan": plan, "rounds": used, "req": req, "dead_links": dead, "text": text}


def _slug(t: str) -> str:
    s = re.sub(r"[^0-9A-Za-zА-Яа-яІіЇїЄєҐґ]+", "-", t).strip("-")
    return s[:50] or "venue"


def write_all(limit: int = 0, say=None, root: Path = D, fetch=check_url, workers: int = 4) -> int:
    """EN: a ready text for every venue of the report + INDEX.md. / UA: готовий текст на кожне місце звіту + INDEX.md."""
    from dante.daily_agents import split_report
    say = say or _default_say()
    out = root / "outbox"
    rep = out / "publicist-report.md"
    if not rep.exists() and report(say=say, fetch=fetch, root=root) is None:
        return 0
    items = split_report(rep.read_text(encoding="utf-8"))
    if limit:
        items = items[:limit]
    fx = facts(root)
    art = out / "publicist-articles"
    art.mkdir(parents=True, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        res = list(ex.map(lambda it: write_article(it, fx, say=say, fetch=fetch), items))
    ok = sum(1 for r in res if r["status"].startswith("✅"))
    k = len(res)
    idx = [f"# Статті Публіциста — {time.strftime('%Y-%m-%d %H:%M')}\n",
           (f"Готово {k} {voice.plural(k, ('текст', 'тексти', 'текстів'))}; без зауважень — {ok}. "
            "Нічого не подано: подає лише автор, після списку «Перед подачею перевірити» в кінці кожного тексту.\n"),
           "| № | Куди | Стан | Слів | Файл |", "|---|---|---|---|---|"]
    for r in res:
        fn = f"{r['n']:02d}-{_slug(r['title'])}.md"
        c = r.get("critic", {})
        un = "\n".join(f"- {x}" for x in c.get("unsupported", [])) or "- немає"
        iss = "\n".join(f"- {d}" for _, d in r.get("issues", [])) or "- немає"
        head = (f"<!-- {r['title']} | {r['status']} | автор-модель: {r.get('writer', '')} | доробок: {r.get('rounds', 0)} -->\n"
                f"> **Куди:** {r['title']}  \n> **Стан:** {r['status']}  \n> **Критик, непідтверджене:**\n{un}\n"
                f"> **Механічна перевірка:**\n{iss}\n\n---\n\n")
        (art / fn).write_text(head + r.get("text", ""), encoding="utf-8")
        idx.append(f"| {r['n']} | {r['title'][:60]} | {r['status'][:60]} | {word_count(r.get('text', ''))} | {fn} |")
    (art / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    print(f"articles: {k}, ok: {ok}")
    return k


def main(argv=None) -> int:
    import sys
    argv = sys.argv[1:] if argv is None else argv
    which = argv[0] if argv else "report"
    if which == "report":
        st = report()
        print(st if st is not None else "publicist: no plan from the models / моделі не дали плану")
    elif which == "articles":
        write_all(int(argv[1]) if len(argv) > 1 else 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
