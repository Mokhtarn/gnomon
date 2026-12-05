# name=Gnomon Probe
# url=
"""Gnomon watcher probe: reports FL Studio state changes to the Gnomon listener.

Read-only: it never changes the project. Each state change is one JSON line.
The one exception to "only watching" is a preview (command 05): it plays a few
notes on the selected channel, like pressing keys, so the user can hear a preset
(decision 109). Nothing is recorded or saved.
Ways out, first that works: UDP 127.0.0.1:47800; %TEMP%\\gnomon_probe.jsonl;
SysEx on this device's MIDI output; print to View > Script output.
FL 2025 blocks sockets and file access in scripts (seen 2026-11-29), so in
practice it is MIDI: set an Output port in FL's MIDI settings (a second
loopMIDI port) with the same port number as the input, and run
spikes/m0/fl_bridge.py, which turns the SysEx back into the UDP lines.
MIDI framing: F0 7D 47 7F <channel 0|1> <msg id> <part> <parts> <ascii json> F7,
up to 900 json bytes per part (channel 1 = command replies).

Every API call goes through _api(), so a missing or renamed function is
reported once as an "api_error" instead of breaking the script. That makes
this probe double as a check of which API functions this FL version has.

Commands come in as SysEx on the MIDI input this script is attached to
(a loopMIDI port): F0 7D 47 <cmd> <args...> F7, all bytes 7-bit.
Replies go to UDP 127.0.0.1:47801 (so they never clash with the listener).
  01 s1 s2              ping            -> {"kind": "pong", "seq": s1*128+s2}
  02 a b d              mixer highlight -> ui.miDisplayRect(a, b, d*100 ms)
  03 l t r b d          rack highlight  -> ui.crDisplayRect(l, t, r, b, d*100 ms)
  04                    full dump       -> "project" record plus a fresh "state"
  05 v d n1 n2 ...      preview         -> notes n1.. at velocity v on the selected
                                           channel, released after d*100 ms
Highlights change the view only, never the project.
"""
import midi
import ui
import mixer
import channels
import plugins
import transport

try:
    import device
except Exception:
    device = None

try:
    import time
    _now = time.time
except Exception:
    _now = None

try:
    import json
    _dumps = json.dumps
except Exception:
    _dumps = repr

PORT = 47800
REPLY_PORT = 47801
SYSEX_HEAD = (0xF0, 0x7D, 0x47)   # 7D = non-commercial manufacturer id, 47 = "G"
SNAPSHOT_EVERY_S = 0.03       # idle snapshots are throttled to ~33 Hz
SLOTS = 10                    # mixer effect slots per track
MAX_PARAMS = 24               # params read from a focused reverb plugin

_MODULES = {"ui": ui, "mixer": mixer, "channels": channels,
            "plugins": plugins, "transport": transport}
_WINDOWS = [(name, getattr(midi, attr)) for name, attr in (
    ("mixer", "widMixer"), ("channel_rack", "widChannelRack"),
    ("playlist", "widPlaylist"), ("piano_roll", "widPianoRoll"),
    ("browser", "widBrowser"), ("plugin", "widPlugin"),
    ("plugin_effect", "widPluginEffect"),
    ("plugin_generator", "widPluginGenerator"),
) if hasattr(midi, attr)]
_FLAGS = sorted((getattr(midi, n), n) for n in dir(midi)
                if n.startswith("HW_Dirty_") or n == "HW_ChannelEvent")

MIDI_CHUNK = 900             # json bytes per SysEx part; stays under 1 KB MIDI input buffers

_sock = None
_file_path = None
_msg_id = 0
_api_errors = set()
_last = {}
_last_snap_t = 0.0
_idle_count = 0
_idle_window_t = 0.0
_note_offs = []              # (time, global channel index, note): previews to release in OnIdle


# ── output ───────────────────────────────────────────────────────────────────

def _open_sinks():
    global _sock, _file_path
    try:
        import socket
        _sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        return "udp"
    except Exception as e:
        print("Gnomon Probe: no sockets (%r), trying file" % (e,))
    try:
        import os
        _file_path = os.path.join(os.environ.get("TEMP", "."), "gnomon_probe.jsonl")
        with open(_file_path, "a", encoding="utf-8"):
            pass
        return "file"
    except Exception as e:
        _file_path = None
        print("Gnomon Probe: no file access (%r), trying MIDI out" % (e,))
    if _midi_ok():
        return "midi"
    print("Gnomon Probe: no MIDI output assigned (set an Output port with the same "
          "number as the input), printing only")
    return "print"


def _midi_ok():
    try:
        return device is not None and bool(device.isAssigned())
    except Exception:
        return False


def _midi_send(line, channel):
    global _msg_id
    data = line.encode("ascii", "replace")          # json.dumps output is ASCII already
    parts = [data[i:i + MIDI_CHUNK] for i in range(0, len(data), MIDI_CHUNK)] or [b""]
    if len(parts) > 127:
        return False
    _msg_id = (_msg_id + 1) % 128
    for i, p in enumerate(parts):
        device.midiOutSysex(bytes([0xF0, 0x7D, 0x47, 0x7F, channel, _msg_id, i, len(parts)])
                            + p + bytes([0xF7]))
    return True


def _send(kind, _port=PORT, **data):
    rec = {"t": _now() if _now else None, "src": "fl", "kind": kind}
    rec.update(data)
    try:
        line = _dumps(rec)
    except Exception:
        line = repr(rec)
    if _sock is not None:
        try:
            _sock.sendto(line.encode("utf-8"), ("127.0.0.1", _port))
            return
        except Exception:
            pass
    if _file_path is not None:
        try:
            with open(_file_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            return
        except Exception:
            pass
    if _midi_ok():
        try:
            if _midi_send(line, 1 if _port == REPLY_PORT else 0):
                return
        except Exception:
            pass
    print(line)


def _api(mod, fn, *args):
    name = mod + "." + fn
    try:
        return getattr(_MODULES[mod], fn)(*args)
    except Exception as e:
        if name not in _api_errors:
            _api_errors.add(name)
            _send("api_error", api=name, error=repr(e))
        return None


# ── state ────────────────────────────────────────────────────────────────────

def _slot_names(track):
    names = []
    for s in range(SLOTS):
        if _api("plugins", "isValid", track, s):
            names.append(_api("plugins", "getPluginName", track, s))
        else:
            names.append(None)
    return names


def _params(track, slot):
    count = _api("plugins", "getParamCount", track, slot) or 0
    out = {}
    for p in range(min(count, MAX_PARAMS)):
        name = _api("plugins", "getParamName", p, track, slot)
        value = _api("plugins", "getParamValue", p, track, slot)
        if name:
            out[name] = round(value, 4) if isinstance(value, float) else value
    return out


def _snapshot():
    snap = {}
    snap["focused"] = [n for n, w in _WINDOWS if _api("ui", "getFocused", w)]
    snap["visible"] = [n for n, w in _WINDOWS if _api("ui", "getVisible", w)]
    snap["form"] = _api("ui", "getFocusedFormCaption")
    snap["focused_plugin"] = _api("ui", "getFocusedPluginName")
    snap["hint"] = _api("ui", "getHintMsg")     # text of FL's hint bar = what is under the mouse

    track = _api("mixer", "trackNumber")
    snap["mixer_sel"] = track
    if isinstance(track, int) and track >= 0:
        snap["mixer_sel_name"] = _api("mixer", "getTrackName", track)
        slots = _slot_names(track)
        snap["mixer_sel_slots"] = slots
        for s, name in enumerate(slots):
            if name and "reeverb" in name.lower():
                snap["reverb_slot"] = s
                snap["reverb_params"] = _params(track, s)
                break

    chan = _api("channels", "selectedChannel")
    snap["chan_sel"] = chan
    if isinstance(chan, int) and chan >= 0:
        snap["chan_sel_name"] = _api("channels", "getChannelName", chan)
        snap["chan_sel_fx"] = _api("channels", "getTargetFxTrack", chan)
    # every channel's name and mixer track, so moves, deletes and renames show (live 12-05: Alt+Up
    # moved a channel and the old index-patched list never saw it)
    count = _api("channels", "channelCount") or 0
    snap["chan_names"] = [_api("channels", "getChannelName", c) for c in range(count)]
    snap["chan_fx"] = [_api("channels", "getTargetFxTrack", c) for c in range(count)]

    snap["playing"] = _api("transport", "isPlaying")
    return snap


def _check(cause):
    global _last
    snap = _snapshot()
    changed = {k: v for k, v in snap.items() if _last.get(k) != v}
    gone = [k for k in _last if k not in snap]
    if changed or gone:
        _send("state", cause=cause, changed=changed, removed=gone)
    _last = snap


def _project_dump():
    chans = []
    for c in range(_api("channels", "channelCount") or 0):
        chans.append({"index": c,
                      "name": _api("channels", "getChannelName", c),
                      "fx": _api("channels", "getTargetFxTrack", c)})
    tracks = []
    for t in range(_api("mixer", "trackCount") or 0):
        slots = _slot_names(t)
        name = _api("mixer", "getTrackName", t)
        if any(slots) or t in {c["fx"] for c in chans}:
            tracks.append({"index": t, "name": name, "slots": slots})
    _send("project", channels=chans, tracks=tracks)


# ── FL callbacks ─────────────────────────────────────────────────────────────

def OnInit():
    sink = _open_sinks()
    print("Gnomon Probe started, sending via " + sink)
    _send("hello", sink=sink, windows=[n for n, _ in _WINDOWS])
    _project_dump()
    _check("init")


def OnDeInit():
    _release()                                                # never leave a preview note hanging
    _send("bye")


def OnRefresh(flags):
    names = [n for v, n in _FLAGS if flags & v]
    _send("refresh", flags=flags, names=names)
    _check("refresh")


def OnDirtyMixerTrack(index):
    _send("dirty_mixer_track", index=index)
    _check("dirty_mixer_track")


def OnDirtyChannel(index, flag):
    _send("dirty_channel", index=index, flag=flag)
    _check("dirty_channel")


def OnProjectLoad(status):
    _send("project_load", status=status)
    _project_dump()
    _check("project_load")


def _reply(kind, **data):
    _send(kind, _port=REPLY_PORT, **data)


def OnSysEx(event):
    data = tuple(bytes(event.sysex or b""))
    if data[:3] != SYSEX_HEAD or len(data) < 5:
        return
    event.handled = True
    cmd, args = data[3], data[4:-1]           # drop the trailing F7
    if cmd == 0x7F:
        return      # our own output frame echoed back (output routed to our input): never reply, or it loops
    if cmd == 0x01 and len(args) >= 2:
        _reply("pong", seq=args[0] * 128 + args[1])
    elif cmd == 0x02 and len(args) >= 3:
        r = _api("ui", "miDisplayRect", args[0], args[1], args[2] * 100)
        _reply("highlight", target="mixer", args=list(args), result=repr(r))
    elif cmd == 0x03 and len(args) >= 5:
        r = _api("ui", "crDisplayRect", args[0], args[1], args[2], args[3], args[4] * 100)
        _reply("highlight", target="channel_rack", args=list(args), result=repr(r))
    elif cmd == 0x05 and len(args) >= 3:
        _preview(args[0], args[1], args[2:])
    elif cmd == 0x04:
        _project_dump()
        _last.clear()
        _check("command")
        _reply("dumped")
    else:
        _reply("unknown_command", cmd=cmd, args=list(args))


def _preview(vel, dur, notes):
    """Play notes on the selected channel, as if keys were pressed; released in OnIdle."""
    ch = _api("channels", "selectedChannel", 0, 0, 1)        # its global index
    ok = isinstance(ch, int) and ch >= 0 and _now is not None
    if ok:
        _release(ch)                                          # a new preview cuts the last one
        t_off = _now() + dur / 10.0
        for n in notes:
            _api("channels", "midiNoteOn", ch, n, vel)
            _note_offs.append((t_off, ch, n))
    _reply("preview", channel=ch, notes=list(notes), ok=ok)


def _release(ch=None, t=None):
    keep = []
    for item in _note_offs:
        if (ch is None or item[1] == ch) and (t is None or item[0] <= t):
            _api("channels", "midiNoteOn", item[1], item[2], 0)
        else:
            keep.append(item)
    _note_offs[:] = keep


def OnIdle():
    global _last_snap_t, _idle_count, _idle_window_t
    if _now is None:
        return
    t = _now()
    if _note_offs:
        _release(t=t)
    _idle_count += 1
    if t - _idle_window_t >= 5.0:
        if _idle_window_t:
            _send("idle_rate", per_s=round(_idle_count / (t - _idle_window_t), 1))
        _idle_count = 0
        _idle_window_t = t
    if t - _last_snap_t >= SNAPSHOT_EVERY_S:
        _last_snap_t = t
        _check("idle")
