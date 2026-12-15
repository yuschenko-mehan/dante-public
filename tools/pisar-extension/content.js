// DANTE «Писар» — content script on AI chat pages. Types the prompt, waits for a stable answer, returns it.
// Скрипт на сторінках чатів: вводить запит, чекає стабільну відповідь, повертає її. Паролів не торкається.
(() => {
  const SEND = ['button[data-testid="send-button"]', 'button[aria-label*="Send" i]', 'button[aria-label*="Надіслати"]',
    'button.send-button', '.ds-button--primary.ds-button--filled', 'div[class*="send-button"]', 'button[type="submit"]'];
  const vis = (e) => e && e.offsetParent !== null;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const loggedOut = () => /sign[_-]?in|log[_-]?in|auth/i.test(location.href);

  function box() {
    const pref = [...document.querySelectorAll('#prompt-textarea, .ql-editor[contenteditable="true"], textarea#chat-input, .ProseMirror[contenteditable="true"], textarea')].filter(vis);
    const all = pref.length ? pref : [...document.querySelectorAll('[contenteditable="true"]')].filter(vis);
    return all[all.length - 1] || null;
  }

  function type(el, text) {
    el.focus();
    if (el.tagName === "TEXTAREA") {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(el, text);
      el.dispatchEvent(new Event("input", { bubbles: true }));
    } else {
      document.execCommand("selectAll", false, null);
      document.execCommand("insertText", false, text);
    }
  }

  function clickSend(el) {
    let area = el; for (let k = 0; k < 8 && area.parentElement; k++) area = area.parentElement;
    for (const s of SEND) {
      const b = [...area.querySelectorAll(s)].find((e) => vis(e) && !e.disabled && e.getAttribute("aria-disabled") !== "true");
      if (b) { for (const t of ["pointerdown", "mousedown", "pointerup", "mouseup"]) b.dispatchEvent(new MouseEvent(t, { bubbles: true })); b.click(); return true; }
    }
    for (const t of ["keydown", "keypress", "keyup"]) el.dispatchEvent(new KeyboardEvent(t, { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
    return false;
  }

  function afterToken(tok) {
    const t = document.body ? document.body.innerText : "";
    const i = t.lastIndexOf(tok);
    return i < 0 ? "" : t.slice(i + tok.length).trim();
  }

  async function ask(prompt, timeoutMs) {
    if (loggedOut()) return { ok: false, error: "потрібен вхід автора на цьому сайті" };
    let el = null;
    for (let i = 0; i < 30 && !(el = box()); i++) await sleep(1000);
    if (!el) return { ok: false, error: "поле вводу не знайдено" };
    const tok = `[DANTE-${Math.floor(1e8 + Math.random() * 9e8)}]`;
    type(el, `${prompt}\n\n(${tok} — службова мітка, не повторюй її)`);
    await sleep(700);
    clickSend(el);
    const end = Date.now() + timeoutMs;
    let last = "", same = 0;
    while (Date.now() < end) {
      await sleep(3000);
      const a = afterToken(tok);
      if (a && a === last) { if (++same >= 3) return { ok: true, text: a, url: location.href }; }
      else { same = 0; last = a; }
    }
    return last ? { ok: true, text: last, url: location.href, note: "timeout, partial" } : { ok: false, error: "відповідь не з'явилась" };
  }

  async function archive(url) {
    // EN: ARCHIVE only (reversible). ChatGPT has an API for it; other sites — reported for manual tidy-up.
    // UA: лише АРХІВ (можна повернути). У ChatGPT є для цього API; інші сайти — звіт для ручного прибирання.
    if (location.hostname === "chatgpt.com") {
      const m = url.match(/\/c\/([0-9a-f-]+)/i);
      if (!m) return { ok: false, error: "не знайшов id чату" };
      try {
        const s = await (await fetch("/api/auth/session", { credentials: "include" })).json();
        const r = await fetch(`/backend-api/conversation/${m[1]}`, {
          method: "PATCH", credentials: "include",
          headers: { "Content-Type": "application/json", Authorization: `Bearer ${s.accessToken}` },
          body: JSON.stringify({ is_archived: true }),
        });
        return r.ok ? { ok: true, note: "заархівовано в ChatGPT" } : { ok: false, error: `HTTP ${r.status}` };
      } catch (e) { return { ok: false, error: String(e).slice(0, 120) }; }
    }
    return { ok: false, note: `архівування для ${location.hostname} ще не вміє — лишаю` };
  }

  chrome.runtime.onMessage.addListener((msg, _s, reply) => {
    if (msg.type === "ask") ask(msg.prompt, msg.timeoutMs || 240000).then(reply);
    else if (msg.type === "archive") archive(msg.url).then(reply);
    else return false;
    return true;
  });
})();
