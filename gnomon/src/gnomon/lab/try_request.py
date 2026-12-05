"""Try any request against a saved app context, without Windows or the apps: the real planner
writes the plan, Gnomon's local checks judge it, and the plan is printed as the user would see
it, step by step, with the condition that ends each step.

    uv run python -m gnomon.lab.try_request "make the June sales stand out"                 # Excel
    uv run python -m gnomon.lab.try_request --context word_report "make the title big and centred"
    uv run python -m gnomon.lab.try_request --context fl_project4 "add reverb to the piano"

Contexts (lab/contexts/): excel_sales (chart_data.xlsx, Sales A1:B7), word_report (report.docx),
fl_project4 (FL Studio, Project_4.flp). Each has the screenshot and facts saved from the live app.
Needs ANTHROPIC_API_KEY (environment or gnomon/.env); about $0.05 a request (Opus 5.5 fast).
`--budget` caps recorded spend (default: 5 dollars above what's already recorded).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from gnomon.brain.checks import check
from gnomon.brain.context import Context
from gnomon.brain.planner import Planner, spent
from gnomon.lab.compare import describe_plan

CONTEXTS = Path(__file__).resolve().parent / "contexts"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("request")
    ap.add_argument("--context", default="excel_sales", choices=sorted(p.name for p in CONTEXTS.iterdir() if p.is_dir()))
    ap.add_argument("--model", default="opus_fast")
    ap.add_argument("--no-screenshot", action="store_true")
    ap.add_argument("--budget", type=float)
    args = ap.parse_args()

    ctx = Context.load(CONTEXTS / args.context)
    ctx.request = args.request
    if args.no_screenshot:
        ctx.image = None
    p = Planner(args.model, budget=args.budget if args.budget is not None else spent() + 5)
    first = {}
    res = p.plan(ctx, on_event=lambda kind, obj, t: first.setdefault(kind, t))
    print(f"\n{args.context}: {args.request!r}  ({args.model})")
    if res.error:
        print("Couldn't plan that:", res.error)
        return
    for line in describe_plan(res.plan):
        print("  " + line)
    checked = check(res.plan, ctx, "try")
    print("\nLocal checks:", "pass" if not checked.errors else "")
    for i in checked.issues:
        print(f"  {i.level}: {i.where}: {i.what}")
    if checked.errors:
        print("  (in the app, these errors trigger one repair round before the step is shown)")
    t = res.timings_ms
    print(f"\nFirst step parsed at {t.get('step1', t.get('total', 0)) / 1000:.2f} s, whole plan {t.get('total', 0) / 1000:.2f} s, "
          f"${res.cost:.3f}. Raw JSON:")
    print(json.dumps(res.plan, indent=1)[:4000])


if __name__ == "__main__":
    main()
