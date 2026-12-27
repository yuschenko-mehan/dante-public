"""Spec: dante.evidence makes a hashed daily snapshot of Dante's own reports, with empty cells (not 0)
for what it cannot read, no secrets, no job commands, and never pushes unless asked.
Специфікація: щоденний знімок звітів Данте з хешами; невідоме — порожнє, а не 0; без таємниць і команд."""
import csv, hashlib, json, os, tempfile, time, unittest
from pathlib import Path
from dante import evidence as E

REPORT = """# Рейс
## t01 — модуль погоди
Тести чернетки: ЗЕЛЕНІ ✅ 5 passed
Критик: критик [gemini, groq, nemotron]: бали [8, 9, 7], медіана 8 → ПРИЙНЯТО ✅
## t02 — парсер
Критик: критик [mistral, qwen]: бали [4, 6], медіана 5.0 → на доробку ⚠️ · після доробки тести зелені
## t03 — червоний
Критик: критик: не запускався (тести не зелені)
"""


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "DANTE"
        self.out = Path(self.tmp.name) / "evidence-repo"
        ob = self.root / "outbox"
        ob.mkdir(parents=True)
        (self.root / "inbox" / "done").mkdir(parents=True)
        (self.root / "evidence").mkdir()
        (self.root / "dante").mkdir()
        (ob / "train-report.md").write_text(REPORT, encoding="utf-8")
        (ob / "train-status.json").write_text(json.dumps({
            "t01": {"green": True, "accepted": True}, "t02": {"green": True, "accepted": False},
            "t03": {"green": False, "accepted": False}}), encoding="utf-8")
        (ob / "testers-report.md").write_text("ok; key: api_key=abcdef1234567 and sk-ABCDEFGHIJKLMNOPQRST",
                                             encoding="utf-8")
        (self.root / "evidence" / "master.csv").write_text(
            "time,source,kind,needs_claude\n1,a,log,yes\n2,b,log,no\n3,c,log,yes\n", encoding="utf-8")
        (self.root / "dante" / "keys.txt").write_text("GROQ=gsk_secretsecretsecretsecret", encoding="utf-8")
        self.now = time.time()
        for name, code in (("a-ok", 0), ("b-bad", 1), ("zz-train-1", 0)):
            j = self.root / "inbox" / "done" / f"{name}.json"
            j.write_text(json.dumps({"kind": "cmd", "lane": "evidence", "command": "secret-command C:/Users/me"}),
                         encoding="utf-8")
            (ob / f"{name}.txt").write_text(f"EXIT {code}\nout", encoding="utf-8")
        old = self.root / "inbox" / "done" / "old.json"
        old.write_text("{}", encoding="utf-8")
        os.utime(old, (self.now - 3 * 86400, self.now - 3 * 86400))

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_critic(self):
        rows = E.parse_critic(REPORT)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["task"], "t01")
        self.assertEqual(rows[0]["n_judges"], 3)
        self.assertEqual(rows[0]["median"], 8.0)
        self.assertTrue(rows[0]["accepted"])
        self.assertFalse(rows[1]["accepted"])

    def test_snapshot_row_and_manifest(self):
        row = E.snapshot(self.root, self.out, now=self.now)
        self.assertEqual(row["jobs_done_24h"], 3)          # old job outside the window
        self.assertEqual(row["job_errors_24h"], 1)
        self.assertEqual((row["train_tasks"], row["train_green"], row["train_accepted"]), (3, 2, 1))
        self.assertEqual((row["critic_runs"], row["critic_accepted"]), (2, 1))
        self.assertEqual(row["critic_median_of_medians"], 6.5)
        self.assertEqual((row["master_tickets_total"], row["master_needs_claude"]), (3, 2))
        snap = self.out / "snapshots" / row["date"]
        man = json.loads((snap / "MANIFEST.json").read_text(encoding="utf-8"))
        for name, info in man["files"].items():
            self.assertEqual(hashlib.sha256((snap / name).read_bytes()).hexdigest(), info["sha256"])
        self.assertIn("outbox/durations.json", man["missing"])
        self.assertNotIn(str(self.root), json.dumps(man))   # no machine paths

    def test_unknown_is_empty_not_zero(self):
        empty = Path(self.tmp.name) / "EMPTY"
        empty.mkdir()
        E.snapshot(empty, self.out, now=self.now)
        with open(self.out / E.METRICS, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(rows[-1]["train_tasks"], "")
        self.assertEqual(rows[-1]["jobs_done_24h"], "")
        self.assertEqual(rows[-1]["critic_runs"], "")
        self.assertEqual(rows[-1]["sources_found"], "0")

    def test_no_secrets_no_commands(self):
        row = E.snapshot(self.root, self.out, now=self.now)
        blob = ""
        for p in (self.out / "snapshots" / row["date"]).iterdir():
            blob += p.read_text(encoding="utf-8")
        self.assertNotIn("abcdef1234567", blob)
        self.assertNotIn("sk-ABCDEFGHIJKLMNOPQRST", blob)
        self.assertNotIn("gsk_secret", blob)
        self.assertNotIn("secret-command", blob)
        self.assertIn("api_key=***", blob)

    def test_metrics_appends(self):
        E.snapshot(self.root, self.out, now=self.now)
        E.snapshot(self.root, self.out, now=self.now + 60)
        lines = (self.out / E.METRICS).read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0].split(","), list(E.METRIC_COLS))
        self.assertEqual(len(lines), 3)

    def test_collect_digest(self):
        E.snapshot(self.root, self.out, now=self.now)
        text = E.collect(self.root, max_chars=5000, out=self.out)
        self.assertIn("metrics-v2.csv", text)
        self.assertIn("critic.csv", text)
        self.assertLessEqual(len(text), 5000)

    def test_commit_skips_non_repo(self):
        msgs = []
        self.assertFalse(E.commit(self.out, "2026-12-27", say=lambda *a: msgs.append(a)))
        self.assertTrue(msgs)


if __name__ == "__main__":
    unittest.main()
