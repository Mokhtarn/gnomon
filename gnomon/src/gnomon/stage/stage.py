"""The stage: Gnomon's only window. A transparent Qt Quick overlay over the whole desktop.

- Always on top, never takes focus (WS_EX_NOACTIVATE), not in the taskbar or Alt+Tab.
- Click-through everywhere (WS_EX_TRANSPARENT), except while the cursor is over the
  card: a 60 Hz check flips click-through off there, so Resume and the picker work.
- Kept out of screen captures (WDA_EXCLUDEFROMCAPTURE), so vision never sees it.
  Set GNOMON_CAPTURE=1 to allow capture (for screenshots while developing).
- Physical pixels: Qt's own DPI scaling is off; the QML scales sizes by `stage.scale`.

show(view) may be called from any thread.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
os.environ.setdefault("QSG_RHI_BACKEND", "d3d11")

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Qt, Signal, Slot  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

from gnomon.core.types import now  # noqa: E402
from gnomon.platform import win  # noqa: E402

GWL_EXSTYLE = -20
WS_EX_TOPMOST, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW = 0x8, 0x20, 0x80
WS_EX_LAYERED, WS_EX_NOACTIVATE = 0x80000, 0x08000000
HWND_TOPMOST = -1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_NOOWNERZORDER = 0x1, 0x2, 0x10, 0x200
WDA_EXCLUDEFROMCAPTURE = 0x11

QML = Path(__file__).with_name("overlay.qml")


class Stage(QObject):
    viewChanged = Signal()
    tasksChanged = Signal()
    _incoming = Signal(object)
    _incoming_tasks = Signal(object)
    _call = Signal(object)

    def __init__(self, on_action: Callable[[str, tuple], None], on_frame: Callable[[int, float], None]):
        super().__init__()
        self._on_action, self._on_frame = on_action, on_frame
        self._view: dict = {"mode": "idle"}
        self._tasks: list = []
        self._shown_seq = 0
        self._reported_seq = 0
        self._clickable = False
        self._incoming.connect(self._apply, Qt.QueuedConnection)
        self._incoming_tasks.connect(self._apply_tasks, Qt.QueuedConnection)
        self._call.connect(lambda fn: fn(), Qt.QueuedConnection)

        self.win = QQuickView()
        self.win.setColor(QColor(0, 0, 0, 0))
        self.win.setFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                          | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.win.setResizeMode(QQuickView.SizeRootObjectToView)
        screen = QGuiApplication.primaryScreen()
        self.origin = screen.virtualGeometry().topLeft()
        self._scale = screen.logicalDotsPerInch() / 96.0 if screen.logicalDotsPerInch() else 1.0
        self.win.rootContext().setContextProperty("stage", self)
        self.win.setSource(QUrl.fromLocalFile(str(QML)))
        if self.win.status() == QQuickView.Error:
            raise RuntimeError("overlay.qml: " + "; ".join(e.toString() for e in self.win.errors()))
        self.win.setGeometry(screen.virtualGeometry())
        self.win.frameSwapped.connect(self._frame, Qt.DirectConnection)
        self.win.show()
        self.hwnd = int(self.win.winId())
        self._style(click_through=True)
        if os.environ.get("GNOMON_CAPTURE") != "1":
            win.user32.SetWindowDisplayAffinity(self.hwnd, WDA_EXCLUDEFROMCAPTURE)

        self._hit = QTimer(self)
        self._hit.setInterval(16)
        self._hit.timeout.connect(self._hit_test)
        self._hit.start()
        self._top = QTimer(self)                      # FL's plugin windows can be topmost too
        self._top.setInterval(500)
        self._top.timeout.connect(self.raise_)
        self._top.start()

    # ── QML-facing properties and slots ────────────────────────────────────
    def _get_view(self):
        return self._view

    view = Property("QVariantMap", _get_view, notify=viewChanged)

    def _get_tasks(self):
        return self._tasks

    tasks = Property("QVariantList", _get_tasks, notify=tasksChanged)

    def _get_scale(self):
        return self._scale

    scale = Property(float, _get_scale, constant=True)

    @Slot()
    def resume(self):
        self._on_action("resume", ())

    @Slot()
    def stop(self):
        self._on_action("stop", ())

    @Slot(str)
    def pick(self, task_id):
        self._on_action("pick", (task_id,))

    @Slot()
    def closePicker(self):
        self._on_action("close_picker", ())

    # ── engine-facing (any thread) ─────────────────────────────────────────
    def show(self, view: dict) -> None:
        self._incoming.emit(dict(view))

    def call(self, fn: Callable[[], None]) -> None:
        """Run fn on the GUI thread."""
        self._call.emit(fn)

    def set_tasks(self, tasks: list[dict]) -> None:
        self._incoming_tasks.emit(list(tasks))

    # ── internals (GUI thread) ─────────────────────────────────────────────
    def _apply(self, view: dict) -> None:
        ox, oy = self.origin.x(), self.origin.y()
        for k in ("ring", "region"):
            r = view.get(k)
            if r:
                view[k] = [r[0] - ox, r[1] - oy, r[2] - ox, r[3] - oy]
        self._view = view
        self._shown_seq = view.get("seq", self._shown_seq)
        self.viewChanged.emit()
        self.win.update()

    def _apply_tasks(self, tasks: list) -> None:
        self._tasks = tasks
        self.tasksChanged.emit()

    def _frame(self) -> None:                         # render thread
        seq = self._shown_seq
        if seq > self._reported_seq:
            self._reported_seq = seq
            self._on_frame(seq, now())

    def _style(self, click_through: bool) -> None:
        ex = win.user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        ex |= WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED
        ex = ex | WS_EX_TRANSPARENT if click_through else ex & ~WS_EX_TRANSPARENT
        win.user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, ex)
        self._clickable = not click_through

    def _hit_test(self) -> None:
        root = self.win.rootObject()
        if root is None:
            return
        over = False
        if root.property("cardShown"):
            r = root.property("cardRect")
            x, y = win.cursor()
            x -= self.origin.x()
            y -= self.origin.y()
            over = r.x() <= x < r.x() + r.width() and r.y() <= y < r.y() + r.height()
        if over != self._clickable:
            self._style(click_through=not over)

    def raise_(self) -> None:
        win.user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER)
