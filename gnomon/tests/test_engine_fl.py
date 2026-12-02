"""The FL recipe against the situation in the first live run (2026-11-30): Project_4 with
both channels playing into Master, and the Mixer shrunk to a bar."""
from gnomon.core.types import Change
from gnomon.engine.engine import Engine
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


def setup(**over):
    clock, stage = Clock(), Stage()
    eng = Engine(stage, clock=clock)
    base = {"window.foreground_app": "fl", "channel.routes": {"Sampler": 0, "Grand Piano": 0},
            "channel.names": ["Sampler", "Grand Piano"], "channel.selected": 1,
            "channel.selected_name": "Grand Piano", "channel.selected_track": 0,
            "view.visible": ["mixer", "channel_rack", "playlist"], "view.focused": ["channel_rack"],
            "view.shown": [], "mixer.selected": 0, "mixer.selected_name": "Master",
            "mixer.slots": [None] * 10, "mixer.slots_used": 0, "menu.open": False}
    base.update({k.replace("__", "."): v for k, v in over.items()})
    eng.on_change(Change(t=clock.t, changed=base))
    eng.on_start(load_all()["fl_reverb"])
    return eng, stage, clock


def change(eng, clock, dt=0.05, **kv):
    clock.t += dt
    eng.on_change(Change(t=clock.t, changed={k.replace("__", "."): v for k, v in kv.items()}))
    eng.tick(clock.t)


def test_shrunk_mixer_is_not_treated_as_open():
    eng, stage, clock = setup()
    assert eng.step.id == "show_mixer"
    change(eng, clock, view__shown=["mixer"])
    assert eng.step.id == "route_piano"                # piano plays into Master: not "slot 1 on Master"


def test_routing_the_piano_then_the_usual_steps():
    eng, stage, clock = setup(view__shown=["mixer"])
    assert eng.step.id == "route_piano"
    change(eng, clock, mixer__selected=4, mixer__selected_name="Insert 4")   # clicked an empty insert
    assert eng.step.id == "route_piano"
    change(eng, clock, channel__selected_track=4,                           # Ctrl+L
           channel__routes={"Sampler": 0, "Grand Piano": 4})
    assert eng.step.id == "open_slot_menu"             # already on Insert 4: select_track is done
    assert stage.views[-1]["caption"] == "Click effect slot 1"


def test_piano_must_be_selected_before_ctrl_l():
    # the real project opens with Sampler selected: Ctrl+L would route Sampler (Codex evaluation)
    eng, stage, clock = setup(view__shown=["mixer"], channel__selected=0, channel__selected_name="Sampler")
    assert eng.step.id == "select_piano"
    change(eng, clock, channel__selected=1, channel__selected_name="Grand Piano")
    assert eng.step.id == "route_piano"
    change(eng, clock, channel__selected=0, channel__selected_name="Sampler")    # selected Sampler again
    change(eng, clock, dt=0.5)
    assert eng.step.id == "select_piano"


def test_piano_already_on_its_own_track_skips_both_new_steps():
    eng, stage, clock = setup(view__shown=["mixer"], channel__routes={"Sampler": 0, "Grand Piano": 3},
                              channel__selected_track=3)
    assert eng.step.id == "select_track"
