"""Tests of the Illustrator wagons after the gate (Draftsman, Finder, Layout, the whole route), 29.12.2026.
No network, no models: Wikimedia Commons and the council are fakes. Тести Ілюстратора: Кресляр, Шукач,
Верстальник і весь маршрут; без мережі й моделей."""
import contextlib
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import illustrator_fixtures as F  # noqa: E402

from dante.illustrator import draw, intake, layout, marker, photos, run  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def doc_xml(path):
    with zipfile.ZipFile(path) as z:
        return z.read("word/document.xml").decode("utf-8")


def accepted_texts(path):
    root = ET.fromstring(doc_xml(path).encode("utf-8"))
    return [b["text"] for b in intake.docx_blocks(layout._view(root, True).find(W + "body"))]


class DraftsmanTest(unittest.TestCase):
    def test_flow_only_when_text_gives_the_order(self):
        t = "Паливо проходить: бак → фільтр → насос → форсунки (див. рис. 3.1)."
        p = draw.plan_diagram(t)
        self.assertEqual(p["kind"], "flow")
        self.assertEqual(p["items"], ["бак", "фільтр", "насос", "форсунки"])
        p2 = draw.plan_diagram("Система включає бак, фільтр, насос і форсунки.")
        self.assertEqual(p2["kind"], "structure")
        p3 = draw.plan_diagram("Паливо послідовно проходить такі елементи: бак, фільтр, насос і форсунки.")
        self.assertEqual(p3["kind"], "flow")

    def test_structure_from_parts_list(self):
        p = draw.plan_diagram("Насос складається з таких основних частин: 1) корпус; 2) кулачковий вал; "
                              "3) штовхачі; 4) плунжерні пари.", "exploded_view")
        self.assertEqual(p["root"], "Насос")
        self.assertEqual(p["items"], ["корпус", "кулачковий вал", "штовхачі", "плунжерні пари"])
        self.assertEqual(p["title"], "Насос: основні частини")

    def test_labels_are_quoted_from_the_paragraph(self):
        # EN: no invented labels (lesson 14.12) / UA: жодних вигаданих написів
        for kind, text in F.LECTURE + F.COLLECTION:
            if kind != "p":
                continue
            p = draw.plan_diagram(text, "scheme")
            if p:
                for label in p["items"]:
                    # EN: as written, or the same words with only the last letter changed (accusative -> nominative)
                    # UA: дослівно або ті самі слова, де змінено лише останню літеру (знахідний -> називний)
                    for word in label.split():
                        self.assertIn(word[:-1], text, label)
                    self.assertEqual(len(label), len(text[text.find(label.split()[0][:-1]):][:len(label)]))

    def test_accusative_after_includes(self):
        p = draw.plan_diagram("Система запалювання включає акумуляторну батарею, вимикач, котушку запалювання, "
                              "кришку головки блоку і свічки.")
        self.assertEqual(p["items"], ["акумуляторна батарея", "вимикач", "котушка запалювання",
                                      "кришка головки блоку", "свічки"])
        self.assertEqual(p["title"], "Система запалювання: склад")

    def test_no_honest_diagram_no_plan(self):
        self.assertIsNone(draw.plan_diagram("Двигун складається з блоку, головки і поршнів."))   # родовий
        self.assertIsNone(draw.plan_diagram("Він включає бак, фільтр і насос."))               # займенник
        self.assertIsNone(draw.plan_diagram("Корпус і вал."))                                   # мало частин
        self.assertIsNone(draw.plan_diagram("На розрізі видно канал.", "section"))              # не схема
        self.assertIsNone(draw.plan_diagram("Включає " + ", ".join(f"деталь {i}" for i in range(14)) + "."))

    def test_diagram_is_a_valid_word_drawing(self):
        p = draw.plan_diagram("Система мащення складається з таких основних частин: піддон, насос, фільтр і "
                              "радіатор.")
        run_el = ET.fromstring(draw.diagram_run(p, 99, "alt «текст»"))
        boxes = [e for e in run_el.iter("{%s}wsp" % draw.NS["wps"]) if e.find("{%s}txbx" % draw.NS["wps"]) is not None]
        self.assertEqual(len(boxes), 5)
        texts = ["".join(t.text for t in b.iter(W + "t")) for b in boxes]
        self.assertEqual(texts, ["Система мащення", "піддон", "насос", "фільтр", "радіатор"])
        docpr = next(run_el.iter("{%s}docPr" % draw.NS["wp"]))
        self.assertEqual(docpr.get("id"), "99")
        ext = next(run_el.iter("{%s}extent" % draw.NS["wp"]))
        self.assertLessEqual(int(ext.get("cx")), draw.MAX_W)


def commons_json(pages):
    return json.dumps({"query": {"pages": {str(i): p for i, p in enumerate(pages, 1)}}}).encode("utf-8")


def page(title, lic, author="<a href='x'>Іван Петренко</a>", mime="image/jpeg", url=None, desc="", index=1):
    return {"title": "File:" + title, "index": index, "imageinfo": [{
        "thumburl": url or f"https://upload.wikimedia.org/thumb/{title}", "url": "https://upload.wikimedia.org/x",
        "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{title}", "mime": mime,
        "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": author},
                        "ImageDescription": {"value": desc}}}]}


class FinderTest(unittest.TestCase):
    def test_licences(self):
        for ok in ("CC BY-SA 4.0", "CC BY 3.0", "CC0", "Public domain", "CC BY-SA 3.0 de", "PD-self"):
            self.assertTrue(photos.license_ok(ok), ok)
        for bad in ("CC BY-NC 4.0", "CC BY-ND 2.0", "CC BY-NC-SA 3.0", "Fair use", "", "Copyrighted", "GFDL-only?"):
            self.assertFalse(photos.license_ok(bad), bad)

    def test_search_keeps_only_free_with_author(self):
        data = commons_json([
            page("Diesel_pump.jpg", "CC BY-SA 4.0", index=1),
            page("Pump_nc.jpg", "CC BY-NC 4.0", index=2),
            page("Pump_noauthor.jpg", "CC BY 4.0", author="", index=3),
            page("Pump_pd.jpg", "Public domain", author="", index=4),
            page("Pump.svg", "CC0", mime="image/svg+xml", index=5),
            page("Pump_elsewhere.jpg", "CC0", url="https://evil.example/p.jpg", index=6),
        ])
        got = photos.search_commons("diesel pump", fetch=lambda url: data)
        self.assertEqual([c["title"] for c in got], ["Diesel_pump.jpg", "Pump_pd.jpg"])
        self.assertEqual(got[0]["author"], "Іван Петренко")
        self.assertEqual(got[1]["author"], "невідомий автор")

    def test_no_network_is_no_photo(self):
        def down(url):
            raise OSError("немає мережі")
        self.assertEqual(photos.search_commons("pump", fetch=down), [])
        self.assertIsNone(photos.find_photo("pump", fetch=down))

    def test_unrelated_photo_is_not_used(self):
        data = commons_json([page("Sunset_beach.jpg", "CC0", desc="a beach at sunset")])
        self.assertIsNone(photos.find_photo("diesel pump", fetch=lambda u: data if "api.php" in u else F.png_bytes(400, 300)))

    def test_find_photo_downloads_and_measures(self):
        data = commons_json([page("Diesel_injection_pump.jpg", "CC BY-SA 4.0")])
        jpg = F.jpeg_bytes(800, 600)
        ph = photos.find_photo("diesel injection pump", fetch=lambda u: data if "api.php" in u else jpg)
        self.assertEqual((ph["format"], ph["width"], ph["height"]), ("jpeg", 800, 600))
        self.assertEqual(photos.credit(ph), "Фото: Іван Петренко, CC BY-SA 4.0, Wikimedia Commons")
        self.assertEqual(photos.image_size(F.png_bytes(41, 17)), ("png", 41, 17))
        self.assertIsNone(photos.image_size(b"not an image"))

    def test_tiny_pictures_are_skipped(self):
        data = commons_json([page("Diesel_pump.jpg", "CC0")])
        self.assertIsNone(photos.find_photo("diesel pump", fetch=lambda u: data if "api.php" in u else F.jpeg_bytes(90, 60)))


class Tmp(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def diagrams(self, book):
        text = {p["id"]: p["text"] for p in intake.paragraphs(book)}
        figs = []
        for r in marker.find_candidates(book):
            plan = draw.plan_diagram(text[r["anchor"]], r["type"])
            if plan:
                figs.append({"anchor": r["anchor"], "fixed": (r.get("missing") or [None])[0], "title": plan["title"],
                             "plan": plan})
        return figs


class LayoutTest(Tmp):
    def make(self, **kw):
        src = F.make_collection(self.tmp / "збірник.docx", **kw)
        book = intake.load_book(src)
        return src, book

    def test_inserts_numbers_and_renumbers_with_references(self):
        src, book = self.make()
        before = src.read_bytes()
        out = self.tmp / "out" / "збірник_Ілюстратор.docx"
        res = layout.insert_figures(src, out, book, self.diagrams(book), now=NOW)
        self.assertEqual(src.read_bytes(), before)                        # EN: original untouched / UA: оригінал цілий
        self.assertEqual([(f["number"], f["anchor"]) for f in res["inserted"]],
                         [("3.1", "p-1.2"), ("3.3", "p-1.5"), ("4.1", "p-2.1")])
        self.assertEqual(res["renumbered"], {"3.3": "3.4"})
        acc = accepted_texts(out)
        self.assertIn("Рисунок 3.1 – Схема: бак → … → форсунки", acc)
        self.assertIn("Рисунок 3.4 – Підкачувальний насос", acc)
        self.assertIn("Будову підкачувального насоса показано на рис. 3.4.", acc)
        self.assertIn("Порівняння насосів на рис. 3.2 і 3.4 показує різницю в будові.", acc)
        self.assertIn("Форсунка складається з таких основних частин: корпус, розпилювач, голка, пружина і штанга "
                      "(рис. 3.3).", acc)
        check = layout.verify(src, out)
        self.assertTrue(check["ok"], check)
        self.assertEqual((check["pictures_before"], check["pictures_after"]), (2, 5))
        self.assertEqual(check["uneven_groups"], {})
        self.assertEqual(check["dangling_refs"], [])

    def test_reject_all_gives_the_original_and_media_are_identical(self):
        src, book = self.make()
        out = self.tmp / "o.docx"
        layout.insert_figures(src, out, book, self.diagrams(book), now=NOW)
        a, b = zipfile.ZipFile(src), zipfile.ZipFile(out)
        for n in ("word/media/image1.png", "word/media/image2.png", "word/styles.xml"):
            self.assertEqual(a.read(n), b.read(n))
        orig = [x["text"] for x in intake.docx_blocks(ET.fromstring(a.read("word/document.xml")).find(W + "body"))]
        rej = [x["text"] for x in intake.docx_blocks(
            layout._view(ET.fromstring(b.read("word/document.xml")), False).find(W + "body"))]
        self.assertEqual(orig, rej)
        a.close(); b.close()

    def test_revisions_are_signed_and_xml_keeps_its_root(self):
        src, book = self.make()
        out = self.tmp / "o.docx"
        layout.insert_figures(src, out, book, self.diagrams(book), now=NOW)
        xml = doc_xml(out)
        self.assertIn('mc:Ignorable="w14 wp14"', xml.split(">", 2)[1])     # EN: root tag kept / UA: корінь той самий
        self.assertNotRegex(xml, r"<ns\d+:")
        self.assertIn('w:author="Данте-Ілюстратор"', xml)
        self.assertIn('w:date="2026-12-29T12:00:00Z"', xml)
        self.assertIn("<w:delText", xml)
        ids = re.findall(r'<w:(?:ins|del) w:id="(\d+)"', xml)
        self.assertEqual(len(ids), len(set(ids)))
        docpr = re.findall(r'<wp:docPr id="(\d+)"', xml)
        self.assertEqual(len(docpr), len(set(docpr)))
        for decl in ("xmlns:wpg=", "xmlns:wps=", "xmlns:a="):
            self.assertIn(decl, xml.split(">", 2)[1])

    def test_other_peoples_revisions_stay(self):
        src, book = self.make()
        with zipfile.ZipFile(src) as z:
            items = {n: z.read(n) for n in z.namelist()}
        xml = items["word/document.xml"].decode("utf-8")
        old = "</w:p><w:sectPr"
        xml = xml.replace(old, '</w:p><w:p><w:ins w:id="5" w:author="Микола" w:date="2026-12-01T00:00:00Z"><w:r>'
                               '<w:t>Вставка автора.</w:t></w:r></w:ins><w:del w:id="6" w:author="Микола" '
                               'w:date="2026-12-01T00:00:00Z"><w:r><w:delText>Старе.</w:delText></w:r></w:del></w:p>'
                               '<w:sectPr', 1)
        items["word/document.xml"] = xml.encode("utf-8")
        rev = self.tmp / "rev.docx"
        with zipfile.ZipFile(rev, "w") as z:
            for n, b in items.items():
                z.writestr(n, b)
        book = intake.load_book(rev)
        out = self.tmp / "o.docx"
        layout.insert_figures(rev, out, book, self.diagrams(book), now=NOW)
        self.assertTrue(layout.verify(rev, out)["ok"])
        self.assertIn("Вставка автора.", accepted_texts(out))
        self.assertIn('w:author="Микола"', doc_xml(out))

    def test_untracked_mode(self):
        src, book = self.make()
        out = self.tmp / "o.docx"
        layout.insert_figures(src, out, book, self.diagrams(book), track=False, now=NOW)
        xml = doc_xml(out)
        self.assertNotIn("<w:ins ", xml)
        self.assertNotIn("<w:del ", xml)
        self.assertIn("рис. 3.4", "\n".join(accepted_texts(out)))

    def test_caption_fields_block_renumbering_but_not_missing_figures(self):
        src, book = self.make(with_numbered_caption_fields=True)
        out = self.tmp / "o.docx"
        res = layout.insert_figures(src, out, book, self.diagrams(book), now=NOW)
        self.assertEqual([f["number"] for f in res["inserted"]], ["3.1", "4.1"])
        self.assertEqual(res["renumbered"], {})
        self.assertTrue(any("поля Word" in s["reason"] for s in res["skipped"]))
        self.assertTrue(layout.verify(src, out)["ok"])

    def test_no_renumber_mode_only_fills_and_appends(self):
        src, book = self.make()
        out = self.tmp / "o.docx"
        res = layout.insert_figures(src, out, book, self.diagrams(book), now=NOW, renumber=False)
        self.assertEqual([f["number"] for f in res["inserted"]], ["3.1", "4.1"])
        self.assertEqual(res["renumbered"], {})

    def test_uneven_numbering_is_left_alone(self):
        src, book = self.make()
        # EN: pretend 3.3 is 3.5 (a gap) / UA: удаємо, що 3.3 — це 3.5 (пропуск)
        with zipfile.ZipFile(src) as z:
            items = {n: z.read(n) for n in z.namelist()}
        items["word/document.xml"] = items["word/document.xml"].replace("3.3".encode(), "3.5".encode())
        bad = self.tmp / "gap.docx"
        with zipfile.ZipFile(bad, "w") as z:
            for n, b in items.items():
                z.writestr(n, b)
        book = intake.load_book(bad)
        res = layout.insert_figures(bad, self.tmp / "o.docx", book, self.diagrams(book), now=NOW)
        self.assertNotIn("p-1.5", [f["anchor"] for f in res["inserted"]])
        self.assertTrue(any("нерівна" in s["reason"] for s in res["skipped"]))

    def test_dstu_captions_when_the_document_has_none(self):
        src = F.make_docx(self.tmp / "lecture.docx")
        book = intake.load_book(src)
        figs = [{"anchor": "p-2.3", "fixed": None, "title": "Проба",
                 "plan": {"kind": "structure", "root": "А", "items": ["б", "в", "г"], "title": "Проба"}}]
        # EN: the minimal lecture has a "Рис." caption; drop it to get DSTU defaults
        # UA: у мінімальній лекції є підпис «Рис.», приберемо його, щоб побачити ДСТУ
        lec = [x for x in F.LECTURE if x[0] not in ("img", "cap") and "рис." not in x[1]]
        old = F.LECTURE[:]
        try:
            F.LECTURE[:] = lec
            src = F.make_docx(self.tmp / "bare.docx")
        finally:
            F.LECTURE[:] = old
        book = intake.load_book(src)
        res = layout.insert_figures(src, self.tmp / "o.docx", book, figs, now=NOW)
        acc = accepted_texts(self.tmp / "o.docx")
        self.assertEqual(res["inserted"][0]["number"], "2.1")
        self.assertIn("Рисунок 2.1 – Проба", acc)
        self.assertTrue(res["style"]["from_document"] is False)

    def test_moved_missing_figure_keeps_order(self):
        src, book = self.make()
        # EN: a mention of 3.4 before 3.3 exists: the new 3.4 must go after figure 3.3
        # UA: згадка 3.4 стоїть до рисунка 3.3: новий 3.4 має стати після 3.3
        figs = [{"anchor": "p-1.5", "fixed": "3.4", "title": "Форсунка",
                 "plan": draw.plan_diagram({x["id"]: x["text"] for x in intake.paragraphs(book)}["p-1.5"],
                                           "exploded_view")}]
        res = layout.insert_figures(src, self.tmp / "o.docx", book, figs, now=NOW)
        self.assertEqual(res["inserted"][0]["number"], "3.4")
        acc = accepted_texts(self.tmp / "o.docx")
        self.assertLess(acc.index("Рисунок 3.3 – Підкачувальний насос"), acc.index("Рисунок 3.4 – Форсунка"))
        self.assertTrue(any("одразу після рисунка 3.3" in w for w in res["warnings"]))

    def test_photo_adds_media_relation_and_credit(self):
        src, book = self.make()
        ph = {"data": F.jpeg_bytes(800, 600), "format": "jpeg", "width": 800, "height": 600}
        figs = [{"anchor": "p-2.2", "fixed": None, "title": "Оливний фільтр", "photo": ph,
                 "source": "фото: Іван Петренко, CC BY-SA 4.0, Wikimedia Commons"}]
        out = self.tmp / "o.docx"
        layout.insert_figures(src, out, book, figs, now=NOW)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.read("word/media/dante_ill_1.jpeg"), ph["data"])
            self.assertIn('Target="media/dante_ill_1.jpeg"', z.read("word/_rels/document.xml.rels").decode())
            self.assertIn('Extension="jpeg"', z.read("[Content_Types].xml").decode())
        self.assertIn("Рисунок 4.1 – Оливний фільтр (фото: Іван Петренко, CC BY-SA 4.0, Wikimedia Commons)",
                      accepted_texts(out))
        self.assertTrue(layout.verify(src, out)["ok"])

    def test_refuses_to_overwrite_and_detects_a_changed_book(self):
        src, book = self.make()
        with self.assertRaises(layout.LayoutError):
            layout.insert_figures(src, src, book, [], now=NOW)
        book["chapters"][1]["paragraphs"][0]["text"] = "інший текст"
        with self.assertRaises(layout.LayoutError):
            layout.insert_figures(src, self.tmp / "o.docx", book, [], now=NOW)

    def test_replace_span_inside_split_runs(self):
        p = ET.fromstring(f'<w:p xmlns:w="{W[1:-1]}"><w:r><w:t>див. рис</w:t></w:r><w:r><w:rPr><w:b/></w:rPr>'
                          '<w:t>. 3.3 і далі</w:t></w:r></w:p>')
        rev = layout.Revisions(1, "2026-12-29T00:00:00Z", True)
        raw = layout.raw_text(layout.atoms(p))
        s = raw.index("3.3")
        self.assertTrue(layout.replace_span(p, s, s + 3, "3.4", rev))
        root = ET.Element(W + "document"); body = ET.SubElement(root, W + "body"); body.append(p)
        self.assertEqual(layout.raw_text(layout.atoms(layout._view(root, True).find(W + "body")[0])),
                         "див. рис. 3.4 і далі")
        self.assertEqual(layout.raw_text(layout.atoms(layout._view(root, False).find(W + "body")[0])),
                         "див. рис. 3.3 і далі")


class RouteTest(Tmp):
    def test_run_end_to_end(self):
        src = F.make_collection(self.tmp / "збірник.docx")
        r = run.run(src, self.tmp / "work")
        self.assertEqual(r["out"].name, "збірник_Ілюстратор.docx")
        self.assertTrue(r["check"]["ok"])
        rep = r["report"].read_text(encoding="utf-8")
        for s in ("## Вставлено", "Рисунок 3.4" if False else "3.3 → 3.4", "«Відхилити все»", "## Перевірка",
                  "p-1.5 «Форсунка складається з таких основних частин:…»"):
            self.assertIn(s, rep)
        for n in ("book.json", "requests.jsonl", "figures.json", "report.md"):
            self.assertTrue((self.tmp / "work" / n).is_file(), n)
        r2 = run.run(src, self.tmp / "work")
        self.assertEqual(r2["out"].name, "збірник_Ілюстратор-2.docx")        # EN: never overwrite / UA: не перезаписує

    def test_plan_changes_nothing(self):
        src = F.make_collection(self.tmp / "збірник.docx")
        r = run.run(src, self.tmp / "w", dry=True)
        self.assertIsNone(r["out"])
        self.assertEqual([p.suffix for p in (self.tmp / "w").iterdir() if p.suffix == ".docx"], [])

    def test_photos_route_with_fake_commons(self):
        src = F.make_collection(self.tmp / "збірник.docx")
        api = commons_json([page("Engine_oil_pressure.jpg", "CC BY 4.0", desc="oil pressure in engine")])
        jpg = F.jpeg_bytes(1000, 700)

        def fetch(url):
            return api if "api.php" in url else jpg
        book = intake.load_book(src)
        reqs = [{"id": "req-1", "anchor": "p-1.6", "type": "photo_analog", "reason": "x", "facts": [], "score": 0.8}]
        figs, skipped = run.plan_figures(book, reqs, True, fetch=fetch, ask=lambda p: "engine oil pressure")
        self.assertEqual(len(figs), 1, skipped)
        self.assertEqual(figs[0]["source"], "фото: Іван Петренко, CC BY 4.0, Wikimedia Commons")
        self.assertEqual(figs[0]["title"], "Тиск початку впорскування")
        figs2, skipped2 = run.plan_figures(book, reqs, False)
        self.assertEqual(figs2, [])
        self.assertIn("--photos", skipped2[0]["reason"])

    def test_graph_is_never_invented(self):
        book = F.reference_book()
        reqs = [r for r in marker.find_candidates(book) if r["type"] == "graph"]
        figs, skipped = run.plan_figures(book, reqs, True, fetch=lambda u: b"")
        self.assertEqual(figs, [])
        self.assertTrue(all("графік" in s["reason"] for s in skipped))

    def test_english_query_is_checked(self):
        self.assertEqual(run.english_query("x", lambda p: "diesel pump\n"), "diesel pump")
        self.assertIsNone(run.english_query("x", lambda p: "Ось запит: насос"))
        self.assertIsNone(run.english_query("x", None))

    def test_cli_main(self):
        src = F.make_collection(self.tmp / "збірник.docx")
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = run.main(["run", str(src), "--out", str(self.tmp / "cli")])
        self.assertIn("вставлено 3", buf.getvalue())
        self.assertEqual(code, 0)
        self.assertTrue((self.tmp / "cli" / "збірник_Ілюстратор.docx").is_file())
        h = hashlib.sha256(src.read_bytes()).hexdigest()
        self.assertEqual(json.loads((self.tmp / "cli" / "book.json").read_text(encoding="utf-8"))["source"]["sha256"], h)


if __name__ == "__main__":
    unittest.main()
