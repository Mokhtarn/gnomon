"""Record what the planner would see in an app right now, for replayed planner runs.

    uv run python -m gnomon.lab.record excel excel_sales
    uv run python -m gnomon.lab.record word word_report
    uv run python -m gnomon.lab.record fl fl_project4

Attaches the app's adapters (as starting a task does), waits for their first state, captures
the app window, and saves gnomon/lab/contexts/<name>/ (git-ignored: it holds a screenshot).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from gnomon.app import APPS, STACKS
from gnomon.brain.context import gather
from gnomon.core.types import AppInfo
from gnomon.engine.recipe import load_all
from gnomon.platform import win

CONTEXTS = Path(__file__).resolve().parent / "contexts"


def record(app_key: str, name: str) -> Path:
    label, exes = APPS[app_key]
    found = win.main_window_of(exes)
    if not found:
        raise SystemExit(f"{label} isn't open")
    hwnd, pid, title = found
    app = AppInfo(exe=win.exe_of_pid(pid), pid=pid, hwnd=hwnd, title=title)
    adapters = []
    for cls in STACKS[app_key]:
        a = cls()
        h = a.start(app)
        print(f"  {a.name}: {h.status} {h.reason}")
        if h.status == "down":
            print(f"    fix: {h.fix}")
            continue
        adapters.append(a)
    time.sleep(1.0)                                     # first state from every adapter
    facts = {}
    for a in adapters:
        facts.update(a.snapshot())
    recipes = [{"id": r.id, "title": r.title} for r in load_all().values() if r.app == app_key]
    ctx = gather(app_key, hwnd, title, adapters, facts, recipes)
    for a in adapters:
        a.stop()
    out = CONTEXTS / name
    ctx.save(out)
    print(f"saved {out}")
    print(f"  facts: {len(ctx.facts)}, catalogue: {len(ctx.catalog)}, controls: {len(ctx.controls)}, "
          f"screenshot: {ctx.image_size} ({len(ctx.image or b'') // 1024} KB), gather ms: {ctx.gather_ms}")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in APPS:
        raise SystemExit(__doc__)
    win.dpi_aware()
    record(sys.argv[1], sys.argv[2])
