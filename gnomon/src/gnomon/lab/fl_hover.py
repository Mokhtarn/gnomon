"""FL labels for vision scoring, from a hover session (docs/ARCHITECTURE.md, step 1).

Windows can't see inside FL, so the true answer comes from FL itself: you hover over controls,
FL's hint bar names each one, and this records where your mouse was. It follows Gnomon's run log
(Gnomon must be running and connected to FL), so it doesn't compete for FL's MIDI port.

A sample is kept when the hint names something new and the mouse then stays still for STILL_S
(so the point really is on that control). Each kept sample saves a picture of FL's window.
Narrations ("Undone: ...", "Dragging ...") and values-only hints are skipped.

Output (local only): lab/vision_set/fl_<n>.png and entries {image, app: "fl", label, point}
appended to set.json. Scored by vision_eval: right when the model's box contains the point
and isn't huge.

    python -m gnomon.lab.fl_hover            (Ctrl+C to stop)
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from gnomon.platform import win

RUNS = Path(__file__).resolve().parents[3] / "runs"
OUT = Path(__file__).parent / "vision_set"
STILL_S = 0.35
STILL_PX = 4
SKIP = re.compile(r"^(undone|redone|dragging|loading|saving|opening)\b", re.I)


def _latest_run() -> Path:
    return max((d for d in RUNS.iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime)


def _label(hint: str) -> str:
    """'Wet level: 91%' -> 'Wet level'. The value changes; the control's name doesn't."""
    return hint.split(":", 1)[0].strip() if ":" in hint else hint.strip()


def main() -> None:
    from gnomon.brain.capture import grab
    win.dpi_aware()
    m = win.main_window_of(("FL64.exe", "FL64 (scaled).exe"))
    if not m:
        raise SystemExit("FL Studio isn't open.")
    hwnd = m[0]
    log = _latest_run() / "events.jsonl"
    print(f"Following {log}. Hover over FL's controls, pausing a moment on each. Ctrl+C to stop.")
    path = OUT / "set.json"
    OUT.mkdir(exist_ok=True)
    items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    done = {t["label"] for t in items if t["app"] == "fl"}
    n = sum(1 for t in items if t["app"] == "fl")
    with open(log, encoding="utf-8") as f:
        f.seek(0, 2)
        try:
            while True:
                line = f.readline()
                if not line:
                    time.sleep(0.03)
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                hint = (ev.get("changed") or {}).get("hover.label") if ev.get("kind") == "change" else None
                if not hint or SKIP.match(hint):
                    continue
                if time.perf_counter() - ev.get("t", 0) > 0.3:
                    continue                                   # an old line: the mouse has moved on
                label = _label(hint)
                if not label or label in done or len(label) > 60:
                    continue
                pt = win.cursor()
                time.sleep(STILL_S)
                p2 = win.cursor()
                if abs(p2[0] - pt[0]) > STILL_PX or abs(p2[1] - pt[1]) > STILL_PX:
                    continue                                   # moved on: not sure which control it was
                if win.pid_of(win.foreground()) != win.pid_of(hwnd):
                    continue
                g = grab(hwnd, in_front=True)
                if g is None:
                    continue
                img, area, _ = g
                n += 1
                name = f"fl_{n}.png"
                img.save(OUT / name)
                items.append({"image": name, "app": "fl", "label": label, "role": "",
                              "point": [p2[0] - area[0], p2[1] - area[1]]})
                path.write_text(json.dumps(items, indent=1), encoding="utf-8")
                done.add(label)
                print(f"{n:3} {label!r} at {p2}")
        except KeyboardInterrupt:
            print(f"{n} FL targets in {path}")


if __name__ == "__main__":
    main()
