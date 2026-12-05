"""Side questions, version 2 (decisions 99-100, docs/ARCHITECTURE.md): a question asked in the popup
is answered by Sonnet, as plain text streamed into the popup.

Why a call of its own: the popup is an explicit "this is a question", so nothing has to decide
plan or answer. That lets a cheaper model answer, in plain text (simple to stream), without
growing the plan's prompt. What makes it better than screenshot-and-chat is that the context
costs the user nothing: Gnomon sends the screenshot, the live facts, the plan you're following
and what you did earlier, so "why couldn't I do that?" needs no backstory.

The answer may end with two optional lines, never shown to the user:
  SHOW: <control name>      -> the popup's "Show me" rings that control (normal pointing ladder)
  GUIDE: <a request>        -> "Guide me" sends it to the planner, as if typed in the bar
MarkerFilter holds back a line only while it could still turn out to be one of those, so the
text streams without the markers ever flashing on screen.

A side question never touches the engine: it can't break a running task.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Callable

from gnomon.brain.context import Context
from gnomon.brain.planner import MODELS, BudgetExceeded, Planner, _cost, spent, system_blocks

ASK_MODEL = "sonnet"                 # thinking off, low effort, server fallbacks (as the screenshot checks)
MAX_TOKENS = 600
MAX_THREAD = 4                       # earlier popup Q&As sent with a question
SHORT_WORDS, LONG_WORDS = 60, 200    # default answer, and "Tell me more"
MARKERS = ("SHOW:", "GUIDE:")

SYSTEM = f"""You are Gnomon, a guide that sits on top of a Windows app. The user is working in that app; \
Gnomon points at controls and the user does every action. Right now the user has asked a side \
question in Gnomon's question popup: they want an explanation, not to be walked through steps.

You get: a screenshot of the app now, Gnomon's live facts about it, the plan Gnomon is guiding \
them through (if any) with the step they are on, what they did earlier in this session, and \
their earlier questions in the popup. Use all of it: the user should never have to explain \
where they are or what they just did. "That", "this" and "it" usually mean the current step, \
the control on the current step, or their last action.

How to answer:
- Answer the question asked, about this app and this situation, in plain words. Define a term \
the first time you use one. Teach the reason, not only the fact: why it works that way, or why \
the plan chose this route over the one they suggest.
- Keep it to 1-3 sentences and never more than {SHORT_WORDS} words, unless told the user asked for \
more: the popup is small and they are in the middle of their work. They can ask for more.
- Plain text only: no markdown, no headings, no bullet lists, no code fences.
- When you name a preset, sample or plugin, use one from the installed content you were given \
or one on screen: never make up a name. If none fits, say what kind to look for.
- If you can't tell from what you were given, say so briefly and say what would tell you.
- A screenshot normally comes with each question; the user can turn that off (the Screen \
setting in the popup). Without one, answer from the facts, the plan and the controls list; if \
the answer really depends on seeing the screen, say so in one short sentence and suggest turning \
Screen on.
- Never claim to have done anything in the app: you can't click or type.

After the answer you may add, each on its own line and only when it would really help:
SHOW: <the exact name of one control visible on screen now that the answer is about>
GUIDE: <a short request Gnomon could guide them through, if the question really asks how to do something. Keep every part of what they asked for, in their words where you can: never narrow it, and never turn a word about the work itself (a melody "on top", a "background" color) into a place on screen>
Write nothing after these lines."""


def with_asked(request: str, asked: str) -> str:
    """A popup suggestion with the question it came from: the planner and the end check read the
    user's own words, so the suggestion's wording can't change what they meant."""
    asked = " ".join((asked or "").split())
    if not asked or asked.lower() == " ".join(request.split()).lower():
        return request
    return (f"{request} (from the question popup; the user's own words: \"{asked}\". "
            f"Where the two differ, the user's words decide what they meant)")


@dataclass
class Turn:
    """One question and its answer in the popup's thread."""
    q: str
    a: str = ""
    show: str = ""
    guide: str = ""
    more: bool = False               # this was a "Tell me more"
    done: bool = False
    error: str = ""
    note: str = ""                   # e.g. Show me couldn't find the control
    shot: bool = False               # a screenshot went with it (the popup's Screen setting)


@dataclass
class Answer:
    text: str = ""
    show: str = ""
    guide: str = ""
    cost: float = 0.0
    usage: dict[str, int] = field(default_factory=dict)
    timings_ms: dict[str, float] = field(default_factory=dict)
    error: str | None = None
    cancelled: bool = False


class MarkerFilter:
    """Streams text through, holding back only a line that may still become a SHOW:/GUIDE: line.
    feed() returns the text that can be shown now; close() the rest, plus the markers found."""

    def __init__(self) -> None:
        self.line = ""                       # the current line, not yet shown (only while it may be a marker)
        self.shown_line = False              # part of the current line was shown already: not a marker
        self.markers: dict[str, str] = {}

    def _maybe_marker(self, s: str) -> bool:
        t = s.lstrip()
        return any(m.startswith(t) or t.startswith(m) for m in MARKERS) if t else True

    def feed(self, chunk: str) -> str:
        out = []
        for ch in chunk:
            if ch == "\n":
                if not self.shown_line and self._is_marker(self.line):
                    pass
                else:
                    out.append(self.line + "\n")
                self.line, self.shown_line = "", False
                continue
            if self.shown_line:
                out.append(ch)
                continue
            self.line += ch
            if not self._maybe_marker(self.line):
                out.append(self.line)
                self.line, self.shown_line = "", True
        return "".join(out)

    def _is_marker(self, s: str) -> bool:
        t = s.strip()
        for m in MARKERS:
            if t.startswith(m):
                val = t[len(m):].strip()
                if val:
                    self.markers[m[:-1].lower()] = val
                return True
        return False

    def close(self) -> str:
        rest = ""
        if self.line and not (not self.shown_line and self._is_marker(self.line)):
            rest = self.line
        self.line = ""
        return rest


def plan_text(plan: dict | None) -> str:
    """The plan the user is following, for the question. plan = {request, steps: [(caption, why)],
    at: index of the current step, state: step | checking | done}."""
    if not plan or not plan.get("steps"):
        return "No plan is running now."
    lines = [f"The plan Gnomon is guiding them through, for their request {plan.get('request', '')!r}:"]
    at = plan.get("at", -1)
    for i, (cap, why) in enumerate(plan["steps"]):
        mark = "  <- they are on this step now" if i == at and plan.get("state") == "step" else (
            "  (done)" if i < at or plan.get("state") == "done" else "")
        lines.append(f"{i + 1}. {cap}" + (f" (why: {why})" if why else "") + mark)
    if plan.get("state") == "done":
        lines.append("They finished it.")
    ex = plan.get("explore")
    if ex:
        lines.append("This step is a choice of taste: they try things and keep the one they like. "
                     f"Suggested on the card: {', '.join(ex.get('options') or []) or 'none'}"
                     + (f"; picked now: {ex['now']}" if ex.get("now") else "") + ".")
    return "\n".join(lines)


def question_text(ctx: Context, question: str, plan: dict | None, thread: list[Turn], more: bool) -> str:
    """The per-question part: values only (the instructions and the fact list are cached)."""
    parts = [ctx.to_text(), "", plan_text(plan)]
    done = [t for t in thread if t.done and t.a][-MAX_THREAD:]
    if done:
        parts += ["", "Earlier questions in the popup (oldest first):"]
        parts += [f"Q: {t.q}\nA: {t.a}" for t in done]
    if not ctx.image:
        parts += ["", "No screenshot with this question (the user turned Screen off): the facts above "
                      "are current."]
    parts += ["", f"Their question: {question}"]
    if more:
        parts.append(f"They asked for more on this: answer in more depth, up to {LONG_WORDS} words, "
                     "still plain text.")
    return "\n".join(parts)


class Asker:
    def __init__(self, budget: float | None = None, name: str = ASK_MODEL):
        self.p = Planner(name, budget=budget)          # same client, ledger and budget rules
        self.cfg = MODELS[name]

    def request(self, ctx: Context, question: str, plan: dict | None, thread: list[Turn], more: bool) -> dict:
        content = []
        if ctx.image:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                        "data": ctx.image_b64()}})
        content.append({"type": "text", "text": question_text(ctx, question, plan, thread, more)})
        req = {"model": self.cfg["model"], "max_tokens": MAX_TOKENS,
               "system": system_blocks(SYSTEM, ctx),           # cached: Sonnet's own cache, 5 min
               "messages": [{"role": "user", "content": content}],
               "output_config": {"effort": self.cfg["effort"]}}
        if self.cfg.get("thinking"):
            req["thinking"] = self.cfg["thinking"]
        if self.cfg.get("fallbacks"):
            req["fallbacks"], req["betas"] = self.cfg["fallbacks"], ["server-side-fallback-2026-07-01"]
        return req

    def ask(self, ctx: Context, question: str, plan: dict | None = None, thread: list[Turn] | None = None,
            more: bool = False, on_text: Callable[[str], None] | None = None,
            cancelled: Callable[[], bool] = lambda: False) -> Answer:
        """Stream the answer: on_text gets each piece that can be shown. Stops early (and logs
        what was used) once cancelled() is true."""
        if self.p.budget is not None and spent() >= self.p.budget:
            raise BudgetExceeded(f"spent ${spent():.2f} of the ${self.p.budget:.2f} budget")
        req = self.request(ctx, question, plan, thread or [], more)
        ans = Answer()
        flt = MarkerFilter()
        emit = on_text or (lambda s: None)
        api = self.p.client.beta.messages if "betas" in req else self.p.client.messages
        t0 = time.perf_counter()
        ms = lambda: round((time.perf_counter() - t0) * 1000, 1)
        final = None
        try:
            with api.stream(**req) as stream:
                for ev in stream:
                    if cancelled():
                        ans.cancelled = True
                        break
                    if ev.type == "content_block_delta" and getattr(ev.delta, "type", "") == "text_delta":
                        if "first_text" not in ans.timings_ms:
                            ans.timings_ms["first_text"] = ms()
                        piece = flt.feed(ev.delta.text)
                        if piece:
                            if "first_shown" not in ans.timings_ms:
                                ans.timings_ms["first_shown"] = ms()
                            ans.text += piece
                            emit(piece)
                if not ans.cancelled:
                    final = stream.get_final_message()
        except self.p.anthropic.APIError as e:
            ans.error = f"{type(e).__name__}: {getattr(e, 'message', e)}"
        ans.timings_ms["total"] = ms()
        if final is not None:
            rest = flt.close()
            if rest:
                ans.text += rest
                emit(rest)
            u = final.usage
            ans.usage = {k: getattr(u, k, 0) or 0 for k in ("input_tokens", "output_tokens",
                                                            "cache_read_input_tokens", "cache_creation_input_tokens")}
            ans.cost = round(_cost(getattr(final, "model", None) or self.cfg["model"], u), 5)
            from gnomon.brain.planner import PlanResult
            res = PlanResult(model=self.cfg["model"], served_by=getattr(final, "model", None),
                             usage=ans.usage, cost=ans.cost)
            self.p._log(res, Context(app=ctx.app, title=ctx.title, request=f"[question] {question}"))
        ans.text = clean(ans.text)
        ans.show, ans.guide = flt.markers.get("show", ""), flt.markers.get("guide", "")
        return ans


def clean(text: str) -> str:
    """Trim, and strip markdown the model may add anyway (bold, list dashes at line starts)."""
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", text.strip())
    t = re.sub(r"(?m)^\s*[-*]\s+", "", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()
