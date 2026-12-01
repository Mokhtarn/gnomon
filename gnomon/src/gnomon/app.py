"""Gnomon, Milestone 1: two hand-written tasks, no model.

  Ctrl+Alt+G   open the task picker
  Ctrl+Alt+R   resume after a detour
  Ctrl+Alt+Q   quit

Threads: Qt (the stage) on the main thread; the engine on its own; Raw Input, window
events, the locator and each adapter on theirs. They only talk through queues and
Qt signals.
"""
from __future__ import annotations

import faulthandler
import statistics
import sys
import threading
import traceback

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
from gnomon.core.types import AppInfo, Change, now  # noqa: E402
from gnomon.engine.engine import Engine  # noqa: E402
from gnomon.engine.recipe import load_all  # noqa: E402
from gnomon.input.rawinput import Input  # noqa: E402
from gnomon.lab.recorder import Recorder  # noqa: E402
from gnomon.locator.locator import Locator  # noqa: E402
from gnomon.locator.memory import Memory  # noqa: E402
from gnomon.stage.stage import Stage  # noqa: E402

APPS = {"excel": ("Excel", ("EXCEL.EXE",)), "word": ("Word", ("WINWORD.EXE",)),
        "fl": ("FL Studio", ("FL64.exe", "FL64 (scaled).exe"))}
STACKS = {"excel": [WindowsAdapter, ExcelAdapter, UiaAdapter],
          "word": [WindowsAdapter, WordAdapter, UiaAdapter],
          "fl": [WindowsAdapter, FlScriptAdapter, FlPanelsAdapter]}
HOTKEYS = {"picker": "ctrl+alt+g", "resume": "ctrl+alt+r", "quit": "ctrl+alt+q"}


class Gnomon:
    def __init__(self, qapp: QGuiApplication):
        self.qapp = qapp
        self.recipes = load_all()
        self.rec = Recorder()
        # A hard crash (inside COM, Qt or MIDI code) kills Python without a traceback; this
        # writes every thread's stack to the run folder first. Python errors in any thread
        # go to the run log as "thread_error".
        self._crash_file = open(self.rec.dir / "crash.log", "w", encoding="utf-8")
        faulthandler.enable(file=self._crash_file, all_threads=True)
        threading.excepthook = self._thread_error
        self.stop_event = threading.Event()
        self.stage = Stage(on_action=self._stage_action, on_frame=lambda s, t: self.engine.post("frame", s, t))
        self.engine = Engine(self.stage, record=self._record)
        self.memory = Memory(scale=self.stage._scale)
        self.locator = Locator(self.engine.post, self.memory)
        self.engine.locator = self.locator
        threading.Thread(target=self.engine.run_forever, args=(self.stop_event,), name="engine", daemon=True).start()
        self.adapters: list = []
        self.uia: UiaAdapter | None = None
        self._uia_shared: UiaAdapter | None = None
        self._starting = threading.Lock()
        self.input = Input(on_action=self._input_action, on_move=self._move, on_hotkey=self._hotkey,
                           hotkeys=HOTKEYS)
        if self.input.failed_hotkeys:
            print("could not register hotkeys:", self.input.failed_hotkeys)
        print(f"Gnomon ready. {HOTKEYS['picker']} opens the task picker. Run log: {self.rec.dir}")

    # ── input ──────────────────────────────────────────────────────────────
    def _input_action(self, kind: str, t: float) -> None:
        self.engine.post("input", kind, t)
        for a in self.adapters:
            a.user_acted(kind, t)

    def _move(self, x: int, y: int, t: float) -> None:
        if self.uia is not None:
            self.uia.hover_at(x, y)

    def _hotkey(self, name: str) -> None:
        if name == "picker":
            self.show_picker()
        elif name == "resume":
            self.engine.post("resume")
        elif name == "quit":
            self.stage.call(self.quit)

    # ── picker and tasks ───────────────────────────────────────────────────
    def show_picker(self) -> None:
        tasks = []
        for r in self.recipes.values():
            label, exes = APPS.get(r.app, (r.app, ()))
            running = win.main_window_of(exes) is not None
            tasks.append({"id": r.id, "title": r.title, "ready": running,
                          "note": label if running else f"Open {label} first"})
        self.stage.set_tasks(tasks)
        self.stage.show({"mode": "picker", "seq": 0})

    def _stage_action(self, action: str, args: tuple) -> None:
        if action == "pick":
            threading.Thread(target=self.start_task, args=args, daemon=True).start()
        elif action == "resume":
            self.engine.post("resume")
        elif action == "stop":
            self.engine.post("stop")
        elif action == "close_picker":
            self.engine.post("refresh")

    def notice(self, caption: str, why: str = "") -> None:
        self.stage.show({"mode": "notice", "seq": 0, "caption": caption, "why": why, "title": "Gnomon"})

    def _thread_error(self, args) -> None:
        tb = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        self._record("thread_error", thread=args.thread.name if args.thread else None, error=tb)
        print(tb, file=sys.stderr)

    def start_task(self, recipe_id: str) -> None:
        try:
            self._start_task(recipe_id)
        except Exception as e:
            self._record("start_error", recipe=recipe_id, error=traceback.format_exc())
            self.notice("Couldn't start the task", f"{type(e).__name__}: {e}. Details are in the run log.")

    def _start_task(self, recipe_id: str) -> None:
        with self._starting:
            recipe = self.recipes[recipe_id]
            label, exes = APPS[recipe.app]
            found = win.main_window_of(exes)
            if not found:
                self.notice(f"Open {label} first")
                return
            hwnd, pid, title = found
            app = AppInfo(exe=win.exe_of_pid(pid), pid=pid, hwnd=hwnd, title=title)
            self.notice("Getting ready...", f"Connecting to {label}")
            self._stop_adapters()
            adapters = []
            for cls in STACKS[recipe.app]:
                if cls is UiaAdapter:                 # one UIA worker for the whole session
                    self._uia_shared = self._uia_shared or UiaAdapter()
                    a = self._uia_shared
                else:
                    a = cls()
                h = a.start(app)
                self._record("adapter", name=a.name, status=h.status, reason=h.reason)
                if h.status == "down":
                    for b in adapters:
                        b.stop()
                    self.notice(f"Can't connect to {label}", h.fix or h.reason)
                    return
                adapters.append(a)
            self.adapters = adapters
            self.uia = next((a for a in adapters if isinstance(a, UiaAdapter)), None)
            self.engine.post("reset")
            for a in adapters:
                a.subscribe(lambda ch: self.engine.post("change", ch))
                snap = a.snapshot()
                if snap:
                    self.engine.post("change", Change(t=now(), changed=snap, cause="snapshot", source=a.name))
            self.locator.set_app(app, adapters)
            self.engine.post("start", recipe)

    def _stop_adapters(self) -> None:
        for a in self.adapters:
            try:
                a.unsubscribe_all()
                a.stop()
            except Exception:
                pass
        self.adapters, self.uia = [], None
        self.locator.set_app(None, [])

    # ── log ────────────────────────────────────────────────────────────────
    def _record(self, kind: str, **data) -> None:
        self.rec.record(kind, **data)
        if kind == "task_done":
            self._summary()
        elif kind in ("step", "mistake", "detour", "task_start", "task_stop", "adapter", "engine_error", "start_error"):
            print(kind, {k: v for k, v in data.items() if k != "t"})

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
