"""Illustrator, wagon 5 — Draftsman (Кресляр): a block diagram built only from the words of the paragraph.

Ілюстратор, вагон 5 — Кресляр: блок-схема лише зі слів самого абзацу.

EN: two honest shapes. A *flow* (boxes with arrows) only when the text itself gives the order (arrows "→",
    "послідовно", "потім"...). A *structure* (the whole on top, its parts below) for "складається з / включає /
    містить". Every label is a piece of the paragraph, copied as written: no model draws numbers or names.
    The result is native Word shapes (DrawingML group), so the author can edit any label in Word, and it prints
    crisp in black and white. Sections, graphs and photos are not drawn here.
UA: дві чесні форми: *послідовність* (блоки зі стрілками) лише коли порядок дає сам текст, і *склад* (ціле
    вгорі, частини внизу) для «складається з / включає / містить». Кожен напис — дослівний шматок абзацу.
    Результат — рідні фігури Word: автор може виправити будь-який напис у Word, друкується чітко.
"""
from __future__ import annotations

import re
from xml.sax.saxutils import escape

EMU = 914400  # EMU in one inch / EMU в дюймі
MAX_W = int(6.0 * EMU)
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "wpg": "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup",
    "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
}
_ARROW = re.compile(r"\s*(?:→|->|⟶|=>)\s*")
_ORDER_WORDS = re.compile(r"послідовно|потім|далі|після чого|по черзі|почергово|\bчерез\b", re.IGNORECASE)
_TRIGGER = re.compile(
    r"(?P<subj>[^.;:]*?)\s*(?:\(\s*[^)]*\)\s*)?(?P<verb>складається з|складаються з|включає(?: в себе)?|"
    r"включають|містить|утворюють|входять|(?:послідовно\s+)?(?:проходить|проходять|надходить|подається)"
    r"(?:\s+через)?)\s*(?:таких|такі|наступних|наступні|основних|основні|окремих|"
    r"головних|головні|\s)*(?:частин|частини|елементів|елементи|вузлів|вузли|деталей|деталі|систем|пристроїв)?"
    r"\s*:?\s*(?P<list>.+)", re.IGNORECASE)
_NUMBERING = re.compile(r"^\s*(?:\d{1,2}|[а-яa-z])[).]\s*")
_TAIL = re.compile(r"\s*\((?:див\.|рис\.|рисунок|см\.)[^)]*\)\s*", re.IGNORECASE)
_SCHEME_WORDS = re.compile(r"^(?:(?:принципова|структурна|загальна|функціональна|спрощена)\s+)?схема\s+",
                           re.IGNORECASE)
MIN_ITEMS, MAX_ITEMS, MAX_LABEL = 3, 10, 70
_PRONOUNS = {"він", "вона", "воно", "вони", "це", "цей", "ця", "ці", "який", "яка", "яке", "які", "що", "кожен",
             "кожна", "кожне", "його", "її", "їх", "така", "такий", "таке", "такі"}


def _sentence_end(text: str) -> int:
    """EN: end of the first sentence, ignoring dots inside numbers / UA: кінець речення (крапки в числах — ні)."""
    m = re.search(r"(?<!\d)\.(?!\d)|\.(?=\s|$)", text)
    return m.start() if m else len(text)


def _clean_item(s: str) -> str:
    s = _TAIL.sub(" ", s)
    s = _NUMBERING.sub("", s).strip(" .,;:–—-\u00a0")
    return re.sub(r"\s+", " ", s)


def _split_list(s: str) -> list[str]:
    parts = re.split(r"\s*;\s*", s) if ";" in s else re.split(r",\s*(?![^()]*\))", s)
    last = parts.pop() if parts else ""
    tail = re.split(r"\s+(?:і|та|й|а також)\s+", last)
    if len(tail) > 1 and parts:
        parts += [" ".join(tail[:-1]), tail[-1]] if len(tail) > 2 else tail
    else:
        parts.append(last)
    return [_clean_item(p) for p in parts if _clean_item(p)]


def nominative(item: str) -> str:
    """EN: after "включає / містить" a feminine phrase is in the accusative ("акумуляторну батарею"); turn its
    leading words back ("акумуляторна батарея"), stop at the first word that is not -у/-ю ("котушку запалювання" ->
    "котушка запалювання"). UA: знахідний -> називний лише для початкових слів на -у/-ю."""
    words = item.split(" ")
    for i, w in enumerate(words):
        low = w.lower()
        if len(low) > 3 and low.endswith("ю") and not low.endswith(("ою", "ію")):
            words[i] = w[:-1] + ("Я" if w[-1].isupper() else "я")
        elif len(low) > 3 and low.endswith("у") and not low.endswith(("ому", "ову", "єму")) and re.fullmatch(r"[а-яґєії'’ʼ-]+", low):
            words[i] = w[:-1] + ("А" if w[-1].isupper() else "а")
        else:
            break
    return " ".join(words)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def plan_diagram(text: str, typ: str = "scheme") -> dict | None:
    """EN: {"kind": "flow"|"structure", "root", "items", "title"} or None when the text gives no honest diagram.
    UA: план схеми або None, якщо текст не дає чесної схеми."""
    if typ not in ("scheme", "exploded_view"):
        return None
    text = _TAIL.sub(" ", text)
    if _ARROW.search(text):
        seg = _TAIL.sub(" ", text)
        raw = _ARROW.split(seg)
        first = raw[0].rsplit(":", 1)[-1]
        first = re.split(r"\b(?:від|з|із)\s+(?=\S+$)", first)[-1]
        raw[0] = first
        raw[-1] = raw[-1][:_sentence_end(raw[-1])]
        items = [_clean_item(x) for x in raw]
        kind, root = "flow", ""
    else:
        m = _TRIGGER.search(text)
        if not m:
            return None
        lst = m.group("list")
        between = text[m.end("verb"):m.start("list")]
        if m.group("verb").lower().startswith("склада") and ":" not in between:
            return None  # EN: "складається з корпусу..." is genitive / UA: родовий відмінок у блоках не пишемо
        lst = lst[:_sentence_end(lst)]
        items = _split_list(lst)
        if re.match(r"включа|містить", m.group("verb"), re.IGNORECASE):
            items = [nominative(i) for i in items]
        root = _clean_item(m.group("subj"))
        root = re.split(r"[,(]", root)[0].strip() if root else ""
        flow_verb = re.match(r"(?:послідовно\s+)?(?:прохо|надхо|пода)", m.group("verb"), re.IGNORECASE)
        kind = "flow" if flow_verb or _ORDER_WORDS.search(text[:m.start("list")]) else "structure"
    items = [i for i in items if i]
    if not (MIN_ITEMS <= len(items) <= MAX_ITEMS) or any(len(i) > MAX_LABEL for i in items):
        return None
    if kind == "flow":
        title = f"Схема: {items[0]} → … → {items[-1]}" if len(items) > 2 else "Схема: " + " → ".join(items)
        return {"kind": "flow", "root": "", "items": items, "title": title}
    if root and _SCHEME_WORDS.match(root):
        title = "Склад " + _SCHEME_WORDS.sub("", root)
        return {"kind": "structure", "root": _cap(title), "items": items, "title": _cap(title)}
    if not root or len(root) > MAX_LABEL or len(root.split()) > 6 or root.lower().split()[0] in _PRONOUNS:
        return None
    suffix = "основні частини" if m.group("verb").lower().startswith("склада") else "склад"
    return {"kind": "structure", "root": _cap(root), "items": items, "title": f"{_cap(root)}: {suffix}"}


# ---------- DrawingML ----------

def _lines_needed(text: str, width_emu: int) -> int:
    per_line = max(6, int(width_emu / EMU * 13))
    words, lines, cur = text.split(), 1, 0
    for w in words:
        if cur and cur + 1 + len(w) > per_line:
            lines, cur = lines + 1, len(w)
        else:
            cur += (1 if cur else 0) + len(w)
    return lines


def _box(sid: int, x, y, cx, cy, text: str) -> str:
    return (f'<wps:wsp><wps:cNvPr id="{sid}" name="Блок {sid}"/><wps:cNvSpPr/><wps:spPr><a:xfrm><a:off x="{x}" '
            f'y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:ln w="12700"><a:solidFill><a:srgbClr '
            'val="000000"/></a:solidFill></a:ln></wps:spPr><wps:txbx><w:txbxContent><w:p><w:pPr><w:spacing '
            'w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:left="0" w:right="0" '
            'w:firstLine="0"/><w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:color w:val="000000"/><w:sz '
            f'w:val="20"/><w:szCs w:val="20"/></w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
            '</w:txbxContent></wps:txbx><wps:bodyPr rot="0" vert="horz" wrap="square" lIns="45720" tIns="18288" '
            'rIns="45720" bIns="18288" anchor="ctr" anchorCtr="0"><a:noAutofit/></wps:bodyPr></wps:wsp>')


def _line(sid: int, x1, y1, x2, y2, arrow: bool) -> str:
    flip = ' flipH="1"' if x2 < x1 else ""
    flip += ' flipV="1"' if y2 < y1 else ""
    tail = '<a:tailEnd type="triangle" w="med" len="med"/>' if arrow else ""
    return (f'<wps:wsp><wps:cNvPr id="{sid}" name="Лінія {sid}"/><wps:cNvCnPr/><wps:spPr><a:xfrm{flip}><a:off '
            f'x="{min(x1, x2)}" y="{min(y1, y2)}"/><a:ext cx="{abs(x2 - x1)}" cy="{abs(y2 - y1)}"/></a:xfrm>'
            '<a:prstGeom prst="straightConnector1"><a:avLst/></a:prstGeom><a:ln w="12700"><a:solidFill><a:srgbClr '
            f'val="000000"/></a:solidFill>{tail}</a:ln></wps:spPr><wps:bodyPr/></wps:wsp>')


def layout(plan: dict) -> tuple[list[str], int, int]:
    """EN: shapes XML and the group size in EMU / UA: фігури і розмір групи в EMU."""
    shapes, sid = [], 1
    gap = int(0.28 * EMU)
    if plan["kind"] == "flow":
        gap = int(0.2 * EMU)
        bw = int(2.6 * EMU)
        x = (MAX_W - bw) // 2
        y = 0
        boxes = []
        for it in plan["items"]:
            bh = int((0.19 * _lines_needed(it, bw) + 0.1) * EMU)
            shapes.append(_box(sid, x, y, bw, bh, it)); sid += 1
            boxes.append((y, bh))
            y += bh + gap
        cxm = x + bw // 2
        for (y1, h1), (y2, _) in zip(boxes, boxes[1:]):
            shapes.append(_line(sid, cxm, y1 + h1, cxm, y2, True)); sid += 1
        return shapes, MAX_W, y - gap
    # structure / склад
    items = plan["items"]
    per_row = 4 if len(items) != 5 else 3
    rows = [items[i:i + per_row] for i in range(0, len(items), per_row)]
    col_gap = int(0.15 * EMU)
    bw = (MAX_W - col_gap * (per_row - 1)) // per_row
    rw = int(3.0 * EMU)
    rh = int((0.2 * _lines_needed(plan["root"], rw) + 0.16) * EMU)
    rx = (MAX_W - rw) // 2
    shapes.append(_box(sid, rx, 0, rw, rh, plan["root"])); sid += 1
    trunk_x = MAX_W // 2
    y = rh + gap * 2
    bus_ys = []
    for row in rows:
        bh = int((0.2 * max(_lines_needed(t, bw) for t in row) + 0.14) * EMU)
        width = len(row) * bw + (len(row) - 1) * col_gap
        x0 = (MAX_W - width) // 2
        bus_y = y - gap
        bus_ys.append(bus_y)
        centers = []
        for k, t in enumerate(row):
            bx = x0 + k * (bw + col_gap)
            shapes.append(_box(sid, bx, y, bw, bh, t)); sid += 1
            centers.append(bx + bw // 2)
        lo, hi = min(centers + [trunk_x]), max(centers + [trunk_x])
        shapes.append(_line(sid, lo, bus_y, hi, bus_y, False)); sid += 1
        for c in centers:
            shapes.append(_line(sid, c, bus_y, c, y, True)); sid += 1
        y += bh + gap * 2
    shapes.insert(1, _line(sid, trunk_x, rh, trunk_x, bus_ys[-1], False))
    return shapes, MAX_W, y - gap * 2


def diagram_run(plan: dict, doc_pr_id: int, alt: str) -> str:
    """EN: a <w:r> with the diagram as an inline Word drawing group (inside mc:AlternateContent, as Word writes it).
    UA: <w:r> зі схемою — вбудована група фігур Word."""
    shapes, cx, cy = layout(plan)
    return (f'<w:r xmlns:w="{NS["w"]}" xmlns:mc="{NS["mc"]}"><mc:AlternateContent><mc:Choice Requires="wpg">'
            f'<w:drawing><wp:inline xmlns:wp="{NS["wp"]}" distT="0" distB="0" distL="0" distR="0"><wp:extent '
            f'cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="{doc_pr_id}" '
            f'name="Данте-Ілюстратор {doc_pr_id}" descr="{escape(alt, {chr(34): "&quot;"})}"/><wp:cNvGraphicFramePr/>'
            f'<a:graphic xmlns:a="{NS["a"]}"><a:graphicData uri="{NS["wpg"]}"><wpg:wgp xmlns:wpg="{NS["wpg"]}" '
            f'xmlns:wps="{NS["wps"]}"><wpg:cNvGrpSpPr/><wpg:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" '
            f'cy="{cy}"/><a:chOff x="0" y="0"/><a:chExt cx="{cx}" cy="{cy}"/></a:xfrm></wpg:grpSpPr>'
            f'{"".join(shapes)}</wpg:wgp></a:graphicData></a:graphic></wp:inline></w:drawing></mc:Choice>'
            f'</mc:AlternateContent></w:r>')
