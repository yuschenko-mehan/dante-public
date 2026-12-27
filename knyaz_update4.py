"""Update Knyaz-ant from GitHub with pure Python (no git, no PowerShell — both fail on this laptop).
Оновлення Князя-мурахи з GitHub чистим Python (git і PowerShell на цьому ноуті падають)."""
import io, os, re, shutil, subprocess, sys, time, urllib.request, zipfile, json
from pathlib import Path
# EN: Dante root (today C:\DANTE): DANTE_ROOT, or the folder of this script if it sits next to
#     <root>\dante, or the folder above the repo. UA: корінь Данте: DANTE_ROOT, або тека цього скрипта,
#     якщо він лежить поруч із <root>\dante, або тека над репозиторієм. Див. dante/paths.py.
def _dante_root():
    import os as _o
    from pathlib import Path as _P
    v = (_o.environ.get("DANTE_ROOT") or "").strip().strip('"')
    if v:
        return _P(v)
    here = _P(__file__).resolve().parent
    return here if (here / "dante" / "dante" / "__init__.py").is_file() else here.parent


ROOT = _dante_root()
BASE = ROOT; PKG = BASE / "dante"; LOG = BASE / "outbox" / "knyaz-upd4-log.txt"
L = []
def log(m):
    L.append(f"{time.strftime('%H:%M:%S')} {m}"); LOG.write_text("\n".join(L), encoding="utf-8")

# EN: never taken from the zip. UA: ніколи не беремо з zip.
KEEP = {"keys.txt", "instance.txt"}
# EN: this laptop's own state: kept when it exists, written from the zip only when missing (same list as
#     dante/updater.py KEEP). UA: власний стан ноутбука: лишаємо, якщо є; з zip — лише коли файлу нема.
KEEP_IF_PRESENT = {"dante.toml", "models.json", "lessons.json", "idle.json", "contest.json", "settings.json",
                   "github.json", "update.json", "contest-usage.json", "critic.json", "ui.json",
                   "progress-pos.json", "hw.json", "train.last"}
# EN: scripts the guard runs from C:\DANTE, outside the repo folder; refreshed after a good update.
# UA: скрипти, які сторож запускає з C:\DANTE поза текою репозиторію; оновлюємо після вдалого оновлення.
RUN_FROM_BASE = ("knyaz_update4.py", "knyaz_guard.py")


def should_copy(rel: str, dst: Path) -> bool:
    """EN: may the zip entry `rel` overwrite `dst`? UA: чи можна файлом `rel` із zip замінити `dst`?"""
    if not rel or rel.endswith("/") or "/.git/" in "/" + rel or "__pycache__" in rel:
        return False
    name = Path(rel).name
    if name in KEEP:
        return False
    if name in KEEP_IF_PRESENT and dst.exists():
        return False
    return True


def refresh_base_scripts(pkg: Path, base: Path) -> list:
    """EN: copy the guard's scripts from the repo folder to C:\\DANTE. UA: копіюємо скрипти сторожа в C:\\DANTE."""
    done = []
    for name in RUN_FROM_BASE:
        src = pkg / name
        if src.is_file():
            shutil.copyfile(src, base / name)
            done.append(name)
    return done


def main():
    log("knyaz_update4 start")
    old_ver = re.search(r'__version__ = "([^"]+)"', (PKG / "dante" / "__init__.py").read_text(encoding="utf-8")).group(1)
    data = urllib.request.urlopen("https://codeload.github.com/yuschenko-mehan/dante-public/zip/refs/heads/main", timeout=180).read()
    log(f"downloaded {len(data)} bytes, installed was {old_ver}")
    z = zipfile.ZipFile(io.BytesIO(data))
    top = z.namelist()[0].split("/")[0] + "/"
    new_ver = re.search(r'__version__ = "([^"]+)"', z.read(top + "dante/__init__.py").decode("utf-8")).group(1)
    log(f"zip version {new_ver}")
    bak = BASE / f"dante-bak-{time.strftime('%Y%m%d-%H%M%S')}"
    shutil.copytree(PKG, bak, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    log(f"backup -> {bak.name}")
    n = 0
    for name in z.namelist():
        rel = name[len(top):]
        dst = PKG / rel
        if not should_copy(rel, dst):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(z.read(name)); n += 1
    log(f"copied {n} files")
    # keep MiniMax enabled LOCALLY on this node (public repo ships it paid=True / out of rotation)
    cfg = PKG / "dante" / "config.py"
    t = cfg.read_text(encoding="utf-8")
    t = re.sub(r'(Provider\("minimax"[^\n]*?)paid=True', r"\1paid=False", t)
    if not re.search(r'"minimax",\s+#', t):
        t = t.replace("order: tuple[str, ...] = (\n", 'order: tuple[str, ...] = (\n        "minimax",  # local node: free MiniMax promo, first so the chat always works\n', 1)
    cfg.write_text(t, encoding="utf-8")
    log("minimax local: paid=False=%s first=%s" % (bool(re.search(r'Provider\("minimax"[^\n]*paid=False', t)), bool(re.search(r'"minimax",\s+#', t))))
    shutil.rmtree(PKG / "dante" / "__pycache__", ignore_errors=True)
    r = subprocess.run([sys.executable, "-c", "import dante,dante.config,dante.webform,dante.llm,dante.fleet;print(dante.__version__)"],
                       cwd=str(PKG), capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(PKG)})
    log("import check: " + (r.stdout + r.stderr).strip()[-300:])
    if r.returncode != 0:
        log("IMPORT FAILED -> restore backup"); shutil.copytree(bak, PKG, dirs_exist_ok=True); sys.exit(1)
    try:
        log(f"refreshed in {BASE}: " + (", ".join(refresh_base_scripts(PKG, BASE)) or "-"))
    except OSError as e:
        log(f"refresh of {BASE} scripts failed: {e!r}")
    # restart web so it runs the new code (pult keeps running; it loads job code fresh each time)
    out = subprocess.run("netstat -ano -p tcp", shell=True, capture_output=True, text=True).stdout
    pids = {l.split()[-1] for l in out.splitlines() if ":48100 " in l and "LISTENING" in l}
    for p in pids:
        subprocess.run(f"taskkill /PID {p} /F", shell=True, capture_output=True); log(f"stopped web pid {p}")
    time.sleep(2)
    pyw = str(Path(sys.executable).with_name("pythonw.exe"))
    fl = 0x00000008 | 0x00000200 | 0x01000000   # DETACHED | NEW_GROUP | BREAKAWAY_FROM_JOB
    try:
        subprocess.Popen([pyw, "-m", "dante", "web"], cwd=str(PKG), env={**os.environ, "PYTHONPATH": str(PKG)}, creationflags=fl, close_fds=True)
    except OSError:
        subprocess.Popen([pyw, "-m", "dante", "web"], cwd=str(PKG), env={**os.environ, "PYTHONPATH": str(PKG)}, creationflags=0x00000008 | 0x00000200, close_fds=True)
    time.sleep(15)
    try:
        s = json.loads(urllib.request.urlopen("http://127.0.0.1:48100/api/status", timeout=15).read())
        log("web OK on 48100")
        html = urllib.request.urlopen("http://127.0.0.1:48100/", timeout=10).read().decode("utf-8", "ignore")
        log("web new cards: models=%s projects=%s publicist_chat=%s" % ("Моделі ШІ" in html, "Вікно проєктів" in html, "Розмова з Публіцистом" in html))
    except Exception as e:
        log(f"web check: {e!r}")
    log(f"installed version {re.search(r'__version__ = \"([^\"]+)\"', (PKG / 'dante' / '__init__.py').read_text(encoding='utf-8')).group(1)}")
    log("done")


if __name__ == "__main__":
    main()
