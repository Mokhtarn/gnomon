"""Send commands into FL Studio through the loopMIDI port and time the replies.

  python fl_cmd.py ports                     list MIDI outputs
  python fl_cmd.py ping [n]                  round-trip delay, n pings (default 50)
  python fl_cmd.py mixer <first> <last>      highlight mixer tracks for 2 s
  python fl_cmd.py rack <l> <t> <r> <b>      highlight a channel-rack rectangle for 2 s
  python fl_cmd.py dump                      ask the probe for a full project + state report

Needs FL running with the Gnomon Probe script attached to the `loopMIDI Port` input,
and fl_bridge.py running (FL's replies come back as SysEx on `Gnomon out`).
Replies arrive on UDP 127.0.0.1:47801, so the listener (47800) can run at the same time.
"""
import json
import socket
import sys
import time

import mido

from common import stats_ms

REPLY_PORT = 47801
HEAD = [0x7D, 0x47]          # mido adds F0 / F7


def open_out():
    # Commands go to the port FL *reads* (its input, "loopMIDI Port"). "Gnomon out" is
    # the probe's own output, read by fl_bridge.py: sending there would never reach FL.
    outs = mido.get_output_names()
    names = [n for n in outs if n.lower().startswith("loopmidi")]
    if not names:
        sys.exit(f"No loopMIDI output. Outputs: {outs}  (create a port in loopMIDI)")
    return mido.open_output(names[0])


def replies(sock, until):
    out = []
    while time.perf_counter() < until:
        try:
            data = sock.recvfrom(65535)[0]
        except socket.timeout:
            continue
        out.append((time.perf_counter(), json.loads(data)))
        if out[-1][1].get("kind") != "pong":
            break
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "ports":
        print("outputs:", mido.get_output_names())
        print("inputs: ", mido.get_input_names())
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", REPLY_PORT))
    sock.settimeout(0.05)
    port = open_out()

    if cmd == "ping":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 50
        rtts, lost = [], 0
        for i in range(n):
            seq = i % 16384
            t = time.perf_counter()
            port.send(mido.Message("sysex", data=HEAD + [0x01, seq // 128, seq % 128]))
            got = None
            while time.perf_counter() - t < 1.0:
                try:
                    rec = json.loads(sock.recvfrom(65535)[0])
                except socket.timeout:
                    continue
                if rec.get("kind") == "pong" and rec.get("seq") == seq:
                    got = time.perf_counter() - t
                    break
            if got is None:
                lost += 1
            else:
                rtts.append(got)
            time.sleep(0.02)
        print(f"ping round trip: {stats_ms(rtts)}   lost: {lost}/{n}")
        return

    if cmd == "mixer":
        data = [0x02, int(sys.argv[2]), int(sys.argv[3]), 20]
    elif cmd == "rack":
        data = [0x03] + [int(a) for a in sys.argv[2:6]] + [20]
    elif cmd == "dump":
        data = [0x04]
    else:
        sys.exit(__doc__)
    t = time.perf_counter()
    port.send(mido.Message("sysex", data=HEAD + data))
    for when, rec in replies(sock, t + 2.0):
        print(f"{(when - t) * 1000:7.1f} ms  {rec}")


if __name__ == "__main__":
    main()
