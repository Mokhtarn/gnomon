"""The FL Studio pack: state from Gnomon's controller script inside FL, over loopMIDI.

FL 2025 blocks sockets and files in scripts, so (Milestone 0):
  FL script --SysEx--> "Gnomon out" (loopMIDI) --> this adapter        state, hint bar, replies
  this adapter --SysEx--> "loopMIDI Port" (FL's input) --> FL script   commands (ping, dump)
The bridge from Milestone 0 (spikes/m0/fl_bridge.py) is folded in here.
"""
from __future__ import annotations

import json
import threading

import mido

from gnomon.adapters.fl.mapping import map_record
from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, now

HEAD = (0x7D, 0x47, 0x7F)            # mido strips F0/F7
CMD_PING, CMD_DUMP = 0x01, 0x04

FIX_PORTS = ("loopMIDI isn't running, or it has no 'Gnomon out' port. Start loopMIDI; "
             "it needs two ports: 'loopMIDI Port' and 'Gnomon out'.")
FIX_SCRIPT = ("FL isn't answering. In FL: Options > MIDI settings. Input 'loopMIDI Port' enabled, "
              "controller type 'Gnomon Probe', port 10; output 'Gnomon out' on port 10 and no other "
              "output on 10. If all that's right: close FL, quit loopMIDI, restart the "
              "'Windows MIDI Service', start loopMIDI, then FL.")


class FlScriptAdapter(BaseAdapter):
    name = "fl.script"
    capabilities = Capabilities(state=True, hover="cursor_only", locate="none", event_ms=60)

    def __init__(self) -> None:
        super().__init__()
        self._in = self._out = None
        self._partial: dict = {}
        self._pong = threading.Event()
        self._seq = 0
        self._health = Health("down", "not started")
        self.rtt_ms: float | None = None

    def matches(self, app: AppInfo) -> bool:
        return app.key == "fl"

    def start(self, app: AppInfo) -> Health:
        ins = mido.get_input_names()
        outs = mido.get_output_names()
        src = next((n for n in ins if n.lower().startswith("gnomon out")), None)
        dst = next((n for n in outs if n.lower().startswith("loopmidi") and "gnomon" not in n.lower()), None)
        if not src or not dst:
            self._health = Health("down", f"MIDI ports missing (in: {ins}, out: {outs})", FIX_PORTS)
            return self._health
        self._in = mido.open_input(src, callback=self._on_midi)
        self._out = mido.open_output(dst)
        self._health = self.ping()
        if self._health.ok:
            self.command(CMD_DUMP)                    # full project + state, so we start complete
        return self._health

    def stop(self) -> None:
        for p in (self._in, self._out):
            try:
                if p is not None:
                    p.close()
            except Exception:
                pass
        self._in = self._out = None

    def health(self) -> Health:
        return self._health

    def ping(self, timeout: float = 1.0) -> Health:
        self._pong.clear()
        self._seq = (self._seq + 1) % 16384
        t0 = now()
        self.command(CMD_PING, self._seq // 128, self._seq % 128)
        if self._pong.wait(timeout):
            self.rtt_ms = round((now() - t0) * 1000, 2)
            return Health()
        return Health("down", "no reply from the FL script", FIX_SCRIPT)

    def command(self, cmd: int, *args: int) -> None:
        if self._out is not None:
            self._out.send(mido.Message("sysex", data=(0x7D, 0x47, cmd) + tuple(a & 0x7F for a in args)))

    def describe(self) -> list[KeySpec]:
        k = KeySpec
        return [
            k("view.visible", "list[str]", "open FL windows: mixer, channel_rack, playlist, piano_roll, browser, plugin"),
            k("view.focused", "list[str]", "the focused FL window(s)"),
            k("view.caption", "str", "caption of the focused FL window"),
            k("hover.label", "str", "FL's hint bar: the control under the mouse, or what just happened"),
            k("plugin.focused", "str", "name of the focused plugin window"),
            k("mixer.selected", "int", "selected mixer track (0 = Master)"),
            k("mixer.selected_name", "str", "its name"),
            k("mixer.slots", "list[str]", "effects in its 10 slots, None = empty"),
            k("mixer.slots_used", "int", "how many slots are filled"),
            k("reverb.param.<name>", "float", "params (0..1) of a Fruity Reeverb 2 on the selected track"),
            k("channel.selected", "int", "selected channel"), k("channel.selected_name", "str", "its name"),
            k("channel.selected_track", "int", "mixer track it's routed to"),
            k("channel.routes", "dict", "channel name -> mixer track"),
            k("channel.names", "list[str]", "channel names by index"),
            k("transport.playing", "int", "1 while playing"),
        ]

    # ── MIDI in (rtmidi's thread) ───────────────────────────────────────────
    def _on_midi(self, msg) -> None:
        t = now()
        if msg.type != "sysex" or tuple(msg.data[:3]) != HEAD or len(msg.data) < 7:
            return
        ch, mid, part, parts = msg.data[3:7]
        key = (ch, mid)
        if part == 0:
            self._partial[key] = {}
        if key not in self._partial:
            return
        self._partial[key][part] = bytes(msg.data[7:])
        if len(self._partial[key]) < parts:
            return
        got = self._partial.pop(key)
        line = b"".join(got[i] for i in range(parts))
        try:
            rec = json.loads(line)
        except ValueError:
            return
        if ch == 1:
            if rec.get("kind") == "pong":
                self._pong.set()
            return
        changed, removed = map_record(rec, self.snapshot())
        if changed or removed:
            self.publish(changed, f"fl:{rec.get('kind')}:{rec.get('cause', '')}", t, removed)
