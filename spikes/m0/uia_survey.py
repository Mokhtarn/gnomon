"""What Windows UI Automation (native, via comtypes) sees in an app, and how fast.

  python uia_survey.py tree   <app> [label]     coverage: names, types, rectangles, target search, crops
  python uia_survey.py hover  <app> [label]     "what is under the mouse" speed over a grid of points
  python uia_survey.py events <app> [seconds]   delay from your click to UIA events (click around the ribbon)

<app> is excel, word or fl. Output goes to runs/uia/<app>_<label>/.
For `hover`, the app must be in front and uncovered: you get 3 seconds to switch to it.
Read-only: nothing here clicks, types or changes anything in the app.
"""
import sys

sys.coinit_flags = 0   # COINIT_MULTITHREADED: UIA events arrive on UIA's own threads, no message pump

import os
import time
from collections import Counter, defaultdict

import comtypes
import comtypes.client
from comtypes import COMObject

from common import ClickRecorder, crop, dpi_aware, main_window, run_dir, save_json, stats_ms

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

CONTROL_TYPES = {50000 + i: n for i, n in enumerate(
    "Button Calendar CheckBox ComboBox Edit Hyperlink Image ListItem List Menu MenuBar MenuItem "
    "ProgressBar RadioButton ScrollBar Slider Spinner StatusBar Tab TabItem Text ToolBar ToolTip "
    "Tree TreeItem Custom Group Thumb DataGrid DataItem Document SplitButton Window Pane Header "
    "HeaderItem Table TitleBar Separator SemanticZoom AppBar".split())}

P_NAME, P_TYPE, P_RECT, P_AID, P_CLASS, P_OFFSCREEN, P_ENABLED, P_PID = (
    30005, 30003, 30001, 30011, 30012, 30022, 30010, 30002)

# Targets the Milestone 1 tasks (and nearby ones) would point at. Matched as
# case-insensitive substrings of the element name; only on-screen elements count.
TARGETS = {
    "excel": ["Home", "Insert", "Recommended Charts", "Insert Column or Bar Chart", "Charts",
              "Bold", "Font Size", "Format", "Sort & Filter", "Name Box", "Formula Bar",
              "Conditional Formatting", "Sum", "Sheet1"],
    "word": ["Home", "Insert", "Table", "Styles", "Heading 1", "Normal", "Bold", "Font Size",
             "Page Number", "Pictures", "Layout", "Line and Paragraph Spacing"],
    "fl": ["Mixer", "Channel rack", "Playlist", "Piano roll", "Browser", "File", "Options"],
}

uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)


def cache_request():
    cr = uia.CreateCacheRequest()
    for p in (P_NAME, P_TYPE, P_RECT, P_AID, P_CLASS, P_OFFSCREEN, P_ENABLED, P_PID):
        cr.AddProperty(p)
    return cr


def rect_of(r):
    return (r.left, r.top, r.right, r.bottom)


def usable(rect):
    l, t, r, b = rect
    return r - l > 1 and b - t > 1


def describe(el):
    rect = rect_of(el.CachedBoundingRectangle)
    return {"type": CONTROL_TYPES.get(el.CachedControlType, str(el.CachedControlType)),
            "name": el.CachedName or "", "aid": el.CachedAutomationId or "",
            "class": el.CachedClassName or "", "rect": rect,
            "offscreen": bool(el.CachedIsOffscreen), "enabled": bool(el.CachedIsEnabled)}


# ── tree ─────────────────────────────────────────────────────────────────────

def cmd_tree(app, label):
    out = run_dir("uia", f"{app}_{label}")
    win = main_window(app)
    root = uia.ElementFromHandle(win["hwnd"])
    cr = cache_request()

    times = []
    for _ in range(3):                         # first walk is cold; later ones show caching on the app side
        t = time.perf_counter()
        arr = root.FindAllBuildCache(U.TreeScope_Descendants, uia.ControlViewCondition, cr)
        times.append(time.perf_counter() - t)
    els = [describe(arr.GetElement(i)) for i in range(arr.Length)]

    onscreen = [e for e in els if not e["offscreen"] and usable(e["rect"])]
    named = [e for e in onscreen if e["name"].strip()]
    by_type = Counter(e["type"] for e in onscreen)
    named_by_type = Counter(e["type"] for e in named)

    found = {}
    for target in TARGETS.get(app, []):
        hits = [e for e in named if target.lower() in e["name"].lower()]
        exact = [e for e in hits if e["name"].lower() == target.lower()]
        best = (exact or hits or [None])[0]
        found[target] = {"hits": len(hits), "exact": len(exact), "best": best}
        if best:
            crop(best["rect"], out / f"target_{target.replace(' ', '_').replace('&', 'and')}.png")

    summary = {
        "window": {k: win[k] for k in ("title", "rect")},
        "walk_ms": [round(x * 1000, 1) for x in times],
        "elements": len(els), "onscreen_with_rect": len(onscreen), "onscreen_named": len(named),
        "by_type": dict(by_type.most_common()),
        "named_by_type": dict(named_by_type.most_common()),
        "targets": found,
    }
    save_json(out / "summary.json", summary)
    with open(out / "elements.txt", "w", encoding="utf-8") as f:
        for e in els:
            l, t, r, b = e["rect"]
            f.write(f"{e['type']:<12} {e['name'][:60]!r:<64} {r - l}x{b - t}@{l},{t}"
                    f"{' OFF' if e['offscreen'] else ''}{'' if e['enabled'] else ' disabled'}"
                    f"  aid={e['aid']!r} class={e['class']!r}\n")

    print(f"{app}: {win['title']!r}")
    print(f"walk (3 runs): {summary['walk_ms']} ms   elements: {len(els)}   "
          f"on screen with rect: {len(onscreen)}   of those named: {len(named)}")
    print("on-screen by type (named/total):")
    for t, n in by_type.most_common(14):
        print(f"  {t:<12} {named_by_type[t]:>4}/{n}")
    print("targets:")
    for target, info in found.items():
        b = info["best"]
        where = f"{b['type']} {b['name']!r} {b['rect']}" if b else "NOT FOUND"
        print(f"  {target:<28} hits={info['hits']:<3} {where}")
    print(f"\nfull dump and target crops: {out}")


# ── hover ────────────────────────────────────────────────────────────────────

def cmd_hover(app, label):
    out = run_dir("uia", f"{app}_{label}")
    win = main_window(app)
    delay = float(os.environ.get("GNOMON_DELAY", "3"))
    if delay:
        print(f"Switch to {app} now and leave the mouse still. Starting in {delay:g} s...")
        time.sleep(delay)
    l, t, r, b = win["rect"]
    pts = [(int(l + (r - l) * (i + 0.5) / 20), int(t + (b - t) * (j + 0.5) / 12))
           for j in range(12) for i in range(20)]
    cr = cache_request()
    results = {"plain": [], "cached": []}
    rows = []
    for x, y in pts:
        p = U.tagPOINT(x, y)
        t0 = time.perf_counter()
        el = uia.ElementFromPoint(p)
        name, ctype, rect, pid = el.CurrentName, el.CurrentControlType, el.CurrentBoundingRectangle, el.CurrentProcessId
        results["plain"].append(time.perf_counter() - t0)

        t0 = time.perf_counter()
        el2 = uia.ElementFromPointBuildCache(p, cr)
        _ = (el2.CachedName, el2.CachedControlType, el2.CachedBoundingRectangle)
        results["cached"].append(time.perf_counter() - t0)

        rc = rect_of(rect)
        rows.append({"pt": (x, y), "name": name or "", "type": CONTROL_TYPES.get(ctype, str(ctype)),
                     "rect": rc, "own_app": pid == win["pid"],
                     "contains": rc[0] <= x <= rc[2] and rc[1] <= y <= rc[3]})

    own = [r for r in rows if r["own_app"]]
    summary = {
        "points": len(rows), "on_app": len(own),
        "named": sum(1 for r in own if r["name"].strip()),
        "rect_contains_point": sum(1 for r in own if r["contains"]),
        "plain_ms": stats_ms(results["plain"]), "cached_ms": stats_ms(results["cached"]),
        "types": dict(Counter(r["type"] for r in own).most_common()),
    }
    save_json(out / "hover.json", {"summary": summary, "rows": rows})
    print(f"points: {summary['points']}  on {app}: {summary['on_app']}  named: {summary['named']}  "
          f"rect contains point: {summary['rect_contains_point']}")
    print(f"element-at-point, read 4 properties: {summary['plain_ms']}")
    print(f"element-at-point with cache request:  {summary['cached_ms']}")
    print(f"types under the grid: {summary['types']}")


# ── events ───────────────────────────────────────────────────────────────────

EVENT_NAMES = {20009: "invoked", 20003: "menu_opened", 20007: "menu_closed",
               20016: "window_opened", 20017: "window_closed", 20012: "selected",
               20000: "tooltip_opened", 20005: "async_content_loaded"}


class Handler(COMObject):
    _com_interfaces_ = [U.IUIAutomationEventHandler, U.IUIAutomationFocusChangedEventHandler]

    def __init__(self, clicks, log):
        super().__init__()
        self.clicks, self.log = clicks, log

    def _record(self, kind, sender):
        t = time.perf_counter()
        try:
            name = sender.CachedName or ""
            ctype = CONTROL_TYPES.get(sender.CachedControlType, "?")
        except Exception:
            name, ctype = "?", "?"
        c = self.clicks.last_click_before(t)
        delay = None if c is None else round((t - c) * 1000, 1)
        self.log.append({"t": t, "kind": kind, "name": name, "type": ctype, "after_click_ms": delay})
        print(f"{kind:<16} {delay if delay is not None else '-':>7} ms  {ctype:<12} {name[:60]!r}")

    def HandleAutomationEvent(self, sender, eventId):
        self._record(EVENT_NAMES.get(eventId, str(eventId)), sender)
        return 0

    def HandleFocusChangedEvent(self, sender):
        self._record("focus", sender)
        return 0


def cmd_events(app, seconds):
    out = run_dir("uia", f"{app}_events")
    win = main_window(app)
    root = uia.ElementFromHandle(win["hwnd"])
    cr = cache_request()
    clicks = ClickRecorder()
    log = []
    h = Handler(clicks, log)
    subscribed = []
    for ev, name in EVENT_NAMES.items():
        try:
            uia.AddAutomationEventHandler(ev, root, U.TreeScope_Subtree, cr, h)
            subscribed.append(name)
        except comtypes.COMError as e:
            print(f"cannot subscribe to {name}: {e}")
    uia.AddFocusChangedEventHandler(cr, h)
    print(f"subscribed: {subscribed} + focus")
    print(f"Recording UIA events from {app} for {seconds} s. Click through ribbon tabs, buttons, "
          f"menus and a dialog.\n{'event':<16} {'delay':>10}  {'type':<12} name")
    try:
        time.sleep(seconds)
    except KeyboardInterrupt:
        pass
    uia.RemoveAllEventHandlers()

    by_kind = defaultdict(list)
    for e in log:
        if e["after_click_ms"] is not None:
            by_kind[e["kind"]].append(e["after_click_ms"] / 1000)
    summary = {"clicks": len(clicks.clicks), "events": len(log),
               "after_click": {k: stats_ms(v) for k, v in by_kind.items()}}
    save_json(out / f"events_{int(time.time())}.json", {"summary": summary, "log": log})
    print(f"\nclicks: {summary['clicks']}  events: {summary['events']}")
    for k, s in summary["after_click"].items():
        print(f"  {k:<16} {s}")


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("tree", "hover", "events"):
        sys.exit(__doc__)
    dpi_aware()
    cmd, app = sys.argv[1], sys.argv[2]
    if cmd == "tree":
        cmd_tree(app, sys.argv[3] if len(sys.argv) > 3 else "snapshot")
    elif cmd == "hover":
        cmd_hover(app, sys.argv[3] if len(sys.argv) > 3 else "snapshot")
    else:
        cmd_events(app, float(sys.argv[3]) if len(sys.argv) > 3 else 60)


if __name__ == "__main__":
    main()
