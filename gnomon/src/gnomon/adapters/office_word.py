"""Word through its own automation interface (COM via pywin32), on one STA thread.

Same pattern as Excel: Word's events give selection changes (~28 ms in Milestone 0); edits
and formatting raise no event, so after each click or key press the adapter re-reads for
1.5 s. Reading every paragraph is the slow part, so only the first PARAS are reported.

Keys (exact):
  document.name, document.paragraphs (count), document.tables (count)
  document.length        characters in the document body (changes on every edit)
  document.page_numbers  page numbers in the first section's headers and footers (count)
  document.body_font     font of the whole body, "" when mixed
  paragraph.styles       style name of each of the first paragraphs, by position
  paragraph.texts        their text (first 60 characters)
  selection.text         selected text (first 100 characters), "" for a plain cursor
  selection.start, selection.end   character positions
  selection.style        style of the paragraph the selection starts in
  selection.font, selection.size, selection.bold, selection.italic   (None when mixed)
  selection.align        left | center | right | justify
Locate: role "text" -> where those words are on screen; role "paragraph" -> paragraph n.
"""
from __future__ import annotations

import queue
import threading
from concurrent.futures import Future

from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, Location, Target, now
from gnomon.platform import win

POLL_FOR_S, POLL_EVERY_S = 1.5, 0.12
PARAS = 20
ALIGN = {0: "left", 1: "center", 2: "right", 3: "justify"}
MIXED = 9999999                     # Word's "mixed" value for font properties


def _tri(v):
    """Word's -1/0/9999999 -> True/False/None."""
    if v in (MIXED, None):
        return None
    return bool(v)


class WordAdapter(BaseAdapter):
    name = "office.word"
    capabilities = Capabilities(state=True, locate="exact", locate_ms=8, event_ms=28)

    def __init__(self) -> None:
        super().__init__()
        self._jobs: queue.Queue = queue.Queue()
        self._poll_until = 0.0
        self._health = Health("down", "not started")
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def matches(self, app: AppInfo) -> bool:
        return app.key == "word"

    def start(self, app: AppInfo) -> Health:
        self._stop.clear()
        started: Future = Future()
        self._thread = threading.Thread(target=self._run, args=(started,), name="word", daemon=True)
        self._thread.start()
        try:
            self._health = started.result(timeout=10)
        except Exception as e:
            self._health = Health("down", f"Word automation failed: {e!r}",
                                  "Open a document in Word, then start again.")
        return self._health

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def health(self) -> Health:
        return self._health

    def user_acted(self, kind: str, t: float) -> None:
        self._poll_until = now() + POLL_FOR_S

    def describe(self) -> list[KeySpec]:
        k = KeySpec
        return [k("document.name", "str", "the open document"),
                k("document.paragraphs", "int", "number of paragraphs"),
                k("document.tables", "int", "number of tables"),
                k("document.length", "int", "characters in the body; changes on every edit"),
                k("document.page_numbers", "int", "page numbers in the headers and footers (0 = none)"),
                k("document.body_font", "str", 'font of the whole body, "" when mixed'),
                k("paragraph.styles", "list[str]", f"style of each of the first {PARAS} paragraphs, "
                  "paragraph.styles[0] is the first"),
                k("paragraph.texts", "list[str]", f"text of the first {PARAS} paragraphs (60 characters)"),
                k("selection.text", "str", 'selected text (100 characters), "" for a plain cursor'),
                k("selection.start", "int", "selection start, in characters"),
                k("selection.end", "int", "selection end, in characters"),
                k("selection.style", "str", "style of the paragraph the selection is in"),
                k("selection.font", "str", "font name, None when mixed"),
                k("selection.size", "float", "font size, None when mixed"),
                k("selection.bold", "bool", "bold, None when mixed"),
                k("selection.italic", "bool", "italic, None when mixed"),
                k("selection.align", "str", "paragraph alignment: left, center, right, justify")]

    def pointing(self) -> list[str]:
        return ['target {label: "<a few exact words from the document>", role: "text"}: those words '
                'on the page (the first place they occur)',
                'target {label: "<paragraph number, 1 = first>", role: "paragraph"}: that whole paragraph']

    def locate(self, target: Target) -> Location | None:
        if target.role not in ("text", "paragraph") or self._thread is None:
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
            wd = win32com.client.gencache.EnsureDispatch(win32com.client.GetActiveObject("Word.Application"))
            if wd.Documents.Count == 0:
                raise RuntimeError("no document open")
        except Exception as e:
            started.set_result(Health("down", f"can't reach Word: {e!r}",
                                      "Open a document in Word, then start again."))
            pythoncom.CoUninitialize()
            return
        self.wd = wd
        adapter = self

        class Events:
            def OnWindowSelectionChange(self, sel):
                adapter._read("event:selection", now(), full=False)

            def OnDocumentChange(self):
                adapter._read("event:document", now(), full=True)

        self._events = win32com.client.WithEvents(wd, Events)
        self._read("start", now(), full=True)
        started.set_result(Health())
        last_poll = 0.0
        while not self._stop.is_set():
            pythoncom.PumpWaitingMessages()
            try:
                kind, arg, fut = self._jobs.get(timeout=0.005)
                try:
                    fut.set_result(self._locate(arg))
                except (pywintypes.com_error, AttributeError, ValueError) as e:
                    fut.set_exception(e)
            except queue.Empty:
                pass
            t = now()
            if t < self._poll_until and t - last_poll >= POLL_EVERY_S:
                last_poll = t
                self._read("poll", t, full=True)
        self._events = None
        self.wd = None
        wd = None                                     # noqa: F841
        import gc
        gc.collect()
        pythoncom.CoUninitialize()

    def _read(self, cause: str, t: float, full: bool) -> None:
        import pywintypes
        try:
            doc = self.wd.ActiveDocument
            sel = self.wd.Selection
            f = sel.Font
            values = {
                "document.name": doc.Name,
                "document.length": doc.Content.End,
                "selection.text": (sel.Text or "")[:100] if sel.End > sel.Start else "",
                "selection.start": sel.Start, "selection.end": sel.End,
                "selection.style": str(sel.Paragraphs(1).Style.NameLocal) if sel.Paragraphs.Count else None,
                "selection.font": f.Name or None,
                "selection.size": None if f.Size in (MIXED, None) else float(f.Size),
                "selection.bold": _tri(f.Bold), "selection.italic": _tri(f.Italic),
                "selection.align": ALIGN.get(sel.ParagraphFormat.Alignment),
            }
            if full:
                n = doc.Paragraphs.Count
                styles, texts = [], []
                for i in range(1, min(n, PARAS) + 1):
                    p = doc.Paragraphs(i)
                    styles.append(str(p.Style.NameLocal))
                    texts.append(p.Range.Text.strip()[:60])
                pages = 0
                try:
                    sec = doc.Sections(1)
                    pages = sec.Headers(1).PageNumbers.Count + sec.Footers(1).PageNumbers.Count
                except pywintypes.com_error:
                    pass
                values.update({"document.paragraphs": n, "document.tables": doc.Tables.Count,
                               "document.page_numbers": pages,
                               "document.body_font": doc.Content.Font.Name or "",
                               "paragraph.styles": styles, "paragraph.texts": texts})
        except (pywintypes.com_error, AttributeError):
            return                                    # Word busy (a dialog, typing): next tick
        self.publish(values, cause, t)

    def _locate(self, target: Target) -> Location | None:
        doc = self.wd.ActiveDocument
        if target.role == "paragraph":
            n = int(target.label)
            if not 1 <= n <= doc.Paragraphs.Count:
                return None
            rng = doc.Paragraphs(n).Range
        else:
            rng = doc.Content
            fnd = rng.Find
            fnd.ClearFormatting()
            if not fnd.Execute(FindText=target.label, MatchCase=False, Forward=True, Wrap=0):
                return None
        left, top, width, height = self.wd.ActiveWindow.GetPoint(0, 0, 0, 0, rng)
        rect = (left, top, left + width, top + height)
        if width < 2 or height < 2 or not win.on_screen(rect):
            return None
        return Location(rect=rect, precision="exact", confidence=0.95, source=self.name)
