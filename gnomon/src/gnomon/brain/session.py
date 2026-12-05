"""One request, from submit to a running plan (docs/ARCHITECTURE.md, "How a request flows").

  stream the plan -> every step is checked as it arrives and handed to the engine at once
                     (step 1 shows while the rest is still being written)
  kind "recipe"   -> start that hand-verified recipe
  kind "question" -> show the question with its choices; the answer makes a new request
  check errors    -> one repair round in the background; the corrected plan replaces the
                     running one, and the engine keeps the user's place
  after the plan   -> continuation(): a look step, a goal not met, or Reroute after a
                      detour (the user asked for it; no quiet re-plans, decision 77) plan the
                      rest from the app as it is now, streamed in like a first plan

No Qt here: callbacks in, so it runs (and is tested) without the overlay.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any, Callable

from gnomon.brain.checks import check
from gnomon.brain.context import Context
from gnomon.brain.planner import BudgetExceeded, PlanResult
from gnomon.engine.recipe import Recipe

_ids = itertools.count(1)


@dataclass
class Outcome:
    kind: str                              # plan | recipe | question | error
    recipe: Recipe | None = None
    question: str = ""
    choices: list[str] = field(default_factory=list)
    error: str = ""
    repaired: bool = False
    timings_ms: dict[str, float] = field(default_factory=dict)


class PlanSession:
    def __init__(self, planner, recipes: dict[str, Recipe], to_engine: Callable[[str, Any], None],
                 record: Callable[..., None] = lambda kind, **d: None):
        self.planner, self.recipes = planner, recipes
        self.to_engine, self.record = to_engine, record

    # ── a request ──────────────────────────────────────────────────────────
    def run(self, ctx: Context) -> Outcome:
        rid = f"plan{next(_ids)}"
        header: dict = {}
        streamed: list[dict] = []
        shown = {"n": 0, "blocked": False}

        def on_event(kind, obj, t_ms):
            if kind == "header":
                header.update(obj)
            elif kind == "step" and header.get("kind", "plan") == "plan" and not shown["blocked"]:
                streamed.append(obj)
                checked = check({**header, "kind": "plan", "steps": list(streamed)}, ctx, rid)
                if any(i.level == "error" and i.where.startswith(f"step {len(streamed)}") for i in checked.issues):
                    # don't run a broken step: what's shown stays, the rest waits for the repair round
                    shown["blocked"] = True
                    return
                if checked.recipe is not None:
                    checked.recipe.partial = True
                    self.to_engine("plan", checked.recipe)
                    if shown["n"] == 0:
                        self.record("first_step_shown", plan=rid, t_ms=t_ms)
                    shown["n"] = len(streamed)

        res = self._plan(ctx, on_event=on_event)
        self.record("plan_done", plan=rid, error=res.error, timings=res.timings_ms, cost=res.cost,
                    answer=(res.plan or {}).get("kind"), json=res.plan)
        if res.error or not res.plan:
            if shown["n"]:                            # steps already running: let them finish
                self._finish_partial(rid, header, streamed, ctx)
            return Outcome("error", error=res.error or "no plan", timings_ms=res.timings_ms)
        plan = res.plan
        if plan["kind"] == "question":
            return Outcome("question", question=plan["question"], choices=plan["choices"][:4],
                           timings_ms=res.timings_ms)
        if plan["kind"] == "recipe":
            r = self.recipes.get(plan["recipe"])
            if r is None:
                return Outcome("error", error=f"unknown recipe {plan['recipe']!r}", timings_ms=res.timings_ms)
            self.to_engine("start", r)
            return Outcome("recipe", recipe=r, timings_ms=res.timings_ms)

        checked = check(plan, ctx, rid)
        repaired = False
        if checked.errors:
            problems = [f"{i.where}: {i.what}" for i in checked.errors]
            self.record("repair", plan=rid, problems=problems)
            fixed = self._plan(ctx, repair=(res.raw, problems))
            if fixed.plan and fixed.plan.get("kind") == "plan":
                again = check(fixed.plan, ctx, rid)
                if again.recipe is not None and len(again.errors) < len(checked.errors):
                    checked, repaired = again, True
                    # A repaired plan can have different steps: restart it under a new id, so the
                    # engine places the user by state (skipping what's done), not by step number.
                    # (Keeping the number put the user past the end of a shorter plan: it
                    # "completed" instantly, live run 2026-12-02.)
                    checked.recipe.id = rid + "r"
            self.record("repair_done", plan=rid, used=repaired, json=fixed.plan,
                        left=[f"{i.where}: {i.what}" for i in checked.errors])
        if checked.recipe is None:
            return Outcome("error", error=checked.summary(), timings_ms=res.timings_ms)
        checked.recipe.partial = False
        self.to_engine("plan", checked.recipe)
        return Outcome("plan", recipe=checked.recipe, repaired=repaired, timings_ms=res.timings_ms)

    def _plan(self, ctx: Context, **kw) -> PlanResult:
        """One planner call. The spend cap (GNOMON_BUDGET) stops the call before anything is
        spent; it comes back as an error result, so the user sees why on the card instead of
        the planning thread dying silently (Failure Matrix, 'Spend cap reached')."""
        try:
            return self.planner.plan(ctx, **kw)
        except BudgetExceeded as e:
            self.record("budget_exceeded", error=str(e))
            return PlanResult(model="none", error=f"Spending cap reached ({e}). Raise GNOMON_BUDGET to go on.")

    def _finish_partial(self, rid, header, streamed, ctx) -> None:
        checked = check({**header, "kind": "plan", "steps": list(streamed)}, ctx, rid)
        if checked.recipe is not None:
            checked.recipe.partial = False
            self.to_engine("plan", checked.recipe)

    # ── continuing: after a look step, a goal not met, or Reroute ─────────
    @staticmethod
    def continuation(request: str, done_steps: list[str], why: str, note: str = "") -> str:
        """The request text for planning the rest (decisions 71, 72, 77). The engine waits on
        the card's soft dots; the new plan streams straight in, like a first plan."""
        done = "; ".join(done_steps) or "nothing yet"
        if why == "look":
            return (f"{request}\n\n(Continue: the user followed your plan and has done: {done}. Its last "
                    f"step was there so you could see the result: look at the screenshot and facts now and "
                    f"plan the rest from here. Don't repeat what's done.)")
        if why == "reroute":
            return (f"{request}\n\n(Reroute: the user was following a plan for this and had done: {done}. "
                    f"Then something the plan didn't expect happened ({note or 'unknown'}), and they asked for "
                    f"a new route: plan from the app as it is now to the same result. If the change needs "
                    f"undoing, include the steps for that. Don't repeat what's done.)")
        return (f"{request}\n\n(Continue: the user followed your plan and has done: {done}. A check of the "
                f"result says the request isn't achieved yet: {note or 'no reason given'} Plan the remaining "
                f"steps from the app as it is now; don't repeat what's done.)")
