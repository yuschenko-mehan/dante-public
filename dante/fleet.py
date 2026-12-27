"""Fleet doctor: keeps the Railway's remote AI fleet alive without the author.
Лікар парку: тримає хмарний парк ШІ Залізниці живим без автора.

Every cycle / кожен цикл:
  1. probe every free provider (short call); write outbox/models-check.json (the web "Моделі" card reads it)
  2. DEAD (404 / "no longer available" / "not a valid model"): own models -> removed from models.json
     (copy kept in train/models-removed.json); built-in -> closed on the railway for 30 days
  3. DAILY CAP (OpenRouter "free-models-per-day"): ALL tracks of that service closed until 00:05 UTC —
     no wasted calls, they come back by themselves after the reset
  4. DISCOVER new free models from the services we already have keys for (Groq, OpenRouter :free, Gemini),
     probe them and add the ones that answer (paid=False) — so dead tracks are replaced automatically
  5. local: warm up Ollama models (load into memory), restart FreeLLMAPI via its scheduled task
  6. report -> outbox/fleet-report.md + self-heal-report.md
Never: paid models, money, keys in logs. / Ніколи: платні моделі, гроші, ключі в журналах.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from dante.paths import ROOT

D = ROOT
OUT = D / "outbox"
CHK = OUT / "models-check.json"
REMOVED = D / "train" / "models-removed.json"
REPORT = OUT / "fleet-report.md"
MAX_NEW = 8                      # EN: probes of new models per cycle (save quota) / UA: проб нових за цикл
DEAD_WORDS = ("no longer available", "not a valid model", "model_not_found", "does not exist",
              "is not found", "decommissioned", "not supported")
# EN: free OpenAI-compatible services around the world (no card). A service joins the scout as soon as the author
#     puts its key into keys.txt (env name below); the scout then reads /models and probes new ones.
# UA: безкоштовні OpenAI-сумісні сервіси світу (без картки). Сервіс підключається, щойно автор впише ключ у
#     keys.txt (назва змінної нижче); далі оглядач читає /models і пробує нові моделі.
WORLD_FREE = {
    "CEREBRAS_API_KEY": ("cb-", "https://api.cerebras.ai/v1"),                 # США
    "SAMBANOVA_API_KEY": ("sn-", "https://api.sambanova.ai/v1"),               # США
    "MISTRAL_API_KEY": ("ms-", "https://api.mistral.ai/v1"),                   # Франція (безкоштовний рівень Experiment)
    "GITHUB_TOKEN": ("gh-", "https://models.github.ai/inference"),             # GitHub Models
    "HF_TOKEN": ("hf-", "https://router.huggingface.co/v1"),                   # Hugging Face (ЄС/США)
    "NVIDIA_API_KEY": ("nv-", "https://integrate.api.nvidia.com/v1"),          # NVIDIA NIM (безкоштовні кредити)
    "SILICONFLOW_API_KEY": ("sf-", "https://api.siliconflow.com/v1"),          # Китай/Сингапур
    "CHUTES_API_KEY": ("ch-", "https://llm.chutes.ai/v1"),                     # децентралізована мережа
    "CLOUDFLARE_AI_KEY": ("cf-", ""),                                          # потребує account id — лише в звіті
}

SKIP_IDS = ("whisper", "guard", "tts", "playai", "embed", "orpheus", "image", "vision-preview", "audio", "imagen",
            "veo", "aqa", "learnlm")


def _now_utc_reset() -> float:
    t = time.time()
    return (t // 86400 + 1) * 86400 + 300      # EN: next 00:05 UTC / UA: наступна 00:05 UTC


def _get(url: str, key: str | None = None, timeout=25):
    h = {"User-Agent": "DANTE-fleet"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def probe(p, s) -> dict:
    from dante.llm import OpenAICompatibleLLM
    t = time.time()
    try:
        r = OpenAICompatibleLLM(p, s).complete("Answer with one word.", "Say: OK", max_tokens=300,
                                               timeout_s=60, retries=1)
        txt = (r.content or "").strip()
        return {"ok": bool(txt), "res": f"✅ відповіла за {time.time()-t:.1f}с" if txt else "⚠️ порожня відповідь",
                "when": time.strftime("%H:%M"), "kind": "ok" if txt else "empty"}
    except Exception as e:
        m = str(e)
        low = m.lower()
        if any(w in low for w in DEAD_WORDS) or "http 404" in low:
            kind = "dead"
        elif "per-day" in low or "per day" in low or "free-models-per-day" in low:
            kind = "daily"
        elif any(x in low for x in ("402", "429", "quota", "rate")):
            kind = "quota"
        elif "no api key" in low:
            kind = "nokey"
        else:
            kind = "error"
        return {"ok": False, "res": f"❌ {kind}: {m[:90]}", "when": time.strftime("%H:%M"), "kind": kind}


def _slug(prefix: str, mid: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", mid.lower().split("/")[-1].replace(":free", "")).strip("-")
    return (prefix + s)[:31].rstrip("-")


def discover(s) -> list[dict]:
    """EN: candidate free models from services we already have keys for. / UA: кандидати з наших сервісів."""
    have = {(p.base_url.rstrip("/"), p.model) for p in s.providers}
    names = {p.name for p in s.providers}
    keyed = {}
    for p in s.providers:
        try:
            if p.api_key and not p.paid:
                keyed.setdefault(p.base_url.rstrip("/"), (p.api_key_env, p.api_key))
        except Exception:
            pass
    cands = []

    def add(prefix, base, mid, env):
        if (base, mid) in have or any(x in mid.lower() for x in SKIP_IDS):
            return
        n = _slug(prefix, mid)
        if n in names or len(n) < 3:
            return
        names.add(n)
        cands.append({"name": n, "base_url": base, "model": mid, "key_env": env, "needs_key": True, "paid": False,
                      "note": "знайшов лікар парку " + time.strftime("%Y-%m-%d")})
    for base, (env, key) in keyed.items():
        try:
            if "groq.com" in base:
                for m in _get(base + "/models", key).get("data", []):
                    if m.get("active", True):
                        add("gq-", base, m["id"], env)
            elif "openrouter.ai" in base:
                for m in _get(base + "/models").get("data", []):
                    if str(m.get("id", "")).endswith(":free"):
                        add("or-", base, m["id"], env)
            elif "generativelanguage" in base:
                for m in _get(base + "/models", key).get("data", []):
                    mid = str(m.get("id", "")).replace("models/", "")
                    if ("flash" in mid or "gemma" in mid) and "tts" not in mid:
                        add("gm-", base, mid, env)
            else:
                # EN: any other keyed OpenAI-compatible service / UA: будь-який інший сервіс з ключем
                pre = next((pf for env_, (pf, b_) in WORLD_FREE.items() if b_ and b_.rstrip("/") == base), "x-")
                for m in (_get(base + "/models", key).get("data", []) or [])[:200]:
                    if m.get("id"):
                        add(pre, base, str(m["id"]), env)
        except Exception as e:
            log_line(f"⚠️ лікар парку: не прочитав список моделей {base[:40]}: {type(e).__name__}")
    # EN: services from WORLD_FREE whose key exists but which are not in the fleet yet
    # UA: сервіси з WORLD_FREE, ключ до яких є, а в парку їх ще немає
    try:
        from dante.config import _file_keys
        fk = _file_keys()
    except Exception:
        fk = {}
    for env, (pre, base) in WORLD_FREE.items():
        key = os.environ.get(env) or fk.get(env)
        if not key or not base or base in keyed:
            continue
        try:
            for m in (_get(base + "/models", key).get("data", []) or [])[:200]:
                if m.get("id"):
                    add(pre, base, str(m["id"]), env)
        except Exception as e:
            log_line(f"⚠️ лікар парку: новий сервіс {base[:40]} не відповів: {type(e).__name__}")
    return cands


def world_status() -> list[str]:
    """EN: which world services are connected / waiting for a key. UA: які сервіси світу підключені / чекають ключ."""
    try:
        from dante.config import _file_keys
        fk = _file_keys()
    except Exception:
        fk = {}
    out = []
    for env, (pre, base) in WORLD_FREE.items():
        ok = bool(os.environ.get(env) or fk.get(env))
        out.append(f"- {'✅ ключ є' if ok else '⏳ чекає ключ'}: {env} → {base or 'Cloudflare Workers AI'}")
    return out


def log_line(text: str) -> None:
    try:
        rep = OUT / "self-heal-report.md"
        new = not rep.exists()
        with rep.open("a", encoding="utf-8") as f:
            if new:
                f.write("# Самолікування Данте / DANTE self-heal report\n\n")
            f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {text}\n")
    except Exception:
        pass


def _act(text: str) -> None:
    try:
        (OUT / "activity").mkdir(parents=True, exist_ok=True)
        (OUT / "activity" / "scout.txt").write_text(text[:200], encoding="utf-8")
    except Exception:
        pass


def local_fixes(s) -> list[str]:
    notes = []
    for p in s.providers:
        if not p.base_url.startswith("http://127.0.0.1:11434"):
            continue
        try:
            body = json.dumps({"model": p.model, "prompt": "hi", "keep_alive": "60m", "stream": False}).encode()
            urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body,
                                   headers={"Content-Type": "application/json"}), timeout=300).read(200)
            notes.append(f"{p.name}: прогріто (тримається в пам'яті 60 хв)")
        except Exception as e:
            notes.append(f"{p.name}: прогрів не вдався ({type(e).__name__})")
    # EN: Writer needs DANTE's own Chrome with CDP on 9333 (author's chat logins live in that profile).
    # UA: Писарю потрібен власний Chrome Данте з CDP на 9333 (входи автора в чати — у цьому профілі).
    try:
        urllib.request.urlopen("http://127.0.0.1:9333/json/version", timeout=4)
        notes.append("Chrome Данте для Писаря: живий")
    except Exception:
        ch = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        if Path(ch).exists():
            subprocess.Popen([ch, "--remote-debugging-port=9333", f"--user-data-dir={D / 'chrome-dante'}", "--no-first-run",
                              "--no-default-browser-check", "--disable-background-timer-throttling",
                              "--disable-renderer-backgrounding", "--start-minimized", "https://chatgpt.com"])
            notes.append("Chrome Данте для Писаря: піднято (згорнуто)")
            log_line("✍️ Писар: Chrome Данте (9333) був вимкнений — підняв згорнутим")
    try:
        urllib.request.urlopen("http://127.0.0.1:3001/v1/models", timeout=5)
        notes.append("freellmapi: живий")
    except Exception:
        r = subprocess.run("schtasks /run /tn FreeLLMAPI", shell=True, capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        time.sleep(20)
        try:
            urllib.request.urlopen("http://127.0.0.1:3001/v1/models", timeout=5)
            notes.append("freellmapi: піднято через завдання FreeLLMAPI")
        except Exception:
            notes.append("freellmapi: не піднявся (" + (r.stdout + r.stderr).strip()[:80] + ")")
    return notes


# ---------------------------------------------------------------- local model scout
# EN: scout for NEW local models (Ollama) that fit this PC (2 GB VRAM -> up to ~4B params), pull at most one per
#     day when the disk has room, probe it and add it to the fleet if it answers. Author allowed installs (15.12).
# UA: оглядач НОВИХ локальних моделей (Ollama), що влазять у цей ПК (2 ГБ відео -> до ~4B), не більше однієї на
#     добу, якщо є місце на диску; перевірити й додати в парк, якщо відповідає. Автор дозволив встановлення 15.12.
CURATED = ["qwen3:1.7b", "qwen3:4b", "llama3.2:3b", "phi4-mini", "gemma3:1b", "granite3.3:2b",
           "deepseek-r1:1.5b", "smollm2:1.7b", "moondream", "qwen2.5-coder:1.5b", "qwen3-vl:2b", "gemma3n:e2b"]
SMALL = re.compile(r"(^|[-:])(0\.5|1|1\.5|1\.7|2|3|3\.8|4|e2b|e4b|mini|tiny|small)b?($|[-:])", re.I)
SCOUT = D / "train" / "local-scout.json"


def _ollama_have() -> set:
    try:
        tags = json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=10).read())
        return {m["name"] for m in tags.get("models", [])} | {m["name"].split(":")[0] for m in tags.get("models", [])}
    except Exception:
        return set()


def _newest_library() -> list[str]:
    # EN: names from ollama.com/library sorted by newest (best effort). / UA: імена з бібліотеки Ollama, найновіші.
    try:
        html = urllib.request.urlopen(urllib.request.Request("https://ollama.com/library?sort=newest",
                                      headers={"User-Agent": "DANTE-scout"}), timeout=20).read().decode("utf-8", "ignore")
        return list(dict.fromkeys(re.findall(r'href="/library/([a-z0-9._-]+)"', html)))[:40]
    except Exception:
        return []


def local_scout() -> list[str]:
    st = json.loads(SCOUT.read_text(encoding="utf-8")) if SCOUT.exists() else {"tried": {}, "last_pull": 0}
    notes = []
    have = _ollama_have()
    if not have:
        return ["оглядач: Ollama не відповідає"]
    new = _newest_library()
    st["library_newest"] = new[:20]
    cands = [c for c in CURATED if c not in have and c.split(":")[0] not in have and c not in st["tried"]]
    # newest library names that are small by tag are tried as "<name>" only if they look small
    cands += [n for n in new if SMALL.search(n) and n not in have and n not in st["tried"]][:5]
    free_gb = shutil.disk_usage("C:\\").free / 2**30
    if time.time() - st.get("last_pull", 0) < 20 * 3600 or not cands or free_gb < 25:
        notes.append(f"оглядач: кандидатів {len(cands)}, вільно {free_gb:.0f} ГБ; наступне завантаження не раніше ніж через 20 год після попереднього")
        SCOUT.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        return notes
    m = cands[0]
    st["tried"][m] = time.strftime("%Y-%m-%d %H:%M")
    st["last_pull"] = time.time()
    SCOUT.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    _act(f"оглядач: завантажую нову локальну модель {m}")
    r = subprocess.run(f"ollama pull {m}", shell=True, capture_output=True, text=True, timeout=7200,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        notes.append(f"оглядач: {m} не завантажилась ({(r.stdout + r.stderr).strip()[-120:]})")
        log_line(f"🔭 оглядач: нова модель {m} не завантажилась")
        return notes
    from dante import models_hub
    from dante.config import MODELS_FILE, load_settings
    name = _slug("ol-", m)
    try:
        models_hub.upsert(MODELS_FILE, {"name": name, "base_url": "http://127.0.0.1:11434/v1", "model": m,
                                        "key_env": "", "needs_key": False, "paid": False,
                                        "note": "оглядач нових моделей " + time.strftime("%Y-%m-%d")})
        s2 = load_settings()
        p = next((x for x in s2.providers if x.name == name), None)
        res = probe(p, s2) if p else {"ok": False, "res": "не завантажилась"}
    except Exception as e:
        res = {"ok": False, "res": f"{type(e).__name__}: {e}"}
    if res.get("ok"):
        log_line(f"🔭 оглядач: нова локальна модель **{m}** завантажена, відповіла ({res['res']}) — додав у парк як {name}")
        notes.append(f"оглядач: {m} додано як {name}")
    else:
        try:
            models_hub.remove(MODELS_FILE, name)
        except Exception:
            pass
        log_line(f"🔭 оглядач: {m} завантажена, але не відповіла ({res.get('res','')[:80]}) — у парк не додано")
        notes.append(f"оглядач: {m} не відповіла")
    return notes


def heal() -> dict:
    from dante import models_hub, railway
    from dante.config import MODELS_FILE, load_settings
    s = load_settings()
    hub = {m["name"] for m in models_hub.load(MODELS_FILE)}
    rep = [f"# Лікар парку — {time.strftime('%Y-%m-%d %H:%M')}", ""]
    rep += ["## Локальні"] + ["- " + n for n in local_fixes(s)] + [""]
    try:
        rep += ["## Оглядач нових локальних моделей"] + ["- " + n for n in local_scout()] + [""]
    except Exception as e:
        rep += [f"## Оглядач: помилка {type(e).__name__}", ""]
    chk, dead, daily, ok = {}, [], set(), []
    for p in s.providers:
        if p.paid:
            continue
        if not railway.is_open(p.name):
            chk[p.name] = {"ok": False, "res": "⏸ відпочиває (квота/ліміт) — не витрачаю запит", "when": time.strftime("%H:%M"),
                           "kind": "rest"}
            continue
        _act(f"перевіряю {p.name}")
        r = probe(p, s)
        chk[p.name] = r
        if r["kind"] == "ok":
            ok.append(p.name)
        elif r["kind"] == "dead":
            dead.append(p)
        elif r["kind"] == "daily":
            daily.add(p.base_url.rstrip("/"))
    # DEAD
    removed = json.loads(REMOVED.read_text(encoding="utf-8")) if REMOVED.exists() else []
    for p in dead:
        if p.name in hub:
            entry = next((m for m in models_hub.load(MODELS_FILE) if m["name"] == p.name), None)
            if entry:
                removed.append({**entry, "removed": time.strftime("%Y-%m-%d"), "why": chk[p.name]["res"][:120]})
            models_hub.remove(MODELS_FILE, p.name)
            log_line(f"🗑️ модель **{p.name}** зникла в сервісі (404) — прибрав з парку (копія в train\\models-removed.json)")
        else:
            railway.mark_exhausted(p.name, cooldown_s=30 * 86400)
            log_line(f"🚧 вбудована модель **{p.name}** зникла в сервісі — колію закрито на 30 днів")
    REMOVED.parent.mkdir(parents=True, exist_ok=True)
    REMOVED.write_text(json.dumps(removed, ensure_ascii=False, indent=1), encoding="utf-8")
    # DAILY CAP
    reset = _now_utc_reset()
    for p in s.providers:
        if p.base_url.rstrip("/") in daily:
            railway.mark_exhausted(p.name, cooldown_s=max(600, int(reset - time.time())))
    if daily:
        log_line(f"⏳ денний ліміт безкоштовних запитів у {', '.join(sorted(daily))} — усі їхні колії відпочивають до 00:05 UTC "
                 f"(без марних запитів), далі повернуться самі")
    # DISCOVER
    added = []
    # EN: round-robin across services, services without any live track first (16.12: Gemini candidates took all
    #     probe slots and the new Mistral key was never tried). UA: по колу між сервісами, спершу ті, де ще
    #     немає жодної колії (17.12 кандидати Gemini забирали всі проби, і новий ключ Mistral не пробувався).
    have_base = {p.base_url.rstrip("/") for p in s.providers}
    groups: dict = {}
    for c in discover(s):
        groups.setdefault(c["base_url"].rstrip("/"), []).append(c)
    order = sorted(groups, key=lambda b: (b in have_base, b))
    rr = []
    while any(groups.values()):
        for b in order:
            if groups[b]:
                rr.append(groups[b].pop(0))
    for c in rr[:MAX_NEW * 3]:
        if len(added) >= MAX_NEW:
            break
        try:
            models_hub.upsert(MODELS_FILE, c)
        except ValueError:
            continue
        s2 = load_settings()
        p = next((x for x in s2.providers if x.name == c["name"]), None)
        r = probe(p, s2) if p else {"ok": False, "kind": "error", "res": "не завантажилась"}
        chk[c["name"]] = r
        if r["ok"]:
            added.append(c["name"])
            log_line(f"➕ нова безкоштовна модель **{c['name']}** ({c['model']}) відповіла — додав у парк Залізниці")
        else:
            models_hub.remove(MODELS_FILE, c["name"])
    try:
        old = json.loads(CHK.read_text(encoding="utf-8"))
    except Exception:
        old = {}
    old.update(chk)
    CHK.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")
    rep += [f"## Підсумок", f"- відповідають: {len(ok) + len(added)} ({', '.join(ok + added)})",
            f"- прибрано мертвих: {len(dead)} ({', '.join(p.name for p in dead) or '—'})",
            f"- денний ліміт (відпочивають до 00:05 UTC): {', '.join(sorted(daily)) or '—'}",
            f"- нових додано: {len(added)} ({', '.join(added) or '—'})", "", "## Кожна модель"]
    rep += [f"- {n}: {v['res']}" for n, v in sorted(chk.items())]
    rep += ["", "## Сервіси світу (безкоштовні, без картки)"] + world_status()
    REPORT.write_text("\n".join(rep), encoding="utf-8")
    _act(f"парк: живих {len(ok) + len(added)}, нових {len(added)}, мертвих прибрано {len(dead)}")
    log_line(f"🩺 лікар парку: живих колій {len(ok) + len(added)}, нових {len(added)}, мертвих прибрано {len(dead)}, "
             f"на денному ліміті сервісів {len(daily)}")
    return {"ok": ok, "added": added, "dead": [p.name for p in dead], "daily": sorted(daily)}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # EN: full fleet check at most every 3 h (free daily caps!), unless forced. / UA: не частіше ніж раз на 3 год.
    if "force" not in argv and REPORT.exists() and time.time() - REPORT.stat().st_mtime < 3 * 3600:
        print("fleet: checked recently — skip")
        return 0
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(json.dumps(heal(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
