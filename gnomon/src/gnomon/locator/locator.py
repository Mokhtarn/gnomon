"""The locator ladder (docs/adapter-interface.md), run off the engine's thread.

For the current target, cheapest first:
  1. region adapters        -> the soft glow at once ("it's in the slot column")
  2. exact adapters         -> the precise ring (accessibility by name, Excel cells)
  3. kept or remembered box -> the precise ring, while the pixels under it still match (seen.py)
  4. cloud vision           -> after GRACE_S, when nothing above answered (seen.py, docs/ARCHITECTURE.md)
Then it keeps tracking the target (~8 Hz) so the ring follows windows that move,
and posts only changes back to the engine.

A wrong remembered position is caught by the hover check: if the hint bar names
something else while the cursor is on the ring, the memory is dropped (`reject`).
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from gnomon.core.types import AppInfo, Location, Target
from gnomon.locator.memory import Memory
from gnomon.locator.seen import GRACE_S, SeenBoxes, eligible
from gnomon.platform import win

TRACK_EVERY_S = 0.12
# A ring found by an exact adapter survives a single miss this long: Word's accessibility lookup
# sometimes misses for one tick, which made the ring flicker and asked vision for nothing (live,
# 2026-12-03).
MISS_HOLD_S = 0.4
SCROLL_SETTLE_S = 0.6           # after the wheel stops, a missed target is looked for again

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
        self._req_t = 0.0
        self._ring_t = 0.0                             # when an exact adapter last found the ring
        self._ahead: Target | None = None              # the next step's target, looked for early
        self._ahead_done = False
        self._scrolled = 0.0                           # last mouse wheel, for a fresh look after a miss
        self.seen: SeenBoxes | None = None
        threading.Thread(target=self._run, name="locator", daemon=True).start()

    def set_vision(self, find: Callable, log: Callable[..., None] | None = None) -> None:
        """Turn on the vision rung (once the brain has loaded). find = Vision.find."""
        self.seen = SeenBoxes(find, self._wake.set, log=log)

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
            self._req_t = time.perf_counter()
            self._scrolled = 0.0                       # a wheel turn on an earlier step doesn't count
        self._wake.set()

    def prefetch(self, target: Target | None) -> None:
        """The next step's target: if nothing exact can find it now, vision looks for it while
        the user does this step, so its ring is ready when the step appears."""
        with self._lock:
            self._ahead, self._ahead_done = target, False
        self._wake.set()

    def user_scrolled(self, t: float) -> None:
        """A mouse wheel turn: once it stops, a target vision missed gets another look."""
        self._scrolled = time.perf_counter()

    def cancel(self) -> None:
        with self._lock:
            self._req = None
        self._wake.set()

    def confirm(self, target: Target, app: str, hover_rect) -> None:
        """The hover check matched: remember where, if no exact source knows it already."""
        ring = self._last.get("ring")
        if self.seen and self.app and ring is not None and ring.source == "vision":
            self.seen.confirm(self.app, target)
            return
        if not USE_MEMORY or hover_rect or self.app is None:
            return
        if self._last.get("ring") is not None and self._last["ring"].source != "memory":
            return
        if self.memory.remember(self.app, target.label, target.role, win.cursor()):
            self._wake.set()

    def hovered(self, target: Target, label: str | None, matches: bool, hover_rect=None) -> None:
        """Every hover change: if the cursor sits on a remembered or vision ring and the app names
        something else there, that box is wrong. Drop it; the region stays."""
        ring = self._last.get("ring")
        if matches or not label or ring is None or ring.source not in ("memory", "vision") or self.app is None:
            return
        x, y = win.cursor()
        if not win.contains(ring.rect, x, y):
            return
        if self.seen and (ring.source == "vision" or not USE_MEMORY):     # a vision box, kept or remembered
            # Drop only on clear evidence. No rectangle means FL's hint bar: its expected text is the
            # planner's guess and it also narrates actions, so it only confirms, never drops. A big
            # pane's name says nothing; a name sharing a word with the target may be the same control.
            if not hover_rect or _area(hover_rect) > 6 * _area(ring.rect) or _similar(label, target.label):
                return
            with self._lock:
                seq = self._req[0] if self._req else -1
            self.seen.reject(self.app, target, seq)
            self._wake.set()
            return
        self.memory.forget(self.app, target.label)
        self._wake.set()

    # ── worker ─────────────────────────────────────────────────────────────
    def _run(self) -> None:
        while True:
            try:
                self._tick()
            except Exception:                         # one bad lookup never ends locating for the session
                time.sleep(TRACK_EVERY_S)

    def _tick(self) -> None:
        self._wake.wait(TRACK_EVERY_S)
        self._wake.clear()
        with self._lock:
            req, app, adapters = self._req, self.app, list(self.adapters)
        if req is None or app is None:
            return
        seq, target = req
        region = ring = None
        seen = self.seen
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
        last = self._last.get("ring")
        if ring is not None:
            self._ring_t = time.perf_counter()
        elif last is not None and last.source not in ("vision", "memory")                     and time.perf_counter() - self._ring_t < MISS_HOLD_S:
            ring = last                                 # one missed lookup: keep it, don't ask vision
        if ring is None and USE_MEMORY:
            ring = self.memory.recall(app, target.label)
        if ring is None and seen is not None and eligible(target):
            loc = seen.lookup(app, target, seq, region.rect if region else None)
            if loc is None:
                if time.perf_counter() - self._req_t >= GRACE_S:     # else the next tick (0.12 s) asks
                    seen.want(app, seq, target, region.rect if region else None, current=True)
            elif loc.confidence >= 0.75:
                ring = loc
            elif region is None:                        # unsure: only the soft region
                region = Location(rect=_grow(loc.rect, 12), precision="region", confidence=0.6, source="vision")
        # what the card says meanwhile (G): "searching", "missed" or ""
        looking = seen.status(app, target, seq) if ring is None and seen is not None else ""
        # missed, and the user scrolled and stopped: look again (SCROLL_SETTLE_S after the last turn)
        if looking == "missed" and self._scrolled and time.perf_counter() - self._scrolled >= SCROLL_SETTLE_S:
            self._scrolled = 0.0
            seen.retry(app, target, seq)
            seen.want(app, seq, target, region.rect if region else None, current=True)
            looking = "searching"
        if seen is not None:
            self._look_ahead(app, adapters, seen, seq)
        with self._lock:
            if self._req != req:                  # the step changed while we looked
                return
            for kind, loc in (("region", region), ("ring", ring), ("looking", looking)):
                if kind not in self._last or self._last[kind] != loc:
                    self._last[kind] = loc
                    self.post("located", seq, loc, kind)

    def _look_ahead(self, app: AppInfo, adapters: list, seen: SeenBoxes, seq: int) -> None:
        with self._lock:
            ahead, done = self._ahead, self._ahead_done
            self._ahead_done = True
        if ahead is None or done or not eligible(ahead) or ahead.within == "menu":   # menus aren't open yet
            return
        region = None
        for a in adapters:
            try:
                loc = a.locate(ahead)
            except Exception:
                loc = None
            if loc is not None and loc.precision == "exact":
                return                                      # found without vision: nothing to do
            if loc is not None and region is None:
                region = loc.rect
        if region is None and (ahead.within or "") not in ("", "ribbon", "menu"):
            return                                          # its panel isn't open yet: nothing to see
        if seen.lookup(app, ahead, seq + 1, region) is None:
            seen.want(app, seq + 1, ahead, region, current=False)


def _area(r) -> int:
    return max(0, r[2] - r[0]) * max(0, r[3] - r[1])


def _grow(r, d: int):
    return (r[0] - d, r[1] - d, r[2] + d, r[3] + d)


def _similar(a: str, b: str) -> bool:
    wa = {w for w in a.lower().replace(",", " ").split() if len(w) > 2}
    wb = {w for w in b.lower().replace(",", " ").split() if len(w) > 2}
    return bool(wa & wb) or a.lower() in b.lower() or b.lower() in a.lower()
