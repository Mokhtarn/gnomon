"""Recipes: hand-verified step lists, in YAML. Loaded and checked here.

    id: fl_reverb
    app: fl                       # AppInfo.key
    title: Add reverb to the piano
    params:                       # expressions over state, re-evaluated on every change
      piano_track: lookup(channel.routes, "piano")
    watch: [channel.selected_name]     # changes no step explains -> detour (amber, Resume)
    mistakes:                     # recipe-wide known mistakes: short local correction
      - when: '"piano_roll" in view.focused'
        say: That's the Piano Roll. Press F9 for the Mixer.
    goal_when: contains(mixer.slots, "Fruity Reeverb 2")   # proves the request is done; checked
                                  # once after the last step. changed()/grows() compare with the
                                  # state when the task started. Optional.
    steps:
      - id: open_mixer
        caption: Open the Mixer
        why: Effects live on mixer tracks.
        target: {label: View mixer, role: button, within: toolbar, hover: [View mixer]}
        done_when: '"mixer" in view.visible'
        hold: true                # default: true unless done_when uses changed()/grows().
                                  # A hold step must keep holding for later steps to count;
                                  # if it stops, the engine steps back to it.
                                  # Transient steps (a menu opening) set hold: false ...
        needs: menu.open == True  # ... and the step after them says what it needs: if that
                                  # stops holding, the engine steps back one.
        mistakes: [...]           # only while this step is current
        look: false               # true: when done, the planner sees the result and writes the
                                  # rest (model plans only; always the plan's last step)
        explore: false            # true: a choice of taste (decision 106). The user tries
        options: [Warm Pad, Halo Pad]   # these (or anything) and presses "Use this one";
        track: channel.selected_name    # the card shows this fact as "Now: ...". done_when may
                                  # be empty; it never finishes the step by itself.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from gnomon.core.types import Target
from gnomon.engine.conditions import Condition, ConditionError

RECIPES_DIR = Path(__file__).resolve().parent.parent / "recipes"


@dataclass
class Mistake:
    when: Condition
    say: str


@dataclass
class Step:
    id: str
    caption: str
    done_when: Condition
    why: str = ""
    target: Target | None = None
    hold: bool = True
    needs: Condition | None = None
    mistakes: list[Mistake] = field(default_factory=list)
    check: str = "local"          # "local": done_when on well-defined facts; "model": a screenshot check
    look: bool = False            # when done, hand back to the planner with a fresh screenshot
    # explore (decision 106): a choice of taste. The user tries options as long as they like;
    # only the card's "Use this one" finishes it (never a condition, a pause or a screenshot)
    explore: bool = False
    options: list[str] = field(default_factory=list)    # things to try, shown on the card
    track: str = ""               # a fact showing what's picked now ("Now: ..." on the card)


@dataclass
class Recipe:
    id: str
    app: str
    title: str
    steps: list[Step]
    params: dict[str, Condition] = field(default_factory=dict)
    watch: list[str] = field(default_factory=list)
    mistakes: list[Mistake] = field(default_factory=list)
    done_caption: str = "Done"
    recap: str = ""
    partial: bool = False         # a model plan still streaming in: more steps may follow
    goal: Condition | None = None
    # how the finished task is proved: "none" (Done after the last step), "local" (goal on
    # facts; a screenshot check only if it's false), "model" (a screenshot check)
    goal_check: str = "none"
    # extra facts this plan reads from the app's object model: name -> path (core/reads.py);
    # the adapters publish them as read.<name> while the plan runs
    reads: dict[str, str] = field(default_factory=dict)

    @property
    def keys(self) -> set[str]:
        ks = set(self.watch)
        if self.goal:
            ks |= self.goal.keys
        for s in self.steps:
            ks |= s.done_when.keys
            if s.track:
                ks.add(s.track)
            if s.needs:
                ks |= s.needs.keys
            for m in s.mistakes:
                ks |= m.when.keys
        for m in self.mistakes:
            ks |= m.when.keys
        for p in self.params.values():
            ks |= p.keys
        return ks


def _mistakes(raw, where) -> list[Mistake]:
    out = []
    for m in raw or []:
        if "when" not in m or "say" not in m:
            raise ValueError(f"{where}: a mistake needs 'when' and 'say'")
        out.append(Mistake(Condition(m["when"]), str(m["say"])))
    return out


def _target(raw) -> Target | None:
    if not raw:
        return None
    return Target(label=str(raw["label"]), role=raw.get("role"), within=raw.get("within"),
                  describe=raw.get("describe", ""), hover_labels=list(raw.get("hover", [])))


def parse(data: dict, origin: str = "<recipe>") -> Recipe:
    try:
        steps = []
        for i, s in enumerate(data["steps"]):
            explore = bool(s.get("explore", False))
            done = Condition(str(s.get("done_when") or "False") if explore else s["done_when"])
            steps.append(Step(
                id=str(s.get("id", f"step{i + 1}")), caption=str(s["caption"]), done_when=done,
                why=str(s.get("why", "")), target=_target(s.get("target")),
                hold=False if explore else bool(s.get("hold", not done.uses_baseline)),
                needs=Condition(s["needs"]) if s.get("needs") else None,
                mistakes=_mistakes(s.get("mistakes"), f"{origin} step {i + 1}"),
                check="explore" if explore else str(s.get("check", "local")),
                look=False if explore else bool(s.get("look", False)),
                explore=explore, options=[str(o) for o in (s.get("options") or [])][:6],
                track=str(s.get("track") or "")))
        params = {k: Condition(str(v)) for k, v in (data.get("params") or {}).items()}
        goal = Condition(str(data["goal_when"])) if str(data.get("goal_when") or "").strip() else None
        goal_check = str(data.get("goal_check") or ("local" if goal else "none"))
        if goal_check not in ("none", "local", "model") or (goal_check == "local" and goal is None):
            raise ValueError(f"{origin}: goal_check {goal_check!r} doesn't fit goal_when")
        r = Recipe(id=str(data["id"]), app=str(data["app"]), title=str(data["title"]), steps=steps,
                   params=params, watch=list(data.get("watch") or []),
                   mistakes=_mistakes(data.get("mistakes"), origin),
                   done_caption=str(data.get("done_caption", "Done")), recap=str(data.get("recap", "")),
                   goal=goal, goal_check=goal_check,
                   reads={str(k): str(v) for k, v in (data.get("reads") or {}).items()})
    except (KeyError, TypeError) as e:
        raise ValueError(f"{origin}: missing or malformed field {e}") from None
    except ConditionError as e:
        raise ValueError(f"{origin}: {e}") from None
    if not r.steps:
        raise ValueError(f"{origin}: no steps")
    unknown = set().union(*(s.done_when.params for s in r.steps), r.goal.params if r.goal else set()) - set(r.params)
    if unknown:
        raise ValueError(f"{origin}: unknown params {sorted(unknown)}")
    return r


def load(path: str | Path) -> Recipe:
    p = Path(path)
    return parse(yaml.safe_load(p.read_text(encoding="utf-8")), p.name)


def load_all(folder: Path = RECIPES_DIR) -> dict[str, Recipe]:
    return {r.id: r for r in (load(p) for p in sorted(folder.glob("*.yaml")))}
