"""
tickets.py — Master's fix-tickets with evidence: fingerprints, log excerpts, reproduction steps, the test that
must turn green, repeats instead of duplicates, and running that test.
tickets.py — квитки Майстра з доказами: відбиток помилки, уривок журналу, кроки відтворення, тест, що має
позеленіти, повтор замість дубля і запуск цього тесту.

EN: Spec: docs/SPEC-2026-12-20-testers-and-master.md, section 1. Standard library only. Text from a model is
    sanitized, so it can never forge the machine lines (**Тест:**, **Відбиток:** ...). Only pytest node ids that
    look like tests/x.py::name or dante/test_x.py::name are ever run.
UA: Лише стандартна бібліотека. Текст моделі очищується, тож не може підробити службові рядки квитка.
    Запускаються лише вузли pytest вигляду tests/x.py::name або dante/test_x.py::name.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path

D = Path(r"C:\DANTE")
FIXES = D / "master" / "fixes"
ROOT = Path(__file__).resolve().parents[1]      # EN: the repository (C:\DANTE\dante on the PC) / UA: репозиторій

# ---------- signature and fingerprint / підпис і відбиток ----------

_EXC_LINE = re.compile(r"^\s*([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning|Timeout))\b:?\s*(.*)$")
_FRAME = re.compile(r'File "([^"]+)", line \d+(?:, in (\S+))?')
_NOISE = [
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[ t]\d{2}:\d{2}(:\d{2})?\b"), " "),   # dates / дати
    (re.compile(r"\b0x[0-9a-f]+\b"), " "),                              # addresses / адреси
    (re.compile(r"[a-z]:\\[^\s'\"]*\\(temp|tmp)\\[^\s'\"]*"), " tmp "),  # temp paths / тимчасові шляхи
    (re.compile(r"/tmp/[^\s'\"]*"), " tmp "),
    (re.compile(r"\d+"), "#"),                                         # numbers / числа
    (re.compile(r"\s+"), " "),
]


def _norm(text: str) -> str:
    t = (text or "").lower()
    for rx, rep in _NOISE:
        t = rx.sub(rep, t)
    return t.strip()


def error_signature(text: str) -> str:
    """EN: the last exception line + the last traceback frame (file base name, function), normalized.
           Fallback: the last non-empty line. Same failure on another day -> same signature.
       UA: остання строка винятку + останній кадр (назва файлу, функція), без чисел і дат.
           Якщо винятку немає — останній непорожній рядок."""
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    exc, frame = "", ""
    for ln in lines:
        m = _EXC_LINE.match(ln)
        if m:
            exc = f"{m.group(1)}: {m.group(2)}"
        f = _FRAME.search(ln)
        if f:
            base = re.split(r"[\\/]", f.group(1))[-1]
            frame = f"{base} in {f.group(2) or '?'}"
    if exc or frame:
        return _norm(f"{exc} @ {frame}")
    return _norm(lines[-1]) if lines else ""


def fingerprint(*parts: str) -> str:
    """EN: 12 hex chars over normalized parts. / UA: 12 шістнадцяткових знаків від частин."""
    raw = "|".join(_norm(str(p)) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


# ---------- evidence / докази ----------

_SECRET = re.compile(r"(gsk_[A-Za-z0-9]{8,}|sk-[A-Za-z0-9_-]{8,}|AIza[0-9A-Za-z_-]{10,}|gh[pousr]_[A-Za-z0-9]{10,}"
                     r"|(?<=Bearer )[^\s\"']+|(?<=key=)[^\s&\"']+|(?<=token=)[^\s&\"']+)")
_EVIDENCE = re.compile(r"(traceback|error|exception|failed|fail:|exit\s*[1-9]|cannot|не вдалось|помилк|File \")", re.I)


def mask_secrets(text: str) -> str:
    """EN: hide keys and tokens. / UA: приховати ключі й токени."""
    return _SECRET.sub("***", text or "")


def evidence_lines(log: str, limit: int = 15) -> list[str]:
    """EN: the lines that show the failure (errors, frames, FAILED), at most `limit`, secrets masked.
       UA: рядки, що показують збій, не більше `limit`, секрети приховано."""
    out = []
    lines = (log or "").splitlines()
    for i, ln in enumerate(lines):
        if _EVIDENCE.search(ln):
            out.append(mask_secrets(ln.rstrip())[:300])
            # EN: the code line right under a frame helps a lot / UA: рядок коду під кадром дуже допомагає
            if 'File "' in ln and i + 1 < len(lines) and not _EVIDENCE.search(lines[i + 1]):
                out.append(mask_secrets(lines[i + 1].rstrip())[:300])
    # EN: keep the END of the log: the newest error matters most / UA: кінець журналу важливіший
    return out[-limit:] if len(out) > limit else out


# ---------- model text can't forge machine lines / текст моделі не підробляє службові рядки ----------

_MACHINE = ("Тест", "Відбиток", "Джерело", "Повтор", "Стан діагнозу")
_MACHINE_RE = re.compile(r"\*\*\s*(" + "|".join(_MACHINE) + r")\s*:\s*\*\*")


def sanitize_llm(text: str) -> str:
    """EN: drop bold marks from machine labels inside model text. / UA: зняти жирне зі службових міток у тексті моделі."""
    return _MACHINE_RE.sub(lambda m: m.group(1) + ":", text or "")


# ---------- rendering / вигляд квитка ----------

RULE = ("**Правило:** виправляти лише через бригаду+критик (тести зелені, не гірше за еталон). "
        "Закрити як виправлене — лише коли тест вище зелений.")


def render(tid: str, source: str, kind: str, fp: str, summary: str, evidence: list[str], steps: list[str],
           diagnosis: str, tests: list[str], status: str, repro: str, extra: str = "") -> str:
    """EN: the ticket markdown. Old lines kept: '# Квиток-виправлення', '**Джерело:**'.
       UA: текст квитка. Старі рядки збережено (їх читають brigade_close і autofix)."""
    nodes = [n for n in (tests or []) if valid_node(n)]
    ev = "\n".join(mask_secrets(e) for e in (evidence or [])) or "(доказів немає)"
    st = "\n".join(f"{i}. {mask_secrets(s)}" for i, s in enumerate(steps or [], 1)) or "1. (кроків немає)"
    parts = [
        f"# Квиток-виправлення {tid}",
        f"**Джерело:** {source} ({kind})",
        f"**Відбиток:** {fp}",
        f"**Стан діагнозу:** {status}",
        f"**Повтор:** {repro}",
        "",
        "## Що зламалось",
        sanitize_llm(mask_secrets(summary)).strip() or "(опису немає)",
        "",
        "## Докази",
        "```",
        ev.replace("```", "'''"),
        "```",
        "",
        "## Кроки відтворення",
        st,
        "",
        "## Діагноз Майстра",
        sanitize_llm(mask_secrets(diagnosis)).strip() or "(діагнозу немає)",
    ]
    if extra:
        parts += ["", sanitize_llm(mask_secrets(extra)).strip()]
    parts += ["", "## Тест, що має позеленіти", "**Тест:** " + (", ".join(nodes) if nodes else "—"), "", RULE, ""]
    return "\n".join(parts)


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)[:80]


def write(folder: Path, tid: str, source: str, text: str) -> Path:
    """EN: write a ticket file '<tid>-<source>.md' (a suffix if taken). / UA: записати файл квитка."""
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / f"{tid}-{_safe(source)}.md"
    n = 2
    while p.exists():
        p = folder / f"{tid}-{_safe(source)}-{n}.md"
        n += 1
    p.write_text(text, encoding="utf-8")
    return p


def open_folders(fixes: Path | None = None) -> list[Path]:
    """EN: where open tickets live. / UA: де лежать відкриті квитки."""
    f = fixes or FIXES
    return [f, f / "brigade-todo", f / "needs-claude"]


def _fp_of(text: str) -> str:
    m = re.search(r"^\*\*Відбиток:\*\*\s*([0-9a-f]{12})\s*$", text, re.M)
    return m.group(1) if m else ""


def find_open(fp: str, folders: list[Path]) -> Path | None:
    """EN: an open ticket with this fingerprint, or None. / UA: відкритий квиток з цим відбитком або None."""
    if not fp:
        return None
    for folder in folders:
        try:
            for p in sorted(folder.glob("*.md")):
                if _fp_of(p.read_text(encoding="utf-8", errors="replace")) == fp:
                    return p
        except OSError:
            continue
    return None


def find_closed(fp: str, fixes: Path | None = None) -> Path | None:
    """EN: a closed ticket with this fingerprint (the failure came back). / UA: закритий квиток (помилка повернулась)."""
    return find_open(fp, [(fixes or FIXES) / "closed"])


def note_repeat(path: Path, when: str | None = None) -> int:
    """EN: append '- повтор: <time>' and return how many repeats the ticket has.
       UA: дописати '- повтор: <час>' і повернути кількість повторів."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        if "## Повтори" not in text:
            text = text.rstrip() + "\n\n## Повтори\n"
        text = text.rstrip() + f"\n- повтор: {when or time.strftime('%Y-%m-%d %H:%M')}\n"
        path.write_text(text, encoding="utf-8")
        return text.count("\n- повтор:")
    except OSError:
        return 0


# ---------- tests / тести ----------

_NODE = re.compile(r"^(tests/[\w.-]+\.py|dante/test_[\w.-]*\.py)(::[\w\[\]-]+)*$")


def valid_node(node: str) -> bool:
    """EN: a safe pytest node id: relative, inside tests/ or dante/test_*.py, no '..', no spaces, no options.
       UA: безпечний вузол pytest: відносний шлях у tests/ або dante/test_*.py, без '..', пробілів і опцій."""
    n = (node or "").strip()
    return bool(n) and ".." not in n and bool(_NODE.match(n))


def parse_tests(text: str) -> list[str]:
    """EN: pytest node ids from '**Тест:**' lines only; anything unsafe is ignored.
       UA: вузли pytest лише з рядків '**Тест:**'; небезпечне ігнорується."""
    out = []
    for m in re.finditer(r"^\*\*Тест:\*\*\s*(.*)$", text or "", re.M):
        toks = [t.strip() for t in re.split(r"[,;\s]+", m.group(1)) if t.strip() and t.strip() != "—"]
        toks = [t.replace("\\", "/") if t.startswith(("tests\\", "dante\\")) else t for t in toks]
        # EN: one unsafe token spoils the whole line (it may be an injection). / UA: один небезпечний — весь рядок геть.
        if not all(valid_node(t) for t in toks):
            continue
        out += [t for t in toks if t not in out]
    return out


def add_test(path: Path, node: str) -> bool:
    """EN: record the test that proves a fix (a brigade does this). / UA: вписати тест, що доводить виправлення."""
    if not valid_node(node):
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        nodes = parse_tests(text)
        if node not in nodes:
            nodes.append(node)
        new = "**Тест:** " + ", ".join(nodes)
        if re.search(r"^\*\*Тест:\*\*.*$", text, re.M):
            text = re.sub(r"^\*\*Тест:\*\*.*$", lambda m: new, text, count=1, flags=re.M)
        else:
            text = text.rstrip() + "\n\n" + new + "\n"
        path.write_text(text, encoding="utf-8")
        return True
    except OSError:
        return False


def default_runner(args: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    """EN: run a command without a shell. / UA: запустити команду без оболонки."""
    r = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def run_tests(nodes: list[str], root: Path | None = None, runner=None, timeout: int = 600) -> tuple[bool, str]:
    """EN: run pytest for the nodes; green only on exit 0. No nodes -> not green. Never raises.
       UA: запустити pytest для вузлів; зелено лише при коді 0. Без вузлів — не зелено. Винятків не кидає."""
    nodes = [n for n in (nodes or []) if valid_node(n)]
    if not nodes:
        return False, "немає тесту / no test"
    args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *nodes]
    try:
        code, out = (runner or default_runner)(args, root or ROOT, timeout)
    except Exception as e:                       # noqa: BLE001 — defensive by design / захищено навмисно
        return False, f"тест не запустився / could not run: {e}"
    tail = "\n".join((out or "").strip().splitlines()[-8:])
    return code == 0, tail or f"exit {code}"


# ---------- CLI ----------

def main(argv=None) -> int:
    """EN: python -m dante.tickets add-test <ticket.md> <node> / UA: вписати тест у квиток."""
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 3 and argv[0] == "add-test":
        if add_test(Path(argv[1]), argv[2]):
            print(f"Тест вписано: {argv[2]}")
            return 0
        print("Не вписано: вузол має бути як tests/test_x.py::test_name / node must look like tests/test_x.py::name")
        return 2
    print("Використання / usage: python -m dante.tickets add-test <ticket.md> <tests/test_x.py::test_name>")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
