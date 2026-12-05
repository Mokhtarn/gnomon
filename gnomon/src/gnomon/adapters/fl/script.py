"""The FL Studio pack: state from Gnomon's controller script inside FL, over loopMIDI.

FL 2025 blocks sockets and files in scripts, so (Milestone 0):
  FL script --SysEx--> "Gnomon out" (loopMIDI) --> this adapter        state, hint bar, replies
  this adapter --SysEx--> "loopMIDI Port" (FL's input) --> FL script   commands (ping, dump)
The bridge from Milestone 0 (spikes/m0/fl_bridge.py) is folded in here.
"""
from __future__ import annotations

import json
import re
import threading

import mido

from gnomon.adapters.fl.mapping import map_record
from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health, KeySpec, now

HEAD = (0x7D, 0x47, 0x7F)            # mido strips F0/F7
CMD_PING, CMD_DUMP, CMD_PREVIEW = 0x01, 0x04, 0x05
# the preview chord (decision 109): an open C major (C3 G3 E4), soft enough for pads and keys,
# low enough to say something about a bass; held 1.5 s
PREVIEW_NOTES, PREVIEW_VEL, PREVIEW_TENTHS = (48, 55, 64), 96, 15

FIX_PORTS = ("loopMIDI isn't running, or it has no 'Gnomon out' port. Start loopMIDI; "
             "it needs two ports: 'loopMIDI Port' and 'Gnomon out'.")
FIX_SCRIPT = ("FL isn't answering. In FL: Options > MIDI settings. Input 'loopMIDI Port' enabled, "
              "controller type 'Gnomon Probe', port 10; output 'Gnomon out' on port 10 and no other "
              "output on 10. If all that's right: close FL, quit loopMIDI, restart the "
              "'Windows MIDI Service', start loopMIDI, then FL.")


PROBE = "Gnomon Probe"


def _base(name: str) -> str:
    """rtmidi appends an index to Windows port names: 'loopMIDI Port 1' is 'loopMIDI Port'."""
    return re.sub(r" \d+$", "", name)


def fl_midi_settings() -> dict | None:
    """FL's saved MIDI settings from the registry: {"inputs": {name: {...}}, "outputs": {...}}.
    Uses the newest 'FL Studio NN' key that has MIDI devices. None if not found."""
    try:
        import winreg
    except ImportError:
        return None
    root = r"Software\Image-Line"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, root) as k:
            names = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return None
    versions = sorted((n for n in names if re.fullmatch(r"FL Studio \d+", n)),
                      key=lambda n: int(n.split()[-1]), reverse=True)

    def read(path):
        out = {}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                dev = winreg.EnumKey(k, i)
                with winreg.OpenKey(k, dev) as d:
                    out[dev] = {winreg.EnumValue(d, j)[0]: winreg.EnumValue(d, j)[1]
                                for j in range(winreg.QueryInfoKey(d)[1])}
        return out
    for v in versions:
        try:
            base = rf"{root}\{v}\Devices"
            return {"version": v, "inputs": read(base + r"\MIDI input"), "outputs": read(base + r"\MIDI output")}
        except OSError:
            continue
    return None


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def diagnose(settings: dict | None) -> str | None:
    """The exact FL MIDI setting that stops the script's replies reaching Gnomon, or None."""
    if not settings:
        return None
    probe = next(((n, d) for n, d in settings["inputs"].items() if d.get("ScriptFolder") == PROBE), None)
    if probe is None:
        return ("In FL: Options > MIDI settings > Input: select 'loopMIDI Port', set its controller "
                f"type to '{PROBE}', and enable it.")
    name, d = probe
    if not _int(d.get("Enabled")):
        return f"In FL: Options > MIDI settings > Input: enable '{name}' (it has the {PROBE} script)."
    port = _int(d.get("Port"))
    if port is None or port < 0:
        return f"In FL: Options > MIDI settings > Input: give '{name}' port number 10."
    same = [n for n, o in settings["outputs"].items() if _int(o.get("Port")) == port]
    others = [n for n in same if n.lower() != "gnomon out"]
    if "gnomon out" not in (n.lower() for n in same):
        return f"In FL: Options > MIDI settings > Output: give 'Gnomon out' port number {port}."
    if others:
        listed = ", ".join(f"'{n}'" for n in others)
        verb = "uses" if len(others) == 1 else "use"
        return (f"In FL: Options > MIDI settings > Output: {listed} also {verb} port {port}, so FL sends "
                f"the script's replies there instead of to 'Gnomon out'. Select {listed} and clear "
                f"its port number so it shows ---. Leave 'Gnomon out' on {port}.")
    return None


class FlScriptAdapter(BaseAdapter):
    name = "fl.script"
    capabilities = Capabilities(state=True, hover="cursor_only", locate="none", event_ms=60)

    def __init__(self) -> None:
        super().__init__()
        self._ins: list = []
        self._out = None
        self._partial: dict = {}
        self._pong = threading.Event()
        self._seq = 0
        self._health = Health("down", "not started")
        self.rtt_ms: float | None = None
        self._send_lock = threading.Lock()            # ping, dump and previews come from different threads

    def matches(self, app: AppInfo) -> bool:
        return app.key == "fl"

    def start(self, app: AppInfo) -> Health:
        ins = mido.get_input_names()
        outs = mido.get_output_names()
        settings = fl_midi_settings()
        probe_in = next((n for n, d in (settings or {}).get("inputs", {}).items()
                         if d.get("ScriptFolder") == PROBE), "loopMIDI Port")
        src = next((n for n in ins if _base(n).lower() == "gnomon out"), None)
        dst = next((n for n in outs if _base(n).lower() == probe_in.lower()), None)
        if not src or not dst:
            self._health = Health("down", f"MIDI ports missing (in: {ins}, out: {outs})", FIX_PORTS)
            return self._health
        # FL sends the script's output to the first output with the script's port number. If its
        # same-named output ("loopMIDI Port") has that number too (FL re-links it after restarts,
        # seen 2026-12-01), the replies go there: listen on that port as well. The script ignores
        # its own frames coming back, and our commands on that port aren't probe frames.
        self._ins = [mido.open_input(src, callback=lambda m: self._on_midi(m, "gnomon_out"))]
        back = next((n for n in ins if _base(n).lower() == probe_in.lower()), None)
        if back:
            self._ins.append(mido.open_input(back, callback=lambda m: self._on_midi(m, "probe_port")))
        self._out = mido.open_output(dst)
        self._health = self.ping()
        if not self._health.ok:
            fix = diagnose(settings)
            if fix:
                self._health = Health("down", "FL's MIDI settings send the script's replies elsewhere", fix)
        if self._health.ok:
            self.command(CMD_DUMP)                    # full project + state, so we start complete
        return self._health

    def stop(self) -> None:
        for p in (*self._ins, self._out):
            try:
                if p is not None:
                    p.close()
            except Exception:
                pass
        self._ins, self._out = [], None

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
            with self._send_lock:
                self._out.send(mido.Message("sysex", data=(0x7D, 0x47, cmd) + tuple(a & 0x7F for a in args)))

    def preview(self) -> bool:
        """A short chord on the selected channel, played by the FL script like pressed keys."""
        if self._out is None or not self._health.ok:
            return False
        self.command(CMD_PREVIEW, PREVIEW_VEL, PREVIEW_TENTHS, *PREVIEW_NOTES)
        return True

    def describe(self) -> list[KeySpec]:
        k = KeySpec
        return [
            k("view.visible", "list[str]", "open FL windows: mixer, channel_rack, playlist, piano_roll, browser; "
              "a plugin window only while it's focused"),
            k("view.focused", "list[str]", "the focused FL window(s); a plugin window shows as plugin plus "
              "plugin_generator or plugin_effect. To wait for a plugin to open: plugin.focused == \"FLEX\""),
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
    def _on_midi(self, msg, via: str = "gnomon_out") -> None:
        t = now()
        if msg.type != "sysex" or tuple(msg.data[:3]) != HEAD or len(msg.data) < 7:
            return
        ch, mid, part, parts = msg.data[3:7]
        key = (via, ch, mid)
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
