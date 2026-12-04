"""Side questions (decision 97): "what does VLOOKUP do?" gets a short answer on the card; a task
that was running keeps running, and the follow-up memory keeps both. Offline: no key, no Office."""
from gnomon.brain.memory import SessionMemory
from gnomon.brain.prompt import PLAN_SCHEMA, system_prompt
from gnomon.core.types import Change
from gnomon.engine.engine import Engine
from gnomon.engine.recipe import parse

from test_engine_plan import Clock, Stage, change
from test_session import run

ANSWER = {"kind": "answer", "question": "", "choices": [], "recipe": "", "title": "", "params": [],
          "watch": [], "reads": [], "steps": [], "goal_when": "", "mistakes": [], "recap": "",
          "answer": "SUM adds up every number in the range you give it, like B2:B7."}

BOLD = parse({"id": "p1", "app": "excel", "title": "bold", "steps": [
    {"id": "sel", "caption": "Select B2", "done_when": 'selection.range == "B2"', "hold": False},
    {"id": "bold", "caption": "Click Bold", "done_when": "selection.bold == True", "hold": False}]}, "test")


def test_the_planner_can_answer_and_is_told_when():
    assert "answer" in PLAN_SCHEMA["properties"]["kind"]["enum"] and "answer" in PLAN_SCHEMA["required"]
    assert 'kind "answer": the user asked you something' in system_prompt()


def test_an_answer_reaches_the_app_and_nothing_reaches_the_engine():
    s, out, sent = run(ANSWER)
    assert out.kind == "answer" and out.answer.startswith("SUM adds up")
    assert sent == []                                 # a running task is left alone


def setup():
    clock, stage = Clock(), Stage()
    eng = Engine(stage, clock=clock)
    eng.on_change(Change(t=clock.t, changed={"window.foreground_app": "excel", "selection.range": "A1",
                                             "selection.bold": False}))
    return eng, stage, clock


def test_while_idle_the_answer_is_its_own_card_until_got_it():
    eng, stage, clock = setup()
    eng.on_answer("what does SUM do?", ANSWER["answer"])
    v = stage.views[-1]
    assert v["mode"] == "answer" and v["asked"] == "what does SUM do?" and v["answer"].startswith("SUM")
    eng.on_dismiss_answer()
    assert stage.views[-1]["mode"] == "idle" and "answer" not in stage.views[-1]


def test_during_a_task_the_answer_sits_on_the_step_card_and_goes_when_the_step_changes():
    eng, stage, clock = setup()
    eng.on_start(BOLD)
    eng.on_answer("why B2?", "B2 holds the heading.")
    v = stage.views[-1]
    assert v["mode"] == "step" and v["caption"] == "Select B2" and v["answer"] == "B2 holds the heading."
    change(eng, clock, selection__range="B2")
    v = stage.views[-1]
    assert v["caption"] == "Click Bold" and "answer" not in v


def test_memory_keeps_the_question_and_reopens_the_task_it_was_asked_during():
    clock = Clock()
    m = SessionMemory(clock=clock)
    m.begin("excel", 7, "make B2 a title", {"selection.size": 11})
    m.progress(["Select B2"], 3)
    clock.t += 5
    m.begin("excel", 7, "why B2?", {"selection.size": 11})
    assert "(the user sent the next request at step 2 of 3)" in m.for_request("excel", 7)
    m.answered("B2 holds the heading.")
    assert m.current is not None and m.current.request == "make B2 a title"   # still the running task
    clock.t += 30                                     # the task finishes after the answer
    m.progress(["Select B2", "Set size 24"], 3)
    m.end("finished", {"selection.size": 24})
    text = m.for_request("excel", 7)
    assert "'why B2?' (answered: B2 holds the heading.)" in text
    assert "'make B2 a title' (finished)" in text and text.index("why B2?") < text.index("make B2 a title")


def test_a_clarifying_question_mid_task_also_leaves_the_task_running():
    m = SessionMemory(clock=Clock())
    m.begin("excel", 7, "make B2 a title", {})
    m.progress([], 3)
    m.begin("excel", 7, "add a chart", {})
    m.drop()                                          # the planner asked "which data?"
    assert m.current is not None and m.current.request == "make B2 a title"
