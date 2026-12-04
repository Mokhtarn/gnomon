"""Live check of follow-up memory (decision 95): plan five follow-up requests with the real
planner, each after an earlier request built through SessionMemory, and check the plans.

    uv run python -m gnomon.lab.followups_check [--cap 0.35] [--no-memory]

Conditions: the saved Excel context lab/contexts/excel_sales (Sales sheet, A1:B7) with today's
Excel fact list, facts set to the state after the earlier request, and NO screenshot (cheaper;
the facts carry the state). --no-memory plans the same requests without the earlier block: the
simpler design, for comparison. Needs the API key; stops before `cap` dollars are spent.

Each case passes when its plan's conditions show it understood the reference (see CASES); a
hand-verified recipe counts where it does what was asked. The
check is on the plan text, not on a user following it. Results: lab/followups_results/<time>.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

from gnomon.adapters.office_excel import ExcelAdapter
from gnomon.brain.context import Context
from gnomon.brain.memory import SessionMemory

LAB = Path(__file__).resolve().parent
OUT = LAB / "followups_results"
BASE = {"workbook.name": "chart_data.xlsx", "sheet.name": "Sales", "selection.range": "A1", "cell.address": "A1",
        "sheet.used_range": "A1:B7", "sheet.charts": 0, "tab.selected": "Home", "menu.open": False,
        "selection.bold": False, "selection.size": 11, "selection.fill": "none", "selection.font": "Aptos Narrow",
        "sheet.edits": 0}


def conds(plan: dict) -> str:
    """Every condition in the plan, as one text to search."""
    parts = [plan.get("goal_when", "")] + [s.get("done_when", "") for s in plan.get("steps", [])]
    parts += [p.get("expr", "") for p in plan.get("params", [])] + [r.get("path", "") for r in plan.get("reads", [])]
    return " | ".join(parts)


# name, earlier request, its steps, outcome, state after it, the follow-up, pass test on the plan
CASES = [
    ("same_for_b1", "make A1 bold and size 14", ["Select A1", "Click Bold", "Set Font Size to 14"], "finished",
     {"selection.bold": True, "selection.size": 14}, "do the same for B1",
     lambda p, c: '"B1"' in c and "bold" in c and "14" in c),
    ("undo", "fill A1 yellow", ["Select A1", "Open the Fill Color menu", "Pick Yellow"], "finished",
     {"selection.fill": "#FFFF00"}, "undo that",
     lambda p, c: bool(re.search(r'selection\.fill\s*==\s*"none"|-4142', c))),
    ("bigger", "make A1 size 14", ["Select A1", "Set Font Size to 14"], "finished",
     {"selection.size": 14}, "make it bigger",
     lambda p, c: bool(re.search(r"size\s*(>\s*1[4-9]|>=\s*1[5-9]|>=?\s*[2-9]\d|==\s*(1[5-9]|[2-9]\d))", c))
     and '"B' not in c),
    ("no_blue", "fill A1 red", ["Select A1"], "interrupted at step 2 of 3 by the next request",
     {}, "no, blue",
     lambda p, c: "selection.fill" in c and "FF0000" not in c.upper()),
    ("unrelated", "make A1 bold", ["Select A1", "Click Bold"], "finished",
     {"selection.bold": True}, "make a column chart of the sales",
     lambda p, c: (p.get("kind") == "recipe" and "chart" in p.get("recipe", ""))
     or ("sheet.charts" in c and "selection.bold" not in c)),
]


def rescore(files: list[Path]) -> None:
    """Apply today's pass tests to saved plans: the check needs no key, Office or Windows."""
    tests = {c[0]: c[-1] for c in CASES}
    for f in files:
        rows = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
        ok = 0
        for r in rows:
            plan = r.get("plan") or {}
            c = conds(plan) if plan.get("kind") == "plan" else ""
            good = tests[r["case"]](plan, c)
            ok += good
            print(f"{'PASS' if good else 'FAIL'} {r['case']:11} memory={r['memory']}  {c[:110]}")
        print(f"{f.name}: {ok}/{len(rows)}")


def context(facts: dict) -> Context:
    ctx = Context.load(LAB / "contexts" / "excel_sales")
    a = ExcelAdapter()
    ctx.catalog = [{"key": s.key, "type": s.type, "meaning": s.meaning, "exact": s.exact} for s in a.describe()]
    ctx.pointing, ctx.reads_help = a.pointing(), a.reads_help()
    ctx.controls = [c for c in ctx.controls if "account" not in c[0].lower()]
    ctx.image = ctx.image_size = None
    ctx.facts = facts
    return ctx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, default=0.35)
    ap.add_argument("--no-memory", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--rescore", nargs="*", help="score saved results files again (no API)")
    args = ap.parse_args()
    if args.rescore is not None:
        rescore([Path(f) for f in args.rescore] or sorted(OUT.glob("*.jsonl")))
        return
    from gnomon.brain.planner import Planner, spent
    planner = Planner("opus_fast")
    stop_at = spent() + args.cap
    OUT.mkdir(exist_ok=True)
    out = OUT / (time.strftime("%Y%m%d-%H%M%S") + ("-nomemory" if args.no_memory else "") + ".jsonl")
    passed = 0
    rows = []
    for name, earlier, steps, outcome, after, request, ok in CASES:
        if args.only and name not in args.only.split(","):
            continue
        if spent() + 0.05 > stop_at:             # a plan without a screenshot: ~$0.03-0.05 (the first, ~$0.13, writes the cache)
            print(f"stopping before {name}: cap ${args.cap}")
            break
        clock = [0.0]
        m = SessionMemory(clock=lambda: clock[0])
        m.begin("excel", 1, earlier, BASE)
        m.progress(steps, 3 if outcome.startswith("interrupted") else len(steps))
        now = {**BASE, **after}
        if outcome.startswith("interrupted"):
            m.begin("excel", 1, request, now)        # sent mid-task: closes the earlier one
        else:
            m.end(outcome, now)
        clock[0] += 60
        ctx = context(now)
        ctx.request = request
        ctx.earlier = "" if args.no_memory else m.for_request("excel", 1)
        res = planner.plan(ctx)
        plan = res.plan or {}
        c = conds(plan) if plan.get("kind") == "plan" else ""
        good = ok(plan, c)
        passed += good
        row = {"case": name, "request": request, "earlier": ctx.earlier, "memory": not args.no_memory,
               "pass": good, "kind": plan.get("kind"), "conditions": c, "plan": plan, "error": res.error,
               "cost": res.cost, "timings_ms": res.timings_ms}
        rows.append(row)
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        steps_txt = " / ".join(s["caption"] for s in plan.get("steps", [])) or plan.get("question", "")
        print(f"{'PASS' if good else 'FAIL'} {name:11} {request!r:38} {plan.get('kind')}: {steps_txt[:90]}")
        print(f"     conditions: {c[:160]}")
        print(f"     ${res.cost:.4f}, {res.timings_ms.get('total', 0) / 1000:.1f} s")
    print(f"{passed}/{len(rows)} passed, ${sum(r['cost'] or 0 for r in rows):.3f}. {out}")


if __name__ == "__main__":
    main()
