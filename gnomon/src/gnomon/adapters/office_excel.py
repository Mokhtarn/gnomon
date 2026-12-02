"""Excel through its own automation interface (COM via pywin32), on one STA thread.

Events give selection and edits within ~6-7 ms (Milestone 0). Charts have no event,
so for 1.5 s after each click or key press the adapter re-reads the cheap state every
60 ms ("triggered polling"). Excel rejects calls while it's busy (a menu open, a cell
being edited); those ticks are skipped.

Keys (exact):
  workbook.name, sheet.name
  selection.range       selected cells as "A1:B7" (None when a chart or shape is selected)
  sheet.used_range      the used range of the active sheet, "A1:B7"
  sheet.charts          number of charts on the active sheet
  sheet.last_edit       address of the last edited cells, e.g. "B8" ("" before any edit)
  sheet.edits           how many edits since Gnomon attached (starts at 0; +1 on every edit)
  selection.bold        the selection is bold (None when mixed)
  selection.number_format   the selection's number format, e.g. "General", "$#,##0.00" (None when mixed)
Formatting (bold, number format, fills) is not an edit: it changes the selection.* facts only.
Locate: role "range" -> the screen rectangle of those cells.
"""
from __future__ import annotations

import queue
import threading
from concurrent.futures import Future

from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, Location, Target, now
from gnomon.platform import win

POLL_FOR_S, POLL_EVERY_S = 1.5, 0.06


def _addr(rng) -> str | None:
    try:
        return str(rng.Address).replace("$", "")
    except Exception:
        return None


class ExcelAdapter(BaseAdapter):
    name = "office.excel"
    capabilities = Capabilities(state=True, locate="exact", locate_ms=6, event_ms=7)

    def __init__(self) -> None:
        super().__init__()
        self._jobs: queue.Queue = queue.Queue()
        self._poll_until = 0.0
        self._edits = 0
        self._health = Health("down", "not started")
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def matches(self, app: AppInfo) -> bool:
        return app.key == "excel"

    def start(self, app: AppInfo) -> Health:
        self._stop.clear()
        started: Future = Future()
        self._thread = threading.Thread(target=self._run, args=(started,), name="excel", daemon=True)
        self._thread.start()
        try:
            self._health = started.result(timeout=10)
        except Exception as e:
            self._health = Health("down", f"Excel automation failed: {e!r}",
                                  "Open a workbook in Excel, then start the task again.")
        return self._health

    def stop(self) -> None:
        self._stop.set()
        # wait for the COM thread to let go of Excel before a new adapter attaches
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def health(self) -> Health:
        return self._health

    def user_acted(self, kind: str, t: float) -> None:
        self._poll_until = now() + POLL_FOR_S

    def describe(self) -> list[KeySpec]:
        return [KeySpec("workbook.name", "str", "the active workbook"),
                KeySpec("sheet.name", "str", "the active sheet"),
                KeySpec("selection.range", "str", 'selected cells, e.g. "A1:B7"; None if a chart is selected'),
                KeySpec("sheet.used_range", "str", "the sheet's used range"),
                KeySpec("sheet.charts", "int", "charts on the active sheet"),
                KeySpec("sheet.last_edit", "str", 'address of the last edited cells, e.g. "B8"; "" before any edit'),
                KeySpec("sheet.edits", "int", "number of cell edits so far (starts at 0); grows on every edit, "
                        "not on formatting"),
                KeySpec("selection.bold", "bool", "the selected cells are bold (None when mixed)"),
                KeySpec("selection.number_format", "str",
                        'number format of the selection, e.g. "General", "$#,##0.00" (None when mixed)')]

    def pointing(self) -> list[str]:
        return ['target {label: "<A1-style address, e.g. B2:B7 or C9>", role: "range"}: the exact cells. '
                'Use for anything on the sheet: data to select, a cell to type in.']

    def locate(self, target: Target) -> Location | None:
        if target.role != "range" or self._thread is None:
            return None
        f: Future = Future()
        self._jobs.put(("locate", target, f))
        try:
            return f.result(timeout=0.5)
        except Exception:
            return None

    # ── STA thread ─────────────────────────────────────────────────────────
    def _run(self, started: Future) -> None:
        import pythoncom
        import pywintypes
        import win32com.client
        pythoncom.CoInitialize()
        try:
            xl = win32com.client.gencache.EnsureDispatch(win32com.client.GetActiveObject("Excel.Application"))
            if xl.ActiveWorkbook is None:
                raise RuntimeError("no workbook open")
        except Exception as e:
            started.set_result(Health("down", f"can't reach Excel: {e!r}",
                                      "Open a workbook in Excel, then start the task again."))
            return
        self.xl = xl
        adapter = self

        class Events:
            def OnSheetSelectionChange(self, sh, target):
                adapter._read("event:selection", now())

            def OnSheetChange(self, sh, target):
                t = now()
                adapter._edits += 1
                a = _addr(win32com.client.Dispatch(target))
                adapter.publish({"sheet.last_edit": a or "", "sheet.edits": adapter._edits},
                                "event:sheet_change", t)
                adapter._read("event:sheet_change", t)

            def OnSheetActivate(self, sh):
                adapter._read("event:sheet_activate", now())

            def OnWorkbookActivate(self, wb):
                adapter._read("event:workbook_activate", now())

        self._events = win32com.client.WithEvents(xl, Events)
        # known starting values, so changed()/grows() see the first edit
        self.publish({"sheet.last_edit": "", "sheet.edits": 0}, "start", now())
        self._read("start", now())
        started.set_result(Health())
        last_poll = 0.0
        while not self._stop.is_set():
            pythoncom.PumpWaitingMessages()
            try:
                kind, arg, fut = self._jobs.get(timeout=0.005)
                try:
                    fut.set_result(self._locate(arg))
                except (pywintypes.com_error, AttributeError) as e:
                    fut.set_exception(e)
            except queue.Empty:
                pass
            t = now()
            if t < self._poll_until and t - last_poll >= POLL_EVERY_S:
                last_poll = t
                self._read("poll", t)
        # Every COM reference must be released on this thread *before* CoUninitialize. If the
        # adapter object still holds Excel when it's garbage-collected later (on another thread,
        # after this apartment is gone), the release crashes the whole process. That was the
        # crash when starting a task right after an Excel task (first live run, 2026-11-30).
        while not self._jobs.empty():
            try:
                _, _, fut = self._jobs.get_nowait()
                fut.set_result(None)
            except Exception:
                break
        self._events = None
        self.xl = None
        xl = None                                     # noqa: F841 (drop the local reference too)
        import gc
        gc.collect()
        pythoncom.CoUninitialize()

    def _read(self, cause: str, t: float) -> None:
        import pywintypes
        xl = self.xl
        try:
            sh = xl.ActiveSheet
            sel = xl.Selection
            values = {
                "workbook.name": xl.ActiveWorkbook.Name,
                "sheet.name": sh.Name,
                "selection.range": _addr(sel) if sel is not None and getattr(sel, "Address", None) is not None else None,
                "sheet.used_range": _addr(sh.UsedRange),
                "sheet.charts": sh.ChartObjects().Count,
            }
            if values["selection.range"] is not None:
                bold = sel.Font.Bold
                fmt = sel.NumberFormat
                values["selection.bold"] = bold if isinstance(bold, bool) else None
                values["selection.number_format"] = fmt if isinstance(fmt, str) else None
        except (pywintypes.com_error, AttributeError):
            return                                    # Excel busy: try again on the next tick
        self.publish(values, cause, t)

    def _locate(self, target: Target) -> Location | None:
        xl = self.xl
        rng = xl.ActiveSheet.Range(target.label)
        pane = xl.ActiveWindow.ActivePane
        rect = (pane.PointsToScreenPixelsX(rng.Left), pane.PointsToScreenPixelsY(rng.Top),
                pane.PointsToScreenPixelsX(rng.Left + rng.Width), pane.PointsToScreenPixelsY(rng.Top + rng.Height))
        if rect[2] - rect[0] < 2 or not win.on_screen(rect):
            return None
        # Only the part inside Excel's window counts (the range may be partly scrolled away)
        l, t, r, b = win.rect_of(xl.Hwnd)
        rect = (max(rect[0], l), max(rect[1], t), min(rect[2], r), min(rect[3], b))
        if rect[2] - rect[0] < 2 or rect[3] - rect[1] < 2:
            return None
        return Location(rect=rect, precision="exact", confidence=0.95, source=self.name)
