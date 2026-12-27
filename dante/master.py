"""Майстер: auto error-hunter + fix-ticket dispatcher. Scans recent failures, asks an ENSEMBLE of
models for cause+fix, writes a fix-ticket (NEVER edits live code directly), logs to evidence\\master.csv.
Майстер: авто-пошук помилок і подавач квитків. Сканує збої, питає АНСАМБЛЬ моделей про причину+фікс,
пише квиток (НІКОЛИ не редагує живий код), лог у evidence\\master.csv.
Fully defensive: never raises to the caller. / Повністю захищено: не кидає винятків нагору."""
import csv, json, re, time, urllib.request
from pathlib import Path
from dante.paths import ROOT

D = ROOT
OUT = D / "outbox"
FIXES = D / "master" / "fixes"
SEEN = D / "master" / "seen.json"
CSVP = D / "evidence" / "master.csv"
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


def _cloud_diag(prompt):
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
            r = OpenAICompatibleLLM(p, s).complete("Ти — Майстер Данте.", prompt,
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


def submit_fix(name, kind, diagnosis):
    """Write a fix-ticket + log. NEVER edits code directly — crews+critic close it via tests."""
    try:
        FIXES.mkdir(parents=True, exist_ok=True)
        tid = time.strftime("%Y%m%d-%H%M%S")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
        (FIXES / f"{tid}-{safe}.md").write_text(
            f"# Квиток-виправлення {tid}\n**Джерело:** {name} ({kind})\n\n"
            f"**Діагноз Майстра (ансамбль):**\n{diagnosis}\n\n"
            f"**Правило:** виправляти лише через бригаду+критик (тести зелені, не гірше за еталон).\n",
            encoding="utf-8")
        CSVP.parent.mkdir(parents=True, exist_ok=True)
        new = not CSVP.exists()
        with open(CSVP, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "source", "kind", "needs_claude"])
            w.writerow([tid, name, kind, "yes" if "claude" in diagnosis.lower() else "no"])
        return True
    except Exception:
        return False


def main():
    seen = _seen()
    errs = find_errors()
    new = []
    for name, kind, ctx in errs:
        if name in seen:
            continue
        diag = diagnose(name, ctx)
        if submit_fix(name, kind, diag):
            new.append(name)
        if len(new) >= 10:   # cap per pass — cheap, defensive
            break
    _mark(seen | set(new))
    print(f"Майстер: знайдено {len(errs)} помилок, подано нових квитків {len(new)} "
          f"(master\\fixes, лог evidence\\master.csv)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
