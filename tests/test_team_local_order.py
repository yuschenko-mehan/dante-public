"""Local team keeps Ollama models first; hub models go to the end. Claude, 01.12.2026
Локальна бригада: моделі Ollama першими, моделі з вікна «Моделі» — в кінці."""
import json
import tempfile
import unittest
from pathlib import Path

from dante.config import _load_toml, with_hub

HUB = [{"name": "freellmapi", "base_url": "http://127.0.0.1:3001/v1", "model": "auto",
        "key_env": "FREELLMAPI_API_KEY", "needs_key": True, "paid": False,
        "price_in": 0.0, "price_out": 0.0}]


class TeamLocalOrder(unittest.TestCase):
    def _hub(self, d):
        p = Path(d) / "models.json"
        p.write_text(json.dumps({"models": HUB}), encoding="utf-8")
        return p

    def test_local_main_models_stay_first(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "team-local.toml"
            t.write_text('strategy = "fallback"\norder = ["local-7b", "local"]\n'
                         '[providers.local-7b]\nbackup = false\n[providers.local]\nbackup = false\n',
                         encoding="utf-8")
            s = with_hub(_load_toml(t), self._hub(d))
            self.assertEqual(list(s.order), ["local-7b", "local", "freellmapi"])

    def test_default_backups_still_last(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "x.toml"
            t.write_text('order = ["local-7b", "local"]\n', encoding="utf-8")
            s = with_hub(_load_toml(t), self._hub(d))
            self.assertEqual(list(s.order), ["freellmapi", "local-7b", "local"])


if __name__ == "__main__":
    unittest.main()
