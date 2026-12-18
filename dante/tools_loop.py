"""
tools_loop.py — the agent loop: the model may LOOK before it writes (read, list, search, run the check).
tools_loop.py — агентний цикл: модель може ПОДИВИТИСЬ, перш ніж писати (прочитати, перелічити, пошукати, запустити перевірку).

EN: This is how Claude works: look -> change -> run -> read the result -> repeat, and only then answer. Free models do
    not all support tool calling, so the protocol is plain text and works with any model:
        ACTION: READ path/to/file
        ACTION: LIST some/dir
        ACTION: GREP regex
        ACTION: RUN            (runs ONLY the task's check command; nothing else can be run)
    DANTE executes the actions inside the workspace and sends the results back. As soon as the answer has
    === FILE / === PATCH blocks, it is the final answer. A model that ignores the protocol and answers with files
    straight away works exactly as before. Paths go through Workspace.resolve (no escape, protected files are readable
    but never writable). Standard library only.
UA: Так працює Claude: подивився -> змінив -> запустив -> прочитав результат -> повторив, і лише тоді відповідь.
    Не всі безкоштовні моделі вміють виклики інструментів, тож протокол — простий текст і працює з будь-якою моделлю.
    Данте виконує дії в межах робочої теки й повертає результати. Щойно у відповіді є блоки === FILE / === PATCH —
    це остаточна відповідь. Модель, що ігнорує протокол і одразу дає файли, працює як раніше. RUN запускає ЛИШЕ
    команду перевірки задачі; нічого іншого запустити не можна.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

TOOLS_INSTRUCTIONS = (
    "\n\nYOU MAY LOOK BEFORE YOU WRITE. If you need to see more of the project first, answer ONLY with action lines "
    "(at most 4 per answer), no file blocks:\n"
    "ACTION: READ relative/path\nACTION: LIST relative/dir   (use . for the project root)\n"
    "ACTION: GREP regular-expression\nACTION: RUN   (runs the test command and shows the output)\n"
    "You will get the results and can continue. When you are ready, answer with the file blocks only. "
    "Do not guess the contents of a file you have not seen: READ it first."
)

_ACTION = re.compile(r"^\s*ACTION:\s*(READ|LIST|GREP|RUN)\b[ \t]*(.*)$", re.M | re.I)
_FINAL = re.compile(r"^===\s*(FILE|PATCH):", re.M)
TEXT_EXT = (".py", ".rs", ".toml", ".md", ".txt", ".json", ".js", ".ts", ".c", ".h", ".cpp", ".cs", ".go", ".java",
            ".kt", ".yml", ".yaml", ".cfg", ".ini", ".bat", ".cmd", ".ps1", ".html", ".css")
SKIP = {".git", ".dante", "target", "node_modules", "__pycache__", ".venv", "venv", "audit"}


@dataclass
class ToolsTrace:
    actions: list[str] = field(default_factory=list)
    rounds: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


def parse_actions(text: str, limit: int = 4) -> list[tuple[str, str]]:
    """EN: action lines of an answer, unless it already holds file blocks (then it is final).
       UA: рядки дій у відповіді, якщо в ній ще немає блоків файлів (інакше це остаточна відповідь)."""
    if _FINAL.search(text or ""):
        return []
    return [(m.group(1).upper(), m.group(2).strip()) for m in _ACTION.finditer(text or "")][:limit]


def _read(ws, arg: str, max_chars: int) -> str:
    try:
        full = (ws.root / arg.replace("\\", "/")).resolve()
        if ws.root != full and ws.root not in full.parents:
            return f"READ {arg}: path is outside the project"
        if not full.is_file():
            return f"READ {arg}: no such file"
        return f"=== {arg} ===\n" + full.read_text(encoding="utf-8", errors="replace")[:max_chars]
    except OSError as e:
        return f"READ {arg}: {e}"


def _list(ws, arg: str) -> str:
    try:
        base = (ws.root / (arg or ".").replace("\\", "/")).resolve()
        if ws.root != base and ws.root not in base.parents:
            return f"LIST {arg}: path is outside the project"
        if not base.is_dir():
            return f"LIST {arg}: no such folder"
        items = []
        for p in sorted(base.iterdir()):
            if p.name in SKIP:
                continue
            items.append(p.name + ("/" if p.is_dir() else f"  ({p.stat().st_size} B)"))
        return f"LIST {arg or '.'}:\n" + "\n".join(items[:200])
    except OSError as e:
        return f"LIST {arg}: {e}"


def _grep(ws, pattern: str, max_hits: int = 40) -> str:
    try:
        rx = re.compile(pattern)
    except re.error as e:
        return f"GREP {pattern}: bad regular expression ({e})"
    hits = []
    for p in sorted(ws.root.rglob("*")):
        rel = p.relative_to(ws.root)
        if not p.is_file() or set(rel.parts) & SKIP or p.suffix.lower() not in TEXT_EXT:
            continue
        try:
            for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{rel.as_posix()}:{i}: {line.strip()[:200]}")
                    if len(hits) >= max_hits:
                        return f"GREP {pattern}:\n" + "\n".join(hits) + "\n(more hits not shown)"
        except OSError:
            continue
    return f"GREP {pattern}:\n" + ("\n".join(hits) if hits else "(no matches)")


def run_action(kind: str, arg: str, ws, run_check, max_chars: int = 12000) -> str:
    """EN: execute one action and return its text result. Never raises.
       UA: виконати одну дію й повернути результат текстом. Винятків не кидає."""
    try:
        if kind == "READ":
            return _read(ws, arg, max_chars)
        if kind == "LIST":
            return _list(ws, arg)
        if kind == "GREP":
            return _grep(ws, arg)
        if kind == "RUN":
            if run_check is None:
                return "RUN: not available here"
            from dante.verify_guard import condense_output
            r = run_check()
            return f"RUN (exit code {r.exit_code}):\n" + condense_output(r.output, 3000)
    except Exception as e:  # tools must never break a task / інструменти не валять задачу
        return f"{kind} {arg}: error {type(e).__name__}: {e}"
    return f"{kind}: unknown action"


def complete_with_tools(llm, system: str, prompt: str, ws, run_check=None, max_rounds: int = 6,
                        trace: ToolsTrace | None = None, budget_chars: int = 60000):
    """EN: ask the model; while it answers with actions, run them and ask again. Returns the final LLMResponse.
       After max_rounds the model is told to answer with files now.
       UA: спитати модель; поки вона відповідає діями — виконати їх і спитати знову. Повертає остаточну відповідь.
       Після max_rounds модель отримує вказівку відповісти файлами зараз."""
    trace = trace or ToolsTrace()
    convo = prompt
    resp = llm.complete(system, convo)
    for rnd in range(max_rounds):
        trace.prompt_tokens += getattr(resp, "prompt_tokens", 0) or 0
        trace.completion_tokens += getattr(resp, "completion_tokens", 0) or 0
        actions = parse_actions(resp.content)
        if not actions:
            return resp
        trace.rounds += 1
        results = []
        for kind, arg in actions:
            trace.actions.append(f"{kind} {arg}".strip())
            results.append(run_action(kind, arg, ws, run_check))
        convo += ("\n\nYOUR ACTIONS:\n" + "\n".join(f"ACTION: {k} {a}".strip() for k, a in actions) +
                  "\n\nRESULTS:\n" + "\n\n".join(results))
        if len(convo) > budget_chars:      # keep the prompt within limits: drop the oldest results
            convo = prompt + "\n\n[earlier results shortened]\n" + convo[-(budget_chars - len(prompt) - 40):]
        last = rnd == max_rounds - 1
        convo += ("\n\nNow answer with the file blocks only." if last else
                  "\n\nContinue: more ACTION lines, or the final file blocks.")
        resp = llm.complete(system, convo)
    trace.prompt_tokens += getattr(resp, "prompt_tokens", 0) or 0
    trace.completion_tokens += getattr(resp, "completion_tokens", 0) or 0
    return resp
