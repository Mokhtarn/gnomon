"""The question popup (decision 99, docs/ARCHITECTURE.md): a window of its own holding this session's
side questions and their answers, with its own input field.

- Frameless, always on top, kept out of screen captures (vision and the question's own
  screenshot never see it). Gnomon's overlay is raised above it, so the ring stays visible.
- Moved by its header and resized from its corner grip (Windows does the dragging); its place
  and size are remembered per app in %LOCALAPPDATA%\\Gnomon\\popup.json.
- Focus: it takes keyboard focus only when opened (its hotkey, the ? on the card) or when you
  click into it. An answer arriving never takes focus, so typing in the app never lands here.
  Esc hands focus back to the app; Esc with nothing typed closes it.
- Screen (decision 104): a fresh screenshot of the app goes with each question, on by default
  and sticky. Its control is tucked away: a dim camera by the input; hovering shows "Screen on/off"
  and an info icon that explains it. Click it, or Ctrl+S in the input, to turn it off: then only
  the facts, the plan and the controls list are sent.
- It never closes by itself.

Thread-safe: open(), close(), set_turns() and set_live() may be called from any thread.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Property, QObject, QSize, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtQuick import QQuickView

from gnomon.platform import win

QML = Path(__file__).with_name("popup.qml")
GEOMETRY = Path(os.environ.get("LOCALAPPDATA", ".")) / "Gnomon" / "popup.json"
SIZE = (380, 280)                 # first-time size, before DPI scale
MIN_SIZE = (280, 180)
HWND_TOPMOST, SWP_NOSIZE, SWP_NOMOVE = -1, 0x1, 0x2
WDA_EXCLUDEFROMCAPTURE = 0x11


class Popup(QObject):
    shownChanged = Signal()
    turnsChanged = Signal()
    liveChanged = Signal()
    titleChanged = Signal()
    focusInput = Signal()
    _open_sig = Signal(str, int, str, bool)
    _close_sig = Signal()
    _dismiss_sig = Signal()
    _turns_sig = Signal(object)
    _live_sig = Signal(object)

    def __init__(self, on_action: Callable[[str, tuple], None], scale: float):
        super().__init__()
        self._on_action, self._scale = on_action, scale
        self._shown, self._turns, self._live, self._title = False, [], {}, ""
        self._app_key, self._app_hwnd = "", 0
        self._active = False                          # it has keyboard focus (read from other threads)
        self._rect = (0, 0, 0, 0)                     # where it is on screen, while shown
        self.on_shown: Callable[[bool], None] | None = None
        self._open_sig.connect(self._open, Qt.QueuedConnection)
        self._close_sig.connect(self._close, Qt.QueuedConnection)
        self._dismiss_sig.connect(self.dismiss, Qt.QueuedConnection)
        self._turns_sig.connect(self._set_turns, Qt.QueuedConnection)
        self._live_sig.connect(self._set_live, Qt.QueuedConnection)
        self.view = QQuickView()
        self.view.setColor(QColor(0, 0, 0, 0))
        self.view.setFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.view.setResizeMode(QQuickView.SizeRootObjectToView)
        self.view.rootContext().setContextProperty("popup", self)
        self.view.setSource(QUrl.fromLocalFile(str(QML)))
        if self.view.status() == QQuickView.Error:
            raise RuntimeError("popup.qml: " + "; ".join(e.toString() for e in self.view.errors()))
        self.view.setMinimumSize(QSize(int(MIN_SIZE[0] * scale), int(MIN_SIZE[1] * scale)))
        self.view.resize(int(SIZE[0] * scale), int(SIZE[1] * scale))
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self._save_geometry)
        for sig in (self.view.xChanged, self.view.yChanged, self.view.widthChanged, self.view.heightChanged):
            sig.connect(self._moved)
        self.view.activeChanged.connect(lambda: setattr(self, "_active", self.view.isActive()))

    def _moved(self, *_) -> None:
        g = self.view.geometry()
        self._rect = (g.x(), g.y(), g.x() + g.width(), g.y() + g.height())
        if self._shown:
            self._save_timer.start()

    # ── QML-facing ─────────────────────────────────────────────────────────
    def _get_shown(self):
        return self._shown

    shown = Property(bool, _get_shown, notify=shownChanged)

    def _get_turns(self):
        return self._turns

    turns = Property("QVariantList", _get_turns, notify=turnsChanged)

    def _get_live(self):
        return self._live

    live = Property("QVariantMap", _get_live, notify=liveChanged)

    def _get_title(self):
        return self._title

    title = Property(str, _get_title, notify=titleChanged)

    def _get_scale(self):
        return self._scale

    scale = Property(float, _get_scale, constant=True)

    @Slot(str, bool)
    def send(self, text, screen):
        """screen: Screen is on, so a fresh screenshot goes with this question."""
        if text.strip():
            self._on_action("q_send", (text.strip(), bool(screen)))

    @Slot(int)
    def showMe(self, index):
        self.focus_app()
        self._on_action("q_show", (index,))

    @Slot(int)
    def guideMe(self, index):
        self.focus_app()
        self._on_action("q_guide", (index,))

    @Slot(int)
    def more(self, index):
        self._on_action("q_more", (index,))

    @Slot()
    def newSession(self):
        """New session: the thread is cleared and later questions start without it."""
        self._on_action("q_new", ())
        self.focusInput.emit()

    @Slot()
    def dismiss(self):
        """✕, or Esc with nothing typed."""
        self._close()
        self._on_action("q_close", ())
        self.focus_app()

    @Slot()
    def focusApp(self):
        """Esc with text typed: keep the popup, give the keyboard back to the app."""
        self.focus_app()

    @Slot()
    def startMove(self):
        self.view.startSystemMove()

    @Slot()
    def startResize(self):
        self.view.startSystemResize(Qt.RightEdge | Qt.BottomEdge)

    # ── app-facing (any thread) ────────────────────────────────────────────
    @property
    def is_open(self) -> bool:
        return self._shown

    @property
    def is_active(self) -> bool:
        return self._shown and self._active

    def contains(self, x: int, y: int) -> bool:
        l, t, r, b = self._rect
        return self._shown and l <= x < r and t <= y < b

    def dismiss_async(self) -> None:
        """Close and hand focus back to the app, from any thread."""
        self._dismiss_sig.emit()

    def open(self, app_key: str, app_hwnd: int, title: str, focus: bool = True) -> None:
        self._open_sig.emit(app_key, int(app_hwnd), title, bool(focus))

    def close(self) -> None:
        self._close_sig.emit()

    def set_turns(self, turns: list[dict]) -> None:
        self._turns_sig.emit(list(turns))

    def set_live(self, live: dict) -> None:
        self._live_sig.emit(dict(live))

    def focus_app(self) -> None:
        if self._app_hwnd:
            win.bring_to_front(self._app_hwnd)

    # ── GUI thread ─────────────────────────────────────────────────────────
    def _set_turns(self, turns: list) -> None:
        self._turns = turns
        self.turnsChanged.emit()

    def _set_live(self, live: dict) -> None:
        self._live = live
        self.liveChanged.emit()

    def _open(self, app_key: str, app_hwnd: int, title: str, focus: bool) -> None:
        same_app = app_key == self._app_key
        self._app_key, self._app_hwnd = app_key, app_hwnd
        if title != self._title:
            self._title = title
            self.titleChanged.emit()
        if not self._shown or not same_app:
            self._place(app_key, app_hwnd)
        self.view.show()
        self._moved()
        hwnd = int(self.view.winId())
        if os.environ.get("GNOMON_CAPTURE") != "1":
            win.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        win.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
        if focus:
            self.view.requestActivate()
            win.bring_to_front(hwnd)
            self.focusInput.emit()
        if not self._shown:
            self._shown = True
            self.shownChanged.emit()
            self._tell(True)

    def _close(self) -> None:
        if not self._shown:
            return
        self._save_geometry()
        self._shown = False
        self.shownChanged.emit()
        self.view.hide()
        self._tell(False)

    def _place(self, app_key: str, app_hwnd: int) -> None:
        g = _load().get(app_key)
        if g and win.on_screen((g[0], g[1], g[0] + g[2], g[1] + g[3])):
            self.view.setGeometry(*g)
            return
        w, h = int(SIZE[0] * self._scale), int(SIZE[1] * self._scale)
        l, t, r, b = win.rect_of(app_hwnd) if app_hwnd else win.virtual_screen()
        # the app's right side, low: away from the ribbon and menus where most rings are
        self.view.setGeometry(int(r - w - 28 * self._scale), int(b - h - 90 * self._scale), w, h)

    def _save_geometry(self) -> None:
        if not self._app_key:
            return
        g = self.view.geometry()
        data = _load()
        data[self._app_key] = [g.x(), g.y(), g.width(), g.height()]
        try:
            GEOMETRY.parent.mkdir(parents=True, exist_ok=True)
            GEOMETRY.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass

    def _tell(self, shown: bool) -> None:
        if self.on_shown:
            try:
                self.on_shown(shown)
            except Exception:
                pass


def _load() -> dict:
    try:
        return json.loads(GEOMETRY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
