"""Shared helpers for the Milestone 0 measurement scripts."""
import ctypes
import ctypes.wintypes as wt
import json
import statistics
import threading
import time
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

RUNS = Path(__file__).parent / "runs"

APPS = {  # short name -> process image names
    "excel": ("EXCEL.EXE",),
    "word": ("WINWORD.EXE",),
    "fl": ("FL64.exe", "FL64 (scaled).exe"),
}


def dpi_aware():
    """Per-monitor v2, so every coordinate we see is a physical pixel."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass


def run_dir(*parts):
    d = RUNS.joinpath(*parts)
    d.mkdir(parents=True, exist_ok=True)
    return d


def stats_ms(samples_s):
    ms = sorted(s * 1000 for s in samples_s)
    if not ms:
        return {"n": 0}
    return {"n": len(ms), "median": round(statistics.median(ms), 2),
            "p95": round(ms[min(len(ms) - 1, int(len(ms) * 0.95))], 2),
            "max": round(ms[-1], 2), "min": round(ms[0], 2)}


def save_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


# ── windows ──────────────────────────────────────────────────────────────────

user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def exe_of(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return pid.value, ""
    buf = ctypes.create_unicode_buffer(1024)
    n = wt.DWORD(1024)
    kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    kernel32.CloseHandle(h)
    return pid.value, Path(buf.value).name


def window_rect(hwnd):
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def title_of(hwnd):
    b = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, b, 512)
    return b.value


def app_windows(app):
    """Visible, titled top-level windows of an app, largest first."""
    names = {n.lower() for n in APPS[app]}
    found = []

    @EnumProc
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and title_of(hwnd):
            pid, exe = exe_of(hwnd)
            if exe.lower() in names:
                l, t, r, b = window_rect(hwnd)
                found.append({"hwnd": hwnd, "pid": pid, "title": title_of(hwnd),
                              "rect": (l, t, r, b), "area": (r - l) * (b - t)})
        return True

    user32.EnumWindows(cb, 0)
    return sorted(found, key=lambda w: -w["area"])


def main_window(app):
    wins = app_windows(app)
    if not wins:
        raise SystemExit(f"{app} is not running (or has no visible window).")
    return wins[0]


# ── clicks (low-level mouse hook on its own thread) ──────────────────────────

class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


LRESULT = ctypes.c_ssize_t
HookProc = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.restype = wt.HANDLE
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HookProc, wt.HINSTANCE, wt.DWORD]
user32.CallNextHookEx.restype = LRESULT
user32.CallNextHookEx.argtypes = [wt.HANDLE, ctypes.c_int, wt.WPARAM, wt.LPARAM]
kernel32.GetModuleHandleW.restype = wt.HMODULE


class ClickRecorder:
    """Records left-button down/up times (perf_counter) and positions.
    Measurement only: the user's clicks always pass through unchanged."""

    def __init__(self):
        self.clicks = []          # (t_down, x, y)
        self.ups = []             # t_up
        self._ready = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()
        self._ready.wait(2)

    def _run(self):
        @HookProc
        def on_mouse(n, w, l):
            if n == 0 and w in (0x0201, 0x0202):
                info = ctypes.cast(l, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                if w == 0x0201:
                    self.clicks.append((time.perf_counter(), info.pt.x, info.pt.y))
                else:
                    self.ups.append(time.perf_counter())
            return user32.CallNextHookEx(None, n, w, l)

        self._proc = on_mouse
        user32.SetWindowsHookExW(14, on_mouse, kernel32.GetModuleHandleW(None), 0)
        self._ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def last_click_before(self, t, window_s=2.0):
        """Most recent click (down or up, whichever is later but before t)."""
        cands = [c[0] for c in self.clicks if c[0] <= t] + [u for u in self.ups if u <= t]
        if not cands:
            return None
        c = max(cands)
        return c if t - c <= window_s else None


# ── screenshots ──────────────────────────────────────────────────────────────

def crop(rect, path, pad=6):
    """Save a screenshot of rect (l, t, r, b) with a little padding, for checking by eye."""
    import mss
    import mss.tools
    l, t, r, b = rect
    box = {"left": int(l) - pad, "top": int(t) - pad,
           "width": max(1, int(r - l) + 2 * pad), "height": max(1, int(b - t) + 2 * pad)}
    with mss.MSS() as s:
        img = s.grab(box)
        mss.tools.to_png(img.rgb, img.size, output=str(path))
