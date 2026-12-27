"""mentor.py — the Mentor (Наставник) of DANTE: turns DANTE's own work into training data and decides,
only through numbers and the Critic, whether a retrained model may replace the old one.

mentor.py — Наставник Данте: перетворює власну роботу Данте на дані для навчання і вирішує лише за числами
й Критиком, чи може донавчена модель замінити стару.

EN, three parts:
  1. capture  — the Workspace calls note_draft() after every attempt it writes and flush() at commit_point
                (the attempt passed) or rollback. Off unless DANTE_MENTOR_CAPTURE=1 or <root>/mentor/capture.on
                exists. Secrets are hidden, files are cut at 20 000 chars. Nothing leaves the PC.
  2. build    — joins captured drafts with the audit log (task text, failing test output, Critic score) and writes
                <root>/mentor/dataset/: sft.jsonl (task -> accepted answer), dpo.jsonl (rejected vs accepted),
                critic.jsonl (code -> score, to train a small "junior critic"). Only pairs the Critic scored
                >= min_score (default 8) go into sft/dpo.
  3. gate     — compares a candidate model's bench result with the current one. It only writes a PROPOSAL
                (outbox/mentor-proposal.json); switching the model is still the author's "так".
UA, три частини:
  1. запис    — Workspace кличе note_draft() після кожної записаної спроби і flush() при commit_point (спроба
                пройшла) чи відкаті. Вимкнено, доки немає DANTE_MENTOR_CAPTURE=1 або файлу <root>/mentor/capture.on.
                Секрети приховано, файли обрізано до 20 000 символів. Нічого не виходить з ПК.
  2. збірка   — зводить чернетки з журналом audit (текст задачі, вивід тесту, що впав, оцінка Критика) і пише
                <root>/mentor/dataset/: sft.jsonl, dpo.jsonl, critic.jsonl. У sft/dpo лише пари з оцінкою Критика
                >= min_score (типово 8).
  3. ворота   — порівнює результат кандидата на наборі задач із поточною моделлю. Пише лише ПРОПОЗИЦІЮ;
                заміна моделі — тільки з «так» автора.

Use / як запустити:
    python -m dante.mentor status                      # how many pairs, is it enough
    python -m dante.mentor build [--min-score 8]       # write the dataset
    python -m dante.mentor gate --baseline a.json --candidate b.json
    python -m dante.mentor modelfile --gguf dante-4b.gguf --name dante-coder-4b-m
Training itself runs on a free cloud GPU (Kaggle/Colab): tools/mentor_train_kaggle.py.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from dante.library import redact
from dante.library import find_root

MAX_FILE_CHARS = 20_000
MIN_PAIRS_FOR_TRAINING = 300      # below this a LoRA mostly memorises / менше — LoRA переважно завчає
JOIN_WINDOW_S = 10.0              # commit_point -> audit task_success are logged within a moment


def mentor_dir(root: Path | None = None) -> Path:
    return (Path(root) if root else find_root()) / "mentor"


def capture_enabled(root: Path | None = None, env: dict | None = None) -> bool:
    env = os.environ if env is None else env
    if env.get("DANTE_MENTOR_CAPTURE", "").strip() == "1":
        return True
    if env.get("DANTE_MENTOR_CAPTURE", "").strip() == "0":
        return False
    return (mentor_dir(root) / "capture.on").exists()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds")


def _parse_ts(s: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- 1. capture (called by Workspace)

def _is_temp(ws: Any) -> bool:
    """EN: workspaces in the temp folder are tests or scratch runs: never data.
    UA: робочі теки в тимчасовій теці — тести чи чернетки, не дані."""
    import tempfile
    try:
        return Path(str(getattr(ws, "root", ""))).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    except (OSError, ValueError):
        return False


def note_draft(ws: Any, edits: Iterable[Any], root: Path | None = None, allow_temp: bool = False) -> None:
    """EN: remember one written attempt on the workspace object. Never raises.
    UA: запам'ятати одну записану спробу на об'єкті workspace. Ніколи не кидає винятків."""
    try:
        if not capture_enabled(root) or (_is_temp(ws) and not allow_temp
                                         and os.environ.get("DANTE_MENTOR_TEMP") != "1"):
            return
        files = {}
        for e in edits:
            text = str(getattr(e, "content", ""))
            files[str(getattr(e, "path", "?"))] = redact(text[:MAX_FILE_CHARS])
        drafts = getattr(ws, "_mentor_drafts", None)
        if drafts is None:
            drafts = []
            setattr(ws, "_mentor_drafts", drafts)
        drafts.append({"ts": _iso(_now()), "files": files})
    except Exception:
        pass


def flush(ws: Any, outcome: str, root: Path | None = None) -> Path | None:
    """EN: write the remembered attempts as one session (outcome accepted|rolled_back). Never raises.
    UA: записати запам'ятовані спроби як одну сесію. Ніколи не кидає винятків."""
    try:
        drafts = getattr(ws, "_mentor_drafts", None)
        if not drafts:
            return None
        setattr(ws, "_mentor_drafts", [])
        if not capture_enabled(root):
            return None
        now = _now()
        out = mentor_dir(root) / "drafts" / f"{now:%Y-%m-%d}.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": _iso(now), "project": Path(str(getattr(ws, "root", "?"))).name, "outcome": outcome,
               "drafts": drafts}
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return out
    except Exception:
        return None


# ---------------------------------------------------------------- 2. build the dataset

def read_jsonl(path: Path) -> list[dict]:
    out = []
    try:
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                out.append(item)
    except OSError:
        pass
    return out


def load_sessions(root: Path | None = None) -> list[dict]:
    d = mentor_dir(root) / "drafts"
    out = []
    for p in sorted(d.glob("*.jsonl")) if d.is_dir() else []:
        out.extend(r for r in read_jsonl(p) if r.get("drafts"))
    return out


def load_runs(audit_dir: Path) -> list[dict]:
    """EN: one dict per audit file: task, test command, events. UA: по словнику на файл журналу."""
    runs = []
    for p in sorted(Path(audit_dir).glob("*.jsonl")) if Path(audit_dir).is_dir() else []:
        events = read_jsonl(p)
        if not events:
            continue
        # one file may hold several tasks (missions): split at task_start / один файл може мати кілька задач
        cur: dict | None = None
        for ev in events:
            if ev.get("event") == "task_start":
                if cur:
                    runs.append(cur)
                cur = {"file": p.name, "task": ev.get("task", ""), "test_command": ev.get("test_command", ""),
                       "events": []}
            if cur is not None:
                cur["events"].append(ev)
        if cur:
            runs.append(cur)
    return runs


def _critic_score(events: list[dict]) -> float | None:
    for ev in events:
        if ev.get("event") == "critic_panel" and ev.get("median") is not None:
            try:
                return float(ev["median"])
            except (TypeError, ValueError):
                return None
        if ev.get("event") == "critic" and ev.get("score") is not None:
            try:
                return float(ev["score"])
            except (TypeError, ValueError):
                return None
    return None


def match_run(session: dict, runs: list[dict]) -> dict | None:
    """EN: the run whose task_success came right after this session was accepted.
    UA: прогін, у якого task_success записано одразу після прийняття цієї сесії."""
    t = _parse_ts(session.get("ts", ""))
    if t is None:
        return None
    best, best_gap = None, None
    for run in runs:
        for ev in run["events"]:
            if ev.get("event") != "task_success":
                continue
            te = _parse_ts(ev.get("ts", ""))
            if te is None:
                continue
            gap = (te - t).total_seconds()
            if -1.0 <= gap <= JOIN_WINDOW_S and (best_gap is None or abs(gap) < best_gap):
                best, best_gap = run, abs(gap)
    return best


def render_answer(files: dict[str, str]) -> str:
    """EN: an answer in DANTE's edit format. UA: відповідь у форматі редагувань Данте."""
    return "\n".join(f"=== FILE: {p} ===\n{c.rstrip()}\n=== END FILE ===" for p, c in sorted(files.items()))


def _failures(events: list[dict]) -> dict[int, str]:
    out = {}
    for ev in events:
        if ev.get("event") == "test_run" and ev.get("exit_code") not in (0, None):
            out[int(ev.get("attempt", 0) or 0)] = str(ev.get("output_tail", ""))[-1500:]
    return out


def _attempts_with_files(events: list[dict]) -> list[int]:
    return [int(ev.get("attempt", 0) or 0) for ev in events if ev.get("event") == "files_written"]


SFT_SYSTEM = ("You are DANTE, a careful software engineer. Change the project so that the task is done and the test "
              "command passes. Answer only with === FILE: ... === blocks.")


def build_examples(sessions: list[dict], runs: list[dict], min_score: float = 8.0,
                   allow_unscored: bool = False) -> dict[str, list[dict]]:
    """EN: sft / dpo / critic examples. UA: приклади для sft / dpo / critic."""
    sft, dpo, crit = [], [], []
    for s in sessions:
        if s.get("outcome") != "accepted":
            continue
        run = match_run(s, runs)
        if run is None:
            continue
        score = _critic_score(run["events"])
        drafts = s["drafts"]
        accepted = render_answer(drafts[-1].get("files", {}))
        task = redact(str(run.get("task", "")))
        prompt = f"TASK:\n{task}\n\nTEST COMMAND (must pass): {run.get('test_command', '')}\n"
        if score is not None:
            crit.append({"task": task, "code": accepted, "score": score, "accepted": score >= min_score})
        ok = (score is not None and score >= min_score) or (score is None and allow_unscored)
        if not ok:
            continue
        sft.append({"messages": [{"role": "system", "content": SFT_SYSTEM},
                                 {"role": "user", "content": prompt},
                                 {"role": "assistant", "content": accepted}],
                    "meta": {"score": score, "project": s.get("project", ""), "attempts": len(drafts)}})
        fails = _failures(run["events"])
        attempts = _attempts_with_files(run["events"])
        for i, d in enumerate(drafts[:-1]):
            rejected = render_answer(d.get("files", {}))
            if rejected == accepted:
                continue
            att = attempts[i] if i < len(attempts) else None
            dpo.append({"prompt": prompt, "chosen": accepted, "rejected": rejected,
                        "rejected_test_output": fails.get(att, "") if att is not None else "",
                        "meta": {"score": score, "project": s.get("project", "")}})
    return {"sft": sft, "dpo": dpo, "critic": crit}


def write_dataset(examples: dict[str, list[dict]], out_dir: Path) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, rows in examples.items():
        with (out_dir / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        counts[name] = len(rows)
    (out_dir / "README.txt").write_text(
        "Дані Наставника Данте. Лише локальні дані автора, секрети приховано.\n"
        "sft.jsonl — задача -> прийнята відповідь (для LoRA); dpo.jsonl — відкинута vs прийнята;\n"
        "critic.jsonl — код -> оцінка Критика (для малого «молодшого критика»).\n"
        f"Зібрано: {_iso(_now())}; {json.dumps(counts, ensure_ascii=False)}\n", encoding="utf-8")
    return counts


def readiness(counts: dict[str, int]) -> str:
    n = counts.get("sft", 0)
    if n >= MIN_PAIRS_FOR_TRAINING:
        return f"Готово до донавчання: {n} прийнятих прикладів (поріг {MIN_PAIRS_FOR_TRAINING})."
    return (f"Ще рано донавчати: {n} прийнятих прикладів з потрібних ~{MIN_PAIRS_FOR_TRAINING}. "
            "Збирайте далі (capture.on) і повторіть пізніше.")


# ---------------------------------------------------------------- 3. gate: only numbers and the Critic

def gate(baseline: dict, candidate: dict, margin: int = 1, critic_min: float = 8.0) -> dict:
    """EN: may the candidate replace the baseline? Inputs: {"model", "passed", "total", "critic_median"}.
    Yes only if both ran the SAME number of tasks, the candidate passes at least `margin` more tasks
    (or the same number with a higher Critic median), and its Critic median is >= critic_min.
    UA: чи може кандидат замінити поточну модель? Так лише якщо однакова кількість задач, кандидат пройшов
    щонайменше на `margin` більше (або стільки ж, але з вищою медіаною Критика) і медіана Критика >= critic_min."""
    def num(d, k):
        try:
            return float(d.get(k))
        except (TypeError, ValueError):
            return None
    bp, bt, cp, ct = num(baseline, "passed"), num(baseline, "total"), num(candidate, "passed"), num(candidate, "total")
    bc, cc = num(baseline, "critic_median"), num(candidate, "critic_median")
    reasons = []
    if None in (bp, bt, cp, ct) or not bt:
        return {"accept": False, "reasons": ["неповні дані заміру / incomplete bench data"]}
    if bt != ct:
        return {"accept": False, "reasons": [f"різна кількість задач: {int(bt)} проти {int(ct)}"]}
    if cc is None or cc < critic_min:
        reasons.append(f"медіана Критика {cc} нижче порогу {critic_min}")
    better = cp >= bp + margin or (cp == bp and cc is not None and bc is not None and cc > bc)
    if not better:
        reasons.append(f"кандидат пройшов {int(cp)} з {int(ct)}, поточна {int(bp)}: недостатньо краще (запас {margin})")
    return {"accept": not reasons, "reasons": reasons or [f"краще: {int(cp)} проти {int(bp)} з {int(ct)}"],
            "baseline": baseline.get("model", ""), "candidate": candidate.get("model", "")}


def write_proposal(verdict: dict, outbox: Path) -> Path:
    outbox.mkdir(parents=True, exist_ok=True)
    p = outbox / "mentor-proposal.json"
    data = dict(verdict, ts=_iso(_now()),
                note="Лише пропозиція. Модель не замінено: заміна — тільки з «так» Миколи. / Proposal only.")
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def modelfile(gguf: str, temperature: float = 0.2, num_ctx: int = 8192) -> str:
    """EN: Ollama Modelfile for a trained GGUF. UA: Modelfile Ollama для донавченої моделі."""
    return (f"FROM ./{Path(gguf).name}\nPARAMETER temperature {temperature}\nPARAMETER num_ctx {num_ctx}\n"
            f'SYSTEM """{SFT_SYSTEM}"""\n')


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dante.mentor", description="Наставник Данте / DANTE's Mentor")
    ap.add_argument("--root", help="Dante root (default: found automatically)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("status", "build"):
        p = sub.add_parser(name)
        p.add_argument("--audit", help="audit folder (default <root>/dante/audit and <root>/audit)")
        p.add_argument("--min-score", type=float, default=8.0)
        p.add_argument("--allow-unscored", action="store_true")
    g = sub.add_parser("gate")
    g.add_argument("--baseline", required=True)
    g.add_argument("--candidate", required=True)
    g.add_argument("--margin", type=int, default=1)
    g.add_argument("--critic-min", type=float, default=8.0)
    m = sub.add_parser("modelfile")
    m.add_argument("--gguf", required=True)
    m.add_argument("--name", default="dante-coder-mentor")
    args = ap.parse_args(argv)
    root = Path(args.root) if args.root else find_root()

    if args.cmd in ("status", "build"):
        audit_dirs = [Path(args.audit)] if args.audit else [root / "dante" / "audit", root / "audit"]
        runs = [r for d in audit_dirs for r in load_runs(d)]
        sessions = load_sessions(root)
        ex = build_examples(sessions, runs, args.min_score, args.allow_unscored)
        counts = {k: len(v) for k, v in ex.items()}
        state = "увімкнено" if capture_enabled(root) else "ВИМКНЕНО (створіть mentor\\capture.on)"
        print(f"Наставник: запис {state}; сесій {len(sessions)}, прогонів у журналі {len(runs)}; "
              f"прикладів sft {counts['sft']}, dpo {counts['dpo']}, critic {counts['critic']}.")
        if args.cmd == "build":
            out = mentor_dir(root) / "dataset"
            write_dataset(ex, out)
            print(f"Записано в {out}")
        print(readiness(counts))
        return 0
    if args.cmd == "gate":
        verdict = gate(json.loads(Path(args.baseline).read_text(encoding="utf-8")),
                       json.loads(Path(args.candidate).read_text(encoding="utf-8")), args.margin, args.critic_min)
        p = write_proposal(verdict, root / "outbox")
        print(("ТАК, кандидат кращий: " if verdict["accept"] else "НІ: ") + "; ".join(verdict["reasons"]))
        print(f"Пропозиція: {p} (модель не замінено)")
        return 0
    print(modelfile(args.gguf))
    print(f"# потім: ollama create {args.name} -f Modelfile   (лише з «так» Миколи)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
