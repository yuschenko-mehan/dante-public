"""Illustrator, wagon 1 — Intake (Приймальник): a book file -> book-JSON with stable paragraph ids.

Ілюстратор, вагон 1 — Приймальник: файл книги -> книга-JSON з постійними номерами абзаців.

EN: DOCX, EPUB, Markdown, TXT with the standard library only; PDF only if PyMuPDF is installed (it is AGPL,
    so it stays optional). The original is only read, never changed. Text keeps every number, unit and
    designation as written: whitespace is collapsed and nothing else. Spec: docs/SPEC-2026-12-29-illustrator.md
UA: DOCX, EPUB, Markdown, TXT лише стандартною бібліотекою; PDF — тільки з PyMuPDF (AGPL, тому необов'язковий).
    Оригінал лише читається. Текст зберігає кожне число, одиницю й позначення: згортаються тільки пробіли.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

SCHEMA = "dante.illustrator.book/1"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_W = "{%s}" % W
CAPTION_RE = re.compile(r"^(Рис\.|Рисунок|Fig\.|Figure)\s*(\d+(?:[.\-]\d+)*)")
_WS = re.compile(r"\s+")
_H1_NAMES = {"heading1", "заголовок1", "title", "1", "назва"}
_CAPTION_NAMES = {"caption", "назваоб'єкта", "назваобъекта", "подпись", "підпис"}


def clean(text: str) -> str:
    """EN: collapse all whitespace (NBSP, tabs) into one space / UA: згорнути всі пробіли в один."""
    return _WS.sub(" ", text.replace("\u00a0", " ")).strip()


# ---------- DOCX ----------

def _styles(z: zipfile.ZipFile) -> dict:
    """EN: styleId -> (lowercased name without spaces, outline level or None) / UA: стилі документа."""
    out = {}
    try:
        root = ET.fromstring(z.read("word/styles.xml"))
    except (KeyError, ET.ParseError):
        return out
    for st in root.iter(_W + "style"):
        sid = st.get(_W + "styleId") or ""
        name = st.find(_W + "name")
        nm = (name.get(_W + "val") if name is not None else sid) or ""
        lvl = st.find(f"{_W}pPr/{_W}outlineLvl")
        out[sid] = (nm.lower().replace(" ", ""), int(lvl.get(_W + "val")) if lvl is not None else None)
    return out


def _heading_level(p, styles: dict) -> int | None:
    ppr = p.find(_W + "pPr")
    sid = ""
    if ppr is not None:
        ps = ppr.find(_W + "pStyle")
        sid = ps.get(_W + "val") if ps is not None else ""
        ol = ppr.find(_W + "outlineLvl")
        if ol is not None and ol.get(_W + "val", "9").isdigit() and int(ol.get(_W + "val")) < 6:
            return int(ol.get(_W + "val")) + 1
    name, lvl = styles.get(sid, (sid.lower().replace(" ", ""), None))
    for cand in (sid.lower().replace(" ", ""), name):
        if cand in _H1_NAMES:
            return 1
        m = re.fullmatch(r"(?:heading|заголовок)([1-6])|([2-6])", cand)
        if m:
            return int(m.group(1) or m.group(2))
    return lvl + 1 if lvl is not None and lvl < 6 else None


def _style_name(p, styles: dict) -> str:
    ps = p.find(f"{_W}pPr/{_W}pStyle")
    sid = ps.get(_W + "val") if ps is not None else ""
    return styles.get(sid, (sid.lower().replace(" ", ""), None))[0] + "|" + sid.lower()


def _own(p):
    """EN: elements of a paragraph, skipping text boxes and deleted text / UA: без написів у фігурах і видаленого."""
    stack = list(p)[::-1]
    while stack:
        el = stack.pop()
        if el.tag in (_W + "txbxContent", _W + "del", _W + "delText", _W + "instrText"):
            continue
        yield el
        stack.extend(list(el)[::-1])


def para_text(p) -> str:
    parts = []
    for el in _own(p):
        if el.tag == _W + "t":
            parts.append(el.text or "")
        elif el.tag in (_W + "tab", _W + "br", _W + "cr"):
            parts.append(" ")
    return clean("".join(parts))


def is_picture(drawing) -> bool:
    """EN: a picture or diagram, not a lone text box / UA: рисунок чи схема, а не просто напис у рамці."""
    tags = {el.tag.rsplit("}", 1)[-1] for el in drawing.iter()}
    if "blip" in tags or "imagedata" in tags or "chart" in tags or "wgp" in tags or "relIds" in tags:
        return True
    if "txbx" in tags or "textbox" in tags:
        return False
    return True


def _has_picture(p) -> bool:
    return any(el.tag in (_W + "drawing", _W + "pict") and is_picture(el) for el in _own(p))


def docx_blocks(body, styles: dict | None = None) -> list[dict]:
    """EN: body paragraphs in reading order: [{"el", "text", "kind", "level", "picture"}]. Shared with the
    Layout wagon, so ids found here point at the very same XML paragraphs.
    UA: абзаци тіла по порядку; спільне з Верстальником, щоб id вказували на ті самі абзаци XML."""
    styles = styles or {}
    out = []

    def walk(node, in_table: bool):
        for el in node:
            if el.tag == _W + "p":
                text = para_text(el)
                level = _heading_level(el, styles)
                name = _style_name(el, styles)
                if in_table:
                    kind = "table"
                elif name.split("|")[0].startswith(("toc", "зміст")) or name.split("|")[1].startswith("toc"):
                    kind = "toc"
                elif level == 1:
                    kind = "h1"
                elif level:
                    kind = "heading"
                elif name.split("|")[0] in _CAPTION_NAMES or CAPTION_RE.match(text):
                    kind = "caption"
                elif el.find(f"{_W}pPr/{_W}numPr") is not None:
                    kind = "list"
                else:
                    kind = "text"
                if kind == "caption" and not CAPTION_RE.match(text) and name.split("|")[0] in _CAPTION_NAMES \
                        and not text.lower().startswith(("рис", "fig")):
                    kind = "text" if not text.lower().startswith(("табл", "table")) else "table_caption"
                out.append({"el": el, "text": text, "kind": kind, "picture": _has_picture(el)})
            elif el.tag == _W + "tbl":
                for tc in el.iter(_W + "tc"):
                    walk([c for c in tc if c.tag == _W + "p"], True)
            elif el.tag in (_W + "sdt", _W + "sdtContent", _W + "customXml", _W + "ins"):
                walk(el, in_table)

    walk(body, False)
    return out


def _read_docx(path: Path) -> list[tuple]:
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise ValueError(f"{path.name}: не DOCX (не zip)") from e
    with z:
        try:
            root = ET.fromstring(z.read("word/document.xml"))
        except KeyError as e:
            raise ValueError(f"{path.name}: немає word/document.xml") from e
        styles = _styles(z)
    body = root.find(_W + "body")
    events = []
    for b in docx_blocks(body if body is not None else root, styles):
        if b["text"]:
            events.append((b["kind"], b["text"]))
        if b["picture"] and b["kind"] != "table":
            events.append(("img", None))
    return events


# ---------- EPUB ----------

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _read_epub(path: Path) -> list[tuple]:
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise ValueError(f"{path.name}: не EPUB (не zip)") from e
    with z:
        try:
            cont = ET.fromstring(z.read("META-INF/container.xml"))
            opf_path = next(e.get("full-path") for e in cont.iter() if _local(e.tag) == "rootfile")
            opf = ET.fromstring(z.read(opf_path))
        except (KeyError, StopIteration, ET.ParseError) as e:
            raise ValueError(f"{path.name}: немає опису EPUB (container/OPF)") from e
        base = PurePosixPath(opf_path).parent
        items = {i.get("id"): i.get("href") for i in opf.iter() if _local(i.tag) == "item"}
        events = []
        for ref in (r for r in opf.iter() if _local(r.tag) == "itemref"):
            href = items.get(ref.get("idref"))
            if not href:
                continue
            doc = ET.fromstring(z.read(str(base / href)))
            for el in doc.iter():
                tag = _local(el.tag)
                if tag == "img":
                    events.append(("img", None))
                    continue
                if tag not in ("p", "li", "figcaption", "h1", "h2", "h3", "h4", "h5", "h6"):
                    continue
                text = clean("".join(el.itertext()))
                if not text:
                    if any(_local(c.tag) == "img" for c in el.iter()):
                        pass  # EN: <img> is reported on its own / UA: картинку буде окремо
                    continue
                if tag == "h1":
                    kind = "h1"
                elif tag[0] == "h":
                    kind = "heading"
                elif tag == "figcaption" or "caption" in (el.get("class") or "").split() or CAPTION_RE.match(text):
                    kind = "caption"
                elif tag == "li":
                    kind = "list"
                else:
                    kind = "text"
                events.append((kind, text))
        return events


# ---------- Markdown / TXT / PDF ----------

_MD_IMG = re.compile(r"^!\[[^\]]*\]\([^)]*\)$")
_MD_LIST = re.compile(r"^(?:[-*+]\s+|\d+[.)]\s+)")


def _read_md(path: Path) -> list[tuple]:
    events = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        if len(lines) > 1 and all(_MD_LIST.match(ln.strip()) for ln in lines):
            events += [("list", clean(_MD_LIST.sub("", ln.strip(), count=1))) for ln in lines]
            continue
        text = clean(" ".join(lines))
        m = re.match(r"^(#{1,6})\s+(.*)$", text)
        if m:
            events.append(("h1" if len(m.group(1)) == 1 else "heading", clean(m.group(2))))
        elif _MD_IMG.match(text):
            events.append(("img", None))
        elif _MD_LIST.match(text):
            events.append(("list", clean(_MD_LIST.sub("", text, count=1))))
        else:
            events.append(("caption" if CAPTION_RE.match(text) else "text", text))
    return events


def _read_pdf(path: Path) -> list[tuple]:
    try:
        import fitz  # PyMuPDF, optional (AGPL)
    except ImportError as e:
        raise RuntimeError("Для PDF потрібен PyMuPDF: pip install PyMuPDF") from e
    events = []
    with fitz.open(str(path)) as doc:
        for page in doc:
            for b in page.get_text("blocks"):
                if len(b) > 6 and b[6] == 1:
                    events.append(("img", None))
                    continue
                text = clean(b[4])
                if text:
                    events.append(("caption" if CAPTION_RE.match(text) else "text", text))
    return events


READERS = {".docx": ("docx", _read_docx), ".epub": ("epub", _read_epub), ".md": ("md", _read_md),
           ".markdown": ("md", _read_md), ".txt": ("txt", _read_md), ".pdf": ("pdf", _read_pdf)}


def build_book(events: list[tuple], source: dict) -> dict:
    """EN: (kind, text) events -> book-JSON. UA: події (вид, текст) -> книга-JSON."""
    chapters, figures, last, pending = [], [], None, None
    for kind, text in events:
        if kind == "h1":
            n = sum(1 for c in chapters if c["id"] != "ch-0") + 1
            chapters.append({"id": f"ch-{n}", "title": text, "paragraphs": []})
            last, pending = None, None
            continue
        if not chapters:
            chapters.append({"id": "ch-0", "title": "", "paragraphs": []})
        ch = chapters[-1]
        if kind == "img":
            pending = {"id": f"fig-src-{len(figures) + 1}", "anchor": last, "number": None, "caption": None}
            figures.append(pending)
            continue
        n = ch["id"].split("-")[1]
        pid = f"p-{n}.{len(ch['paragraphs']) + 1}"
        ch["paragraphs"].append({"id": pid, "text": text, "kind": kind})
        if kind == "caption":
            m = CAPTION_RE.match(text)
            num = m.group(2) if m else None
            if pending is not None:
                pending.update(number=num, caption=text)
            else:
                figures.append({"id": f"fig-src-{len(figures) + 1}", "anchor": last, "number": num, "caption": text})
        else:
            last = pid
        pending = None
    title = next((c["title"] for c in chapters if c["title"]), "")
    return {"schema": SCHEMA, "source": source, "title": title, "chapters": chapters, "figures": figures,
            "terms": []}


def load_book(path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(str(path))
    fmt, reader = READERS.get(path.suffix.lower(), (None, None))
    if reader is None:
        raise ValueError(f"невідомий формат: {path.suffix}")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return build_book(reader(path), {"file": path.name, "format": fmt, "sha256": sha})


def save_book(book: dict, folder) -> Path:
    """EN: folder/book.json, atomic, UTF-8 without \\u escapes / UA: атомарно, UTF-8 без \\u."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "book.json"
    fd, tmp = tempfile.mkstemp(prefix=".book-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(book, f, ensure_ascii=False, indent=1)
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return out


def paragraphs(book: dict) -> list[dict]:
    return [p for ch in book["chapters"] for p in ch["paragraphs"]]


def docx_index(blocks: list[dict]) -> list[tuple[str, int]]:
    """EN: (paragraph id, block index) exactly as build_book numbers DOCX paragraphs.
    UA: (id абзацу, номер блоку) рівно так, як нумерує build_book."""
    out, chapters, in_ch = [], 0, 0
    for i, b in enumerate(blocks):
        if not b["text"]:
            continue
        if b["kind"] == "h1":
            chapters += 1
            in_ch = 0
            continue
        in_ch += 1
        out.append((f"p-{chapters}.{in_ch}", i))
    return out
