"""
webform.py — DANTE's single friendly web dashboard (Win11): chat + status + reports + file drop.
webform.py — єдиний дружній веб-дашборд Данте (Win11): чат + стан + звіти + закидання файлів.

EN: ONE local page (127.0.0.1, no token). Talk to Kermanych, see live status, Master tickets,
    Publicist, Commandant, Release, training, "what we need from you", and DROP A FILE: images are
    described by the vision model (reader-with-eyes), text files show their first lines.
UA: ОДНА локальна сторінка (127.0.0.1, без токена). Розмова з Керманичем, стан, квитки Майстра,
    Публіцист, Комендант, Реліз, навчання, «що від тебе треба», і ЗАКИДАННЯ ФАЙЛУ: зображення
    описує модель зору (читач-з-очима), текстові — показують перші рядки.

Port auto-fallback (47951..47955) so a stuck port never blocks the dashboard; the chosen port is
written to outbox/web-port.txt for the launcher. / Автофолбек порту; обраний порт — у web-port.txt.

Safety: local only; never money/passwords/email/deletion. / Локально; ніколи гроші/паролі/пошта/видалення.
"""
from __future__ import annotations

import base64
import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORTS = [48100, 48101, 48102, 48103, 48104]  # EN: 47951+48080 held by stuck zombie pythonw; fresh range / UA: 47951 і 48080 тримають залиплі процеси — беремо чистий діапазон
D = Path(r"C:\DANTE")
INBOX, OUTBOX, FIXES = D / "inbox", D / "outbox", D / "master" / "fixes"
UPLOAD_DIR = INBOX / "files"
REPO_URL = "https://github.com/yuschenko-mehan/dante-public"
MAX_UPLOAD = 12 * 1024 * 1024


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


def _archant_paused() -> bool:
    # EN: is this node withholding resources from the Archant? / UA: чи вузол на паузі підтримки Арханта?
    try:
        from dante import archant
        return archant.paused()
    except Exception:
        return False


def status_data() -> dict:
    hb = OUTBOX / "pult.heartbeat"
    try:
        alive = (time.time() - hb.stat().st_mtime) < 180
    except Exception:
        alive = False
    tr = sorted(OUTBOX.glob("zz-train-*.txt"), key=lambda x: x.stat().st_mtime) if OUTBOX.exists() else []
    activity = {
        "Навчання": _age(tr[-1]) if tr else "—",
        "Публіцист": _age(OUTBOX / "publicist-report.md") if (OUTBOX / "publicist-report.md").exists() else "—",
        "Комендант": _age(OUTBOX / "commandant-report.md") if (OUTBOX / "commandant-report.md").exists() else "—",
        "Майстер": _age(FIXES.parent / "seen.json") if (FIXES.parent / "seen.json").exists() else "—",
        "Keepalive": _age(OUTBOX / "keepalive.log") if (OUTBOX / "keepalive.log").exists() else "—",
    }
    return {
        "engine": "живий" if alive else "мовчить",
        "net": (_read(OUTBOX / "net.status", 40).strip() or "?"),
        "queued": _count(INBOX, ".json"),
        "running": _count(OUTBOX, ".running"),
        "tickets_open": _count(FIXES, ".md"),
        "tickets_closed": _count(FIXES / "closed", ".md"),
        "released": (OUTBOX / "release-published.flag").exists(),
        "heartbeat": _age(hb),
        "activity": activity,
        "archant_paused": _archant_paused(),
    }


DEFAULT_FOR_YOU = (
    "• Коли зручно — перезавантаж ПК: один залиплий старий процес тримає порт 48080 і не вбивається "
    "без прав адміна. Поки що це не заважає — веб працює на чистому порту (див. адресу у вікні).\n"
    "• Флешку з ключами на робочий ПК — для хмарних моделей на ноуті (Князь).\n"
    "• Запустити C:\\DANTE\\INSTALL-DANTE-SELFHEAL.cmd від адміністратора — закріпити самолікування.\n"
    "• Відновити повний набір bench\\tasks (зараз міряється лише 1 задача 'add').\n"
    "• Підтвердити, якщо потрібні платні моделі (MiniMax та ін.) — вони вимкнені за замовчуванням."
)


def reports_data() -> dict:
    train = sorted(OUTBOX.glob("zz-train-*.txt"), key=lambda p: p.stat().st_mtime) if OUTBOX.exists() else []
    return {
        "publicist": _first([D / "proby" / "publicist" / "publicist-report.md", OUTBOX / "publicist-report.md"])
                     or "Публіцист ще не лишив звіту.",
        "commandant": _first([OUTBOX / "commandant-report.md", D / "proby" / "commandant-report.md"])
                      or "Комендант ще не лишив звіту.",
        "release": (f"Опубліковано: {REPO_URL}\n" + _read(OUTBOX / "release-autopilot.log", 600))
                   if (OUTBOX / "release-published.flag").exists() else "Реліз ще не публікувався автопілотом.",
        "train": _read(train[-1], 1200) if train else "Навчання ще не лишило логів.",
        "beam": _read(OUTBOX / "dante-promin.md", 3000) or "Проміня ще немає.",
        "testers": _read(OUTBOX / "testers-report.md", 2500) or "Тестувальники ще не лишили звіту.",
        "for_you": _first([D / "controller" / "for-author.md", D / "controller" / "for-claude.md"]) or DEFAULT_FOR_YOU,
    }


def tickets_list(n=14):
    try:
        return [p.name for p in sorted(FIXES.glob("*.md"))[-n:]]
    except Exception:
        return []


def ask_kermanych(msg: str) -> str:
    try:
        from dante.kermanych import solve
        return solve(msg) or "(порожня відповідь)"
    except Exception as e:
        return f"Керманич недоступний / unavailable: {e}"


def save_upload(name: str, data: str) -> str:
    """EN: save a dropped file; image -> vision describe, text -> first lines. / UA: зберегти файл; зобр.->зір, текст->рядки."""
    safe = (re.sub(r"[^A-Za-z0-9._-]", "_", name or "file")[:80]) or "file"
    raw = base64.b64decode((data or "").split(",")[-1])
    if len(raw) > MAX_UPLOAD:
        return f"Файл завеликий (> {MAX_UPLOAD // (1024*1024)} МБ)."
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / (time.strftime("%Y%m%d-%H%M%S-") + safe)
    dest.write_bytes(raw)
    note = f"Збережено: {dest}"
    low = safe.lower()
    if low.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")):
        try:  # EN: reader-with-eyes / UA: читач-з-очима
            from dante.vision import look
            note += "\n\n👁️ Зір:\n" + look(str(dest), "Опиши стисло, що на зображенні; якщо є текст — наведи його.")
        except Exception as e:
            note += f"\n(зір недоступний: {e})"
    elif low.endswith((".txt", ".md", ".py", ".json", ".csv", ".html", ".toml", ".cfg", ".ini", ".log", ".yaml", ".yml")):
        try:
            note += "\n\nПерші рядки:\n" + dest.read_text(encoding="utf-8", errors="replace")[:1500]
        except Exception:
            pass
    return note


PAGE = r"""<!doctype html><html lang="uk"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Данте</title><style>
:root{--bg:#f3f3f3;--card:#fff;--ink:#1b1b1b;--sub:#5b5b5b;--accent:#0067c0;--line:#e5e5e5;--me:#d8ecff;--ok:#0f7b0f;--warn:#b10e1c}
@media(prefers-color-scheme:dark){:root{--bg:#1f1f1f;--card:#2b2b2b;--ink:#f3f3f3;--sub:#b5b5b5;--accent:#4cc2ff;--line:#3a3a3a;--me:#1f3a52;--ok:#6ccb5f;--warn:#ff99a4}}
*{box-sizing:border-box}body{margin:0;font-family:'Segoe UI Variable','Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--ink)}
.wrap{max-width:1000px;margin:0 auto;padding:16px}h1{font-size:22px;font-weight:650;margin:2px 0}.sub{color:var(--sub);font-size:13px;margin:0 0 12px}
.bar{display:flex;gap:8px;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 12px;font-size:13px}
.pill{padding:3px 11px;border-radius:999px;border:1px solid var(--line)}.pill.ok{color:var(--ok)}.pill.warn{color:var(--warn)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}@media(max-width:720px){.grid{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}.card.full{grid-column:1/-1}
.card h3{margin:0 0 8px;font-size:15px}.card pre{white-space:pre-wrap;font:inherit;font-size:13px;margin:0;max-height:240px;overflow:auto}
.chat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin-top:12px;min-height:150px;max-height:300px;overflow:auto}
.msg{margin:8px 0;padding:10px 12px;border-radius:12px;white-space:pre-wrap;line-height:1.4}.msg.me{background:var(--me);margin-left:48px}.msg.d{border:1px solid var(--line);margin-right:48px}
.row{display:flex;gap:8px;margin-top:8px}textarea{flex:1;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink);resize:vertical;min-height:52px}
button{font:inherit;font-weight:600;padding:10px 18px;border:0;border-radius:12px;background:var(--accent);color:#fff;cursor:pointer}
#drop{border:2px dashed var(--line);border-radius:14px;padding:14px;text-align:center;color:var(--sub);margin-top:12px;cursor:pointer}#drop.hot{border-color:var(--accent);color:var(--accent)}
a{color:var(--accent)}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--ok);margin-right:5px;animation:pulse 1.6s infinite}.dot.off{background:var(--warn);animation:none}
@keyframes pulse{0%{opacity:1}50%{opacity:.25}100%{opacity:1}}
.act{display:flex;gap:14px;flex-wrap:wrap}.act span{font-size:13px}
.arch{background:#8a6d00}.arch.paused{background:var(--warn)}
</style></head><body><div class="wrap">
<h1>Данте</h1><p class="sub">Дружній пульт · локально · пиши запит (Enter) або кинь файл</p>
<div class="bar" id="bar">завантаження…</div>
<div class="row" style="margin-top:10px"><button id="arch" class="arch" onclick="toggleArchant()">…</button><span class="sub" id="archinfo" style="align-self:center"></span></div>
<div class="chat" id="chat"></div>
<div class="row"><textarea id="in" placeholder="Напиши Данте… (Enter — надіслати)"></textarea><button onclick="send()">Надіслати</button></div>
<div id="drop">📎 Кинь сюди файл (зображення — опише зором; текст — покаже вміст) або клікни</div>
<input type="file" id="file" style="display:none">
<div class="grid">
  <div class="card full"><h3>⚡ Активність</h3><div class="act" id="activity">…</div></div>
  <div class="card full"><h3>📌 Що від тебе треба</h3><pre id="for_you">…</pre></div>
  <div class="card"><h3>📣 Публіцист</h3><pre id="publicist">…</pre></div>
  <div class="card"><h3>🛡️ Комендант</h3><pre id="commandant">…</pre></div>
  <div class="card"><h3>🚀 Реліз</h3><pre id="release">…</pre></div>
  <div class="card"><h3>🎓 Навчання</h3><pre id="train">…</pre></div>
  <div class="card full"><h3>🧪 Тестувальники</h3><pre id="testers">…</pre></div>
  <div class="card full"><h3>🔧 Квитки Майстра</h3><pre id="tickets">…</pre></div>
  <div class="card full"><h3>🌅 Ранковий промінь</h3><pre id="beam">…</pre></div>
</div></div><script>
const chat=document.getElementById('chat'),inp=document.getElementById('in'),drop=document.getElementById('drop'),file=document.getElementById('file');
function add(t,w){const d=document.createElement('div');d.className='msg '+(w||'d');d.textContent=t;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;return d;}
async function send(){const m=inp.value.trim();if(!m)return;const saved=inp.value;inp.value='';add(m,'me');const x=add('Керманич думає…','d');
 try{const r=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({msg:m})});x.textContent=(await r.json()).answer||'(порожньо)';}catch(e){x.textContent='Помилка: '+e;inp.value=saved;}}
inp.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send();}});
function upload(f){if(!f)return;const fr=new FileReader();add('⬆ '+f.name,'me');const x=add('Читаю файл…','d');
 fr.onload=async()=>{try{const r=await fetch('/api/upload',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:f.name,data:fr.result})});x.textContent=(await r.json()).note||'готово';}catch(e){x.textContent='Помилка: '+e;}};fr.readAsDataURL(f);}
drop.onclick=()=>file.click();file.onchange=e=>upload(e.target.files[0]);
drop.ondragover=e=>{e.preventDefault();drop.classList.add('hot');};drop.ondragleave=()=>drop.classList.remove('hot');
drop.ondrop=e=>{e.preventDefault();drop.classList.remove('hot');upload(e.dataTransfer.files[0]);};
let archPaused=false;
function renderArch(){const b=document.getElementById('arch'),i=document.getElementById('archinfo');
 if(archPaused){b.textContent='▶ Відновити підтримку арханта';b.classList.add('paused');i.textContent='Пауза: важкі фонові процеси зупинені — батарея береться. Данте й чат працюють.';}
 else{b.textContent='⏸ Призупинити підтримку арханта';b.classList.remove('paused');i.textContent='Підтримка увімкнена. Натисни, щоб зупинити віддачу ресурсів (економія батареї).';}}
async function toggleArchant(){try{const r=await fetch('/api/archant',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({paused:!archPaused})});archPaused=(await r.json()).paused;renderArch();}catch(e){}}
async function refresh(){try{const j=await(await fetch('/api/status')).json();
 archPaused=!!j.archant_paused;renderArch();
 document.getElementById('bar').innerHTML='<span class="pill '+(j.engine=='живий'?'ok':'warn')+'"><span class="dot'+(j.engine=='живий'?'':' off')+'"></span>рушій: '+j.engine+'</span><span class="pill">мережа: '+j.net+'</span><span class="pill">у черзі: '+j.queued+'</span><span class="pill">працює: '+j.running+'</span><span class="pill">квитки: '+j.tickets_open+'/'+j.tickets_closed+'</span><span class="pill '+(j.released?'ok':'')+'">реліз: '+(j.released?'опубл.':'—')+'</span>';
 if(j.activity){document.getElementById('activity').innerHTML=Object.entries(j.activity).map(([k,v])=>'<span><b>'+k+':</b> '+v+'</span>').join('');}}catch(e){}
 try{const r=await(await fetch('/api/reports')).json();for(const k of ['for_you','publicist','commandant','release','train','beam','testers'])if(document.getElementById(k))document.getElementById(k).textContent=r[k]||'—';
  const t=await(await fetch('/api/tickets')).json();document.getElementById('tickets').textContent=(t.items||[]).join('\n')||'Відкритих квитків немає.';}catch(e){}}
add('Данте тут. Став запит, кинь файл або дивись звіти нижче.','d');refresh();setInterval(refresh,15000);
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
        elif self.path == "/api/upload":
            try:
                self._json({"note": save_upload(str(data.get("name", "")), str(data.get("data", "")))})
            except Exception as e:
                self._json({"note": f"Помилка завантаження: {e}"}, 200)
        elif self.path == "/api/archant":
            # EN: ON/OFF switch for this node's support of the Archant (saves laptop battery).
            # UA: вимикач підтримки Арханта цим вузлом (береже батарею ноута).
            try:
                from dante import archant
                st = archant.set_paused(bool(data.get("paused", False)), "веб-кнопка / web button")
                self._json({"paused": bool(st.get("paused", False))})
            except Exception as e:
                self._json({"paused": False, "error": str(e)})
        else:
            self._send(404, b"not found", "text/plain")


def main() -> int:
    import sys
    srv = None
    chosen = None
    for port in PORTS:
        try:
            srv = ThreadingHTTPServer((HOST, port), H)
            chosen = port
            break
        except OSError:
            continue
    if srv is None:
        return 1  # EN: no free port in range / UA: немає вільного порту
    try:
        (OUTBOX).mkdir(parents=True, exist_ok=True)
        (OUTBOX / "web-port.txt").write_text(str(chosen), encoding="ascii")
    except Exception:
        pass
    url = f"http://{HOST}:{chosen}/"
    if "--open" in sys.argv:
        import webbrowser
        webbrowser.open(url)
    print(f"DANTE web dashboard on {url}  (Ctrl+C — stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
