"""Trace summary: one row per task attempt from Gnomon's run logs (runs/<stamp>/events.jsonl).

    uv run python -m gnomon.lab.traces                       # every run in gnomon/runs
    uv run python -m gnomon.lab.traces runs/20261205-024531  # chosen runs (or tests/data/traces/*)
    uv run python -m gnomon.lab.traces --csv out.csv --md out.md

An attempt starts at a typed request; a clarifying answer ("<request> (<choice>)") stays in the
same attempt. Its outcome comes from the engine's own events:

  done        task_done: the last step's condition held on the app's live facts (and the goal
              check passed where the plan had one). Checked from app state, not judged.
  stopped     task_stop without task_done: the user closed it before the end (Esc, X, Stop or a
              new request); "at" is the step reached, of the plan's steps.
  question    the planner asked a clarifying question that wasn't answered.
  error       the planner returned no usable plan.

Cost is every model call recorded between this request and the next one: plan, repair, re-plan,
step check, goal check, vision and side questions. Failed and stopped attempts count, so
"cost per completed task" = all cost / tasks done.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

RUNS = Path(__file__).resolve().parents[3] / "runs"
APP_OF = {"office.excel": "excel", "office.word": "word", "fl.script": "fl"}
COST_KINDS = {"plan_done", "replan_done", "step_check", "goal_check", "vision", "answer"}


@dataclass
class Attempt:
    run: str
    t: float
    request: str
    app: str
    plans: list[str] = field(default_factory=list)
    kind: str = ""                  # plan | recipe | question | error
    steps: int = 0                  # steps in the last plan started
    reached: int = 0                # highest step index reached (1-based)
    outcome: str = ""
    first_step_s: float | None = None
    plan_s: float | None = None
    advances_ms: list[float] = field(default_factory=list)
    repairs: int = 0
    continues: int = 0
    detours: int = 0
    mistakes: int = 0
    assumed: int = 0
    step_checks: int = 0
    vision_calls: int = 0
    vision_found: int = 0
    side_questions: int = 0
    goal_ok: bool | None = None
    model_calls: int = 0
    cost: float = 0.0
    duration_s: float = 0.0
    error: str = ""

    def row(self) -> dict:
        med = statistics.median(self.advances_ms) if self.advances_ms else None
        return {"run": self.run, "app": self.app, "request": self.request[:90], "outcome": self.outcome,
                "steps": self.steps, "reached": self.reached,
                "first_step_s": None if self.first_step_s is None else round(self.first_step_s, 2),
                "click_to_ring_ms_median": None if med is None else round(med, 1),
                "duration_s": round(self.duration_s), "model_calls": self.model_calls,
                "repairs": self.repairs, "continues": self.continues, "detours": self.detours,
                "mistakes": self.mistakes, "assumed_then_checked": self.assumed,
                "vision": f"{self.vision_found}/{self.vision_calls}", "side_questions": self.side_questions,
                "goal_check": "" if self.goal_ok is None else ("ok" if self.goal_ok else "not met"),
                "cost_usd": round(self.cost, 4), "error": self.error[:80]}


def read(path: Path) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def attempts(run_dir: Path) -> list[Attempt]:
    events = read(run_dir / "events.jsonl")
    app, cur, out = "other", None, []
    task_of: dict[str, Attempt] = {}
    for e in events:
        k, t = e.get("kind"), e.get("t", 0.0)
        if k == "adapter" and e.get("status") == "ok" and e.get("name") in APP_OF:
            app = APP_OF[e["name"]]
        if k == "request":
            text = e.get("text", "")
            if cur is not None and text.startswith(cur.request + " (") and cur.kind == "question":
                cur.request = text                              # clarification: same attempt
                cur.kind = ""
                continue
            cur = Attempt(run_dir.name, t, text, app)
            out.append(cur)
            continue
        if cur is None:
            if k == "task_start":                               # Milestone 1: recipes from the bar
                cur = Attempt(run_dir.name, t, f"(recipe {e.get('recipe')})", app, kind="recipe")
                out.append(cur)
            else:
                continue
        if k in COST_KINDS:                                     # each of these is one model call
            cur.model_calls += 1
            cur.cost += float(e.get("cost") or 0.0)
        if k == "vision":
            cur.vision_calls += 1
            cur.vision_found += 1 if e.get("found") else 0
        if k == "plan_done":
            cur.plans.append(e.get("plan", ""))
            if e.get("error"):
                cur.kind, cur.error = cur.kind or "error", str(e["error"])
            else:
                plan = e.get("json") or {}
                cur.kind = plan.get("kind", "plan")
                if cur.kind == "plan":
                    cur.steps = len(plan.get("steps") or [])
                if cur.plan_s is None:
                    cur.plan_s = (e.get("timings") or {}).get("total", 0) / 1000
        elif k == "first_step_shown" and cur.first_step_s is None:
            cur.first_step_s = e.get("t_ms", 0) / 1000
        elif k == "task_start":
            task_of[e.get("recipe", "")] = cur
            if not cur.kind:
                cur.kind = "recipe"
        elif k == "step":
            cur.reached = max(cur.reached, int(e.get("index", 0)) + 1)
        elif k == "timing" and e.get("reason") in ("advance", "skip", "chosen") and e.get("action_to_frame_ms"):
            cur.advances_ms.append(float(e["action_to_frame_ms"]))
        elif k == "repair":
            cur.repairs += 1
        elif k == "continue":
            cur.continues += 1
        elif k == "detour":
            cur.detours += 1
        elif k == "mistake":
            cur.mistakes += 1
        elif k == "assumed":
            cur.assumed += 1
        elif k == "step_check":
            cur.step_checks += 1
        elif k == "question":
            cur.side_questions += 1
        elif k == "goal_result":
            cur.goal_ok = bool(e.get("ok"))
        elif k == "task_done":
            a = task_of.get(e.get("recipe", ""), cur)
            a.outcome = "done"
        elif k == "task_stop":
            a = task_of.get(e.get("recipe", ""), cur)
            if a.outcome != "done":
                a.outcome = "stopped"
        cur.duration_s = max(cur.duration_s, t - cur.t)
    for a in out:
        if not a.outcome:
            a.outcome = {"question": "question", "error": "error"}.get(a.kind, "stopped" if a.reached else "no plan")
        # early logs had no plan JSON, and a continuation plan holds only the remaining steps
        a.steps = max(a.steps, a.reached)
    return out


def summary(rows: list[Attempt]) -> list[str]:
    tasks = [a for a in rows if a.outcome in ("done", "stopped")]
    done = [a for a in tasks if a.outcome == "done"]
    cost = sum(a.cost for a in rows)
    firsts = [a.first_step_s for a in rows if a.first_step_s]
    adv = [m for a in rows for m in a.advances_ms]
    lines = [f"- Attempts: {len(rows)} (tasks started: {len(tasks)}; done {len(done)}, stopped before the end "
             f"{len(tasks) - len(done)}; unanswered questions {sum(a.outcome == 'question' for a in rows)}; "
             f"no plan or error {sum(a.outcome in ('error', 'no plan') for a in rows)})"]
    for app in sorted({a.app for a in tasks}):
        t = [a for a in tasks if a.app == app]
        lines.append(f"  - {app}: {sum(a.outcome == 'done' for a in t)} done of {len(t)} started")
    if firsts:
        lines.append(f"- First step on screen: median {statistics.median(firsts):.2f} s (n = {len(firsts)})")
    if adv:
        q = sorted(adv)
        lines.append(f"- Click to next ring: median {statistics.median(adv):.0f} ms, "
                     f"90th percentile {q[int(0.9 * (len(q) - 1))]:.0f} ms (n = {len(adv)} advances)")
    lines.append(f"- Model cost, all attempts (failed and stopped included): ${cost:.2f}")
    if done:
        lines.append(f"- Cost per completed task: ${cost / len(done):.3f} (all cost / {len(done)} done); "
                     f"mean cost of a done task alone ${sum(a.cost for a in done) / len(done):.3f}")
    return lines


def export(run: Path, out: Path, start: float | None, end: float | None) -> int:
    """Copy one run's events (optionally only start <= t <= end) into out/events.jsonl, scrubbed:
    the local user folder in paths becomes C:\\Users\\user, and stack traces keep only their last
    lines. Run logs stay local (git-ignored); exported slices are what the repo carries."""
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out / "events.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for e in read(run / "events.jsonl"):
            t = e.get("t", 0.0)
            early = start is not None and t < start
            if (early and e.get("kind") != "adapter") or (end is not None and t > end):
                continue                              # adapter events before the slice say which app
            if isinstance(e.get("error"), str) and "Traceback" in e["error"]:
                e["error"] = "Traceback (trimmed) ...\n" + "\n".join(e["error"].strip().splitlines()[-4:])
            s = json.dumps(e)
            home = Path.home().name
            s = s.replace(f"\\\\Users\\\\{home}\\\\", "\\\\Users\\\\user\\\\")
            f.write(s + "\n")
            n += 1
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="*", help="run folders (default: every folder in gnomon/runs)")
    ap.add_argument("--csv", help="write the per-attempt table as CSV")
    ap.add_argument("--md", help="write the summary and table as Markdown")
    ap.add_argument("--export", help="write a scrubbed copy of the (one) given run into this folder")
    ap.add_argument("--window", help="with --export: START,END event times to keep")
    args = ap.parse_args()
    if args.export:
        start = end = None
        if args.window:
            start, end = (float(x) for x in args.window.split(","))
        print(export(Path(args.runs[0]), Path(args.export), start, end), "events written")
        return
    dirs = [Path(r) for r in args.runs] or sorted(p for p in RUNS.iterdir() if (p / "events.jsonl").exists())
    rows = [a for d in dirs for a in attempts(d)]
    table = [a.row() for a in rows]
    head = summary(rows)
    print("\n".join(head))
    if args.csv and table:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(table[0]))
            w.writeheader()
            w.writerows(table)
    if args.md:
        cols = list(table[0]) if table else []
        md = ["# Trace summary", "", f"Runs: {len(dirs)}. Command: `uv run python -m gnomon.lab.traces`.", ""] + head
        md += ["", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        md += ["| " + " | ".join(str(r[c]).replace("|", "/").replace("\n", " ") for c in cols) + " |" for r in table]
        Path(args.md).write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
