"""Spec: dante.daily.tick queues every daily template once per calendar day after 06:00.
Специфікація: щоденні шаблони ставляться в чергу раз на день після 06:00."""
import json, tempfile, time, unittest
from pathlib import Path
from dante import daily as D


def at(y, m, d, h):
    return time.mktime((y, m, d, h, 30, 0, 0, 0, -1))


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); r = Path(self.tmp.name)
        self.dd, self.inbox, self.st = r / "daily", r / "inbox", r / "out" / "daily.state.json"
        self.dd.mkdir()
        (self.dd / "evidence.json").write_text(json.dumps({"kind": "cmd", "lane": "evidence", "command": "echo e", "timeout": 60}), encoding="utf-8")
        (self.dd / "publicist.json").write_text(json.dumps({"kind": "cmd", "lane": "publicist", "command": "echo p", "timeout": 60}), encoding="utf-8")
        (self.dd / "off.json").write_text(json.dumps({"kind": "cmd", "command": "echo x", "enabled": False}), encoding="utf-8")
        (self.dd / "bad.json").write_text("{broken", encoding="utf-8")
        self.msgs = []

    def tearDown(self):
        self.tmp.cleanup()

    def tick(self, t):
        return D.tick(self.dd, self.inbox, self.st, now=t, say=self.msgs.append)

    def test_once_per_day_after_six(self):
        self.assertEqual(self.tick(at(2026, 12, 1, 5)), [])
        q = self.tick(at(2026, 12, 1, 7))
        self.assertEqual(q, ["d20261201-evidence.json", "d20261201-publicist.json"])
        j = json.loads((self.inbox / q[0]).read_text(encoding="utf-8"))
        self.assertEqual(j["command"], "echo e"); self.assertNotIn("enabled", j)
        self.assertEqual(self.tick(at(2026, 12, 1, 20)), [])
        self.assertEqual(len(self.tick(at(2026, 12, 2, 6))), 2)

    def test_broken_reported_once(self):
        self.tick(at(2026, 12, 1, 9)); self.tick(at(2026, 12, 1, 10))
        self.assertEqual(sum("bad.json" in m for m in self.msgs), 1)

    def test_no_folder(self):
        self.assertEqual(D.tick(Path(self.tmp.name) / "nope", self.inbox, self.st, now=at(2026, 12, 1, 9)), [])


if __name__ == "__main__":
    unittest.main()
