"""Spec (Claude, 26.12.2026): `dante run --no-contest` never starts the model contest, even when the author's
switch in contest.json is on, and never writes contest-usage.json. Without the flag the switch still works.
Специфікація: `dante run --no-contest` не запускає конкурс моделей навіть з увімкненим перемикачем і не пише
contest-usage.json. Без прапорця перемикач працює як раніше."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dante.cli as cli  # noqa: E402
from dante import contest_run as CR  # noqa: E402
from dante import gui_logic as G  # noqa: E402
from dante.llm import FakeLLM  # noqa: E402

ANSWER = "=== FILE: app.py ===\nY = 2\n=== END FILE ===\n"


class ContestSwitch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.project = self.root / "proj"
        self.project.mkdir()
        switch = self.root / "contest.json"
        switch.write_text(json.dumps({"enabled": True}), encoding="utf-8")
        self.usage = self.root / "contest-usage.json"
        self.patches = [mock.patch.object(G, "CONTEST_FILE", switch),
                        mock.patch.object(CR, "USAGE_FILE", self.usage)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def _run(self, *extra):
        fake = FakeLLM(["1. Write app.py", ANSWER])
        args = ["run", "--project", str(self.project), "--audit-dir", str(self.root / "audit"),
                "--task", "make app.py", "--no-teacher", "--no-critic",
                "--test", f'"{sys.executable}" -c "import app; assert app.Y == 2"', *extra]
        with mock.patch.object(cli, "_make_llm", lambda s, t: fake):
            return cli.main(args)

    def test_no_contest_flag_beats_the_switch(self):
        with mock.patch.object(CR, "run_contest", side_effect=AssertionError("contest must not run")) as rc:
            code = self._run("--no-contest")
        self.assertEqual(code, 0)
        rc.assert_not_called()
        self.assertFalse(self.usage.exists(), "contest-usage.json must not be written")

    def test_switch_on_still_runs_the_contest(self):
        out = {"winner": "m1", "results": [("m1", True, 9.0)]}
        with mock.patch.object(CR, "run_contest", return_value=out) as rc:
            code = self._run()
        self.assertEqual(code, 0)
        rc.assert_called_once()
        self.assertTrue(self.usage.exists())


if __name__ == "__main__":
    unittest.main()
