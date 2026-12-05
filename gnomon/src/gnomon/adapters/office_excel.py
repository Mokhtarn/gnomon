"""Excel through its own automation interface (COM via pywin32), on one STA thread.

Events give selection and edits within ~6-7 ms (Milestone 0). Charts have no event,
so for 1.5 s after each click or key press the adapter re-reads the cheap state every
60 ms ("triggered polling"). While Excel is busy (a cell being edited, a menu or dialog
open) it delays automation calls rather than failing them (live run 2, 2026-12-02), so there
is no reliable "editing" fact; a failed read is skipped.

Two kinds of reads (decision 69 in docs/DECISIONS.md):
  continuous   read_state(): cheap facts, on every event and poll; usable in conditions
  per request  read_details(): the sheet's contents, read once while the user types the
               request; context for the planner only, never polled

Keys (exact):
  workbook.name, workbook.saved, workbook.sheets (sheet names, in tab order), sheet.name
  selection.range       selected cells as "A1:B7" (None when a chart or shape is selected)
  sheet.used_range      the used range of the active sheet, "A1:B7"
  sheet.charts          number of charts on the active sheet
  sheet.chart_types     their types, e.g. ["column", "line"]
  cell.address          the active cell (the one that takes typing), e.g. "B8"
  cell.formula          its formula, or its constant as text ("=SUM(B2:B7)", "12", "" when empty)
  cell.value            its value (number, text, True/False; errors as text like "#NAME?"; None when empty)
  cell.text             what it displays ("$1,200.00", "#NAME?", "####" when too narrow)
  sheet.last_edit       address of the last edited cells, e.g. "B8" ("" before any edit)
  sheet.edits           how many edits since Gnomon attached (starts at 0; +1 on every edit)
  last_edit.sheet, last_edit.formula, last_edit.value, last_edit.text
                        the same for the last edited cell (the first cell, when several
                        were edited at once); kept up to date as it recalculates
  selection.bold, selection.italic, selection.font, selection.size, selection.number_format,
  selection.fill ("#RRGGBB", "none"), selection.align ("general", "left", "center", ...)
                        the selection's formatting (None when mixed)
  selection.border_top/_bottom/_left/_right ("none", "thin", "double", ...), selection.valign,
  selection.underline, selection.strikethrough, selection.font_color, selection.wrap,
  selection.merged, selection.indent
                        more formatting, read on polls only (decision 84)
  read.<name>           the running plan's declared reads (core/reads.py, decision 79)
Formatting is not an edit: it changes the selection.* facts only.
Locate: role "range" -> the screen rectangle of those cells.
"""
from __future__ import annotations

import datetime as _dt
import queue
import threading
import time
from concurrent.futures import Future
from typing import Any

from gnomon.core.reads import read_all
from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, Location, Target, now
from gnomon.platform import win

POLL_FOR_S, POLL_EVERY_S = 1.5, 0.06
FULL_EVERY = 5                             # every 5th poll (~0.3 s) also reads the sheet list and chart types
RPC_E_CALL_REJECTED = -2147418111          # Excel is busy: editing a cell, a menu or dialog open
DETAIL_ROWS, DETAIL_COLS, DETAIL_CELLS = 30, 10, 60
OTHER_SHEETS, OTHER_CELLS = 4, 30            # per request, the other sheets: smaller
MAX_ERRORS, MAX_CHARTS, MAX_NAMES = 20, 10, 20

# Cell error values arrive as HRESULT-style ints (0x800A07ED for #NAME?): low word -> text
XL_ERRORS = {2000: "#NULL!", 2007: "#DIV/0!", 2015: "#VALUE!", 2023: "#REF!", 2029: "#NAME?",
             2036: "#NUM!", 2042: "#N/A", 2043: "#GETTING_DATA", 2045: "#SPILL!", 2046: "#UNKNOWN!",
             2047: "#FIELD!", 2048: "#CALC!", 2049: "#BLOCKED!", 2050: "#CONNECT!", 2051: "#BUSY!"}
ALIGN = {1: "general", -4131: "left", -4108: "center", -4152: "right", -4130: "justify",
         7: "center across selection", 5: "fill", -4117: "distributed"}
CHART_TYPES = {51: "column", 52: "stacked column", 53: "100% stacked column", 54: "3-D column",
               -4100: "3-D column", 57: "bar", 58: "stacked bar", 59: "100% stacked bar", 4: "line",
               65: "line with markers", 63: "stacked line", 5: "pie", 69: "exploded pie", -4102: "3-D pie",
               -4120: "doughnut", 1: "area", 76: "stacked area", -4169: "scatter", 74: "scatter with lines",
               15: "bubble", -4151: "radar", 111: "waterfall", 118: "histogram", 121: "box and whisker",
               112: "treemap", 120: "sunburst", 113: "funnel", 119: "pareto", 73: "combo"}


# ── value conversion (pure, tested without Excel) ──────────────────────────
def plain(v: Any) -> Any:
    """A cell value as Gnomon reports it: numbers (whole numbers as int), text, True/False,
    None when empty; error values as their text ("#NAME?"); dates as ISO text."""
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, int):
        if v < 0 and ((v & 0xFFFFFFFF) >> 16) == 0x800A and (v & 0xFFFF) in XL_ERRORS:
            return XL_ERRORS[v & 0xFFFF]
        return v
    if isinstance(v, float):
        return int(v) if v.is_integer() and abs(v) < 1e15 else v
    if isinstance(v, _dt.datetime):
        return v.date().isoformat() if (v.hour, v.minute, v.second) == (0, 0, 0) else v.isoformat(" ")
    return str(v)


def color_hex(bgr: Any) -> str | None:
    """Excel's colour int (BGR: red + green*256 + blue*65536) -> "#RRGGBB"."""
    if not isinstance(bgr, (int, float)) or isinstance(bgr, bool) or bgr < 0:
        return None
    b = int(bgr)
    return f"#{b & 0xFF:02X}{(b >> 8) & 0xFF:02X}{(b >> 16) & 0xFF:02X}"


VALIGN = {-4160: "top", -4108: "center", -4107: "bottom", -4130: "justify", -4117: "distributed"}
UNDERLINE = {-4142: "none", 2: "single", -4119: "double", 4: "single accounting", 5: "double accounting"}
BORDER_EDGES = {"left": 7, "top": 8, "bottom": 9, "right": 10}         # xlEdgeLeft..xlEdgeRight
LINE_STYLES = {-4115: "dashed", -4118: "dotted", 4: "dash-dot", 5: "dash-dot-dot", 13: "slanted dash-dot"}
WEIGHTS = {1: "hairline", 2: "thin", -4138: "medium", 4: "thick"}


def border_name(line_style: Any, weight: Any) -> str | None:
    """An edge's border as one word: "none", "thin", "medium", "thick", "double", "dashed",
    "medium dashed", ...; None when the selection's cells differ."""
    if line_style is None or isinstance(line_style, bool):
        return None
    if line_style == -4142:
        return "none"
    if line_style == -4119:
        return "double"
    if line_style == 1:
        return WEIGHTS.get(weight)
    base = LINE_STYLES.get(line_style, f"style {line_style}")
    return f"medium {base}" if weight == -4138 else base


def _addr(rng) -> str | None:
    try:
        return str(rng.Address).replace("$", "")
    except Exception:
        return None


def _formula(cell, has_formula2: bool) -> str:
    """Formula2 shows dynamic-array formulas as typed (Formula adds an @)."""
    f = cell.Formula2 if has_formula2 else cell.Formula
    return f if isinstance(f, str) else ""


def _tri(v):
    return v if isinstance(v, bool) else None


# ── continuous reads ───────────────────────────────────────────────────────
def read_state(xl, last_cell=None, has_formula2: bool = True, full: bool = True,
               formatting: bool = True) -> dict[str, Any]:
    """The facts read on every event and poll. Raises com_error when Excel is busy.
    full=False skips the sheet list and chart types: each sheet or chart object costs ~3 ms
    to fetch (measured 2026-12-02), so they're read on sheet events and every few polls.
    formatting=False skips the newer formatting facts (borders, underline, colours, wrap...),
    ~40% of a read: selection events leave them to the polls that follow every click."""
    wb = xl.ActiveWorkbook
    sh = xl.ActiveSheet
    sel = xl.Selection
    values: dict[str, Any] = {
        "workbook.name": wb.Name,
        "workbook.saved": bool(wb.Saved),
        "sheet.name": sh.Name,
        "selection.range": _addr(sel) if sel is not None and getattr(sel, "Address", None) is not None else None,
        "sheet.used_range": _addr(sh.UsedRange),
    }
    charts = sh.ChartObjects()
    n = charts.Count
    values["sheet.charts"] = n
    if full:
        sheets = wb.Worksheets
        values["workbook.sheets"] = [s.Name for s in sheets][:30]
        values["sheet.chart_types"] = [CHART_TYPES.get(t, str(t)) for t in
                                       (charts.Item(i).Chart.ChartType for i in range(1, min(n, MAX_CHARTS) + 1))]
    cell = xl.ActiveCell
    if cell is not None:
        values.update({"cell.address": _addr(cell), "cell.formula": _formula(cell, has_formula2),
                       "cell.value": plain(cell.Value), "cell.text": str(cell.Text)})
    if values["selection.range"] is not None:
        font, fill = sel.Font, sel.Interior
        size = font.Size
        values.update({
            "selection.bold": _tri(font.Bold), "selection.italic": _tri(font.Italic),
            "selection.font": font.Name if isinstance(font.Name, str) else None,
            "selection.size": float(size) if isinstance(size, (int, float)) and not isinstance(size, bool) else None,
            "selection.number_format": sel.NumberFormat if isinstance(sel.NumberFormat, str) else None,
            "selection.fill": "none" if fill.ColorIndex == -4142 else color_hex(fill.Color),
            "selection.align": ALIGN.get(sel.HorizontalAlignment),
        })
    if values["selection.range"] is not None and formatting:
        font = sel.Font
        values.update({
            "selection.valign": VALIGN.get(sel.VerticalAlignment),
            "selection.underline": UNDERLINE.get(font.Underline),
            "selection.strikethrough": _tri(font.Strikethrough),
            "selection.font_color": color_hex(font.Color),
            "selection.wrap": _tri(sel.WrapText),
            "selection.merged": _tri(sel.MergeCells),
            "selection.indent": sel.IndentLevel if isinstance(sel.IndentLevel, int) else None,
        })
        borders = sel.Borders
        for edge, i in BORDER_EDGES.items():
            b = borders(i)
            values[f"selection.border_{edge}"] = border_name(b.LineStyle, b.Weight)
    if last_cell is not None:
        values.update({"last_edit.sheet": last_cell.Worksheet.Name,
                       "last_edit.formula": _formula(last_cell, has_formula2),
                       "last_edit.value": plain(last_cell.Value), "last_edit.text": str(last_cell.Text)})
    return values


# ── per-request reads ──────────────────────────────────────────────────────
def read_details(xl, has_formula2: bool = True) -> dict[str, Any]:
    """The active sheet's contents for the planner, capped. Each part's time is in read_ms."""
    out: dict[str, Any] = {}
    ms: dict[str, float] = {}
    clock = time.perf_counter

    t = clock()
    wb, sh = xl.ActiveWorkbook, xl.ActiveSheet
    used = sh.UsedRange
    out["sheets"] = [s.Name for s in wb.Worksheets][:30]
    out["active sheet"] = f"{sh.Name}, used range {_addr(used)}"
    ms["sheets"] = _ms(t)

    t = clock()
    out["cells"], out["cells note"] = sheet_cells(sh, has_formula2, DETAIL_CELLS)
    ms["cells"] = _ms(t)

    # the other sheets too, smaller: a request often names data on another sheet ("sum the
    # sales on here"); without them the planner spent a look step just to see it (live run 2)
    t = clock()
    others = {}
    for other in wb.Worksheets:
        if other.Name == sh.Name:
            continue
        if len(others) >= OTHER_SHEETS:
            others["(more sheets)"] = "not read"
            break
        cells, note = sheet_cells(other, has_formula2, OTHER_CELLS)
        others[other.Name] = {"used range": _addr(other.UsedRange), "cells": cells, "note": note} if cells else "empty"
    out["other sheets"] = others
    ms["other sheets"] = _ms(t)

    t = clock()
    out["errors"] = _errors(sh, has_formula2)
    ms["errors"] = _ms(t)

    t = clock()
    charts = []
    objs = sh.ChartObjects()
    for i in range(1, min(objs.Count, MAX_CHARTS) + 1):
        ch = objs.Item(i).Chart
        d = {"name": objs.Item(i).Name, "type": CHART_TYPES.get(ch.ChartType, str(ch.ChartType))}
        if ch.HasTitle:
            d["title"] = ch.ChartTitle.Text
        sc = ch.SeriesCollection()
        d["series"] = [str(sc.Item(j).Formula) for j in range(1, min(sc.Count, 5) + 1)]
        charts.append(d)
    out["charts"] = charts
    ms["charts"] = _ms(t)

    t = clock()
    tables = sh.ListObjects
    out["tables"] = [f"{tables.Item(i).Name} {_addr(tables.Item(i).Range)}" for i in range(1, tables.Count + 1)][:10]
    names = []
    for i in range(1, wb.Names.Count + 1):
        nm = wb.Names.Item(i)
        if nm.Visible and len(names) < MAX_NAMES:
            names.append(f"{nm.Name} {nm.RefersTo}")
    out["named ranges"] = names
    ms["tables and names"] = _ms(t)
    out["read_ms"] = ms
    return out


def sheet_cells(sh, has_formula2: bool, max_cells: int) -> tuple[dict[str, str], str]:
    """A sheet's first filled cells ({"B8": "8350   [=SUM(B2:B7)]"}) and a note on what's left out."""
    used = sh.UsedRange
    rows, cols = min(used.Rows.Count, DETAIL_ROWS), min(used.Columns.Count, DETAIL_COLS)
    top, left = used.Row, used.Column
    # (early-bound pywin32 maps Range.Resize to something else: build the block from its corners)
    block = sh.Range(sh.Cells(top, left), sh.Cells(top + rows - 1, left + cols - 1))
    vals, forms = _grid(block.Value), _grid(block.Formula2 if has_formula2 else block.Formula)
    cells: dict[str, str] = {}
    for r in range(min(rows, len(vals))):
        for c in range(min(cols, len(vals[r]))):
            v, f = plain(vals[r][c]), forms[r][c]
            if v is None and not f:
                continue
            if len(cells) >= max_cells:
                break
            shown = "" if v is None else str(v)
            cells[_a1(top + r, left + c)] = f"{shown}   [{f}]" if isinstance(f, str) and f.startswith("=") else shown
    if used.Rows.Count > rows or used.Columns.Count > cols or len(cells) >= max_cells:
        note = (f"only the first {len(cells)} filled cells of the top-left {rows}x{cols} of {_addr(used)}; "
                f"formulas in [brackets]")
    else:
        note = "every filled cell; formulas in [brackets]"
    return cells, note


def _errors(sh, has_formula2: bool) -> list[str]:
    """Every error cell on the sheet (up to MAX_ERRORS): 'Sheet1!A1 #NAME? (=SUMM(B2:B7))'."""
    import pywintypes
    found = []
    for kind in (-4123, 2):                       # formulas, then constants
        try:
            rng = sh.UsedRange.SpecialCells(kind, 16)     # 16: errors
        except pywintypes.com_error:              # "No cells were found"
            continue
        for a in range(1, rng.Areas.Count + 1):
            area = rng.Areas(a)
            for r in range(1, area.Rows.Count + 1):
                for c in range(1, area.Columns.Count + 1):
                    if len(found) >= MAX_ERRORS:
                        return found
                    cell = area.Cells(r, c)
                    f = _formula(cell, has_formula2)
                    found.append(f"{sh.Name}!{_addr(cell)} {plain(cell.Value)}" + (f" ({f})" if f.startswith("=") else ""))
    return found


def _grid(v) -> list[list]:
    """Range.Value is a scalar for one cell, else a tuple of row tuples."""
    if not isinstance(v, tuple):
        return [[v]]
    return [list(row) for row in v]


def _a1(row: int, col: int) -> str:
    s = ""
    while col:
        col, r = divmod(col - 1, 26)
        s = chr(65 + r) + s
    return f"{s}{row}"


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 1)


class ExcelAdapter(BaseAdapter):
    name = "office.excel"
    capabilities = Capabilities(state=True, locate="exact", locate_ms=6, event_ms=7)

    def __init__(self) -> None:
        super().__init__()
        self._jobs: queue.Queue = queue.Queue()
        self._poll_until = 0.0
        self._edits = 0
        self._last_cell = None                    # COM Range of the last edited cell (STA thread only)
        self._formula2 = True
        self._charts_seen = -1
        self._reads: list = []                    # the running plan's declared reads
        self.read_failures: dict[str, str] = {}
        self._health = Health("down", "not started")
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.read_ms: list[float] = []            # recent continuous-read times, for measurements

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
        self._tick = 0.0                              # stopping is not stalling
        # wait for the COM thread to let go of Excel before a new adapter attaches
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def health(self) -> Health:
        return self._health

    def user_acted(self, kind: str, t: float) -> None:
        self._poll_until = now() + POLL_FOR_S

    def describe(self) -> list[KeySpec]:
        k = KeySpec
        return [k("workbook.name", "str", "the active workbook"),
                k("workbook.saved", "bool", "the workbook has no unsaved changes"),
                k("workbook.sheets", "list[str]", "sheet names in tab order (a rename shows within ~0.3 s)"),
                k("sheet.name", "str", "the active sheet"),
                k("selection.range", "str", 'selected cells, e.g. "A1:B7"; None if a chart is selected'),
                k("sheet.used_range", "str", "the sheet's used range"),
                k("sheet.charts", "int", "charts on the active sheet"),
                k("sheet.chart_types", "list[str]", 'their types, e.g. ["column", "line", "pie"]'),
                k("cell.address", "str", 'the active cell, the one typing goes into, e.g. "B8"'),
                k("cell.formula", "str", 'the active cell\'s formula as Excel stores it ("=SUM(B2:B7)"), '
                  'or its constant as text ("12", "Sales"); "" when empty'),
                k("cell.value", "any", 'the active cell\'s value: a number, text or True/False; an error '
                  'as its text, e.g. "#NAME?"; None when empty'),
                k("cell.text", "str", 'what the active cell displays, e.g. "$1,200.00" or "#NAME?"'),
                k("sheet.last_edit", "str", 'address of the last edited cells, e.g. "B8"; "" before any edit'),
                k("sheet.edits", "int", "number of cell edits so far (starts at 0); grows on every commit, "
                  "whatever was typed, and not on formatting"),
                k("last_edit.sheet", "str", "the sheet of the last edited cell"),
                k("last_edit.formula", "str", 'the last edited cell\'s formula or constant, like cell.formula; '
                  '"" before any edit. After typing and Enter, this is the typed cell (the selection moves on)'),
                k("last_edit.value", "any", "the last edited cell's value, like cell.value (kept current as it "
                  "recalculates)"),
                k("last_edit.text", "str", "what the last edited cell displays, like cell.text"),
                k("selection.bold", "bool", "the selected cells are bold (None when mixed)"),
                k("selection.italic", "bool", "italic (None when mixed)"),
                k("selection.font", "str", "font name (None when mixed)"),
                k("selection.size", "float", "font size in points (None when mixed)"),
                k("selection.number_format", "str",
                  'number format of the selection, e.g. "General", "$#,##0.00" (None when mixed)'),
                k("selection.fill", "str", 'fill colour as "#RRGGBB", "none" without a fill (None when mixed)'),
                k("selection.align", "str", 'horizontal alignment: "general", "left", "center", "right", '
                  '"justify" (None when mixed)'),
                k("selection.valign", "str", 'vertical alignment: "top", "center", "bottom" (None when mixed)'),
                k("selection.underline", "str", '"none", "single", "double", "single accounting", '
                  '"double accounting" (None when mixed)'),
                k("selection.strikethrough", "bool", "strikethrough (None when mixed)"),
                k("selection.font_color", "str", 'font colour "#RRGGBB" (None when mixed)'),
                k("selection.wrap", "bool", "Wrap Text is on (None when mixed)"),
                k("selection.merged", "bool", "the cells are merged (None when mixed)"),
                k("selection.indent", "int", "indent level (None when mixed)"),
                k("selection.border_<edge>", "str", 'the selection\'s outer border on each edge: '
                  'selection.border_top, selection.border_bottom, selection.border_left, '
                  'selection.border_right; "none", "hairline", "thin", "medium", "thick", "double", '
                  '"dashed", "dotted", "medium dashed", ... (None when the cells differ). These are the '
                  "line's real weight, not the ribbon item's name: \"Thick Box Border\", \"Thick Outside "
                  "Borders\" and \"Thick Bottom Border\" draw \"medium\" (Weight -4138); \"thick\" (Weight 4) only "
                  "comes from Format Cells' heaviest line. \"All Borders\" and \"Outside Borders\" draw \"thin\"")]

    def reads_help(self) -> list[str]:
        return ['Any other Excel property, by its object-model path from ActiveSheet, ActiveWorkbook, '
                'ActiveCell, ActiveWindow, Selection, Worksheets("Sales") or Range("A1"). Properties and '
                'collection lookups only, no methods. Examples: {name: "frozen", path: '
                '"ActiveWindow.FreezePanes"}, {name: "filter_on", path: "ActiveSheet.AutoFilterMode"}, '
                '{name: "tab_color", path: \'Worksheets("Sales").Tab.Color\'}, {name: "b_width", '
                'path: \'ActiveSheet.Range("B1").ColumnWidth\'}, {name: "c2_rule_count", path: '
                '\'ActiveSheet.Range("C2").FormatConditions.Count\'}. Values come back as Excel returns '
                'them: enums as numbers (Excel\'s xl constants), colours as BGR numbers (red + green*256 + '
                'blue*65536), True/False, numbers, text.']

    def set_reads(self, reads: list) -> None:
        gone = [f"read.{r.name}" for r in self._reads if r.name not in {n.name for n in reads}]
        self._reads = list(reads)
        self.read_failures = {}
        if gone:
            self.publish({}, "reads_changed", now(), removed=gone)
        if reads and self._thread is not None:
            self._jobs.put(("read_now", None, Future()))   # values at once, not at the next action

    def pointing(self) -> list[str]:
        return ['target {label: "<A1-style address, e.g. B2:B7 or C9>", role: "range"}: the exact cells. '
                'Use for anything on the sheet: data to select, a cell to type in.']

    def locate(self, target: Target) -> Location | None:
        if target.role != "range" or self._thread is None:
            return None
        return self._job("locate", target, 0.5)

    def details(self) -> dict[str, Any]:
        if self._thread is None:
            return {}
        try:
            return self._job("details", None, 2.0, raise_errors=True) or {}
        except Exception as e:
            if getattr(e, "hresult", None) == RPC_E_CALL_REJECTED:
                return {"note": "Excel was busy (a cell being edited, or a dialog open), so the sheet's "
                                "contents couldn't be read; rely on the screenshot"}
            return {"note": f"couldn't read the sheet's contents ({type(e).__name__})"}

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
            xl = win32com.client.gencache.EnsureDispatch(win32com.client.GetActiveObject("Excel.Application"))
            if xl.ActiveWorkbook is None:
                raise RuntimeError("no workbook open")
        except Exception as e:
            started.set_result(Health("down", f"can't reach Excel: {e!r}",
                                      "Open a workbook in Excel, then start the task again."))
            return
        self.xl = xl
        try:
            xl.ActiveCell.Formula2                    # Excel 365; older versions only have Formula
        except AttributeError:
            self._formula2 = False
        except pywintypes.com_error:
            pass
        adapter = self

        class Events:
            def OnSheetSelectionChange(self, sh, target):
                adapter._read("event:selection", now())

            def OnSheetChange(self, sh, target):
                t = now()
                adapter._edits += 1
                rng = win32com.client.Dispatch(target)
                a = _addr(rng)
                try:
                    adapter._last_cell = rng.Cells(1, 1)
                except pywintypes.com_error:
                    adapter._last_cell = None
                # one change with the counter, the address and the cell's contents together,
                # so a condition never sees the new count with the previous cell's formula
                adapter._read("event:sheet_change", t, extra={"sheet.last_edit": a or "",
                                                               "sheet.edits": adapter._edits})

            def OnSheetActivate(self, sh):                # also fires for a new sheet
                adapter._read("event:sheet_activate", now(), full=True)

            def OnWorkbookActivate(self, wb):
                adapter._read("event:workbook_activate", now(), full=True)

        self._events = win32com.client.WithEvents(xl, Events)
        # known starting values, so changed()/grows() see the first edit
        self.publish({"sheet.last_edit": "", "sheet.edits": 0, "last_edit.sheet": "", "last_edit.formula": "",
                      "last_edit.value": None, "last_edit.text": ""}, "start", now())
        self._read("start", now(), full=True)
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
                        self._read("reads_set", now())
                        fut.set_result(None)
                    else:
                        fut.set_result(read_details(xl, self._formula2))
                except (pywintypes.com_error, AttributeError) as e:
                    fut.set_exception(e)
            except queue.Empty:
                pass
            t = now()
            if t < self._poll_until and t - last_poll >= POLL_EVERY_S:
                last_poll, polls = t, polls + 1
                self._read("poll", t, full=polls % FULL_EVERY == 0)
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
        self._last_cell = None
        self.xl = None
        xl = None                                     # noqa: F841 (drop the local reference too)
        import gc
        gc.collect()
        pythoncom.CoUninitialize()

    def _read(self, cause: str, t: float, extra: dict | None = None, full: bool = False) -> None:
        import pywintypes
        t0 = time.perf_counter()
        try:
            fmt = not cause.startswith("event:selection")
            values = read_state(self.xl, self._last_cell, self._formula2, full, fmt)
            if not full and values["sheet.charts"] != self._charts_seen:
                # a chart was added or removed: its type matters now (chart steps)
                values = read_state(self.xl, self._last_cell, self._formula2, True, fmt)
            self._charts_seen = values["sheet.charts"]
            reads = self._reads
            if reads:                                 # the running plan's own facts (decision 79)
                values.update(read_all(self.xl, reads, plain, self.read_failures))
        except (pywintypes.com_error, AttributeError):
            if extra:                                 # Excel busy: keep the edit facts, retry next tick
                self.publish(extra, cause, t)
            return
        self.read_ms = (self.read_ms + [round((time.perf_counter() - t0) * 1000, 2)])[-200:]
        self.publish({**values, **(extra or {})}, cause, t)

    def _locate(self, target: Target) -> Location | None:
        xl = self.xl
        rng = xl.ActiveSheet.Range(target.label)
        pane = xl.ActiveWindow.ActivePane
        rect = (pane.PointsToScreenPixelsX(rng.Left), pane.PointsToScreenPixelsY(rng.Top),
                pane.PointsToScreenPixelsX(rng.Left + rng.Width), pane.PointsToScreenPixelsY(rng.Top + rng.Height))
        origin, f = win.dpi_fix(xl.Hwnd)              # screens with different scaling (decision 117)
        if f != 1.0:
            rect = win.scale_rect(rect, origin, f)
        if rect[2] - rect[0] < 2 or not win.on_screen(rect):
            return None
        # Only the part inside Excel's window counts (the range may be partly scrolled away)
        l, t, r, b = win.rect_of(xl.Hwnd)
        rect = (max(rect[0], l), max(rect[1], t), min(rect[2], r), min(rect[3], b))
        if rect[2] - rect[0] < 2 or rect[3] - rect[1] < 2:
            return None
        return Location(rect=rect, precision="exact", confidence=0.95, source=self.name)
