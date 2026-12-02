"""Live run 2 fixes: plan-declared reads (decision 79), Reroute instead of quiet re-plans
(decision 77), no screenshot checks while a menu is open (decision 78), clean reasons."""
import pytest

from gnomon.brain.checks import check
from gnomon.brain.verify import clean_say
from gnomon.core.reads import ReadError, evaluate, parse
from gnomon.engine.engine import SETTLE_S

from test_facts import _sum_ctx, _sum_plan
from test_goal import TYPE, SEL, plan, setup, type_sum
from test_engine_plan import change


def test_read_paths_are_property_reads_and_lookups_only():
    r = parse("excel", "bottom", 'ActiveSheet.Range("A8:B8").Borders(9).LineStyle')
    assert r.steps == (("attr", "ActiveSheet"), ("call", "Range", ("A8:B8",)), ("call", "Borders", (9,)),
                       ("attr", "LineStyle"))
    assert parse("excel", "x", 'Range("B1").ColumnWidth').steps[0] == ("call", "Range", ("B1",))
    assert parse("word", "sa", "ActiveDocument.Paragraphs(3).SpaceAfter")
    for bad, why in [('ActiveSheet.Range("A1").Delete', "acts on the app"),
                     ('ActiveSheet.Range("A1").Select', "acts on the app"),
                     ("ActiveWorkbook.Save", "acts on the app"),
                     ('ActiveSheet.Range("A1").ClearContents', "acts on the app"),
                     ('ActiveSheet.Evaluate("1+1")', "isn't an allowed lookup"),
                     ('ActiveSheet.Foo("A1")', "isn't an allowed lookup"),
                     ("os.system", "must start at"),
                     ('ActiveSheet.Range(name="A1")', "keyword"),
                     ('ActiveSheet.Range(ActiveCell.Address)', "text or numbers"),
                     ("ActiveSheet.Name + 'x'", "not allowed")]:
        with pytest.raises(ReadError, match=why):
            parse("excel", "n", bad)
    with pytest.raises(ReadError, match="no object model"):
        parse("fl", "n", "mixer.track")


def test_evaluate_walks_the_path_and_returns_plain_values_only():
    class Border:
        LineStyle = -4119

    class Rng:
        def Borders(self, i):
            assert i == 9
            return Border()

    class Sheet:
        Name = "Sales"

        def Range(self, a):
            assert a == "A8:B8"
            return Rng()

    class App:
        ActiveSheet = Sheet()

    assert evaluate(App(), parse("excel", "b", 'ActiveSheet.Range("A8:B8").Borders(9).LineStyle')) == -4119
    with pytest.raises(ReadError, match="object, not a value"):
        evaluate(App(), parse("excel", "b", 'ActiveSheet.Range("A8:B8")'))


def test_checks_know_declared_reads_and_reject_bad_ones():
    ctx = _sum_ctx()
    p = _sum_plan('last_edit.value == 8350')
    p["reads"] = [{"name": "bottom", "path": 'ActiveSheet.Range("B8").Borders(9).LineStyle'}]
    p["steps"][0]["done_when"] = "read.bottom == -4119"
    res = check(p, ctx)
    assert not res.errors and res.recipe.steps[0].check == "local"
    assert res.recipe.reads == {"bottom": 'ActiveSheet.Range("B8").Borders(9).LineStyle'}
    p["steps"][0]["done_when"] = "read.other == 1"                       # not declared
    assert any("unknown fact 'read.other'" in i.what for i in check(p, ctx).errors)
    p["reads"] = [{"name": "bad", "path": 'ActiveSheet.Range("B8").Delete'}]
    assert any(i.where == "reads" for i in check(p, ctx).errors)


def test_the_engine_hands_reads_to_the_app_and_clears_them_at_the_end():
    eng, stage, clock, c = setup()
    seen = []
    eng.on_reads = lambda reads: seen.append(dict(reads))
    eng.on_start(plan([TYPE], reads={"bottom": 'ActiveSheet.Range("B8").Borders(9).LineStyle'},
                      goal_when="last_edit.value == 8350"))
    type_sum(eng, clock, value=8350)
    assert eng.mode == "done"
    assert seen == [{"bottom": 'ActiveSheet.Range("B8").Borders(9).LineStyle'}, {}]


def test_a_screenshot_step_isnt_assumed_done_while_a_menu_is_open():
    eng, stage, clock, c = setup()
    pick = {"id": "border", "caption": "Pick a border", "done_when": "False", "check": "model", "hold": False}
    eng.on_start(plan([SEL, pick], goal_check="model"))
    change(eng, clock, selection__range="B8")
    eng.on_input("click", clock.t)                     # opens the dropdown
    change(eng, clock, menu__open=True)
    clock.t += SETTLE_S + 1.0                          # looking for the item
    eng.tick(clock.t)
    assert eng.step.id == "border" and c.goal == []
    change(eng, clock, menu__open=False)               # picked it
    eng.on_input("click", clock.t)
    clock.t += SETTLE_S + 0.01
    eng.tick(clock.t)
    assert eng.mode == "checking" and len(c.goal) == 1


def test_the_goal_check_waits_for_an_open_menu():
    eng, stage, clock, c = setup()
    eng.on_change(__import__("gnomon.core.types", fromlist=["Change"]).Change(t=clock.t, changed={"menu.open": True}))
    eng.on_start(plan([TYPE], goal_check="model"))
    type_sum(eng, clock)
    assert eng.mode == "checking" and c.goal == []
    change(eng, clock, menu__open=False)
    clock.t += 0.1
    eng.tick(clock.t)
    assert len(c.goal) == 1


def test_reroute_asks_for_a_new_plan_and_resume_keeps_the_old_one():
    eng, stage, clock, c = setup()
    eng.on_start(plan([SEL, TYPE], watch=["sheet.name"]))
    change(eng, clock, sheet__name="Sheet2")
    assert eng.detour == "sheet.name" and stage.views[-1]["amber"]
    eng.on_resume()
    assert eng.mode == "step" and eng.detour is None and c.cont == []
    change(eng, clock, sheet__name="Sheet3")
    eng.on_reroute()
    assert eng.mode == "checking" and stage.views[-1]["caption"] == "Finding a new route"
    assert c.cont == [("reroute", "sheet.name is now 'Sheet3'")]
    eng.on_plan(plan([TYPE], rid="p2"))
    assert eng.mode == "step" and eng.step.id == "type"


def test_reroute_without_a_planner_carries_on():
    eng, stage, clock, c = setup(cont_ok=False)
    eng.on_start(plan([SEL, TYPE], watch=["sheet.name"]))
    change(eng, clock, sheet__name="Sheet2")
    eng.on_reroute()
    assert eng.mode == "step" and eng.step.id == "sel"


def test_reasons_are_one_clean_sentence():
    junk = ("The Borders menu is still open; choose 'Top and Double Bottom Border' to finish the total "
            "styling.sorry, not applied yet.\n\n")
    assert clean_say(junk).endswith("total styling.")
    assert clean_say("B8 is empty. Type the formula.") == "B8 is empty."
    assert clean_say("Value is 8.35 in B8 now") == "Value is 8.35 in B8 now"
    assert len(clean_say("word " * 60)) <= 120
