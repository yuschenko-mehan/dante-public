"""Майстер: auto error-hunter + fix-ticket dispatcher. Scans recent failures, asks an ENSEMBLE of
models for cause+fix, writes a fix-ticket (NEVER edits live code directly), logs to evidence\\master.csv.
Майстер: авто-пошук помилок і подавач квитків. Сканує збої, питає АНСАМБЛЬ моделей про причину+фікс,
пише квиток (НІКОЛИ не редагує живий код), лог у evidence\\master.csv.
Fully defensive: never raises to the caller. / Повністю захищено: не кидає винятків нагору.

2026-12-20 (spec docs/SPEC-2026-12-20-testers-and-master.md, section 2):
EN: every ticket now has EVIDENCE (log lines) and REPRODUCTION steps; the failure is reproduced before a ticket
    (pytest node from the log run again, `import dante.<module>`, or still in the latest log); a diagnosis counts
    only if its "Доказ" line is really in the log and the files it names exist; the same failure is a repeat in the
    open ticket, not a new ticket; the test in a ticket is one that is red now; a report in DANTE's voice.
UA: кожен квиток має ДОКАЗИ (рядки журналу) і КРОКИ відтворення; помилку повторено перед квитком; діагноз
    рахується, лише коли його «Доказ» справді є в журналі, а названі файли існують; та сама помилка — повтор у
    відкритому квитку, а не новий квиток; тест у квитку — той, що зараз червоний; звіт голосом Данте."""
import csv, json, re, sys, time, urllib.request
from pathlib import Path

from dante import tickets as T

D = Path(r"C:\DANTE")
OUT = D / "outbox"
FIXES = D / "master" / "fixes"
SEEN = D / "master" / "seen.json"
CSVP = D / "evidence" / "master.csv"
SEEN_FP = D / "master" / "seen-fp.json"     # EN: processed logs by name+mtime / UA: розібрані журнали (назва+час)
REPORT = OUT / "master-report.md"
ROOT = T.ROOT                                # EN: the repository, for tests and imports / UA: репозиторій
MAX_NEW_PER_PASS = 10
OLLAMA = "http://127.0.0.1:11434/api/generate"

# EN: ensemble = 2 local Ollama models + 1 cloud (under the daily budget). Local-first saves quota.
# UA: ансамбль = 2 локальні моделі Ollama + 1 хмарна (за денним лімітом). Локальні перші — бережемо квоту.
LOCAL_MODELS = ["qwen2.5-coder:7b", "qwen2.5-coder:3b", "dante-coder-7b:latest"]
MODEL = LOCAL_MODELS[0]  # EN: back-compat default / UA: сумісність

# EN: infra/diagnostic/plumbing outputs that are NOT real failures to ticket. / UA: службові виходи — не квитки.
IGNORE_PREFIX = ("zk-", "zc-", "zt-", "zl-", "zm-", "zn-", "zo-", "zp-", "zq-", "zr-", "zs-", "zu-", "zv-",
                 "zw-", "polychat", "web-", "mk-", "sh-", "master-run", "kermanych-check",
                 "zz-kermanych", "zz-directive", "zz-critic", "zz-master")
# EN: the pult writes an 8-byte "EXIT n" marker per job; that is not a log to diagnose. / UA: маркер пульта, не лог.
_EXIT_MARKER = re.compile(r"^\s*exit\s*\d+\s*$", re.I)


def _ask_model(model, prompt, timeout=120):
    # EN: one Ollama model. / UA: одна модель Ollama.
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
    req = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace")).get("response", "").strip()


def _ask(prompt, timeout=120):
    # EN: back-compat single-model call. / UA: сумісний виклик однієї моделі.
    return _ask_model(MODEL, prompt, timeout)


def _cloud_diag(prompt, system="Ти — Майстер Данте."):
    # EN: one cloud opinion, only if the daily cloud budget allows and a free cloud provider is active.
    # UA: одна хмарна думка — лише якщо дозволяє денний ліміт і є активний безкоштовний хмарний провайдер.
    try:
        from dante.config import load_settings
        from dante.budget import CloudBudget
        from dante.llm import OpenAICompatibleLLM
        s = load_settings()
        for p in s.active_providers():
            if p.paid or p.base_url.startswith("http://127.0.0.1") or p.base_url.startswith("http://localhost"):
                continue  # EN: skip paid and local here / UA: пропустити платні й локальні
            if not CloudBudget.default().allow():
                return ""  # EN: daily cloud cap reached / UA: денний ліміт вичерпано
            r = OpenAICompatibleLLM(p, s).complete(system, prompt,
                                                   max_tokens=400, timeout_s=60, retries=1)
            return getattr(r, "content", "").strip()
    except Exception:
        pass
    return ""


def merge_diagnoses(parts):
    """EN: merge ensemble opinions into one ticket body. / UA: звести думки ансамблю в одне тіло квитка."""
    parts = [p.strip() for p in parts if p and p.strip()]
    if not parts:
        return "діагноз недоступний — потрібен Claude / no diagnosis — needs Claude"
    if len(parts) == 1:
        return parts[0]
    primary = max(parts, key=len)  # EN: the most detailed opinion leads / UA: найдокладніша думка — головна
    return f"(ансамбль {len(parts)} моделей / ensemble of {len(parts)})\n\n{primary}"


def _tail(p, n=30):
    try:
        return "\n".join(p.read_text(encoding="utf-8", errors="ignore").splitlines()[-n:])
    except Exception:
        return ""


def find_errors():
    """Return [(name, kind, context)] for recent real failures."""
    errs = []
    try:
        files = sorted(OUT.glob("*.txt"), key=lambda x: x.stat().st_mtime, reverse=True)[:60]
    except Exception:
        files = []
    for p in files:
        nm = p.name
        # EN: skip my diagnostics (*-log.txt), heartbeats and infra job names. / UA: пропустити службове.
        # EN: engine run logs (*run-log.txt, e.g. train-last-run-log.txt) ARE checked — that was a blind spot.
        # UA: журнали рушія (*run-log.txt, напр. train-last-run-log.txt) перевіряються — це була сліпа зона.
        if (nm.endswith("-log.txt") and "run-log" not in nm) or nm.endswith(".heartbeat") or nm.startswith(IGNORE_PREFIX):
            continue
        t = _tail(p, 30)
        if _EXIT_MARKER.match(t.strip()):   # EN: bare "EXIT n" = pult marker, not a failure / UA: лише маркер
            continue
        low = t.lower()
        if "traceback" in low or "exception" in low or re.search(r"exit\s*[1-9]", low) or "cannot" in low:
            errs.append((nm, "log", t[-1500:]))
    try:
        now = time.time()
        for p in OUT.glob("*.running"):
            if now - p.stat().st_mtime > 7200:
                errs.append((p.name, "stuck", f"{p.name}: running > 2 год"))
    except Exception:
        pass
    return errs


def _seen():
    try:
        return set(json.loads(SEEN.read_text(encoding="utf-8")))
    except Exception:
        return set()


def _mark(names):
    try:
        SEEN.parent.mkdir(parents=True, exist_ok=True)
        SEEN.write_text(json.dumps(sorted(names), ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def diagnose(name, context):
    # EN: ask 2 local models + 1 cloud (budgeted), then merge — stronger than a lone 3B. / UA: ансамбль.
    prompt = ("Ти — Майстер Данте. Нижче лог помилки. Стисло українською: 1) ймовірна причина; "
              "2) конкретне виправлення (який файл/крок); 3) який тест це ловить. "
              "Якщо не певен — напиши 'потрібен Claude'.\n\n"
              f"ПОМИЛКА {name}:\n{context}\n\nДІАГНОЗ:")
    outs = []
    for m in LOCAL_MODELS[:2]:   # EN: two local opinions / UA: дві локальні думки
        try:
            outs.append(_ask_model(m, prompt))
        except Exception:
            pass
    c = _cloud_diag(prompt)      # EN: + one cloud, if budget allows / UA: + одна хмарна, якщо є ліміт
    if c:
        outs.append(c)
    return merge_diagnoses(outs)


def _csv_log(tid, name, kind, needs_claude):
    try:
        CSVP.parent.mkdir(parents=True, exist_ok=True)
        new = not CSVP.exists()
        with open(CSVP, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "source", "kind", "needs_claude"])
            w.writerow([tid, name, kind, "yes" if needs_claude else "no"])
    except Exception:
        pass


def file_ticket(name, kind, *, summary, evidence, steps, diagnosis, tests=None, fp="", status="", repro="",
                extra="", needs_claude=False):
    """EN: write a ticket with evidence + steps, or note a repeat in the open ticket with the same fingerprint.
           Returns "new", "repeat" or "" (failed). NEVER edits code.
       UA: записати квиток з доказами й кроками або дописати повтор у відкритий квиток з тим самим відбитком.
           Повертає "new", "repeat" або "" (не вдалось). Код НІКОЛИ не редагує."""
    try:
        fp = fp or T.fingerprint(name, kind, summary)
        old = T.find_open(fp, T.open_folders(FIXES))
        if old is not None:
            T.note_repeat(old)
            return "repeat"
        tid = time.strftime("%Y%m%d-%H%M%S")
        text = T.render(tid=tid, source=name, kind=kind, fp=fp, summary=summary, evidence=evidence, steps=steps,
                        diagnosis=diagnosis, tests=tests or [], status=status, repro=repro, extra=extra)
        T.write(FIXES, tid, name, text)
        _csv_log(tid, name, kind, needs_claude)
        return "new"
    except Exception:
        return ""


def submit_fix(name, kind, diagnosis):
    """Write a fix-ticket + log. NEVER edits code directly — crews+critic close it via tests.
    EN: old signature kept (launcher, testers' old path). Same name + same text = a repeat, not a new ticket.
    UA: стара сигнатура збережена. Та сама назва і той самий текст — повтор, а не новий квиток."""
    lines = [ln for ln in (diagnosis or "").splitlines() if ln.strip()]
    fp = T.fingerprint(re.sub(r"\d+", "#", name), kind, T.error_signature(diagnosis or name))
    r = file_ticket(name, kind, summary=(lines[0] if lines else name),
                    evidence=T.evidence_lines(diagnosis) or lines[:8],
                    steps=[f"Джерело квитка: {name} ({kind})", "Майстер цей збій не повторював: його подала інша роль."],
                    diagnosis=diagnosis, fp=fp, status=f"подано роллю «{kind}», Майстер не перевіряв",
                    repro="не перевірявся Майстром", needs_claude="claude" in (diagnosis or "").lower())
    return bool(r)


# ---------- reproduction / повтор помилки ----------

_FAILED_NODE = re.compile(r"FAILED\s+((?:tests[/\\]|dante[/\\]test_)[^\s:]+\.py(?:::[\w\[\]-]+)+)")
_IMPORT_ERR = re.compile(r"(?:ModuleNotFoundError|ImportError): No module named '(dante\.[A-Za-z_]\w*)'")
_SYNTAX_FILE = re.compile(r'File "[^"]*[\\/]dante[\\/]([A-Za-z_]\w*)\.py"')


def _runner(args, cwd, timeout):
    """EN: run without a shell (patched in tests). / UA: запуск без оболонки (у тестах підміняється)."""
    return T.default_runner(args, cwd, timeout)


def reproduce(name, kind, context, root=None, runner=None, out=None):
    """EN: try to repeat the failure BEFORE a ticket. Only pytest node ids from the log and `import dante.<x>` are
           ever run, never commands from the log. -> {status: reproduced|seen_again|not_reproduced, steps, how,
           tests_red}.
       UA: спробувати повторити збій ДО квитка. Запускаються лише вузли pytest з журналу й `import dante.<x>`,
           ніколи не команди з журналу."""
    root, runner, out = Path(root or ROOT), runner or _runner, Path(out or OUT)
    res = {"status": "not_reproduced", "steps": [], "how": "", "tests_red": []}
    path = out / name
    try:
        if kind == "stuck":
            age = time.time() - path.stat().st_mtime if path.exists() else 0
            if path.exists() and age > 7200:
                res.update(status="seen_again", how=f"файл {name} досі висить ({age / 3600:.1f} год)")
            else:
                res["how"] = f"файлу {name} вже немає або він свіжий — завдання завершилось"
            res["steps"] = [f"Відкрити {out}", f"Перевірити, чи є файл {name} і чи він старший за 2 год"]
            return res

        # 1) pytest nodes named in the log / вузли pytest з журналу
        nodes = []
        for m in _FAILED_NODE.finditer(context or ""):
            node = m.group(1).replace("\\", "/")
            if T.valid_node(node) and (root / node.split("::")[0]).exists() and node not in nodes:
                nodes.append(node)
        if nodes:
            red = [n for n in nodes[:3] if not T.run_tests([n], root, runner)[0]]
            res["steps"] = [f"У {root} запустити: python -m pytest -q {n}" for n in nodes[:3]]
            res["steps"].append("Очікувано: тест зелений. " + ("Отримано: червоний." if red else "Отримано: зелений."))
            if red:
                res.update(status="reproduced", how="тест з журналу зараз червоний: " + ", ".join(red), tests_red=red)
            else:
                res["how"] = "тести з журналу тепер зелені"
            return res

        # 2) a DANTE module that does not import / модуль Данте, що не імпортується
        mod = ""
        m = _IMPORT_ERR.search(context or "")
        if m:
            mod = m.group(1)
        elif "SyntaxError" in (context or ""):
            f = _SYNTAX_FILE.findall(context or "")
            mod = f"dante.{f[-1]}" if f else ""
        if mod:
            code, outp = runner([sys.executable, "-c", f"import {mod}"], root, 120)
            res["steps"] = [f"У {root} запустити: python -c \"import {mod}\"",
                            "Очікувано: без помилки. " + ("Отримано: помилка." if code else "Отримано: без помилки.")]
            if code:
                res.update(status="reproduced", how=f"модуль {mod} не імпортується")
            else:
                res["how"] = f"модуль {mod} тепер імпортується"
            return res

        # 3) is it still in the latest log? / чи є ще в останньому журналі?
        sig = T.error_signature(context)
        now = _tail(path, 60) if path.exists() else ""
        ev = [ln for ln in T.evidence_lines(context) if T._EXC_LINE.match(ln)] or T.evidence_lines(context)
        res["steps"] = [f"Відкрити {path}"] + ([f"Знайти в кінці рядок: {ev[-1].strip()}"] if ev else [])
        if now and sig and T.error_signature(now) == sig:
            res.update(status="seen_again", how="помилка є в останньому журналі; повторно запустити безпечно не можна")
        else:
            res["how"] = "в останньому журналі цієї помилки вже немає (наступний запуск пройшов)" if now else \
                "журналу вже немає"
        return res
    except Exception as e:
        res.update(status="seen_again", how=f"перевірка повтору не вдалась ({e}); беру журнал як доказ")
        return res


# ---------- diagnosis with evidence / діагноз з доказом ----------

DIAG_FORMAT = ("Відповідай рівно чотирма рядками, без вступу:\n"
               "Причина: <ймовірна причина простими словами>\n"
               "Доказ: <один рядок, скопійований із журналу ДОСЛІВНО>\n"
               "Виправлення: <який файл і що змінити>\n"
               "Тест: <вузол pytest, як tests/test_x.py::test_name, або —>\n"
               "Не вигадуй файлів і рядків, яких немає в журналі. Якщо причини не видно — напиши "
               "«Причина: потрібен Claude».")
_FIELDS = {"причина": "cause", "доказ": "quote", "виправлення": "fix", "тест": "test"}
_FIELD_RE = re.compile(r"^\s*(?:\d[.)]\s*)?[*_#\s]*(Причина|Доказ|Виправлення|Тест)[*_\s]*:\s*(.*)$", re.I)


def _system():
    try:
        from dante import voice
        return voice.system_prompt("master", extra=DIAG_FORMAT)
    except Exception:
        return "Ти — Майстер Данте.\n\n" + DIAG_FORMAT


def _prompt(name, context):
    return f"ПОМИЛКА {name}:\n{T.mask_secrets(context)}\n\nДІАГНОЗ:"


def _ensemble(prompt):
    """EN: 2 local opinions + 1 cloud (budgeted). / UA: дві локальні думки + одна хмарна (за лімітом)."""
    system, outs = _system(), []
    for m in LOCAL_MODELS[:2]:
        try:
            outs.append(_ask_model(m, system + "\n\n" + prompt))
        except Exception:
            pass
    c = _cloud_diag(prompt, system)
    if c:
        outs.append(c)
    return outs


def parse_diagnosis(text):
    """EN: read the 4 fields (cause, quote, fix, test). / UA: прочитати 4 поля."""
    d = {"cause": "", "quote": "", "fix": "", "test": "", "raw": text or ""}
    cur = None
    for ln in (text or "").splitlines():
        m = _FIELD_RE.match(ln)
        if m:
            cur = _FIELDS[m.group(1).lower()]
            d[cur] = m.group(2).strip()
        elif cur in ("cause", "fix") and ln.strip():
            d[cur] += " " + ln.strip()
    d["test"] = d["test"].strip("`'\" .").replace("\\", "/")
    if d["test"] in ("—", "-", "немає"):
        d["test"] = ""
    d["quote"] = d["quote"].strip()
    return d


def _flat(s):
    return re.sub(r"\s+", " ", re.sub(r"[«»\"'`“”„]", "", s or "")).strip().lower()


def check_diagnosis(d, log, root=None):
    """EN: is the diagnosis about THIS log? quote in the log, named files exist, test file exists.
       UA: чи діагноз про ЦЕЙ журнал? цитата є в журналі, названі файли існують, файл тесту є."""
    root = Path(root or ROOT)
    c = dict(d)
    q, flog = _flat(d.get("quote")), _flat(log)
    c["quote_ok"] = len(q) >= 8 and q in flog
    files = []
    for f in re.findall(r"[\w-]+\.py\b", f"{d.get('cause', '')} {d.get('fix', '')}"):
        if f not in files:
            files.append(f)

    def known(f):
        return (f.lower() in flog or (root / "dante" / f).exists() or (root / "tests" / f).exists()
                or (root / f).exists())
    c["files"] = files
    c["unknown_files"] = [f for f in files if not known(f)]
    t = d.get("test", "")
    c["test_node"] = t if (T.valid_node(t) and (root / t.split("::")[0]).exists()) else ""
    low = d.get("cause", "").lower()
    cause_ok = len(d.get("cause", "").strip(" .—-")) >= 5 and "потрібен claude" not in low and "needs claude" not in low
    c["verified"] = bool(c["quote_ok"] and cause_ok and not c["unknown_files"])
    c["score"] = ((3 if c["quote_ok"] else 0) + (1 if cause_ok else 0) + (1 if files and not c["unknown_files"] else 0)
                  + (1 if c["test_node"] else 0) - 2 * len(c["unknown_files"]))
    return c


def pick_diagnosis(checked):
    """EN: verified first, then score, then agreement (same files), then length. Not "the longest wins".
       UA: спершу підтверджений, далі бали, згода (ті самі файли), довжина. Не «найдовший перемагає»."""
    checked = [c for c in (checked or []) if c]
    if not checked:
        return None

    def agree(c):
        mine = set(c.get("files") or [])
        return sum(1 for o in checked if (mine and mine & set(o.get("files") or []))
                   or (_flat(o.get("cause")) and _flat(o.get("cause")) == _flat(c.get("cause"))))
    best = max(checked, key=lambda c: (c.get("verified", False), c.get("score", 0), agree(c), len(c.get("raw", ""))))
    out = dict(best)
    out["agree"] = agree(best)
    return out


def _summary(name, kind, context):
    if kind == "stuck":
        return f"Завдання {name} висить понад 2 години."
    for ln in reversed((context or "").splitlines()):
        if T._EXC_LINE.match(ln):
            return f"Збій у журналі {name}: {T.mask_secrets(ln.strip())[:200]}"
    ev = T.evidence_lines(context)
    return f"Збій у журналі {name}: {ev[-1].strip()[:200]}" if ev else f"Збій у журналі {name}."


def process(name, kind, context, ask=None, root=None, runner=None):
    """EN: one failure: dedup -> reproduce -> diagnose with evidence -> ticket. Returns a result dict.
       UA: один збій: дубль? -> повтор -> діагноз з доказом -> квиток. Повертає підсумок."""
    root, runner, ask = Path(root or ROOT), runner or _runner, ask or _ensemble
    sig = T.error_signature(context) if kind != "stuck" else "stuck " + re.sub(r"\d+", "#", name)
    fp = T.fingerprint(kind, sig)
    res = {"name": name, "kind": kind, "fp": fp}
    old = T.find_open(fp, T.open_folders(FIXES))
    if old is not None:
        T.note_repeat(old)
        res.update(status="repeat", ticket=old.name)
        return res
    rep = reproduce(name, kind, context, root=root, runner=runner)
    res["repro"] = rep["status"]
    if rep["status"] == "not_reproduced":
        res.update(status="not_reproduced", how=rep["how"])
        return res
    try:
        opinions = list(ask(_prompt(name, context)) or [])
    except Exception:
        opinions = []
    checked = [check_diagnosis(parse_diagnosis(o), context, root) for o in opinions if o and o.strip()]
    best = pick_diagnosis(checked)
    verified = bool(best and best.get("verified"))
    tests = list(rep["tests_red"])
    extra = []
    if verified and best.get("test_node") and best["test_node"] not in tests:
        green, _out = T.run_tests([best["test_node"]], root, runner)
        if green:
            extra.append(f"Запропонований тест {best['test_node']} зараз зелений, тож помилку не ловить: "
                         "бригада має написати тест, що зараз падає.")
        else:
            tests.append(best["test_node"])
            extra.append(f"Тест {best['test_node']} зараз червоний: він ловить цю помилку.")
    if verified:
        diagnosis = (f"Причина: {best['cause']}\nДоказ з журналу: {best['quote']}\nВиправлення: {best['fix'] or '—'}")
        status = f"підтверджено (доказ є в журналі; згодні {best['agree']} з {len(checked)} думок)"
    else:
        diagnosis = ("Жодна модель не дала діагнозу з доказом, що є в журналі, тож причини я не знаю. "
                     "Докази й кроки вище — для Claude.")
        if best and best.get("raw"):
            diagnosis += "\n\nНайкраща думка моделей (НЕ перевірена):\n" + best["raw"][:800]
        status = "не підтверджено — потрібен Claude"
    rejected = sum(1 for c in checked if not c.get("verified"))
    if rejected and verified:
        extra.append(f"Відкинуто думок без доказу з журналу: {rejected}.")
    summary = _summary(name, kind, context)
    closed = T.find_closed(fp, FIXES)
    if closed is not None:
        summary += f"\nЦя помилка вже була закрита ({closed.name}) і повернулась."
    repro = {"reproduced": "повторено: ", "seen_again": "не запускалось повторно: "}.get(rep["status"], "") + rep["how"]
    r = file_ticket(name, kind, summary=summary, evidence=T.evidence_lines(context) or [summary],
                    steps=rep["steps"], diagnosis=diagnosis, tests=tests, fp=fp, status=status, repro=repro,
                    extra="\n".join(extra), needs_claude=not verified)
    res.update(status=r or "failed", verified=verified, tests=tests)
    return res


# ---------- report in DANTE's voice / звіт голосом Данте ----------

def write_report(results, path=None):
    """EN: outbox\\master-report.md — conclusion first, honest state. / UA: висновок першим, чесно."""
    from dante import voice
    path = Path(path or REPORT)
    P = voice.plural
    new = [r for r in results if r.get("status") == "new"]
    rep = [r for r in results if r.get("status") == "repeat"]
    gone = [r for r in results if r.get("status") == "not_reproduced"]
    bad = [r for r in results if r.get("status") not in ("new", "repeat", "not_reproduced")]
    unver = [r for r in new if not r.get("verified")]
    if not results:
        head = "Майстер нових помилок не знайшов: журнали з минулої перевірки чисті або вже розібрані."
    else:
        bits = [f"подав {len(new)} {P(len(new), ('квиток', 'квитки', 'квитків'))} з доказами"]
        if rep:
            bits.append(f"{len(rep)} {P(len(rep), ('збій', 'збої', 'збоїв'))} вже {P(len(rep), ('мав', 'мали', 'мали'))} "
                        "квиток, і я дописав повтор")
        if gone:
            bits.append(f"{len(gone)} не {P(len(gone), ('повторився', 'повторились', 'повторились'))}, тож квитка немає")
        n = len(results)
        head = f"Майстер розібрав {n} {P(n, ('збій', 'збої', 'збоїв'))}: " + ", ".join(bits) + "."
        if unver:
            k = len(unver)
            head += (" В одному квитку причину не підтверджено, він чекає на Claude." if k == 1 else
                     f" У {k} {P(k, ('квитку', 'квитках', 'квитках'))} причину не підтверджено, вони чекають на Claude.")
    lines = [f"# Майстер — {time.strftime('%Y-%m-%d %H:%M')}", "", head, ""]
    names = {"new": "новий квиток", "repeat": "повтор у відкритому квитку", "not_reproduced": "не повторилось"}
    for r in results:
        tail = names.get(r.get("status"), "квиток не записався")
        if r.get("status") == "new":
            tail += ", діагноз " + ("підтверджено" if r.get("verified") else "не підтверджено")
            tail += {"reproduced": ", помилку повторено", "seen_again": ", помилка є в останньому журналі"}.get(
                r.get("repro"), "")
        if r.get("how"):
            tail += f" ({r['how']})"
        lines.append(f"- {r.get('name')}: {tail}")
    if results:
        lines += ["", voice.result_block(
            done=[f"нових квитків: {len(new)}"] + ([f"повторів дописано: {len(rep)}"] if rep else []),
            checked=["кожен квиток має уривок журналу й кроки відтворення",
                     "перед квитком помилку повторено або знайдено в останньому журналі",
                     "діагноз рахується лише з доказом, що є в журналі"],
            failed=[f"не записано квитків: {len(bad)}"] if bad else [],
            left=["квитки закриються лише тоді, коли їхній тест стане зеленим"] if new else [])]
    text = "\n".join(lines).rstrip() + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except Exception:
        pass
    return text


def _load_fp_state():
    try:
        s = json.loads(SEEN_FP.read_text(encoding="utf-8"))
        return s if isinstance(s, dict) and isinstance(s.get("files"), dict) else {"files": {}}
    except Exception:
        return {"files": {}}


def _save_fp_state(state):
    try:
        files = state.get("files", {})
        state["files"] = dict(list(files.items())[-300:])
        SEEN_FP.parent.mkdir(parents=True, exist_ok=True)
        SEEN_FP.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def main():
    state = _load_fp_state()
    errs = find_errors()
    results = []
    for name, kind, ctx in errs:
        try:
            mt = round((OUT / name).stat().st_mtime, 3)
        except Exception:
            mt = 0
        if state["files"].get(name) == mt:
            continue                       # EN: this version of the log is already handled / UA: уже розібрано
        r = process(name, kind, ctx)
        state["files"][name] = mt
        results.append(r)
        if sum(1 for x in results if x.get("status") == "new") >= MAX_NEW_PER_PASS:
            break
    _save_fp_state(state)
    _mark(_seen() | {r["name"] for r in results if r.get("status") == "new"})   # EN: old file kept / UA: старий файл
    text = write_report(results)
    print(text.split("\n")[2] if text.count("\n") > 2 else text)
    print("(master\\fixes, звіт outbox\\master-report.md, лог evidence\\master.csv)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
