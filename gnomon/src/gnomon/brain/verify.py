"""Screenshot checks: steps no fact can confirm, and the finished request (the goal check).

Step check (docs/ARCHITECTURE.md, step 4): Gnomon moves on as soon as the user has acted and paused
(the engine's SETTLE_S); this check runs meanwhile on a fresh screenshot. If it says the step
isn't done, the engine steps back gently with the one-line hint.

Goal check (decision 71): after the last step, when facts can't prove the request is done
(or the plan's fact goal is false), the card shows "Checking..." and this decides. Not met
means the planner continues from the app as it is.

A wrong "not done" costs the user for nothing, so both run on Sonnet (careful, cheap enough)
and lean to "done" when the screenshot can't tell.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from gnomon.brain.context import APP_NAMES, Context
from gnomon.brain.planner import MODELS, PlanResult, Planner

CHECK_MODEL = "sonnet"
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["done", "say"],
          "properties": {"done": {"type": "boolean"}, "say": {"type": "string"}}}
SYSTEM = (
    "You check one step of a guided task in a Windows app. The screenshot was taken just after "
    "the user acted. Decide from the screenshot and the facts whether the step's result is "
    "there now. Judge the result, not how the user got there. If you can't see it either way, "
    "answer done: true (a wrong 'not done' sends the user back for nothing). If it is not done, "
    "'say' tells the user in 14 words or fewer what is still missing; otherwise 'say' is empty.")
GOAL_SYSTEM = (
    "You check whether a user's request has been achieved in a Windows app. They have just "
    "finished a guided plan for it; the screenshot was taken now. Decide from the screenshot "
    "and the facts whether what they asked for is there now. Judge the result, not the steps. "
    "If you can't tell either way, answer done: true (a wrong 'not done' makes the user do "
    "extra steps for nothing). If it isn't achieved, 'say' tells the user in 14 words or fewer "
    "what is still missing or wrong; otherwise 'say' is empty.")


def clean_say(say: str, limit: int = 120) -> str:
    """One clean sentence for the card. Sonnet once appended junk after the sentence ("...
    styling.sorry, not applied yet.", live run 2)."""
    s = " ".join((say or "").split())
    s = re.sub(r"</?[a-z_]+>", "", s)                 # stray tags ("...chords.</reasoning_effort>")
    s = s.rstrip(" }]\"'").strip()                    # JSON leftovers ("...bars 2-4.}", live 12-05)
    m = re.match(r"(.+?[.!?])(?=\s|[a-z]|$)", s)
    s = m.group(1) if m else s
    return s if len(s) <= limit else s[:limit - 1].rsplit(" ", 1)[0] + "..."


def _facts(ctx: Context) -> str:
    return json.dumps({k: v for k, v in ctx.facts.items() if not k.startswith("hover.")},
                      ensure_ascii=False, default=str)[:4000]


@dataclass
class Verdict:
    done: bool
    say: str = ""
    cost: float = 0.0
    ms: float = 0.0
    error: str | None = None


class StepChecker:
    def __init__(self, name: str = CHECK_MODEL, budget: float | None = None):
        self.p = Planner(name, budget=budget)          # same client, ledger and budget rules

    def check(self, ctx: Context, request: str, caption: str, why: str = "") -> Verdict:
        text = (f"App: {APP_NAMES.get(ctx.app, ctx.app)}\nThe user's task: {request}\n"
                f"The step to check: {caption}" + (f" ({why})" if why else "") + f"\nFacts now: {_facts(ctx)}")
        return self._ask(SYSTEM, ctx, text, f"[check] {caption}")

    def check_goal(self, ctx: Context, request: str, steps: list[str], goal: str = "") -> Verdict:
        """Is the request achieved now? `goal` is the plan's own fact condition, if it had one
        (it was false: maybe too strict, maybe right)."""
        text = (f"App: {APP_NAMES.get(ctx.app, ctx.app)}\nThe user's request: {request}\n"
                f"Steps they followed: " + "; ".join(steps)
                + (f"\nThe plan's own fact check for this, `{goal}`, is false now (it may be stricter "
                   f"than needed)." if goal else "")
                + f"\nFacts now: {_facts(ctx)}")
        return self._ask(GOAL_SYSTEM, ctx, text, f"[goal] {request}")

    def _ask(self, system: str, ctx: Context, text: str, log_as: str) -> Verdict:
        cfg = MODELS[self.p.name]
        content = []
        if ctx.image:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                        "data": ctx.image_b64()}})
        content.append({"type": "text", "text": text})
        req = {"model": cfg["model"], "max_tokens": 300, "system": system,
               "messages": [{"role": "user", "content": content}],
               "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}}}
        if cfg.get("thinking"):
            req["thinking"] = cfg["thinking"]
        api = self.p.client.messages
        if cfg.get("fallbacks"):
            req["fallbacks"], req["betas"] = cfg["fallbacks"], ["server-side-fallback-2026-07-01"]
            api = self.p.client.beta.messages
        t0 = time.perf_counter()
        try:
            msg = api.create(**req)
        except self.p.anthropic.APIError as e:
            # can't check: don't send the user back over our own failure
            return Verdict(True, error=repr(e), ms=round((time.perf_counter() - t0) * 1000))
        ms = round((time.perf_counter() - t0) * 1000)
        res = PlanResult(model=cfg["model"], served_by=getattr(msg, "model", None))
        u = msg.usage
        res.usage = {k: getattr(u, k, 0) or 0 for k in ("input_tokens", "output_tokens",
                                                        "cache_read_input_tokens", "cache_creation_input_tokens")}
        from gnomon.brain.planner import _cost
        res.cost = round(_cost(res.served_by or cfg["model"], u), 5)
        ctx_log = Context(app=ctx.app, title=ctx.title, request=log_as)
        self.p._log(res, ctx_log)
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        try:
            d = json.loads(text)
            return Verdict(bool(d["done"]), clean_say(d.get("say", "")) if not d["done"] else "", res.cost, ms)
        except (ValueError, KeyError):
            return Verdict(True, error="bad answer", cost=res.cost, ms=ms)
