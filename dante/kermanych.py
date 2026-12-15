"""
kermanych.py - Conductor and dispatcher module for assistant services.
Керманич - модуль координації, диспетчеризації та допомоги користувачу.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union


def _ensure_dir(path: Union[str, Path, None], fallback: str = ".") -> Path:
    """
    Safely resolve a directory path without NoneType errors.
    Безпечно вирішує шлях до директорії без помилок NoneType.
    """
    # EN: Use fallback if path is None, otherwise convert to Path object.
    # UA: Використати fallback, якщо шлях None, інакше конвертувати в об'єкт Path.
    target = Path(path if path is not None else fallback)
    
    # EN: Create directory if it does not exist.
    # UA: Створити директорію, якщо вона не існує.
    target.mkdir(parents=True, exist_ok=True)
    
    return target
