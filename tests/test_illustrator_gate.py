"""Gate tests of the Illustrator, wagons 1-2 (Intake, Marker), written by Claude on 20.12.2026 for pytest and
ported here to unittest without changing what they check (14 + 18). Тести-гейти Ілюстратора, вагони 1-2:
написані 20.12.2026 для pytest і перенесені в unittest без зміни перевірок."""
import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import illustrator_fixtures as F  # noqa: E402

from dante.illustrator import intake as I  # noqa: E402
from dante.illustrator import marker as M  # noqa: E402


class Tmp(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def formats(self):
        return [F.make_md(self.tmp / "lecture.md"), F.make_docx(self.tmp / "lecture.docx"),
                F.make_epub(self.tmp / "lecture.epub")]


def _paras(book):
    return [p for ch in book["chapters"] for p in ch["paragraphs"]]


class IntakeGateTest(Tmp):
    def test_schema_and_source(self):
        src = F.make_docx(self.tmp / "lecture.docx")
        book = I.load_book(src)
        self.assertEqual(book["schema"], "dante.illustrator.book/1")
        self.assertEqual(book["source"]["file"], "lecture.docx")
        self.assertEqual(book["source"]["format"], "docx")
        self.assertEqual(book["source"]["sha256"], hashlib.sha256(src.read_bytes()).hexdigest())
        self.assertEqual(book["title"], "Лекція 7. Паливний насос високого тиску")
        self.assertIsInstance(book["figures"], list)
        self.assertIsInstance(book["terms"], list)

    def test_chapters_and_paragraph_ids(self):
        for src in self.formats():
            book = I.load_book(src)
            got = [(c["id"], c["title"], len(c["paragraphs"])) for c in book["chapters"]]
            self.assertEqual(got, F.EXPECTED_CHAPTERS, src.name)
            for n, ch in enumerate(book["chapters"], 1):
                self.assertEqual([p["id"] for p in ch["paragraphs"]],
                                 [f"p-{n}.{k}" for k in range(1, len(ch["paragraphs"]) + 1)])

    def test_kinds(self):
        for src in self.formats():
            by_id = {p["id"]: p for p in _paras(I.load_book(src))}
            for pid, kind in F.EXPECTED_KINDS.items():
                self.assertEqual(by_id[pid]["kind"], kind, (src.name, pid))

    def test_all_formats_give_the_same_book(self):
        books = [I.load_book(s) for s in self.formats()]
        for b in books[1:]:
            self.assertEqual(b["chapters"], books[0]["chapters"])
            self.assertEqual(b["figures"], books[0]["figures"])

    def test_matches_reference_book(self):
        ref = F.reference_book()
        for src in self.formats():
            book = I.load_book(src)
            self.assertEqual(book["chapters"], ref["chapters"], src.name)
            self.assertEqual(book["figures"], ref["figures"], src.name)

    def test_existing_figure_is_registered(self):
        for src in self.formats():
            self.assertEqual(I.load_book(src)["figures"], [F.EXPECTED_FIGURE], src.name)

    def test_runs_are_joined_and_text_exact(self):
        book = I.load_book(F.make_docx(self.tmp / "lecture.docx"))
        self.assertEqual([p["text"] for p in _paras(book)], [t for k, t in F.LECTURE if k in ("p", "li", "cap")])

    def test_numbers_and_designations_kept(self):
        for src in self.formats():
            joined = "\n".join(p["text"] for p in _paras(I.load_book(src)))
            for s in ("0,0015–0,002 мм", "40 ± 2 °C", "M10", "25 Н·м", "180 МПа", "0–21 мм", "рис. 7.1"):
                self.assertIn(s, joined, (src.name, s))

    def test_whitespace_is_collapsed_only(self):
        src = self.tmp / "w.md"
        src.write_text("# Розділ\n\nЗазор  0,002\u00a0мм,\tне   більше.\n", encoding="utf-8")
        self.assertEqual(_paras(I.load_book(src))[0]["text"], "Зазор 0,002 мм, не більше.")

    def test_text_before_first_heading_goes_to_chapter_zero(self):
        src = self.tmp / "pre.txt"
        src.write_text("Передмова без заголовка.\n\nДругий абзац.\n", encoding="utf-8")
        book = I.load_book(src)
        self.assertEqual(book["source"]["format"], "txt")
        self.assertEqual([c["id"] for c in book["chapters"]], ["ch-0"])
        self.assertEqual([p["id"] for p in book["chapters"][0]["paragraphs"]], ["p-0.1", "p-0.2"])

    def test_original_is_never_changed(self):
        for src in self.formats():
            before = (src.read_bytes(), os.stat(src).st_mtime_ns)
            I.save_book(I.load_book(src), self.tmp / ("out_" + src.suffix[1:]))
            self.assertEqual((src.read_bytes(), os.stat(src).st_mtime_ns), before)

    def test_save_book_writes_valid_utf8_json(self):
        book = I.load_book(F.make_md(self.tmp / "lecture.md"))
        out = I.save_book(book, self.tmp / "work")
        self.assertEqual(out, self.tmp / "work" / "book.json")
        raw = out.read_text(encoding="utf-8")
        self.assertIn("Плунжерна", raw)
        self.assertEqual(json.loads(raw), book)
        self.assertEqual([p.name for p in (self.tmp / "work").iterdir()], ["book.json"])

    def test_errors(self):
        with self.assertRaises(FileNotFoundError):
            I.load_book(self.tmp / "none.docx")
        odd = self.tmp / "book.xyz"; odd.write_text("x", encoding="utf-8")
        with self.assertRaises(ValueError):
            I.load_book(odd)
        bad = self.tmp / "bad.docx"; bad.write_bytes(b"this is not a zip")
        with self.assertRaises(ValueError):
            I.load_book(bad)
        empty = self.tmp / "empty.docx"
        with zipfile.ZipFile(empty, "w") as z:
            z.writestr("hello.txt", "no document inside")
        with self.assertRaises(ValueError):
            I.load_book(empty)

    def test_pdf_when_pymupdf_is_installed(self):
        src = self.tmp / "l.pdf"
        try:
            import fitz
        except ImportError:
            src.write_bytes(b"%PDF-1.4\n%%EOF\n")
            with self.assertRaises(RuntimeError) as cm:
                I.load_book(src)
            self.assertIn("PyMuPDF", str(cm.exception))
            return
        doc = fitz.open(); page = doc.new_page()
        page.insert_text((72, 72), "Zazor 0,002 mm.", fontsize=11)
        doc.save(str(src)); doc.close()
        book = I.load_book(src)
        self.assertEqual(book["source"]["format"], "pdf")
        self.assertIn("0,002 mm", "\n".join(p["text"] for p in _paras(book)))


def _by_anchor(reqs):
    return {r["anchor"]: r for r in reqs}


class MarkerGateTest(unittest.TestCase):
    def book(self):
        return F.reference_book()

    def test_request_shape_and_ids(self):
        reqs = M.find_candidates(self.book())
        self.assertTrue(reqs)
        self.assertEqual([r["id"] for r in reqs], [f"req-{i}" for i in range(1, len(reqs) + 1)])
        for r in reqs:
            self.assertTrue(set(r) >= {"id", "anchor", "type", "reason", "facts", "score", "status"})
            self.assertIn(r["type"], M.TYPES)
            self.assertEqual(r["status"], "requested")
            self.assertTrue(0.0 <= r["score"] <= 1.0)
            self.assertTrue(isinstance(r["reason"], str) and r["reason"])
        self.assertEqual(len({r["anchor"] for r in reqs}), len(reqs))

    def test_types_constant(self):
        self.assertEqual(set(M.TYPES), {"scheme", "section", "exploded_view", "graph", "photo_analog", "art"})

    def test_gate_on_reference_lecture(self):
        s = M.score_against(M.find_candidates(self.book()), F.GOLD)
        self.assertGreaterEqual(s["recall"], 0.8, s)
        self.assertGreaterEqual(s["precision"], 0.6, s)
        self.assertGreaterEqual(s["type_accuracy"], 0.8, s)

    def test_mention_without_figure_scores_highest(self):
        by = _by_anchor(M.find_candidates(self.book()))
        self.assertTrue(by["p-1.2"]["score"] == 1.0 and by["p-1.2"]["type"] == "scheme")
        self.assertIn("7.1", by["p-1.2"]["reason"])
        self.assertTrue(by["p-2.2"]["score"] == 1.0 and by["p-2.2"]["type"] == "graph")

    def test_mention_of_existing_figure_is_not_a_request(self):
        self.assertNotIn("p-2.8", _by_anchor(M.find_candidates(self.book())))

    def test_already_illustrated_paragraph_is_skipped(self):
        self.assertNotIn("p-1.5", _by_anchor(M.find_candidates(self.book())))

    def test_captions_and_list_noise_never_anchor(self):
        book = self.book()
        kinds = {p["id"]: p["kind"] for p in _paras(book)}
        for r in M.find_candidates(book):
            self.assertNotEqual(kinds[r["anchor"]], "caption")

    def test_facts_are_exact_strings(self):
        by = _by_anchor(M.find_candidates(self.book()))
        self.assertIn({"value": "0,0015–0,002", "unit": "мм"}, by["p-1.7"]["facts"])

    def test_extract_facts_examples(self):
        f = M.extract_facts("Тиск 180 МПа, зазор 0,0015–0,002 мм, температура 40 ± 2 °C, момент 25 Н·м.")
        for x in ({"value": "180", "unit": "МПа"}, {"value": "0,0015–0,002", "unit": "мм"},
                  {"value": "40 ± 2", "unit": "°C"}, {"value": "25", "unit": "Н·м"}):
            self.assertIn(x, f)
        g = M.extract_facts("Болти M10 і M12x1,5, отвір Ø20, хід 0–21 мм.")
        for x in ({"designation": "M10"}, {"designation": "M12x1,5"}, {"designation": "Ø20"},
                  {"value": "0–21", "unit": "мм"}):
            self.assertIn(x, g)
        self.assertEqual(M.extract_facts("див. рис. 7.1 і пункти 1) та 2)"), [])

    def test_find_candidates_does_not_change_the_book(self):
        book = self.book()
        before = copy.deepcopy(book)
        M.find_candidates(book)
        self.assertEqual(book, before)

    def test_max_per_chapter(self):
        reqs = M.find_candidates(self.book(), max_per_chapter=1)
        chapters = [r["anchor"].split(".")[0] for r in reqs]
        self.assertTrue(len(chapters) == len(set(chapters)) == 2)
        self.assertEqual({r["anchor"] for r in reqs}, {"p-1.2", "p-2.2"})

    def test_order_is_score_then_document(self):
        reqs = M.find_candidates(self.book())
        key = [(-r["score"], int(r["anchor"].split("-")[1].split(".")[0]), int(r["anchor"].split(".")[1]))
               for r in reqs]
        self.assertEqual(key, sorted(key))

    def test_council_can_only_narrow_and_retype(self):
        reqs = M.find_candidates(self.book())
        keep = [{"id": reqs[0]["id"], "type": "art"}, {"id": "req-999", "type": "scheme"},
                {"id": reqs[1]["id"], "type": "rocket"}]

        def ask(prompt):
            self.assertIn(reqs[0]["anchor"], prompt)
            return "Ось відповідь:\n```json\n" + json.dumps({"keep": keep}) + "\n```"

        out = M.rank_with_council(reqs, ask=ask)
        self.assertEqual([r["id"] for r in out], [reqs[0]["id"], reqs[1]["id"]])
        self.assertEqual(out[0]["type"], "art")
        self.assertEqual(out[1]["type"], reqs[1]["type"])
        for o in out:
            orig = next(r for r in reqs if r["id"] == o["id"])
            self.assertTrue(o["anchor"] == orig["anchor"] and o["facts"] == orig["facts"])
            self.assertEqual(o.get("council"), "kept")

    def test_council_is_really_asked_once(self):
        reqs = M.find_candidates(self.book())
        calls = []

        def ask(prompt):
            calls.append(prompt)
            return json.dumps({"keep": [{"id": r["id"]} for r in reqs]})

        out = M.rank_with_council(reqs, ask=ask)
        self.assertEqual(len(calls), 1)
        self.assertEqual([r["id"] for r in out], [r["id"] for r in reqs])

    def test_facts_are_quoted_not_invented(self):
        book = self.book()
        text = {p["id"]: p["text"] for p in _paras(book)}
        for r in M.find_candidates(book):
            for f in r["facts"]:
                for part in f.values():
                    self.assertIn(part, text[r["anchor"]], (r["anchor"], f))

    def test_council_failures_leave_list_unchanged(self):
        reqs = M.find_candidates(self.book())
        snapshot = copy.deepcopy(reqs)
        self.assertEqual(M.rank_with_council(reqs, ask=None), snapshot)
        self.assertEqual(M.rank_with_council(reqs, ask=lambda p: "не JSON зовсім"), snapshot)

        def boom(prompt):
            raise TimeoutError("модель мовчить")
        self.assertEqual(M.rank_with_council(reqs, ask=boom), snapshot)
        self.assertEqual(reqs, snapshot)

    def test_save_and_load_requests(self):
        with tempfile.TemporaryDirectory() as t:
            reqs = M.find_candidates(self.book())
            path = M.save_requests(reqs, Path(t) / "work")
            self.assertEqual(path, Path(t) / "work" / "requests.jsonl")
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertTrue(len(lines) == len(reqs) and "мм" in path.read_text(encoding="utf-8"))
            self.assertEqual(M.load_requests(path), reqs)

    def test_score_against_math(self):
        reqs = [{"anchor": "a", "type": "graph"}, {"anchor": "b", "type": "scheme"}]
        self.assertEqual(M.score_against(reqs, {"a": "graph", "c": "section"}),
                         {"recall": 0.5, "precision": 0.5, "type_accuracy": 1.0})
        self.assertEqual(M.score_against([], {"a": "graph"}),
                         {"recall": 0.0, "precision": 0.0, "type_accuracy": 0.0})


if __name__ == "__main__":
    unittest.main()
