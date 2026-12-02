"""Measure the Office fact reads (decision 69: "measure the new reads") without showing anything.

Starts a hidden Excel and a hidden Word of its own, opens the test files read-only, builds a
larger sheet and document in memory (never saved), and times the adapters' reads:
  continuous    read_state(): what runs on every event and every 60/120 ms poll
  per request   read_details(): what runs once while the user types the request

    uv run python -m gnomon.lab.measure_office [excel|word]

A user's own Excel or Word is never touched: if the new instance turns out to already have
files open (Office handed us the user's instance), it stops without closing anything.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"


def _timed(fn, n: int) -> dict:
    ms = []
    out = None
    for _ in range(n):
        t = time.perf_counter()
        out = fn()
        ms.append((time.perf_counter() - t) * 1000)
    return {"median_ms": round(statistics.median(ms), 2), "max_ms": round(max(ms), 2), "n": n, "last": out}


def excel() -> dict:
    import pythoncom
    import win32com.client
    from gnomon.adapters.office_excel import read_details, read_state
    pythoncom.CoInitialize()
    xl = win32com.client.gencache.EnsureDispatch(win32com.client.DispatchEx("Excel.Application"))
    results: dict = {}
    if xl.Workbooks.Count:
        return {"skipped": "got an Excel instance with workbooks open (not ours)"}
    try:
        xl.Visible, xl.DisplayAlerts, xl.ScreenUpdating = False, False, False
        try:                                              # Formula2 check, as the adapter does
            xl.Workbooks.Add().Worksheets(1).Range("A1").Formula2
            f2 = True
        except AttributeError:
            f2 = False
        xl.ActiveWorkbook.Close(False)
        results["Formula2 available"] = f2

        wb = xl.Workbooks.Open(str(FIXTURES / "chart_data.xlsx"), ReadOnly=True)
        sh = wb.Worksheets(1)
        sh.Range("B8").Formula2 = "=SUMM(B2:B7)"          # a #NAME? error, like the live run
        sh.Range("B9").Formula2 = "=SUM(B2:B7)"
        sh.Range("B9").Select()
        last = sh.Range("B8")
        results["test file: continuous read (events, polls)"] = _timed(lambda: read_state(xl, last, f2, False), 50)
        results["test file: continuous read, full (every 5th poll)"] = _timed(lambda: read_state(xl, last, f2, True), 50)
        results["test file: per-request read"] = _timed(lambda: read_details(xl, f2), 5)
        wb.Close(False)

        big = xl.Workbooks.Add()
        sh = big.Worksheets(1)
        rows, cols = 5000, 10
        sh.Range(sh.Cells(1, 1), sh.Cells(rows, cols)).Value = tuple(
            tuple(r * cols + c for c in range(cols)) for r in range(rows))
        sh.Range("K1:K5000").Formula = "=SUM(A1:J1)"
        for r in (10, 200, 4000):
            sh.Cells(r, 12).Formula = "=1/0"
        sh.Shapes.AddChart2(-1, 51).Chart.SetSourceData(sh.Range("A1:B20"))
        sh.Shapes.AddChart2(-1, 4).Chart.SetSourceData(sh.Range("C1:D20"))
        sh.Range("C3000").Select()
        last = sh.Range("K4999")
        results[f"{rows}x{cols + 2} sheet, 2 charts: continuous read"] = _timed(lambda: read_state(xl, last, f2, False), 50)
        results[f"{rows}x{cols + 2} sheet, 2 charts: continuous read, full"] = _timed(lambda: read_state(xl, last, f2, True), 50)
        results[f"{rows}x{cols + 2} sheet, 2 charts: per-request read"] = _timed(lambda: read_details(xl, f2), 5)
        big.Close(False)
    finally:
        # this instance had no workbooks when we got it: everything in it is ours, unsaved
        while xl.Workbooks.Count:
            xl.Workbooks(1).Close(False)
        xl.Quit()
        xl = None
        pythoncom.CoUninitialize()
    return results


def word() -> dict:
    import pythoncom
    import win32com.client
    from gnomon.adapters.office_word import read_details, read_state
    pythoncom.CoInitialize()
    wd = win32com.client.gencache.EnsureDispatch(win32com.client.DispatchEx("Word.Application"))
    results: dict = {}
    if wd.Documents.Count:
        return {"skipped": "got a Word instance with documents open (not ours)"}
    try:
        wd.Visible, wd.DisplayAlerts = False, 0
        doc = wd.Documents.Open(str(FIXTURES / "report.docx"), ReadOnly=True)
        doc.Paragraphs(3).Range.Select()
        results["test file: selection read (events)"] = _timed(lambda: read_state(wd, "selection"), 30)
        results["test file: fast read (polls)"] = _timed(lambda: read_state(wd, "fast"), 30)
        results["test file: full read (every 4th poll)"] = _timed(lambda: read_state(wd, "full"), 20)
        results["test file: per-request read"] = _timed(lambda: read_details(wd), 5)
        doc.Close(0)

        big = wd.Documents.Add()
        text = "\r".join(f"Paragraph {i}: " + "Sales grew in every region this quarter. " * 4 for i in range(1, 801))
        big.Content.InsertAfter(text)
        for i in (1, 50, 300, 700):
            big.Paragraphs(i).Style = big.Styles(-2)      # Heading 1
        big.Tables.Add(big.Paragraphs(400).Range, 5, 4)
        end = big.Content.End
        big.Range(end - 10, end - 10).Select()            # cursor near the end: the slow case for selection.paragraph
        results["800 paragraphs: selection read (events)"] = _timed(lambda: read_state(wd, "selection"), 30)
        results["800 paragraphs: fast read (polls)"] = _timed(lambda: read_state(wd, "fast"), 30)
        results["800 paragraphs: full read (every 4th poll)"] = _timed(lambda: read_state(wd, "full"), 20)
        results["800 paragraphs: per-request read"] = _timed(lambda: read_details(wd), 3)
        big.Close(0)
    finally:
        # this instance had no documents when we got it: everything in it is ours, unsaved
        while wd.Documents.Count:
            wd.Documents(1).Close(0)
        wd.Quit()
        wd = None
        pythoncom.CoUninitialize()
    return results


def main() -> None:
    which = sys.argv[1:] or ["excel", "word"]
    out = {w: (excel() if w == "excel" else word()) for w in which}
    print(json.dumps(out, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
