# A two-hour review of Gnomon

You said you'd spend up to two hours, judge usefulness, depth and trust, and try a fresh case or challenge an assumption. This is a suggested route through those two hours. Every stop gives a command or a file, and what you should see. Skip whatever you like.

**The one-line claim:** Gnomon points at the next control in a pro app and moves on the moment the user has done it. It knows the step is done from the app's own state, not from a screenshot. A step takes ~50 ms instead of ~2 s, and Gnomon never touches the user's work.

## 0:00–0:10 · What and why

- [README.md](README.md): what it is, a representative case, and where it fails.
- [REPORT.md](REPORT.md) §1–3: the user, today's workflow, and the results table.
- [presentation/Gnomon.pptx](presentation/Gnomon.pptx): the slides from the 5 December session.

## 0:10–0:25 · Trust: rerun everything offline (any OS, no key)

```
git clone <this repo> && cd <repo>/gnomon
uv sync
uv run python ../evaluation/reproduce.py
```
**Expected:** `6/6 match`. That covers:
- the whole suite: 207 tests on Windows; 189 plus 12 skipped elsewhere;
- the failure and security tests;
- the trace numbers in the report;
- six contracts deliberately broken, each caught by its test.

The same runs on every push in CI (`.github/workflows/tests.yml`, Windows and Linux).

## 0:25–0:55 · Try a fresh case yourself

**Option A: any request, on any OS, in 2 seconds (needs an Anthropic key; ~$0.05 a request).** Put the key in `gnomon/.env` as `ANTHROPIC_API_KEY=...`.
```
uv run python -m gnomon.lab.try_request "your own request here"                       # Excel, chart_data.xlsx
uv run python -m gnomon.lab.try_request --context word_report "your request"          # Word, report.docx
uv run python -m gnomon.lab.try_request --context fl_project4 "your request"          # FL Studio
```
- **What it does:** the real planner plans your request against a saved screenshot and facts of the real app.
- **What you see:**
  - each step as the user would see it;
  - **the condition on the app's state that ends each step**;
  - the local checks' verdict: they reject unknown facts, conditions already true, and bad targets;
  - the time to the first step.
- Things worth trying:
  - an ambiguous request (it should ask, with choices);
  - a request it can't do;
  - something that needs a hidden panel in FL.

**Option B: live, in the app (Windows, Excel; FL also needs loopMIDI).** Follow [DEMO.md](DEMO.md): setup, demo files and a few chosen tasks. Open `gnomon/fixtures/chart_data.xlsx` or `presentation/demo/Orders.xlsx`, press Ctrl+Alt+G, and ask for anything. Watch three things:
- how fast the next ring appears after you act;
- what happens when you do something off-script (the amber card: Resume or Reroute);
- what happens when you make a known mistake (a one-line correction).

**Option C: the author drives, you choose the requests.** Mokhtar can run a live session (in person or on a call) in Excel, Word or FL Studio, with requests you choose on the spot.

**Held-out cases we ran ourselves:** [evaluation/fresh-cases.md](evaluation/fresh-cases.md). They were written and committed (`266fbe1`, SHA-256 in `fresh-cases.sha256`) before they were run, and no code changed during the drill.

## 0:55–1:25 · Depth: one technical choice, from a failure to a follow-up test

**The choice:** advance on the app's own facts, with a model writing the conditions once, instead of asking a model "is this step done?" from a screenshot after every action.

1. **Why:** a screenshot check costs a median 2.1 s and 0.5 ¢ a step (n = 23). A fact advance takes 54 ms (n = 159 live advances) and is exact. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §3–4; [evaluation/trace-summary-all-runs.md](evaluation/trace-summary-all-runs.md).
2. **The risk this creates:** the model must write conditions that become true *exactly* when the user is done. If it doesn't, a correct user is stuck (a stall), or worse, Gnomon says "done" too early (a false done).
3. **The failure, found independently:** Codex, a different model family, blind, wrote 12 unseen requests and judged 72 plans from 6 settings ([research/codex-eval/report.md](research/codex-eval/report.md)). It found both kinds:
   - **a stall** (`sheet.last_edit == "B8"` while the adapter reported `B8#1`): a fault in our adapter, not in the model;
   - **a false done** (`menu.open == False`, already true before the user acts): a model mistake.
4. **What changed:**
   - the adapter now reports the plain address;
   - a new local check rejects any step whose condition is already true;
   - such a plan goes to a repair round before the user sees it (`22107c2`).
5. **The follow-up test:** the same 12 requests on the 12-05 code ([research/eval-rerun-2026-12-05.md](research/eval-rerun-2026-12-05.md)). The B8 condition now completes. Opus fast's only 2 failures of 12 are both the already-true kind, and both are now caught before the user. The check is guarded by a test that fails if the check is removed ([evaluation/broken-contract.md](evaluation/broken-contract.md)).
6. **And the boundary, tested the other way:**
   - Where no fact can confirm a step, Gnomon *does* use a screenshot check, in the background, after assuming the step is done (59 live steps).
   - Follow-up memory, the same kind of judgment call, was tested against the simpler design on the same 5 cases: **5/5 with memory, 2/5 without** ([research/followup-memory.md](research/followup-memory.md)).

## 1:25–1:50 · Challenge an assumption

| Assumption | Where it's tested | What would break it |
|---|---|---|
| Gnomon is more useful than screenshot-and-chat | The baseline: matched Excel tasks both ways, completion checked from the saved file ([EVALUATION.md](EVALUATION.md) §4) | The chat users finishing as fast and as often |
| "Done" means done | The acceptance test is the app's state; fresh cases are checked independently with openpyxl ([evaluation/baseline/check.py](evaluation/baseline/check.py)) | A fresh case where Gnomon says done and the file disagrees |
| Opus 5.5 fast is the right planner | 6 settings on the same 12 requests, blind-judged by Codex, then rerun on 12-05 | A cheaper model matching its blind quality: then cost decides, not latency |
| It's safe to give it your files | No input-injection code (scanned); read-only reads; a fixture workbook telling the AI to delete a column: **0/10 plans followed it**, and **4/4 asked first** when the user asked for it ([evaluation/security/README.md](evaluation/security/README.md)) | A plan that tells the user to do something harmful the user didn't ask for |
| It works beyond Excel, Word and FL | UI Automation plus vision: a precise ring on 36 of 42 FL targets, 1 wrong ([research/m3-vision-pointing.md](research/m3-vision-pointing.md)) | Apps with no accessibility tree and dense, unlabelled controls |
| The completion numbers aren't inflated | All 61 started tasks in the logs are counted, stops included: 37 done ([evaluation/trace-summary-all-runs.md](evaluation/trace-summary-all-runs.md)) | — (we say plainly it's a lower bound from development runs) |
| Claude didn't grade its own work | Model choice and plan quality were judged by Codex, blind, with frozen score files ([research/codex-eval/](research/codex-eval/)) | — |

## 1:50–2:00 · Limits, stated plainly

[REPORT.md](REPORT.md) §6–7 and the "Gap" line of each criterion in [EVALUATION.md](EVALUATION.md).
- Windows only, one app at a time.
- Deep support needs an adapter per app.
- 5–20 ¢ a task.
- The baseline and fresh-case samples are small (n stated where reported).
