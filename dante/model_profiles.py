"""model_profiles.py — which free local models DANTE should use on THIS machine (laptop with a 4 GB GPU and 16 GB
RAM, or the work PC with a 2 GB GPU), and the matching team files.

model_profiles.py — які безкоштовні локальні моделі Данте брати на ЦІЙ машині (ноутбук: відеокарта 4 ГБ і 16 ГБ
пам'яті, або робочий ПК з відеокартою 2 ГБ), і відповідні файли бригад.

EN: Nothing is downloaded or installed here. The module only recommends and prints the `ollama pull` lines;
    downloading is the author's "так" (it takes several GB of disk and traffic).
    The new models (checked on official pages, 27.12.2026):
      Qwen3.5 0.8/2/4/9B — Feb 2026, Apache 2.0, text + images, tools, 201 languages;
      Gemma 4 E2B/E4B   — 2 Apr 2026, Apache 2.0, text + images + speech input, 140+ languages;
      Granite 4.2 3B    — 25 Aug 2026, Apache 2.0, reasoning + tool calling;
      EmbeddingGemma    — tiny embedding model for the Librarian.
    A switch to a new profile is checked by the quality bench + the Critic first (see SPEC-2026-12-27-new-roles.md).
UA: Тут нічого не завантажується й не встановлюється. Модуль лише радить і друкує рядки `ollama pull`;
    завантаження — з «так» автора. Перехід на новий профіль спершу перевіряють набором задач і Критиком.

Use / як запустити:  python -m dante.model_profiles [--vram 4] [--ram 16] [--installed "<ollama list output file>"]
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from dante.library import REPO, find_root


@dataclass(frozen=True)
class Profile:
    name: str
    title: str
    team_file: str               # team-*.toml in the repo
    roles: dict                  # role -> Ollama tag
    disk_gb: float               # approx. download size / приблизний обсяг завантаження
    notes: tuple[str, ...] = ()

    def tags(self) -> list[str]:
        """EN: tags to download; "dante-*" are built on the PC itself (ollama create), not pulled.
        UA: теги для завантаження; «dante-*» створюються на самому ПК, їх не тягнуть."""
        out = []
        for t in self.roles.values():
            if t not in out and not t.startswith("dante-"):
                out.append(t)
        return out


LAPTOP16 = Profile(
    "laptop16", "Ноутбук: відеокарта 4 ГБ (GTX 1650), пам'ять 16 ГБ", "team-laptop16.toml",
    {"coder": "qwen3.5:4b", "coder_strong": "qwen3.5:9b", "vision": "gemma4:e2b", "council": "granite4.2:3b",
     "embed": "embeddinggemma", "uk_editor_night": "qwen3.5:9b", "reserve": "qwen2.5-coder:3b"},
    disk_gb=18.0,
    notes=("qwen3.5:4b повністю у відеокарті — основний кодер.",
           "qwen3.5:9b частково на процесорі (16 ГБ досить) — для важких задач і нічного редактора.",
           "gemma4:e2b — Зір і майбутній слух (розуміє мову зі звуку; українську зі звуку ще не перевірено).",
           "qwen2.5-coder:3b лишається запасом, щоб можна було повернутися."),
)
PC2GB = Profile(
    "pc2gb", "Робочий ПК: відеокарта 2 ГБ (GT 1030)", "team-pc2gb.toml",
    {"coder": "qwen3.5:2b", "coder_strong": "qwen3.5:4b", "vision": "qwen3.5:2b", "council": "granite4.2:3b",
     "embed": "embeddinggemma", "uk_editor_night": "qwen3.5:4b", "reserve": "dante-coder-7b:latest"},
    disk_gb=9.0,
    notes=("У 2 ГБ відеопам'яті влізе лише qwen3.5:2b; 4b і granite4.2:3b підуть на процесорі, повільно.",
           "qwen3.5 сам бачить картинки, тому окрема модель Зору не потрібна.",
           "dante-coder-7b (стара qwen2.5-coder:7b) лишається запасом."),
)
PROFILES = {p.name: p for p in (LAPTOP16, PC2GB)}


def pick(vram_gb: float, ram_gb: float) -> Profile:
    """EN: the laptop profile from 4 GB VRAM and 12+ GB RAM, else the small one. UA: вибір профілю."""
    return LAPTOP16 if vram_gb >= 3.5 and ram_gb >= 12 else PC2GB


def ram_gb() -> float:
    """EN: total RAM in GB (0 if unknown). UA: уся пам'ять у ГБ (0, якщо невідомо)."""
    try:
        if sys.platform == "win32":
            class MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
            m = MS()
            m.l = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return round(m.total / 1024 ** 3, 1)
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3, 1)
    except (OSError, ValueError, AttributeError):
        return 0.0


def vram_gb(root: Path | None = None) -> float:
    """EN: from hw.json (written by DANTE on each PC). UA: з hw.json, який Данте пише на кожному ПК."""
    for base in (Path(root) if root else find_root(), REPO):
        p = base / "hw.json"
        try:
            return round(float(json.loads(p.read_text(encoding="utf-8")).get("vram_mb", 0)) / 1024, 1)
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return 0.0


def installed(ollama_list: str) -> set[str]:
    """EN: tags from `ollama list` output. UA: теги з виводу `ollama list`."""
    out = set()
    for line in (ollama_list or "").splitlines()[1:]:
        parts = line.split()
        if parts:
            tag = parts[0]
            out.add(tag)
            if tag.endswith(":latest"):
                out.add(tag[:-7])
    return out


def missing(profile: Profile, ollama_list: str) -> list[str]:
    have = installed(ollama_list)
    return [t for t in profile.tags() if t not in have and f"{t}:latest" not in have]


def pull_lines(tags: list[str]) -> str:
    return "\n".join(f"ollama pull {t}" for t in tags)


def report(profile: Profile, vram: float, ram: float, ollama_list: str | None = None) -> str:
    lines = [f"Профіль: {profile.title} (знайдено: відеопам'ять {vram} ГБ, пам'ять {ram} ГБ)",
             f"Файл бригади: {profile.team_file}  ->  dante --config {profile.team_file} run ...", "Ролі:"]
    lines += [f"  {role}: {tag}" for role, tag in profile.roles.items()]
    lines += [f"- {n}" for n in profile.notes]
    todo = missing(profile, ollama_list) if ollama_list is not None else profile.tags()
    if todo:
        lines += [f"Завантажити (~{profile.disk_gb:.0f} ГБ на весь профіль, лише з «так» Миколи):", pull_lines(todo)]
    else:
        lines.append("Усі моделі профілю вже є.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dante.model_profiles", description="Профілі моделей / model profiles")
    ap.add_argument("--vram", type=float, help="GB of video memory (default: hw.json)")
    ap.add_argument("--ram", type=float, help="GB of RAM (default: this PC)")
    ap.add_argument("--profile", choices=sorted(PROFILES), help="force a profile")
    ap.add_argument("--installed", help="file with `ollama list` output, to print only what is missing")
    args = ap.parse_args(argv)
    v = args.vram if args.vram is not None else vram_gb()
    r = args.ram if args.ram is not None else ram_gb()
    prof = PROFILES[args.profile] if args.profile else pick(v, r)
    listing = Path(args.installed).read_text(encoding="utf-8", errors="replace") if args.installed else None
    print(report(prof, v, r, listing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
