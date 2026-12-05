"""The planner call: context in, recipe out, streamed so step 1 can be shown early.

Model settings are chosen for speed (docs/ARCHITECTURE.md, "Model and speed"); which model Gnomon
uses is decided by measurement (lab/compare.py), not assumed.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from gnomon.brain.context import Context
from gnomon.brain.prompt import PLAN_SCHEMA, system_prompt

# name -> request settings. Thinking off where the model allows it (fastest); Opus 5.5 can't
# turn thinking off, so it runs adaptive at low effort.
MODELS: dict[str, dict] = {
    "haiku": {"model": "claude-haiku-5-5", "thinking": {"type": "disabled"}, "effort": "low"},
    "haiku_think": {"model": "claude-haiku-5-5", "thinking": {"type": "adaptive"}, "effort": "low"},
    "sonnet": {"model": "claude-sonnet-5-5", "thinking": {"type": "between_tools"}, "effort": "low",
               "fallbacks": "default"},
    "sonnet_think": {"model": "claude-sonnet-5-5", "thinking": {"type": "adaptive"}, "effort": "low",
                     "fallbacks": "default"},
    "opus": {"model": "claude-opus-5-5", "thinking": None, "effort": "low", "fallbacks": "default"},
    # fast mode: ~2.5x faster output at 2x the price ($8 / $40 per MTok)
    "opus_fast": {"model": "claude-opus-5-5", "thinking": None, "effort": "low", "fallbacks": "default",
                  "speed": "fast"},
}
# $ per million tokens: input, output, cache read, cache write (list prices, 2026-11)
PRICES = {"claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125), "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
          "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0), "claude-opus-4-8": (5.0, 25.0, 0.50, 6.25),
          "claude-sonnet-5": (2.0, 10.0, 0.20, 2.5)}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
LEDGER = Path(os.environ.get("LOCALAPPDATA", ".")) / "Gnomon" / "spend.jsonl"
MAX_TOKENS = 8000


def _load_key() -> None:
    """ANTHROPIC_API_KEY from the environment, else from gnomon/.env (git-ignored), so a key set
    after this editor started works without a restart."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    here = Path(__file__).resolve()
    for env in (here.parents[3] / ".env", here.parents[4] / ".env"):     # gnomon/.env, then the repo root
        if not env.exists():
            continue
        for line in env.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "ANTHROPIC_API_KEY" and v.strip():
                os.environ["ANTHROPIC_API_KEY"] = v.strip().strip('"').strip("'")
                return


def spent() -> float:
    try:
        return sum(json.loads(l)["cost"] for l in LEDGER.read_text(encoding="utf-8").splitlines() if l.strip())
    except (OSError, ValueError, KeyError):
        return 0.0


def _cost(model: str, usage) -> float:
    pin, pout, pread, pwrite = PRICES.get(model, PRICES["claude-opus-5-5"])
    get = lambda n: getattr(usage, n, 0) or 0
    return (get("input_tokens") * pin + get("output_tokens") * pout + get("cache_read_input_tokens") * pread
            + get("cache_creation_input_tokens") * pwrite) / 1e6


def system_blocks(instructions: str, ctx: Context) -> list[dict]:
    """Two cached blocks: the instructions (the same for every app), then the app's fact list,
    pointing notes and recipes (the same for every request in that app). Each cache breakpoint
    caches everything before it, so a second app's requests still reuse the first block."""
    blocks = [{"type": "text", "text": instructions, "cache_control": {"type": "ephemeral"}}]
    catalog = ctx.catalog_text()
    if ctx.catalog or ctx.pointing:
        blocks.append({"type": "text", "text": catalog, "cache_control": {"type": "ephemeral"}})
    return blocks


class StepStream:
    """Pulls complete step objects out of the plan JSON while it streams in."""

    def __init__(self) -> None:
        self.buf, self.i = "", 0
        self.stack: list[str] = []
        self.in_str = self.esc = False
        self.steps_depth: int | None = None
        self.obj_start: int | None = None

    def feed(self, text: str) -> list[tuple[str, Any]]:
        out = []
        self.buf += text
        b = self.buf
        while self.i < len(b):
            c = b[self.i]
            if self.in_str:
                if self.esc:
                    self.esc = False
                elif c == "\\":
                    self.esc = True
                elif c == '"':
                    self.in_str = False
            elif c == '"':
                self.in_str = True
            elif c in "{[":
                if c == "[" and len(self.stack) == 1:
                    m = re.search(r'"(\w+)"\s*:\s*$', b[:self.i])
                    if m and m.group(1) == "steps":
                        self.steps_depth = 2
                        head = b[:m.start()].rstrip().rstrip(",") + "}"
                        try:
                            out.append(("header", json.loads(head)))
                        except ValueError:
                            pass
                self.stack.append(c)
                if c == "{" and self.steps_depth is not None and len(self.stack) == self.steps_depth + 1:
                    self.obj_start = self.i
            elif c in "}]":
                if (c == "}" and self.steps_depth is not None and self.obj_start is not None
                        and len(self.stack) == self.steps_depth + 1):
                    try:
                        out.append(("step", json.loads(b[self.obj_start:self.i + 1])))
                    except ValueError:
                        pass
                    self.obj_start = None
                if c == "]" and self.steps_depth is not None and len(self.stack) == self.steps_depth:
                    self.steps_depth = None
                if self.stack:
                    self.stack.pop()
            self.i += 1
        return out


@dataclass
class PlanResult:
    model: str
    plan: dict | None = None
    raw: str = ""
    stop_reason: str | None = None
    error: str | None = None
    timings_ms: dict[str, float] = field(default_factory=dict)
    usage: dict[str, int] = field(default_factory=dict)
    cost: float = 0.0
    served_by: str | None = None


class BudgetExceeded(RuntimeError):
    pass


class NoKey(RuntimeError):
    pass


class Planner:
    def __init__(self, name: str = "opus_fast", budget: float | None = None):
        _load_key()
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise NoKey("No Anthropic API key. Put a line ANTHROPIC_API_KEY=sk-ant-... in gnomon/.env "
                        "(git-ignored), or set it as a user environment variable and restart the editor.")
        import anthropic
        self.anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.name, self.cfg = name, MODELS[name]
        self.budget = budget
        self.system = system_prompt()

    def _request(self, ctx: Context, repair: tuple[str, list[str]] | None = None) -> dict:
        """repair = (the previous answer's JSON, the problems found in it): one more turn asking
        for the corrected plan (docs/ARCHITECTURE.md, the repair round)."""
        content: list[dict] = []
        if ctx.image:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                        "data": ctx.image_b64()}})
        content.append({"type": "text", "text": ctx.to_text() + f"\n\nRequest: {ctx.request}"})
        req = {"model": self.cfg["model"], "max_tokens": MAX_TOKENS,
               "system": system_blocks(self.system, ctx),
               "messages": [{"role": "user", "content": content}],
               "output_config": {"effort": self.cfg["effort"],
                                 "format": {"type": "json_schema", "schema": PLAN_SCHEMA}}}
        if repair:
            prev, problems = repair
            req["messages"] += [
                {"role": "assistant", "content": prev},
                {"role": "user", "content": "Gnomon's checks found these problems in that plan:\n"
                 + "\n".join(f"- {p}" for p in problems)
                 + "\nAnswer again with the whole corrected plan in the same shape. Keep the steps "
                   "that were fine as they were."}]
        if self.cfg.get("thinking"):
            req["thinking"] = self.cfg["thinking"]
        if self.cfg.get("speed"):
            req["speed"] = self.cfg["speed"]
        if self.cfg.get("fallbacks"):
            req["fallbacks"] = self.cfg["fallbacks"]
            req["betas"] = [FALLBACK_BETA]
        return req

    def plan(self, ctx: Context, on_event: Callable[[str, Any, float], None] | None = None,
             repair: tuple[str, list[str]] | None = None) -> PlanResult:
        """Run one planner call. on_event(kind, data, t_ms) gets "header", "step" (each complete
        step, as soon as it's parsed), "first_text". Fast mode has its own rate limit: if it's
        hit, the call is made again at standard speed."""
        if self.budget is not None and spent() >= self.budget:
            raise BudgetExceeded(f"spent ${spent():.2f} of the ${self.budget:.2f} budget")
        req = self._request(ctx, repair)
        res = self._stream(req, ctx, on_event)
        if res.error == "rate_limited" and req.get("speed"):
            req.pop("speed")
            res = self._stream(req, ctx, on_event)
            res.timings_ms["fell_back_to_standard"] = 1.0
        return res

    def _stream(self, req: dict, ctx: Context, on_event) -> PlanResult:
        res = PlanResult(model=self.cfg["model"])
        api = self.client.beta.messages if "betas" in req else self.client.messages
        parser = StepStream()
        t0 = time.perf_counter()
        ms = lambda: round((time.perf_counter() - t0) * 1000, 1)
        emit = on_event or (lambda *a: None)
        try:
            with api.stream(**req) as stream:
                for ev in stream:
                    if ev.type == "message_start" and "first_event" not in res.timings_ms:
                        res.timings_ms["first_event"] = ms()
                    elif ev.type == "content_block_delta" and getattr(ev.delta, "type", "") == "text_delta":
                        if "first_text" not in res.timings_ms:
                            res.timings_ms["first_text"] = ms()
                            emit("first_text", None, res.timings_ms["first_text"])
                        for kind, obj in parser.feed(ev.delta.text):
                            t = ms()
                            if kind == "step":
                                n = sum(1 for k in res.timings_ms if k.startswith("step"))
                                res.timings_ms[f"step{n + 1}"] = t
                            else:
                                res.timings_ms[kind] = t
                            emit(kind, obj, t)
                final = stream.get_final_message()
        except self.anthropic.RateLimitError:
            res.error = "rate_limited"
            res.timings_ms["total"] = ms()
            return res
        except self.anthropic.APIStatusError as e:
            res.error = f"{e.status_code}: {getattr(e, 'message', e)}"
            res.timings_ms["total"] = ms()
            return res
        except self.anthropic.APIConnectionError as e:
            res.error = f"connection: {e}"
            res.timings_ms["total"] = ms()
            return res
        res.timings_ms["total"] = ms()
        res.stop_reason = final.stop_reason
        res.served_by = getattr(final, "model", None)
        res.raw = "".join(b.text for b in final.content if getattr(b, "type", "") == "text")
        u = final.usage
        res.usage = {k: getattr(u, k, 0) or 0 for k in ("input_tokens", "output_tokens",
                                                        "cache_read_input_tokens", "cache_creation_input_tokens")}
        res.cost = round(_cost(res.served_by or self.cfg["model"], u) * (2 if getattr(u, "speed", None) == "fast" else 1), 5)
        res.timings_ms["speed"] = 1.0 if getattr(u, "speed", None) == "fast" else 0.0
        self._log(res, ctx)
        if final.stop_reason == "refusal":
            res.error = "refusal"
        elif final.stop_reason == "max_tokens":
            res.error = "answer cut off at max_tokens"
        else:
            try:
                res.plan = json.loads(res.raw)
            except ValueError as e:
                res.error = f"bad JSON: {e}"
        return res

    def _log(self, res: PlanResult, ctx: Context) -> None:
        try:
            LEDGER.parent.mkdir(parents=True, exist_ok=True)
            with open(LEDGER, "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.time(), "model": res.served_by or res.model, "cost": res.cost,
                                    "usage": res.usage, "app": ctx.app, "request": ctx.request}) + "\n")
        except OSError:
            pass
