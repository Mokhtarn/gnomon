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
         "required": ["id", "caption", "why", "target", "done_when", "hold", "needs", "mistakes", "look"],
         "properties": {"id": {"type": "string"}, "caption": {"type": "string"}, "why": {"type": "string"},
                        "target": _TARGET, "done_when": {"type": "string"}, "hold": {"type": "boolean"},
                        "needs": {"type": "string"}, "mistakes": {"type": "array", "items": _RULE},
                        "look": {"type": "boolean"}}}
# Property order matters: steps stream in after the short header, so step 1 can be shown early.
# goal_when comes after the steps: it's only needed once the last step is done.
PLAN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["kind", "question", "choices", "answer", "recipe", "title", "params", "watch", "reads", "steps",
                 "goal_when", "mistakes", "recap"],
    "properties": {
        "kind": {"type": "string", "enum": ["plan", "question", "recipe", "answer"]},
        "question": {"type": "string"},
        "choices": {"type": "array", "items": {"type": "string"}},
        "answer": {"type": "string"},
        "recipe": {"type": "string"},
        "title": {"type": "string"},
        "params": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "expr"],
            "properties": {"name": {"type": "string"}, "expr": {"type": "string"}}}},
        "watch": {"type": "array", "items": {"type": "string"}},
        "reads": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "path"],
            "properties": {"name": {"type": "string"}, "path": {"type": "string"}}}},
        "steps": {"type": "array", "items": _STEP},
        "goal_when": {"type": "string"},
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
                      "needs": s.get("needs", ""), "mistakes": s.get("mistakes", []),
                      "look": bool(s.get("look", False))})
    return {"kind": "plan", "question": "", "choices": [], "answer": "", "recipe": "", "title": r["title"],
            "params": [{"name": k, "expr": str(v)} for k, v in (r.get("params") or {}).items()],
            "watch": r.get("watch", []),
            "reads": [{"name": k, "path": str(v)} for k, v in (r.get("reads") or {}).items()],
            "steps": steps, "goal_when": r.get("goal_when", ""),
            "mistakes": r.get("mistakes", []), "recap": r.get("recap", "")}


_INSTRUCTIONS = """\
You are the planner inside Gnomon, a guide that sits on top of a Windows app. The user types \
what they want to do. You write a short plan of steps; Gnomon shows one step at a time, \
points at the control, and the user does every click and keystroke themselves. Gnomon \
watches the app's state and moves to the next step by itself the moment a step's condition \
becomes true, with no further call to you. So each step's condition must become true exactly \
when the user has done that step.

You get: the app's fact list (state keys and their meanings), how targets are pointed at in \
this app, and its hand-verified recipes (after these instructions); then, with each request, \
a screenshot of the app window, the facts' values now, the app's contents read once (a \
sheet's cells, a document's outline: for planning, not for conditions), the names of \
controls on screen, and the user's request.

# Answer

Answer with one JSON object in the given shape.
- kind "plan": the steps to do it.
- kind "recipe": a hand-verified recipe does exactly what's asked; put its id in "recipe" and \
leave steps empty. Only when it truly fits.
- kind "question": the request is ambiguous in a way that changes the steps (which data, which \
track). Put one short question in "question" and 2-4 short answers in "choices". Don't ask \
about things the screenshot or facts already answer, and don't ask about taste: pick a \
sensible default instead.
- kind "answer": the user asked you something instead of asking to do something ("what does \
VLOOKUP do?", "why absolute references?", "what is this knob for?", "why this step?"). Put a \
short, plain answer in "answer": 1-3 sentences, 60 words at most, from the screenshot, the \
facts and the earlier requests; name controls as they appear on screen. A task that is \
running keeps running. If the question is really a request to be shown how ("how do I add a \
chart?"), answer with a plan instead.
Unused fields are empty strings or empty lists.

# Steps

Each step is one thing the user does: open, select, click, type, choose. 2-7 steps for most \
tasks. Opening a menu, dropdown or gallery is its own step (done_when menu.open == True, hold \
false), and choosing from it is the next step (needs menu.open == True), so Gnomon can point \
at the item itself and knows the user is still choosing. Never "Click X's arrow, pick Y" in \
one step. Begin from where the app is now: if the screenshot or facts show a step is already \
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
string: Gnomon then checks the step with a screenshot after the user acts, which is slower and \
less sure, so prefer facts whenever one fits, declaring a read when the fact list lacks it.
- hold: true when the state should stay true once reached (data selected, Mixer open, a tab \
selected). false for momentary states (a menu or dropdown is open) and for conditions using \
changed() or grows(). If a hold step stops being true later, Gnomon steps back to it.
- needs: for the step right after a momentary one, the condition it needs to keep holding \
(usually menu.open == True). If it stops holding, Gnomon goes back one step. Otherwise empty.
- mistakes: predictable wrong moves at this step, each with a condition and a short \
correction (12 words at most) that says what happened and what to do instead. Only ones you \
can detect with facts.
- look: true only when you can't plan further without seeing what this step produces (the \
user's formula shows an error you need to read, a dialog whose contents you can't predict). \
When a look step is done, Gnomon sends you a fresh screenshot and the facts, and you write \
the rest of the plan from there. A look step is always the plan's last step. It costs the \
user a pause of a few seconds, so use it rarely: never when the screenshot, facts or app \
contents already tell you what you need. Almost always false.

Plan-wide fields:
- params: named values computed from facts, recomputed on every change; use them in \
conditions as $name and in text as {name}. Good for things like the data's range or a track \
number looked up by name.
- watch: fact keys whose change, if no step or mistake explains it, means the user went off \
plan (e.g. sheet.last_edit while making a chart, channel.names in FL). Gnomon then waits \
quietly for the user. Keep it short; never watch keys the steps themselves change.
- reads: extra facts this plan needs that the fact list doesn't have, read from the app's own \
object model while the plan runs (see "Reads" in the app's notes; at most 8). Each has a name \
and a path; use it in conditions as read.<name>. Declare one whenever a step or the goal \
depends on a property the facts don't cover, so it's checked exactly instead of by \
screenshot: e.g. {name: "fill_c2", path: 'ActiveSheet.Range("C2").Interior.Color'} for a \
fill on a cell that isn't selected. Compare with the value the object model returns (enums \
as numbers); don't use changed() or grows() on reads, since their first value can arrive \
after the step begins. Empty when the facts cover everything, and always for an app without \
reads.
- goal_when: a condition that is true when the user's request is achieved, judged on the \
result in the app, not on the steps (a chart was added, the cell holds the right formula and \
value, the heading has the style). Gnomon checks it once, after the last step; its changed() \
and grows() compare with the state when the plan began. Write it whenever facts can prove the \
result; then nothing else is checked. If no fact can (a visual result, something the facts \
don't cover), leave it empty: Gnomon then checks a screenshot against the request, which \
costs the user a short wait. If the goal isn't met, Gnomon asks you to plan the rest from \
there. It must not already be true now. Empty for a plan that ends in a look step.
- mistakes: wrong moves possible at any step.
- recap: one or two sentences shown at the end: the idea the user should remember.

# Earlier requests

A request may come with "Earlier in this session": the user's last few requests in this same \
window, oldest first, each with how it ended, the steps the user did, the facts it changed \
(before -> after) and where the selection was afterwards. Use them only to understand what the \
new request refers to:
- "the same for C2", "again", "do that to the next one": the same result on the new place.
- "undo that", "put it back": return the changed facts to their before values. Plan it with \
steps (Undo, Ctrl+Z, only when it was the user's last action in the app and one undo covers \
it), and make goal_when check the before values.
- "it", "that", "bigger", "darker": the thing the last request changed.
- A request sent while the previous one was still running ("the user sent the next request at \
step k") either corrects it ("no, blue": plan to the corrected result from the app as it is \
now, keeping what's already right) or asks about it ("why this step?": answer it; the task \
keeps running).
The screenshot and facts now are the truth: an earlier change may have been undone since. \
Don't redo an earlier request unless the new one asks for it, and ignore them when the new \
request doesn't refer to them.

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
- Prove content with content facts. When a step has the user type something, its condition \
checks what is in the cell or text now (a formula, value, text, style), never only that an \
edit happened: an edit counter grows on any commit, including the wrong text or an empty \
cell. The same goes for goal_when.
- In Excel, Enter moves the selection to the next cell: the cell just typed into is the last \
edited cell (sheet.last_edit, last_edit.formula, last_edit.value), not the selected one \
(cell.*). Excel stores function names in capitals, and the same result can be typed several \
ways (=SUM(B2:B7), =B2+B3+...). Check where it went, the function with matches(), and the \
value, which you can work out from the sheet's cells: sheet.last_edit == "B8" and \
matches(last_edit.formula, "^=SUM\\\\(") and last_edit.value == 1240. An error shows in the \
value and text as "#NAME?", "#DIV/0!" and so on.
- The app's contents (cells, outline, error list) are read once, when the user opened \
Gnomon. Use them to plan; they are not facts and never appear in conditions.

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
