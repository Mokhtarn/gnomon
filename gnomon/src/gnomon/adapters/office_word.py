"""Word through its own automation interface (COM via pywin32), on one STA thread.

Same pattern as Excel: Word's events give selection changes (~28 ms in Milestone 0); edits
and formatting raise no event, so after each click or key press the adapter re-reads for
1.5 s. Reading every paragraph is the slow part, so only the first PARAS are polled.

Two kinds of reads (decisions 69 and 73 in docs/DECISIONS.md):
  continuous   read_state(): cheap facts, on every event and poll; usable in conditions
  per request  read_details(): the document's outline, tables, headers and page setup, read
               once while the user types the request; context for the planner only

Keys (exact):
  document.name, document.paragraphs (count), document.tables (count), document.images (count)
  document.length        characters in the document body (changes on every edit)
  document.saved         no unsaved changes
  document.track_changes Track Changes is on
  document.page_numbers  page numbers in the first section's headers and footers (count)
  document.body_font     font of the whole body, "" when mixed
  paragraph.styles       style name of each of the first paragraphs, by position
  paragraph.texts        their text (first 60 characters)
  selection.text         selected text (first 100 characters), "" for a plain cursor
  selection.start, selection.end   character positions
  selection.paragraph    number of the paragraph the selection starts in (1 = first)
  selection.style        style of the paragraph the selection starts in
  selection.font, selection.size, selection.bold, selection.italic, selection.underline,
  selection.color ("#RRGGBB")       (None when mixed)
  selection.align        left | center | right | justify
  selection.list         "bullets", "numbers", "" when not in a list
Locate: role "text" -> where those words are on screen; role "paragraph" -> paragraph n.
"""
from __future__ import annotations

import queue
import threading
import time
from concurrent.futures import Future
from typing import Any

from gnomon.core.reads import read_all
from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, Location, Target, now
from gnomon.platform import win

POLL_FOR_S, POLL_EVERY_S = 1.5, 0.12
FULL_EVERY = 4                      # every 4th poll (~0.5 s) is a full read
PARAS = 20
TEXT_WINDOW = 20000                 # characters read in one call for the paragraph texts
OUTLINE_PARAS, OUTLINE_CHARS = 60, 100
ALIGN = {0: "left", 1: "center", 2: "right", 3: "justify"}
MIXED = 9999999                     # Word's "mixed" value for font properties
LIST_TYPES = {0: "", 1: "numbers", 2: "bullets", 3: "numbers", 4: "numbers", 5: "numbers", 6: "bullets"}
COLOR_AUTO = -16777216              # wdColorAutomatic
HIGHLIGHTS = {0: "none", 1: "black", 2: "blue", 3: "turquoise", 4: "bright green", 5: "pink", 6: "red", 7: "yellow", 8: "white", 9: "dark blue", 10: "teal", 11: "green", 12: "violet", 13: "dark red", 14: "dark yellow", 15: "gray 50%", 16: "gray 25%"}


def _tri(v):
    """Word's -1/0/9999999 -> True/False/None."""
    if v in (MIXED, None):
        return None
    return bool(v)


def color_hex(v) -> str | None:
    """Word's font colour (BGR int, or automatic) -> "#RRGGBB", "auto"; None when mixed."""
    if v == COLOR_AUTO:
        return "auto"
    if not isinstance(v, int) or isinstance(v, bool) or v < 0 or v == MIXED:
        return None
    return f"#{v & 0xFF:02X}{(v >> 8) & 0xFF:02X}{(v >> 16) & 0xFF:02X}"


def read_state(wd, level: str = "full") -> dict[str, Any]:
    """The facts, in three levels (each Word call costs ~2-3 ms, measured 2026-12-02):
      "selection"  on selection events: the selection's main facts and the document length
      "fast"       every poll: + the selection's paragraph number, underline, colour, list;
                   paragraph count and texts (the texts in one call)
      "full"       every few polls: + paragraph styles (a call per paragraph), tables,
                   pictures, page numbers, body font, Track Changes"""
    doc = wd.ActiveDocument
    sel = wd.Selection
    f = sel.Font
    start = sel.Start
    end = doc.Content.End
    values = {
        "document.name": doc.Name,
        "document.length": end,
        "document.saved": bool(doc.Saved),
        "selection.text": (sel.Text or "")[:100] if sel.End > sel.Start else "",
        "selection.start": start, "selection.end": sel.End,
        "selection.style": str(sel.Paragraphs(1).Style.NameLocal) if sel.Paragraphs.Count else None,
        "selection.font": f.Name or None,
        "selection.size": None if f.Size in (MIXED, None) else float(f.Size),
        "selection.bold": _tri(f.Bold), "selection.italic": _tri(f.Italic),
        "selection.align": ALIGN.get(sel.ParagraphFormat.Alignment),
    }
    if level == "selection":
        return values
    values.update({                                       # ~12 ms more: on polls, not events
        "selection.paragraph": doc.Range(0, min(start + 1, end)).Paragraphs.Count,
        "selection.underline": None if f.Underline in (MIXED, None) else bool(f.Underline),
        "selection.color": color_hex(f.Color),
        "selection.list": LIST_TYPES.get(sel.Range.ListFormat.ListType, "numbers"),
        "selection.strikethrough": _tri(f.StrikeThrough),
        "selection.highlight": HIGHLIGHTS.get(sel.Range.HighlightColorIndex),
    })
    n = doc.Paragraphs.Count
    values["document.paragraphs"] = n
    values["paragraph.texts"] = first_paragraphs(doc.Range(0, min(end, TEXT_WINDOW)).Text, min(n, PARAS))
    if level == "full":
        import pywintypes
        styles, p = [], doc.Paragraphs.First
        for _ in range(min(n, PARAS)):                    # walk: Paragraphs(i) recounts from the start
            styles.append(str(p.Style.NameLocal))
            p = p.Next()
            if p is None:
                break
        pages = 0
        try:
            sec = doc.Sections(1)
            pages = sec.Headers(1).PageNumbers.Count + sec.Footers(1).PageNumbers.Count
        except pywintypes.com_error:
            pass
        values.update({"document.tables": doc.Tables.Count,
                       "document.images": doc.InlineShapes.Count + doc.Shapes.Count,
                       "document.track_changes": bool(doc.TrackRevisions),
                       "document.page_numbers": pages,
                       "document.body_font": doc.Content.Font.Name or "",
                       "paragraph.styles": styles})
    return values


def first_paragraphs(text: str, n: int, chars: int = 60) -> list[str]:
    """The first n paragraphs' text from one Range.Text read ("\\r" ends a paragraph; table
    cells end in "\\r\\x07")."""
    parts = (text or "").replace("\x07", "").split("\r")
    return [p.strip()[:chars] for p in parts[:n]]


def read_details(wd) -> dict[str, Any]:
    """The document for the planner, capped. Each part's time is in read_ms."""
    import pywintypes
    out: dict[str, Any] = {}
    ms: dict[str, float] = {}
    doc = wd.ActiveDocument

    t = time.perf_counter()
    n = doc.Paragraphs.Count
    end = doc.Content.End
    texts = first_paragraphs(doc.Range(0, min(end, TEXT_WINDOW * 3)).Text, min(n, OUTLINE_PARAS), 10_000)
    outline, p = [], doc.Paragraphs.First
    for i, text in enumerate(texts, start=1):
        style = str(p.Style.NameLocal) if p is not None else "?"
        outline.append(f"{i} [{style}] {text[:OUTLINE_CHARS]}" + ("..." if len(text) > OUTLINE_CHARS else ""))
        p = p.Next() if p is not None else None
    out["paragraphs"] = outline
    if n > OUTLINE_PARAS:
        out["paragraphs note"] = f"the first {OUTLINE_PARAS} of {n} paragraphs"
    ms["paragraphs"] = _ms(t)

    t = time.perf_counter()
    tables = []
    for i in range(1, min(doc.Tables.Count, 10) + 1):
        tb = doc.Tables(i)
        try:
            first = " | ".join(c.Range.Text.strip("\r\x07 ")[:20] for c in tb.Rows(1).Cells)
        except pywintypes.com_error:              # merged cells: rows can't be read one by one
            first = "(merged cells)"
        tables.append(f"table {i}: {tb.Rows.Count} rows x {tb.Columns.Count} columns; first row: {first}")
    out["tables"] = tables
    ms["tables"] = _ms(t)

    t = time.perf_counter()
    sec = doc.Sections(1)
    hf = {}
    for label, coll in (("header", sec.Headers), ("footer", sec.Footers)):
        text = coll(1).Range.Text.strip()
        if text:
            hf[label] = text[:120]
    out["header and footer"] = hf
    ps = sec.PageSetup
    out["page setup"] = {"orientation": "landscape" if ps.Orientation == 1 else "portrait",
                         "margins cm (top, bottom, left, right)":
                             [round(m / 28.3465, 2) for m in (ps.TopMargin, ps.BottomMargin, ps.LeftMargin, ps.RightMargin)]}
    out["sections"] = doc.Sections.Count
    out["comments"] = doc.Comments.Count
    ms["header, footer, page setup"] = _ms(t)

    t = time.perf_counter()
    out["pages"] = doc.ComputeStatistics(2)              # wdStatisticPages (may repaginate)
    ms["pages"] = _ms(t)
    out["read_ms"] = ms
    return out


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 1)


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
        self.read_ms: list[float] = []
        self._reads: list = []                    # the running plan's declared reads
        self.read_failures: dict[str, str] = {}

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
        self._tick = 0.0                              # stopping is not stalling
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def health(self) -> Health:
        return self._health

    def user_acted(self, kind: str, t: float) -> None:
        self._poll_until = now() + POLL_FOR_S

    def describe(self) -> list[KeySpec]:
        k = KeySpec
        return [k("document.name", "str", "the open document"),
                k("document.saved", "bool", "the document has no unsaved changes"),
                k("document.paragraphs", "int", "number of paragraphs"),
                k("document.tables", "int", "number of tables"),
                k("document.images", "int", "number of pictures and shapes"),
                k("document.length", "int", "characters in the body; changes on every edit"),
                k("document.track_changes", "bool", "Track Changes is on"),
                k("document.page_numbers", "int", "page numbers in the headers and footers (0 = none)"),
                k("document.body_font", "str", 'font of the whole body, "" when mixed'),
                k("paragraph.styles", "list[str]", f"style of each of the first {PARAS} paragraphs, "
                  "paragraph.styles[0] is the first; updates within ~0.5 s (selection.style is immediate)"),
                k("paragraph.texts", "list[str]", f"text of the first {PARAS} paragraphs (60 characters)"),
                k("selection.text", "str", 'selected text (100 characters), "" for a plain cursor'),
                k("selection.start", "int", "selection start, in characters"),
                k("selection.end", "int", "selection end, in characters"),
                k("selection.paragraph", "int", "number of the paragraph the selection starts in (1 = first)"),
                k("selection.style", "str", "style of the paragraph the selection is in"),
                k("selection.font", "str", "font name, None when mixed"),
                k("selection.size", "float", "font size, None when mixed"),
                k("selection.bold", "bool", "bold, None when mixed"),
                k("selection.italic", "bool", "italic, None when mixed"),
                k("selection.underline", "bool", "underlined, None when mixed"),
                k("selection.color", "str", 'font colour "#RRGGBB", or "auto"; None when mixed'),
                k("selection.align", "str", "paragraph alignment: left, center, right, justify"),
                k("selection.list", "str", '"bullets" or "numbers" when the selection is in a list, else ""'),
                k("selection.strikethrough", "bool", "strikethrough, None when mixed"),
                k("selection.highlight", "str", 'highlight colour: "none", "yellow", "bright green", ... '
                  '(None when mixed)')]

    def reads_help(self) -> list[str]:
        return ['Any other Word property, by its object-model path from ActiveDocument, Selection or '
                'ActiveWindow. Properties and collection lookups only, no methods. Examples: '
                '{name: "p3_space_after", path: "ActiveDocument.Paragraphs(3).SpaceAfter"}, '
                '{name: "orientation", path: "ActiveDocument.PageSetup.Orientation"}, '
                '{name: "toc_count", path: "ActiveDocument.TablesOfContents.Count"}, '
                '{name: "sel_caps", path: "Selection.Font.AllCaps"}. Values come back as Word returns '
                'them: enums as numbers (the wd constants; True is -1 for many font properties), '
                'sizes in points, True/False, numbers, text.']

    def set_reads(self, reads: list) -> None:
        gone = [f"read.{r.name}" for r in self._reads if r.name not in {n.name for n in reads}]
        self._reads = list(reads)
        self.read_failures = {}
        if gone:
            self.publish({}, "reads_changed", now(), removed=gone)
        if reads and self._thread is not None:
            self._jobs.put(("read_now", None, Future()))   # values at once, not at the next action

    def pointing(self) -> list[str]:
        return ['target {label: "<a few exact words from the document>", role: "text"}: those words '
                'on the page (the first place they occur)',
                'target {label: "<paragraph number, 1 = first>", role: "paragraph"}: that whole paragraph']

    def locate(self, target: Target) -> Location | None:
        if target.role not in ("text", "paragraph") or self._thread is None:
            return None
        return self._job("locate", target, 0.5)

    def details(self) -> dict[str, Any]:
        if self._thread is None:
            return {}
        try:
            return self._job("details", None, 2.0, raise_errors=True) or {}
        except Exception as e:
            return {"note": f"couldn't read the document's outline ({type(e).__name__}); rely on the screenshot"}

    def _job(self, kind: str, arg, timeout: float, raise_errors: bool = False):
        f: Future = Future()
        self._jobs.put((kind, arg, f))
        try:
            return f.result(timeout=timeout)
        except Exception:
            if raise_errors:
                raise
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
                adapter._read("event:selection", now(), "selection")

            def OnDocumentChange(self):                   # another document became active
                adapter._read("event:document", now(), "full")

        self._events = win32com.client.WithEvents(wd, Events)
        self._read("start", now(), "full")
        started.set_result(Health())
        last_poll, polls = 0.0, 0
        while not self._stop.is_set():
            self._tick = now()                        # heartbeat: a stuck call freezes it (stalled())
            pythoncom.PumpWaitingMessages()
            try:
                kind, arg, fut = self._jobs.get(timeout=0.005)
                try:
                    if kind == "locate":
                        fut.set_result(self._locate(arg))
                    elif kind == "read_now":
                        self._read("reads_set", now(), "selection")
                        fut.set_result(None)
                    else:
                        fut.set_result(read_details(wd))
                except (pywintypes.com_error, AttributeError, ValueError) as e:
                    fut.set_exception(e)
            except queue.Empty:
                pass
            t = now()
            if t < self._poll_until and t - last_poll >= POLL_EVERY_S:
                last_poll, polls = t, polls + 1
                self._read("poll", t, "full" if polls % FULL_EVERY == 0 else "fast")
        while not self._jobs.empty():
            try:
                _, _, fut = self._jobs.get_nowait()
                fut.set_result(None)
            except Exception:
                break
        self._events = None
        self.wd = None
        wd = None                                     # noqa: F841
        import gc
        gc.collect()
        pythoncom.CoUninitialize()

    def _read(self, cause: str, t: float, level: str) -> None:
        import pywintypes
        t0 = time.perf_counter()
        try:
            values = read_state(self.wd, level)
            if self._reads:                           # the running plan's own facts (decision 79)
                values.update(read_all(self.wd, self._reads, failed=self.read_failures))
        except (pywintypes.com_error, AttributeError):
            return                                    # Word busy (a dialog, typing): next tick
        if level != "selection":
            self.read_ms = (self.read_ms + [round((time.perf_counter() - t0) * 1000, 2)])[-200:]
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
