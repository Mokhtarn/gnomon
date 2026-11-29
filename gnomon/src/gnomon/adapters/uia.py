"""Windows UI Automation: exact pointing by name, the element under the mouse, and events.

All UIA calls run on one worker thread in the multi-threaded COM apartment (the main
thread is left alone for Qt). Hover lookups are coalesced: only the latest point counts.

Keys (exact):
  hover.label, hover.role, hover.rect   the element under the mouse (inside the app)
  tab.selected                          name of the most recently selected tab (Office: ribbon tab)
  menu.open, menu.name                  a menu or dropdown gallery is open, and its name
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
T_TABITEM = 50019
EV_MENU_OPENED, EV_MENU_CLOSED, EV_SELECTED = 20003, 20007, 20012
ROLE_TYPES = {"tab": {50019}, "button": {50000, 50031, 50011}, "list_item": {50007, 50011, 50000},
              "menu_item": {50011}}
TYPES = {50000: "button", 50002: "checkbox", 50003: "combobox", 50004: "edit", 50007: "list_item",
         50008: "list", 50009: "menu", 50011: "menu_item", 50019: "tab", 50020: "text",
         50025: "custom", 50026: "group", 50029: "cell", 50031: "split_button", 50033: "pane"}


class UiaAdapter(BaseAdapter):
    name = "uia"
    capabilities = Capabilities(state=True, hover="any_point", locate="exact", locate_ms=40, event_ms=50)

    def __init__(self) -> None:
        super().__init__()
        self.app: AppInfo | None = None
        self._jobs: queue.Queue = queue.Queue()
        self._hover_pt: tuple[int, int] | None = None
        self._hover_lock = threading.Lock()
        self._cache: dict[str, object] = {}          # label -> element, revalidated on use
        self._health = Health()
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
        return [KeySpec("hover.label", "str", "name of the control under the mouse"),
                KeySpec("hover.role", "str", "its type: button, tab, cell, ..."),
                KeySpec("hover.rect", "rect", "its screen rectangle"),
                KeySpec("tab.selected", "str", "the selected tab (in Office: the ribbon tab)"),
                KeySpec("menu.open", "bool", "a menu or dropdown is open"),
                KeySpec("menu.name", "str", "the open menu's name")]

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
        while True:
            kind, arg, fut = self._jobs.get()
            try:
                if kind == "start":
                    fut.set_result(self._start(arg))
                elif kind == "stop":
                    self._unsubscribe()
                elif kind == "hover":
                    self._hover()
                elif kind == "locate":
                    fut.set_result(self._locate(arg))
            except Exception as e:
                if fut is not None and not fut.done():
                    fut.set_exception(e)

    def _start(self, app: AppInfo) -> Health:
        self._unsubscribe()
        self._cache.clear()
        root = self.uia.ElementFromHandle(app.hwnd)
        self.root = root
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
                if adapter.app is None or pid != adapter.app.pid:
                    return 0                          # another app's menu
                if event_id == EV_MENU_OPENED:
                    adapter.publish({"menu.open": True, "menu.name": name}, "event:menu_opened", t)
                elif event_id == EV_MENU_CLOSED:
                    adapter.publish({"menu.open": False}, "event:menu_closed", t)
                elif event_id == EV_SELECTED and ctype == T_TABITEM:
                    adapter.publish({"tab.selected": name}, "event:tab_selected", t)
                return 0

        self._handler = Handler()
        desktop = self.uia.GetRootElement()           # menus and galleries are separate top-level windows
        for ev in (EV_MENU_OPENED, EV_MENU_CLOSED):
            self.uia.AddAutomationEventHandler(ev, desktop, U.TreeScope_Subtree, self.cr, self._handler)
        self.uia.AddAutomationEventHandler(EV_SELECTED, root, U.TreeScope_Subtree, self.cr, self._handler)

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
        if el.CachedProcessId != self.app.pid:
            return
        r = el.CachedBoundingRectangle
        self.publish({"hover.label": el.CachedName or "", "hover.role": TYPES.get(el.CachedControlType, "other"),
                      "hover.rect": (r.left, r.top, r.right, r.bottom)}, "hover", t)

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
        el = self._cache.get(target.label)
        if el is not None:
            loc = self._loc(el, current=True)
            if loc is not None:
                return loc
            self._cache.pop(target.label, None)
        cond = self.uia.CreatePropertyCondition(P_NAME, target.label)
        want = ROLE_TYPES.get(target.role or "")
        for root in self._search_roots(target.within):
            try:
                found = root.FindAllBuildCache(self.U.TreeScope_Descendants, cond, self.cr)
            except Exception:
                continue
            best = None
            for i in range(found.Length):
                e = found.GetElement(i)
                if e.CachedIsOffscreen:
                    continue
                if want and e.CachedControlType not in want and best is not None:
                    continue
                best = e
                if not want or e.CachedControlType in want:
                    break
            if best is not None:
                loc = self._loc(best, current=False)
                if loc is not None:
                    self._cache[target.label] = best
                    return loc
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
