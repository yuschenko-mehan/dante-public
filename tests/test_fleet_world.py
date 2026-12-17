# EN: world scout: a keyed service from WORLD_FREE is read; no key -> nothing. UA: оглядач сервісів світу.
import unittest
from unittest import mock
from dante import fleet


class S:
    providers = []


class T(unittest.TestCase):
    def test_world_service_with_key(self):
        with mock.patch.dict("os.environ", {"CEREBRAS_API_KEY": "k"}, clear=False), \
             mock.patch("dante.config._file_keys", return_value={}), \
             mock.patch.object(fleet, "_get", return_value={"data": [{"id": "llama-x"}, {"id": "whisper-1"}]}):
            c = fleet.discover(S())
        names = [x["model"] for x in c]
        self.assertIn("llama-x", names)
        self.assertNotIn("whisper-1", names)
        self.assertTrue(all(not x["paid"] for x in c))

    def test_no_key_nothing(self):
        env = {k: "" for k in fleet.WORLD_FREE}
        with mock.patch.dict("os.environ", env, clear=False), \
             mock.patch("dante.config._file_keys", return_value={}), \
             mock.patch.object(fleet, "_get", side_effect=AssertionError("no call")):
            self.assertEqual(fleet.discover(S()), [])

    def test_status_lines(self):
        self.assertEqual(len(fleet.world_status()), len(fleet.WORLD_FREE))


if __name__ == "__main__":
    unittest.main()
