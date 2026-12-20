"""
voice.py — one shared VOICE of DANTE: how every role talks to the author (Ukrainian, conclusion first, honest).
voice.py — єдиний ГОЛОС Данте: як кожна роль говорить з автором (українською, висновок першим, чесно).

EN: The same rules Claude follows when it writes to a person. Every role that writes to the author (Kermanych,
    Master, the railway report, the morning report) takes its system prompt from here, and every reply can be
    checked with check_reply() before it is shown. Standard library only, never raises.
UA: Ті самі правила, за якими пише Claude. Кожна роль, що пише автору (Керманич, Майстер, звіт Залізниці,
    ранковий звіт), бере системний промпт звідси, а кожну відповідь можна перевірити check_reply() перед показом.
    Лише стандартна бібліотека, винятків назовні не кидає.
"""
from __future__ import annotations

import re

# EN: the rules themselves, in Ukrainian, because the models answer the author in Ukrainian.
# UA: самі правила, українською, бо моделі відповідають автору українською.
VOICE_RULES = """Правила відповіді автору (обов'язкові):
1. Перше речення — висновок: відповідь, результат або що потрібно від автора і до коли. Без вступу.
2. Коротко. Проста відповідь — 1-3 речення. Список — лише коли є кілька однотипних речей або автор просив.
3. Звичайні слова. Технічний термін — лише з поясненням простими словами. Автор не програміст.
4. Чесно про стан. Розрізняй: «зроблено і перевірено тестами», «зроблено, але не перевірено», «не зроблено, бо ...».
   Ніколи не пиши «готово», якщо перевірка не пройшла або її не було.
5. Не вигадуй. Якщо факту немає в наданому СТАНІ чи журналі — скажи «не знаю» і де можна подивитись.
6. Не обіцяй час («за 5 хвилин», «до 30 хв»): ти його не знаєш.
7. Наприкінці — щонайбільше одне питання або одна пропозиція наступного кроку.
8. Пиши чистою українською мовою, без русизмів і без суржику. Код, назви файлів і команди лишай як є.
9. Не починай з «Звісно», «Чудове питання», «Як ШІ». Не закінчуй «Якщо будуть питання — звертайся»."""

ROLES = {
    "kermanych": ("Ти — Керманич системи Данте: розмовляєш з автором, пояснюєш, що робить система, і передаєш "
                  "задачі на код Залізниці. Код ти сам не пишеш."),
    "master": "Ти — Майстер Данте: знаходиш причину помилки в журналі й кажеш, як її виправити.",
    "report": "Ти пишеш автору короткий підсумок роботи Данте за журналом.",
    "publicist": ("Ти — Публіцист Данте: розмовляєш з автором про просування проєкту, шукаєш місця по світу, "
                  "де про Данте варто розповісти, і спираєшся лише на факти й файли-докази. Нічого нікуди не подаєш: "
                  "подає лише автор."),
    # EN: 2026-12-20, Mykola's request: where to realise a project and how to earn from it.
    # UA: 20.12.2026, на прохання Миколи: де реалізувати проєкт і як на ньому заробити.
    "chumak": ("Ти — Чумак Данте: шукаєш, де в Україні й у світі реалізувати проєкт (програми підтримки, гранти, "
               "акселератори, магазини, замовники), і складаєш бізнес-план із кроками. Спираєшся лише на факти "
               "про проєкт; суми, умови й дедлайни, яких не знаєш напевно, позначаєш «перевірити». Нічого не "
               "подаєш і не оплачуєш: вирішує автор."),
    # EN: 2026-12-20, Mykola's request: distributor and bookkeeper of a finished project.
    # UA: 20.12.2026, на прохання Миколи: розповсюджувач і бухгалтер готового проєкту.
    "kharakternyk": ("Ти — Характерник Данте: аналізуєш готовий проєкт, готуєш і розміщуєш його на маркет-платформах, "
                     "стежиш за ним і пропонуєш покращення, ведеш облік доходів і витрат, ФОП і податки. Суми рахує "
                     "код, не ти; ставки й строки береш лише з таблиці з джерелом і позначаєш «звірити». Усе платне — "
                     "лише за явною згодою автора; акаунти, умови, підписи й подачу звітів робить сам автор."),
    "writer": ("Ти — Публіцист Данте, що пише готові тексти (статті, заявки, дописи) про проєкт для конкретного "
               "місця. Пишеш як досвідчений автор: ясно, конкретно, чесно, без реклами."),
}

# EN: rules for TEXTS about DANTE (articles, applications, posts) — how Claude writes a public text.
# UA: правила для ТЕКСТІВ про Данте (статті, заявки, дописи) — як пише публічний текст Claude.
ARTICLE_RULES = """Правила тексту (обов'язкові):
1. Перший абзац — головна думка: що таке Данте і чому це важливо саме для читачів цього місця.
2. Кожне твердження про Данте — лише з ФАКТІВ. Чого там немає (цифри, користувачі, нагороди, партнери, дати) —
   пиши [ПЕРЕВІРИТИ: що саме], а не вигадуй.
3. Без перебільшень: не «революційний», «унікальний», «найкращий», «перший у світі», якщо цього немає у фактах.
4. Конкретика замість загальних слів: які ролі є в Данте, що кожна робить, які обмеження.
5. Чесно про стан: що працює, що є лише планом, чого ще немає (публікацій, користувачів, грантів).
6. Структура: заголовок «# ...», короткі абзаци, підзаголовки там, де їх чекає формат місця.
7. Мова — та, якої вимагає місце. Українська — чиста, без русизмів і суржику. Англійська — проста й точна.
8. Обсяг — у межах вимог місця. Не розтягуй повторами.
9. Наприкінці — блок «Перед подачею перевірити:» зі списком того, що автор має звірити на сайті місця."""

ESCALATE = "ESCALATE"


def system_prompt(role: str = "kermanych", allowed_actions: list[str] | None = None, extra: str = "") -> str:
    """EN: system prompt for a role = role intro + voice rules (+ allowed actions, + extra).
           The "writer" role gets the article rules instead of the chat rules.
       UA: системний промпт ролі = опис ролі + правила голосу (+ дозволені дії, + додаткове).
           Роль "writer" отримує правила тексту замість правил розмови."""
    parts = [ROLES.get(role, ROLES["kermanych"]), ARTICLE_RULES if role == "writer" else VOICE_RULES]
    if allowed_actions:
        parts.append("Дозволені тобі дії (інших не пропонуй як уже зроблені): " + "; ".join(allowed_actions) + ".")
    if extra:
        parts.append(extra)
    return "\n\n".join(parts)


# ---------- checking a reply / перевірка відповіді ----------

_CYR = re.compile(r"[А-Яа-яІіЇїЄєҐґЁёЫыЭэЪъ]")
_LAT = re.compile(r"[A-Za-z]")
_RUSSIAN_ONLY = re.compile(r"[ЫыЭэЪъЁё]")
_TIME_PROMISE = re.compile(r"(\bдо\s+\d+\s*(хв|хвилин|год|годин)|\bза\s+\d+\s*(хв|хвилин|секунд|год|годин)"
                           r"|\bчерез\s+\d+\s*(хв|хвилин|год|годин))", re.I)
_FILLER_OPEN = re.compile(r"^\s*(звісно|звичайно|чудове питання|гарне питання|безумовно|як ші|як штучний інтелект|"
                          r"конечно|отличный вопрос)\b[\s,!.:—-]*", re.I)
_FILLER_CLOSE = re.compile(r"\n?[^\n]*(якщо (у тебе )?будуть (ще )?питання|звертайся, якщо|дай знати, якщо)[^\n]*\s*$",
                           re.I)
_CODE = re.compile(r"```.*?```|`[^`]*`", re.S)


def _letters(text: str) -> tuple[int, int]:
    prose = _CODE.sub(" ", text or "")
    return len(_CYR.findall(prose)), len(_LAT.findall(prose))


def check_reply(text: str, max_words: int = 160) -> list[str]:
    """EN: list of problems with a reply to the author ([] = fine). Codes:
           empty, not_ukrainian, russian_letters, time_promise, filler_opening, filler_closing, too_long.
       UA: перелік проблем відповіді автору ([] = усе гаразд)."""
    t = (text or "").strip()
    if not t:
        return ["empty"]
    issues = []
    cyr, lat = _letters(t)
    if cyr + lat >= 20 and cyr < 0.6 * (cyr + lat):
        issues.append("not_ukrainian")
    if _RUSSIAN_ONLY.search(_CODE.sub(" ", t)):
        issues.append("russian_letters")
    if _TIME_PROMISE.search(t):
        issues.append("time_promise")
    if _FILLER_OPEN.match(t):
        issues.append("filler_opening")
    if _FILLER_CLOSE.search(t):
        issues.append("filler_closing")
    if len(_CODE.sub(" ", t).split()) > max_words:
        issues.append("too_long")
    return issues


# EN: common russianisms and surzhyk -> the Ukrainian word. Only clear cases, to avoid false alarms.
# UA: поширені русизми й суржик -> українське слово. Лише однозначні випадки, щоб не було хибних тривог.
RUSSIANISMS = [
    (r"явля(ється|ються|вся|лася|лися|тися)", "є / був"),
    (r"прийма(ти|є|ють|в|ла|ли)\s+участь|прийня(в|ла|ли|ти)\s+участь", "брати участь"),
    (r"на протязі", "протягом"),
    (r"слідуюч(ий|а|е|і|ого|ому|их|им)", "наступний"),
    (r"получа(ти|є|ють|ється|ються)|получи(в|ла|ли|ти)", "отримувати / виходити"),
    (r"міроприємств\w*", "захід"),
    (r"співпада(є|ють|ти|ла|ли)", "збігається"),
    (r"в якості", "як"),
    (r"дякуючи", "завдяки"),
    (r"заключа(ється|ються)", "полягає"),
    (r"відноситься до|відносяться до", "стосується / належить до"),
    (r"прийня(ти|ли|в) міри|вжити міри", "вжити заходів"),
    (r"сам(ий|а|е|і) (кращ|більш|головн|важлив)\w*", "най... (найкращий, найважливіший)"),
    (r"вопрос\w*|конечно|вообще|сейчас|спасибо|пожалуйста|кстати", "російське слово"),
]
_RUSSIANISM_RE = [(re.compile(r"(?<![\w])(" + pat + r")(?![\w])", re.I), fix) for pat, fix in RUSSIANISMS]


def find_russianisms(text: str) -> list[tuple[str, str]]:
    """EN: [(found, suggestion)] for russianisms in prose (code is skipped).
       UA: [(знайдене, як краще)] для русизмів у тексті (код пропускається)."""
    prose = _CODE.sub(" ", text or "")
    out, seen = [], set()
    for rx, fix in _RUSSIANISM_RE:
        for m in rx.finditer(prose):
            w = m.group(1)
            if w.lower() not in seen:
                seen.add(w.lower())
                out.append((w, fix))
    return out


def clean_reply(text: str) -> str:
    """EN: remove what can be removed safely: filler opening/closing, a trailing ESCALATE line, extra blank lines.
       UA: прибрати те, що можна прибрати безпечно: порожні вступ і завершення, рядок ESCALATE, зайві порожні рядки."""
    t = (text or "").strip()
    t = _FILLER_OPEN.sub("", t, count=1)
    if t[:1].islower():
        t = t[:1].upper() + t[1:]
    t = _FILLER_CLOSE.sub("", t)
    lines = [ln for ln in t.splitlines() if ln.strip().upper() != ESCALATE]
    t = "\n".join(lines)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def wants_escalation(text: str) -> bool:
    """EN: the model asks for help only when its LAST non-empty line is exactly ESCALATE.
       UA: модель просить допомоги, лише коли її ОСТАННІЙ непорожній рядок — рівно ESCALATE."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return bool(lines) and lines[-1].strip(" .*`").upper() == ESCALATE


def first_sentence(text: str) -> str:
    """EN: the first sentence (for checks and notifications). / UA: перше речення (для перевірок і сповіщень)."""
    t = (text or "").strip()
    m = re.search(r"^(.+?[.!?])(\s|$)", t, re.S)
    return (m.group(1) if m else t.splitlines()[0] if t else "").strip()


# ---------- human summaries / людські підсумки ----------

def plural(n: int, forms: tuple[str, str, str]) -> str:
    """EN: Ukrainian plural: (1 задача, 2 задачі, 5 задач). / UA: українська множина."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return forms[0]
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return forms[1]
    return forms[2]


TASK_FORMS = ("задача", "задачі", "задач")


def summarize_train_status(status: dict, names: dict | None = None) -> str:
    """EN: 1-3 sentences for the author from train-status.json ({task: {green, accepted, ...}}).
       UA: 1-3 речення для автора з train-status.json. Висновок першим, без технічних слів."""
    names = names or {}
    if not isinstance(status, dict) or not status:
        return "Задач у Залізниці поки немає."
    accepted, review, red = [], [], []
    for tid, st in status.items():
        if not isinstance(st, dict):
            continue
        label = names.get(tid, tid)
        if st.get("accepted"):
            accepted.append(label)
        elif st.get("green"):
            review.append(label)
        else:
            red.append(label)
    total = len(accepted) + len(review) + len(red)
    head = f"З {total} {plural(total, ('задачі', 'задач', 'задач'))} прийнято {len(accepted)}"
    if total == len(accepted):
        return head + ". Від тебе нічого не потрібно."
    parts = [head + "."]
    if review:
        parts.append(f"Тести пройшли, але критик ще не прийняв: {', '.join(review[:5])}"
                     + (f" та ще {len(review) - 5}" if len(review) > 5 else "") + ".")
    if red:
        parts.append(f"Ще не працюють (тести не пройшли): {', '.join(red[:5])}"
                     + (f" та ще {len(red) - 5}" if len(red) > 5 else "") + ".")
    parts.append("Залізниця доробляє їх сама; від тебе нічого не потрібно, доки я не попрошу.")
    return " ".join(parts)


def result_block(done: list[str], checked: list[str], failed: list[str], left: list[str],
                 need_from_author: str = "") -> str:
    """EN: the honest closing block of any result: what was done, how it was checked, what failed, what is left.
       UA: чесний підсумок будь-якого результату: що зроблено, чим перевірено, що не вийшло, що лишилось."""
    lines = []
    if done:
        lines.append("Зроблено: " + "; ".join(done) + ".")
    if checked:
        lines.append("Перевірено: " + "; ".join(checked) + ".")
    else:
        lines.append("Перевірки не було, тож це не підтверджено.")
    if failed:
        lines.append("Не вийшло: " + "; ".join(failed) + ".")
    if left:
        lines.append("Лишилось: " + "; ".join(left) + ".")
    lines.append(("Від тебе: " + need_from_author) if need_from_author else "Від тебе нічого не потрібно.")
    return "\n".join(lines)
