"""Local Kermanych: talks to the author like Claude, tries to solve, STUDIES (Академія) if unsure,
and escalates a crisp question to Claude when still stuck. Fully defensive — never raises to the caller.
Місцевий керманич: відповідає автору; не певен -> вчиться; складно -> передає питання Claude."""
import json, re, subprocess, sys, time, urllib.request
from pathlib import Path
from dante.paths import ROOT
D = ROOT
OLLAMA = "http://127.0.0.1:11434/api/generate"
ASK_CLAUDE = D / "controller" / "ask-claude.md"
FALLBACK_MODEL = "qwen2.5-coder:3b"
BACKLOG = D / "train" / "backlog.json"          # EN: the Railway's task list / UA: список задач Залізниці
TRAIN_LOCK = D / "outbox" / "train.lock"        # EN: a train is on the way / UA: потяг уже в дорозі

def _model():
    try:
        data = json.loads((D / "dante" / "models.json").read_text(encoding="utf-8"))
        for m in (data if isinstance(data, list) else data.get("models", [])):
            name = m.get("name") if isinstance(m, dict) else m
            if name and ":" in str(name):   # looks like an ollama tag
                return str(name)
    except Exception:
        pass
    return FALLBACK_MODEL

def ask_local(prompt, timeout=120):
    body = json.dumps({"model": _model(), "prompt": prompt, "stream": False}).encode("utf-8")
    req = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace")).get("response", "").strip()

def _tail(path, n=30):
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="ignore").splitlines()[-n:])
    except Exception:
        return ""

def _context():
    return ("Журнал пульта:\n" + _tail(D / "outbox" / "pult.log", 22) +
            "\nЖурнал сторожа:\n" + _tail(D / "outbox" / "watchdog.log", 8))

SYS = ("Ти — Місцевий Керманич системи Данте на ПК автора (працюєш на ЛОКАЛЬНІЙ моделі). Відповідай стисло, "
       "українською, по суті. Код ти сам не пишеш — задачі на код возить Залізниця хмарними ШІ. "
       "Данте сам відновлюється після перезавантажень. Дозволені дії: заповнити чергу, перезапустити пульт/двигун, "
       "перевірити моделі, почистити вкладки Данте. Якщо впевнений у простому рішенні — назви 1-2 кроки. "
       "Якщо НЕ певен або проблема складна — останнім рядком напиши РІВНО: ESCALATE")

def _escalate(msg, local_try):
    try:
        ASK_CLAUDE.parent.mkdir(parents=True, exist_ok=True)
        block = (f"\n\n## {time.strftime('%Y-%m-%d %H:%M')} — від Місцевого Керманича\n"
                 f"**Питання автора:** {msg}\n\n**Спроба локально (після Академії):** {local_try or '—'}\n\n"
                 f"**Контекст:**\n```\n{_context()[:1400]}\n```\n")
        with open(ASK_CLAUDE, "a", encoding="utf-8") as f:
            f.write(block)
    except Exception:
        pass
    return ("Складне питання: пройшов Академію, певного рішення нема. Передав його Claude "
            "(controller\\ask-claude.md) — він підкаже швидше. Поки роблю лише безпечні дозволені кроки.")

# EN: Kermanych talks locally; CODE is carried by the Railway (cloud free AIs + additional trains).
# UA: Керманич розмовляє локально; КОД везе Залізниця (хмарні безкоштовні ШІ + додаткові потяги).
_BUILD = re.compile(r"^\s*(/потяг|/train|зроби|напиши|створи|збудуй|побудуй|розроби|запрограмуй|"
                    r"додай\s+модуль|make|write|build|create|implement)\b", re.I)


def is_build_request(msg) -> bool:
    """EN: does the author ask to build/write something? / UA: автор просить щось зробити/написати?"""
    return bool(_BUILD.match(msg or ""))


def to_railway(msg) -> str:
    """EN: hand a coding task to the Railway: append it to train/backlog.json and start a train (or let the
       running one take it next). / UA: віддати задачу на код Залізниці: дописати в backlog.json і рушити
       потяг (або нехай поточний візьме її наступним рейсом)."""
    try:
        text = re.sub(r"^\s*(/потяг|/train)\s*", "", msg or "").strip() or "порожня задача"
        tid = time.strftime("task_%Y%m%d_%H%M%S")
        task = {"id": tid, "goal": text[:200], "from": "kermanych", "steps": [
            {"id": "code", "out": f"{tid}.py",
             "user": (f"Напиши Python-модуль {tid}.py, що реалізує задачу автора: «{text}». Чистий робочий код "
                      "з функціями, які можна протестувати, стислі двомовні коментарі EN+UA, без мережі й без "
                      "запису поза переданими шляхами.")},
            {"id": "tests", "out": f"test_{tid}.py", "needs": ["code"],
             "user": (f"Напиши pytest-тести test_{tid}.py для наданого модуля (імпортуй як `import {tid}`), що "
                      f"перевіряють задачу: «{text}». Лише tmp_path, без мережі, переносні на Windows і Linux.")},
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
        return (f"Віддав Залізниці: задача {tid}. Код везуть хмарні ШІ з додатковими потягами, далі тести й критик. "
                + ("Потяг уже в дорозі — візьме її наступним рейсом (до 30 хв). " if busy else "Потяг рушив зараз. ")
                + f"Стеж у моніторі «Залізниця»; чернетки — {D / 'projects' / tid}.")
    except Exception as e:
        return f"Не вдалося віддати Залізниці: {e}"


def solve(msg):
    if is_build_request(msg):          # EN: code -> Railway / UA: код -> Залізниця
        return to_railway(msg)
    try:
        a = ask_local(f"{SYS}\n\nКОНТЕКСТ:\n{_context()}\n\nПИТАННЯ: {msg}\n\nВІДПОВІДЬ:")
    except Exception as e:
        return _escalate(msg, f"локальна модель недоступна: {e}")
    if "ESCALATE" not in a.upper():
        return a
    study = _tail(D / "dante" / "lessons.json", 50)        # Академія: вчимося на уроках
    try:
        a2 = ask_local(f"{SYS}\n\nУРОКИ (Академія):\n{study}\n\nКОНТЕКСТ:\n{_context()}\n\n"
                       f"ПИТАННЯ: {msg}\n\nСпробуй ще раз, спираючись на уроки. Не певен — ESCALATE.\nВІДПОВІДЬ:")
    except Exception as e:
        return _escalate(msg, f"після Академії модель недоступна: {e}")
    if "ESCALATE" not in a2.upper():
        return "(після Академії) " + a2
    return _escalate(msg, a2.replace("ESCALATE", "").strip())

def main():
    msg = " ".join(sys.argv[1:]).strip() or "який стан системи?"
    try:
        print(solve(msg))
    except Exception as e:
        print(f"керманич помилка: {e}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
