"""Close Dante's OWN stale web-chat tabs. Works ONLY on Dante's Chrome (CDP 127.0.0.1:9333),
never the author's own browser. Keeps the newest tab per provider, closes the rest.
Прибиральник вкладок Данте: лишає по одному чату на провайдера у ВЛАСНОМУ браузері Данте."""
import json, sys, urllib.request
CDP = "http://127.0.0.1:9333"
PROVIDERS = {
    "qwen":     ["qwen.ai", "chat.qwen"],
    "chatgpt":  ["chatgpt.com", "chat.openai.com"],
    "deepseek": ["deepseek"],
    "gemini":   ["gemini.google", "bard.google"],
    "mistral":  ["mistral", "lechat"],
    "claude":   ["claude.ai"],
}
def _get(path, timeout=5):
    with urllib.request.urlopen(CDP + path, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")
def provider_of(url):
    u = (url or "").lower()
    for name, needles in PROVIDERS.items():
        if any(n in u for n in needles):
            return name
    return None
def main():
    try:
        tabs = json.loads(_get("/json"))
    except Exception as e:
        print(f"Dante Chrome (9333) not reachable — nothing to clean: {e}")
        return 0
    groups = {}
    for t in tabs:
        if t.get("type") != "page":
            continue
        p = provider_of(t.get("url"))
        if p:
            groups.setdefault(p, []).append(t)
    closed = 0
    for p, ts in groups.items():
        for t in ts[:-1]:          # keep the last (newest) per provider, close the older duplicates
            try:
                _get("/json/close/" + t.get("id", ""))
                closed += 1
                print(f"closed extra {p}: {(t.get('url') or '')[:60]}")
            except Exception as e:
                print(f"close failed {p}: {e}")
    print(f"providers kept: {len(groups)} | tabs closed: {closed}")
    return 0
if __name__ == "__main__":
    sys.exit(main())
