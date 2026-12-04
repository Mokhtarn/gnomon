"""Live check of side questions, version 2 (decisions 99-100): the popup's questions answered by
Sonnet, streamed, from a saved app context with its screenshot.

    uv run python -m gnomon.lab.ask_check [--cap 0.25]
    uv run python -m gnomon.lab.ask_check --rescore      (no key needed)

Conditions: the saved contexts lab/contexts/excel_sales and lab/contexts/fl_project4 (local, not
committed: they hold a real screenshot), with their screenshots. Some cases are asked while a
plan is running (the plan text says which step the user is on); one is a "Tell me more".

Pass, checked mechanically (the answers' quality is for a person to judge, from the results
file): an answer came back; at most 60 words (200 for "more"); no markdown; no SHOW:/GUIDE:
text leaked into the answer. Also recorded: time to the first shown words, total time, cost.
Results: lab/ask_results/<time>.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from pathlib import Path

from gnomon.brain.ask import LONG_WORDS, SHORT_WORDS

LAB = Path(__file__).resolve().parent
OUT = LAB / "ask_results"

FL_PLAN = {"request": "add reverb to the piano", "state": "step", "at": 2, "steps": [
    ("Click the Grand Piano channel", "so Gnomon knows which sound you mean"),
    ("Set its mixer track to an empty insert", "each sound needs its own mixer track for its own effects"),
    ("Click an empty effect slot on the piano's mixer track", "effects go in a mixer track's slots"),
    ("Pick Fruity Reeverb 2", "FL's built-in reverb")]}
XL_PLAN = {"request": "make A1 bold and size 14", "state": "step", "at": 1, "steps": [
    ("Select A1", "formatting applies to the selected cells"),
    ("Click Bold on the Home tab", ""), ("Set the font size to 14", "")]}

# name, app context, question, plan running (or None), more
CASES = [
    ("fl_why_not_channel", "fl_project4", "why not just put the reverb on the channel instead of the mixer?", FL_PLAN, False),
    ("fl_wet", "fl_project4", "what does a reverb's wet knob do?", FL_PLAN, False),
    ("fl_why_track", "fl_project4", "why did I have to give the piano its own mixer track?", FL_PLAN, False),
    ("fl_more", "fl_project4", "why did I have to give the piano its own mixer track?", FL_PLAN, True),
    ("xl_dollar", "excel_sales", "why do people write $B$2 instead of B2?", None, False),
    ("xl_why_select", "excel_sales", "why do I need to select A1 first?", XL_PLAN, False),
]


def problems(case: tuple, row: dict) -> list[str]:
    a = row.get("answer") or ""
    out = []
    if not a:
        out.append("no answer" + (f" ({row.get('error')})" if row.get("error") else ""))
    limit = LONG_WORDS if case[4] else SHORT_WORDS
    if len(a.split()) > limit:
        out.append(f"{len(a.split())} words > {limit}")
    if re.search(r"\*\*|^#|^\s*[-*] |```", a, re.M):
        out.append("markdown")
    if re.search(r"\b(SHOW|GUIDE):", a):
        out.append("marker leaked")
    return out


def report(rows: list[dict]) -> None:
    cases = {c[0]: c for c in CASES}
    ok = 0
    for r in rows:
        p = problems(cases[r["case"]], r)
        ok += not p
        print(f"{'PASS' if not p else 'FAIL'} {r['case']:20} {len((r.get('answer') or '').split()):3} words, "
              f"first words {r['timings_ms'].get('first_shown', 0) / 1000:.2f} s, ${r['cost']:.4f}"
              + (f"  [{'; '.join(p)}]" if p else ""))
        print(f"     {r.get('answer')}" + (f"\n     SHOW: {r['show']}" if r.get("show") else "")
              + (f"\n     GUIDE: {r['guide']}" if r.get("guide") else ""))
    firsts = [r["timings_ms"]["first_shown"] for r in rows if r["timings_ms"].get("first_shown")]
    costs = [r["cost"] for r in rows]
    if firsts:
        print(f"{ok}/{len(rows)} pass; first words median {statistics.median(firsts) / 1000:.2f} s "
              f"(max {max(firsts) / 1000:.2f}); cost total ${sum(costs):.3f}, median ${statistics.median(costs):.4f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, default=0.25)
    ap.add_argument("--rescore", nargs="*")
    args = ap.parse_args()
    if args.rescore is not None:
        for f in [Path(x) for x in args.rescore] or sorted(OUT.glob("*.jsonl")):
            print(f.name)
            report([json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()])
        return
    from gnomon.brain.ask import Asker, Turn
    from gnomon.brain.context import Context
    from gnomon.brain.planner import spent
    asker = Asker()
    stop_at = spent() + args.cap
    OUT.mkdir(exist_ok=True)
    out = OUT / (time.strftime("%Y%m%d-%H%M%S") + ".jsonl")
    rows, thread = [], []
    for case in CASES:
        name, ctx_name, question, plan, more = case
        if spent() + 0.03 > stop_at:
            print(f"stopping before {name}: cap ${args.cap}")
            break
        ctx = Context.load(LAB / "contexts" / ctx_name)
        if ctx.app == "fl":
            ctx.title = "Project_4 - FL Studio 2025"
        ans = asker.ask(ctx, question, plan, thread if ctx.app == "fl" else [], more)
        row = {"case": name, "question": question, "more": more, "plan_at": plan and plan["at"],
               "answer": ans.text, "show": ans.show, "guide": ans.guide, "error": ans.error,
               "cost": ans.cost, "usage": ans.usage, "timings_ms": ans.timings_ms}
        if ctx.app == "fl" and ans.text:
            thread.append(Turn(q=question, a=ans.text, done=True))
        rows.append(row)
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    report(rows)
    print(out)


if __name__ == "__main__":
    main()
