"""On Windows: run the test suite as it would run on Linux or macOS. The Windows-only libraries
(pywin32, comtypes) and ctypes' Win32 entry points are blocked, so any test that needs them must
be skipped (tests/conftest.py), not fail.

    cd gnomon
    uv run python ../evaluation/check_non_windows.py      # expected: 186 passed, 12 skipped
On Linux or macOS just run `uv run pytest`.
"""
import importlib.abc
import os
import subprocess  # noqa: F401  (import the stdlib's Windows parts before blocking)
import sys

import pytest

for name in ("windll", "WinDLL", "oledll", "OleDLL", "WINFUNCTYPE", "FormatError", "GetLastError"):
    import ctypes
    if hasattr(ctypes, name):
        delattr(ctypes, name)


class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0].startswith(("win32", "pythoncom", "pywintypes", "comtypes")):
            raise ImportError(f"blocked (Windows only): {name}")
        return None


sys.meta_path.insert(0, Block())
os.environ["GNOMON_TEST_AS_NON_WINDOWS"] = "1"
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", "tests"]))
