"""Local Kermanych: talks to the author like Claude, tries to solve, STUDIES (Академія) if unsure,
and escalates a crisp question to Claude when still stuck. Fully defensive — never raises to the caller.
Місцевий керманич: відповідає автору; не певен -> вчиться; складно -> передає питання Claude."""
import json, sys, time, urllib.request
from pathlib import Path
D = Path(r"C:\DANTE")
OLLAMA = "http://127.0.0.1:11434/api/generate"
ASK_CLAUDE = D / "controller" / "ask-claude.md"
FALLBACK_MODEL = "qwen2.5-coder:3b"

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

SYS = ("Ти — Місцевий Керманич системи Данте на ПК автора. Відповідай стисло, українською, по суті. "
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

def solve(msg):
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
