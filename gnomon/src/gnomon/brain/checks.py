"""Local checks on a plan from the model, before anything is shown (docs/ARCHITECTURE.md, step 4).

Turns the model's answer into an engine Recipe and lists what's wrong with it:
  error    the plan can't run as written (a condition doesn't compile, an unknown fact,
           a target in an area Gnomon can't show). Goes back to the model in a repair round.
  warning  probably fine but unverified (a ribbon button not on screen yet).
  info     a step will be checked with a screenshot, not facts (empty or non-exact done_when).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from gnomon.brain.context import Context, _clean
from gnomon.core.reads import MAX_READS, ReadError, parse as parse_read
from gnomon.engine.conditions import Condition, ConditionError, Context as CondContext
from gnomon.engine.recipe import Recipe, parse

A1 = re.compile(r"^\$?[A-Z]{1,3}\$?\d+(:\$?[A-Z]{1,3}\$?\d+)?$", re.IGNORECASE)
FL_WITHIN = re.compile(r"^(toolbar|mixer|mixer\.strips|mixer\.slots|menu|plugin:.+|channel_rack|piano_roll|playlist|browser)$")
UIA_WITHIN = {"", "ribbon", "menu"}
PLACEHOLDER = re.compile(r"\{([A-Za-z_][\w.]*)\}")


@dataclass
class Issue:
    level: str          # error | warning | info
    where: str          # "step 2", "params", "plan"
    what: str


@dataclass
class Checked:
    recipe: Recipe | None
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    def summary(self) -> str:
        return "; ".join(f"{i.level} {i.where}: {i.what}" for i in self.issues) or "clean"


def _known(key: str, ctx: Context, reads: dict | None = None) -> tuple[bool, bool]:
    """(known, exact) for a fact key, including families like reverb.param.<name> and the
    plan's own read.<name> facts. hover.* is not usable in conditions (it changes on every
    mouse move)."""
    if key.startswith("hover."):
        return False, False
    if key.startswith("read."):
        return (key[5:] in (reads or {})), True
    for spec in ctx.catalog:
        k = spec["key"]
        if k == key or ("<" in k and key.startswith(k.split("<")[0])):
            return True, spec.get("exact", True)
    if key in ctx.facts:
        return True, True
    return False, False


def check(plan: dict, ctx: Context, recipe_id: str = "model_plan") -> Checked:
    issues: list[Issue] = []
    add = lambda lvl, where, what: issues.append(Issue(lvl, where, what))
    kind = plan.get("kind")
    if kind == "question":
        if not plan.get("question") or len(plan.get("choices") or []) < 2:
            add("error", "plan", "a question needs the question and at least two choices")
        return Checked(None, issues)
    if kind == "recipe":
        ids = {r["id"] for r in ctx.recipes}
        if plan.get("recipe") not in ids:
            add("error", "plan", f"no recipe called {plan.get('recipe')!r}")
        return Checked(None, issues)
    if not plan.get("steps"):
        add("error", "plan", "no steps")
        return Checked(None, issues)

    # the plan's declared reads (decision 79): validated like conditions, before anything uses them
    reads: dict[str, str] = {}
    for r in plan.get("reads") or []:
        try:
            rd = parse_read(ctx.app, r.get("name", ""), r.get("path", ""))
        except ReadError as e:
            add("error", "reads", f"{r.get('name')!r}: {e}")
            continue
        reads[rd.name] = rd.path
    if len(reads) > MAX_READS:
        add("error", "reads", f"at most {MAX_READS} reads")
        reads = dict(list(reads.items())[:MAX_READS])

    params = {}
    for p in plan.get("params") or []:
        try:
            c = Condition(p["expr"])
        except ConditionError as e:
            add("error", "params", f"{p['name']}: {e}")
            continue
        for k in c.keys:
            if not _known(k, ctx, reads)[0]:
                add("error", "params", f"{p['name']} uses unknown fact {k!r}")
        params[p["name"]] = p["expr"]

    def cond_issues(src: str, where: str) -> tuple[bool, bool]:
        """(compiles, every key known and exact)"""
        try:
            c = Condition(src)
        except ConditionError as e:
            add("error", where, str(e))
            return False, False
        ok, exact = True, True
        for k in c.keys:
            known, ex = _known(k, ctx, reads)
            if not known:
                add("error", where, f"unknown fact {k!r}")
                ok = False
            exact &= ex
        for name in c.params:
            if name not in params:
                add("error", where, f"unknown param ${name}")
                ok = False
        return ok, ok and exact

    names = {_clean(n).lower() for n, _ in ctx.controls}
    raw_steps = list(plan["steps"])
    look_at = next((i for i, s in enumerate(raw_steps) if s.get("look")), None)
    if look_at is not None and look_at < len(raw_steps) - 1:
        # the planner writes the rest after seeing the look step's result
        add("info", f"step {look_at + 1}", f"look step: the {len(raw_steps) - look_at - 1} step(s) after it dropped")
        raw_steps = raw_steps[:look_at + 1]
    steps = []
    for i, s in enumerate(raw_steps, start=1):
        where = f"step {i}"
        done = (s.get("done_when") or "").strip()
        check_mode = "local"
        explore = bool(s.get("explore"))
        options, track = [], ""
        if explore:
            # a choice of taste: only the user's "Use this one" finishes it (decision 106)
            done, check_mode = "", "explore"
            options = [str(o).strip()[:60] for o in (s.get("options") or []) if str(o).strip()][:6]
            track = (s.get("track") or "").strip()
            if track and not _known(track, ctx, reads)[0]:
                add("warning", where, f"track {track!r} isn't a known fact: dropped")
                track = ""
            missing = [o for o in options if not _installed(o, ctx)]
            if missing:
                add("warning", where, f"options not in the installed content or on screen: {missing}")
            # say where each one is: a preset's pack or folder, or that it is a pack (live 12-05:
            # "Mobile Synth Pluck, Above Sky" mixed a pack and a preset, and the user found neither)
            options = [_with_place(o, ctx) for o in options]
        elif not done:
            check_mode = "model"
            add("info", where, "no fact shows it's done: screenshot check")
        else:
            ok, exact = cond_issues(done, where)
            if not ok:
                done, check_mode = "", "model"
            elif not exact:
                check_mode = "model"
                add("info", where, "uses facts that aren't well-defined: screenshot check")
        if s.get("needs"):
            if not cond_issues(s["needs"], where + " needs")[0]:
                s["needs"] = ""
        good_mistakes = []
        for m in s.get("mistakes") or []:
            if cond_issues(m["when"], where + " mistake")[0]:
                good_mistakes.append(m)
        for text in (s.get("caption", ""), s.get("why", "")):
            for name in PLACEHOLDER.findall(text):
                if name not in params and not _known(name, ctx, reads)[0]:
                    add("error", where, f"caption uses unknown {{{name}}}")
        if len((s.get("caption") or "").split()) > 10:
            add("warning", where, "caption longer than 8 words")
        t = s.get("target") or {}
        label, within, role = t.get("label", ""), t.get("within", ""), t.get("role", "")
        if label:
            _check_target(ctx, label, role, within, names, params, where, add)
        # no label, but a place: the area itself is outlined ("draw in the Piano Roll", "pick one in
        # the open gallery"). Live 12-05: these targets were dropped, so nothing showed at all
        area = not label and _area_within(ctx, within)
        steps.append({"id": s.get("id") or f"step{i}", "caption": s.get("caption", ""), "why": s.get("why", ""),
                      "target": ({"label": label, "role": role or None, "within": within or None,
                                  "hover": t.get("hover") or [], "describe": ""} if label else
                                 {"label": "", "role": "area", "within": within, "hover": [], "describe": ""}
                                 if area else None),
                      "done_when": done or "False", "hold": bool(s.get("hold", True)) and check_mode == "local",
                      "needs": s.get("needs") or None, "mistakes": good_mistakes, "check": check_mode,
                      "look": bool(s.get("look")) and not explore, "explore": explore,
                      "options": options, "track": track})

    # the goal: proved by facts when it can be, else by a screenshot check after the last step
    goal = (plan.get("goal_when") or "").strip()
    goal_check = "model"
    if steps and steps[-1]["look"]:
        goal, goal_check = "", "none"              # the plan continues after the look
    elif goal:
        ok, exact = cond_issues(goal, "goal_when")
        if not ok:
            goal = ""
        elif not exact:
            goal_check = "model"
            add("info", "goal_when", "uses facts that aren't well-defined: screenshot check")
        else:
            goal_check = "local"
    else:
        add("info", "goal_when", "empty: the result is checked with a screenshot")

    watch = []
    for k in plan.get("watch") or []:
        if _known(k, ctx, reads)[0]:
            watch.append(k)
        else:
            add("warning", "watch", f"unknown fact {k!r} dropped")
    mistakes = [m for m in plan.get("mistakes") or [] if cond_issues(m["when"], "plan mistake")[0]]

    _already_true(steps, params, ctx, add)
    if goal_check == "local" and _true_now(goal, params, ctx):
        add("error", "goal_when", "is already true before the user acts, so it can't show the request was "
            "achieved; use a condition only the finished task makes true (the new content, or grows())")
    try:
        recipe = parse({"id": recipe_id, "app": ctx.app, "title": plan.get("title") or ctx.request,
                        "params": params, "watch": watch, "mistakes": mistakes, "steps": steps,
                        "recap": plan.get("recap", ""), "goal_when": goal if goal_check == "local" else "",
                        "goal_check": goal_check, "reads": reads}, "model plan")
    except ValueError as e:
        add("error", "plan", str(e))
        recipe = None
    return Checked(recipe, issues)


def _installed(name: str, ctx: Context) -> bool:
    """An explore option names something the app has: in the installed content (summary or this
    request's matches), on screen, or in the facts (a channel's name). Lenient, a warning only;
    apps with no content list aren't checked."""
    if not (ctx.content or ctx.knowledge):
        return True
    n = name.strip().lower()
    hay = "\n".join(ctx.content + ctx.knowledge).lower()
    if n in hay or n in {_clean(c).lower() for c, _ in ctx.controls}:
        return True
    return n in str(ctx.facts).lower()


def _place(name: str, ctx: Context) -> str:
    """Where an installed item is, from the content lines the planner was given: a FLEX preset's
    pack ('FLEX preset, pack "X" ...: a, b' -> 'X'), a plugin preset's label ('Sytrus preset, Pad'),
    or "pack" for a pack's own name ('... General Midi Library (222 presets) ...'). "" if unknown."""
    n = name.strip().lower()
    for line in ctx.knowledge:
        head, sep, names = line.lstrip("- ").partition("): ")
        if not sep:
            head, sep, names = line.lstrip("- ").partition(": ")
        if n in {x.strip().lower() for x in names.split(",")}:
            label = head.split(" (")[0]
            q = re.search(r'"([^"]+)"', label)
            return q.group(1) if q else label
    for line in ctx.content + ctx.knowledge:
        if re.search(re.escape(n) + r" \(\d+ presets\)", line.lower()):
            return "pack"
    return ""


def _with_place(option: str, ctx: Context) -> str:
    """"Above Sky" -> "Above Sky (Olbaid Compendium)": the card says where to look."""
    if option.endswith(")"):
        return option                                      # the plan already said where
    place = _place(option, ctx)
    return f"{option} ({place})" if place and place.lower() != option.lower() else option


def _already_true(steps: list[dict], params: dict, ctx: Context, add) -> None:
    """A step whose condition is already true before the user does anything completes at once.
    Fine for a lasting state that's already reached (Gnomon skips it), but a momentary step
    (or the last step) that's already true means the plan can finish without the user acting:
    e.g. a final `menu.open == False` while no menu is open (found by the Codex evaluation)."""
    facts = dict(ctx.facts)
    try:
        values = {k: Condition(v).value(CondContext(facts, {}, {})) for k, v in params.items()}
    except ConditionError:
        return
    cctx = CondContext(facts, dict(facts), values)
    for i, s in enumerate(steps, start=1):
        if s["check"] != "local":
            continue
        try:
            now_true = Condition(s["done_when"])(cctx)
        except ConditionError:
            continue
        if not now_true:
            continue
        if not s["hold"] or i == len(steps):
            add("error", f"step {i}", "condition is already true before the user acts, so the step "
                "(and the plan) would complete at once; use a condition the user's action makes true")
        else:
            add("info", f"step {i}", "already done now: Gnomon will skip it")


def _true_now(src: str, params: dict, ctx: Context) -> bool:
    """The condition is true on the facts now, with the baseline taken now (as at plan start)."""
    facts = dict(ctx.facts)
    try:
        values = {k: Condition(v).value(CondContext(facts, {}, {})) for k, v in params.items()}
        return bool(Condition(src)(CondContext(facts, dict(facts), values)))
    except ConditionError:
        return False


def _area_within(ctx: Context, within: str) -> bool:
    """A place that can be outlined with no control named: an FL panel, or an open menu or gallery."""
    within = (within or "").strip()
    if not within:
        return False
    return bool(FL_WITHIN.match(within)) if ctx.app == "fl" else within == "menu"


def _check_target(ctx, label, role, within, names, params, where, add) -> None:
    if PLACEHOLDER.search(label):
        return                                         # filled in from a param at run time
    if ctx.app == "fl":
        if not FL_WITHIN.match(within or ""):
            add("error", where, f"FL target needs a panel in `within`, got {within!r}")
        return
    if role == "range":
        if ctx.app != "excel" or not A1.match(label):
            add("error", where, f"range target {label!r} isn't an A1-style address")
        return
    if role in ("text", "paragraph") and ctx.app == "word":
        return
    if within not in UIA_WITHIN:
        add("error", where, f"unknown within {within!r}")
        return
    if label.lower() not in names:
        # often fine: it's in a tab, menu or dialog that an earlier step opens
        add("warning", where, f"no control named {label!r} on screen now")
