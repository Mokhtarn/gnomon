"""Windows' own window events (SetWinEventHook, out of context) on one shared thread.

Delivers (event, hwnd, t) for whole windows only: foreground changes, show, hide,
destroy, name change and move/resize. Measured at ~1 ms after the fact in Milestone 0.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
from typing import Callable

from gnomon.core.types import now
from gnomon.platform.win import user32

FOREGROUND, DESTROY, SHOW, HIDE, LOCATION, NAME = 0x0003, 0x8001, 0x8002, 0x8003, 0x800B, 0x800C
NAMES = {FOREGROUND: "foreground", DESTROY: "destroy", SHOW: "show", HIDE: "hide",
         LOCATION: "location", NAME: "name"}

WinEventProc = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)
user32.SetWinEventHook.restype = wt.HANDLE
user32.SetWinEventHook.argtypes = [wt.DWORD, wt.DWORD, wt.HMODULE, WinEventProc, wt.DWORD, wt.DWORD, wt.DWORD]

Listener = Callable[[int, int, float], None]


class WinEvents:
    _instance: "WinEvents | None" = None

    @classmethod
    def get(cls) -> "WinEvents":
        if cls._instance is None:
            cls._instance = WinEvents()
        return cls._instance

    def __init__(self) -> None:
        self._listeners: list[Listener] = []
        self._lock = threading.Lock()
        ready = threading.Event()
        threading.Thread(target=self._run, args=(ready,), name="winevents", daemon=True).start()
        ready.wait(2)

    def add(self, fn: Listener) -> None:
        with self._lock:
            self._listeners.append(fn)

    def remove(self, fn: Listener) -> None:
        with self._lock:
            if fn in self._listeners:
                self._listeners.remove(fn)

    def _run(self, ready: threading.Event) -> None:
        @WinEventProc
        def cb(_hook, event, hwnd, id_object, id_child, _thread, _time):
            if id_object != 0 or id_child != 0 or not hwnd:     # whole windows only (not the cursor, carets...)
                return
            t = now()
            with self._lock:
                ls = list(self._listeners)
            for fn in ls:
                try:
                    fn(event, hwnd, t)
                except Exception:
                    pass

        self._cb = cb                                            # keep the callback alive
        flags = 0x0000 | 0x0002                                  # OUTOFCONTEXT | SKIPOWNPROCESS
        user32.SetWinEventHook(FOREGROUND, FOREGROUND, None, cb, 0, 0, flags)
        user32.SetWinEventHook(DESTROY, HIDE, None, cb, 0, 0, flags)
        user32.SetWinEventHook(LOCATION, NAME, None, cb, 0, 0, flags)
        ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
