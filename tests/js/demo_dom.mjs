// EN: drives the REAL DANTE dashboard pages in jsdom (a browser DOM in Node), against a test server started by
//     tests/test_demo_mode.py. No real browser is downloaded. Prints one JSON line with the result.
// UA: керує СПРАВЖНІМИ сторінками панелі Данте в jsdom (DOM браузера в Node) проти тестового сервера з
//     tests/test_demo_mode.py. Справжній браузер не завантажується. Друкує один рядок JSON з результатом.
//
// node demo_dom.mjs <base-url> demo|buttons|controls [role,role...]
import { JSDOM, VirtualConsole } from "jsdom";

const [base, mode, rolesArg] = process.argv.slice(2);
const roles = (rolesArg || "chumak").split(",").filter(Boolean);
const errors = [];
process.on("unhandledRejection", (e) => errors.push("unhandledRejection: " + (e && e.stack || e)));

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function open(path, storage, opts = {}) {
  const url = new URL(path, base).href;
  const html = await (await fetch(url)).text();
  const vc = new VirtualConsole();
  const pageErrors = [];
  vc.on("jsdomError", (e) => {
    const m = String(e && (e.message || e));
    if (/Not implemented: (HTMLInputElement.prototype.click|window.scrollTo)/.test(m)) return;
    pageErrors.push(m);
  });
  const state = { nav: null, inflight: 0, statuses: [], pageErrors };
  const dom = new JSDOM(html, {
    url, runScripts: "dangerously", pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(w) {
      for (const [k, v] of Object.entries(storage)) w.sessionStorage.setItem(k, v);
      w.DANTE_DEMO_FAST = true;
      if (opts.manual) w.DANTE_DEMO_MANUAL = true;
      w.DANTE_DEMO_NAV = (u) => { state.nav = u; };
      w.Element.prototype.scrollIntoView = function () {};
      w.fetch = async (u, o) => {
        state.inflight++;
        try {
          const r = await fetch(new URL(u, url).href, o);
          state.statuses.push({ url: String(u), status: r.status });
          return r;
        } finally { state.inflight--; }
      };
      w.addEventListener("error", (e) => pageErrors.push("error: " + (e.message || e.error)));
    },
  });
  return { dom, w: dom.window, state };
}

function dump(w) {
  const o = {};
  for (let i = 0; i < w.sessionStorage.length; i++) {
    const k = w.sessionStorage.key(i);
    o[k] = w.sessionStorage.getItem(k);
  }
  return o;
}

async function settle(p, ms = 150) {
  // EN: wait until no request is in flight for a moment / UA: чекати, поки запити не стихнуть
  let quiet = 0;
  for (let i = 0; i < 400 && quiet < 3; i++) {
    await sleep(ms / 3);
    quiet = p.state.inflight === 0 ? quiet + 1 : 0;
  }
}

async function until(cond, ms = 60000) {
  const t0 = Date.now();
  while (!cond()) {
    if (Date.now() - t0 > ms) return false;
    await sleep(25);
  }
  return true;
}

async function runDemo() {
  let storage = {};
  let path = "/?demo=1&fast=1";
  const pages = [];
  let last = null;
  for (let hop = 0; hop < 10; hop++) {
    const p = await open(path, storage);
    pages.push(path);
    await until(() => p.state.nav || (p.w.DANTE_DEMO && p.w.DANTE_DEMO.done), 90000);
    errors.push(...p.state.pageErrors);
    storage = dump(p.w);
    if (p.state.nav && !(p.w.DANTE_DEMO && p.w.DANTE_DEMO.done)) {
      path = p.state.nav;
      p.w.close();
      continue;
    }
    last = p;
    break;
  }
  const res = { pages, errors, statuses: [] };
  if (!last) { res.error = "demo did not finish"; return res; }
  const w = last.w;
  res.done = storage["dante-demo-done"] || null;
  res.log = JSON.parse(storage["dante-demo-log"] || "[]");
  res.steps = w.DANTE_DEMO.steps.length;
  res.caption = w.document.querySelector("#demo-cap").textContent;
  res.sidLeft = w.sessionStorage.getItem("dante-demo-sid");
  w.document.querySelector("#demo-exit").click();
  await until(() => last.state.nav, 5000);
  res.exitNav = last.state.nav;
  res.storageAfterExit = dump(w);
  w.close();
  return res;
}

async function clickAll(path, extraSkip = []) {
  const p = await open(path, {}, { manual: true });
  const w = p.w, d = w.document;
  await w.__demo.ready;
  await settle(p);
  const skip = new Set(["demo-start", "demo-back", "demo-pause", "demo-next", "demo-exit", ...extraSkip]);
  const buttons = [...d.querySelectorAll("button")];
  const clicked = [];
  const fill = () => {
    for (const el of d.querySelectorAll("textarea, input:not([type=file])")) el.value = "перевірка демо";
  };
  for (const b of buttons) {
    if (skip.has(b.id)) continue;
    if (b.offsetParent === null && b.closest("[style*='display:none']")) continue;
    fill();
    const before = p.state.statuses.length;
    b.click();
    await settle(p);
    clicked.push({ id: b.id, text: b.textContent.trim(), requests: p.state.statuses.slice(before) });
  }
  // EN: the file drop zone is clickable too / UA: поле для файлу теж натискається
  d.querySelector("#drop") && d.querySelector("#drop").click();
  // EN: links of the page lead to real pages / UA: посилання сторінки ведуть на справжні сторінки
  const links = [];
  for (const a of d.querySelectorAll("a[href^='/']")) {
    const r = await fetch(new URL(a.getAttribute("href"), base).href);
    links.push({ href: a.getAttribute("href"), status: r.status });
  }
  const all = [...d.querySelectorAll("button")].map((b) => b.id || b.textContent.trim());
  // EN: last, the «🎬 Демо» button itself / UA: наостанок сама кнопка «🎬 Демо»
  d.querySelector("#demo-start").disabled = false;
  d.querySelector("#demo-start").click();
  await until(() => p.state.nav, 3000);
  const out = { path, all, clicked, links, statuses: p.state.statuses, demoStartNav: p.state.nav,
                errors: p.state.pageErrors };
  w.close();
  return out;
}

async function controls() {
  const p = await open("/?demo=1&fast=1", {}, { manual: true });
  const w = p.w, d = w.document, A = () => w.DANTE_DEMO;
  await w.__demo.ready;
  await settle(p);
  const res = { start: { idx: A().idx, paused: A().paused, logLen: A().log().length } };
  const idle = () => until(() => !A().busy, 20000);
  d.querySelector("#demo-next").click(); await sleep(30); await idle();
  res.afterNext1 = { idx: A().idx, log: A().log().map((x) => x && x.ok) };
  d.querySelector("#demo-next").click(); await sleep(30); await idle();
  res.afterNext2 = { idx: A().idx, log: A().log().map((x) => x && x.ok), input: d.querySelector("#in").value };
  d.querySelector("#demo-back").click(); await sleep(30); await idle();
  res.afterBack = { idx: A().idx, log: A().log().map((x) => x && x.ok) };
  d.querySelector("#demo-pause").click();   // EN: paused -> running / UA: пауза -> далі
  await until(() => A().idx >= 3, 20000);
  d.querySelector("#demo-pause").click();   // EN: running -> paused / UA: далі -> пауза
  await idle();
  res.afterPause = { idx: A().idx, paused: A().paused, label: d.querySelector("#demo-pause").textContent };
  const idxPaused = A().idx;
  await sleep(300);
  res.stayedPaused = A().idx === idxPaused;
  res.caption = d.querySelector("#demo-cap").textContent;
  d.querySelector("#demo-exit").click();
  await until(() => p.state.nav, 5000);
  res.exitNav = p.state.nav;
  res.storageAfterExit = dump(w);
  res.errors = p.state.pageErrors;
  w.close();
  return res;
}

let out;
try {
  if (mode === "demo") out = await runDemo();
  else if (mode === "buttons") {
    out = { pages: [] };
    out.pages.push(await clickAll("/?demo=1&manual=1&fast=1"));
    for (const r of roles) out.pages.push(await clickAll(`/role/${r}?demo=1&manual=1&fast=1`));
  } else if (mode === "controls") out = await controls();
  else out = { error: "unknown mode " + mode };
} catch (e) {
  out = { error: String(e && e.stack || e) };
}
out.errors = [...(out.errors || []), ...errors];
console.log("RESULT " + JSON.stringify(out));
process.exit(0);
