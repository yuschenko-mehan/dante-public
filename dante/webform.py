"""
webform.py — DANTE's single local web form (Win11 look): chat + status + build.
webform.py — єдина локальна веб-форма Данте (стиль Win11): чат + стан + збірка.

EN: A tiny stdlib HTTP server bound to 127.0.0.1 ONLY (no token needed — it never
    leaves this PC). Serves one page: a chat box that talks to the local Kermanych,
    a live status strip, Master tickets, and a build form that hands a project to
    the engine. This replaces the crashing Tkinter GUI and the token-401 panel.
UA: Крихітний HTTP-сервер лише на 127.0.0.1 (токен не потрібен — нікуди з ПК не
    виходить). Одна сторінка: поле чату до Місцевого Керманича, смужка стану,
    квитки Майстра і форма збірки, що віддає проєкт рушієві. Замінює Tkinter-GUI,
    що падав, і панель, що віддавала 401.

Safety / Безпека: local only; never money/passwords/email/deletion; build jobs are
    queued for the engine (critic+tests gate); Kermanych only advises.
    Локально; ніколи гроші/паролі/пошта/видалення; збірки — у чергу за критиком.
"""
from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST, PORT = "127.0.0.1", 47951          # EN: localhost only / UA: лише локально
D = Path(r"C:\DANTE")
INBOX, OUTBOX, FIXES = D / "inbox", D / "outbox", D / "master" / "fixes"

# --- helpers / помічники -----------------------------------------------------
def _read(p: Path, limit: int = 4000) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")[-limit:]
    except Exception:
        return ""


def _count(folder: Path, suffix: str) -> int:
    try:
        return sum(1 for _ in folder.glob(f"*{suffix}"))
    except Exception:
        return 0


def status_data() -> dict:
    # EN: one snapshot of system health. / UA: один знімок стану.
    hb = OUTBOX / "pult.heartbeat"
    try:
        alive = (time.time() - hb.stat().st_mtime) < 120
    except Exception:
        alive = False
    train = sorted(OUTBOX.glob("zz-train-*.txt"))
    return {
        "engine": "живий" if alive else "мовчить",
        "net": (_read(OUTBOX / "net.status", 40).strip() or "?"),
        "queued": _count(INBOX, ".json"),
        "running": _count(OUTBOX, ".running"),
        "tickets": _count(FIXES, ".md"),
        "train_files": len(train),
    }


def tickets_list(n: int = 30) -> list[str]:
    try:
        return [p.name for p in sorted(FIXES.glob("*.md"))[-n:]]
    except Exception:
        return []


def ask_kermanych(msg: str) -> str:
    # EN: talk to the local controller (lazy import). / UA: до локального керманича.
    try:
        from dante.kermanych import solve
        return solve(msg) or "(порожня відповідь)"
    except Exception as e:
        return f"Керманич недоступний / unavailable: {e}"


def queue_build(folder: str, goal: str) -> str:
    # EN: hand a project to the engine (plan+do, behind tests). / UA: віддати рушієві.
    if not folder or not goal or not Path(folder).is_dir():
        raise ValueError("Потрібні дійсна папка і ціль / need a valid folder and a goal")
    g = goal.replace('"', "'")
    command = (f'set PYTHONPATH=C:\\DANTE\\dante && cd /d C:\\DANTE\\dante && '
               f'python -m dante plan --project "{folder}" --goal "{g}" --yes && '
               f'python -m dante do --project "{folder}"')
    name = time.strftime("zc-build-%Y%m%d-%H%M%S.json")
    job = {"kind": "cmd", "lane": "build", "owner": "webform", "timeout": 5400, "command": command}
    (INBOX / name).write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    return name


# --- the page / сторінка (Win11 look) ---------------------------------------
PAGE = r"""<!doctype html><html lang="uk"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Данте</title><style>
:root{--bg:#f3f3f3;--card:#fff;--ink:#1b1b1b;--sub:#5b5b5b;--accent:#0067c0;--line:#e5e5e5;--me:#dCF;--ok:#107c10;--warn:#b10e1c}
@media(prefers-color-scheme:dark){:root{--bg:#202020;--card:#2b2b2b;--ink:#f3f3f3;--sub:#b5b5b5;--accent:#4cc2ff;--line:#3a3a3a;--me:#1f3a52;--ok:#6ccb5f;--warn:#ff99a4}}
*{box-sizing:border-box}body{margin:0;font-family:'Segoe UI Variable','Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--ink)}
.wrap{max-width:860px;margin:0 auto;padding:16px;display:flex;flex-direction:column;min-height:100vh}
h1{font-size:20px;font-weight:600;margin:4px 0 2px}.sub{color:var(--sub);font-size:13px;margin:0 0 12px}
.bar{display:flex;gap:8px;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;font-size:13px;align-items:center}
.pill{padding:2px 10px;border-radius:999px;border:1px solid var(--line)}
.chat{flex:1;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;margin:12px 0;overflow:auto;min-height:260px}
.msg{margin:8px 0;padding:10px 12px;border-radius:12px;white-space:pre-wrap;line-height:1.4}
.msg.me{background:var(--me);margin-left:48px}.msg.d{background:transparent;border:1px solid var(--line);margin-right:48px}
.row{display:flex;gap:8px}textarea{flex:1;resize:vertical;min-height:56px;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink)}
button{font:inherit;font-weight:600;padding:10px 18px;border:0;border-radius:12px;background:var(--accent);color:#fff;cursor:pointer}
button.ghost{background:transparent;color:var(--accent);border:1px solid var(--accent)}
.tools{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
details{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:8px 12px;margin-top:8px}
summary{cursor:pointer;font-weight:600}code{font-size:12px;color:var(--sub)}
</style></head><body><div class="wrap">
<h1>Данте</h1><p class="sub">Єдина веб-форма · локально (127.0.0.1) · пиши запит, Enter — надіслати</p>
<div class="bar" id="bar">завантаження стану…</div>
<div class="chat" id="chat"></div>
<div class="row"><textarea id="in" placeholder="Напиши Данте… (Enter — надіслати, Shift+Enter — новий рядок)"></textarea>
<button onclick="send()">Надіслати</button></div>
<div class="tools">
<button class="ghost" onclick="refresh()">Оновити стан</button>
<button class="ghost" onclick="showTickets()">Квитки Майстра</button>
</div>
<details><summary>Збірка проєкту / build a project</summary>
<p class="sub">Віддати проєкт рушієві (план → виконати, за критиком і тестами).</p>
<div class="row"><input id="folder" placeholder="C:\\шлях\\до\\проєкту" style="flex:1;padding:10px;border-radius:12px;border:1px solid var(--line);background:var(--card);color:var(--ink)"></div>
<div class="row" style="margin-top:8px"><textarea id="goal" placeholder="Що зробити словами…"></textarea>
<button onclick="build()">Зібрати</button></div>
</details>
</div><script>
const chat=document.getElementById('chat'),inp=document.getElementById('in');
function add(t,who){const d=document.createElement('div');d.className='msg '+(who||'d');d.textContent=t;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;return d;}
async function send(){const m=inp.value.trim();if(!m)return;inp.value='';add(m,'me');const w=add('Керманич думає…','d');
 try{const r=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({msg:m})});const j=await r.json();w.textContent=j.answer||'(порожньо)';}
 catch(e){w.textContent='Помилка: '+e;}refresh();}
inp.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send();}});
async function refresh(){try{const j=await(await fetch('/api/status')).json();
 document.getElementById('bar').innerHTML=
  '<span class="pill">рушій: '+j.engine+'</span>'+
  '<span class="pill">мережа: '+j.net+'</span>'+
  '<span class="pill">у черзі: '+j.queued+'</span>'+
  '<span class="pill">працює: '+j.running+'</span>'+
  '<span class="pill">квитки: '+j.tickets+'</span>';}catch(e){}}
async function showTickets(){try{const j=await(await fetch('/api/tickets')).json();
 add('Квитки Майстра ('+j.items.length+'):\n'+(j.items.join('\n')||'—'),'d');}catch(e){}}
async function build(){const folder=document.getElementById('folder').value.trim(),goal=document.getElementById('goal').value.trim();
 if(!folder||!goal){add('Треба і папку, і ціль.','d');return;}
 if(!confirm('Зібрати проєкт?\n'+folder+'\n'+goal))return;
 try{const r=await fetch('/api/build',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({folder,goal})});const j=await r.json();
  add(j.queued?('Поставив у чергу: '+j.queued+'. Стеж у смужці стану.'):('Не вийшло: '+(j.error||'?')),'d');}catch(e){add('Помилка: '+e,'d');}refresh();}
add('Данте тут. Пиши запит або скористайся кнопками нижче.','d');refresh();setInterval(refresh,15000);
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):  # EN: quiet / UA: тихо
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj: dict, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/status":
            self._json(status_data())
        elif self.path == "/api/tickets":
            self._json({"items": tickets_list()})
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            data = {}
        if self.path == "/api/ask":
            self._json({"answer": ask_kermanych(str(data.get("msg", "")).strip())})
        elif self.path == "/api/build":
            try:
                name = queue_build(str(data.get("folder", "")).strip(), str(data.get("goal", "")).strip())
                self._json({"queued": name})
            except Exception as e:
                self._json({"error": str(e)}, 400)
        else:
            self._send(404, b"not found", "text/plain")


def main() -> int:
    import sys
    if "--open" in sys.argv:
        # EN: open the default browser to the form. / UA: відкрити браузер на формі.
        import webbrowser
        webbrowser.open(f"http://{HOST}:{PORT}/")
    try:
        srv = ThreadingHTTPServer((HOST, PORT), H)
    except OSError:
        # EN: port busy -> already running; just (re)open the browser. / UA: порт зайнятий -> вже працює.
        import webbrowser
        webbrowser.open(f"http://{HOST}:{PORT}/")
        return 0
    print(f"DANTE web form on http://{HOST}:{PORT}/  (Ctrl+C — stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
