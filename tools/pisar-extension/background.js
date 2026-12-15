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

async function dante() {
  const cached = (await chrome.storage.local.get("port")).port;
  const ports = cached ? [cached] : [];
  for (let p = 48100; p <= 48109; p++) if (p !== cached) ports.push(p);
  for (const p of ports) {
    try {
      const r = await fetch(`http://127.0.0.1:${p}/api/status`, { cache: "no-store" });
      if (r.ok) { await chrome.storage.local.set({ port: p }); return `http://127.0.0.1:${p}`; }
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

async function tick() {
  if (busy) return;
  busy = true;
  try {
    const base = await dante();
    if (!base) return;
    // EN: a task for any site / UA: задача для будь-якого сайту
    const r = await fetch(`${base}/api/pisar/next?sites=${Object.keys(SITES).join(",")}`, { cache: "no-store" });
    const task = await r.json();
    if (task && task.id) {
      const tab = await chrome.tabs.create({ url: SITES[task.site], active: false });
      await waitTabComplete(tab.id);
      const res = await sendToTab(tab.id, { type: "ask", prompt: task.prompt, timeoutMs: 240000 });
      await fetch(`${base}/api/pisar/result`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: task.id, text: res.text || "", url: res.url || "", error: res.ok ? "" : (res.error || "?") }),
      });
      try { await chrome.tabs.remove(tab.id); } catch (e) {}
      return;
    }
    // EN: Cleaner — archive old DANTE chats (archive only, never delete) / UA: Прибиральник — лише архів
    const c = await (await fetch(`${base}/api/pisar/cleanup?keep_days=${KEEP_DAYS}`, { cache: "no-store" })).json();
    const item = (c.items || [])[0];
    if (item) {
      const tab = await chrome.tabs.create({ url: item.url, active: false });
      await waitTabComplete(tab.id);
      const res = await sendToTab(tab.id, { type: "archive", url: item.url });
      await fetch(`${base}/api/pisar/archived`, {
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
