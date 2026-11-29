"""What Office's own automation interface (COM, via pywin32) gives us, and how fast.

  python office_survey.py excel [seconds]   state read speed, cell -> screen rectangle, events
  python office_survey.py word  [seconds]   state read speed, text range -> screen rectangle, events

Attaches to the Excel or Word you already have open (with a file open in it).
Read-only: it reads state and listens; it never edits, selects or scrolls.
During the event phase, click cells / move the cursor / switch sheets and type a value
somewhere harmless; each event's delay is measured from your last click.
Output: runs/office/<app>_<time>.json and rectangle crops for checking by eye.
"""
import ctypes
import sys
import time

import pythoncom
import win32com.client

from common import ClickRecorder, crop, dpi_aware, run_dir, save_json, stats_ms

user32 = ctypes.WinDLL("user32")


def attach(progid):
    try:
        obj = win32com.client.GetActiveObject(progid)
    except pythoncom.com_error:
        raise SystemExit(f"{progid} is not running. Open it with a file first.")
    return win32com.client.gencache.EnsureDispatch(obj)   # typed wrapper: needed for events


def time_reads(fn, n=50):
    samples, last = [], None
    for _ in range(n):
        t = time.perf_counter()
        last = fn()
        samples.append(time.perf_counter() - t)
    return stats_ms(samples), last


def pump(seconds, clicks, log, tick=None, tick_every=0.05):
    end = time.perf_counter() + seconds
    next_tick = 0.0
    try:
        while time.perf_counter() < end:
            pythoncom.PumpWaitingMessages()
            if tick and time.perf_counter() >= next_tick:
                next_tick = time.perf_counter() + tick_every
                tick()
            time.sleep(0.001)
    except KeyboardInterrupt:
        pass
    out = {}
    for kind in {e["kind"] for e in log}:
        out[kind] = stats_ms([e["after_click_ms"] / 1000 for e in log
                              if e["kind"] == kind and e["after_click_ms"] is not None])
    return {"clicks": len(clicks.clicks), "events": len(log), "after_click": out}


def make_recorder(clicks, log):
    def record(kind, detail=""):
        t = time.perf_counter()
        c = clicks.last_click_before(t, window_s=5.0)
        d = None if c is None else round((t - c) * 1000, 1)
        log.append({"t": t, "kind": kind, "detail": detail, "after_click_ms": d})
        print(f"{kind:<22} {d if d is not None else '-':>7} ms  {detail}")
    return record


# ── Excel ────────────────────────────────────────────────────────────────────

def excel(seconds):
    out = run_dir("office")
    stamp = int(time.time())
    xl = attach("Excel.Application")
    if xl.ActiveWorkbook is None:
        raise SystemExit("Excel has no workbook open.")

    def read_state():
        sh = xl.ActiveSheet
        return {"workbook": xl.ActiveWorkbook.Name, "sheet": sh.Name,
                "selection": xl.Selection.Address if xl.Selection is not None else None,
                "active_cell": xl.ActiveCell.Address, "active_value": xl.ActiveCell.Value,
                "used_range": sh.UsedRange.Address, "charts": sh.ChartObjects().Count,
                "zoom": xl.ActiveWindow.Zoom}

    read_ms, state = time_reads(read_state)
    print(f"state read (7 properties): {read_ms}\n{state}")

    # cell/range -> screen rectangle, two ways; crops show which is right
    hwnd = xl.Hwnd
    dpi = user32.GetDpiForWindow(hwnd) or 96
    pane = xl.ActiveWindow.ActivePane
    zoom = xl.ActiveWindow.Zoom / 100
    rects = {}

    def to_screen(rng):
        a = (pane.PointsToScreenPixelsX(rng.Left), pane.PointsToScreenPixelsY(rng.Top),
             pane.PointsToScreenPixelsX(rng.Left + rng.Width), pane.PointsToScreenPixelsY(rng.Top + rng.Height))
        ox, oy = pane.PointsToScreenPixelsX(0), pane.PointsToScreenPixelsY(0)
        k = zoom * dpi / 72
        b = (ox + rng.Left * k, oy + rng.Top * k, ox + (rng.Left + rng.Width) * k, oy + (rng.Top + rng.Height) * k)
        return a, b

    for label, rng in (("active_cell", xl.ActiveCell), ("selection", xl.Selection),
                       ("visible_top_left", pane.VisibleRange.Cells(2, 2))):
        t = time.perf_counter()
        a, b = to_screen(rng)
        ms = round((time.perf_counter() - t) * 1000, 2)
        rects[label] = {"address": rng.Address, "direct": a, "scaled": [round(v) for v in b], "ms": ms}
        crop(a, out / f"excel_{stamp}_{label}_direct.png")
        crop(b, out / f"excel_{stamp}_{label}_scaled.png")
        print(f"{label:<17} {rng.Address:<12} direct={a} scaled={rects[label]['scaled']} ({ms} ms)")

    clicks, log = ClickRecorder(), []
    record = make_recorder(clicks, log)

    class Events:
        def OnSheetSelectionChange(self, sh, target):
            record("sheet_selection_change", f"{sh.Name}!{target.Address}")

        def OnSheetChange(self, sh, target):
            record("sheet_change", f"{sh.Name}!{target.Address}")

        def OnSheetActivate(self, sh):
            record("sheet_activate", sh.Name)

        def OnWindowResize(self, wb, wn):
            record("window_resize", wb.Name)

        def OnSheetCalculate(self, sh):
            record("sheet_calculate", sh.Name)

    win32com.client.WithEvents(xl, Events)
    print(f"\nListening to Excel events for {seconds} s: click cells, switch sheets, type a value.")
    ev = pump(seconds, clicks, log)
    save_json(out / f"excel_{stamp}.json", {"state_read_ms": read_ms, "state": state, "dpi": dpi,
                                           "rects": rects, "events": ev, "log": log})
    print(f"\n{ev}")


# ── Word ─────────────────────────────────────────────────────────────────────

def word(seconds):
    out = run_dir("office")
    stamp = int(time.time())
    wd = attach("Word.Application")
    if wd.Documents.Count == 0:
        raise SystemExit("Word has no document open.")
    doc = wd.ActiveDocument

    def read_state():
        sel = wd.Selection
        style = sel.Style
        return {"document": doc.Name, "start": sel.Start, "end": sel.End,
                "text": (sel.Text or "")[:40], "style": style.NameLocal if style is not None else None,
                "tables": doc.Tables.Count, "paragraphs": doc.Paragraphs.Count}

    read_ms, state = time_reads(read_state)
    print(f"state read (7 properties): {read_ms}\n{state}")

    win = wd.ActiveWindow
    rects = {}
    for label, rng in (("selection", wd.Selection.Range), ("first_paragraph", doc.Paragraphs(1).Range)):
        t0 = time.perf_counter()
        try:
            # typed (makepy) wrapper returns the four [in, out] ints as a tuple
            l, t, w, h = win.GetPoint(0, 0, 0, 0, rng)
            r = (l, t, l + w, t + h)
        except (pythoncom.com_error, TypeError, ValueError) as e:
            r = None
            print(f"{label}: GetPoint failed: {e}")
        ms = round((time.perf_counter() - t0) * 1000, 2)
        rects[label] = {"rect": r, "ms": ms}
        if r:
            crop(r, out / f"word_{stamp}_{label}.png")
        print(f"{label:<16} {r} ({ms} ms)")

    clicks, log = ClickRecorder(), []
    record = make_recorder(clicks, log)
    cursor = [wd.Selection.Start]      # last known cursor position, updated by the selection event

    class Events:
        # Word passes raw IDispatch objects to event handlers: wrap before use
        def OnWindowSelectionChange(self, sel):
            sel = win32com.client.Dispatch(sel)
            cursor[0] = sel.Start
            style = sel.Style
            record("window_selection_change",
                   f"{sel.Start}-{sel.End} style={style.NameLocal if style is not None else None}")

        def OnDocumentChange(self):
            record("document_change")   # fires on switching documents, not on edits

        def OnWindowActivate(self, d, w):
            record("window_activate", win32com.client.Dispatch(d).Name)

    win32com.client.WithEvents(wd, Events)

    # Word has no "content changed" event, so edits are found by polling cheap state every 50 ms
    last = {}
    poll_cost = []

    def poll():
        t = time.perf_counter()
        try:
            # document-level reads only: touching wd.Selection here makes Word fire
            # WindowSelectionChange on every poll (seen in testing); style comes from that event
            now = {"doc_end": doc.Content.End, "tables": doc.Tables.Count, "saved": doc.Saved}
            # Style costs ~15 ms of Word's time, so read it only within 1 s of a click
            # ("triggered polling"). Read through a Range: that fires no selection events.
            if clicks.last_click_before(time.perf_counter(), window_s=1.0) is not None:
                pos = min(cursor[0], doc.Content.End - 1)
                st = doc.Range(pos, pos).Style
                now["style_at_cursor"] = st.NameLocal if st is not None else None
            elif "style_at_cursor" in last:
                now["style_at_cursor"] = last["style_at_cursor"]
        except pythoncom.com_error:
            return                       # Word busy (dialog open): skip this tick
        poll_cost.append(time.perf_counter() - t)
        if last and now != last:
            changed = {k: v for k, v in now.items() if last.get(k) != v}
            record("poll_change", str(changed))
        last.update(now)

    print(f"\nListening to Word events for {seconds} s, plus a 50 ms poll for edits: "
          f"click in the text, select words, type, apply a style.")
    ev = pump(seconds, clicks, log, tick=poll)
    ev["poll_cost_ms"] = stats_ms(poll_cost)
    save_json(out / f"word_{stamp}.json", {"state_read_ms": read_ms, "state": state,
                                          "rects": rects, "events": ev, "log": log})
    print(f"\n{ev}")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("excel", "word"):
        sys.exit(__doc__)
    dpi_aware()
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 45
    (excel if sys.argv[1] == "excel" else word)(seconds)


if __name__ == "__main__":
    main()
