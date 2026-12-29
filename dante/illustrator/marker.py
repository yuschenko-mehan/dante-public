"""Illustrator, wagon 2 — Marker (Розмітник): which paragraphs need a figure, of what type, with which facts.

Ілюстратор, вагон 2 — Розмітник: яким абзацам потрібен рисунок, якого типу і з якими фактами.

EN: deterministic rules first (a figure mentioned in the text but missing, keywords, numbers with units).
    An optional council of AIs may only narrow the list or change a type, never invent places or facts:
    any odd answer leaves the list as it was (DANTE lessons of 14.12.2026).
UA: спершу точні правила (згадка рисунка, якого немає, ключові слова, числа з одиницями). Нарада ШІ може лише
    звузити список чи змінити тип, але не вигадати місць і фактів; незрозуміла відповідь нічого не змінює.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

TYPES = ("scheme", "section", "exploded_view", "graph", "photo_analog", "art")
SKIP_KINDS = {"caption", "heading", "h1", "table", "toc", "table_caption"}

# EN: first match wins, in this order / UA: перший збіг за порядком
KEYWORDS = [
    ("section", r"розріз|переріз|cross-section"),
    ("exploded_view", r"складається з|складаються з|основні частини|основних частин|consists of|main parts"),
    ("graph", r"залежн|залежить|залежать|графік|характеристик|\bversus\b|\bvs\b|як функці"),
    ("scheme", r"схем|schematic|diagram"),
    # EN: added 29.12, lower priority than the spec's list / UA: додано 29.12, слабші за список зі специфікації
    ("exploded_view", r"включає|включають|до складу|входять до|будов[аиуі]\b"),
    ("photo_analog", r"загальний вигляд|зовнішній вигляд|зовнішнього вигляду"),
]
_KW = [(t, re.compile(p, re.IGNORECASE)) for t, p in KEYWORDS]
MENTION_RE = re.compile(r"(?:\b[Рр]ис(?:\.|ун(?:ок|ка|ку|ки|ків|ками|ках)?\b)|\bFig\.|\bFigure\b)\s*"
                        r"((?:\d+(?:[.\-]\d+)*)(?:\s*(?:,|і|та|й|and|–|-|—)\s*\d+(?:[.\-]\d+)*)*)")
_NUM = re.compile(r"\d+(?:[.\-]\d+)*")

_N = r"\d+(?:[.,]\d+)?"
UNITS = sorted("""мм см дм м км мкм нм мм² см² м² мм³ см³ м³ кг г мг т Н кН МН Н·м кН·м Нм Па кПа МПа ГПа бар атм
°C °С К В кВ мВ А мА кА Вт кВт МВт Гц кГц МГц ГГц с мс мкс хв год об/хв хв⁻¹ л мл л/год л/хв м/с км/год
м/с² % Ом кОм МОм дБ Дж кДж кал ккал mm cm m km kg g N Nm N·m Pa kPa MPa bar V kV mA A W kW Hz kHz MHz rpm
s ms min h l""".split(), key=len, reverse=True)
FACT_RE = re.compile(rf"(?<![\w.,])({_N}(?:\s*[–-]\s*{_N})?(?:\s*±\s*{_N})?)\s?"
                     rf"({'|'.join(re.escape(u) for u in UNITS)})(?![\w²³])")
DESIG_RE = re.compile(r"(?<![\w])((?:[MМ]\d+(?:[xх×]\d+(?:[.,]\d+)?)?)|Ø\s?\d+(?:[.,]\d+)?)(?![\w])")


def extract_facts(text: str) -> list[dict]:
    """EN: numbers with units and designations, exactly as written / UA: числа з одиницями й позначення дослівно."""
    found = []
    for m in FACT_RE.finditer(text):
        found.append((m.start(), {"value": m.group(1), "unit": m.group(2)}))
    for m in DESIG_RE.finditer(text):
        found.append((m.start(), {"designation": m.group(1)}))
    out = []
    for _, f in sorted(found, key=lambda x: x[0]):
        if f not in out:
            out.append(f)
    return out


def mentions(text: str) -> list[str]:
    """EN: figure numbers mentioned in text ('рис. 7.1 і 7.2' -> ['7.1', '7.2']) / UA: згадані номери рисунків."""
    nums = []
    for m in MENTION_RE.finditer(text):
        part = m.group(1)
        rng = re.fullmatch(r"(\d+)\.(\d+)\s*[–—-]\s*(?:\1\.)?(\d+)", part.strip())
        if rng and int(rng.group(3)) - int(rng.group(2)) < 30:
            nums += [f"{rng.group(1)}.{k}" for k in range(int(rng.group(2)), int(rng.group(3)) + 1)]
            continue
        nums += _NUM.findall(part)
    return [n.replace("-", ".") for n in nums]


def _type_of(text: str) -> str | None:
    for t, rx in _KW:
        if rx.search(text):
            return t
    return None


def find_candidates(book: dict, max_per_chapter: int = 10) -> list[dict]:
    have = {str(f["number"]).replace("-", ".") for f in book.get("figures", []) if f.get("number")}
    anchored = {f["anchor"] for f in book.get("figures", []) if f.get("anchor")}
    cands, order = [], 0
    for ch in book["chapters"]:
        per = []
        for p in ch["paragraphs"]:
            order += 1
            if p["kind"] in SKIP_KINDS or p["id"] in anchored:
                continue
            text = p["text"]
            missing = [n for n in mentions(text) if n not in have]
            ktype = _type_of(text)
            facts = extract_facts(text)
            if missing:
                score, reason = 1.0, f"згадка рис. {', '.join(missing)} без рисунка"
                typ = ktype or "scheme"
            elif ktype:
                score = 0.8 if facts else 0.6
                typ = ktype
                reason = {"section": "опис розрізу", "exploded_view": "перелік основних частин або будова",
                          "graph": "залежність або характеристика", "scheme": "опис схеми",
                          "photo_analog": "опис загального вигляду"}[ktype]
            else:
                continue
            req = {"id": "", "anchor": p["id"], "type": typ, "reason": reason, "facts": facts,
                   "score": score, "status": "requested", "_order": order}
            if missing:
                req["missing"] = missing
            per.append(req)
        per.sort(key=lambda r: (-r["score"], r["_order"]))
        cands += per[:max_per_chapter]
    cands.sort(key=lambda r: (-r["score"], r["_order"]))
    for i, r in enumerate(cands, 1):
        r["id"] = f"req-{i}"
        del r["_order"]
    return cands


def _json_from(answer: str):
    m = re.search(r"```(?:json)?\s*(.*?)```", answer, re.S)
    raw = m.group(1) if m else answer
    start = raw.find("{")
    if start < 0:
        return None
    try:
        return json.loads(raw[start:raw.rfind("}") + 1])
    except ValueError:
        return None


def council_prompt(cands: list[dict]) -> str:
    slim = [{k: c[k] for k in ("id", "anchor", "type", "reason", "facts")} for c in cands]
    return ("Ти редактор навчальної книги. Ось місця, де програма пропонує рисунки. Залиш лише ті, де рисунок "
            "справді допоможе студенту, і за потреби зміни тип на один із: " + ", ".join(TYPES) + ". Не додавай "
            "нових місць. Відповідь лише JSON: {\"keep\": [{\"id\": \"req-1\", \"type\": \"scheme\"}]}\n"
            + json.dumps(slim, ensure_ascii=False))


def rank_with_council(cands: list[dict], ask=None) -> list[dict]:
    snapshot = copy.deepcopy(cands)
    if ask is None:
        return snapshot
    try:
        data = _json_from(ask(council_prompt(cands)))
    except Exception:  # noqa: BLE001 — EN: a silent model must not break the train / UA: мовчазна модель не ламає
        return snapshot
    if not isinstance(data, dict) or not isinstance(data.get("keep"), list):
        return snapshot
    by_id = {c["id"]: c for c in snapshot}
    out, seen = [], set()
    for k in data["keep"]:
        if not isinstance(k, dict) or k.get("id") not in by_id or k["id"] in seen:
            continue
        seen.add(k["id"])
        r = by_id[k["id"]]
        if k.get("type") in TYPES:
            r["type"] = k["type"]
        r["council"] = "kept"
        out.append(r)
    return out


def save_requests(reqs: list[dict], folder) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "requests.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in reqs), encoding="utf-8")
    return path


def load_requests(path) -> list[dict]:
    return [json.loads(ln) for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]


def score_against(reqs: list[dict], gold: dict) -> dict:
    if not reqs or not gold:
        return {"recall": 0.0, "precision": 0.0, "type_accuracy": 0.0}
    got = {r["anchor"]: r["type"] for r in reqs}
    hit = [a for a in got if a in gold]
    return {"recall": round(len(hit) / len(gold), 4), "precision": round(len(hit) / len(got), 4),
            "type_accuracy": round(sum(got[a] == gold[a] for a in hit) / len(hit), 4) if hit else 0.0}
