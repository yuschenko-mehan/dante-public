# EN: hide the console window at once (the scheduled task is admin-made, we can't make it hidden).
# UA: одразу сховати вікно консолі (завдання створене адміністратором, сховати його ми не можемо).
try:
    import ctypes as _ct
    _h = _ct.windll.kernel32.GetConsoleWindow()
    if _h:
        _ct.windll.user32.ShowWindow(_h, 0)
except Exception:
    pass
"""Daily AI capacity probe: one tiny request per FREE model, limits from response headers.
Щоденний замір потужності: один крихітний запит до кожної БЕЗКОШТОВНОЇ моделі, ліміти з заголовків відповіді."""
import datetime, json, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, r"C:\DANTE\dante")
from dante import capacity as C  # noqa: E402
from dante.config import load_settings  # noqa: E402

OUT = Path(r"C:\DANTE\capacity")


def call(p):
    prov = p["prov"]
    key = prov.api_key() if callable(prov.api_key) else prov.api_key
    if not key and not prov.base_url.startswith(("http://127.0.0.1", "http://localhost")):
        raise RuntimeError("no key / немає ключа")
    body = json.dumps({"model": prov.model, "max_tokens": 5, "messages": [{"role": "user", "content": "Say OK"}]}).encode()
    req = urllib.request.Request(prov.base_url.rstrip("/") + "/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + (key or "none")})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return dict(r.headers.items()), round(time.time() - t0, 2)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}") from None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    s = load_settings()
    provs = [{"name": p.name, "paid": p.paid, "prov": p} for p in s.providers]
    rows = C.probe(provs, call)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    C.write_report(rows, OUT / "history.csv", OUT / "report.md", now, C.claude_percent(OUT / "claude.txt"))
    print(f"probed {len(rows)}, ok {sum(r['ok'] for r in rows)}")


if __name__ == "__main__":
    main()
