"""How long a screenshot for the planner takes: capture, downscale, encode.

  python screenshot_cost.py [n]

Measures the full primary screen and the current foreground window, each
downscaled so the long edge is at most 1568 px (larger images only cost more
tokens), encoded as PNG and as JPEG quality 80. Prints timings and sizes.
"""
import ctypes
import io
import sys
import time

import mss
from PIL import Image

from common import dpi_aware, stats_ms, window_rect

LONG_EDGE = 1568


def measure(box, n):
    cap, scale, png, jpg = [], [], [], []
    sizes = {}
    with mss.mss() as s:
        for _ in range(n):
            t = time.perf_counter()
            raw = s.grab(box)
            cap.append(time.perf_counter() - t)

            t = time.perf_counter()
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
            k = LONG_EDGE / max(img.size)
            if k < 1:
                img = img.resize((round(img.width * k), round(img.height * k)), Image.Resampling.BILINEAR)
            scale.append(time.perf_counter() - t)

            for fmt, bucket, kw in (("PNG", png, {"optimize": False, "compress_level": 1}),
                                    ("JPEG", jpg, {"quality": 80})):
                t = time.perf_counter()
                buf = io.BytesIO()
                img.save(buf, fmt, **kw)
                bucket.append(time.perf_counter() - t)
                sizes[fmt] = buf.tell()
    return {"capture": stats_ms(cap), "downscale": stats_ms(scale), "png": stats_ms(png),
            "jpeg": stats_ms(jpg), "size_kb": {k: round(v / 1024) for k, v in sizes.items()},
            "source": f"{box['width']}x{box['height']}", "sent": f"{img.width}x{img.height}"}


def main():
    dpi_aware()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    with mss.mss() as s:
        mon = s.monitors[1]
    l, t, r, b = window_rect(ctypes.windll.user32.GetForegroundWindow())
    for label, box in (("screen", mon), ("foreground window",
                                         {"left": l, "top": t, "width": r - l, "height": b - t})):
        res = measure(box, n)
        print(f"{label}: {res['source']} -> {res['sent']}, PNG {res['size_kb']['PNG']} KB, JPEG {res['size_kb']['JPEG']} KB")
        for k in ("capture", "downscale", "png", "jpeg"):
            print(f"  {k:<10} {res[k]}")


if __name__ == "__main__":
    main()
