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

2026-12-20 (spec docs/SPEC-2026-12-20-testers-and-master.md, section 3):
EN: a defect counts only with a VERBATIM quote from the artifact; it needs two quoted votes or one hard vote that a
    second tester confirms; then the artifact is read again and the quote must still be there (reproduced). A web
    failure is retried once; only a failure on both tries is a ticket. Every ticket has evidence and steps to
    reproduce, and a repeat goes into the open ticket instead of a new one. The report opens with a conclusion.
UA: брак рахується лише з ДОСЛІВНОЮ цитатою; треба два голоси з цитатою або один серйозний, який підтвердив другий
    тестувальник; потім артефакт читається ще раз, і цитата має лишитись (відтворено). Збій веба пробується двічі;
    квиток — лише коли обидва рази погано. Кожен квиток має докази й кроки відтворення, повтор іде у відкритий
    квиток. Звіт починається з висновку.
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.request
from pathlib import Path

D = Path(r"C:\DANTE")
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
RETRY_WAIT_S = 5                              # EN: pause before a web retry / UA: пауза перед повтором проби веба
_sleep = time.sleep                           # EN: patched in tests / UA: у тестах підміняється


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
            chk = _j.loads((_P(r"C:\DANTE\outbox") / "models-check.json").read_text(encoding="utf-8"))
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


_CUT = "\n[…далі обрізано ТЕСТУВАЛЬНИКОМ лише для стислості — це НЕ брак Данте]"
_TOUR_GETS = [("головна сторінка", "/"), ("стан", "/api/status"), ("звіти (картки)", "/api/reports"),
              ("монітори агентів", "/api/monitors"), ("моделі ШІ", "/api/models"), ("вікно проєктів", "/api/projects"),
              ("історія розмови з Публіцистом", "/api/publicist/history")]
_TOUR_POSTS = [("чат з Керманичем", "/api/ask", {"msg": "Привіт! Що ти вмієш і як дати тобі задачу на код?"}),
               ("розмова з Публіцистом", "/api/publicist/ask",
                {"msg": "Дай 2 конкретні пропозиції просування ДАНТЕ з доказами."})]


def _tour_get(base: str, title: str, path: str) -> tuple[str, str]:
    """EN: open one page/endpoint like a person; text a judge can read. / UA: відкрити одну сторінку як людина."""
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
        return (f"веб як людина: {title} ({path})", f"HTTP {st}\n{txt[:7000]}" + (_CUT if len(txt) > 7000 else ""))
    except Exception as e:
        return (f"веб як людина: {title} ({path})", f"НЕ ВІДКРИЛОСЬ: {e}")


def _tour_post(base: str, title: str, path: str, obj: dict) -> tuple[str, str]:
    """EN: ask one real question like a person. / UA: поставити одне справжнє питання як людина."""
    try:
        st, body = _http_post(base + path, obj, timeout=300)
        try:
            ans = json.loads(body).get("answer", "")
        except Exception:
            ans = str(body)
        return (f"веб як людина: {title} ({path})", f"Питання: {obj['msg']}\nВідповідь (HTTP {st}):\n{ans[:8000]}"
                + (_CUT if len(ans) > 8000 else ""))
    except Exception as e:
        return (f"веб як людина: {title} ({path})", f"Питання: {obj['msg']}\nНЕ ВІДПОВІЛО: {e}")


def web_tour() -> list[tuple[str, str]]:
    """EN: walk the live web panel like a person: every card/endpoint, ask real questions, collect what a user sees.
       UA: пройти живу веб-панель як людина: кожна картка/ендпоінт, справжні питання, зібрати те, що бачить людина."""
    base = _web_base()
    if not base:
        return []
    return ([_tour_get(base, t, p) for t, p in _TOUR_GETS] +
            [_tour_post(base, t, p, o) for t, p, o in _TOUR_POSTS])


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
            '\"severity\": <1-5>, \"evidence\": \"<доказ: шматок тексту вище, скопійований ДОСЛІВНО, до 200 знаків>\", '
            '\"improvement\": \"<одне конкретне покращення>\"}. '
            "Брак без дослівного доказу з тексту не рахується.")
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
                "evidence": str(j.get("evidence", "") or "").strip()[:300],
            }
        except Exception:
            pass
    # EN: model didn't give clean JSON — read its prose defensively. / UA: без чистого JSON — читаємо текст.
    low = raw.lower()
    looks_bad = any(w in low for w in ("не працює", "брак", "хибн", "неповн", "обірван", "broken", "wrong", "empty"))
    return {"works": not looks_bad, "defect": raw[:200] if looks_bad else "", "severity": 3 if looks_bad else 0,
            "improvement": "", "evidence": ""}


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


# ─────────────────────────── evidence, reproduction (20.12) / докази, відтворення ───────────────────────────

def _flat(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[«»\"'`“”„]", "", s or "")).strip().lower()


def quote_in(quote: str, content: str) -> bool:
    """EN: the quote (>= 8 chars, quotes/spaces ignored) is really in the content and is not our own cut marker.
       UA: цитата (>= 8 знаків, лапки й пробіли не важать) справді є в тексті і це не наша позначка обрізання."""
    q = _flat(quote)
    if len(q) < 8 or "обрізано тестувальником" in q:
        return False
    return q in _flat((content or "").replace(_CUT, " "))


def _confirm(llm, title: str, content: str, verdict: dict) -> bool:
    """EN: a second tester checks one serious defect. / UA: другий тестувальник перевіряє один серйозний брак."""
    system = ("Ти — другий тестувальник ДАНТЕ. Колега знайшов брак. Перевір чесно: чи це справді брак у тексті "
              "нижче, а не дрібниця чи помилка колеги. Позначка «обрізано ТЕСТУВАЛЬНИКОМ» — НЕ брак.")
    user = (f"Результат «{title}»:\n---\n{content}\n---\n\nКолега каже: брак «{verdict.get('defect', '')}», "
            f"доказ «{verdict.get('evidence', '')}».\nВідповідай САМЕ одним рядком JSON: "
            '{"confirm": true/false, "why": "<коротко>"}')
    m = _JSON.search(_say(llm, system, user, max_tokens=200))
    if not m:
        return False
    try:
        return json.loads(m.group(0)).get("confirm") is True
    except Exception:
        return False


def panel_checked(subject: dict, crew) -> dict:
    """EN: all testers judge one artifact; a vote counts only with a verbatim quote; >= AGREE_MIN quoted votes, or one
           hard vote confirmed by another tester; then the artifact is read again and the quote must still be there.
       UA: голос рахується лише з дослівною цитатою; треба AGREE_MIN голосів або один серйозний, підтверджений іншим
           тестувальником; потім артефакт читається ще раз, і цитата має лишитись."""
    title, content = subject.get("title", ""), subject.get("content", "")
    votes, rejected = [], []
    improvements = []
    for name, llm in crew:
        v = _judge(llm, title, content)
        if v.get("improvement"):
            improvements.append(v["improvement"])
        if not v["defect"] or (v["works"] and v["severity"] < 2):
            continue
        if quote_in(v.get("evidence", ""), content):
            votes.append((name, v))
        else:
            rejected.append({"tester": name, "defect": v["defect"][:200],
                             "why": "цитати немає в тексті" if v.get("evidence") else "немає цитати-доказу"})
    real, confirmed_by = len(votes) >= AGREE_MIN, ""
    if not real and len(votes) == 1 and votes[0][1]["severity"] >= HARD_SEVERITY:
        voter = votes[0][0]
        other = next(((n, l) for n, l in crew if n != voter), None)
        if other and _confirm(other[1], title, content, votes[0][1]):
            real, confirmed_by = True, other[0]
    main = max(votes, key=lambda nv: (nv[1]["severity"], len(nv[1]["defect"])))[1] if votes else None
    reproduced = None
    if real and main:
        fetch = subject.get("refetch")
        if fetch is not None:
            try:
                again = fetch() or ""
            except Exception:
                again = ""
            reproduced = quote_in(main["evidence"], again)
            real = reproduced
    steps = list(subject.get("steps") or [])
    if main:
        steps += [f"Знайти рядок: «{main['evidence'][:200]}»", f"Що не так: {main['defect'][:200]}"]
    return {"title": title, "real_defect": real, "defect": main["defect"] if main else "",
            "evidence": main["evidence"] if main else "", "severity": main["severity"] if main else 0,
            "votes": len(votes), "total": len(crew), "rejected": rejected, "reproduced": reproduced,
            "confirmed_by": confirmed_by, "improvements": improvements, "steps": steps}


def _check_status(st, body):
    if st != 200:
        return f"HTTP {st}"
    try:
        if json.loads(body).get("engine") == "мовчить":
            return "рушій мовчить (серце не б'ється)"
    except Exception:
        return "відповідь не JSON"
    return ""


def _check_ok(st, body):
    return "" if st == 200 else f"HTTP {st}"


def _check_field(field):
    def chk(st, body):
        try:
            val = (json.loads(body).get(field) or "").strip()
        except Exception:
            return f"HTTP {st}, відповідь не JSON"
        if st != 200 or not val:
            return f"HTTP {st}, {field} порожній"
        return ""
    return chk


PROBES = [
    {"check": "стан рушія", "method": "GET", "path": "/api/status", "body": None, "show": "",
     "expected": "HTTP 200 і JSON, де рушій не мовчить", "verify": _check_status},
    {"check": "картки звітів", "method": "GET", "path": "/api/reports", "body": None, "show": "",
     "expected": "HTTP 200", "verify": _check_ok},
    {"check": "відповідь Керманича", "method": "POST", "path": "/api/ask", "body": {"msg": "Коротко: що ти вмієш?"},
     "show": '{"msg": "Коротко: що ти вмієш?"}', "expected": "HTTP 200 і непорожня відповідь (answer)",
     "verify": _check_field("answer")},
    {"check": "завантаження файлу", "method": "POST", "path": "/api/upload",
     "body": {"name": "tester-probe.txt",
              "data": "data:text/plain;base64," + base64.b64encode(b"dante tester probe").decode()},
     "show": "файл tester-probe.txt (18 байтів тексту)", "expected": "HTTP 200 і примітка про прийняття (note)",
     "verify": _check_field("note")},
]


def _probe_once(base, pr, get, post):
    try:
        if pr["method"] == "GET":
            st, body = get(base + pr["path"], timeout=10)
        else:
            st, body = post(base + pr["path"], pr["body"], timeout=60)
        return pr["verify"](st, body)
    except Exception as e:
        return f"не відповіло: {e}"


def probe_checks(base, get=None, post=None, sleep=None):
    """EN: every probe; a failing one is tried again after RETRY_WAIT_S. -> (reproduced, flaky), each a dict with
           check, method, path, expected, got, steps. Only reproduced failures become tickets.
       UA: кожна проба; збій пробується ще раз через RETRY_WAIT_S. Квиток — лише на відтворений збій."""
    if not base:
        return ([{"check": "порт веб-панелі", "method": "—", "path": "web-port.txt",
                  "expected": "номер порту в C:\\DANTE\\outbox\\web-port.txt", "got": "файлу немає або він порожній",
                  "steps": ["Відкрити C:\\DANTE\\outbox\\web-port.txt", "Очікувано: номер порту веб-панелі",
                            "Отримано: файлу немає або він порожній",
                            "Веб-панель, найімовірніше, не запущена (restart-web.ps1)"]}], [])
    get, post, sleep = get or _http_get, post or _http_post, sleep or _sleep
    first = [(pr, _probe_once(base, pr, get, post)) for pr in PROBES]
    failing = [(pr, got) for pr, got in first if got]
    if failing:
        sleep(RETRY_WAIT_S)
    bad, flaky = [], []
    for pr, got1 in failing:
        got2 = _probe_once(base, pr, get, post)
        call = f"{pr['method']} {pr['path']}" + (f" з тілом {pr['show']}" if pr["show"] else "")
        item = {"check": pr["check"], "method": pr["method"], "path": pr["path"], "expected": pr["expected"],
                "got": got2 or got1,
                "steps": [f"Відкрити веб-панель Данте: {base} (порт у C:\\DANTE\\outbox\\web-port.txt)", call,
                          f"Очікувано: {pr['expected']}",
                          f"Отримано: {got2 or got1}" + (f" (двічі, з перервою {RETRY_WAIT_S} с)" if got2 else "")]}
        (bad if got2 else flaky).append(item)
    if bad and len(bad) == len(PROBES):
        # EN: everything down = one failure, not four tickets / UA: усе лежить — один збій, а не чотири квитки
        bad = [{"check": "веб-панель не відповідає", "method": "GET/POST", "path": "/api/*",
                "expected": "усі 4 перевірки проходять", "got": "; ".join(f"{b['path']}: {b['got']}" for b in bad),
                "steps": [bad[0]["steps"][0]] + [f"{b['method']} {b['path']} -> {b['got']}" for b in bad] +
                         ["Перезапустити веб (restart-web.ps1) і повторити"]}]
    return bad, flaky


def subjects_full(include_web: bool = True) -> list[dict]:
    """EN: artifacts to judge, each with steps to reopen it and a way to read it again (refetch).
       UA: артефакти для оцінки, кожен з кроками, як його відкрити, і способом перечитати."""
    subs: list[dict] = []

    def from_file(title: str, path: Path, limit: int = 1600):
        def read():
            t = path.read_text(encoding="utf-8", errors="ignore").strip()
            return t[:limit] + (_CUT if len(t) > limit else "")
        try:
            if path.exists():
                text = read()
                if text.strip():
                    subs.append({"title": title, "content": text, "refetch": read, "steps": [f"Відкрити {path}"]})
        except Exception:
            pass

    try:
        trains = sorted(OUT.glob("zz-train-*.txt"), key=lambda x: x.stat().st_mtime, reverse=True)
        if trains:
            from_file(f"навчання ({trains[0].name})", trains[0])
    except Exception:
        pass
    from_file("звіт публіциста", OUT / "publicist-report.md", limit=12000)
    from_file("ранковий промінь", OUT / "dante-promin.md")
    base = _web_base() if include_web else None
    if base:
        for t, p in _TOUR_GETS:
            title, text = _tour_get(base, t, p)
            subs.append({"title": title, "content": text, "refetch": (lambda p=p, t=t: _tour_get(base, t, p)[1]),
                         "steps": [f"Відкрити в браузері {base}{p}"]})
        for t, p, o in _TOUR_POSTS:
            title, text = _tour_post(base, t, p, o)
            # EN: a model answers differently each time, so no refetch / UA: модель щоразу відповідає інакше
            subs.append({"title": title, "content": text, "refetch": None,
                         "steps": [f"Відкрити веб-панель {base}", f"POST {p} з питанням: {o['msg']}"]})
    return subs


def file_web(fail: dict) -> str:
    """EN: one ticket per reproduced web failure (fingerprint by path); a repeat goes to the open ticket.
       UA: один квиток на відтворений збій веба (відбиток за адресою); повтор — у відкритий квиток."""
    try:
        from dante import master
        from dante import tickets as T
        return master.file_ticket(
            f"tester:web:{fail['path']}", "tester",
            summary=f"Веб-панель: «{fail['check']}» не працює ({fail['got']}).",
            evidence=[f"{fail['method']} {fail['path']} -> {fail['got']}", f"Очікувано: {fail['expected']}"],
            steps=fail.get("steps") or [],
            diagnosis=("Причину тестувальники не ставили: вони лише двічі відтворили збій. "
                       "Пропозиція: перевірити запуск веба (restart-web.ps1) і цей ендпоінт."),
            fp=T.fingerprint("tester", "web", fail["path"]), status="збій відтворено двічі; причину не ставили",
            repro=f"двічі з перервою {RETRY_WAIT_S} с")
    except Exception:
        return ""


def file_defect(p: dict) -> str:
    """EN: a confirmed defect -> ticket with the quote and steps. / UA: підтверджений брак -> квиток з цитатою й кроками."""
    try:
        from dante import master
        from dante import tickets as T
        title = re.sub(r"\(zz-train-[^)]*\)", "(навчання)", p["title"])
        conf = f", підтвердив {p['confirmed_by']}" if p.get("confirmed_by") else ""
        return master.file_ticket(
            f"tester:{title[:60]}", "tester",
            summary=f"Тестувальники: брак у «{p['title']}»: {p['defect']}",
            evidence=[f"Цитата з результату: «{p['evidence']}»",
                      f"Голосів з цитатою: {p.get('votes', 0)} з {p.get('total', 0)}{conf}"],
            steps=p.get("steps") or [],
            diagnosis="Пропозиція тестувальників: " + ((p.get("improvements") or ["—"])[0] or "—"),
            fp=T.fingerprint("tester", title, p.get("evidence", "")),
            status="брак підтверджено цитатою" + (" і повторним читанням" if p.get("reproduced") else ""),
            repro="цитата є після повторного читання" if p.get("reproduced") else "не перечитувалось (відповідь моделі)")
    except Exception:
        return ""


def render_report(ts, crew_names, web_bad, flaky, panels, filed_new, repeats, judged) -> str:
    """EN: testers-report.md, conclusion first. Only confirmed defects use '❌ БРАК' or '- ❌' (autofix reads them).
       UA: звіт, висновок першим. Лише підтверджений брак позначено '❌ БРАК' або '- ❌' (їх читає autofix)."""
    from dante import voice
    P = voice.plural
    confirmed = [p for p in panels if p.get("real_defect")]
    n = len(web_bad) + len(confirmed)
    if n == 0:
        head = "Тестувальники браку не знайшли: веб-панель працює"
        head += (f", оцінено {len(panels)} {P(len(panels), ('результат', 'результати', 'результатів'))}."
                 if panels else ".")
        if not judged:
            head += " Глибокої оцінки цього разу не було."
    else:
        bits = []
        if filed_new:
            bits.append(f"подали {filed_new} {P(filed_new, ('новий квиток', 'нові квитки', 'нових квитків'))}")
        if repeats:
            bits.append(f"{repeats} {P(repeats, ('повтор', 'повтори', 'повторів'))} дописали у відкриті квитки")
        head = (f"Тестувальники підтвердили {n} {P(n, ('брак', 'браки', 'браків'))}: "
                + (", ".join(bits) if bits else "квитки записати не вдалось") + ".")
    lines = [f"# Тестувальники / Testers — {ts}", "", head, "",
             f"**Команда:** {', '.join(crew_names) if crew_names else '(пропущено — гальмо або немає моделей)'}", "",
             "## Жива веб-форма / live web form"]
    if not web_bad:
        lines.append("- ✅ всі перевірки пройшли (status, reports, ask, upload)")
    for b in web_bad:
        lines.append(f"- ❌ {b['check']} ({b['path']}): {b['got']}")
    for f in flaky:
        lines.append(f"- ⚪ {f['check']} ({f['path']}) раз не вдалось, повтор пройшов, квитка немає: {f['got']}")
    lines += ["", "## Оцінка результатів / verdicts"]
    if not panels:
        lines.append("- (цього разу без глибокої оцінки)")
    for p in panels:
        if p.get("real_defect"):
            lines.append(f"- ❌ БРАК — {p['title']} (голосів з цитатою: {p['votes']}/{p['total']})")
            lines.append(f"    - що не так: {p['defect'][:300]}")
            lines.append(f"    - цитата: «{p['evidence'][:200]}»")
        elif p.get("votes") and p.get("reproduced") is False:
            lines.append(f"- ⚪ не відтворено — {p['title']}: після повторного читання цитати вже немає")
        else:
            lines.append(f"- ✅ ок — {p['title']} (голосів з цитатою: {p.get('votes', 0)}/{p.get('total', 0)})")
        for r in p.get("rejected") or []:
            lines.append(f"    - ⚪ відкинуто ({r['tester']}): {r['defect'][:150]} — {r['why']}")
    improvements = [imp for p in panels for imp in p.get("improvements") or []]
    if improvements:
        lines += ["", "## Пропозиції покращень / improvements"] + [f"- {imp}" for imp in improvements[:10]]
    lines += ["", f"**Нових квитків Майстру / new tickets:** {filed_new}; повторів у відкритих / repeats: {repeats}"]
    return "\n".join(lines) + "\n"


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
    """EN: probe the web always (with a retry); judge artifacts with the crew (skipped in light mode within cooldown);
       only reproduced web failures and confirmed, quoted defects become tickets; repeats go to the open ticket;
       the report opens with a conclusion. / UA: веб — завжди (з повтором); оцінка — з гальмом у light-режимі;
       квиток — лише на відтворений збій або підтверджений брак з цитатою; повтор — у відкритий квиток."""
    ts = time.strftime("%Y-%m-%d %H:%M")
    web_bad, flaky = probe_checks(_web_base(), get=_http_get, post=_http_post, sleep=_sleep)
    panels: list[dict] = []
    new = rep = 0
    crew = []
    judged = human or (not light) or _cool_ok()
    if judged:
        crew = _crew()
        if crew:
            for subject in subjects_full(include_web=(human or not light)):
                p = panel_checked(subject, crew)
                panels.append(p)
                if p["real_defect"] and p["defect"]:
                    r = file_defect(p)
                    new, rep = new + (r == "new"), rep + (r == "repeat")
            _cool_touch()
    for fail in web_bad:
        r = file_web(fail)
        new, rep = new + (r == "new"), rep + (r == "repeat")
    text = render_report(ts, [n for n, _ in crew], web_bad, flaky, panels, new, rep, judged)
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(text, encoding="utf-8")
    except Exception:
        pass
    summary = {"web_anomalies": len(web_bad), "flaky": len(flaky), "panels": len(panels), "tickets_filed": new,
               "repeats": rep, "judged": judged}
    print(text.split("\n")[2] + ("" if judged else " (light: оцінка на гальмі)"))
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
