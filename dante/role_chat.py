"""
role_chat.py — one conversation engine for DANTE's role windows (Chumak now, Kharakternyk next).
role_chat.py — один рушій розмови для вікон ролей Данте (зараз Чумак, далі Характерник).

EN: Spec: docs/SPEC-2026-12-20-chumak.md §6. The same way of talking as the Publicist's conversation, made general:
    the role's voice (voice.system_prompt(role) + the role's rules), long memory (~25 A4 pages), [READ: path] to read
    evidence files inside C:\\DANTE (never key files, secrets masked), a check that every cited path exists, and one
    rewrite when the answer is not clean Ukrainian. Everything except the role, the rules and the speaker name is
    reused from dante.publicist_chat, which itself is not changed.
UA: Той самий спосіб розмови, що й у Публіциста, лише загальний: голос ролі (voice.system_prompt(роль) + правила
    ролі), довга пам'ять (~25 сторінок А4), [READ: шлях] для файлів-доказів у C:\\DANTE (ніколи файли з ключами,
    секрети приховано), перевірка, що кожен названий шлях існує, і одне переписування, якщо відповідь не чистою
    українською. Усе, крім ролі, правил та імені, перевикористано з dante.publicist_chat, який не змінено.
"""
from __future__ import annotations

import re

from dante import publicist_chat as PC
from dante import voice

load = PC.load
MEMORY_CHARS = PC.MEMORY_CHARS


def memory(hist: list[dict], speaker: str, limit: int = MEMORY_CHARS) -> str:
    """EN: the newest messages that fit into `limit` characters, oldest first. / UA: найновіші повідомлення в межах."""
    picked, size = [], 0
    for m in reversed(hist):
        line = ("Автор: " if m["role"] == "user" else f"{speaker}: ") + m["text"].strip()
        if size + len(line) > limit:
            if not picked:
                picked.append(line[-limit:])
            break
        picked.append(line)
        size += len(line) + 2
    return "\n\n".join(reversed(picked))


def ask(q: str, complete, root, hist_path, role: str, rules: str, speaker: str, long_re: re.Pattern | None = None,
        long_words: int = 3000, short_words: int = 250, rounds: int = 2) -> str:
    """EN: one turn. `complete(system, user) -> str` is the model (the web passes one with the evidence in front).
           Long answers are allowed only when the question matches `long_re` (a plan, a list of places).
       UA: один хід розмови. `complete(system, user) -> str` — модель (веб передає таку, що ставить докази спереду).
           Довгі відповіді — лише коли питання відповідає `long_re` (план, перелік місць)."""
    q = (q or "").strip()
    if not q:
        return f"Напиши питання — {speaker} відповість."
    hist = load(hist_path)
    system = voice.system_prompt(role, extra=rules) if rules else voice.system_prompt(role)
    mem = memory(hist, speaker)
    user = (("ПАМ'ЯТЬ РОЗМОВИ:\n" + mem + "\n\n") if mem else "") + "НОВЕ ПИТАННЯ АВТОРА:\n" + PC.mask(q)
    ans = complete(system, user) or ""
    for _ in range(max(0, rounds)):
        reqs = PC.READ_RE.findall(ans)
        if not reqs:
            break
        files = "\n\n".join(f"## {r}\n{PC.read_file(root, r)}" for r in reqs[:PC.MAX_READS])
        ans = complete(system, user + "\n\nФАЙЛИ, ЯКІ ТИ ПРОСИВ:\n" + files +
                       "\n\nТепер відповідай автору, без рядків [READ: ...].") or ans
    tag = PC.MODEL_TAG.search(ans)
    tag_txt = tag.group(0).strip() if tag else ""
    body = PC.READ_RE.sub("", PC.MODEL_TAG.sub("", ans))
    long_ok = bool(long_re and long_re.search(q))
    issues = voice.check_reply(body, max_words=long_words if long_ok else short_words)
    if {"not_ukrainian", "russian_letters"} & set(issues) or voice.find_russianisms(body):
        fixed = PC.MODEL_TAG.sub("", complete("Перепиши текст чистою українською мовою, без русизмів. Зміст, факти, "
                                              "шляхи до файлів і посилання не змінюй. Поверни лише текст.", body) or "")
        if fixed.strip() and not ({"not_ukrainian", "russian_letters"} & set(voice.check_reply(fixed, max_words=4000))):
            body = fixed
    body = voice.clean_reply(body)
    if not body:
        body = "Модель не дала відповіді. Спробуй ще раз трохи пізніше або переформулюй питання."
    missing = PC._missing_paths(body, root)
    if missing:
        body += "\n\n" + "\n".join(f"Файлу «{p}» на диску немає, тож це посилання не підтверджене." for p in missing[:5])
    body = PC.mask(body) + (("\n\n" + tag_txt) if tag_txt else "")
    PC._append(hist_path, "user", PC.mask(q))
    PC._append(hist_path, "assistant", body)
    return body
