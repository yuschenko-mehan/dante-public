"""Safe file operations inside one project folder.

- The model may only write inside the project root (no `..`, no absolute paths).
- Protected paths (.env, .git, ...) are refused.
- Every write is backed up first, so a failed attempt can be rolled back.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from dante.edits import FileEdit


def _mentor(name: str, *args) -> None:
    """EN: hand the attempt to the Mentor (off unless enabled; never breaks a run).
    UA: передати спробу Наставнику (вимкнено, доки не ввімкнути; ніколи не ламає роботу)."""
    try:
        from dante import mentor
        getattr(mentor, name)(*args)
    except Exception:
        pass


class UnsafePathError(ValueError):
    pass


def _key(parts) -> tuple[str, ...]:
    """EN: how Windows compares names: case does not matter and trailing dots/spaces are dropped
    (".GIT", ".git." and ".git" are one folder). UA: як порівнює Windows: регістр не важить, кінцеві крапки й
    пробіли відкидаються."""
    return tuple(part.rstrip(". ").casefold() for part in parts if part not in ("", "."))


class Workspace:
    def __init__(self, root: Path, protected: tuple[str, ...] = ()):
        self.root = root.resolve()
        # EN: "--protect tests\x.py" from a Windows prompt must protect tests/x.py too.
        # UA: шлях із зворотними скісними (Windows) теж має захищати файл.
        self.protected = tuple(PurePosixPath(p.replace("\\", "/")) for p in protected)
        self._protected_keys = tuple(k for k in (_key(p.parts) for p in self.protected) if k)
        self._backup: dict[Path, str | None] = {}

    def _is_protected(self, parts) -> bool:
        key = _key(parts)
        return any(key[: len(prot)] == prot for prot in self._protected_keys)

    def resolve(self, rel: str) -> Path:
        p = PurePosixPath(rel.replace("\\", "/"))
        # EN: a colon anywhere is a drive letter or a hidden NTFS stream (file.py:x) -> refuse.
        # UA: двокрапка будь-де — це диск або прихований потік NTFS -> відмова.
        if p.is_absolute() or ".." in p.parts or not p.parts or any(":" in part for part in p.parts):
            raise UnsafePathError(f"Path not allowed: {rel}")
        if self._is_protected(p.parts):
            raise UnsafePathError(f"Protected path: {rel}")
        full = (self.root / Path(*p.parts)).resolve()
        if self.root != full and self.root not in full.parents:
            raise UnsafePathError(f"Path escapes project: {rel}")
        # EN: a link inside the project may point into a protected folder. UA: посилання може вести в захищене.
        if full != self.root and self._is_protected(full.relative_to(self.root).parts):
            raise UnsafePathError(f"Protected path: {rel}")
        return full

    def check(self, edits: list[FileEdit]) -> None:
        """Validate all paths before touching anything."""
        for e in edits:
            self.resolve(e.path)

    def apply(self, edits: list[FileEdit]) -> list[str]:
        self.check(edits)
        written = []
        for e in edits:
            full = self.resolve(e.path)
            if full not in self._backup:
                self._backup[full] = (
                    full.read_text(encoding="utf-8") if full.exists() else None
                )
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text(e.content, encoding="utf-8", newline="\n")
            written.append(e.path)
        _mentor("note_draft", self, edits)
        return written

    def rollback(self) -> None:
        """Restore every file touched since the last commit_point()."""
        _mentor("flush", self, "rolled_back")
        for full, old in self._backup.items():
            if old is None:
                full.unlink(missing_ok=True)
            else:
                full.write_text(old, encoding="utf-8", newline="\n")
        self._backup.clear()

    def commit_point(self) -> None:
        """Accept current state: forget backups."""
        _mentor("flush", self, "accepted")
        self._backup.clear()

    def read_files(self, rels: list[str], max_chars: int = 20000, check: bool = True) -> str:
        """Current content of files, formatted for the model.

        check=False allows reading protected files (e.g. tests shown read-only).
        """
        parts = []
        for rel in rels:
            full = self.resolve(rel) if check else (self.root / rel).resolve()
            if self.root not in full.parents:
                continue
            if full.exists():
                text = full.read_text(encoding="utf-8", errors="replace")[:max_chars]
                parts.append(f"=== FILE: {rel} ===\n{text}\n=== END FILE ===")
        return "\n".join(parts)
