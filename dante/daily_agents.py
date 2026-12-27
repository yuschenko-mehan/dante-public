"""
daily_agents.py — run the daily subagents and write their reports to outbox.
daily_agents.py — запуск щоденних субагентів і запис їхніх звітів у outbox.

EN: Publicist writes promotion ideas (via a free local/cloud model); Commandant does a SAFE dry-run
    cleanup scan of outbox (lists archive candidates, moves NOTHING). Both write a report the web
    dashboard shows. Defensive: never raises.
UA: Публіцист пише ідеї просування (безкоштовною локальною/хмарною моделлю); Комендант робить
    БЕЗПЕЧНИЙ сухий скан outbox (перелік кандидатів на архів, НІЧОГО не переносить). Обидва пишуть
    звіт, який показує веб-дашборд. Захищено: не кидає винятків.
"""
from __future__ import annotations

import sys
import re
import time
from pathlib import Path
from dante.paths import ROOT

D = ROOT
OUT = D / "outbox"


def _model_say(system: str, user: str, max_tokens: int = 600, avoid: str = "", who: list | None = None) -> str:
    # EN: first free provider that answers (local first). / UA: перший безкоштовний, що відповість.
    try:
        from dante.config import load_settings
        from dante.llm import OpenAICompatibleLLM
        s = load_settings()
        local_first = max_tokens <= 600
        provs = sorted(s.active_providers(), key=lambda p: (0 if p.base_url.startswith("http://127.0.0.1") else 1)
                       if local_first else (0 if "gemini" in p.name else 1))
        for p in provs:
            if getattr(p, "paid", False) or (avoid and p.name == avoid):
                continue
            try:
                r = OpenAICompatibleLLM(p, s).complete(system, user, max_tokens=max_tokens, timeout_s=240, retries=1)
                t = getattr(r, "content", "").strip()
                if t:
                    if who is not None:
                        who.append(p.name)
                    return t
            except Exception:
                continue
    except Exception:
        pass
    return ""


def publicist() -> None:
    """EN: the new Publicist (dante/publicist.py: plan -> links checked -> blocks -> rating -> summary); the old
           single-pass report stays as a fallback when the models give no plan.
       UA: новий Публіцист (dante/publicist.py: план -> перевірка посилань -> блоки -> рейтинг -> підсумок); старий
           звіт в один прохід лишається запасним, коли моделі не дають плану."""
    try:
        from dante import publicist as pub
        st = pub.report(root=D, out=OUT)
        if st is not None:
            print(f"publicist report written: {st}")
            return
    except Exception as e:
        print(f"publicist: new pipeline failed ({type(e).__name__}: {str(e)[:120]}), using the old one")
    _publicist_legacy()


def _publicist_legacy() -> None:
    # EN: facts the model may rely on — everything else must be phrased as a PROPOSAL, never as done.
    # UA: факти, на які модель може спиратись; решта — лише як ПРОПОЗИЦІЯ, ніколи як «вже зроблено».
    facts = ("Факти (і тільки вони): ДАНТЕ — безкоштовний самовідновлюваний оркестратор для Windows; керує "
             "багатьма безкоштовними ШІ; естафета потягів між моделями з обходом вичерпаних квот; бригади, "
             "критик, тестувальники, Майстер; публічний репозиторій github.com/yuschenko-mehan/dante-public; "
             "двомовний EN+UA. Статей, публікацій і грантів у проєкту ПОКИ НЕМАЄ.")
    # EN: author's rule (2026-12-16): at least 20 proposals WORLDWIDE, all FREE for Ukraine, each WITH REQUIREMENTS.
    # UA: правило автора (16.12.2026): мінімум 20 пропозицій ПО ВСЬОМУ СВІТУ, усі БЕЗКОШТОВНІ для України, кожна З ВИМОГАМИ.
    ask = (facts + "\n\nЗвіт публіциста українською: щонайменше 20 ПРОПОЗИЦІЙ по всьому світу (Україна, ЄС, США, "
           "Велика Британія, Азія, міжнародні фонди й конференції; журнали відкритого доступу, гранти на open-source та ШІ, "
           "конкурси, конференції, спільноти, медіа). ОБОВ'ЯЗКОВО лише БЕЗКОШТОВНІ для України: без внеску за подачу, "
           "публікацію (APC) чи участь, або з офіційним звільненням/знижкою 100 % для українських авторів чи заявників "
           "(назви, яке саме). Платні — не пропонуй. Для КОЖНОЇ — блок: 1) куди саме (назва, країна, посилання, якщо знаєш "
           "напевно); 2) ЩО САМЕ подати (стаття/заявка/демо/доповідь, кут подачі); 3) ВИМОГИ: формат і обсяг, мова, хто може "
           "подаватись, дедлайн (або «перевірити»), потрібні документи; 4) чому безкоштовно для України; 5) ЧОМУ САМЕ ТАМ — "
           "аналіз відповідності ДАНТЕ (тематика, аудиторія, шанс); 6) ризики й що підготувати; 7) наступний крок. "
           "Наприкінці — рейтинг топ-5 з обґрунтуванням. Не вигадуй фактів про ДАНТЕ: нічого не описуй як уже зроблене; "
           "якщо не впевнений у дедлайні, сумі чи безкоштовності — так і пиши «перевірити».")
    # EN: four quarters of 5 (one long answer gets cut by the model). / UA: чотири частини по 5 (довгу відповідь модель обрізає).
    sys_p = ("Ти — чесний публіцист проєкту ДАНТЕ і аналітик можливостей у світі. Ніколи не вигадуєш досягнень; "
             "кожну пропозицію обґрунтовуєш; пропонуєш лише безкоштовне для України.")
    parts_spec = [
        (1, 5, "Україна, ЄС, США, Велика Британія, Азія"),
        (6, 10, "міжнародні фонди й гранти на open-source та ШІ"),
        (11, 15, "журнали й архіви відкритого доступу без APC, конференції з безкоштовною участю чи грантами на участь"),
        (16, 20, "спільноти, конкурси, хакатони, медіа й технічні блоги"),
    ]
    parts = []
    used: list[str] = []
    for a, b, where in parts_spec:
        prev = "\n\n".join(parts)
        ban = ("\n\nЦІ МІСЦЯ ВЖЕ Є, НЕ ПОВТОРЮЙ ЖОДНОГО: " + "; ".join(used)) if used else ""
        tail = ("\n\nПопередні пропозиції (для контексту):\n" + prev[-6000:]) if prev else ""
        last = " І в кінці рейтинг топ-5 з усіх 20." if b == 20 else ""
        q = (ask + f"\n\nЗАРАЗ дай ЛИШЕ пропозиції з номерами {a}-{b} ({where}) — нумеруй саме {a}, {a + 1}…{b}, "
             "лише організації, що діють зараз (закриті, як OSCON чи opensource.com, не пропонуй), повністю, без вступу."
             + last + ban + tail)
        p = ""
        for _try in range(2):
            p = _model_say(sys_p, q, max_tokens=6000)
            names = re.findall(r"«([^»]{3,80})»", p.split("РЕЙТИНГ")[0]) if p else []
            # EN: a repeat of an earlier place -> ask once more / UA: повтор уже наявного місця -> ще одна спроба
            if p and not any(n.lower() in (u.lower() for u in used) for n in names):
                break
            q += "\n\nУВАГА: попередня спроба повторила вже наявні місця. Дай ІНШІ організації."
        if not p:
            break
        used += re.findall(r"«([^»]{3,80})»", p.split("РЕЙТИНГ")[0])
        parts.append(p.strip())
    p1 = "\n\n".join(parts[:2]); p2 = "\n\n".join(parts[2:])
    txt = (p1 + "\n\n" + p2).strip() or (
        "Публіцист (резерв — моделі недоступні зараз):\n"
        "- Підготувати чернетку статті про автономний складач коду (новизна: конструктор конструкторів).\n"
        "- Націлитись на журнали відкритого доступу з DOAJ (Software/AI).\n"
        "- Шукати гранти на open-source ШІ (напр. програми для відкритих інструментів).\n"
        "- Викласти демо й README (укр+англ) як вітрину.")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "publicist-report.md").write_text(
        f"# Публіцист / Publicist — {time.strftime('%Y-%m-%d %H:%M')}\n\n{txt}\n", encoding="utf-8")
    print("publicist report written")


def commandant() -> None:
    # EN: SAFE dry-run scan of outbox only (fast; never touches the huge proby tree). / UA: сухий скан лише outbox.
    body = ""
    try:
        from dante.commandant import run
        res = run(str(OUT), str(D / "_archive"), llm=None, dry_run=True)
        cands = res.get("candidates", [])[:40]
        if cands:
            lines = [f"- {c['path']} ({c['size']} б, {c['age_days']:.0f} дн) — {c['reason']}" for c in cands]
            body = ("Сухий скан outbox (нічого НЕ переносилось). Кандидати на архів:\n" + "\n".join(lines))
        else:
            body = "Старих файлів на архів не знайдено (outbox чистий)."
    except Exception as e:
        body = f"Комендант: скан недоступний: {e}"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "commandant-report.md").write_text(
        f"# Комендант / Commandant — {time.strftime('%Y-%m-%d %H:%M')}\n\n{body}\n", encoding="utf-8")
    print("commandant report written")



# ---------------------------------------------------------------------------------------------------------------
# EN: Publicist articles (author's rule 2026-12-17): for EVERY proposal of the report a READY article about DANTE,
#     written to that venue's requirements; the Critic (a different model) checks every claim against the facts;
#     unsupported claims are fixed once, then marked. Nothing is submitted anywhere — the author decides.
# UA: Статті Публіциста (правило автора 17.12.2026): на КОЖНУ пропозицію звіту — ГОТОВА стаття про ДАНТЕ
#     за вимогами цього місця; Критик (інша модель) перевіряє кожне твердження за фактами; непідтверджене
#     виправляється один раз, потім позначається. Нічого нікуди не подається — вирішує автор.
# ---------------------------------------------------------------------------------------------------------------
ART = OUT / "publicist-articles"


def _facts_long() -> str:
    """EN: fact base = README (what DANTE really is) + measured numbers. UA: база фактів = README + виміри."""
    parts = []
    for p in (D / "dante" / "README.md", D / "dante" / "AI-CONTROL.md"):
        try:
            parts.append(p.read_text(encoding="utf-8")[:9000])
        except Exception:
            pass
    parts.append("Публічний репозиторій: github.com/yuschenko-mehan/dante-public. Ліцензія й автор — як у README. "
                 "Статей, публікацій, грантів, користувачів-клієнтів і нагород у проєкту ПОКИ НЕМАЄ.")
    return "\n\n".join(parts)


def split_report(md: str) -> list[dict]:
    """EN: numbered proposals 1..N of the report (rating block excluded). UA: нумеровані пропозиції звіту."""
    body = re.split(r"\n#+\s*(?:РЕЙТИНГ|Рейтинг|Топ-5|ТОП-5)", md)[0]
    items, cur = [], None
    for line in body.splitlines():
        m = re.match(r"^\s*(?:#+\s*)?(?:\*\*)?(\d{1,2})\.\s+(.+?)(?:\*\*)?\s*$", line)
        if m and (not cur or int(m.group(1)) == cur["n"] + 1):
            cur = {"n": int(m.group(1)), "title": m.group(2).strip(), "text": ""}
            items.append(cur)
        elif cur:
            cur["text"] += line + "\n"
    return items


def _slug(t: str) -> str:
    s = re.sub(r"[^0-9A-Za-zА-Яа-яІіЇїЄєҐґ]+", "-", t).strip("-")
    return s[:50] or "venue"


def critic_check(article: str, facts: str, avoid: str = "") -> dict:
    """EN: verdict JSON from a different model. UA: вердикт іншої моделі."""
    raw = _model_say(
        "Ти — суворий Критик достовірності. Перевіряєш кожне фактичне твердження статті про ДАНТЕ лише за наданими "
        "фактами. Відповідай ЛИШЕ JSON.",
        f"ФАКТИ:\n{facts[:14000]}\n\nСТАТТЯ:\n{article[:14000]}\n\nПоверни JSON: {{\"verdict\": \"ok\" або \"fix\", "
        "\"unsupported\": [твердження, яких немає у фактах або які їм суперечать — вигадані цифри, користувачі, "
        "нагороди, публікації, партнери, функції], \"notes\": \"коротко\"}}. Оцінки й плани, подані як плани, — не помилка.",
        max_tokens=1500, avoid=avoid)
    m = re.search(r"\{.*\}", raw or "", re.S)
    try:
        import json
        d = json.loads(m.group(0)) if m else {}
    except Exception:
        d = {}
    if not isinstance(d, dict) or d.get("verdict") not in ("ok", "fix"):
        return {"verdict": "unknown", "unsupported": [], "notes": "Критик не відповів у форматі — перевірити вручну"}
    d.setdefault("unsupported", [])
    return d


def write_article(item: dict, facts: str) -> dict:
    sys_w = ("Ти — публіцист проєкту ДАНТЕ. Пишеш ГОТОВІ до подачі тексти за вимогами конкретного місця. "
             "Ніколи не вигадуєш фактів: лише те, що є у ФАКТАХ; чого не знаєш — пиши [ПЕРЕВІРИТИ: що саме].")
    ask = (f"ФАКТИ ПРО ДАНТЕ:\n{facts[:14000]}\n\nМІСЦЕ І ВИМОГИ (з аналізу публіциста):\n№{item['n']}. {item['title']}\n"
           f"{item['text'][:4000]}\n\nНапиши ГОТОВУ статтю/заявку/пост про ДАНТЕ саме для цього місця: дотримуйся мови, "
           "формату, структури й обсягу з вимог (якщо обсяг не вказаний — 600–1200 слів; для постів у спільнотах — "
           "їхній звичний формат). Почни з рядка «# Заголовок». Наприкінці — блок «Перед подачею перевірити:» зі "
           "списком того, що автор має звірити на сайті місця (дедлайн, шаблон, безкоштовність).")
    who: list = []
    text = _model_say(sys_w, ask, max_tokens=6000, who=who)
    writer = who[0] if who else ""
    if not text:
        return {"n": item["n"], "title": item["title"], "status": "❌ не написано", "text": ""}
    v = critic_check(text, facts, avoid=writer)
    fixed = False
    if v["verdict"] == "fix" and v["unsupported"]:
        bad = "\n".join(f"- {x}" for x in v["unsupported"][:20])
        t2 = _model_say(sys_w, ask + f"\n\nПОПЕРЕДНЯ ВЕРСІЯ мала непідтверджені твердження — прибери або заміни їх на "
                        f"[ПЕРЕВІРИТИ]:\n{bad}\n\nПОПЕРЕДНЯ ВЕРСІЯ:\n{text[:9000]}", max_tokens=6000)
        if t2:
            text, fixed = t2, True
            v = critic_check(text, facts, avoid=writer)
    status = {"ok": "✅ Критик: достовірно", "fix": "⚠️ Критик: є непідтверджене", "unknown": "⚠️ Критик не дав вердикту"}[v["verdict"]]
    return {"n": item["n"], "title": item["title"], "status": status, "fixed": fixed, "writer": writer,
            "critic": v, "text": text}


def articles(limit: int = 0) -> int:
    """EN: ready texts via the new pipeline (outline, checks, Critic, revisions); the old one if it fails.
       UA: готові тексти новим шляхом (план, перевірки, Критик, доробки); старим, якщо новий упав."""
    try:
        from dante import publicist as pub
        return pub.write_all(limit, root=D)
    except Exception as e:
        print(f"articles: new pipeline failed ({type(e).__name__}: {str(e)[:120]}), using the old one")
    return _articles_legacy(limit)


def _articles_legacy(limit: int = 0) -> int:
    rep = OUT / "publicist-report.md"
    if not rep.exists():
        publicist()
    items = split_report(rep.read_text(encoding="utf-8"))
    if limit:
        items = items[:limit]
    facts = _facts_long()
    ART.mkdir(parents=True, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as ex:          # EN/UA: 4 at once on free models / 4 паралельно
        res = list(ex.map(lambda it: write_article(it, facts), items))
    idx = [f"# Статті Публіциста — {time.strftime('%Y-%m-%d %H:%M')}\n",
           "Готові тексти про ДАНТЕ за вимогами кожного місця. Нічого не подано — подає лише автор після перевірки.\n",
           "| № | Куди | Критик | Файл |", "|---|---|---|---|"]
    ok = 0
    for r in res:
        fn = f"{r['n']:02d}-{_slug(r['title'])}.md"
        c = r.get("critic", {})
        un = "\n".join(f"- {x}" for x in c.get("unsupported", [])) or "- немає"
        head = (f"<!-- {r['title']} | {r['status']} | автор-модель: {r.get('writer','')} | виправлено: {r.get('fixed')} -->\n"
                f"> **Куди:** {r['title']}  \n> **Критик:** {r['status']}  \n> **Непідтверджене:**\n{un}\n\n---\n\n")
        (ART / fn).write_text(head + r.get("text", ""), encoding="utf-8")
        idx.append(f"| {r['n']} | {r['title'][:60]} | {r['status']} | {fn} |")
        ok += r["status"].startswith("✅")
    idx.append(f"\nДостовірно за Критиком: {ok} з {len(res)}.")
    (ART / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    print(f"articles: {len(res)}, critic ok: {ok}")
    return len(res)

def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    which = argv[0] if argv else "all"
    if which in ("publicist", "all"):
        publicist()
    if which == "articles":
        articles(int(argv[1]) if len(argv) > 1 else 0)
    if which == "chumak":
        # EN: Chumak (2026-12-20): where to realise a project; not part of the daily "all".
        # UA: Чумак (20.12.2026): де реалізувати проєкт; не входить у щоденне "all".
        from dante import chumak
        print(chumak.report(project=argv[1] if len(argv) > 1 else ""))
    if which in ("kharakternyk", "kharakternyk-watch"):
        # EN: Kharakternyk (2026-12-20): report or watch; not part of the daily "all". No one to confirm here, so
        #     anything paid or public only stops and waits. UA: Характерник (20.12.2026): звіт або супровід; не входить
        #     у щоденне "all". Тут нікому підтвердити, тож усе платне чи публічне лише зупиняється й чекає.
        from dante import kharakternyk
        name = argv[1] if len(argv) > 1 else ""
        print(kharakternyk.report(name=name) if which == "kharakternyk" else kharakternyk.watch(kharakternyk.D, name))
    if which == "kharakternyk-apps":
        # EN/UA: app maintenance (Poruch, PolyChat, ЖДУН 1 and next) / супровід застосунків
        from dante import kharakternyk_apps
        print(kharakternyk_apps.apps_report(say=_model_say)[:400])
    if which in ("commandant", "all"):
        commandant()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
