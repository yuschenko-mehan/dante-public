"""Bridge (Claude, 26.12.2026): the pytest-style specs that live inside the package (dante/test_*.py, 21 tests)
were invisible to `python -m unittest discover -s tests`, which is what the release gate and the selftest run.
This file wraps every `test_*` function there into a unittest case, with small stand-ins for the two pytest
fixtures they use (`tmp_path`, `monkeypatch`). Under pytest they also run directly, which is fine.
Міст: специфікації у стилі pytest усередині пакета (dante/test_*.py) не бачив unittest, яким користуються реліз
і самоперевірка. Тут кожна функція test_* загортається у випадок unittest з простими замінниками tmp_path і
monkeypatch."""
import importlib
import inspect
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_MISSING = object()


class MonkeyPatch:
    """The part of pytest's monkeypatch these specs use / частина monkeypatch, яку вживають специфікації."""

    def __init__(self):
        self._saved = []

    def setattr(self, obj, name, value, raising=True):
        old = getattr(obj, name, _MISSING)
        if old is _MISSING and raising:
            raise AttributeError(f"{obj!r} has no attribute {name!r}")
        self._saved.append((obj, name, old))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, old in reversed(self._saved):
            if old is _MISSING:
                delattr(obj, name)
            else:
                setattr(obj, name, old)
        self._saved.clear()


def _make_case(fn):
    params = list(inspect.signature(fn).parameters)
    unknown = set(params) - {"tmp_path", "monkeypatch"}

    def case(self):
        if unknown:
            self.fail(f"{fn.__name__} needs fixtures this bridge lacks: {sorted(unknown)}")
        mp = MonkeyPatch()
        with tempfile.TemporaryDirectory() as d:
            kwargs = {"tmp_path": Path(d), "monkeypatch": mp}
            try:
                fn(**{p: kwargs[p] for p in params})
            finally:
                mp.undo()

    case.__doc__ = fn.__doc__
    return case


def _build():
    found = 0
    for path in sorted((ROOT / "dante").glob("test_*.py")):
        mod = importlib.import_module(f"dante.{path.stem}")
        attrs = {name: _make_case(fn) for name, fn in vars(mod).items()
                 if name.startswith("test_") and inspect.isfunction(fn) and fn.__module__ == mod.__name__}
        if attrs:
            cls_name = "Pkg_" + path.stem
            globals()[cls_name] = type(cls_name, (unittest.TestCase,), attrs)
            found += len(attrs)
    return found


FOUND = _build()


class BridgeSeesSpecs(unittest.TestCase):
    def test_specs_found(self):
        self.assertGreaterEqual(FOUND, 21, "package specs went missing / зникли специфікації пакета")


if __name__ == "__main__":
    unittest.main()
