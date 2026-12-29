"""Illustrator, wagon 3 — Finder (Шукач): free photos from Wikimedia Commons with author and licence.

Ілюстратор, вагон 3 — Шукач: вільні фото з Wikimedia Commons з автором і ліцензією.

EN: only licences that allow reuse in a book with credit: CC0, public domain, CC BY, CC BY-SA. Never NC
    (non-commercial), ND (no derivatives), "fair use" or an unknown licence. A candidate without an author
    (other than CC0 / public domain) is dropped, because the credit line would be incomplete. A photo must also
    share a word with the request (title, description or categories), so an unrelated picture is not used.
    The network goes through an injected `fetch(url) -> bytes`, so tests run offline.
UA: лише ліцензії, що дозволяють використання в книзі з підписом: CC0, суспільне надбання, CC BY, CC BY-SA.
    Ніколи NC, ND, «fair use» чи невідома ліцензія. Без автора (крім CC0 і PD) кандидат відкидається.
    Фото має мати спільне слово із замовленням. Мережа — через переданий `fetch`, тож тести без інтернету.
"""
from __future__ import annotations

import html
import json
import re
import struct
import urllib.parse
import urllib.request

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "DANTE-Illustrator/1.0 (https://github.com/yuschenko-mehan/dante-public)"
MAX_BYTES = 8_000_000
_FREE = re.compile(r"^(?:cc0|cc[- ]zero|public domain|pd\b|pd-|no restrictions|cc[- ]by(?:[- ]sa)?(?:[- ]\d(?:\.\d)?)?"
                   r"(?:[- ]\w{2})?$|attribution(?:[- ]share ?alike)?$)", re.IGNORECASE)
_NOT_FREE = re.compile(r"\bnc\b|\bnd\b|non-?commercial|no ?deriv|fair use|copyrighted|all rights", re.IGNORECASE)
_STOP = {"і", "й", "та", "з", "із", "зі", "у", "в", "на", "до", "від", "для", "про", "по", "під", "над", "що",
         "the", "of", "and", "a", "an", "in", "on", "for", "with", "to", "основні", "частини", "схема"}


def license_ok(short_name: str) -> bool:
    s = (short_name or "").strip()
    return bool(s) and not _NOT_FREE.search(s) and bool(_FREE.match(s))


def _strip(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def default_fetch(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — EN: https only / UA: лише https
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("файл завеликий")
    return data


def search_url(query: str, limit: int = 12, width: int = 1200) -> str:
    q = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": "6",
         "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": str(limit), "prop": "imageinfo",
         "iiprop": "url|extmetadata|mime|size", "iiurlwidth": str(width), "iiextmetadatafilter":
         "LicenseShortName|Artist|ImageDescription|Categories|ObjectName|LicenseUrl|Credit"}
    return API + "?" + urllib.parse.urlencode(q)


def search_commons(query: str, fetch=None, limit: int = 12) -> list[dict]:
    """EN: free candidates for a query, best first / UA: вільні кандидати, найкращі перші."""
    fetch = fetch or default_fetch
    try:
        data = json.loads(fetch(search_url(query, limit)).decode("utf-8"))
    except Exception:  # noqa: BLE001 — EN: no network = no photo, not a crash / UA: без мережі — без фото
        return []
    pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    out = []
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = _strip((meta.get("LicenseShortName") or {}).get("value", ""))
        author = _strip((meta.get("Artist") or {}).get("value", ""))
        if info.get("mime") not in ("image/jpeg", "image/png") or not license_ok(lic):
            continue
        public = re.match(r"(?i)cc0|cc[- ]zero|public domain|pd", lic) is not None
        if not author and not public:
            continue
        url = info.get("thumburl") or info.get("url")
        if not url or not url.startswith("https://upload.wikimedia.org/"):
            continue
        out.append({"title": p.get("title", "").removeprefix("File:"), "url": url,
                    "page": info.get("descriptionurl", ""), "author": author or "невідомий автор",
                    "license": lic, "license_url": _strip((meta.get("LicenseUrl") or {}).get("value", "")),
                    "description": _strip((meta.get("ImageDescription") or {}).get("value", ""))[:400],
                    "categories": _strip((meta.get("Categories") or {}).get("value", ""))[:400]})
    return out


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[\wʼ’']{4,}", (text or "").lower()) if w not in _STOP}


def related(cand: dict, query: str) -> bool:
    """EN: does the photo share a word (4+ letters, a common stem) with the query?
    UA: чи має фото спільне слово (від 4 літер, спільна основа) із запитом?"""
    have = words(" ".join((cand.get("title", ""), cand.get("description", ""), cand.get("categories", ""))))
    for q in words(query):
        stem = q[:max(4, len(q) - 2)]
        if any(h.startswith(stem) for h in have):
            return True
    return False


def image_size(data: bytes) -> tuple[str, int, int] | None:
    """EN: ("png"|"jpeg", width, height) from the header, stdlib only / UA: формат і розмір із заголовка."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return "png", w, h
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return "jpeg", w, h
            i += 2 + seg
    return None


def credit(cand: dict) -> str:
    """EN: the credit line for the caption / UA: рядок джерела для підпису."""
    lic = cand["license"]
    return f"Фото: {cand['author']}, {lic}, Wikimedia Commons"


def find_photo(query: str, fetch=None, used: set | None = None) -> dict | None:
    """EN: the first free, related, downloadable photo: candidate + {"data", "format", "width", "height"}.
    UA: перше вільне, доречне фото, яке вдалося завантажити."""
    fetch = fetch or default_fetch
    used = used if used is not None else set()
    for cand in search_commons(query, fetch):
        if cand["page"] in used or not related(cand, query):
            continue
        try:
            data = fetch(cand["url"])
        except Exception:  # noqa: BLE001
            continue
        size = image_size(data)
        if not size or size[1] < 200 or size[2] < 150:
            continue
        used.add(cand["page"])
        return {**cand, "data": data, "format": size[0], "width": size[1], "height": size[2]}
    return None
