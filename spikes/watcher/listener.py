"""Gnomon watcher test: one timeline of FL Studio state and Windows input.

Sources, all stamped with time.time() so they share one clock:
  fl     JSON lines from the FL Studio probe script (UDP :47800, or the
         %TEMP%\\gnomon_probe.jsonl fallback file)
  win    window events from FL Studio: created/shown/hidden/destroyed,
         menus opening and closing, dialogs, title changes; plus foreground
         changes from any app
  mouse  button presses anywhere, with the window under the cursor
  key    keys pressed while FL Studio is in front. Typing is never logged:
         only F-keys, navigation keys, and letters/digits held with Ctrl/Alt.

Usage:  python listener.py <run-name>      (Ctrl+C to stop)
Output: runs/<run-name>/timeline.jsonl
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

PORT = 47800
FALLBACK_FILE = Path(os.environ.get("TEMP", ".")) / "gnomon_probe.jsonl"
FL_EXES = ("FL64.exe", "FL64 (scaled).exe")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WinEventProc = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND,
                                  wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)
HookProc = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)

user32.SetWinEventHook.restype = wt.HANDLE
user32.SetWinEventHook.argtypes = [wt.DWORD, wt.DWORD, wt.HMODULE, WinEventProc,
                                   wt.DWORD, wt.DWORD, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HANDLE
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HookProc, wt.HINSTANCE, wt.DWORD]
user32.CallNextHookEx.restype = LRESULT
user32.CallNextHookEx.argtypes = [wt.HANDLE, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.WindowFromPoint.restype = wt.HWND
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.GetAncestor.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetAsyncKeyState.restype = ctypes.c_short
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


WIN_EVENTS = {
    0x0003: "foreground",
    0x0004: "menu_start", 0x0005: "menu_end",
    0x0006: "menu_popup_start", 0x0007: "menu_popup_end",
    0x0010: "dialog_start", 0x0011: "dialog_end",
    0x8000: "create", 0x8001: "destroy", 0x8002: "show", 0x8003: "hide",
    0x800C: "name_change",
}
MOUSE_MSGS = {0x0201: "left", 0x0204: "right", 0x0207: "middle"}
NAMED_KEYS = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x1B: "Esc",
              0x20: "Space", 0x21: "PageUp", 0x22: "PageDown", 0x23: "End",
              0x24: "Home", 0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down",
              0x2D: "Insert", 0x2E: "Delete"}
OBJID_WINDOW = 0
GA_ROOT = 2

events: "queue.Queue[dict]" = queue.Queue()
fl_pids: set[int] = set()


def emit(src, kind, **data):
    rec = {"t": time.time(), "src": src, "kind": kind}
    rec.update(data)
    events.put(rec)


def window_info(hwnd):
    if not hwnd:
        return {}
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    title = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, title, 512)
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return {"hwnd": hex(hwnd), "class": cls.value, "title": title.value,
            "rect": [r.left, r.top, r.right, r.bottom]}


def window_pid(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def find_fl_pids():
    pids = set()
    for exe in FL_EXES:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) > 1 and parts[1].isdigit():
                pids.add(int(parts[1]))
    return pids


# ── hooks (must run on the thread that pumps messages) ───────────────────────

@WinEventProc
def on_win_event(hook, event, hwnd, id_object, id_child, thread, ms_time):
    if id_object != OBJID_WINDOW or id_child != 0:
        return
    name = WIN_EVENTS.get(event)
    if not name:
        return
    pid = window_pid(hwnd) if hwnd else 0
    if name != "foreground" and pid not in fl_pids:
        return
    emit("win", name, fl=pid in fl_pids, **window_info(hwnd))


@HookProc
def on_mouse(n_code, w_param, l_param):
    if n_code == 0 and w_param in MOUSE_MSGS:
        info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
        pt = wt.POINT(info.pt.x, info.pt.y)
        root = user32.GetAncestor(user32.WindowFromPoint(pt), GA_ROOT)
        emit("mouse", "down", button=MOUSE_MSGS[w_param], x=pt.x, y=pt.y,
             fl=window_pid(root) in fl_pids, window=window_info(root))
    return user32.CallNextHookEx(None, n_code, w_param, l_param)


def held(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


@HookProc
def on_key(n_code, w_param, l_param):
    if n_code == 0 and w_param in (0x0100, 0x0104):            # WM_KEYDOWN / WM_SYSKEYDOWN
        fg = user32.GetForegroundWindow()
        if window_pid(fg) in fl_pids:
            vk = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents.vkCode
            ctrl, alt, shift = held(0x11), held(0x12), held(0x10)
            name = None
            if 0x70 <= vk <= 0x87:
                name = f"F{vk - 0x6F}"
            elif vk in NAMED_KEYS:
                name = NAMED_KEYS[vk]
            elif (ctrl or alt) and (0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A):
                name = chr(vk)
            if name:
                emit("key", "down", key=name, ctrl=ctrl, alt=alt, shift=shift)
    return user32.CallNextHookEx(None, n_code, w_param, l_param)


# ── FL Studio probe input ────────────────────────────────────────────────────

def pid_watcher():
    # Off the hook thread: tasklist takes ~100-300 ms, and Windows silently
    # removes low-level hooks whose thread stops answering in time.
    while True:
        fl_pids.update(find_fl_pids())
        time.sleep(2.0)


def udp_reader():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", PORT))
    while True:
        data, _ = sock.recvfrom(65535)
        add_fl_line(data.decode("utf-8", "replace"), "udp")


def file_reader():
    pos = FALLBACK_FILE.stat().st_size if FALLBACK_FILE.exists() else 0
    while True:
        if FALLBACK_FILE.exists():
            size = FALLBACK_FILE.stat().st_size
            if size > pos:
                with open(FALLBACK_FILE, encoding="utf-8") as f:
                    f.seek(pos)
                    for line in f:
                        add_fl_line(line, "file")
                    pos = f.tell()
        time.sleep(0.01)


def add_fl_line(line, via):
    line = line.strip()
    if not line:
        return
    try:
        rec = json.loads(line)
    except ValueError:
        rec = {"src": "fl", "kind": "raw", "text": line, "t": None}
    rec["recv_t"] = time.time()
    rec["via"] = via
    if rec.get("t") is None:
        rec["t"] = rec["recv_t"]
    events.put(rec)


def short(rec):
    src, kind = rec["src"], rec["kind"]
    if src == "fl" and kind == "state":
        return f"[{rec.get('cause')}] " + json.dumps(rec.get("changed"), ensure_ascii=False)[:160]
    if src == "fl":
        rest = {k: v for k, v in rec.items() if k not in ("t", "src", "kind", "recv_t", "via")}
        return json.dumps(rest, ensure_ascii=False)[:160]
    if src == "mouse":
        return f"{rec['button']} @ {rec['x']},{rec['y']} on {rec['window'].get('title', '')!r}"
    if src == "key":
        mods = "+".join(m for m in ("ctrl", "alt", "shift") if rec[m])
        return f"{mods + '+' if mods else ''}{rec['key']}"
    return f"{rec.get('class', '')} {rec.get('title', '')!r}"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out_dir = Path(__file__).parent / "runs" / sys.argv[1]
    out_dir.mkdir(parents=True, exist_ok=True)
    out = open(out_dir / "timeline.jsonl", "a", encoding="utf-8")

    fl_pids.update(find_fl_pids())
    print(f"FL Studio processes: {sorted(fl_pids) or 'none yet (start FL first for window events)'}")
    threading.Thread(target=pid_watcher, daemon=True).start()
    threading.Thread(target=udp_reader, daemon=True).start()
    threading.Thread(target=file_reader, daemon=True).start()

    hooks = [user32.SetWinEventHook(lo, hi, None, on_win_event, 0, 0, 0)
             for lo, hi in ((0x0003, 0x0007), (0x0010, 0x0011), (0x8000, 0x8003), (0x800C, 0x800C))]
    module = kernel32.GetModuleHandleW(None)
    ll_hooks = [user32.SetWindowsHookExW(14, on_mouse, module, 0),
                user32.SetWindowsHookExW(13, on_key, module, 0)]
    if not all(hooks) or not all(ll_hooks):
        sys.exit(f"hook install failed (error {ctypes.get_last_error()})")
    emit("listener", "start", fl_pids=sorted(fl_pids))
    print(f"Recording to {out_dir / 'timeline.jsonl'}. Ctrl+C to stop.")

    msg = wt.MSG()
    t0 = time.time()
    try:
        while True:
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):   # PM_REMOVE
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            while not events.empty():
                rec = events.get()
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(f"{rec['t'] - t0:8.3f}  {rec['src']:<8} {rec['kind']:<18} {short(rec)}")
            out.flush()
            time.sleep(0.002)
    except KeyboardInterrupt:
        emit("listener", "stop")
        while not events.empty():
            out.write(json.dumps(events.get(), ensure_ascii=False) + "\n")
    finally:
        out.close()
        for h in hooks:
            user32.UnhookWinEvent(h)
        for h in ll_hooks:
            user32.UnhookWindowsHookEx(h)


if __name__ == "__main__":
    main()
