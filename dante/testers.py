"""
testers.py — a crew of 3 AI testers that behave like human QA: they poke the live web form
(click/type/upload), judge DANTE's real outputs critically, file defects as Майстер tickets and
propose improvements. Catches "silent brak": work that finished with exit 0 but is actually wrong —
exactly what Майстер misses, because Майстер only scans logs that contain an error.

testers.py — команда з 3 ШІ-тестувальників, що поводяться як людина-QA: тикають живу веб-форму
(натискають/вводять/завантажують), критично оцінюють реальні виходи Данте, подають брак квитками
Майстра і пропонують покращення. Ловить «тихий брак»: робота завершилась з exit 0, але результат
насправді хибний — саме це Майстер пропускає, бо сканує лише логи з помилкою.

Safety / Безпека:
  EN: testers only READ state and exercise the LOCAL dashboard on 127.0.0.1 (whitelisted endpoints
      /api/status, /api/reports, /api/ask, /api/upload). They never touch money, passwords, email or
      deletion, and they NEVER edit code — a real defect becomes a Майстер ticket, fixed only by a
      crew+critic+tests on a branch. Free models only (local-first); paid providers are skipped.
  UA: тестувальники лише ЧИТАЮТЬ стан і тикають ЛОКАЛЬНИЙ дашборд на 127.0.0.1 (білий список
      ендпоінтів). Ніколи — гроші/паролі/пошта/видалення, і НІКОЛИ не правлять код: реальний брак →
      квиток Майстра, який закриває бригада+критик+тести в гілці. Лише безкоштовні моделі (локальні
      перші); платні провайдери пропускаються.

Fully defensive: never raises to the caller. / Повністю захищено: не кидає винятків нагору.
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.request
from pathlib import Path
from dante.paths import ROOT

D = ROOT
OUT = D / "outbox"
REPORT = OUT / "testers-report.md"
COOLDOWN = OUT / "testers-last.json"      # EN: throttle for the LLM judging / UA: гальмо для оцінки ШІ
JUDGE_EVERY_S = 3600                        # EN: deep judging at most hourly / UA: глибока оцінка — не частіше разу на годину
CREW_SIZE = 3

# EN: the panel calls a defect "real" if at least this many testers independently see it, OR anyone
#     rates it severity>=HARD_SEVERITY. / UA: брак «реальний», якщо його незалежно бачать щонайменше
#     стільки тестувальників, АБО хтось дає серйозність>=HARD_SEVERITY.
AGREE_MIN = 2
HARD_SEVERITY = 4


# ─────────────────────────── crew of models / команда моделей ───────────────────────────

def _crew(k: int = CREW_SIZE):
    """EN: up to k DISTINCT free LLM clients, local-first (diverse eyes, no paid, no quota burn).
       UA: до k РІЗНИХ безкоштовних клієнтів ШІ, локальні перші (різні очі, без платних, бережемо квоту)."""
    try:
        from dante.config import load_settings
        from dante.llm import OpenAICompatibleLLM
        s = load_settings()
        # EN: models that answered the latest check (web "Моделі" card) go first; known-dead ones are skipped.
        #     Mix: strong cloud eyes first, then local. Before: local-first picked dead freellmapi + slow 3b.
        # UA: спершу моделі, що відповіли на останній перевірці (картка «Моделі»); відомо мертві — пропуск.
        #     Раніше «локальні перші» брали мертвий freellmapi і повільну 3b — тому брак пропускали.
        import json as _j
        from pathlib import Path as _P
        try:
            chk = _j.loads((ROOT / "outbox" / "models-check.json").read_text(encoding="utf-8"))
        except Exception:
            chk = {}
        def _rank(p):
            c = chk.get(p.name, {})
            local = p.base_url.startswith(("http://127.0.0.1", "http://localhost"))
            if c.get("ok"):
                return 0 if not local else 1
            if not c:
                return 2 if not local else 3
            return 9                                  # EN: failed last check / UA: провалила перевірку
        provs = [p for p in sorted(s.active_providers(), key=_rank) if _rank(p) < 9] or list(s.active_providers())
        crew, seen = [], set()
        # EN: different services first (gemini + groq + openrouter…), not three gemini variants.
        # UA: спершу різні сервіси (gemini + groq + openrouter…), а не три варіанти gemini.
        hosts, first, rest = set(), [], []
        for p in provs:
            (rest if p.base_url in hosts else first).append(p)
            hosts.add(p.base_url)
        provs = first + rest
        for p in provs:
            if getattr(p, "paid", False):
                continue
            tag = (p.base_url, p.model)
            if tag in seen:
                continue
            seen.add(tag)
            crew.append((p.name, OpenAICompatibleLLM(p, s)))
            if len(crew) >= k:
                break
        return crew
    except Exception:
        return []


def _say(llm, system: str, user: str, max_tokens: int = 400) -> str:
    try:
        r = llm.complete(system, user, max_tokens=max_tokens, timeout_s=75, retries=1)
        return getattr(r, "content", "").strip()
    except Exception:
        return ""


# ─────────────────────────── live web probing / тикання живого веба ───────────────────────────

def _web_base() -> str | None:
    try:
        port = (OUT / "web-port.txt").read_text(encoding="utf-8").strip()
        return f"http://127.0.0.1:{port}" if port else None
    except Exception:
        return None


def _http_get(url: str, timeout: int = 10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "replace")


def _http_post(url: str, obj: dict, timeout: int = 60):
    body = json.dumps(obj).encode("utf-8")
    # EN: the dashboard accepts POST only with its token (19.12) / UA: дашборд приймає POST лише з токеном (19.12)
    tk = ""
    try:
        tk = (D / "web-token.txt").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "X-Dante-Token": tk})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "replace")


def probe_web() -> list[str]:
    """EN: use the dashboard like a human — read status/reports, ask a question, upload a file; return
       a list of anomalies (empty = all good). / UA: користуємось дашбордом як людина; список аномалій."""
    base = _web_base()
    if not base:
        return ["web: порту не знайдено (outbox\\web-port.txt порожній) / no web port"]
    bad: list[str] = []
    # 1) GET /api/status — expect 200 + JSON with engine field / очікуємо 200 + поле engine
    try:
        st, body = _http_get(base + "/api/status")
        j = json.loads(body)
        if st != 200:
            bad.append(f"/api/status -> HTTP {st}")
        if j.get("engine") == "мовчить":
            bad.append("status: рушій мовчить (serce не б'ється) / engine silent")
    except Exception as e:
        bad.append(f"/api/status не відповів: {e} / no response")
    # 2) GET /api/reports — expect 200 / очікуємо 200
    try:
        st, _ = _http_get(base + "/api/reports")
        if st != 200:
            bad.append(f"/api/reports -> HTTP {st}")
    except Exception as e:
        bad.append(f"/api/reports не відповів: {e} / no response")
    # 3) POST /api/ask — type a question like a user; expect a non-empty answer / ввести питання
    try:
        st, body = _http_post(base + "/api/ask", {"msg": "Коротко: що ти вмієш?"})
        ans = (json.loads(body).get("answer") or "").strip()
        if st != 200 or not ans:
            bad.append(f"/api/ask дав порожню відповідь (HTTP {st}) / empty answer")
    except Exception as e:
        bad.append(f"/api/ask не відповів: {e} / no response")
    # 4) POST /api/upload — drop a tiny text file; expect an accept note / закинути маленький файл
    try:
        payload = "data:text/plain;base64," + base64.b64encode("dante tester probe".encode()).decode()
        st, body = _http_post(base + "/api/upload", {"name": "tester-probe.txt", "data": payload})
        note = (json.loads(body).get("note") or "").strip()
        if st != 200 or not note:
            bad.append(f"/api/upload не прийняв файл (HTTP {st}) / upload rejected")
    except Exception as e:
        bad.append(f"/api/upload не відповів: {e} / no response")
    return bad


# ─────────────────────────── critical judging / критична оцінка ───────────────────────────

def _subjects() -> list[tuple[str, str]]:
    """EN: a few recent REAL artifacts to judge like a user. / UA: кілька свіжих РЕАЛЬНИХ артефактів."""
    subs: list[tuple[str, str]] = []

    def grab(title: str, path: Path, limit: int = 1600):
        try:
            if path.exists():
                t = path.read_text(encoding="utf-8", errors="ignore").strip()
                if t:
                    subs.append((title, t[:limit] + ("\n[…далі обрізано ТЕСТУВАЛЬНИКОМ лише для стислості — це НЕ брак Данте]"
                                                     if len(t) > limit else "")))
        except Exception:
            pass

    # newest training result / найсвіжіший результат навчання
    try:
        trains = sorted(OUT.glob("zz-train-*.txt"), key=lambda x: x.stat().st_mtime, reverse=True)
        if trains:
            grab(f"навчання ({trains[0].name})", trains[0])
    except Exception:
        pass
    grab("звіт публіциста", OUT / "publicist-report.md", limit=12000)
    grab("ранковий промінь", OUT / "dante-promin.md")
    return subs


_JSON = re.compile(r"\{.*\}", re.S)


def web_tour() -> list[tuple[str, str]]:
    """EN: walk the live web panel like a person: every card/endpoint, ask real questions, collect what a user sees.
       UA: пройти живу веб-панель як людина: кожна картка/ендпоінт, справжні питання, зібрати те, що бачить людина."""
    base = _web_base()
    if not base:
        return []
    tour = []
    gets = [("головна сторінка", "/"), ("стан", "/api/status"), ("звіти (картки)", "/api/reports"),
            ("монітори агентів", "/api/monitors"), ("моделі ШІ", "/api/models"), ("вікно проєктів", "/api/projects"),
            ("історія розмови з Публіцистом", "/api/publicist/history")]
    for title, path in gets:
        try:
            st, body = _http_get(base + path, timeout=30)
            txt = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
            if path == "/":
                txt = re.sub(r"<script.*?</script>|<style.*?</style>", "", txt, flags=re.S)
                txt = re.sub(r"<[^>]+>", " ", txt)
                txt = re.sub(r"\s+", " ", txt)
            if path.startswith("/api/") and len(txt) > 6000:
                # EN: give the judge the STRUCTURE of big JSON (valid, complete) instead of a cut string.
                # UA: суддям — СТРУКТУРА великого JSON (повна й валідна), а не обрізаний рядок.
                try:
                    obj = json.loads(txt)
                    txt = "JSON валідний, повний. Ключі: " + ", ".join(obj.keys()) + "; розміри: " + ", ".join(
                        f"{k}={len(v)}" for k, v in obj.items() if isinstance(v, (list, dict, str))) + "\nПочаток: " + txt[:3000]
                except Exception:
                    txt = txt[:6000]
            tour.append((f"веб як людина: {title} ({path})", f"HTTP {st}\n{txt[:7000]}" + ("\n[…далі обрізано ТЕСТУВАЛЬНИКОМ лише для стислості — це НЕ брак Данте]" if len(txt) > 7000 else "")))
        except Exception as e:
            tour.append((f"веб як людина: {title} ({path})", f"НЕ ВІДКРИЛОСЬ: {e}"))
    posts = [("чат з Керманичем", "/api/ask", {"msg": "Привіт! Що ти вмієш і як дати тобі задачу на код?"}),
             ("розмова з Публіцистом", "/api/publicist/ask", {"msg": "Дай 2 конкретні пропозиції просування ДАНТЕ з доказами."})]
    for title, path, obj in posts:
        try:
            st, body = _http_post(base + path, obj, timeout=300)
            try:
                ans = json.loads(body).get("answer", "")
            except Exception:
                ans = str(body)
            tour.append((f"веб як людина: {title} ({path})", f"Питання: {obj['msg']}\nВідповідь (HTTP {st}):\n{ans[:8000]}"
                         + ("\n[…далі обрізано ТЕСТУВАЛЬНИКОМ лише для стислості — це НЕ брак Данте]" if len(ans) > 8000 else "")))
        except Exception as e:
            tour.append((f"веб як людина: {title} ({path})", f"Питання: {obj['msg']}\nНЕ ВІДПОВІЛО: {e}"))
    return tour


def _judge(llm, title: str, content: str) -> dict:
    """EN: one tester judges one artifact like a picky user. Returns a defensive verdict dict.
       UA: один тестувальник оцінює один артефакт як прискіпливий користувач."""
    system = ("Ти — прискіпливий тестувальник-людина (QA) проєкту ДАНТЕ. Твоя робота — знайти БРАК, "
              "який інші пропустили: результат, що виглядає готовим, але насправді хибний, неповний, "
              "беззмістовний чи обірваний. Будь чесним і конкретним. Позначка «обрізано ТЕСТУВАЛЬНИКОМ» — НЕ брак. "
              "Поточна дата — " + time.strftime("%Y-%m-%d") + ", вона правильна.")
    user = (f"Ось що Данте видав для «{title}». Оціни критично, ніби ти користувач, що цим користується.\n\n"
            f"---\n{content}\n---\n\n"
            "Відповідай САМЕ одним рядком JSON без пояснень: "
            '{\"works\": true/false, \"defect\": \"<брак або порожньо>\", '
            '\"severity\": <1-5>, \"improvement\": \"<одне конкретне покращення>\"}')
    raw = _say(llm, system, user)
    m = _JSON.search(raw)
    if m:
        try:
            j = json.loads(m.group(0))
            return {
                "works": bool(j.get("works", True)),
                "defect": str(j.get("defect", "")).strip(),
                "severity": int(j.get("severity", 0) or 0),
                "improvement": str(j.get("improvement", "")).strip(),
            }
        except Exception:
            pass
    # EN: model didn't give clean JSON — read its prose defensively. / UA: без чистого JSON — читаємо текст.
    low = raw.lower()
    looks_bad = any(w in low for w in ("не працює", "брак", "хибн", "неповн", "обірван", "broken", "wrong", "empty"))
    return {"works": not looks_bad, "defect": raw[:200] if looks_bad else "", "severity": 3 if looks_bad else 0,
            "improvement": ""}


def _panel(title: str, content: str, crew) -> dict:
    """EN: all testers judge one artifact; decide if a defect is real + collect improvements.
       UA: усі тестувальники оцінюють артефакт; вирішуємо, чи брак реальний + збираємо покращення."""
    verdicts = [_judge(llm, title, content) for _, llm in crew]
    defects = [v for v in verdicts if v["defect"] and (not v["works"] or v["severity"] >= 1)]
    hard = any(v["severity"] >= HARD_SEVERITY for v in verdicts)
    real = (len(defects) >= AGREE_MIN) or hard
    improvements = [v["improvement"] for v in verdicts if v["improvement"]]
    worst = max((v["defect"] for v in defects), key=len, default="")
    return {"title": title, "real_defect": real, "defect": worst,
            "votes": len(defects), "total": len(verdicts), "improvements": improvements}


# ─────────────────────────── file tickets / подати квитки ───────────────────────────

def _file_ticket(area: str, defect: str, improvement: str) -> bool:
    """EN: hand a real defect to Майстер in his own ticket format (fixed by crew+critic on a branch).
       UA: передати реальний брак Майстру в його ж форматі квитка (виправляє бригада+критик у гілці)."""
    try:
        from dante import master
        body = f"{defect}\n\nПропозиція тестувальників / testers' suggestion: {improvement or '—'}"
        return bool(master.submit_fix(f"tester:{area}", "tester", body))
    except Exception:
        return False


# ─────────────────────────── orchestration / оркестрування ───────────────────────────

def _cool_ok() -> bool:
    try:
        last = json.loads(COOLDOWN.read_text(encoding="utf-8")).get("t", 0)
        return (time.time() - last) >= JUDGE_EVERY_S
    except Exception:
        return True


def _cool_touch():
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        COOLDOWN.write_text(json.dumps({"t": time.time()}), encoding="utf-8")
    except Exception:
        pass


def run(light: bool = False, human: bool = False) -> dict:
    """EN: probe the web always; judge artifacts with the crew (skipped in light mode within cooldown);
       file tickets for real defects; write the dashboard report. / UA: завжди тикаємо веб; оцінка —
       з гальмом у light-режимі; реальний брак → квитки; пишемо звіт для дашборда."""
    ts = time.strftime("%Y-%m-%d %H:%M")
    web_bad = probe_web()
    panels: list[dict] = []
    filed = 0
    crew = []
    judged = human or (not light) or _cool_ok()
    if judged:
        crew = _crew()
        if crew:
            subjects = list(_subjects()) + (web_tour() if (human or not light) else [])
            for title, content in subjects:
                p = _panel(title, content, crew)
                panels.append(p)
                if p["real_defect"] and p["defect"]:
                    if _file_ticket(p["title"], p["defect"], (p["improvements"] or [""])[0]):
                        filed += 1
            _cool_touch()
    # web anomalies are hard defects — file one grouped ticket / аномалії веба — теж брак, один квиток
    if web_bad:
        if _file_ticket("web", "Жива веб-форма дала збої:\n- " + "\n- ".join(web_bad),
                        "Перевірити запуск веба (restart-web.ps1) і ендпоінти /api/*"):
            filed += 1

    # ── report / звіт ──
    lines = [f"# Тестувальники / Testers — {ts}", ""]
    lines.append(f"**Команда:** {', '.join(n for n, _ in crew) if crew else '(пропущено — гальмо або немає моделей)'}")
    lines.append("")
    lines.append("## Жива веб-форма / live web form")
    lines += (["- ✅ всі перевірки пройшли (status, reports, ask, upload)"] if not web_bad
              else [f"- ❌ {b}" for b in web_bad])
    lines.append("")
    lines.append("## Оцінка результатів / verdicts")
    if panels:
        for p in panels:
            mark = "❌ БРАК" if p["real_defect"] else "✅ ок"
            lines.append(f"- {mark} — {p['title']} (голосів за брак: {p['votes']}/{p['total']})")
            if p["real_defect"] and p["defect"]:
                lines.append(f"    - брак: {p['defect'][:300]}")
    else:
        lines.append("- (цього разу без глибокої оцінки)")
    improvements = [imp for p in panels for imp in p["improvements"]]
    if improvements:
        lines.append("")
        lines.append("## Пропозиції покращень / improvements")
        for imp in improvements[:10]:
            lines.append(f"- {imp}")
    lines.append("")
    lines.append(f"**Подано квитків Майстру цього разу / tickets filed:** {filed}")
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        pass
    summary = {"web_anomalies": len(web_bad), "panels": len(panels), "tickets_filed": filed, "judged": judged}
    print(f"Тестувальники: веб-аномалій {summary['web_anomalies']}, оцінено {summary['panels']}, "
          f"подано квитків {filed}" + ("" if judged else " (light: оцінка на гальмі)"))
    return summary


def main(argv=None) -> int:
    import sys
    argv = sys.argv[1:] if argv is None else argv
    light = bool(argv) and argv[0] == "light"
    human = bool(argv) and argv[0] == "human"     # EN: full walk of the web like a person / UA: повний обхід як людина
    run(light=light, human=human)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
