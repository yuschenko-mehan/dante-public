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

D = Path(r"C:\DANTE")
OUT = D / "outbox"


def _model_say(system: str, user: str, max_tokens: int = 600) -> str:
    # EN: first free provider that answers (local first). / UA: перший безкоштовний, що відповість.
    try:
        from dante.config import load_settings
        from dante.llm import OpenAICompatibleLLM
        s = load_settings()
        local_first = max_tokens <= 600
        provs = sorted(s.active_providers(), key=lambda p: (0 if p.base_url.startswith("http://127.0.0.1") else 1)
                       if local_first else (0 if "gemini" in p.name else 1))
        for p in provs:
            if getattr(p, "paid", False):
                continue
            try:
                r = OpenAICompatibleLLM(p, s).complete(system, user, max_tokens=max_tokens, timeout_s=240, retries=1)
                t = getattr(r, "content", "").strip()
                if t:
                    return t
            except Exception:
                continue
    except Exception:
        pass
    return ""


def publicist() -> None:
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


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    which = argv[0] if argv else "all"
    if which in ("publicist", "all"):
        publicist()
    if which in ("commandant", "all"):
        commandant()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
