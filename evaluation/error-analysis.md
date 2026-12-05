# Error analysis and regression (criterion 11)

Sources:
- **A:** Codex's independent, blind evaluation: 72 plans from 6 model settings on 12 unseen requests, 28 flagged bad ([research/codex-eval/report.md](../research/codex-eval/report.md), "Every bad plan").
- **B:** the friend's live test of Excel and FL, run `20261205-024531`, 7 problems reported.
- **C:** every logged live run (the 34 runs in [trace-summary-all-runs.md](trace-summary-all-runs.md)).

## 1. Grouped by consequence for the user (most severe first)

Each of A's 28 flagged plans is counted once, under its most severe consequence. The grouping is Claude's reading of Codex's deductions, not Codex's own.

| Consequence | What happens to the user | Examples | Count |
|---|---|---|---|
| **False "done"** | Gnomon says the task is finished when it isn't. The worst case: the user stops trusting the result, or doesn't notice | A step condition already true before the user acts (`menu.open == False` after the selection), so the plan "completes" before the formatting is applied | A: 2 of 28 (Sonnet, Sonnet + thinking) |
| **Stall** | The right action is done, but the step never advances; the user is stuck on a step they finished | `sheet.last_edit == "B8"` while the adapter reported `B8#1` (both Opus settings); `changed(sheet.last_edit)` from a None baseline (both Sonnet settings); held selections that break when the user moves on (5 heading plans); "Total" compared case-sensitively (B) | A: 11 of 28; B: 1 |
| **Missing route** | The user can't find what the step points at | The hidden Channel Rack never opened (8 FL plans); "Smigen Boom" below the fold of FL's Browser, 48 s with no ring (B); the style gallery not located (B); Piano Roll and drum steps with no area (B) | A: 8; B: 3 |
| **Misleading text** | The step says something wrong, but the user can recover | A wrong claim about Currency decimals (2 Haiku plans); a typed font name with no Enter (2); the false "That's another sound" while FL names a loading sample "Sampler" (B, C) | A: 5; B/C: 1 known |
| **Caught before the user** | The local checks reject the step, and the repair round or the user never sees it | An FL target with no allowed panel (2); an invented fact `selection.format` (2) | A: 2 (plus caught parts of others) |

## 2. Agent mistake, tool fault or data fault?

The records (plan JSON, the adapter's facts at each step, the engine's events) tell them apart. For a stall, compare what the plan's condition expected with the fact values the adapter actually reported (`change` events in the trace).

| Cause | Definition | Cases | Fix |
|---|---|---|---|
| **Tool (adapter) fault** | The adapter reported something misleading or less useful than it should | `sheet.last_edit` = `B8#1` (an internal tag leaked into a fact); "Total" compared case-sensitively; no area for Piano Roll and drum steps; the "Sampler" name during loading | Adapter reports the plain address (`22107c2`); text `==` ignores case and edge spaces (#112); FL panels as areas (#111, #112). Sampler: **not fixed** |
| **Agent (model) mistake** | The model wrote a plan that the facts couldn't support: a wrong condition, a missing prerequisite | Already-true conditions; held selections; missing Channel Rack step; no Enter after typing | A local check for steps already true (`22107c2`, `brain/checks.py`); prompt rules: navigate first, open panels, give areas (#112); an FL primer (#107) |
| **Data fault** | Hand-written material given to the model was wrong | The hand-verified FL reverb recipe: its main route selected Sampler, not the piano, and had no Rack-opening step (Codex, request 05: the same 68/100 for every model that used it) | Recipe kept for the demo path; the planner now writes FL plans itself, with the primer |
| **Pointing (vision) limit** | The control exists but isn't on screen | "Smigen Boom" below the fold | A re-look after each scroll plus folder-by-folder steps (#112); **live retest pending** ([USER_TASKS.md](USER_TASKS.md) §6) |

## 3. Testing the fixes on more cases, and the regression rerun

- **The rerun:** the same 12 requests from A, on the code as it stood on 12-05 (`0b28f71`), all 6 settings: 72 plans, $1.43 ([research/eval-rerun-2026-12-05.md](../research/eval-rerun-2026-12-05.md)).
  - **B8 stall, fixed:** today's Opus-fast plan uses the same condition, `sheet.last_edit == "B8"`, and it now completes, because the adapter reports the plain address.
  - **False "done" (already-true conditions), caught:** the local check now catches it, so it can't reach the user. Opus fast's 2 failed plans of 12 are both this kind, and both are caught before the user sees the plan (they go to the repair round).
- **Remaining failure frequency** (first try, before the repair round; local checks only, not blind quality):

| Setting | Passed checks first try /12 |
|---|---:|
| Haiku 5.5 | 9 |
| Sonnet 5.5 | 8 |
| Opus 5.5 | 10 |
| Opus 5.5 fast (shipped) | 10 |

- **The rerun is a regression set, not a fresh one.** Those 12 requests were used to find these bugs. The held-out check is [fresh-cases.md](fresh-cases.md), frozen before it was run.
- **Live, across all logged runs** (C): **37 tasks done of 61 started**; 24 were stopped before the end. A stop isn't always a failure: during testing the user often stopped a task on purpose to try the next one, and the logs don't record why. Read 61% as a lower bound on completion during development, not as a success rate. Completion by app: Excel 19/32, FL 16/27, Word 2/2.
- **Guards against these coming back:** each fix above has a test (`tests/test_friend_fixes.py` for #112; `tests/test_brain.py::test_a_step_already_true_before_the_user_acts_is_rejected`). Two of them are shown to catch a deliberate break ([broken-contract.md](broken-contract.md)).

## 4. What remains (severity)

| Remaining | Severity | Frequency seen |
|---|---|---|
| A false "That's another sound" while FL loads a sample | Low: the text disappears in 0.1 s | Several times in FL runs |
| Excel reads go empty on a second busy code | Medium: a step can stall while Excel is busy | Seen once (12-05) |
| The Excel ring blinks while a cell is being edited | Low: cosmetic | Every Excel typing step |
| Repeated screenshot checks when a step goes back again and again | Low for the user; costs ~0.45 ¢ each | Once (run `20261205-040514`) |
