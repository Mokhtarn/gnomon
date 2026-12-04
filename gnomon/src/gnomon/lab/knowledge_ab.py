"""Does the FL primer help? An A/B on the planner (decision 105, research/fl-knowledge.md).

    uv run python -m gnomon.lab.knowledge_ab --cap 1.0
    uv run python -m gnomon.lab.knowledge_ab --rescore lab/knowledge_runs/<time>

Arms, on the saved FL context (lab/contexts/fl_project4: its screenshot, facts, controls):
  index    the installed-content summary + the request's matches (what ships), no primer
  primer   the same, plus the hand-written FL primer (adapters/fl/primer.py)
  none     neither (the planner before decision 105): run last, only while the cap allows

The installed content is read from this machine's FL (the same machine the context was
recorded on). Model: Opus 5.5 at normal speed (same model as the app's fast mode, half the
price, slower), so the latencies here are not the app's.

Mechanical scores per plan (no model judges it):
  errors / warnings    Gnomon's plan checks (before any repair round)
  explore              explore steps used (taste requests should have one)
  named / not_installed  presets, samples and plugins the plan names (explore options, quoted
                       names in captions and whys, list/menu targets) and those that are
                       neither installed, on screen, nor in the facts: made-up names
Plus a blind sheet (blind.md: per request, the arms as Plan 1/2/3 in random order; key in
blind_key.json) for the user to judge which plan teaches the task better.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import time
from dataclasses import asdict
from pathlib import Path

from gnomon.adapters.fl.content import ContentIndex
from gnomon.adapters.fl.primer import PRIMER
from gnomon.brain.checks import check
from gnomon.brain.context import Context
from gnomon.brain.planner import BudgetExceeded, Planner, spent
from gnomon.lab.compare import describe_plan

LAB = Path(__file__).resolve().parent
RUNS = LAB / "knowledge_runs"
MODEL = "opus"

REQUESTS = [
    ("add a warm pad", True),
    ("i want a chill lofi piano sound", True),
    ("make a simple beat with a kick and a snare", False),
    ("add an 808 bass", True),
    ("make the piano sound like it's in a big hall", False),
    ("add a pluck and play a short melody with it", True),
    ("send the piano to its own mixer track and add a delay", False),
    ("make my drums punchier", False),
]
QUOTED = re.compile(r"[\"“']([^\"”']{3,40})[\"”']")


def context_for(arm: str, base: Context, idx: ContentIndex, request: str) -> Context:
    ctx = Context(**{k: v for k, v in base.__dict__.items()})
    ctx.request = request
    ctx.content = idx.summary() if arm != "none" else []
    ctx.knowledge = idx.search(request) if arm != "none" else []
    ctx.primer = PRIMER if arm == "primer" else ""
    return ctx


def named(plan: dict | None) -> list[str]:
    """What the plan names as content: explore options, quoted names, list/menu targets."""
    if not plan or plan.get("kind") != "plan":
        return []
    out = []
    for s in plan.get("steps", []):
        out += [o for o in s.get("options") or []]
        for text in (s.get("caption", ""), s.get("why", "")):
            out += QUOTED.findall(text)
        t = s.get("target") or {}
        if t.get("label") and (t.get("role") in ("list_item", "menu_item") or "menu" in (t.get("within") or "")):
            out.append(t["label"])
    seen, res = set(), []
    for n in out:
        n = n.strip()
        if n and n.lower() not in seen:
            seen.add(n.lower())
            res.append(n)
    return res


def installed(name: str, idx: ContentIndex, ctx: Context) -> bool:
    n = name.lower()
    if idx.has(name):
        return True
    plugins = {p.lower() for ps in idx.data["plugins"].values() for p in ps}
    if n in plugins or any(n in p or p in n for p in plugins if len(p) > 4):
        return True
    folders = " ".join(g["where"].lower() + " " + g["label"].lower() for g in idx.groups)
    if len(n) > 3 and n in folders:
        return True
    if n in {c[0].lower() for c in ctx.controls} or n in json.dumps(ctx.facts).lower():
        return True
    return False


def score(row: dict, idx: ContentIndex, base: Context) -> dict:
    plan = row.get("plan")
    names = named(plan)
    bad = [n for n in names if not installed(n, idx, base)]
    steps = (plan or {}).get("steps") or []
    row.update(kind=(plan or {}).get("kind"), steps=len(steps),
               explore=sum(1 for s in steps if s.get("explore")), named=names, not_installed=bad)
    return row


def blind(rows: list[dict], out: Path, seed: int = 7) -> None:
    rng = random.Random(seed)
    md = ["# Which plan would teach a beginner better?", "",
          "For each request, read the plans and note which you'd rather be guided by (or a tie), and why. "
          "Plans are in random order; the key is in blind_key.json. Don't open it until you're done.", ""]
    key = {}
    for req, _taste in REQUESTS:
        arms = [r for r in rows if r["request"] == req and r.get("plan")]
        if len(arms) < 2:
            continue
        rng.shuffle(arms)
        md.append(f"## {req}\n")
        for i, r in enumerate(arms, 1):
            key.setdefault(req, {})[f"Plan {i}"] = r["arm"]
            md.append(f"### Plan {i}\n")
            lines = describe_plan(r["plan"])
            for j, s in enumerate((r["plan"] or {}).get("steps", []), 1):
                if s.get("explore"):
                    lines.append(f"   [step {j} explore] options: {s.get('options')}  track: {s.get('track') or '-'}")
            md.append("```\n" + "\n".join(lines) + "\n```\n")
        md.append("Better: ____   Why: ____\n")
    (out / "blind.md").write_text("\n".join(md), encoding="utf-8")
    (out / "blind_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")


def report(rows: list[dict], out: Path) -> None:
    lines = ["arm     n  errors  warnings  explore(taste)  explore(other)  named  not_installed  steps  cost"]
    taste = {r for r, t in REQUESTS if t}
    for arm in ("index", "primer", "none"):
        rs = [r for r in rows if r["arm"] == arm and r.get("plan")]
        if not rs:
            continue
        lines.append(
            f"{arm:6} {len(rs):2}  {sum(r['errors'] or 0 for r in rs):6}  {sum(r['warnings'] for r in rs):8}  "
            f"{sum(1 for r in rs if r['request'] in taste and r['explore'])}/{sum(1 for r in rs if r['request'] in taste):<13}  "
            f"{sum(1 for r in rs if r['request'] not in taste and r['explore'])}/{sum(1 for r in rs if r['request'] not in taste):<13}  "
            f"{sum(len(r['named']) for r in rs):5}  {sum(len(r['not_installed']) for r in rs):13}  "
            f"{sum(r['steps'] for r in rs):5}  ${sum(r['cost'] for r in rows if r['arm'] == arm):.3f}")
    lines.append("")
    for r in rows:
        if r.get("not_installed"):
            lines.append(f"not installed [{r['arm']}] {r['request']}: {r['not_installed']}")
    text = "\n".join(lines)
    (out / "summary.txt").write_text(text, encoding="utf-8")
    print(text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, default=1.0, help="stop once this run has spent this much ($)")
    ap.add_argument("--arms", default="index,primer,none")
    ap.add_argument("--rescore", default="", help="a finished run's folder: score and write the sheet again")
    args = ap.parse_args()
    idx = ContentIndex.load()
    base = Context.load(LAB / "contexts" / "fl_project4")
    if args.rescore:
        out = Path(args.rescore)
        rows = [score(json.loads(l), idx, base) for l in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        blind(rows, out)
        report(rows, out)
        return
    out = RUNS / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    start = spent()
    planner = Planner(MODEL, budget=start + args.cap)
    print(f"{len(REQUESTS)} requests x {args.arms}; spent so far ${start:.3f}; cap ${args.cap:.2f}; {out}")
    rows = []
    try:
        for arm in args.arms.split(","):
            for req, _taste in REQUESTS:
                if spent() - start >= args.cap - 0.08:      # leave room: one plan costs up to ~$0.08
                    raise BudgetExceeded(f"run spent ${spent() - start:.3f} of its ${args.cap:.2f} cap")
                ctx = context_for(arm, base, idx, req)
                res = planner.plan(ctx)
                checked = check(res.plan, ctx) if res.plan else None
                row = {"arm": arm, "request": req, "plan": res.plan, "error": res.error, "cost": res.cost,
                       "timings_ms": res.timings_ms, "usage": res.usage,
                       "issues": [asdict(i) for i in checked.issues] if checked else [],
                       "errors": len(checked.errors) if checked else None,
                       "warnings": sum(1 for i in checked.issues if i.level == "warning") if checked else 0,
                       "knowledge_lines": len(ctx.knowledge)}
                with open(out / "results.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                score(row, idx, base)
                rows.append(row)
                print(f"  {arm:6} {req[:46]:46} ${res.cost:.4f}  {row['kind']}  steps {row['steps']}  "
                      f"explore {row['explore']}  errors {row['errors']}  not installed {row['not_installed']}")
    except BudgetExceeded as e:
        print(f"STOPPED: {e}")
    blind(rows, out)
    report(rows, out)
    print(f"total spent (all runs): ${spent():.3f}")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    main()
