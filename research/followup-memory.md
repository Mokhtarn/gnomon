# Follow-up memory: design and first check (2026-12-03)

Decision 95 in `docs/DECISIONS.md`. Code: `gnomon/src/gnomon/brain/memory.py`. Tests: `gnomon/tests/test_followups.py`. Live check: `gnomon/src/gnomon/lab/followups_check.py`. Results: `gnomon/src/gnomon/lab/followups_results/*.jsonl`.

## The problem

Before this change, every request was planned from scratch: the planner saw the screenshot and the current facts, but not the previous request. Follow-ups that point at earlier work had no referent: "do the same for B1", "undo that", "make it bigger", and a correction typed during a task ("no, blue").

## The design

- **One episode per request.** Each episode holds:
  - the request text;
  - how it ended: finished, stopped at step k of n, interrupted by the next request, ended with a note, or couldn't plan;
  - the captions of the steps the user did, merged across re-plans;
  - the facts that changed, as before → after;
  - where the selection was afterwards.
- **What drives it:**
  - `begin` and `drop`/`end` are called by `app.py`: on submit, on a question, on a planning error, and on Stop before a plan arrives;
  - `follow` is called by the engine's own `step`, `task_stop` and `task_done` records.
- **Scope:**
  - same app key and same window (one document);
  - finished within 15 minutes;
  - at most 3 episodes shown;
  - at most 12 changed facts, each value cut to 60 characters;
  - mouse, window, menu, tab, focus and plan-read keys are never counted as changes;
  - for a list fact, only the positions that changed are shown (`mixer.slots[3]`).
- **Where it goes:**
  - in the per-request text, after the controls, as "Earlier in this session…";
  - it stays out of the cached system blocks;
  - a fixed "# Earlier requests" section in the planner instructions says how to use it. In particular, an undo plan's `goal_when` checks the before values.
- **Privacy:** episodes live in memory only and are lost when Gnomon quits. The block sent to the planner is also written to the run log (`earlier` events).

## Offline tests (no key, no Office, any OS)

`cd gnomon && python -m pytest tests/test_followups.py`: 12 tests, all passing. The whole suite has 103 tests, all passing on Windows and with the Windows libraries blocked. The tests cover:
- the change list and noise filtering;
- the text block;
- scope by window, by app and by time;
- interrupting a running task;
- dropping an episode on a question;
- merging steps across re-plans;
- the cap of 3 episodes;
- the instructions section;
- two tests with the real engine driving the memory (a finished plan, and a Stop mid-plan).

## Live check: five follow-ups, real planner

**Conditions:**
- Opus 5.5 in fast mode, the production planner;
- the saved Excel context `lab/contexts/excel_sales` (Sales sheet, A1:B7), with today's Excel fact list;
- facts set to the state after the earlier request;
- **no screenshot**, to keep cost down;
- one run per case, on 2026-12-03.
- Each earlier request was built through `SessionMemory`, so the block tested is the one the app sends.

**Scoring:** a case passes when the plan's conditions show the reference was understood (tests in `CASES`). A hand-verified recipe counts when it does what was asked. Rescore with no key: `python -m gnomon.lab.followups_check --rescore`.

| Case | Earlier request (how it ended) | Follow-up | Plan | Pass |
|---|---|---|---|---|
| same_for_b1 | make A1 bold and size 14 (finished) | do the same for B1 | Select B1 / Click Bold / Set Font Size to 14; goal `read.b1_bold == True and read.b1_size == 14` | yes |
| undo | fill A1 yellow (finished) | undo that | Click Undo; goal `read.a1_pattern == -4142` (no fill) | yes |
| bigger | make A1 size 14 (finished) | make it bigger | Select A1 / Click Increase Font Size; goal `selection.range == "A1" and selection.size > 14` | yes |
| no_blue | fill A1 red (interrupted at step 2 of 3) | no, blue | Select cell A1 / Open the Fill Color arrow / Pick Blue; goal `selection.fill == "#0070C0"` | yes |
| unrelated (control) | make A1 bold (finished) | make a column chart of the sales | the hand-verified `excel_chart` recipe; ignores the earlier request | yes |

**Result: 5 of 5.**
- **Cost:** $0.255 in total. The first plan cost $0.127 because it wrote the new instructions to the cache; the other four cost $0.02–0.04 each.
- **Time to step 1:** 0.8–2.7 s.

## Caveats

- **The pass tests were corrected after the first run.** Three tests rejected correct plans:
  - the undo plan checked the fill through a plan-declared read (`ColorIndex == -4142`), not the `selection.fill` fact;
  - "bigger" used `> 14`, which my pattern missed;
  - the control case answered with a recipe, which the test didn't accept.
  - All three were widened to accept those forms, and all saved results were rescored. No plan was rerun to get a pass. The raw plans are in the results files and can be checked by hand.
- **n = 5, one run each, one app, no screenshot.** This shows the mechanism works. It does not measure a success rate.
- **Comparison without memory, 2026-12-05.** The same five follow-ups on the code as it stood that day, without the block, scored **2/5**; with memory, **5/5**. Without memory: "undo that" and "make it bigger" got wrong conditions, and "no, blue" got a question ("What should be blue?"). Cost: $0.144 without the block against $0.199 with it. Raw files: `followups_results/20261205-223159.jsonl` (memory) and `20261205-223214-nomemory.jsonl`.
- **The plans were not followed live.** Whether "Click Undo" really leaves A1 with no fill depends on the fill being the user's last action, which the instructions require.
