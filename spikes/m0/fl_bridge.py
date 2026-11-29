"""Bridge: FL Studio probe SysEx (MIDI) -> UDP lines for listener.py / fl_cmd.py.

FL 2025 blocks sockets and files inside controller scripts, so the probe sends
its JSON lines as SysEx on a second loopMIDI port. This reads that port,
reassembles multi-part messages and forwards each line to
127.0.0.1:47800 (state) or :47801 (command replies).

  python fl_bridge.py [port-name-prefix]     default: the first input whose name
                                             starts with "gnomon out", else the
                                             second loopMIDI input
"""
import json
import socket
import sys
import time

import mido

PORTS = {0: 47800, 1: 47801}
HEAD = (0x7D, 0x47, 0x7F)          # mido strips F0/F7


def pick_input(prefix=None):
    names = mido.get_input_names()
    if prefix:
        hits = [n for n in names if n.lower().startswith(prefix.lower())]
    else:
        hits = [n for n in names if n.lower().startswith("gnomon out")]
        if not hits:
            loops = [n for n in names if n.lower().startswith("loopmidi") or "gnomon" in n.lower()]
            hits = loops[1:] if len(loops) > 1 else []
    if not hits:
        sys.exit(f"No probe output port found. MIDI inputs: {names}")
    return hits[0]


def main():
    name = pick_input(sys.argv[1] if len(sys.argv) > 1 else None)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    partial = {}                      # (channel, msg id) -> {part: bytes}
    count = {"msgs": 0, "parts": 0, "bad": 0}
    t0 = time.time()
    print(f"bridge: reading {name!r} -> UDP 47800/47801. Ctrl+C to stop.", flush=True)
    with mido.open_input(name) as port:
        try:
            for msg in port:
                if msg.type != "sysex" or tuple(msg.data[:3]) != HEAD or len(msg.data) < 7:
                    continue
                ch, mid, part, parts = msg.data[3:7]
                payload = bytes(msg.data[7:])
                count["parts"] += 1
                key = (ch, mid)
                if part == 0:
                    partial[key] = {}
                if key not in partial:
                    count["bad"] += 1
                    continue
                partial[key][part] = payload
                if len(partial[key]) == parts:
                    got = partial.pop(key)            # pop once: popping inside the generator broke multi-part lines
                    line = b"".join(got[i] for i in range(parts))
                    try:
                        json.loads(line)
                    except ValueError:
                        count["bad"] += 1
                    sock.sendto(line, ("127.0.0.1", PORTS.get(ch, 47800)))
                    count["msgs"] += 1
                    if count["msgs"] % 200 == 0:
                        rate = count["msgs"] / (time.time() - t0)
                        print(f"bridge: {count} ({rate:.0f} msg/s)", flush=True)
        except KeyboardInterrupt:
            pass
    print(f"bridge stopped: {count}")


if __name__ == "__main__":
    main()
