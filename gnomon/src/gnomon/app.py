"""Gnomon, Milestone 2: type what you want, the model plans it, the engine guides you.

  Ctrl+Alt+G   command bar: type a request for the app you're in (Excel, Word, FL Studio)
  Ctrl+Alt+T   the hand-written tasks (Milestone 1)
  Ctrl+Alt+R   resume the same plan after a detour (the card's Reroute asks for a new plan)
  Ctrl+Alt+Q   quit

Threads: Qt (the stage and the bar) on the main thread; the engine on its own; Raw Input,
window events, the locator, each adapter, and each planner call on theirs. They only talk
through queues and Qt signals.
"""
from __future__ import annotations

import faulthandler
import os
import statistics
import sys
import threading
import time
import traceback
from concurrent.futures import Future

from gnomon.platform import win

win.dpi_aware()                                              # before Qt touches the screen

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from gnomon.adapters.fl.panels import FlPanelsAdapter  # noqa: E402
from gnomon.adapters.fl.script import FlScriptAdapter  # noqa: E402
from gnomon.adapters.office_excel import ExcelAdapter  # noqa: E402
from gnomon.adapters.office_word import WordAdapter  # noqa: E402
from gnomon.adapters.uia import UiaAdapter  # noqa: E402
from gnomon.adapters.winwin import WindowsAdapter  # noqa: E402
from gnomon.brain.capture import capture  # noqa: E402
from gnomon.brain.context import Context, gather  # noqa: E402
from gnomon.brain.memory import SessionMemory  # noqa: E402
from gnomon.core.types import AppInfo, Change, app_key, now  # noqa: E402
from gnomon.engine.engine import Engine  # noqa: E402
from gnomon.engine.recipe import load_all  # noqa: E402
from gnomon.input.rawinput import Input  # noqa: E402
from gnomon.lab.recorder import Recorder  # noqa: E402
from gnomon.locator.locator import Locator  # noqa: E402
from gnomon.locator.memory import Memory  # noqa: E402
from gnomon.stage.stage import Bar, Stage  # noqa: E402

APPS = {"excel": ("Excel", ("EXCEL.EXE",)), "word": ("Word", ("WINWORD.EXE",)),
        "fl": ("FL Studio", ("FL64.exe", "FL64 (scaled).exe"))}
STACKS = {"excel": [WindowsAdapter, ExcelAdapter, UiaAdapter],
          "word": [WindowsAdapter, WordAdapter, UiaAdapter],
          "fl": [WindowsAdapter, FlScriptAdapter, FlPanelsAdapter]}
GENERIC_STACK = [WindowsAdapter, UiaAdapter]     # any other app: accessibility + vision (Milestone 3)
NOT_APPS = {"explorer", "code", "windowsterminal", "cmd", "powershell", "searchhost", "shellexperiencehost",
            "startmenuexperiencehost", "lockapp", "textinputhost"}   # the desktop, shells, Gnomon's own editor
HOTKEYS = {"ask": "ctrl+alt+g", "stop": "ctrl+alt+x", "picker": "ctrl+alt+t", "resume": "ctrl+alt+r",
           "quit": "ctrl+alt+q"}
BAR_ESC = "esc"                # registered only while the command bar is open, so it works without focus
# Stop planning once total recorded API spend reaches this (the prepaid credit); raise it after a top-up.
BUDGET = float(os.environ.get("GNOMON_BUDGET", "9.6"))       # ledger $3.80 + $5.87 left (2026-12-03)
# Planner calls after the last step, per request: so a goal that can't be met, or a model that
# keeps looking, can't loop (each is a full planner call, ~$0.05)
MAX_CONTINUES = {"goal": 2, "look": 3}
STALL_RETRY_S = 20.0           # after replacing a stuck adapter (or failing to), wait before trying again


class Gnomon:
    def __init__(self, qapp: QGuiApplication):
        self.qapp = qapp
        self.recipes = load_all()
        self.rec = Recorder()
        # A hard crash (inside COM, Qt or MIDI code) kills Python without a traceback; this
        # writes the crashing thread's stack to the run folder first. Python errors in any
        # thread go to the run log as "thread_error".
        # Only that thread: on Windows faulthandler also logs exceptions that COM handles
        # itself (Excel's "busy, retry": over 1,000 a run), and walking the *other* threads'
        # stacks while they run is unsafe. That dump was what crashed Gnomon twice in live
        # run 2 (2026-12-02); both crash logs end mid-dump.
        self._crash_file = open(self.rec.dir / "crash.log", "w", encoding="utf-8")
        faulthandler.enable(file=self._crash_file, all_threads=False)
        threading.excepthook = self._thread_error
        self.stop_event = threading.Event()
        self.stage = Stage(on_action=self._stage_action, on_frame=lambda s, t: self.engine.post("frame", s, t))
        self.bar = Bar(self._stage_action, self.stage._scale)
        self.engine = Engine(self.stage, record=self._record)
        self.engine.on_assumed = self._on_assumed
        self.engine.on_goal_check = self._on_goal_check
        self.engine.on_continue = self._on_continue
        self.engine.on_reads = self._on_reads
        self.memory = Memory(scale=self.stage._scale)
        self.locator = Locator(self.engine.post, self.memory)
        self.engine.locator = self.locator
        threading.Thread(target=self.engine.run_forever, args=(self.stop_event,), name="engine", daemon=True).start()
        threading.Thread(target=self._watchdog, name="watchdog", daemon=True).start()
        self._reads_parsed: list = []                 # the running plan's reads, for a replaced adapter
        self.adapters: list = []
        self.app: AppInfo | None = None
        self.uia: UiaAdapter | None = None
        self._uia_shared: UiaAdapter | None = None
        self._connecting = threading.Lock()
        # the brain: created in the background (loading the SDK takes a moment)
        self.planner = self.checker = self.session = None
        self._brain_error: str | None = None
        threading.Thread(target=self._load_brain, name="brain", daemon=True).start()
        # the current request
        self._ask_seq = 0
        self._ctx: Future | None = None
        self._request = ""
        self._question: tuple[str, list[str]] | None = None
        self._model_plan = False
        self._continues = {k: 0 for k in MAX_CONTINUES}
        self.followups = SessionMemory()              # this window's last few requests (decision 95)
        self._earlier = ""
        self.input = Input(on_action=self._input_action, on_move=self._move, on_hotkey=self._hotkey,
                           hotkeys=HOTKEYS)
        self.bar.on_shown = lambda shown: self.input.set_temporary("bar_esc", BAR_ESC, shown)
        if self.input.failed_hotkeys:
            print("could not register hotkeys:", self.input.failed_hotkeys)
        print(f"Gnomon ready. {HOTKEYS['ask']}: ask, {HOTKEYS['stop']}: stop the task, "
              f"{HOTKEYS['picker']}: hand-written tasks. Run log: {self.rec.dir}")

    def _load_brain(self) -> None:
        try:
            from gnomon.brain.planner import Planner
            from gnomon.brain.session import PlanSession
            from gnomon.brain.verify import StepChecker
            self.planner = Planner("opus_fast", budget=BUDGET)
            self.checker = StepChecker(budget=BUDGET)
            self.session = PlanSession(self.planner, self.recipes, self._to_engine, self._record)
            from gnomon.brain.vision import Cascade
            self.locator.set_vision(Cascade(budget=BUDGET).find, log=self._record)
        except Exception as e:
            self._brain_error = str(e)
            self._record("brain_error", error=repr(e))

    # ── input ──────────────────────────────────────────────────────────────
    def _input_action(self, kind: str, t: float) -> None:
        if self.bar.is_open:
            if not (kind.startswith("mouse:") and kind.endswith("_down")) or self.bar.contains(*win.cursor()):
                return                                # typing in the bar, clicking it: not the app
            self.bar.dismiss(refocus=False)           # a click outside closes it; the click is the app's
        if self.stage.owns_cursor():
            return                                    # clicking the card: not the app
        self.engine.post("input", kind, t)
        for a in self.adapters:
            a.user_acted(kind, t)

    def _move(self, x: int, y: int, t: float) -> None:
        if self.uia is not None:
            self.uia.hover_at(x, y)

    def _hotkey(self, name: str) -> None:
        if name == "ask":
            if self.bar.is_open:
                self.bar.dismiss()                    # Ctrl+Alt+G again closes the bar
            else:
                self.ask()
        elif name == "bar_esc":
            self.bar.dismiss()
        elif name == "stop":                          # stop the task (or the planning) from anywhere
            if self.bar.is_open:
                self.bar.dismiss()
            self.stage.call(lambda: self._stage_action("stop", ()))
        elif name == "picker":
            self.show_picker()
        elif name == "resume":
            self.resume()
        elif name == "quit":
            self.stage.call(self.quit)

    def _stage_action(self, action: str, args: tuple) -> None:
        if action == "pick":
            threading.Thread(target=self.start_task, args=args, daemon=True).start()
        elif action == "submit":
            self.submit(args[0])
        elif action == "choose":
            self.choose(args[0])
        elif action == "done":
            self.engine.post("done_clicked")
        elif action == "resume":
            self.resume()
        elif action == "reroute":
            self.engine.post("reroute")
        elif action == "stop":
            self._ask_seq += 1                        # drop any answer still on its way
            cur = self.followups.current
            if cur is not None and not cur.total:     # stopped before any step: no task_stop follows
                self.followups.end("stopped by the user before the plan arrived", None)
            self.engine.post("stop")
        elif action == "dismiss_answer":
            self.engine.post("dismiss_answer")
        elif action in ("close_picker", "bar_cancel"):
            self.engine.post("refresh")

    def notice(self, caption: str, why: str = "") -> None:
        self.stage.show({"mode": "notice", "seq": 0, "caption": caption, "why": why, "title": "Gnomon"})

    # ── asking ─────────────────────────────────────────────────────────────
    def ask(self) -> None:
        """Ctrl+Alt+G: open the bar over the app you're in. While you type, Gnomon connects to the
        app and gathers what the planner will see. The screenshot is taken now, while the app is
        still in front (its open menus included); the bar never appears in captures."""
        fg = win.root_of(win.foreground())
        if not fg or win.pid_of(fg) == win.OWN_PID:
            fg = self.app.hwnd if self.app else 0
        key = app_key(win.exe_of(fg)) if fg else ""
        if not key or key in NOT_APPS or key == "gnomon":
            self.notice("Click into the app you want help with first",
                        "Then press Ctrl+Alt+G and type what you want to do.")
            return
        label = self._app_label(key, fg)
        self._ask_seq += 1
        fut: Future = Future()
        self._ctx = fut

        def prepare():
            try:
                shot = capture(fg, in_front=True)
                if not self._connect(key, fg):
                    fut.set_result(None)
                    return
                facts = {}
                for a in self.adapters:
                    facts.update(a.snapshot())
                fut.set_result(gather(key, fg, win.title_of(fg), self.adapters, facts, self._recipes_for(key),
                                      shot=shot))
            except Exception as e:
                self._record("prepare_error", error=traceback.format_exc())
                fut.set_exception(e)

        threading.Thread(target=prepare, name="prepare", daemon=True).start()
        self.bar.open(f"What do you want to do in {label}?", fg)

    def _recipes_for(self, key: str) -> list[dict]:
        # the same list on every request: it's part of the cached fact-list block
        return [{"id": r.id, "title": r.title} for r in self.recipes.values() if r.app == key]

    def submit(self, text: str, ctx_future: Future | None = None) -> None:
        seq = self._ask_seq
        fut = ctx_future or self._ctx
        title = self._title()
        self.stage.show({"mode": "thinking", "seq": 0, "title": title, "caption": text})
        self._record("request", text=text)

        def work():
            try:
                ctx: Context | None = fut.result(timeout=15) if fut else None
            except Exception as e:
                self.notice("Couldn't read the app", f"{type(e).__name__}: {e}")
                return
            if ctx is None:
                return                                # _connect already showed why
            if self.session is None:
                self.notice("The planner isn't available", self._brain_error or "Still starting; try again.")
                return
            ctx.request = text
            self._request = text
            self._model_plan = True
            window = ctx.hwnd or (self.app.hwnd if self.app else 0)
            self.followups.begin(ctx.app, window, text, ctx.facts)
            ctx.earlier = self._earlier = self.followups.for_request(ctx.app, window)
            if ctx.earlier:
                self._record("earlier", text=ctx.earlier)
            self._continues = {k: 0 for k in MAX_CONTINUES}
            self._run_plan(ctx, seq, title)

        threading.Thread(target=work, name="plan", daemon=True).start()

    def _title(self) -> str:
        return self._app_label(self.app.key, self.app.hwnd) if self.app else "Gnomon"

    def _app_label(self, key: str, hwnd: int) -> str:
        """Excel, Word, FL by their names; any other app by its window title's last part
        ("Untitled - Paint" -> "Paint"), else its program name."""
        if key in APPS:
            return APPS[key][0]
        title = win.title_of(hwnd) or ""
        part = title.rsplit(" - ", 1)[-1].strip() if title else ""
        label = part if 0 < len(part) <= 40 else key.capitalize()
        from gnomon.brain.context import APP_NAMES
        APP_NAMES.setdefault(key, label)               # what the planner calls it
        return label

    def _run_plan(self, ctx: Context, seq: int, title: str, continuing: bool = False) -> None:
        """Plan ctx.request; the steps stream into the engine. Questions and errors go to the card."""
        out = self.session.run(ctx)
        if seq != self._ask_seq:
            return                                    # stopped meanwhile
        if out.kind == "answer":                      # a side question: a running task carries on
            self.followups.answered(out.answer)
            self._record("answer", asked=self._request, answer=out.answer, timings=out.timings_ms)
            self.engine.post("answer", self._request, out.answer or "I don't know that one.")
        elif out.kind == "question":
            self.followups.drop()                     # the answer comes back as a new request
            self._question = (out.question, out.choices)
            self.stage.show({"mode": "question", "seq": 0, "title": title, "caption": out.question,
                             "choices": out.choices})
        elif out.kind == "recipe":
            self._model_plan = False
        elif out.kind == "error":
            if continuing:                            # the engine waits on "Checking...": end it
                self.engine.post("give_up", "Couldn't plan the rest", out.error[:200])
            else:
                self.followups.end("Gnomon couldn't plan it", ctx.facts)
                self.notice("Couldn't plan that", out.error[:200])

    def _to_engine(self, kind: str, obj) -> None:
        self.engine.post(kind, obj)

    def choose(self, index: int) -> None:
        if not self._question or index >= len(self._question[1]):
            return
        question, choices = self._question
        self._question = None
        self.submit(f"{self._request} ({question} {choices[index]})")

    def resume(self) -> None:
        """Resume after a detour: back to the same plan (the user will undo what happened).
        There are no quiet re-plans any more (decision 77): Reroute asks for a new one."""
        self.engine.post("resume")

    # ── background checks and re-plans ─────────────────────────────────────
    def _snapshot_ctx(self) -> Context | None:
        if self.app is None:
            return None
        shot = capture(self.app.hwnd)
        return Context(app=self.app.key, title=win.title_of(self.app.hwnd), facts=dict(self.engine.state),
                       image=shot.jpeg if shot else None, image_size=shot.size if shot else None)

    def _on_assumed(self, index: int, step) -> None:
        """A screenshot-checked step was assumed done: check it in the background."""
        if self.checker is None:
            return
        request = self._request

        def work():
            ctx = self._snapshot_ctx()
            if ctx is None:
                return
            v = self.checker.check(ctx, request, self.engine.fmt(step.caption), self.engine.fmt(step.why))
            self._record("step_check", index=index, done=v.done, say=v.say, ms=v.ms, cost=v.cost, error=v.error)
            self.engine.post("verify", index, v.done, v.say)

        threading.Thread(target=work, name="check", daemon=True).start()

    def _on_goal_check(self, seq: int, goal: str) -> bool:
        """Engine thread: the last step is done and facts can't prove the request is. Check a
        screenshot in the background; the answer goes back as goal_result."""
        if not (self.checker and self._model_plan and self._request and self.app):
            return False                              # a hand-written task, or no model: just Done
        request = self._request
        steps = [self.engine.fmt(s.caption) for s in self.engine.recipe.steps]

        def work():
            time.sleep(0.3)                           # let the app finish drawing the last action
            ctx = self._snapshot_ctx()
            if ctx is None:
                self.engine.post("goal_result", seq, True, "")
                return
            v = self.checker.check_goal(ctx, request, steps, goal)
            self._record("goal_check", seq=seq, done=v.done, say=v.say, ms=v.ms, cost=v.cost, error=v.error)
            self.engine.post("goal_result", seq, v.done, v.say)

        threading.Thread(target=work, name="goal-check", daemon=True).start()
        return True

    def _on_reads(self, reads: dict[str, str]) -> None:
        """Engine thread: the running plan's declared reads go to the app's adapters (they
        were validated in the plan checks; parsed again here for the adapters)."""
        from gnomon.core.reads import ReadError, parse as parse_read
        app = self.app
        parsed = []
        for name, path in reads.items():
            try:
                parsed.append(parse_read(app.key if app else "", name, path))
            except ReadError as e:
                self._record("read_error", name=name, error=str(e))
        self._reads_parsed = parsed
        for a in self.adapters:
            a.set_reads(parsed)

    def _on_continue(self, why: str, note: str) -> bool:
        """Engine thread: plan the rest after a look step, a goal that isn't met, or the user's
        Reroute. False when there's no request to plan from, or this request has continued
        enough times (Reroute is the user's own choice: not capped)."""
        if not (self.session and self._model_plan and self._request and self.app):
            return False
        if why in MAX_CONTINUES:
            if self._continues[why] >= MAX_CONTINUES[why]:
                self._record("continue_capped", why=why, count=self._continues[why])
                return False
            self._continues[why] += 1
        steps = self.engine.recipe.steps[: self.engine.pos] if why == "reroute" else self.engine.recipe.steps
        done = [self.engine.fmt(s.caption) for s in steps]
        text = self.session.continuation(self._request, done, why, note)
        seq, title, app = self._ask_seq, self._title(), self.app
        self._record("continue", why=why, note=note, count=self._continues.get(why, 0))

        def work():
            facts = dict(self.engine.state)
            ctx = gather(app.key, app.hwnd, win.title_of(app.hwnd), self.adapters, facts, self._recipes_for(app.key))
            ctx.request = text
            ctx.earlier = self._earlier
            self._run_plan(ctx, seq, title, continuing=True)

        threading.Thread(target=work, name="continue", daemon=True).start()
        return True

    # ── apps and hand-written tasks ────────────────────────────────────────
    def show_picker(self) -> None:
        tasks = []
        for r in self.recipes.values():
            label, exes = APPS.get(r.app, (r.app, ()))
            running = win.main_window_of(exes) is not None
            tasks.append({"id": r.id, "title": r.title, "ready": running,
                          "note": label if running else f"Open {label} first"})
        self.stage.set_tasks(tasks)
        self.stage.show({"mode": "picker", "seq": 0})

    def _thread_error(self, args) -> None:
        tb = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        self._record("thread_error", thread=args.thread.name if args.thread else None, error=tb)
        print(tb, file=sys.stderr)

    def start_task(self, recipe_id: str) -> None:
        try:
            recipe = self.recipes[recipe_id]
            label, exes = APPS[recipe.app]
            found = win.main_window_of(exes)
            if not found:
                self.notice(f"Open {label} first")
                return
            self._model_plan = False
            self.followups.end("interrupted by a hand-written task", dict(self.engine.state))
            if self._connect(recipe.app, found[0]):
                self.engine.post("start", recipe)
        except Exception as e:
            self._record("start_error", recipe=recipe_id, error=traceback.format_exc())
            self.notice("Couldn't start the task", f"{type(e).__name__}: {e}. Details are in the run log.")

    def _connect(self, key: str, hwnd: int) -> bool:
        """Attach the app's adapters (kept while you stay in the same app)."""
        with self._connecting:
            pid = win.pid_of(hwnd)
            if self.app and self.app.pid == pid and self.adapters:
                return True
            label = self._app_label(key, hwnd)
            app = AppInfo(exe=win.exe_of_pid(pid), pid=pid, hwnd=hwnd, title=win.title_of(hwnd))
            self._stop_adapters()
            adapters = []
            for cls in STACKS.get(key, GENERIC_STACK):
                if cls is UiaAdapter:                 # one UIA worker for the whole session
                    self._uia_shared = self._uia_shared or UiaAdapter()
                    a = self._uia_shared
                    a.generic = key not in STACKS     # focus and value facts only where no adapter knows more
                else:
                    a = cls()
                h = a.start(app)
                self._record("adapter", name=a.name, status=h.status, reason=h.reason)
                if h.status == "down":
                    for b in adapters:
                        b.stop()
                    self.bar.close()
                    self.notice(f"Can't connect to {label}", h.fix or h.reason)
                    return False
                adapters.append(a)
            self.adapters, self.app = adapters, app
            self.uia = next((a for a in adapters if isinstance(a, UiaAdapter)), None)
            self.engine.post("reset")
            for a in adapters:
                a.subscribe(lambda ch: self.engine.post("change", ch))
                snap = a.snapshot()
                if snap:
                    self.engine.post("change", Change(t=now(), changed=snap, cause="snapshot", source=a.name))
            self.locator.set_app(app, adapters)
            return True

    def _watchdog(self) -> None:
        """Once a second: an adapter whose reading loop stopped turning is stuck inside a call
        and its facts are frozen (live, 2026-12-04: Excel's facts froze for 14 minutes while Excel
        itself answered a fresh connection at once). Replace it with a fresh one (decision 96)."""
        tried: dict[str, float] = {}
        while not self.stop_event.wait(1.0):
            for a in list(self.adapters):
                try:
                    if a.stalled() and time.monotonic() - tried.get(a.name, -1e9) > STALL_RETRY_S:
                        tried[a.name] = time.monotonic()
                        self._replace(a)
                except Exception:
                    self._record("watchdog_error", error=traceback.format_exc())

    def _replace(self, old) -> None:
        """Start a fresh adapter of the same kind on the same app; only once it's up, drop the
        stuck one (it lets go of the app by itself if its call ever returns). The running task
        stays: the fresh snapshot brings the facts up to date and the engine re-syncs."""
        with self._connecting:
            app = self.app
            if app is None or old not in self.adapters:
                return
            self._record("adapter_stalled", name=old.name, for_s=round(now() - getattr(old, "_tick", now()), 1))
            new = type(old)()
            h = new.start(app)
            self._record("adapter", name=new.name, status=h.status, reason=h.reason, replaced=True)
            if h.status == "down":
                new.stop()
                return                                # keep the old one; try again after STALL_RETRY_S
            old.unsubscribe_all()
            threading.Thread(target=old.stop, name="stop-stalled", daemon=True).start()
            self.adapters = [new if a is old else a for a in self.adapters]
            new.subscribe(lambda ch: self.engine.post("change", ch))
            if self._reads_parsed:
                new.set_reads(self._reads_parsed)
            snap = new.snapshot()
            if snap:
                self.engine.post("change", Change(t=now(), changed=snap, cause="snapshot", source=new.name))
            self.locator.set_app(app, self.adapters)

    def _stop_adapters(self) -> None:
        for a in self.adapters:
            try:
                a.unsubscribe_all()
                a.stop()
            except Exception:
                pass
        self.adapters, self.uia, self.app = [], None, None
        self.locator.set_app(None, [])

    # ── log ────────────────────────────────────────────────────────────────
    def _record(self, kind: str, **data) -> None:
        self.rec.record(kind, **data)
        if kind in ("step", "task_done", "task_stop"):
            try:
                self.followups.follow(kind, data, self.engine)
            except Exception:
                self.rec.record("followups_error", error=traceback.format_exc())
        if kind == "task_done":
            self._summary()
        if kind in ("step", "mistake", "detour", "task_start", "task_stop", "adapter", "engine_error",
                    "start_error", "request", "plan_done", "repair", "repair_done", "step_check",
                    "brain_error", "prepare_error", "checking", "goal_check", "goal_result",
                    "continue", "continue_capped", "reroute", "resume", "reads"):
            print(kind, {k: v for k, v in data.items() if k not in ("t", "error") or kind.endswith("error")})

    def _summary(self) -> None:
        ts = self.engine.timings
        ours = [t["change_to_frame_ms"] for t in ts]
        full = [t["action_to_frame_ms"] for t in ts if "action_to_frame_ms" in t]
        if ours:
            print(f"next step on screen after the state change: median {statistics.median(ours):.1f} ms, "
                  f"max {max(ours):.1f} ms (n={len(ours)})")
        if full:
            print(f"next step on screen after your action:      median {statistics.median(full):.1f} ms, "
                  f"max {max(full):.1f} ms (n={len(full)})")
        for t in ts:
            print("  ", t)

    def quit(self) -> None:
        self.stop_event.set()
        self._stop_adapters()
        self.rec.close()
        self.qapp.quit()


def main() -> None:
    qapp = QGuiApplication(sys.argv)
    qapp.setQuitOnLastWindowClosed(False)
    g = Gnomon(qapp)
    keepalive = QTimer()                              # lets Ctrl+C reach Python
    keepalive.start(200)
    keepalive.timeout.connect(lambda: None)
    try:
        qapp.exec()
    finally:
        g.stop_event.set()
        g._stop_adapters()
        g.rec.close()


if __name__ == "__main__":
    main()
