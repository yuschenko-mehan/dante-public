"""
train.py — the RAILWAY in forced mode: tasks run through relay with ADDITIONAL TRAINS (естафета).
train.py — ЗАЛІЗНИЦЯ у форсованому режимі: задачі йдуть через relay з ДОДАТКОВИМИ ПОТЯГАМИ.

EN: each task = ordered steps. A train = a crew of k tracks (models) picked by the railway (only tracks
    not on cooldown). Inside a train every track is tried in turn; a quota/rate error puts that track on
    cooldown. If the whole crew fails, relay saves the checkpoint and an ADDITIONAL train (fresh crew)
    continues FROM THE STOPPING POINT. Later steps receive the results of earlier ones (tests are written
    against the code already produced). Output = DRAFTS in C:\\DANTE\\projects\\<task>\\ — the live engine is
    never touched; merging stays with the crew+critic+tests path and the author.
UA: задача = кроки по черзі. Потяг = команда з k колій (моделей), яку дає залізниця (лише колії не на
    кулдауні). У потязі колії пробуються по черзі; помилка квоти/ліміту ставить колію на кулдаун. Якщо
    вся команда не впоралась — relay зберігає контрольну точку, і ДОДАТКОВИЙ потяг (свіжа команда) іде
    З МІСЦЯ ЗУПИНКИ. Наступні кроки отримують результати попередніх. Результат — ЧЕРНЕТКИ, живий рушій
    не чіпається.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from dante import railway, relay, voice
from dante.verify_guard import condense_output, guard_test_rewrite
from dante.config import load_settings
from dante.llm import LLMError, OpenAICompatibleLLM, QuotaExhausted as LLMQuota

D = Path(r"C:\DANTE")
OUT = D / "outbox"
PROJ = D / "projects"
BACKLOG = D / "train" / "backlog.json"     # EN: optional extra tasks / UA: необов'язкові додаткові задачі
CREW = 3

SYS_CODE = ("Ти — сильний інженер Python. Пиши чистий робочий код зі стислими двомовними коментарями "
            "EN+UA. Відповідай ЛИШЕ одним блоком коду ```python ... ``` без пояснень.")
# EN: a "spec" step writes acceptance criteria (text, not code) before tests and code. / UA: крок «spec» — критерії.
SYS_SPEC = ("Ти — архітектор. Пишеш стислі перевірні критерії приймання українською: публічний API і приклади "
            "«вхід → вихід». Без коду реалізації. Відповідай лише текстом критеріїв.")


def main_step(task) -> dict:
    """EN: the step that writes the main module: task["main"] if set, else the first step that is neither a spec
       nor a test. Old tasks (code first) work as before.
       UA: крок, що пише головний модуль: task["main"], інакше перший крок, що не критерії і не тест."""
    steps = task.get("steps") or [{}]
    want = task.get("main")
    for st in steps:
        if want and st.get("out") == want:
            return st
    for st in steps:
        if st.get("kind") != "spec" and not str(st.get("out", "")).startswith("test_"):
            return st
    return steps[0]


def _fence(name: str) -> str:
    return "" if name.endswith((".md", ".txt")) else "python"

# EN: generic rules for portable tests (an admin/root ignores permissions; Windows ignores chmod 555 on dirs).
# UA: загальні правила переносних тестів (адмін/root ігнорує права; Windows ігнорує chmod 555 на теках).
PORTABLE_TESTS = ("Правила тестів: не покладайся на права доступу (адмін/root їх ігнорує, Windows ігнорує chmod "
                  "для тек) і на «неіснуючі теки в корені» — їх можна створити. Шлях, який НЕМОЖЛИВО створити на "
                  "будь-якій ОС, — це шлях УСЕРЕДИНІ звичайного файлу: f = tmp_path/'file.txt'; f.write_text('x'); "
                  "bad = f/'sub'/'log.md'. Ніколи не пиши поза tmp_path.")

DEFAULT_TASKS = [
    {
        "id": "historian",
        "goal": "Архіваріус-історик: єдиний журнал рішень і версій.",
        "steps": [
            {"id": "code", "out": "historian.py",
             "user": ("Напиши модуль historian.py. Константа LOG = Path(r'C:\\DANTE\\outbox\\history.md'). "
                      "Функція record(what, why, version='', commit='', log=None) дописує рядок "
                      "'- <YYYY-MM-DD HH:MM> | v<version> <commit> | <what> — <why>' у файл log (або LOG, якщо None), "
                      "створює теку/файл за потреби, ніколи не кидає винятків назовні і повертає True/False. "
                      "Функція last(n=10, log=None) повертає останні n рядків-записів списком.")},
            {"id": "tests", "out": "test_historian.py", "needs": ["code"],
             "user": ("Напиши pytest-тести test_historian.py для наданого модуля historian: record пише рядок "
                      "у тимчасовий файл (tmp_path, параметр log=...), last повертає записи, record не падає на "
                      "поганому шляху. Імпортуй як `import historian`. Реальний C:\\DANTE не чіпай. " + PORTABLE_TESTS)},
        ],
    },
]

TRACE: list[str] = []
STATUS: dict = {}  # EN: task -> green/accepted for the integrator / UA: для інтегратора
USED: dict = {}   # EN: track -> carried steps / UA: колія -> скільки кроків привезла



def _act(text: str) -> None:
    """EN: tell the web monitors what the railway is doing now. / UA: сказати моніторам, чим зайнята залізниця."""
    try:
        (OUT / "activity").mkdir(parents=True, exist_ok=True)
        (OUT / "activity" / "railway.txt").write_text(text[:200], encoding="utf-8")
    except Exception:
        pass


# EN: tiny built-in test runner — used when pytest is not installed on the node (no downloads needed).
#     Supports test_* functions with tmp_path / monkeypatch, and a minimal `pytest` stub (raises/fixture/mark).
# UA: вбудований міні-прогонщик тестів — коли pytest нема на вузлі (без завантажень).
MINI_RUNNER = r"""
import sys, os, types, inspect, tempfile, traceback, pathlib, importlib, importlib.util
folder = sys.argv[1]; sys.path.insert(0, folder); sys.path.append(r"C:\DANTE\dante"); os.chdir(folder)
try:
    import pytest
except ImportError:
    pt = types.ModuleType("pytest")
    class _R:
        def __init__(s, exc, *a, **k): s.exc = exc
        def __enter__(s): return s
        def __exit__(s, t, v, tb):
            if t is None: raise AssertionError("DID NOT RAISE")
            return issubclass(t, s.exc)
    pt.raises = _R
    pt.fixture = lambda *a, **k: (a[0] if a and callable(a[0]) else (lambda f: f))
    class _Mark:
        def __getattr__(s, n): return lambda *a, **k: (a[0] if a and callable(a[0]) and not k else (lambda f: f))
    pt.mark = _Mark(); pt.approx = lambda x, *a, **k: x
    sys.modules["pytest"] = pt
class MP:
    def __init__(s): s.saved = []
    def setattr(s, obj, name, val=None, raising=True):
        if isinstance(obj, str):
            mod, attr = obj.rsplit(".", 1); val = name; name = attr; obj = importlib.import_module(mod)
        s.saved.append((obj, name, getattr(obj, name, None))); setattr(obj, name, val)
    def setenv(s, k, v): s.saved.append(("env", k, os.environ.get(k))); os.environ[k] = str(v)
    def delenv(s, k, raising=True): s.saved.append(("env", k, os.environ.get(k))); os.environ.pop(k, None)
    def chdir(s, p): os.chdir(p)
    def undo(s):
        for o, n, v in reversed(s.saved):
            if o == "env":
                if v is None: os.environ.pop(n, None)
                else: os.environ[n] = v
            else: setattr(o, n, v)
ok = fail = 0; errs = []
for f in sorted(pathlib.Path(folder).glob("test_*.py")):
    spec = importlib.util.spec_from_file_location(f.stem, f); m = importlib.util.module_from_spec(spec)
    try: spec.loader.exec_module(m)
    except Exception as e: fail += 1; errs.append(f"{f.name}: import {e!r}"[:220]); continue
    for n, fn in list(vars(m).items()):
        if n.startswith("test_") and callable(fn):
            mp = MP(); kw = {}
            for p in inspect.signature(fn).parameters:
                kw[p] = pathlib.Path(tempfile.mkdtemp()) if p == "tmp_path" else (mp if p == "monkeypatch" else (tempfile.mkdtemp() if p == "tmpdir" else None))
            try: fn(**kw); ok += 1
            except Exception: fail += 1; errs.append(n + ": " + traceback.format_exc().strip().splitlines()[-1][:200])
            finally: mp.undo()
print(f"passed={ok} failed={fail}")
for e in errs[:6]: print("ERR", e)
sys.exit(0 if fail == 0 and ok > 0 else 1)
"""


# EN: fenced blocks with any language tag (```python, ```Python3, ```kotlin, ```rust, ``` ...); the fence lines
#     themselves never reach the file (the PC check on 2026-12-22 found ``` wrappers saved inside files).
# UA: блоки в огорожі з будь-якою позначкою мови; самі рядки ``` ніколи не потрапляють у файл (перевірка на ПК
#     22.12.2026 знайшла обгортки ``` усередині збережених файлів).
_FENCE_BLOCK = re.compile(r"^[ \t]*```[ \t]*([\w.+#-]*)[^\n]*\n(.*?)^[ \t]*```[ \t]*$", re.S | re.M)
_LANGS = {".py": {"python", "py", "python3"}, ".rs": {"rust", "rs"}, ".kt": {"kotlin", "kt"},
          ".md": {"markdown", "md", ""}, ".txt": {"text", "txt", ""}, ".toml": {"toml"}, ".json": {"json"},
          ".js": {"javascript", "js"}, ".ts": {"typescript", "ts"}}


def _code_from_answer(text: str, out: str = "") -> tuple[str, str]:
    """EN: (code, problem). problem is "" when fine, else why the answer is unusable (e.g. cut off mid-block).
       UA: (код, проблема). problem порожня, якщо все гаразд, інакше чому відповідь непридатна (напр. обірвана)."""
    t = (text or "").replace("\r\n", "\n")
    blocks = _FENCE_BLOCK.findall(t)
    if blocks:
        want = _LANGS.get(Path(out).suffix.lower(), set())
        pick = [b for lang, b in blocks if lang.lower() in want] or [b for _, b in blocks]
        code = max(pick, key=len)
    else:
        lines = t.strip().splitlines()
        if lines and lines[0].lstrip().startswith("```"):
            return "", "відповідь обірвана: блок коду не закрито"
        code = t
    lines = code.strip("\n").splitlines()
    while lines and lines[0].strip().startswith("```"):     # EN: stray fence lines / UA: зайві рядки огорожі
        lines.pop(0)
    while lines and lines[-1].strip().startswith("```"):
        lines.pop()
    return "\n".join(lines).strip() + "\n", ""


def _extract_code(text: str, out: str = "") -> str:
    return _code_from_answer(text, out)[0]


def _looks_like_code(code: str, out: str) -> bool:
    """EN: Python must have def/import/class; other languages (Rust, Kotlin, ...) only a sane length.
       UA: у Python має бути def/import/class; інші мови (Rust, Kotlin, ...) — лише розумна довжина."""
    if len(code) < 40:
        return False
    if Path(out).suffix.lower() in ("", ".py"):
        return any(k in code for k in ("def ", "import", "class "))
    return True


# EN: an engine file longer than this cannot be rewritten whole within the answer limit (max_tokens=3000),
#     so the model gets the WHOLE file (up to SRC_VIEW_MAX) and answers with SEARCH/REPLACE hunks only.
#     Before 2026-12-22 the model saw only the first 24 000 characters and rewrote the file from them.
# UA: файл рушія, довший за це, не переписати цілком у межах відповіді (max_tokens=3000), тож модель бачить
#     УВЕСЬ файл (до SRC_VIEW_MAX) і відповідає лише шматками SEARCH/REPLACE. До 22.12.2026 модель бачила
#     лише перші 24 000 символів і переписувала файл з них.
SRC_WHOLE_MAX = 9000
SRC_VIEW_MAX = 160000
PATCH_NOTE = ("\n\nФайл великий, тому НЕ переписуй його цілком. Відповідай ЛИШЕ шматками зміни у форматі:\n"
              "<<<<<<< SEARCH\n(рядки, скопійовані з файлу ДОСЛІВНО, що зустрічаються рівно один раз)\n=======\n"
              "(нові рядки)\n>>>>>>> REPLACE\nСкільки завгодно шматків, без пояснень і без ```.")


def _src_view(text: str) -> str:
    if len(text) <= SRC_VIEW_MAX:
        return text
    half = SRC_VIEW_MAX // 2
    return (text[:half] + "\n# ... [середину не показано через розмір; її не редагуй] ...\n" + text[-half:])


def _apply_patch_answer(src_text: str, answer: str, name: str) -> tuple[str, str]:
    """EN: (new full text, problem). UA: (новий повний текст, проблема)."""
    from dante import edits
    body = (answer or "").replace("\r\n", "\n")
    body = "\n".join(l for l in body.splitlines() if not l.strip().startswith("```")) + "\n"
    try:
        hunks = edits.parse_hunks(body)
        new = edits.apply_hunks(src_text, hunks, name)
    except ValueError as e:
        return "", f"латка не лягла: {str(e)[:120]}"
    if new == src_text:
        return "", "латка нічого не змінила"
    return new, ""


def _provider(s, name):
    return next((p for p in s.providers if p.name == name), None)


def _is_local(p) -> bool:
    return bool(p) and p.base_url.startswith(("http://127.0.0.1", "http://localhost"))


def tracks(s) -> list[str]:
    """EN: all free tracks with a key, cloud first (stronger), local last (always-on fallback).
       UA: усі безкоштовні колії з ключем: хмара першою (сильніша), локальні — останні (запас)."""
    names = [p.name for p in s.active_providers() if not getattr(p, "paid", False)]
    names.sort(key=lambda n: 1 if _is_local(_provider(s, n)) else 0)
    return names


def make_worker(s, task):
    steps = {st["id"]: st for st in task["steps"]}
    folder = PROJ / task["id"]

    def worker(step_id, crew):
        st = steps[step_id]
        # EN: rotate the crew per step so ALL AIs carry code, not only the first track.
        # UA: обертаємо команду на кожному кроці, щоб код возили ВСІ ШІ, а не лише перша колія.
        idx = list(steps).index(step_id) if step_id in steps else 0
        crew = list(crew)[idx % max(1, len(crew)):] + list(crew)[:idx % max(1, len(crew))]
        user = st["user"]
        src = task.get("src")                                # EN: engine file to fix / UA: файл рушія для виправлення
        src_text, patch_mode = "", False
        if src and Path(src).exists() and step_id == main_step(task).get("id"):
            src_text = Path(src).read_text(encoding="utf-8", errors="ignore")
            patch_mode = len(src_text) > SRC_WHOLE_MAX
            user += (f"\n\nПоточний {Path(src).name} ({len(src_text)} символів; виправ САМЕ його, збережи публічний "
                     f"API):\n```{_fence(Path(src).name)}\n{_src_view(src_text) if patch_mode else src_text}\n```")
            if patch_mode:
                user += PATCH_NOTE
        for dep in st.get("needs", []):                      # EN: pick up previous results / UA: підхопити попереднє
            f = folder / steps[dep]["out"]
            if f.exists():
                user += (f"\n\nВже готовий {f.name} (працюй саме з ним):\n```{_fence(f.name)}\n"
                         f"{f.read_text(encoding='utf-8')}\n```")
        for name in crew:                                    # EN: tracks of this train / UA: колії цього потяга
            p = _provider(s, name)
            if not p:
                continue
            _act(f"{task['id']}/{step_id}: потяг [{', '.join(crew)}] — колія {name}")
            try:
                r = OpenAICompatibleLLM(p, s).complete(SYS_SPEC if st.get("kind") == "spec" else SYS_CODE, user,
                                                       max_tokens=3000, timeout_s=180, retries=1)
            except LLMQuota as e:
                railway.mark_exhausted(name)
                TRACE.append(f"  ⛔ {task['id']}/{step_id} @ {name}: квота вичерпана — колію на кулдаун")
                continue
            except LLMError as e:
                if relay.is_quota_error(e):
                    railway.mark_exhausted(name)
                low = str(e).lower()
                if "per-day" in low or "per day" in low:
                    # EN: daily cap of the whole service -> rest ALL its tracks until 00:05 UTC.
                    # UA: денний ліміт усього сервісу -> усі його колії відпочивають до 00:05 UTC.
                    reset = (time.time() // 86400 + 1) * 86400 + 300
                    for q in s.providers:
                        if q.base_url.rstrip("/") == p.base_url.rstrip("/"):
                            railway.mark_exhausted(q.name, cooldown_s=int(reset - time.time()))
                TRACE.append(f"  ✗ {task['id']}/{step_id} @ {name}: {str(e)[:110]}")
                continue
            except Exception as e:
                TRACE.append(f"  ✗ {task['id']}/{step_id} @ {name}: {type(e).__name__}: {str(e)[:90]}")
                continue
            if st.get("kind") == "spec":                      # EN: criteria are text / UA: критерії — текст
                code = (r.content or "").strip() + "\n"
                if code.lstrip().startswith("```"):           # EN: a wrapped spec / UA: критерії в огорожі
                    code = _extract_code(code, "spec.md")
                if len(code) < 80:
                    TRACE.append(f"  ✗ {task['id']}/{step_id} @ {name}: критерії надто короткі")
                    continue
            elif patch_mode:
                code, problem = _apply_patch_answer(src_text, r.content, Path(src).name)
                if problem:
                    TRACE.append(f"  ✗ {task['id']}/{step_id} @ {name}: {problem}")
                    continue
            else:
                code, problem = _code_from_answer(r.content, st["out"])
                if problem:
                    TRACE.append(f"  ✗ {task['id']}/{step_id} @ {name}: {problem}")
                    continue
            if st.get("kind") != "spec" and not _looks_like_code(code, st["out"]):
                TRACE.append(f"  ✗ {task['id']}/{step_id} @ {name}: відповідь — не код")
                continue
            folder.mkdir(parents=True, exist_ok=True)
            (folder / st["out"]).write_text(code, encoding="utf-8")
            TRACE.append(f"  ✅ {task['id']}/{step_id} @ {name}: {len(code)} байт, {r.latency_s}s")
            USED[name] = USED.get(name, 0) + 1
            return {"track": name, "bytes": len(code), "file": st["out"]}
        TRACE.append(f"  ↪ {task['id']}/{step_id}: потяг [{', '.join(crew)}] не впорався — естафета далі")
        raise relay.QuotaExhausted()                         # EN: additional train / UA: додатковий потяг
    return worker


def verify(task):
    """EN: run the drafted tests: pytest if present, otherwise the built-in mini runner.
       UA: прогнати тести чернетки: pytest, а якщо його нема — вбудований міні-прогонщик.
       Returns (green, summary, details)."""
    folder = PROJ / task["id"]
    if not list(folder.glob("test_*.py")):
        return False, "тестів ще немає", ""
    try:
        import os as _os
        env = dict(_os.environ, PYTHONPATH=str(folder) + _os.pathsep + r"C:\DANTE\dante")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"],
                           cwd=str(folder), capture_output=True, text=True, timeout=180, env=env)
        out = (r.stdout or "") + (r.stderr or "")
        if "No module named pytest" not in out:
            last = out.strip().splitlines()[-1:] or ["(нема виводу)"]
            return r.returncode == 0, "pytest: " + last[0][:160], out[-1500:]
        r = subprocess.run([sys.executable, "-c", MINI_RUNNER, str(folder)],
                           cwd=str(folder), capture_output=True, text=True, timeout=180)
        out = (r.stdout or "") + (r.stderr or "")
        first = (out.strip().splitlines() or ["(нема виводу)"])[0]
        return r.returncode == 0, "міні-прогонщик: " + first[:160], out[-1500:]
    except Exception as e:
        return False, f"не вдалося прогнати: {e}", ""


def critic_gate(s, free, task, built_by):
    """EN: the CRITIC panel (3 judges from OTHER tracks than the builder) reviews green code.
       UA: панель КРИТИКІВ (3 судді з ІНШИХ колій, ніж будівник) оцінює зелений код."""
    from dante import critic_panel
    folder = PROJ / task["id"]
    # EN: judge the main module, not the first step: for Kermanych tasks steps[0] is the spec (spec_<id>.md),
    #     and the critics used to score the criteria instead of the code (found 2026-12-20).
    # UA: судимо головний модуль, а не перший крок: у задачах Керманича steps[0] — це критерії (spec_<id>.md),
    #     і Критик оцінював критерії замість коду (знайдено 20.12.2026).
    main_out = folder / main_step(task).get("out", "")
    code = main_out.read_text(encoding="utf-8") if main_out.is_file() else ""
    llms, names = [], []
    for n in railway.open_tracks([t for t in free if t not in built_by], k=len(free)):
        try:
            llms.append(OpenAICompatibleLLM(_provider(s, n), s)); names.append(n)
        except Exception:
            continue
        if len(llms) >= 6:      # EN: spare judges in case some answer unreadably / UA: запасні судді
            break
    _act(f"{task['id']}: критики [{', '.join(names)}] судять код")
    try:
        (OUT / "activity").mkdir(parents=True, exist_ok=True)
        (OUT / "activity" / "critic.txt").write_text(f"судить {task['id']}: [{', '.join(names)}]", encoding="utf-8")
    except Exception:
        pass
    from dante.config import critic_pass_mark
    # EN: the author's mark (10 of 10 since 2026-12-20) / UA: поріг автора (10 з 10 з 20.12.2026)
    v = critic_panel.review(task.get("goal", task["id"]), code, llms, threshold=critic_pass_mark(s), k=3)
    v["judges"] = names
    try:
        (OUT / "activity" / "critic.txt").write_text(
            f"{task['id']}: бали {v['scores']} → {'прийнято' if v['passed'] else 'на доробку'}", encoding="utf-8")
    except Exception:
        pass
    return v


def load_tasks():
    tasks = list(DEFAULT_TASKS)
    try:
        if BACKLOG.exists():
            tasks += json.loads(BACKLOG.read_text(encoding="utf-8"))
    except Exception as e:
        TRACE.append(f"backlog.json не прочитано: {e}")
    return tasks


LOCK = OUT / "train.lock"
# EN: forced mode: DANTE_TRAIN_SHARD="i/n" runs only every n-th task (offset i) with its own lock, so n trains
#     run in parallel on different tasks and different parts of the fleet. Empty -> one train for all tasks.
# UA: форсований режим: DANTE_TRAIN_SHARD="i/n" — лише кожна n-та задача (зсув i) зі своїм замком, тож n потягів
#     ідуть паралельно на різних задачах і різних частинах парку. Порожньо — один потяг на всі задачі.
_SH = os.environ.get("DANTE_TRAIN_SHARD", "").strip()
try:
    SHARD_I, SHARD_N = (int(x) for x in _SH.split("/")) if _SH else (0, 1)
    if not (SHARD_N >= 1 and 0 <= SHARD_I < SHARD_N):
        SHARD_I, SHARD_N = 0, 1
except Exception:
    SHARD_I, SHARD_N = 0, 1
if SHARD_N > 1:
    LOCK = LOCK.with_name(f"{LOCK.stem}-shard{SHARD_I}of{SHARD_N}{LOCK.suffix}")



def _pid_alive(pid: int) -> bool:
    """EN: True if a process with this pid runs (Windows: OpenProcess, never kills). UA: чи живий процес."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259          # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _lock_alive(p, max_age: float) -> bool:
    """EN: lock is valid if fresh AND its pid is alive (old locks without pid: age only, 40 min).
    UA: замок дійсний, якщо свіжий І його процес живий (старі без pid — лише за віком, 40 хв)."""
    try:
        if not p.exists():
            return False
        age = time.time() - p.stat().st_mtime
        parts = p.read_text(encoding="utf-8").split()
        if len(parts) >= 3 and parts[2].isdigit():
            return age < max_age and _pid_alive(int(parts[2]))
        return age < 2400
    except Exception:
        return False


def main() -> int:
    # EN: one train at a time (the schedule may fire while a long run is still going).
    # UA: лише один потяг одночасно (розклад може спрацювати, поки довгий рейс ще йде).
    try:
        # EN: a lock counts only while its owner process is alive (a pult restart left stale locks -> trains
        #     skipped for hours on 16.12). UA: замок дійсний, лише поки живий його процес (після перезапуску
        #     пульта 16.12 старі замки годинами блокували потяги).
        if _lock_alive(LOCK, 7800):
            print("train already running — skip")
            return 0
        # EN: while forced shards run, the plain scheduled train waits (no two trains on one task).
        # UA: поки йдуть форсовані потяги-шарди, звичайний потяг за розкладом чекає (не два потяги на задачу).
        if SHARD_N == 1 and any(_lock_alive(p, 7800) for p in OUT.glob(f"{LOCK.stem}-shard*")):
            print("forced shards running — skip")
            return 0
        if SHARD_N > 1 and _lock_alive(OUT / "train.lock", 7800):
            print("scheduled train running — skip")
            return 0
        OUT.mkdir(parents=True, exist_ok=True)
        LOCK.write_text(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {os.getpid()}", encoding="utf-8")
    except Exception:
        pass
    try:
        return _run()
    finally:
        try:
            LOCK.unlink()
        except Exception:
            pass


def _run() -> int:
    s = load_settings()
    free = tracks(s)
    rep = [f"# Залізниця — форсований режим — {time.strftime('%Y-%m-%d %H:%M')}", "",
           f"Колії ({len(free)}): {', '.join(free) or '—'}", ""]
    cloud = [n for n in free if not _is_local(_provider(s, n))]
    local = [n for n in free if n not in cloud]
    tasks_run = load_tasks()
    for ti, task in enumerate(tasks_run):
        if ti % SHARD_N != SHARD_I:
            continue
        TRACE.clear()
        # EN: each task starts its trains on a different part of the cloud fleet (fair load).
        # UA: кожна задача стартує з іншої частини хмарного парку (рівномірне навантаження).
        sh = ((ti + SHARD_I * 3) * CREW) % max(1, len(cloud))
        free = cloud[sh:] + cloud[:sh] + local
        _act(f"{task['id']}: рушає потяг")
        cp = relay.run_relay(task["id"], [st["id"] for st in task["steps"]],
                             make_worker(s, task), free, k=CREW)
        green, summary, details = verify(task) if cp.get("status") == "done" else (False, "очікує кроків", "")
        # EN: red tests -> repair step goes to the NEXT train with code + tests + the error (max 2 rounds).
        # UA: червоні тести -> крок ремонту везе НАСТУПНИЙ потяг: код + тести + помилка (до 2 кіл).
        main_out = main_step(task)["out"]
        main_id = main_step(task)["id"]
        test_steps = [st for st in task["steps"] if st["out"].startswith("test_")]
        test_ids = [st["id"] for st in test_steps]
        test_out = test_steps[0]["out"] if test_steps else ""
        # EN: continue numbering from repairs already done (resume from the stopping point).
        # UA: нумерація ремонтів — від уже зроблених (продовження з місця зупинки).
        done_fix = [k for k in (relay.load(task["id"]) or {}).get("done", {}) if k.startswith("fix")]
        # EN: unfinished work is retried by ANOTHER implementation variant: every 6 failed repairs -> a fresh
        #     design (new code + new tests) by the next train, up to 3 variants. Nothing is abandoned.
        # UA: невиконана робота йде ЗАНОВО іншим варіантом: кожні 6 невдалих ремонтів -> новий задум
        #     (новий код + нові тести) наступним потягом, до 3 варіантів. Нічого не кидаємо.
        done_all = (relay.load(task["id"]) or {}).get("done", {})
        if (not green and cp.get("status") == "done" and done_fix and len(done_fix) % 6 == 0
                and len(done_fix) // 6 + 1 <= 3 and f"v{len(done_fix) // 6 + 1}code" not in done_all):
            vn = len(done_fix) // 6 + 1
            base = main_step(task)
            tst = [st for st in task["steps"] if st["out"].startswith("test_")][:1]
            task["steps"].append({"id": f"v{vn}code", "out": base["out"], "user": (
                base["user"] + f"\n\nУВАГА: попередній варіант не пройшов тести за {len(done_fix)} ремонтів. "
                f"Спроектуй ІНШИЙ варіант реалізації (варіант {vn}): простіший і надійніший, той самий публічний API. "
                f"Останні помилки:\n{condense_output(details, 800)}")})
            if tst:
                task["steps"].append({"id": f"v{vn}tests", "out": tst[0]["out"], "needs": [f"v{vn}code"],
                                      "user": tst[0]["user"] + " Пиши тести під НОВИЙ варіант модуля, що поданий нижче."})
            _act(f"{task['id']}: варіант {vn} — новий задум, везе наступний потяг")
            TRACE.append(f"  🔁 {task['id']}: {len(done_fix)} ремонтів не допомогли — варіант реалізації {vn}")
            cp = relay.run_relay(task["id"], [st["id"] for st in task["steps"]], make_worker(s, task), free, k=CREW)
            green, summary, details = verify(task)
        for rnd in (1, 2):
            if green or cp.get("status") != "done" or not test_ids:
                break
            k = len(done_fix) + rnd
            fid = f"fix{k}"
            fix_tests = (k % 2 == 0)        # EN: odd -> module, even -> tests / UA: непарне — модуль, парне — тест
            target = test_out if fix_tests else main_out
            if fix_tests:
                ask = (f"Модуль {main_out} уже виправляли, а тест досі падає — схоже, хибний сам ТЕСТ "
                       f"(неправильне очікування або залежність від ОС чи прав доступу). Виправ {test_out}: тести "
                       f"мають надійно перевіряти задум і на Windows, і на Linux, і не чіпати реальні теки поза "
                       f"tmp_path. {PORTABLE_TESTS} Поверни ПОВНИЙ {test_out}.")
            else:
                ask = (f"Виправ модуль {main_out} так, щоб тести пройшли, не ламаючи задуму. "
                       f"Поверни ПОВНИЙ виправлений {main_out}.")
            task["steps"].append({"id": fid, "out": target, "needs": [main_id] + test_ids,
                                  "user": f"Тести падають. Вивід прогону:\n{condense_output(details, 1200)}\n\n{ask}"})
            old_test = ""
            if fix_tests:                     # EN: snapshot to guard the rewrite / UA: знімок, щоб захистити тест
                try:
                    old_test = (PROJ / task["id"] / test_out).read_text(encoding="utf-8")
                except OSError:
                    old_test = ""
            _act(f"{task['id']}: ремонт {k} ({'тест' if fix_tests else 'модуль'}) — везе наступний потяг")
            cp = relay.run_relay(task["id"], [st["id"] for st in task["steps"]],
                                 make_worker(s, task), free, k=CREW)
            if fix_tests and old_test:
                # EN: a repaired test may not lose checks (no "green by deleting asserts").
                # UA: відремонтований тест не може втратити перевірки (не «зелено, бо видалили assert»).
                tf = PROJ / task["id"] / test_out
                try:
                    ok, why = guard_test_rewrite(old_test, tf.read_text(encoding="utf-8"))
                except OSError:
                    ok, why = True, "файлу тесту немає"
                if not ok:
                    tf.write_text(old_test, encoding="utf-8")
                    TRACE.append(f"  🛡 {task['id']}/{fid}: переписаний тест відхилено ({why}) — старий тест повернуто")
            green, summary, details = verify(task)
        # EN: CRITIC gate after green tests; if the panel doesn't accept -> next train improves by its notes.
        # UA: гейт КРИТИКА після зелених тестів; не прийняв -> наступний потяг доробляє за зауваженнями.
        crit_line = "критик: не запускався (тести не зелені)"
        accepted = False
        if green:
            done = (relay.load(task["id"]) or {}).get("done", {})
            built_by = {v.get("track") for v in done.values() if isinstance(v, dict) and v.get("track")}
            v = critic_gate(s, free, task, built_by)
            crit_line = (f"критик [{', '.join(v['judges']) or '—'}]: бали {v['scores']}"
                         f"{' (нерозпізнаних: ' + str(v.get('unreadable')) + ')' if v.get('unreadable') else ''}, медіана {v['median']} → "
                         f"{'ПРИЙНЯТО ✅' if v['passed'] else 'на доробку ⚠️'}")
            accepted = bool(v["passed"])
            if not v["passed"] and v["scores"]:
                k = len([d for d in done if d.startswith("crit")]) + 1
                notes = "; ".join(v["issues"][:8]) or "низька оцінка без деталей"
                task["steps"].append({"id": f"crit{k}", "out": main_out, "needs": [main_id] + test_ids,
                                      "user": (f"Критики оцінили модуль {v['scores']} і зауважили: {notes}. Покращ "
                                               f"{main_out} за цими зауваженнями; тести мають лишитися зеленими. "
                                               f"Поверни ПОВНИЙ {main_out}.")})
                _act(f"{task['id']}: доробка за критиком — везе наступний потяг")
                cp = relay.run_relay(task["id"], [st["id"] for st in task["steps"]],
                                     make_worker(s, task), free, k=CREW)
                green, summary, details = verify(task)
                crit_line += f" · після доробки тести {'зелені' if green else 'червоні'}"
        STATUS[task["id"]] = {"green": bool(green), "accepted": bool(accepted and green),
                              "when": time.strftime("%Y-%m-%d %H:%M"), "summary": summary[:160]}
        rep.append(f"## {task['id']} — {task.get('goal', '')}")
        rep.append(f"Стан: **{cp.get('status')}** · потягів (етапів): {cp.get('leg')} · "
                   f"зроблено {len([k for k in cp.get('done', {}) if not k.startswith('_')])}/{len(task['steps'])}")
        rep += TRACE or ["  (усі кроки вже були зроблені раніше — продовжувати нічого)"]
        if cp.get("pending"):
            rep.append(f"  ⏳ лишилось: {', '.join(cp['pending'])} — підхопить наступний потяг після кулдауну")
        rep.append(f"Тести чернетки: {'ЗЕЛЕНІ ✅' if green else 'ЧЕРВОНІ ❌'} {summary}")
        rep.append(f"Критик: {crit_line}")
        if not green and details:
            rep.append("```\n" + details[-700:] + "\n```")
        rep.append(f"Чернетки: C:\\DANTE\\projects\\{task['id']}\\")
        rep.append("")
        _act(f"{task['id']}: {cp.get('status')}, тести {'зелені' if green else 'червоні'}")
    # EN: 1-3 human sentences on top, conclusion first. / UA: 1-3 людські речення вгорі, висновок першим.
    if STATUS:
        rep[1:1] = [voice.summarize_train_status(STATUS, {t["id"]: t.get("goal", t["id"])[:60] for t in tasks_run}), ""]
    rep.append("## Які ШІ возили код у цьому рейсі")
    rep.append(", ".join(f"{k}: {v}" for k, v in sorted(USED.items(), key=lambda x: -x[1])) or "— (нових кроків не було)")
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        old = json.loads((OUT / "train-status.json").read_text(encoding="utf-8"))
    except Exception:
        old = {}
    old.update(STATUS)
    (OUT / "train-status.json").write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "train-report.md").write_text("\n".join(rep), encoding="utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("\n".join(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
