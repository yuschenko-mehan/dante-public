"""Illustrator (Ілюстратор) — the whole route: a Word book in, a copy with new figures and a report out.

Ілюстратор — увесь маршрут: на вході Word-книга, на виході копія з новими рисунками і звіт.

EN: wagons: Intake -> Marker (+ optional local council) -> Draftsman (diagrams from the text) and Finder (free
    photos, only with --photos and internet) -> Layout (tracked changes in a copy) -> check -> report.md.
    The original is never written. Every new figure, caption, reference and changed number is a Word revision
    by "Данте-Ілюстратор": open the copy, Review -> go through changes, accept or reject one by one.
UA: вагони: Приймальник -> Розмітник (+ необов'язкова локальна Нарада) -> Кресляр (схеми з тексту) і Шукач (вільні
    фото, лише з --photos та інтернетом) -> Верстальник (виправлення в копії) -> перевірка -> звіт report.md.
    Оригінал ніколи не перезаписується; усе нове — виправлення Word, які автор приймає чи відхиляє.

Use / запуск:
    python -m dante.illustrator run "V4_Ілюстратор.docx"                # схеми з тексту, без інтернету
    python -m dante.illustrator run "V4_Ілюстратор.docx" --photos       # + вільні фото з Wikimedia Commons
    python -m dante.illustrator run книга.docx --ollama qwen3.5:4b      # + локальна Нарада і запити для фото
    python -m dante.illustrator plan книга.docx                         # лише список місць, без змін
Result / результат: <root>/outbox/illustrator/<назва>/<назва>_Ілюстратор.docx, report.md, requests.jsonl, book.json
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

from dante.illustrator import draw, intake, layout, marker, photos

ASK_SYSTEM = ("Ти помічник редактора навчальних текстів. Відповідай коротко, рівно в потрібному форматі, "
              "без пояснень.")
_VERB = re.compile(r"\s(?:є|має|мають|складається|складаються|включає|містить|подає|служить|служать|призначен\w*|"
                   r"працює|виконує|виконують|здійснюється|показано|показаний|використовують|встановлюють|"
                   r"називають|забезпечує|забезпечують|відбувається|розташован\w*|передає|перетворює|становить|становлять|"
                   r"сягає|дорівнює|регулюється|залежить|змінюється|визначається|виготовляють|відливають)\b")


def subject(text: str, limit: int = 7) -> str:
    """EN: the words before the first verb, or the first words / UA: слова до першого дієслова або перші слова."""
    first = re.split(r"(?<!\d)[.;:](?!\d)", text, maxsplit=1)[0]
    m = _VERB.search(" " + first)
    head = first[:m.start() - 1] if m and m.start() > 3 else first
    words = re.sub(r"\([^)]*\)", "", head).split()
    head = " ".join(words[:limit]).strip(" ,–—-")
    return head[:1].upper() + head[1:]


def english_query(text: str, ask) -> str | None:
    if ask is None:
        return None
    try:
        ans = ask(f"Дай 2-4 англійські слова для пошуку фото на Wikimedia Commons, яке ілюструє цей абзац. "
                  f"Лише слова, без лапок.\nАбзац: {text[:600]}")
    except Exception:  # noqa: BLE001
        return None
    ans = (ans or "").strip().strip('"\'.').splitlines()[0] if ans and ans.strip() else ""
    return ans if re.fullmatch(r"[A-Za-z][A-Za-z \-]{2,60}", ans or "") and len(ans.split()) <= 6 else None


def plan_figures(book: dict, reqs: list[dict], use_photos: bool, fetch=None, ask=None) -> tuple[list, list]:
    """EN: what to draw or find for each request; the rest is reported, not guessed.
    UA: що намалювати чи знайти для кожного замовлення; решту — у звіт, без вигадок."""
    text = {p["id"]: p["text"] for p in intake.paragraphs(book)}
    figures, skipped, used = [], [], set()
    for r in reqs:
        t = text[r["anchor"]]
        fixed = (r.get("missing") or [None])[0]
        plan = draw.plan_diagram(t, r["type"]) or (draw.plan_diagram(t, "scheme") if fixed else None)
        if plan:
            figures.append({"anchor": r["anchor"], "fixed": fixed, "title": plan["title"], "plan": plan,
                            "alt": "Схема з тексту: " + ", ".join(plan["items"]), "req": r["id"]})
            continue
        if r["type"] == "graph":
            skipped.append({"anchor": r["anchor"], "reason": "графік потребує точних даних, яких у тексті немає: "
                                                             "намалюйте за своїми даними"})
            continue
        if fixed and r["type"] == "scheme":
            skipped.append({"anchor": r["anchor"], "reason": f"рис. {fixed}: схему з цього тексту чесно не "
                                                             "побудувати, а фото схеми не підходить"})
            continue
        if not use_photos:
            skipped.append({"anchor": r["anchor"], "reason": "сюди пасує фото: запустіть з --photos (потрібен "
                                                             "інтернет)"})
            continue
        title = subject(t)
        query = english_query(t, ask) or title
        ph = photos.find_photo(query, fetch=fetch, used=used)
        if not ph:
            skipped.append({"anchor": r["anchor"], "reason": f"не знайдено вільного доречного фото (запит «{query}»)"})
            continue
        figures.append({"anchor": r["anchor"], "fixed": fixed, "title": title, "photo": ph,
                        "source": "фото: " + photos.credit(ph).removeprefix("Фото: "),
                        "alt": f"{title}. {photos.credit(ph)}", "req": r["id"], "page": ph["page"]})
    return figures, skipped


def limit(figures: list, per_chapter: int, total: int) -> tuple[list, list]:
    """EN: figures the text mentions go first, then by the Marker's order; at most per_chapter and total.
    UA: спершу рисунки, які згадує текст, далі за порядком Розмітника; не більше на розділ і загалом."""
    ranked = sorted(enumerate(figures), key=lambda x: (not x[1].get("fixed"), x[0]))
    keep, over, per = [], [], {}
    for _, f in ranked:
        ch = f["anchor"].split(".")[0]
        if f.get("fixed") or (per.get(ch, 0) < per_chapter and len(keep) < total):
            keep.append(f)
            per[ch] = per.get(ch, 0) + 1
        else:
            over.append({"anchor": f["anchor"], "reason": f"ліміт рисунків (на розділ {per_chapter}, на книгу {total})"})
    keep.sort(key=lambda f: figures.index(f))
    return keep, over


def out_path(folder: Path, src: Path) -> Path:
    stem = src.stem if src.stem.endswith("_Ілюстратор") else src.stem + "_Ілюстратор"
    p = folder / f"{stem}.docx"
    k = 2
    while p.exists():
        p = folder / f"{stem}-{k}.docx"
        k += 1
    return p


def report_md(src: Path, out: Path | None, res: dict, skipped: list, check: dict | None, figures: list,
              reqs: list) -> str:
    pages = {f["anchor"]: f.get("page", "") for f in figures}
    where = {f["anchor"]: f.get("where", f["anchor"]) for f in figures}
    lines = [f"# Ілюстратор: {src.name}", "", f"Дата: {datetime.now():%d.%m.%Y %H:%M}",
             f"Розмітник знайшов місць: {len(reqs)}, вставлено рисунків: {len(res.get('inserted', []))}, "
             f"пропущено: {len(skipped) + len(res.get('skipped', []))}.", ""]
    if out:
        lines += [f"Копія з рисунками: `{out.name}` (оригінал не змінено).",
                  "Усе нове — виправлення Word від «Данте-Ілюстратор». У Word: Рецензування → Далі → Прийняти або "
                  "Відхилити; «Відхилити все» повертає оригінальний текст.", ""]
    st = res.get("style") or {}
    if st:
        lines += [f"Підписи: «{st['prefix']} N{st['sep']}Назва»" + (" (як у документі)" if st["from_document"]
                                                                    else " (ДСТУ 3008)"), ""]
    if res.get("inserted"):
        lines += ["## Вставлено", "", "| Рисунок | Де | Що | Джерело |", "|---|---|---|---|"]
        for f in res["inserted"]:
            src_txt = f["source"] or "побудовано з тексту абзацу"
            if pages.get(f["anchor"]):
                src_txt += f" — {pages[f['anchor']]}"
            lines.append(f"| {f['number']} | {where.get(f['anchor'], f['anchor'])} | {f['title']} | {src_txt} |")
        lines.append("")
    if res.get("renumbered"):
        lines += ["## Змінені номери (у підписах і в посиланнях у тексті)", ""]
        lines += [f"- {a} → {b}" for a, b in res["renumbered"].items()] + [""]
    all_skipped = skipped + res.get("skipped", [])
    if all_skipped:
        shown = all_skipped[:80]
        lines += ["## Без рисунка (і чому)", ""] + [f"- {s.get('where', s['anchor'])}: {s['reason']}"
                                                    for s in shown]
        if len(all_skipped) > len(shown):
            lines.append(f"- … і ще {len(all_skipped) - len(shown)} (повний список місць — requests.jsonl)")
        lines.append("")
    if res.get("warnings"):
        lines += ["## Попередження", ""] + [f"- {w}" for w in res["warnings"]] + [""]
    if check:
        lines += ["## Перевірка", "",
                  f"- Рисунків до: {check['pictures_before']}, після: {check['pictures_after']}.",
                  "- Наявні рисунки й частини файлу: " + ("цілі." if check["ok"] else "ПРОБЛЕМА: "
                                                           + "; ".join(check["problems"])),
                  "- Нумерація підписів після прийняття: " + ("рівна." if not check["uneven_groups"] else
                                                               "нерівна в розділах " + ", ".join(
                                                                   check["uneven_groups"]) + " (так було й до того?)"),
                  "- Посилання на рисунки, яких немає: " + (", ".join(check["dangling_refs"]) or "немає") + "."]
    return "\n".join(lines) + "\n"


def run(src, out_dir=None, use_photos: bool = False, fetch=None, ask=None, max_per_chapter: int = 3,
        max_total: int = 40, min_score: float = 0.6, track: bool = True, dry: bool = False,
        renumber: bool = True) -> dict:
    src = Path(src)
    if src.suffix.lower() != ".docx" and not dry:
        raise ValueError("вставляти рисунки вмію поки лише в DOCX; для інших форматів — plan")
    folder = Path(out_dir) if out_dir else intake_root() / "outbox" / "illustrator" / src.stem
    folder.mkdir(parents=True, exist_ok=True)
    book = intake.load_book(src)
    intake.save_book(book, folder)
    # EN: look wider than the limit, then keep what can really be drawn or found
    # UA: шукати ширше за ліміт, а лишати те, що справді можна намалювати чи знайти
    reqs = marker.find_candidates(book, max_per_chapter=max(10, max_per_chapter * 4))
    reqs = marker.rank_with_council(reqs, ask=ask)
    reqs = [r for r in reqs if r["score"] >= min_score]
    marker.save_requests(reqs, folder)
    figures, skipped = plan_figures(book, reqs, use_photos and not dry, fetch=fetch, ask=ask)
    figures, over = limit(figures, max_per_chapter, max_total)
    skipped += over
    text = {p["id"]: p["text"] for p in intake.paragraphs(book)}
    for x in figures + skipped:
        words = text.get(x["anchor"], "").split()
        x["where"] = f"{x['anchor']} «{' '.join(words[:6])}{'…' if len(words) > 6 else ''}»"
    out, res, check = None, {}, None
    if not dry and figures:
        out = out_path(folder, src)
        res = layout.insert_figures(src, out, book, figures, track=track, renumber=renumber)
        check = layout.verify(src, out)
    elif not dry:
        res = {"inserted": [], "skipped": [], "renumbered": {}, "warnings": [], "style": {}}
    report = folder / "report.md"
    report.write_text(report_md(src, out, res, skipped, check, figures, reqs), encoding="utf-8")
    (folder / "figures.json").write_text(json.dumps(
        [{k: v for k, v in f.items() if k not in ("photo",)} for f in figures], ensure_ascii=False, indent=1),
        encoding="utf-8")
    return {"out": out, "report": report, "requests": len(reqs), "figures": figures, "skipped": skipped,
            "result": res, "check": check}


def intake_root() -> Path:
    from dante.library import find_root
    return find_root()


def _ollama_ask(model: str):
    from dante.uk_editor import local_llm
    llm = local_llm(model, timeout_s=300)
    return lambda prompt: getattr(llm.complete(ASK_SYSTEM, prompt), "content", "") or ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dante.illustrator", description="Ілюстратор / Illustrator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "plan"):
        p = sub.add_parser(name)
        p.add_argument("book", help="DOCX (run) або DOCX/EPUB/MD/TXT (plan)")
        p.add_argument("--out", help="тека результату (типово <root>/outbox/illustrator/<назва>)")
        p.add_argument("--photos", action="store_true", help="шукати вільні фото у Wikimedia Commons")
        p.add_argument("--ollama", help="локальна модель для Наради й запитів фото, напр. qwen3.5:4b")
        p.add_argument("--max-per-chapter", type=int, default=3)
        p.add_argument("--max", type=int, default=40, help="не більше рисунків на книгу")
        p.add_argument("--min-score", type=float, default=0.6)
        p.add_argument("--no-track", action="store_true", help="вставити без режиму виправлень (не радимо)")
        p.add_argument("--no-renumber", action="store_true", help="не зсувати номери наявних рисунків")
    a = ap.parse_args(argv)
    ask = _ollama_ask(a.ollama) if a.ollama else None
    r = run(a.book, a.out, use_photos=a.photos, ask=ask, max_per_chapter=a.max_per_chapter, max_total=a.max,
            min_score=a.min_score, track=not a.no_track, dry=a.cmd == "plan", renumber=not a.no_renumber)
    ins = len(r["result"].get("inserted", []))
    print(f"Ілюстратор: місць {r['requests']}, вставлено {ins}, пропущено "
          f"{len(r['skipped']) + len(r['result'].get('skipped', []))}")
    if r["out"]:
        print(f"Копія: {r['out']}")
    if r["check"] and not r["check"]["ok"]:
        print("УВАГА: перевірка знайшла проблему — див. звіт")
    print(f"Звіт: {r['report']}")
    return 0 if not r["check"] or r["check"]["ok"] else 2
