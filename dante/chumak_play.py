"""
chumak_play.py — Chumak checks whether a project's Google Play package is ready ("що є / чого бракує").
chumak_play.py — Чумак перевіряє, чи готовий пакет Google Play проєкту («що є / чого бракує»).

EN: Asked by Mykola on 2026-12-29: "prepare every release additionally as for the Play Store, provided it is already
    ready" and "this preparation must be coordinated and controlled by Chumak". Chumak reads the folder
    ``play-store/`` of the project (template: docs/play-store-template/README.md) and reports, item by item, what is
    there and what is missing: the release AAB build config (signing only on the PC, no keys in the repository),
    the store listing in Ukrainian and English (title <= 30, short <= 80, full <= 4000 characters), graphics and
    screenshots, the privacy policy, the Data safety answers and the content rating answers.
    Honest: every "є" names the file it was found in; nothing is guessed; template placeholders ("ЗАПОВНИТИ") count as
    missing. No AI model, no network. Nothing is uploaded to Play Console — only Mykola uploads.
UA: Попросив Микола 29.12.2026: «кожен реліз готуй додатково як на плеймаркет за умови що воно вже готово» і «цю
    підготовку має координувати і контролювати Чумак». Чумак читає теку ``play-store/`` проєкту (шаблон:
    docs/play-store-template/README.md) і по пунктах каже, що є і чого бракує: конфіг збірки AAB (release, підпис
    лише на ПК, ключів у репозиторії немає), опис магазину українською й англійською (назва <= 30, короткий <= 80,
    повний <= 4000 знаків), графіка й скріншоти, політика конфіденційності, відповіді Data safety, віковий рейтинг.
    Чесно: кожне «є» називає файл, де його знайдено; нічого не вигадується; заготовки шаблону («ЗАПОВНИТИ») —
    це «бракує». Без моделей ШІ і без мережі. Нічого не завантажується в Play Console — завантажує лише Микола.

Run / запуск: python -m dante.chumak --play <project | path>   (or / або python -m dante.chumak_play <...>)
"""
from __future__ import annotations

import json
import re
import struct
import time
from pathlib import Path

from dante.paths import ROOT
from dante.voice import plural

D = ROOT
FOLDER = "play-store"
PLACEHOLDER = "ЗАПОВНИТИ"
LIMITS = {"title": 30, "short": 80, "full": 4000}      # EN/UA: Google Play listing limits / межі Google Play
LANGS = {"uk": ("uk", "uk-UA", "uk_UA"), "en": ("en", "en-US", "en_US", "en-GB")}
MIN_SCREENSHOTS = 2
SHOT_SIDE = (320, 3840)                                # EN/UA: min / max side, px / сторона, пікселі
IMAGE_EXT = (".png", ".jpg", ".jpeg")
# EN: what must never be in a repository / UA: чого ніколи не має бути в репозиторії
KEY_FILES = ("*.jks", "*.keystore", "*.p12", "*.pfx", "keystore.properties", "key.properties", "signing.properties")
SKIP_DIRS = {".git", "node_modules", "build", ".gradle", "__pycache__", ".idea", "venv", ".venv"}
_LITERAL_PASSWORD = re.compile(r"""(storePassword|keyPassword)\s*[=(]?\s*["'][^"'$]+["']""")
DATA_SAFETY_KEYS = ("collects_data", "shares_data", "data_types", "encrypted_in_transit", "deletion_request")
RATING_KEYS = ("category", "answers")

OK, MISSING, DRAFT, PROBLEM = "є", "бракує", "заготовка", "проблема"
MARK = {OK: "✅", MISSING: "❌", DRAFT: "📝", PROBLEM: "⚠️"}
_SIGNS = ("знак", "знаки", "знаків")


def _n(n: int) -> str:
    return f"{n} {plural(n, _SIGNS)}"


def project_dir(project: str = "", root: Path = D) -> Path | None:
    """EN: the project folder: an existing path, or root\\projects\\<name>, or DANTE itself. None if refused.
       UA: тека проєкту: наявний шлях, або root\\projects\\<назва>, або сам Данте. None — не прийнято."""
    project = (project or "").strip().strip('"')
    if not project or project.casefold() in ("dante", "данте"):
        return root
    p = Path(project)
    if p.is_absolute():
        return p if p.is_dir() else None
    if ".." in project or "/" in project or "\\" in project or ":" in project:
        return None
    return root / "projects" / project


def _rel(base: Path, f: Path) -> str:
    try:
        return f.relative_to(base).as_posix()
    except ValueError:
        return str(f)


def _text(f: Path) -> str:
    try:
        return f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _walk(base: Path):
    """EN: files of the project, without build/vcs folders. / UA: файли проєкту без тек збірки й git."""
    stack = [base]
    while stack:
        d = stack.pop()
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for e in entries:
            if e.is_dir():
                if e.name not in SKIP_DIRS:
                    stack.append(e)
            elif e.is_file():
                yield e


def image_size(f: Path) -> tuple[int, int] | None:
    """EN: (width, height) of a PNG or JPEG from its header; None if unreadable. Standard library only.
       UA: (ширина, висота) PNG чи JPEG із заголовка; None — не прочитано. Лише стандартна бібліотека."""
    try:
        with open(f, "rb") as h:
            head = h.read(26)
            if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                return struct.unpack(">II", head[16:24])
            if head[:2] != b"\xff\xd8":
                return None
            h.seek(2)
            while True:
                b = h.read(1)
                while b and b != b"\xff":
                    b = h.read(1)
                while b == b"\xff":
                    b = h.read(1)
                if not b:
                    return None
                marker = b[0]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    continue
                size = struct.unpack(">H", h.read(2))[0]
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    hgt, wid = struct.unpack(">xHH", h.read(5))
                    return wid, hgt
                h.seek(size - 2, 1)
    except (OSError, struct.error):
        return None


def _item(key: str, title: str, status: str, found: list[str] | None = None, notes: list[str] | None = None) -> dict:
    return {"key": key, "title": title, "status": status, "found": found or [], "notes": notes or []}


# ---------------------------------------------------------------- checks / перевірки
def check_build(base: Path, ps: Path) -> dict:
    """EN: a release AAB build described in play-store/ (bundleRelease / .aab). / UA: опис збірки AAB release."""
    hits = []
    for f in sorted(_walk(ps)) if ps.is_dir() else []:
        if f.suffix.lower() in (".md", ".txt", ".gradle", ".kts", ".ps1", ".bat", ".cmd", ".sh", ".json", ".toml",
                                ".yml", ".yaml", ".properties"):
            t = _text(f)
            low = t.lower()
            if ("bundlerelease" in low or ".aab" in low) and "release" in low:
                hits.append((f, PLACEHOLDER in t))
    title = "Конфіг збірки AAB (release)"
    if not hits:
        return _item("build", title, MISSING, notes=[f"у {FOLDER}/ немає файлу зі збіркою `bundleRelease` / `.aab`"])
    found = [_rel(base, f) for f, _ in hits]
    if all(draft for _, draft in hits):
        return _item("build", title, DRAFT, found, [f"файл ще містить «{PLACEHOLDER}»"])
    return _item("build", title, OK, found)


def check_signing(base: Path) -> dict:
    """EN: no keys and no literal key passwords anywhere in the repository. / UA: жодних ключів і паролів у репо."""
    bad, literal = [], []
    for f in _walk(base):
        if any(f.match(p) for p in KEY_FILES):
            bad.append(_rel(base, f))
        elif f.name.endswith((".gradle", ".gradle.kts")) and _LITERAL_PASSWORD.search(_text(f)):
            literal.append(_rel(base, f))
    title = "Підпис лише на ПК (ключів у репозиторії немає)"
    if bad or literal:
        notes = []
        if bad:
            notes.append("у репозиторії лежать файли ключа/паролів — прибрати з репозиторію й з історії git, "
                         "тримати лише на ПК")
        if literal:
            notes.append("у gradle-файлі пароль ключа записано прямо — брати зі змінних середовища на ПК")
        return _item("signing", title, PROBLEM, sorted(bad + literal), notes)
    return _item("signing", title, OK, notes=["файлів ключа й прямих паролів не знайдено"])


def _lang_dir(ps: Path, lang: str) -> Path | None:
    for name in LANGS[lang]:
        d = ps / "listing" / name
        if d.is_dir():
            return d
    return None


def check_listing(base: Path, ps: Path, lang: str) -> dict:
    """EN: title.txt, short.txt, full.txt of one language, within Play limits. / UA: опис однією мовою."""
    title = {"uk": "Опис магазину українською", "en": "Опис магазину англійською"}[lang]
    d = _lang_dir(ps, lang)
    if d is None:
        return _item(f"listing_{lang}", title, MISSING,
                     notes=[f"немає теки {FOLDER}/listing/{LANGS[lang][0]}/ (title.txt, short.txt, full.txt)"])
    found, notes, status = [], [], OK
    for part, limit in LIMITS.items():
        f = d / f"{part}.txt"
        if not f.is_file():
            notes.append(f"немає {part}.txt")
            status = MISSING if status != PROBLEM else status
            continue
        t = _text(f).strip()
        n = len(t)
        found.append(f"{_rel(base, f)} ({_n(n)})")
        if not t:
            notes.append(f"{part}.txt порожній")
            status = MISSING if status != PROBLEM else status
        elif PLACEHOLDER in t:
            notes.append(f"{part}.txt ще містить «{PLACEHOLDER}»")
            status = DRAFT if status == OK else status
        elif n > limit:
            notes.append(f"{part}.txt: {_n(n)}, а Google Play дозволяє до {limit}")
            status = PROBLEM
    return _item(f"listing_{lang}", title, status, found, notes)


def _images(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXT)


def check_screenshots(base: Path, ps: Path) -> dict:
    """EN: >= 2 phone screenshots, each side 320..3840 px, long side <= 2x short. / UA: скріншоти телефона."""
    shots = _images(ps / "screenshots" / "phone") or _images(ps / "screenshots")
    title = "Скріншоти (телефон)"
    if not shots:
        return _item("screenshots", title, MISSING,
                     notes=[f"немає PNG/JPEG у {FOLDER}/screenshots/phone/ (треба щонайменше {MIN_SCREENSHOTS})"])
    found, notes = [], []
    good = 0
    for f in shots:
        size = image_size(f)
        if not size:
            notes.append(f"{f.name}: не вдалося прочитати розмір")
            continue
        w, h = size
        found.append(f"{_rel(base, f)} ({w}×{h})")
        lo, hi = min(w, h), max(w, h)
        if lo < SHOT_SIDE[0] or hi > SHOT_SIDE[1] or hi > 2 * lo:
            notes.append(f"{f.name}: {w}×{h} — сторона має бути {SHOT_SIDE[0]}–{SHOT_SIDE[1]} px, довга не більше "
                         "ніж удвічі довша за коротку")
        else:
            good += 1
    if good < MIN_SCREENSHOTS:
        notes.append(f"придатних скріншотів {good}, треба щонайменше {MIN_SCREENSHOTS}")
        return _item("screenshots", title, PROBLEM if shots else MISSING, found, notes)
    return _item("screenshots", title, PROBLEM if notes else OK, found, notes)


def check_graphic(base: Path, ps: Path, key: str, title: str, names: tuple[str, ...], size: tuple[int, int]) -> dict:
    """EN: one image of an exact size (icon 512x512, feature graphic 1024x500). / UA: картинка точного розміру."""
    files = [ps / "graphics" / n for n in names if (ps / "graphics" / n).is_file()]
    if not files:
        return _item(key, title, MISSING, notes=[f"немає {FOLDER}/graphics/{names[0]} ({size[0]}×{size[1]})"])
    f = files[0]
    got = image_size(f)
    found = [f"{_rel(base, f)} ({got[0]}×{got[1]})" if got else _rel(base, f)]
    if got != size:
        return _item(key, title, PROBLEM, found, [f"розмір має бути {size[0]}×{size[1]}"])
    return _item(key, title, OK, found)


def check_privacy(base: Path, ps: Path) -> dict:
    """EN: the policy text and its public https address. The address is NOT opened (no network here).
       UA: текст політики і її публічна адреса https. Адреса НЕ відкривається (тут без мережі)."""
    title = "Політика конфіденційності"
    texts = [f for f in (ps / "privacy-policy.md", ps / "privacy-policy.html", ps / "privacy-policy.txt") if f.is_file()]
    url_f = ps / "privacy-policy-url.txt"
    found, notes, status = [], [], OK
    if texts:
        t = _text(texts[0]).strip()
        found.append(_rel(base, texts[0]))
        if not t:
            notes.append("текст політики порожній")
            status = MISSING
        elif PLACEHOLDER in t:
            notes.append(f"текст політики ще містить «{PLACEHOLDER}»")
            status = DRAFT
    else:
        notes.append(f"немає {FOLDER}/privacy-policy.md")
        status = MISSING
    url = _text(url_f).strip() if url_f.is_file() else ""
    if re.fullmatch(r"https://\S+", url):
        found.append(f"{_rel(base, url_f)}: {url}")
        notes.append("адресу не відкривав — перевір у браузері, що сторінка публічна")
    else:
        notes.append(f"немає публічної адреси https у {FOLDER}/privacy-policy-url.txt (Play вимагає посилання)")
        status = MISSING if status == OK else status
    return _item("privacy", title, status, found, notes)


def _json_answers(base: Path, ps: Path, key: str, title: str, name: str, keys: tuple[str, ...]) -> dict:
    f = ps / f"{name}.json"
    if not f.is_file():
        return _item(key, title, MISSING, notes=[f"немає {FOLDER}/{name}.json"])
    raw = _text(f)
    try:
        data = json.loads(raw)
    except ValueError as e:
        return _item(key, title, PROBLEM, [_rel(base, f)], [f"файл не читається як JSON: {e}"])
    if not isinstance(data, dict):
        return _item(key, title, PROBLEM, [_rel(base, f)], ["очікується об'єкт JSON {…}"])
    miss = [k for k in keys if k not in data or data[k] in ("", None)]
    if miss:
        return _item(key, title, MISSING, [_rel(base, f)], ["немає відповідей: " + ", ".join(miss)])
    if PLACEHOLDER in raw:
        return _item(key, title, DRAFT, [_rel(base, f)], [f"ще містить «{PLACEHOLDER}»"])
    shown = "; ".join(f"{k} = {json.dumps(data[k], ensure_ascii=False)[:80]}" for k in keys)
    return _item(key, title, OK, [_rel(base, f)], ["у файлі: " + shown])


def check(project: str = "", root: Path = D) -> dict:
    """EN: the whole check of one project. Reads files only; writes nothing. / UA: уся перевірка; лише читає."""
    base = project_dir(project, root)
    name = (project or "").strip() or "Данте"
    res = {"project": name, "day": time.strftime("%Y-%m-%d"), "folder": FOLDER, "items": [], "ready": False}
    if base is None:
        res["error"] = "назву проєкту не прийнято (лише назва теки в projects або повний шлях до наявної теки)"
        return res
    res["path"] = str(base)
    if not base.is_dir():
        res["error"] = f"теки проєкту немає: {base}"
        return res
    ps = base / FOLDER
    res["has_folder"] = ps.is_dir()
    items = [
        check_build(base, ps),
        check_signing(base),
        check_listing(base, ps, "uk"),
        check_listing(base, ps, "en"),
        check_screenshots(base, ps),
        check_graphic(base, ps, "icon", "Значок 512×512", ("icon.png",), (512, 512)),
        check_graphic(base, ps, "feature", "Головна картинка 1024×500", ("feature-graphic.png", "feature-graphic.jpg"),
                      (1024, 500)),
        check_privacy(base, ps),
        _json_answers(base, ps, "data_safety", "Відповіді Data safety", "data-safety", DATA_SAFETY_KEYS),
        _json_answers(base, ps, "rating", "Віковий рейтинг (анкета)", "content-rating", RATING_KEYS),
    ]
    res["items"] = items
    res["ready"] = all(i["status"] == OK for i in items)
    return res


def render(res: dict) -> str:
    """EN: the report in Ukrainian, only what was really found. / UA: звіт українською, лише знайдене."""
    lines = [f"# Чумак — готовність до Google Play: {res['project']} ({res['day']})", ""]
    if res.get("error"):
        lines += [f"Не перевірено: {res['error']}.", ""]
        return "\n".join(lines)
    items = res["items"]
    ok = [i for i in items if i["status"] == OK]
    rest = [i for i in items if i["status"] != OK]
    lines.append(f"Тека проєкту: `{res['path']}`")
    if not res.get("has_folder"):
        lines.append(f"Теки `{FOLDER}/` немає — візьми шаблон з `docs/play-store-template/` Данте.")
    lines += ["", f"**Підсумок: {'готово до завантаження ✅' if res['ready'] else 'ще не готово ❌'}** "
                  f"(готово {len(ok)} з {len(items)}).", ""]
    lines.append("## Що є")
    lines += [f"- {MARK[OK]} {i['title']}: " + ("; ".join(i["found"]) or "; ".join(i["notes"])) for i in ok] or ["- нічого"]
    lines += ["", "## Чого бракує або що виправити"]
    for i in rest:
        lines.append(f"- {MARK[i['status']]} {i['title']} ({i['status']}): " + "; ".join(i["notes"]))
        if i["found"]:
            lines.append(f"  - знайдено: {'; '.join(i['found'])}")
    if not rest:
        lines.append("- нічого")
    lines += ["", "Чумак лише прочитав файли: моделі ШІ не викликались, у мережу нічого не йшло, у Play Console нічого "
                  "не завантажено. Збірку AAB підписує й завантажує лише Микола на своєму ПК.", ""]
    return "\n".join(lines)


def _slug(name: str) -> str:
    s = re.sub(r"[^\w-]+", "-", Path(name).name if Path(name).is_absolute() else name, flags=re.U).strip("-")
    return s.lower() or "dante"


def report(project: str = "", root: Path = D) -> tuple[dict, str, Path]:
    """EN: check + write outbox\\chumak\\play-<project>.md/.json (Dante's own outbox, not the project's).
       UA: перевірити й записати outbox\\chumak\\play-<проєкт>.md/.json (у outbox Данте, не в проєкт)."""
    res = check(project, root)
    text = render(res)
    out = root / "outbox" / "chumak"
    out.mkdir(parents=True, exist_ok=True)
    slug = _slug(res["project"])
    (out / f"play-{slug}.md").write_text(text, encoding="utf-8")
    (out / f"play-{slug}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res, text, out / f"play-{slug}.md"


def main(argv=None) -> int:
    """EN: python -m dante.chumak_play <project|path>. Exit 0 = ready, 1 = not ready, 2 = not checked.
       UA: python -m dante.chumak_play <проєкт|шлях>. Код 0 — готово, 1 — не готово, 2 — не перевірено."""
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    res, text, path = report(argv[0] if argv else "", D)   # EN/UA: D read at call time / D читається під час виклику
    print(text)
    print(f"chumak play: report / звіт: {path}")
    if res.get("error"):
        return 2
    return 0 if res["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
