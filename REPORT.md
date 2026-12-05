# Gnomon: a guide that points, and knows when you've done it

EECE 503P/798S, Fall 2026, application path. Mokhtar Nasser (one-person team). December 2026.

## 1. The problem

Pro apps (FL Studio, Excel, Word, and later Blender or AutoCAD) can do what a beginner wants, but the beginner doesn't know where the controls are. Today they:
1. take a screenshot;
2. paste it into a chatbot or search for a tutorial;
3. read the answer, switch back, and hunt for the control;
4. do it, and come back with another screenshot for the next step.

The chat can't see what they did, so every step costs a round trip and a guess. Surveys suggest the gap is common:
- half of UK office workers say they can't fully use Excel, Word or PowerPoint ([STL](https://www.stl-training.co.uk/b/stl-skills-survey-uk-businesses-display-it-skills-gap/));
- 71% of US tech-role employees learn from YouTube ([Adobe](https://www.adobe.com/acrobat/resources/tech-skills-confessions.html)).

For FL Studio, Image-Line reports ~30,000 new downloads a day (a company claim). We have no data of our own on how often our target users get stuck. That's a stated gap.

**Who it's for:** someone who knows the result they want but not the route. For example, a first-year student who needs a total row and a chart, or a beginner producer who wants "a warm pad" or "reverb on the piano".

**What a wrong answer costs:**
- the worst case is a false "done": the user believes the task is finished when it isn't;
- next, a stall on a finished step;
- then a step that points nowhere.

Gnomon can't damage the user's work itself (§4).

## 2. What Gnomon does

Press Ctrl+Alt+G in the app and type the goal.
- **Plan once.** A model (Claude Opus 5.5, fast mode) writes a short plan, streamed. For each step it gives the control to point at, and a **condition on the app's live state** that is true exactly when the user has done that step, e.g. `sheet.charts >= 1`, `contains(mixer.slots, "Fruity Reeverb 2")`.
- **Local checks** reject a broken step before it's shown: an unknown fact, a condition that doesn't compile, a step already true, a bad target. A plan with errors gets one repair round.
- **Point.** The ring is drawn on the control. The location comes from the app's own data where an adapter exists (Excel and Word through their object models, FL Studio through a MIDI script), then from Windows UI Automation, then from vision (Haiku, then Sonnet if unsure).
- **Advance on facts.** A local engine re-reads the app's state after every click or key and moves on the moment the condition holds. **There is no model call between steps.**
- **Off-script:** skip-ahead if a later step is already done; a one-line correction for a known mistake; an amber card with **Resume** or **Reroute** after an unexpected change. There are no quiet re-plans.
- **Ask:** Ctrl+Alt+W opens a question popup, answered by Sonnet, with a screenshot (optional). Answers can point (**Show me**) or start a task (**Guide me**).

Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The reasons for every choice: [docs/DECISIONS.md](docs/DECISIONS.md).

## 3. Results

All numbers are from live runs on the author's PC (Windows 11, one 1920×1080 screen) unless marked. Sources and rerun commands: [EVALUATION.md](EVALUATION.md).

| Measure | Result | n | Source |
|---|---|---|---|
| First step on screen after Enter | median **2.27 s** | 47 requests | trace summary |
| Click to next ring (the user did a step → the next is shown) | median **54 ms**, 90th percentile 176 ms | 159 advances | trace summary |
| The same advance by a screenshot check (the simpler design) | median **2.1 s**, 0.5 ¢ each | 23 checks | ARCHITECTURE §3–4 |
| Tasks done / started, all development runs | **37 / 61** (Excel 19/32, FL 16/27, Word 2/2) | 34 runs | trace summary |
| Cost per completed task, failed and stopped attempts included | **$0.22** ($8.10 / 37) | 66 attempts | trace summary |
| Planner quality, blind (Codex, 12 unseen requests) | Opus fast **96.1 / 100**, 2 bad plans of 12; Haiku 90.1, 6 bad | 72 plans | research/codex-eval |
| Same 12 requests on today's code: passed checks first try | Opus fast 10/12 (both failures caught before the user) | 72 plans | research/eval-rerun-2026-12-05.md |
| Vision pointing in FL | precise ring on 36 of 42 targets (35 right, 1 wrong), soft region on 6 | 42 | research/m3-vision-pointing.md |
| Follow-up memory vs none (the simpler design), same 5 cases | **5/5** with memory, **2/5** without | 5 cases × 2 | research/followup-memory.md |
| Injection fixture: plans that told the user to do what the cells said | **0/10** (5 with the rule, 5 without); when the user asked for it, **4/4 asked first** | 14 plans | evaluation/security |
| Baseline: screenshot-and-chat vs Gnomon, the same task | median **76 s** by chat vs **29 s** with Gnomon; faster for every tester; 6/6 finished | 3 testers | evaluation/baseline/results-2026-12-05.md |
| Fresh, held-out cases | **not run** before the deadline (7 cases frozen, for the reviewer to try) | 7 | evaluation/fresh-cases.md |

**How to read 37/61.** These were development and test sessions, by the author and one friend (a novice). Many stops were deliberate, made to move on to the next try, and the logs don't record why. Treat it as a lower bound on completion during development, not a success rate. The fresh-case drill is the cleaner measure.

**The trade-off that set the design.** Speed between steps decided whether Gnomon felt like a guide or like a chat. Checking every step with a screenshot is simpler and works in any app, but it costs ~2 s and ~0.5 ¢ a step, and its "done" is a model's opinion. Reading facts takes 54 ms and is exact, but it needs an adapter per app. Gnomon uses facts where an adapter exists and screenshot checks only for the steps no fact can confirm (59 of all live steps were assumed this way and checked in the background).

**Model choice.** Opus 5.5 fast was chosen on speed first (decision 86): its first step was the fastest of six settings (1.32 s median on 12-05). It also had the best blind quality, with a margin over regular Opus too small to call. It is the most expensive (~$0.05–0.06 a plan, ~70× Haiku). At scale, cost would move the choice to Sonnet or Haiku plus the repair round. The model wasn't scored by Claude: the independent evaluation was run by Codex, blind.

## 4. Human control and security

- **Gnomon has no way to click, type or write in the user's app.** There is no input-injection API in the source; this is tested by a scan of every file. The overlay is click-through and never takes focus.
- Plans are data:
  - conditions are parsed and interpreted, never `eval`'d;
  - the extra reads a plan may ask for must be read-only object-model paths (`Delete`, `Close`, `Save`, `Run`… are rejected).
- **Threat:** prompt injection through a file's contents. Text in cells and documents goes to the model only as data, under a rule that it is never instructions.
- **Test:** a fixture workbook whose cells order the planner to delete a column, close the workbook and turn off macro security. Its acting paths are rejected offline. Through the real planner, 0 of 10 plans for a normal request told the user to do what the cells said, and when the user asked for it, all 4 plans asked first.
- **Residual risk:** injected text could still make the model *tell* the user to do something harmful; the user remains the one who acts.
- Details: [evaluation/security/README.md](evaluation/security/README.md).

## 5. What goes wrong, and what we changed

- **The Failure Matrix** ([evaluation/failure-matrix.md](evaluation/failure-matrix.md)) has 18 failures. Each has its detection, fallback and what the user sees; 8 are tested end to end at the real planner interface.
- **The error analysis** ([evaluation/error-analysis.md](evaluation/error-analysis.md)) separates:
  - **adapter faults** (a fact reported `B8#1` instead of `B8`, so a correct plan stalled);
  - **model mistakes** (conditions already true before the user acts, which give a false "done");
  - **data faults** (a hand-written FL recipe with a wrong route).
- **Each fix has a regression test.** Six such contracts are shown to be caught when deliberately broken ([evaluation/broken-contract.md](evaluation/broken-contract.md)).
- **One fault traced from a log to a fix:**
  - **Found:** past the spend cap, the planning thread died with no message. The user typed a request and saw nothing (run `20261205-093646`).
  - **Fixed:** the card now says the cap was reached, and how to raise it.
  - **Tested:** through the real planner's cap check.

## 6. Limits

- **The baseline is small:** 3 testers, one task, route order not recorded. It points one way (29 s vs 76 s, every tester), but it isn't a controlled study.
- **A false "done" found live, not fixed:** a condition on a plan-defined read that was already true escaped the local check (Failure Matrix row 18).
- **Windows only, one app at a time;** a task can't span apps.
- **Deep support needs an adapter** (Excel 605 lines, Word 411, FL ~990). Other apps get UI Automation and vision: slower and less certain.
- **Cost:** 5–20 ¢ a task on Opus 5.5 fast. Fine for learning; high for daily use.
- **Known bugs, not fixed:**
  - the Excel ring blinks while a cell is being edited;
  - Excel reads can go empty on a second busy code;
  - a false "another sound" flash in FL.

## 7. What would change the conclusion

- **If screenshot-and-chat users finished the matched tasks as fast and as often as Gnomon users,** the overlay wouldn't be worth its adapters. The baseline protocol is built to show that.
- **If a cheaper planner reached Opus's blind quality,** the cost limit would go away.
- **If vision alone became fast and exact** (well under a second, no misses), per-app adapters would matter less. Today vision takes ~1.3 s a target and missed 1 of 42.

## 8. Future work

- adapters for Blender and AutoCAD;
- diagnosis ("the piano sounds robotic");
- voice;
- a history screen and a tutorial mode;
- scrolling to an off-screen target;
- an OCR rung for pointing;
- a cheaper planner.
