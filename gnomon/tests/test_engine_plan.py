"""Model-written plans in the engine: steps streaming in, screenshot-checked steps, replacement."""
from gnomon.core.types import Change
from gnomon.engine.engine import SETTLE_S, Engine
from gnomon.engine.recipe import parse


class Stage:
    def __init__(self):
        self.views = []

    def show(self, v):
        self.views.append(v)


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


STEPS = [
    {"id": "sel", "caption": "Select B8", "done_when": 'selection.range == "B8"'},
    {"id": "type", "caption": "Type =SUM(B2:B7), press Enter", "done_when": "False", "check": "model",
     "hold": False},
    {"id": "bold", "caption": "Make it bold", "done_when": "selection.bold == True"},
]


def recipe(n, partial):
    return parse({"id": "model_plan", "app": "excel", "title": "t", "steps": STEPS[:n]}, "test")


def setup():
    clock, stage = Clock(), Stage()
    eng = Engine(stage, clock=clock)
    eng.on_change(Change(t=clock.t, changed={"window.foreground_app": "excel", "selection.range": "A1"}))
    assumed = []
    eng.on_assumed = lambda i, s: assumed.append(i)
    return eng, stage, clock, assumed


def plan(n, partial=True):
    r = recipe(n, partial)
    r.partial = partial
    return r


def change(eng, clock, dt=0.05, **kv):
    clock.t += dt
    eng.on_change(Change(t=clock.t, changed={k.replace("__", "."): v for k, v in kv.items()}))
    eng.tick(clock.t)


def test_finishing_the_last_streamed_step_waits_instead_of_completing():
    eng, stage, clock, _ = setup()
    eng.on_start(plan(1))
    change(eng, clock, selection__range="B8")
    assert eng.mode == "step" and eng.step is None
    assert stage.views[-1]["caption"] == "One moment..."
    eng.on_plan(plan(2))                       # step 2 arrives
    assert eng.step.id == "type"
    assert stage.views[-1]["check"] == "model"


def test_screenshot_step_is_assumed_done_after_the_user_pauses_and_checked_in_background():
    eng, stage, clock, assumed = setup()
    eng.on_start(plan(3, partial=False))
    change(eng, clock, selection__range="B8")
    assert eng.step.id == "type"
    eng.on_input("key:down", clock.t)
    clock.t += SETTLE_S / 2
    eng.on_input("key:down", clock.t)          # still typing: the pause restarts
    clock.t += SETTLE_S / 2 + 0.01
    eng.tick(clock.t)
    assert eng.step.id == "type"
    clock.t += SETTLE_S
    eng.tick(clock.t)
    assert eng.step.id == "bold" and assumed == [1]
    eng.on_verify(1, False, "B8 is still empty. Type =SUM(B2:B7) and press Enter.")
    assert eng.step.id == "type"
    assert stage.views[-1]["message"] == "B8 is still empty. Type =SUM(B2:B7) and press Enter."


def test_done_button_and_a_good_check_keep_going():
    eng, stage, clock, assumed = setup()
    eng.on_start(plan(3, partial=False))
    change(eng, clock, selection__range="B8")
    eng.on_done_clicked()
    assert eng.step.id == "bold" and assumed == [1]
    eng.on_verify(1, True)
    assert eng.step.id == "bold"
    change(eng, clock, selection__bold=True)
    assert eng.mode == "done"


def test_the_final_plan_completes_a_waiting_task():
    eng, stage, clock, _ = setup()
    eng.on_start(plan(1))
    change(eng, clock, selection__range="B8")
    eng.on_plan(plan(1, partial=False))        # the stream ended: that was the only step
    assert eng.mode == "done"


def test_replacing_the_plan_keeps_the_users_position():
    eng, stage, clock, _ = setup()
    eng.on_start(plan(3, partial=False))
    change(eng, clock, selection__range="B8")
    assert eng.step.id == "type"
    eng.on_plan(plan(3, partial=False))        # repaired plan, same steps
    assert eng.step.id == "type"
