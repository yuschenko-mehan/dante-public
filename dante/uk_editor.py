"""uk_editor.py — the Language Editor (Мовний редактор) of DANTE: proofreads Ukrainian texts (README, guides,
articles, grant drafts, interface strings) and writes suggestions next to them; it never changes the original.

uk_editor.py — Мовний редактор Данте: вичитує українські тексти (README, посібники, статті, чернетки заявок,
рядки інтерфейсу) і пише пропозиції поруч; оригінал ніколи не змінює.

EN: Two layers.
    1. Rules (instant, any PC): Russian letters (ы э ъ ё), Latin letters hidden inside Cyrillic words (і/i, о/o...),
       common calques ("на протязі" -> "протягом", "являється" -> "є" ...), doubled words, doubled spaces,
       a space before punctuation.
    2. A local model at night (optional): a free Ollama model on the CPU (e.g. qwen3.5:4b, or MamayLM / Lapa if the
       author installs them) reads each paragraph and proposes a corrected version. Runs only inside the night
       window (default 01:00-06:00) unless --now, so it never slows the day's work. No cloud, no quota.
UA: Два шари: правила (миттєво) і локальна модель уночі (необов'язково, лише CPU, без хмари й квот).

Use / як запустити:
    python -m dante.uk_editor check README.uk.md docs            # rules only, instant
    python -m dante.uk_editor night README.uk.md --model qwen3.5:4b   # + local model, only at night
Reports: <root>/outbox/uk-editor/<file>.md
"""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from dante.library import find_root

CYR = "а-щьюяґєіїА-ЩЬЮЯҐЄІЇ'’ʼ"
RUSSIAN_LETTERS = re.compile(r"[ыэъёЫЭЪЁ]")
# Latin look-alikes of Cyrillic letters / латинські двійники кириличних літер
LOOKALIKE = "aceiopxyABCEHIKMOPTXy"
MIXED_WORD = re.compile(rf"\b(?=[\w’'ʼ]*[{CYR[:-4]}])(?=[\w’'ʼ]*[{LOOKALIKE}])[\w’'ʼ]{{2,}}\b")
DOUBLE_WORD = re.compile(rf"\b([{CYR}]{{2,}})\s+\1\b", re.IGNORECASE)
SPACE_BEFORE_PUNCT = re.compile(r"[^\S\n]+([,.;:!?])(?=\s|$)")
DOUBLE_SPACE = re.compile(r"(?<=\S) {2,}(?=\S)")

# (pattern, suggestion). Only well-known calques; each is a suggestion, not an order.
# (зразок, пропозиція). Лише відомі кальки; кожна — пропозиція, не наказ.
CALQUES: list[tuple[str, str]] = [
    (r"на протязі", "протягом"),
    (r"являє?ться", "є"),
    (r"приймати участь|прийняти участь|приймає участь", "брати участь"),
    (r"слідуюч\w+", "наступний / такий"),
    (r"в якості", "як"),
    (r"співпада\w+", "збігатися"),
    (r"по причині", "через"),
    (r"міроприємств\w*", "захід"),
    (r"получа\w+|получи\w+", "отримувати"),
    (r"відноситься до|відносяться до", "стосується / належить до"),
    (r"самий кращий|сама краща|саме краще", "найкращий"),
    (r"на рахунок", "щодо"),
    (r"у відповідності з|в відповідності з", "відповідно до"),
    (r"вірно", "правильно"),
    (r"любий бажаючий|любого бажаючого", "будь-хто охочий"),
    (r"приймати міри|прийняти міри", "вжити заходів"),
    (r"по крайній мірі", "принаймні"),
    (r"на даний момент", "наразі / зараз"),
    (r"даний|дана|дане", "цей / ця / це"),
    (r"проект\w*", "проєкт (правопис 2019)"),
    (r"Европ\w*", "Європ..."),
]
_CALQUE_RE = [(re.compile(rf"(?<![{CYR}]){p}(?![{CYR}])", re.IGNORECASE), s) for p, s in CALQUES]


@dataclass
class Finding:
    line: int
    kind: str
    text: str
    suggestion: str

    def md(self) -> str:
        return f"- рядок {self.line}: **{self.kind}** — «{self.text}» → {self.suggestion}"


def _in_code(lines: list[str]) -> list[bool]:
    """EN: mark lines inside ``` fences (code is not Ukrainian prose). UA: рядки в блоках коду пропускаємо."""
    out, inside = [], False
    for ln in lines:
        if ln.strip().startswith("```"):
            out.append(True)
            inside = not inside
            continue
        out.append(inside)
    return out


def check_text(text: str) -> list[Finding]:
    """EN: rule findings for one text. UA: знахідки за правилами для одного тексту."""
    lines = (text or "").splitlines()
    code = _in_code(lines)
    found: list[Finding] = []
    for i, raw in enumerate(lines, 1):
        if code[i - 1]:
            continue
        ln = re.sub(r"`[^`]*`", " ", raw)          # inline code / вбудований код
        ln = re.sub(r"https?://\S+", " ", ln)       # links / посилання
        if not re.search(f"[{CYR[:-4]}]", ln):
            continue
        for m in RUSSIAN_LETTERS.finditer(ln):
            word = re.search(r"\w*" + re.escape(m.group(0)) + r"\w*", ln[max(0, m.start() - 20):m.end() + 20])
            found.append(Finding(i, "російська літера", word.group(0) if word else m.group(0),
                                 "замінити українською літерою чи словом"))
        for m in MIXED_WORD.finditer(ln):
            w = m.group(0)
            if re.fullmatch(r"[A-Za-z0-9_]+", w):
                continue
            found.append(Finding(i, "латинська літера в слові", w, "передрукувати кирилицею"))
        for rx, sug in _CALQUE_RE:
            for m in rx.finditer(ln):
                found.append(Finding(i, "калька", m.group(0), sug))
        for m in DOUBLE_WORD.finditer(ln):
            found.append(Finding(i, "повтор слова", m.group(0), m.group(1)))
        for m in SPACE_BEFORE_PUNCT.finditer(ln):
            found.append(Finding(i, "пробіл перед знаком", m.group(0), m.group(1)))
        if DOUBLE_SPACE.search(ln.strip()):
            found.append(Finding(i, "подвійний пробіл", "  ", "один пробіл"))
    return found


def iter_texts(paths: Iterable[Path]) -> Iterable[Path]:
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for q in sorted(p.rglob("*")):
                if q.suffix.lower() in (".md", ".txt") and q.is_file() and ".git" not in q.parts:
                    yield q
        elif p.is_file():
            yield p


def in_night(now: datetime, start: int = 1, end: int = 6) -> bool:
    """EN: is it the night window (start..end hours, may wrap midnight)? UA: чи зараз нічне вікно?"""
    h = now.hour
    return start <= h < end if start < end else (h >= start or h < end)


EDITOR_SYSTEM = ("Ти уважний редактор української мови. Виправ лише помилки: правопис (чинний правопис 2019 року), "
                 "кальки з російської, пунктуацію, узгодження. Не змінюй зміст, терміни, назви, числа, код і посилання. "
                 "Якщо помилок немає, поверни текст без змін. Відповідай ЛИШЕ виправленим текстом.")


def paragraphs(text: str, max_chars: int = 1500) -> list[str]:
    out = []
    for para in re.split(r"\n\s*\n", text or ""):
        p = para.strip()
        if p and not p.startswith("```") and re.search(f"[{CYR[:-4]}]", p):
            out.append(p[:max_chars])
    return out


def model_suggestions(text: str, llm, limit: int = 40) -> list[tuple[str, str]]:
    """EN: (original, corrected) for paragraphs the model changed. UA: (оригінал, виправлене) для змінених абзаців."""
    out = []
    for p in paragraphs(text)[:limit]:
        try:
            resp = llm.complete(EDITOR_SYSTEM, p)
        except Exception:
            break                           # model gone: stop quietly / модель зникла — тихо зупинитись
        fixed = (getattr(resp, "content", "") or "").strip()
        # a model that rewrites too much is not editing / модель, що переписує надто багато, не редагує
        if fixed and fixed != p and 0.6 <= len(fixed) / max(1, len(p)) <= 1.4:
            out.append((p, fixed))
    return out


def local_llm(model: str, base_url: str = "http://127.0.0.1:11434/v1", timeout_s: int = 600):
    """EN: a free local Ollama model through the usual OpenAI-compatible client. UA: локальна модель Ollama."""
    from dante.config import Provider, Settings
    from dante.llm import OpenAICompatibleLLM
    p = Provider("uk-editor", base_url, model, "", needs_key=False, paid=False, max_tokens=2000)
    return OpenAICompatibleLLM(p, Settings(temperature=0.1, request_timeout_s=timeout_s))


def report_md(path: Path, findings: list[Finding], model_fixes: list[tuple[str, str]] | None = None) -> str:
    out = [f"# Мовний редактор: {path.name}", "",
           f"Знахідок за правилами: {len(findings)}." + (f" Пропозицій моделі: {len(model_fixes)}." if model_fixes
                                                          is not None else ""), ""]
    out += [f.md() for f in findings]
    for orig, fixed in model_fixes or []:
        out += ["", "**Було:**", "", orig, "", "**Пропозиція:**", "", fixed]
    out += ["", "Оригінал не змінено. Пропозиції приймає автор або Залізниця з перевіркою Критика."]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None, now: datetime | None = None, llm=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dante.uk_editor", description="Мовний редактор / Language editor")
    ap.add_argument("mode", choices=("check", "night"))
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--model", default="qwen3.5:4b", help="local Ollama model for night mode")
    ap.add_argument("--now", action="store_true", help="night mode right now (ignore the window)")
    ap.add_argument("--window", default="1-6", help="night hours, e.g. 1-6 or 23-5")
    ap.add_argument("--out", help="report folder (default <root>/outbox/uk-editor)")
    args = ap.parse_args(argv)
    out_dir = Path(args.out) if args.out else find_root() / "outbox" / "uk-editor"
    use_model = args.mode == "night"
    if use_model:
        a, b = (int(x) for x in args.window.split("-", 1))
        if not args.now and not in_night(now or datetime.now(), a, b):
            print(f"Мовний редактор: зараз не нічне вікно ({args.window} год), модель не запускаю. "
                  "Лише правила — режим check, або --now.")
            return 0
        llm = llm or local_llm(args.model)
    out_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    for p in iter_texts(Path(x) for x in args.paths):
        text = p.read_text(encoding="utf-8", errors="replace")
        f = check_text(text)
        fixes = model_suggestions(text, llm) if use_model else None
        total += len(f) + len(fixes or [])
        (out_dir / f"{p.stem}.md").write_text(report_md(p, f, fixes), encoding="utf-8")
        print(f"{p}: правила {len(f)}" + (f", модель {len(fixes)}" if fixes is not None else ""))
    print(f"Мовний редактор: усього пропозицій {total} -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
