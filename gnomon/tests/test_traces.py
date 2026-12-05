"""The trace summary on the committed, scrubbed traces (evaluation/traces): each trace's outcome
is read from the engine's own events, the way EVALUATION.md reports them. No app or key needed."""
from pathlib import Path

from gnomon.lab.traces import attempts, summary

TRACES = Path(__file__).resolve().parents[2] / "evaluation" / "traces"


def one(name):
    rows = attempts(TRACES / name)
    return {a.request.split(" (")[0][:30]: a for a in rows}


def test_success_trace_completes_with_goal_check():
    a = one("fl-synth-success")["continue with synth somhow"]
    assert a.app == "fl" and a.outcome == "done" and a.goal_ok is True
    assert a.steps == 4 and a.first_step_s < 2.5 and a.cost < 0.15


def test_failure_trace_shows_vision_misses_and_the_side_question():
    a = next(iter(one("fl-smigen-boom-failure").values()))
    assert a.vision_calls > a.vision_found            # "Smigen Boom" below the fold: not found
    assert a.side_questions == 1 and a.mistakes == 1  # "where do i find..." and the Sampler false alarm


def test_spend_cap_trace_is_an_attempt_with_no_plan():
    a = one("spend-cap-silent-failure")["add a soft synth"]
    assert a.outcome == "no plan" and a.cost == 0 and a.model_calls == 0


def test_summary_counts_failed_attempts_in_cost_per_task():
    rows = [a for d in sorted(TRACES.iterdir()) if d.is_dir() for a in attempts(d)]
    lines = "\n".join(summary(rows))
    done = sum(a.outcome == "done" for a in rows)
    assert f"all cost / {done} done" in lines and len(rows) > done
