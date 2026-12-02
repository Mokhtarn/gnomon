"""Planner pieces that run without the API: streaming parser, checks, instructions."""
import json
import random

from gnomon.brain.checks import check
from gnomon.brain.context import Context
from gnomon.brain.planner import StepStream
from gnomon.brain.prompt import PLAN_SCHEMA, recipe_as_answer, system_prompt
from gnomon.engine.recipe import RECIPES_DIR


def excel_ctx():
    cat = [{"key": k, "type": "str", "meaning": "", "exact": True} for k in
           ("selection.range", "sheet.used_range", "sheet.charts", "sheet.last_edit", "sheet.edits", "sheet.name",
            "tab.selected", "menu.open", "menu.name", "window.foreground_app")]
    return Context(app="excel", title="chart_data.xlsx - Excel", request="make a column chart",
                   facts={"selection.range": "A1", "sheet.used_range": "A1:B7", "sheet.charts": 0},
                   catalog=cat, controls=[["Insert", "tab"], ["Home", "tab"],
                                          ["Insert Column or Bar Chart", "split_button"]],
                   recipes=[{"id": "excel_chart", "title": "Make a column chart of this data"}])


def fl_ctx():
    keys = ("view.visible", "view.focused", "view.shown", "mixer.selected", "mixer.selected_name",
            "mixer.slots", "mixer.slots_used", "channel.routes", "channel.names", "channel.selected_name",
            "plugin.focused", "menu.open")
    cat = [{"key": k, "type": "x", "meaning": "", "exact": True} for k in keys]
    cat.append({"key": "reverb.param.<name>", "type": "float", "meaning": "", "exact": True})
    return Context(app="fl", title="Project_4.flp - FL Studio 2025", catalog=cat, facts={})


def test_stream_parser_yields_each_step_once_in_any_chunking():
    plan = recipe_as_answer(RECIPES_DIR / "fl_reverb.yaml")
    text = json.dumps(plan)
    for seed in range(5):
        rnd, p, i, got = random.Random(seed), StepStream(), 0, []
        while i < len(text):
            n = rnd.randint(1, 40)
            got += p.feed(text[i:i + n])
            i += n
        kinds = [k for k, _ in got]
        assert kinds[0] == "header" and kinds.count("header") == 1
        assert [o["id"] for k, o in got if k == "step"] == [s["id"] for s in plan["steps"]]
        header = got[0][1]
        assert header["title"] == plan["title"] and header["params"] == plan["params"]


def test_hand_recipes_pass_the_checks():
    for ctx, name in ((excel_ctx(), "excel_chart.yaml"), (fl_ctx(), "fl_reverb.yaml")):
        res = check(recipe_as_answer(RECIPES_DIR / name), ctx)
        assert not res.errors, res.summary()
        assert all(s.check == "local" for s in res.recipe.steps)


def test_checks_catch_bad_plans():
    ctx = excel_ctx()
    plan = recipe_as_answer(RECIPES_DIR / "excel_chart.yaml")
    plan["steps"][0]["done_when"] = "selection.cells == $data_range"      # no such fact
    plan["steps"][1]["done_when"] = "tab.selected = 'Insert'"               # not a condition
    plan["steps"][2]["done_when"] = ""                                       # screenshot check
    plan["steps"][3]["target"]["label"] = "{missing}"
    plan["steps"][3]["caption"] = "Pick {chart_kind}"
    res = check(plan, ctx)
    text = res.summary()
    assert "unknown fact 'selection.cells'" in text
    assert "step 2" in text and any(i.where == "step 2" and i.level == "error" for i in res.issues)
    assert res.recipe.steps[2].check == "model" and not res.recipe.steps[2].hold
    assert "caption uses unknown {chart_kind}" in text


def test_fl_targets_must_name_a_panel_and_questions_need_choices():
    plan = recipe_as_answer(RECIPES_DIR / "fl_reverb.yaml")
    plan["steps"][0]["target"]["within"] = "somewhere"
    assert any("needs a panel" in i.what for i in check(plan, fl_ctx()).errors)
    q = {"kind": "question", "question": "Which track?", "choices": ["Piano"]}
    assert check(q, fl_ctx()).errors
    assert not check({"kind": "recipe", "recipe": "excel_chart"}, excel_ctx()).errors


def test_instructions_are_stable_and_schema_orders_steps_after_the_header():
    assert system_prompt() == system_prompt()                 # cacheable: no per-call text
    order = list(PLAN_SCHEMA["properties"])
    assert order.index("steps") > order.index("params") > order.index("kind")


def test_a_step_already_true_before_the_user_acts_is_rejected():
    # Sonnet's currency plan ended on `menu.open == False`, true before any menu opened (Codex)
    ctx = excel_ctx()
    ctx.facts["menu.open"] = False
    plan = recipe_as_answer(RECIPES_DIR / "excel_chart.yaml")
    plan["steps"][3]["done_when"] = "menu.open == False"
    res = check(plan, ctx)
    assert any(i.where == "step 4" and i.level == "error" and "already true" in i.what for i in res.issues)


def test_contains_is_exact_and_contains_text_is_the_explicit_loose_match():
    from gnomon.engine.conditions import Condition, Context as C
    ctx = C({"mixer.slots": ["Fruity Delay 1", None], "view.visible": ["mixer"]})
    assert not Condition('contains(mixer.slots, "Fruity Delay 3")')(ctx)   # picked a different delay
    assert not Condition('contains(mixer.slots, "Delay")')(ctx)
    assert Condition('contains(mixer.slots, "fruity delay 1")')(ctx)       # case doesn't matter
    assert Condition('contains_text(mixer.slots, "delay")')(ctx)           # any delay, on purpose
    assert Condition('"mixer" in view.visible')(ctx)
