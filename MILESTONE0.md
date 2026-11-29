# Milestone 0: truth run

Status: **done 2026-11-29.** Results: `research/m0-findings.md`, adapter draft: `docs/adapter-interface.md`. Scope: Excel, Word, FL Studio. (The `hover` FL run, the Word style/table rerun and the Excel zoom check were dropped by choice; see the findings.)

## Goal

Measure what each source can really tell us in each app before writing the real codebase. The milestone is done when:

1. A **coverage table** is filled in for each app. It answers the four engine questions (where is the target, what is under the mouse, is the step done, what is the state) and says which adapter answers each one, with measured speed.
2. The **adapter interface** is drafted from those findings, not guessed.
3. Every number Milestone 1 depends on has been measured: next-step delay, "under the mouse" query time, event delay.

Everything here is a measurement script. It goes in `spikes/`. The real codebase starts in Milestone 1.

## Already in place

- `spikes/watcher/`: the FL test script, the listener (one timeline of FL state and Windows events), the report, the FL window-rectangle check and the accessibility dump. Written on Nov 3 and not yet run against real FL.
- The FL test script is already installed in `Documents\Image-Line\FL Studio\Settings\Hardware\GnomonProbe\`, identical to our copy.
- Python 3.12 is installed, loopMIDI is available through winget, and uv is not installed yet.

## Steps

### Step 1: Setup (about 30 min)
| Who | What |
|---|---|
| Me | Install loopMIDI (`winget install TobiasErichsen.loopMIDI`) and uv (`winget install astral-sh.uv`). |
| Me | Create `spikes/m0/` as a uv project with `comtypes` (native UI Automation), `pywin32` (Office automation), `mss` and `Pillow` (screenshots), and `mido` with `python-rtmidi` (sending MIDI into FL). |
| You | Open loopMIDI, type `Gnomon`, press **+**. (It has no command line.) |
| You | In FL: Options → MIDI Settings, choose the `Gnomon` input, Enable, set the controller type to **Gnomon Probe**. View → Script output should say `sending via udp`. |

### Step 2: Turn the FL test script into a two-way channel (about 1.5 h, me)
FL gives Gnomon state through UDP. Messages sent *into* FL over the loopMIDI port become a command channel, which makes FL a real adapter rather than a passive feed.
- Add the hover check: read `ui.getHintMsg()` on each idle tick and report it when it changes.
- Add a command handler (`OnSysEx`) with a `ping` command, which measures the delay there and back, and two highlight commands, `ui.miDisplayRect` (mixer) and `ui.crDisplayRect` (channel rack). This tests whether FL can mark targets itself.
- The script stays read-only for the project. Highlights change the view only.
- Write `spikes/m0/fl_cmd.py`, which sends commands through loopMIDI and times the replies.
- Test first against the stand-in FL modules (the same way the Nov 3 code was checked), then re-copy the script into FL's folder.

### Step 3: FL runs (about 1 h, you drive FL while I record)
| Run | You do | It tells us |
|---|---|---|
| `normal` | Mixer → piano's insert track → empty slot → Fruity Reeverb 2 → move Wet and Decay | The delay from a click to an FL state change; which API calls fail |
| `shortcuts` | F9 for the Mixer, drag Reverb in from the browser | Whether shortcuts and drags are seen |
| `mistake` | Open the Piano Roll, pick the wrong insert track, then recover | Whether going off plan is visible without a model |
| `hover` | Move slowly over the mixer, the plugin and the channel rack | How specific the hint text is, and so whether the hover check works |
| `cmd` | Nothing; I send ping and highlight commands | Round-trip delay; whether highlights are visible |

Then run `fl_windows.py` and `uia_dump.ps1` with the Mixer and Reverb open, to see what Windows itself exposes inside FL (likely very little).

### Step 4: Accessibility survey of Excel and Word (about 2–3 h, me; you only open a file)
Write `spikes/m0/uia_survey.py` using native UI Automation through comtypes, the same path the product will use. Run it on Excel and Word with the Home and Insert tabs open and one dialog open.
- **Coverage:** how many controls have a name, a type and a usable rectangle. List the targets for the test tasks and check each one is found by name: Excel's Insert → chart and Format Cells dialog; Word's Insert → Table and the Styles gallery.
- **Rectangle accuracy:** save a screenshot crop of each found rectangle into the run folder, for us to check by eye.
- **"Under the mouse" speed:** time the lookup of the element at a point over about 200 points on a grid (median and 95th percentile), with and without a cache. The target is under 20 ms for the hover check to feel instant.
- **Events:** subscribe to focus, structure (menus and dialogs opening) and invoke events, then measure the delay from a click to the event. You click through 5–10 ribbon items while it records.
- **Full-tree walk time**, to decide how much to cache.
- Run the same survey on FL for comparison.

### Step 5: Office automation survey (about 2 h, me)
Write `spikes/m0/office_survey.py` using pywin32.
- **Excel:**
  - Read the state: active sheet, selection, used range, charts.
  - Subscribe to `SheetSelectionChange`, `SheetChange` and `SheetActivate`, and measure their delay.
  - Convert a cell or range to a screen rectangle (`ActivePane.PointsToScreenPixelsX/Y`, accounting for zoom and scroll), and check it against a screenshot crop.
- **Word:**
  - Read the selection and its style and paragraph, and the document's tables.
  - Subscribe to `WindowSelectionChange` and measure its delay.
  - Convert a range to a screen rectangle (`Window.GetPoint`), and check it against a screenshot crop.
- Check that this automation runs alongside your normal use without freezing Office or stealing focus.

### Step 6: Screenshot cost (about 30 min, me)
The first planner call always includes a screenshot, so measure how long a window or screen capture plus encoding takes (mss, downscaled PNG or JPEG). No model calls in this milestone.

### Step 7: Findings and the adapter interface (about 2 h, me)
- `research/m0-findings.md`: a coverage table per app, every measured number, surprises, and the risks from PLAN.md marked settled or open.
- `docs/adapter-interface.md`, a draft written to fit the findings. The current shape:
  - **Identity:** `matches(app)` and `capabilities` (which of the four questions it can answer, and how fast).
  - **For the planner:** `describe()`, the state this adapter can observe, as neutral keys. The model writes step conditions in these keys and never learns which adapter evaluates them.
  - **State:** `snapshot()` and `subscribe(on_change)`.
  - **Pointing:** `locate(target)` returns a screen rectangle and a confidence level. `element_at(point)` serves the hover check. `highlight(target)` is optional.
  - **The engine** combines the adapters of one app, asks the fastest capable one first, and falls back to vision.
- The milestone ends with me walking you through the findings. We then fix the Milestone 1 tasks and the adapter list.

## Time

About 1.5 working days. You're needed for about 1.5 h: setup, the FL runs, opening Excel and Word files, and clicking through the ribbon.

## Decisions this needs from you

1. Permission to install **uv** as well as loopMIDI. Both come through winget.
2. **git init** the Gnomon folder before this work starts. Recommended, so every spike is kept.
3. The deadline and what's graded. This doesn't block Milestone 0, but it does shape Milestone 1.
