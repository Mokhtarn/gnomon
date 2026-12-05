# Engineering practices beyond the minimum (for the engineering bonus)

Each practice is listed with the impact it had, shown by evidence in the repo.

| Practice | Demonstrated impact | Evidence |
|---|---|---|
| **Independent, blind evaluation by a different model family**, with frozen score files (SHA-256) before unblinding | Found two real bug classes that our own tests passed: a fact (`B8#1`) that made correct plans stall, and plans whose last step was already true (a false "done"). Both fixed (`22107c2`); the 12-05 rerun shows the stall gone and the false "done" now caught before the user | [research/codex-eval/](../research/codex-eval/), [research/eval-rerun-2026-12-05.md](../research/eval-rerun-2026-12-05.md) |
| **Every live run is a trace** (every fact change, step, view, timing and model call), plus a summary tool | Located the silent spend-cap failure (run `20261205-093646`: a request with no plan, `thread_error BudgetExceeded`), fixed the same day; gives the latency and cost-per-task numbers in the report | [traces.py](../gnomon/src/gnomon/lab/traces.py), [traces/](traces/) |
| **Replay tests from real recorded sessions** (Milestone 0 FL sessions, scrubbed) | The engine is tested against what FL actually emitted (popup windows, loading names, undo), not hand-written events | `gnomon/tests/test_replay_fl.py`, `gnomon/tests/data/fl_replay/` |
| **Broken-contract check** (targeted mutation) | 6 of 6 deliberate breaks caught by their guarding tests | [broken-contract.md](broken-contract.md) |
| **A local plan checker in front of the model** | 11 live repair rounds; the already-true check turns false "done"s into repairs (2 of 12 Opus-fast plans in the rerun) | `brain/checks.py`, [error-analysis.md](error-analysis.md) |
| **Spend ledger and hard cap** | Six planner settings, 72-plan reruns and live tests were run on a ~$20 budget without overrun | `brain/planner.py`, `%LOCALAPPDATA%\Gnomon\spend.jsonl` |
| **Decision log** | 117 decisions, each with its reason, trade-off, who decided and its status; cited by number across the docs and code | [docs/DECISIONS.md](../docs/DECISIONS.md) |
| **Watchdog for a stuck app adapter** | Built after a live Excel freeze; swaps a stalled adapter for a fresh one mid-task | #96, `tests/test_watchdog.py` |
| **CI on Windows and Linux** (added 2026-12-05) | Runs the suite, the broken-contract check and the reproduction check on every push. **No regression caught yet**: it is new | `.github/workflows/tests.yml` |
