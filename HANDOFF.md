# Gnomon: handoff (2026-12-02)

For a new Claude Code session picking up this project. Read this file first, then `MILESTONE2.md` ("Progress"). The previous handoff (2026-11-03) is in `research/handoff-2026-11-03.md`. Its plan is out of date, but its clicky-windows verdict and HeyClicky research still stand.

---

## 1. Working rules (from the user, every turn)

- **End every reply with "What happened"** (what was done, files touched) **and "Assumptions"** (anything assumed). This is a standing rule, also in memory.
- **The user's taste:** "Steve Jobs pilled". Gnomon must feel responsive, ambient and premium. Slow or clunky is a failure. Speed is the top priority.
- **Explanations:** technical terms are fine; define Windows- or project-specific ones. Don't go down to function and variable names unless asked. The user found one explanation too hand-wavy and a later one too detailed. Aim for mechanisms: what a thing is, what we get from it, how it's used.
- **Ask before** writing outside `Gnomon\`, installing software, or anything outward-facing.
- **Games:** the user plays League of Legends on this PC. **Never pop windows or overlays, or take screenshots, while a game is in front.** Check the foreground app first. App-window captures via PrintWindow don't capture what's in front.
- **API key:** in `.env` at the **repo root** (`Gnomon\.env`, git-ignored). The planner reads it itself. **Never open, print or copy it.** An attempt to print its prefix was blocked.
- **Budget:** prepaid Anthropic credit of about $5, and the user tops up $5 when asked. **Spent so far: $2.90** (ledger `%LOCALAPPDATA%\Gnomon\spend.jsonl`; `from gnomon.brain.planner import spent`). Tell the user before a run that would pass the remaining credit. The app stops planning at `GNOMON_BUDGET` (default 4.9). The user also has $5 of OpenAI credit; Gnomon's own LLM is Anthropic only.
- **Don't grade your own model family unblinded.** Claude scored Opus highest, the user objected, and a blind Codex evaluation found the scoring biased (section 6). For model choices, offer a blind or independent check.
- **Keep the record current. The user expects it.**
  - Every decision goes in `docs/DECISIONS.md` (oldest first; append at the bottom; mark replaced ones): what, why, trade-off, who decided, status, source.
  - Progress, measurements and live-run results go in the milestone file (`MILESTONE2.md` "Progress", one "Live run" section per session).
  - Experiments go in `research/`.
  - Architecture changes go in `docs/adapter-interface.md`. **It is out of date:** it stops at Milestone 1 and has nothing on the planner, command bar or streaming. Update it.
  - Run logs and the spend ledger are local only, so summarise anything important into those files.
- **Commits:** commit when a piece is done, on `main` (the user hasn't asked for branches or PRs). End commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## 2. What Gnomon is

A **general-purpose Windows desktop guide**. You type what you want. Gnomon overlays the app, points at the next control, and moves on by itself when the app's state shows the step is done. **The user does every action.** It must be polished on **Excel, Word and FL Studio 2025** (Blender is dropped), and work more slowly elsewhere (vision, Milestone 3). Voice is off. Text only. The caption wording is still a placeholder.

**Architecture,** agreed 2026-11-03, refined in `PLAN.md`:
- **Adapters:** pluggable sources of app knowledge. The engine and the model never know which adapter answered.
- **Local step engine:** advances on well-defined facts with no model call.
- **Model as planner:** writes the plan; called again only for detours, re-plans and checks.
- **Overlay:** never takes focus.

**Off-script rules (user decisions):**
- skip ahead when a later step is already done
- a known mistake gets a short local correction
- an unexpected change is a quiet amber state with a **Resume** button; a re-plan starts quietly and is shown only on Resume (2026-11-29)
- never nag

## 3. Status

| Milestone | State |
|---|---|
| 0: measurements (Excel, Word, FL) | Done. `research/m0-findings.md`, `docs/adapter-interface.md` |
| 1: overlay, engine, two hand-written recipes, no model | Done. Live run 2026-11-30. `MILESTONE1.md` |
| 2: the model writes the plan | **Built; live testing started 2026-12-02.** `MILESTONE2.md` |
| 3: vision (unknown apps, precise pointing inside FL) | Planned (`PLAN.md`) |
| 4: app packs (more recipes, richer facts) | Planned |
| 5: diagnosis ("the piano sounds robotic") | Planned |
| 6: polish (hold-to-speak, voice, recap, setup) | Planned |
| 7: evaluation and demo | Planned |

### Where the conversation stopped (2026-12-02)

The user tested Milestone 2 live in Excel (run `gnomon/runs/20261202-173605`) and raised a design problem: **done conditions are too weak.** "Type =SUM(...) and press Enter" completed when the user just clicked out of the cell. The cause is that the Excel adapter only reports *that* a cell was committed (`sheet.edits`), not *what's in it*, so the model used "an edit happened" as its proof of done.

**All three parts are APPROVED by the user (2026-12-02; decisions 69, 71, 72). Build them in order without asking again.** For part 2, a goal that isn't met continues *quietly* (re-plan from the current state, short line on the card, no Resume press). Part 3's look steps are to be used sparingly. The same build run also covers the Word fact split and updating `docs/adapter-interface.md` (decision 73). The first-step delay is not in this run.

1. **Richer Excel facts.** The user's reasoning: it costs tens of ms and under a cent per plan, and gains a lot of flexibility and correctness. Split the facts by how they're read:
   - **Read continuously** on selection events and the 60 ms bursts after the user acts. These are cheap, and needed for exact done conditions:
     - the formula and displayed text (and value) of the selected cell
     - the same for the last edited cell
     - whether Excel is in cell-edit mode
     - more formatting: italic, font name and size, fill colour, alignment
   - **Read once per request,** during context gathering (while the user types in the bar), and capped. These are context for the model, not polled:
     - a small table of the used range's values (e.g. the first 50 cells)
     - `sheet.errors`: each error cell with its text and formula, e.g. `Sheet1!A1 #NAME? (=SUMM(...))`
     - the list of sheets
     - each chart's type and source range
     - Excel tables and named ranges, if cheap
   - **Cache the fact catalogue.** The per-app fact descriptions never change, so move them into the cached prefix: after the instructions, before a cache breakpoint, and ahead of the per-request part. This cuts their cost to about a twentieth and removes their latency. The values stay in the per-request part.
   - **Measure** the new reads live: per-read ms in `office_excel.py`, and whole-sheet reads on the test file and a larger sheet.
   - **Update** the planner instructions (prove the result with content facts, not "an edit happened"), the checks, and the tests.
2. **Goal check.** Each plan gets a `goal_when` condition that proves the *request* is achieved.
   - If it can be written, the result is deterministic and nothing extra happens (e.g. a chart).
   - If not, after the final step Gnomon screenshots the app and the model checks it against the request; the card shows "Checking…".
   - If the goal isn't met, it continues from the current state (re-plan) instead of saying Done.
   - This is the user's idea.
3. **"Look" steps** (the user calls them rechecks). A step flagged `look` sends a fresh screenshot plus facts to the planner when done, and the rest of the plan is written from there. Example: "Click the cell so I can see the formula." The model should use them sparingly.

Note for the user's assumption: **not every unexpected click triggers a re-plan.** Only changes to a plan's *watched* facts do. That's a further reason for the goal check.

Already fixed from that run (`add8ce7`):
- A repaired plan restarts by state under a new id. Keeping the step number had put the user past the end of a shorter plan, so it "completed" instantly.
- A streamed step that fails the checks isn't run.
- Plans are now logged as `plan_done.json` and `repair_done.json` in the run log.

## 4. How it works (Milestone 2)

**A request:**
1. Ctrl+Alt+G in Excel, Word or FL opens the **command bar** (`stage/bar.qml`, `Bar` in `stage/stage.py`). It's a separate window, the only focusable part of Gnomon; Enter or Esc hands focus back to the app.
2. **At hotkey time,** the app's area is screenshotted, including its open menus and dialogs. While the user types, adapters connect and the context is gathered (`brain/context.py`): facts with their catalogue, pointing notes per app, and the accessibility control digest.
3. **Enter:** the card shows the request and pulsing dots. `brain/session.py` streams the planner call (`brain/planner.py`, `StepStream` parses each step as it arrives).
4. **Each step is checked** (`brain/checks.py`) and handed to the engine at once. Step 1 appears at about 1.85 s median.
5. **The engine** (`engine/engine.py`) runs plans that are still arriving. If the user finishes the last step that has arrived, it waits ("One moment...").
6. **When the plan is complete:**
   - check errors → one **repair round**, and the repaired plan restarts by state
   - kind `recipe` → start that hand-written recipe
   - kind `question` → choice buttons on the card
7. **Steps no fact can confirm** (`check: "model"`) are assumed done 0.8 s after the user's last action (`SETTLE_S`), or when they click **Done**. A background **step check** (`brain/verify.py`, Sonnet 5.5 with thinking off, about 1 cent) steps the user back with a hint if it fails.
8. **A detour** (a change to a watched fact that no step or mistake explains) shows the amber state and starts a **quiet re-plan**. Resume uses it if it's ready.

**The engine's rules:**

| Rule | Behaviour |
|---|---|
| Advance | When the current step's `done_when` is true |
| Skip ahead | To the highest done step, but only if every earlier `hold` step still holds |
| Step back | When an earlier `hold` step stops holding for 0.4 s (`GRACE_S`) |
| Grace for side effects | A hold step that broke less than 0.4 s ago still counts as held, so an action that undoes an earlier step as a side effect still finishes. Example: inserting a chart deselects the data |
| `needs` | Go back one step if it stops holding |
| Baselines | Each step snapshots the facts on entry; `changed()` and `grows()` compare against that snapshot |

**The condition language** (`engine/conditions.py`): a Python subset parsed with `ast`. Nothing is executed.
- **Names:** dotted fact keys; `k("key with spaces")`; `$param`.
- **Exact matching:** `contains(list, x)` is **exact** list membership, ignoring case. The user insisted: a loose match would accept "Fruity Delay 1" for a step that says "Fruity Delay 3".
- **Loose matching:** `contains_text(list, "delay")` is the explicit opt-in.
- **Other functions:** `matches`, `between`, `len`, `lower`, `lookup`, `index_of`, `exists`.
- **`changed()` and `grows()`:** `changed()` is false while the baseline value was None. Adapters therefore publish known starting values (e.g. `sheet.edits = 0`).

**Local checks** (`brain/checks.py`). Each finding is an error, a warning or an info note:
- **Errors** (sent to the repair round):
  - an unknown fact
  - a condition that doesn't compile
  - an unknown param
  - an FL target without a panel
  - a bad Excel range
  - **a momentary step or the last step whose condition is already true before the user acts**
- **Warnings:** a control name not on screen now (it's often in a tab or menu that opens later).
- **Info:** a step will be checked by screenshot.

**Planner instructions** (`brain/prompt.py`):
- They're cached and contain the answer's JSON schema; the two YAML recipes are included as worked examples.
- A "Pitfalls" section came from the Codex findings: exact `contains`, `changed()` from None, fact formats, already-true steps, held selections, prerequisites.

## 5. Code map (`gnomon/src/gnomon/`)

| Path | What |
|---|---|
| `app.py` | Wiring. The `APPS`/`STACKS` per app, hotkeys (Ctrl+Alt+G ask, T hand-written tasks, R resume, Q quit), ask/submit/choose/resume, background checks and re-plans, adapter connection |
| `core/types.py` | `Change`, `Target`, `Location`, `Health`, `KeySpec`, `BaseAdapter` (`publish` diffs; `pointing()` help for the planner; `unsubscribe_all`) |
| `engine/` | `engine.py` (step machine, partial plans, model-checked steps, verify), `conditions.py`, `recipe.py` (YAML → `Recipe`/`Step`; `Step.check`, `Recipe.partial`) |
| `recipes/` | `excel_chart.yaml`, `fl_reverb.yaml` (the FL recipe now has `select_piano` before `route_piano`, because the project opens with Sampler selected) |
| `adapters/` | `winwin.py` (foreground app), `uia.py` (accessibility: ribbon tab, menus via popup-window polling, hover, locate by name, `digest()`), `office_excel.py`, `office_word.py` (new in Milestone 2, untested live), `fl/script.py` (MIDI link; listens on both ports; registry diagnosis of FL MIDI settings), `fl/mapping.py`, `fl/panels.py` (regions, `menu.open`, `view.shown`) |
| `locator/` | Ladder: exact adapters → region adapters. **Remembered positions are off** (`USE_MEMORY = False`): in FL they centred on the cursor and looked broken |
| `stage/` | `overlay.qml` (ring, region glow that turns green on hover, card: step, done, notice, thinking, question, Done button), `bar.qml`, `stage.py` (`Stage`, `Bar`) |
| `brain/` | `capture.py` (app area with popups when in front, PrintWindow otherwise), `context.py`, `prompt.py`, `planner.py` (`MODELS`, `PRICES`, ledger, budget, streaming, repair turn, fast→standard fallback on rate limit), `checks.py`, `session.py`, `verify.py` |
| `lab/` | `recorder.py` (run logs), `replay.py` (Milestone 0 FL replays), `record.py` (record a context), `compare.py` (model comparison; `--requests`), `blind.py` (blind bundle with the key outside the repo; un-blind scores), `requests.yaml`, `requests_codex.yaml` |
| `platform/` | `win.py` (Win32 via ctypes; `bring_to_front`), `winevents.py` |
| `input/rawinput.py` | Raw Input (not hooks) plus `RegisterHotKey` |

**Facts by app** (full lists in each adapter's docstring):
- **Excel:** `selection.range`, `sheet.used_range`, `sheet.charts`, `sheet.last_edit` (an address), `sheet.edits` (a counter), `selection.bold`, `selection.number_format`; plus UIA's `tab.selected`, `menu.open`, `menu.name`.
- **Word:** `paragraph.styles`, `paragraph.texts` (first 20), `selection.*`, `document.*` (body font, tables, page numbers, length).
- **FL:** `view.visible`, `view.focused`, `view.shown`, `mixer.*`, `channel.*` (routes, names, selected), `reverb.param.*`, `plugin.focused`, `hover.label` (the hint bar).

**Tests:** `gnomon/tests/`, 49 passing. They include replays of the Milestone 0 FL sessions, the Excel and FL engine, streaming plans, the session with a fake planner, and the checks.

## 6. Model choice and evaluations

- **Planner: Claude Opus 5.5 in fast mode** (`opus_fast`: thinking adaptive, effort low, fast mode, server-side refusal fallbacks). Median step 1 about 1.85 s, about $0.05 per plan. The step check runs on Sonnet 5.5 with thinking off.
- **Claude's own comparison:** `research/m2-model-comparison.md`, with a correction note at the top.
- **Codex's blind, independent evaluation:** `research/codex-eval/report.md`, with its own rubric and requests.
  - Opus fast was still best and fastest.
  - Claude's "24/24" was biased.
  - It found real Gnomon bugs, all fixed in `22107c2`:
    - Excel's `B8#1` last-edit format
    - `changed()` from None
    - steps already true before the user acts
    - selections held while later steps change them
    - the FL recipe routing the selected Sampler
- **Speed by setting** (median to step 1): Haiku about 2.3–2.5 s but clearly worse plans; Sonnet about 2.8–3.4 s; standard Opus about 3.6–3.7 s; Opus fast about 1.85 s.

## 7. Environment and gotchas

- **uv** isn't on PATH in older terminals. Use `C:\Users\mokht\AppData\Local\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe\uv.exe`, or `gnomon\.venv\Scripts\python.exe`.
  - Ignore the `VIRTUAL_ENV ... does not match` warning; it comes from another course's venv.
- **Run:** `cd gnomon`, then `uv run python -m gnomon`.
- **Tests:** `uv run pytest -q`.
- **Console output:** set `PYTHONIOENCODING=utf-8` when printing contexts.
- **Line endings:** git has `core.autocrlf=true` and files are often checked out as CRLF. Scripted `str.replace` edits on multi-line text fail silently or break. Use the Edit tool, or normalise `\r\n` in scripts. Watch `\n` escapes inside heredoc Python too; this caused two syntax errors.
- **Testing the UI without showing it:** `QT_QPA_PLATFORM=offscreen GNOMON_CAPTURE=1`. Nothing is drawn on the user's screen.
- **Display:** one 1920×1080 screen at 125% (120 dpi). Everything works in physical pixels (DPI-aware; Qt's DPI scaling is off).
- **FL Studio:**
  - The MIDI link runs over loopMIDI: the script's input is `loopMIDI Port` (controller type "Gnomon Probe", port 10), and its output is `Gnomon out` (port 10).
  - FL keeps re-linking the output `loopMIDI Port` to port 10. Gnomon now listens on both ports, so this no longer needs fixing.
  - If ports exist but carry no data, restart the Windows MIDI Service (`midisrv`), then loopMIDI (in memory).
  - FL once got stuck on an "ASIO Error" dialog after a display change.
  - The probe script is in `Documents\Image-Line\FL Studio\Settings\Hardware\GnomonProbe\`.
- **MSI Center** leaks UDP sockets until localhost UDP fails (in memory). It no longer matters, since the link uses MIDI.
- **Excel** can have a process with no window. `main_window_of` then returns None.
- **Test files:** `gnomon/fixtures/chart_data.xlsx` (Sales A1:B7), `gnomon/fixtures/report.docx` (6 paragraphs, title "Quarterly Sales Report", Aptos), and `Project_4.flp` in FL (both channels play into Master; the Mixer may be shrunk to a bar).
- **Local, git-ignored data:**
  - run logs `gnomon/runs/`
  - context recordings with screenshots `gnomon/src/gnomon/lab/contexts/`
  - comparison runs `lab/compare_runs/` and blind bundles `lab/blind/`
  - blind keys `%LOCALAPPDATA%\Gnomon\blind_keys\`

## 8. Next steps, in order

1. **Build section 3 (all approved), in order:**
   - richer Excel facts, split into continuous and per-request reads, plus the cached fact catalogue
   - the goal check (`goal_when` or a final screenshot check; if the goal isn't met, continue quietly)
   - look steps, used sparingly
   - the same fact split for Word
   - update `docs/adapter-interface.md` to Milestone 2

   Update `prompt.py`, `PLAN_SCHEMA`, `checks.py`, `session.py`, the engine, and tests along the way.
2. **Continue the live session:**
   - Excel: re-test the user's sum and `#NAME?` cases.
   - Word: the adapter's first live use.
   - FL: also read the Channel Rack's window class, then add a `channel_rack` region to `fl/panels.py` and a target for the recipe's `select_piano` step.
3. **Watch in the live session:**
   - whether the bar gets keyboard focus reliably
   - whether the 0.8 s settle feels right
   - whether step checks on Sonnet are accurate
4. **Then close Milestone 2** (`MILESTONE2.md` "Progress") and plan Milestone 3 (vision), with a plan file approved by the user before building, as for every milestone so far.

**Still open from the user:** what the course grades (they'll send it), and whether Gnomon may scroll an app to bring a target into view (default no).

## 9. Commit trail (newest first)

`add8ce7` live-run fixes · `477e6d5` command bar and app wiring · `a6345a0` engine streaming plans, repair, checks, re-plan · `801500b`/`5cea5dc` contains exact, contains_text · `22107c2` fixes from the Codex evaluation · `632f945`/`a9394e0` blind tools and the Codex prompt · `3a62093` model comparison · `09b7eba` planner pieces and Word adapter · `9b2a8cd` Milestone 1 done, Milestone 2 plan · Milestone 1 fixes `8d4e00f`, `d19e583`, `0178d43` · Milestone 1 build `e2cb804`, `0b46280`, `d0dbbcf` · Milestone 0 `3a9d238` and earlier.
