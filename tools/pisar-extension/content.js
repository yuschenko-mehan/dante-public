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

  // EN: noise lines the chat UI shows around an answer. / UA: службові рядки інтерфейсу чату навколо відповіді.
  const NOISE = /^(ChatGPT (може помилятися|can make mistakes|может ошибаться).*|Міркування|Мислення|Думав.*|Thinking.*|Thought for.*|Рассуждение.*|Копіювати|Copy|Повторити|Поділитися|Share|Новий чат|New chat|ChatGPT (сказав|сказал|said):?|Ви сказали:?|Вы сказали:?|You said:?|Остання відповідь|Последний ответ|Latest response)$/i;
  function afterToken(tok) {
    // EN: ignore the input box itself (0.1.2: the token was found in the unsent draft)
    // UA: не рахувати саме поле вводу (у 0.1.2 мітку знаходило в ненадісланій чернетці)
    const b = box();
    let t = document.body ? document.body.innerText : "";
    if (b && b.innerText && b.innerText.includes(tok)) t = t.replace(b.innerText, "");
    if (b && b.value && b.value.includes(tok)) t = t.replace(b.value, "");
    const i = t.lastIndexOf(tok);
    if (i < 0) return "";
    return t.slice(i + tok.length).split("\n").map((l) => l.trim()).filter((l) => l && !NOISE.test(l)).join("\n").trim();
  }
  function generating() {
    // EN: only the explicit stop button (aria-label "Stop" matched unrelated buttons in 0.1.1 -> waited forever).
    // UA: лише явна кнопка зупинки (у 0.1.1 збіг aria-label «Stop» з іншими кнопками -> вічне очікування).
    return [...document.querySelectorAll('[data-testid="stop-button"], button[aria-label="Stop streaming"], button[aria-label="Остановить потоковую передачу"], button[aria-label="Зупинити потокову передачу"]')].some(vis);
  }

  async function ask(prompt, timeoutMs) {
    if (loggedOut()) return { ok: false, error: "потрібен вхід автора на цьому сайті" };
    let el = null;
    for (let i = 0; i < 30 && !(el = box()); i++) await sleep(1000);
    if (!el) return { ok: false, error: "поле вводу не знайдено" };
    const tok = `[DANTE-${Math.floor(1e8 + Math.random() * 9e8)}]`;
    type(el, `${prompt}\n\n${tok}`);          // EN: token LAST — answer = text after it / UA: мітка В КІНЦІ
    await sleep(700);
    let sentBtn = false;
    const draft = () => { const b = box(); return b ? (b.value || b.innerText || "") : ""; };
    for (let k = 0; k < 6; k++) {
      sentBtn = clickSend(box() || el) || sentBtn;
      await sleep(2500);
      if (!draft().includes(tok)) break;              // EN: draft cleared = sent / UA: поле очистилось = надіслано
    }
    if (draft().includes(tok)) return { ok: false, error: `не вдалося надіслати (кнопка: ${sentBtn}, видима: ${document.visibilityState})` };
    const end = Date.now() + timeoutMs;
    let last = "", same = 0;
    const t0 = Date.now();
    while (Date.now() < end) {
      await sleep(3000);
      const a = afterToken(tok);
      if (generating() || Date.now() - t0 < 8000) { same = 0; last = a; continue; }
      if (a && a === last) {
        if (++same >= 2) {
          for (let k = 0; k < 10 && location.pathname.length < 3; k++) await sleep(1000);   // EN: wait for /c/<id>
          return { ok: true, text: a, url: location.href };
        }
      } else { same = 0; last = a; }
    }
    return last ? { ok: true, text: last, url: location.href, note: "timeout, partial" }
                : { ok: false, error: `відповідь не з'явилась (мітка на сторінці: ${document.body.innerText.includes(tok)}, генерує: ${generating()}, кнопка: ${sentBtn}, видима: ${document.visibilityState})` };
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
    if (msg.type === "ask") {
      // EN: answer at once, report the result later with a new message / UA: одразу «почав», результат — окремим повідомленням
      reply({ started: true });
      ask(msg.prompt, msg.timeoutMs || 240000).catch((e) => ({ ok: false, error: String(e).slice(0, 150) }))
        .then((res) => chrome.runtime.sendMessage({ type: "done", res }));
      return false;
    }
    else if (msg.type === "archive") archive(msg.url).then(reply);
    else return false;
    return true;
  });
})();
