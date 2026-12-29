"""docs_check.py — the Documentarian (Документаліст) of DANTE: checks that README files and instructions still
match the code, and writes a short report of what has drifted.

docs_check.py — Документаліст Данте: перевіряє, чи README та інструкції ще відповідають коду, і пише короткий
звіт про розбіжності.

EN: No model is needed: the checks are plain facts that can be proven from the files.
    1. a file or script named in the docs (dante/x.py, run.bat, tools/y.ps1) does not exist;
    2. a command "dante <cmd>" / "python -m dante <cmd>" is not a subcommand in dante/cli.py;
    3. an environment variable named in the docs (XXX_API_KEY, DANTE_*) is never read by the code;
    4. a role module in dante/ (Critic, Master, Librarian...) is not mentioned in any doc;
    5. a "python -m dante.<module>" names a module that does not exist.
    It never edits the docs: it writes outbox/docs-check.md, and a fix goes through the Railway and the Critic.
UA: Модель не потрібна: перевірки — прості факти, які видно з файлів. Документи не правиться: пише
    outbox/docs-check.md, а виправлення йде через Залізницю й Критика.

Use / як запустити:  python -m dante.docs_check [--repo C:\\DANTE\\dante] [--docs README.md docs ...]
"""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass, field
from pathlib import Path

from dante.library import REPO, find_root

FILE_RE = re.compile(r"(?<![\w/\\.-])((?:[\w.-]+[/\\])*[\w.-]+\.(?:py|bat|cmd|ps1|toml|json))(?![\w])")
CMD_RE = re.compile(r"(?:python\s+-m\s+dante|(?<![\w./\\-])dante(?:\.bat)?)\s+([a-z][a-z-]{1,20})\b")
MODULE_RE = re.compile(r"python\s+-m\s+dante\.([a-z_][a-z0-9_]*)")
ENV_RE = re.compile(r"\b([A-Z][A-Z0-9]*_(?:API_KEY|TOKEN|KEY)|DANTE_[A-Z0-9_]{2,})\b")
SUBPARSER_RE = re.compile(r"add_parser\(\s*[\"']([a-z][a-z-]*)[\"']")
# words after "dante" that are prose, not commands / слова після «dante», що є текстом, а не командою
RUNTIME_DIRS = {"outbox", "inbox", "train", "master", "evidence", "daily", "projects", "audit", "library", "mentor",
                "_archive", "_wt"}
# EN: roles worth a line in the docs: module -> names a doc may use. UA: ролі, які варто описати.
ROLE_NAMES = {
    "illustrator": ("illustrator", "ілюстратор"),
    "critic": ("critic", "критик"), "master": ("master", "майстер"), "testers": ("testers", "тестувальник"),
    "railway": ("railway", "залізниц"), "planner": ("planner", "architect", "архітектор", "планувальник"),
    "kermanych": ("kermanych", "керманич"), "commandant": ("commandant", "комендант"),
    "publicist": ("publicist", "публіцист"), "chumak": ("chumak", "чумак"), "kharakternyk": ("kharakternyk", "характерник"),
    "pisar_bridge": ("pisar", "писар"), "vision": ("vision", "зір"), "fleet": ("fleet", "лікар парку"),
    "autofix": ("autofix", "самолікування"), "council": ("council", "нарада"), "lessons": ("lessons", "урок"),
    "watchdog": ("watchdog", "сторож"), "model_watch": ("model watch", "model_watch", "моніторинг моделей"),
    "library": ("librarian", "бібліотекар"), "mentor": ("mentor", "наставник"),
    "docs_check": ("documentarian", "документаліст"), "uk_editor": ("language editor", "мовний редактор"),
}
PROSE = {"is", "and", "the", "a", "to", "on", "in", "for", "with", "can", "will", "does", "has", "was", "of",
         "public", "evidence", "root", "folder", "package", "repo", "repository", "agent", "itself", "now", "as",
         "uses", "runs", "works", "writes", "reads", "keeps", "gets", "builds", "checks", "sees", "be", "at", "from"}


@dataclass
class Report:
    missing_files: list[tuple[str, str]] = field(default_factory=list)     # (doc, name)
    unknown_commands: list[tuple[str, str]] = field(default_factory=list)
    unknown_modules: list[tuple[str, str]] = field(default_factory=list)
    unused_env: list[tuple[str, str]] = field(default_factory=list)
    undocumented: list[str] = field(default_factory=list)
    docs_read: list[str] = field(default_factory=list)

    @property
    def problems(self) -> int:
        return (len(self.missing_files) + len(self.unknown_commands) + len(self.unknown_modules)
                + len(self.unused_env))

    def markdown(self) -> str:
        out = ["# Документаліст: звірка документів з кодом", "",
               f"Прочитано документів: {len(self.docs_read)}. Розбіжностей: {self.problems}. "
               f"Ролей без опису: {len(self.undocumented)}.", ""]

        def block(title, rows, fmt):
            if rows:
                out.append(f"## {title}")
                out.extend(fmt(r) for r in rows)
                out.append("")
        block("Файли, яких немає", self.missing_files, lambda r: f"- `{r[1]}` у {r[0]}")
        block("Команди, яких немає в cli.py", self.unknown_commands, lambda r: f"- `dante {r[1]}` у {r[0]}")
        block("Модулі для python -m, яких немає", self.unknown_modules, lambda r: f"- `dante.{r[1]}` у {r[0]}")
        block("Змінні середовища, яких код не читає", self.unused_env, lambda r: f"- `{r[1]}` у {r[0]}")
        block("Ролі без жодної згадки в документах", self.undocumented, lambda r: f"- `dante/{r}.py`")
        if not self.problems and not self.undocumented:
            out.append("Усе збігається.")
        out.append("Документи не змінено. Виправлення — задачею для Залізниці з перевіркою Критика.")
        return "\n".join(out) + "\n"


def default_docs(repo: Path) -> list[Path]:
    out = [repo / n for n in ("README.md", "README.uk.md", "AI-CONTROL.md") if (repo / n).is_file()]
    if (repo / "docs").is_dir():
        out += sorted((repo / "docs").glob("*.md"))
    return out


def _code_text(repo: Path) -> str:
    parts = []
    for p in sorted((repo / "dante").rglob("*.py")):
        parts.append(p.read_text(encoding="utf-8", errors="replace"))
    for pat in ("*.py", "*.ps1", "*.bat", "*.cmd"):
        for p in sorted(repo.glob(pat)):
            parts.append(p.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(parts)


def _exists(repo: Path, root: Path, name: str) -> bool:
    name = name.replace("\\", "/")
    if name.lower().startswith(("c:/dante/", "e:/dante/")):
        name = name.split("/", 2)[2]
    cands = [repo / name, root / name, repo / "dante" / name, repo / "tools" / name, repo / "tests" / name]
    if any(c.exists() for c in cands):
        return True
    base = Path(name).name
    return any(True for _ in repo.rglob(base)) if "/" not in name else False


def check(repo: Path | None = None, docs: list[Path] | None = None, root: Path | None = None) -> Report:
    repo = Path(repo) if repo else REPO
    root = Path(root) if root else find_root(repo)
    docs = list(docs) if docs else default_docs(repo)
    rep = Report()
    cli = (repo / "dante" / "cli.py")
    commands = set(SUBPARSER_RE.findall(cli.read_text(encoding="utf-8", errors="replace"))) if cli.is_file() else set()
    code = _code_text(repo)
    modules = {p.stem for p in (repo / "dante").glob("*.py") if p.stem != "__init__"}
    # EN: packages too (dante/illustrator/) / UA: і пакети (dante/illustrator/)
    modules |= {p.parent.name for p in (repo / "dante").glob("*/__init__.py")}
    all_docs_text = ""
    seen = set()
    for d in docs:
        d = Path(d)
        if not d.is_file():
            continue
        text = d.read_text(encoding="utf-8", errors="replace")
        all_docs_text += "\n" + text
        name = d.name if d.parent == repo else f"{d.parent.name}/{d.name}"
        rep.docs_read.append(name)
        for m in FILE_RE.finditer(text):
            f = m.group(1)
            first = f.replace("\\", "/").split("/")[0].lower()
            if (f.startswith(("http", "www.")) or f in ("dante.toml", "keys.txt", "models.json") or "*" in f
                    or first in RUNTIME_DIRS or "my_" in f.lower() or "example" in f.lower()):
                continue
            key = ("f", name, f)
            if key not in seen and not _exists(repo, root, f):
                seen.add(key)
                rep.missing_files.append((name, f))
        for m in CMD_RE.finditer(text):
            c = m.group(1)
            if c in PROSE or c in commands:
                continue
            key = ("c", name, c)
            if key not in seen and commands:
                seen.add(key)
                rep.unknown_commands.append((name, c))
        for m in MODULE_RE.finditer(text):
            mod = m.group(1)
            key = ("m", name, mod)
            if mod not in modules and key not in seen:
                seen.add(key)
                rep.unknown_modules.append((name, mod))
        for m in ENV_RE.finditer(text):
            v = m.group(1)
            key = ("e", name, v)
            if v not in code and key not in seen:
                seen.add(key)
                rep.unused_env.append((name, v))
    low = all_docs_text.lower()
    rep.undocumented = sorted(m for m, names in ROLE_NAMES.items()
                              if m in modules and m.lower() not in low and not any(n in low for n in names))
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dante.docs_check", description="Документаліст / Documentarian")
    ap.add_argument("--repo", help="repository folder (default: this one)")
    ap.add_argument("--docs", nargs="*", help="docs to check (default: README*, AI-CONTROL.md, docs/*.md)")
    ap.add_argument("--out", help="report file (default <root>/outbox/docs-check.md)")
    args = ap.parse_args(argv)
    repo = Path(args.repo) if args.repo else REPO
    rep = check(repo, [Path(d) for d in args.docs] if args.docs else None)
    out = Path(args.out) if args.out else find_root(repo) / "outbox" / "docs-check.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rep.markdown(), encoding="utf-8")
    print(f"Документаліст: документів {len(rep.docs_read)}, розбіжностей {rep.problems}, "
          f"ролей без опису {len(rep.undocumented)} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
