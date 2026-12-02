"""Plan-declared reads (decision 79): extra facts a plan asks for, read from the app's own
object model while that plan runs.

A plan says, for example,
    reads: [{name: "bottom", path: 'ActiveSheet.Range("A8:B8").Borders(9).LineStyle'}]
and its conditions use read.bottom like any fact (read.bottom == -4119, Excel's xlDouble).
The adapter reads every declared path along with its normal facts, on each event and poll,
and only while that plan runs: the cost scales with what the plan needs, not with
everything the app could report.

Paths are parsed here (Python syntax, nothing executed) and must be read-only:
  - start at one of the app's root objects (ActiveSheet, Selection, ActiveDocument, ...)
  - then only property reads (.LineStyle) and lookups in collections (Range("A1"),
    Borders(9), Worksheets("Sales"), Paragraphs(3)), with text or number arguments
  - never a name that does something (Delete, Select, Add..., Clear..., Save..., ...)
  - the value at the end must be plain: a number, text, True/False or None
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Any, Callable

MAX_READS = 8
NAME = re.compile(r"^[A-Za-z_]\w{0,40}$")

ROOTS = {
    "excel": {"Application", "ActiveWorkbook", "ActiveSheet", "ActiveCell", "ActiveWindow", "ActiveChart",
              "Selection", "Workbooks", "Worksheets", "Sheets", "Range", "Cells", "Rows", "Columns", "Names"},
    "word": {"Application", "ActiveDocument", "ActiveWindow", "Selection", "Documents"},
}
# names that may be called: collection lookups and parameterised properties only
CALLS = {
    "Range", "Cells", "Rows", "Columns", "Areas", "Offset", "Resize", "Item", "Borders", "Worksheets",
    "Sheets", "Workbooks", "ChartObjects", "Charts", "SeriesCollection", "Axes", "Points", "Names",
    "ListObjects", "ListColumns", "ListRows", "Shapes", "Hyperlinks", "FormatConditions", "Comments",
    "Characters", "Panes", "Windows", "PivotTables", "Paragraphs", "Tables", "Cell", "Sections",
    "Headers", "Footers", "InlineShapes", "Styles", "Words", "Sentences", "Lists", "Revisions",
    "ContentControls", "Bookmarks", "Documents", "Fields", "TablesOfContents", "Footnotes", "Endnotes",
}
# never: names that act. Prefixes, then exact names.
BLOCK_PREFIX = ("Add", "Delete", "Remove", "Clear", "Copy", "Cut", "Paste", "Insert", "Save", "Close",
                "Quit", "Print", "Run", "Calculate", "Refresh", "Sort", "AutoFit", "AutoFill", "Merge",
                "UnMerge", "Undo", "Redo", "Apply", "Export", "Import", "Protect", "Unprotect", "Execute",
                "Replace", "Find", "Goto", "GoTo", "Open", "Reset", "Toggle", "Ungroup", "Convert", "Follow",
                "Evaluate", "Send", "Kill", "Speak", "Wait", "OnKey", "OnTime", "Dialog")
BLOCK_EXACT = {"Select", "Activate", "Show", "Move", "Group", "Fill", "Update", "Edit", "Repeat", "New",
               "Collapse", "Expand", "Extend", "Shrink", "Split", "Recalculate", "Repaginate",
               "ComputeStatistics"}


class ReadError(ValueError):
    pass


@dataclass(frozen=True)
class Read:
    name: str
    path: str
    steps: tuple                    # (("attr", name) | ("call", name, args)), first is the root


def blocked(name: str) -> bool:
    return name in BLOCK_EXACT or any(name.startswith(p) for p in BLOCK_PREFIX)


def parse(app: str, name: str, path: str) -> Read:
    """A validated read, or ReadError saying what's wrong (sent back in the repair round)."""
    roots = ROOTS.get(app)
    if not roots:
        raise ReadError("this app has no object model to read; use the listed facts")
    if not NAME.match(name or ""):
        raise ReadError(f"read name {name!r} must be a short identifier")
    try:
        tree = ast.parse((path or "").strip(), mode="eval").body
    except SyntaxError as e:
        raise ReadError(f"bad path {path!r}: {e.msg}") from None
    steps: list = []

    def walk(n) -> None:
        if isinstance(n, ast.Name):
            if n.id not in roots:
                raise ReadError(f"path must start at one of {sorted(roots)}, not {n.id!r}")
            steps.append(("attr", n.id))
        elif isinstance(n, ast.Attribute):
            walk(n.value)
            if blocked(n.attr):
                raise ReadError(f"{n.attr!r} acts on the app; only property reads are allowed")
            steps.append(("attr", n.attr))
        elif isinstance(n, ast.Call):
            if n.keywords:
                raise ReadError(f"no keyword arguments in {path!r}")
            fn = n.func
            if isinstance(fn, ast.Name):                    # Range("A1") straight off the app: the active sheet's
                if fn.id not in roots or fn.id not in CALLS:
                    raise ReadError(f"{fn.id}(...) can't start a path")
                callee = fn.id
            elif isinstance(fn, ast.Attribute):
                walk(fn.value)
                callee = fn.attr
            else:
                raise ReadError(f"not a lookup: {ast.unparse(n)!r}")
            if callee not in CALLS or blocked(callee):
                raise ReadError(f"{callee}(...) isn't an allowed lookup; allowed: collections like "
                                f"Range, Cells, Borders, Item, Worksheets, Paragraphs")
            args = []
            for a in n.args:
                if isinstance(a, ast.Constant) and isinstance(a.value, (str, int, float)) and not isinstance(a.value, bool):
                    args.append(a.value)
                elif isinstance(a, ast.UnaryOp) and isinstance(a.op, ast.USub) and isinstance(a.operand, ast.Constant):
                    args.append(-a.operand.value)
                else:
                    raise ReadError(f"lookup arguments must be text or numbers in {path!r}")
            steps.append(("call", callee, tuple(args)))
        else:
            raise ReadError(f"not allowed in a read path: {ast.unparse(n)!r}")

    walk(tree)
    return Read(name=name, path=path.strip(), steps=tuple(steps))


def evaluate(app_obj, read: Read, convert: Callable[[Any], Any] = lambda v: v) -> Any:
    """Run a parsed read against the app's automation object (on its COM thread). Plain
    values come back; anything else is an error. Falls back to late binding when the
    generated wrapper maps a parameterised property differently (as with Range.Resize)."""
    obj = app_obj
    for step in read.steps:
        if step[0] == "attr":
            obj = _get(obj, step[1])
        else:
            obj = _call(obj, step[1], step[2])
    if hasattr(obj, "_oleobj_"):                       # before converting: str() of a Range is its value
        raise ReadError(f"{read.path} is an object, not a value; read one of its properties")
    v = convert(obj)
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    raise ReadError(f"{read.path} is an object, not a value; read one of its properties")


def read_all(app_obj, reads: list[Read], convert: Callable[[Any], Any] = lambda v: v,
             failed: dict[str, str] | None = None) -> dict[str, Any]:
    """{"read.<name>": value} for every read; a read that fails is None (its condition is
    simply false) and its error goes in `failed`. Busy-app errors propagate to the caller,
    which skips the whole tick as it does for normal facts."""
    import pywintypes
    out = {}
    for r in reads:
        try:
            out["read." + r.name] = evaluate(app_obj, r, convert)
        except pywintypes.com_error as e:
            if getattr(e, "hresult", None) == -2147418111:     # app busy: retry next tick
                raise
            out["read." + r.name] = None
            if failed is not None:
                failed[r.name] = f"{type(e).__name__}: {e}"[:200]
        except (ReadError, AttributeError, TypeError, ValueError) as e:
            out["read." + r.name] = None
            if failed is not None:
                failed[r.name] = f"{type(e).__name__}: {e}"[:200]
    return out


def _get(obj, name: str):
    try:
        return getattr(obj, name)
    except AttributeError:
        return getattr(_late(obj), name)


def _call(obj, name: str, args: tuple):
    try:
        return getattr(obj, name)(*args)
    except (AttributeError, TypeError):
        return getattr(_late(obj), name)(*args)


def _late(obj):
    from win32com.client import dynamic
    return dynamic.Dispatch(obj._oleobj_)
