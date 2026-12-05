"""Failure Matrix rows tested end to end at the real Planner -> PlanSession interface
(evaluation/failure-matrix.md). A fake Anthropic client stands in for the API, so each failure is
injected exactly where the live one happens; the rest is the shipped code. No key, no app.

For each: what the user sees (the Outcome the card shows), what reaches the engine (nothing
wrong may), and what is spent (the ledger).
"""
import json
from types import SimpleNamespace as NS

import anthropic
import httpx2 as httpx
import pytest

from gnomon.brain import planner as planner_mod
from gnomon.brain.prompt import recipe_as_answer, system_prompt
from gnomon.brain.session import PlanSession
from gnomon.engine.recipe import RECIPES_DIR, load_all

from test_brain import excel_ctx

REQ = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
GOOD = json.dumps(recipe_as_answer(RECIPES_DIR / "excel_chart.yaml"))


def rate_limited():
    return anthropic.RateLimitError("rate limited", response=httpx.Response(429, request=REQ), body=None)


def overloaded():
    return anthropic.APIStatusError("overloaded", response=httpx.Response(529, request=REQ), body=None)


class Stream:
    def __init__(self, raw, stop="end_turn", chunk=23):
        self.raw, self.stop, self.chunk = raw, stop, chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        yield NS(type="message_start")
        for i in range(0, len(self.raw), self.chunk):
            yield NS(type="content_block_delta", delta=NS(type="text_delta", text=self.raw[i:i + self.chunk]))

    def get_final_message(self):
        return NS(stop_reason=self.stop, model="claude-opus-5-5", content=[NS(type="text", text=self.raw)],
                  usage=NS(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0,
                           cache_creation_input_tokens=0, speed=None))


class FakeClient:
    """Each call takes the next scripted answer: an exception to raise, or a Stream."""

    def __init__(self, *script):
        self.script, self.requests = list(script), []
        self.messages = self.beta = self
        self.beta.messages = self

    def stream(self, **req):
        self.requests.append(req)
        nxt = self.script.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    p = tmp_path / "spend.jsonl"
    monkeypatch.setattr(planner_mod, "LEDGER", p)
    return p


def planner(client, name="opus_fast"):
    p = object.__new__(planner_mod.Planner)
    p.anthropic, p.client, p.name, p.cfg = anthropic, client, name, planner_mod.MODELS[name]
    p.budget, p.system = 100.0, system_prompt()
    return p


def run(client):
    sent, events = [], []
    s = PlanSession(planner(client), load_all(), lambda k, o: sent.append((k, o)),
                    record=lambda k, **d: events.append((k, d)))
    return s.run(excel_ctx()), sent, events


def spent(ledger):
    return sum(json.loads(l)["cost"] for l in ledger.read_text().splitlines()) if ledger.exists() else 0.0


def test_fast_mode_rate_limit_falls_back_to_standard_speed_and_the_plan_runs(ledger):
    client = FakeClient(rate_limited(), Stream(GOOD))
    out, sent, _ = run(client)
    assert planner_mod.MODELS["opus_fast"].get("speed"), "the setting under test uses fast mode"
    assert "speed" in client.requests[0] and "speed" not in client.requests[1]
    assert out.kind == "plan" and out.timings_ms.get("fell_back_to_standard") == 1.0
    assert sent[-1][1].partial is False and len(sent[-1][1].steps) == 4


@pytest.mark.parametrize("error, shown", [
    (overloaded(), "529"),
    (anthropic.APIConnectionError(request=REQ), "connection"),
])
def test_api_errors_reach_the_user_and_nothing_reaches_the_engine_or_the_ledger(ledger, error, shown):
    out, sent, _ = run(FakeClient(error))
    assert out.kind == "error" and shown in out.error      # the card: "Couldn't plan that" + reason
    assert sent == [] and spent(ledger) == 0


def test_malformed_json_is_an_error_not_a_crash_and_is_still_paid_for(ledger):
    out, sent, _ = run(FakeClient(Stream('{"kind": "plan", "title": "Chart", "steps": [ {"id": ')))
    assert out.kind == "error" and out.error.startswith("bad JSON")
    assert sent == [] and spent(ledger) > 0                 # the failed call is counted in cost


def test_a_plan_cut_off_mid_stream_keeps_the_steps_already_shown(ledger):
    """max_tokens after two complete steps: those two were checked and shown while streaming;
    the user keeps them (no half step), and the card reports the cut."""
    cut = GOOD[:GOOD.index('"id"', GOOD.index('"id"', GOOD.index('"steps"')) + 1) + 2]
    out, sent, events = run(FakeClient(Stream(cut, stop="max_tokens")))
    assert out.kind == "error" and "max_tokens" in out.error
    shown = [o for k, o in sent if k == "plan"]
    assert shown and all(len(s.steps) <= 2 for s in shown)


def test_a_refusal_is_reported_not_run(ledger):
    out, sent, _ = run(FakeClient(Stream("", stop="refusal")))
    assert out.kind == "error" and out.error == "refusal" and sent == []
