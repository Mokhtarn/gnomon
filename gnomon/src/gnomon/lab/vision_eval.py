"""Score vision pointing on the labelled set (docs/ARCHITECTURE.md, step 2).

A point is right when the centre of the model's box falls inside the true box. A ring is shown
only when the model says it's sure, so the numbers that matter are:
  pointed  = sure answers / targets          (how often a precise ring would appear)
  wrong    = sure answers that miss / targets (rings on the wrong thing: the goal is under 5%)
Each target gets a first look and a zoomed look in one run, so both setups are scored.

    python -m gnomon.lab.vision_eval haiku sonnet
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

from PIL import Image

from gnomon.brain.planner import spent
from gnomon.brain.vision import Vision, centre, inside

SET = Path(__file__).parent / "vision_set"


def run(model: str, targets: list[dict]) -> list[dict]:
    v = Vision(model)
    imgs: dict[str, Image.Image] = {}
    rows = []
    for i, t in enumerate(targets):
        img = imgs.setdefault(t["image"], Image.open(SET / t["image"]).convert("RGB"))
        h = v.find(img, t["label"], t["role"], zoom=True)
        r = {"model": model, "app": t["app"], "label": t["label"], "role": t["role"], "true": t.get("rect") or t["point"],
             "first": h.first, "first_sure": h.first_sure, "first_ms": h.first_ms,
             "zoom": h.box, "zoom_sure": h.sure, "ms": h.ms, "cost": h.cost, "error": h.error}
        r["first_hit"] = _right(t, h.first, img.size)
        r["zoom_hit"] = _right(t, h.box, img.size)
        rows.append(r)
        print(f"{model} {i + 1}/{len(targets)} {t['label'][:30]:30} first {'Y' if r['first_hit'] else 'n'}"
              f"{'!' if h.first_sure else '?'} zoom {'Y' if r['zoom_hit'] else 'n'}{'!' if h.sure else '?'}"
              f" {h.ms:.0f} ms{'  ' + h.error if h.error else ''}", flush=True)
    return rows


def _right(t: dict, box, size) -> bool:
    """Office and accessibility labels have a true box: the answer's centre must be inside it.
    FL labels are a point your mouse was on: the answer's box must contain it and be control-sized."""
    if not box:
        return False
    if "rect" in t:
        return inside(t["rect"], centre(box))
    area = (box[2] - box[0]) * (box[3] - box[1])
    return inside(box, t["point"]) and area <= 0.02 * size[0] * size[1]


def summary(rows: list[dict]) -> list[str]:
    out = ["| Model | Setup | Right (any) | Pointed (sure) | **Wrong rings** | Median time | Cost / target |",
           "|---|---|---|---|---|---|---|"]
    for model in dict.fromkeys(r["model"] for r in rows):
        rs = [r for r in rows if r["model"] == model]
        n = len(rs)
        cost = sum(r["cost"] for r in rs) / n
        for setup, hit, sure, ms in (("first look", "first_hit", "first_sure", "first_ms"),
                                     ("+ zoomed look", "zoom_hit", "zoom_sure", "ms")):
            right = sum(r[hit] for r in rs)
            pointed = sum(1 for r in rs if r[sure])
            wrong = sum(1 for r in rs if r[sure] and not r[hit])
            med = statistics.median(r[ms] for r in rs)
            c = cost if setup.startswith("+") else cost / 2
            out.append(f"| {model} | {setup} | {right}/{n} | {pointed}/{n} | **{wrong}/{n} ({100 * wrong / n:.0f}%)** "
                       f"| {med / 1000:.1f} s | {100 * c:.2f} cents |")
    return out


def main() -> None:
    args = sys.argv[1:]
    apps = {a.split("=", 1)[1] for a in args if a.startswith("--app=")}
    models = [a for a in args if not a.startswith("--")] or ["haiku"]
    targets = json.loads((SET / "set.json").read_text(encoding="utf-8"))
    if apps:
        targets = [t for t in targets if t["app"] in apps]
    before = spent()
    rows = []
    for m in models:
        rows += run(m, targets)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (SET / f"results-{stamp}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print("\n".join(summary(rows)))
    print(f"spent ${spent() - before:.3f}")


if __name__ == "__main__":
    main()
