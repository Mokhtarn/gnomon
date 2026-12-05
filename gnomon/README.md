# Gnomon: the app

A guide that sits on top of Windows apps and points at the next control. You do every action yourself. Type what you want; the model (Claude Opus 5.5, fast mode) writes the plan, and Gnomon guides you through it, moving on by itself as the app's state changes.

Needs an Anthropic API key in `.env` at the repo root or in `gnomon/.env` (`ANTHROPIC_API_KEY=...`, git-ignored). Planning stops once recorded spend reaches `GNOMON_BUDGET` dollars (set it before starting, e.g. `$env:GNOMON_BUDGET="5"`; the ledger is `%LOCALAPPDATA%\Gnomon\spend.jsonl`).

Architecture and API documentation: [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

## Run

```
cd gnomon
uv run python -m gnomon
```

| Keys | What |
|---|---|
| Ctrl+Alt+G | Command bar: click into the app first, then type what you want. Press it again to close the bar |
| Esc | Close the command bar (also its ✕, Enter with nothing typed, or a click outside it) |
| Ctrl+Alt+W | The question popup: ask why, what or why not about what's on screen (also the **?** on the card). A fresh screenshot of the app goes with each question; to turn that off, hover the camera by the input and click it (or Ctrl+S). Esc gives the keyboard back to the app |
| Ctrl+Alt+X | Stop the current task, or the planning (also Stop on the card) |
| Ctrl+Alt+T | The two hand-written tasks |
| Ctrl+Alt+R | Resume after a detour (or click Resume on the card) |
| Ctrl+Alt+Q | Quit |

Each run is logged to `gnomon/runs/<time>/events.jsonl`: every state change, step, view and timing. Step timings are also printed when a task finishes.

## The two tasks

**Excel: "Make a column chart of this data"**
1. Open `fixtures/chart_data.xlsx` in Excel. The data is A1:B7.
2. Press Ctrl+Alt+G, then pick the task.

**FL Studio: "Add reverb to the piano"** (`Project_4.flp`)
1. You need loopMIDI with two ports: `loopMIDI Port` (FL's input, controller type *Gnomon Probe*, port 10) and `Gnomon out` (FL's output, port 10). The setup is in `research/m0-fl-notes.md`.
2. Remove any Fruity Reeverb 2 already on the piano's track. If one is there, Gnomon skips straight to the last step, because that part is already done.
3. Press Ctrl+Alt+G, then pick the task.

In FL, Gnomon highlights the right panel (the slot column, the plugin window), not the exact control: Windows can't see inside FL's panels. When FL's hint bar confirms the cursor is on the target, the highlight turns green. A precise ring in FL comes with vision (Milestone 3).

If the piano plays straight into Master, the task first has you give it its own mixer track (click an empty Insert, then Ctrl+L), so the reverb doesn't touch every sound. If the Mixer is shrunk to a bar, it asks you to open it out first.

If Gnomon crashes, the run folder has `crash.log` with every thread's stack, and Python errors appear in `events.jsonl` as `thread_error` or `start_error`.

## Tests

```
uv run pytest
```

204 tests on Windows; on Linux or macOS 186 pass and 12 that need Win32 are skipped. The engine tests replay the real FL sessions recorded in Milestone 0 (a scrubbed copy in `tests/data/fl_replay/`). The submission's evidence and rerun commands are in [../EVALUATION.md](../EVALUATION.md).
