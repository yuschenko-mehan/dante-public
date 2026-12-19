"""Spec (Claude, 19.12.2026, audit 18.12 + author's wish: home Wi-Fi must work too).
The phone panel (dante/panel.py) never listens on a public address and never answers the internet.
Rules: start(base) with no host -> choose_hosts(base):
  1) env DANTE_PANEL_HOST or base/panel-host.txt: comma list, or "wifi" / "tailscale" / "local";
  2) else this PC's Tailscale address (100.64.0.0/10) AND its home Wi-Fi/LAN addresses (192.168/10/172.16-31);
  3) else 127.0.0.1; a watcher adds listeners for addresses that appear later (Wi-Fi reconnect, late Tailscale);
  an address that cannot be bound is skipped; callers from outside private networks get 403 even with the token.
Специфікація: панель для телефона слухає Tailscale і домашню Wi-Fi, ніколи публічну адресу; абоненти з інтернету
отримують 403 навіть з токеном."""
import inspect
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from dante import panel as P
from tests.test_panel import setup_base


class HostChoiceTest(unittest.TestCase):
    def test_tailscale_range(self):
        self.assertTrue(P.is_tailscale_ip("100.64.0.1"))
        self.assertTrue(P.is_tailscale_ip("100.101.102.103"))
        self.assertTrue(P.is_tailscale_ip("100.127.255.254"))
        for ip in ("100.63.255.255", "100.128.0.1", "192.168.1.5", "0.0.0.0", "nonsense", ""):
            self.assertFalse(P.is_tailscale_ip(ip), ip)

    def test_find_tailscale(self):
        self.assertEqual(P.find_tailscale_ip(["192.168.1.5", "100.88.1.2"]), "100.88.1.2")
        self.assertIsNone(P.find_tailscale_ip(["192.168.1.5", "10.0.0.3"]))

    def test_lan_and_client_ranges(self):
        for ip in ("192.168.1.5", "10.0.0.7", "172.16.4.1", "172.31.255.1"):
            self.assertTrue(P.is_lan_ip(ip), ip)
        for ip in ("172.32.0.1", "100.88.1.2", "8.8.8.8", "127.0.0.1"):
            self.assertFalse(P.is_lan_ip(ip), ip)
        for ip in ("192.168.1.5", "100.88.1.2", "127.0.0.1", "::1", "::ffff:192.168.1.3", "fe80::1%12",
                   "fd7a:115c:a1e0::1"):
            self.assertTrue(P.is_private_client(ip), ip)
        for ip in ("8.8.8.8", "203.0.113.9", "2001:db8::1", "::ffff:8.8.8.8", "bad"):
            self.assertFalse(P.is_private_client(ip), ip)

    def test_default_is_tailscale_plus_wifi(self):
        with tempfile.TemporaryDirectory() as t:
            b = Path(t)
            addrs = ["8.8.4.4", "192.168.1.5", "100.88.1.2", "127.0.0.1"]
            self.assertEqual(P.choose_hosts(b, env={}, addresses=addrs)[0], ["100.88.1.2", "192.168.1.5"])
            self.assertEqual(P.choose_hosts(b, env={}, addresses=["192.168.1.5"])[0], ["192.168.1.5"])
            self.assertEqual(P.choose_hosts(b, env={}, addresses=["8.8.4.4"])[0], ["127.0.0.1"])
            self.assertEqual(P.choose_host(b, env={}, addresses=addrs)[0], "100.88.1.2")

    def test_author_override(self):
        with tempfile.TemporaryDirectory() as t:
            b = Path(t)
            addrs = ["192.168.1.5", "100.88.1.2"]
            for word, want in (("tailscale", ["100.88.1.2"]), ("wifi", ["192.168.1.5"]), ("local", ["127.0.0.1"])):
                (b / P.HOST_FILE_NAME).write_text(word + "\n", encoding="utf-8")
                self.assertEqual(P.choose_hosts(b, env={}, addresses=addrs)[0], want, word)
            (b / P.HOST_FILE_NAME).write_text("100.70.0.9, 192.168.1.5\n", encoding="utf-8")
            self.assertEqual(P.choose_hosts(b, env={}, addresses=addrs)[0], ["100.70.0.9", "192.168.1.5"])
            self.assertEqual(P.choose_hosts(b, env={P.HOST_ENV: "100.71.0.1"}, addresses=addrs)[0], ["100.71.0.1"])

    def test_default_is_never_whole_network(self):
        self.assertIsNone(inspect.signature(P.start).parameters["host"].default)
        with tempfile.TemporaryDirectory() as t:
            hosts = P.choose_hosts(Path(t), env={}, addresses=["8.8.4.4", "192.168.1.5"])[0]
            self.assertNotIn("0.0.0.0", hosts)
            self.assertNotIn("8.8.4.4", hosts)

    def test_pult_uses_private_start(self):
        src = (Path(__file__).resolve().parents[1] / "dante" / "pult.py").read_text(encoding="utf-8")
        self.assertIn("panel.start(base, say=say)", src)
        self.assertNotIn("0.0.0.0\"", src.split("panel.start(base, say=say)")[0][-400:])


class InternetCallerTest(unittest.TestCase):
    def test_public_caller_refused_even_with_token(self):
        with tempfile.TemporaryDirectory() as t:
            b = Path(t)
            setup_base(b)
            srv, _thr, tok = P.start(b, port=0, host="127.0.0.1")
            url = f"http://127.0.0.1:{srv.server_address[1]}/?t={tok}"
            try:
                self.assertEqual(urllib.request.urlopen(url, timeout=5).status, 200)
                with mock.patch.object(P, "is_private_client", return_value=False):
                    for req in (urllib.request.Request(url), urllib.request.Request(
                            url.replace("/?", "/task?"), data=b"task=x", method="POST")):
                        with self.assertRaises(urllib.error.HTTPError) as c:
                            urllib.request.urlopen(req, timeout=5)
                        self.assertEqual(c.exception.code, 403)
                self.assertEqual(list((b / "inbox").glob("web-*.json")), [])
            finally:
                srv.shutdown()
                srv.server_close()


class StartFallbackTest(unittest.TestCase):
    def test_unbindable_address_falls_back_to_localhost(self):
        with tempfile.TemporaryDirectory() as t:
            b = Path(t)
            setup_base(b)
            said = []
            # EN: 203.0.113.5 (TEST-NET-3) is never on this PC / UA: 203.0.113.5 ніколи не належить цьому ПК
            with mock.patch.object(P, "choose_hosts", return_value=(["203.0.113.5"], "test")):
                srv, _thr, tok = P.start(b, port=0, say=lambda *a: said.append(" ".join(map(str, a))), wait_s=0)
            try:
                self.assertEqual(srv.server_address[0], "127.0.0.1")
                page = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/?t={tok}", timeout=5).read()
                self.assertIn("Данте".encode("utf-8"), page)
                self.assertTrue(any("203.0.113.5" in x for x in said))
            finally:
                srv.shutdown()
                srv.server_close()

    def test_second_listener_when_address_appears(self):
        with tempfile.TemporaryDirectory() as t:
            b = Path(t)
            setup_base(b)
            said = []
            # EN: 127.0.0.2 stands in for a Wi-Fi/Tailscale address that appears later (loopback works on Linux and Windows)
            # UA: 127.0.0.2 замість адреси Wi-Fi/Tailscale, що з'являється пізніше (loopback працює і на Linux, і на Windows)
            answers = iter([(["127.0.0.1"], "no address yet")])
            with mock.patch.object(P, "choose_hosts", side_effect=lambda *a, **k: next(answers, (["127.0.0.2"], "Wi-Fi"))):
                srv, _thr, tok = P.start(b, port=0, say=lambda *a: said.append(" ".join(map(str, a))),
                                         wait_s=5, step_s=0.1)
                port = srv.server_address[1]
                deadline = time.time() + 5
                while time.time() < deadline and not any("new address" in x for x in said):
                    time.sleep(0.05)
            try:
                self.assertTrue(any("new address" in x for x in said), said)
                page = urllib.request.urlopen(f"http://127.0.0.2:{port}/?t={tok}", timeout=5).read()
                self.assertIn("Данте".encode("utf-8"), page)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_explicit_host_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            b = Path(t)
            setup_base(b)
            srv, _thr, _tok = P.start(b, port=0, host="127.0.0.1")
            try:
                self.assertEqual(srv.server_address[0], "127.0.0.1")
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
