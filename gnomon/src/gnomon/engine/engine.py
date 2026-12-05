"""The step engine: one recipe at a time, driven only by neutral state changes.

It never knows which adapter a key came from, and it never calls an adapter
directly: changes arrive on its queue, views go to the stage, locate requests go
to the locator, whose answers come back on the queue.

Step rules (docs/ARCHITECTURE.md, and the off-script decisions from 2026-11-03):
- Advance at once when the current step's `done_when` holds.
- Skip ahead when a later step's `done_when` holds (different route, already done).
- Step back when an earlier `hold` step stops holding for longer than GRACE_S
  (the menu closed without a choice, the mixer was closed).
- Known mistakes show a short correction while their condition holds.
- A change to a `watch` key that no step or mistake explains is a detour: amber, with
  Resume (back to this plan) and Reroute (the user asks for a new plan from here, via
  on_continue("reroute")). Nothing is pushed at the user, and nothing is re-planned
  unasked (decision 77).
- When the user leaves the app, guidance pauses quietly and comes back by itself.
- While a menu is open (menu.open), a screenshot-checked step is never assumed done and
  the goal isn't checked: the user is still choosing (live run 2, decision 78).
- An explore step (decision 106) is a choice of taste: the user tries options for as long as
  they like. Nothing they change is a detour, it's never assumed done after a pause or checked
  by screenshot, and only the card's "Use this one" (done_clicked) finishes it. The state
  never skips past an explore step not chosen yet; while on one, a later step counts as done
  only if it became true during the choice (the user moved on), not if it already was.

After the last step (decisions 71 and 72, mode "checking" while it's decided):
- A look step hands back to the planner (on_continue("look")), which writes the rest.
- Otherwise the goal is checked: a goal on facts that holds means Done at once. One that
  doesn't hold gets GOAL_GRACE_S to settle, then a screenshot check (on_goal_check); a plan
  without a fact goal goes straight to the screenshot check.
- A goal that isn't met continues quietly: "Not quite: one more step", and the planner
  writes the rest from the app as it is (on_continue("goal")). Never a Resume press.
- Hand-written recipes started from the picker have no request to re-plan: the callbacks
  say no, and the task is Done as before.
"""
from __future__ import annotations

import queue
import re
import threading
from typing import Any, Callable, Protocol

from gnomon.core.types import Change, Location, Target, now
from gnomon.engine.conditions import Context
from gnomon.engine.recipe import Recipe, Step

GRACE_S = 0.4            # how long an earlier step must stay undone before stepping back
DONE_LINGER_S = 8.0      # the recap stays this long
ACTION_WINDOW_S = 5.0    # an action older than this is not "the action that did it"
SETTLE_S = 0.8           # a screenshot-checked step is assumed done this long after the user's last action
GOAL_GRACE_S = 0.6       # a fact goal that's false after the last step gets this long to come true
NUDGE_IDLE_S = 6.0       # on a Done / Use this one step: acted, then idle this long -> the card says it waits
PREVIEW_DELAY_S = 0.35   # after a new pick, before Hear it plays it (the preset is still loading)
MENU_WAIT_S = 20.0       # the longest a check waits for an open menu to close (menu.open can stick)


class StageLike(Protocol):
    def show(self, view: dict) -> None: ...


class LocatorLike(Protocol):
    def request(self, seq: int, target: Target, app: str) -> None: ...
    def cancel(self) -> None: ...
    def confirm(self, target: Target, app: str, hover_rect) -> None: ...
    def hovered(self, target: Target, label: str | None, matches: bool, hover_rect=None) -> None: ...


_FIELD = re.compile(r"\{([A-Za-z_][\w.]*)\}")


class Engine:
    def __init__(self, stage: StageLike, locator: LocatorLike | None = None,
                 record: Callable[..., None] | None = None, clock: Callable[[], float] = now):
        self.stage, self.locator, self.clock = stage, locator, clock
        self._rec = record or (lambda kind, **d: None)
        self.q: queue.Queue = queue.Queue()
        self.state: dict[str, Any] = {}
        self.recipe: Recipe | None = None
        self.mode = "idle"                      # idle | step | done
        self.pos = 0
        self.baselines: dict[int, dict] = {}
        self.params: dict[str, Any] = {}
        self.mistake: str | None = None
        self._mistake_keys: set[str] = set()      # keys the active mistake explains
        self.detour: str | None = None
        self.away = False
        self.on_target = False
        self.ring: Location | None = None
        self.region: Location | None = None
        self._looking: tuple[int, str] = (-1, "")  # (step_seq, "searching"/"missed"): the card's locating line
        self.step_seq = 0
        self.view_seq = 0
        self._regress: tuple[int, float] | None = None
        self._broke: dict[int, float] = {}       # hold step -> when it stopped holding
        self._was_held: dict[int, bool] = {}
        self._done_at = 0.0
        self._chosen: set[int] = set()          # explore steps the user pressed "Use this one" on
        # Hear it (decision 109): the app's adapters can play the current choice; once pressed on
        # an explore step, every new pick there plays by itself
        self.can_preview = False
        self.on_preview: Callable[[float], None] | None = None       # (delay s) -> the app plays it
        self._hear_key: tuple | None = None
        self._actions: list[tuple[float, str]] = []
        self._step_t = 0.0                       # when the current step was entered
        self._nudged = False                     # the card is pointing out its Done / Use this one button
        self._settle_at: float | None = None
        self.on_assumed: Callable[[int, Step], None] | None = None   # -> background screenshot check
        # after the last step; each returns True if it took the job (it answers later on the
        # queue: goal_result, or a new plan), False if it can't (then the task is just Done)
        self.on_goal_check: Callable[[int, str], bool] | None = None      # (check seq, goal source)
        self.on_continue: Callable[[str, str], bool] | None = None        # ("goal" | "look" | "reroute", note)
        # the running plan's declared reads (name -> path), {} when none: the app passes them
        # to the adapters, which publish read.<name> facts (decision 79)
        self.on_reads: Callable[[dict], None] | None = None
        self._reads_now: dict[str, str] = {}
        self.checking: str | None = None        # goal_wait | goal_model | continuing | looking
        self.check_note = ""
        self.check_seq = 0
        self._check_since = 0.0
        self._goal_grace = GOAL_GRACE_S
        self._goal_base: dict[str, Any] = {}     # state when the task started (goal baselines)
        self._done_note: tuple[str, str] | None = None
        self._pending_timing: dict | None = None
        self.timings: list[dict] = []
        self.history: list[dict] = []          # step entries, for tests and the recap

    # ── thread entry points: everything goes through the queue ──────────────
    def post(self, kind: str, *args) -> None:
        self.q.put((kind, args))

    def run_forever(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                kind, args = self.q.get(timeout=0.05)
            except queue.Empty:
                self.tick(self.clock())
                continue
            try:
                getattr(self, "on_" + kind)(*args)
            except Exception as e:                # never let one bad event kill the engine
                self._rec("engine_error", event=kind, error=repr(e))
            self.tick(self.clock())

    # ── events ──────────────────────────────────────────────────────────────
    def on_change(self, ch: Change) -> None:
        for k in ch.removed:
            self.state.pop(k, None)
        self.state.update(ch.changed)
        self._rec("change", t=ch.t, source=ch.source, cause=ch.cause, changed=ch.changed,
                  removed=ch.removed)
        if self.mode == "checking":
            # the goal may come true while it's being checked (facts settling, the user finishing)
            if self.checking in ("goal_wait", "goal_model") and self._goal_holds():
                self._complete(ch.t)
                self._push()
            return
        if self.mode != "step":
            return
        self._params()
        before = (self.pos, self.mode)
        dirty = self._resync(ch.t)
        moved = (self.pos, self.mode) != before
        dirty |= self._mistakes()
        dirty |= self._away()
        if "hover.label" in ch.changed:
            dirty |= self._hover()
        if self._exploring() and self.step.track in ch.changed:
            dirty = True                            # the card's "Now: ..." follows the choice
            if self._hear_key == (self.recipe.id, self.pos) and self.on_preview:
                self.on_preview(PREVIEW_DELAY_S)    # a new preset: let it load, then play it
        if not moved and self.mode == "step" and self.detour is None and not self._exploring():
            explained = self._mistake_keys
            hits = [k for k in ch.changed if k in self.recipe.watch and k not in explained]
            if hits:
                self.detour = hits[0]
                self._rec("detour", key=hits[0], value=ch.changed[hits[0]])
                dirty = True
        if dirty or moved:
            self._push()

    def on_input(self, kind: str, t: float) -> None:
        self._actions.append((t, kind))
        if len(self._actions) > 64:
            del self._actions[:32]
        if self._nudged:                         # working again: the reminder steps back
            self._nudged = False
            self._push()
        # a screenshot-checked step: assume it's done once the user has acted and paused
        if self.step is not None and self.step.check == "model" and not self.away:
            self._settle_at = t + SETTLE_S

    def on_done_clicked(self) -> None:
        """The card's button: Done on a screenshot-checked step, Use this one on an explore step."""
        s = self.step
        if s is None:
            return
        if s.explore:
            self._choose(self.clock())
        elif s.check == "model":
            self._assume_done(self.clock())

    def on_hear(self) -> None:
        """The card's Hear it: play the current choice now, and each new pick on this step."""
        if not self._exploring() or not self.on_preview:
            return
        self._hear_key = (self.recipe.id, self.pos)
        self._rec("hear", step=self.step.id, value=self._track_value(self.step))
        self.on_preview(0.0)
        self._push()

    def _choose(self, t: float) -> None:
        """The user keeps what they picked on an explore step: on to the next step."""
        i, s = self.pos, self.step
        self._chosen.add(i)
        self._rec("chosen", step=s.id, index=i, value=self._track_value(s))
        if i == len(self.recipe.steps) - 1:
            if self.recipe.partial:
                self._wait_for_steps(t)
            else:
                self._finish(t)
        else:
            self._enter(i + 1, t, "chosen")
            self._resync(t)
        self._push()

    def on_verify(self, index: int, ok: bool, reason: str = "") -> None:
        """Result of the background screenshot check of step `index`."""
        self._rec("verify", index=index, ok=ok, reason=reason)
        if ok or self.recipe is None or index >= len(self.recipe.steps):
            return
        if self.mode in ("done", "checking"):
            self._end_checking()
            self.mode = "step"
        if self.mode != "step" or index > self.pos:
            return
        self._enter(index, self.clock(), "back")
        self.mistake = reason or "That didn't seem to work. Try this step again."
        self._push()

    def on_plan(self, recipe: Recipe) -> None:
        """A plan that is still streaming gets steps, or is replaced (repair round, re-plan).
        Keeps the user's position; the re-sync places them on the right step."""
        if self.mode == "checking" and self.recipe is not None and recipe.id == self.recipe.id:
            return                                  # the same plan again: it's already finished
        if self.recipe is None or self.mode != "step" or recipe.id != self.recipe.id:
            self.on_start(recipe)
            return
        t = self.clock()
        waiting = self.pos >= len(self.recipe.steps)
        self.recipe = recipe
        self._set_reads(recipe.reads)
        self.pos = min(self.pos, len(recipe.steps))
        self._params()
        if waiting and self.pos < len(recipe.steps):
            self._enter(self.pos, t, "advance")
        self._resync(t)
        self._mistakes()
        self._push()

    def _assume_done(self, t: float) -> None:
        self._settle_at = None
        i, step = self.pos, self.step
        self._rec("assumed", step=step.id, index=i)
        last = i == len(self.recipe.steps) - 1 and not self.recipe.partial
        # the last step's own check is redundant when the goal check or a look follows
        if self.on_assumed and not (last and (step.look or self.recipe.goal_check != "none")):
            self.on_assumed(i, step)
        if i == len(self.recipe.steps) - 1:
            if self.recipe.partial:
                self._wait_for_steps(t)
            else:
                self._finish(t)
        else:
            self._enter(i + 1, t, "assumed")
            self._resync(t)
        self._push()

    def on_located(self, seq: int, loc: Location | None, kind: str) -> None:
        if seq != self.step_seq or self.mode != "step":
            return
        if kind == "looking":
            if (seq, loc) != self._looking:
                self._looking = (seq, loc or "")
                self._push()
        elif kind == "region":
            if loc != self.region:
                self.region = loc
                self._push()
        else:
            if loc != self.ring:
                self.ring = loc
                self._push()

    def on_frame(self, view_seq: int, t: float) -> None:
        p = self._pending_timing
        if p and view_seq >= p["view_seq"]:
            p["t_frame"] = t
            rec = {"step": p["step"], "reason": p["reason"],
                   "change_to_frame_ms": round((t - p["t_change"]) * 1000, 1),
                   "engine_to_frame_ms": round((t - p["t_engine"]) * 1000, 1)}
            if p["t_action"] is not None:
                rec["action_to_frame_ms"] = round((t - p["t_action"]) * 1000, 1)
                rec["action_to_change_ms"] = round((p["t_change"] - p["t_action"]) * 1000, 1)
                rec["action"] = p["action"]
            self.timings.append(rec)
            self._rec("timing", **rec)
            self._pending_timing = None

    def on_goal_result(self, seq: int, ok: bool, say: str = "") -> None:
        """The screenshot check of the goal: met -> Done; not met -> continue quietly."""
        self._rec("goal_result", seq=seq, ok=ok, say=say)
        if self.mode != "checking" or seq != self.check_seq or self.checking not in ("goal_wait", "goal_model"):
            return
        t = self.clock()
        if ok:
            self._complete(t)
        else:
            self._set_checking(t, "continuing", say)
            if not (self.on_continue and self.on_continue("goal", say)):
                self._complete(t, note=("Finished the steps", say))
        self._push()

    def on_give_up(self, caption: str, why: str = "") -> None:
        """Continuing failed (the planner had an error): end with a note, not a hang."""
        if self.mode == "checking":
            self._complete(self.clock(), note=(caption, why))
            self._push()

    def on_start(self, recipe: Recipe) -> None:
        self._end_checking()
        self.recipe, self.mode, self.pos = recipe, "step", 0
        self._set_reads(recipe.reads)
        self._goal_base = dict(self.state)
        self._done_note = None
        self.detour = self.mistake = None
        self.history.clear()
        self.baselines.clear()
        self._chosen.clear()
        self._broke.clear()
        self._was_held.clear()
        self._regress = None
        self._params()
        self._rec("task_start", recipe=recipe.id)
        self._enter(0, self.clock(), "start")
        self._resync(self.clock())
        self._mistakes()
        self._away()
        self._push()

    def on_stop(self) -> None:
        if self.recipe:
            self._rec("task_stop", recipe=self.recipe.id, at_step=self.pos)
        self._end_checking()
        self._idle()

    def on_reset(self) -> None:
        """New app, new adapters: forget the old state."""
        self.state.clear()

    def on_refresh(self) -> None:
        self._push()

    def on_resume(self) -> None:
        if self.mode != "step":
            return
        self.detour = None
        self._rec("resume", step=self.pos)
        self._resync(self.clock())
        self._push()

    def tick(self, t: float) -> None:
        if self._settle_at is not None and t >= self._settle_at:
            if self.step is not None and self.step.check == "model":
                # a menu is open: the user is still choosing (picking closes it, and that
                # click restarts the pause), unless the menu fact seems stuck
                if not (self._menu_open() and t - self._settle_at < MENU_WAIT_S):
                    self._assume_done(t)
                    self._settle_at = None
            else:
                self._settle_at = None
        if self.mode == "checking" and self.checking == "goal_wait":
            waited = t - self._check_since
            if waited >= self._goal_grace and (not self._menu_open() or waited >= MENU_WAIT_S):
                self._goal_by_screenshot(t)
                self._push()
        if self.mode == "step" and self._regress is not None:
            if self._resync(t):
                self._push()
        # a Done / Use this one step looks stalled if nothing says it's waiting for the user (live
        # 12-05): once they've worked on it and paused, the card points at its button
        s = self.step
        if (s is not None and s.explore and not self._nudged and not self.away and self._actions
                and self._actions[-1][0] > self._step_t and t - self._actions[-1][0] >= NUDGE_IDLE_S):
            self._nudged = True
            self._push()
        elif self.mode == "done" and t - self._done_at > DONE_LINGER_S:
            self._idle()

    # ── step machine ────────────────────────────────────────────────────────
    @property
    def step(self) -> Step | None:
        if self.recipe and self.mode == "step" and self.pos < len(self.recipe.steps):
            return self.recipe.steps[self.pos]
        return None

    def _ctx(self, i: int | None = None) -> Context:
        base = self.baselines.get(self.pos if i is None else i, {})
        return Context(self.state, base, self.params)

    def _params(self) -> None:
        ctx = Context(self.state, {}, {})
        new = {k: c.value(ctx) for k, c in self.recipe.params.items()}
        if new != self.params:
            old, self.params = self.params, new
            if self.mode == "step" and old:
                self._locate()                  # a target label may depend on a param

    def _resync(self, t: float) -> bool:
        """Advance, skip ahead or step back so `pos` matches the state. True if anything moved."""
        steps, moved = self.recipe.steps, False
        if self.pos >= len(steps):                  # waiting for a streaming plan's next step
            if not self.recipe.partial and self.mode == "step":
                self._finish(t)
                return True
            return False
        self._note_breaks(t)
        while self.mode == "step":
            ctx = self._ctx()
            # A later step counts as done only if every `hold` step before it still holds:
            # otherwise skipping there would bounce straight back.
            k = next((i for i in range(self._skip_limit(), self.pos - 1, -1)
                      if self._counts_done(i, ctx) and self._held_before(i, t)), None)
            if k is None:
                break
            if k == len(steps) - 1:
                if self.recipe.partial:             # more steps may still be streaming in
                    self._wait_for_steps(t)
                else:
                    self._finish(t)
                return True
            self._enter(k + 1, t, "advance" if k == self.pos else "skip")
            moved = True
        if moved or self.mode != "step":
            self._regress = None
            return moved
        j = next((i for i in range(self.pos) if steps[i].hold and not steps[i].done_when(self._ctx(i))), None)
        cur = steps[self.pos]
        if j is None and cur.needs is not None and self.pos > 0 and not cur.needs(self._ctx()):
            j = self.pos - 1                    # this step only makes sense while `needs` holds
        if j is None:
            self._regress = None
            return False
        if self._regress is None or self._regress[0] != j:
            self._regress = (j, t)
            return False
        if t - self._regress[1] >= GRACE_S:
            self._regress = None
            if j == self.pos - 1 and cur.needs is not None and self._acted_on(cur):
                # The menu closed after the user changed exactly what this step checks: they most
                # likely did it and the condition is wrong (live, 2026-12-03: "Thick Box Border"
                # draws a medium line, the plan waited for "thick", and stepping back looped).
                # Look instead: the screenshot check steps back with a hint only if it isn't done.
                self._rec("needs_broke_after_change", step=cur.id)
                self._assume_done(t)
                return True
            self._enter(j, t, "back")
            return True
        return False

    def _exploring(self) -> bool:
        s = self.step
        return bool(s and s.explore)

    def _skip_limit(self) -> int:
        """The furthest step the state may skip to: never past an explore step not chosen yet
        (a later step that's already true, like an open Mixer, would skip the choice)."""
        steps = self.recipe.steps
        for i in range(self.pos + (1 if self._exploring() else 0), len(steps)):
            if steps[i].explore and i not in self._chosen:
                return i - 1
        return len(steps) - 1

    def _counts_done(self, i: int, ctx: Context) -> bool:
        s = self.recipe.steps[i]
        if s.explore:
            return i in self._chosen                # only the user's "Use this one"
        if not s.done_when(ctx):
            return False
        if self._exploring() and i > self.pos:
            # while choosing, a later step counts only if the user did it during the choice
            base = self.baselines.get(self.pos, {})
            return not s.done_when(Context(base, base, self.params))
        return True

    def _track_value(self, s) -> str:
        v = self.state.get(s.track) if s is not None and s.track else None
        return "" if v is None or isinstance(v, (list, dict)) else str(v)

    def _acted_on(self, step) -> bool:
        """Did any fact this step's condition reads change since the step began?"""
        base = self.baselines.get(self.pos, {})
        keys = getattr(step.done_when, "keys", set()) or set()
        return any(self.state.get(k) != base.get(k) for k in keys)

    def _note_breaks(self, t: float) -> None:
        """Remember when each `hold` step stopped holding (cleared when it holds again)."""
        for j, s in enumerate(self.recipe.steps):
            if not s.hold:
                continue
            if s.done_when(self._ctx(j)):
                self._broke.pop(j, None)
            elif j not in self._broke:
                # it just broke if it was holding until now; a step never done gets no grace
                self._broke[j] = t if self._was_held.get(j) else float("-inf")
            self._was_held[j] = j not in self._broke

    def _held_before(self, k: int, t: float) -> bool:
        """Every `hold` step before k holds, or broke less than GRACE_S ago. The grace matters
        because the action that finishes a step often undoes an earlier one as a side effect:
        inserting a chart selects the chart, so the data is no longer selected."""
        steps = self.recipe.steps
        return all(j not in self._broke or t - self._broke[j] < GRACE_S
                   for j in range(k) if steps[j].hold)

    def _enter(self, i: int, t: float, reason: str) -> None:
        leaving = self.baselines.get(self.pos)
        self.pos = i
        self._step_t, self._nudged = t, False
        if reason == "back":
            # Stepping back keeps a baseline from before the user's action, so changed() still
            # sees it: the step's own first baseline, or (if it was skipped) the one we leave.
            self.baselines[i] = self.baselines.get(i) or leaving or dict(self.state)
        else:
            self.baselines[i] = dict(self.state)
        for later in [k for k in self.baselines if k > i]:
            del self.baselines[later]
        self.step_seq += 1
        self.on_target = False
        self.ring = self.region = None
        self.mistake = None
        if reason != "back":
            self.detour = None
        action = self._last_action(t)
        self._pending_timing = {"step": self.recipe.steps[i].id, "reason": reason, "t_change": t,
                                "t_engine": self.clock(), "t_action": action[0] if action else None,
                                "action": action[1] if action else None, "view_seq": self.view_seq + 1}
        self.history.append({"step": self.recipe.steps[i].id, "reason": reason, "t": t})
        self._rec("step", step=self.recipe.steps[i].id, index=i, reason=reason)
        self._locate()

    def _wait_for_steps(self, t: float) -> None:
        self.pos = len(self.recipe.steps)
        self.baselines[self.pos] = dict(self.state)
        self.step_seq += 1
        self.ring = self.region = None
        self.mistake = None
        self._rec("waiting", after=self.pos)
        if self.locator:
            self.locator.cancel()

    # ── after the last step ─────────────────────────────────────────────────
    def _finish(self, t: float) -> None:
        """The last step is done: hand back for a look, prove the goal, or say Done."""
        if self.recipe.steps[-1].look:
            self._set_checking(t, "looking")
            if not (self.on_continue and self.on_continue("look", "")):
                self._complete(t)
            return
        g = self.recipe.goal_check
        if g == "none" or (g == "local" and self._goal_holds()):
            self._complete(t)
        elif g == "local" or self._menu_open():
            # facts may still be settling, or a menu is still open: tick decides when to look
            self._goal_grace = GOAL_GRACE_S if g == "local" else 0.0
            self._set_checking(t, "goal_wait")
        else:
            self._goal_by_screenshot(t)

    def _menu_open(self) -> bool:
        return self.state.get("menu.open") is True

    def _set_reads(self, reads: dict[str, str]) -> None:
        if reads != self._reads_now:
            self._reads_now = dict(reads)
            self._rec("reads", reads=self._reads_now)
            if self.on_reads:
                self.on_reads(dict(reads))

    def on_reroute(self) -> None:
        """The card's Reroute after a detour: the planner writes a new route from here."""
        if self.mode != "step" or self.recipe is None:
            return
        t = self.clock()
        key = self.detour
        note = f"{key} is now {self.state.get(key)!r}" if key else ""
        self._rec("reroute", step=self.pos, note=note)
        self._set_checking(t, "rerouting", note)
        if not (self.on_continue and self.on_continue("reroute", note)):
            # nothing to plan from (a hand-written task): carry on with this plan instead
            self._end_checking()
            self.mode = "step"
            self._resync(t)
        self._push()

    def _goal_by_screenshot(self, t: float) -> None:
        self._set_checking(t, "goal_model")
        src = self.recipe.goal.source if self.recipe.goal else ""
        if not (self.on_goal_check and self.on_goal_check(self.check_seq, src)):
            self._complete(t)

    def _goal_holds(self) -> bool:
        r = self.recipe
        return bool(r and r.goal and r.goal(Context(self.state, self._goal_base, self.params)))

    def _set_checking(self, t: float, kind: str, note: str = "") -> None:
        if self.mode != "checking":
            self.check_seq += 1                     # answers for an earlier check are dropped
        self.mode, self.checking, self.check_note, self._check_since = "checking", kind, note, t
        self.ring = self.region = None
        self.mistake = self.detour = None
        self._settle_at = None
        self._rec("checking", what=kind, note=note, seq=self.check_seq)
        if self.locator:
            self.locator.cancel()

    def _end_checking(self) -> None:
        if self.checking is not None:
            self.check_seq += 1
        self.checking, self.check_note = None, ""

    def _complete(self, t: float, note: tuple[str, str] | None = None) -> None:
        self._end_checking()
        self._set_reads({})
        self._done_note = note
        action = self._last_action(t)
        self._pending_timing = {"step": "done", "reason": "complete", "t_change": t, "t_engine": self.clock(),
                                "t_action": action[0] if action else None,
                                "action": action[1] if action else None, "view_seq": self.view_seq + 1}
        self.mode, self._done_at = "done", self.clock()
        self.ring = self.region = None
        self.mistake = self.detour = None
        self.history.append({"step": "done", "reason": "complete", "t": t})
        self._rec("task_done", recipe=self.recipe.id)
        if self.locator:
            self.locator.cancel()

    def _idle(self) -> None:
        self._end_checking()
        self._set_reads({})
        self.mode, self.recipe = "idle", None
        self.ring = self.region = None
        if self.locator:
            self.locator.cancel()
        self._push()

    def _last_action(self, t: float):
        for ta, kind in reversed(self._actions):
            if ta <= t + 0.001:
                return (ta, kind) if t - ta <= ACTION_WINDOW_S else None
        return None

    # ── helpers ─────────────────────────────────────────────────────────────
    def fmt(self, text: str) -> str:
        def sub(m):
            name = m.group(1)
            v = self.params.get(name, self.state.get(name))
            return "?" if v is None else str(v)
        return _FIELD.sub(sub, text)

    def target(self) -> Target | None:
        return self._target_of(self.step)

    def _target_of(self, s) -> Target | None:
        if s is None or s.target is None:
            return None
        t = s.target
        # describe: what vision is told besides the name; the caption when the plan gave nothing
        return Target(label=self.fmt(t.label), role=t.role, within=self.fmt(t.within) if t.within else None,
                      describe=self.fmt(t.describe or s.caption), hover_labels=[self.fmt(h) for h in t.hover_labels])

    def _locate(self) -> None:
        if not self.locator:
            return
        tgt = self.target()
        if tgt is None:
            self.locator.cancel()
        else:
            self.locator.request(self.step_seq, tgt, self.recipe.app)
        if hasattr(self.locator, "prefetch"):               # the next step's target, looked for early
            nxt = self.pos + 1
            steps = self.recipe.steps if self.recipe else []
            self.locator.prefetch(self._target_of(steps[nxt]) if nxt < len(steps) else None)

    def _mistakes(self) -> bool:
        msg, keys = None, set()
        ctx = self._ctx()
        for m in (self.step.mistakes if self.step else []) + self.recipe.mistakes:
            if m.when(ctx):
                msg, keys = self.fmt(m.say), m.when.keys
                break
        self._mistake_keys = keys
        if msg != self.mistake:
            if msg:
                self._rec("mistake", step=self.step.id if self.step else None, say=msg)
            self.mistake = msg
            return True
        return False

    def _away(self) -> bool:
        fg = self.state.get("window.foreground_app")
        away = fg is not None and self.recipe is not None and fg not in (self.recipe.app, "gnomon")
        if away != self.away:
            self.away = away
            self._rec("away" if away else "back", app=fg)
            return True
        return False

    def _hover(self) -> bool:
        tgt = self.target()
        label = self.state.get("hover.label")
        on = bool(tgt and tgt.hover_matches(label))
        if tgt and self.locator:
            self.locator.hovered(tgt, label, on, self.state.get("hover.rect"))
        if on != self.on_target:
            self.on_target = on
            if on and self.locator:
                self.locator.confirm(tgt, self.recipe.app, self.state.get("hover.rect"))
            return True
        return False

    def view(self) -> dict:
        v: dict[str, Any] = {"mode": self.mode}
        if self.mode == "idle" or not self.recipe:
            return v
        r = self.recipe
        v.update(title=r.title, total=len(r.steps), away=self.away)
        if self.mode == "done":
            if self._done_note:
                v.update(caption=self._done_note[0], why=self._done_note[1], step=len(r.steps))
            else:
                v.update(caption=r.done_caption, why=r.recap, step=len(r.steps))
            return v
        if self.mode == "checking":                 # the card's soft dots, like planning
            caption = {"looking": "Looking at the result", "continuing": "Not quite: one more step",
                       "rerouting": "Finding a new route"}.get(self.checking, "Checking...")
            v.update(mode="thinking", caption=caption, why=self.check_note if self.checking == "continuing" else "")
            return v
        s = self.step
        if s is None:                               # waiting for the next streamed step
            v.update(step=self.pos, caption="One moment...", why="", ring=None, region=None,
                     on_target=False, message=None, amber=self.detour is not None, check="local")
            return v
        ring = self.ring if self.ring and self.ring.confidence >= 0.75 and not self.away else None
        v.update(step=self.pos, caption=self.fmt(s.caption),
                 why=ring.note if ring and ring.note else self.fmt(s.why),     # the ring is on the way in
                 ring=list(ring.rect) if ring else None,
                 region=list(self.region.rect) if self.region and not self.away else None,
                 on_target=self.on_target, message=self.mistake, amber=self.detour is not None,
                 check=s.check, **self._looking_view(s, ring))
        if s.explore:
            # picking one of several (a track to follow) vs making something by hand (no track):
            # "Use this one" and Hear it for the first, a plain "Done" for the second (live 12-05)
            v.update(explore=True, options=[self.fmt(o) for o in s.options], now=self._track_value(s),
                     hear=self.can_preview and bool(s.track), hearing=self._hear_key == (r.id, self.pos),
                     keep="Use this one" if s.track else "Done", nudge=self._nudged)
        return v

    def _looking_view(self, s, ring) -> dict:
        """The card's locating line (G): only for this step, only while there's no ring."""
        seq, st = self._looking
        if ring is not None or seq != self.step_seq or not st or self.away:
            return {"looking": ""}
        label = (s.target.label if s.target else "").strip()
        if ".." in label or len(label) > 32:              # FL's shortened names ("War..ad"): say "it"
            label = ""
        where = {"channel_rack": "the Channel Rack", "piano_roll": "the Piano Roll", "playlist": "the Playlist",
                 "browser": "the Browser", "mixer": "the Mixer", "mixer.slots": "the Mixer's slots",
                 "mixer.strips": "the Mixer's strips", "toolbar": "the top toolbar", "menu": "the open menu",
                 "ribbon": "the ribbon"}
        w = (s.target.within or "") if s.target else ""
        place = where.get(w) or (w.split(":", 1)[1] + "'s window" if w.startswith("plugin:") else "")
        return {"looking": st, "looking_for": label, "looking_in": place}

    def _push(self) -> None:
        self.view_seq += 1
        v = self.view()
        v["seq"] = self.view_seq
        self._rec("view", **v)
        self.stage.show(v)
