// DANTE «Писар» — background worker. Talks ONLY to DANTE on this PC (127.0.0.1:48100-48109).
// Фоновий працівник: спілкується ЛИШЕ з Данте на цьому ПК. Паролів не бачить і не вводить.
const SITES = {
  chatgpt: "https://chatgpt.com/",
  gemini: "https://gemini.google.com/app",
  qwen: "https://chat.qwen.ai/",
  deepseek: "https://chat.deepseek.com/",
  mistral: "https://chat.mistral.ai/chat",
};
const KEEP_DAYS = 3;          // EN: archive DANTE chats after 3 days / UA: архівувати чати Данте через 3 дні
let busy = false;

// EN: 0.1.6 — DANTE asks for its token on every /api/pisar/* call (audit 18.12). The token sits in the
//     dashboard page (<meta name="dante-token">); only this PC and this extension can read that page.
// UA: 0.1.6 — Данте вимагає токен на кожен /api/pisar/* (аудит 18.12). Токен лежить у сторінці дашборда;
//     прочитати її можуть лише цей ПК і це розширення.
let TOKEN = "";

async function readToken(base) {
  try {
    const html = await (await fetch(`${base}/`, { cache: "no-store" })).text();
    const m = html.match(/name="dante-token" content="([^"]+)"/);
    TOKEN = m ? m[1] : "";
  } catch (e) { TOKEN = ""; }
}

function api(url, opts = {}) {
  const o = Object.assign({ cache: "no-store" }, opts);
  o.headers = Object.assign({}, opts.headers || {}, { "X-Dante-Token": TOKEN });
  return fetch(url, o);
}

async function dante() {
  const cached = (await chrome.storage.local.get("port")).port;
  const ports = cached ? [cached] : [];
  for (let p = 48100; p <= 48109; p++) if (p !== cached) ports.push(p);
  for (const p of ports) {
    try {
      const r = await fetch(`http://127.0.0.1:${p}/api/status`, { cache: "no-store" });
      if (r.ok) {
        await chrome.storage.local.set({ port: p });
        const base = `http://127.0.0.1:${p}`;
        await readToken(base);
        return base;
      }
    } catch (e) {}
  }
  return null;
}

function waitTabComplete(tabId, ms = 60000) {
  return new Promise((resolve) => {
    const t = setTimeout(() => { chrome.tabs.onUpdated.removeListener(on); resolve(false); }, ms);
    function on(id, info) { if (id === tabId && info.status === "complete") { clearTimeout(t); chrome.tabs.onUpdated.removeListener(on); resolve(true); } }
    chrome.tabs.onUpdated.addListener(on);
  });
}

async function sendToTab(tabId, msg, tries = 20) {
  for (let i = 0; i < tries; i++) {
    try { return await chrome.tabs.sendMessage(tabId, msg); } catch (e) { await new Promise(r => setTimeout(r, 1500)); }
  }
  return { ok: false, error: "content script не відповів" };
}

async function finish(tabId, res) {
  const jobs = (await chrome.storage.local.get("jobs")).jobs || {};
  const j = jobs[tabId];
  if (!j) return;
  delete jobs[tabId];
  await chrome.storage.local.set({ jobs });
  if (!res.ok && /не вдалося надіслати/.test(res.error || "") && !j.inWindow && j.task) {
    try { await chrome.tabs.remove(tabId); } catch (e) {}
    return startJob(j.task, j.base, true);
  }
  try {
    if (!TOKEN) await readToken(j.base);
    await api(`${j.base}/api/pisar/result`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: j.id, text: res.text || "", url: res.url || "", error: res.ok ? "" : (res.error || "?") }),
    });
  } catch (e) {}
  try { await chrome.tabs.remove(tabId); } catch (e) {}
}

chrome.runtime.onMessage.addListener((msg, sender) => {
  if (msg && msg.type === "done" && sender.tab) finish(sender.tab.id, msg.res);
});

// EN: background tab first; if the site refuses to send from a hidden tab -> retry in a small unfocused window.
// UA: спершу фонова вкладка; якщо сайт не надсилає з прихованої — повтор у малому нефокусному вікні.
async function startJob(task, base, inWindow) {
  let tabId;
  if (inWindow) {
    const w = await chrome.windows.create({ url: SITES[task.site], focused: false, width: 520, height: 720, left: 0, top: 0 });
    tabId = w.tabs[0].id;
  } else tabId = (await chrome.tabs.create({ url: SITES[task.site], active: false })).id;
  const jobs = (await chrome.storage.local.get("jobs")).jobs || {};
  jobs[tabId] = { id: task.id, base, t: Date.now(), task, inWindow };
  await chrome.storage.local.set({ jobs });
  await waitTabComplete(tabId);
  const r0 = await sendToTab(tabId, { type: "ask", prompt: task.prompt, timeoutMs: 240000 });
  if (!r0 || !r0.started) await finish(tabId, r0 || { ok: false, error: "content script не відповів" });
}

async function tick() {
  if (busy) return;
  busy = true;
  try {
    const base = await dante();
    if (!base) return;
    // EN: a task for any site / UA: задача для будь-якого сайту
    const r = await api(`${base}/api/pisar/next?sites=${Object.keys(SITES).join(",")}`);
    const task = await r.json();
    if (task && task.id) {
      // EN: 0.1.3 — no long sendMessage (the service worker was killed while waiting); the page reports back itself.
      // UA: 0.1.3 — без довгого очікування (воркер вбивався під час чекання); сторінка сама повідомляє результат.
      await startJob(task, base, false);
      return;
    }
    // EN: jobs whose page vanished for >6 min -> report error / UA: зависла сторінка -> помилка
    const jobs0 = (await chrome.storage.local.get("jobs")).jobs || {};
    for (const [tid, j] of Object.entries(jobs0))
      if (Date.now() - j.t > 360000) await finish(Number(tid), { ok: false, error: "сторінка не повідомила результат за 6 хв" });
    // EN: Cleaner — archive old DANTE chats (archive only, never delete) / UA: Прибиральник — лише архів
    const c = await (await api(`${base}/api/pisar/cleanup?keep_days=${KEEP_DAYS}`)).json();
    const item = (c.items || [])[0];
    if (item) {
      const tab = await chrome.tabs.create({ url: item.url, active: false });
      await waitTabComplete(tab.id);
      const res = await sendToTab(tab.id, { type: "archive", url: item.url });
      await api(`${base}/api/pisar/archived`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: item.url, ok: !!res.ok, note: res.note || res.error || "" }),
      });
      try { await chrome.tabs.remove(tab.id); } catch (e) {}
    }
  } catch (e) {
    // EN: DANTE not running — try again later / UA: Данте не запущено — спробуємо пізніше
  } finally {
    busy = false;
  }
}

chrome.alarms.create("pisar", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "pisar") tick(); });
chrome.runtime.onStartup.addListener(tick);
chrome.runtime.onInstalled.addListener(tick);
chrome.action.onClicked.addListener(tick);
