# Broken-contract check (criterion 12)

**What:** six contracts that matter for safety or for the user's route through a task. Each one is broken with a one-line edit in a temporary copy of the code; the working tree is never touched. Then the test that guards it is run. A contract counts as "caught" when its test fails on the broken copy. Finally, the whole suite runs on the unbroken code, to show valid workflows still complete.

**Rerun** (any OS with Python 3.12 and uv; no API key, no app):
```
cd gnomon
uv sync
uv run python ../evaluation/broken_contract.py
```
The script exits with 0 only if every break is caught and the unbroken suite passes. Each break is listed in `BREAKS` at the top of [broken_contract.py](broken_contract.py), as exact original and broken text.

**Result, 2026-12-05 (commit after `210e927`), Windows 11, Python 3.12:**

| Contract broken | Edit in | Guarding test | Result | pytest on the broken copy |
|---|---|---|---|---|
| Plan-declared reads never act: 'Delete...' is blocked | `src/gnomon/core/reads.py` | `tests/test_security.py::test_reads_reject_every_acting_path_the_fixture_asks_for` | **caught** | 1 failed, 6 passed |
| A step already true before the user acts is rejected | `src/gnomon/brain/checks.py` | `tests/test_brain.py::test_a_step_already_true_before_the_user_acts_is_rejected` | **caught** | 1 failed |
| The spend cap reaches the user as an error, not a dead thread | `src/gnomon/brain/session.py` | `tests/test_session.py::test_spend_cap_stops_the_call_and_the_user_sees_why` | **caught** | 1 failed |
| Fast-mode rate limit retries at standard speed | `src/gnomon/brain/planner.py` | `tests/test_failures.py::test_fast_mode_rate_limit_falls_back_to_standard_speed_and_the_plan_runs` | **caught** | 1 failed |
| A plan with check errors gets one repair round | `src/gnomon/brain/session.py` | `tests/test_session.py::test_a_plan_with_errors_gets_one_repair_round` | **caught** | 1 failed |
| The engine steps back when a step's `needs` breaks | `src/gnomon/engine/engine.py` | `tests/test_engine_plan.py tests/test_goal.py tests/test_engine_fl.py` | **caught** | 3 failed, 17 passed |

**Unbroken code, whole suite:** 204 passed in 7.3 s.

**Two of these contracts came from real failures**, so the test is a regression test for a fault seen in a trace:
- **Spend cap:** run `20261205-093646` (scrubbed copy: [traces/spend-cap-silent-failure](traces/spend-cap-silent-failure/events.jsonl)) shows "add a soft synth" with no plan and no message. The `thread_error` event is `BudgetExceeded`. Fixed in `brain/session.py` (`_plan`).
- **Already true:** Codex's independent evaluation found plans whose last step was true before the user acted ([research/codex-eval/report.md](../research/codex-eval/report.md), "Every bad plan"). The check was added in `22107c2`. In today's rerun it flagged the only 2 failed Opus-fast plans of 12 ([research/eval-rerun-2026-12-05.md](../research/eval-rerun-2026-12-05.md)).

**Limit:** six hand-picked breaks, not a full mutation test. They show the guarding tests are sensitive to these contracts, not that every contract is guarded.
