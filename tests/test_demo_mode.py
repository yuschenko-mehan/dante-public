"""Spec (Mykola, 29.12.2026; docs/DEMO.md): DANTE has a self-running demo. The dashboard («пульт») walks a full
working cycle by itself on the REAL page (same buttons and handlers), in a temporary sandbox with canned AI
answers, never touching the author's folders, and cleans everything up at the end.
Специфікація: у Данте є самостійне демо. Пульт сам проходить повний робочий цикл на СПРАВЖНІЙ сторінці (ті самі
кнопки й обробники) у тимчасовій пісочниці з підставними відповідями ШІ, не чіпає тек автора і все прибирає.

Three layers / три рівні:
  1. the sandbox itself (dante/demo.py) — pure Python;
  2. the web server: demo requests go ONLY to the sandbox, never to the real handlers;
  3. the real pages in jsdom (tests/js/demo_dom.mjs): the whole demo to the end, its controls, and every button
     of every page. Needs Node + `npm ci` in tests/js; skipped locally without them, REQUIRED in CI
     (DANTE_REQUIRE_JS_TESTS=1).
"""
import http.client
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from dante import demo
from dante import webform as W

ROOT = Path(__file__).resolve().parent.parent
JS_DIR = ROOT / "tests" / "js"
TOKEN = "demo-test-" + "x" * 30   # fake test token, not a secret / тестовий токен, не секрет

# EN: real handlers that a demo tab must never reach / UA: справжні обробники, яких демо не має торкатися
REAL_HANDLERS = ("ask_kermanych", "save_upload", "to_railway", "publicist_ask", "role_ask", "role_run",
                 "check_models", "add_model", "set_paused", "status_data", "reports_data", "tickets_list",
                 "monitors_data", "models_data", "projects_data", "publicist_history", "role_history",
                 "role_report", "mark_archived")


def _snapshot(folder: Path) -> dict:
    """EN: names + sizes + mtimes of a real folder (to prove the demo did not touch it). / UA: зліпок теки."""
    out = {}
    if folder.is_dir():
        for f in folder.rglob("*"):
            try:
                st = f.stat()
                out[str(f)] = (st.st_size, st.st_mtime_ns)
            except OSError:
                pass
    return out


class SandboxCycle(unittest.TestCase):
    """EN: the whole cycle through demo.handle, as the page drives it. / UA: увесь цикл через demo.handle."""

    def setUp(self):
        self.sb = demo.start()
        self.sid = self.sb.sid

    def tearDown(self):
        demo.cleanup(self.sid)

    def h(self, method, path, data=None):
        return demo.handle(method, path, data or {}, self.sid, W.ROLE_WINDOWS)

    def test_sandbox_is_a_temp_folder_outside_the_repo(self):
        d = self.sb.dir.resolve()
        self.assertTrue(d.is_dir())
        self.assertTrue(d.name.startswith(demo.PREFIX))
        self.assertTrue(str(d).startswith(str(Path(tempfile.gettempdir()).resolve())))
        self.assertNotIn(str(ROOT.resolve()), str(d))

    def test_full_cycle_and_cleanup(self):
        code, st = self.h("GET", "/api/status")
        self.assertEqual(code, 200)
        self.assertTrue(st["demo"])
        self.assertEqual(st["queued"], 0)
        code, a = self.h("POST", "/api/ask", {"msg": "Зроби функцію suma"})
        self.assertIn("Залізниця", a["answer"])
        self.assertIn("Чумак", a["answer"])
        code, a = self.h("POST", "/api/train", {"text": "функція suma і тест"})
        self.assertIn("у черзі: 1", a["answer"])
        self.assertEqual(self.h("GET", "/api/status")[1]["queued"], 1)
        code, e = self.h("POST", "/api/demo/engine")
        self.assertTrue(e["ok"], e)          # EN: the canned code's test REALLY ran / UA: тест справді пройшов
        self.assertIn("OK", e["output"])
        self.assertTrue((self.sb.dir / "projects" / demo.PROJECT / "solution.py").is_file())
        projs = self.h("GET", "/api/projects")[1]["items"]
        self.assertEqual(projs[0]["id"], demo.PROJECT)
        self.assertIn("готово", projs[0]["status"])
        self.assertIn("пройдено", self.h("GET", "/api/reports")[1]["railway"])
        import base64
        note = self.h("POST", "/api/upload", {"name": "../../evil name.txt",
                                              "data": "data:text/plain;base64," + base64.b64encode(
                                                  "рядок один".encode()).decode()})[1]["note"]
        self.assertIn("рядок один", note)
        saved = list((self.sb.dir / "inbox" / "files").iterdir())
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].resolve().parent, (self.sb.dir / "inbox" / "files").resolve())
        self.assertNotIn("..", saved[0].name)
        a = self.h("POST", "/api/role/chumak/ask", {"msg": "Де стане в пригоді?"})[1]
        self.assertIn(demo.PROJECT, a["answer"])
        self.assertEqual(len(self.h("GET", "/api/role/chumak/history")[1]["items"]), 2)
        self.h("POST", "/api/role/chumak/run", {"project": demo.PROJECT, "about": "приклад"})
        rep = self.h("GET", "/api/role/chumak/report")[1]["text"]
        self.assertIn(demo.PROJECT, rep)
        self.assertIn("пройдено", rep)
        self.assertIn(demo.PROJECT, self.h("GET", "/api/reports")[1]["chumak"])
        folder = self.sb.dir
        code, c = self.h("POST", "/api/demo/cleanup")
        self.assertTrue(c["removed"])
        self.assertFalse(folder.exists())
        self.assertEqual(self.h("GET", "/api/status")[0], 410)

    def test_engine_needs_a_queued_task(self):
        self.assertFalse(self.h("POST", "/api/demo/engine")[1]["ok"])

    def test_role_run_rejects_path_tricks(self):
        a = self.h("POST", "/api/role/chumak/run", {"project": "../../etc"})[1]["answer"]
        self.assertIn("Не запускаю", a)

    def test_unknown_routes_and_roles_are_not_served(self):
        self.assertEqual(self.h("GET", "/api/nothing")[0], 404)
        self.assertEqual(self.h("POST", "/api/nothing")[0], 404)
        self.assertEqual(self.h("GET", "/api/role/nobody/history")[0], 404)
        self.assertEqual(self.h("PUT", "/api/status")[0], 405)

    def test_models_add_never_stores_a_key(self):
        before = _snapshot(ROOT / "keys.txt") if (ROOT / "keys.txt").exists() else None
        a = self.h("POST", "/api/models/add", {"name": "x", "url": "https://example.invalid/v1", "model": "m",
                                              "key": "not-a-real-key"})[1]["answer"]
        self.assertIn("не зберігаються", a)
        self.assertFalse(any("not-a-real-key" in f.read_text("utf-8", "replace")
                             for f in self.sb.dir.rglob("*") if f.is_file()))
        if before is not None:
            self.assertEqual(before, _snapshot(ROOT / "keys.txt"))

    def test_unknown_session(self):
        code, _ = demo.handle("GET", "/api/status", {}, "no-such-session", W.ROLE_WINDOWS)
        self.assertEqual(code, 410)


class _LiveServer(unittest.TestCase):
    """EN: the real web server on a free port; real handlers replaced by recorders. / UA: справжній сервер."""

    @classmethod
    def setUpClass(cls):
        cls.calls = []
        cls.saved = {n: getattr(W, n) for n in REAL_HANDLERS if hasattr(W, n)}
        for n in cls.saved:
            setattr(W, n, (lambda name: (lambda *a, **k: cls.calls.append(name) or {}))(n))
        cls.old_token = W._TOKEN.get("v")
        W._TOKEN["v"] = TOKEN
        cls.srv = W.ExclusiveServer(("127.0.0.1", 0), W.H)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        for n, f in cls.saved.items():
            setattr(W, n, f)
        W._TOKEN["v"] = cls.old_token

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        hd = {"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json"}
        hd.update(headers or {})
        try:
            c.request(method, path, body=json.dumps(body or {}).encode() if method == "POST" else None, headers=hd)
            r = c.getresponse()
            raw = r.read()
            try:
                return r.status, json.loads(raw.decode("utf-8"))
            except ValueError:
                return r.status, raw.decode("utf-8", "replace")
        finally:
            c.close()


class ServerRouting(_LiveServer):
    """EN: the real web server sends demo requests ONLY to the sandbox. / UA: сервер шле демо лише в пісочницю."""

    def test_demo_never_reaches_real_handlers(self):
        self.calls.clear()
        code, j = self.req("POST", "/api/demo/start", headers={"X-Dante-Token": TOKEN})
        self.assertEqual(code, 200)
        sid = j["sid"]
        hd = {"X-Dante-Token": TOKEN, "X-Dante-Demo": sid}
        for path in ("/api/status", "/api/reports", "/api/tickets", "/api/monitors", "/api/models",
                     "/api/projects", "/api/publicist/history", "/api/role/chumak/history",
                     "/api/role/kharakternyk/report"):
            self.assertEqual(self.req("GET", path, headers=hd)[0], 200, path)
        for path, body in (("/api/ask", {"msg": "suma"}), ("/api/train", {"text": "suma"}),
                           ("/api/upload", {"name": "a.txt", "data": "YQ=="}),
                           ("/api/publicist/ask", {"msg": "?"}), ("/api/models/check", {}),
                           ("/api/models/add", {"key": "k"}), ("/api/archant", {"paused": True}),
                           ("/api/role/chumak/ask", {"msg": "?"}), ("/api/role/chumak/run", {"project": "p"})):
            self.assertEqual(self.req("POST", path, body, headers=hd)[0], 200, path)
        self.assertEqual(self.calls, [], "a demo request reached a real handler")
        self.assertEqual(self.req("POST", "/api/demo/cleanup", headers=hd)[1]["removed"], True)
        self.assertEqual(self.req("GET", "/api/status", headers=hd)[0], 410)
        self.assertEqual(self.calls, [])

    def test_demo_header_without_token_is_refused(self):
        sid = demo.start().sid
        try:
            code, _ = self.req("GET", "/api/status", headers={"X-Dante-Demo": sid})
            self.assertEqual(code, 403)
            code, _ = self.req("POST", "/api/demo/start")
            self.assertEqual(code, 403)
        finally:
            demo.cleanup(sid)

    def test_pages_have_the_demo_button_and_ids(self):
        code, page = self.req("GET", "/?demo=1")
        self.assertEqual(code, 200)
        for needle in ('id="demo-start"', 'id="btn-send"', 'id="btn-railway"', "X-Dante-Demo", "Крок "):
            self.assertIn(needle, page)
        for key in W.ROLE_WINDOWS:
            code, page = self.req("GET", f"/role/{key}?demo=1")
            self.assertEqual(code, 200, key)
            self.assertIn('id="demo-start"', page)
            self.assertIn(f'data-role="{key}"', page)

    def test_demo_start_writes_nothing_into_the_real_folders(self):
        real = [ROOT / "outbox", ROOT / "inbox", ROOT / "projects"]
        before = [_snapshot(d) for d in real]
        code, j = self.req("POST", "/api/demo/start", headers={"X-Dante-Token": TOKEN})
        hd = {"X-Dante-Token": TOKEN, "X-Dante-Demo": j["sid"]}
        self.req("POST", "/api/train", {"text": "suma"}, headers=hd)
        self.req("POST", "/api/demo/engine", headers=hd)
        self.req("POST", "/api/demo/cleanup", headers=hd)
        self.assertEqual(before, [_snapshot(d) for d in real])


def _node():
    return shutil.which("node")


def _js_ready():
    return bool(_node()) and (JS_DIR / "node_modules" / "jsdom").is_dir()


@unittest.skipUnless(_js_ready() or os.environ.get("DANTE_REQUIRE_JS_TESTS") == "1",
                     "Node + jsdom not installed (run `npm ci` in tests/js) / немає Node чи jsdom")
class RealPagesInJsdom(_LiveServer):
    """EN: the REAL pages, driven in jsdom. / UA: СПРАВЖНІ сторінки в jsdom."""

    def node(self, mode):
        self.assertTrue(_js_ready(), "CI must install Node + jsdom (npm ci in tests/js)")
        r = subprocess.run([_node(), "demo_dom.mjs", f"http://127.0.0.1:{self.port}", mode,
                            ",".join(W.ROLE_WINDOWS)], cwd=str(JS_DIR), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        line = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
        self.assertTrue(line, r.stdout[-2000:] + r.stderr[-2000:])
        out = json.loads(line[-1][len("RESULT "):])
        self.assertNotIn("error", out, out.get("error"))
        self.assertEqual(out.get("errors"), [], out.get("errors"))
        return out

    def test_whole_demo_runs_to_the_end(self):
        self.calls.clear()
        before = len(demo._SESSIONS)
        out = self.node("demo")
        self.assertEqual(out["done"], "ok", out.get("log"))
        self.assertEqual(out["steps"], 12)
        self.assertEqual(len(out["log"]), out["steps"])
        for i, step in enumerate(out["log"], 1):
            self.assertTrue(step["ok"], f"step {i}: {step}")
            self.assertEqual(step["n"], i)
        # EN: it really walked the role window and came back / UA: справді ходив у вікно ролі й повернувся
        self.assertIn("/role/chumak?demo=1&fast=1", out["pages"])
        self.assertIn("12 з 12", out["caption"])
        self.assertIsNone(out["sidLeft"])
        self.assertEqual(out["exitNav"], "/")
        self.assertEqual(out["storageAfterExit"], {})
        self.assertEqual(len(demo._SESSIONS), before, "the demo left a sandbox behind")
        self.assertEqual(self.calls, [], "the demo reached a real handler")

    def test_demo_controls_pause_next_back_exit(self):
        out = self.node("controls")
        self.assertEqual(out["start"], {"idx": 0, "paused": True, "logLen": 0})
        self.assertEqual(out["afterNext1"]["log"], [True])
        self.assertEqual(out["afterNext2"]["idx"], 1)
        self.assertTrue(out["afterNext2"]["input"].startswith("Зроби функцію suma"))
        self.assertEqual(out["afterBack"]["idx"], 0)
        self.assertTrue(out["afterPause"]["paused"])
        self.assertGreaterEqual(out["afterPause"]["idx"], 3)
        self.assertIn("Продовжити", out["afterPause"]["label"])
        self.assertTrue(out["stayedPaused"])
        self.assertRegex(out["caption"], r"Крок \d+ з 12")
        self.assertEqual(out["exitNav"], "/")
        self.assertEqual(out["storageAfterExit"], {})

    def test_every_button_of_every_page_clicks_without_breaking(self):
        self.calls.clear()
        out = self.node("buttons")
        pages = {p["path"].split("?")[0]: p for p in out["pages"]}
        self.assertEqual(set(pages), {"/"} | {f"/role/{k}" for k in W.ROLE_WINDOWS})
        main = pages["/"]
        for must in ("demo-start", "arch", "btn-send", "btn-railway", "btn-models-check", "btn-model-add",
                     "btn-psend", "demo-back", "demo-pause", "demo-next", "demo-exit"):
            self.assertIn(must, main["all"])
        for p in out["pages"]:
            self.assertTrue(p["clicked"], p["path"])
            for c in p["clicked"]:
                self.assertTrue(c["requests"], f"{p['path']}: button {c['id']} did nothing")
                for r in c["requests"]:
                    self.assertEqual(r["status"], 200, f"{p['path']}: {c['id']} -> {r}")
            for s in p["statuses"]:
                self.assertEqual(s["status"], 200, f"{p['path']}: {s}")
            for link in p["links"]:
                self.assertEqual(link["status"], 200, link)
            self.assertTrue(p["demoStartNav"].startswith("/?demo=1"), p["demoStartNav"])
            self.assertEqual(p["errors"], [])
        self.assertEqual(self.calls, [], "a button in a demo tab reached a real handler")


if __name__ == "__main__":
    unittest.main()
