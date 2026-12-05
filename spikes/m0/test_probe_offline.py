"""Offline check of the FL probe script, using stand-in FL modules (no FL needed).

Loads fl_script/device_GnomonProbe.py with fake `midi`, `ui`, `mixer`,
`channels`, `plugins`, `transport` modules, then drives its callbacks and
checks what arrives on the UDP ports.

Usage:  python test_probe_offline.py
"""
import importlib.util
import json
import socket
import sys
import types
from pathlib import Path

PROBE = Path(__file__).resolve().parents[1] / "watcher" / "fl_script" / "device_GnomonProbe.py"


def fake_modules(state):
    midi = types.ModuleType("midi")
    for i, n in enumerate(["widMixer", "widChannelRack", "widPlaylist", "widPianoRoll",
                           "widBrowser", "widPlugin", "widPluginEffect", "widPluginGenerator"]):
        setattr(midi, n, i)
    midi.HW_Dirty_Mixer_Sel = 1
    midi.HW_Dirty_FocusedWindow = 2

    ui = types.ModuleType("ui")
    ui.getFocused = lambda w: w == state["focused"]
    ui.getVisible = lambda w: w in (0, 1)
    ui.getFocusedFormCaption = lambda: "Mixer - Insert 1"
    ui.getFocusedPluginName = lambda: ""
    ui.getHintMsg = lambda: state["hint"]
    ui.miDisplayRect = lambda a, b, d, flags=0: state["calls"].append(("mi", a, b, d))
    ui.crDisplayRect = lambda l, t, r, b, d, flags=0: state["calls"].append(("cr", l, t, r, b, d))

    mixer = types.ModuleType("mixer")
    mixer.trackNumber = lambda: 1
    mixer.trackCount = lambda: 3
    mixer.getTrackName = lambda t: f"Insert {t}"

    plugins = types.ModuleType("plugins")
    plugins.isValid = lambda t, s: t == 1 and s == 0 and state["reverb"]
    plugins.getPluginName = lambda t, s: "Fruity Reeverb 2"
    plugins.getParamCount = lambda t, s: 2
    plugins.getParamName = lambda p, t, s: ["Wet", "Decay"][p]
    plugins.getParamValue = lambda p, t, s: [0.25, 0.5][p]

    channels = types.ModuleType("channels")
    channels.selectedChannel = lambda canBeNone=0, offset=0, indexGlobal=0: 0
    channels.midiNoteOn = lambda ch, note, vel, slot=-1: state["calls"].append(("note", ch, note, vel))
    channels.channelCount = lambda: 1
    channels.getChannelName = lambda c: "Piano"
    channels.getTargetFxTrack = lambda c: 1

    transport = types.ModuleType("transport")
    # isPlaying deliberately missing: must surface once as an api_error

    device = types.ModuleType("device")
    device.isAssigned = lambda: True
    device.midiOutSysex = lambda b: state["sysex"].append(bytes(b))
    return dict(midi=midi, ui=ui, mixer=mixer, channels=channels,
                plugins=plugins, transport=transport, device=device)


def recv_all(sock):
    out = []
    while True:
        try:
            out.append(json.loads(sock.recvfrom(65535)[0]))
        except (BlockingIOError, socket.timeout):
            return out


class Ev:
    def __init__(self, data):
        self.sysex = bytes(data)
        self.handled = False


def main():
    state = {"focused": 0, "hint": "", "reverb": False, "calls": [], "sysex": []}
    sys.modules.update(fake_modules(state))
    spec = importlib.util.spec_from_file_location("probe", PROBE)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    # own ports, so the test can run while the real listener holds 47800/47801
    probe.PORT, probe.REPLY_PORT = 47900, 47901
    probe._send.__defaults__ = (probe.PORT,)

    socks = {}
    for port in (probe.PORT, probe.REPLY_PORT):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", port))
        s.settimeout(0.2)
        socks[port] = s

    fails = []

    def check(cond, msg):
        print(("ok   " if cond else "FAIL ") + msg)
        if not cond:
            fails.append(msg)

    probe.OnInit()
    main_recs = recv_all(socks[probe.PORT])
    kinds = [r["kind"] for r in main_recs]
    check(kinds[:2] == ["hello", "project"], f"init sends hello + project ({kinds})")
    check(any(r["kind"] == "api_error" and r["api"] == "transport.isPlaying" for r in main_recs),
          "missing API reported as api_error")

    state["hint"] = "Insert 1 - Slot 1 (empty)"
    probe._last_snap_t = 0
    probe.OnIdle()
    recs = recv_all(socks[probe.PORT])
    check(any(r["kind"] == "state" and r["changed"].get("hint") == state["hint"] for r in recs),
          "hint change reported")

    check(any(r["kind"] == "state" and r["changed"].get("chan_names") == ["Piano"]
              and r["changed"].get("chan_fx") == [1] for r in main_recs),
          "every channel's name and track in the state")

    state["reverb"] = True
    probe.OnDirtyMixerTrack(1)
    recs = recv_all(socks[probe.PORT])
    st = [r for r in recs if r["kind"] == "state"]
    check(bool(st) and st[-1]["changed"].get("reverb_slot") == 0
          and st[-1]["changed"].get("reverb_params") == {"Wet": 0.25, "Decay": 0.5},
          "reverb insertion reported with params")

    ev = Ev([0xF0, 0x7D, 0x47, 0x01, 0x03, 0x05, 0xF7])
    probe.OnSysEx(ev)
    r = recv_all(socks[probe.REPLY_PORT])
    check(ev.handled and r and r[0]["kind"] == "pong" and r[0]["seq"] == 3 * 128 + 5, f"ping -> pong ({r})")

    probe.OnSysEx(Ev([0xF0, 0x7D, 0x47, 0x02, 1, 1, 20, 0xF7]))
    probe.OnSysEx(Ev([0xF0, 0x7D, 0x47, 0x03, 0, 0, 4, 1, 10, 0xF7]))
    recv_all(socks[probe.REPLY_PORT])
    check(state["calls"] == [("mi", 1, 1, 2000), ("cr", 0, 0, 4, 1, 1000)],
          f"highlight commands call FL ({state['calls']})")

    # preview (decision 109): notes on the selected channel, released by OnIdle after d*100 ms
    state["calls"].clear()
    clock = [1000.0]
    probe._now = lambda: clock[0]
    probe.OnSysEx(Ev([0xF0, 0x7D, 0x47, 0x05, 90, 12, 48, 55, 64, 0xF7]))
    r = recv_all(socks[probe.REPLY_PORT])
    check(state["calls"] == [("note", 0, 48, 90), ("note", 0, 55, 90), ("note", 0, 64, 90)]
          and r and r[0]["kind"] == "preview" and r[0]["ok"], f"preview plays the chord ({state['calls']}, {r})")
    clock[0] += 0.5
    probe.OnIdle()
    check(len(state["calls"]) == 3, "notes still held before their time")
    clock[0] += 1.0
    probe.OnIdle()
    check(state["calls"][3:] == [("note", 0, 48, 0), ("note", 0, 55, 0), ("note", 0, 64, 0)],
          f"notes released after 1.2 s ({state['calls'][3:]})")
    probe.OnSysEx(Ev([0xF0, 0x7D, 0x47, 0x05, 90, 50, 60, 0xF7]))
    probe.OnSysEx(Ev([0xF0, 0x7D, 0x47, 0x05, 90, 50, 62, 0xF7]))
    check(("note", 0, 60, 0) in state["calls"], "a new preview cuts the last one")
    probe.OnDeInit()
    check(("note", 0, 62, 0) in state["calls"] and not probe._note_offs, "nothing left hanging on exit")
    recv_all(socks[probe.REPLY_PORT]); recv_all(socks[probe.PORT])
    probe._now = __import__("time").time

    other = Ev([0xF0, 0x41, 0x10, 0xF7])
    probe.OnSysEx(other)
    check(not other.handled, "foreign SysEx ignored")

    probe.OnSysEx(Ev([0xF0, 0x7D, 0x47, 0x04, 0xF7]))
    main_recs = recv_all(socks[probe.PORT])
    replies = recv_all(socks[probe.REPLY_PORT])
    check([r["kind"] for r in main_recs][:2] == ["project", "state"] and replies[0]["kind"] == "dumped",
          "dump command resends project + full state")

    echo = Ev([0xF0, 0x7D, 0x47, 0x7F, 0, 1, 0, 1, 0x7B, 0x7D, 0xF7])
    probe.OnSysEx(echo)
    check(echo.handled and not recv_all(socks[probe.REPLY_PORT]) and not recv_all(socks[probe.PORT]),
          "own output echoed back is swallowed (no reply loop)")

    # FL 2025 blocks sockets and files: the MIDI path must carry everything
    probe._sock, probe._file_path = None, None
    big = "x" * 2500                                  # forces 3+ SysEx parts
    probe._send("state", note=big)
    probe._reply("pong", seq=7)
    msgs = state["sysex"]
    ok_frame = all(m[:4] == bytes([0xF0, 0x7D, 0x47, 0x7F]) and m[-1] == 0xF7
                   and all(b < 0x80 for b in m[1:-1]) for m in msgs)
    check(ok_frame, f"MIDI frames are valid 7-bit SysEx ({len(msgs)} parts)")
    parts = [m for m in msgs if m[4] == 0]
    joined = json.loads(b"".join(m[8:-1] for m in sorted(parts, key=lambda m: m[6])))
    check(joined.get("note") == big and len(parts) == parts[0][7] >= 3,
          f"multi-part state message reassembles ({len(parts)} parts)")
    reply = [m for m in msgs if m[4] == 1]
    check(len(reply) == 1 and json.loads(reply[0][8:-1])["seq"] == 7, "reply goes on channel 1")

    print("\nall passed" if not fails else f"\n{len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
