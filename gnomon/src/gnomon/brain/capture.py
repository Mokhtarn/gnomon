"""Screenshot of one app window, for the planner.

Uses PrintWindow with "render full content", which asks the window itself to draw into
our bitmap. So it captures only that app, even if something else (a game, another window)
is on top of it, and never captures Gnomon's overlay. Falls back to grabbing the screen
area only when the window is in front and PrintWindow returned nothing.

The image is downscaled so its longest side is at most MAX_SIDE and sent as JPEG: fewer
image tokens and a smaller upload, which matters for the time to the first step.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import io
from dataclasses import dataclass

from PIL import Image

from gnomon.platform import win

MAX_SIDE = 1280
JPEG_QUALITY = 80

gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
user32 = win.user32
PW_RENDERFULLCONTENT = 2
DIB_RGB_COLORS, BI_RGB, SRCCOPY = 0, 0, 0x00CC0020

user32.GetWindowDC.restype = wt.HDC
user32.GetWindowDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, wt.LPVOID,
                            ctypes.POINTER(BITMAPINFOHEADER), wt.UINT]


@dataclass
class Shot:
    jpeg: bytes
    size: tuple[int, int]            # of the JPEG
    window_rect: tuple[int, int, int, int]   # physical screen pixels
    scale: float                     # JPEG pixel * (1/scale) = window pixel
    method: str                      # "printwindow" | "screen"


def _printwindow(hwnd: int, w: int, h: int) -> Image.Image | None:
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mem, bmp)
    try:
        if not user32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT):
            return None
        bih = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, BI_RGB, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        if not gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bih), DIB_RGB_COLORS):
            return None
        return Image.frombuffer("RGB", (w, h), buf.raw, "raw", "BGRX", 0, 1)
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(hwnd, hdc)


def _blank(img: Image.Image) -> bool:
    lo, hi = img.convert("L").resize((64, 64)).getextrema()
    return hi - lo < 8


def _app_area(hwnd: int) -> tuple[int, int, int, int]:
    """The main window plus the app's open menus, dropdowns and dialogs (separate windows),
    clipped to the screen."""
    pid = win.pid_of(hwnd)
    rects = [win.rect_of(hwnd)]
    for h in win.top_windows(pid):
        r = win.rect_of(h)
        if h != hwnd and r[2] - r[0] > 4 and r[3] - r[1] > 4 and win.on_screen(r):
            rects.append(r)
    vs = win.virtual_screen()
    return (max(vs[0], min(r[0] for r in rects)), max(vs[1], min(r[1] for r in rects)),
            min(vs[2], max(r[2] for r in rects)), min(vs[3], max(r[3] for r in rects)))


def grab(hwnd: int, in_front: bool | None = None) -> tuple[Image.Image, tuple[int, int, int, int], str] | None:
    """The app's pixels at full resolution: (image, its screen rect, method).
    In front (the normal case: you just pressed the hotkey in the app): grab the screen area of
    the app, including its open menus and dialogs. Gnomon's overlay is excluded from screen
    capture, so it never shows. Behind something: ask the window to draw itself (PrintWindow),
    which can't include its separate popup windows."""
    rect = win.rect_of(hwnd)
    if rect[2] - rect[0] < 50 or rect[3] - rect[1] < 50 or not win.on_screen(rect):
        return None                                   # minimised or off screen
    if in_front is None:                              # the caller knows best: at hotkey time the
        in_front = win.pid_of(win.foreground()) == win.pid_of(hwnd)   # app is in front, then the bar is
    img = None
    if in_front:
        import mss
        rect = _app_area(hwnd)
        with mss.mss() as s:
            g = s.grab({"left": rect[0], "top": rect[1], "width": rect[2] - rect[0], "height": rect[3] - rect[1]})
            img, method = Image.frombytes("RGB", g.size, g.bgra, "raw", "BGRX"), "screen"
    if img is None or _blank(img):
        rect = win.rect_of(hwnd)
        img, method = _printwindow(hwnd, rect[2] - rect[0], rect[3] - rect[1]), "printwindow"
    if img is None or _blank(img):
        return None
    return img, rect, method


def encode(img: Image.Image, max_side: int = MAX_SIDE) -> tuple[bytes, tuple[int, int], float]:
    """Downscale so the longest side is at most max_side, as JPEG: (bytes, size, scale)."""
    w, h = img.size
    scale = min(1.0, max_side / max(w, h))
    if scale < 1.0:
        img = img.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=JPEG_QUALITY)
    return out.getvalue(), img.size, scale


def capture(hwnd: int, in_front: bool | None = None) -> Shot | None:
    g = grab(hwnd, in_front)
    if g is None:
        return None
    img, rect, method = g
    jpeg, size, scale = encode(img)
    return Shot(jpeg, size, rect, scale, method)
