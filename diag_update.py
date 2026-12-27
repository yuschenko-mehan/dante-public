"""End-to-end update check against the real GitHub release / Перевірка оновлення на справжньому релізі."""
import sys, tempfile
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
sys.path.insert(0, str(ROOT / "dante"))
from dante import updater as U
rel = U.check("2026.11.19.5", U.fetch_json)
print("found:", rel and rel["version"])
with tempfile.TemporaryDirectory() as t:
    app = Path(t)
    (app / "keys.txt").write_text("SECRET", encoding="utf-8")
    print("result:", U.run_update(app, "2026.11.19.5", install_now=True))
    init = app / "dante" / "__init__.py"
    print("keys kept:", (app / "keys.txt").read_text(encoding="utf-8") == "SECRET")
    print("new build:", [l for l in init.read_text(encoding="utf-8").splitlines() if "__build__ =" in l] if init.exists() else "MISSING")
    print("py files:", sum(1 for _ in app.rglob("*.py")), "| Dante.bat:", (app / "Dante.bat").exists())
print("same version again:", U.run_update(Path(tempfile.mkdtemp()), "2026.11.20.1", install_now=False))
