"""Daily runner: look for new AI models, ask the critic, write a report. Never adds keys by itself.
Щоденний запуск: шукає нові моделі ШІ, питає критика, пише звіт. Ключі сам не додає."""
import datetime
import json
import sys
import urllib.request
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
from dante import model_watch as W  # noqa: E402

BASE = ROOT / "model-watch"
KEYS = ROOT / "dante" / "keys.txt"
MODELS = ROOT / "dante" / "models.json"


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "DANTE-model-watch/1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def router_key():
    for line in KEYS.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("FREELLMAPI_API_KEY"):
            return line.split("=", 1)[1].strip().strip('"')
    raise RuntimeError("no router key")


def critic(prompt):
    body = json.dumps({"model": "auto", "max_tokens": 1500, "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("http://127.0.0.1:3001/v1/chat/completions", data=body, method="POST",
                                 headers={"Authorization": "Bearer " + router_key(), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode("utf-8"))["choices"][0]["message"].get("content") or ""


def main():
    BASE.mkdir(parents=True, exist_ok=True)
    try:
        known = [m["name"] for m in json.loads(MODELS.read_text(encoding="utf-8"))]
    except (OSError, ValueError, KeyError, TypeError):
        known = []
    known += ["gemini", "groq", "openrouter", "nvidia", "deepseek", "mistral", "cohere", "cerebras"]
    res = W.run_watch(W.default_sources(fetch_json), critic, BASE / "snapshot.json", BASE / "report.md", known,
                      datetime.datetime.now().isoformat(timespec="seconds"))
    print("new:", res.new_count, "errors:", res.errors, "proposals:", len(res.proposals))


if __name__ == "__main__":
    main()
