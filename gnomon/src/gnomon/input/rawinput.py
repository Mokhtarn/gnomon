"""Mouse, keyboard and global hotkeys through Raw Input, on one thread.

Raw Input is a notification, not a hook: the system never waits for us, so a busy
Python process can't stall the user's mouse (the problem with low-level hooks).
It gives:
  on_action(kind, t)    button down/up and key down: "the user just acted"
  on_move(x, y, t)      cursor position, at most every MOVE_EVERY_S (for hover lookups)
  on_hotkey(name)       registered global hotkeys
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
from typing import Callable

from gnomon.core.types import now
from gnomon.platform import win
from gnomon.platform.win import cursor, user32

kernel32 = win.dll("kernel32")
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

WM_INPUT, WM_HOTKEY, WM_CLOSE, WM_DESTROY, WM_TIMER = 0x00FF, 0x0312, 0x0010, 0x0002, 0x0113
WM_APP_HOTKEY = 0x8000 + 1          # WM_APP + 1: (un)register a temporary hotkey on the input thread
TEMP_ID0 = 100                      # ids of temporary hotkeys start here
RID_INPUT, RIM_TYPEMOUSE, RIM_TYPEKEYBOARD = 0x10000003, 0, 1
RIDEV_INPUTSINK = 0x00000100
HWND_MESSAGE = wt.HWND(-3)
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
MOVE_EVERY_S = 0.015

BUTTONS = {0x1: "left_down", 0x2: "left_up", 0x4: "right_down", 0x8: "right_up",
           0x10: "middle_down", 0x20: "middle_up", 0x400: "wheel"}


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD), ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]


class RAWMOUSE(ctypes.Structure):
    _fields_ = [("usFlags", wt.USHORT), ("_pad", wt.USHORT), ("usButtonFlags", wt.USHORT),
                ("usButtonData", wt.USHORT), ("ulRawButtons", wt.ULONG), ("lLastX", wt.LONG),
                ("lLastY", wt.LONG), ("ulExtraInformation", wt.ULONG)]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", wt.USHORT), ("Flags", wt.USHORT), ("Reserved", wt.USHORT),
                ("VKey", wt.USHORT), ("Message", wt.UINT), ("ExtraInformation", wt.ULONG)]


class _DATA(ctypes.Union):
    _fields_ = [("mouse", RAWMOUSE), ("keyboard", RAWKEYBOARD)]


class RAWINPUT(ctypes.Structure):
    _fields_ = [("header", RAWINPUTHEADER), ("data", _DATA)]


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT), ("dwFlags", wt.DWORD), ("hwndTarget", wt.HWND)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT), wt.UINT]
user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wt.UINT, wt.UINT]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, wt.LPVOID]
kernel32.GetModuleHandleW.restype = wt.HMODULE


def parse_hotkey(spec: str) -> tuple[int, int]:
    """'ctrl+alt+g' -> (modifiers, virtual key)."""
    mods, vk = MOD_NOREPEAT, 0
    for part in spec.lower().split("+"):
        part = part.strip()
        if part == "ctrl":
            mods |= MOD_CONTROL
        elif part == "alt":
            mods |= MOD_ALT
        elif part == "shift":
            mods |= MOD_SHIFT
        elif len(part) == 1:
            vk = ord(part.upper())
        elif part == "space":
            vk = 0x20
        elif part in ("esc", "escape"):
            vk = 0x1B
        elif part.startswith("f") and part[1:].isdigit():
            vk = 0x70 + int(part[1:]) - 1
        else:
            raise ValueError(f"unknown key {part!r} in hotkey {spec!r}")
    return mods, vk


class Input:
    def __init__(self, on_action: Callable[[str, float], None], on_move: Callable[[int, int, float], None],
                 on_hotkey: Callable[[str], None], hotkeys: dict[str, str]):
        self._on_action, self._on_move, self._on_hotkey = on_action, on_move, on_hotkey
        self._hotkeys = hotkeys
        self._ids: dict[int, str] = {}
        self._temp: dict[str, tuple[int, str]] = {}          # name -> (id, spec)
        self.failed_hotkeys: list[str] = []
        self.hwnd = None
        self._last_move = 0.0
        self._last_pos = (-1, -1)
        ready = threading.Event()
        threading.Thread(target=self._run, args=(ready,), name="rawinput", daemon=True).start()
        ready.wait(2)

    def stop(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    def set_temporary(self, name: str, spec: str, on: bool) -> None:
        """Register (or drop) a hotkey only for a while, e.g. Esc while the command bar is open:
        a registered hotkey reaches us even when the bar didn't get keyboard focus, and the app
        never sees the key. Any thread; Windows needs the window's own thread to do it."""
        if name not in self._temp:
            self._temp[name] = (TEMP_ID0 + len(self._temp), spec)
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP_HOTKEY, self._temp[name][0], 1 if on else 0)

    def _run(self, ready: threading.Event) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        self._proc = WNDPROC(self._wndproc)                  # keep alive
        wc = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName="GnomonInput")
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, "GnomonInput", "Gnomon input", 0, 0, 0, 0, 0,
                                           HWND_MESSAGE, None, hinst, None)
        devs = (RAWINPUTDEVICE * 2)(RAWINPUTDEVICE(1, 2, RIDEV_INPUTSINK, self.hwnd),
                                    RAWINPUTDEVICE(1, 6, RIDEV_INPUTSINK, self.hwnd))
        user32.RegisterRawInputDevices(devs, 2, ctypes.sizeof(RAWINPUTDEVICE))
        for i, (name, spec) in enumerate(self._hotkeys.items(), start=1):
            mods, vk = parse_hotkey(spec)
            if user32.RegisterHotKey(self.hwnd, i, mods, vk):
                self._ids[i] = name
            else:
                self.failed_hotkeys.append(spec)
        user32.SetTimer(self.hwnd, 1, 30, None)              # trailing move after throttling
        ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_INPUT:
                self._raw(lparam)
            elif msg == WM_TIMER:
                self._emit_move(now())
                return 0
            elif msg == WM_HOTKEY:
                name = self._ids.get(wparam)
                if name:
                    self._on_hotkey(name)
                return 0
            elif msg == WM_APP_HOTKEY:
                self._toggle_temporary(int(wparam), bool(lparam))
                return 0
            elif msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _toggle_temporary(self, hid: int, on: bool) -> None:
        name, spec = next(((n, s) for n, (i, s) in self._temp.items() if i == hid), (None, ""))
        if name is None:
            return
        if on and hid not in self._ids:
            mods, vk = parse_hotkey(spec)
            if user32.RegisterHotKey(self.hwnd, hid, mods, vk):
                self._ids[hid] = name
        elif not on and hid in self._ids:
            user32.UnregisterHotKey(self.hwnd, hid)
            del self._ids[hid]

    def _raw(self, lparam) -> None:
        t = now()
        ri = RAWINPUT()
        size = wt.UINT(ctypes.sizeof(ri))
        if user32.GetRawInputData(lparam, RID_INPUT, ctypes.byref(ri), ctypes.byref(size),
                                  ctypes.sizeof(RAWINPUTHEADER)) in (0, 0xFFFFFFFF):
            return
        if ri.header.dwType == RIM_TYPEMOUSE:
            flags = ri.data.mouse.usButtonFlags
            for bit, name in BUTTONS.items():
                if flags & bit:
                    self._on_action("mouse:" + name, t)
            if t - self._last_move >= MOVE_EVERY_S:
                self._emit_move(t)
        elif ri.header.dwType == RIM_TYPEKEYBOARD:
            kb = ri.data.keyboard
            if not kb.Flags & 1:                              # RI_KEY_BREAK = key up
                self._on_action(f"key:{kb.VKey:#04x}", t)

    def _emit_move(self, t: float) -> None:
        pos = cursor()
        if pos != self._last_pos:
            self._last_move, self._last_pos = t, pos
            self._on_move(pos[0], pos[1], t)
