"""Explore steps (decision 106): a choice of taste. The user tries options as long as they like;
only "Use this one" moves on. Offline: the engine and the plan checks, no apps."""
from gnomon.brain.checks import check
from gnomon.brain.context import Context
from gnomon.brain.prompt import PLAN_SCHEMA, recipe_as_answer
from gnomon.core.types import Change
from gnomon.engine.engine import SETTLE_S, Engine
from gnomon.engine.recipe import RECIPES_DIR, parse


class Stage:
    def __init__(self):
        self.views = []

    def show(self, v):
        self.views.append(v)


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


# "add a warm pad": add FLEX, try presets, then open the Mixer (which is already open)
STEPS = [
    {"id": "add", "caption": "Add FLEX", "done_when": "grows(channel.names)", "hold": False},
    {"id": "try", "caption": "Try pads; keep one you like", "done_when": "", "explore": True,
     "options": ["Warm Pad", "Halo Pad", "Sweep Pad"], "track": "channel.selected_name"},
    {"id": "mixer", "caption": "Open the Mixer", "done_when": '"mixer" in view.visible'},
]
WATCH = ["channel.names"]


def setup(steps=STEPS):
    clock, stage = Clock(), Stage()
    eng = Engine(stage, clock=clock)
    eng.on_change(Change(t=clock.t, changed={"window.foreground_app": "fl", "channel.names": ["Kick"],
                                             "channel.selected_name": "Kick", "view.visible": ["mixer"]}))
    assumed = []
    eng.on_assumed = lambda i, s: assumed.append(i)
    eng.on_start(parse({"id": "p", "app": "fl", "title": "t", "steps": steps, "watch": WATCH}, "test"))
    return eng, stage, clock, assumed


def change(eng, clock, dt=0.05, **kv):
    clock.t += dt
    eng.on_change(Change(t=clock.t, changed={k.replace("__", "."): v for k, v in kv.items()}))
    eng.tick(clock.t)


def test_an_explore_step_is_entered_and_not_skipped_by_a_later_step_that_was_already_true():
    eng, stage, clock, _ = setup()
    assert eng.step.id == "add"
    change(eng, clock, channel__names=["Kick", "FLEX"], channel__selected_name="FLEX")
    # the Mixer is open already, so "mixer" holds: it must not skip the choice
    assert eng.step.id == "try" and eng.mode == "step"
    v = stage.views[-1]
    assert v["explore"] is True and v["options"] == ["Warm Pad", "Halo Pad", "Sweep Pad"] and v["now"] == "FLEX"


def test_trying_presets_is_never_a_detour_never_assumed_done_and_the_card_follows():
    eng, stage, clock, assumed = setup()
    change(eng, clock, channel__names=["Kick", "FLEX"], channel__selected_name="FLEX")
    for name in ("Warm Pad", "Halo Pad", "Sweep Pad"):
        eng.on_input("mouse:down", clock.t)
        change(eng, clock, channel__names=["Kick", name], channel__selected_name=name)
        clock.t += SETTLE_S * 3
        eng.tick(clock.t)
    assert eng.step.id == "try" and eng.detour is None and assumed == []
    assert stage.views[-1]["now"] == "Sweep Pad" and not stage.views[-1]["amber"]


def test_use_this_one_moves_on_and_the_already_true_next_step_then_finishes():
    eng, stage, clock, _ = setup()
    change(eng, clock, channel__names=["Kick", "FLEX"], channel__selected_name="FLEX")
    change(eng, clock, channel__selected_name="Halo Pad")
    eng.on_done_clicked()
    assert eng.mode == "done"                       # the Mixer was open: nothing left to do
    assert [h["step"] for h in eng.history][-2:] == ["mixer", "done"]


def test_a_later_step_done_during_the_choice_means_the_user_moved_on():
    steps = STEPS[:2] + [{"id": "roll", "caption": "Open the Piano Roll", "done_when": '"piano_roll" in view.visible'}]
    eng, stage, clock, _ = setup(steps)
    change(eng, clock, channel__names=["Kick", "FLEX"])
    assert eng.step.id == "try"
    change(eng, clock, view__visible=["mixer", "piano_roll"])
    assert eng.mode == "done"


def test_an_explore_step_last_in_the_plan_finishes_only_when_kept():
    eng, stage, clock, _ = setup(STEPS[:2])
    change(eng, clock, channel__names=["Kick", "FLEX"])
    change(eng, clock, channel__selected_name="Warm Pad")
    clock.t += 30
    eng.tick(clock.t)
    assert eng.step.id == "try"
    eng.on_done_clicked()
    assert eng.mode == "done"


def test_the_screenshot_steps_done_button_still_works():
    steps = [{"id": "a", "caption": "Pick a colour", "done_when": "False", "check": "model", "hold": False},
             {"id": "b", "caption": "Open the Mixer", "done_when": '"mixer2" in view.visible'}]
    eng, stage, clock, assumed = setup(steps)
    eng.on_done_clicked()
    assert eng.step.id == "b" and assumed == [0]


# ── the plan checks and the answer shape ───────────────────────────────────
def fl_ctx(**kw):
    return Context(app="fl", title="t", facts={"channel.names": ["Kick"], "channel.selected_name": "Kick",
                                               "view.visible": []},
                   catalog=[{"key": "channel.names", "type": "list[str]", "meaning": "", "exact": True},
                            {"key": "channel.selected_name", "type": "str", "meaning": "", "exact": True},
                            {"key": "view.visible", "type": "list[str]", "meaning": "", "exact": True}], **kw)


def model_step(**kw):
    s = {"id": "s", "caption": "Try pads", "why": "", "target": {"label": "", "role": "", "within": "", "hover": []},
         "done_when": "", "hold": False, "needs": "", "mistakes": [], "look": False, "explore": False,
         "options": [], "track": ""}
    s.update(kw)
    return s


def test_checks_make_an_explore_step_without_a_condition_and_flag_made_up_names():
    ctx = fl_ctx(content=["FLEX packs installed: General Midi Library (222 presets)"],
                 knowledge=['- FLEX preset, pack "General Midi Library": Warm Pad, Halo Pad'])
    plan = {"kind": "plan", "title": "pad", "steps": [model_step(
        explore=True, options=["Warm Pad", "PAD Moss Harbor"], track="channel.selected_name",
        done_when="changed(channel.selected_name)", hold=True)], "goal_when": "grows(channel.names)"}
    c = check(plan, ctx)
    assert c.recipe is not None and not c.errors
    s = c.recipe.steps[0]
    assert s.explore and s.check == "explore" and not s.hold and s.track == "channel.selected_name"
    assert s.options == ["Warm Pad (General Midi Library)", "PAD Moss Harbor"]     # where to find it
    warn = [i.what for i in c.issues if i.level == "warning"]
    assert any("PAD Moss Harbor" in w and "Warm Pad" not in w.split(":")[-1] for w in warn)
    assert not any("screenshot check" in i.what for i in c.issues if i.where == "step 1")


def test_an_unknown_track_is_dropped_with_a_warning():
    plan = {"kind": "plan", "title": "x", "steps": [model_step(explore=True, track="flex.preset")]}
    c = check(plan, fl_ctx())
    assert c.recipe.steps[0].track == "" and any("flex.preset" in i.what for i in c.issues)


def test_the_answer_shape_and_the_worked_examples_carry_the_explore_fields():
    props = PLAN_SCHEMA["properties"]["steps"]["items"]
    assert {"explore", "options", "track"} <= set(props["required"])
    ex = recipe_as_answer(RECIPES_DIR / "fl_reverb.yaml")
    assert all(s["explore"] is False and s["options"] == [] and s["track"] == "" for s in ex["steps"])


def test_a_popup_question_during_a_choice_knows_the_options_and_the_pick():
    from gnomon.brain.ask import plan_text
    t = plan_text({"request": "add a warm pad", "steps": [("Try pads", "")], "at": 0, "state": "step",
                   "explore": {"options": ["Warm Pad", "Halo Pad"], "now": "Halo Pad"}})
    assert "Suggested on the card: Warm Pad, Halo Pad; picked now: Halo Pad." in t


# ── Hear it (decision 109) ──────────────────────────────────────────────────
def test_hear_it_plays_now_and_then_every_new_pick_on_that_step_only():
    eng, stage, clock, _ = setup()
    played = []
    eng.can_preview, eng.on_preview = True, played.append
    change(eng, clock, channel__names=["Kick", "FLEX"], channel__selected_name="FLEX")
    change(eng, clock, channel__selected_name="Warm Pad")
    assert played == []                                         # nothing until asked
    assert stage.views[-1]["hear"] is True and stage.views[-1]["hearing"] is False
    eng.on_hear()
    assert played == [0.0] and stage.views[-1]["hearing"] is True
    change(eng, clock, channel__selected_name="Halo Pad")
    assert played == [0.0, 0.35]                                # the new preset, once it has loaded
    eng.on_done_clicked()
    change(eng, clock, channel__selected_name="Something")       # past the choice: never plays
    assert played == [0.0, 0.35]


def test_hear_it_does_nothing_off_an_explore_step_or_without_a_player():
    eng, stage, clock, _ = setup()
    played = []
    eng.on_preview = played.append
    eng.on_hear()                                               # step 1 isn't a choice
    assert played == []
    change(eng, clock, channel__names=["Kick", "FLEX"])
    assert stage.views[-1]["hear"] is False                     # no adapter can play: no button


def test_the_fl_adapter_sends_the_preview_chord():
    from gnomon.adapters.fl.script import CMD_PREVIEW, FlScriptAdapter
    from gnomon.core.types import Health
    sent = []
    a = FlScriptAdapter()
    a._out = type("Out", (), {"send": lambda self, m: sent.append(m)})()
    a._health = Health()
    assert a.preview() is True
    assert list(sent[0].data)[:5] == [0x7D, 0x47, CMD_PREVIEW, 96, 15] and list(sent[0].data)[5:] == [48, 55, 64]
    a._out = None
    assert a.preview() is False


# ── live 12-05 fixes ────────────────────────────────────────────────────────
def test_options_say_their_pack_and_a_pack_says_it_is_one():
    """"Mobile Synth Pluck, Above Sky" mixed a pack and a preset; the user found neither."""
    ctx = fl_ctx(content=["FLEX packs installed: Mobile Synth Pluck (35 presets), Olbaid Compendium (120 presets)"],
                 knowledge=["- FLEX preset, pack \"Olbaid Compendium\" (in FLEX's preset browser): Above Sky, Arrival Intro",
                            "- Sytrus preset, Pad (Browser > Plugin presets > Generators > Sytrus > Pad): Slow stars"])
    plan = {"kind": "plan", "title": "melody", "steps": [model_step(
        explore=True, options=["Above Sky", "Mobile Synth Pluck", "Slow stars", "Warm Pad (GM)"],
        track="channel.selected_name")]}
    s = check(plan, ctx).recipe.steps[0]
    assert s.options == ["Above Sky (Olbaid Compendium)", "Mobile Synth Pluck (pack)",
                         "Slow stars (Sytrus preset, Pad)", "Warm Pad (GM)"]


def test_work_made_by_hand_ends_on_done_with_no_hear_it():
    """"Draw four chords" flipped to the next step on every click (assumed, then sent back by the
    screenshot check, 10 times). As an explore step with no track it waits for Done."""
    steps = [{"id": "draw", "caption": "Draw four chords, one per bar", "done_when": "", "explore": True,
              "options": ["Am-F-C-G"], "track": ""},
             {"id": "mixer", "caption": "Open the Mixer", "done_when": '"mixer2" in view.visible'}]
    eng, stage, clock, assumed = setup(steps)
    eng.can_preview = True
    for _ in range(5):
        eng.on_input("mouse:up", clock.t)
        clock.t += SETTLE_S * 3
        eng.tick(clock.t)
    assert eng.step.id == "draw" and assumed == []
    v = stage.views[-1]
    assert v["keep"] == "Done" and v["hear"] is False
    eng.on_done_clicked()
    assert eng.step.id == "mixer"


def test_a_pick_keeps_use_this_one():
    eng, stage, clock, _ = setup()
    change(eng, clock, channel__names=["Kick", "FLEX"], channel__selected_name="FLEX")
    assert stage.views[-1]["keep"] == "Use this one"


def test_a_popup_suggestion_carries_the_users_own_words():
    from gnomon.brain.ask import with_asked
    r = with_asked("add a slow melody sound on a new channel above the warm pad",
                   "i want to add slow melody on top, whats the best sound to put")
    assert r.startswith("add a slow melody sound") and '"i want to add slow melody on top' in r
    assert "the user's words decide" in r
    assert with_asked("add reverb", "") == "add reverb" and with_asked("add reverb", "Add  reverb") == "add reverb"


def test_check_text_loses_json_and_tag_leftovers():
    from gnomon.brain.verify import clean_say
    assert clean_say("Only one chord (D-F-A) in bar 1 so far; draw three more chords in bars 2-4.}") ==         "Only one chord (D-F-A) in bar 1 so far; draw three more chords in bars 2-4."
    assert clean_say("Only two chords drawn; need four full chords.</reasoning_effort>") ==         "Only two chords drawn; need four full chords."
