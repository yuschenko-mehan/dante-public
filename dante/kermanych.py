"""Kermanych: DANTE's voice for the author. Talks like Claude (conclusion first, honest, Ukrainian), remembers the
conversation, knows the real state of the tasks, hands coding work to the Railway and escalates to Claude when stuck.
Fully defensive — never raises to the caller.
Керманич: голос Данте для автора. Говорить як Claude (висновок першим, чесно, українською), пам'ятає розмову,
знає справжній стан задач, віддає код Залізниці й передає питання Claude, коли не певен. Винятків назовні не кидає.

What changed (2026-12-18, Claude):
- the conversation model is the strongest FREE cloud model (rotation), the local model is a backup;
- the conversation is remembered (outbox/kermanych-chat.jsonl, last turns go into the prompt);
- the prompt gets a STATE SNAPSHOT (train-status, railway report, queue, watchdog errors) instead of raw log tails;
- routing to the Railway is stricter ("зроби паузу" is not a coding task, "мені потрібен модуль" is);
- every reply is checked by voice.check_reply; a weak local answer is rewritten by a cloud model when possible;
- ESCALATE counts only as the last line; no time promises; the full task text is kept;
- a coding task goes as criteria -> tests -> code (tests are written before the code).
2026-12-20: the prompt also gets kermanych_knowledge.md (rules, decisions, roles), cut to fit a small model.
"""
import json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

from dante import voice

D = Path(os.environ.get("DANTE_HOME", r"C:\DANTE"))
OUT = D / "outbox"
OLLAMA = "http://127.0.0.1:11434/api/generate"
ASK_CLAUDE = D / "controller" / "ask-claude.md"
FALLBACK_MODEL = "qwen2.5-coder:3b"
BACKLOG = D / "train" / "backlog.json"          # EN: the Railway's task list / UA: список задач Залізниці
TRAIN_LOCK = OUT / "train.lock"                 # EN: a train is on the way / UA: потяг уже в дорозі
HISTORY = OUT / "kermanych-chat.jsonl"          # EN: the conversation / UA: розмова з автором
HISTORY_TURNS = 12                              # EN: turns shown to the model / UA: скільки реплік бачить модель
# EN: what Kermanych knows about DANTE (rules, decisions, roles) — in git, next to this file; optional author notes
#     outside git. Cut to KNOWLEDGE_CHARS so it fits a small local model next to the state snapshot (2026-12-20).
# UA: що Керманич знає про Данте (правила, рішення, ролі) — у git поруч; необов'язкові нотатки автора поза git.
#     Обрізається до KNOWLEDGE_CHARS, щоб влазило в малу локальну модель поруч зі знімком стану.
KNOWLEDGE = Path(__file__).with_name("kermanych_knowledge.md")
KNOWLEDGE_LOCAL = D / "kermanych-knowledge.local.md"
KNOWLEDGE_CHARS = 3000

ALLOWED_ACTIONS = ["заповнити чергу Залізниці", "перезапустити пульт або двигун", "перевірити моделі",
                   "почистити вкладки Данте", "віддати задачу на код Залізниці", "передати питання Claude"]


# ---------- models / моделі ----------

def _model():
    """EN: local backup model: prefer a bigger general model over the 3B coder (it writes poor Ukrainian).
       UA: локальна запасна модель: краще більша загальна, ніж 3B для коду (вона погано пише українською)."""
    names = []
    try:
        data = json.loads((D / "dante" / "models.json").read_text(encoding="utf-8"))
        for m in (data if isinstance(data, list) else data.get("models", [])):
            name = m.get("name") if isinstance(m, dict) else m
            if name and ":" in str(name):   # looks like an ollama tag
                names.append(str(name))
    except Exception:
        pass
    if not names:
        return FALLBACK_MODEL

    def rank(n):
        low = n.lower()
        size = re.search(r"(\d+(?:\.\d+)?)b", low)
        return (("coder" in low) and ("3b" in low or "1.5b" in low), -(float(size.group(1)) if size else 0))
    return sorted(names, key=rank)[0]


def ask_local(prompt, timeout=120):
    body = json.dumps({"model": _model(), "prompt": prompt, "stream": False}).encode("utf-8")
    req = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace")).get("response", "").strip()


def ask_cloud(system, user):
    """EN: the strongest free cloud models in turn (never paid). Raises when none answered.
       UA: найсильніші безкоштовні хмарні моделі по черзі (ніколи платні). Кидає виняток, якщо ніхто не відповів."""
    from dante.config import load_settings
    from dante.llm import MultiLLM, OpenAICompatibleLLM
    s = load_settings()
    clouds = [(p.name, OpenAICompatibleLLM(p, s)) for p in s.active_providers()
              if not p.paid and not p.base_url.startswith(("http://127.0.0.1", "http://localhost"))]
    return MultiLLM(clouds[:4], "fallback").complete(system, user).content.strip()


def ask_chat(system, user):
    """EN: returns (answer, where) — cloud first, local as backup. / UA: (відповідь, звідки) — спершу хмара."""
    try:
        return ask_cloud(system, user), "cloud"
    except Exception:
        return ask_local(f"{system}\n\n{user}"), "local"


# ---------- memory and state / пам'ять і стан ----------

def _tail(path, n=30):
    try:
        return "\n".join(Path(path).read_text(encoding="utf-8", errors="ignore").splitlines()[-n:])
    except Exception:
        return ""


def remember(role, text, path=None):
    """EN: append one turn to the conversation file. / UA: дописати репліку в файл розмови."""
    try:
        if path is None and not D.exists():   # EN: not a DANTE PC (tests) -> keep nothing / UA: не ПК Данте -> не пишемо
            return
        p = Path(path or HISTORY)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M"), "role": role, "text": str(text)[:4000]},
                               ensure_ascii=False) + "\n")
    except Exception:
        pass


def history(n=HISTORY_TURNS, path=None):
    """EN: last n turns as text for the prompt. / UA: останні n реплік текстом для промпту."""
    try:
        rows = [json.loads(x) for x in Path(path or HISTORY).read_text(encoding="utf-8").splitlines() if x.strip()]
    except Exception:
        return ""
    who = {"author": "Автор", "kermanych": "Керманич"}
    return "\n".join(f"{who.get(r.get('role'), r.get('role'))}: {r.get('text', '')}" for r in rows[-n:])


_ERR = re.compile(r"(error|помилк|fail|впав|traceback|не вдалося)", re.I)


def state_snapshot(out=None):
    """EN: what is really going on, in short lines, from the state files (not raw logs).
       UA: що насправді відбувається, стислими рядками, з файлів стану (не сирі журнали)."""
    out = Path(out or OUT)
    lines = []
    try:
        st = json.loads((out / "train-status.json").read_text(encoding="utf-8"))
        lines.append("Задачі Залізниці: " + voice.summarize_train_status(st))
        recent = sorted(((v.get("when", ""), k, v) for k, v in st.items() if isinstance(v, dict)), reverse=True)[:5]
        for when, k, v in recent:
            mark = "прийнято" if v.get("accepted") else ("тести зелені, критик не прийняв" if v.get("green")
                                                          else "тести не пройшли")
            lines.append(f"- {k}: {mark} ({when}) {str(v.get('summary', ''))[:80]}")
    except Exception:
        lines.append("Задачі Залізниці: файлу стану немає.")
    try:
        tasks = json.loads(BACKLOG.read_text(encoding="utf-8")) if BACKLOG.exists() else []
        lines.append(f"У черзі Залізниці: {len(tasks)} {voice.plural(len(tasks), voice.TASK_FORMS)}.")
    except Exception:
        pass
    lines.append("Потяг зараз: " + ("у дорозі" if (out / "train.lock").exists() else "стоїть"))
    try:
        age = time.time() - (out / "pult.heartbeat").stat().st_mtime
        lines.append("Пульт: " + ("живий" if age < 300 else f"мовчить уже {int(age // 60)} хв"))
    except Exception:
        lines.append("Пульт: серцебиття немає.")
    rep = _tail(out / "train-report.md", 200)
    heads = [x[3:].strip() for x in rep.splitlines() if x.startswith("## ")][:6]
    if heads:
        lines.append("Останній звіт Залізниці: " + "; ".join(heads))
    errs = [x.strip() for x in _tail(out / "watchdog.log", 40).splitlines() if _ERR.search(x)][-3:]
    if errs:
        lines.append("Останні помилки сторожа:\n" + "\n".join("  " + e[:160] for e in errs))
    return "\n".join(lines)


def knowledge(max_chars=None):
    """EN: the knowledge file (+ the author's local notes), cut at whole lines to the budget; missing -> "".
       UA: файл знань (+ нотатки автора), обрізаний по цілих рядках до бюджету; немає файлу -> ""."""
    budget = KNOWLEDGE_CHARS if max_chars is None else max_chars
    parts = []
    for p in (KNOWLEDGE, KNOWLEDGE_LOCAL):
        try:
            text = Path(p).read_text(encoding="utf-8").strip()
            if text:
                parts.append(text)
        except Exception:
            pass
    out = []
    for line in "\n\n".join(parts).splitlines():
        if len("\n".join(out + [line])) > budget:
            break
        out.append(line)
    return "\n".join(out).strip()


def _context():
    """EN: kept for old callers. / UA: лишено для старих викликів."""
    return state_snapshot()


# ---------- escalation / передати Claude ----------

def _escalate(msg, local_try):
    try:
        ASK_CLAUDE.parent.mkdir(parents=True, exist_ok=True)
        block = (f"\n\n## {time.strftime('%Y-%m-%d %H:%M')} — від Керманича\n"
                 f"**Питання автора:** {msg}\n\n**Моя спроба:** {local_try or '—'}\n\n"
                 f"**Стан:**\n```\n{state_snapshot()[:1400]}\n```\n")
        with open(ASK_CLAUDE, "a", encoding="utf-8") as f:
            f.write(block)
    except Exception:
        pass
    return ("Певної відповіді в мене немає, тому я передав питання Claude (файл controller\\ask-claude.md). "
            "Поки він не відповів, я роблю лише безпечні дозволені кроки.")


# ---------- routing / маршрутизація ----------

# EN: Kermanych talks; CODE is carried by the Railway (cloud free AIs + additional trains).
# UA: Керманич розмовляє; КОД везе Залізниця (хмарні безкоштовні ШІ + додаткові потяги).
_BUILD = re.compile(r"^\s*(/потяг|/train|зроби|напиши|створи|збудуй|побудуй|розроби|запрограмуй|"
                    r"додай\s+модуль|make|write|build|create|implement)\b", re.I)
# EN: "I need a module/function/program ..." is a coding task too. / UA: «мені потрібен модуль ...» — теж код.
_NEED = re.compile(r"^\s*(мені\s+)?(треба|потріб\w*)\s+(\w+\s+){0,2}(модул\w*|функці\w*|програм\w*|"
                   r"скрипт\w*|утиліт\w*|парсер\w*|калькулятор\w*)", re.I)
# EN: "зроби паузу", "напиши, що зламалось" are not coding tasks. / UA: це не задачі на код.
_NOT_BUILD = re.compile(r"^\s*(зроби|напиши|створи)[\s,]+(мені\s+)?(паузу|перерву|перезапуск|рестарт|звіт|підсумок|"
                        r"що|чому|як|скільки|де|коли)(\s|[,.?!]|$)", re.I)


def is_build_request(msg) -> bool:
    """EN: does the author ask to build/write something? / UA: автор просить щось зробити/написати?"""
    m = msg or ""
    if _NOT_BUILD.match(m):
        return False
    return bool(_BUILD.match(m) or _NEED.match(m))


SPEC_USER = ("Склади КРИТЕРІЇ ПРИЙМАННЯ для задачі автора: «{text}».\n"
             "1) Публічний API: модуль {tid}.py, функції з точними сигнатурами, що вони повертають і які винятки "
             "кидають.\n2) Від 3 до 7 перевірних критеріїв, кожен з прикладом «вхід → очікуваний вихід», включно з "
             "крайніми випадками (порожнє, погані дані).\n3) Обмеження: без мережі, без запису поза переданими "
             "шляхами, Windows і Linux.\nЛише критерії, без коду реалізації.")
TESTS_USER = ("Напиши pytest-тести test_{tid}.py СУВОРО за критеріями приймання нижче (код модуля ще не написаний, "
              "не вгадуй його — перевіряй лише описаний API й приклади). Імпортуй як `import {tid}`. Кожен критерій — "
              "щонайменше один тест. Лише tmp_path, без мережі, переносні на Windows і Linux.")
CODE_USER = ("Напиши Python-модуль {tid}.py, що реалізує задачу автора: «{text}». Дотримуйся критеріїв приймання і "
             "зроби так, щоб пройшли надані тести (тести не змінюй). Чистий робочий код, стислі двомовні коментарі "
             "EN+UA, без мережі й без запису поза переданими шляхами.")


def to_railway(msg) -> str:
    """EN: hand a coding task to the Railway in the order Claude works: acceptance criteria -> tests written from
       the criteria (before the code) -> code that must pass them. Then start a train (or let the running one take it).
       UA: віддати задачу на код Залізниці в порядку, як працює Claude: критерії приймання -> тести за критеріями
       (до коду) -> код, що має їх пройти. Потім рушити потяг (або нехай поточний візьме її наступним рейсом)."""
    try:
        text = re.sub(r"^\s*(/потяг|/train)\s*", "", msg or "").strip() or "порожня задача"
        tid = time.strftime("task_%Y%m%d_%H%M%S")
        task = {"id": tid, "goal": text[:200], "text": text, "from": "kermanych", "main": f"{tid}.py", "steps": [
            {"id": "spec", "kind": "spec", "out": f"spec_{tid}.md", "user": SPEC_USER.format(text=text, tid=tid)},
            {"id": "tests", "out": f"test_{tid}.py", "needs": ["spec"], "user": TESTS_USER.format(tid=tid)},
            {"id": "code", "out": f"{tid}.py", "needs": ["spec", "tests"], "user": CODE_USER.format(text=text, tid=tid)},
        ]}
        BACKLOG.parent.mkdir(parents=True, exist_ok=True)
        tasks = json.loads(BACKLOG.read_text(encoding="utf-8")) if BACKLOG.exists() else []
        tasks.append(task)
        BACKLOG.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
        busy = TRAIN_LOCK.exists()
        if not busy:
            subprocess.Popen(["schtasks", "/run", "/tn", "DANTE-train"],
                             creationflags=0x08000000 if sys.platform == "win32" else 0,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return (f"Віддав задачу Залізниці ({tid}). Спершу моделі складуть критерії приймання, потім тести за ними, "
                "і лише тоді код; далі критик. "
                + ("Потяг уже в дорозі, тож візьме її наступним рейсом. " if busy else "Потяг рушив. ")
                + f"Хід видно в моніторі «Залізниця», чернетки лежать у {D}\\projects\\{tid}\\.")
    except Exception as e:
        return f"Не вдалося віддати задачу Залізниці: {e}"


# ---------- conversation / розмова ----------

def _prompt(msg, lessons=""):
    p = ""
    k = knowledge()
    if k:   # EN: background knowledge first, the live state below wins / UA: спершу довідка, нижче — живий стан
        p += f"ЗНАННЯ ПРО ДАНТЕ (довідка; що відбувається зараз — у СТАНІ нижче):\n{k}\n\n"
    p += f"СТАН СИСТЕМИ (лише ці факти вважай правдою):\n{state_snapshot()}\n\n"
    h = history()
    if h:
        p += f"ПОПЕРЕДНЯ РОЗМОВА:\n{h}\n\n"
    if lessons:
        p += f"УРОКИ (Академія):\n{lessons}\n\n"
    p += (f"ПОВІДОМЛЕННЯ АВТОРА: {msg}\n\n"
          f"Якщо не певен або проблема складна — дай найкращу чесну відповідь і останнім рядком напиши рівно "
          f"{voice.ESCALATE}.\nВІДПОВІДЬ:")
    return p


def _polish(answer, where, system, msg):
    """EN: check the reply against the voice rules; a weak LOCAL reply is rewritten by a cloud model once.
       UA: перевірити відповідь за правилами голосу; слабку ЛОКАЛЬНУ відповідь один раз переписує хмарна модель."""
    serious = {"not_ukrainian", "russian_letters", "empty"}
    if where == "local" and serious & set(voice.check_reply(answer)):
        try:
            fixed = ask_cloud(system, f"Перепиши цю відповідь автору за правилами (зміст не змінюй, нічого не "
                                      f"додавай):\nПИТАННЯ: {msg}\nВІДПОВІДЬ:\n{answer}")
            if not (serious & set(voice.check_reply(fixed))):
                answer = fixed
        except Exception:
            pass
    return voice.clean_reply(answer)


def _reply(msg, ans):
    remember("kermanych", ans)
    return ans


def solve(msg):
    msg = (msg or "").strip()
    remember("author", msg)
    if is_build_request(msg):          # EN: code -> Railway / UA: код -> Залізниця
        return _reply(msg, to_railway(msg))
    system = voice.system_prompt("kermanych", ALLOWED_ACTIONS)
    try:
        a, where = ask_chat(system, _prompt(msg))
    except Exception as e:
        return _reply(msg, _escalate(msg, f"жодна модель не відповіла: {e}"))
    if not voice.wants_escalation(a):
        return _reply(msg, _polish(a, where, system, msg))
    study = _tail(D / "dante" / "lessons.json", 50)        # Академія: вчимося на уроках
    if not study.strip():   # EN: nothing new to learn from -> asking again is pointless / UA: уроків нема — не повторюємо
        return _reply(msg, _escalate(msg, voice.clean_reply(a)))
    try:
        a2, where = ask_chat(system, _prompt(msg, study))
    except Exception as e:
        return _reply(msg, _escalate(msg, f"після Академії модель недоступна: {e}"))
    if not voice.wants_escalation(a2):
        return _reply(msg, _polish(a2, where, system, msg))
    return _reply(msg, _escalate(msg, voice.clean_reply(a2)))


def main():
    msg = " ".join(sys.argv[1:]).strip() or "який стан системи?"
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        print(solve(msg))
    except Exception as e:
        print(f"Керманич: помилка {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
