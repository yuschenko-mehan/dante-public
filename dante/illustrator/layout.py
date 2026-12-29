"""Illustrator, wagon 8 — Layout (Верстальник): puts new figures into a COPY of a Word file as tracked changes.

Ілюстратор, вагон 8 — Верстальник: вставляє нові рисунки в КОПІЮ Word-файлу як виправлення (рецензування).

EN: Safety first, because the author's collection has hundreds of pages and dozens of figures:
    * the original file is only read; the result is a new file next to the work folder;
    * every insertion and every changed figure number is a Word revision by "Данте-Ілюстратор", so
      Review -> Reject All gives back the original text, and the author accepts figure by figure;
    * existing pictures, their files and all other parts of the package are copied byte for byte;
    * captions follow the document's own style (prefix, separator, paragraph style); with no captions, DSTU 3008:
      "Рисунок 3.2 – Назва" under the figure, centred;
    * a figure that the text mentions but which is missing gets exactly that number (no renumbering);
    * any other new figure needs later numbers to move: done only when the chapter's numbering is already even
      (1, 2, 3 ...) and typed as plain text; then captions and every "рис. N" in the text move together.
      Otherwise the figure is skipped and the report says why.
UA: Оригінал лише читається; кожна вставка й кожен змінений номер — виправлення Word від «Данте-Ілюстратор»
    («Відхилити все» повертає оригінал); наявні рисунки копіюються байт у байт; підписи — у стилі документа
    або за ДСТУ 3008; рисунок, згаданий у тексті, але відсутній, отримує саме цей номер; інші нові рисунки
    зсувають нумерацію лише коли вона в розділі рівна й набрана текстом, разом із кожним «рис. N» у тексті.
"""
from __future__ import annotations

import copy
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from dante.illustrator import draw, intake

W = intake.W
_W = intake._W
AUTHOR = "Данте-Ілюстратор"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
EXTRA_NS = {"wp": draw.NS["wp"], "a": draw.NS["a"], "wpg": draw.NS["wpg"], "wps": draw.NS["wps"],
            "mc": draw.NS["mc"], "r": R_NS, "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
            "w": W}
REF_RE = re.compile(r"(?:\b[Рр]ис(?:\.|ун(?:ок|ка|ку|ки|ків|ками|ках)?\b)|\bFig\.|\bFigure\b)\s*"
                    r"\d+(?:[.\-]\d+)*(?:\s*(?:,|і|та|й|and|–|-|—)\s*\d+(?:[.\-]\d+)*)*")
_NUM = re.compile(r"\d+(?:[.\-]\d+)*")
MAX_PIC_W, MAX_PIC_H = int(5.5 * draw.EMU), int(3.6 * draw.EMU)
_PPR_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
              "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
              "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid",
              "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
              "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"]


class LayoutError(ValueError):
    pass


# ---------- text atoms of a paragraph / текстові атоми абзацу ----------

def atoms(p) -> list[dict]:
    """EN: [{"t", "run", "parent", "start", "end", "field"}] for w:t, w:tab, w:br in reading order (no deleted
    text, no text boxes). "field" = inside a field result (SEQ, REF...). UA: атоми тексту абзацу."""
    out, pos, depth, state = [], 0, 0, []
    parent_of = {}

    def walk(node):
        nonlocal pos, depth
        for el in node:
            parent_of[el] = node
            tag = el.tag
            if tag in (_W + "del", _W + "txbxContent", _W + "moveFrom"):
                continue
            if tag == _W + "fldSimple":
                state.append("simple")
                walk(el)
                state.pop()
                continue
            if tag == _W + "fldChar":
                kind = el.get(_W + "fldCharType")
                if kind == "begin":
                    depth += 1
                    state.append("code")
                elif kind == "separate" and state:
                    state[-1] = "result"
                elif kind == "end" and state:
                    depth -= 1
                    state.pop()
                continue
            if tag in (_W + "t", _W + "tab", _W + "br", _W + "cr"):
                if state and state[-1] == "code":
                    continue
                text = (el.text or "") if tag == _W + "t" else " "
                run = node
                out.append({"t": el, "run": run, "parent": parent_of.get(run), "start": pos,
                            "end": pos + len(text), "field": bool(state), "text": text})
                pos += len(text)
                continue
            walk(el)

    walk(p)
    for a in out:
        a["parent"] = parent_of.get(a["run"])
    return out


def raw_text(ats: list[dict]) -> str:
    return "".join(a["text"] for a in ats)


class Revisions:
    def __init__(self, start_id: int, date: str, track: bool):
        self.next_id, self.date, self.track = start_id, date, track

    def attrs(self, el):
        el.set(_W + "id", str(self.next_id))
        el.set(_W + "author", AUTHOR)
        el.set(_W + "date", self.date)
        self.next_id += 1
        return el


def _simple_run(run) -> bool:
    kids = [c for c in run if c.tag != _W + "rPr"]
    return len(kids) == 1 and kids[0].tag == _W + "t"


def _split_run(run, parent, at: int):
    """EN: split a one-text run at a char offset, return (left, right) / UA: розрізати прогін."""
    t = run.find(_W + "t")
    text = t.text or ""
    right = copy.deepcopy(run)
    t.text = text[:at]
    rt = right.find(_W + "t")
    rt.text = text[at:]
    for x in (t, rt):
        x.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    parent.insert(list(parent).index(run) + 1, right)
    return run, right


def _new_run(template_run, text: str):
    r = ET.Element(_W + "r")
    rpr = template_run.find(_W + "rPr") if template_run is not None else None
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    t = ET.SubElement(r, _W + "t")
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return r


def replace_span(p, start: int, end: int, new_text: str, rev: Revisions) -> bool:
    """EN: replace raw chars [start, end) of a paragraph by new_text, as a tracked change when rev.track.
    Refuses (False) inside fields or across complex runs. UA: замінити символи абзацу; у полях — ні."""
    ats = atoms(p)
    if end == start:
        return _insert_at(ats, start, new_text, rev)
    hit = [a for a in ats if a["start"] < end and a["end"] > start]
    if not hit or any(a["field"] or a["t"].tag != _W + "t" or not _simple_run(a["run"]) for a in hit):
        return False
    if len({id(a["parent"]) for a in hit}) != 1 or hit[0]["parent"] is None:
        return False
    parent = hit[0]["parent"]
    # EN: cut the edges so the span is whole runs / UA: обрізати краї, щоб проміжок був цілими прогонами
    first, last = hit[0], hit[-1]
    if end < last["end"]:
        _split_run(last["run"], parent, end - last["start"])
    if start > first["start"]:
        _, right = _split_run(first["run"], parent, start - first["start"])
        runs = [right] + [a["run"] for a in hit[1:]]
    else:
        runs = [a["run"] for a in hit]
    idx = list(parent).index(runs[0])
    template = runs[0]
    if rev.track:
        d = rev.attrs(ET.Element(_W + "del"))
        for r in runs:
            parent.remove(r)
            t = r.find(_W + "t")
            t.tag = _W + "delText"
            d.append(r)
        parent.insert(idx, d)
        return _put_insert(parent, idx + 1, template, new_text, rev) if new_text else True
    for r in runs[1:]:
        parent.remove(r)
    runs[0].find(_W + "t").text = new_text
    return True


def _insert_at(ats: list[dict], off: int, text: str, rev: Revisions) -> bool:
    """EN: insert text at a raw offset / UA: вставити текст у місце абзацу."""
    ok = [a for a in ats if a["t"].tag == _W + "t" and not a["field"] and _simple_run(a["run"])
          and a["parent"] is not None]
    inside = [a for a in ok if a["start"] < off < a["end"]]
    if inside:
        a = inside[0]
        left, _ = _split_run(a["run"], a["parent"], off - a["start"])
        return _put_insert(a["parent"], list(a["parent"]).index(left) + 1, left, text, rev)
    after = [a for a in ok if a["end"] == off]
    if after:
        a = after[-1]
        return _put_insert(a["parent"], list(a["parent"]).index(a["run"]) + 1, a["run"], text, rev)
    before = [a for a in ok if a["start"] == off]
    if before:
        a = before[0]
        return _put_insert(a["parent"], list(a["parent"]).index(a["run"]), a["run"], text, rev)
    return False


def _put_insert(parent, idx: int, template_run, text: str, rev: Revisions) -> bool:
    run = _new_run(template_run, text)
    if rev.track:
        ins = rev.attrs(ET.Element(_W + "ins"))
        ins.append(run)
        parent.insert(idx, ins)
    else:
        parent.insert(idx, run)
    return True


# ---------- style of the document / стиль документа ----------

def caption_style(blocks: list[dict], all_text: str) -> dict:
    caps = [b for b in blocks if b["kind"] == "caption" and intake.CAPTION_RE.match(b["text"])]
    pics = [b for b in blocks if b["picture"] and b["kind"] != "table"]
    st = {"prefix": "Рисунок", "dotted": None, "sep": " – ", "cap_ppr": None, "cap_rpr": None, "pic_ppr": None,
          "ref": "рис."}
    if caps:
        prefixes = Counter(intake.CAPTION_RE.match(b["text"]).group(1) for b in caps)
        st["prefix"] = prefixes.most_common(1)[0][0]
        nums = [intake.CAPTION_RE.match(b["text"]).group(2) for b in caps]
        st["dotted"] = sum(("." in n or "-" in n) for n in nums) * 2 >= len(nums)
        seps = Counter()
        for b in caps:
            m = intake.CAPTION_RE.match(b["text"])
            rest = b["text"][m.end():]
            sm = re.match(r"\s*([–—-]|\.)\s*", rest)
            seps[(" " + sm.group(1) + " ") if sm and sm.group(1) != "." else ". "] += 1
        st["sep"] = seps.most_common(1)[0][0]
        el = caps[0]["el"]
        st["cap_ppr"] = el.find(_W + "pPr")
        first_run = next((r for r in el.iter(_W + "r") if r.find(_W + "t") is not None), None)
        st["cap_rpr"] = first_run.find(_W + "rPr") if first_run is not None else None
    if pics:
        st["pic_ppr"] = pics[0]["el"].find(_W + "pPr")
    refs = Counter("рисун" if m.group(0).lower().startswith("рисун") else "рис."
                   for m in REF_RE.finditer(all_text))
    if refs and refs.most_common(1)[0][0] == "рисун":
        st["ref"] = "рисунок"
    return st


def _clean_ppr(ppr, rev: Revisions, keep_next: bool, center: bool):
    ppr = copy.deepcopy(ppr) if ppr is not None else ET.Element(_W + "pPr")
    for tag in ("sectPr", "numPr", "pPrChange", "rPr"):
        for x in ppr.findall(_W + tag):
            ppr.remove(x)
    have = {c.tag.split("}")[1] for c in ppr}
    if keep_next and "keepNext" not in have:
        ppr.append(ET.Element(_W + "keepNext"))
    if center and "jc" not in have:
        ET.SubElement(ppr, _W + "jc").set(_W + "val", "center")
    if center and "ind" not in have:
        ind = ET.SubElement(ppr, _W + "ind")
        ind.set(_W + "firstLine", "0")
        ind.set(_W + "left", "0")
    if rev.track:
        rpr = ET.SubElement(ppr, _W + "rPr")
        rpr.append(rev.attrs(ET.Element(_W + "ins")))
    order = {n: i for i, n in enumerate(_PPR_ORDER)}
    kids = sorted(list(ppr), key=lambda c: order.get(c.tag.split("}")[1], 99))
    for c in list(ppr):
        ppr.remove(c)
    ppr.extend(kids)
    return ppr


def _wrap(p, runs: list, rev: Revisions):
    if rev.track:
        ins = rev.attrs(ET.SubElement(p, _W + "ins"))
        ins.extend(runs)
    else:
        p.extend(runs)


def _parse_run(xml: str):
    return ET.fromstring(xml)


def picture_run(rid: str, doc_pr: int, cx: int, cy: int, name: str, alt: str) -> str:
    q = {"\"": "&quot;"}
    return (f'<w:r xmlns:w="{W}"><w:drawing><wp:inline xmlns:wp="{EXTRA_NS["wp"]}" distT="0" distB="0" distL="0" '
            f'distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr '
            f'id="{doc_pr}" name="Данте-Ілюстратор {doc_pr}" descr="{escape(alt, q)}"/><wp:cNvGraphicFramePr>'
            f'<a:graphicFrameLocks xmlns:a="{EXTRA_NS["a"]}" noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic '
            f'xmlns:a="{EXTRA_NS["a"]}"><a:graphicData uri="{EXTRA_NS["pic"]}"><pic:pic xmlns:pic="{EXTRA_NS["pic"]}">'
            f'<pic:nvPicPr><pic:cNvPr id="0" name="{escape(name)}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill>'
            f'<a:blip xmlns:r="{R_NS}" r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr>'
            f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
            f'</a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')


def fit(w: int, h: int) -> tuple[int, int]:
    cx, cy = w * 9525, h * 9525  # 96 dpi
    k = min(1.0, MAX_PIC_W / cx, MAX_PIC_H / cy)
    return int(cx * k), int(cy * k)


# ---------- numbering / нумерація ----------

def _group_and_seq(num: str, dotted: bool) -> tuple[str, int] | None:
    num = num.replace("-", ".")
    if dotted:
        if "." not in num:
            return None
        g, s = num.rsplit(".", 1)
        return (g, int(s)) if s.isdigit() else None
    return ("", int(num)) if num.isdigit() else None


def _fmt(group: str, seq: int) -> str:
    return f"{group}.{seq}" if group else str(seq)


def _number_span(p, num: str) -> tuple[int, int, bool] | None:
    ats = atoms(p)
    raw = raw_text(ats)
    m = re.match(r"\s*(?:Рис\.|Рисунок|Fig\.|Figure)\s*", raw)
    if not m or not raw[m.end():].startswith(num):
        return None
    s, e = m.end(), m.end() + len(num)
    infield = any(a["field"] for a in ats if a["start"] < e and a["end"] > s)
    return s, e, infield


# ---------- the main step / головний крок ----------

def _register_namespaces(raw: bytes) -> dict:
    found = {}
    for _, (prefix, uri) in ET.iterparse(BytesIO(raw), events=("start-ns",)):
        if prefix and prefix not in found:
            found[prefix] = uri
    for prefix, uri in list(found.items()) + [(k, v) for k, v in EXTRA_NS.items() if k not in found]:
        try:
            ET.register_namespace(prefix, uri)
        except ValueError:
            pass
    return found


def _serialize(root, raw: bytes, found: dict) -> bytes:
    text = raw.decode("utf-8")
    m = re.search(r"<w:document\b[^>]*>", text)
    if not m:
        raise LayoutError("не знайдено <w:document> — незвичний DOCX")
    orig_tag = m.group(0)
    out = ET.tostring(root, encoding="unicode")
    om = re.match(r"<w:document\b[^>]*>", out)
    if not om:
        raise LayoutError("ElementTree змінив префікс кореня")
    declared = set(re.findall(r'xmlns:(\w+)=', orig_tag))
    extra = []
    for prefix, uri in re.findall(r'xmlns:(\w+)="([^"]+)"', om.group(0)):
        if prefix not in declared:
            extra.append(f' xmlns:{prefix}="{uri}"')
    new_tag = orig_tag[:-1].rstrip("/") + "".join(extra) + ">"
    body = new_tag + out[om.end():]
    if re.search(r"<ns\d+:|\sxmlns:ns\d+=", body):
        raise LayoutError("невідомий простір імен (ns0) — збереження зупинено")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + body).encode("utf-8")


def insert_figures(src, out, book: dict, figures: list[dict], track: bool = True, now: datetime | None = None,
                   renumber: bool = True) -> dict:
    """EN: figures: [{"anchor", "fixed" (number or None), "title", "source", "alt", "plan" | "photo"}].
    Returns {"inserted", "skipped", "renumbered", "warnings"}. UA: вставити рисунки в копію."""
    src, out = Path(src), Path(out)
    if out.resolve() == src.resolve():
        raise LayoutError("результат не можна записати поверх оригіналу")
    date = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    zin = zipfile.ZipFile(src)
    infos = zin.infolist()
    data = {i.filename: zin.read(i.filename) for i in infos}
    zin.close()
    raw = data["word/document.xml"]
    found = _register_namespaces(raw)
    root = ET.fromstring(raw)
    body = root.find(_W + "body")
    with zipfile.ZipFile(src) as zs:
        styles = intake._styles(zs)
    blocks = intake.docx_blocks(body, styles)
    index = intake.docx_index(blocks)
    pid_to_block = dict(index)
    for p in intake.paragraphs(book):
        b = pid_to_block.get(p["id"])
        if b is None or blocks[b]["text"] != p["text"]:
            raise LayoutError(f"книга й документ розійшлися на {p['id']}: перечитайте файл (load_book)")
    all_text = "\n".join(b["text"] for b in blocks)
    st = caption_style(blocks, all_text)
    chapters_count = sum(1 for b in blocks if b["kind"] == "h1")
    dotted = st["dotted"] if st["dotted"] is not None else chapters_count >= 2
    ids = [int(v) for el in root.iter() for k, v in el.attrib.items() if k == _W + "id" and v.lstrip("-").isdigit()]
    rev = Revisions(max(ids + [0]) + 1, date, track)
    doc_pr = max([int(e.get("id", "0")) for e in root.iter("{%s}docPr" % EXTRA_NS["wp"])
                  if e.get("id", "0").isdigit()] + [0]) + 1
    parent_of = {c: p for p in root.iter() for c in p}
    result = {"inserted": [], "skipped": [], "renumbered": {}, "warnings": [], "style": {
        "prefix": st["prefix"], "dotted": dotted, "sep": st["sep"], "from_document": st["cap_ppr"] is not None}}

    # EN: chapter of each block and its figure-number group / UA: розділ кожного блоку і група номерів
    chapter_of, ch = {}, 0
    for i, b in enumerate(blocks):
        if b["kind"] == "h1" and b["text"]:
            ch += 1
        chapter_of[i] = ch
    existing = []  # (pos, group, seq, number, block)
    for i, b in enumerate(blocks):
        if b["kind"] == "caption":
            m = intake.CAPTION_RE.match(b["text"])
            gs = _group_and_seq(m.group(2), dotted) if m else None
            if gs:
                existing.append((i, gs[0], gs[1], m.group(2), b))
    ch_group = {}
    for c in set(chapter_of.values()):
        if not dotted:
            ch_group[c] = ""
            continue
        caps = Counter(g for (i, g, _, _, _) in existing if chapter_of[i] == c)
        if caps:
            ch_group[c] = caps.most_common(1)[0][0]
            continue
        text = " ".join(blocks[i]["text"] for i in chapter_of if chapter_of[i] == c and blocks[i]["kind"] != "h1")
        men = Counter(_NUM.findall(m.group(0))[0].replace("-", ".").rsplit(".", 1)[0]
                      for m in REF_RE.finditer(text) if "." in _NUM.findall(m.group(0))[0].replace("-", "."))
        title = next((blocks[i]["text"] for i in chapter_of if chapter_of[i] == c and blocks[i]["kind"] == "h1"), "")
        tnum = re.search(r"\d+", title)
        ch_group[c] = men.most_common(1)[0][0] if men else (tnum.group(0) if tnum else str(c))

    plans = []
    for f in figures:
        bi = pid_to_block.get(f["anchor"])
        if bi is None:
            result["skipped"].append({"anchor": f["anchor"], "reason": "немає такого абзацу"})
            continue
        if f.get("fixed"):
            gs = _group_and_seq(f["fixed"], dotted)
            if not gs:
                result["skipped"].append({"anchor": f["anchor"], "reason": f"номер {f['fixed']} не схожий на "
                                                                           "нумерацію документа"})
                continue
            plans.append({**f, "pos": bi + 0.5, "bi": bi, "group": gs[0], "seq": gs[1]})
        else:
            plans.append({**f, "pos": bi + 0.5, "bi": bi, "group": ch_group[chapter_of[bi]], "seq": None})

    mapping: dict[str, str] = {}
    final = []
    for g in sorted({p["group"] for p in plans}):
        ex = [e for e in existing if e[1] == g]
        fixed = [p for p in plans if p["group"] == g and p["seq"] is not None]
        free = [p for p in plans if p["group"] == g and p["seq"] is None]
        taken = {e[2] for e in ex}
        for p in list(fixed):
            if p["seq"] in taken:
                result["skipped"].append({"anchor": p["anchor"], "reason": f"рисунок {_fmt(g, p['seq'])} уже є"})
                fixed.remove(p)
            taken.add(p["seq"])
        for p in list(fixed):
            lo = max([e[0] for e in ex if e[2] < p["seq"]], default=-1)
            hi = min([e[0] for e in ex if e[2] > p["seq"]], default=float("inf"))
            if lo < p["pos"] < hi:
                continue
            if lo >= 0 and lo + 0.5 < hi:
                prev = next(e for e in ex if e[0] == lo)
                p["pos"], p["bi"], p["moved_after"] = lo + 0.5, lo, prev[3]
            else:
                result["skipped"].append({"anchor": p["anchor"], "reason": f"рисунок {_fmt(g, p['seq'])} не вписується "
                                                                           "в порядок наявних рисунків"})
                fixed.remove(p)
        items = sorted([(e[0], e[2], "old", e) for e in ex] + [(p["pos"], p["seq"], "fix", p) for p in fixed],
                       key=lambda x: x[0])
        even = [x[1] for x in items] == list(range(1, len(items) + 1))
        fields = any((_number_span(e[4]["el"], e[3]) or (0, 0, True))[2] for e in ex)
        for p in fixed:
            p["number"] = _fmt(g, p["seq"])
            final.append(p)
        if free and not renumber:
            last = max([x[0] for x in items], default=-1)
            tail = [p for p in free if p["pos"] > last]
            for p in free:
                if p not in tail:
                    result["skipped"].append({"anchor": p["anchor"], "reason": "без перенумерації сюди не вставити "
                                                                               "(запуск з --no-renumber)"})
            free = tail
            if free and even and not fields:
                for k, p in enumerate(sorted(free, key=lambda x: x["pos"]), len(items) + 1):
                    p["number"] = _fmt(g, k)
                    final.append(p)
                continue
        if free and (not even or fields):
            why = ("номери підписів — поля Word" if fields else "нумерація рисунків у розділі вже нерівна")
            for p in free:
                result["skipped"].append({"anchor": p["anchor"], "reason": f"{why}: вставка зсунула б номери"})
            continue
        if not free:
            continue
        allx = sorted(items + [(p["pos"], None, "free", p) for p in free], key=lambda x: x[0])
        for k, (pos, seq, kind, obj) in enumerate(allx, 1):
            new = _fmt(g, k)
            if kind == "old":
                if seq != k:
                    mapping[obj[3]] = new
                    if obj[3].replace("-", ".") != obj[3]:
                        mapping[obj[3].replace("-", ".")] = new
            elif kind == "fix":
                if seq != k:
                    mapping[_fmt(g, seq)] = new
                obj["number"] = new
            else:
                obj["number"] = new
                final.append(obj)

    for p in final:
        if p.get("moved_after"):
            result["warnings"].append(f"рисунок {p['number']} поставлено одразу після рисунка "
                                      f"{mapping.get(p['moved_after'], p['moved_after'])}, бо згадка в тексті стоїть "
                                      "раніше за той рисунок")
    # EN: renumber existing captions and references (right to left in each paragraph)
    # UA: перенумерувати наявні підписи й посилання (справа наліво в кожному абзаці)
    if mapping:
        for i, b in enumerate(blocks):
            if b["kind"] in ("toc",):
                continue
            p = b["el"]
            raw_t = raw_text(atoms(p))
            spans = []
            if b["kind"] == "caption":
                m = intake.CAPTION_RE.match(raw_t.lstrip())
                if m and m.group(2) in mapping:
                    off = len(raw_t) - len(raw_t.lstrip())
                    spans.append((off + m.start(2), off + m.end(2), mapping[m.group(2)]))
            else:
                for m in REF_RE.finditer(raw_t):
                    for nm in _NUM.finditer(m.group(0)):
                        if nm.group(0) in mapping and nm.start() > 0:
                            spans.append((m.start() + nm.start(), m.start() + nm.end(), mapping[nm.group(0)]))
            for s, e, new in sorted(spans, reverse=True):
                if replace_span(p, s, e, new, rev):
                    result["renumbered"].setdefault(raw_t[s:e], new)
                else:
                    result["warnings"].append(f"не вдалося змінити номер {raw_t[s:e]} → {new} в абзаці "
                                              f"«{b['text'][:60]}»: змініть вручну")

    # EN: insert figures, last first, so earlier anchors stay valid / UA: вставка з кінця
    rels = data.get("word/_rels/document.xml.rels", b"").decode("utf-8")
    ctypes = data["[Content_Types].xml"].decode("utf-8")
    new_media = {}
    for k, f in enumerate(sorted(final, key=lambda x: -x["pos"])):
        anchor = blocks[f["bi"]]["el"]
        parent = parent_of[anchor]
        alt = f.get("alt") or f["title"]
        if f.get("photo"):
            ph = f["photo"]
            ext = "jpeg" if ph["format"] == "jpeg" else "png"
            name = f"dante_ill_{len(new_media) + 1}.{ext}"
            while f"word/media/{name}" in data or f"word/media/{name}" in new_media:
                name = "x" + name
            rid = f"rIdDanteIll{len(new_media) + 1}"
            new_media[f"word/media/{name}"] = ph["data"]
            rels = rels.replace("</Relationships>", f'<Relationship Id="{rid}" Type="{R_NS}/image" '
                                f'Target="media/{name}"/></Relationships>')
            if not re.search(rf'Extension="{ext}"', ctypes, re.IGNORECASE):
                ctypes = ctypes.replace("</Types>", f'<Default Extension="{ext}" ContentType="image/{ext}"/></Types>')
            cx, cy = fit(ph["width"], ph["height"])
            run = _parse_run(picture_run(rid, doc_pr, cx, cy, name, alt))
        else:
            run = _parse_run(draw.diagram_run(f["plan"], doc_pr, alt))
        doc_pr += 1
        pic_p = ET.Element(_W + "p")
        pic_p.append(_clean_ppr(st["pic_ppr"], rev, keep_next=True, center=True))
        _wrap(pic_p, [run], rev)
        cap_p = ET.Element(_W + "p")
        cap_p.append(_clean_ppr(st["cap_ppr"], rev, keep_next=False, center=st["cap_ppr"] is None))
        text = f"{st['prefix']} {f['number']}{st['sep']}{f['title']}"
        if f.get("source"):
            text += f" ({f['source']})"
        cr = _new_run(None, text)
        if st["cap_rpr"] is not None:
            cr.insert(0, copy.deepcopy(st["cap_rpr"]))
        _wrap(cap_p, [cr], rev)
        at = list(parent).index(anchor) + 1
        parent.insert(at, cap_p)
        parent.insert(at, pic_p)
        if not f.get("fixed"):
            ats = atoms(anchor)
            rt = raw_text(ats).rstrip()
            off = len(rt) - 1 if rt.endswith((".", ";", ":")) else len(rt)
            ref = f" ({st['ref']} {f['number']})"
            if not replace_span(anchor, off, off, ref, rev):
                result["warnings"].append(f"посилання «{ref.strip()}» не додано в абзац «{rt[:60]}»")
        result["inserted"].append({"anchor": f["anchor"], "number": f["number"], "title": f["title"],
                                   "kind": "photo" if f.get("photo") else "diagram", "source": f.get("source", "")})
    result["inserted"].sort(key=lambda x: [int(n) for n in _NUM.findall(x["number"])[0].replace("-", ".").split(".")])

    data["word/document.xml"] = _serialize(root, raw, found)
    if new_media:
        data["word/_rels/document.xml.rels"] = rels.encode("utf-8")
        data["[Content_Types].xml"] = ctypes.encode("utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    with zipfile.ZipFile(tmp, "w") as z:
        for i in infos:
            z.writestr(i, data[i.filename], compress_type=i.compress_type)
        for name, blob in new_media.items():
            z.writestr(name, blob, compress_type=zipfile.ZIP_DEFLATED)
    tmp.replace(out)
    return result


# ---------- check of the result / перевірка результату ----------

def _ours(el) -> bool:
    return el.get(_W + "author") == AUTHOR


def _view(root, accept: bool):
    """EN: a copy of the document with Illustrator's revisions accepted (or rejected); revisions by other people
    stay as they are. UA: копія з прийнятими (відхиленими) виправленнями Ілюстратора; чужі — як були."""
    root = copy.deepcopy(root)
    parent_of = {c: p for p in root.iter() for c in p}
    drop, unwrap = (_W + "del", _W + "ins") if accept else (_W + "ins", _W + "del")
    marked = [p for p in root.iter(_W + "p")
              if any(_ours(x) for x in p.findall(f"{_W}pPr/{_W}rPr/{_W}ins"))]
    for el in [e for e in root.iter() if e.tag in (drop, unwrap) and _ours(e) and parent_of.get(e) is not None
               and parent_of[e].tag != _W + "rPr"]:
        par = parent_of[el]
        if el not in list(par):
            continue
        i = list(par).index(el)
        par.remove(el)
        if el.tag == unwrap:
            for k, c in enumerate(list(el)):
                if not accept:
                    for t in c.iter(_W + "delText"):
                        t.tag = _W + "t"
                par.insert(i + k, c)
                parent_of[c] = par
    if not accept:
        for p in marked:
            par = parent_of.get(p)
            if par is not None and p in list(par):
                par.remove(p)
    for p in root.iter(_W + "p"):
        for rpr in p.findall(f"{_W}pPr/{_W}rPr"):
            for x in rpr.findall(_W + "ins"):
                if _ours(x):
                    rpr.remove(x)
    return root


def _doc_root(path: Path):
    with zipfile.ZipFile(path) as z:
        return ET.fromstring(z.read("word/document.xml")), _styles_of(z)


def _styles_of(z):
    return intake._styles(z)


def verify(src, out) -> dict:
    """EN: proof that nothing of the author's was lost: same package parts, same pictures, rejecting all
    revisions gives the original text, and after accepting them the captions are numbered evenly.
    UA: доказ, що нічого авторського не втрачено: ті самі частини файлу, ті самі рисунки, «Відхилити все» дає
    оригінальний текст, а після «Прийняти все» підписи пронумеровано рівно."""
    src, out = Path(src), Path(out)
    problems = []
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        names_b = set(b.namelist())
        changed = {"word/document.xml", "word/_rels/document.xml.rels", "[Content_Types].xml"}
        for n in a.namelist():
            if n not in names_b:
                problems.append(f"зникла частина файлу {n}")
            elif n not in changed and a.read(n) != b.read(n):
                problems.append(f"змінилась частина файлу {n}")
        rels_a = a.read("word/_rels/document.xml.rels").decode("utf-8") if "word/_rels/document.xml.rels" in \
            a.namelist() else ""
        rels_b = b.read("word/_rels/document.xml.rels").decode("utf-8") if rels_a else ""
        for rel in re.findall(r"<Relationship\b[^>]*/>", rels_a):
            if rel not in rels_b:
                problems.append("зник зв'язок " + rel[:80])
    ra, sa = _doc_root(src)
    rb, sb = _doc_root(out)
    orig = [x["text"] for x in intake.docx_blocks(ra.find(_W + "body"), sa)]
    rejected = [x["text"] for x in intake.docx_blocks(_view(rb, False).find(_W + "body"), sb)]
    if orig != rejected:
        diff = next((i for i, (x, y) in enumerate(zip(orig, rejected)) if x != y), min(len(orig), len(rejected)))
        problems.append(f"«Відхилити все» не дає оригінал (абзац {diff + 1})")
    acc = intake.docx_blocks(_view(rb, True).find(_W + "body"), sb)
    pics_a = sum(1 for x in intake.docx_blocks(ra.find(_W + "body"), sa) if x["picture"])
    pics_b = sum(1 for x in acc if x["picture"])
    blips_a = {e.get("{%s}embed" % R_NS) for e in ra.iter("{%s}blip" % EXTRA_NS["a"])}
    blips_b = {e.get("{%s}embed" % R_NS) for e in rb.iter("{%s}blip" % EXTRA_NS["a"])}
    if not blips_a <= blips_b:
        problems.append("зникли наявні картинки: " + ", ".join(sorted(blips_a - blips_b)))
    if pics_b < pics_a:
        problems.append(f"рисунків стало менше: {pics_a} → {pics_b}")
    groups: dict[str, list[int]] = {}
    numbers = set()
    for x in acc:
        if x["kind"] == "caption":
            m = intake.CAPTION_RE.match(x["text"])
            if m:
                num = m.group(2).replace("-", ".")
                numbers.add(num)
                g, _, s = num.rpartition(".")
                if s.isdigit():
                    groups.setdefault(g, []).append(int(s))
    uneven = {g: v for g, v in groups.items() if v != list(range(1, len(v) + 1))}
    dangling = sorted({n for x in acc if x["kind"] not in ("caption", "toc")
                       for m in REF_RE.finditer(x["text"]) for n in _NUM.findall(m.group(0))
                       if n.replace("-", ".") not in numbers})
    return {"ok": not problems, "problems": problems, "pictures_before": pics_a, "pictures_after": pics_b,
            "uneven_groups": uneven, "dangling_refs": dangling}
