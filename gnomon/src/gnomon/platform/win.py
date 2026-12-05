"""Small Win32 helpers (ctypes): windows, processes, cursor. Physical pixels throughout."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys
from dataclasses import dataclass
from pathlib import Path

WINDOWS = sys.platform == "win32"


class _Missing:
    """Stands in for a Windows DLL elsewhere, so modules import (and their pure logic can be
    tested) on any OS. Setting argtypes works; calling anything raises."""

    def __init__(self, name: str) -> None:
        object.__setattr__(self, "_name", name)

    def __getattr__(self, attr: str) -> "_Missing":
        return _Missing(f"{self._name}.{attr}")

    def __setattr__(self, attr, value) -> None:
        pass

    def __call__(self, *a, **k):
        raise OSError(f"{self._name} needs Windows")


def dll(name: str):
    try:
        return ctypes.WinDLL(name, use_last_error=True)
    except (AttributeError, OSError):
        return _Missing(name)


user32 = dll("user32")
kernel32 = dll("kernel32")

EnumProc = (ctypes.WINFUNCTYPE if hasattr(ctypes, "WINFUNCTYPE") else ctypes.CFUNCTYPE)(wt.BOOL, wt.HWND, wt.LPARAM)
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.EnumWindows.argtypes = [EnumProc, wt.LPARAM]
user32.EnumChildWindows.argtypes = [wt.HWND, EnumProc, wt.LPARAM]
user32.GetParent.restype = wt.HWND
user32.GetParent.argtypes = [wt.HWND]
user32.GetAncestor.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.WindowFromPoint.restype = wt.HWND
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindow.argtypes = [wt.HWND]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]

Rect = tuple[int, int, int, int]
OWN_PID = os.getpid()


def dpi_aware() -> None:
    """Per-monitor v2, so every coordinate is a physical pixel. Call before Qt starts."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass


@dataclass
class Win:
    hwnd: int
    cls: str
    title: str
    rect: Rect
    parent: int
    visible: bool

    @property
    def size(self) -> tuple[int, int]:
        return self.rect[2] - self.rect[0], self.rect[3] - self.rect[1]


def class_of(hwnd) -> str:
    b = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, b, 256)
    return b.value


def title_of(hwnd) -> str:
    b = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, b, 512)
    return b.value


def rect_of(hwnd) -> Rect:
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def info(hwnd) -> Win:
    return Win(hwnd=hwnd or 0, cls=class_of(hwnd), title=title_of(hwnd), rect=rect_of(hwnd),
               parent=user32.GetParent(hwnd) or 0, visible=bool(user32.IsWindowVisible(hwnd)))


def pid_of(hwnd) -> int:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


_exe_cache: dict[int, str] = {}


def exe_of_pid(pid: int) -> str:
    if pid in _exe_cache:
        return _exe_cache[pid]
    h = kernel32.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    name = ""
    if h:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            name = Path(buf.value).name
        kernel32.CloseHandle(h)
    if len(_exe_cache) > 512:
        _exe_cache.clear()
    _exe_cache[pid] = name
    return name


def exe_of(hwnd) -> str:
    return exe_of_pid(pid_of(hwnd))


def top_windows(pid: int | None = None, visible_only: bool = True) -> list[int]:
    out: list[int] = []

    @EnumProc
    def cb(h, _):
        if (pid is None or pid_of(h) == pid) and (not visible_only or user32.IsWindowVisible(h)):
            out.append(h)
        return True

    user32.EnumWindows(cb, 0)
    return out


def all_windows(pid: int, visible_only: bool = True) -> list[Win]:
    """Top-level windows of a process and all their descendants."""
    found: list[int] = []

    @EnumProc
    def child(h, _):
        found.append(h)
        return True

    for t in top_windows(pid, visible_only):
        found.append(t)
        user32.EnumChildWindows(t, child, 0)
    ws = [info(h) for h in found]
    return [w for w in ws if w.visible] if visible_only else ws


def window_pids(hwnd: int) -> set[int]:
    """The process of a window and of every window inside it. A store app's frame
    (ApplicationFrameHost) shows content that belongs to another process."""
    pids = {pid_of(hwnd)}

    @EnumProc
    def child(h, _):
        pids.add(pid_of(h))
        return True

    user32.EnumChildWindows(hwnd, child, 0)
    pids.discard(0)
    return pids


def foreground() -> int:
    return user32.GetForegroundWindow() or 0


def cursor() -> tuple[int, int]:
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def window_at(x: int, y: int) -> int:
    return user32.WindowFromPoint(wt.POINT(x, y)) or 0


def ancestors(hwnd: int) -> list[int]:
    chain = []
    while hwnd:
        chain.append(hwnd)
        hwnd = user32.GetParent(hwnd) or 0
    return chain


def root_of(hwnd: int) -> int:
    return user32.GetAncestor(hwnd, 2) or hwnd      # GA_ROOT


def main_window_of(exe_names: tuple[str, ...]) -> tuple[int, int, str] | None:
    """(hwnd, pid, title) of the largest visible titled top-level window of these exes."""
    names = {n.lower() for n in exe_names}
    best = None
    for h in top_windows():
        t = title_of(h)
        if not t:
            continue
        pid = pid_of(h)
        if exe_of_pid(pid).lower() not in names:
            continue
        l, tp, r, b = rect_of(h)
        area = (r - l) * (b - tp)
        if best is None or area > best[0]:
            best = (area, h, pid, t)
    return None if best is None else best[1:]


def contains(rect: Rect, x: int, y: int) -> bool:
    return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]


def virtual_screen() -> Rect:
    l, t = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    return (l, t, l + user32.GetSystemMetrics(78), t + user32.GetSystemMetrics(79))


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


_process_dpi: dict[int, int] = {}


def scale_rect(rect: Rect, origin: tuple[int, int], f: float) -> Rect:
    """Scale rect by f about origin (a monitor's top-left, which DPI scaling leaves in place)."""
    ox, oy = origin
    return (round(ox + (rect[0] - ox) * f), round(oy + (rect[1] - oy) * f),
            round(ox + (rect[2] - ox) * f), round(oy + (rect[3] - oy) * f))


def dpi_fix(hwnd) -> tuple[tuple[int, int], float]:
    """(monitor origin, factor) to turn an app's reported screen positions into real pixels.

    Excel's PointsToScreenPixels counts with the scaling Windows had when Excel started. If its
    window is now on a screen with another scaling (a 100% monitor plugged into a 125% laptop),
    every position comes back too big (x1.25) and the ring lands off to the right and below.
    Factor 1.0 whenever the two agree (one screen, or same scaling), so nothing changes there.
    """
    try:
        win_dpi = user32.GetDpiForWindow(wt.HWND(hwnd))
        pid = pid_of(hwnd)
        if pid not in _process_dpi:
            h = kernel32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return (0, 0), 1.0
            try:
                user32.GetSystemDpiForProcess.argtypes = [wt.HANDLE]
                _process_dpi[pid] = user32.GetSystemDpiForProcess(h)
            finally:
                kernel32.CloseHandle(h)
        app_dpi = _process_dpi[pid]
        if not win_dpi or not app_dpi or win_dpi == app_dpi:
            return (0, 0), 1.0
        user32.MonitorFromWindow.restype = wt.HANDLE
        user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
        mon = user32.MonitorFromWindow(wt.HWND(hwnd), 2)        # MONITOR_DEFAULTTONEAREST
        mi = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
        user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(_MONITORINFO)]
        if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return (0, 0), 1.0
        return (mi.rcMonitor.left, mi.rcMonitor.top), win_dpi / app_dpi
    except (AttributeError, OSError):
        return (0, 0), 1.0


def on_screen(rect: Rect, min_px: int = 4) -> bool:
    """True if at least a min_px square of rect is on the desktop (minimised windows sit at -32000)."""
    v = virtual_screen()
    return (min(rect[2], v[2]) - max(rect[0], v[0]) >= min_px and
            min(rect[3], v[3]) - max(rect[1], v[1]) >= min_px)


user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]


def bring_to_front(hwnd: int) -> bool:
    """Give a window keyboard focus. Windows only allows this to the process that received the
    last input (us, right after our hotkey); attaching to the foreground thread's input makes it
    reliable when that rule is applied strictly."""
    if user32.SetForegroundWindow(hwnd):
        return True
    fg = foreground()
    fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    me = kernel32.GetCurrentThreadId()
    attached = bool(fg_thread and fg_thread != me and user32.AttachThreadInput(me, fg_thread, True))
    try:
        user32.BringWindowToTop(hwnd)
        return bool(user32.SetForegroundWindow(hwnd))
    finally:
        if attached:
            user32.AttachThreadInput(me, fg_thread, False)
