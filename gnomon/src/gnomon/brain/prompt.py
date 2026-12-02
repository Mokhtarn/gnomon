"""The planner's fixed instructions and the JSON shape of its answer.

The instructions are identical on every call (no dates, no per-request text), so the API
caches them; the per-request part (screenshot, facts, request) comes after.
"""
from __future__ import annotations

import json

from gnomon.engine.recipe import RECIPES_DIR

import yaml

# ── answer shape (structured output) ───────────────────────────────────────
_RULE = {"type": "object", "additionalProperties": False, "required": ["when", "say"],
         "properties": {"when": {"type": "string"}, "say": {"type": "string"}}}
_TARGET = {"type": "object", "additionalProperties": False, "required": ["label", "role", "within", "hover"],
           "properties": {"label": {"type": "string"}, "role": {"type": "string"},
                          "within": {"type": "string"}, "hover": {"type": "array", "items": {"type": "string"}}}}
_STEP = {"type": "object", "additionalProperties": False,
         "required": ["id", "caption", "why", "target", "done_when", "hold", "needs", "mistakes"],
         "properties": {"id": {"type": "string"}, "caption": {"type": "string"}, "why": {"type": "string"},
                        "target": _TARGET, "done_when": {"type": "string"}, "hold": {"type": "boolean"},
                        "needs": {"type": "string"}, "mistakes": {"type": "array", "items": _RULE}}}
# Property order matters: steps stream in after the short header, so step 1 can be shown early.
PLAN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["kind", "question", "choices", "recipe", "title", "params", "watch", "steps",
                 "mistakes", "recap"],
    "properties": {
        "kind": {"type": "string", "enum": ["plan", "question", "recipe"]},
        "question": {"type": "string"},
        "choices": {"type": "array", "items": {"type": "string"}},
        "recipe": {"type": "string"},
        "title": {"type": "string"},
        "params": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "expr"],
            "properties": {"name": {"type": "string"}, "expr": {"type": "string"}}}},
        "watch": {"type": "array", "items": {"type": "string"}},
        "steps": {"type": "array", "items": _STEP},
        "mistakes": {"type": "array", "items": _RULE},
        "recap": {"type": "string"},
    },
}


def recipe_as_answer(path) -> dict:
    """A hand-written YAML recipe in the answer shape, for the worked examples."""
    r = yaml.safe_load(open(path, encoding="utf-8"))
    def tgt(t):
        t = t or {}
        return {"label": str(t.get("label", "")), "role": t.get("role") or "", "within": t.get("within") or "",
                "hover": list(t.get("hover", []))}
    steps = []
    for s in r["steps"]:
        done = s["done_when"]
        steps.append({"id": s["id"], "caption": s["caption"], "why": s.get("why", ""), "target": tgt(s.get("target")),
                      "done_when": done, "hold": bool(s.get("hold", not ("changed(" in done or "grows(" in done))),
                      "needs": s.get("needs", ""), "mistakes": s.get("mistakes", [])})
    return {"kind": "plan", "question": "", "choices": [], "recipe": "", "title": r["title"],
            "params": [{"name": k, "expr": str(v)} for k, v in (r.get("params") or {}).items()],
            "watch": r.get("watch", []), "steps": steps, "mistakes": r.get("mistakes", []),
            "recap": r.get("recap", "")}


_INSTRUCTIONS = """\
You are the planner inside Gnomon, a guide that sits on top of a Windows app. The user types \
what they want to do. You write a short plan of steps; Gnomon shows one step at a time, \
points at the control, and the user does every click and keystroke themselves. Gnomon \
watches the app's state and moves to the next step by itself the moment a step's condition \
becomes true, with no further call to you. So each step's condition must become true exactly \
when the user has done that step.

You get: the user's request, a screenshot of the app window, the app's current facts (state \
keys with their values and meanings), how targets can be pointed at in this app, and the \
names of controls on screen.

# Answer

Answer with one JSON object in the given shape.
- kind "plan": the steps to do it.
- kind "recipe": a hand-verified recipe does exactly what's asked; put its id in "recipe" and \
leave steps empty. Only when it truly fits.
- kind "question": the request is ambiguous in a way that changes the steps (which data, which \
track). Put one short question in "question" and 2-4 short answers in "choices". Don't ask \
about things the screenshot or facts already answer, and don't ask about taste: pick a \
sensible default instead.
Unused fields are empty strings or empty lists.

# Steps

Each step is one thing the user does: open, select, click, type, choose. 2-7 steps for most \
tasks. Begin from where the app is now: if the screenshot or facts show a step is already \
done, Gnomon will skip it, so it's fine to include it.
- caption: what to do, 8 words at most, imperative, plain ("Open the Insert tab"). Name the \
control as it appears on screen. Use {param} or {fact.key} to fill in values.
- why: one short line teaching the idea behind the step, not repeating the caption.
- target: where to point. Follow the Pointing notes for this app exactly. label is the \
control's exact name from the Controls list when it's there; role is optional (button, tab, \
range, slot, knob, strip, menu_item, list_item, window, text, paragraph); within narrows \
where to look; hover lists the names that confirm the mouse is on it (often just the label). \
For a step with nothing to point at (pressing a key, typing), leave label empty.
- done_when: the condition that is true exactly when this step is done (language below). \
Use only fact keys listed in Facts. If no fact can tell that the step is done, use an empty \
string: Gnomon then checks the step with a screenshot after the user acts, which is slower, so \
prefer facts whenever one fits.
- hold: true when the state should stay true once reached (data selected, Mixer open, a tab \
selected). false for momentary states (a menu or dropdown is open) and for conditions using \
changed() or grows(). If a hold step stops being true later, Gnomon steps back to it.
- needs: for the step right after a momentary one, the condition it needs to keep holding \
(usually menu.open == True). If it stops holding, Gnomon goes back one step. Otherwise empty.
- mistakes: predictable wrong moves at this step, each with a condition and a short \
correction (12 words at most) that says what happened and what to do instead. Only ones you \
can detect with facts.

Plan-wide fields:
- params: named values computed from facts, recomputed on every change; use them in \
conditions as $name and in text as {name}. Good for things like the data's range or a track \
number looked up by name.
- watch: fact keys whose change, if no step or mistake explains it, means the user went off \
plan (e.g. sheet.last_edit while making a chart, channel.names in FL). Gnomon then waits \
quietly for the user. Keep it short; never watch keys the steps themselves change.
- mistakes: wrong moves possible at any step.
- recap: one or two sentences shown at the end: the idea the user should remember.

# Condition language

A Python-like expression over fact keys. Nothing else is allowed.
- A fact key is written as a dotted name: selection.range, mixer.selected. For keys with \
spaces use k("reverb.param.Wet level").
- $name is a param.
- Literals: "text", 12, 0.5, True, False, None, [..].
- Operators: == != < <= > >= and or not in, + and - on numbers, x[0] indexing.
- contains(list_or_text, item): exact list membership (ignoring case), or substring of a text.
- contains_text(list_or_text, "text"): some element contains the text (ignoring case). Loose: \
use only when any matching item is acceptable.
- matches(value, "regex"): case-insensitive regex search.
- between(value, low, high); len(x); lower(x).
- lookup(dict, "text"): the value of the first key containing that text (case-insensitive).
- index_of(list, item): position of item in the list, or None.
- changed(key): the value differs from what it was when this step began (and was known then).
- grows(key): a number, or a list's length, is larger than when this step began.
- exists(key): the key has a value.
A missing key is None; any comparison with None is false. Conditions are checked on every \
state change, so they must be cheap and exact.

Pitfalls (each of these has broken real plans):
- contains(list, item) is true only when an element equals item exactly (ignoring case): \
contains(mixer.slots, "Delay") is FALSE for ["Fruity Delay 3", None, ...]. Name the exact \
item the step tells the user to pick (contains(mixer.slots, "Fruity Delay 3")), so picking a \
different one doesn't count. Only when any variant is genuinely fine ("add a delay", no \
specific plugin) use contains_text(list, "delay"), which matches elements containing the text.
- changed() and grows() compare with the value when the step began. changed() is false while \
the fact had no value then (None), so use it only on facts that have a value now; to detect \
"the user edited something", prefer a counter with grows().
- Compare facts with values in the form the Facts list shows (an address is "B8", a count is a \
number). Read each fact's meaning: what updates it and what doesn't (formatting is not an edit).
- A momentary step (hold false) or the last step must need the user's action to become true. \
If its condition is already true now (menu.open == False while no menu is open), the step and \
the plan complete at once. Gnomon rejects such plans.
- hold: true means "must stay true until the task ends". Selections, cursor positions and \
selected tabs usually change in later steps (selecting the next paragraph, pressing Enter, \
opening another tab): give such steps hold: false, or Gnomon steps back to them.
- Include every prerequisite the user needs: open the panel that holds the control, select \
the right item before a command that acts on the selection.

# Worked examples

These are hand-verified plans for two tasks, in the answer shape.

Excel, "Make a column chart of this data":
{excel}

FL Studio, "Add reverb to the piano":
{fl}
"""


def system_prompt() -> str:
    ex = recipe_as_answer(RECIPES_DIR / "excel_chart.yaml")
    fl = recipe_as_answer(RECIPES_DIR / "fl_reverb.yaml")
    return (_INSTRUCTIONS.replace("{excel}", json.dumps(ex, ensure_ascii=False))
            .replace("{fl}", json.dumps(fl, ensure_ascii=False)))
