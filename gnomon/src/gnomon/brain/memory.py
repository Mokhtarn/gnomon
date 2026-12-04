"""Follow-up memory (decision 95): what the user asked for in this window in the last few
minutes, how it ended, the steps they did and the facts that changed (before -> after). The
planner gets it with the next request, so "do the same for C", "undo that", "make it bigger"
and "no, blue" (sent while a task is running) can be planned.

Kept in memory only: quitting Gnomon forgets it. Scoped to one app window (one document) and
WINDOW_S; a request in another window gets nothing.

Lifecycle (driven by app.py):
  begin(app, window, request, facts)   a request was sent; ends a task still open as interrupted
  progress(done_captions, total)       the engine moved on (accumulates across re-plans)
  end(outcome, facts)                  finished, stopped, ended with a note, couldn't plan
  drop()                               the planner asked a question: the answer is a new request
  note(app, window, q, a)              a question asked in the popup: a note on the current or last task
  follow(kind, data, engine)           the engine's step / task_stop / task_done records -> the above
  for_request(app, window)             the text block for the planner
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

WINDOW_S = 15 * 60          # how long a finished task counts as "earlier in this session"
MAX_EPISODES = 3            # shown per request
MAX_KEPT = 10
MAX_CHANGES = 12
MAX_STEPS = 10
MAX_VALUE = 60
MAX_NOTES = 3               # popup questions kept per episode
NOTE_CHARS = 160
# keys that change with the mouse, the window or the plan itself: never "what the task changed"
NOISE = ("hover.", "window.", "menu.", "tab.", "focus.", "read.", "view.", "plugin.focused",
         "transport.", "excel.busy")
# where the user ended up: shown even when unchanged, so "it" and "that" can be resolved
ANCHORS = ("selection.range", "cell.address", "sheet.name", "selection.text", "channel.selected_name",
           "mixer.selected_name", "changed.name")


@dataclass
class Episode:
    app: str
    window: int
    request: str
    t_start: float
    before: dict[str, Any]
    steps: list[str] = field(default_factory=list)
    total: int = 0
    outcome: str = ""
    t_end: float | None = None
    changes: list[tuple[str, Any, Any]] = field(default_factory=list)
    anchors: dict[str, Any] = field(default_factory=dict)
    compared: bool = False      # facts at the end were known (not after an app switch)
    notes: list[tuple[str, str]] = field(default_factory=list)   # popup questions asked meanwhile: (q, a)

    @property
    def open(self) -> bool:
        return self.t_end is None


def _v(x: Any) -> str:
    s = json.dumps(x, ensure_ascii=False, default=str)
    return s if len(s) <= MAX_VALUE else s[:MAX_VALUE] + "..."


def _noise(key: str) -> bool:
    return key.startswith(NOISE)


def diff(before: dict[str, Any], after: dict[str, Any]) -> list[tuple[str, Any, Any]]:
    """(key, before, after) for each fact the task changed. A list of the same length shows
    only its changed positions (mixer.slots[3]), so one new plugin isn't lost in truncation."""
    out = []
    for k in sorted(set(before) | set(after)):
        if _noise(k):
            continue
        a, b = before.get(k), after.get(k)
        if a == b:
            continue
        if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            out += [(f"{k}[{i}]", x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y]
        else:
            out.append((k, a, b))
    return out[:MAX_CHANGES]


def _ago(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)} s ago"
    return f"{int(seconds // 60)} min ago"


class SessionMemory:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.episodes: list[Episode] = []
        self._lock = threading.Lock()

    @property
    def current(self) -> Episode | None:
        return self.episodes[-1] if self.episodes and self.episodes[-1].open else None

    def begin(self, app: str, window: int, request: str, facts: dict[str, Any]) -> None:
        with self._lock:
            cur = self.current
            if cur is not None:
                same = cur.app == app and cur.window == window
                if not cur.total:
                    where = " while Gnomon was planning it"
                elif len(cur.steps) >= cur.total:
                    where = " after its last step, while Gnomon checked the result"
                else:
                    where = f" at step {len(cur.steps) + 1} of {cur.total}"
                self._close(cur, f"interrupted{where} by the next request", facts if same else None)
            self.episodes.append(Episode(app=app, window=window, request=request, t_start=self.clock(),
                                         before=dict(facts)))
            del self.episodes[:-MAX_KEPT]

    def progress(self, done: list[str], total: int) -> None:
        """Captions of the steps done in the plan now running. Re-plans (look, goal, Reroute,
        repair) restart the engine's count, so captions are merged in order, not replaced."""
        with self._lock:
            cur = self.current
            if cur is None:
                return
            for c in done:
                if c not in cur.steps:
                    cur.steps.append(c)
            cur.total = max(total, len(cur.steps))

    def end(self, outcome: str, facts: dict[str, Any] | None) -> None:
        with self._lock:
            if self.current is not None:
                self._close(self.current, outcome, facts)

    def drop(self) -> None:
        with self._lock:
            if self.current is not None:
                self.episodes.pop()

    def note(self, app: str, window: int, question: str, answer: str) -> None:
        """A question asked in the popup (decision 100): not an episode of its own (no task paused
        or reopened), but a note on the task running or last finished in this window, so the next
        plan knows what was asked. With no task yet, it's kept as a question-only entry."""
        with self._lock:
            mine = [e for e in self.episodes if e.app == app and e.window == window]
            if mine and (mine[-1].open or self.clock() - mine[-1].t_end <= WINDOW_S):
                mine[-1].notes.append((question, answer))
                del mine[-1].notes[:-MAX_NOTES]
                return
            t = self.clock()
            self.episodes.append(Episode(app=app, window=window, request=question, t_start=t, before={},
                                         outcome="a question in the popup, not a task", t_end=t,
                                         notes=[(question, answer)]))
            del self.episodes[:-MAX_KEPT]

    def follow(self, kind: str, data: dict, engine) -> None:
        """The engine's own records, on its thread: entering step i means steps before i are
        done; task_stop is the user's Stop; task_done ends with or without a note."""
        r = engine.recipe
        if r is None or kind not in ("step", "task_stop", "task_done"):
            return
        captions = [engine.fmt(s.caption) for s in r.steps]
        if kind == "step":
            self.progress(captions[: data.get("index", 0)], len(captions))
        elif kind == "task_stop":
            at = data.get("at_step", 0)
            self.progress(captions[:at], len(captions))
            self.end(f"stopped by the user at step {at + 1} of {len(captions)}", dict(engine.state))
        else:
            self.progress(captions, len(captions))
            note = getattr(engine, "_done_note", None)
            outcome = "finished" if not note else f"ended: {note[0]}" + (f" ({note[1][:120]})" if note[1] else "")
            self.end(outcome, dict(engine.state))

    def _close(self, ep: Episode, outcome: str, facts: dict[str, Any] | None) -> None:
        ep.outcome, ep.t_end = outcome, self.clock()
        if facts is not None:
            ep.compared = True
            ep.changes = diff(ep.before, facts)
            ep.anchors = {k: facts[k] for k in ANCHORS if facts.get(k) not in (None, "", [])}

    def recent(self, app: str, window: int) -> list[Episode]:
        now = self.clock()
        with self._lock:
            eps = [e for e in self.episodes if not e.open and e.app == app and e.window == window
                   and now - e.t_end <= WINDOW_S]
        return eps[-MAX_EPISODES:]

    def for_request(self, app: str, window: int) -> str:
        eps = self.recent(app, window)
        if not eps:
            return ""
        now = self.clock()
        lines = ["Earlier in this session, in this window (oldest first; the screenshot and facts now "
                 "are the truth, since an earlier change may have been undone since):"]
        for n, e in enumerate(eps, 1):
            lines.append(f"{n}. {_ago(now - e.t_end)}: {e.request!r} ({e.outcome})")
            if e.steps:
                shown = e.steps[:MAX_STEPS] + (["..."] if len(e.steps) > MAX_STEPS else [])
                lines.append("   steps the user did: " + " -> ".join(shown))
            if e.changes:
                lines.append("   facts it changed: " + "; ".join(f"{k} {_v(a)} -> {_v(b)}" for k, a, b in e.changes))
            elif e.compared and e.steps:
                lines.append("   facts it changed: none that the fact list tracks")
            if e.anchors:
                lines.append("   afterwards: " + "; ".join(f"{k} = {_v(v)}" for k, v in e.anchors.items()))
            for q, a in e.notes:
                lines.append(f"   asked in the question popup: {_cut(q)!r} -> answered: {_cut(a)!r}")
        return "\n".join(lines)


def _cut(s: str) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= NOTE_CHARS else s[:NOTE_CHARS - 3].rsplit(" ", 1)[0] + "..."
