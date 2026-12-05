"""FL's panels as Windows sees them: rectangles for region pointing, and "is a menu open".

Windows can't see inside FL's panels (Milestone 0), but the panels themselves are real
windows with readable class names, so this adapter answers `locate` with *regions*:

  within: toolbar            FL's top toolbars
          mixer              the Mixer window (TFXForm)
          mixer.strips       the Mixer's track strips (its widest inner panel)
          mixer.slots        the effect-slot column (its right-most inner panel)
          menu               the open popup menu (the largest one, e.g. the plugin list)
          plugin:<name>      a plugin window whose caption contains <name>
          channel_rack       the Channel Rack (TStepSeqForm)
          piano_roll         the Piano Roll (TEventEditForm, caption "Piano roll - ...")
          playlist           the Playlist (TEventEditForm, caption "Playlist - ...")
          browser            the Browser (TSampleListForm)
The last four were added after the live test of 12-05: a plan's "Click the + at the Channel Rack's
bottom" had nowhere to point, and the check's repair round cost 2-3 s and dropped the target.

Keys (exact):
  menu.open                  an FL popup menu is open
  view.shown                 FL panels that are open out on screen, usable: ["mixer"] when the
                             Mixer's slot column is visible. FL's own "visible" list still says
                             "mixer" when the Mixer is shrunk to a bar (first live run, 2026-11-30).
"""
from __future__ import annotations

import threading

from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, Location, Target, now
from gnomon.platform import win
from gnomon.platform.winevents import DESTROY, HIDE, LOCATION, SHOW, WinEvents

POPUP = "TQuickPopupMenuWindow"
# FL's main panels: window class and, where two panels share a class, how the caption starts
PANELS = {"channel_rack": ("TStepSeqForm", ""), "browser": ("TSampleListForm", ""),
          "piano_roll": ("TEventEditForm", "piano roll"), "playlist": ("TEventEditForm", "playlist")}
_PRIVATE = str.maketrans("", "", "")


def _union(rects):
    rects = list(rects)
    if not rects:
        return None
    return (min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects))


def _area(r):
    return max(0, r[2] - r[0]) * max(0, r[3] - r[1])


class FlPanelsAdapter(BaseAdapter):
    name = "fl.panels"
    capabilities = Capabilities(state=True, locate="region", locate_ms=2, event_ms=1)

    def __init__(self) -> None:
        super().__init__()
        self.app: AppInfo | None = None
        self._popups: set[int] = set()
        self._poll: threading.Timer | None = None
        self._shown_timer: threading.Timer | None = None

    def matches(self, app: AppInfo) -> bool:
        return app.key == "fl"

    def start(self, app: AppInfo) -> Health:
        self.app = app
        self._popups = {w.hwnd for w in win.all_windows(app.pid) if w.cls == POPUP and _area(w.rect) > 0}
        self.publish({"menu.open": bool(self._popups), "view.shown": self._shown()}, "start")
        WinEvents.get().add(self._on_event)
        return Health()

    def stop(self) -> None:
        WinEvents.get().remove(self._on_event)
        if self._poll:
            self._poll.cancel()
        if self._shown_timer:
            self._shown_timer.cancel()

    def describe(self) -> list[KeySpec]:
        return [KeySpec("menu.open", "bool", "an FL popup menu is open"),
                KeySpec("view.shown", "list[str]", "FL panels open out on screen and usable (mixer)")]

    def pointing(self) -> list[str]:
        return ["FL controls are found on screen by vision inside the panel `within` names: the panel "
                "glows at once and a precise ring follows (about 1 s; at once on later runs). So label is "
                "the control as it reads on screen or in FL's hint bar (\"Slot 3\", \"Fruity Reeverb 2\", "
                "\"Wet\", \"Insert 2\"), role says what it is (slot, knob, strip, button, menu_item), and the "
                "caption says where it is, which vision also uses. Panels:",
                'within "toolbar": the top toolbars (Mixer, Channel Rack, Piano Roll, Playlist buttons, '
                'tempo, transport)',
                'within "mixer": the whole Mixer window',
                'within "mixer.strips": the Mixer\'s track strips (Master, Insert 1, Insert 2, ...)',
                'within "mixer.slots": the selected track\'s 10 effect slots, right side of the Mixer',
                'within "menu": the open popup menu (e.g. the plugin list after clicking a slot)',
                'within "plugin:<plugin name>": that plugin\'s window, e.g. plugin:Fruity Reeverb 2',
                'within "channel_rack": the Channel Rack (channel rows, their step buttons, the + at its bottom)',
                'within "piano_roll": the Piano Roll (its note grid, its toolbar and tools)',
                'within "playlist": the Playlist (tracks, patterns, its toolbar)',
                'within "browser": the Browser on the left (Packs, Plugin presets, samples)',
                "hover: FL's hint bar text for the control (a trailing * matches any ending, e.g. "
                '"Wet level*"); the highlight turns green when the mouse is on it.']

    # ── which panels are really usable ─────────────────────────────────────
    def _slot_panel(self, ws):
        mixer = next((w for w in ws if w.cls == "TFXForm" and _area(w.rect) > 0), None)
        if not mixer:
            return None, None
        inner = [w for w in ws if w.cls == "TVectorPanel" and w.parent == mixer.hwnd and _area(w.rect) > 0]
        return mixer, (max(inner, key=lambda w: w.rect[0]) if inner else None)

    def _shown(self) -> list[str]:
        if self.app is None:
            return []
        mixer, slots = self._slot_panel(win.all_windows(self.app.pid))
        ok = slots is not None and win.on_screen(slots.rect) and slots.size[1] >= 120
        return ["mixer"] if ok else []

    def _shown_soon(self) -> None:
        """Panel moves and resizes come in bursts: re-check once, 60 ms after the first."""
        if self._shown_timer and self._shown_timer.is_alive():
            return

        def run():
            self._shown_timer = None
            self.publish({"view.shown": self._shown()}, "event:layout", now())
        self._shown_timer = threading.Timer(0.06, run)
        self._shown_timer.daemon = True
        self._shown_timer.start()

    # FL doesn't always send a hide event when a menu closes (seen in M0), so while a
    # menu is open we also poll its visibility every 50 ms.
    def _on_event(self, event: int, hwnd: int, t: float) -> None:
        if self.app is None:
            return
        if event in (SHOW, HIDE, DESTROY, LOCATION) and win.pid_of(hwnd) == self.app.pid:
            self._shown_soon()
        if event == SHOW and win.class_of(hwnd) == POPUP and win.pid_of(hwnd) == self.app.pid:
            self._popups.add(hwnd)
            self.publish({"menu.open": True}, "event:show", t)
            self._schedule()
        elif event in (HIDE, DESTROY) and hwnd in self._popups:
            self._check(t, "event:hide")

    def _check(self, t: float, cause: str) -> None:
        self._popups = {h for h in self._popups
                        if win.user32.IsWindow(h) and win.user32.IsWindowVisible(h) and _area(win.rect_of(h)) > 0}
        self.publish({"menu.open": bool(self._popups)}, cause, t)

    def _schedule(self) -> None:
        if self._poll and self._poll.is_alive():
            return

        def tick():
            self._check(now(), "poll")
            self._poll = None
            if self._popups:
                self._schedule()
        self._poll = threading.Timer(0.05, tick)
        self._poll.daemon = True
        self._poll.start()

    # ── regions ─────────────────────────────────────────────────────────────
    def locate(self, target: Target) -> Location | None:
        if self.app is None or not target.within:
            return None
        ws = win.all_windows(self.app.pid)
        within = target.within
        rect = None
        mixer, slots = self._slot_panel(ws)
        if within == "toolbar":
            main = next((w for w in ws if w.cls == "TFruityLoopsMainForm"), None)
            if main:
                rect = _union(w.rect for w in ws if w.cls == "TQuickControlBar" and w.parent == main.hwnd
                              and _area(w.rect) > 0 and w.rect[1] <= main.rect[1] + 120)
        elif within == "mixer" and mixer:
            rect = mixer.rect
        elif within == "mixer.slots" and slots:
            rect = slots.rect
        elif within == "mixer.strips" and mixer:
            inner = [w for w in ws if w.cls == "TVectorPanel" and w.parent == mixer.hwnd and _area(w.rect) > 0]
            if inner:
                rect = max(inner, key=lambda w: w.size[0]).rect
        elif within == "menu":
            pops = [w for w in ws if w.cls == POPUP and _area(w.rect) > 0]
            if pops:
                rect = max(pops, key=lambda w: _area(w.rect)).rect
        elif within in PANELS:
            cls, prefix = PANELS[within]
            hits = [w for w in ws if w.cls == cls and _area(w.rect) > 0
                    and w.title.translate(_PRIVATE).strip().lower().startswith(prefix)]
            if hits:
                rect = max(hits, key=lambda w: _area(w.rect)).rect
        elif within.startswith("plugin:"):
            name = within.split(":", 1)[1].lower()
            hits = [w for w in ws if w.cls == "TPluginForm" and name in w.title.translate(_PRIVATE).lower()]
            if hits:
                rect = hits[0].rect
        if rect is None or _area(rect) == 0 or not win.on_screen(rect):
            return None
        return Location(rect=rect, precision="region", confidence=0.9, source=self.name)
