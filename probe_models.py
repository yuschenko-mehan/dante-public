"""
probe_models.py — ask each provider for its real model list, so we fix wrong names.
probe_models.py — спитати кожного провайдера його реальний список моделей, щоб виправити назви.
Temporary helper (Claude, 2026-12-07). / Тимчасовий помічник.
"""
import json, urllib.request
from dante.config import load_settings
from dante.llm import list_models

s = load_settings()
by = {p.name: p for p in s.providers}

# EN: cloud providers whose configured model was "not in list". / UA: хмарні з хибною назвою.
for name, kw in [("ernie", "ernie"), ("glm", "glm"), ("deepseek", "deepseek")]:
    p = by.get(name)
    if not p:
        print(f"== {name}: no such provider =="); continue
    print(f"== {name}  (configured: {p.model})  base={p.base_url} ==")
    try:
        models = list_models(p)
        hits = [m for m in models if kw in m.lower()]
        for m in (hits or models)[:40]:
            print("   ", m)
        if not hits:
            print(f"    (no '{kw}' match; showing first of {len(models)} models)")
    except Exception as e:
        print(f"    ERROR: {e}")

# EN: local Ollama — what model tags actually exist on this PC. / UA: що реально є в Ollama.
print("== ollama local tags ==")
try:
    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=30) as r:
        for m in json.loads(r.read().decode("utf-8", "replace")).get("models", []):
            print("   ", m.get("name"))
except Exception as e:
    print(f"    ERROR: {e}")
