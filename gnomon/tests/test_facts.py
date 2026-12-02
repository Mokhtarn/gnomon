"""Richer facts (decision 69): Excel value conversion, the plan checks for goals and look
steps, and the planner's cached fact-list block."""
import datetime as dt

from gnomon.adapters.office_excel import ExcelAdapter, _a1, color_hex, plain
from gnomon.adapters.office_word import WordAdapter, color_hex as word_color
from gnomon.brain.checks import check
from gnomon.brain.planner import system_blocks
from gnomon.brain.prompt import PLAN_SCHEMA, recipe_as_answer, system_prompt
from gnomon.brain.session import PlanSession
from gnomon.engine.recipe import RECIPES_DIR

from test_brain import excel_ctx


def test_excel_values_come_out_plain():
    assert plain(-2146826259) == "#NAME?"                 # 0x800A07ED
    assert plain(-2146826281) == "#DIV/0!"
    assert plain(210.0) == 210 and isinstance(plain(210.0), int)
    assert plain(0.15) == 0.15 and plain("Sales") == "Sales" and plain(None) is None and plain(True) is True
    assert plain(dt.datetime(2026, 12, 2)) == "2026-12-02"
    assert plain(-5) == -5                                # an ordinary negative number stays one


def test_colours_and_addresses():
    assert color_hex(255) == "#FF0000" and color_hex(65535) == "#FFFF00" and color_hex(None) is None
    assert word_color(-16777216) == "auto" and word_color(0) == "#000000" and word_color(9999999) is None
    assert _a1(8, 2) == "B8" and _a1(1, 27) == "AA1" and _a1(3, 52) == "AZ3"


def test_word_paragraph_texts_come_from_one_read():
    from gnomon.adapters.office_word import first_paragraphs
    text = "Title\rBody text here\rCell A\r\x07Cell B\r\x07\rLast"
    assert first_paragraphs(text, 3) == ["Title", "Body text here", "Cell A"]
    assert first_paragraphs("x" * 100 + "\rb", 2, chars=60) == ["x" * 60, "b"]


def test_new_facts_are_described_and_known_to_the_checks():
    keys = {s.key for s in ExcelAdapter().describe()}
    assert {"cell.formula", "cell.value", "last_edit.formula", "last_edit.value", "excel.busy",
            "selection.fill", "sheet.chart_types", "workbook.sheets"} <= keys
    wkeys = {s.key for s in WordAdapter().describe()}
    assert {"selection.paragraph", "selection.list", "document.saved", "document.images"} <= wkeys


def _sum_ctx():
    ctx = excel_ctx()
    ctx.catalog += [{"key": k, "type": "x", "meaning": "", "exact": True}
                    for k in ("last_edit.formula", "last_edit.value", "cell.formula")]
    ctx.facts.update({"sheet.last_edit": "", "last_edit.formula": "", "last_edit.value": None})
    return ctx


def _sum_plan(goal="", look=False):
    step = {"id": "type", "caption": "Type =SUM(B2:B7) in B8", "why": "", "hold": False, "needs": "",
            "target": {"label": "B8", "role": "range", "within": "", "hover": []}, "mistakes": [],
            "done_when": 'sheet.last_edit == "B8" and matches(last_edit.formula, "^=SUM")', "look": look}
    return {"kind": "plan", "title": "sum", "params": [], "watch": [], "steps": [step], "goal_when": goal,
            "mistakes": [], "recap": ""}


def test_goal_when_is_checked_like_a_condition():
    ctx = _sum_ctx()
    r = check(_sum_plan("last_edit.value == 210"), ctx).recipe
    assert r.goal_check == "local" and r.goal.source == "last_edit.value == 210"
    assert check(_sum_plan(""), ctx).recipe.goal_check == "model"
    bad = check(_sum_plan("cell.result == 210"), ctx)
    assert any(i.where == "goal_when" and i.level == "error" for i in bad.issues)
    assert bad.recipe.goal_check == "model"              # falls back to the screenshot check
    already = check(_sum_plan('sheet.last_edit == ""'), ctx)
    assert any(i.where == "goal_when" and "already true" in i.what for i in already.issues)
    assert check(_sum_plan("grows(sheet.charts)"), ctx).errors == []


def test_a_look_step_ends_the_plan():
    ctx = _sum_ctx()
    plan = _sum_plan("last_edit.value == 210", look=True)
    second = dict(plan["steps"][0], id="after", look=False)
    plan["steps"].append(second)
    res = check(plan, ctx)
    assert [s.id for s in res.recipe.steps] == ["type"] and res.recipe.steps[0].look
    assert res.recipe.goal_check == "none"               # the plan continues after the look
    assert any("look step" in i.what for i in res.issues)


def test_schema_and_worked_examples_carry_the_new_fields():
    assert "goal_when" in PLAN_SCHEMA["required"] and "look" in PLAN_SCHEMA["properties"]["steps"]["items"]["required"]
    order = list(PLAN_SCHEMA["properties"])
    assert order.index("goal_when") > order.index("steps")      # after the steps: step 1 isn't delayed
    ex = recipe_as_answer(RECIPES_DIR / "excel_chart.yaml")
    assert ex["goal_when"] == "grows(sheet.charts)" and all(s["look"] is False for s in ex["steps"])
    assert "goal_when" in system_prompt() and "look" in system_prompt()


def test_the_fact_list_is_a_second_cached_block_and_values_stay_per_request():
    a, b = _sum_ctx(), _sum_ctx()
    b.facts["last_edit.value"] = 210
    b.details = {"cells": {"B2": "120"}, "read_ms": {"cells": 1.0}}
    blocks_a, blocks_b = system_blocks(system_prompt(), a), system_blocks(system_prompt(), b)
    assert len(blocks_a) == 2 and all(x["cache_control"] == {"type": "ephemeral"} for x in blocks_a)
    assert blocks_a == blocks_b                           # same app: byte-identical, so it's cached
    assert "last_edit.value (x)" in blocks_a[1]["text"] and "210" not in blocks_a[1]["text"]
    text = b.to_text()
    assert "- last_edit.value = 210" in text and "cells" in text and "NOT facts" in text
    assert "read_ms" not in text


def test_continuation_requests_say_what_was_done_and_why():
    t = PlanSession.continuation("sum the sales", ["Select B8", "Type =SUM"], "goal", "B8 shows #NAME?.")
    assert t.startswith("sum the sales") and "Select B8; Type =SUM" in t and "B8 shows #NAME?." in t
    assert "see the result" in PlanSession.continuation("sum", ["Click A1"], "look")
