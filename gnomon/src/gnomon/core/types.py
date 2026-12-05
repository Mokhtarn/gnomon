"""The adapter interface (docs/adapter-interface.md) and the values that cross it.

Everything here is app-neutral. Rectangles are physical screen pixels (l, t, r, b).
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Protocol

Rect = tuple[int, int, int, int]
Value = Any


STALL_S = 5.0                     # an adapter loop that hasn't turned for this long is stuck


def now() -> float:
    return time.perf_counter()


@dataclass(frozen=True)
class AppInfo:
    exe: str                  # "EXCEL.EXE", "FL64.exe"
    pid: int
    hwnd: int                 # main window
    title: str = ""

    @property
    def key(self) -> str:
        return app_key(self.exe)


def app_key(exe: str) -> str:
    """Short app id used by recipes and the adapter registry: "excel", "fl", or the exe stem."""
    e = (exe or "").lower()
    if e == "excel.exe":
        return "excel"
    if e == "winword.exe":
        return "word"
    if e.startswith("fl64"):
        return "fl"
    return e.rsplit(".", 1)[0] or "unknown"


@dataclass
class Capabilities:
    state: bool = False
    hover: Literal["any_point", "cursor_only", "none"] = "none"
    locate: Literal["exact", "region", "none"] = "none"
    locate_ms: float = 0.0
    event_ms: float = 0.0


@dataclass
class KeySpec:
    key: str
    type: str
    meaning: str
    exact: bool = True


@dataclass
class Change:
    t: float                                   # perf_counter when the source saw it
    changed: dict[str, Value] = field(default_factory=dict)
    removed: list[str] = field(default_factory=list)
    cause: str = ""
    source: str = ""                           # adapter name, logs only


@dataclass
class Target:
    label: str
    role: str | None = None
    within: str | None = None
    describe: str = ""
    hover_labels: list[str] = field(default_factory=list)

    def hover_matches(self, label: str | None) -> bool:
        if not label:
            return False
        lab = label.strip().lower()
        for h in self.hover_labels or [self.label]:
            h = h.strip().lower()
            if h.endswith("*"):
                if lab.startswith(h[:-1]):
                    return True
            elif lab == h:
                return True
        return False


@dataclass
class Location:
    rect: Rect
    precision: Literal["exact", "region"]
    confidence: float = 1.0
    source: str = ""                           # logs only
    note: str = ""                             # set when the ring is on the way in, not the target


@dataclass
class Health:
    status: Literal["ok", "degraded", "down"] = "ok"
    reason: str = ""
    fix: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"


class Adapter(Protocol):
    name: str
    capabilities: Capabilities

    def matches(self, app: AppInfo) -> bool: ...
    def start(self, app: AppInfo) -> Health: ...
    def stop(self) -> None: ...
    def health(self) -> Health: ...
    def describe(self) -> list[KeySpec]: ...
    def snapshot(self) -> dict[str, Value]: ...
    def subscribe(self, on_change: Callable[[Change], None]) -> None: ...
    def locate(self, target: Target) -> Location | None: ...
    def highlight(self, target: Target) -> bool: ...


class BaseAdapter:
    """Defaults so each adapter only writes what it supports."""
    name = "base"
    capabilities = Capabilities()

    def __init__(self) -> None:
        self._subs: list[Callable[[Change], None]] = []
        self._state: dict[str, Value] = {}
        self._lock = threading.RLock()
        self._tick = 0.0          # adapters with a reading loop set this every turn (see stalled)

    def matches(self, app: AppInfo) -> bool:
        return False

    def start(self, app: AppInfo) -> Health:
        return Health()

    def stop(self) -> None:
        pass

    def health(self) -> Health:
        return Health()

    def describe(self) -> list[KeySpec]:
        return []

    def snapshot(self) -> dict[str, Value]:
        with self._lock:
            return dict(self._state)

    def subscribe(self, on_change: Callable[[Change], None]) -> None:
        self._subs.append(on_change)

    def unsubscribe_all(self) -> None:
        """Adapters can outlive a task (the shared accessibility worker): drop old listeners."""
        self._subs.clear()

    def locate(self, target: Target) -> Location | None:
        return None

    def highlight(self, target: Target) -> bool:
        return False

    def pointing(self) -> list[str]:
        """For the planner: how targets this adapter can locate are written (one line each)."""
        return []

    def reads_help(self) -> list[str]:
        """For the planner: how a plan declares extra facts from this app's object model
        (core/reads.py). Empty when the app has none to read."""
        return []

    def set_reads(self, reads: list) -> None:
        """The running plan's declared reads (core.reads.Read), published as read.<name>
        facts on every read until replaced; [] when the plan ends."""

    # ── knowledge (decision 105): what the app has on this machine, and how it works ──
    def content(self) -> list[str]:
        """For the planner: a short, stable summary of what's installed for this app (plugins,
        preset packs, sample folders). Same on every request, so it's in the cached block."""
        return []

    def primer(self) -> str:
        """For the planner: hand-written know-how about the app (where things are, its terms).
        Stable, in the cached block. Empty unless the adapter has one (and it's switched on)."""
        return ""

    def knowledge(self, text: str) -> list[str]:
        """For the planner and the question popup: installed items that match a request or
        question, with where the app shows them. Local, fast (a few ms), [] when none."""
        return []

    def preview(self) -> bool:
        """Let the user hear the current choice on an explore step (decision 109), e.g. FL plays a
        short chord on the selected channel. Changes nothing in the user's work. False when
        this adapter can't."""
        return False

    def details(self) -> dict[str, Value]:
        """For the planner, read once per request (not polled, not usable in conditions): the
        larger things that help it plan, e.g. a sheet's cells or a document's outline.
        Called off the adapter's own thread; must return within ~2 s, {} if it can't."""
        return {}

    def user_acted(self, kind: str, t: float) -> None:
        """Engine broadcast: the user just clicked or pressed a key (for triggered reads)."""

    def stalled(self) -> bool:
        """The adapter's reading loop hasn't turned for STALL_S: it's stuck inside a call, so
        its facts are frozen. The app then replaces it with a fresh one (decision 96)."""
        tick = getattr(self, "_tick", 0.0)
        return tick > 0 and now() - tick > STALL_S

    # helper for subclasses: diff against the last state and publish
    def publish(self, values: dict[str, Value], cause: str, t: float | None = None,
                removed: list[str] | None = None) -> None:
        with self._lock:
            changed = {k: v for k, v in values.items() if self._state.get(k, _MISSING) != v}
            gone = [k for k in (removed or []) if k in self._state]
            if not changed and not gone:
                return
            self._state.update(changed)
            for k in gone:
                self._state.pop(k, None)
        ch = Change(t=t if t is not None else now(), changed=changed, removed=gone,
                    cause=cause, source=self.name)
        for s in self._subs:
            s(ch)


_MISSING = object()
