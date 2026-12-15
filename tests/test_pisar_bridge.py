import importlib
import time
import unittest
from pathlib import Path
import tempfile


class TestPisarBridge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        import dante.pisar_bridge as pb
        self.pb = importlib.reload(pb)
        d = Path(self.tmp.name)
        self.pb.DIR, self.pb.TASKS, self.pb.CHATS = d, d / "tasks.json", d / "chats.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip_and_mark(self):
        tid = self.pb.enqueue("chatgpt", "hello")
        self.assertEqual(self.pb.next_task("gemini"), {})
        t = self.pb.next_task("chatgpt")
        self.assertEqual(t["id"], tid)
        self.assertTrue(t["prompt"].startswith(self.pb.MARK))
        self.assertEqual(self.pb.next_task("chatgpt"), {})            # taken
        self.assertTrue(self.pb.put_result(tid, "answer", "https://chatgpt.com/c/1"))
        self.assertEqual(self.pb.wait(tid, timeout=1)["answer"], "answer")

    def test_cleanup_after_keep_days(self):
        tid = self.pb.enqueue("chatgpt", "x")
        self.pb.next_task("chatgpt")
        self.pb.put_result(tid, "a", "https://chatgpt.com/c/2")
        self.assertEqual(self.pb.due_for_cleanup(keep_days=1), [])
        self.assertEqual(len(self.pb.due_for_cleanup(keep_days=-1)), 1)
        self.pb.mark_archived("https://chatgpt.com/c/2")
        self.assertEqual(self.pb.due_for_cleanup(keep_days=-1), [])

    def test_unknown_site(self):
        with self.assertRaises(ValueError):
            self.pb.enqueue("bing", "x")


if __name__ == "__main__":
    unittest.main()
