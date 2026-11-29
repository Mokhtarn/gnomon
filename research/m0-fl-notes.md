# M0 FL notes (raw, 2026-11-29) — feeds m0-findings.md

## Link
- FL 2025 (scripting v38) blocks sockets and file IO in controller scripts → probe sends SysEx on a second loopMIDI port ("Gnomon out"); `fl_bridge.py` turns it back into UDP lines.
- Setup gotchas: (1) FL sends script output to the FIRST output port with the input's port number — only "Gnomon out" may carry that number (MIDI Mapper on the same number swallowed everything); (2) Windows MIDI Service (midisrv) left all loopMIDI ports dead (listed, no data) until restarted.
- Command round trip (fl_cmd ping, 50): median 1.05 ms, p95 1.65, max 2.16, 0 lost. FL→recorder transit < 1.5 ms.
- OnIdle runs ~17/s (≈57 ms), so hover/hint updates arrive at ~17 Hz.
- dump and miDisplayRect commands execute and reply within 2 ms. (Visibility of highlight: not yet confirmed by user.)

## Run `normal` (user could not add the effect; ~100 s of real use)
- Click → first FL state change: n=16, median ≈ 63 ms; 0–3 ms for mixer track selection and focus changes (OnRefresh fires in the same tick), 50–160 ms for others, one 669 ms (drag of the channel's mixer-track number; state changes when the drag ends).
- Seen without any model: window focus (playlist / channel rack / mixer / plugin), form caption ("Mixer - Insert 1"), mixer selection + name, channel selection + name, channel → insert routing (chan_sel_fx 0→1), plugin window open (focused_plugin "DirectWave").
- OnDirtyMixerTrack always reported index -1 (no track detail) → rely on the snapshot diff, not the index.
- Hint bar is specific: control names ("View mixer", "Arm disk recording", "Swap left & right channels", "Insert 4"), values ("Volume: 100% 0.0dB 1.00", "Panning: Centered"), playlist positions ("7:04:18" = bar:step:tick), even file targets ("Record to: Project_4_...Insert 1.wav").
- Popup menus are visible only as a window event (TQuickPopupMenuWindow show/hide), not their contents.
- **Gnomon-relevant:** the user hunted for the effect slots for ~40 s, clicking the Insert 1 strip (polarity, swap, disk-record arm) — never hovered the slot column (no slot hint). The hint stream alone shows they were in the wrong area: a strong case for the hover check + "you're on X, the target is over there".

## Run `shortcuts` (task completed: Reeverb on Insert 1 slot 1, Wet + Decay moved)
- User found the slots once told "far right of the mixer"; added Reeverb via the slot's menu (not a browser drag).
- Slot hover hints: "FX slot 1 options" (the small arrow), "Effect slot 1" (the slot), "Mix level: 100%" → slot-level hover check works.
- Plugin insertion seen: 200 ms after the menu-pick click, one state record has focused plugin "Fruity Reeverb 2", mixer_sel_slots[0] = "Fruity Reeverb 2", reverb_slot 0 and all its params. The plugin window shows as `TPluginForm 'Fruity Reeverb 2 (Insert 1)'`.
- Plugin hover hints carry name + live value: "Wet level: 50%", "Decay time: 1.5sec", "Room size: 50", "Predelay: 0ms".
- Knob drags stream param values at the idle rate (~17/s): e.g. Decay time 0.0704 → 0.0 → 0.427 over ~1 s. First value change 160–240 ms after mouse-down (drag threshold). "Wet level 50% → 91%" visible in the hint too.
- F9 key seen by the keyboard hook; FL state follows within ~60 ms (mixer focus, then mixer hidden: `visible` drops "mixer", TFXForm hide).
- Popup menus (slot menu) again only as an opaque window.

## Run `mistake` (off-plan on purpose, then recover) — every detour visible without a model
- F7 → Piano Roll: focused/visible gain "piano_roll", form "Piano roll -", window TEventEditForm; within ~0.4 s of the key. Toggling F7 back is seen too.
- Wrong track: click Insert 3 → mixer_sel=3 in the same ms; mixer_sel_slots shows its (empty) slots.
- Wrong plugin on the wrong track: "Fruity dB meter" in Insert 3 slot 1, seen 190 ms after the menu pick (focused_plugin + mixer_sel_slots + TPluginForm caption with "(Insert 3)").
- Undo: Ctrl+Z → slots cleared 30 ms later AND the hint bar says **"Undone: insert effect plugin"** → FL narrates undo; a free "what just happened" signal.
- Unplanned detour (user's own): dragged a cymbal sample from the Browser onto the Channel Rack. Drag visible as hint "Dragging Volt CleanCrash 05.wv"; result visible as dirty_channel + chan_sel_name "Sampler" → "Volt CleanCrash 05". So drags ARE observable: the hint names what is dragged, the state diff shows where it landed.
- Browser hover hints give full file paths of samples and folder descriptions.
- Recovery: click Insert 1 → state shows Reeverb still in slot 0 with Wet 0.7312 → "back on plan" is a plain state comparison.
- Limit: the probe only lists slots of the *selected* mixer track; a change on another track is seen via dirty events + the next selection, or by the project dump.
- First Ctrl+Z (nothing to undo yet) produced no state change — fine.

## What Windows itself sees inside FL (Mixer + Reeverb open)
- `fl_windows.py`: 178 windows (44 visible), Delphi classes: TFXForm (mixer), TEventEditForm (playlist / piano roll), TStepSeqForm (channel rack), TPluginForm (+ caption with "(Insert N)"), TSampleListForm (browser), TQuickPopupMenuWindow (menus), TVectorPanel (panels).
- UI Automation: 38 elements, all `Pane`, 7 named (only window captions: "Mixer - Insert 1", "Playlist -", "Browser"). Tree walk 150–170 ms. Hover grid: 240/240 points land on unnamed Panes (lookup 3.4 ms cached) → **UIA names nothing inside FL**: no buttons, knobs, slots.
- Coarse rectangles do exist: e.g. the mixer's insert-slot column is a TVectorPanel 220x1284 @ 2339,107 (exactly where the user failed to look in run `normal`). Usable as a region hint for vision, not for exact pointing.
- Consequence for the FL adapter: **state = FL script (exact)**, **hover confirmation = hint bar (exact names)**, **pointing = vision**, narrowed to the right panel by window/panel rects; FL's own `miDisplayRect` highlight for mixer tracks as a bonus.
