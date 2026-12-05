"""A request end to end with a fake planner: streaming into the engine, recipes, questions, repair."""
import copy
import json

from gnomon.brain.planner import PlanResult, StepStream
from gnomon.brain.prompt import recipe_as_answer
from gnomon.brain.session import PlanSession
from gnomon.engine.recipe import RECIPES_DIR, load_all

from test_brain import excel_ctx


class FakePlanner:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def plan(self, ctx, on_event=None, repair=None):
        self.calls.append(repair)
        plan = self.answers.pop(0)
        raw = json.dumps(plan)
        if on_event:
            p = StepStream()
            for i in range(0, len(raw), 17):            # stream it in chunks
                for kind, obj in p.feed(raw[i:i + 17]):
                    on_event(kind, obj, float(i))
        return PlanResult(model="fake", plan=plan, raw=raw)


def run(*answers):
    sent = []
    s = PlanSession(FakePlanner(*answers), load_all(), lambda kind, obj: sent.append((kind, obj)))
    return s, s.run(excel_ctx()), sent


def test_steps_reach_the_engine_while_streaming_then_the_final_plan():
    plan = recipe_as_answer(RECIPES_DIR / "excel_chart.yaml")
    s, out, sent = run(plan)
    assert out.kind == "plan" and not out.repaired
    partial = [o for k, o in sent if o.partial]
    assert [len(r.steps) for r in partial] == [1, 2, 3, 4]       # one engine update per arriving step
    assert sent[-1][1].partial is False and len(sent[-1][1].steps) == 4


def test_recipe_and_question_answers():
    s, out, sent = run({"kind": "recipe", "recipe": "excel_chart", "question": "", "choices": [],
                        "title": "", "params": [], "watch": [], "steps": [], "mistakes": [], "recap": ""})
    assert out.kind == "recipe" and [(k, o.id) for k, o in sent] == [("start", "excel_chart")]
    s, out, sent = run({"kind": "question", "question": "Which column?", "choices": ["Sales", "Month"],
                        "recipe": "", "title": "", "params": [], "watch": [], "steps": [], "mistakes": [],
                        "recap": ""})
    assert out.kind == "question" and out.choices == ["Sales", "Month"] and sent == []


def test_a_plan_with_errors_gets_one_repair_round():
    good = recipe_as_answer(RECIPES_DIR / "excel_chart.yaml")
    bad = copy.deepcopy(good)
    bad["steps"][1]["done_when"] = "ribbon.tab == 'Insert'"                # unknown fact
    planner = FakePlanner(bad, good)
    sent = []
    out = PlanSession(planner, load_all(), lambda k, o: sent.append((k, o))).run(excel_ctx())
    assert out.repaired and planner.calls[1] is not None
    assert any("unknown fact 'ribbon.tab'" in p for p in planner.calls[1][1])
    assert sent[-1][1].steps[1].check == "local"                            # the fixed step


def test_spend_cap_stops_the_call_and_the_user_sees_why(tmp_path, monkeypatch):
    """Failure Matrix "Spend cap reached": the real Planner's cap check runs before any API call;
    the session turns it into an error outcome (the card shows "Couldn't plan that" and the reason)
    instead of the planning thread dying silently. Nothing reaches the engine."""
    from gnomon.brain import planner as planner_mod

    ledger = tmp_path / "spend.jsonl"
    ledger.write_text(json.dumps({"cost": 2.0}) + "\n", encoding="utf-8")
    monkeypatch.setattr(planner_mod, "LEDGER", ledger)

    class NoCalls:                                    # any API call fails the test
        def __getattr__(self, name):
            raise AssertionError("the API was called past the cap")

    p = object.__new__(planner_mod.Planner)           # no key needed: the cap check comes first
    p.budget, p.client, p.name = 1.0, NoCalls(), "opus_fast"
    sent, events = [], []
    s = PlanSession(p, load_all(), lambda k, o: sent.append((k, o)), record=lambda k, **d: events.append(k))
    out = s.run(excel_ctx())
    assert out.kind == "error" and out.error.startswith("Spending cap reached")
    assert "GNOMON_BUDGET" in out.error
    assert sent == [] and "budget_exceeded" in events
