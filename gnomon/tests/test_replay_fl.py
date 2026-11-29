"""The engine and the FL recipe against the real FL sessions recorded in Milestone 0.

The runs (spikes/watcher/runs) were one continuous FL session: setup, then `normal`
(couldn't find the slots), `shortcuts` (added Reeverb, moved knobs), `mistake`
(Piano Roll, wrong track, wrong plugin, undo, a dragged sample, recovery).
"""
import pytest

from gnomon.engine.engine import Engine
from gnomon.engine.recipe import load_all
from gnomon.lab.replay import M0_RUNS, FlReplayer, records

pytestmark = pytest.mark.skipif(not (M0_RUNS / "mistake" / "timeline.jsonl").exists(),
                                reason="Milestone 0 recordings not present")


class Stage:
    def __init__(self):
        self.views = []

    def show(self, v):
        self.views.append(v)


def session(start_at):
    """Replay the whole session; start the FL recipe at the start of `start_at`."""
    events = []
    stage = Stage()
    eng = Engine(stage, record=lambda kind, **d: events.append((kind, d)))
    rp = FlReplayer(eng)
    eng.clock = rp.clock
    recipe = load_all()["fl_reverb"]
    for run in ["setup", "normal", "shortcuts", "mistake"]:
        if run == start_at:
            rp.t = next(records(run))["t"]
            eng.on_start(recipe)
        rp.run(run)
        if run == start_at:
            break
    return eng, stage, events


def steps(events):
    return [(d["step"], d["reason"]) for k, d in events if k == "step"]


def test_shortcuts_run_completes_in_order():
    """Started where `shortcuts` began (mixer open, Insert 1 selected, slots empty)."""
    eng, stage, events = session("shortcuts")
    seq = [s for s, _ in steps(events)]
    assert seq[-3:] == ["open_slot_menu", "choose_reverb", "set_wet"] or seq[-2:] == ["choose_reverb", "set_wet"]
    assert any(k == "task_done" for k, _ in events)
    assert stage.views[-1]["mode"] in ("done", "idle")
    assert not any(k == "detour" for k, _ in events)


def test_mistake_run_sees_every_detour_and_finishes():
    eng, stage, events = session("mistake")
    kinds = [k for k, _ in events]
    says = [d["say"] for k, d in events if k == "mistake"]
    assert any("Piano Roll" in s for s in says)                          # F7
    assert any("Insert 3" in s for s in says)                            # wrong mixer track
    assert ("select_track", "back") in steps(events)                     # stepped back to the track
    detours = [d for k, d in events if k == "detour"]
    assert detours and detours[0]["key"] == "channel.names"              # the dragged sample
    assert "task_done" in kinds                                          # recovered and finished
    assert kinds.index("detour") < kinds.index("task_done")


def test_normal_run_never_finishes_and_never_bounces_forever():
    """`normal`: the user never found the slots. The engine must not claim success,
    and must not flip between two steps on every event."""
    eng, stage, events = session("normal")
    assert "task_done" not in [k for k, _ in events]
    moves = steps(events)
    assert len(moves) < 40
    assert eng.mode == "step"
