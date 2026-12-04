"""Live check of side questions (decision 97): does the real planner answer questions with a
short answer, and still plan requests that only sound like questions?

    uv run python -m gnomon.lab.side_questions_check [--cap 0.3]
    uv run python -m gnomon.lab.side_questions_check --rescore     (no key needed)

Conditions: the same saved Excel context and fact list as followups_check (no screenshot). One
case is asked during a running task (the earlier block says so). Pass: the expected kind, and
for answers at most 60 words. Results: lab/side_questions_results/<time>.jsonl
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from gnomon.brain.memory import SessionMemory
from gnomon.lab.followups_check import BASE, context

LAB = Path(__file__).resolve().parent
OUT = LAB / "side_questions_results"

# name, request, expected kind(s), a task running when it's asked (request, steps done, total) or None
CASES = [
    ("what_sum", "what does SUM do?", ("answer",), None),
    ("why_dollar", "why do people write $B$2 instead of B2?", ("answer",), None),
    ("how_chart", "how do I add a column chart of the sales?", ("plan", "recipe"), None),
    ("why_step", "why do I need to select A1 first?", ("answer",),
     ("make A1 bold and size 14", ["Select A1"], 3)),
]


def passes(case: tuple, plan: dict) -> bool:
    kind = plan.get("kind")
    if kind not in case[2]:
        return False
    return kind != "answer" or 0 < len((plan.get("answer") or "").split()) <= 60


def rescore(files: list[Path]) -> None:
    cases = {c[0]: c for c in CASES}
    for f in files:
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        ok = sum(passes(cases[r["case"]], r["plan"] or {}) for r in rows)
        for r in rows:
            p = r["plan"] or {}
            print(f"{'PASS' if passes(cases[r['case']], p) else 'FAIL'} {r['case']:10} {p.get('kind')}: "
                  f"{(p.get('answer') or p.get('title') or p.get('recipe') or '')[:100]}")
        print(f"{f.name}: {ok}/{len(rows)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, default=0.3)
    ap.add_argument("--rescore", nargs="*")
    args = ap.parse_args()
    if args.rescore is not None:
        rescore([Path(f) for f in args.rescore] or sorted(OUT.glob("*.jsonl")))
        return
    from gnomon.brain.planner import Planner, spent
    planner = Planner("opus_fast")
    stop_at = spent() + args.cap
    OUT.mkdir(exist_ok=True)
    out = OUT / (time.strftime("%Y%m%d-%H%M%S") + ".jsonl")
    for case in CASES:
        name, request, kinds, running = case
        if spent() + 0.05 > stop_at:
            print(f"stopping before {name}: cap ${args.cap}")
            break
        m = SessionMemory(clock=lambda: 0.0)
        if running:
            m.begin("excel", 1, running[0], BASE)
            m.progress(running[1], running[2])
        m.begin("excel", 1, request, BASE)
        ctx = context(dict(BASE))
        ctx.request = request
        ctx.earlier = m.for_request("excel", 1)
        res = planner.plan(ctx)
        plan = res.plan or {}
        row = {"case": name, "request": request, "earlier": ctx.earlier, "plan": plan, "error": res.error,
               "cost": res.cost, "timings_ms": res.timings_ms, "pass": passes(case, plan)}
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{'PASS' if row['pass'] else 'FAIL'} {name:10} {plan.get('kind')}: "
              f"{(plan.get('answer') or plan.get('title') or plan.get('recipe') or res.error or '')[:150]}")
        print(f"     ${res.cost:.4f}, {res.timings_ms.get('total', 0) / 1000:.1f} s")
    print(out)


if __name__ == "__main__":
    main()
