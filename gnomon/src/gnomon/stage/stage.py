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
    extrasChanged = Signal()
    _incoming = Signal(object)
    _incoming_tasks = Signal(object)
    _incoming_extras = Signal(object)
    _call = Signal(object)

    def __init__(self, on_action: Callable[[str, tuple], None], on_frame: Callable[[int, float], None]):
        super().__init__()
        self._on_action, self._on_frame = on_action, on_frame
        self._view: dict = {"mode": "idle"}
        self._tasks: list = []
        # not the engine's: the question popup's state for the card ({asks, asksOpen}) and
        # Show me's temporary ring ({peek: [l, t, r, b], peekExact}); where the user put the card
        # ({pin: [x, y] or None, overlay coords}) and whether it's shrunk ({mini})
        self._extras: dict = {"asks": 0, "asksOpen": False, "peek": None, "peekExact": True,
                              "pin": None, "mini": False}
        self._incoming_extras.connect(self._apply_extras, Qt.QueuedConnection)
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

    def _get_extras(self):
        return self._extras

    extras = Property("QVariantMap", _get_extras, notify=extrasChanged)

    @Slot()
    def openQuestions(self):
        """The ? (or "answers (n)") on the card."""
        self._on_action("questions", ())

    def _get_scale(self):
        return self._scale

    scale = Property(float, _get_scale, constant=True)

    @Slot()
    def resume(self):
        self._on_action("resume", ())

    @Slot()
    def reroute(self):
        self._on_action("reroute", ())

    @Slot()
    def stop(self):
        self._on_action("stop", ())

    @Slot(str)
    def pick(self, task_id):
        self._on_action("pick", (task_id,))

    @Slot()
    def closePicker(self):
        self._on_action("close_picker", ())

    @Slot(int)
    def choose(self, index):
        """A choice chip under the planner's question."""
        self._on_action("choose", (index,))

    @Slot()
    def done(self):
        """Done on a step checked by screenshot; "Use this one" on an explore step."""
        self._on_action("done", ())

    @Slot()
    def hear(self):
        """Hear it, on an explore step."""
        self._on_action("hear", ())

    @Slot(float, float)
    def pinCard(self, x, y):
        """The user dragged the card here (overlay coords): it stays, for this app."""
        self._apply_extras({"pin": [round(x), round(y)]})
        self._on_action("card_pin", (round(x), round(y)))

    @Slot()
    def unpinCard(self):
        """Double-click on the card: it follows the target again."""
        self._apply_extras({"pin": None})
        self._on_action("card_pin", ())

    @Slot(bool)
    def setMini(self, on):
        """The card's shrink button: one line (caption, buttons) or the full card."""
        self._apply_extras({"mini": bool(on)})
        self._on_action("card_mini", (bool(on),))

    def owns_cursor(self) -> bool:
        """The cursor is over the card: clicks there are on Gnomon, not the app."""
        return self._clickable

    # ── engine-facing (any thread) ─────────────────────────────────────────
    def show(self, view: dict) -> None:
        self._incoming.emit(dict(view))

    def call(self, fn: Callable[[], None]) -> None:
        """Run fn on the GUI thread."""
        self._call.emit(fn)

    def set_tasks(self, tasks: list[dict]) -> None:
        self._incoming_tasks.emit(list(tasks))

    def set_extras(self, **kw) -> None:
        """asks=n, asksOpen=bool, peek=(l, t, r, b) in screen pixels or None, peekExact=bool."""
        self._incoming_extras.emit(kw)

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

    def _apply_extras(self, kw: dict) -> None:
        ex = dict(self._extras)
        if kw.get("peek"):
            r, ox, oy = kw["peek"], self.origin.x(), self.origin.y()
            kw["peek"] = [r[0] - ox, r[1] - oy, r[2] - ox, r[3] - oy]
        ex.update(kw)
        self._extras = ex
        self.extrasChanged.emit()
        self.win.update()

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
        over = bool(root.property("cardDragging"))
        if not over and root.property("cardShown"):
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


BAR_QML = Path(__file__).with_name("bar.qml")


class Bar(QObject):
    """The command bar: a small window of its own, the only part of Gnomon that takes keyboard
    focus. It opens over the app you're in; Enter or Esc hands focus straight back to that app.
    It also closes (as a cancel) on its ✕, on Enter with nothing typed, on Ctrl+Alt+G again, on a
    click outside it, and when it loses focus (the app wires the hotkey and click cases to dismiss()).
    Thread-safe: open(), close() and dismiss() may be called from any thread.
    on_shown(bool) is called on the GUI thread whenever it opens or closes."""
    opened = Signal()
    shownChanged = Signal()
    placeholderChanged = Signal()
    _open_sig = Signal(str, int)
    _close_sig = Signal()
    _dismiss_sig = Signal(bool)

    def __init__(self, on_action: Callable[[str, tuple], None], scale: float):
        super().__init__()
        self._on_action, self._scale = on_action, scale
        self._shown, self._placeholder, self._app_hwnd = False, "", 0
        self._rect = (0, 0, 0, 0)                     # where it is on screen (physical px), while shown
        self._was_active = False                      # it got focus since it opened
        self.on_shown: Callable[[bool], None] | None = None
        self._open_sig.connect(self._open, Qt.QueuedConnection)
        self._close_sig.connect(lambda: self._close(refocus=True), Qt.QueuedConnection)
        self._dismiss_sig.connect(self._dismiss, Qt.QueuedConnection)
        self.view = QQuickView()
        self.view.setColor(QColor(0, 0, 0, 0))
        self.view.setFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.view.setResizeMode(QQuickView.SizeRootObjectToView)
        self.view.rootContext().setContextProperty("bar", self)
        self.view.setSource(QUrl.fromLocalFile(str(BAR_QML)))
        if self.view.status() == QQuickView.Error:
            raise RuntimeError("bar.qml: " + "; ".join(e.toString() for e in self.view.errors()))
        self.view.resize(int(700 * scale), int(84 * scale))
        self.view.activeChanged.connect(self._active_changed)

    def _get_shown(self):
        return self._shown

    shown = Property(bool, _get_shown, notify=shownChanged)

    def _get_placeholder(self):
        return self._placeholder

    placeholder = Property(str, _get_placeholder, notify=placeholderChanged)

    def _get_scale(self):
        return self._scale

    scale = Property(float, _get_scale, constant=True)

    @property
    def is_open(self) -> bool:
        return self._shown

    def open(self, placeholder: str, app_hwnd: int) -> None:
        self._open_sig.emit(placeholder, int(app_hwnd))

    def close(self) -> None:
        self._close_sig.emit()

    def dismiss(self, refocus: bool = True) -> None:
        """Close as a cancel (Esc, Ctrl+Alt+G again, a click outside). refocus=False when the
        user's own click already put focus where they want it."""
        self._dismiss_sig.emit(bool(refocus))

    def contains(self, x: int, y: int) -> bool:
        l, t, r, b = self._rect
        return self._shown and l <= x < r and t <= y < b

    @Slot(str)
    def submit(self, text):
        self._close(refocus=True)
        self._on_action("submit", (text,))

    @Slot()
    def cancel(self):
        self._dismiss(True)

    def _dismiss(self, refocus: bool) -> None:
        if not self._shown:
            return
        self._close(refocus=refocus)
        self._on_action("bar_cancel", ())

    # ── GUI thread ─────────────────────────────────────────────────────────
    def _open(self, placeholder: str, app_hwnd: int) -> None:
        self._app_hwnd = app_hwnd
        self._placeholder = placeholder
        self.placeholderChanged.emit()
        l, t, r, b = win.rect_of(app_hwnd) if app_hwnd else win.virtual_screen()
        w, h = self.view.width(), self.view.height()
        x, y = int((l + r) / 2 - w / 2), int(t + (b - t) * 0.22)
        self.view.setPosition(x, y)
        self._rect = (x, y, x + w, y + h)
        self._was_active = False
        self.view.show()
        hwnd = int(self.view.winId())
        if os.environ.get("GNOMON_CAPTURE") != "1":
            win.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        win.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
        self.view.requestActivate()
        win.bring_to_front(hwnd)
        self._shown = True
        self.shownChanged.emit()
        self.opened.emit()
        self._tell(True)

    def _close(self, refocus: bool) -> None:
        if not self._shown:
            return
        self._shown = False
        self.shownChanged.emit()
        self.view.hide()
        self._tell(False)
        if refocus and self._app_hwnd:
            win.bring_to_front(self._app_hwnd)

    def _active_changed(self) -> None:
        """Lost focus after having had it (Alt+Tab, a click on another window): close as a cancel,
        without pulling focus back to the app the user just moved away from."""
        if self.view.isActive():
            self._was_active = True
        elif self._shown and self._was_active:
            self._dismiss(refocus=False)

    def _tell(self, shown: bool) -> None:
        if self.on_shown:
            try:
                self.on_shown(shown)
            except Exception:
                pass
