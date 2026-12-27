"""
evidence.py — the evidence collector: a daily, hashed snapshot of what Dante really did.
evidence.py — Збирач доказів: щоденний знімок з хешами того, що Данте справді зробив.

EN: Copies Dante's own reports (train, critic, testers, self-heal, master tickets, railway state,
    job durations) into <out>/snapshots/<YYYY-MM-DD>/, writes a job ledger (jobs.csv) and a critic
    table (critic.csv) parsed from the real reports, a MANIFEST.json with SHA-256 of every file, and
    appends one row to <out>/metrics-v2.csv. Rules:
      * only measured facts: a number that cannot be read is left EMPTY, never written as 0
        (the old collector wrote 0 when its source file disappeared, which looked like real data);
      * no model calls, no web search, no "found" guesses (the old collector's keyword search matched
        "GIS" inside "registry" and filed log noise as evidence);
      * no personal data and no secrets: keys.txt is never read, tokens are masked, job commands are
        not copied (only job name, kind, lane, exit code);
      * nothing is deleted; git commit only with --commit, push only with --push (owner's yes).
UA: Копіює власні звіти Данте (навчання, критик, тестувальники, самолікування, квитки Майстра,
    стан Залізниці, тривалості завдань) у <out>/snapshots/<РРРР-ММ-ДД>/, пише журнал завдань
    (jobs.csv) і таблицю Критика (critic.csv) зі справжніх звітів, MANIFEST.json з SHA-256 кожного
    файлу і дописує рядок у <out>/metrics-v2.csv. Правила:
      * лише виміряні факти: число, яке не прочиталось, лишається ПОРОЖНІМ, а не 0
        (старий збирач писав 0, коли файл-джерело зникав, і це виглядало як справжні дані);
      * жодних викликів моделей, пошуку в мережі чи «знайденого» навмання (старий пошук за словами
        знаходив «GIS» усередині «registry» і записував шум журналів як докази);
      * без особистих даних і таємниць: keys.txt не читається, токени приховано, команди завдань
        не копіюються (лише назва, вид, смуга, код виходу);
      * нічого не видаляється; git commit лише з --commit, push лише з --push («так» власника).

Run / запуск:  python -m dante.evidence [--out C:\\DANTE\\evidence-repo] [--commit] [--push]
Daily job / щоденне завдання (C:\\DANTE\\daily\\evidence.json):
  {"kind": "cmd", "lane": "evidence", "timeout": 600,
   "command": "python -m dante.evidence --commit"}
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
import time
from pathlib import Path

# EN: Dante's own report files, relative to the root. / UA: власні звіти Данте відносно кореня.
SOURCES = (
    "outbox/train-report.md",
    "outbox/train-status.json",
    "outbox/durations.json",
    "outbox/testers-report.md",
    "outbox/self-heal-report.md",
    "outbox/fleet-report.md",
    "outbox/master-report.md",
    "outbox/commandant-report.md",
    "outbox/publicist-report.md",
    "outbox/models-check.json",
    "evidence/master.csv",
    "master/railway.json",
    "dante/selftest.txt",             # EN: python -m dante selftest (selftest.bat) / UA: самоперевірка
    "outbox/eye-benchmark.jsonl",     # EN: Eye (reader) accuracy log / UA: журнал точності «Ока»
)
BENCH_GLOB = "bench/results/bench-*.csv"   # EN: newest training bench / UA: найсвіжіший бенч навчання
EXTRA_LIST = "evidence/extra-sources.txt"  # EN: more files, one relative path or glob per line / UA: додаткові файли
MAX_EXTRA = 20
NEVER = ("keys.txt", "keys.json", ".env", "panel-token.txt", "wallet")   # EN: never copied / UA: ніколи
MAX_BYTES = 2_000_000
METRICS = "metrics-v2.csv"
METRIC_COLS = ("date", "time", "jobs_done_24h", "job_errors_24h", "train_tasks", "train_green",
               "train_accepted", "critic_runs", "critic_accepted", "critic_median_of_medians",
               "master_tickets_total", "master_needs_claude", "sources_found",
               "selftest_tests", "selftest_all_passed", "bench_ok", "bench_fail", "bench_na", "bench_configs",
               "jobs_resumed_24h", "eye_samples")

_SECRET = re.compile(
    r"(sk-[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gsk_[A-Za-z0-9]{20,}"
    r"|AIza[0-9A-Za-z_\-]{20,}|xox[abp]-[A-Za-z0-9\-]{10,}|hf_[A-Za-z0-9]{20,}"
    r"|(?i:(?:api[_-]?key|token|secret|password)\s*[=:]\s*)[^\s\"',]{6,})")


def mask(text: str) -> str:
    """EN: hide anything that looks like a key or token. / UA: приховати все, що схоже на ключ чи токен."""
    def rep(m):
        s = m.group(0)
        k = re.match(r"(?i)((?:api[_-]?key|token|secret|password)\s*[=:]\s*)", s)
        return (k.group(1) if k else "") + "***"
    return _SECRET.sub(rep, text)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _blocked(rel: str) -> bool:
    low = rel.lower().replace("\\", "/")
    return any(n in low.split("/")[-1] or ("/" + n + "/") in ("/" + low) for n in NEVER)


# ---------------------------------------------------------------- parsers (pure, tested)
_CRIT = re.compile(r"критик \[(?P<judges>[^\]]*)\]: бали (?P<scores>\[[^\]]*\]|\{[^}]*\}|\S+).*?"
                   r"медіана (?P<median>[0-9.]+|None)\s*→\s*(?P<verdict>ПРИЙНЯТО|на доробку)")


def parse_critic(report: str) -> list:
    """EN: one row per critic verdict in train-report.md. / UA: рядок на кожен вердикт Критика."""
    rows, task = [], ""
    for line in report.splitlines():
        if line.startswith("## ") and " — " in line:
            task = line[3:].split(" — ", 1)[0].strip()
        m = _CRIT.search(line)
        if m:
            judges = [j.strip() for j in m.group("judges").split(",") if j.strip() and j.strip() != "—"]
            med = m.group("median")
            rows.append({"task": task, "judges": judges, "n_judges": len(judges),
                         "scores": m.group("scores"),
                         "median": None if med == "None" else float(med),
                         "accepted": m.group("verdict") == "ПРИЙНЯТО"})
    return rows


def parse_train_status(text: str) -> dict:
    """EN: counts from train-status.json; empty dict if unreadable. / UA: підсумок; порожньо, якщо не читається."""
    try:
        d = json.loads(text)
    except ValueError:
        return {}
    if not isinstance(d, dict):
        return {}
    vals = [v for v in d.values() if isinstance(v, dict)]
    return {"tasks": len(vals), "green": sum(bool(v.get("green")) for v in vals),
            "accepted": sum(bool(v.get("accepted")) for v in vals)}


def parse_master_csv(text: str) -> dict:
    """EN: total tickets and how many need Claude. / UA: усього квитків і скільки потребують Claude."""
    rows = [r for r in csv.DictReader(io.StringIO(text)) if r]
    if not rows:
        return {}
    return {"total": len(rows), "needs_claude": sum((r.get("needs_claude") or "").strip() == "yes" for r in rows)}


def parse_selftest(text: str) -> dict:
    """EN: tests run and the overall verdict of `python -m dante selftest`. / UA: скільки тестів і вердикт."""
    runs = [int(n) for n in re.findall(r"Ran (\d+) tests?", text)]
    verdict = True if "ALL PASSED" in text else (False if "PROBLEMS FOUND" in text else None)
    if not runs and verdict is None:
        return {}
    return {"tests": sum(runs) if runs else None, "all_passed": verdict}


def parse_bench(text: str) -> dict:
    """EN: per-config OK / FAIL / N/A from a bench CSV (N/A = no model answered, not a failure),
    the same summary the old collector kept in training.json.
    UA: OK / FAIL / N/A на кожну конфігурацію з CSV бенча (N/A — жодна модель не відповіла, це не провал)."""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        c = (r.get("config") or "").strip()
        if not c:
            continue
        d = out.setdefault(c, {"OK": 0, "FAIL": 0, "N/A": 0})
        if (r.get("success") or "").strip() == "1":
            d["OK"] += 1
        elif (r.get("llm_failed") or "").strip() == "1":
            d["N/A"] += 1
        else:
            d["FAIL"] += 1
    return out


def _extra_paths(root: Path) -> list:
    """EN: files listed in evidence/extra-sources.txt, only inside root, never secrets.
    UA: файли з evidence/extra-sources.txt, лише всередині кореня, без таємниць."""
    lst = root / EXTRA_LIST
    if not lst.is_file():
        return []
    rr = root.resolve()
    found = []
    for line in _read(lst).splitlines():
        pat = line.strip().replace("\\", "/")
        if not pat or pat.startswith("#") or pat.startswith("/") or ":" in pat or ".." in pat.split("/"):
            continue
        for f in sorted(root.glob(pat)):
            try:
                rel = f.resolve().relative_to(rr).as_posix()
            except (ValueError, OSError):
                continue
            if f.is_file() and not _blocked(rel) and rel not in SOURCES and rel not in found:
                found.append(rel)
            if len(found) >= MAX_EXTRA:
                return found
    return found


def _exit_code(txt: Path):
    first = _read(txt).splitlines()[:1]
    m = re.match(r"EXIT (-?\d+)", first[0]) if first else None
    return int(m.group(1)) if m else None


def job_ledger(root: Path, now: float, window_s: int = 86400) -> list:
    """EN: jobs finished in the last window: name, kind, lane, exit code. No command text.
    UA: завдання, завершені за вікно: назва, вид, смуга, код виходу. Без тексту команди."""
    done, out = root / "inbox" / "done", root / "outbox"
    rows = []
    if not done.is_dir():
        return rows
    for f in sorted(done.glob("*.json")):
        try:
            mt = f.stat().st_mtime
        except OSError:
            continue
        if now - mt > window_s or mt > now + 60:
            continue
        try:
            job = json.loads(_read(f) or "{}")
        except ValueError:
            job = {}
        job = job if isinstance(job, dict) else {}
        kind = "train" if f.name.startswith("zz-train") else (
            ("code" if "run" in (job.get("args") or []) else "dante") if job.get("kind") == "dante" else "cmd")
        lane = str(job.get("lane") or "main").strip().lower() or "main"
        rows.append({"finished": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mt)), "job": f.stem,
                     "kind": kind, "lane": lane, "exit": _exit_code(out / f"{f.stem}.txt")})
    return rows


# ---------------------------------------------------------------- snapshot
def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else round((xs[n // 2 - 1] + xs[n // 2]) / 2, 2)


def _csv_text(rows: list, cols: list) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else (";".join(r[k]) if isinstance(r.get(k), list) else r[k]))
                    for k in cols})
    return buf.getvalue()


def snapshot(root, out, now: float | None = None) -> dict:
    """EN: write today's snapshot and one metrics row; return the metrics row.
    UA: записати сьогоднішній знімок і рядок метрик; повернути рядок метрик."""
    root, out = Path(root), Path(out)
    now = time.time() if now is None else now
    lt = time.localtime(now)
    day = time.strftime("%Y-%m-%d", lt)
    snap = out / "snapshots" / day
    snap.mkdir(parents=True, exist_ok=True)
    manifest = {"date": day, "taken": time.strftime("%Y-%m-%d %H:%M:%S", lt), "root": "<DANTE_ROOT>",
                "files": {}, "missing": []}
    texts = {}
    benches = sorted(root.glob(BENCH_GLOB))
    bench_rel = benches[-1].relative_to(root).as_posix() if benches else None
    wanted = list(SOURCES) + ([bench_rel] if bench_rel else []) + _extra_paths(root)
    for rel in wanted:
        src = root / rel
        if _blocked(rel) or not src.is_file():
            manifest["missing"].append(rel)
            continue
        try:
            if src.stat().st_size > MAX_BYTES:
                manifest["missing"].append(rel + " (too big / завеликий)")
                continue
            mtime = src.stat().st_mtime
        except OSError:
            manifest["missing"].append(rel)
            continue
        text = mask(_read(src))
        texts[rel] = text
        name = rel.replace("/", "__")
        data = text.encode("utf-8")
        (snap / name).write_bytes(data)
        manifest["files"][name] = {"source": rel, "sha256": _sha(data), "bytes": len(data),
                                   "source_modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime))}

    jobs = job_ledger(root, now)
    crit = parse_critic(texts.get("outbox/train-report.md", ""))
    bench = parse_bench(texts.get(bench_rel, "")) if bench_rel in texts else {}
    derived = {
        "jobs.csv": _csv_text(jobs, ["finished", "job", "kind", "lane", "exit"]),
        "training.json": json.dumps(bench, ensure_ascii=False, indent=1),
        "critic.csv": _csv_text([dict(r, date=day) for r in crit],
                                ["date", "task", "n_judges", "judges", "scores", "median", "accepted"]),
    }
    for name, text in derived.items():
        data = text.encode("utf-8")
        (snap / name).write_bytes(data)
        manifest["files"][name] = {"source": "derived / обчислено", "sha256": _sha(data), "bytes": len(data)}

    ts = parse_train_status(texts.get("outbox/train-status.json", "")) if "outbox/train-status.json" in texts else {}
    mc = parse_master_csv(texts.get("evidence/master.csv", "")) if "evidence/master.csv" in texts else {}
    done_dir_ok = (root / "inbox" / "done").is_dir()
    row = {
        "date": day, "time": time.strftime("%H:%M", lt),
        "jobs_done_24h": len(jobs) if done_dir_ok else None,
        "job_errors_24h": sum(1 for j in jobs if j["exit"] not in (0, None)) if done_dir_ok else None,
        "train_tasks": ts.get("tasks"), "train_green": ts.get("green"), "train_accepted": ts.get("accepted"),
        "critic_runs": len(crit) if "outbox/train-report.md" in texts else None,
        "critic_accepted": sum(r["accepted"] for r in crit) if "outbox/train-report.md" in texts else None,
        "critic_median_of_medians": _median([r["median"] for r in crit]),
        "master_tickets_total": mc.get("total"), "master_needs_claude": mc.get("needs_claude"),
        "sources_found": len(texts),
        "selftest_tests": None, "selftest_all_passed": None,
        "bench_ok": sum(v["OK"] for v in bench.values()) if bench else None,
        "bench_fail": sum(v["FAIL"] for v in bench.values()) if bench else None,
        "bench_na": sum(v["N/A"] for v in bench.values()) if bench else None,
        "bench_configs": len(bench) if bench else None,
        # EN: jobs re-queued after a blackout or crash (resume.py adds "-retry") / UA: повтори після відключення
        "jobs_resumed_24h": sum(1 for j in jobs if "-retry" in j["job"]) if done_dir_ok else None,
        "eye_samples": sum(1 for ln in texts["outbox/eye-benchmark.jsonl"].splitlines() if ln.strip())
        if "outbox/eye-benchmark.jsonl" in texts else None,
    }
    st = parse_selftest(texts.get("dante/selftest.txt", ""))
    row["selftest_tests"], row["selftest_all_passed"] = st.get("tests"), st.get("all_passed")
    manifest["metrics"] = row
    mtext = json.dumps(manifest, ensure_ascii=False, indent=1)
    (snap / "MANIFEST.json").write_text(mtext, encoding="utf-8")

    mpath = out / METRICS
    new = not mpath.exists()
    with open(mpath, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        if new:
            w.writerow(METRIC_COLS)
        w.writerow(["" if row[c] is None else row[c] for c in METRIC_COLS])
    return row


def collect(root, max_chars: int = 60000, out=None) -> str:
    """EN: text digest of the newest snapshot for the Publicist (read-only).
    UA: текстовий підсумок найсвіжішого знімка для Публіциста (лише читання)."""
    root = Path(root)
    out = Path(out) if out else root / "evidence-repo"
    parts = []
    mpath = out / METRICS
    if mpath.is_file():
        lines = _read(mpath).splitlines()
        parts.append("## metrics-v2.csv (останні 30 рядків / last 30 rows)\n" + "\n".join(lines[:1] + lines[1:][-30:]))
    snaps = sorted((out / "snapshots").glob("*/MANIFEST.json")) if (out / "snapshots").is_dir() else []
    if snaps:
        m = snaps[-1]
        parts.append(f"## {m.parent.name}/MANIFEST.json\n" + _read(m))
        for n in ("critic.csv", "jobs.csv"):
            parts.append(f"## {m.parent.name}/{n}\n" + _read(m.parent / n)[:8000])
    if not parts:
        parts.append("Збирач доказів ще не робив знімків (python -m dante.evidence). / No evidence snapshots yet.")
    return mask("\n\n".join(parts))[:max_chars]


def _git(args, cwd: Path) -> tuple:
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=300)
    return r.returncode, (r.stdout + r.stderr).strip()


def commit(out, day: str, push: bool = False, say=print) -> bool:
    """EN: commit the snapshot in the evidence repo; push only when asked. Never force.
    UA: коміт знімка в репозиторії доказів; push лише на прохання. Ніколи не force."""
    out = Path(out)
    if not (out / ".git").exists():
        say(f"evidence: {out} is not a git repo, commit skipped / не репозиторій git, коміт пропущено")
        return False
    _git(["add", "-A", "snapshots", METRICS], out)
    code, msg = _git(["commit", "-m", f"evidence {day}"], out)
    if code != 0 and "nothing to commit" not in msg:
        say("evidence: commit failed / коміт не вдався:", msg[-300:])
        return False
    if push:
        code, msg = _git(["push"], out)
        if code != 0:
            say("evidence: push failed / push не вдався:", msg[-300:])
            return False
    return True


def main(argv=None) -> int:
    from dante.paths import ROOT
    ap = argparse.ArgumentParser(description="DANTE evidence collector / Збирач доказів")
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--out", default=None, help="evidence repo folder (default <root>\\evidence-repo)")
    ap.add_argument("--commit", action="store_true")
    ap.add_argument("--push", action="store_true", help="only with the owner's yes / лише з «так» власника")
    a = ap.parse_args(argv)
    root = Path(a.root)
    out = Path(a.out) if a.out else root / "evidence-repo"
    row = snapshot(root, out)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("evidence snapshot / знімок доказів:", json.dumps(row, ensure_ascii=False))
    if a.commit or a.push:
        commit(out, row["date"], push=a.push)
    return 0


if __name__ == "__main__":
    sys.exit(main())
