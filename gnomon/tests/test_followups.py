"""Follow-up memory (decision 95): the planner sees this window's last few requests, how they
ended, the steps done and the facts they changed, so "same for C2", "undo that" and "no, blue"
can be planned. Offline: no API key, no Office."""
from gnomon.brain.context import Context
from gnomon.brain.memory import MAX_EPISODES, WINDOW_S, SessionMemory, diff
from gnomon.brain.prompt import system_prompt
from gnomon.core.types import Change
from gnomon.engine.engine import Engine
from gnomon.engine.recipe import parse

from test_engine_plan import Clock, Stage, change

BEFORE = {"selection.range": "B2", "selection.bold": False, "selection.size": 11, "selection.fill": "none",
          "hover.label": "Bold", "window.foreground_title": "Book1 - Excel", "menu.open": False}


def test_diff_keeps_what_the_task_changed_and_drops_mouse_window_and_menu_noise():
    after = {**BEFORE, "selection.bold": True, "selection.size": 24, "hover.label": "Fill Color",
             "window.foreground_title": "Book1 - Excel*", "menu.open": True, "sheet.edits": 1}
    assert diff(BEFORE, after) == [("selection.bold", False, True), ("selection.size", 11, 24),
                                   ("sheet.edits", None, 1)]


def test_diff_shows_only_the_changed_positions_of_a_list():
    before = {"mixer.slots": [None] * 10}
    after = {"mixer.slots": [None] * 3 + ["Fruity Delay 3"] + [None] * 6}
    assert diff(before, after) == [("mixer.slots[3]", None, "Fruity Delay 3")]


def test_a_finished_request_is_shown_with_its_steps_changes_and_where_it_ended():
    clock = Clock()
    m = SessionMemory(clock=clock)
    m.begin("excel", 7, "make B2 a big title", BEFORE)
    m.progress(["Select B2", "Set Font Size to 24"], 3)
    m.end("finished", {**BEFORE, "selection.size": 24, "selection.bold": True})
    assert m.current is None
    clock.t += 120
    text = m.for_request("excel", 7)
    assert "1. 2 min ago: 'make B2 a big title' (finished)" in text
    assert "steps the user did: Select B2 -> Set Font Size to 24" in text
    assert "selection.bold false -> true; selection.size 11 -> 24" in text
    assert 'afterwards: selection.range = "B2"' in text


def test_nothing_is_shown_for_another_window_another_app_or_after_the_time_window():
    clock = Clock()
    m = SessionMemory(clock=clock)
    m.begin("excel", 7, "bold B2", BEFORE)
    m.end("finished", {**BEFORE, "selection.bold": True})
    assert m.for_request("excel", 7)
    assert m.for_request("excel", 8) == ""            # another workbook
    assert m.for_request("word", 7) == ""
    clock.t += WINDOW_S + 1
    assert m.for_request("excel", 7) == ""


def test_a_request_sent_mid_task_closes_the_running_one_saying_where_it_was():
    m = SessionMemory(clock=Clock())
    m.begin("excel", 7, "fill B2 red", BEFORE)
    m.progress(["Select B2"], 3)
    m.begin("excel", 7, "no, blue", {**BEFORE, "selection.fill": "#FF0000"})
    text = m.for_request("excel", 7)
    assert "'fill B2 red' (the user sent the next request at step 2 of 3)" in text
    assert 'selection.fill "none" -> "#FF0000"' in text
    assert "no, blue" not in text                     # the open request is the one being planned


def test_an_interrupted_task_in_another_window_keeps_no_changes():
    m = SessionMemory(clock=Clock())
    m.begin("excel", 7, "bold B2", BEFORE)
    m.begin("word", 9, "make a heading", {"selection.style": "Normal"})
    assert m.episodes[0].changes == [] and not m.episodes[0].compared


def test_a_question_drops_the_episode_since_the_answer_is_sent_as_a_new_request():
    m = SessionMemory(clock=Clock())
    m.begin("excel", 7, "make a chart", BEFORE)
    m.drop()
    assert m.episodes == [] and m.for_request("excel", 7) == ""


def test_steps_add_up_across_re_plans_without_repeats():
    m = SessionMemory(clock=Clock())
    m.begin("excel", 7, "sum the column", BEFORE)
    m.progress(["Select B8", "Type =SUM(B2:B7)"], 3)
    m.progress([], 2)                                 # a continuation restarts the count
    m.progress(["Select B8", "Press Enter"], 2)
    assert m.current.steps == ["Select B8", "Type =SUM(B2:B7)", "Press Enter"]


def test_only_the_last_few_are_shown():
    m = SessionMemory(clock=Clock())
    for i in range(5):
        m.begin("excel", 7, f"request {i}", BEFORE)
        m.end("finished", BEFORE)
    text = m.for_request("excel", 7)
    assert "request 1" not in text and "request 2" in text and "request 4" in text
    assert text.count("(finished)") == MAX_EPISODES


def test_the_earlier_block_goes_in_the_per_request_text_and_the_instructions_explain_it():
    ctx = Context(app="excel", title="Book1 - Excel", facts={"selection.range": "B2"})
    assert "Earlier in this session" not in ctx.to_text()
    ctx.earlier = "Earlier in this session, in this window (...):\n1. 1 min ago: 'bold B2' (finished)"
    assert ctx.to_text().endswith("1. 1 min ago: 'bold B2' (finished)")
    instructions = system_prompt()
    assert "# Earlier requests" in instructions and "goal_when check the before values" in instructions


# ── with the real engine: its own records drive the memory ─────────────────
def setup():
    clock, stage = Clock(), Stage()
    m = SessionMemory(clock=clock)
    eng = Engine(stage, clock=clock, record=lambda kind, **d: m.follow(kind, d, eng))
    eng.on_change(Change(t=clock.t, changed={"window.foreground_app": "excel", "selection.range": "A1",
                                             "selection.bold": False}))
    return eng, clock, m


BOLD = parse({"id": "p1", "app": "excel", "title": "bold", "steps": [
    {"id": "sel", "caption": "Select B2", "done_when": 'selection.range == "B2"', "hold": False},
    {"id": "bold", "caption": "Click Bold", "done_when": "selection.bold == True", "hold": False}]}, "test")


def test_the_engine_finishing_a_plan_ends_the_episode_with_every_step_and_the_change():
    eng, clock, m = setup()
    m.begin("excel", 7, "bold B2", dict(eng.state))
    eng.on_start(BOLD)
    change(eng, clock, selection__range="B2")
    change(eng, clock, selection__bold=True)
    assert eng.mode == "done"
    ep = m.episodes[-1]
    assert ep.outcome == "finished" and ep.steps == ["Select B2", "Click Bold"]
    assert ("selection.bold", False, True) in ep.changes


def test_the_user_stopping_mid_plan_is_recorded_with_where_they_stopped():
    eng, clock, m = setup()
    m.begin("excel", 7, "bold B2", dict(eng.state))
    eng.on_start(BOLD)
    change(eng, clock, selection__range="B2")
    eng.on_stop()
    ep = m.episodes[-1]
    assert ep.outcome == "stopped by the user at step 2 of 2" and ep.steps == ["Select B2"]
