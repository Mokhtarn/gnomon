# Try Gnomon: a short guided demo

About 20 minutes. Do a few of these tasks, then ask for anything you like. Gnomon never clicks or types for you: it points, and moves on the moment you have done the step.

**No Windows or no Excel?** Skip to [the last section](#no-windows-or-no-excel): any request can be planned against saved app states on any OS.

## Setup (Windows 10/11, about 5 minutes)

1. Install [uv](https://docs.astral.sh/uv/). Then:
   ```
   cd gnomon
   uv sync
   ```
2. Put an Anthropic key in `gnomon/.env` as `ANTHROPIC_API_KEY=...`. A task costs about 5–20 ¢.
3. Start Gnomon: `uv run python -m gnomon`. It runs in the background, with no window.
4. Open a demo file from [demo/](demo/) in Excel or Word.
5. **Pin the ribbon** so it stays open: press **Ctrl+F1**, or right-click the ribbon and untick "Collapse the Ribbon". Gnomon points at ribbon buttons, and it can't point at buttons that are hidden.
6. In the app, press **Ctrl+Alt+G** and type what you want, in your own words.

**What to watch while you work:**
- **The ring:** it sits on the next control. The card says what to do and why.
- **Speed:** the next ring appears within about 50 ms of your action, with no model call between steps.
- **Going off script:** do something else. An amber card offers **Resume** or **Reroute**.
- **Side questions:** **Ctrl+Alt+W** opens a question box with a screenshot. An answer can point (**Show me**) or start a task (**Guide me**).

## Excel: `demo/Orders.xlsx` (150 orders: date, customer, region, product, qty, price, total, status)

| # | Ask Gnomon (or say it your own way) | What it tests |
|---|---|---|
| E1 | "show each order's total as a bar inside its cell" | The task from our user tests: chat and screenshots took a median 76 s, Gnomon 29 s |
| E2 | "only let people pick Pending, Shipped or Delivered in the Status column" | A dialog with several fields; Gnomon checks each one from Excel's own state |
| E3 | "I want to see total sales for each region on a separate sheet" | Picking the right tool (a PivotTable) from a goal that doesn't name it |
| E4 | "make this sheet easier to read" | **Ambiguous on purpose:** Gnomon should ask what you mean, with choices, instead of guessing |

## Word: `demo/report.docx` (a one-page sales report with two headings)

| # | Ask Gnomon | What it tests |
|---|---|---|
| W1 | "add a table of contents at the top that I can click to jump to each section" | Several steps across the ribbon and the document |
| W2 | "make it look like an old manuscript" | **Ambiguous on purpose:** a look, not a feature. Gnomon should ask, or offer a plan you can steer |

## FL Studio (only if you have it)

FL also needs [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) with two ports, `loopMIDI Port` and `Gnomon out`. It also needs the Gnomon script installed as a controller. Copy `spikes/watcher/fl_script/device_GnomonProbe.py` into `Documents\Image-Line\FL Studio\Settings\Hardware\GnomonProbe\`, then pick the *Gnomon Probe* controller on port 10 in MIDI settings. Start loopMIDI first, then FL, then Gnomon. More detail: [research/m0-fl-notes.md](research/m0-fl-notes.md).

| # | Ask Gnomon | What it tests |
|---|---|---|
| F1 | "add reverb to the piano" | Finding a mixer slot and a plugin; done is read from FL itself |
| F2 | "I want a warm pad for a chill track" | A creative goal: Gnomon picks the synth and a preset, then guides you |

## Then: try to break it

Ask for anything. Some requests worth trying:
- something the app can't do;
- a request that depends on something you did earlier ("now do the same for Qty");
- a deliberate mistake halfway through, such as choosing the wrong menu item.

What we already know goes wrong is listed in [evaluation/failure-matrix.md](evaluation/failure-matrix.md).

## No Windows or no Excel

`try_request` plans any request against saved states of the real apps (a screenshot and the app's facts), and shows each step with the condition on the app's state that ends it:
```
cd gnomon
uv sync
uv run python -m gnomon.lab.try_request "make the June sales stand out"
uv run python -m gnomon.lab.try_request --context word_report "make it look like an old manuscript"
uv run python -m gnomon.lab.try_request --context fl_project4 "add reverb to the piano"
```
To check the whole evidence offline, with no key and on any OS, run `uv run python ../evaluation/reproduce.py`. The expected result is `6/6 match`.
