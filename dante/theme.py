"""Theme palette generation: Campbell colors, dark/light modes, and accessibility contrast.
Генерація палітри тем: кольори Кампбелл, темний/світлий режими та контрастність для доступності.
"""

from __future__ import annotations

from dante import ui_theme

CAMPBELL = {
    "black": "#0c0c0c",
    "dark_blue": "#0037da",
    "dark_green": "#13a10e",
    "dark_cyan": "#3a96dd",
    "dark_red": "#c50f1f",
    "dark_magenta": "#881798",
    "dark_yellow": "#c19c00",
    "gray": "#767676",
    "dark_gray": "#333333",
    "blue": "#3b78ff",
    "green": "#16c60c",
    "cyan": "#61d6d6",
    "red": "#e74856",
    "magenta": "#b4009e",
    "yellow": "#f9f1a5",
    "white": "#f2f2f2",
}


def step(current: int, delta: int) -> int:
    """Move the contrast step (0..100) / Змінити крок контрасту (0..100)."""
    return max(0, min(100, current + delta))


def value_from_x(x: int, width: int) -> int:
    """Calculate contrast percentage from slider x coordinate / Обчислити відсоток контрасту за координатою x."""
    if width <= 1:
        return 0
    return int(max(0, min(100, (x / (width - 1)) * 100)))


def x_from_value(value: int, width: int) -> int:
    """Calculate slider x coordinate from contrast percentage / Обчислити координату x за відсотком контрасту."""
    return int((max(0, min(100, value)) / 100) * (width - 1))


def contrast_ratio(c1: str, c2: str) -> float:
    """Calculate WCAG contrast ratio between two hex colors / Обчислити коефіцієнт контрастності WCAG між двома кольорами."""
    return ui_theme.contrast(c1, c2)


def _mix(a: str, b: str, t: float) -> str:
    """Blend two #rrggbb colours: t=0 -> a, t=1 -> b. / Змішати два кольори."""
    a, b = a.lstrip("#"), b.lstrip("#")
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) + (int(b[i:i + 2], 16) - int(a[i:i + 2], 16)) * t):02x}"
                         for i in (0, 2, 4))


def palette(level: int) -> dict[str, str]:
    """Dark (night) palette; the «Contrast» knob is text brightness on black: 0 = darkest (dim grey text on pure black,
    still readable), 100 = brightest (white text). The change is now clearly visible.
    Темна (нічна) палітра; регулятор — яскравість тексту на чорному: 0 — найтемніше, 100 — найяскравіше."""
    t = max(0, min(100, level)) / 100
    bg = _mix("#000000", "#1b1b1b", t)
    fg = _mix("#808080", "#ffffff", t)
    return {
        "BG": bg,
        "SURFACE": _mix("#0c0c0c", "#262626", t),
        "SURFACE2": _mix("#161616", "#303030", t),
        "HOVER": _mix("#262626", "#454545", t),
        "BORDER": _mix("#3a3a3a", "#6a6a6a", t),
        "FG": fg,
        "FG2": _mix("#7a7a7a", "#d0d0d0", t),
        "LOG_BG": bg,
        "LOG_FG": fg,
        "ACCENT": CAMPBELL["cyan"],
        "WARN": CAMPBELL["yellow"],
        "ERR": CAMPBELL["red"],
        "OK": CAMPBELL["green"],
        "CMD": CAMPBELL["yellow"],   # command echo: pale gold, readable on the dark log
    }


def day_palette(level: int) -> dict[str, str]:
    """Light (day) palette with the same knob: 0 = soft (grey paper, dark-grey text), 100 = white paper, black text.
    Світла (денна) палітра з тим самим регулятором: 0 — м'яка, 100 — біле й чорне."""
    t = max(0, min(100, level)) / 100
    d = ui_theme.palette("day")
    bg = _mix("#e3e5e8", "#ffffff", t)
    return {
        "BG": bg,
        "SURFACE": _mix("#eceef0", "#ffffff", t),
        "SURFACE2": _mix("#d7dadf", "#eef0f2", t),
        "HOVER": _mix("#c9cdd3", "#dde1e6", t),
        "BORDER": _mix("#8a8f96", "#5f646b", t),
        "FG": _mix("#3b3f45", "#000000", t),
        "FG2": _mix("#4d535b", "#2a2e33", t),
        "LOG_BG": _mix("#eceef0", "#ffffff", t),
        "LOG_FG": _mix("#3b3f45", "#000000", t),
        "ACCENT": d["primary"],
        "WARN": d["warning"],
        "ERR": d["error"],
        "OK": d["success"],
        "CMD": "#8a5a00",   # command echo: dark amber, clearly readable on the white day log
    }


def windows_is_light(read_windows_light=None) -> bool | None:
    """True/False from Windows, None if it cannot be read. / Світла тема Windows: True/False або None."""
    try:
        return bool((read_windows_light or ui_theme.read_windows_light)())
    except Exception:
        return None


def palette_for(mode: str, level: int, read_windows_light=None) -> dict[str, str]:
    """Palette for 'day' / 'night' / 'system' (as in Windows; unreadable Windows -> night). The level works in
    EVERY mode. / Палітра для режиму; регулятор контрасту працює в УСІХ режимах."""
    if mode == "day":
        return day_palette(level)
    if mode == "system":
        return day_palette(level) if windows_is_light(read_windows_light) else palette(level)
    return palette(level)


def ttk_theme(mode: str, available) -> str:
    """Always our own 'clam' look. The native 'vista' look crashed DANTE live on 30.11.2026, so «As in Windows» now
    follows Windows' light/dark colours only. / Завжди власний вигляд 'clam': рідний 'vista' обвалив Данте 30.11,
    тож «Як у Windows» бере лише світлі/темні кольори Windows."""
    return "clam"
