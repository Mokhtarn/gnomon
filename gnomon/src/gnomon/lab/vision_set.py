"""Labelled targets for vision pointing (docs/ARCHITECTURE.md, step 1), from apps that name their controls.

For each app window: its pixels (PrintWindow: the window draws itself, so it doesn't need to be
in front and nothing pops up) and the named controls Windows accessibility reports, with their
exact rectangles. Those rectangles are the true boxes vision is scored against.

Output (local only, git-ignored: screenshots of your apps): lab/vision_set/<app>.png and
lab/vision_set/set.json [{image, app, label, role, rect}], rect in the image's pixels.

    python -m gnomon.lab.vision_set excel word --per-app 25
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from gnomon.platform import win

OUT = Path(__file__).parent / "vision_set"
EXES = {"excel": "EXCEL.EXE", "word": "WINWORD.EXE", "paint": "mspaint.exe",
        "settings": "ApplicationFrameHost.exe", "fl": "FL64.exe"}
TYPES = {50000: "button", 50002: "checkbox", 50003: "combobox", 50004: "edit", 50005: "link",
         50007: "list_item", 50011: "menu_item", 50013: "radio", 50019: "tab", 50031: "split_button"}
P_NAME, P_TYPE, P_RECT, P_OFFSCREEN = 30005, 30003, 30001, 30022
SKIP = {"System"}                              # the title bar's invisible system menu
SKIP_WORDS = ("account",)                      # the account button carries the user's name: never sent


def controls(hwnd: int) -> list[dict]:
    import comtypes.client
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as U
    uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
    cr = uia.CreateCacheRequest()
    for p in (P_NAME, P_TYPE, P_RECT, P_OFFSCREEN):
        cr.AddProperty(p)
    conds = [uia.CreatePropertyCondition(P_TYPE, t) for t in TYPES]
    cond = conds[0]
    for c in conds[1:]:
        cond = uia.CreateOrCondition(cond, c)
    root = uia.ElementFromHandle(hwnd)
    found = root.FindAllBuildCache(U.TreeScope_Descendants, cond, cr)
    out = []
    for i in range(found.Length):
        e = found.GetElement(i)
        try:
            name, t, off = e.CachedName, e.CachedControlType, e.CachedIsOffscreen
            r = e.CachedBoundingRectangle
        except Exception:
            continue
        if not name or off:
            continue
        label = " ".join(name.replace("‪", "").replace("‬", "").split())
        if label in SKIP or any(w in label.lower() for w in SKIP_WORDS):
            continue
        out.append({"label": label, "role": TYPES[t], "screen": (r.left, r.top, r.right, r.bottom)})
    return out


def build(app: str, per_app: int, seed: int = 7) -> list[dict]:
    from gnomon.brain.capture import grab
    m = win.main_window_of((EXES[app],))
    if not m:
        print(f"{app}: no window")
        return []
    hwnd = m[0]
    g = grab(hwnd, in_front=False)
    if g is None:
        print(f"{app}: couldn't capture (minimised?)")
        return []
    img, wrect, method = g
    W, H = img.size
    items, names = [], {}
    for c in controls(hwnd):
        s = c["screen"]
        r = (s[0] - wrect[0], s[1] - wrect[1], s[2] - wrect[0], s[3] - wrect[1])
        w, h = r[2] - r[0], r[3] - r[1]
        if r[0] < 0 or r[1] < 0 or r[2] > W or r[3] > H or w < 8 or h < 8 or w * h > 0.05 * W * H:
            continue
        if len(c["label"]) > 60:
            continue
        names[c["label"]] = names.get(c["label"], 0) + 1
        items.append({"label": c["label"], "role": c["role"], "rect": r})
    items = [i for i in items if names[i["label"]] == 1]      # unique names only: one true answer
    rng = random.Random(seed)
    by_role: dict[str, list] = {}
    for i in items:
        by_role.setdefault(i["role"], []).append(i)
    for v in by_role.values():
        rng.shuffle(v)
    picked = []
    while len(picked) < per_app and any(by_role.values()):  # round-robin over kinds: a mix, not 25 buttons
        for v in list(by_role.values()):
            if v and len(picked) < per_app:
                picked.append(v.pop())
    OUT.mkdir(exist_ok=True)
    name = f"{app}.png"
    img.save(OUT / name)
    print(f"{app}: {len(items)} usable controls, picked {len(picked)}, image {W}x{H} ({method})")
    return [{"image": name, "app": app, **p} for p in picked]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("apps", nargs="+", choices=sorted(EXES))
    ap.add_argument("--per-app", type=int, default=25)
    a = ap.parse_args()
    win.dpi_aware()
    fg = win.exe_of(win.foreground()).lower()
    if "league" in fg or "riot" in fg:
        raise SystemExit("A game is in front: not capturing.")
    path = OUT / "set.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    old = [o for o in old if o["app"] not in a.apps]
    new = [t for app in a.apps for t in build(app, a.per_app)]
    OUT.mkdir(exist_ok=True)
    path.write_text(json.dumps(old + new, indent=1), encoding="utf-8")
    print(f"{len(old + new)} targets in {path}")


if __name__ == "__main__":
    main()
