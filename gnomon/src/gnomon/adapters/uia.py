"""Windows UI Automation: exact pointing by name, the element under the mouse, and events.

All UIA calls run on one worker thread in the multi-threaded COM apartment (the main
thread is left alone for Qt). Hover lookups are coalesced: only the latest point counts.

Keys (exact):
  hover.label, hover.role, hover.rect   the element under the mouse (inside the app)
  tab.selected                          name of the most recently selected tab (Office: ribbon tab)
  menu.open, menu.name                  a menu or dropdown gallery is open, and its name
Generic keys, only for apps without their own adapter (Milestone 3, step 6):
  focus.name, focus.role, focus.value   the control with keyboard focus; value is its text, "on"/"off"
                                        for a toggle, True/False for a selectable item
  changed.name, changed.role,           the last control in the app whose value, toggle or selection
  changed.value                         changed (typing in a box, flipping a switch, picking an item)
"""
from __future__ import annotations

import queue
import sys
import threading
from concurrent.futures import Future

from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, Location, Target, now
from gnomon.platform import win

P_NAME, P_TYPE, P_RECT, P_OFFSCREEN, P_PID, P_CLASS = 30005, 30003, 30001, 30022, 30002, 30012
P_SEL_ISSELECTED = 30079
P_VALUE, P_RANGE_VALUE, P_TOGGLE = 30045, 30047, 30086
# "is the pattern there": a control without it still returns a default (a toggle reads "mixed")
HAS = {P_TOGGLE: 30041, P_SEL_ISSELECTED: 30036, P_VALUE: 30043, P_RANGE_VALUE: 30033}
TOGGLE = {0: "off", 1: "on", 2: "mixed"}
T_TABITEM = 50019
EV_MENU_OPENED, EV_MENU_CLOSED, EV_SELECTED = 20003, 20007, 20012
ROLE_TYPES = {"tab": {50019}, "button": {50000, 50031, 50011}, "list_item": {50007, 50011, 50000},
              "menu_item": {50011}}
TYPES = {50000: "button", 50002: "checkbox", 50003: "combobox", 50004: "edit", 50007: "list_item",
         50008: "list", 50009: "menu", 50011: "menu_item", 50019: "tab", 50020: "text",
         50025: "custom", 50026: "group", 50029: "cell", 50031: "split_button", 50033: "pane",
         50013: "radio", 50015: "slider", 50005: "link"}


MENU_POLL_S = 0.08
CONTAINERS = {50025, 50026, 50033}                  # custom, group, pane
WAY_IN_TYPES = {50000, 50011, 50031}                # button, menu item, split button
WAY_IN_LEVELS = 4


def _area(r) -> int:
    return max(0, r[2] - r[0]) * max(0, r[3] - r[1])


class UiaAdapter(BaseAdapter):
    name = "uia"
    capabilities = Capabilities(state=True, hover="any_point", locate="exact", locate_ms=40, event_ms=50)

    def __init__(self) -> None:
        super().__init__()
        self.app: AppInfo | None = None
        self.generic = False                          # set by the app: no adapter of its own
        self._pids: set[int] = set()
        self._jobs: queue.Queue = queue.Queue()
        self._hover_pt: tuple[int, int] | None = None
        self._hover_lock = threading.Lock()
        self._cache: dict[str, object] = {}          # label -> element, revalidated on use
        self._health = Health()
        self._menu_hwnds: set[int] = set()            # popup windows of the open menu
        self._ready = threading.Event()
        threading.Thread(target=self._run, name="uia", daemon=True).start()
        self._ready.wait(5)

    def matches(self, app: AppInfo) -> bool:
        return True

    def start(self, app: AppInfo) -> Health:
        self.app = app
        f: Future = Future()
        self._jobs.put(("start", app, f))
        try:
            return f.result(timeout=5)
        except Exception as e:
            return Health("degraded", f"accessibility start failed: {e!r}")

    def stop(self) -> None:
        self._jobs.put(("stop", None, None))
        self.app = None

    def describe(self) -> list[KeySpec]:
        keys = [KeySpec("hover.label", "str", "name of the control under the mouse"),
                KeySpec("hover.role", "str", "its type: button, tab, cell, ..."),
                KeySpec("hover.rect", "rect", "its screen rectangle"),
                KeySpec("tab.selected", "str", "the selected tab (in Office: the ribbon tab)"),
                KeySpec("menu.open", "bool", "a menu or dropdown is open"),
                KeySpec("menu.name", "str", "the open menu's name")]
        if self.generic:
            keys += [KeySpec("focus.name", "str", "name of the control with keyboard focus"),
                     KeySpec("focus.role", "str", "its type: edit, button, checkbox, list_item, ..."),
                     KeySpec("focus.value", "str", 'its value: the text in a box, "on"/"off" for a toggle '
                             'or switch, True/False for a selectable item'),
                     KeySpec("changed.name", "str", "name of the last control whose value, toggle or "
                             "selection changed (typing, flipping a switch, picking an item)"),
                     KeySpec("changed.role", "str", "its type"),
                     KeySpec("changed.value", "str", 'its new value (text, "on"/"off", True/False)')]
        return keys

    def pointing(self) -> list[str]:
        return ['target {label: "<exact name from the Controls list>", within: "ribbon"}: a ribbon tab or '
                'button. A ribbon button is only on screen while its tab is selected, so select the tab first.',
                'target {label: "<exact name>", within: "menu"}: an item in an open menu, dropdown or gallery. '
                'Only findable once that menu is open, so open it in the step before.',
                'target {label: "<exact name>"} with no within: any other named control in the window or a dialog.',
                'A control with no name in the Controls list (an icon, a canvas tool, a drawn item): give label as '
                'its tooltip or the text it shows, a role, and a caption that says where it is. Gnomon finds it on '
                'screen by vision (about 1 s), so prefer a named control when one fits.',
                'hover: the same exact names; the ring turns green when the control under the mouse has that name.']

    def digest(self, timeout: float = 3.0) -> list[tuple[str, str]]:
        """Named controls on screen in the app's windows: [(name, kind)], in reading order.
        Used by the planner, so targets use the exact names this app uses (language, version)."""
        f: Future = Future()
        self._jobs.put(("digest", None, f))
        try:
            return f.result(timeout=timeout)
        except Exception:
            return []

    def hover_at(self, x: int, y: int) -> None:
        with self._hover_lock:
            first = self._hover_pt is None
            self._hover_pt = (x, y)
        if first:
            self._jobs.put(("hover", None, None))

    def locate(self, target: Target) -> Location | None:
        f: Future = Future()
        self._jobs.put(("locate", target, f))
        try:
            return f.result(timeout=1.0)
        except Exception:
            return None

    # ── worker thread ──────────────────────────────────────────────────────
    def _run(self) -> None:
        sys.coinit_flags = 0                          # COINIT_MULTITHREADED, for this thread only
        import comtypes
        import comtypes.client
        comtypes.CoInitializeEx(0)
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        self.U = U
        self.uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
        cr = self.uia.CreateCacheRequest()
        for p in (P_NAME, P_TYPE, P_RECT, P_OFFSCREEN, P_PID, P_CLASS):
            cr.AddProperty(p)
        self.cr = cr
        self._handler = None
        self._ready.set()
        last_check = 0.0
        while True:
            try:
                kind, arg, fut = self._jobs.get(timeout=MENU_POLL_S if self._menu_hwnds else None)
            except queue.Empty:
                kind, arg, fut = "menu_check", None, None
            # a moving mouse keeps the queue busy, so the poll can't rely on the timeout alone
            if kind != "menu_check" and self._menu_hwnds and now() - last_check >= MENU_POLL_S:
                last_check = now()
                self._menu_check(None)
            if kind == "menu_check":
                last_check = now()
            try:
                if kind == "menu_check":
                    self._menu_check(arg)
                elif kind == "menu_track":
                    self._track_menu(arg)
                elif kind == "start":
                    fut.set_result(self._start(arg))
                elif kind == "stop":
                    self._unsubscribe()
                elif kind == "hover":
                    self._hover()
                elif kind == "locate":
                    fut.set_result(self._locate(arg))
                elif kind == "digest":
                    fut.set_result(self._digest())
            except Exception as e:
                if fut is not None and not fut.done():
                    fut.set_exception(e)

    def _start(self, app: AppInfo) -> Health:
        self._unsubscribe()
        self._cache.clear()
        self._menu_hwnds.clear()
        with self._lock:
            self._state.clear()                       # shared across tasks: drop the last app's values
        root = self.uia.ElementFromHandle(app.hwnd)
        self.root = root
        self._pids = win.window_pids(app.hwnd)
        # initial ribbon tab: the selected TabItem
        try:
            cond = self.uia.CreatePropertyCondition(P_TYPE, T_TABITEM)
            cr = self.uia.CreateCacheRequest()
            cr.AddProperty(P_NAME)
            cr.AddProperty(P_SEL_ISSELECTED)
            tabs = root.FindAllBuildCache(self.U.TreeScope_Descendants, cond, cr)
            for i in range(tabs.Length):
                el = tabs.GetElement(i)
                if el.GetCachedPropertyValue(P_SEL_ISSELECTED):
                    self.publish({"tab.selected": el.CachedName}, "start")
                    break
        except Exception:
            pass
        self.publish({"menu.open": False}, "start")
        self._subscribe(root)
        if self.generic:
            try:
                self._subscribe_generic(root)
            except Exception as e:                    # facts are a bonus: pointing still works
                return Health("degraded", f"focus and value events unavailable: {e!r}")
        return Health()

    def _subscribe(self, root) -> None:
        from comtypes import COMObject
        U = self.U
        adapter = self

        class Handler(COMObject):
            _com_interfaces_ = [U.IUIAutomationEventHandler]

            def HandleAutomationEvent(self, sender, event_id):
                t = now()
                try:
                    name = sender.CachedName or ""
                    ctype = sender.CachedControlType
                    pid = sender.CachedProcessId
                except Exception:
                    return 0
                if adapter.app is None:
                    return 0
                if event_id == EV_MENU_CLOSED:
                    # A closing menu is often already half gone: its process id can read as 0.
                    # So don't trust the event either way; re-check the popup we're tracking.
                    adapter._jobs.put(("menu_check", "closed_event", None))
                    return 0
                if pid not in adapter._pids:
                    return 0                          # another app's menu
                if event_id == EV_MENU_OPENED:
                    try:
                        r = sender.CachedBoundingRectangle
                        adapter._jobs.put(("menu_track", (r.left, r.top, r.right, r.bottom), None))
                    except Exception:
                        pass
                    adapter.publish({"menu.open": True, "menu.name": name}, "event:menu_opened", t)
                elif event_id == EV_SELECTED and ctype == T_TABITEM:
                    adapter.publish({"tab.selected": name}, "event:tab_selected", t)
                return 0

        self._handler = Handler()
        desktop = self.uia.GetRootElement()           # menus and galleries are separate top-level windows
        for ev in (EV_MENU_OPENED, EV_MENU_CLOSED):
            self.uia.AddAutomationEventHandler(ev, desktop, U.TreeScope_Subtree, self.cr, self._handler)
        self.uia.AddAutomationEventHandler(EV_SELECTED, root, U.TreeScope_Subtree, self.cr, self._handler)

    # Excel's chart gallery opens with a "menu opened" event but its "menu closed" event
    # didn't reach us in the first live run, so menu.open stuck at True. Like FL's menus:
    # remember the popup window the menu sits in, and poll its visibility while it's open.
    def _track_menu(self, rect) -> None:
        cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
        hwnd = win.window_at(cx, cy)
        root = win.root_of(hwnd) if hwnd else 0
        if root and self.app and win.pid_of(root) == self.app.pid and root != self.app.hwnd:
            self._menu_hwnds.add(root)                 # the worker now polls every MENU_POLL_S

    def _menu_check(self, why: str | None) -> None:
        if not self._menu_hwnds:
            # no popup window found for this menu: fall back to trusting the closed event
            if why == "closed_event" and self.snapshot().get("menu.open"):
                self.publish({"menu.open": False}, "event:menu_closed", now())
            return
        self._menu_hwnds = {h for h in self._menu_hwnds
                            if win.user32.IsWindow(h) and win.user32.IsWindowVisible(h)
                            and _area(win.rect_of(h)) > 0}
        if not self._menu_hwnds:
            self.publish({"menu.open": False}, "menu_gone", now())

    def _subscribe_generic(self, root) -> None:
        """Focus and value changes, for apps with no adapter of their own (docs/ARCHITECTURE.md, step 6)."""
        import ctypes
        from comtypes import COMObject
        U, adapter = self.U, self
        cr = self.uia.CreateCacheRequest()
        for p in (P_NAME, P_TYPE, P_PID, P_VALUE, P_RANGE_VALUE, P_TOGGLE, P_SEL_ISSELECTED, *HAS.values()):
            cr.AddProperty(p)
        self._gcr = cr

        class Focus(COMObject):
            _com_interfaces_ = [U.IUIAutomationFocusChangedEventHandler]

            def HandleFocusChangedEvent(self, sender):
                t = now()
                d = adapter._describe_el(sender)
                if d is not None:
                    adapter.publish({"focus.name": d[0], "focus.role": d[1], "focus.value": d[2]}, "event:focus", t)
                return 0

        class Changed(COMObject):
            _com_interfaces_ = [U.IUIAutomationPropertyChangedEventHandler]

            def HandlePropertyChangedEvent(self, sender, prop, value):
                t = now()
                d = adapter._describe_el(sender, prop, value)
                if d is not None:
                    adapter.publish({"changed.name": d[0], "changed.role": d[1], "changed.value": d[2]},
                                    "event:value", t)
                return 0

        self._focus_handler, self._changed_handler = Focus(), Changed()
        self.uia.AddFocusChangedEventHandler(cr, self._focus_handler)
        props = (ctypes.c_int * 4)(P_VALUE, P_RANGE_VALUE, P_TOGGLE, P_SEL_ISSELECTED)
        self.uia.AddPropertyChangedEventHandlerNativeArray(root, U.TreeScope_Subtree, cr, self._changed_handler,
                                                          props, 4)

    def _describe_el(self, el, prop: int | None = None, value=None):
        """(name, role, value) of an element in this app, or None."""
        try:
            if self.app is None or el.CachedProcessId not in self._pids:
                return None
            name, role = el.CachedName or "", TYPES.get(el.CachedControlType, "other")
        except Exception:
            return None
        if prop is not None and _plain(value) is not None:
            v = _plain(value)
            return name, role, TOGGLE.get(v, v) if prop == P_TOGGLE else v
        for p in (P_TOGGLE, P_SEL_ISSELECTED, P_VALUE, P_RANGE_VALUE):
            try:
                v = _plain(el.GetCachedPropertyValue(p)) if el.GetCachedPropertyValue(HAS[p]) else None
            except Exception:
                v = None
            if v is None or (p == P_VALUE and v == "" and role not in ("edit", "combobox")):
                continue
            if p == P_SEL_ISSELECTED and role not in ("list_item", "tab", "radio", "other", "custom"):
                continue
            return name, role, TOGGLE.get(v, v) if p == P_TOGGLE else v
        return name, role, None

    def _unsubscribe(self) -> None:
        if self._handler is not None:
            try:
                self.uia.RemoveAllEventHandlers()
            except Exception:
                pass
            self._handler = None

    def _hover(self) -> None:
        with self._hover_lock:
            pt, self._hover_pt = self._hover_pt, None
        if pt is None or self.app is None:
            return
        t = now()
        el = self.uia.ElementFromPointBuildCache(self.U.tagPOINT(*pt), self.cr)
        if el.CachedProcessId not in self._pids:
            return
        r = el.CachedBoundingRectangle
        # hover.class is for the run log only (a crash after hovering Excel's Formula Bar, 2026-12-02)
        self.publish({"hover.label": el.CachedName or "", "hover.role": TYPES.get(el.CachedControlType, "other"),
                      "hover.rect": (r.left, r.top, r.right, r.bottom), "hover.class": el.CachedClassName or ""},
                     "hover", t)

    DIGEST_MAX = 400
    DIGEST_KINDS = {"button", "split_button", "tab", "menu_item", "list_item", "checkbox", "combobox",
                    "edit", "cell", "menu", "list", "group", "text", "radio", "slider", "link"}

    def _digest(self) -> list[tuple[str, str]]:
        app = self.app
        if app is None:
            return []
        roots = [self.root] + [self.uia.ElementFromHandle(h) for h in win.top_windows(app.pid) if h != app.hwnd]
        cond = self.uia.CreateTrueCondition()
        seen, items = set(), []
        for root in roots:
            try:
                found = root.FindAllBuildCache(self.U.TreeScope_Descendants, cond, self.cr)
            except Exception:
                continue
            for i in range(found.Length):
                e = found.GetElement(i)
                try:
                    name = (e.CachedName or "").strip()
                    if not name or len(name) > 80 or e.CachedIsOffscreen:
                        continue
                    kind = TYPES.get(e.CachedControlType, "other")
                    if kind not in self.DIGEST_KINDS:
                        continue
                    r = e.CachedBoundingRectangle
                    if r.right - r.left < 2 or r.bottom - r.top < 2:
                        continue
                except Exception:
                    continue
                if kind == "cell":                    # thousands of cells: the sheet has its own adapter
                    continue
                if (name, kind) in seen:
                    continue
                seen.add((name, kind))
                items.append((r.top // 8, r.left, name, kind))
        items.sort()
        return [(n, k) for _, _, n, k in items[: self.DIGEST_MAX]]

    def _search_roots(self, within: str | None):
        """Where to look: popups for menus, the ribbon for ribbon targets, else the main window."""
        app = self.app
        if within == "menu":
            # Office galleries and menus are separate top-level windows of the same process
            wins = [h for h in win.top_windows(app.pid) if h != app.hwnd]
            return [self.uia.ElementFromHandle(h) for h in wins] + [self.root]
        if within == "ribbon":
            ribbon = self._cache.get("__ribbon__")
            if ribbon is None:
                cond = self.uia.CreatePropertyCondition(P_NAME, "Ribbon")
                ribbon = self.root.FindFirstBuildCache(self.U.TreeScope_Descendants, cond, self.cr)
                if ribbon is not None:
                    self._cache["__ribbon__"] = ribbon
            if ribbon is not None:
                return [ribbon]
        return [self.root]

    def _locate(self, target: Target) -> Location | None:
        if self.app is None or target.role == "range":
            return None
        if not target.label:                               # an area, not a control (12-05)
            return self._menu_area() if target.within == "menu" else None
        el = self._cache.get(target.label)
        if el is not None:
            loc = self._loc(el, current=True)
            if loc is not None:
                return loc
            self._cache.pop(target.label, None)
        cond = self.uia.CreatePropertyCondition(P_NAME, target.label)
        want = ROLE_TYPES.get(target.role or "")
        hidden = None
        for root in self._search_roots(target.within):
            try:
                found = root.FindAllBuildCache(self.U.TreeScope_Descendants, cond, self.cr)
            except Exception:
                continue
            best = None
            for i in range(found.Length):
                e = found.GetElement(i)
                t = e.CachedControlType
                # no role given: a control beats the group or pane that shares its name ("Font")
                good = t in want if want else t not in CONTAINERS
                if e.CachedIsOffscreen:
                    if hidden is None and good:
                        hidden = e
                    continue
                if best is None or good:
                    best = e
                if good:
                    break
            if best is not None:
                loc = self._loc(best, current=False)
                if loc is not None:
                    self._cache[target.label] = best
                    return loc
        if hidden is not None:
            return self._way_in(hidden, target.label)
        return None

    def _menu_area(self) -> Location | None:
        """The open menu or gallery as a region: the largest visible popup window of the app."""
        pops = [win.rect_of(h) for h in win.top_windows(self.app.pid) if h != self.app.hwnd]
        pops = [r for r in pops if r[2] - r[0] > 40 and r[3] - r[1] > 40 and win.on_screen(r)]
        if not pops:
            return None
        r = max(pops, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
        return Location(rect=r, precision="region", confidence=0.9, source=self.name)

    def _way_in(self, el, label: str) -> Location | None:
        """The target exists but is hidden (a gallery's later rows, Word's Title style): ring
        the nearest visible button that opens a container it's in. Office names that button
        after the container ("Styles" for the Styles gallery), or "More"."""
        walker = self.uia.ControlViewWalker
        names, a = {"More"}, el
        for _ in range(WAY_IN_LEVELS):
            try:
                a = walker.GetParentElement(a)
                if a is None:
                    return None
                if a.CurrentName:
                    names.add(a.CurrentName)
                kids = a.FindAllBuildCache(self.U.TreeScope_Children, self.uia.CreateTrueCondition(), self.cr)
            except Exception:
                return None
            for i in range(kids.Length):
                c = kids.GetElement(i)
                if c.CachedControlType in WAY_IN_TYPES and not c.CachedIsOffscreen and c.CachedName in names:
                    loc = self._loc(c, current=False)
                    if loc is not None:
                        return Location(rect=loc.rect, precision="exact", confidence=loc.confidence,
                                        source=self.name, note=f"{label} is hidden: open {c.CachedName} here first.")
        return None

    def _loc(self, el, current: bool) -> Location | None:
        try:
            r = el.CurrentBoundingRectangle if current else el.CachedBoundingRectangle
            off = el.CurrentIsOffscreen if current else el.CachedIsOffscreen
        except Exception:
            return None
        rect = (r.left, r.top, r.right, r.bottom)
        if off or rect[2] - rect[0] < 2 or rect[3] - rect[1] < 2 or not win.on_screen(rect):
            return None
        return Location(rect=rect, precision="exact", confidence=0.95, source=self.name)


def _plain(v):
    """A UIA property value as plain Python; None for "not supported" (a COM object) and the like."""
    if isinstance(v, bool) or isinstance(v, (int, float, str)):
        return v
    return None
