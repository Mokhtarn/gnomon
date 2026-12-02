# Decision log

Every decision on Gnomon since the project started, **oldest first**: what was decided, why, what it costs, who decided, and whether it still holds.

**Add new entries at the bottom** whenever a decision is made. When a decision is replaced, mark the old one "replaced by #n"; don't delete it.

**Who decided:**
- **User:** the user stated the decision itself.
- **Agreed:** the user raised the issue or idea, Claude proposed the fix, and the user agreed.
- **Claude:** Claude made it while building, either on its own or as a fix for something the user reported, without the user explicitly signing off. It was reported in "What happened", and the user didn't object.

**Sources:** entries up to 2026-12-01 were reconstructed on 2026-12-02 from:
- the session transcripts (the first session ran from `EECE503P\C5`, session 3312b59a)
- `research/handoff-2026-11-03.md`, `PLAN.md`, the milestone files, `research/`
- the commit history and Claude's project memory

Quotes are the user's own words.

---

## 2026-11-02: the start

| # | Decision | Why | Trade-off / cost | Who | Status | Source |
|---|---|---|---|---|---|---|
| 1 | **The project brief.** Gnomon is an edtech desktop assistant that sees the app, explains, and points precisely; the user does every action. Start with FL Studio. Task 1, explicit: "add reverb to this piano/guitar". Task 2, ambiguous: "make the piano sound more real". Priorities: **speed** (competitors had 3–5 s waits), **precise pointing** (competitors missed buttons), **state awareness**, **short educational explanations** | The user's goal for the course project | — | User | Holds, but the FL-first scope was replaced by #27 | first message, session 3312b59a |
| 2 | **Baseline first:** run an existing HeyClicky-like app unchanged, test it, then inspect its source before deciding what to reuse. The stack wasn't fixed (Python, PySide6, MSS and Windows APIs suggested) | Learn from a working product before building | — | User | Done (#5, #8) | first message |
| 3 | **The community port** `Bitshank-2338/clicky-windows` (MIT, Python/PyQt6) as the baseline, since the official HeyClicky is closed source | It was the only runnable open version | — | Agreed | Done; uninstalled on 2026-11-03 | memory, old handoff |
| 4 | **Working rules:** end every reply with a summary of exactly what happened and the assumptions made. When asked to "sit with" a problem, explore it before proposing solutions | The user wants to stay in control and catch wrong assumptions early | — | User | **Holds** | session 6e89eee0 |
| 5 | **Budget:** run the baseline on smaller models (Sonnet) within a $5 API budget | Prepaid credit | — | User | Holds as a principle (#58, #60) | session 6e89eee0 |
| 6 | **Verdict on the baseline: "still a shitty product".** The overlay showed only on the desktop. Robotic voice. Slow ("ran through my patience"). Reply, voice and drawing not coordinated. Steps too small for the speed, plus a constant "say next". Slow, basic shape drawing | 12 cents of hands-on testing | — | User | Holds: it's the list of what Gnomon must not be | session 6e89eee0, old handoff |
| 7 | **The feel Gnomon must have: "responsive, ambient, alive, snappy, and premium"** ("Steve Jobs pilled") | The user's taste is the bar | Speed beats everything else | User | **Holds** | session 6e89eee0 |
| 8 | **Detect step completion from what the user does,** not by saying "next". "Next" only where truly needed | The constant "say next" was the most irritating part | Needs state sources per app | User | Holds, now as state-based completion (#11) | session 6e89eee0 |
| 9 | **Voice:** find a good open-source voice to run locally, later. Direction: a big cloud model plans and interprets, a small **local** model drives the step-by-step | Robotic voice and slow round trips | Local compute | User | Voice is deferred (#33). The small local model was replaced by #11 (a local *engine*, no local model) | session 6e89eee0, memory |

## 2026-11-03: architecture and pointing

| # | Decision | Why | Trade-off / cost | Who | Status | Source |
|---|---|---|---|---|---|---|
| 10 | **Drawing dropped** for now | It was slow and basic, and not core | Less expressive overlay | User | Holds | "forget drawing for now" |
| 11 | **Architecture.** A **planner** (cloud model, rare calls) writes the whole plan once. Each step's success condition is written as a **state**, not an action. A **local, event-driven watcher** checks those conditions with no model calls (sources: FL's script API, then Windows events, then screen checks, then vision). A **presenter** plays text, voice and overlay together as "beats" | Removes the per-step round trip that made the baseline slow | Per-app state sources; the model must write checkable conditions | Agreed | **Holds.** Now the adapters (#31), engine and planner. The voice and beats part is deferred | old handoff |
| 12 | **Off-script behaviour:** skip ahead when a later step's condition is met; predictable mistakes get a short local correction with no cloud call; unexpected deviation: **don't re-plan automatically**, show a subtle ambient signal and a Continue button or hotkey, and plan again only if the user continues ("Gnomon must not keep pushing the plan"); inactivity: one quiet hint, no nagging; a wrong move-on from a weak signal is confirmed in the background and stepped back gently; mid-task change of mind: deferred | The user may have walked away on purpose | A detour waits for the user | User | **Holds** (refined by #36; the glow became amber, #42) | the user's pasted decisions, session e2585513 |
| 13 | **The first planner call always includes a screenshot** | The user: "i dont like that were not sending a screenshot on planning" | About 1,200 image tokens per plan | User | **Holds** (confirmed again in #33) | session e2585513 |
| 14 | **The model resolves names,** not string matching. A channel called "Strat" is a guitar; if two match, it asks | Projects have arbitrary names | Name resolution happens at plan time, inside the model | Agreed (the user rejected text matching; Claude proposed the model resolves names) | **Holds.** The planner sees the facts and the control names (#54) | session e2585513 |
| 15 | **Pointing bar: at least 95% accuracy.** "A single wrong pointer is very costly on feel and trust" | Trust | At 95% per pointer, a 5-step task is clean only about 77% of the time, so about 99% per pointer is needed | User | **Holds** | session e2585513 |
| 16 | **Steps carry a description of the target, not pixels.** A **locator** finds it when the step becomes current. **Only point when sure**; otherwise highlight the area. **Rejected:** computing positions from FL's layout, and text matching as the main method | Later steps' screens don't exist at planning time. The baseline asked the model for raw coordinates and missed | Needs good locate sources | Agreed (rejections by the user: "too app specific", "dont like the text matching") | **Holds** (the locator ladder, the "the ring is a promise" rule) | old handoff |
| 17 | **Research on open-source locating models:** none alone reaches 95% (best about 70% on ScreenSpot-Pro). No local vision model for now | The numbers | Vision stays in the cloud and slower | Agreed | Holds (#29) | old handoff |
| 18 | **Uninstall the open-source port; try the official HeyClicky** | It's on Windows now | — | User | Done | session e2585513 |
| 19 | **HeyClicky verdict:** "a much, much better product". It pointed correctly every time, and was decently fast but not instant. **Adopt:** the instant acknowledgement while a deep model works, an intent router, a click-then-fresh-screenshot check, and its polish list | Learn from the real competitor | — | Agreed | Partly done (the background screenshot check #55; the planning dots). The router and voice front are deferred | old handoff |
| 20 | **Ignore the deadline:** "forget the deadline i dont want it poisoning your decisions" | Don't let schedule pressure lower quality | — | User | **Holds** (repeated on 2026-11-29) | session e2585513 |
| 21 | **The accessibility/MIDI watcher idea must be tested** before relying on it | Unproven | — | User | Done in Milestone 0 (#35) | session e2585513 |
| 22 | **A new small codebase,** not built on clicky-windows. PySide6 (LGPL) instead of PyQt6 (GPL) | The baseline's design was the problem | Rebuilding basics | Agreed | Holds | old handoff |
| 23 | **Overlay rules:** always on top, click-through, never takes focus, hidden from our own screenshots, ignores its own windows when working out which app is in front | The baseline's overlay hid behind apps and confused itself | Win32 work | Agreed | **Holds** | old handoff |
| 24 | Claude's heavier measurement plan was **not approved**; don't run it | The user wanted to play with the baseline first | — | User | Holds | memory |

## 2026-11-16: the fresh plan and the scope correction

| # | Decision | Why | Trade-off / cost | Who | Status | Source |
|---|---|---|---|---|---|---|
| 25 | **A fresh expert plan** from Fable, ignoring the old plan, aiming for "smooth, fast, usable, valuable, and impressive" | The user wanted a clean look | — | User | Done (`PLAN.md`) | session b42596b2 |
| 26 | **Keep the old plan**: "please tell me you didnt axe the old plan?" | Keep history | — | User | Holds (now in `research/`) | session b42596b2 |
| 27 | **General purpose, not FL-only.** "Fine if it's a bit slower on random stuff", "very smooth polished on like excel, word, fl, blender" | FL was only the first test app | Wider scope | User | **Holds** (app list in #33) | session b42596b2 |
| 28 | **Three sources of app knowledge:** accessibility, app packs (each app's own interface), and cloud vision as the fallback. Closed-loop pointing (locate, hover check, state check). Visual first, quiet by default. A locator ladder, cheapest first. Plan once, check locally. Record and replay from day one. First slice on two apps (Excel and FL) | General-purpose coverage at a good speed | Vision is slower on unknown apps | Agreed | **Holds** | `PLAN.md` |
| 29 | **No local vision model in v1** | Cost and complexity; accuracy unproven (#17) | Unknown apps depend on cloud vision | Agreed | Holds | `PLAN.md` |
| 30 | Planner model to start: Opus 5.5 at low effort; test Haiku | A starting point | — | Claude | Replaced by #58 | `PLAN.md` |

## 2026-11-28 / 29: plan changes and Milestone 0

| # | Decision | Why | Trade-off / cost | Who | Status | Source |
|---|---|---|---|---|---|---|
| 31 | **Pluggable adapters** behind one interface. "The model is agnostic to it": the core and the model never see which adapter answered | Swap app knowledge without touching the core | Facts need neutral names | User | **Holds** | session 58cc171f, `PLAN.md` changes |
| 32 | **Vision checks run in the background.** The next step shows at once; step back gently if the check fails | Don't make the user wait | A wrong step can show briefly | User | **Holds** (built in #55) | `PLAN.md` changes |
| 33 | **Voice off** (text only; voice later). Caption wording is a placeholder. **Apps: Excel, Word, FL** (Blender isn't installed) | Focus | — | User | **Holds** | `PLAN.md` changes |
| 34 | **Advance locally only on well-defined state.** If anything goes off plan, send a fresh screenshot plus state to the model. The user's worry: purely local advancing "might feel dumb" | Speed where state is exact, correctness where it isn't | Weakly defined steps are slower | User | **Holds**, but the live test showed weak conditions get through (#67–#69) | session 58cc171f |
| 35 | **Re-plan on a detour starts quietly at once; shown only on Resume** | Instant resume, never pushed | A re-plan that may go unused | Agreed ("i like your suggestion on the replan") | **Replaced** by #77 (2026-12-02) | session 58cc171f |
| 36 | **Milestone 0** (measurements) approved. Permission to install loopMIDI and uv, and to `git init`. "Forget when it's due; I'll send what's graded later" | — | — | User | Done | session 58cc171f |
| 37 | **Test on throwaway files:** "ill just test on these files i dont care about them" | Fast measurements | — | User | Holds | session 58cc171f |
| 38 | **FL link:** script → SysEx over loopMIDI → Gnomon | FL 2025 blocks sockets and files in scripts | Needs loopMIDI and a port setup; port clashes (#61) | Agreed | **Holds** | `research/m0-findings.md` |
| 39 | **Drop Milestone 0's leftover tests** ("forget the leftover tests") | Enough was measured | Some untested edges | User | Done | session 58cc171f |
| 40 | **FL pointing option (a):** remembered positions relative to the panel, with guards | Accessibility sees nothing inside FL | Accuracy unmeasured | Agreed (the user picked A from Claude's options: "do A") | Replaced by #48 | session 58cc171f |
| 41 | **No accuracy test for option (a):** "nah i dont wanna do this" | The user was tired | Accuracy unknown | User | Done; the live run later showed the problem | session 58cc171f |

## 2026-11-29 / 30: Milestone 1

| # | Decision | Why | Trade-off / cost | Who | Status | Source |
|---|---|---|---|---|---|---|
| 42 | **Milestone 1 approved ("go"):** overlay, engine and two hand-written recipes, no model. The amber state, not red, for detours | Feel first, model later | — | User | Done | `MILESTONE1.md` |
| 43 | **One process, not two** (accessibility on its own thread) | The overlay showed no stalls | Split later if stalls appear | Claude | Holds | `MILESTONE1.md` |
| 44 | **Recipes get `needs`, and `hold: false` for momentary steps** | Without them, the replay bounced between steps | More concepts for recipe writers (and the model) | Claude | **Holds** | `MILESTONE1.md` |
| 45 | **How to explain things to the user:** technical terms are fine, define the Windows- and project-specific ones, no function or variable names | Too hand-wavy, then too detailed | — | User | **Holds** | session 2bd6cba2 |
| 46 | **0.4 s grace** for a step undone by its own action's side effect (inserting a chart deselects the data) | The Excel task looped in the live run | A deliberate break within 0.4 s counts briefly | Claude (fix for the user's report) | **Holds** | `0178d43` |
| 47 | **The card holds its place** for up to 0.6 s between steps, instead of flying to its resting spot and back | The user's "ick" | — | Claude (fix for the user's report) | Holds | `d19e583` |
| 48 | **FL remembered rings off.** The panel highlight turns green when the hint bar confirms the cursor is on the target | Rings centred on the cursor, not the control, and "looked broken" | No precise ring in FL until vision | Claude (fix for the user's report) | **Holds** | `8d4e00f` |
| 49 | **The FL recipe handles the live project:** route the piano off Master first; the Mixer must be open out | The piano plays into Master; the Mixer was shrunk to a bar | Two extra steps, skipped when not needed | Claude (fix for the user's report) | Holds (extended by #65) | `8d4e00f` |
| 50 | **Crash logging** (`crash.log` and thread errors) | An unexplained crash on Excel | — | Claude (fix for the user's report) | Holds | `8d4e00f` |
| 51 | **No live rerun after Milestone 1's fixes;** move on: "what would a rerun gain us? not much" | Little to gain | The new FL steps are only tested automatically | User | Done | `MILESTONE1.md` |
| 52 | **Milestone 1 verdict:** "WOW the speed and flow, far ahead of heyclicky" | Live run | — | User | — | session 2bd6cba2 |

## 2026-12-01: Milestone 2 and the model choice

| # | Decision | Why | Trade-off / cost | Who | Status | Source |
|---|---|---|---|---|---|---|
| 53 | **Milestone 2 approved:** the model writes recipes in the Milestone 1 format; the local engine runs them. "Opus seems excessive… we need speed": choose the model **by testing**, spend under $10 | Keep step advances local | A planner round trip before step 1 | User | Done (#58) | `MILESTONE2.md`, session 2bd6cba2 |
| 54 | **Planner context:** request, screenshot, all facts with their meanings, pointing notes per app, and the accessibility control names | Exact names in the user's language and version | About 3,000 new input tokens per plan | Agreed | **Holds** (expanded by #69) | `brain/context.py` |
| 55 | **The screenshot is the app's area of the screen, including its menus and dialogs, when it's in front.** Never the whole desktop. The user checked it isn't "window only" in the real version | Privacy, fewer tokens; popups are separate windows | Tasks spanning several apps would need more | Agreed | **Holds** | `brain/capture.py` |
| 56 | **Compare Haiku and Sonnet with thinking too** | Completeness | A few cents | User | Done | session 2bd6cba2 |
| 57 | **Doubt about self-grading:** "you are opus too… a bit suspicious". An independent, blind evaluation by Codex, first with **no view of the earlier results**, using its own rubric, requests and references, then re-judging Claude's plans | Claude grading Claude | About $1.20 | User | Done: it found Claude's scoring biased toward Opus | `research/codex-eval/` |
| 58 | **Planner: Claude Opus 5.5 in fast mode** | Fastest to step 1 (median 1.85 s) and best plans in both evaluations; Haiku was clearly worse | About $0.05 per plan, 4× Sonnet; Sonnet is the cheaper fallback | Agreed, after the tests | **Holds** | `research/m2-model-comparison.md` |
| 59 | **Fix the Gnomon bugs Codex found** rather than chase model differences: Excel's last-edit format; reject steps already true before the user acts; formatting facts; guidance on held selections; the FL recipe selects the piano first | These caused most plan failures | — | Claude (fix for the user's report) | **Holds** | `22107c2` |
| 60 | **Fixed spend caps:** comparison runs stop at a ledger total; the app stops planning at `GNOMON_BUDGET` (4.9). The user tops up $5 when asked | Prepaid credit | — | User / Claude | **Holds** | `brain/planner.py` |
| 61 | **FL adapter listens on both MIDI ports** | FL keeps re-linking an output to the script's port | — | Claude (fix for the user's report) | Holds | `3a62093` |

## 2026-12-02: building out Milestone 2, and the first live test

| # | Decision | Why | Trade-off / cost | Who | Status | Source |
|---|---|---|---|---|---|---|
| 62 | **`contains()` stays exact; `contains_text()` is the explicit loose match.** "Allowing it to match fruity delay 3 to delay is bad" | A loose default would accept the wrong plugin | The model must choose between exact and loose | User | **Holds** | `801500b` |
| 63 | **The command bar is a separate window,** the only focusable part of Gnomon. The screenshot is taken at hotkey time | The overlay never takes focus; the app's menus are captured | Focus-stealing rules on Windows | Claude | **Holds** | `477e6d5` |
| 64 | **Steps no fact can confirm** move on 0.8 s after the user's last action (or Done), then a **background check on Sonnet** that steps back with a hint | Your rule #32. Sonnet over Haiku because a wrong "not done" sends the user back | About 1 cent per check; the 0.8 s is a guess | Claude | Holds; to tune live | `a6345a0` |
| 65 | **Plans stream into the engine** (step 1 shows while the rest is written). One **repair round** for plans that fail the checks. A repaired plan **restarts by state** (it had "completed" instantly) | Speed; robustness | A repair costs a second planner call | Claude | **Holds** | `a6345a0`, `add8ce7` |
| 66 | **Full handoff for a fresh session** | Long context | — | User | Done (`HANDOFF.md`) | session 2bd6cba2 |
| 67 | **Goal check** (approved to build 2026-12-02, see #71). The plan proves the *request* is done with a `goal_when` fact condition if it can; otherwise a screenshot check after the final step, which continues if the goal isn't met. "When it's pretty straightforward… it's deterministic" | The live test: "type the formula" was marked done when the user only clicked out of the cell | About 1 cent and 2 s when facts can't prove the goal | User's idea, Claude's design | **Built** 2026-12-02; live test pending | `HANDOFF.md` §3 |
| 68 | **"Look" steps / rechecks** (approved to build 2026-12-02, see #72). A step can hand a fresh screenshot plus facts back to the model, which plans the rest. Use sparingly | The `#NAME?` case: the model had to see the formula before planning the fix | A full planner call each | User's idea | **Built** 2026-12-02; live test pending | `HANDOFF.md` §3 |
| 69 | **Richer Excel facts: approved.** Read continuously: cell formula, value and text, edit mode, more formatting. Read once per request: a capped data table, error cells, sheets, charts. **Fact descriptions move into the cached prefix.** "The cost is cheap… but has huge gains on flexibility and correctness" | The root cause of the live failures: Gnomon saw *that* a cell changed, not *what* is in it | About 1–5 ms per read; tens of ms and under 1 cent per plan | Agreed (the user asked what's still omitted; Claude proposed the split and the caching) | **Built** 2026-12-02 (`research/m2-fact-reads.md`); live test pending | `HANDOFF.md` §3 |
| 70 | **Keep a full written record:** decisions (this file), progress and live runs (milestone files), experiments (`research/`), architecture (`docs/`) | The user expects it to be documented | — | User | **Holds** | session 2bd6cba2 |
| 71 | **Goal check approved as designed** (#67): a fact condition when facts can prove the goal, else a screenshot check ("Checking…" on the card). **If the goal isn't met, continue quietly:** re-plan from the current state and keep guiding with a short line (e.g. "Not quite: one more step"), no Resume press. Unlike a detour (#35), the user is still on task, so waiting for Resume would only add a stop | The user's case: "Done" was said for a request that wasn't achieved | About 1 cent and 2 s per screenshot check; a re-plan when the goal isn't met | User (chose between options Claude offered) | **Built** 2026-12-02; live test pending | this session |
| 72 | **Look steps approved, used sparingly** (#68): the planner instructions tell the model to use one only when it can't plan further without seeing a result | Lets the model see what it couldn't predict (e.g. a formula's error) | About $0.05 and 2 s each | User (chose between options Claude offered) | **Built** 2026-12-02; live test pending | this session |
| 73 | **Same build run also covers:** the Word adapter's fact split (read all the time vs once per request, as #69) before Word's first live use, and bringing `docs/adapter-interface.md` up to Milestone 2. The first-step delay (2.9–4.9 s live vs 1.85 s) is **not** in this run | Word gets the same correctness gains before it's tried; the architecture doc is out of date | More to build before the next live test | User | **Built** 2026-12-02; live test pending | this session |
| 74 | **Facts are read in levels by cost, inside each adapter.** Excel: the sheet list and chart types on every 5th poll, on sheet events, and when the chart count changes; everything else on every event and poll. Word: the selection's main facts on events; paragraph texts (one call) and a few selection facts on every poll; paragraph styles (walked, not indexed) and document-wide facts on every 4th poll | Measured: fetching a sheet object costs ~3 ms in Excel; every Word call ~2–3 ms; Word's old full read on every poll took 135–278 ms, longer than the 120 ms poll interval | Sheet list and chart types can be ~0.3 s late; Word's `paragraph.styles` ~0.5 s late (`selection.style` is immediate) | Claude (implementing #69, #73) | Holds; re-measure live | `research/m2-fact-reads.md`, `75a1432` |
| 75 | **Goal check details** (implementing #71, #72): a fact goal that's false after the last step gets 0.6 s to settle, then a screenshot check as a second opinion, not an immediate re-plan (the model's goal may be stricter than needed). The goal's `changed()`/`grows()` compare with the state when the plan began. The last step's own screenshot check is skipped when a goal check or look follows. Per request: at most 2 goal continuations and 3 look steps; past that the task ends, showing the reason. `goal_when` comes after the steps in the answer, so step 1 isn't delayed | Avoid loops and double checks; keep step 1 fast | A strict fact goal costs one screenshot check (~1 cent, ~2 s) | Claude | Holds; to tune live | this session |
| 76 | **Edit mode is reported as `excel.busy`,** not "editing" | Excel refuses automation calls while a cell is edited, and also while a menu or dialog is open; the adapter can't tell which (with `menu.open` from accessibility, a plan can) | A less specific fact | Claude | **Replaced** by #82: the fact never changed live | `office_excel.py` |
| 77 | **No quiet re-plans. A detour shows Resume and Reroute.** Resume goes back to the same plan (the user knows what happened and will undo it). Reroute (name proposed by Claude, not objected to) asks the planner for a new route from the app as it is now, for the same request, only when pressed | Live run 2: two quiet re-plans ran when the user flicked to another sheet and back, 15 cents for nothing; "too wasteful even for the quality of life it provides" | A Reroute press waits for a planner call (~3-4 s) | User | **Built** 2026-12-02; live test pending | this session |
| 78 | **One action per step: opening a menu, dropdown or gallery is its own step, and the pick is the next** (with `needs: menu.open == True`). Plus a safety net in the engine: while a menu is open, a screenshot-checked step is never assumed done and the goal isn't checked (up to 20 s, in case the menu fact sticks) | Live run 2: "Click Bottom Border's arrow, pick Top and Double Bottom Border" was checked by screenshot while the user was still looking for the item, and the ring stayed on the arrow instead of the item | None found | Agreed (the user proposed splitting; Claude added the safety net) | **Built** 2026-12-02; live test pending | this session |
| 79 | **Plans declare the extra facts they need (`reads`).** Each is a name and a read-only path in the app's object model (`ActiveSheet.Range("A8:B8").Borders(9).LineStyle`), used in conditions as `read.<name>`. Paths are parsed like conditions: property reads and collection lookups only, no methods, no names that act; the value must be plain. The adapters read them with the normal facts only while that plan runs. Office only (FL has no object model to read). The standard Excel set also grows: all four borders, underline, strikethrough, font colour, vertical alignment, wrap, merge, indent; Word: strikethrough, highlight | "Read borders" would be overfitted to one failure; the model knows the object models, so it can ask for exactly what a step needs. "Just have the model declare what to watch" | Reads cost Office calls on every read while the plan runs (at most 8); a bad path costs a repair round | User (Claude proposed the mechanism) | **Built** 2026-12-02; live test pending | this session |
| 80 | **Screenshot checks stay on Sonnet 5.5 with thinking off;** the reason shown is trimmed to one clean sentence | Cheap (~0.4 cent) and 2.3-2.9 s live. Thinking is off for speed; whether it would improve the checks was never measured (an open question, not a finding). The trim: Sonnet once appended junk after its sentence | - | User | **Holds** | this session |
| 81 | **The crash logger writes only the crashing thread's stack** | On Windows it also logs exceptions COM handles itself (Excel's "busy, retry", 1,000+ a run), and dumping the other threads' stacks while they run crashed Gnomon twice in live run 2 | Less detail in a real crash log | Claude (fix) | **Holds** | this session |
| 82 | **`excel.busy` removed** (replaces #76) | Live run 2: Excel delays automation calls while a cell is edited rather than refusing them, so the fact never turned true; a plan could have read it as "not editing" | No edit-mode fact | Claude (fix) | **Holds** | this session |
| 83 | **The per-request sheet contents include the other sheets** (up to 4, 30 cells each) | Live run 2: the user asked from an empty sheet about data on another, and the planner spent a look step (4 cents, ~2 s) just to see it | ~10 ms more per request | Claude | **Built** 2026-12-02 | this session |
| 84 | **Excel's newer formatting facts (#79) are read on the polls after each action, not on selection events** | Measured: the four border edges are ~40% of a read; selection steps shouldn't wait for them. Borders still show within ~60 ms of the click | For ~60 ms after a selection change, those facts describe the previous selection | Claude | **Holds** | this session |

---

## Still open

- **Does thinking make Sonnet's screenshot checks better?** Off for speed since #64; never measured (#80). A blind check if it matters.
- **Mid-task change of mind and side questions** (deferred since #12).
- **What the course grades** (the user will send it).
- **Whether Gnomon may scroll** an app to bring a target into view (default no).
- **Voice:** a local voice or a cloud voice, and the real-time voice front HeyClicky uses (#9, #19, #33).
- **Is the 95% bar per pointer or per task?** (#15)
