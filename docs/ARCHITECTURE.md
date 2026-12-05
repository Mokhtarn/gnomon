# Gnomon: architecture and API

Status: current as of 2026-12-05 (decision 112, 174 tests passing). This is the entry point. The detailed reference for adapters, facts, pointing, the condition language and the engine rules is [adapter-interface.md](adapter-interface.md); every design choice is logged with its reason in [DECISIONS.md](DECISIONS.md) and cited here by number (#NN).

## 1. What Gnomon is, in one paragraph

Gnomon is a guide that sits on top of a Windows app (FL Studio, Excel, Word, or any app with accessibility). The user types what they want. A model writes a short plan once; each step names a control to point at and a **condition on the app's live state** that proves the step is done. Gnomon rings the control, the **user** does the action, and a local engine moves to the next step the moment the condition turns true, with no model call. Models come back only where facts can't answer: a step no fact can confirm, a control no adapter can locate, and side questions. **Gnomon never clicks or types.** Its one action on an app is the opt-in Hear it preview (#109).

## 2. Components

```
 Ctrl+Alt+G ─▶ command bar ──request──▶ context ──▶ planner (Opus 5.5 fast, streamed)
                                          ▲              │ steps, one at a time
          adapters ──facts, details,──────┘              ▼
          │          knowledge                     local checks ──errors──▶ one repair round
          │                                              │
          └──Change events──────────────▶ engine ◀── steps
                                            │  ▲
                 locator ◀── target ────────┤  └── step check / goal check (screenshot, Sonnet 5.5)
                 (ladder: adapters,         ▼
                  regions, kept boxes,   view ──▶ overlay: ring + card   (never takes focus)
                  vision Haiku→Sonnet)

 Ctrl+Alt+W ─▶ question popup ──▶ Sonnet 5.5 (screenshot, facts, plan, history) ──▶ answer
                                   SHOW: → locator (Show me)    GUIDE: → planner (Guide me)
```

| Component | Code | Job |
|---|---|---|
| App, hotkeys, wiring, watchdog | `gnomon/src/gnomon/app.py` | Starts adapters per app, routes requests, records events, replaces stuck adapters (#96) |
| Adapters | `adapters/office_excel.py`, `office_word.py`, `uia.py`, `winwin.py`, `fl/script.py`, `fl/panels.py`, `fl/content.py`, `fl/primer.py` | Turn the app into **facts** (cheap, continuous), **details** (read once per request), **knowledge** (what's installed) and **locations** |
| Plan-declared reads | `core/reads.py` | Validates read-only object-model paths a plan asks for (#79) |
| Context | `brain/context.py`, `brain/capture.py` | Gathers screenshot (at hotkey time), facts, details, controls on screen, knowledge, earlier requests |
| Planner | `brain/planner.py`, `brain/prompt.py` | One streamed call; JSON plan (`PLAN_SCHEMA`); spend ledger and cap |
| Local checks | `brain/checks.py` | Rejects unknown facts, conditions that don't compile, steps already true, bad targets; one repair round (#65) |
| Engine | `engine/engine.py`, `engine/conditions.py`, `engine/recipe.py` | Advances, steps back, detects detours and mistakes, explore steps, goal check; driven only by `Change` events |
| Step and goal checks | `brain/verify.py` | Screenshot checks on Sonnet 5.5, only for steps no fact can confirm (#64, #67) |
| Locator | `locator/locator.py`, `locator/seen.py`, `brain/vision.py` | The pointing ladder, every 0.12 s (§6) |
| Side questions | `brain/ask.py`, `stage/popup.py`, `stage/popup.qml` | The question popup (#99, #100, #104) |
| Follow-up memory | `brain/memory.py`, `brain/session.py` | The last 3 requests in this window, last 15 min (#95) |
| Overlay | `stage/stage.py`, `stage/overlay.qml`, `stage/bar.qml`, `stage/cardplace.py` | Ring, soft region, card, command bar; layered, click-through, never activated (#63) |
| Input | `input/rawinput.py`, `platform/winevents.py` | Raw Input (clicks, keys, wheel) and window events: "the user acted" triggers polling |
| Lab tools | `lab/` | Evaluations: blind planner comparison, vision set, side-question checks, replay |

## 3. One request, end to end (measured)

The "continue with synth" request from the friend's test, run `20261205-024531` (the run log is local: `gnomon/runs/20261205-024531/events.jsonl`, 722–972 s).

| Moment | What happens | Measured |
|---|---|---|
| Hotkey | Screenshot of the app window; context gathered while the user types | |
| Request sent | Opus 5.5 fast, effort low, streamed | first token 1.61 s |
| Step 1 on screen | `StepStream` hands each complete step to the checks, then the engine; step 1 shows while the rest is written | **1.91 s** |
| Plan complete | 4 steps; cost $0.064 | 3.65 s |
| Ring on "+" | No adapter names it inside FL's panel, so vision: Haiku, sure | 1.15 s, $0.0001 |
| User clicks "+" | Menu opens; `menu.open` turns true; `open_add` done | |
| Next ring | Engine sees the fact change, advances; frame drawn | **7.1 ms** after the click |
| Ring on FLEX | Vision (Haiku, sure) | 0.79 s |
| User picks FLEX | `grows(channel.names)` true | next ring **11.2 ms** after the click |
| Explore step | "Try: SYN Hasti, SYN Mona, SYN Sarina, Synth Strings 1"; Hear it pressed once, then every pick played itself 0.35 s after loading (11 previews) | |
| Side question | "i dont know what a c e are help me out": Sonnet 5.5, with screenshot | first words 1.75 s, $0.025; Show me found the Piano roll by vision |
| Done | The user presses Done on the last explore step | task cost ≈ $0.09 |

**Across every logged run** (n = 100 advances, Excel, Word and FL): click to next ring median **56 ms**, 90% under 153 ms. FL is fastest (7–29 ms above); Excel and Word are polled every 60–120 ms after an action. A screenshot step check, for comparison: median 2.1 s and 0.5¢ (n = 23).

## 4. Every model call

| Call | Model | When | Typical | Code |
|---|---|---|---|---|
| Plan | Opus 5.5, fast mode, effort low, no thinking | Once per request; again for a repair round, a look step (≤3), a goal not met (≤2), or Reroute | step 1 in 1.9–3.7 s live; 1.86 s median offline (n = 10); $0.05–0.10 | `brain/planner.py` |
| Repair | same | A streamed step failed the local checks; once | | `brain/checks.py` |
| Step check | Sonnet 5.5, thinking off | Only for a step whose condition can't be written on exact facts; runs in the background after the step is assumed done | median 2.1 s, $0.005 (n = 23) | `brain/verify.py` |
| Goal check | Sonnet 5.5 | After the last step when the fact goal fails or there is none | ~1¢ | `brain/verify.py` |
| Vision | Haiku 5.5, then Sonnet 5.5 only if Haiku isn't sure | A target no adapter can locate; ≤3 asks a step; never for cells, text or windows | median 1.3 s; a precise ring on 36 of 42 targets (35 right, 1 wrong), a soft region on the other 6 | `brain/vision.py` |
| Side question | Sonnet 5.5, streamed plain text | Each popup question | first words 1.4–1.75 s; ~2.5¢ | `brain/ask.py` |

Why these models: the planner was chosen by a blind evaluation (Codex scored 72 plans from six model settings on 12 unseen requests): Opus 5.5 fast had the best quality (96.1/100), the fewest bad plans (2/12) and the fastest first step (1.86 s), at the highest cost per plan ($0.048). Full method and tables: [research/codex-eval/report.md](../research/codex-eval/report.md).

## 5. APIs

### 5.1 Adapter interface

The `Adapter` protocol is in `core/types.py`, documented in [adapter-interface.md § The adapter interface](adapter-interface.md#the-adapter-interface). Since Milestone 2 it has optional methods, all defaulting to nothing so the core never asks which app it is:

| Method | Purpose | Decision |
|---|---|---|
| `content() -> list[str]` | Stable summary of what the app has (cached prompt block) | #105 |
| `primer() -> str` | Hand-written know-how (FL: Browser folders, Piano Roll keys, step positions) | #105, #107, #112 |
| `knowledge(text) -> list[str]` | Installed items matching a request (FL: ~13,000 names, 0.2 s scan) | #105 |
| `preview() -> bool` | Play the current choice without changing the project (FL: a C chord on the selected channel) | #109 |

### 5.2 The plan (model output)

`brain/prompt.py`, `PLAN_SCHEMA` (strict JSON schema, so the model can't add fields):

| Field | Meaning |
|---|---|
| `kind` | `plan`, `question` (one clarifying question with `choices`), or `recipe` (use a hand-verified recipe) |
| `title`, `params` | Title; named expressions usable in conditions as `$name` |
| `watch` | Facts whose unexplained change is a detour |
| `reads` | ≤8 extra facts as read-only object-model paths (Office only, #79) |
| `steps[]` | `id`, `caption`, `why`, `target {label, role, within, hover[]}`, `done_when`, `hold`, `needs`, `mistakes[]`, `look`, `explore`, `options[]`, `track` |
| `goal_when` | A condition that proves the whole request |
| `mistakes[]`, `recap` | Known wrong moves with a correction; the closing line |

A real step (run `20261205-024531`):

```json
{"id": "pick_flex", "caption": "Choose FLEX",
 "why": "FLEX is a free preset player with ready-made synth sounds.",
 "target": {"label": "FLEX", "role": "menu_item", "within": "menu", "hover": ["FLEX"]},
 "done_when": "grows(channel.names)", "hold": false, "needs": "menu.open == True",
 "mistakes": [], "look": false, "explore": false, "options": [], "track": ""}
```

### 5.3 Conditions and reads

- **Conditions** (`engine/conditions.py`): a Python subset parsed with `ast` and evaluated by a small interpreter; nothing is executed. Grammar and functions: [adapter-interface.md § The condition language](adapter-interface.md#the-condition-language). Text `==`/`!=` ignore case and edge spaces (#112).
- **Reads** (`core/reads.py`): a path must start at one of the app's roots and use only property reads and lookups with literal arguments; any name that acts (`Delete`, `Select`, `Add…`, `Save…`) is rejected; the value must be plain. [adapter-interface.md § Plan-declared reads](adapter-interface.md#plan-declared-reads-decision-79).

### 5.4 Side-question protocol

`brain/ask.py`. Input: the question, a fresh screenshot of the app window (Screen is on by default; one click turns it off, #104), live facts, the active plan and current step, follow-up memory, and the last 4 popup Q&As. Output: plain text (≤60 words; ≤200 for Tell me more), streamed, optionally ending with hidden lines:

```
SHOW: <control name>     → "Show me": the locator rings that control (same ladder as steps)
GUIDE: <a request>       → "Guide me": sent to the planner as if typed in the bar
```

A side question never touches the engine: the running task keeps its state.

### 5.5 Event log

Every run writes `gnomon/runs/<YYYYMMDD-HHMMSS>/events.jsonl`: one JSON object per line, `t` (seconds, `perf_counter`) and `kind`. The run folder also has `crash.log`. Main kinds (counts from the 12-05 runs):

| Kind | Fields | Meaning |
|---|---|---|
| `adapter` | `name`, `status`, `reason`, `replaced` | Adapter started, degraded, down or replaced |
| `change` | `source`, `cause`, `changed`, `removed` | A fact change (11,116 on 12-05) |
| `request` | `text` | What the user typed |
| `plan_done` | `plan`, `timings` (`first_event`, `step1`…`stepN`, `total`, `speed`), `cost`, `json` | A planner call finished; the full plan |
| `first_step_shown` | `t_ms` | Time from request to step 1 on screen |
| `step` | `step`, `index`, `reason` (`start`, `advance`, `assumed`, `back`, `chosen`…) | The engine moved |
| `timing` | `action_to_change_ms`, `change_to_frame_ms`, `action_to_frame_ms`, `action` | Latency from the user's action to the next frame |
| `vision` | `label`, `found`, `sure`, `ms`, `cost`, `error` | One vision call |
| `step_check`, `verify` | `done`, `ms`, `cost` / `ok`, `reason` | Screenshot step check and its outcome |
| `goal_check`, `goal_result` | | The check after the last step |
| `repair`, `repair_done` | | The repair round |
| `detour`, `resume`, `reroute` | | Off-script handling |
| `mistake` | `step`, `say` | A known mistake's correction shown |
| `question`, `answer`, `show_me` | `q`, `shot`, `cost`, `timings`, `show`, `guide` | Side questions |
| `hear`, `preview`, `chosen` | | Explore steps and Hear it |
| `task_start`, `task_done`, `task_stop` | | Task lifecycle |
| `adapter_stalled` | `name`, `for_s` | The watchdog caught a stuck adapter |

Run logs contain typed requests, questions and file paths, so they are kept local (git-ignored); the spend ledger is `%LOCALAPPDATA%\Gnomon\spend.jsonl`.

### 5.6 User interface and configuration

| Keys | What |
|---|---|
| Ctrl+Alt+G | Command bar (the only window Gnomon focuses) |
| Ctrl+Alt+W | Question popup (also **?** on the card) |
| Ctrl+Alt+X | Stop the task or the planning |
| Ctrl+Alt+R | Resume after a detour |
| Ctrl+Alt+T | The two hand-written recipes |
| Ctrl+Alt+Q | Quit |

| Setting | Where | Default |
|---|---|---|
| API key | `ANTHROPIC_API_KEY` in `.env` (repo root or `gnomon/`), git-ignored | required |
| Spend cap | `GNOMON_BUDGET` env var, dollars of recorded spend | 9.6 (`app.py`) |
| Kept vision boxes, card position, FL content cache | `%LOCALAPPDATA%\Gnomon\seen.json`, `card.json`, FL cache | |

Run: `cd gnomon && uv run python -m gnomon`. FL Studio also needs loopMIDI and the Gnomon Probe script (setup in [gnomon/README.md](../gnomon/README.md) and `research/m0-fl-notes.md`).

## 6. Pointing: the locator ladder

Cheapest first, every 0.12 s (`locator/locator.py`); details in [adapter-interface.md § Pointing](adapter-interface.md#pointing).

1. **Exact adapters:** UI Automation by name (a hidden item rings its way in, #85), Office cells and text.
2. **Regions:** FL's panels (Channel Rack, Mixer, Piano Roll, Browser, plugin windows): a soft area that turns green on hover.
3. **Kept and remembered vision boxes:** valid while the window keeps its size and a 12×8-pixel fingerprint under the box matches; anchored to the FL panel they were found in (#108); hovered boxes saved.
4. **Cloud vision:** after a 0.25 s grace for accessibility; Haiku 5.5, then Sonnet 5.5 only if Haiku isn't sure; ≤3 asks a step; a ring only on a sure answer, else the soft region (#89). After a miss, one more look each time the user scrolls and pauses 0.6 s (#112). Gnomon never scrolls.
5. **Look-ahead:** the next step's target is searched while the user does this one (#90).

A vision ring is dropped when the user hovers it and the app names a control-sized element with no word in common with the target (#92).

## 7. The engine

Rules (advance, skip ahead, step back after 0.4 s, `needs`, baselines, screenshot-checked steps assumed done 0.8 s after the last action, mistakes, detours, menus, hidden targets) are tabled in [adapter-interface.md § The engine](adapter-interface.md#the-engine). Added since:

| Rule | Behaviour | Decision |
|---|---|---|
| Explore step | A choice of taste: "Try: …", "Now: <tracked fact>", **Use this one** finishes it; nothing done during it is a detour; never assumed done | #106 |
| Hear it | Plays the current pick; after one press, each new pick plays 0.35 s after it loads | #109 |
| Look instead of step back | If `needs` breaks right after the user changed exactly what the step checks, assume done and verify by screenshot | #93 |
| Done nudge | On a Done / Use this one step, acted then idle 6 s: "Press Done when you're happy with it." | #112 |
| Continuation | Goal not met after the last step: "Not quite: one more step", the planner continues from the app as it is (≤2) | #67, #71 |

## 8. Failure Matrix

| Failure | Detected by | Gnomon's response | What the user sees | Evidence |
|---|---|---|---|---|
| Office adapter stuck inside a COM call (timeout) | The adapter's reading loop stops beating its heartbeat for 5 s (checked once a second) | A fresh adapter of the same kind starts on the same app and is swapped in once up, with the plan's reads and a fresh snapshot; the stuck one is dropped when its call returns; ≤1 try per 20 s | The task keeps running | #96; `tests/test_watchdog.py`; `adapter_stalled` events |
| A plan breaks a rule | Local checks on each streamed step and the whole plan | One repair round with the errors | A corrected step | #65; `tests/test_brain.py`; `repair`, `repair_done` events |
| Fast mode rate-limited | `RateLimitError` from the API | The same call again at standard speed | A slower first step | `brain/planner.py` `plan()`; `timings.fell_back_to_standard` |
| API or connection error | `APIStatusError`, `APIConnectionError` | The call returns an error result; nothing in the app changes | "Couldn't plan that" with the reason (questions: "Couldn't answer that") | `brain/planner.py`, `app.py` `_run_plan` |
| User goes off-script | A watched fact changes that no step explains | Stops; no quiet re-plan | Amber card: **Resume** or **Reroute** | #77; `tests/test_engine_plan.py`; `detour` events |
| User does a known wrong move | A step's `mistakes` condition holds | A one-line correction while it holds | "That's another sound. Ctrl+Z, then…" | `mistake` events |
| Vision can't find the control | `found: false`, or Haiku unsure then Sonnet unsure; ≤3 asks | No ring rather than a wrong one; the soft region if there is one; looks again after a scroll | "Couldn't spot X in Y. Scroll if it's further down; I'll look again." | #89, #112; `vision` events |
| A vision ring is wrong | Hover shows a control with no word in common | The box is dropped for that step | The ring disappears | #92; `vision_drop` events |
| Adapter can't start (FL without loopMIDI, or no reply from the script) | `start()` returns health `down` with a reason and a fix | The other adapters carry on | The reason and the fix | `adapters/fl/script.py`; `adapter` events |
| Spend cap reached | Ledger ≥ `GNOMON_BUDGET` | `BudgetExceeded` is raised before any call, so nothing is spent; the session turns it into an error result | "Couldn't plan that: Spending cap reached … Raise GNOMON_BUDGET to go on." (before 12-05 the planning thread died silently) | `brain/session.py` `_plan`; `tests/test_session.py` |

The case traced end to end on the slides: the "Smigen Boom" sample below the fold (run `20261205-024531`, 422–515 s): three `vision found: false`, 48 s with no ring, a side question that pointed at the Browser, then the user found it. Fixed in #112 (folder-by-folder steps, a re-look after each scroll). One known false alarm remains: FL names a loading sample "Sampler" for ~0.1 s, which can flash a wrong-sound correction.

## 9. Security and human control

| Boundary | How it's enforced |
|---|---|
| Gnomon never acts in the app | No click, key or scroll injection anywhere in the code (the only `PostMessageW` calls go to Gnomon's own hidden window, `input/rawinput.py`). The overlay is layered, click-through and never activated (#63). The one action is Hear it (#109), which plays notes and doesn't change the project, only when pressed |
| Plans are data | The plan is JSON validated against a strict schema; conditions are parsed with `ast` and interpreted, never `eval`'d |
| Reads can't write | Plan-declared reads are validated as read-only property paths; acting names are rejected (`core/reads.py`) |
| The user approves every change of course | No quiet re-plans: Reroute only when pressed (#77); explore steps finish only on Use this one; Done is the user's |
| What leaves the machine | Screenshots of the app window only (never Gnomon's own windows), sent to the Anthropic API with the request or question; the app doesn't save them (only the lab recorder `lab/record.py` writes `screen.jpg`). Screen can be turned off for questions (#104) |
| Spend | A hard cap on recorded spend (`GNOMON_BUDGET`) |
| Secrets | The API key is read from `.env` and never logged |

Prompt injection through app content is tested offline with a fixture workbook (`tests/test_security.py`, `fixtures/injection.xlsx`); the system prompt says app content is data, never instructions. Residual risk: injected text could still make the model *tell* the user to do something harmful; a plan can't make Gnomon click, type, write to the app or run code. Full threat model: [../evaluation/security/README.md](../evaluation/security/README.md). The extended Failure Matrix, with expected vs observed and tests: [../evaluation/failure-matrix.md](../evaluation/failure-matrix.md).

## 10. Threads

Qt (overlay, bar, popup) on the main thread; the engine on its own; Raw Input, window events, the locator, look-ahead, each adapter and each model call on their own threads, talking only through queues and Qt signals. Office adapters each own one single-threaded COM apartment. Details: [adapter-interface.md § Threads](adapter-interface.md#threads).

## 11. Tests

```
cd gnomon
uv run pytest          # 207 passed (2026-12-05, Windows); Linux/macOS: 189 passed, 12 skipped. No API key or app needed
```

| Area | Files |
|---|---|
| Conditions and reads | `test_conditions.py`, `test_reads.py`, `test_facts.py` |
| Engine | `test_engine_plan.py`, `test_engine_excel.py`, `test_engine_fl.py`, `test_goal.py`, `test_explore.py`, `test_replay_fl.py` (replays recorded FL sessions) |
| Planner side | `test_brain.py`, `test_knowledge.py`, `test_followups.py`, `test_session.py`, `test_friend_fixes.py` |
| Pointing | `test_vision_rung.py`, `test_fl_panels.py`, `test_fl_adapter.py` |
| Robustness and UI | `test_watchdog.py`, `test_ui_controls.py`, `test_cardplace.py`, `test_ask.py` |

## 12. Known limits

- One app at a time; a task can't span apps.
- Deep apps need an adapter (Word 411 lines, Excel 605, FL ~990); without one, UI Automation and vision, slower and less certain.
- 5–20¢ a task on Opus 5.5 fast.
- Windows only.
- Known bugs, not fixed (the 12-05 cut-off): the Excel ring blinks while a cell is being edited; Excel reads can go empty on a second busy error code; the "Sampler" false alarm in FL; `crash.log` grows with handled COM exceptions.
