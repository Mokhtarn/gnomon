"""Blind judging of planner runs: hide which model wrote which plan, then un-blind the scores.

    uv run python -m gnomon.lab.blind make <compare_run_dir> [<compare_run_dir> ...]
        -> gnomon/src/gnomon/lab/blind/<name>/: one folder per request with the context the
           model saw (text + screenshot) and its plans relabelled P1..Pn in a random order
           (a new order for every request), plus scores_template.csv.
           The key (label -> model) is written OUTSIDE the repo:
           %LOCALAPPDATA%/Gnomon/blind_keys/<name>.json. Don't open it before scoring.

    uv run python -m gnomon.lab.blind score <bundle_dir> <scores.csv>
        -> joins the scores with the key, prints per-model totals, writes summary.md.

The judge never sees model names, timings, costs, or the "expected route" notes.
"""
from __future__ import annotations

import csv
import json
import os
import random
import re
import secrets
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

from gnomon.brain.context import Context
from gnomon.lab.compare import CONTEXTS, describe_plan

LAB = Path(__file__).resolve().parent
BLIND = LAB / "blind"
KEYS = Path(os.environ.get("LOCALAPPDATA", ".")) / "Gnomon" / "blind_keys"
DIMS = ["goal", "conditions", "targets", "economy", "clarity"]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]


def make(run_dirs: list[Path]) -> Path:
    rows = []
    for d in run_dirs:
        for line in open(d / "results.jsonl", encoding="utf-8"):
            r = json.loads(line)
            r["_run"] = d.name
            rows.append(r)
    by_req: dict[tuple, list] = defaultdict(list)
    for r in rows:
        by_req[(r["context"], r["request"])].append(r)
    name = time.strftime("%Y%m%d-%H%M%S")
    out = BLIND / name
    out.mkdir(parents=True)
    rnd = random.Random(secrets.randbits(64))
    key, template = {}, []
    for n, ((context, request), rs) in enumerate(sorted(by_req.items()), start=1):
        rid = f"{n:02d}_{_slug(request)}"
        folder = out / rid
        folder.mkdir()
        ctx = Context.load(CONTEXTS / context)
        ctx.request = request
        if (CONTEXTS / context / "screen.jpg").exists():
            shutil.copy(CONTEXTS / context / "screen.jpg", folder / "screen.jpg")
        rnd.shuffle(rs)
        lines = [f"# Request {rid}", "", f"**User's request:** {request}", "",
                 f"App: {ctx.app}. The screenshot the planner saw is `screen.jpg` in this folder.", "",
                 "## What the planner was given (besides the screenshot and its instructions)", "",
                 "```", ctx.catalog_text(), "", ctx.to_text(), "```", ""]
        key[rid] = {}
        for i, r in enumerate(rs, start=1):
            label = f"P{i}"
            key[rid][label] = {"model": r["model"], "run": r["_run"], "timings_ms": r.get("timings_ms"),
                               "cost": r.get("cost")}
            lines += [f"## Plan {label}", ""]
            if r.get("error"):
                lines += [f"(no usable plan: {r['error']})", ""]
            else:
                lines += ["```", *describe_plan(r.get("plan")), "```", ""]
                checks = "; ".join(f"{i['level']} {i['where']}: {i['what']}" for i in r.get("issues") or [])
                lines += [f"Local checks: {checks or 'clean'}", "",
                          "<details><summary>raw plan JSON</summary>", "", "```json",
                          json.dumps(r.get("plan"), indent=1, ensure_ascii=False), "```", "</details>", ""]
            template.append({"request_id": rid, "plan": label, **{d: "" for d in DIMS}, "notes": ""})
        (folder / "plans.md").write_text("\n".join(lines), encoding="utf-8")
    with open(out / "scores_template.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["request_id", "plan", *DIMS, "notes"])
        w.writeheader()
        w.writerows(template)
    KEYS.mkdir(parents=True, exist_ok=True)
    (KEYS / f"{name}.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"bundle: {out}  ({len(by_req)} requests, {len(template)} plans)")
    print(f"key (don't open before scoring): {KEYS / (name + '.json')}")
    return out


def score(bundle: Path, scores_csv: Path) -> None:
    key = json.loads((KEYS / f"{bundle.name}.json").read_text(encoding="utf-8"))
    per = defaultdict(lambda: defaultdict(float))
    count = defaultdict(int)
    missing = 0
    for row in csv.DictReader(open(scores_csv, encoding="utf-8")):
        info = key.get(row["request_id"], {}).get(row["plan"])
        if info is None:
            missing += 1
            continue
        m = info["model"]
        count[m] += 1
        for d in DIMS:
            try:
                per[m][d] += float(row[d])
            except (TypeError, ValueError):
                pass
    lines = ["| Model | Plans | " + " | ".join(DIMS) + " | Total | Mean per plan |",
             "|---|---|" + "---|" * len(DIMS) + "---|---|"]
    for m in sorted(per, key=lambda m: -sum(per[m].values()) / max(count[m], 1)):
        tot = sum(per[m].values())
        lines.append(f"| {m} | {count[m]} | " + " | ".join(f"{per[m][d]:g}" for d in DIMS)
                     + f" | {tot:g} | {tot / max(count[m], 1):.2f} |")
    if missing:
        lines.append(f"\n{missing} score rows didn't match the key.")
    text = "\n".join(lines)
    print(text)
    (bundle / "summary.md").write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "make":
        make([Path(p) for p in sys.argv[2:]])
    elif len(sys.argv) == 4 and sys.argv[1] == "score":
        score(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit(__doc__)
