"""A hand-written FL Studio primer for the planner (decision 105): how stock FL works, its
terms, and where things are. Stable text, so it rides in the cached block.

On by default since the A/B test (research/fl-knowledge.md, decision 107). GNOMON_FL_PRIMER
switches it: "1" on, "0" off (the lab sets it per arm).
"""
from __future__ import annotations

import os

DEFAULT_ON = True                  # on since the A/B of 2026-12-05 (decision 107)

PRIMER = """\
Windows: the Channel Rack (F6) holds the instruments and samples, one row (channel) each. The \
Piano Roll (F7) edits the notes of the selected channel. The Playlist (F5) arranges patterns \
over time. The Mixer (F9) has insert tracks, each with 10 effect slots. The Browser (Alt+F8) \
lists Packs (samples), Plugin presets, the current project and more. Space plays and stops; \
the PAT/SONG switch by the transport decides whether the pattern or the whole song plays.
Adding an instrument: the + at the bottom of the Channel Rack opens the list of instrument \
plugins; picking one adds a channel with it. A sample: drag it from the Browser onto the \
Channel Rack (a new channel) or onto the Playlist.
Reaching an item in the Browser: one step per folder, top down (Packs, then Drums, then SFX), \
each with its own target (label: the folder's name, within browser), then the item itself. \
Folders open in place and long lists need scrolling: say "scroll down to it" in the why.
FLEX is a free preset player in every edition. Its own window browses presets: clicking the \
preset name at the top opens its preset browser (the installed packs and their presets), and \
the arrows beside the name step through presets one by one. Loading a preset renames the \
channel to the preset's name, so channel.selected_name and channel.names show which preset is \
loaded. Packs that aren't installed show a download button instead of loading.
Other plugins: the arrows and the presets menu in the plugin window's title bar step through \
its presets; Browser > Plugin presets has the same files.
Hearing a sound: select its channel and play notes: a MIDI keyboard, the computer keyboard \
when "Typing keyboard to piano" is on, or clicking the Piano Roll's keys. Auditioning presets \
means stepping through them while playing a note or a short loop.
Notes: in the Piano Roll, left-click draws a note, right-click deletes one, and dragging a \
note's right end makes it longer. A chord is notes stacked at the same time. Its left edge is a \
piano keyboard; every C is labelled (C4, C5), and the white keys going up from a C are C D E F \
G A B (A is the 6th white key up, or 2 below the next C). Drums: click a channel's step buttons \
in the Channel Rack to place hits in the pattern's 16 steps, left to right in four groups of \
four (steps 1, 5, 9 and 13 start each group).
Effects: a channel plays through the Mixer insert it's routed to (its track number in the \
Channel Rack). To route it: select the channel, select a free insert in the Mixer, and press \
Ctrl+L. Then click an empty slot on that insert and pick the effect.
Terms a beginner may not know (define them in why): preset (a saved sound for a plugin), \
channel (one instrument or sample in the Channel Rack), pattern (a block of notes the Playlist \
places), insert (a Mixer track), slot (a place for one effect), pad (soft, sustained \
background chords), pluck (short, sharp notes), lead (the main melody's sound), 808 (a deep, \
tuned bass drum used as bass), wet/dry (how much of the effect you hear).
Taste: "warm", "dark", "lofi", "punchy" are chosen by ear. Offer a few installed presets or \
samples that fit, tell the user how to audition them, and let them pick."""


def primer_text() -> str:
    on = os.environ.get("GNOMON_FL_PRIMER")
    return PRIMER if (on == "1" if on is not None else DEFAULT_ON) else ""
