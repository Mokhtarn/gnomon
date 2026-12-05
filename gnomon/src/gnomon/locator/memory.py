"""Remembered positions: where a target was when the hover check confirmed it.

Stored relative to the deepest real window under the point (for FL: the panel), with
that window's class chain and size. Recalled only if a window with the same class
chain has exactly the same size now; any resize or layout change invalidates it and
the locator falls back to the region. That's option (a) from docs/ARCHITECTURE.md, with its guard.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from gnomon.core.types import AppInfo, Location
from gnomon.platform import win

DEFAULT_PATH = Path(os.environ.get("LOCALAPPDATA", ".")) / "Gnomon" / "memory.json"

# ring half-size by role, in 96-dpi pixels
HALF = {"knob": (24, 24), "slot": (None, 11), "button": (20, 16), "strip": (30, 14)}


def _chain(hwnd: int) -> list[str]:
    return [win.class_of(h) for h in win.ancestors(hwnd)]


class Memory:
    def __init__(self, path: Path = DEFAULT_PATH, scale: float = 1.0):
        self.path, self.scale = Path(path), scale
        self._lock = threading.Lock()
        try:
            self.entries: dict = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.entries = {}

    @staticmethod
    def _key(app: AppInfo, label: str) -> str:
        return f"{app.key}|{label.lower()}"

    def remember(self, app: AppInfo, label: str, role: str | None, point: tuple[int, int]) -> bool:
        hwnd = win.window_at(*point)
        if not hwnd or win.pid_of(hwnd) != app.pid:
            return False
        r = win.rect_of(hwnd)
        entry = {"chain": _chain(hwnd), "size": [r[2] - r[0], r[3] - r[1]],
                 "dx": point[0] - r[0], "dy": point[1] - r[1], "role": role}
        with self._lock:
            self.entries[self._key(app, label)] = entry
            self._save()
        return True

    def recall(self, app: AppInfo, label: str) -> Location | None:
        e = self.entries.get(self._key(app, label))
        if not e:
            return None
        cls, size = e["chain"][0], tuple(e["size"])
        for w in win.all_windows(app.pid):
            if w.cls != cls or w.size != size or _chain(w.hwnd) != e["chain"]:
                continue
            x, y = w.rect[0] + e["dx"], w.rect[1] + e["dy"]
            hw, hh = HALF.get(e.get("role") or "", (22, 14))
            hw = (w.size[0] / 2 - 6) if hw is None else hw * self.scale
            hh = hh * self.scale
            if hw > w.size[0] / 2:
                hw = w.size[0] / 2
            if e.get("role") == "slot":          # a slot spans the column: centre the ring on it
                x = w.rect[0] + w.size[0] / 2
            rect = (int(x - hw), int(y - hh), int(x + hw), int(y + hh))
            if not win.on_screen(rect):
                return None
            return Location(rect=rect, precision="exact", confidence=0.8, source="memory")
        return None

    def forget(self, app: AppInfo, label: str) -> None:
        with self._lock:
            if self.entries.pop(self._key(app, label), None) is not None:
                self._save()

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.entries, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass
