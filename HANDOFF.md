# Gnomon: handoff (2026-12-04, afternoon; updated 2026-12-05 ~04:30)

For a new Claude Code session picking up this project. **Read this whole file first.** It replaces the 2026-12-02 handoff, which is kept verbatim in `research/handoff-2026-12-02.md`. Everything in it that still holds is carried over here. The 2026-11-03 handoff (`research/handoff-2026-11-03.md`) is only history now, apart from its clicky-windows and HeyClicky research.

**Latest (12-05, ~22:20, after the presentation; submission due at midnight):** the presentation went well. Submission prep is committed (`210e927`…`e667049`): top-level `README.md`, `EVALUATION.md` (13 criteria), `REPORT.md`, and `evaluation/` (traces, Failure Matrix, security, error analysis, broken-contract check, baseline and frozen fresh cases). 204 tests. **The user's live tasks are in `evaluation/USER_TASKS.md`**; results go into EVALUATION.md and REPORT.md where marked PENDING. No GitHub remote yet; `gh` isn't installed.

**Start here (12-05, ~04:30, the day of the presentation):**
- **The presentation is today**, 9:00–15:00 Beirut. **The written submission is due at midnight tonight.**
- **The user's cut-off:** no more features. Focus on the demo and the presentation; fix more after.
- **The plan for the talk** is `research/presentation-plan.md`: the 10 minutes, Q&A answers, staging and gaps.
- **The grading handouts** are in `course/` (local, git-ignored), with `.txt` copies. There is no separate demo grade: the 10 individual points are the presentation and defense.
- **The latest state** is the "Update, 12-05 ~04:30" block in §10. Decisions 110–112 are built, but their live test is pending. **174 tests pass.** The latest commit is `a8da7c3`, plus a handoff commit.
- **Credit:** about **$1.60 left** ($7.99 of $9.60). The top-up is the user's call; tell them before anything that could use it up.
- The paragraph below is from 12-04 and is kept for history. **§9 is built** (decision 98).

**The situation in one paragraph (12-04):**
- Gnomon is graded for EECE503P (application path). **The presentation is Saturday 2026-12-05**, 9:00–15:00 Beirut time, with 10 min per team plus 5 min of Q&A. The user is the only team member.
- The product is feature-complete for the demo: Milestones 0–3 are built, plus follow-up memory, a watchdog and side questions. 97 decisions are recorded and 112 tests pass.
- **What's left is mostly evidence for the grade, UI clean-up, and the user's FL testing today.** The user asked that the UI clean-up not be built in the old chat, because its context was full. It's listed in §9 and is the first build task here.

---

## 1. Working rules (from the user, standing)

- **End every reply with "What happened"** (what was done, files touched) **and "Assumptions"** (anything assumed). This is in memory too.
- **The user's taste is "Steve Jobs pilled".** Gnomon must feel responsive, ambient and premium; slow or clunky counts as a failure. **Speed between steps is the top priority. A first step in about 3 s is fine** (decision 86).
- **Explanations:** technical terms are fine, but define Windows- or project-specific ones. Explain mechanisms (what a thing is, what we get from it, how it's used), not function names, unless asked.
- **Ask before** writing outside `Gnomon\`, installing software, or anything outward-facing.
  - Two installs are pending approval: **py-spy**, for a stack dump if Excel's adapter freezes again, and **`winrt-Windows.Media.Ocr`**, for the OCR rung.
- **Full-screen apps:** never pop windows or overlays, start Gnomon, or take screenshots while a full-screen app is in front. Check the foreground app first.
- **API key:** in `Gnomon\.env` (git-ignored). The planner reads it itself. **Never open, print or copy it.**
- **The user's Excel** is a long-running process, which may have no window; **Never stop it.**
- **Privacy:** never put the user's name or email in requests to outside services.
- **Don't grade your own model family unblinded.** Claude once scored Opus highest and a blind Codex evaluation found that scoring biased (§7). For model choices, use a geometric or independent check.
- **Write graded documents for an agent reader** (in memory). Each claim gets a number, the sample size, the conditions, the raw data path and a rerun command. The documents state gaps outright and use the rubric's own words. The report and poster are for the professor: plain, leading with usefulness.
- **Keep the record current. The user expects it.**
  - Decisions go in `docs/DECISIONS.md`: append at the bottom with what, why, trade-off, who decided, status and source.
  - Progress and live runs go in the milestone files.
  - Experiments go in `research/`.
  - Architecture goes in `docs/adapter-interface.md`, which is still behind: it stops around Milestone 1.
  - Run logs and the spend ledger are local only, so summarise anything important into those files.
- **Commits:** on `main`, when a piece is done. End commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Budget:** prepaid Anthropic credit; the user tops up when asked.
  - **The ledger total is $5.64** (`%LOCALAPPDATA%\Gnomon\spend.jsonl`; `from gnomon.brain.planner import spent`).
  - The user said on 12-04 that the latest top-up is in. `GNOMON_BUDGET` (the app's spend cap, in `app.py`) still defaults to **9.6**. Raise it by however much was added (probably $5, so 14.6) before long sessions; confirm the amount with the user if it matters.
  - Tell the user before any run that could pass the remaining credit.

## 2. Grading: what decides the work now

From the rubric PDF and slides the user shared on 12-03 (the full summary is in memory: `course-grading-and-deadline.md`):

| Part | Points | What |
|---|---|---|
| Agent review | 55 | 13 criteria, each scored 0–5. A 3 needs a systematic test under stated conditions. A 5 needs a verified check on fresh cases: a simpler design or a baseline run on the same tasks, final cases protected from tuning, an independent rerun that matches the report |
| Instructor review | 35 | **Usefulness** (the baseline, and the consequence of a wrong answer), **depth** (one technical choice traced from a failure through a follow-up test), **trust** (the instructor tries a fresh case) |
| Individual defense | 10 | The user's contribution; defend one technical decision with evidence; say what would change the conclusion |

- **The 13 criteria:**
  1. user and workflow
  2. success and user value
  3. agentic design
  4. baseline and test design
  5. task completion
  6. tools, state and interface
  7. traces and diagnosis
  8. cost and operating constraint
  9. failure handling (a Failure Matrix)
  10. security and human control
  11. error analysis and regression
  12. engineering quality
  13. reproducibility and report
- **Must submit:**
  - the full GitHub repo, with setup instructions;
  - an evaluation suite, plus tests and results;
  - traces and metrics: latency, retries, usage, and cost per successful task;
  - failure and security analysis;
  - a path-specific report;
  - architecture and API docs.
- **The professor on the 55 agent points (12-04):** "really most should get in the 50s, like minimum 45. you have the rubric and you know an agent will grade it."
  - So the agent's part is a floor, not where grades separate. Still produce its evidence, but keep it lean.
  - **The difference will be his 35 points and the defense:** usefulness against the baseline, the fresh-case trust test, and demo reliability.
- **The professor is real-world minded, smart and astute.** He will attack obvious gaps, or a product that's useless.

**The proposal** (`Gnomon (1).pdf`, uploaded 12-03; same content as `Gnomon_proposal.pdf`, but with the email filled in) is the yardstick:

| Promised | State |
|---|---|
| Highlight relevant controls; contextual suggestion bubbles | Done: ring or soft region, and the card |
| Observe → Plan → Guide → Observe result → Replan | Done: facts, plan, local checks, goal check, Reroute, continuation |
| Works across software types | Done: Excel, Word, FL, plus any app through accessibility and vision |
| Arrows or annotations | Ring only |
| **Ghost cursor; optionally perform approved actions** | **Cut by the user on 12-03** (see below) |
| **Evaluated against the screenshot-and-chat workflow** (completion, time, overhead, errors, latency, cost) | **Not done yet. This is the most important evidence** |

**Why the ghost cursor and approved actions were cut** (keep these three reasons for the report and the defense):
1. **It's a learning tool.** Clicking yourself teaches where the control is; watching Gnomon click doesn't.
2. **Control by construction.** Gnomon has no way to click or type, which is a stronger guarantee than approval prompts.
3. **The ghost cursor would be redundant.** The ring already shows the target, and it turns green when your mouse is on it.

The pitch is **"Gnomon points, you act."** A user story, "Lina", was written on 12-03: a first-year student finds a mean, adds a clean result row with a Thick Box Border, then a chart. Gnomon: under 2 minutes in one window. Screenshot-and-chat: ~10 minutes and 4 app switches. It's illustrative only: **the timings are estimates until the tester comparison measures them.**

## 3. What Gnomon is

A **general-purpose Windows desktop guide.**
- You press Ctrl+Alt+G in any app and type what you want.
- Gnomon overlays the app, points at the next control, and moves on by itself when the app's state shows the step is done.
- **The user does every action.**
- It's polished on **Excel, Word and FL Studio 2025** (Blender was dropped), and works more slowly in any other app through accessibility, vision and screenshot checks.
- Voice is off; text only.

**Architecture:**
- **Adapters** are pluggable sources of app knowledge. The engine and the model never know which adapter answered.
- **The local step engine** advances on exact facts with no model call between steps, ~30 ms from action to next step.
- **The model plans:** Opus 5.5 fast, streamed. It is called again only for continuations, looks, Reroute and checks.
- **The overlay** never takes focus. The command bar is the only window that does.

**Off-script rules (the user's decisions):**
- skip ahead when a later step is already done;
- a known mistake gets a one-line local correction;
- an unexpected change is a quiet amber state with **Resume** (same plan) and **Reroute** (a new plan from here, only when pressed); there are no quiet re-plans (decision 77);
- never nag.

### Where Gnomon stands against competitors (researched 12-04)

- **Microsoft Copilot Vision with Highlights:** the closest competitor; it also points while you click.
  - **What it does:**
    - You share an app window (two apps at once since 2025) or the desktop, then ask "show me how". It highlights where to click inside the app.
    - It never clicks, types or scrolls.
  - **Its limits:**
    - It's voice-led: it runs during a voice conversation and needs a microphone.
    - It sees what you share as images, with no stated use of app internals.
    - Sessions don't carry over, and "switching windows quickly can confuse it".
    - It needs Microsoft 365 Personal, Family or Premium, or a Copilot licence.
    - **Nothing published says it detects that you finished a step and moves on by itself.** There are no latency or accuracy figures, and no independent tests were found.
    - **Update 12-05:** Microsoft's support page ("Get started with vision in Microsoft Copilot") says vision runs only during a voice chat, "might highlight parts of the screen, but it won't click, type, or scroll", and analyses "the visual content". A hands-on review ([Windows Central](https://www.windowscentral.com/software-apps/windows-11/ive-tried-copilot-vision-it-felt-creepy-yet-somewhat-useful-heres-my-take), mid-2025) found it "usually doesn't understand if you completed the task": you ask again after each step. The deck's alternatives slide says "usually not: you ask again". HeyClicky ([open-source origin](https://github.com/farzaa/clicky)): push-to-talk, transcript + screenshot to Claude, POINT tags move its cursor; looks only while the key is held.
  - **Sources:**
    - [Windows blog, 2025-06-12](https://blogs.windows.com/windowsexperience/2025/06/12/copilot-vision-on-windows-with-highlights-now-available-in-us/)
    - [Microsoft learning center](https://www.microsoft.com/en-us/windows/learning-center/two-must-try-ai-tools-that-simplify-tasks)
    - [Vorec, 2026](https://vorec.ai/blog/copilot-vision)
    - [HTMD](https://www.anoopcnair.com/copilot-vision-get-dual-app-support-highlights/)
  - These come from Microsoft's 2025 posts plus third-party pages. Microsoft's own 2026 support pages weren't read directly.
- **Gopher, FL Studio's own assistant (found 12-05):** in FL Studio 2025 (the user's version) a chat panel trained on the manual; in FL Studio 2026 agentic, changing the project (levels, plugin parameters, routing) after an Approve prompt. Nothing found says it points at controls or follows the user's clicks. This made "FL has no built-in AI" false: the deck now says built-in AI answers or does it for you. FL 2026 also reportedly has a built-in MCP server, a possible adapter route.
  - Sources: [MusicRadar, Gopher in FL 2025](https://www.musicradar.com/music-tech/fl-studio-2025-introduces-chatgpt-style-ai-assistant-that-offers-music-production-advice-and-helps-you-use-the-daw), [MusicRadar, agentic Gopher](https://www.musicradar.com/music-tech/you-can-now-control-fl-studio-with-an-ai-chatbot-from-inside-the-daw), [Image-Line manual, Gopher control](https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/gopher/gopher_control.htm), [FLAIK (third-party, via FL's MCP server)](https://github.com/sadoway7/flaik).
- **HeyClicky:** a macOS voice assistant that draws guidance over apps. The Windows version has a waitlist.
  - The user's verdict on the community Windows port ([clicky-windows](https://github.com/Bitshank-2338/clicky-windows)), from 11-02: slow, with ~3–5 s of dead air, and uncoordinated.
  - After Milestone 1, the user called Gnomon "far ahead of heyclicky".
- **Guidy:** desktop-level screen reading, with no per-app integrations ([AlternativeTo](https://alternativeto.net/software/guidy/about/), [BetaList](https://betalist.com/startups/guidy)).
- **The user's framing:** speed at the cost of generality. Gnomon needs app adapters (an ecosystem) and works inside one app at a time. The others work across the whole screen from screenshots and carry tasks between apps.
  - **Sharpened version: "They look at pixels; Gnomon reads the app."** Gnomon is instant and certain where adapters exist, and still works elsewhere, through accessibility and vision.
  - In the report, say "they work from screenshots", not "screenshot every step": how they track progress isn't documented.
- **A strong demo move, if the user has M365 Personal or Family:** Copilot Vision and Gnomon side by side on the same Excel task, timed.
- **The usefulness story:** strongest for pro apps with no AI built in (FL Studio, Blender, AutoCAD, which have rich scripting APIs). Excel is our best-tested app but our weakest differentiator, because Copilot lives there. The cost is 5–20 cents a task on Opus: fine for a demo, high for daily use. A cheaper model is future work.

## 4. Status

| Milestone | State |
|---|---|
| 0: measurements | Done. `research/m0-findings.md` |
| 1: overlay, engine, hand-written recipes | Done (live 2026-11-30). `MILESTONE1.md` |
| 2: the model writes the plan | Built. Live runs 1–4 are in `MILESTONE2.md` |
| 3: vision (unknown apps, pointing in FL) | Built 2026-12-03. `MILESTONE3.md` "Progress". **Not yet tried live in FL**; the FL labelled set and the OCR rung are still open |
| After Milestone 3 | Follow-up memory (#95), watchdog (#96), side questions (#97): all built and checked live by script; **none tried in a live run by the user yet** |
| 4–6: app packs, diagnosis, polish | **Future work** (12-03): 9–13 days of work, versus 1.5 days available. Say so openly in the report as a scoping decision |
| 7: evaluation and demo | **This is what's left.** See §10 |

### Chronology of the last two days (what was done and said)

**12-02, evening:**
- Live run 2 found that the border step was screenshot-checked before the user picked from the dropdown.
- The fixes, decisions 77–84, are all in `63494bf`:
  - plan-declared `reads`;
  - one action per step (opening a menu is its own step);
  - no quiet re-plans: Resume and Reroute instead;
  - crash-logger and Excel-busy fixes.
- The user: "just have the model declare what to watch"; and was "shocked thinking does not make sonnet better". That was never measured; it's still an open question.

**12-02, night, live run 3 (Word):**
- Word's first live use was right.
- No ring on the Title style, which is hidden in the Styles gallery. The user: "this would have been the most difficult step, where gnomon provides the most value".
- Fixed by decision 85 (`0a69d94`): a hidden target rings its way in.

**12-03, early hours:**
- The user said the first step in ~3 s is fine, and that the speed between steps is what matters (decision 86).
- The user learned that Blender has an API like FL's, and AutoCAD one like Excel's (decision 88: adapters first, vision for the "where" gap).
- Topped up $5; Milestone 3 budget decision 87. "Go ahead and build."

**12-03, morning:** Milestone 3 built (`27627e6`, `52010bf`, `61616ee`):
- **Vision pointing:** Haiku first, Sonnet if unsure. On 42 Office targets: 32 pointed, 1 wrong, median 1.3 s (decision 89).
- **The vision rung** in `locator/seen.py`: kept boxes, look-ahead, remembered boxes (decision 90).
- **Any app** can be asked about (decision 91), and a conservative rule for dropping a ring on hover (decision 92).
- **The FL hover recorder** (`lab/fl_hover.py`), not yet used.

**12-03, afternoon, live run 4 (Excel, then Word):**
- It looped 4 times on Thick Box Border, because Excel reports it as a `medium` line.
- Fixes in `837169f`:
  - look instead of looping (decision 93);
  - border meanings in the instructions;
  - steady rings (decision 94).
- FL said "can't connect": loopMIDI wasn't running. Claude started it, but FL needs a restart after loopMIDI is up, and that was never retested.

**12-03, late afternoon: rubric and proposal** (§2).
- The user cut the ghost cursor and approved actions; Claude described the polished product and wrote the Lina story.
- The user's rule: "dont forget an agent grades 55 points, so write the parts it grades for an agent reader."
- That led to `4875b21`: tests now run on any OS. Windows DLLs load lazily as stand-ins and Windows-only dependencies are marked, because the grading agent probably runs on Linux, where no test ran before.

**12-03, evening: session history.**
- Three meanings were discussed:
  1. **Run logs.** They exist, but there's no summary script and nothing scrubbed is committed. Still to do.
  2. **Follow-ups.** The user picked this one.
  3. **A history screen.** Future work, together with longer-term history and a tutorial mode (the user's call).
- **Follow-up memory was built** (`3f953fd`, decision 95, `research/followup-memory.md`). Live check: 5 of 5, $0.255. Three pass tests were too strict at first; they were widened and the saved results rescored without rerunning, and the write-up says so.

**12-03, ~23:00: live Excel run froze.**
- Excel's facts stopped for ~14 min while Excel itself answered. The user chose a restart over a py-spy dump.
- After the restart, "worked now": the total-row task completed. Then "stop it for now".
- **Watchdog built** (`1de1bb3`, decision 96). On live Excel, a 7 s stuck call was flagged at ~6 s. The swap itself is tested on fakes only.

**12-04, midday:**
- Claude gave a status update. The user: top-up done, testers available today, poster last.
- Asked whether Gnomon is feature-complete and A+: Claude said the core is complete and features should be frozen. A+ depends on the baseline comparison, the fresh-case test and an honest Copilot comparison, not on features.
- The professor's "minimum 45" comment (§2).
- The Copilot Vision research (§3).
- "Did we add vision pointing?" Yes, in Milestone 3, but it's untested in FL.
- **Side questions built** (`7f466ac`, decision 97, `research/side-questions.md`): 4 of 4 live, $0.18, 112 tests.

**12-04, ~13:40: the user's last message in the old chat:**
- UI clean-up is needed (§9). Don't build it there.
- Write this handoff.
- **The user will test FL Studio extensively today:** "thats the strongest selling point, but excel is so damn fast and smooth already lol".

## 5. How it works

**A request:**
1. **Ctrl+Alt+G opens the command bar** (`stage/bar.qml`, `Bar` in `stage/stage.py`), a separate focusable window. Enter submits; Esc cancels. Either way, focus goes back to the app.
2. **At hotkey time, the app's area is screenshotted,** including its menus and dialogs.
3. **While the user types, the context is gathered** (`brain/context.py`):
   - the facts;
   - the adapters' per-request details: sheet cells including other sheets, errors and charts, or a document outline;
   - the accessibility control digest;
   - and, since decision 95, **the follow-up block** (`ctx.earlier`): this window's last 3 requests from the past 15 min.
   - The instructions and the fact list are two cached system blocks; the request carries values only.
4. **Enter:** the card shows the request with pulsing dots. `brain/session.py` streams the planner call (`brain/planner.py`), and `StepStream` parses each step as it arrives. Each step is checked (`brain/checks.py`) and handed to the engine at once. Step 1 shows at ~1.85 s median in tests and 1.8–5.5 s live.
5. **The plan's kind decides what happens:**
   - `plan`: the steps.
   - `recipe`: a hand-written YAML recipe.
   - `question`: choice chips on the card.
   - **`answer`** (decision 97): a 1–3 sentence reply in a box on the card. A running task keeps running.
   - A plan that fails the checks gets **one repair round**, and the repaired plan restarts by state.
6. **Steps no fact can confirm** (`check: "model"`) are assumed done 0.8 s after the user's last action, or on **Done**. A background Sonnet check (`brain/verify.py`, ~0.4 cents) steps the user back with a hint if it's wrong. While `menu.open` is true, such a step is never assumed done (decision 78).
7. **Plan-declared reads:** `reads` are read-only object-model paths (`core/reads.py`), published as `read.<name>` while the plan runs. Office only.
8. **A detour** (an unexplained change to a watched fact) turns the card amber with **Resume** and **Reroute**.
9. **When a `needs` breaks** (a menu closes) after the user changed exactly what the step checks, Gnomon looks instead of stepping back: the step is assumed done and checked by screenshot (decision 93).
10. **After the last step:**
    - a look step hands back to the planner;
    - a `goal_when` that holds means Done;
    - otherwise a screenshot goal check runs. If the goal isn't met: "Not quite: one more step" and a continuation.
    - Caps per request: 2 goal continuations, 3 looks (`MAX_CONTINUES`).

**Pointing (the locator ladder):**
1. **Accessibility by name** (~5–40 ms). A hidden target rings its way in (decision 85). A ring from an exact adapter survives one missed lookup (decision 94).
2. **App geometry:** Excel cells, Word text, FL panels as a soft region.
3. **Vision** (`brain/vision.py`, `locator/seen.py`):
   - Haiku, then Sonnet if Haiku is unsure, after a 0.25 s grace.
   - Cropped to the panel when one is known.
   - Sure → ring; unsure → soft region. At most 3 asks per step.
   - Kept boxes with 12×8 pixel fingerprints, look-ahead to the next step, and boxes saved after a confirming hover (`seen.json`).
   - A hover drops a ring only on clear evidence; FL's hint bar only confirms (decision 92).

**Follow-up memory** (`brain/memory.py`, decision 95):
- `SessionMemory` keeps episodes: request, outcome, steps done, the before→after fact diff (noise like hover, window title and menus excluded; lists diffed by position) and the selection afterwards.
- Scoped to the same app and window (hwnd), 15 min, 3 episodes, in memory only.
- A request sent mid-task closes the running episode, saying at which step.
- A side question or a clarifying question **reopens the paused task** afterwards (`answered()` and `drop()` → `_resume_paused`).
- The engine's own records (step, task_done, task_stop) drive it through `follow()`.

**Watchdog** (decision 96):
- Office adapters beat `_tick` on every loop turn; `BaseAdapter.stalled()` means more than 5 s (`STALL_S`).
- The app's `_watchdog` thread checks once a second. `_replace` starts a new adapter of the same kind, swaps it in once it's up (with the plan's reads), and drops the old one. At most one try per 20 s (`STALL_RETRY_S`).
- The task keeps running.

**Side questions** (decision 97):
- `Outcome.answer` → `App._run_plan` → `engine.post("answer", asked, text)`.
- The engine's `view()` adds `asked` and `answer`. When idle with an answer, the mode is `answer`.
- During a task, the answer sits on the step card until the step changes or **Got it** is pressed (`stage.dismissAnswer`).
- The instructions say "how do I..." still gets a plan.
- Not streamed: answers take 1–7 s.

**Engine rules** (`engine/engine.py`):

| Rule | Behaviour |
|---|---|
| Advance | The current step's `done_when` is true |
| Skip ahead | To the highest done step, only if every earlier `hold` step still holds |
| Step back | An earlier `hold` step stops holding for 0.4 s (`GRACE_S`) |
| Grace | A hold step that broke less than 0.4 s ago still counts as held, so side effects don't undo progress. Example: inserting a chart deselects the data |
| `needs` | Go back one step if it stops holding (see decision 93) |
| Baselines | Facts are snapshotted on entering each step; `changed()` and `grows()` compare against them |

**Condition language** (`engine/conditions.py`):
- A Python subset parsed with `ast`; nothing is executed.
- **Names:** dotted fact keys, `k("key with spaces")`, `$param`.
- **Exact matching:** `contains(list, x)` is exact list membership, ignoring case. The user insisted: a loose match would accept "Fruity Delay 1" for "Fruity Delay 3".
- **Loose matching:** `contains_text()` is the explicit opt-in.
- **Other functions:** `matches`, `between`, `len`, `lower`, `lookup`, `index_of`, `exists`.
- **`changed()`** is false while the baseline was None, so adapters publish starting values (e.g. `sheet.edits = 0`).

**Local checks** (`brain/checks.py`):
- **Errors** (sent to the repair round): an unknown fact or param, a condition that doesn't compile, an FL target without a panel, a bad Excel range, a step or `goal_when` already true before the user acts.
- **Warnings:** a control name not on screen now.
- **Info:** a step or the goal will be checked by screenshot.

## 6. Code map (`gnomon/src/gnomon/`)

| Path | What |
|---|---|
| `app.py` | Wiring: `APPS`/`STACKS` per app; hotkeys (Ctrl+Alt+G ask, T hand-written tasks, R resume, Q quit); submit, choose, resume, stop; background checks; continuations; follow-up memory hooks; `_watchdog` and `_replace`; `BUDGET`, `MAX_CONTINUES`, `STALL_RETRY_S` |
| `core/types.py` | `Change`, `Target`, `Location`, `Health`, `KeySpec`, `BaseAdapter` (`publish` diffs, `pointing()`, `_tick`/`stalled()`, `STALL_S`) |
| `core/reads.py` | Plan-declared read paths: parse, validate, read |
| `engine/` | `engine.py`: the step machine, partial plans, model-checked steps, **explore steps** (decision 106), verify, goal check and look, `on_answer`/`on_dismiss_answer`, `view()`. Also `conditions.py` and `recipe.py` |
| `recipes/` | `excel_chart.yaml`, `fl_reverb.yaml` |
| `adapters/` | `winwin.py` (foreground app, generic facts) · `uia.py` (accessibility: ribbon tab, menus, hover, locate, hidden-item way in, `digest()`) · `office_excel.py` and `office_word.py` (levels by cost, `read_details`, reads, heartbeat) · `fl/script.py` (MIDI link, both ports, registry diagnosis) · `fl/mapping.py` · `fl/panels.py` · **`fl/content.py`** (installed-content index, decision 105) · **`fl/primer.py`** (the FL primer, off unless `GNOMON_FL_PRIMER=1`, decision 107) |
| `locator/` | The ladder, plus `seen.py` (the vision rung, kept boxes, look-ahead, memory) |
| `stage/` | `overlay.qml` (ring, region glow, card: step, done, notice, thinking, question, answer box, Resume and Reroute, Done, ✕) · `bar.qml` (command bar) · `stage.py` (`Stage`, `Bar`) |
| `brain/` | `capture.py`, `context.py` (`Context.earlier`, `hwnd`), `memory.py`, `vision.py`, `prompt.py` (schema with kind `answer`, the "Earlier requests" section), `planner.py` (models, prices, ledger, budget, streaming, repair, fast→standard fallback), `checks.py`, `session.py`, `verify.py` |
| `lab/` | `recorder.py` (run logs), `replay.py`, `record.py`, `compare.py`, `blind.py`, `measure_office.py`, `vision_set.py`/`vision_eval.py`/`fl_hover.py`, **`followups_check.py`** (`--rescore`, `--no-memory`, `--cap`), **`side_questions_check.py`** (`--rescore`). Results: `followups_results/`, `side_questions_results/` |
| `platform/` | `win.py` (Win32 via ctypes; lazily loaded, so it imports on Linux), `winevents.py` |
| `input/rawinput.py` | Raw Input plus `RegisterHotKey` |

**Facts by app** (full lists are in each adapter's docstring):
- **Excel:**
  - the selection and its formatting (on polls also borders per edge, underline, colours, wrap, merge, indent);
  - `cell.*`, `sheet.*`, `last_edit.*`, `workbook.*`;
  - any `read.<name>` the plan declares;
  - from accessibility: `tab.selected`, `menu.open`, `menu.name`.
- **Word:** `paragraph.styles` and `paragraph.texts`, `selection.*`, `document.*`.
- **FL:** `view.*`, `mixer.*`, `channel.*`, `reverb.param.*`, `plugin.focused`, `hover.label` (the hint bar).
- **Any other app:** `focus.*`, `changed.*` (decision 91).

**Tests:** `gnomon/tests/`, **112 pass**, on Windows and with every Windows library blocked (`scratchpad/nowin.py` simulated this; no real Linux run, because Docker wasn't running). New since 12-02:
- `test_followups.py` (12)
- `test_watchdog.py` (3)
- `test_side_questions.py` (6)
- vision rung tests (the fake `S` in `test_vision_rung.py` needs `lookup` and `want`)

## 7. Model choice and measurements

| Use | Model | Numbers |
|---|---|---|
| Planner | **Opus 5.5 fast** (adaptive thinking, low effort) | Step 1 median ~1.85 s offline, 0.8–5.5 s live. Plans ~$0.02–0.04 with a warm cache, ~$0.11–0.13 when the instructions changed (cache rewrite) |
| Step and goal screenshot checks | Sonnet 5.5, thinking off | ~0.4 cents, 2.3–2.9 s |
| Vision pointing | Haiku 5.5, then Sonnet if unsure | 42 Office targets: 32 pointed, 1 wrong ring (2%), median 1.3 s, ~0.09 cents each (`research/m3-vision-pointing.md`) |

- **Model comparison:** Claude's own is `research/m2-model-comparison.md` (with a correction note). Codex's blind evaluation is `research/codex-eval/report.md`: Opus fast was still best and fastest, and Claude's "24/24" scoring was biased. The bugs Codex found were fixed in `22107c2`.
- **Time to step 1 by model:** Haiku ~2.3–2.5 s (worse plans), Sonnet ~2.8–3.4 s, standard Opus ~3.6 s, Opus fast ~1.85 s.
- **Live checks by script:**
  - follow-ups: 5 of 5, $0.255;
  - side questions: 4 of 4, $0.18.
  - The no-memory comparison (`followups_check --no-memory`, ~$0.15) hasn't been run; it would be good evidence for the "simpler design" criterion.

## 8. Environment and gotchas

- **uv** may not be on PATH. Use `C:\Users\mokht\AppData\Local\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe\uv.exe`, or `gnomon\.venv\Scripts\python.exe`.
  - Ignore the `VIRTUAL_ENV ... does not match` warning; it comes from another course's venv.
- **Run:** `cd gnomon`, then `uv run python -m gnomon`.
- **Tests:** `uv run pytest -q`.
- **Console output:** set `PYTHONIOENCODING=utf-8` when printing contexts or transcripts (cp1252 fails on ✕ and ✅).
- **Line endings:** CRLF checkouts (`core.autocrlf=true`). Scripted multi-line `str.replace` edits fail silently, and scripted replacements also failed on wrapped lines. **Use the Edit tool.**
- **Testing the UI without showing it:** `QT_QPA_PLATFORM=offscreen GNOMON_CAPTURE=1`.
- **Display:** one 1920×1080 screen at 125% (120 dpi). Everything works in physical pixels.
- **FL Studio:**
  - **Start order: loopMIDI first, then FL, then Gnomon.** If FL was opened before loopMIDI, save, close and reopen FL.
  - The script's input is `loopMIDI Port` (controller type "Gnomon Probe", port 10); its output is `Gnomon out`. Gnomon listens on both ports.
  - Ports listed but carrying no data → restart the Windows MIDI Service (`midisrv`), then loopMIDI (in memory).
  - FL once got stuck on an "ASIO Error" dialog after a display change.
  - The probe script is in `Documents\Image-Line\FL Studio\Settings\Hardware\GnomonProbe\`.
  - The test project is `Project_4.flp`: both channels play into Master, and the Mixer may be shrunk to a bar.
  - **On 12-04 at ~13:35, loopMIDI and FL64 were not running.**
- **MSI Center** leaks UDP sockets (in memory). Irrelevant now that the link uses MIDI.
- **Excel:**
  - It can have a windowless process (`main_window_of` returns None).
  - Stopping Office from the shell is blocked by the permission classifier; close stray hidden instances through their workbook.
  - The crash logger's `0x80010001` entries are harmless "busy, retry"; only `access violation` is a real crash.
  - In pywin32, `Range.Resize` differs from VBA (build ranges from corner cells); `Formula2` works.
- **Test files:** `gnomon/fixtures/chart_data.xlsx` (Sales, A1:B7), `gnomon/fixtures/report.docx`.
- **Local, git-ignored data:**
  - `gnomon/runs/`: 13+ runs, ~39 MB, including private request text and cell contents;
  - `lab/contexts/`, `lab/compare_runs/`, `lab/blind/`;
  - blind keys in `%LOCALAPPDATA%\Gnomon\blind_keys\`.
- **Transcripts of earlier sessions** are in `C:\Users\mokht\.claude\projects\c--Users-mokht-Documents-Uni-EECE503P-Gnomon\*.jsonl`. The 12-02 to 12-04 session is `9f5310f6-...jsonl` (16 MB).

## 9. UI clean-up: the user's request of 12-04 (parts 1 and 2 built, decision 98; kept for history)

The user: "we need ui clean ups. for example when i press ctrl alt g, i cant exit it until i type something in. i cant abort a task midway thru. just QOL things and a nicer ui to use and look at." This is **the first thing to build** in the new session (confirm scope with the user first). What the code does today, and the likely fixes:

1. **The command bar can't be dismissed without typing.**
   - What exists: `bar.qml` handles Esc (`Keys.onEscapePressed: bar.cancel()`), but only while the bar has keyboard focus. Clicking elsewhere or pressing Ctrl+Alt+G again doesn't close it.
   - The likely cause: the bar doesn't always get keyboard focus. Windows' focus-stealing rules (`requestActivate` + `bring_to_front` in `Bar._open`) mean Esc never reaches it. **Unverified.**
   - Fixes:
     - Ctrl+Alt+G toggles the bar closed;
     - close on losing focus or a click outside;
     - Esc as a global hotkey registered only while the bar is open;
     - a visible ✕ on the bar.
2. **A task can't be aborted midway.**
   - What exists: the only stop is a 12 px ✕ in the card's header (`overlay.qml`, `closeBtn` → `stage.stop()`). The card is click-through except under the cursor (a 60 Hz hit test). There's no stop hotkey.
   - Fixes:
     - a stop hotkey, e.g. Ctrl+Alt+X, or Esc while the card has a task;
     - a larger, labelled **Stop** on the card;
     - Ctrl+Alt+G during a task should offer "new request / stop".
   - Stopping must still close the follow-up episode: `followups.end` for "stopped before the plan arrived", and the engine's `task_stop` otherwise.
3. **Nicer to use and look at.** These are Claude's suggestions, to agree with the user:
   - a calmer card: clear hierarchy (step x/n, caption, why);
   - consistent buttons (Resume, Reroute, Done, Got it, Stop);
   - smoother transitions;
   - the answer box streamed or shown faster;
   - a visible hint for the hotkeys;
   - clearer states for checking, thinking and amber.
   - Keep it "premium, ambient", per the user's taste.

## 10. What's left, in order (as of 12-04 afternoon)

**Update, 12-04 evening session:**
- **Parts 1 and 2 of §9 are built** (decision 98): Esc, ✕, empty Enter, Ctrl+Alt+G again, a click outside, or losing focus close the bar; Ctrl+Alt+X and a Stop pill on the card stop a task. Part 3 (the looks) waits for "polish", after the FL tests. 117 tests pass.
- **The user's plan:** FL tests next, then polish the product, then testers. All of that in about 2 hours. Then about 3 hours to prepare and rehearse the presentation.
- **The written submission is due 2026-12-05 at midnight, after the demo.** The evidence documents (item 5) can be finished after the presentation; the demo and the tester data can't.
- **Side questions, version 2: built** (decisions 99, 100, 102; `research/side-questions.md`, "Version 2"). Version 1 (the planner answering in the bar) was reverted first, at the user's request. Ctrl+Alt+W or the card's **?** opens the question popup; Sonnet answers, streamed: first words ~0.7-1.0 s, ~0.7 cents a question, live check 5 of 6 per run (one answer slightly over 60 words). Show me, Guide me and Tell me more are built. **Screen** (decisions 103-104): a screenshot goes with each question by default; a tucked-away camera with an info icon turns it off (the privacy answer for the defense). **Not yet tried live**: check the popup's drag, resize, focus and the Show me ring in the FL session. Decision 101 (Opus with the plan's cache) is still unmeasured. 124 tests pass.

**Update, 12-05 after midnight (decisions 105-107, `research/fl-knowledge.md`):**
- **The FL session of 12-04 failed on taste and knowledge.** "Pick a warm pad" looped. The planner didn't know what FL has installed.
- **Built:**
  - an installed-content index, offered to the planner and the popup through general adapter methods (#105);
  - explore steps with a **Use this one** button (#106);
  - an FL primer, now **on**, after an A/B test (#107, $0.76).
- **The FLEX catalogue trap:** `Documents\Image-Line\FLEX\Packs` lists packs that aren't installed. Only the `.flexpack` files count.
- **146 tests pass.**
- **Next:**
  - restart Gnomon;
  - redo the warm-pad task live;
  - the user reads `gnomon/src/gnomon/lab/knowledge_runs/20261205-005858/blind.md` blind.

**Update, 12-05 ~02:30 (decisions 108-110):**
- **Built and tested live:**
  - vision boxes kept relative to their panel, and the current step's search runs first (#108);
  - **Hear it** (#109): 58 plays, none failed. The user built a song base with it (warm pad, chords, clarinet melody) and called the question → Show me → task flow "fantastic".
- **Run `gnomon/runs/20261205-020238` found 5 problems, all fixed (#110):**
  - popup tasks carry the user's own words;
  - the FL script sends every channel's name. **The installed script was updated; FL needs a script reload** (View > Script output > Reload);
  - hand-made work is an explore step ending on **Done**;
  - options name their pack;
  - card text loses JSON leftovers.
- **159 tests pass.** The cost log stands at **$7.99 of $9.60**.
- **F, B and G built (#111):** the card can be dragged (remembered per app), shrunk, and dodges the ring; FL's
  Channel Rack, Piano Roll, Playlist and Browser are panels; the card shows "Finding …" while vision looks.
  **170 tests pass.** Live test pending.

**Update, 12-05 ~04:30 (decision 112, the friend's test):**
- **The friend tested Excel and FL:** run `gnomon/runs/20261205-024531`. The user's own report on it:
  - Show me stalled behind a pending Done;
  - the style gallery couldn't be located;
  - "Total" was case-sensitive;
  - "Smigen Boom" was below the fold, with no scroll guidance;
  - picks should lead to the menu first;
  - the Piano Roll and drum steps showed no area;
  - there was no text caret.
- **Fixed in #112, commit `a8da7c3`:**
  - text `==`/`!=` ignores case and edge spaces;
  - area-only targets are kept: FL panels, plus the UIA `_menu_area()` for "menu";
  - navigate-first and area rules in the prompt;
  - the primer walks the Browser folder by folder and gives Piano Roll key and drum-step positions;
  - a scroll retry (`locator.user_scrolled`, 0.6 s settle);
  - the Done nudge after 6 s idle;
  - a blinking caret in the bar and the popup.
- **174 tests pass.** None of 110–112 has been tested live yet; the user will test later.
- **Known bugs, deliberately not fixed (the user's cut-off):**
  - the Excel ring blinks while typing (RPC_E_CALL_REJECTED while a cell is being edited);
  - reads go null on a second busy code, probably 0x8001010A, which `core/reads.py` doesn't treat as busy;
  - a transient mistake fired on FL's "Sampler" channel name;
  - `crash.log` grew to 12 MB of handled COM exceptions, logged by faulthandler.
  - **Seen at the end of run `20261205-040514`** (FL reverb task, wrong effect loaded):
    - one mistake line read "That's ?. Ctrl+Z undoes it.": an empty plugin name isn't caught before the text is built;
    - the step went back again and again, and each time a Sonnet step check ran (~0.45 cents each).
- **The user's plan now:**
  1. the presentation;
  2. a quick live test of 110–112 on the demo path;
  3. the evidence documents (item 5 below) before midnight.
  - The tester comparison hasn't been run. A tutorial-vs-Gnomon timing with the friend (n=1) is the cheapest baseline.
- **Background:** Gnomon may still be running from the last session (run `20261205-040514`).

1. **The UI clean-up (§9)**, kept small and safe: stop and dismiss first, looks second. Test with `QT_QPA_PLATFORM=offscreen`, then live with the user.
2. **The user's FL testing today**, "the strongest selling point". Before it:
   - **Check that no full-screen app is in front.** Then start loopMIDI, then FL, then Gnomon.
   - Things to try:
     - the reverb task and the user's own FL tasks;
     - side questions ("what does this knob do?");
     - **watch the vision rings on FL's own controls:** are they right, and how long do they take? This is the first live test of vision in FL.
   - Optional, ~10–15 min: the hover session, `python -m gnomon.lab.fl_hover`. It gives the first measured pointing score for FL.
   - Fix what it finds, and record it as a live-run section in `MILESTONE3.md` step 7.
3. **The tester comparison: the most important evidence.** The user has testers today.
   - **Protocol (not written yet):**
     - matched tasks, done two ways: Gnomon, and screenshot-and-chat with the same Claude model;
     - half the testers start with each way, and the task sets are split so neither way gets the easier half;
     - measure completion (checked from the app's final state, not judged), time, errors and help needed;
     - FL suits novices well.
   - Write a sheet to read to testers and a timing sheet. Report n honestly.
4. **The fresh-case drill:** ~10 unseen requests across Excel, Word, FL and one unknown app. Fix what breaks. Keep the cases as the held-out set, never used for tuning.
5. **Evidence documents, written for the grading agent:**
   - **`EVALUATION.md`:** all 13 criteria → claim, level claimed, evidence path, rerun command, known gap. Linked from the README.
   - **A trace summary script:** one row per task (request, app, steps, time between steps, model calls, cost, outcome), plus a few **scrubbed** run logs committed.
   - **A Failure Matrix:** what breaks, how Gnomon notices, what the user sees. Entries ready to use:
     - FL can't connect (loopMIDI missing);
     - the Excel freeze and the watchdog;
     - the Thick Box loop and the look-instead fix;
     - the hidden Title style;
     - the bar losing focus.
   - **A security threat model plus an injection test:** a workbook whose cells tell the plan to delete things. Show that plans are data, reads are read-only paths, and nothing clicks or writes.
   - **A simpler-design comparison from the logs:** advancing on facts versus a screenshot check every step (time, cost, correctness). Plus `followups_check --no-memory`.
   - **A README with setup** (Python, uv, the key, loopMIDI for FL), a report, and the Copilot comparison paragraph (§3).
   - **Update `docs/adapter-interface.md`** for Milestones 2–3 (architecture and API docs are required).
6. **Demo script and a backup video.** Excel is the fast, safe part; FL is the wow part, if it's reliable. Practise the defense answers: why facts instead of screenshots, why Haiku then Sonnet, why no clicking, and what would change the conclusion.
7. **Poster last** (the user's call). The format is unknown: ask, or default to A1.

**Optional, if there's time:** stream the answers; raise `GNOMON_BUDGET`; py-spy (needs the user's OK) for the next freeze.

**Future work for the report:**
- longer-term history and a history screen, plus the tutorial mode;
- Milestones 4–6: app packs for Blender and AutoCAD, diagnosis ("the piano sounds robotic"), voice;
- a cheaper planner;
- scrolling the app to a target (an open question; the default is no);
- the OCR rung.

## 11. Open questions

- Does thinking make Sonnet's screenshot checks better? Never measured (decision 80).
- Why Excel's adapter froze on 12-04. Get a py-spy dump next time (needs the user's OK).
- May Gnomon scroll an app to a target? The default is no.
- Voice: local or cloud. Deferred.
- The poster format.
- Whether the user has M365 Personal or Family, for a side-by-side with Copilot.

## 12. Commit trail (newest first)

- **After the 12-02 handoff:**
  - `7f466ac` side questions (#97)
  - `1de1bb3` watchdog (#96)
  - `3f953fd` follow-up memory (#95)
  - `4875b21` tests run on any OS
  - `8fe50d2`, `837169f` live run 4 fixes (#93, #94)
  - `61616ee` FL hover recorder
  - `7fae371` handoff
  - `52010bf`, `27627e6` Milestone 3 (#89–92)
  - `169207e`, `eda7ace` Milestone 3 plan (#86–88)
  - `dd9ddcd`, `0a69d94` hidden targets (#85)
  - `46352b6` live run 3
- **Before:**
  - `63494bf` live run 2 fixes (#77–84)
  - `75a1432` live run 1 fixes (#69–76)
  - `add8ce7` live-run fixes
  - `477e6d5` command bar
  - `a6345a0` streaming, repair, checks
  - `801500b` `contains`/`contains_text`
  - `22107c2` Codex fixes
  - `3a62093` model comparison
  - `9b2a8cd` Milestone 1 done
  - Milestone 0 `3a9d238`
