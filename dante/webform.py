"""
webform.py — DANTE's single friendly web dashboard (Win11 look): chat + status + reports.
webform.py — єдиний дружній веб-дашборд Данте (стиль Win11): чат + стан + звіти.

EN: ONE local page (127.0.0.1, no token — never leaves this PC). Talk to Kermanych, see live
    status, Master tickets, the Publicist, the Commandant, the Release state, training, and a
    clear "what we need from you" panel.
UA: ОДНА локальна сторінка (127.0.0.1, без токена — нікуди з ПК). Розмова з Керманичем, живий
    стан, квитки Майстра, Публіцист, Комендант, стан Релізу, навчання і панель «що від тебе треба».

Safety / Безпека: local only; never money/passwords/email/deletion; build jobs are queued for the
    engine (critic+tests gate). Локально; ніколи гроші/паролі/пошта/видалення; збірки — у чергу.
"""
from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST, PORT = "127.0.0.1", 47951
D = Path(r"C:\DANTE")
INBOX, OUTBOX, FIXES = D / "inbox", D / "outbox", D / "master" / "fixes"
REPO_URL = "https://github.com/yuschenko-mehan/dante-public"


def _read(p: Path, limit: int = 4000) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")[-limit:]
    except Exception:
        return ""


def _first(paths, limit=4000) -> str:
    for p in paths:
        t = _read(p, limit)
        if t.strip():
            return t
    return ""


def _count(folder: Path, suffix: str) -> int:
    try:
        return sum(1 for _ in folder.glob(f"*{suffix}"))
    except Exception:
        return 0


def _age(path: Path) -> str:
    try:
        secs = time.time() - path.stat().st_mtime
    except Exception:
        return "—"
    if secs < 90:
        return f"{int(secs)} с тому"
    if secs < 5400:
        return f"{int(secs // 60)} хв тому"
    return f"{int(secs // 3600)} год тому"


def status_data() -> dict:
    hb = OUTBOX / "pult.heartbeat"
    try:
        alive = (time.time() - hb.stat().st_mtime) < 180
    except Exception:
        alive = False
    return {
        "engine": "живий" if alive else "мовчить",
        "net": (_read(OUTBOX / "net.status", 40).strip() or "?"),
        "queued": _count(INBOX, ".json"),
        "running": _count(OUTBOX, ".running"),
        "tickets_open": _count(FIXES, ".md"),
        "tickets_closed": _count(FIXES / "closed", ".md"),
        "released": (FIXES.parent / ".." / "outbox" / "release-published.flag").exists()
                    or (OUTBOX / "release-published.flag").exists(),
        "heartbeat": _age(hb),
    }


def reports_data() -> dict:
    train = sorted(OUTBOX.glob("zz-train-*.txt"), key=lambda p: p.stat().st_mtime) if OUTBOX.exists() else []
    return {
        "publicist": _first([D / "proby" / "publicist" / "publicist-report.md",
                             OUTBOX / "publicist-report.md"]) or "Публіцист ще не лишив звіту.",
        "commandant": _first([OUTBOX / "commandant-report.md",
                              D / "proby" / "commandant-report.md"]) or "Комендант ще не лишив звіту.",
        "release": (f"Опубліковано: {REPO_URL}\n" + _read(OUTBOX / "release-autopilot.log", 600)
                    if (OUTBOX / "release-published.flag").exists()
                    else "Реліз ще не публікувався автопілотом."),
        "train": (_read(train[-1], 1200) if train else "Навчання ще не лишило логів."),
        "beam": _read(OUTBOX / "dante-promin.md", 3000) or "Проміня ще немає.",
        "for_you": _first([D / "controller" / "for-author.md", D / "controller" / "for-claude.md"])
                   or DEFAULT_FOR_YOU,
    }


DEFAULT_FOR_YOU = (
    "• Флешку з ключами принести на робочий ПК — для хмарних моделей на ноуті (Князь).\n"
    "• Запустити C:\\DANTE\\INSTALL-DANTE-SELFHEAL.cmd від адміністратора — закріпити самолікування.\n"
    "• Відновити повний набір bench\\tasks (зараз міряється лише 1 задача 'add').\n"
    "• Підтвердити, якщо потрібні платні моделі (ernie/інші) — вони вимкнені за замовчуванням."
)


def tickets_list(n=14):
    try:
        return [p.name for p in sorted(FIXES.glob("*.md"))[-n:]]
    except Exception:
        return []


def _queue(name, command, lane="build", timeout=5400):
    job = {"kind": "cmd", "lane": lane, "owner": "webform", "timeout": timeout, "command": command}
    (INBOX / name).write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")


def ask_kermanych(msg: str) -> str:
    try:
        from dante.kermanych import solve
        return solve(msg) or "(порожня відповідь)"
    except Exception as e:
        return f"Керманич недоступний / unavailable: {e}"


def queue_build(folder: str, goal: str) -> str:
    if not folder or not goal or not Path(folder).is_dir():
        raise ValueError("Потрібні дійсна папка і ціль / need a valid folder and a goal")
    g = goal.replace('"', "'")
    command = (f'set PYTHONPATH=C:\\DANTE\\dante && cd /d C:\\DANTE\\dante && '
               f'python -m dante plan --project "{folder}" --goal "{g}" --yes && '
               f'python -m dante do --project "{folder}"')
    name = time.strftime("zc-build-%Y%m%d-%H%M%S.json")
    _queue(name, command)
    return name


PAGE = r"""<!doctype html><html lang="uk"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Данте</title><style>
:root{--bg:#f3f3f3;--card:#fff;--ink:#1b1b1b;--sub:#5b5b5b;--accent:#0067c0;--line:#e5e5e5;--me:#d8ecff;--ok:#0f7b0f;--warn:#b10e1c}
@media(prefers-color-scheme:dark){:root{--bg:#1f1f1f;--card:#2b2b2b;--ink:#f3f3f3;--sub:#b5b5b5;--accent:#4cc2ff;--line:#3a3a3a;--me:#1f3a52;--ok:#6ccb5f;--warn:#ff99a4}}
*{box-sizing:border-box}body{margin:0;font-family:'Segoe UI Variable','Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--ink)}
.wrap{max-width:1000px;margin:0 auto;padding:16px}
h1{font-size:22px;font-weight:650;margin:2px 0}.sub{color:var(--sub);font-size:13px;margin:0 0 12px}
.bar{display:flex;gap:8px;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 12px;font-size:13px;align-items:center}
.pill{padding:3px 11px;border-radius:999px;border:1px solid var(--line)}.pill.ok{color:var(--ok)}.pill.warn{color:var(--warn)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}
@media(max-width:720px){.grid{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.card h3{margin:0 0 8px;font-size:15px}.card pre{white-space:pre-wrap;font:inherit;font-size:13px;color:var(--ink);margin:0;max-height:240px;overflow:auto}
.card.full{grid-column:1/-1}
.chat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin-top:12px;min-height:160px;max-height:300px;overflow:auto}
.msg{margin:8px 0;padding:10px 12px;border-radius:12px;white-space:pre-wrap;line-height:1.4}
.msg.me{background:var(--me);margin-left:48px}.msg.d{border:1px solid var(--line);margin-right:48px}
.row{display:flex;gap:8px;margin-top:8px}textarea,input{flex:1;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink)}
textarea{resize:vertical;min-height:52px}
button{font:inherit;font-weight:600;padding:10px 18px;border:0;border-radius:12px;background:var(--accent);color:#fff;cursor:pointer}
a{color:var(--accent)}
</style></head><body><div class="wrap">
<h1>Данте</h1><p class="sub">Дружній пульт · локально (127.0.0.1) · пиши запит, Enter — надіслати</p>
<div class="bar" id="bar">завантаження…</div>

<div class="chat" id="chat"></div>
<div class="row"><textarea id="in" placeholder="Напиши Данте… (Enter — надіслати)"></textarea><button onclick="send()">Надіслати</button></div>

<div class="grid">
  <div class="card full"><h3>📌 Що від тебе треба</h3><pre id="for_you">…</pre></div>
  <div class="card"><h3>📣 Публіцист</h3><pre id="publicist">…</pre></div>
  <div class="card"><h3>🛡️ Комендант</h3><pre id="commandant">…</pre></div>
  <div class="card"><h3>🚀 Реліз</h3><pre id="release">…</pre></div>
  <div class="card"><h3>🎓 Навчання</h3><pre id="train">…</pre></div>
  <div class="card full"><h3>🔧 Квитки Майстра</h3><pre id="tickets">…</pre></div>
  <div class="card full"><h3>🌅 Ранковий промінь</h3><pre id="beam">…</pre></div>
</div>
</div><script>
const chat=document.getElementById('chat'),inp=document.getElementById('in');
function add(t,w){const d=document.createElement('div');d.className='msg '+(w||'d');d.textContent=t;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;return d;}
async function send(){const m=inp.value.trim();if(!m)return;inp.value='';add(m,'me');const x=add('Керманич думає…','d');
 try{const r=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({msg:m})});x.textContent=(await r.json()).answer||'(порожньо)';}catch(e){x.textContent='Помилка: '+e;}}
inp.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send();}});
async function refresh(){try{const j=await(await fetch('/api/status')).json();
 document.getElementById('bar').innerHTML=
  '<span class="pill '+(j.engine=='живий'?'ok':'warn')+'">рушій: '+j.engine+'</span>'+
  '<span class="pill">мережа: '+j.net+'</span><span class="pill">у черзі: '+j.queued+'</span>'+
  '<span class="pill">працює: '+j.running+'</span><span class="pill">квитки: '+j.tickets_open+' відкр / '+j.tickets_closed+' закр</span>'+
  '<span class="pill '+(j.released?'ok':'')+'">реліз: '+(j.released?'опубліковано':'—')+'</span>';}catch(e){}
 try{const r=await(await fetch('/api/reports')).json();
  for(const k of ['for_you','publicist','commandant','release','train','beam']) if(document.getElementById(k)) document.getElementById(k).textContent=r[k]||'—';
  const t=await(await fetch('/api/tickets')).json();document.getElementById('tickets').textContent=(t.items||[]).join('\n')||'Відкритих квитків немає.';}catch(e){}}
add('Данте тут. Став запит або дивись звіти нижче.','d');refresh();setInterval(refresh,15000);
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/status":
            self._json(status_data())
        elif self.path == "/api/reports":
            self._json(reports_data())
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
                self._json({"queued": queue_build(str(data.get("folder", "")).strip(), str(data.get("goal", "")).strip())})
            except Exception as e:
                self._json({"error": str(e)}, 400)
        else:
            self._send(404, b"not found", "text/plain")


def main() -> int:
    import sys
    if "--open" in sys.argv:
        import webbrowser
        webbrowser.open(f"http://{HOST}:{PORT}/")
    try:
        srv = ThreadingHTTPServer((HOST, PORT), H)
    except OSError:
        import webbrowser
        webbrowser.open(f"http://{HOST}:{PORT}/")
        return 0
    print(f"DANTE web dashboard on http://{HOST}:{PORT}/  (Ctrl+C — stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
