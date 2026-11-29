# Watcher test

Can Gnomon tell, quickly and correctly, what the user just did in FL Studio?
This test records FL Studio's own state (through its MIDI-controller scripting
API) and Windows' events (windows, menus, clicks, shortcut keys) on one
timeline, so we can see what was detected and how fast.

| File | What it does |
|---|---|
| `fl_script/device_GnomonProbe.py` | Runs inside FL Studio. Read-only. Reports focused window, selected mixer track, plugins in its slots, the selected channel and its mixer track, reverb knob values, and play state. Sends over UDP `127.0.0.1:47800`, falls back to `%TEMP%\gnomon_probe.jsonl`, then to FL's Script output. |
| `listener.py` | Gnomon side. Merges the probe's reports with Windows events into `runs/<name>/timeline.jsonl`. Never logs typing: only F-keys, navigation keys, and Ctrl/Alt shortcuts while FL is in front. |
| `report.py` | Probe health, readable timeline, and the delay from each click or key to the first matching FL state change. |
| `fl_windows.py` | Pointing check: FL's real Windows windows and their rectangles. |
| `uia_dump.ps1` | Pointing check: what the accessibility interface (UI Automation) sees inside FL. |

Only Python's standard library is used (system Python 3.12); nothing to install for these.

## Install (once)
1. A MIDI input for FL to attach the script to: **loopMIDI** (free virtual port, create one named `Gnomon`), or an existing controller.
2. Copy `fl_script\device_GnomonProbe.py` to `Documents\Image-Line\FL Studio\Settings\Hardware\GnomonProbe\`.
3. FL Studio: Options → MIDI Settings → select the `Gnomon` input → Enable → Controller type: **Gnomon Probe**. View → Script output should say `Gnomon Probe started, sending via udp`.

Undo: set the controller type back to `(generic controller)`, delete the `GnomonProbe` folder, uninstall loopMIDI.

## Run
```
python listener.py <run-name>        # leave running; Ctrl+C when done
python report.py <run-name>
python fl_windows.py <label>         # with the Mixer / Reeverb window open
powershell -ExecutionPolicy Bypass -File uia_dump.ps1 <label>
```

Suggested runs: `normal` (click through: Mixer → guitar's insert → empty slot → Fruity Reeverb 2 → Wet/Decay),
`shortcuts` (F9 for the Mixer; drag Reeverb from the browser), `mistake` (open the Piano Roll, pick the wrong insert, then recover).

## Verified so far
End-to-end with stand-in FL modules (no FL): probe → UDP (<1 ms) → listener → report; missing API calls reported once;
notifications and idle polling both detected. Not yet verified inside real FL Studio, and mouse/key/window hooks not yet exercised with real input.
