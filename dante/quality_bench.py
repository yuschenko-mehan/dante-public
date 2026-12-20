"""Quality bench: the same 25 tasks after every change, so a version is compared by numbers, not by feel.
Вимірювання якості: ті самі 25 задач після кожної зміни, щоб версії порівнювались числами, а не враженням.

EN (Claude, 2026-12-20):
- tasks: bench/quality/tasks (exercism/python, MIT; 12 easy + 13 hard from the Aider polyglot selection);
- `check`   — no models: every reference solution passes its tests and the tests fail without a solution;
- `run`     — runs dante.bench.run_bench (free models only, it refuses paid ones) and writes quality-<stamp>.json:
              DANTE commit, branch, models, solved / measured / N/A, average time, solved per tier;
- `compare` — two summaries side by side.
Results go to C:\\DANTE\\bench\\quality-results, NOT bench\\results: routing.py reads bench\\results to order the
models, and this bench must not change that order by itself.
UA:
- `check`   — без моделей: зразкове рішення проходить тести, а без рішення тести падають;
- `run`     — проганяє dante.bench.run_bench (лише безкоштовні моделі) і пише підсумок версії;
- `compare` — порівняння двох підсумків.
Результати — у C:\\DANTE\\bench\\quality-results, а не в bench\\results, щоб не міняти порядок моделей.

Usage / Запуск (in C:\\DANTE\\dante):
    python -m dante.quality_bench check
    python -m dante.quality_bench run --models groq,gemini --tier easy
    python -m dante.quality_bench compare OLD.json NEW.json
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TASKS_DIR = REPO / "bench" / "quality" / "tasks"
MANIFEST = REPO / "bench" / "quality" / "manifest.json"
RESULTS_DIR = REPO.parent / "bench" / "quality-results"     # C:\DANTE\bench\quality-results


@dataclass
class Task:
    name: str
    module: str
    dir: Path


@dataclass
class Check:
    task: str
    ok: bool
    detail: str = ""


def load_tasks(tasks_dir: Path = TASKS_DIR) -> list[Task]:
    """EN: every folder with task.txt and tests/; module = the name in reference/ (or from the tests' file name).
       UA: кожна папка з task.txt і tests/."""
    out = []
    for d in sorted(p for p in Path(tasks_dir).iterdir() if p.is_dir()):
        refs = sorted((d / "reference").glob("*.py")) if (d / "reference").is_dir() else []
        tests = sorted((d / "tests").glob("test_*.py")) if (d / "tests").is_dir() else []
        module = refs[0].stem if refs else (tests[0].stem[5:] if tests else d.name.replace("-", "_"))
        out.append(Task(d.name, module, d))
    return out


def tiers(manifest: Path = MANIFEST) -> dict[str, str]:
    try:
        return {t["task"]: t["tier"] for t in json.loads(manifest.read_text(encoding="utf-8"))["tasks"]}
    except Exception:
        return {}


def _unittest(work: Path, timeout: int) -> subprocess.CompletedProcess:
    # EN: the same command the bench uses / UA: та сама команда, що й у бенчі
    return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=work,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def check_task(t: Task, timeout: int = 120) -> Check:
    if not (t.dir / "task.txt").is_file() or not (t.dir / "task.txt").read_text(encoding="utf-8").strip():
        return Check(t.name, False, "task.txt missing or empty / немає task.txt")
    tests = sorted((t.dir / "tests").glob("test_*.py"))
    if not tests:
        return Check(t.name, False, "no tests/test_*.py / немає тестів")
    ref = t.dir / "reference" / f"{t.module}.py"
    if not ref.is_file():
        return Check(t.name, False, "no reference solution / немає зразкового рішення")
    with tempfile.TemporaryDirectory(prefix="dante-quality-") as tmp:
        work = Path(tmp)
        shutil.copytree(t.dir / "tests", work / "tests")
        try:
            bare = _unittest(work, timeout)
        except subprocess.TimeoutExpired:
            bare = None
        if bare is not None and bare.returncode == 0:
            return Check(t.name, False, "tests pass without a solution / тести проходять без рішення")
        shutil.copyfile(ref, work / ref.name)
        try:
            good = _unittest(work, timeout)
        except subprocess.TimeoutExpired:
            return Check(t.name, False, "reference timed out / зразок завис")
        if good.returncode != 0:
            return Check(t.name, False, "reference fails its tests / зразок не проходить: " + good.stderr[-400:])
    return Check(t.name, True)


def check_tasks(tasks_dir: Path = TASKS_DIR) -> list[Check]:
    return [check_task(t) for t in load_tasks(tasks_dir)]


def summarize(csv_path: Path, tier_of: dict[str, str] | None = None) -> dict:
    """EN: per config: solved / measured / N/A, average seconds, solved per tier. N/A = no model answered.
       UA: по кожній конфігурації: пройшло / виміряно / N/A, середній час, по рівнях."""
    tier_of = tier_of or {}
    with Path(csv_path).open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out: dict[str, dict] = {}
    for r in rows:
        c = out.setdefault(r["config"], {"solved": 0, "measured": 0, "na": 0, "seconds": 0.0, "runs": 0,
                                         "by_tier": {}})
        c["runs"] += 1
        c["seconds"] += float(r["seconds"] or 0)
        ok = r["success"] in ("1", "True", "true")
        if r["llm_failed"] in ("1", "True", "true") and not ok:
            c["na"] += 1
            continue
        c["measured"] += 1
        c["solved"] += int(ok)
        t = c["by_tier"].setdefault(tier_of.get(r["task"], "other"), {"solved": 0, "measured": 0})
        t["measured"] += 1
        t["solved"] += int(ok)
    for c in out.values():
        c["avg_seconds"] = round(c.pop("seconds") / c["runs"], 2) if c["runs"] else 0.0
    return out


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                              timeout=20).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def run(models: list[str], settings=None, tasks_dir: Path = TASKS_DIR, out_dir: Path = RESULTS_DIR,
        tier: str | None = None, repeats: int = 1, team: bool = False, runner=None) -> Path:
    """EN: run the bench on the quality tasks and write quality-<stamp>.json next to the bench CSV.
       UA: прогнати бенч на задачах якості й записати підсумок версії поруч із CSV."""
    if runner is None:
        from dante.bench import run_bench as runner
    if settings is None:
        from dante.config import load_settings
        settings = load_settings(Path("dante.toml"))
    tier_of = tiers()
    chosen = [t for t in load_tasks(tasks_dir) if tier is None or tier_of.get(t.name) == tier]
    if not chosen:
        raise ValueError(f"No tasks for tier {tier!r}")
    with tempfile.TemporaryDirectory(prefix="dante-quality-set-") as tmp:
        # EN: only task.txt + tests/ go to the bench; reference/ never reaches a model.
        # UA: у бенч ідуть лише task.txt і tests/; reference/ моделі не бачать.
        for t in chosen:
            dst = Path(tmp) / t.name
            shutil.copytree(t.dir / "tests", dst / "tests")
            shutil.copyfile(t.dir / "task.txt", dst / "task.txt")
        md = runner(Path(tmp), Path(out_dir), settings, list(models), include_team=team, repeats=repeats)
    csv_path = Path(md).with_suffix(".csv")
    data = {
        "dante_commit": _git("rev-parse", "--short", "HEAD"),
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "dirty": _git("status", "--porcelain") not in ("", "unknown"),
        "when": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "python": platform.python_version(),
        "models": list(models),
        "tier": tier or "all",
        "repeats": repeats,
        "tasks": [t.name for t in chosen],
        "csv": csv_path.name,
        "configs": summarize(csv_path, tier_of),
    }
    out = csv_path.with_name(csv_path.stem.replace("bench-", "quality-") + ".json")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def compare(old: Path, new: Path) -> str:
    a = json.loads(Path(old).read_text(encoding="utf-8"))
    b = json.loads(Path(new).read_text(encoding="utf-8"))
    lines = [f"# DANTE quality: {a.get('dante_commit', '?')} -> {b.get('dante_commit', '?')}", "",
             "| Config | Old | New | Delta | Avg s old -> new |", "|---|---|---|---|---|"]
    for c in dict.fromkeys(list(a.get("configs", {})) + list(b.get("configs", {}))):
        x, y = a.get("configs", {}).get(c), b.get("configs", {}).get(c)
        old_s = f"{x['solved']}/{x['measured']}" if x else "-"
        new_s = f"{y['solved']}/{y['measured']}" if y else "-"
        delta = f"{y['solved'] - x['solved']:+d}" if x and y else "-"
        secs = f"{x['avg_seconds'] if x else '-'} -> {y['avg_seconds'] if y else '-'}"
        lines.append(f"| {c} | {old_s} | {new_s} | {delta} | {secs} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m dante.quality_bench", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="check the task set without models / перевірити набір без моделей")
    r = sub.add_parser("run", help="run the bench with free models / прогнати з безкоштовними моделями")
    r.add_argument("--models", required=True, help="comma-separated free models, e.g. groq,gemini")
    r.add_argument("--tier", choices=["easy", "hard"])
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--team", action="store_true", help="also the team of all models / ще й бригада")
    r.add_argument("--config", default="dante.toml")
    r.add_argument("--out", help="results folder (default C:\\DANTE\\bench\\quality-results)")
    c = sub.add_parser("compare", help="compare two quality-*.json / порівняти два підсумки")
    c.add_argument("old")
    c.add_argument("new")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        report = check_tasks()
        for x in report:
            print(f"{'OK  ' if x.ok else 'FAIL'} {x.task} {x.detail}")
        bad = [x for x in report if not x.ok]
        print(f"{len(report) - len(bad)}/{len(report)} tasks valid / задач цілі")
        return 1 if bad or not report else 0
    if a.cmd == "run":
        from dante.config import load_settings
        models = [m.strip() for m in a.models.split(",") if m.strip()]
        try:
            path = run(models, load_settings(Path(a.config)), out_dir=Path(a.out) if a.out else RESULTS_DIR,
                       tier=a.tier, repeats=a.repeats, team=a.team)
        except ValueError as e:
            print(e)
            return 2
        print(json.dumps(json.loads(path.read_text(encoding="utf-8"))["configs"], ensure_ascii=False, indent=2))
        print(f"Summary / Підсумок: {path}")
        return 0
    print(compare(Path(a.old), Path(a.new)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
