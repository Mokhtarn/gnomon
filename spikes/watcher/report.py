"""Summarise a watcher-test run.

Usage:  python report.py <run-name>

Prints:
  1. probe health: how FL reached us, which API calls failed, OnIdle rate,
     transport delay from FL to the listener
  2. the merged timeline, readable
  3. for every click / key press, the first FL state change after it and
     how long that took: the watcher's reaction time
"""
import json
import statistics
import sys
from pathlib import Path

REACTION_WINDOW_S = 3.0
STATE_KEYS = ("focused", "visible", "form", "focused_plugin", "mixer_sel",
              "mixer_sel_slots", "reverb_slot", "reverb_params", "chan_sel",
              "chan_sel_fx", "playing")


def load(run):
    path = Path(__file__).parent / "runs" / run / "timeline.jsonl"
    recs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return sorted(recs, key=lambda r: r["t"])


def describe(r):
    src, kind = r["src"], r["kind"]
    if src == "fl" and kind == "state":
        return f"[{r.get('cause')}] " + json.dumps(r.get("changed"), ensure_ascii=False)[:140]
    if src == "fl":
        rest = {k: v for k, v in r.items() if k not in ("t", "src", "kind", "recv_t", "via")}
        return json.dumps(rest, ensure_ascii=False)[:140]
    if src == "mouse":
        return f"{r['button']} @ {r['x']},{r['y']} on {r['window'].get('title', '')!r}"
    if src == "key":
        mods = "+".join(m for m in ("ctrl", "alt", "shift") if r[m])
        return f"{mods + '+' if mods else ''}{r['key']}"
    if src == "win":
        return f"{r.get('class', '')} {r.get('title', '')!r} {r.get('rect', '')}"
    return ""


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    recs = load(sys.argv[1])
    t0 = recs[0]["t"]
    fl = [r for r in recs if r["src"] == "fl"]

    print("== 1. Probe health")
    hello = [r for r in fl if r["kind"] == "hello"]
    print("  probe started:", f"yes, sink={hello[0].get('sink')}" if hello else "NO hello received")
    print("  arrived via:", {v: sum(1 for r in fl if r.get("via") == v) for v in {r.get("via") for r in fl}})
    for r in fl:
        if r["kind"] == "api_error":
            print(f"  API missing/failed: {r['api']}: {r['error']}")
    rates = [r["per_s"] for r in fl if r["kind"] == "idle_rate"]
    if rates:
        print(f"  OnIdle calls/s: median {statistics.median(rates)}, min {min(rates)}, max {max(rates)}")
    delays = [(r["recv_t"] - r["t"]) * 1000 for r in fl if r.get("recv_t") and r.get("t") and r.get("via")]
    if delays:
        print(f"  FL -> listener transport: median {statistics.median(delays):.1f} ms, max {max(delays):.1f} ms")
    project = [r for r in fl if r["kind"] == "project"]
    if project:
        p = project[-1]
        print(f"  project: {len(p['channels'])} channels, {len(p['tracks'])} mixer tracks with routing/plugins")
        for c in p["channels"]:
            print(f"    channel {c['index']:>3} {c['name']!r:<28} -> mixer {c['fx']}")
        for t in p["tracks"]:
            print(f"    mixer {t['index']:>3} {t['name']!r:<28} slots {[s for s in t['slots'] if s]}")

    print("\n== 2. Timeline")
    for r in recs:
        if r["src"] == "fl" and r["kind"] in ("idle_rate", "project"):
            continue
        print(f"  {r['t'] - t0:8.3f}  {r['src']:<8} {r['kind']:<18} {describe(r)}")

    print("\n== 3. Action -> detection")
    states = [r for r in fl if r["kind"] == "state" and r.get("cause") != "init"
              and any(k in r.get("changed", {}) for k in STATE_KEYS)]
    actions = [r for r in recs if r["src"] in ("mouse", "key")]
    lags = []
    for a in actions:
        nxt = next((s for s in states if 0 <= s["t"] - a["t"] <= REACTION_WINDOW_S), None)
        if nxt is None:
            print(f"  {a['t'] - t0:8.3f}  {describe(a):<45}  no FL state change within {REACTION_WINDOW_S:.0f}s")
            continue
        lag = (nxt["t"] - a["t"]) * 1000
        lags.append(lag)
        keys = ",".join(k for k in nxt["changed"] if k in STATE_KEYS)
        print(f"  {a['t'] - t0:8.3f}  {describe(a):<45}  +{lag:6.0f} ms  [{nxt.get('cause')}] {keys}")
    if lags:
        print(f"\n  reaction: median {statistics.median(lags):.0f} ms, max {max(lags):.0f} ms over {len(lags)} actions")


if __name__ == "__main__":
    main()
