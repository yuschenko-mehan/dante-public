"""DANTE Commandant: clears out OLD Claude/DANTE working files, only with the critic's approval.
Nothing is deleted: approved items are MOVED into an archive folder with a manifest, so everything can be restored.
Комендант Данте: прибирає СТАРІ робочі файли Claude/Данте лише за згодою критика.
Нічого не видаляється: схвалене ПЕРЕНОСИТЬСЯ в архів із маніфестом, усе можна повернути."""
import json, re, shutil, time
from dataclasses import dataclass, asdict
from pathlib import Path

DAY = 86400.0
# Never touched, whatever the age / Ніколи не чіпати, хоч який вік
PROTECT_PARTS = {"knowledge", "public", "fonts", ".git", "keys", "_archive"}
PROTECT_NAMES = re.compile(r"(keys?\.txt|panel-token\.txt|.*\.toml|pult\.log|watchdog\.log|durations\.json|"
                           r"eye-benchmark\.jsonl|net\.status|.*\.heartbeat|week-report\.md|progress-pos\.json)$", re.I)


@dataclass
class Candidate:
    path: str
    size: int
    age_days: float
    reason: str


def _age(p: Path, now: float) -> float:
    return (now - p.stat().st_mtime) / DAY


def _size(p: Path) -> int:
    return p.stat().st_size if p.is_file() else sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def _protected(p: Path, root: Path) -> bool:
    rel = p.relative_to(root).parts
    if any(part.lower() in PROTECT_PARTS for part in rel):
        return True
    if PROTECT_NAMES.match(p.name):
        return True
    # DANTE's own code: only __pycache__ inside it may go / код Данте: лише __pycache__
    if rel and rel[0].lower() == "dante" and "__pycache__" not in rel:
        return True
    return False


def scan(root, now=None) -> list:
    """Find old working files under root (normally C:\\DANTE). Rules (age in days):
    proby/ref-fix* and proby/practice-* folders > 3; outbox/*.txt > 14; outbox/*.png > 7; inbox/done/*.json > 14;
    any __pycache__ folder (any age). Protected paths are skipped.
    Знайти старі робочі файли за правилами; захищене пропускається."""
    root = Path(root)
    now = time.time() if now is None else now
    out = []

    def add(p, reason):
        if p.exists() and not _protected(p, root):
            out.append(Candidate(str(p), _size(p), round(_age(p, now), 1), reason))

    proby = root / "proby"
    if proby.is_dir():
        for d in proby.iterdir():
            if d.is_dir() and (d.name.startswith("ref-fix") or d.name.startswith("practice-")) and _age(d, now) > 3:
                add(d, "old reference/practice folder / старий еталон чи тренування")
    outbox = root / "outbox"
    if outbox.is_dir():
        for f in outbox.iterdir():
            if f.is_file() and f.suffix.lower() == ".txt" and _age(f, now) > 14:
                add(f, "old job result / старий результат завдання")
            elif f.is_file() and f.suffix.lower() == ".png" and _age(f, now) > 7:
                add(f, "old screenshot / старий знімок")
    done = root / "inbox" / "done"
    if done.is_dir():
        for f in done.iterdir():
            if f.is_file() and f.suffix.lower() == ".json" and _age(f, now) > 14:
                add(f, "old processed job / старе виконане завдання")
    for d in root.rglob("__pycache__"):
        if d.is_dir():
            add(d, "Python cache / кеш Python")
    out.sort(key=lambda c: c.path)
    return out


def referenced(cands, code_roots) -> set:
    """Paths whose folder/file NAME is mentioned in any .py/.cmd/.bat/.ps1/.json code file under code_roots
    (still in use - keep). Шляхи, чию назву згадує код (ще потрібні — лишити)."""
    texts = []
    for r in code_roots:
        r = Path(r)
        if r.is_dir():
            for f in r.rglob("*"):
                if f.is_file() and f.suffix.lower() in (".py", ".cmd", ".bat", ".ps1", ".json") \
                        and "__pycache__" not in f.parts:
                    try:
                        texts.append(f.read_text(encoding="utf-8", errors="ignore"))
                    except OSError:
                        pass
    blob = "\n".join(texts)
    used = set()
    for c in cands:
        name = Path(c.path).name
        if name != "__pycache__" and name in blob:
            used.add(c.path)
    return used


CRITIC_SYS = ("Ти критик-комендант Данте. Для кожного шляху скажи \"yes\" (можна перенести в архів) або \"no\" (лишити). "
              "Кажи \"no\", якщо це може бути потрібне: ключі, налаштування, знання, код, що використовується, свіжі звіти. "
              "Відповідай ЛИШЕ JSON-об'єктом {\"шлях\": \"yes\"|\"no\"}.")


def ask_critic(cands, llm, chunk=40) -> set:
    """Only paths the critic answered exactly "yes" are approved; any error approves nothing for that chunk.
    Схвалено лише те, на що критик відповів «yes»; помилка — нічого не схвалено."""
    ok = set()
    for i in range(0, len(cands), chunk):
        part = cands[i:i + chunk]
        user = "\n".join(f"{c.path} | {c.size} B | {c.age_days} дн. | {c.reason}" for c in part)
        try:
            txt = llm.complete(CRITIC_SYS, user).content
            m = re.search(r"\{.*\}", txt, re.S)
            ans = json.loads(m.group(0)) if m else {}
        except Exception:
            continue
        for c in part:
            if str(ans.get(c.path, "")).strip().lower() == "yes":
                ok.add(c.path)
    return ok


def apply(paths, root, archive_root, now=None) -> Path:
    """Move approved paths into archive_root/<YYYY-MM-DD_HHMMSS>/<path relative to root>, write manifest.json
    [{"from": original, "to": archived}], return the manifest path. Перенести схвалене в архів із маніфестом."""
    root, archive_root = Path(root), Path(archive_root)
    now = time.time() if now is None else now
    batch = archive_root / time.strftime("%Y-%m-%d_%H%M%S", time.localtime(now))
    batch.mkdir(parents=True, exist_ok=True)
    moved = []
    for p in sorted(paths):
        src = Path(p)
        if not src.exists():
            continue
        dst = batch / src.relative_to(root)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        moved.append({"from": str(src), "to": str(dst)})
    man = batch / "manifest.json"
    man.write_text(json.dumps(moved, ensure_ascii=False, indent=1), encoding="utf-8")
    return man


def restore(manifest) -> int:
    """Move everything from a manifest back; returns how many came back. Повернути все з маніфесту."""
    n = 0
    for e in json.loads(Path(manifest).read_text(encoding="utf-8")):
        src, dst = Path(e["to"]), Path(e["from"])
        if src.exists() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            n += 1
    return n


def run(root, archive_root, llm=None, code_roots=(), dry_run=True, now=None) -> dict:
    """Whole round: scan -> drop referenced -> critic -> (apply unless dry_run). Without llm nothing is approved.
    Увесь цикл: пошук -> відкинути потрібне коду -> критик -> перенесення (якщо не dry_run)."""
    cands = scan(root, now=now)
    used = referenced(cands, code_roots)
    cands = [c for c in cands if c.path not in used]
    approved = ask_critic(cands, llm) if llm is not None else set()
    res = {"candidates": [asdict(c) for c in cands], "kept_in_use": sorted(used), "approved": sorted(approved),
           "manifest": None}
    if approved and not dry_run:
        res["manifest"] = str(apply(approved, root, archive_root, now=now))
    return res
