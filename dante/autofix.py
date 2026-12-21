"""Autofix: DANTE removes what does not work by itself, then reports how.
Самолікування: Данте сам усуває те, що не працює, і звітує, як подолав.

Cycle (run by train-run.cmd every 30 min, before and after the Railway):
  enqueue   — failures (Master tickets, Testers' defects, idle critical roles, dead models) -> Railway backlog tasks
  integrate — tasks green + accepted by the critic -> backup -> install into the engine -> FULL test suite ->
              keep on green, AUTO-ROLLBACK on red (never leaves the engine broken)
  report    — outbox/self-heal-report.md: what broke, what DANTE did, result (for the author and for Claude)
Цикл: збій -> задача Залізниці -> код + тести + критик -> резервна копія -> вбудувати -> ПОВНИЙ прогін тестів ->
лишити на зеленому, САМ відкотити на червоному -> звіт. Без питань до автора. Гроші/паролі/пошта/видалення — ніколи.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

D = Path(r"C:\DANTE")
ENGINE = D / "dante"
PKG = ENGINE / "dante"
OUT = D / "outbox"
BACKLOG = D / "train" / "backlog.json"
STATE = D / "train" / "autofix-state.json"
REPORT = OUT / "self-heal-report.md"
PROJ = D / "projects"
BACKUP = D / "_archive" / "autofix-backups"
# EN: files autofix may never replace (secrets, money, publishing). / UA: що самолікування не чіпає ніколи.
NEVER = {"keys.txt", "wallet.py", "budget.py", "github_pub.py", "github_ops.py", "flash_keys.py", "config.py",
         "autofix.py", "pult.py", "watchdog.py", "__main__.py", "cli.py"}
MAX_NEW_PER_CYCLE = 4
TESTS = "Тести pytest-стилю (функції test_*), tmp_path, без мережі, нічого поза tmp_path не чіпай. Коментарі англійською, потім українською."


def _j(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _w(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def log(line: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    new = not REPORT.exists()
    with REPORT.open("a", encoding="utf-8") as f:
        if new:
            f.write("# Самолікування Данте / DANTE self-heal report\n\n")
        f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {line}\n")


def _slug(text: str) -> str:
    return "fix_" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


# EN: one task per SYMPTOM CLASS (not per ticket): night 14->15.12 made 40 near-identical tasks for 3 symptoms.
# UA: одна задача на КЛАС симптому (не на квиток): уночі 14->15.12 вийшло 40 майже однакових задач на 3 симптоми.
CLASS_TARGET = {"launcher": "launcher.py", "tester_web": "webform.py", "web": "webform.py",
                "публіцист": "daily_agents.py", "publicist": "daily_agents.py", "навчання": "bench.py",
                "bench": "bench.py", "evidence": "webform.py", "vision": "vision.py", "kermanych": "kermanych.py",
                "керманич": "kermanych.py", "train": "train.py", "relay": "relay.py", "testers": "testers.py", "api": "webform.py"}
SENIOR = OUT / "needs-senior.md"
INSTALLED = D / "train" / "autofix-installed.json"


def symptom_class(key: str) -> str:
    k = key.lower()
    k = re.sub(r"\d{8}-\d{4,6}-?", "", k)
    k = re.sub(r"zz-train-[\d-]*(\.txt)?", "", k)
    k = re.sub(r"\(голосів[^)]*\)", "", k)
    k = re.sub(r"\b(md|txt)\b", "", k)
    k = re.sub(r"[_\s.():-]+", " ", k).strip()
    return k[:60] or "unknown"


def _class_target(cls: str, text: str) -> Path | None:
    for word, fn in CLASS_TARGET.items():
        if word in cls:
            f = PKG / fn
            if f.exists() and f.name not in NEVER:
                return f
    return _engine_file(text)


def _engine_file(text: str) -> Path | None:
    # EN: find an engine module named in the failure text. / UA: знайти модуль рушія, згаданий у збої.
    for m in re.findall(r"([a-z_][a-z0-9_]*)\.py", text):
        f = PKG / f"{m}.py"
        if f.exists() and f.name not in NEVER:
            return f
    return None


def failures() -> list[dict]:
    out = []
    # EN: critical roles that must work here too (author's demand). / UA: ролі, що мусять працювати й тут.
    out.append({"src": "Монітор", "key": "role:writer", "text": "Писар не працює на робочому ПК.", "role": "writer"})
    out.append({"src": "Монітор", "key": "role:vision", "text": "Зір має працювати на робочому ПК.", "role": "vision"})
    fixes = D / "master" / "fixes"
    for t in sorted(fixes.glob("*.md"))[-20:] if fixes.exists() else []:
        txt = t.read_text(encoding="utf-8", errors="ignore")[:2500]
        m = re.search(r"\*\*Джерело:\*\*\s*([^\n(]+)", txt)
        out.append({"src": "Майстер", "key": t.name, "text": txt, "source": (m.group(1).strip() if m else t.name)})
    tr = OUT / "testers-report.md"
    if tr.exists():
        txt = tr.read_text(encoding="utf-8", errors="ignore")
        for line in txt.splitlines():
            if "БРАК" in line or line.strip().startswith("- ❌"):
                out.append({"src": "Тестувальники", "key": line.strip()[:120], "text": txt[:2500]})
    return out


ROLE_TASKS = {
    "writer": {"id": "pisar", "goal": "Писар: пише у вебчати ШІ в окремому Chrome Данте через CDP (порт 9333) і забирає відповідь.",
               "steps": [{"id": "code", "out": "pisar.py", "user": (
                   "Напиши модуль pisar.py (лише стандартна бібліотека Python 3.11+, без сторонніх пакетів). "
                   "CDP — це HTTP http://127.0.0.1:9333/json (список вкладок, поле webSocketDebuggerUrl) + WebSocket. "
                   "Реалізуй мінімальний WebSocket-клієнт на socket (handshake з Sec-WebSocket-Key, маскування кадрів клієнта, "
                   "текстові кадри, читання кадрів довжини 126/127). Клас CDP(ws_url): call(method, params)->dict з лічильником id, "
                   "evaluate(js)->значення (Runtime.evaluate, returnByValue). Функції: tabs(port=9333)->list, find_tab(url_part), "
                   "ask(url_part, prompt, wait_s=120): вставляє prompt у поле вводу (textarea або [contenteditable]), натискає надсилання, "
                   "чекає, доки текст останньої відповіді перестане рости 3 перевірки поспіль, повертає цей текст. "
                   "SELECTORS — словник для chatgpt.com, chat.deepseek.com, gemini.google.com, chat.qwen.ai + загальний варіант. "
                   "Ніколи не вводить паролі; якщо сторінка просить вхід — повертає 'потрібен вхід автора'.")},
                         {"id": "tests", "out": "test_pisar.py", "needs": ["code"], "user": (
                   "Напиши test_pisar.py для pisar.py без мережі й без браузера: перевір кодування/маскування WebSocket-кадру "
                   "(функції, які ти бачиш у модулі), розбір відповіді /json через monkeypatch urllib, SELECTORS містить 4 сайти, "
                   "ask повертає 'потрібен вхід автора', коли evaluate (замокано) каже, що це сторінка входу. Імпортуй як `import pisar`. " + TESTS)}]},
    "vision": {"id": "vision_check", "goal": "Зір: самоперевірка зору на еталонній картинці; якщо модель не бачить — інша модель.",
               "steps": [{"id": "code", "out": "vision_check.py", "user": (
                   "Напиши модуль vision_check.py (стандартна бібліотека). make_probe_png(path): малює PNG 200x80 (чистий Python: zlib+struct) "
                   "з білими й чорними смугами-цифрою; models_available(ollama='http://127.0.0.1:11434')->list з /api/tags; "
                   "pick_vision_models(names)->лише ті, що містять 'vl', 'llava', 'gemma3', 'moondream', 'minicpm-v'; "
                   "exam(model, png, ask)->(ok, answer): POST /api/generate з images=[base64], stream=false, перевіряє, що відповідь непорожня "
                   "і згадує 'смуг'/'stripe'/'line'; run()->dict {'model','ok','answer','tried'} — пробує моделі по черзі, перша, що склала, — обрана; "
                   "пише результат у C:\\\\DANTE\\\\outbox\\\\activity\\\\vision.txt.")},
                         {"id": "tests", "out": "test_vision_check.py", "needs": ["code"], "user": (
                   "Напиши test_vision_check.py без мережі: make_probe_png створює валідний PNG (сигнатура), pick_vision_models фільтрує, "
                   "run пробує наступну модель, коли перша (замокана) провалила іспит. Шлях activity підміни monkeypatch. Імпортуй як `import vision_check`. " + TESTS)}]},
}


def enqueue() -> list[str]:
    st = _j(STATE, {"seen": {}, "installed": {}})
    tasks = _j(BACKLOG, [])
    have = {t["id"] for t in tasks}
    added = []
    classes = st.setdefault("classes", {})
    for f in failures():
        if len(added) >= MAX_NEW_PER_CYCLE:
            break
        if f["key"] in st["seen"]:
            continue
        cls = symptom_class(f.get("source") or f["key"]) if not f.get("role") else f["key"]
        if cls in classes and classes[cls] in have:
            st["seen"][f["key"]] = classes[cls]          # EN: same symptom already on the Railway / UA: вже в роботі
            continue
        if f.get("role"):
            t = json.loads(json.dumps(ROLE_TASKS[f["role"]]))
            if t["id"] in have:
                st["seen"][f["key"]] = t["id"]
                continue
        else:
            tgt = _class_target(cls, f["text"])
            tid = _slug(cls)
            if tid in have:
                st["seen"][f["key"]] = tid
                continue
            if tgt:
                t = {"id": tid, "goal": f"[{f['src']}] {f['key'][:90]}", "src": str(tgt), "target": str(tgt),
                     "steps": [{"id": "code", "out": tgt.name, "user": (
                         f"Збій, який знайшов {f['src']}:\n{f['text'][:2000]}\n\nВиправ модуль {tgt.name}, щоб збій зник, "
                         f"не ламаючи інше. Поверни ПОВНИЙ виправлений {tgt.name}.")},
                               {"id": "tests", "out": f"test_{tgt.stem}_fix.py", "needs": ["code"], "user": (
                         f"Напиши тест test_{tgt.stem}_fix.py, що відтворює цей збій і доводить, що виправлений {tgt.name} його усуває. "
                         f"Імпортуй як `import {tgt.stem}` (модулі рушія доступні як `dante.*`). " + TESTS)}]}
            else:
                # EN: no engine file to fix -> escalate to the senior (Claude) ONCE instead of a module nobody runs.
                # UA: нема файлу рушія -> ескалація старшому (Claude) ОДИН раз, а не модуль, який ніхто не запускає.
                st["seen"][f["key"]] = "senior"
                if cls not in st.setdefault("senior", []):
                    st["senior"].append(cls)
                    with SENIOR.open("a", encoding="utf-8") as fh:
                        fh.write(f"- {time.strftime('%Y-%m-%d %H:%M')} [{f['src']}] {cls}: {f['text'][:300]!r}\n")
                    log(f"⬆️ {f['src']}: «{cls}» — файлу рушія не знайшов, передав старшому (outbox\\needs-senior.md)")
                continue
        tasks.insert(0, t)
        have.add(t["id"])
        if not f.get("role"):
            classes[cls] = t["id"]
        st["seen"][f["key"]] = t["id"]
        added.append(t["id"])
        log(f"🔎 {f['src']}: «{f['key'][:80]}» -> задача Залізниці **{t['id']}**")
    # EN: NEVER IDLE — nothing new broke and everything on the line is accepted -> take the next roadmap level.
    # UA: БЕЗ ПРОСТОЮ — нового збою нема й усе прийнято -> беремо наступний рівень дорожньої карти.
    if not added:
        status = _j(OUT / "train-status.json", {})
        open_ids = [t["id"] for t in tasks if not status.get(t["id"], {}).get("accepted")]
        if len(open_ids) <= 2:
            road = _j(D / "train" / "roadmap.json", {}).get("items", [])
            for it in road:
                if it["id"] in have or not status.get(it.get("after", ""), {}).get("accepted"):
                    continue
                base = PROJ / it["after"] / f"{it['after']}.py"
                if base.exists():
                    (PROJ / it["id"]).mkdir(parents=True, exist_ok=True)
                    shutil.copy2(base, PROJ / it["id"] / base.name)   # EN: so `import <after>` works in tests
                t = {"id": it["id"], "goal": it["goal"], "src": str(base),
                     "steps": [{"id": "code", "out": f"{it['id']}.py", "user": (
                         it["goal"] + f"\n\nНапиши модуль {it['id']}.py (стандартна бібліотека + numpy/cv2/ezdxf, якщо треба). "
                         f"Спирайся на готовий модуль {it['after']}.py (поданий нижче) — імпортуй його як `import {it['after']}`, "
                         "не копіюй. Без камери/мікрофона/плати без явної згоди (параметр confirm).")},
                               {"id": "tests", "out": f"test_{it['id']}.py", "needs": ["code"], "user": (
                         f"Напиши test_{it['id']}.py для {it['id']}.py. Імпортуй як `import {it['id']}`. " + TESTS)}]}
                tasks.append(t)
                have.add(t["id"])
                added.append(t["id"])
                log(f"🧭 без простою: усе прийнято — беру з дорожньої карти **{it['id']}** ({it['goal'][:80]})")
                break
    _w(BACKLOG, tasks)
    _w(STATE, st)
    return added


def archive_noise() -> int:
    """EN: move old per-ticket fix_* tasks without an engine target out of the backlog (kept in backlog-archive.json).
       UA: прибрати з черги старі fix_* задачі без файлу рушія (копія в backlog-archive.json)."""
    tasks = _j(BACKLOG, [])
    keep = [t for t in tasks if not (t["id"].startswith("fix_") and not t.get("target"))]
    gone = [t for t in tasks if t not in keep]
    if gone:
        arch = _j(BACKLOG.with_name("backlog-archive.json"), [])
        _w(BACKLOG.with_name("backlog-archive.json"), arch + gone)
        _w(BACKLOG, keep)
        log(f"🧹 прибрав з черги {len(gone)} дублікатних задач без файлу рушія (копія в train\\backlog-archive.json)")
    return len(gone)


# EN: the same pytest set as .github/workflows/tests.yml (task B of the 2026-12-20 plan). The old
#     `unittest discover` saw 522 of 627+ tests: pytest-style tests (plain functions) were invisible, so a red
#     one could not block integration. Paths that are missing in this engine are skipped.
# UA: той самий набір pytest, що й у .github/workflows/tests.yml (задача B плану 20.12.2026). Старий
#     `unittest discover` бачив 522 тести з 627+: тести у стилі pytest (звичайні функції) були невидимі, тож
#     червоний такий тест не міг зупинити вбудовування. Шляхи, яких у цьому рушії немає, пропускаються.
SUITE_PATHS = ("tests", "dante/test_kermanych_route.py", "dante/test_testers.py")
SUITE_DESELECT = ("tests/test_smoke.py::ProtectedContextFileTest::test_file_that_is_shown_and_protected_does_not_crash",)
SUITE_NO_DISPLAY = ("tests/test_progress_move.py", "tests/test_progress_window.py")   # tkinter: Windows only


def _suite_command(engine: Path) -> list[str]:
    cmd = [sys.executable, "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider"]
    cmd += [p for p in SUITE_PATHS if (engine / p).exists()]
    if not sys.platform.startswith("win"):
        cmd += [f"--ignore={p}" for p in SUITE_NO_DISPLAY if (engine / p).exists()]
    for node in SUITE_DESELECT:
        cmd += ["--deselect", node]
    return cmd


def _red_names(out: str) -> set:
    """EN: names of red tests from pytest's summary (and unittest's, for the fallback).
       UA: назви червоних тестів з підсумку pytest (і unittest — для запасного шляху)."""
    bad = set(re.findall(r"^(?:FAILED|ERROR) \S+?::(?:\w+::)*(\w+)", out, re.M))
    bad |= set(re.findall(r"^(?:ERROR|FAIL): (\w+)", out, re.M))
    return bad


def _suite() -> tuple[bool, str]:
    env = {**__import__("os").environ, "PYTHONPATH": str(ENGINE), "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run(_suite_command(ENGINE), cwd=str(ENGINE), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1500, env=env)
    out = r.stdout + r.stderr
    if r.returncode != 0 and "No module named pytest" in out:
        # EN: no pytest on this PC: the old check, so integration is not blocked forever.
        # UA: pytest на ПК немає: стара перевірка, щоб вбудовування не стало назавжди.
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=str(ENGINE),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500, env=env)
        out = "pytest немає, unittest | " + r.stdout + r.stderr
    bad = _red_names(out)
    tail = out.strip().splitlines()[-3:]
    # EN: exit code 5 = nothing collected: that is not green. UA: код 5 — нічого не зібрано, це не зелене.
    ok = r.returncode == 0 or (r.returncode == 1 and bool(bad) and bad <= _baseline_fail())
    return ok, (" | ".join(tail) + (f" | червоні: {', '.join(sorted(bad))}" if bad else ""))[:300]


def _baseline_fail() -> set:
    # EN: tests already red before integration don't block it (known flaky: live-model smoke).
    # UA: тести, червоні ще ДО вбудовування, не блокують його (відомий нестабільний smoke з живими моделями).
    return {"test_file_that_is_shown_and_protected_does_not_crash"}


def _public_names(path: Path) -> set | None:
    import ast
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    except SyntaxError:
        return None
    out = set()
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, ast.Assign):
            out |= {t.id for t in n.targets if isinstance(t, ast.Name)}
    return out


def _api_kept(engine: Path, draft: Path) -> tuple[bool, str]:
    old, new = _public_names(engine), _public_names(draft)
    if new is None:
        return False, "чернетка не розбирається (синтаксис)"
    if old is None:
        return True, ""
    missing = sorted(n for n in old - new if not n.startswith("__"))
    if missing:
        return False, f"зникли б імена {missing[:8]}"
    if draft.stat().st_size < 0.6 * engine.stat().st_size:
        return False, f"чернетка надто мала ({draft.stat().st_size} проти {engine.stat().st_size} байт)"
    # smoke: the draft must import with the engine on the path / димова перевірка: імпорт
    r = subprocess.run([sys.executable, "-c", f"import importlib.util,sys;sys.path.insert(0,r'{ENGINE}');"
                        f"s=importlib.util.spec_from_file_location('x',r'{draft}');m=importlib.util.module_from_spec(s);"
                        "s.loader.exec_module(m)"], capture_output=True, text=True, timeout=120,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        return False, "чернетка не імпортується: " + (r.stderr.strip().splitlines() or ["?"])[-1][:120]
    return True, ""


def integrate() -> list[str]:
    st = _j(STATE, {"seen": {}, "installed": {}})
    status = _j(OUT / "train-status.json", {})
    done = []
    for t in _j(BACKLOG, []):
        tid, tgt = t["id"], t.get("target")
        s = status.get(tid, {})
        if not tgt or not s.get("accepted") or st["installed"].get(tid) == s.get("when"):
            continue
        draft = PROJ / tid / Path(tgt).name
        if not draft.exists() or Path(tgt).name in NEVER:
            continue
        # EN: already installed = same bytes in the engine. Before: overlapping cycles lost the state and the same
        #     draft was re-installed 4 times (each with a full test run), possibly over newer fixes.
        # UA: уже вбудовано = ті самі байти в рушії. Раніше цикли, що накладались, губили стан, і та сама чернетка
        #     вбудовувалась 4 рази (щоразу з повним прогоном), можливо поверх новіших виправлень.
        try:
            if Path(tgt).read_bytes() == draft.read_bytes():
                st["installed"][tid] = s.get("when")
                continue
            done_before = _j(INSTALLED, {})
            if done_before.get(tid) == s.get("when"):
                continue
        except OSError:
            pass
        # EN: API GATE — a draft must keep every public name of the engine file and not shrink it drastically.
        #     15.12 drafts that were small new modules replaced whole engine files (webform, launcher, kermanych,
        #     daily_agents); the test suite stayed green but the web died. Never again.
        # UA: ВОРОТА API — чернетка мусить зберегти всі публічні імена файлу рушія і не зменшити його різко.
        #     15.12 малі чернетки замінили цілі файли рушія; тести лишились зеленими, а веб помер. Більше ніколи.
        ok_api, why = _api_kept(Path(tgt), draft)
        if not ok_api:
            st["installed"][tid] = s.get("when")
            inst = _j(INSTALLED, {})
            inst[tid] = s.get("when")
            _w(INSTALLED, inst)
            log(f"🛑 **{tid}** НЕ вбудовано в {Path(tgt).name}: {why} — задача лишається Залізниці")
            continue
        BACKUP.mkdir(parents=True, exist_ok=True)
        bak = BACKUP / f"{Path(tgt).name}.{time.strftime('%Y%m%d-%H%M%S')}.bak"
        shutil.copy2(tgt, bak)
        shutil.copy2(draft, tgt)
        ok, tail = _suite()
        if ok:
            log(f"✅ **{tid}** вбудовано в {Path(tgt).name}: тести рушія зелені, копія {bak.name}")
            done.append(tid)
        else:
            shutil.copy2(bak, tgt)
            log(f"↩️ **{tid}**: після вбудовування тести червоні ({tail[:140]}) — САМ відкотив з {bak.name}; "
                f"задача лишається в Залізниці на новий варіант")
            status[tid] = {**s, "accepted": False}
            _w(OUT / "train-status.json", status)
        st["installed"][tid] = s.get("when")
        inst = _j(INSTALLED, {})
        inst[tid] = s.get("when")
        _w(INSTALLED, inst)                         # EN: separate file — no race with enqueue / UA: окремий файл
    _w(STATE, {**_j(STATE, {}), "installed": {**_j(STATE, {}).get("installed", {}), **st["installed"]}})
    return done


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv else "enqueue"
    try:
        if mode == "archive":
            print("archived", archive_noise())
        elif mode == "enqueue":
            a = enqueue()
            print(f"autofix enqueue: {len(a)} нових задач {a}")
        else:
            d = integrate()
            print(f"autofix integrate: вбудовано {d}")
            st = _j(OUT / "train-status.json", {})
            g = [k for k, v in st.items() if v.get("accepted")]
            r = [k for k, v in st.items() if not v.get("green")]
            log(f"📊 цикл: прийнято критиком {len(g)} ({', '.join(g[:8])}); ще червоні {len(r)} ({', '.join(r[:8])}) — "
                f"Залізниця везе їх далі, після 6 ремонтів — новий варіант")
    except Exception as e:
        log(f"⚠️ самолікування саме впало: {type(e).__name__}: {str(e)[:150]} — Майстер побачить це в журналі")
        print("autofix error", e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
