"""Replay a recorded Milestone 0 FL timeline (spikes/watcher/runs/<run>/timeline.jsonl)
through the same FL mapping the live adapter uses, into an Engine. No FL needed.

Each record becomes what the live system would have produced:
  fl state/project      -> Change via adapters.fl.mapping
  win show/hide (FL)    -> menu.open, from FL's popup menu windows (TQuickPopupMenuWindow)
  win foreground        -> window.foreground_app ("fl" or the other exe)
  mouse down / key down -> Engine.on_input
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from gnomon.adapters.fl.mapping import map_record
from gnomon.core.types import Change

# Committed copy of the Milestone 0 recordings, with other apps' window titles and
# classes blanked (privacy); the originals in spikes/watcher/runs stay local.
M0_RUNS = Path(__file__).resolve().parents[3] / "tests" / "data" / "fl_replay"
POPUP = "TQuickPopupMenuWindow"


def records(run: str | Path) -> Iterator[dict]:
    p = Path(run)
    if not p.suffix:
        p = M0_RUNS / str(run) / "timeline.jsonl"
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


class FlReplayer:
    """Turns M0 records into engine events; keeps the adapter-side state between runs."""

    def __init__(self, engine):
        self.engine = engine
        self.fl_state: dict = {}
        self.popups: set[str] = set()
        self.t = 0.0

    def clock(self) -> float:
        return self.t

    pending_close: float | None = None

    def feed(self, rec: dict) -> None:
        t = rec.get("t") or self.t
        if self.pending_close is not None and t >= self.pending_close:
            self.t = self.pending_close
            self.pending_close = None
            if not self.popups:
                self._emit(self.t, {"menu.open": False}, [], "replay:click_closes_menu")
        self.t = t
        src, kind = rec.get("src"), rec.get("kind")
        if src == "fl":
            changed, removed = map_record(rec, self.fl_state)
            if "view.visible" in changed:
                # M0 recorded no panel sizes; the Mixer was always open out in those sessions
                changed["view.shown"] = ["mixer"] if "mixer" in (changed["view.visible"] or []) else []
            self._emit(t, changed, removed, f"fl:{kind}")
        elif src == "win" and rec.get("fl") and kind in ("show", "hide", "destroy"):
            # destroyed windows have no class any more: track popups by handle
            if kind == "show" and rec.get("class") == POPUP:
                self.popups.add(rec.get("hwnd"))
            elif kind != "show":
                self.popups.discard(rec.get("hwnd"))
            self._emit(t, {"menu.open": bool(self.popups)}, [], f"win:{kind}")
        elif src == "win" and kind == "foreground":
            self._emit(t, {"window.foreground_app": "fl" if rec.get("fl") else (rec.get("exe") or "other")},
                       [], "win:foreground")
        elif src in ("mouse", "key") and kind == "down":
            self.engine.on_input(f"{src}:{rec.get('button') or rec.get('key')}", t)
            # The M0 recorder missed most popup hides. A click anywhere closes FL's menus
            # (on an item, or outside), so close them here; the live adapter polls visibility.
            if src == "mouse" and self.popups:
                self.popups.clear()
                self.pending_close = t + 0.03
        self.engine.tick(t)

    def _emit(self, t, changed, removed, cause):
        changed = {k: v for k, v in changed.items() if self.fl_state.get(k) != v}
        removed = [k for k in removed if k in self.fl_state]
        if not changed and not removed:
            return
        self.fl_state.update(changed)
        for k in removed:
            self.fl_state.pop(k, None)
        self.engine.on_change(Change(t=t, changed=changed, removed=removed, cause=cause, source="replay"))

    def run(self, run: str | Path, until: float | None = None) -> None:
        for rec in records(run):
            if until is not None and (rec.get("t") or 0) > until:
                break
            self.feed(rec)
