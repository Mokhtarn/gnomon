"""Fixes from the friend's test of 12-05 (run 20261205-024531): typed titles in any case, areas
outlined, a fresh look after scrolling, Done steps that say they're waiting."""
from gnomon.brain.checks import check
from gnomon.brain.context import Context
from gnomon.core.types import AppInfo, Change, Target
from gnomon.engine.conditions import Condition, Context as CondContext
from gnomon.engine.engine import NUDGE_IDLE_S, Engine
from gnomon.engine.recipe import parse
from gnomon.locator.seen import MAX_PER_STEP, SeenBoxes


def test_typed_text_matches_in_any_case_numbers_stay_exact():
    v = lambda src, f: Condition(src).value(CondContext(f, {}, {}))
    assert v('read.a4 == "Min"', {"read.a4": "min "})               # live: "min" was refused
    assert not v('read.a4 != "Min"', {"read.a4": "MIN"})
    assert v("read.b1 == 8350", {"read.b1": 8350}) and not v('read.b1 == "8350"', {"read.b1": 8350})


def _step(**t):
    return {"id": "s", "caption": "x", "why": "", "done_when": "", "hold": False, "needs": "", "mistakes": [],
            "look": False, "explore": True, "options": [], "track": "",
            "target": {"label": "", "role": "", "within": "", "hover": [], **t}}


def test_an_area_with_no_control_named_is_kept_and_outlined():
    fl = Context(app="fl", title="t")
    s = check({"kind": "plan", "title": "x", "steps": [_step(within="piano_roll")]}, fl).recipe.steps[0]
    assert s.target is not None and s.target.label == "" and s.target.within == "piano_roll"
    xl = Context(app="excel", title="t")
    s = check({"kind": "plan", "title": "x", "steps": [_step(within="menu")]}, xl).recipe.steps[0]
    assert s.target is not None and s.target.within == "menu"                 # the open style gallery
    s = check({"kind": "plan", "title": "x", "steps": [_step(within="")]}, xl).recipe.steps[0]
    assert s.target is None                                                    # nowhere to point


def test_scrolling_after_a_miss_gives_vision_one_more_look(monkeypatch):
    sb = SeenBoxes(find=lambda *a, **k: None, wake=lambda: None, path=None)
    monkeypatch.setattr(sb._jobs, "put", lambda job: None)
    app, t = AppInfo(exe="FL64.exe", pid=1, hwnd=1), Target(label="Smigen Boom SFX", within="browser")
    for _ in range(MAX_PER_STEP):
        sb.want(app, 1, t, None, current=True)
        sb._inflight.clear()
    assert sb.status(app, t, 1) == "missed"
    sb.retry(app, t, 1)
    sb.want(app, 1, t, None, current=True)
    assert sb.status(app, t, 1) == "searching"
    sb._inflight.clear()
    assert sb.status(app, t, 1) == "missed"                                    # one look per scroll


def test_a_done_step_says_it_waits_once_the_user_pauses():
    class Stage:
        views = []

        def show(self, v):
            self.views.append(v)
    clock = [100.0]
    st = Stage()
    eng = Engine(st, clock=lambda: clock[0])
    eng.on_change(Change(t=100.0, changed={"window.foreground_app": "fl"}))
    eng.on_start(parse({"id": "p", "app": "fl", "title": "t", "steps": [
        {"id": "draw", "caption": "Draw a chord", "done_when": "", "explore": True, "track": ""}]}, "test"))
    eng.tick(clock[0] + 30)
    assert not st.views[-1].get("nudge")                    # nothing done yet: no reminder
    eng.on_input("mouse:left_up", 101.0)
    eng.tick(101.0 + NUDGE_IDLE_S - 0.5)
    assert not st.views[-1].get("nudge")
    eng.tick(101.0 + NUDGE_IDLE_S + 0.1)
    assert st.views[-1]["nudge"] is True and st.views[-1]["keep"] == "Done"
    eng.on_input("mouse:left_down", 110.0)                   # back at work: it steps back
    assert st.views[-1]["nudge"] is False
