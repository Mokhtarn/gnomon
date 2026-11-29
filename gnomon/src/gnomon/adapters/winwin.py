"""Windows' own view of the desktop, for every app: which app is in front.

Keys (exact):
  window.foreground_app     app id of the foreground window ("excel", "fl", ...; "gnomon" for us)
  window.foreground_title   its title
"""
from __future__ import annotations

from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, app_key, now
from gnomon.platform import win
from gnomon.platform.winevents import FOREGROUND, WinEvents


class WindowsAdapter(BaseAdapter):
    name = "win.windows"
    capabilities = Capabilities(state=True, event_ms=1)

    def matches(self, app: AppInfo) -> bool:
        return True

    def start(self, app: AppInfo) -> Health:
        WinEvents.get().add(self._on_event)
        self._report(win.foreground(), now(), "start")
        return Health()

    def stop(self) -> None:
        WinEvents.get().remove(self._on_event)

    def describe(self) -> list[KeySpec]:
        return [KeySpec("window.foreground_app", "str", "app in front: excel, fl, word, or another exe name"),
                KeySpec("window.foreground_title", "str", "title of the window in front")]

    def _on_event(self, event: int, hwnd: int, t: float) -> None:
        if event == FOREGROUND:
            self._report(hwnd, t, "event:foreground")

    def _report(self, hwnd: int, t: float, cause: str) -> None:
        if not hwnd:
            return
        pid = win.pid_of(hwnd)
        appid = "gnomon" if pid == win.OWN_PID else app_key(win.exe_of_pid(pid))
        self.publish({"window.foreground_app": appid, "window.foreground_title": win.title_of(hwnd)},
                     cause, t)
