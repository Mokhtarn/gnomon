"""The Excel recipe through the engine, with the state changes the Excel and UIA adapters emit."""
from gnomon.core.types import Change, Location
from gnomon.engine.engine import GRACE_S, Engine
from gnomon.engine.recipe import load_all


class Stage:
    def __init__(self):
        self.views = []

    def show(self, v):
        self.views.append(v)


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def setup():
    clock, stage, events = Clock(), Stage(), []
    eng = Engine(stage, record=lambda k, **d: events.append((k, d)), clock=clock)
    base = {"window.foreground_app": "excel", "sheet.name": "Sales", "sheet.used_range": "A1:B7",
            "selection.range": "A1", "sheet.charts": 0, "tab.selected": "Home", "menu.open": False}
    eng.on_change(Change(t=clock.t, changed=base))
    eng.on_start(load_all()["excel_chart"])
    return eng, stage, events, clock


def change(eng, clock, dt=0.05, **kv):
    clock.t += dt
    eng.on_change(Change(t=clock.t, changed={k.replace("__", "."): v for k, v in kv.items()}))
    eng.tick(clock.t)


def step_ids(events):
    return [d["step"] for k, d in events if k == "step"]


def test_happy_path_and_menu_close_does_not_flicker_back():
    eng, stage, events, clock = setup()
    assert eng.step.id == "select_data"
    assert stage.views[-1]["caption"] == "Select the data, A1:B7"
    eng.on_input("mouse:left_up", clock.t + 0.04)
    change(eng, clock, selection__range="A1:B7")
    assert eng.step.id == "insert_tab"
    eng.on_frame(eng.view_seq, clock.t + 0.006)                # the stage reports the frame
    change(eng, clock, tab__selected="Insert")
    assert eng.step.id == "open_chart_menu"
    change(eng, clock, menu__open=True, menu__name="Insert Column or Bar Chart")
    assert eng.step.id == "pick_chart"
    change(eng, clock, menu__open=False)                    # the menu closes when the chart is picked...
    change(eng, clock, dt=0.1)                              # ...and the chart count arrives a poll later
    assert eng.step.id == "pick_chart"                      # within the grace period: no step back
    change(eng, clock, dt=0.05, sheet__charts=1)
    assert eng.mode == "done"
    assert step_ids(events) == ["select_data", "insert_tab", "open_chart_menu", "pick_chart"]
    t = eng.timings[0]
    assert t["step"] == "insert_tab" and t["change_to_frame_ms"] == 6.0
    assert t["action_to_change_ms"] == 10.0 and t["action_to_frame_ms"] == 16.0


def test_menu_closed_without_choice_steps_back_after_grace():
    eng, stage, events, clock = setup()
    change(eng, clock, selection__range="A1:B7")
    change(eng, clock, tab__selected="Insert")
    change(eng, clock, menu__open=True)
    change(eng, clock, menu__open=False)
    change(eng, clock, dt=GRACE_S + 0.05)
    assert eng.step.id == "open_chart_menu"


def test_wrong_selection_gives_a_correction_and_an_edit_is_a_detour():
    eng, stage, events, clock = setup()
    change(eng, clock, selection__range="A1:A7")
    assert stage.views[-1]["message"] == "That's A1:A7. Drag across all of A1:B7."
    change(eng, clock, sheet__last_edit="C3", sheet__edits=1)
    assert stage.views[-1]["amber"] is True
    eng.on_resume()
    assert stage.views[-1]["amber"] is False
    change(eng, clock, selection__range="A1:B7")
    assert eng.step.id == "insert_tab" and stage.views[-1]["message"] is None


def test_insert_tab_already_open_is_skipped_once_data_is_selected():
    eng, stage, events, clock = setup()
    change(eng, clock, tab__selected="Insert")              # opened Insert first: data step still current
    assert eng.step.id == "select_data"
    change(eng, clock, selection__range="A1:B7")
    assert eng.step.id == "open_chart_menu"                 # insert_tab is already done


def test_leaving_excel_pauses_and_coming_back_resumes():
    eng, stage, events, clock = setup()
    eng.on_located(eng.step_seq, Location((10, 10, 50, 30), "exact"), "ring")
    assert stage.views[-1]["ring"] == [10, 10, 50, 30]
    change(eng, clock, window__foreground_app="chrome")
    assert stage.views[-1]["away"] is True and stage.views[-1]["ring"] is None
    change(eng, clock, window__foreground_app="excel")
    assert stage.views[-1]["away"] is False and stage.views[-1]["ring"] == [10, 10, 50, 30]


def test_hover_on_target_and_stale_locations_ignored():
    eng, stage, events, clock = setup()
    change(eng, clock, selection__range="A1:B7")
    old_seq = eng.step_seq - 1
    eng.on_located(old_seq, Location((1, 1, 2, 2), "exact"), "ring")     # answer for the previous step
    assert eng.ring is None
    change(eng, clock, hover__label="Insert")
    assert stage.views[-1]["on_target"] is True
    change(eng, clock, hover__label="Home")
    assert stage.views[-1]["on_target"] is False


# From the first live run (2026-11-30): inserting a chart selects the chart, so
# selection.range goes to None in the same poll that sees the new chart. The engine
# stepped back to "Select the data" instead of finishing, and the task looped.
def test_chart_insert_deselecting_the_data_still_completes():
    eng, stage, events, clock = setup()
    change(eng, clock, selection__range="A1:B7")
    change(eng, clock, tab__selected="Insert")
    change(eng, clock, menu__open=True)
    change(eng, clock, menu__open=False, selection__range=None, sheet__charts=1)
    assert eng.mode == "done"


def test_chart_count_arriving_just_after_the_deselect_still_completes():
    eng, stage, events, clock = setup()
    change(eng, clock, selection__range="A1:B7")
    change(eng, clock, tab__selected="Insert")
    change(eng, clock, menu__open=True)
    change(eng, clock, menu__open=False, selection__range=None)
    change(eng, clock, dt=0.1, sheet__charts=1, tab__selected="Chart Design")
    assert eng.mode == "done"


def test_clicking_away_from_the_data_still_steps_back():
    eng, stage, events, clock = setup()
    change(eng, clock, selection__range="A1:B7")
    assert eng.step.id == "insert_tab"
    change(eng, clock, selection__range="C4")
    change(eng, clock, dt=GRACE_S + 0.05)
    assert eng.step.id == "select_data"
    assert stage.views[-1]["message"] == "That's C4. Drag across all of A1:B7."
    change(eng, clock, tab__selected="Insert")              # Insert alone doesn't count without the data
    assert eng.step.id == "select_data"


def test_ring_on_the_way_in_shows_its_hint_then_the_why_again():
    eng, stage, events, clock = setup()
    why = stage.views[-1]["why"]
    eng.on_located(eng.step_seq, Location((5, 5, 9, 9), "exact", note="Title is hidden: open Styles here first."), "ring")
    assert stage.views[-1]["ring"] == [5, 5, 9, 9]
    assert stage.views[-1]["why"] == "Title is hidden: open Styles here first."
    eng.on_located(eng.step_seq, Location((1, 1, 4, 4), "exact"), "ring")      # the gallery opened
    assert stage.views[-1]["why"] == why
