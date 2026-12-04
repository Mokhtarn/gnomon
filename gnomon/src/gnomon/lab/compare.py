"""Run the test requests through several planner models and compare them.

    uv run python -m gnomon.lab.compare --models haiku,sonnet,opus --budget 4.5
    uv run python -m gnomon.lab.compare --models haiku --only excel --repeat 2

Writes gnomon/lab/compare_runs/<time>/results.jsonl and plans.md (every plan, readable, for
judging by hand), and prints a table: time to first text, to step 1, to the full plan,
check errors, screenshot-checked steps, and cost. Stops before the budget (total spent,
from the ledger) is exceeded.
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from dataclasses import asdict
from pathlib import Path

import yaml

from gnomon.brain.checks import check
from gnomon.brain.context import Context
from gnomon.brain.planner import BudgetExceeded, Planner, spent

LAB = Path(__file__).resolve().parent
CONTEXTS = LAB / "contexts"
RUNS = LAB / "compare_runs"


def describe_plan(plan: dict | None) -> list[str]:
    if not plan:
        return ["(no plan)"]
    if plan.get("kind") == "question":
        return [f"QUESTION: {plan['question']}  choices: {plan['choices']}"]
    if plan.get("kind") == "recipe":
        return [f"RECIPE: {plan['recipe']}"]
    out = []
    if plan.get("params"):
        out.append("params: " + ", ".join(f"{p['name']} = {p['expr']}" for p in plan["params"]))
    if plan.get("watch"):
        out.append(f"watch: {plan['watch']}")
    for i, s in enumerate(plan.get("steps", []), 1):
        t = s.get("target") or {}
        tgt = f"{t.get('label')!r} ({t.get('role') or '-'}, in {t.get('within') or '-'})" if t.get("label") else "-"
        done = "(the user's Use this one: explore)" if s.get("explore") else (s["done_when"] or "(screenshot)")
        out.append(f"{i}. {s['caption']}  |  done: {done}"
                   f"{'' if s.get('hold') or s.get('explore') else '  [momentary]'}{'  needs: ' + s['needs'] if s.get('needs') else ''}")
        out.append(f"   target: {tgt}   why: {s.get('why', '')}")
        for m in s.get("mistakes") or []:
            out.append(f"   mistake: {m['when']} -> {m['say']}")
    for m in plan.get("mistakes") or []:
        out.append(f"plan mistake: {m['when']} -> {m['say']}")
    if plan.get("recap"):
        out.append(f"recap: {plan['recap']}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="haiku,sonnet,opus")
    ap.add_argument("--only", default="", help="only contexts starting with this")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--budget", type=float, default=4.5, help="stop once total spend (ledger) reaches this")
    ap.add_argument("--requests", default=str(LAB / "requests.yaml"), help="YAML list of {context, request, expect}")
    args = ap.parse_args()

    reqs = [r for r in yaml.safe_load(open(args.requests, encoding="utf-8"))
            if r["context"].startswith(args.only)]
    contexts = {}
    for r in reqs:
        if r["context"] not in contexts:
            folder = CONTEXTS / r["context"]
            if not folder.exists():
                print(f"missing context {r['context']}: record it with gnomon.lab.record")
                continue
            contexts[r["context"]] = Context.load(folder)
    reqs = [r for r in reqs if r["context"] in contexts]

    out_dir = RUNS / time.strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"{len(reqs)} requests x {args.models} x {args.repeat}; spent so far ${spent():.3f}; "
          f"budget ${args.budget:.2f}; output {out_dir}")
    rows, md = [], []
    planners = {m: Planner(m, budget=args.budget) for m in args.models.split(",")}
    try:
        for rep in range(args.repeat):
            for r in reqs:
                ctx = contexts[r["context"]]
                ctx.request = r["request"]
                md.append(f"\n## {r['context']}: {r['request']}\n\nexpected: {r.get('expect', '')}\n")
                for name, planner in planners.items():
                    res = planner.plan(ctx)
                    checked = check(res.plan, ctx) if res.plan else None
                    row = {"rep": rep, "context": r["context"], "request": r["request"],
                           **{k: v for k, v in asdict(res).items() if k != "raw"},
                           "model_id": res.model, "model": name,
                           "issues": [asdict(i) for i in checked.issues] if checked else [],
                           "errors": len(checked.errors) if checked else None,
                           "screenshot_steps": (sum(1 for s in checked.recipe.steps if s.check == "model")
                                                if checked and checked.recipe else None)}
                    rows.append(row)
                    with open(out_dir / "results.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    t = res.timings_ms
                    print(f"  {name:6} {r['request'][:44]:44}  first text {t.get('first_text', '-'):>7}  "
                          f"step1 {t.get('step1', '-'):>7}  total {t.get('total', '-'):>7} ms  "
                          f"${res.cost:.4f}  {res.error or (checked.summary()[:70] if checked else '')}")
                    md.append(f"### {name} ({t.get('step1', '-')} ms to step 1, {t.get('total', '-')} ms total, "
                              f"${res.cost:.4f})\n")
                    md.append("```\n" + "\n".join(describe_plan(res.plan)) + "\n```")
                    if checked and checked.issues:
                        md.append("checks: " + checked.summary() + "\n")
                    if res.error:
                        md.append(f"error: {res.error}\n")
    except BudgetExceeded as e:
        print(f"STOPPED: {e}")
    (out_dir / "plans.md").write_text("\n".join(md), encoding="utf-8")

    print("\nmodel   n  first text  step 1   total (median ms)  errors  shot-steps  cost")
    for name in planners:
        rs = [r for r in rows if r["model"] == name and not r["error"]]
        if not rs:
            continue
        # only responses that have the value: a recipe or question answer has no step 1, and
        # counting it as 0 understated the median (found by the Codex evaluation)
        med = lambda k: round(statistics.median([r["timings_ms"][k] for r in rs if k in r["timings_ms"]] or [0]))
        print(f"{name:6} {len(rs):2}  {med('first_text'):10}  {med('step1'):6}  {med('total'):6}"
              f"             {sum(r['errors'] or 0 for r in rs):6}  {sum(r['screenshot_steps'] or 0 for r in rs):10}"
              f"  ${sum(r['cost'] for r in rows if r['model'] == name):.3f}")
    print(f"total spent (all runs): ${spent():.3f}")


if __name__ == "__main__":
    main()
