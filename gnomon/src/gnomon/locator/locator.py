"""The locator ladder (docs/adapter-interface.md), run off the engine's thread.

For the current target, cheapest first:
  1. region adapters        -> the soft glow at once ("it's in the slot column")
  2. exact adapters         -> the precise ring (accessibility by name, Excel cells)
  3. remembered position    -> the precise ring, if the panel is unchanged
  4. vision                 -> Milestone 3 (not here)
Then it keeps tracking the target (~8 Hz) so the ring follows windows that move,
and posts only changes back to the engine.

A wrong remembered position is caught by the hover check: if the hint bar names
something else while the cursor is on the ring, the memory is dropped (`reject`).
"""
from __future__ import annotations

import threading
from typing import Callable

from gnomon.core.types import AppInfo, Location, Target
from gnomon.locator.memory import Memory
from gnomon.platform import win

TRACK_EVERY_S = 0.12

# Remembered positions are off for now. In FL the hint bar says *what* is under the cursor
# but not where the control's edges are, so a remembered ring was centred on wherever the
# cursor happened to be when confirmed, and moved with every new hover. It looked broken
# (first live run, 2026-11-30). The region glow turns green on a confirmed hover instead.
# Comes back once something knows a control's real bounds (vision, Milestone 3).
USE_MEMORY = False


class Locator:
    def __init__(self, post: Callable[..., None], memory: Memory):
        self.post, self.memory = post, memory
        self.app: AppInfo | None = None
        self.adapters: list = []
        self._req: tuple[int, Target] | None = None
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._last: dict[str, Location | None] = {}
        threading.Thread(target=self._run, name="locator", daemon=True).start()

    def set_app(self, app: AppInfo | None, adapters: list) -> None:
        with self._lock:
            self.app = app
            self.adapters = sorted([a for a in adapters if a.capabilities.locate != "none"],
                                   key=lambda a: a.capabilities.locate_ms)

    # ── engine-facing ──────────────────────────────────────────────────────
    def request(self, seq: int, target: Target, app: str) -> None:
        with self._lock:
            self._req = (seq, target)
            self._last = {}
        self._wake.set()

    def cancel(self) -> None:
        with self._lock:
            self._req = None
        self._wake.set()

    def confirm(self, target: Target, app: str, hover_rect) -> None:
        """The hover check matched: remember where, if no exact source knows it already."""
        if not USE_MEMORY or hover_rect or self.app is None:
            return
        if self._last.get("ring") is not None and self._last["ring"].source != "memory":
            return
        if self.memory.remember(self.app, target.label, target.role, win.cursor()):
            self._wake.set()

    def hovered(self, target: Target, label: str | None, matches: bool) -> None:
        """Every hover change: if the cursor sits on a remembered ring and the app names
        something else there, the memory is wrong. Drop it; the region stays."""
        ring = self._last.get("ring")
        if matches or not label or ring is None or ring.source != "memory" or self.app is None:
            return
        x, y = win.cursor()
        if win.contains(ring.rect, x, y):
            self.memory.forget(self.app, target.label)
            self._wake.set()

    # ── worker ─────────────────────────────────────────────────────────────
    def _run(self) -> None:
        while True:
            self._wake.wait(TRACK_EVERY_S)
            self._wake.clear()
            with self._lock:
                req, app, adapters = self._req, self.app, list(self.adapters)
            if req is None or app is None:
                continue
            seq, target = req
            region = ring = None
            for a in adapters:
                try:
                    loc = a.locate(target)
                except Exception:
                    loc = None
                if loc is None:
                    continue
                if loc.precision == "region" and region is None:
                    region = loc
                elif loc.precision == "exact" and ring is None:
                    ring = loc
            if ring is None and USE_MEMORY:
                ring = self.memory.recall(app, target.label)
            with self._lock:
                if self._req != req:                  # the step changed while we looked
                    continue
                for kind, loc in (("region", region), ("ring", ring)):
                    if kind not in self._last or self._last[kind] != loc:
                        self._last[kind] = loc
                        self.post("located", seq, loc, kind)
