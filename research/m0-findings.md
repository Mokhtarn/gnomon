# Milestone 0 findings

Measured 2026-11-29 on this laptop (Windows 11 build 26200, 2560×1440 screen at 96 dpi, Excel and Word from Microsoft 365, FL Studio 2025 with scripting version 38). The raw data is in `spikes/m0/runs/` and `spikes/watcher/runs/`, and the FL details are in `research/m0-fl-notes.md`.

## Summary

1. **Excel and Word are covered by Windows accessibility plus Office's own automation interface.** Every ribbon control on screen has a name and an exact rectangle. The control under the mouse comes back in about 2 ms. Office reports selection and edit events within about 6–30 ms of a click.
2. **FL Studio is the opposite case.** Our FL script reports state exactly: a mixer track selected in 0–3 ms, a plugin added within about 200 ms, and knob values streamed live. FL's hint bar names whatever is under the mouse. **Windows itself sees nothing inside FL**: 38 unnamed panels, no buttons, knobs or slots. So in FL, pointing must come from vision.
3. **Going off plan can be detected without a model in all three apps.** In FL we saw a wrong track, a wrong plugin, the Piano Roll opening, an unplanned drag and an undo (FL even says "Undone: insert effect plugin"). Each showed up as a state change within 0–200 ms.
4. **Each app needs a different mix of sources, which confirms the adapter design.** Pulling the same four answers from different sources per app is exactly what the adapters are for.
5. **The speed target "your action to next step under 100 ms" holds** for everything in Excel and Word, and for clicks and keys in FL. The exception is loading a plugin in FL, at about 200 ms, which is FL's own loading time.
6. **A screenshot costs about 73 ms and 176 KB** (capture, downscale to 1568 px, JPEG). That's small next to the model call.

## Coverage: the four engine questions

| Question | Excel | Word | FL Studio |
|---|---|---|---|
| **Where is the target?** | Accessibility: exact rectangle by name (crops checked by eye). Cells and ranges from the Office interface, also exact. | Accessibility: exact rectangle by name, **but only for the open ribbon tab**. Your ribbon is collapsed, so buttons exist only after a tab click. Text ranges via the Office interface. | **Vision.** Windows gives only panel rectangles: for example, the effect-slot column is one 220×1284 panel. These can narrow the crop for vision. FL's own highlight call for mixer tracks runs without error; **whether it is visible is unconfirmed**. |
| **What is under the mouse?** | Accessibility element at a point: 1.3 ms with a cache, 240/240 points named. | Same: 1.5 ms with a cache, 232/240 named. | Hint bar, through the script, ~17 times a second. It names the control and its value, e.g. "Effect slot 1", "Wet level: 91%". It covers only the real cursor position, not any chosen point. |
| **Is the step done?** | Office events: selection change 5.75 ms, cell change 7.2 ms (median after the click). Accessibility events: button invoked 35 ms, menu opened 60 ms. | Office selection event: 28 ms median. Edits have **no event**, so a 50 ms poll is needed; it costs 6 ms median and spikes to 150 ms when Word is busy. Menu opened (accessibility): 72 ms. | Script state: 0–3 ms for selection, focus and windows; ~200 ms for a plugin load; knob values every ~57 ms while dragging. |
| **What is the state?** (for the planner) | Office interface: sheet, selection, used range, charts, zoom, read in 11 ms. | Office interface: document, selection, style, tables, read in 12–15 ms. | Script: windows, focused plugin, mixer selection with its slots and parameters, channel selection and routing, play state, full project dump on demand. |

**Adapters per app:**

| App | Adapters | Why |
|---|---|---|
| Excel | Accessibility + Office automation | Accessibility for pointing and hover; the Office interface for cell positions, state and the fastest step events |
| Word | Accessibility + Office automation (with polling) | Same, plus polling, because edits raise no event |
| FL Studio | FL script (over MIDI) + window rectangles + vision | The script for state, steps and hover; window rectangles to narrow the crop; vision to point |
| Any other app | Accessibility + vision | The default stack |

## Measurements

### Excel (`keys_strings_catalogue.xlsx`, maximised)
| What | Result |
|---|---|
| Accessibility tree | 1304 elements; 1258 on screen with a rectangle, 1237 of them named (1060 are cells) |
| Full tree walk | 280–355 ms → too slow to do per step; cache it and refresh on events |
| Targets found by name | Home tab: Bold, Font Size, Format, Sort & Filter, Name Box, Formula Bar, Conditional Formatting, Sum. Insert tab: Recommended Charts, Insert Column or Bar Chart, Charts. Only the open tab's buttons exist. |
| Under the mouse (240 points) | Plain lookup 1.75 ms median (p95 2.2); cached 1.29 ms (p95 1.6). All 240 named and inside their rectangle |
| Office events after a click | Selection change 5.75 ms (n=28, p95 14); cell change 7.2 ms (n=8); recalculation 38 ms |
| Accessibility events after a click | Invoked 35 ms (n=7); menu opened 60 ms (n=5); focus 66 ms (n=175, p95 298); selected 39 ms (n=18) |
| State read (7 properties) | 11 ms median |
| Cell → screen rectangle | Two methods (direct conversion, and origin × zoom) agree to 1 px at 100% zoom, in 4–6 ms; checked against crops. **Not yet tested at other zoom levels.** |

### Word (`lab 10-jenkins.docx`, maximised)
| What | Result |
|---|---|
| Accessibility tree | 202–251 elements; 151–201 on screen, 124–174 named |
| Full tree walk | 420–900 ms → cache is a must |
| Ribbon | **Collapsed on your setup**: Styles, Heading 1, Bold and Font Size are absent until a tab is clicked. Recipes need an "open the Home tab" step, and the locator must expect targets that appear only after a click |
| Under the mouse (240 points) | Plain 2.0 ms median (p95 3.7); cached 1.48 ms (p95 3.4, one 141 ms outlier); 232/240 named |
| Office selection event | 28 ms median (n=7, p95 141) |
| Accessibility events | Menu opened 72 ms (n=12); selected 194 ms (n=33); focus 128 ms (n=82) |
| Edits | **No content-changed event.** Polling the document's length, table count and saved flag costs 6.2 ms median (p95 19, max 150 ms when Word is busy). The style at the cursor costs ~15 ms, so it's read only within 1 s of a click. **Style and table detection are implemented but not yet seen working** (the rerun was skipped) |
| Range → screen rectangle | `Window.GetPoint`: 0.3–1 ms. Off-screen text gives coordinates outside the screen (negative values), which tells us when it has scrolled away |
| State read | 12–15 ms |
| Side effect found | Reading `Selection` during a poll makes Word fire a selection event every time. Read through document ranges instead |

### FL Studio (Project_4, Mixer + Reeverb)
| What | Result |
|---|---|
| Link | FL 2025 blocks network and file access in scripts. The script sends its JSON lines as SysEx on a second loopMIDI port, and a small bridge turns them back into local network messages |
| Command round trip | 1.05 ms median, p95 1.65, max 2.2, 0/50 lost |
| Update rate | FL calls the script's idle hook ~17×/s, so state and hover refresh every ~57 ms |
| Click → state | Mixer track and focus changes 0–3 ms; most others 50–160 ms; plugin loaded ~190–200 ms; knob first value 160–240 ms (FL waits for the drag to start) |
| Keys | F7 and F9 seen by the keyboard hook; FL's state follows in ~60 ms (F9) and ~0.4 s (F7, Piano Roll opening) |
| Hint bar | Names controls and values: "View mixer", "Effect slot 1", "FX slot 1 options", "Decay time: 1.5sec", "Arm disk recording", file paths in the Browser, "Dragging Volt CleanCrash 05.wv", "Undone: insert effect plugin" |
| Accessibility | 38 elements, all unnamed panels except window captions; 240/240 grid points land on an unnamed panel (3.4 ms) |
| Windows' own windows | 178 (44 visible) with readable class names: TFXForm = Mixer, TEventEditForm = Playlist/Piano Roll, TStepSeqForm = Channel Rack, TPluginForm = plugin window (caption includes "(Insert N)"), TQuickPopupMenuWindow = any menu (contents not readable) |
| Limits | Menu contents are invisible. The script lists slots only for the *selected* mixer track. FL's "mixer track changed" event always reports track −1, so we compare snapshots instead |

### Screenshot (2560×1440 → 1568 px long edge)
| Step | Median |
|---|---|
| Capture (full screen or window) | 36 ms (p95 45–84) |
| Downscale | 34 ms |
| JPEG encode | 3.3 ms → 176 KB |
| PNG encode (for comparison) | 22 ms → 505 KB |
| **Total with JPEG** | **~73 ms** |

## What the FL runs showed about guidance

- **Run `normal`:** you could not find the effect slots unaided. For about 40 s you clicked through the Insert 1 strip's controls (polarity, stereo swap, disk-record arm), and the hint bar never once showed a slot. That stream alone says "the user is in the wrong area", with no model needed. Gnomon's hover check exists for exactly this.
- **Run `shortcuts`:** once told "far right of the mixer", you finished the task. Every step showed up in the script state, including live knob values.
- **Run `mistake`:** every detour and the recovery showed up as plain state changes. "Back on plan" is a direct comparison: Insert 1 is selected again and slot 1 still holds Fruity Reeverb 2 with Wet 0.73.

## Surprises

1. **FL 2025 blocks sockets and files in scripts.** the original plan's fallback (the file) is blocked too. MIDI SysEx works and is faster than needed.
2. **Windows' new MIDI service can leave loopMIDI ports dead**: listed, but passing no data. The fix is restarting the "Windows MIDI Service". Gnomon's FL setup needs a self-test and a clear fix message for this.
3. **FL routes script output to the first output port with the matching number.** A leftover number on Microsoft MIDI Mapper swallowed everything. Setup must check this.
4. **Word has no edit event**, and reading the selection triggers selection events. Fixed with document-level polling, plus reading the style only right after a click.
5. **Your Word ribbon is collapsed.** That's a common setup, so pointing must handle targets that only appear after the tab is clicked.
6. **FL narrates its own undo** in the hint bar. That gives a free "what just happened" signal.
7. **A UDP socket leak in MSI Center** broke all local networking during setup (fixed by ending the process). It's unrelated to Gnomon, but a reminder that the local transport needs a health check.

## Risks from the original plan

| Risk | Status |
|---|---|
| Accessibility queries are slow or patchy in parts of Office | **Settled, with one caveat.** The element under the mouse and events are fast; full tree walks are slow (0.3–0.9 s), so cache them and update from events. The caveat is the collapsed ribbon in Word: targets appear only after a tab click. |
| FL blocks UDP from scripts, or its hint text is vague | **Settled.** UDP and files are blocked; MIDI SysEx works (1 ms round trip). The hint text is specific. New risk: the Windows MIDI service problem (surprise 2). |
| Blender exposes areas but not buttons | Dropped (no Blender). |
| Vision steps feel too slow on unknown apps | **Open.** No model calls in Milestone 0. The screenshot side is cheap (73 ms); the model call has to be measured in Milestone 3. **FL now depends on vision for pointing too**, so this risk moves earlier. |
| The scope is too wide for the time | Open. Three apps, two of which share an adapter stack (Excel and Word). |

## What this changes for Milestone 1

1. **FL pointing comes from vision, narrowed by panel rectangles and checked by the hint bar.** the original plan listed "FL's highlight calls" first; those only cover mixer tracks and channel-rack cells, and their visibility is unconfirmed. Milestone 1 can't stay model-free on FL if it points at slots or knobs. Options: (a) pre-measure the reverb recipe's targets once, remembered as positions relative to the panel, valid for one window layout; or (b) bring a minimal vision locate call into Milestone 1. **Recommendation: (a) for Milestone 1, then the real vision locator in Milestone 3.** The hint bar check catches a wrong remembered position at once.
2. **Hover is a state key, not a query.** Accessibility can look up any point, but FL only reports the real cursor. Both fit one shape: every adapter publishes `hover.label` (and `hover.rect` when known) as the mouse moves. The engine compares it to the target. See `docs/adapter-interface.md`.
3. **Keep the tree walk off the critical path:** cache the accessibility tree per window, refresh it on structure events, and use point lookups for hover.
4. **Recipes must allow "open the container first" steps** (Word's collapsed ribbon, FL's mixer, the plugin picker menu).
5. **FL setup needs a health check:** ping the script, then run the loopMIDI loopback test with a fix message for the MIDI service problem and the port-number clash.
6. **The input hook:** these spikes used a low-level mouse hook without trouble. the original plan's switch to Raw Input still stands for the product, because a Python hook stalls the mouse whenever Python is busy.

## Not measured (and why)

| Item | Reason |
|---|---|
| FL `hover` run | Covered by the other three runs: the hint text is specific everywhere we looked |
| Whether FL's own highlights are visible | No answer yet; a 10-second check |
| Word style and table detection | Rerun skipped by choice; the code is in place |
| Excel cell rectangles at a zoom other than 100% | Skipped by choice |
| Dragging an effect from the Browser onto a slot | Not done; a sample dragged onto the Channel Rack was seen ("Dragging …" hint plus the result) |
| Accessibility in Excel and Word dialogs | No dialog was opened during the survey |
