"""Spec (Mykola, 29.12.2026; docs/play-store-template/README.md): Chumak coordinates and controls the Google Play
preparation of every release. It checks the project's play-store/ folder and reports "що є / чого бракує" honestly:
only what is really found in files, template placeholders count as missing, no keys in the repository, nothing is
uploaded, no model and no network.
Специфікація: Чумак координує й контролює підготовку кожного релізу до Google Play: перевіряє теку play-store/
проєкту і чесно звітує «що є / чого бракує» — лише знайдене у файлах, заготовки шаблону — це «бракує», ключів у
репозиторії немає, нічого не завантажується, без моделей і мережі."""
import json
import shutil
import socket
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from dante import chumak
from dante import chumak_play as CP

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "docs" / "play-store-template" / "play-store"


def png(path: Path, w: int, h: int) -> None:
    """EN: a tiny valid PNG header of the given size. / UA: справжній заголовок PNG потрібного розміру."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(b"\x00")) + chunk(b"IEND", b""))


def jpeg(path: Path, w: int, h: int) -> None:
    """EN: SOI + APP0 + SOF0 with the size. / UA: заголовок JPEG із розміром."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xff\xd8" + app0 + sof + b"\xff\xd9")


def ideal(base: Path) -> Path:
    ps = base / "play-store"
    for lang, words in (("uk", ("Сума", "Рахує суму чисел", "Простий застосунок, що рахує суму чисел.")),
                        ("en", ("Suma", "Adds numbers", "A simple app that adds numbers."))):
        d = ps / "listing" / lang
        d.mkdir(parents=True)
        for part, text in zip(("title", "short", "full"), words):
            (d / f"{part}.txt").write_text(text, encoding="utf-8")
    png(ps / "screenshots" / "phone" / "1.png", 1080, 1920)
    jpeg(ps / "screenshots" / "phone" / "2.jpg", 1080, 1920)
    png(ps / "graphics" / "icon.png", 512, 512)
    png(ps / "graphics" / "feature-graphic.png", 1024, 500)
    (ps / "privacy-policy.md").write_text("Застосунок не збирає жодних даних.", encoding="utf-8")
    (ps / "privacy-policy-url.txt").write_text("https://example.org/suma/privacy", encoding="utf-8")
    (ps / "data-safety.json").write_text(json.dumps({
        "collects_data": False, "shares_data": False, "data_types": [], "encrypted_in_transit": True,
        "deletion_request": "none"}), encoding="utf-8")
    (ps / "content-rating.json").write_text(json.dumps({"category": "Utility", "answers": {"violence": "no"}}),
                                            encoding="utf-8")
    (ps / "build-aab.md").write_text("gradlew bundleRelease -> app-release.aab", encoding="utf-8")
    (base / "app").mkdir()
    (base / "app" / "build.gradle").write_text(
        'signingConfigs { release { storePassword System.getenv("P") } }', encoding="utf-8")
    return base


def by_key(res):
    return {i["key"]: i for i in res["items"]}


class ChumakPlay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.proj = self.root / "projects" / "suma"
        self.proj.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ideal_package_is_ready(self):
        ideal(self.proj)
        res = CP.check("suma", self.root)
        bad = {k: (i["status"], i["notes"]) for k, i in by_key(res).items() if i["status"] != CP.OK}
        self.assertEqual(bad, {})
        self.assertTrue(res["ready"])
        self.assertEqual(len(res["items"]), 10)
        text = CP.render(res)
        self.assertIn("готово до завантаження", text)
        self.assertIn("1080×1920", text)
        self.assertIn("у Play Console нічого не завантажено", text)

    def test_every_found_file_really_exists(self):
        """EN/UA: no invented claims: each "є" names a real file / без вигадок: кожне «є» — справжній файл."""
        ideal(self.proj)
        for item in CP.check("suma", self.root)["items"]:
            for f in item["found"]:
                rel = f.split(" (")[0].split(": ")[0]
                self.assertTrue((self.proj / rel).is_file(), f"{item['key']}: {f}")

    def test_template_copy_is_not_ready_and_nothing_counts_as_done(self):
        shutil.copytree(TEMPLATE, self.proj / "play-store")
        res = CP.check("suma", self.root)
        st = {k: i["status"] for k, i in by_key(res).items()}
        self.assertFalse(res["ready"])
        self.assertEqual(st["signing"], CP.OK)    # EN/UA: the template holds no keys / у шаблоні немає ключів
        for k in ("build", "listing_uk", "listing_en", "privacy", "data_safety", "rating"):
            self.assertEqual(st[k], CP.DRAFT, k)
        for k in ("screenshots", "icon", "feature"):
            self.assertEqual(st[k], CP.MISSING, k)

    def test_no_folder_reports_everything_missing(self):
        res = CP.check("suma", self.root)
        self.assertFalse(res["has_folder"])
        self.assertEqual(sum(i["status"] == CP.OK for i in res["items"]), 1)   # EN/UA: only "no keys" / лише «без ключів»
        self.assertIn("docs/play-store-template", CP.render(res))

    def test_listing_limits(self):
        ideal(self.proj)
        (self.proj / "play-store/listing/uk/short.txt").write_text("я" * 81, encoding="utf-8")
        (self.proj / "play-store/listing/en/title.txt").write_text("x" * 31, encoding="utf-8")
        (self.proj / "play-store/listing/en/full.txt").write_text("y" * 4000, encoding="utf-8")
        k = by_key(CP.check("suma", self.root))
        self.assertEqual(k["listing_uk"]["status"], CP.PROBLEM)
        self.assertIn("short.txt: 81 знак,", " ".join(k["listing_uk"]["notes"]))
        self.assertEqual(k["listing_en"]["status"], CP.PROBLEM)
        self.assertIn("title.txt: 31", " ".join(k["listing_en"]["notes"]))
        self.assertNotIn("full.txt", " ".join(k["listing_en"]["notes"]))   # EN/UA: 4000 is allowed / 4000 можна

    def test_listing_accepts_locale_folders(self):
        ideal(self.proj)
        (self.proj / "play-store/listing/en").rename(self.proj / "play-store/listing/en-US")
        self.assertEqual(by_key(CP.check("suma", self.root))["listing_en"]["status"], CP.OK)

    def test_keys_in_repository_are_a_problem(self):
        ideal(self.proj)
        (self.proj / "upload.jks").write_bytes(b"\x00")
        k = by_key(CP.check("suma", self.root))["signing"]
        self.assertEqual(k["status"], CP.PROBLEM)
        self.assertIn("upload.jks", k["found"])
        self.assertFalse(CP.check("suma", self.root)["ready"])

    def test_literal_password_in_gradle_is_a_problem(self):
        ideal(self.proj)
        (self.proj / "app" / "build.gradle").write_text('storePassword "secret-word"', encoding="utf-8")
        k = by_key(CP.check("suma", self.root))["signing"]
        self.assertEqual(k["status"], CP.PROBLEM)
        self.assertIn("app/build.gradle", k["found"])
        self.assertNotIn("secret-word", CP.render(CP.check("suma", self.root)))

    def test_keys_inside_build_folders_are_ignored(self):
        ideal(self.proj)
        (self.proj / "node_modules" / "x").mkdir(parents=True)
        (self.proj / "node_modules" / "x" / "test.p12").write_bytes(b"\x00")
        self.assertEqual(by_key(CP.check("suma", self.root))["signing"]["status"], CP.OK)

    def test_screenshot_rules(self):
        ideal(self.proj)
        png(self.proj / "play-store/screenshots/phone/2.png", 1000, 2500)   # EN/UA: too tall / задовгий
        (self.proj / "play-store/screenshots/phone/2.jpg").unlink()
        k = by_key(CP.check("suma", self.root))["screenshots"]
        self.assertEqual(k["status"], CP.PROBLEM)
        self.assertIn("придатних скріншотів 1", " ".join(k["notes"]))

    def test_image_size_reader(self):
        png(self.root / "a.png", 7, 9)
        jpeg(self.root / "b.jpg", 640, 480)
        (self.root / "c.png").write_bytes(b"not an image")
        self.assertEqual(CP.image_size(self.root / "a.png"), (7, 9))
        self.assertEqual(CP.image_size(self.root / "b.jpg"), (640, 480))
        self.assertIsNone(CP.image_size(self.root / "c.png"))

    def test_graphics_exact_size(self):
        ideal(self.proj)
        png(self.proj / "play-store/graphics/icon.png", 500, 500)
        k = by_key(CP.check("suma", self.root))["icon"]
        self.assertEqual(k["status"], CP.PROBLEM)
        self.assertIn("500×500", k["found"][0])

    def test_privacy_needs_https_address(self):
        ideal(self.proj)
        (self.proj / "play-store/privacy-policy-url.txt").write_text("http://example.org/p", encoding="utf-8")
        k = by_key(CP.check("suma", self.root))["privacy"]
        self.assertEqual(k["status"], CP.MISSING)

    def test_answers_need_their_keys_and_valid_json(self):
        ideal(self.proj)
        (self.proj / "play-store/data-safety.json").write_text('{"collects_data": false}', encoding="utf-8")
        (self.proj / "play-store/content-rating.json").write_text("{broken", encoding="utf-8")
        k = by_key(CP.check("suma", self.root))
        self.assertEqual(k["data_safety"]["status"], CP.MISSING)
        self.assertIn("shares_data", k["data_safety"]["notes"][0])
        self.assertEqual(k["rating"]["status"], CP.PROBLEM)

    def test_refused_names_and_missing_project(self):
        for bad in ("../etc", "a/b", "C:x"):
            res = CP.check(bad, self.root)
            self.assertIn("error", res, bad)
        self.assertIn("error", CP.check("nema", self.root))

    def test_absolute_path_works(self):
        other = Path(tempfile.mkdtemp())
        try:
            ideal(other)
            self.assertTrue(CP.check(str(other), self.root)["ready"])
        finally:
            shutil.rmtree(other, ignore_errors=True)

    def test_report_written_to_dante_outbox_and_project_untouched(self):
        ideal(self.proj)
        before = sorted((str(f), f.stat().st_mtime_ns) for f in self.proj.rglob("*"))
        res, text, path = CP.report("suma", self.root)
        self.assertEqual(path, self.root / "outbox" / "chumak" / "play-suma.md")
        self.assertEqual(path.read_text(encoding="utf-8"), text)
        self.assertTrue(json.loads((path.with_suffix(".json")).read_text(encoding="utf-8"))["ready"])
        self.assertEqual(before, sorted((str(f), f.stat().st_mtime_ns) for f in self.proj.rglob("*")))

    def test_no_network_and_no_model(self):
        ideal(self.proj)
        with mock.patch.object(socket.socket, "connect", side_effect=AssertionError("network!")):
            self.assertTrue(CP.check("suma", self.root)["ready"])
        src = (ROOT / "dante" / "chumak_play.py").read_text(encoding="utf-8")
        for word in ("urllib", "http.client", "requests", "socket", "ask_model", "check_url"):
            self.assertNotIn(word, src)

    def test_exit_codes_and_chumak_entry(self):
        ideal(self.proj)
        with mock.patch.object(CP, "D", self.root), mock.patch("builtins.print"):
            self.assertEqual(chumak.main(["--play", "suma"]), 0)
            (self.proj / "play-store/graphics/icon.png").unlink()
            self.assertEqual(CP.main(["suma"]), 1)
            self.assertEqual(CP.main(["../x"]), 2)

    def test_template_readme_lists_every_item(self):
        readme = (ROOT / "docs" / "play-store-template" / "README.md").read_text(encoding="utf-8")
        for name in ("build-aab.md", "listing/uk/", "listing/en/", "screenshots/phone/", "graphics/icon.png",
                     "graphics/feature-graphic.png", "privacy-policy.md", "privacy-policy-url.txt",
                     "data-safety.json", "content-rating.json", "chumak.bat --play"):
            self.assertIn(name, readme)
        for k in CP.DATA_SAFETY_KEYS + CP.RATING_KEYS:
            self.assertIn(k, readme)


if __name__ == "__main__":
    unittest.main()
