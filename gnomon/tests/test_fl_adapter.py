"""The FL adapter's MIDI side without FL: synthetic SysEx frames, as the probe sends them."""
import json

import mido

from gnomon.adapters.fl.mapping import map_record
from gnomon.adapters.fl.script import FlScriptAdapter


def frames(rec, channel=0, msg_id=5, chunk=900):
    data = json.dumps(rec).encode("ascii")
    parts = [data[i:i + chunk] for i in range(0, len(data), chunk)] or [b""]
    return [mido.Message("sysex", data=(0x7D, 0x47, 0x7F, channel, msg_id, i, len(parts)) + tuple(p))
            for i, p in enumerate(parts)]


def test_reassembles_and_maps_state():
    a = FlScriptAdapter()
    got = []
    a.subscribe(got.append)
    rec = {"t": 1, "src": "fl", "kind": "state", "cause": "idle",
           "changed": {"mixer_sel": 1, "mixer_sel_name": "Insert 1", "hint": "Effect slot 1",
                       "mixer_sel_slots": ["Fruity Reeverb 2"] + [None] * 9,
                       "reverb_params": {"Wet level": 0.4, "Decay time": 0.07},
                       "form": "Fruity Reeverb 2 (Insert 1)"}, "removed": []}
    for f in frames(rec, chunk=60):                    # force a multi-part message
        a._on_midi(f)
    assert len(got) == 1
    s = a.snapshot()
    assert s["mixer.selected"] == 1 and s["hover.label"] == "Effect slot 1"
    assert s["mixer.slots_used"] == 1 and s["reverb.param.Wet level"] == 0.4
    assert s["view.caption"] == "Fruity Reeverb 2 (Insert 1)"


def test_pong_on_reply_channel_and_garbage_ignored():
    a = FlScriptAdapter()
    for f in frames({"kind": "pong", "seq": 3}, channel=1):
        a._on_midi(f)
    assert a._pong.is_set()
    a._on_midi(mido.Message("sysex", data=(0x7D, 0x47, 0x7F, 0, 9, 1, 2) + tuple(b"xx")))   # part 1 without part 0
    a._on_midi(mido.Message("note_on", note=60))
    assert a.snapshot() == {}


def test_reverb_params_removed_when_reverb_goes():
    cur = {}
    ch, gone = map_record({"kind": "state", "changed": {"reverb_params": {"Wet level": 0.4}}, "removed": []}, cur)
    cur.update(ch)
    ch, gone = map_record({"kind": "state", "changed": {}, "removed": ["reverb_params"]}, cur)
    assert gone == ["reverb.param.Wet level"]


def test_channel_names_track_replacement_not_selection():
    cur = {"channel.names": ["Sampler", "Grand Piano"], "channel.selected": 0, "channel.selected_name": "Sampler"}
    ch, _ = map_record({"kind": "state", "changed": {"chan_sel": 1, "chan_sel_name": "Grand Piano"}, "removed": []}, cur)
    assert "channel.names" not in ch                                    # just selecting another channel
    cur.update(ch)
    ch, _ = map_record({"kind": "state", "changed": {"chan_sel_name": "Volt CleanCrash 05"}, "removed": []}, cur)
    assert ch["channel.names"] == ["Sampler", "Volt CleanCrash 05"]     # same index, new sample


def test_focused_plugin_counts_as_visible_until_focus_moves():
    # FL's getVisible never lists plugins (live test 12-05): '"plugin" in view.visible' must still come true
    cur = {"view.visible": ["mixer", "channel_rack"], "view.focused": ["channel_rack"]}
    ch, _ = map_record({"kind": "state", "changed": {"focused": ["plugin", "plugin_generator"]}, "removed": []}, cur)
    assert ch["view.visible"] == ["mixer", "channel_rack", "plugin", "plugin_generator"]
    cur.update(ch)
    ch, _ = map_record({"kind": "state", "changed": {"visible": ["mixer", "channel_rack", "browser"]}, "removed": []}, cur)
    assert ch["view.visible"] == ["mixer", "channel_rack", "browser", "plugin", "plugin_generator"]
    cur.update(ch)
    ch, _ = map_record({"kind": "state", "changed": {"focused": ["channel_rack"]}, "removed": []}, cur)
    assert ch["view.visible"] == ["mixer", "channel_rack", "browser"]
    cur.update(ch)
    ch, _ = map_record({"kind": "state", "changed": {"hint": "x"}, "removed": []}, cur)
    assert "view.visible" not in ch                                     # unrelated change: no churn


def test_full_channel_list_sees_moves_and_deletes():
    """Live 12-05: Alt+Up moved Clarinet 1 above Warm Pad and the index-patched list never saw it."""
    cur = {"channel.names": ["Kick", "Warm Pad", "Clarinet 1"], "channel.selected": 2,
           "channel.selected_name": "Clarinet 1", "channel.routes": {"Kick": 1, "Warm Pad": 0, "Clarinet 1": 0}}
    ch, _ = map_record({"kind": "state", "changed": {"chan_names": ["Kick", "Clarinet 1", "Warm Pad"],
                                                     "chan_sel": 1}, "removed": []}, cur)
    assert ch["channel.names"] == ["Kick", "Clarinet 1", "Warm Pad"]
    assert "channel.routes" not in ch                                   # same tracks, nothing to say
    cur.update(ch)
    ch, _ = map_record({"kind": "state", "changed": {"chan_names": ["Kick", "Warm Pad"], "chan_fx": [1, 0]},
                        "removed": []}, cur)
    assert ch["channel.names"] == ["Kick", "Warm Pad"]
    assert ch["channel.routes"] == {"Kick": 1, "Warm Pad": 0}           # the deleted one is gone
    cur.update(ch)
    ch, _ = map_record({"kind": "state", "changed": {"chan_names": ["Kick", "Halo Pad"],
                                                     "chan_sel_name": "Halo Pad"}, "removed": []}, cur)
    assert ch["channel.routes"] == {"Kick": 1, "Halo Pad": 0}           # renamed by a FLEX preset


def _settings(outputs, probe_port="10", enabled="1"):
    return {"version": "FL Studio 25",
            "inputs": {"loopMIDI Port": {"ScriptFolder": "Gnomon Probe", "Port": probe_port, "Enabled": enabled},
                       "Gnomon out": {"ScriptFolder": "", "Port": "10", "Enabled": "0"}},
            "outputs": {n: {"Port": p} for n, p in outputs.items()}}


def test_diagnose_finds_a_second_output_on_the_script_port():
    from gnomon.adapters.fl.script import diagnose
    # the live run on 2026-11-30: FL had 'loopMIDI Port' output on 10 too
    fix = diagnose(_settings({"loopMIDI Port": "10", "Gnomon out": "10", "Microsoft MIDI Mapper": "-1"}))
    assert "'loopMIDI Port' also uses port 10" in fix
    assert diagnose(_settings({"loopMIDI Port": "-1", "Gnomon out": "10"})) is None
    assert "give 'Gnomon out' port number 10" in diagnose(_settings({"Gnomon out": "-1"}))
    assert "enable 'loopMIDI Port'" in diagnose(_settings({"Gnomon out": "10"}, enabled="0"))


def test_port_names_lose_the_rtmidi_index():
    from gnomon.adapters.fl.script import _base
    assert _base("loopMIDI Port 1") == "loopMIDI Port"
    assert _base("loopMIDI Port 1 2") == "loopMIDI Port 1"
    assert _base("Gnomon out 3") == "Gnomon out"
