"""Engine API guard: key entry points must exist (15.12 self-heal drafts replaced whole engine files and the web died
while every other test stayed green). / Сторож API рушія: ключові точки входу мусять існувати."""
import importlib
import unittest

REQUIRED = {
    "dante.webform": ["main", "PAGE", "H", "models_data", "monitors_data", "publicist_ask", "projects_data"],
    "dante.launcher": ["main", "tick", "ensure", "reap_zombies"],
    "dante.kermanych": ["solve", "to_railway", "is_build_request", "ask_local"],
    "dante.daily_agents": ["publicist", "commandant", "main"],
    "dante.train": ["main", "verify"],
    "dante.autofix": ["enqueue", "integrate", "main"],
    "dante.fleet": ["heal", "main", "probe"],
    "dante.testers": ["run", "web_tour"],
    "dante.master": ["main"],
}


class TestEngineApi(unittest.TestCase):
    def test_entry_points_exist(self):
        missing = []
        for mod, names in REQUIRED.items():
            m = importlib.import_module(mod)
            missing += [f"{mod}.{n}" for n in names if not hasattr(m, n)]
        self.assertEqual(missing, [], f"engine API broken: {missing}")


if __name__ == "__main__":
    unittest.main()
