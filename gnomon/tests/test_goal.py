"""After the last step: the goal check, continuing quietly, and look steps (decisions 71, 72)."""
from gnomon.core.types import Change
from gnomon.engine.engine import GOAL_GRACE_S, SETTLE_S, Engine
from gnomon.engine.recipe import parse

from test_engine_plan import Clock, Stage, change


TYPE = {"id": "type", "caption": "Type =SUM(B2:B7) in B8, press Enter",
        "done_when": 'sheet.last_edit == "B8" and matches(last_edit.formula, "^=SUM\\\\(")', "hold": False}
SEL = {"id": "sel", "caption": "Select B8", "done_when": 'selection.range == "B8"', "hold": False}


def plan(steps, rid="p1", **extra):
    return parse({"id": rid, "app": "excel", "title": "sum", "steps": steps, **extra}, "test")


class Calls:
    def __init__(self, goal_ok=True, cont_ok=True):
        self.goal, self.cont = [], []
        self.goal_ok, self.cont_ok = goal_ok, cont_ok

    def on_goal_check(self, seq, src):
        self.goal.append((seq, src))
        return self.goal_ok

    def on_continue(self, why, note):
        self.cont.append((why, note))
        return self.cont_ok


def setup(**calls):
    clock, stage = Clock(), Stage()
    eng = Engine(stage, clock=clock)
    c = Calls(**calls)
    eng.on_goal_check, eng.on_continue = c.on_goal_check, c.on_continue
    eng.on_change(Change(t=clock.t, changed={"window.foreground_app": "excel", "selection.range": "A1",
                                             "sheet.last_edit": "", "last_edit.formula": "",
                                             "last_edit.value": None, "sheet.charts": 0}))
    return eng, stage, clock, c


def type_sum(eng, clock, formula="=SUM(B2:B7)", value=210):
    change(eng, clock, sheet__last_edit="B8", last_edit__formula=formula, last_edit__value=value)


def test_a_fact_goal_that_holds_means_done_with_no_check():
    eng, stage, clock, c = setup()
    eng.on_start(plan([TYPE], goal_when="last_edit.value == 210"))
    type_sum(eng, clock)
    assert eng.mode == "done" and c.goal == [] and c.cont == []


def test_a_false_fact_goal_waits_then_checks_a_screenshot_then_continues_quietly():
    eng, stage, clock, c = setup(goal_ok=True)
    eng.on_start(plan([TYPE], goal_when="last_edit.value == 210"))
    type_sum(eng, clock, value=200)                       # summed the wrong range
    assert eng.mode == "checking" and stage.views[-1]["mode"] == "thinking"
    assert stage.views[-1]["caption"] == "Checking..." and c.goal == []
    clock.t += GOAL_GRACE_S + 0.01
    eng.tick(clock.t)
    seq = eng.check_seq
    assert c.goal == [(seq, "last_edit.value == 210")]
    eng.on_goal_result(seq - 1, True)                     # an old answer: ignored
    assert eng.mode == "checking"
    eng.on_goal_result(seq, False, "B8 sums B2:B6; it should include B7.")
    assert stage.views[-1]["caption"] == "Not quite: one more step"
    assert stage.views[-1]["why"] == "B8 sums B2:B6; it should include B7."
    assert c.cont == [("goal", "B8 sums B2:B6; it should include B7.")]
    eng.on_plan(plan([SEL], rid="p2"))                    # the continuation streams in
    assert eng.mode == "step" and eng.step.id == "sel"


def test_the_goal_coming_true_while_checking_ends_it():
    eng, stage, clock, c = setup()
    eng.on_start(plan([TYPE], goal_when="last_edit.value == 210"))
    type_sum(eng, clock, value=None)                      # the value arrives a moment later
    assert eng.mode == "checking"
    change(eng, clock, last_edit__value=210)
    assert eng.mode == "done" and c.goal == []


def test_a_plan_without_a_fact_goal_checks_a_screenshot_and_a_met_goal_is_done():
    eng, stage, clock, c = setup()
    eng.on_start(plan([TYPE], goal_check="model"))
    type_sum(eng, clock)
    assert eng.mode == "checking" and len(c.goal) == 1 and c.goal[0][1] == ""
    eng.on_goal_result(eng.check_seq, True)
    assert eng.mode == "done" and stage.views[-1]["caption"] == "Done"


def test_when_continuing_is_refused_it_ends_with_the_reason():
    eng, stage, clock, c = setup(cont_ok=False)            # e.g. the request continued twice already
    eng.on_start(plan([TYPE], goal_check="model"))
    type_sum(eng, clock)
    eng.on_goal_result(eng.check_seq, False, "B8 is empty.")
    assert eng.mode == "done"
    assert stage.views[-1]["caption"] == "Finished the steps" and stage.views[-1]["why"] == "B8 is empty."


def test_no_checker_means_done_as_before_and_hand_recipes_have_no_goal_check():
    eng, stage, clock, c = setup(goal_ok=False)            # no screenshot check available
    eng.on_start(plan([TYPE], goal_check="model"))
    type_sum(eng, clock)
    assert eng.mode == "done"
    eng2, _, clock2, c2 = setup()
    eng2.on_start(plan([TYPE]))                           # no goal at all
    type_sum(eng2, clock2)
    assert eng2.mode == "done" and c2.goal == []


def test_a_look_step_hands_back_to_the_planner():
    eng, stage, clock, c = setup()
    look = {**SEL, "look": True}
    eng.on_start(plan([look], goal_check="none"))
    change(eng, clock, selection__range="B8")
    assert eng.mode == "checking" and c.cont == [("look", "")] and c.goal == []
    assert stage.views[-1]["caption"] == "Looking at the result"
    eng.on_plan(plan([TYPE], rid="p2", goal_when="last_edit.value == 210"))
    type_sum(eng, clock)
    assert eng.mode == "done"


def test_a_screenshot_checked_last_step_isnt_checked_twice():
    eng, stage, clock, c = setup()
    assumed = []
    eng.on_assumed = lambda i, s: assumed.append(i)
    step = {"id": "fmt", "caption": "Make it look nice", "done_when": "False", "check": "model", "hold": False}
    eng.on_start(plan([step], goal_check="model"))
    eng.on_input("click", clock.t)
    clock.t += SETTLE_S + 0.01
    eng.tick(clock.t)
    assert assumed == [] and len(c.goal) == 1             # the goal check covers it


def test_stop_and_a_failed_earlier_step_check_end_the_goal_check():
    eng, stage, clock, c = setup()
    eng.on_start(plan([SEL, TYPE], goal_check="model"))
    change(eng, clock, selection__range="B8")
    type_sum(eng, clock)
    assert eng.mode == "checking"
    seq = eng.check_seq
    eng.on_verify(0, False, "B8 wasn't selected.")
    assert eng.mode == "step" and eng.step.id == "sel"
    eng.on_goal_result(seq, True)                         # arrives late: ignored
    assert eng.mode == "step"
    eng.on_stop()
    assert eng.mode == "idle"


OPEN = {"id": "open", "caption": "Open the Borders menu", "done_when": "menu.open == True", "hold": False}
PICK = {"id": "pick", "caption": "Pick Thick Box Border",
        "done_when": 'selection.border_top == "thick" and selection.border_bottom == "thick"',
        "hold": False, "needs": "menu.open == True"}
NEXT = {"id": "next", "caption": "Select A1", "done_when": 'selection.range == "A1:A1"', "hold": False}


def test_menu_closing_after_the_checked_facts_changed_looks_instead_of_looping():
    """Live, 2026-12-03: Thick Box Border draws a *medium* line; the plan waited for "thick", so
    each time the menu closed the step went back to "open the menu", forever."""
    from gnomon.engine.engine import GRACE_S
    eng, stage, clock, c = setup()
    assumed = []
    eng.on_assumed = lambda i, s: assumed.append(s.id)
    eng.on_change(Change(t=clock.t, changed={"menu.open": False, "selection.border_top": "none",
                                             "selection.border_bottom": "none"}))
    eng.on_start(plan([OPEN, PICK, NEXT]))
    change(eng, clock, menu__open=True)
    assert eng.step.id == "pick"
    change(eng, clock, selection__border_top="medium", selection__border_bottom="medium")
    change(eng, clock, menu__open=False)
    clock.t += GRACE_S + 0.05
    change(eng, clock, hover__label="x")
    assert assumed == ["pick"] and eng.step.id == "next"


def test_menu_closing_with_nothing_changed_still_steps_back():
    from gnomon.engine.engine import GRACE_S
    eng, stage, clock, c = setup()
    eng.on_change(Change(t=clock.t, changed={"menu.open": False, "selection.border_top": "none",
                                             "selection.border_bottom": "none"}))
    eng.on_start(plan([OPEN, PICK, NEXT]))
    change(eng, clock, menu__open=True)
    change(eng, clock, menu__open=False)                  # closed it without picking
    clock.t += GRACE_S + 0.05
    change(eng, clock, hover__label="x")
    assert eng.step.id == "open"
