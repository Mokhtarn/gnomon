"""List every Windows window FL Studio owns, with class, title and rectangle.

Answers: are the Mixer, Channel Rack and plugin windows real windows whose
position Windows can tell us, or is FL one big canvas?

Usage:  python fl_windows.py [label]      (run with FL open in the state to inspect)
Output: printed tree + runs/probes/fl_windows_<label>.json
"""
import ctypes
import ctypes.wintypes as wt
import json
import subprocess
import sys
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]


def fl_pids():
    pids = set()
    for exe in ("FL64.exe", "FL64 (scaled).exe"):
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) > 1 and parts[1].isdigit():
                pids.add(int(parts[1]))
    return pids


def info(hwnd):
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    title = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, title, 512)
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return {"hwnd": hex(hwnd), "class": cls.value, "title": title.value,
            "visible": bool(user32.IsWindowVisible(hwnd)),
            "rect": [r.left, r.top, r.right, r.bottom]}


def children(hwnd):
    found = []

    @EnumProc
    def cb(child, _):
        if user32.GetParent(child) == hwnd:       # direct children only; recurse ourselves
            found.append(child)
        return True

    user32.EnumChildWindows(hwnd, cb, 0)
    return [dict(info(c), children=children(c)) for c in found]


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else "snapshot"
    pids = fl_pids()
    if not pids:
        sys.exit("FL Studio is not running.")
    tops = []

    @EnumProc
    def cb(hwnd, _):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            tops.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    tree = [dict(info(h), children=children(h)) for h in tops]

    def show(node, depth):
        if not node["visible"]:
            return 0
        r = node["rect"]
        print(f"{'  ' * depth}{node['class']:<28} {node['title'][:40]!r:<42} "
              f"{r[2] - r[0]}x{r[3] - r[1]} @ {r[0]},{r[1]}")
        return 1 + sum(show(c, depth + 1) for c in node["children"])

    shown = sum(show(n, 0) for n in tree)

    def count(nodes):
        return sum(1 + count(n["children"]) for n in nodes)

    print(f"\n{shown} visible windows shown, {count(tree)} total (hidden ones are in the JSON)")
    out = Path(__file__).parent / "runs" / "probes"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"fl_windows_{label}.json").write_text(json.dumps(tree, indent=1), encoding="utf-8")
    print(f"saved {out / f'fl_windows_{label}.json'}")


if __name__ == "__main__":
    main()
