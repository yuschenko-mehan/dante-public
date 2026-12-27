"""
publicist_chat.py — the built-in conversation with the Publicist (web card "💬 Розмова з Публіцистом").
publicist_chat.py — вбудована розмова з Публіцистом (картка «💬 Розмова з Публіцистом» у веб-панелі).

EN: Same API as the Railway-built projects\\publicist_chat module: ask(q, complete, root, hist_path, evidence_text="")
    and load(hist_path). What it adds, the way Claude talks:
    - the shared voice (voice.system_prompt("publicist")): conclusion first, honest, clean Ukrainian;
    - long memory: the newest ~25 A4 pages of the conversation go into every question;
    - the model may ask for evidence files with [READ: path]; DANTE reads them (inside C:\\DANTE only, never key
      files, secrets masked) and asks again — so it answers from files, not from guesses;
    - every file path the answer cites is checked on disk; a missing one is marked as not confirmed;
    - the answer goes through voice.check_reply/clean_reply; a non-Ukrainian answer is rewritten once.
UA: Той самий інтерфейс, що й модуль Залізниці projects\\publicist_chat: ask(...) і load(...). Що додає, як Claude:
    - спільний голос: висновок першим, чесно, чиста українська;
    - довга пам'ять: останні ~25 сторінок А4 розмови йдуть у кожне питання;
    - модель може попросити файл-доказ рядком [READ: шлях]; Данте читає його (лише всередині C:\\DANTE, ніколи
      файли з ключами, секрети приховано) і питає знову, тож відповідь спирається на файли, а не на здогадки;
    - кожен шлях до файлу у відповіді перевіряється на диску; відсутній позначається як непідтверджений;
    - відповідь проходить voice.check_reply/clean_reply; відповідь не українською переписується один раз.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from dante import voice

MEMORY_CHARS = 75000          # EN/UA: ~25 A4 pages of 3000 characters / ~25 сторінок А4 по 3000 знаків
READ_LIMIT = 12000
MAX_READS = 3

SECRET_NAMES = ("keys.txt", ".env", "secret", "token", "credential", "password", "id_rsa", ".pem", ".key", ".pfx")
SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|hf_[A-Za-z0-9]{30,}|gsk_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|(?i:(?:api[_-]?key|token|secret|password|пароль)\s*[=:]\s*)[^\s\"']{8,})")
READ_RE = re.compile(r"\[READ:\s*([^\]\n]+?)\s*\]")
PATH_RE = re.compile(r"(?<![\w/\\])((?:outbox|projects|train|dante|daily|relay|docs)[\\/][\w.\-\\/<>]+\.\w{1,5})")
MODEL_TAG = re.compile(r"\n*—\s*модель:\s*\S+\s*$")
PROMO = re.compile(r"просуван|пропозиц|куди\s+пода|грант|журнал|стат(т|ей)|конференц|публікац|scopus|конкурс|хакатон",
                   re.I)

RULES = ("Як працюєш у розмові:\n"
         "- Спираєшся лише на ФАЙЛИ-ДОКАЗИ й пам'ять розмови. Для кожного твердження про Данте можеш назвати файл.\n"
         "- Якщо потрібен файл, якого немає перед тобою, напиши окремим рядком [READ: шлях] (шлях відносно "
         "кореня Данте) і більше нічого: Данте прочитає файл і спитає тебе знову. Не вигадуй шляхів.\n"
         "- Файли з ключами й паролями не читаєш і не переказуєш.\n"
         "- Коли питають про просування: щонайменше 20 пропозицій по всьому світу, лише безкоштовні для України; "
         "для кожної — куди, що подати, вимоги, чому безкоштовно, чому саме там, ризики, наступний крок. Чого не "
         "знаєш напевно (дедлайн, безкоштовність, посилання) — «перевірити».\n"
         "- Нічого нікуди не подаєш і не публікуєш: подає лише автор.")


def mask(text: str) -> str:
    """EN: hide anything that looks like a key or password. / UA: приховати все, що схоже на ключ чи пароль."""
    return SECRET_RE.sub("[ПРИХОВАНО]", text or "")


def load(hist_path) -> list[dict]:
    """EN: the conversation history (also reads the Railway module's lines: role + text/content).
       UA: історія розмови (читає й рядки модуля Залізниці: role + text/content)."""
    out = []
    try:
        for line in Path(hist_path).read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
            except Exception:
                continue
            if isinstance(d, dict):
                text = d.get("text", d.get("content", ""))
                role = "user" if str(d.get("role", "")).lower() in ("user", "author", "me") else "assistant"
                if str(text).strip():
                    out.append({"role": role, "text": str(text), "ts": d.get("ts", "")})
    except Exception:
        pass
    return out


load_history = load


def _append(hist_path, role: str, text: str) -> None:
    try:
        p = Path(hist_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"role": role, "text": text, "ts": time.strftime("%Y-%m-%d %H:%M:%S")},
                               ensure_ascii=False) + "\n")
    except Exception:
        pass


def memory(hist: list[dict], limit: int = MEMORY_CHARS) -> str:
    """EN: the newest messages that fit into `limit` characters, oldest first. / UA: найновіші повідомлення в межах."""
    picked, size = [], 0
    for m in reversed(hist):
        line = ("Автор: " if m["role"] == "user" else "Публіцист: ") + m["text"].strip()
        if size + len(line) > limit:
            if not picked:
                picked.append(line[-limit:])
            break
        picked.append(line)
        size += len(line) + 2
    return "\n\n".join(reversed(picked))


def _is_secret(path: Path) -> bool:
    n = path.name.casefold()
    return any(s in n for s in SECRET_NAMES)


def read_file(root, rel: str, limit: int = READ_LIMIT) -> str:
    """EN: read an evidence file inside root (no escape outside, no key files, secrets masked).
       UA: прочитати файл-доказ усередині root (без виходу за межі, без файлів із ключами, секрети приховано)."""
    root = Path(root).resolve()
    rel = (rel or "").strip().strip("`'\"").replace("\\", "/")
    rel = re.sub(r"^(?:[a-zA-Z]:)?/*(?:DANTE/)?", "", rel, flags=re.I)
    try:
        p = (root / rel).resolve()
        p.relative_to(root)
    except Exception:
        return f"[{rel}: поза межами кореня Данте — не читаю]"
    if _is_secret(p):
        return f"[{rel}: файл із ключами — не читаю]"
    if not p.is_file():
        return f"[{rel}: файлу немає]"
    try:
        return mask(p.read_text(encoding="utf-8", errors="replace")[:limit])
    except Exception as e:
        return f"[{rel}: не вдалося прочитати: {type(e).__name__}]"


def cited_paths(text: str) -> list[str]:
    seen = []
    for m in PATH_RE.finditer(text or ""):
        p = m.group(1).rstrip(".,;:)")
        if p not in seen:
            seen.append(p)
    return seen


def _missing_paths(text: str, root) -> list[str]:
    root = Path(root)
    out = []
    for p in cited_paths(text):
        if "<" in p or "*" in p:
            continue                                  # EN/UA: a pattern like projects/<проєкт>/*.py / шаблон
        if not (root / p.replace("\\", "/")).exists():
            out.append(p)
    return out


def ask(q: str, complete, root, hist_path, evidence_text: str = "", rounds: int = 2) -> str:
    """EN: one turn of the conversation. `complete(system, user) -> str` is the model (the web passes one that already
       puts the evidence pack in front). UA: один хід розмови. `complete(system, user) -> str` — модель."""
    q = (q or "").strip()
    if not q:
        return "Напиши питання Публіцисту."
    hist = load(hist_path)
    system = voice.system_prompt("publicist", extra=RULES)
    mem = memory(hist)
    user = (("ПАМ'ЯТЬ РОЗМОВИ:\n" + mem + "\n\n") if mem else "") + "НОВЕ ПИТАННЯ АВТОРА:\n" + mask(q)
    ans = complete(system, user) or ""
    for _ in range(max(0, rounds)):
        reqs = READ_RE.findall(ans)
        if not reqs:
            break
        files = "\n\n".join(f"## {r}\n{read_file(root, r)}" for r in reqs[:MAX_READS])
        ans = complete(system, user + "\n\nФАЙЛИ, ЯКІ ТИ ПРОСИВ:\n" + files +
                       "\n\nТепер відповідай автору, без рядків [READ: ...].") or ans
    tag = MODEL_TAG.search(ans)
    tag_txt = tag.group(0).strip() if tag else ""
    body = MODEL_TAG.sub("", ans)
    body = READ_RE.sub("", body)
    long_ok = bool(PROMO.search(q))
    issues = voice.check_reply(body, max_words=3000 if long_ok else 250)
    if {"not_ukrainian", "russian_letters"} & set(issues) or voice.find_russianisms(body):
        fixed = complete("Перепиши текст чистою українською мовою, без русизмів. Зміст, факти, шляхи до файлів і "
                         "посилання не змінюй. Поверни лише текст.", body) or ""
        fixed = MODEL_TAG.sub("", fixed)
        if fixed.strip() and not ({"not_ukrainian", "russian_letters"} & set(voice.check_reply(fixed, max_words=4000))):
            body = fixed
    body = voice.clean_reply(body)
    if not body:
        body = "Модель не дала відповіді. Спробуй ще раз трохи пізніше або переформулюй питання."
    missing = _missing_paths(body, root)
    if missing:
        body += "\n\n" + "\n".join(f"Файлу «{p}» на диску немає, тож це посилання не підтверджене." for p in missing[:5])
    body = mask(body) + (("\n\n" + tag_txt) if tag_txt else "")
    _append(hist_path, "user", mask(q))
    _append(hist_path, "assistant", body)
    return body
