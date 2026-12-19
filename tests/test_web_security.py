"""Spec (Claude, 19.12.2026, audit 18.12): the local dashboard (dante/webform.py) must not take orders from
other websites open in the author's browser, and must never send an existing key to a new host.
Rules:
  1) Host header only 127.0.0.1 / localhost / [::1] with the dashboard port (DNS rebinding);
  2) a browser Origin must be the dashboard itself; chrome-extension:// is accepted only on /api/pisar/*;
  3) every POST and every /api/pisar/* call needs X-Dante-Token = C:\\DANTE\\web-token.txt; read-only GETs
     (page, status, reports) stay open to local tools (launcher, guard) because other sites cannot read them;
  4) the page carries the token in <meta name="dante-token"> and adds the header to its own fetch calls;
  5) add_model from the web: an existing key_env is reused only for a host that already uses it.
Специфікація: веб-панель не виконує команд від чужих сайтів (Host, Origin, токен) і не віддає наявний ключ
на нову адресу."""
import http.client
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from dante import webform as W

TK = "t" * 32   # fake test token, not a secret / тестовий токен, не секрет


def hdrs(port, **extra):
    h = {"Host": f"127.0.0.1:{port}"}
    h.update(extra)
    return h


class RequestAllowedTest(unittest.TestCase):
    P = 48100

    def ok(self, method, path, **h):
        return W.request_allowed(method, path, hdrs(self.P, **h), TK, self.P)[0]

    def test_foreign_host_refused_even_with_token(self):
        h = {"Host": f"evil.example:{self.P}", "X-Dante-Token": TK}
        self.assertFalse(W.request_allowed("GET", "/api/status", h, TK, self.P)[0])
        self.assertFalse(W.request_allowed("GET", "/", {}, TK, self.P)[0])

    def test_post_needs_token(self):
        self.assertFalse(self.ok("POST", "/api/models/add"))
        self.assertFalse(self.ok("POST", "/api/models/add", **{"X-Dante-Token": "wrong"}))
        self.assertTrue(self.ok("POST", "/api/models/add", **{"X-Dante-Token": TK}))

    def test_foreign_origin_refused_even_with_token(self):
        for origin in ("https://evil.example", "null", f"http://127.0.0.1:{self.P + 1}"):
            self.assertFalse(self.ok("POST", "/api/ask", Origin=origin, **{"X-Dante-Token": TK}), origin)

    def test_own_origin_with_token(self):
        for origin in (f"http://127.0.0.1:{self.P}", f"http://localhost:{self.P}"):
            self.assertTrue(self.ok("POST", "/api/ask", Origin=origin, **{"X-Dante-Token": TK}))

    def test_read_only_get_open_for_local_tools(self):
        for path in ("/", "/api/status", "/api/reports", "/api/models"):
            self.assertTrue(self.ok("GET", path), path)

    def test_pisar_needs_token_or_extension(self):
        self.assertFalse(self.ok("GET", "/api/pisar/next?sites=chatgpt"))
        self.assertTrue(self.ok("GET", "/api/pisar/next?sites=chatgpt", **{"X-Dante-Token": TK}))
        ext = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
        self.assertTrue(self.ok("GET", "/api/pisar/next", Origin=ext))
        self.assertTrue(self.ok("POST", "/api/pisar/result", Origin=ext))
        # EN: an extension origin opens nothing else / UA: розширення не відкриває нічого іншого
        self.assertFalse(self.ok("POST", "/api/models/add", Origin=ext))
        self.assertFalse(self.ok("POST", "/api/models/add", Origin=ext, **{"X-Dante-Token": TK}))

    def test_empty_token_never_matches(self):
        self.assertFalse(W.request_allowed("POST", "/api/ask", hdrs(self.P, **{"X-Dante-Token": ""}), "", self.P)[0])


class TokenFileTest(unittest.TestCase):
    def test_make_and_reuse(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "web-token.txt"
            a = W.load_or_make_token(f)
            self.assertGreaterEqual(len(a), 24)
            self.assertEqual(W.load_or_make_token(f), a)
            self.assertEqual(W.read_token(f), a)
            f.write_text("short\n", encoding="utf-8")
            self.assertNotEqual(W.load_or_make_token(f), "short")


class LiveServerTest(unittest.TestCase):
    def setUp(self):
        self.old = W._TOKEN["v"]
        W._TOKEN["v"] = TK
        self.srv = W.ExclusiveServer(("127.0.0.1", 0), W.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        W._TOKEN["v"] = self.old

    def req(self, method, path, body=None, **h):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(method, path, body=body, headers=h)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace"), r
        finally:
            c.close()

    def test_evil_site_cannot_add_model(self):
        """EN: the attack from the audit: a hidden form posts a model with the attacker's URL and GROQ_API_KEY.
        UA: атака з аудиту: прихована форма шле модель з адресою зловмисника і GROQ_API_KEY."""
        body = json.dumps({"name": "x", "base_url": "https://evil.example/v1", "model": "m", "key_env": "GROQ_API_KEY"})
        with mock.patch.object(W, "add_model") as add:
            st, _, _ = self.req("POST", "/api/models/add", body, **{"Content-Type": "text/plain",
                                "Origin": "https://evil.example", "Content-Length": str(len(body))})
            self.assertEqual(st, 403)
            st, _, _ = self.req("POST", "/api/models/add", body, **{"Content-Type": "text/plain",
                                "Content-Length": str(len(body))})
            self.assertEqual(st, 403)
            add.assert_not_called()

    def test_own_page_with_token_works(self):
        body = json.dumps({"msg": "привіт"})
        with mock.patch.object(W, "ask_kermanych", return_value="ok") as ask:
            st, txt, _ = self.req("POST", "/api/ask", body.encode("utf-8"), **{
                "Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}",
                "X-Dante-Token": TK})
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(txt)["answer"], "ok")
            ask.assert_called_once()

    def test_page_carries_token_and_safe_headers(self):
        st, page, r = self.req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn(f'<meta name="dante-token" content="{TK}">', page)
        self.assertNotIn("__DANTE_TOKEN__", page)
        self.assertIn("X-Dante-Token", page)
        self.assertEqual(r.getheader("X-Frame-Options"), "DENY")
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))

    def test_rebinding_host_refused(self):
        st, _, _ = self.req("GET", "/", Host=f"evil.example:{self.port}")
        self.assertEqual(st, 403)

    def test_page_script_parses(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed / node немає")
        page = W.PAGE
        js = page[page.index("<script>") + len("<script>"):page.rindex("</script>")]
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "page.js"
            f.write_text(js, encoding="utf-8")
            r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


class KeyHostTest(unittest.TestCase):
    PROV = [SimpleNamespace(name="groq", base_url="https://api.groq.com/openai/v1", api_key_env="GROQ_API_KEY"),
            SimpleNamespace(name="or", base_url="https://openrouter.ai/api/v1", api_key_env="OPENROUTER_API_KEY")]

    def test_existing_key_only_same_host(self):
        self.assertFalse(W.key_host_ok("GROQ_API_KEY", "https://evil.example/v1", self.PROV))
        self.assertTrue(W.key_host_ok("GROQ_API_KEY", "https://api.groq.com/openai/v1", self.PROV))
        self.assertTrue(W.key_host_ok("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1", self.PROV))

    def test_new_key_name_is_free(self):
        self.assertTrue(W.key_host_ok("NEWAI_API_KEY", "https://new.example/v1", self.PROV))

    def test_add_model_refuses_key_to_new_host(self):
        with mock.patch.object(W, "key_host_ok", return_value=False), \
                mock.patch("dante.models_hub.upsert") as up, mock.patch.object(W, "check_models") as chk:
            msg = W.add_model({"name": "x", "base_url": "https://evil.example/v1", "model": "m",
                               "key_env": "GROQ_API_KEY"})
            self.assertIn("Не додано", msg)
            up.assert_not_called()
            chk.assert_not_called()


class TestersSendTokenTest(unittest.TestCase):
    def test_testers_post_has_token_header(self):
        src = (Path(__file__).resolve().parents[1] / "dante" / "testers.py").read_text(encoding="utf-8")
        self.assertIn("X-Dante-Token", src)

    def test_pisar_extension_sends_token(self):
        root = Path(__file__).resolve().parents[1] / "tools" / "pisar-extension"
        js = (root / "background.js").read_text(encoding="utf-8")
        self.assertIn("X-Dante-Token", js)
        self.assertIn('name="dante-token"', js)
        self.assertNotIn("fetch(`${base}/api/pisar", js)
        self.assertEqual(json.loads((root / "manifest.json").read_text(encoding="utf-8"))["version"], "0.1.6")


if __name__ == "__main__":
    unittest.main()
