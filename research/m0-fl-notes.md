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
