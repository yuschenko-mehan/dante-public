"""Test fixtures for the DANTE Illustrator. Тестові дані Ілюстратора Данте.

EN: one invented lecture written three ways (Markdown, DOCX, EPUB) with the standard library only, plus GOLD:
    the places where a human expects an illustration (from the gate tests of 20.12.2026, unchanged), and a
    realistic DOCX ("collection") with a real embedded picture, styles, a table and a caption, for the Layout wagon.
UA: одна вигадана лекція у трьох форматах лише стандартною бібліотекою, плюс GOLD (з тестів-гейтів 20.12.2026,
    без змін), і реалістичний DOCX («збірник») зі справжньою картинкою, стилями, таблицею й підписом.
"""
import struct
import zipfile
import zlib
from pathlib import Path
from xml.sax.saxutils import escape

# EN: (kind, text). kinds: h1 = chapter, p = paragraph, li = list item, img = picture, cap = caption.
# UA: (вид, текст). h1 = розділ, p = абзац, li = пункт списку, img = картинка, cap = підпис.
LECTURE = [
    ("h1", "Лекція 7. Паливний насос високого тиску"),
    ("p", "Паливний насос високого тиску (ПНВТ) подає паливо до форсунок під тиском, що в сучасних дизелях сягає 180 МПа."),
    ("p", "Принципова схема системи живлення включає бак, фільтр грубого очищення, підкачувальний насос, "
          "фільтр тонкого очищення, ПНВТ і форсунки (див. рис. 7.1)."),
    ("p", "Насос складається з таких основних частин: 1) корпус; 2) кулачковий вал; 3) штовхачі; "
          "4) плунжерні пари; 5) нагнітальні клапани."),
    ("p", "Корпус відливають з алюмінієвого сплаву, а кулачковий вал виготовляють зі сталі."),
    ("p", "Плунжерна пара показана на рисунку нижче."),
    ("img", "plunger.png"),
    ("cap", "Рис. 7.2. Плунжерна пара: 1 — плунжер; 2 — гільза."),
    ("p", "На поздовжньому розрізі плунжерної пари видно наскрізний канал і відсічну кромку; "
          "зазор між плунжером і гільзою становить 0,0015–0,002 мм."),
    ("p", "Привід насоса здійснюється від колінчастого вала через шестерні газорозподілу."),
    ("h1", "2. Характеристики насоса"),
    ("p", "Подача насоса залежить від частоти обертання кулачкового вала; цю залежність називають "
          "швидкісною характеристикою."),
    ("p", "На рис. 7.3 подано графік зміни тиску в лінії високого тиску за кутом повороту вала."),
    ("p", "Регулювання подачі виконують поворотом плунжера рейкою; хід рейки становить 0–21 мм."),
    ("p", "Перевірку насоса виконують на стенді при температурі палива 40 ± 2 °C."),
    ("p", "Кріплення насоса виконують чотирма болтами M10 з моментом затягування 25 Н·м."),
    ("li", "Типова несправність: знос плунжерної пари."),
    ("li", "Типова несправність: зависання нагнітального клапана."),
    ("p", "Знос плунжерної пари (рис. 7.2) призводить до падіння тиску впорскування."),
]

EXPECTED_CHAPTERS = [
    ("ch-1", "Лекція 7. Паливний насос високого тиску", 8),
    ("ch-2", "2. Характеристики насоса", 8),
]
EXPECTED_KINDS = {"p-1.6": "caption", "p-2.6": "list", "p-2.7": "list", "p-1.1": "text"}
EXPECTED_FIGURE = {"id": "fig-src-1", "anchor": "p-1.5", "number": "7.2",
                   "caption": "Рис. 7.2. Плунжерна пара: 1 — плунжер; 2 — гільза."}

GOLD = {
    "p-1.2": "scheme",          # згадка рис. 7.1, а рисунка немає
    "p-1.3": "exploded_view",   # перелік основних частин
    "p-1.7": "section",         # розріз
    "p-2.1": "graph",           # залежність / характеристика
    "p-2.2": "graph",           # згадка рис. 7.3 + графік
}


def reference_book():
    chapters, figures, last = [], [], None
    for kind, text in LECTURE:
        if kind == "h1":
            chapters.append({"id": f"ch-{len(chapters) + 1}", "title": text, "paragraphs": []})
            last = None
            continue
        ch = chapters[-1]
        if kind == "img":
            figures.append({"id": f"fig-src-{len(figures) + 1}", "anchor": last, "number": None, "caption": None})
            continue
        pid = f"p-{len(chapters)}.{len(ch['paragraphs']) + 1}"
        ch["paragraphs"].append({"id": pid, "text": text,
                                 "kind": {"p": "text", "li": "list", "cap": "caption"}[kind]})
        if kind == "cap":
            figures[-1].update(caption=text, number=text.split()[1].rstrip("."))
        else:
            last = pid
    return {"schema": "dante.illustrator.book/1",
            "source": {"file": "lecture.md", "format": "md", "sha256": ""},
            "title": chapters[0]["title"], "chapters": chapters, "figures": figures, "terms": []}


def make_md(path):
    out = []
    for kind, text in LECTURE:
        if kind == "h1":
            out.append(f"# {text}")
        elif kind == "li":
            out.append(f"- {text}")
        elif kind == "img":
            out.append(f"![]({text})")
        else:
            out.append(text)
        out.append("")
    Path(path).write_text("\n".join(out), encoding="utf-8")
    return Path(path)


_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _docx_par(kind, text):
    if kind == "img":
        return ('<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/'
                'wordprocessingDrawing"/></w:drawing></w:r></w:p>')
    style = {"h1": "Heading1", "cap": "Caption"}.get(kind)
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    if kind == "li":
        ppr = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    half = len(text) // 2
    runs = "".join(f'<w:r><w:t xml:space="preserve">{escape(t)}</w:t></w:r>' for t in (text[:half], text[half:]))
    return f"<w:p>{ppr}{runs}</w:p>"


_CT = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
       '<Default Extension="xml" ContentType="application/xml"/>{extra}'
       '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
       'wordprocessingml.document.main+xml"/>{over}</Types>')
_RELS = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
         'relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
         'relationships/officeDocument" Target="word/document.xml"/></Relationships>')


def make_docx(path):
    body = "".join(_docx_par(k, t) for k, t in LECTURE)
    doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {_W}><w:body>{body}</w:body></w:document>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", _CT.format(extra="", over=""))
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/document.xml", doc)
    return Path(path)


def _xhtml(items):
    body, open_list = [], False
    for kind, text in items:
        if kind == "li" and not open_list:
            body.append("<ul>"); open_list = True
        if kind != "li" and open_list:
            body.append("</ul>"); open_list = False
        if kind == "h1":
            body.append(f"<h1>{escape(text)}</h1>")
        elif kind == "li":
            body.append(f"<li>{escape(text)}</li>")
        elif kind == "img":
            body.append(f'<p><img src="{escape(text)}" alt=""/></p>')
        elif kind == "cap":
            body.append(f'<p class="caption">{escape(text)}</p>')
        else:
            body.append(f"<p>{escape(text)}</p>")
    if open_list:
        body.append("</ul>")
    return ('<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head>'
            f"<body>{''.join(body)}</body></html>")


def make_epub(path):
    chapters, cur = [], []
    for item in LECTURE:
        if item[0] == "h1" and cur:
            chapters.append(cur); cur = []
        cur.append(item)
    chapters.append(cur)
    manifest = "".join(f'<item id="c{i}" href="c{i}.xhtml" media-type="application/xhtml+xml"/>' for i in range(len(chapters)))
    spine = "".join(f'<itemref idref="c{i}"/>' for i in range(len(chapters)))
    opf = ('<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
           f'<metadata/><manifest>{manifest}</manifest><spine>{spine}</spine></package>')
    container = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", container)
        z.writestr("OEBPS/content.opf", opf)
        for i, ch in enumerate(chapters):
            z.writestr(f"OEBPS/c{i}.xhtml", _xhtml(ch))
    return Path(path)


# ---------- a realistic collection for the Layout wagon / реалістичний збірник для Верстальника ----------

def png_bytes(w=40, h=30, rgb=(200, 60, 40)):
    """EN: a real PNG made with zlib / UA: справжній PNG через zlib."""
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def jpeg_bytes(w=64, h=48):
    """EN: the smallest JPEG header the size reader needs / UA: мінімальний JPEG для читання розміру."""
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + sof + b"\xff\xd9"


NS_ALL = ('xmlns:wpc="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas" '
          'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
          'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
          'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
          'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
          'xmlns:wp14="http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing" '
          'mc:Ignorable="w14 wp14"')

PIC = ('<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
       '<wp:extent cx="1828800" cy="1371600"/><wp:docPr id="7" name="Рисунок 7"/>'
       '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData '
       'uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic '
       'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="0" '
       'name="plunger.png"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rId5"/><a:stretch>'
       '<a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="1828800" '
       'cy="1371600"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData>'
       '</a:graphic></wp:inline></w:drawing></w:r></w:p>')

STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles '
          'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
          '<w:style w:type="paragraph" w:styleId="1"><w:name w:val="heading 1"/><w:pPr><w:outlineLvl w:val="0"/>'
          '</w:pPr></w:style><w:style w:type="paragraph" w:styleId="a5"><w:name w:val="caption"/></w:style>'
          '<w:style w:type="paragraph" w:styleId="TOC1"><w:name w:val="toc 1"/></w:style></w:styles>')


def _p(text, ppr="", rpr="", split=True):
    parts = [text[:len(text) // 2], text[len(text) // 2:]] if split and len(text) > 3 else [text]
    runs = "".join(f'<w:r>{rpr}<w:t xml:space="preserve">{escape(t)}</w:t></w:r>' for t in parts if t)
    return f"<w:p>{ppr}{runs}</w:p>"


COLLECTION = [
    ("toc", "Лекція 3. Система живлення 5"),
    ("h1", "Лекція 3. Система живлення дизеля"),
    ("p", "Система живлення дизеля подає паливо до циліндрів у потрібній кількості й у потрібний момент."),
    ("p", "Паливо послідовно проходить такі елементи: бак → фільтр грубого очищення → підкачувальний насос → "
          "фільтр тонкого очищення → ПНВТ → форсунки (див. рис. 3.1)."),
    ("p", "Загальний вигляд ПНВТ показано на рис. 3.2."),
    ("img", ""),
    ("cap", "Рисунок 3.2 – Паливний насос високого тиску"),
    ("p", "Форсунка складається з таких основних частин: корпус, розпилювач, голка, пружина і штанга."),
    ("p", "Тиск початку впорскування становить 20 МПа і регулюється гвинтом."),
    ("p", "Будову підкачувального насоса показано на рис. 3.3."),
    ("img", ""),
    ("cap", "Рисунок 3.3 – Підкачувальний насос"),
    ("tbl", "Таблиця даних насоса 12 мм"),
    ("p", "Порівняння насосів на рис. 3.2 і 3.3 показує різницю в будові."),
    ("h1", "Лекція 4. Мащення двигуна"),
    ("p", "Система мащення складається з таких основних частин: піддон, масляний насос, фільтр і радіатор."),
    ("p", "Тиск оливи в магістралі становить 0,2–0,5 МПа."),
]


def make_collection(path, with_numbered_caption_fields=False):
    """EN: a Word collection like the author's: Heading 1 lectures, a TOC line, two real pictures with DSTU
    captions, a table, a missing figure 3.1 mentioned in text. UA: збірник, схожий на авторський."""
    body = []
    pic_n = 0
    for kind, text in COLLECTION:
        if kind == "toc":
            body.append(_p(text, '<w:pPr><w:pStyle w:val="TOC1"/></w:pPr>'))
        elif kind == "h1":
            body.append(_p(text, '<w:pPr><w:pStyle w:val="1"/></w:pPr>'))
        elif kind == "img":
            pic_n += 1
            body.append(PIC.replace('id="7"', f'id="{6 + pic_n}"').replace("rId5", f"rId{4 + pic_n}"))
        elif kind == "cap":
            ppr = '<w:pPr><w:pStyle w:val="a5"/><w:jc w:val="center"/></w:pPr>'
            if with_numbered_caption_fields:
                body.append(f'<w:p>{ppr}<w:r><w:t xml:space="preserve">Рисунок </w:t></w:r><w:r><w:fldChar '
                            f'w:fldCharType="begin"/></w:r><w:r><w:instrText> SEQ Рисунок </w:instrText></w:r><w:r>'
                            f'<w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>{text.split()[1]}</w:t></w:r>'
                            f'<w:r><w:fldChar w:fldCharType="end"/></w:r><w:r><w:t xml:space="preserve"> '
                            f'{escape(text.split(" ", 2)[2])}</w:t></w:r></w:p>')
            else:
                body.append(_p(text, ppr, '<w:rPr><w:i/></w:rPr>'))
        elif kind == "tbl":
            body.append(f"<w:tbl><w:tr><w:tc>{_p(text)}</w:tc></w:tr></w:tbl>")
        else:
            body.append(_p(text, '<w:pPr><w:jc w:val="both"/></w:pPr>'))
    body.append('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>')
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n<w:document {NS_ALL}><w:body>'
           f'{"".join(body)}</w:body></w:document>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships '
            'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>'
            '<Relationship Id="rId5" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            'Target="media/image1.png"/>'
            '<Relationship Id="rId6" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            'Target="media/image2.png"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CT.format(
            extra='<Default Extension="png" ContentType="image/png"/>',
            over='<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                 'wordprocessingml.styles+xml"/>'))
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", STYLES)
        z.writestr("word/_rels/document.xml.rels", rels)
        z.writestr("word/media/image1.png", png_bytes())
        z.writestr("word/media/image2.png", png_bytes(rgb=(40, 90, 200)))
    return Path(path)
