"""library.py — the Librarian of DANTE: search over DANTE's own memory (lessons, Master's tickets,
reports, docs and code) so every role gets the few pieces that matter for its task.

library.py — Бібліотекар Данте: пошук по власній пам'яті Данте (уроки, квитки Майстра, звіти,
документи й код), щоб кожна роль отримувала кілька справді потрібних шматків для своєї задачі.

EN: Small local models fail mostly for lack of context, not of skill. The Librarian keeps an index of
    short chunks and finds the relevant ones by meaning (embeddings from a tiny local Ollama model,
    e.g. embeddinggemma) mixed with plain word search (BM25). Without Ollama it still works on words alone.
    It never calls a cloud model, never sends files anywhere, skips secrets (keys.txt, .env, tokens).
UA: Малі локальні моделі помиляються здебільшого через брак контексту, а не вміння. Бібліотекар тримає
    індекс коротких шматків і знаходить потрібні за змістом (ембединги від маленької локальної моделі Ollama,
    напр. embeddinggemma) разом зі звичайним пошуком за словами (BM25). Без Ollama працює лише на словах.
    Ніколи не кличе хмарні моделі, нікуди не надсилає файли, пропускає секрети (keys.txt, .env, токени).

Use / як запустити:
    python -m dante.library build            # (re)index the default sources, only changed files
    python -m dante.library search "текст"   # top chunks for a question
    python -m dante.library context "task"   # the block a role can paste into its prompt
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import tempfile
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

try:
    from dante.paths import REPO, find_root
except ImportError:  # EN: older branches without paths.py / UA: старіші гілки без paths.py
    REPO = Path(__file__).resolve().parents[1]

    def find_root(repo: Path | None = None, env: dict | None = None) -> Path:
        env = os.environ if env is None else env
        value = (env.get("DANTE_ROOT") or "").strip().strip('"')
        return Path(value) if value else Path(repo or REPO).parent

DEFAULT_EMBED_MODEL = os.environ.get("DANTE_EMBED_MODEL", "embeddinggemma")
OLLAMA_URL = os.environ.get("DANTE_OLLAMA_URL", "http://127.0.0.1:11434")
CHUNK_CHARS = 1200
CHUNK_OVERLAP = 150
MAX_FILE_BYTES = 400_000
TEXT_SUFFIXES = {".py", ".md", ".txt", ".toml", ".json", ".ps1", ".bat", ".cmd", ".rs", ".js", ".ts", ".html", ".csv"}
SKIP_DIRS = {".git", "__pycache__", "node_modules", "target", ".venv", "venv", "_archive", "library", "graphify-out",
             "fonts", "dist", "build"}
# Never index these: they hold keys or are the author's private settings.
# Ніколи не індексувати: там ключі або приватні налаштування автора.
SECRET_NAMES = {"keys.txt", ".env", "dante.toml", "models.json", "credentials.json", "token.txt"}
SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_\-]{30,}|"
    r"gsk_[A-Za-z0-9]{20,}|xox[abp]-[A-Za-z0-9\-]{10,}|(?i:api[_-]?key|token|password|secret)\s*[=:]\s*\S{8,})")
WORD_RE = re.compile(r"[0-9a-zа-щьюяґєії']+", re.IGNORECASE)


def redact(text: str) -> str:
    """EN: hide anything that looks like a key or password. UA: сховати все, що схоже на ключ чи пароль."""
    return SECRET_RE.sub("[приховано]", text)


def words(text: str) -> list[str]:
    """EN: lower-case words, Ukrainian and Latin, 2+ letters. UA: слова в нижньому регістрі, 2+ літери."""
    return [w for w in (m.group(0).lower().strip("'") for m in WORD_RE.finditer(text or "")) if len(w) >= 2]


@dataclass
class Chunk:
    id: str
    source: str        # path relative to the root it came from, or "lesson:L001"
    kind: str          # lesson | ticket | report | doc | code
    text: str
    vector: list[float] | None = None

    def to_json(self) -> dict:
        return {"id": self.id, "source": self.source, "kind": self.kind, "text": self.text, "vector": self.vector}


def split_text(text: str, size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """EN: split at blank lines into pieces of about `size` chars; long paragraphs are cut with overlap.
    UA: ділить за порожніми рядками на шматки ~size символів; довгі абзаци ріже з перекриттям."""
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    out, cur = [], ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        while len(para) > size:
            if cur:
                out.append(cur)
                cur = ""
            out.append(para[:size])
            para = para[size - overlap:]
        if len(cur) + len(para) + 2 > size and cur:
            out.append(cur)
            cur = para
        else:
            cur = f"{cur}\n\n{para}" if cur else para
    if cur:
        out.append(cur)
    return out


def kind_of(rel: str) -> str:
    low = rel.replace("\\", "/").lower()
    if "/master/" in f"/{low}" or "ticket" in low:
        return "ticket"
    if low.startswith("outbox/") or "/outbox/" in low or "report" in low or low.startswith("evidence/"):
        return "report"
    if low.endswith((".md", ".txt")):
        return "doc"
    return "code"


def iter_files(base: Path) -> Iterable[Path]:
    """EN: text files under base, skipping caches, archives and secrets. UA: текстові файли без кешу, архіву й секретів."""
    if base.is_file():
        yield base
        return
    if not base.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if name.lower() in SECRET_NAMES or p.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if p.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield p


def lesson_chunks(lessons_path: Path) -> list[Chunk]:
    from dante import lessons as Ls
    out = []
    for item in Ls.load(lessons_path):
        text = f"Урок {item['id']} ({', '.join(item['tags'])}): правило: {item['rule']} Помилка: {item['mistake']}"
        out.append(Chunk(id=f"lesson:{item['id']}", source=f"lesson:{item['id']}", kind="lesson", text=redact(text)))
    return out


def default_sources(root: Path | None = None, repo: Path | None = None) -> list[Path]:
    """EN: what the Librarian reads by default. UA: що Бібліотекар читає типово."""
    root = Path(root) if root else find_root()
    repo = Path(repo) if repo else REPO
    cands = [repo / "dante", repo / "docs", repo / "README.md", repo / "README.uk.md", repo / "AI-CONTROL.md",
             root / "master", root / "outbox", root / "evidence"]
    return [p for p in cands if p.exists()]


# ---------------------------------------------------------------- embeddings

Embedder = Callable[[list[str]], list[list[float]]]


def ollama_embedder(model: str = DEFAULT_EMBED_MODEL, url: str = OLLAMA_URL, timeout_s: int = 120) -> Embedder:
    """EN: embeddings from local Ollama (/api/embed). UA: ембединги з локальної Ollama."""
    def embed(texts: list[str]) -> list[list[float]]:
        body = json.dumps({"model": model, "input": texts}).encode("utf-8")
        req = urllib.request.Request(url.rstrip("/") + "/api/embed", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            data = json.loads(r.read().decode("utf-8"))
        vecs = data.get("embeddings") or []
        if len(vecs) != len(texts):
            raise ValueError("embedding count mismatch")
        return vecs
    return embed


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


# ---------------------------------------------------------------- index

class Library:
    """EN: the index on disk (<root>/library/index.json). UA: індекс на диску."""

    def __init__(self, path: Path | None = None, embedder: Embedder | None = None):
        self.path = Path(path) if path else find_root() / "library" / "index.json"
        self.embedder = embedder
        self.chunks: list[Chunk] = []
        self.files: dict[str, str] = {}      # source -> content hash
        self.embed_model = ""
        self._load()

    # -- storage
    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.embed_model = data.get("embed_model", "")
        self.files = dict(data.get("files", {}))
        self.chunks = [Chunk(**c) for c in data.get("chunks", []) if isinstance(c, dict) and "text" in c]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": 1, "embed_model": self.embed_model, "files": self.files,
                "chunks": [c.to_json() for c in self.chunks]}
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    # -- building
    def _replace_source(self, source: str, kind: str, text: str) -> int:
        self.chunks = [c for c in self.chunks if c.source != source]
        added = 0
        for i, piece in enumerate(split_text(redact(text))):
            self.chunks.append(Chunk(id=f"{source}#{i}", source=source, kind=kind, text=piece))
            added += 1
        return added

    def build(self, sources: Iterable[Path], lessons_path: Path | None = None, base: Path | None = None) -> dict:
        """EN: index changed files only; drop files that disappeared. Returns counts.
        UA: індексує лише змінені файли; викидає зниклі. Повертає лічильники."""
        stats = {"files_seen": 0, "files_changed": 0, "chunks_added": 0, "removed": 0, "embedded": 0}
        seen: set[str] = set()
        prefixes: list[str] = []
        for src in sources:
            src = Path(src)
            anchor = Path(base) if base else src.parent
            try:
                prefixes.append(src.resolve().relative_to(anchor.resolve()).as_posix())
            except ValueError:
                prefixes.append(src.as_posix())
            for f in iter_files(src):
                try:
                    rel = f.resolve().relative_to(anchor.resolve()).as_posix()
                except ValueError:
                    rel = f.as_posix()
                seen.add(rel)
                stats["files_seen"] += 1
                try:
                    text = f.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                h = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
                if self.files.get(rel) == h:
                    continue
                self.files[rel] = h
                stats["files_changed"] += 1
                stats["chunks_added"] += self._replace_source(rel, kind_of(rel), text)
        if lessons_path is not None:
            fresh = lesson_chunks(Path(lessons_path))
            old = {c.id: c for c in self.chunks if c.kind == "lesson"}
            self.chunks = [c for c in self.chunks if c.kind != "lesson"]
            for c in fresh:
                prev = old.get(c.id)
                if prev and prev.text == c.text:
                    c.vector = prev.vector
                self.chunks.append(c)
                seen.add(c.source)
        def scanned(rel: str) -> bool:
            return any(rel == p or rel.startswith(p.rstrip("/") + "/") for p in prefixes)
        for gone in [s for s in self.files if s not in seen and scanned(s)]:
            del self.files[gone]
            before = len(self.chunks)
            self.chunks = [c for c in self.chunks if c.source != gone]
            stats["removed"] += before - len(self.chunks)
        stats["embedded"] = self.embed_missing()
        return stats

    def embed_missing(self, batch: int = 16) -> int:
        """EN: add vectors to chunks without them; without an embedder (or Ollama down) do nothing.
        UA: додати вектори шматкам без них; без ембедера (чи без Ollama) нічого не робити."""
        if self.embedder is None:
            return 0
        todo = [c for c in self.chunks if not c.vector]
        done = 0
        for i in range(0, len(todo), batch):
            part = todo[i:i + batch]
            try:
                vecs = self.embedder([c.text for c in part])
            except (urllib.error.URLError, OSError, ValueError, TimeoutError):
                break
            for c, v in zip(part, vecs):
                c.vector = [round(float(x), 6) for x in v]
                done += 1
        return done

    # -- search
    def _bm25(self, query: str) -> dict[str, float]:
        q = [w for w in words(query)]
        if not q or not self.chunks:
            return {}
        docs = [(c.id, Counter(words(c.text))) for c in self.chunks]
        n = len(docs)
        avg = sum(sum(tf.values()) for _, tf in docs) / max(1, n)
        df = Counter()
        for _, tf in docs:
            for w in set(q):
                if w in tf:
                    df[w] += 1
        k1, b = 1.5, 0.75
        out = {}
        for cid, tf in docs:
            length = sum(tf.values()) or 1
            s = 0.0
            for w in q:
                if w not in tf:
                    continue
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * length / avg))
            if s > 0:
                out[cid] = s
        return out

    def search(self, query: str, k: int = 5, kinds: Iterable[str] | None = None) -> list[tuple[float, Chunk]]:
        """EN: hybrid search: 0.6 meaning + 0.4 words (each scaled 0..1); words only without vectors.
        UA: змішаний пошук: 0.6 зміст + 0.4 слова (кожне від 0 до 1); без векторів лише слова."""
        allowed = set(kinds) if kinds else None
        pool = [c for c in self.chunks if allowed is None or c.kind in allowed]
        if not pool or not (query or "").strip():
            return []
        lex = self._bm25(query)
        top_lex = max(lex.values()) if lex else 0.0
        qvec = None
        if self.embedder is not None and any(c.vector for c in pool):
            try:
                qvec = self.embedder([query])[0]
            except (urllib.error.URLError, OSError, ValueError, TimeoutError, IndexError):
                qvec = None
        scored = []
        for c in pool:
            ls = (lex.get(c.id, 0.0) / top_lex) if top_lex else 0.0
            if qvec is not None and c.vector:
                ms = max(0.0, cosine(qvec, c.vector))
                s = 0.6 * ms + 0.4 * ls
            else:
                s = ls
            if s > 0:
                scored.append((round(s, 4), c))
        # lessons first on ties: they are the shortest, most useful rules / уроки першими при рівності
        scored.sort(key=lambda t: (-t[0], t[1].kind != "lesson", t[1].id))
        return scored[:k]

    def context(self, task: str, k: int = 4, max_chars: int = 3500) -> str:
        """EN: a block for a role's prompt; "" when nothing relevant. UA: блок для підказки ролі; "" якщо нічого."""
        hits = self.search(task, k=k)
        if not hits:
            return ""
        lines, used = ["ЗНАЙДЕНО В ПАМ'ЯТІ ДАНТЕ (бібліотекар) / FROM DANTE'S MEMORY:"], 0
        for score, c in hits:
            piece = c.text if len(c.text) <= 900 else c.text[:900] + " ..."
            if used + len(piece) > max_chars:
                break
            lines.append(f"--- [{c.kind}] {c.source} ---\n{piece}")
            used += len(piece)
        return "\n".join(lines) if len(lines) > 1 else ""


def open_library(use_ollama: bool = True, path: Path | None = None) -> Library:
    lib = Library(path, ollama_embedder() if use_ollama else None)
    if use_ollama:
        lib.embed_model = DEFAULT_EMBED_MODEL
    return lib


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dante.library", description="Бібліотекар Данте / DANTE's Librarian")
    ap.add_argument("--no-ollama", action="store_true", help="words only, no embeddings / лише слова")
    ap.add_argument("--index", help="index file (default <root>/library/index.json)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="index sources (changed files only)")
    b.add_argument("paths", nargs="*", help="folders/files; default: dante, docs, README, master, outbox, evidence")
    s = sub.add_parser("search", help="find chunks")
    s.add_argument("query")
    s.add_argument("-k", type=int, default=5)
    c = sub.add_parser("context", help="block for a prompt")
    c.add_argument("task")
    args = ap.parse_args(argv)
    lib = open_library(not args.no_ollama, Path(args.index) if args.index else None)
    if args.cmd == "build":
        from dante.config import LESSONS_FILE
        root = find_root()
        srcs = [Path(p) for p in args.paths] or default_sources(root)
        stats = lib.build(srcs, lessons_path=LESSONS_FILE, base=root)
        lib.save()
        print(f"Бібліотекар: файлів {stats['files_seen']}, змінено {stats['files_changed']}, "
              f"нових шматків {stats['chunks_added']}, прибрано {stats['removed']}, з векторами {stats['embedded']}; "
              f"усього шматків {len(lib.chunks)} -> {lib.path}")
        if not args.no_ollama and stats["chunks_added"] and not stats["embedded"]:
            print(f"Увага: ембединги не зроблено (немає Ollama чи моделі {DEFAULT_EMBED_MODEL}); пошук працює за словами.")
        return 0
    if args.cmd == "search":
        for score, ch in lib.search(args.query, k=args.k):
            print(f"{score:.3f}  [{ch.kind}] {ch.source}\n    {ch.text[:200].replace(chr(10), ' ')}")
        return 0
    print(lib.context(args.task) or "(нічого доречного)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
