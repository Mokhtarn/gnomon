"""The vision rung of the locator ladder (MILESTONE3.md): boxes found by cloud vision.

Vision is slow (about 1 s) next to accessibility (milliseconds), so it is kept off the path
between steps:

- **Answers are kept** with a pixel fingerprint of the box (a 12x8 grey thumbnail). A kept box
  stays valid while the window keeps its size and the pixels under the box still match, which
  costs one tiny screen grab every RECHECK_S. Only what really changed is looked for again.
- **Look-ahead:** the locator asks for the next step's target while you do this one.
- **Remembered:** a box you confirmed (your mouse on it, and the app naming it the same: the
  accessibility name or FL's hint bar) is saved to disk, so the same task later needs no vision.

A sure answer becomes the precise ring; an unsure one only the soft region (never a ring on a
guess). If your mouse is on a vision ring and the app names something else there, the box is
dropped and not asked for again in that step.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from PIL import Image

from gnomon.core.types import AppInfo, Location, Target
from gnomon.platform import win

SIG_SIZE = (12, 8)
SIG_TOLERANCE = 24.0          # mean grey difference (0-255) still counted as "the same pixels"
RECHECK_S = 0.5
GRACE_S = 0.25                # accessibility gets this long before vision is asked
MAX_PER_STEP = 3              # vision calls for one step's target (each ~0.01-0.3 cents)
CROP_PAD = 40                 # screen pixels around a region (FL panel) when cropping to it
SKIP_ROLES = {"range", "cell", "paragraph", "text", "window"}   # placed by app geometry, not vision
PATH = Path(os.environ.get("LOCALAPPDATA", ".")) / "Gnomon" / "seen.json"


def signature(img: Image.Image) -> list[int]:
    return list(img.convert("L").resize(SIG_SIZE, Image.BILINEAR).tobytes())


def sig_diff(a: list[int], b: list[int]) -> float:
    if not a or not b or len(a) != len(b):
        return 255.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def key_of(app: AppInfo, t: Target) -> str:
    return f"{app.key}|{t.label.strip().lower()}|{t.role or ''}|{t.within or ''}"


def eligible(t: Target) -> bool:
    return bool(t.label) and (t.role or "") not in SKIP_ROLES


@dataclass
class Seen:
    rel: tuple[int, int, int, int]        # box relative to the app window's top-left (screen pixels)
    win_size: tuple[int, int]
    sig: list[int]
    sure: bool
    t: float = 0.0
    checked: float = 0.0
    confirmed: bool = False
    source: str = "vision"


@dataclass
class _Job:
    seq: int
    key: str
    target: Target
    region: tuple[int, int, int, int] | None
    current: bool
    app: AppInfo
    queued: float = field(default_factory=time.perf_counter)


class SeenBoxes:
    def __init__(self, find: Callable | None, wake: Callable[[], None], path: Path | None = PATH,
                 log: Callable[..., None] | None = None):
        self.find, self.wake, self.path, self.log = find, wake, path, log or (lambda *a, **k: None)
        self.seen: dict[str, Seen] = {}
        self._lock = threading.Lock()
        self._jobs: queue.PriorityQueue = queue.PriorityQueue()
        self._inflight: set[str] = set()
        self._tries: dict[tuple[int, str], int] = {}
        self._rejected: set[tuple[int, str]] = set()
        self._stale: set[str] = set()                       # remembered boxes that don't match the screen now
        self._n = 0
        self._sct = None                                    # mss, created on the locator thread
        self._load()
        threading.Thread(target=self._work, name="vision", daemon=True).start()

    # ── called from the locator thread ─────────────────────────────────────
    def lookup(self, app: AppInfo, t: Target, seq: int) -> Location | None:
        """A kept box for this target, if it is still valid now."""
        k = key_of(app, t)
        with self._lock:
            s = self.seen.get(k)
        if s is None or (seq, k) in self._rejected:
            return None
        wr = win.rect_of(app.hwnd)
        if (wr[2] - wr[0], wr[3] - wr[1]) != tuple(s.win_size):
            self._drop(k, "window resized")
            return None
        rect = (wr[0] + s.rel[0], wr[1] + s.rel[1], wr[0] + s.rel[2], wr[1] + s.rel[3])
        if not win.on_screen(rect):
            return None
        now = time.perf_counter()
        if now - s.checked >= RECHECK_S and not _near(win.cursor(), rect):   # hovering changes the pixels
            cur = self._grab_sig(rect)
            if cur is not None:
                s.checked = now
                if sig_diff(cur, s.sig) > SIG_TOLERANCE:
                    if s.confirmed:                         # remembered: keep it for when the layout returns
                        self._stale.add(k)
                    else:
                        self._drop(k, "pixels changed")
                    return None
                self._stale.discard(k)
        if k in self._stale:
            return None
        conf = 0.9 if s.sure else 0.6
        return Location(rect=rect, precision="exact", confidence=conf, source="memory" if s.confirmed else "vision")

    def want(self, app: AppInfo, seq: int, t: Target, region: tuple | None, current: bool) -> None:
        """Ask vision for this target (once at a time; at most MAX_PER_STEP per step)."""
        if self.find is None or not eligible(t):
            return
        k = key_of(app, t)
        with self._lock:
            if k in self._inflight or (k in self.seen and k not in self._stale) or (seq, k) in self._rejected:
                return
            n = self._tries.get((seq, k), 0)
            if n >= MAX_PER_STEP:
                return
            self._tries[(seq, k)] = n + 1
            self._inflight.add(k)
            self._n += 1
        self._jobs.put((0 if current else 1, self._n, _Job(seq, k, t, region, current, app)))

    def reject(self, app: AppInfo, t: Target, seq: int) -> None:
        k = key_of(app, t)
        self._rejected.add((seq, k))
        self._drop(k, "hover named something else", forget=True)

    def confirm(self, app: AppInfo, t: Target) -> None:
        k = key_of(app, t)
        with self._lock:
            s = self.seen.get(k)
            if s is None or s.confirmed:
                return
            s.confirmed, s.sure = True, True
        self.log("vision_confirmed", label=t.label)
        self._save()

    # ── worker ─────────────────────────────────────────────────────────────
    def _work(self) -> None:
        while True:
            _, _, job = self._jobs.get()
            try:
                self._run(job)
            except Exception as e:                           # never take the locator down
                self.log("vision_error", label=job.target.label, error=repr(e)[:200])
            finally:
                with self._lock:
                    self._inflight.discard(job.key)
                self.wake()

    def _run(self, job: _Job) -> None:
        from gnomon.brain.capture import grab
        app = job.app
        if win.pid_of(win.foreground()) != app.pid:
            return                                           # you're elsewhere: don't look
        g = grab(app.hwnd, in_front=True)
        if g is None:
            return
        img, area, _ = g
        crop = (0, 0, img.width, img.height)
        if job.region:
            r = job.region
            crop = (max(0, r[0] - area[0] - CROP_PAD), max(0, r[1] - area[1] - CROP_PAD),
                    min(img.width, r[2] - area[0] + CROP_PAD), min(img.height, r[3] - area[1] + CROP_PAD))
        part = img.crop(crop) if crop != (0, 0, img.width, img.height) else img
        t = job.target
        hit = self.find(part, t.label, t.role or "", t.describe or "")
        self.log("vision", label=t.label, current=job.current, found=hit.box is not None, sure=hit.sure,
                 ms=hit.ms, cost=hit.cost, wait_ms=round((time.perf_counter() - job.queued) * 1000 - hit.ms),
                 error=hit.error)
        if hit.box is None:
            return
        b = hit.box
        screen = (b[0] + crop[0] + area[0], b[1] + crop[1] + area[1], b[2] + crop[0] + area[0], b[3] + crop[1] + area[1])
        if screen[2] - screen[0] < 3 or screen[3] - screen[1] < 3:
            return
        sig = signature(img.crop((screen[0] - area[0], screen[1] - area[1], screen[2] - area[0], screen[3] - area[1])))
        wr = win.rect_of(app.hwnd)
        s = Seen(rel=(screen[0] - wr[0], screen[1] - wr[1], screen[2] - wr[0], screen[3] - wr[1]),
                 win_size=(wr[2] - wr[0], wr[3] - wr[1]), sig=sig, sure=hit.sure,
                 t=time.perf_counter(), checked=time.perf_counter())
        with self._lock:
            self.seen[job.key] = s
        self._stale.discard(job.key)

    # ── helpers ────────────────────────────────────────────────────────────
    def _grab_sig(self, rect) -> list[int] | None:
        try:
            if self._sct is None:
                import mss
                self._sct = mss.mss()
            g = self._sct.grab({"left": rect[0], "top": rect[1], "width": rect[2] - rect[0], "height": rect[3] - rect[1]})
            return signature(Image.frombytes("RGB", g.size, g.bgra, "raw", "BGRX"))
        except Exception:
            return None

    def _drop(self, k: str, why: str, forget: bool = False) -> None:
        with self._lock:
            s = self.seen.pop(k, None)
        if s is not None:
            self.log("vision_drop", key=k, why=why)
            if s.confirmed or forget:
                self._save()

    def _load(self) -> None:
        if not self.path:
            return
        try:
            for k, d in json.loads(self.path.read_text(encoding="utf-8")).items():
                self.seen[k] = Seen(**{**d, "rel": tuple(d["rel"]), "win_size": tuple(d["win_size"]), "checked": 0.0})
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def _save(self) -> None:
        if not self.path:
            return
        with self._lock:
            keep = {k: asdict(s) for k, s in self.seen.items() if s.confirmed}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(keep), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass


def _near(pt, rect, pad: int = 24) -> bool:
    return rect[0] - pad <= pt[0] <= rect[2] + pad and rect[1] - pad <= pt[1] <= rect[3] + pad
