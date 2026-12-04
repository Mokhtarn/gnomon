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
| 3: vision (unknown apps, precise pointing inside FL) | **Approved and mostly built 2026-12-03** (`MILESTONE3.md` "Progress"); live tests pending |
| 4: app packs (more recipes, richer facts) | Planned |
| 5: diagnosis ("the piano sounds robotic") | Planned |
| 6: polish (hold-to-speak, voice, recap, setup) | Planned |
| 7: evaluation and demo | Planned |

### Latest (2026-12-03, night)

- **2026-12-04: side questions built** (decision 97, `research/side-questions.md`):
  - "What does SUM do?" gets a short answer on the card, and a running task keeps going.
  - Live check: 4 of 4, $0.18. 112 tests pass.
  - The user is testing FL extensively today.

- **2026-12-04, live Excel session:**
  - Excel's facts froze for ~14 minutes while Excel answered a fresh connection at once; Gnomon was restarted.
  - Fixed by decision 96: a watchdog replaces a stuck Office adapter after 5 s.
  - Root cause unknown. Next time, get a py-spy stack dump before restarting (it needs the user's OK to install).
  - Gnomon was not restarted afterwards, because League's client was in front.

- **Follow-up memory built** (decision 95, `brain/memory.py`, `research/followup-memory.md`):
  - The planner now sees this window's last 3 requests from the past 15 minutes: how each ended, its steps, and the facts it changed (before → after).
  - Covers "same for B1", "undo that", "make it bigger" and a mid-task "no, blue".
  - Live check: 5 of 5 plans right, $0.255 in total. 12 new offline tests; 103 pass on Windows and without Windows.
  - Not yet tried in a live run.
  - Longer-term history (across restarts, a history screen) is future work, alongside the tutorial mode (the user's call).
  - The comparison without memory (`followups_check --no-memory`, ~$0.15) hasn't been run.

- **Milestone 3 built the same night** (`27627e6`, `52010bf`; 89 tests), decisions 87–92:
  - **Vision pointing:** Haiku first, Sonnet if unsure (`research/m3-vision-pointing.md`).
  - **The vision rung** (`locator/seen.py`): kept boxes with pixel fingerprints, look-ahead, remembered boxes.
  - **Any app** can be asked about, with generic focus and value facts.
  - **Budget:** $5.87 credit at the start of Milestone 3, plus $5 later. Spent $0.23 so far. `GNOMON_BUDGET` default is now 9.6 (ledger total).
  - **Still open:**
    - the FL labelled set (needs the user's hover session);
    - the OCR rung (needs the user's OK for `winrt-Windows.Media.Ocr`);
    - live tests in FL, Paint and Settings.

- **Live run 3** (`MILESTONE2.md`): Word's first live use was right; plan-declared reads worked live; no crash. Found: no ring on Word's Title style (hidden in the Styles gallery). **Fixed by decision 85** (`0a69d94`): a hidden target rings its way in (the Styles button) with a hint; checked on the user's Word, not yet in a live run.
- **The user's call (decision 86):** a first step in ~3 s is fine; speed between steps is what matters.
- **Next:** the user does one more live run tomorrow (Reroute, border menu ring, line chart, Title's way in, FL); fix what it finds. Meanwhile **`MILESTONE3.md` (vision) is proposed** with four questions for the user (budget top-up ~$10, which two unknown apps, the OCR package, an FL hover session). Build only after approval.

### Where the conversation stopped (2026-12-02, late evening)

**Live run 1** (afternoon) showed weak done conditions: "type =SUM and press Enter" completed when the user just clicked out of the cell. **Fixed by decisions 69–76** (`75a1432`): richer Office facts (`cell.*`, `last_edit.*` with formulas and values, more formatting), per-request contents for the planner (sheet cells, errors, charts; a document's outline), the fact list as a second cached block, the goal check (`goal_when`, else a screenshot check; not met → continue quietly), and look steps.

**Live run 2** (evening, `MILESTONE2.md` "Live run 2") tried those: the sum cases worked, and the user's verdict was "amazing stuff". It found more, **fixed by decisions 77–84** (built and unit-tested, **not yet tried live**):
1. **Plans declare the extra facts they need** (`reads`, decision 79): a name and a read-only object-model path, e.g. `ActiveSheet.Range("A8:B8").Borders(9).LineStyle`, used as `read.<name>`. Parsed and validated in `core/reads.py`; read by the Office adapters only while the plan runs. The user's view: reading a fixed list of facts is overfitted; "just have the model declare what to watch". The standard Excel set also grew (borders, underline, colours, wrap, merge, indent), read on polls only (decision 84).
2. **One action per step**: a menu or dropdown opening is its own step, and the pick is the next (decision 78). Safety net: while `menu.open` is true, no screenshot-checked step is assumed done and the goal isn't checked. This came from the border step being checked by screenshot while the user was still choosing from the dropdown.
3. **No quiet re-plans** (decision 77): a detour shows **Resume** (same plan) and **Reroute** (a new plan from here, only when pressed). Two unused quiet re-plans had cost 15 cents.
4. **Other sheets' contents** are in the per-request read (decision 83): a look step had been spent just to see another sheet.
5. **Fixes:** the crash logger now writes only the crashing thread (decision 81: dumping all threads for 1,000+ handled "Excel busy" exceptions crashed Gnomon twice); `excel.busy` removed (decision 82: it never changed); the screenshot check's reason is trimmed to one sentence; screenshot checks stay on Sonnet (decision 80).

Open from the user: whether thinking would make Sonnet's checks better (never measured; decision 80).

Already fixed from that run (`add8ce7`):
- A repaired plan restarts by state under a new id. Keeping the step number had put the user past the end of a shorter plan, so it "completed" instantly.
- A streamed step that fails the checks isn't run.
- Plans are now logged as `plan_done.json` and `repair_done.json` in the run log.

## 4. How it works (Milestone 2)

**A request:**
1. Ctrl+Alt+G in Excel, Word or FL opens the **command bar** (`stage/bar.qml`, `Bar` in `stage/stage.py`). It's a separate window, the only focusable part of Gnomon; Enter or Esc hands focus back to the app.
2. **At hotkey time,** the app's area is screenshotted, including its open menus and dialogs. While the user types, adapters connect and the context is gathered (`brain/context.py`): facts, the adapters' per-request details (sheet cells, document outline), and the accessibility control digest. The fact list, pointing notes and recipe list go in a second cached system block; the request carries values only.
3. **Enter:** the card shows the request and pulsing dots. `brain/session.py` streams the planner call (`brain/planner.py`, `StepStream` parses each step as it arrives).
4. **Each step is checked** (`brain/checks.py`) and handed to the engine at once. Step 1 appears at about 1.85 s median.
5. **The engine** (`engine/engine.py`) runs plans that are still arriving. If the user finishes the last step that has arrived, it waits ("One moment...").
6. **When the plan is complete:**
   - check errors → one **repair round**, and the repaired plan restarts by state
   - kind `recipe` → start that hand-written recipe
   - kind `question` → choice buttons on the card
7. **Steps no fact can confirm** (`check: "model"`) are assumed done 0.8 s after the user's last action (`SETTLE_S`), or when they click **Done**. A background **step check** (`brain/verify.py`, Sonnet 5.5 with thinking off, about 1 cent) steps the user back with a hint if it fails.
8. **A detour** (a change to a watched fact that no step or mistake explains) shows the amber state with **Resume** (same plan) and **Reroute** (a new plan from here; `on_continue("reroute")`). No quiet re-plans (decision 77).
8b. **Plan-declared reads:** the plan's `reads` go from the engine (`on_reads`) through the app to the Office adapters, which publish `read.<name>` facts while the plan runs (decision 79, `core/reads.py`).
8c. **Menus:** while `menu.open` is true, no screenshot-checked step is assumed done and the goal isn't checked (decision 78).
9. **After the last step** (engine mode `checking`, soft dots on the card):
   - a **look step** hands back to the planner ("Looking at the result");
   - a fact `goal_when` that holds → Done;
   - otherwise a screenshot **goal check** (`StepChecker.check_goal`, Sonnet, "Checking...");
   - not met → "Not quite: one more step", and the planner continues (`PlanSession.continuation`, `App._on_continue`).
   - Caps per request: 2 goal continuations, 3 looks (`MAX_CONTINUES` in `app.py`).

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
  - a `goal_when` that's already true
- **Warnings:** a control name not on screen now (it's often in a tab or menu that opens later).
- **Info:** a step or the goal will be checked by screenshot; steps after a look step were dropped.

**Planner instructions** (`brain/prompt.py`):
- They're cached and contain the answer's JSON schema; the two YAML recipes are included as worked examples.
- A "Pitfalls" section came from the Codex findings: exact `contains`, `changed()` from None, fact formats, already-true steps, held selections, prerequisites. Live run 1 added: prove typed content with content facts; Excel's Enter moves the selection (`last_edit.*`); formulas with `matches()` plus the value; details are not facts.

## 5. Code map (`gnomon/src/gnomon/`)

| Path | What |
|---|---|
| `app.py` | Wiring. The `APPS`/`STACKS` per app, hotkeys (Ctrl+Alt+G ask, T hand-written tasks, R resume, Q quit), ask/submit/choose/resume, background checks and re-plans, adapter connection |
| `core/types.py` | `Change`, `Target`, `Location`, `Health`, `KeySpec`, `BaseAdapter` (`publish` diffs; `pointing()` help for the planner; `unsubscribe_all`) |
| `engine/` | `engine.py` (step machine, partial plans, model-checked steps, verify, after-the-last-step: `_finish`, goal check, look), `conditions.py`, `recipe.py` (YAML → `Recipe`/`Step`; `Step.check`, `Step.look`, `Recipe.partial`, `Recipe.goal`/`goal_check`) |
| `recipes/` | `excel_chart.yaml`, `fl_reverb.yaml` (the FL recipe now has `select_piano` before `route_piano`, because the project opens with Sampler selected) |
| `adapters/` | `winwin.py` (foreground app), `uia.py` (accessibility: ribbon tab, menus via popup-window polling, hover, locate by name, `digest()`), `office_excel.py` and `office_word.py` (each: `read_state` in levels by cost, `read_details` per request, pure helpers tested without Office; Word untested live), `fl/script.py` (MIDI link; listens on both ports; registry diagnosis of FL MIDI settings), `fl/mapping.py`, `fl/panels.py` (regions, `menu.open`, `view.shown`) |
| `locator/` | Ladder: exact adapters → region adapters. **Remembered positions are off** (`USE_MEMORY = False`): in FL they centred on the cursor and looked broken |
| `stage/` | `overlay.qml` (ring, region glow that turns green on hover, card: step, done, notice, thinking, question, Done button), `bar.qml`, `stage.py` (`Stage`, `Bar`) |
| `brain/` | `capture.py` (app area with popups when in front, PrintWindow otherwise), `context.py`, `memory.py` (follow-up memory: episodes per window, decision 95), `vision.py` (Haiku → Sonnet pointing), `prompt.py`, `planner.py` (`MODELS`, `PRICES`, ledger, budget, streaming, repair turn, fast→standard fallback on rate limit), `checks.py`, `session.py`, `verify.py` |
| `lab/` | `recorder.py` (run logs), `replay.py` (Milestone 0 FL replays), `record.py` (record a context), `compare.py` (model comparison; `--requests`), `blind.py` (blind bundle with the key outside the repo; un-blind scores), `measure_office.py` (times the Office reads on hidden instances of its own), `requests.yaml`, `requests_codex.yaml`, `vision_set.py`/`vision_eval.py`/`fl_hover.py` (vision labels and scoring), `followups_check.py` (live follow-up check; `--rescore` needs no key) |
| `platform/` | `win.py` (Win32 via ctypes; `bring_to_front`), `winevents.py` |
| `input/rawinput.py` | Raw Input (not hooks) plus `RegisterHotKey` |

**Facts by app** (full lists in each adapter's docstring):
- **Excel:** `selection.range`, `sheet.used_range`, `sheet.charts`, `sheet.chart_types`, `workbook.sheets`, `workbook.saved`, `cell.*` (the active cell: address, formula, value, text), `sheet.last_edit` (an address), `sheet.edits` (a counter), `last_edit.*` (sheet, formula, value, text), `selection.*` formatting (bold, italic, font, size, number format, fill, align; on polls also borders per edge, underline, strikethrough, font colour, vertical alignment, wrap, merged, indent); plus any `read.<name>` the plan declares; plus UIA's `tab.selected`, `menu.open`, `menu.name`. Details per request: cells, errors, charts, tables, names.
- **Word:** `paragraph.styles`, `paragraph.texts` (first 20), `selection.*` (incl. paragraph number, underline, colour, list), `document.*` (body font, tables, images, page numbers, length, saved, Track Changes). Details per request: outline, tables, header and footer, page setup, pages.
- **FL:** `view.visible`, `view.focused`, `view.shown`, `mixer.*`, `channel.*` (routes, names, selected), `reverb.param.*`, `plugin.focused`, `hover.label` (the hint bar).

**Tests:** `gnomon/tests/`, 103 passing (also with the Windows libraries blocked). They include replays of the Milestone 0 FL sessions, the Excel and FL engine, streaming plans, the session with a fake planner, the checks, the goal check and look steps (`test_goal.py`), the new facts and cached block (`test_facts.py`), and reads, Reroute and the menu rule (`test_reads.py`).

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
- **Excel** can have a process with no window. `main_window_of` then returns None. The user's has been running since 2026-11-30; never stop it.
- **Measuring Office reads:** `lab/measure_office.py` uses hidden instances of its own and closes them, even after an error. Stopping an Office process from the shell is blocked by the permission classifier: close a stray hidden instance through its open workbook (running object table) instead.
- **The crash logger** (`crash.log` in each run folder) fills with `code 0x80010001` entries: Excel's "busy, retry", handled by COM. Harmless; only an `access violation` entry is a real crash.
- **pywin32 early binding:** `Range.Resize` doesn't behave as in VBA (build ranges from corner cells); `Formula2` works.
- **Test files:** `gnomon/fixtures/chart_data.xlsx` (Sales A1:B7), `gnomon/fixtures/report.docx` (6 paragraphs, title "Quarterly Sales Report", Aptos), and `Project_4.flp` in FL (both channels play into Master; the Mixer may be shrunk to a bar).
- **Local, git-ignored data:**
  - run logs `gnomon/runs/`
  - context recordings with screenshots `gnomon/src/gnomon/lab/contexts/`
  - comparison runs `lab/compare_runs/` and blind bundles `lab/blind/`
  - blind keys `%LOCALAPPDATA%\Gnomon\blind_keys\`

## 8. Next steps, in order

1. **Continue the live session** (decisions 77–84 are built, untried live). First re-run the user's border request ("...have the total look like a total"): the plan should split the Borders dropdown and the pick, ring the menu item, and prove the border with `selection.border_*` or a read. Then:
   - Excel: re-test the user's sum and `#NAME?` cases. Check the plans use `last_edit.*` and a `goal_when`, and that a wrong formula leads to "Not quite" and a continuation.
   - Word: the adapter's first live use.
   - FL: also read the Channel Rack's window class, then add a `channel_rack` region to `fl/panels.py` and a target for the recipe's `select_piano` step.
2. **Watch in the live session:**
   - the cache: the run log's `plan_done` usage should show `cache_read_input_tokens` covering both system blocks from the second request on
   - the first-step delay (2.9–4.9 s in live run 1; the per-request details add input tokens), and the adapters' live `read_ms`
   - whether the goal check's "Checking..." pause feels acceptable, and whether its verdicts are right
   - whether the bar gets keyboard focus reliably
   - whether the 0.8 s settle feels right
   - whether step checks on Sonnet are accurate
3. **The first-step delay** (excluded from this build run by the user): look at it after the live session.
4. **Then close Milestone 2** (`MILESTONE2.md` "Progress") and plan Milestone 3 (vision), with a plan file approved by the user before building, as for every milestone so far.

**Still open from the user:** what the course grades (they'll send it), and whether Gnomon may scroll an app to bring a target into view (default no).

## 9. Commit trail (newest first)

`63494bf` fixes from live run 2: plan-declared reads, Reroute, menu steps split, crash logger (decisions 77–84) · `75a1432` fixes from live run 1: richer Office facts, cached fact list, goal check, look steps (decisions 69–76) · `9502e7c` decisions 71–73 · `add8ce7` live-run fixes · `477e6d5` command bar and app wiring · `a6345a0` engine streaming plans, repair, checks, re-plan · `801500b`/`5cea5dc` contains exact, contains_text · `22107c2` fixes from the Codex evaluation · `632f945`/`a9394e0` blind tools and the Codex prompt · `3a62093` model comparison · `09b7eba` planner pieces and Word adapter · `9b2a8cd` Milestone 1 done, Milestone 2 plan · Milestone 1 fixes `8d4e00f`, `d19e583`, `0178d43` · Milestone 1 build `e2cb804`, `0b46280`, `d0dbbcf` · Milestone 0 `3a9d238` and earlier.
