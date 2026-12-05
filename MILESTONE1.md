# Milestone 1: feel slice on two apps

Status: **done 2026-11-30.** Both tasks ran live; see "Live run". FL pointing ended up as region-only: remembered positions (option a) were turned off after the live run (see "Live run").

## Live run (2026-11-30)

- **Excel:** works end to end. Most steps reached the screen 13–100 ms after the click (slowest 184 ms, when the chart menu opened; about half of that was Excel). You: "WOW the speed and flow".
- **FL:** works end to end once FL's MIDI output settings were fixed.
- **Found and fixed during the run** (commits `d92d8f6`, `e48bf28`, `727298e`):
  - The Excel task looped: inserting a chart selects it, which undid "Select the data". The engine now lets a step finish when its own action undoes an earlier one (within 0.4 s).
  - Excel's chart menu never reported closing. Gnomon now watches the menu's popup window.
  - The card set off toward its resting spot between steps. It now holds its place while the next target is found.
  - FL couldn't connect: a second MIDI output shared the script's port number. Gnomon now reads FL's MIDI settings and names the exact setting to fix.
  - FL remembered rings were centred on the cursor, not the control, and moved with every hover. Turned off; the panel highlight turns green on a confirmed hover instead. Precise FL pointing waits for vision (Milestone 3).
  - The FL project routes the piano to Master, and the Mixer was shrunk to a bar. The recipe now handles both (two steps, skipped when not needed).
  - One crash when starting a task right after an Excel task. Not reproduced; a likely cause was fixed, and crashes now write `crash.log`.
- **Not rerun after the last fixes:** the two new FL steps (route with Ctrl+L, open the Mixer out). They're covered by tests and will be exercised in Milestone 2.

## Progress (2026-11-30)

| Step | State |
|---|---|
| 1. Skeleton, core types, recorder | Done |
| 2. Engine and conditions | Done. 25 tests, including replays of the Milestone 0 FL sessions: the `shortcuts` run finishes in order; the `mistake` run shows the Piano Roll and wrong-track corrections, steps back to the track, flags the dragged sample as a detour, then finishes; the `normal` run never claims success |
| 3. Overlay | Done. Click-through, never took focus, **4–12 ms from the engine's view to the frame on screen**. Checked once on screen. |
| 4. Adapters | Done. Accessibility checked live: a control is found by name in 54–63 ms the first time, about 1 ms after. **FL not checked live:** FL is showing an "ASIO Error" dialog and its script sends nothing. Excel not checked live: Excel wasn't open. |
| 5. Recipes, locator, end-to-end | Done. Live run with you on 2026-11-30 (see "Live run") |

Changes from the plan while building:
- **One process, not two.** Accessibility runs on its own thread (multi-threaded COM), not in its own process. Qt draws on the GPU without the Python lock, so the overlay doesn't stall. Splitting into processes stays available if the live run shows stalls.
- **Recipes got `needs`.** A step that follows a transient one (a menu opening) says what it needs (`menu.open`). If that stops holding for 0.4 s, the engine steps back one. The replay showed this was necessary: without it the engine bounced between two steps on every event.
- **Key names as built:** `tab.selected` (not `ribbon.tab`), `menu.open`, `reverb.param.<name>`, `channel.names`. The full lists are in each adapter's docstring.
- **Found and fixed:** the Milestone 0 bridge crashed on FL messages longer than one MIDI packet.

## Goal

The first real Gnomon. It has an overlay, a step engine and the adapter interface from `docs/adapter-interface.md`. It runs two hand-written recipes, one on Excel and one on FL Studio, with no model. The milestone is done when:

1. Both tasks run end to end, driven by the same engine. Neither the engine nor the overlay contains Excel or FL code.
2. The next step appears **under 100 ms** after the action that completes the current one. This is measured and logged for every step.
3. The overlay stays on top of both apps, lets clicks through, and **never takes focus**.
4. Detours are caught: skip-ahead, a known mistake with a short local correction, and an unexpected detour shown as the quiet amber state with Resume.

Out of scope: the planner and any model call, the command bar's free text, vision, Word (its adapter comes with Milestone 2), voice.

## The two tasks

**Excel: "Make a column chart of this data"** (test workbook made by me)

| # | Caption | Done when | Source |
|---|---|---|---|
| 1 | Select the data | `selection.range == "A1:B7"` | office.excel |
| 2 | Open the Insert tab | `ribbon.tab == "Insert"` | uia |
| 3 | Open the column chart menu | `menu.open == "Insert Column or Bar Chart"` | uia |
| 4 | Pick Clustered Column | `sheet.charts` grows by 1 | office.excel |

Pointing is exact everywhere: cell rectangles come from Office, and ribbon buttons from accessibility by name.

**FL: "Add reverb to the piano"** (`Project_4.flp`)

| # | Caption | Done when | Source |
|---|---|---|---|
| 1 | Open the Mixer | `window.visible` contains `mixer` | fl.script |
| 2 | Select the piano's track | `mixer.selected == <piano's track>` (looked up from the project) | fl.script |
| 3 | Click an empty effect slot | a slot menu opens (`window.popup` appears) | win.windows |
| 4 | Choose Fruity Reeverb 2 | `mixer.slots` contains Fruity Reeverb 2 | fl.script |
| 5 | Turn Wet down a little | `plugin.param.Wet level` changed | fl.script |

Known mistakes, written in the recipe with a short correction: wrong mixer track, Piano Roll opened, plugin removed with undo. Anything else that changes a watched key counts as an unexpected detour.

## Pointing in FL (option a)

- **Positions:** each FL target is stored once, relative to its panel. The mixer, the slot column and the plugin window come from Windows window rectangles at about 1 ms each.
- **Precise ring:** drawn only when the panel is the same size as when the position was recorded. Otherwise the panel gets a soft highlight and the caption says where to look.
- **Hover check:** the hint bar confirms the target (`hover.label`) within about 60 ms. If the hint names something else, the precise ring drops back to the panel highlight.
- **Always a region:** the mixer track (it scrolls) and the menu item (its contents can't be read) only ever get a highlight.
- **Not measured:** how accurate these positions are. I'll check by eye during the final run.

## Codebase

A new uv project, `gnomon/`, at the repo root, on Python 3.12. The spikes stay where they are.

```
gnomon/
  core/      types: the Adapter protocol, Capabilities, KeySpec, Change, Target, Location
  adapters/  uia, office_excel, fl (the bridge folded in), win_windows
  engine/    recipe runner, conditions, skip-ahead, mistakes, detours, hover check
  locator/   the ladder: exact → remembered → region (vision is a stub until Milestone 3)
  stage/     PySide6 overlay: ring, region glow, caption, step dots, amber state
  input/     Raw Input thread: "the user just acted" sent to every adapter
  lab/       record every Change and step timing to jsonl; replay recorded runs
  recipes/   excel_chart.yaml, fl_reverb.yaml
```

Decisions this makes from the adapter draft's open questions:
- **Conditions:** a small expression set: `==`, `!=`, `in`, `contains`, `changed`, `grows`, `exists`, and numeric ranges. Recipes are YAML. The model can write the same language in Milestone 2.
- **Key naming:** one shared `selection.*` family with app-specific sub-keys.
- **Expensive reads:** the engine broadcasts "user acted" from the Raw Input thread.
- **Remembered positions:** stored relative to the panel, together with the panel's size, and treated as invalid when that size changes.

Starting a task: there's no command bar yet. A hotkey opens a small picker with the two tasks. It's the only window Gnomon owns that takes focus, and it hands focus back as soon as you pick.

## Order of work

| Step | What | Days | Checked by |
|---|---|---|---|
| 1 | Project skeleton, core types, recorder | 0.5 | Unit tests |
| 2 | Engine and conditions, tested by **replaying the FL runs from Milestone 0** (`normal`, `mistake`) | 1 | The replay finds the same steps and detours we saw by hand |
| 3 | Overlay: topmost, click-through, no focus, kept out of our own screenshots, ring spring animation, region glow, caption | 1 | Me with Excel and FL on screen |
| 4 | Adapters: uia, office_excel, fl, win_windows, with health checks (the MIDI service fix for FL) | 1 | Each one against the live app |
| 5 | Recipes, locator, FL position recording, both tasks end to end | 0.5–1 | **You**: run both tasks once, about 15 min |

About 4 working days. You're needed only for the final run.

## Risks

| Risk | If it happens |
|---|---|
| Excel rejects automation calls while you're typing in a cell | Retry with backoff; accessibility events still arrive meanwhile |
| An FL plugin window or a full-screen FL sits above the overlay | Re-assert topmost on FL's window events; measure it in step 3 |
| A Qt window can't be both click-through and "never activate" on Windows | Set the Windows styles directly (`WS_EX_TRANSPARENT`, `NOACTIVATE`, `TOOLWINDOW`) |
| Accessibility calls stall the engine | Accessibility runs in its own process with a cache, as planned |

## Needed from you

1. Approve this plan, or change it.
2. Nothing to install by hand. PySide6 comes in through uv.
