"""FL probe messages -> neutral state keys. Pure functions, shared by the live adapter and replay.

Keys (all exact):
  view.visible                 open FL windows: mixer, channel_rack, playlist, piano_roll, browser.
                               FL's getVisible never reports plugin windows (no run ever logged one),
                               so the focused plugin entries of view.focused are merged in: an open,
                               focused plugin reads as "plugin" in view.visible too (live test 12-05:
                               a step waited on that and never advanced).
  view.focused                 the focused FL window(s): ...or plugin, plugin_generator, plugin_effect
  view.caption                 caption of the focused FL window
  hover.label                  FL's hint bar: the control under the mouse, or an action ("Dragging X")
  plugin.focused               name of the focused plugin window, None if none
  mixer.selected               selected mixer track number (0 = Master)
  mixer.selected_name          its name ("Insert 1")
  mixer.slots                  effect names in its 10 slots (None = empty)
  mixer.slots_used             how many of those are filled
  reverb.slot, reverb.param.*  the Fruity Reeverb 2 on the selected track and its params (0..1)
  channel.selected, channel.selected_name, channel.selected_track
  channel.routes               {channel name: mixer track}
  channel.names                every channel's name, in Channel Rack order (moves, deletes, renames)
  transport.playing
"""
from __future__ import annotations

from typing import Any

_PRIVATE = str.maketrans("", "", "")     # FL's caption decoration characters

SIMPLE = {
    "visible": "view.visible", "focused": "view.focused", "hint": "hover.label",
    "mixer_sel": "mixer.selected", "mixer_sel_name": "mixer.selected_name",
    "reverb_slot": "reverb.slot", "chan_sel": "channel.selected",
    "chan_sel_name": "channel.selected_name", "chan_sel_fx": "channel.selected_track",
    "playing": "transport.playing",
}


def map_state(changed: dict[str, Any], removed: list[str], current: dict[str, Any]
              ) -> tuple[dict[str, Any], list[str]]:
    """One probe "state" record -> (changed keys, removed keys). `current` is the adapter's
    state so far (needed for keys derived from several probe fields)."""
    out: dict[str, Any] = {}
    gone: list[str] = []
    for k, v in changed.items():
        if k in SIMPLE:
            out[SIMPLE[k]] = v
        elif k == "form":
            out["view.caption"] = v.translate(_PRIVATE).strip() if isinstance(v, str) else v
        elif k == "focused_plugin":
            out["plugin.focused"] = v or None
        elif k == "mixer_sel_slots":
            out["mixer.slots"] = v
            out["mixer.slots_used"] = sum(1 for s in (v or []) if s)
        elif k == "reverb_params":
            params = {f"reverb.param.{n}": val for n, val in (v or {}).items()}
            out.update(params)
            gone += [key for key in current if key.startswith("reverb.param.") and key not in params]
        elif k == "chan_names" and isinstance(v, list):
            out["channel.names"] = list(v)                   # the whole list, read from FL each check
    # every channel's mixer track: the routing table, whole (needs both lists from this script)
    if "chan_names" in changed or "chan_fx" in changed:
        names = out.get("channel.names", current.get("channel.names") or [])
        fx = changed.get("chan_fx")
        if fx is None:                                       # tracks per index unchanged: rebuild them
            old = current.get("channel.routes") or {}
            fx = [old.get(n) for n in (current.get("channel.names") or [])]
        if isinstance(fx, list) and len(fx) == len(names):
            routes = {n: t for n, t in zip(names, fx) if n}
            if routes != current.get("channel.routes"):
                out["channel.routes"] = routes
    # FL never lists plugin windows as visible: the focused one is, so merge it in (and drop it
    # again when focus moves on, since nothing else would say the plugin window closed)
    if "visible" in changed or "focused" in changed:
        vis = out.get("view.visible", current.get("view.visible")) or []
        foc = out.get("view.focused", current.get("view.focused")) or []
        merged = [v for v in vis if not str(v).startswith("plugin")]
        merged += [f for f in foc if str(f).startswith("plugin") and f not in merged]
        if "visible" in changed or merged != current.get("view.visible"):
            out["view.visible"] = merged
    for k in removed:
        if k in SIMPLE:
            gone.append(SIMPLE[k])
        elif k == "reverb_params":
            gone += [key for key in current if key.startswith("reverb.param.")]
        elif k == "mixer_sel_slots":
            gone += ["mixer.slots", "mixer.slots_used"]
        elif k == "focused_plugin":
            out["plugin.focused"] = None
    # older scripts send no list: patch the selected channel's name in at its index (misses moves
    # and deletes, which is why the script now sends chan_names)
    idx = out.get("channel.selected", current.get("channel.selected"))
    if ("channel.selected_name" in out and "channel.names" not in out and "chan_names" not in changed
            and isinstance(idx, int) and idx >= 0):
        names = list(current.get("channel.names") or [])
        names += [None] * (idx + 1 - len(names))
        if names[idx] != out["channel.selected_name"]:
            names[idx] = out["channel.selected_name"]
            out["channel.names"] = names
    # keep the routing table current: the selected channel's route is reported live
    name = out.get("channel.selected_name", current.get("channel.selected_name"))
    track = out.get("channel.selected_track", current.get("channel.selected_track"))
    if name and isinstance(track, int) and ("channel.selected_name" in out or "channel.selected_track" in out):
        routes = dict(current.get("channel.routes") or {})
        if routes.get(name) != track:
            routes[name] = track
            out["channel.routes"] = routes
    return out, gone


def map_project(rec: dict[str, Any]) -> dict[str, Any]:
    chans = rec.get("channels", [])
    routes = {c["name"]: c["fx"] for c in chans if c.get("name")}
    names = [None] * (max((c["index"] for c in chans), default=-1) + 1)
    for c in chans:
        names[c["index"]] = c.get("name")
    return {"channel.routes": routes, "channel.names": names}


def map_record(rec: dict[str, Any], current: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    kind = rec.get("kind")
    if kind == "state":
        return map_state(rec.get("changed", {}), rec.get("removed", []), current)
    if kind == "project":
        return map_project(rec), []
    return {}, []
