"""The background screenshot check for steps no fact can confirm (MILESTONE2.md, step 4).

Gnomon moves on as soon as the user has acted and paused (the engine's SETTLE_S); this check
runs meanwhile on a fresh screenshot. If it says the step isn't done, the engine steps back
gently with the one-line hint. A wrong "not done" sends the user back for nothing, so the
check runs on Sonnet (careful, cheap enough) rather than the fastest model.
"""
from __future__ import annotations

import json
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
        cfg = MODELS[self.p.name]
        content = []
        if ctx.image:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                        "data": ctx.image_b64()}})
        facts = json.dumps({k: v for k, v in ctx.facts.items() if not k.startswith("hover.")},
                           ensure_ascii=False, default=str)[:3000]
        content.append({"type": "text", "text": f"App: {APP_NAMES.get(ctx.app, ctx.app)}\n"
                        f"The user's task: {request}\nThe step to check: {caption}"
                        + (f" ({why})" if why else "") + f"\nFacts now: {facts}"})
        req = {"model": cfg["model"], "max_tokens": 300, "system": SYSTEM,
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
        ctx_log = Context(app=ctx.app, title=ctx.title, request=f"[check] {caption}")
        self.p._log(res, ctx_log)
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        try:
            d = json.loads(text)
            return Verdict(bool(d["done"]), d.get("say", "") if not d["done"] else "", res.cost, ms)
        except (ValueError, KeyError):
            return Verdict(True, error="bad answer", cost=res.cost, ms=ms)
