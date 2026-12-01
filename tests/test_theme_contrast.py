"""Spec (author 30.11): the «Contrast» knob must VISIBLY change the window in Day, Night and As-in-Windows;
«As in Windows» must use the native Windows look. / Регулятор контрасту має ПОМІТНО змінювати вікно в усіх режимах;
«Як у Windows» — рідний вигляд Windows."""
import unittest
from dante import theme as TH
from dante import ui_theme as U


def boom():
    raise OSError("no registry")


class Contrast(unittest.TestCase):
    def test_knob_is_visible_in_every_mode(self):
        for mode, rd in (("day", None), ("night", None), ("system", lambda: True), ("system", lambda: False)):
            lo, hi = TH.palette_for(mode, 0, rd), TH.palette_for(mode, 100, rd)
            self.assertGreater(abs(U.luminance(lo["FG"]) - U.luminance(hi["FG"])) + abs(U.luminance(lo["BG"]) - U.luminance(hi["BG"])), 0.1, mode)
            self.assertGreater(U.contrast(hi["FG"], hi["BG"]) / U.contrast(lo["FG"], lo["BG"]), 1.8, mode)

    def test_every_level_readable(self):
        for mode in ("day", "night"):
            for lv in range(0, 101, 10):
                p = TH.palette_for(mode, lv)
                for fg, bg in (("FG", "BG"), ("FG", "SURFACE"), ("FG2", "SURFACE"), ("LOG_FG", "LOG_BG"), ("FG", "SURFACE2")):
                    self.assertGreaterEqual(U.contrast(p[fg], p[bg]), 4.5, (mode, lv, fg, bg))

    def test_monotonic(self):
        for mode in ("day", "night"):
            r = [U.contrast(TH.palette_for(mode, lv)["FG"], TH.palette_for(mode, lv)["BG"]) for lv in range(0, 101, 20)]
            self.assertEqual(r, sorted(r), mode)

    def test_day_light_night_dark(self):
        for lv in (0, 50, 100):
            self.assertGreater(U.luminance(TH.palette_for("day", lv)["BG"]), 0.6)
            self.assertLess(U.luminance(TH.palette_for("night", lv)["BG"]), 0.05)

    def test_selftest_rule_night(self):
        """selftest: 0 = darkest (black log, text still >= 3:1), 100 = brightest (>= 12:1)."""
        lo, hi = TH.palette(0), TH.palette(100)
        self.assertEqual(lo["LOG_BG"], "#000000")
        self.assertGreaterEqual(U.contrast(lo["LOG_FG"], lo["LOG_BG"]), 3)
        self.assertGreaterEqual(U.contrast(hi["LOG_FG"], hi["LOG_BG"]), 12)

    def test_system_never_crashes(self):
        self.assertEqual(TH.palette_for("system", 40, boom), TH.palette(40))

    def test_never_native_look(self):
        """vista crashed DANTE live (30.11) -> always clam. / vista обвалив Данте -> завжди clam."""
        for mode in ("system", "day", "night"):
            self.assertEqual(TH.ttk_theme(mode, ["clam", "vista", "winnative"]), "clam")

if __name__ == "__main__":
    unittest.main()
