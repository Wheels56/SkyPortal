"""Talk to the SkyPortal Wii module directly (no app) and time every reply.

Run while a Skylanders game is running on cIOS 247, with the SkyPortal app closed:

    python tools/wii_probe.py [wii-ip]

It finds the Wii (or uses the given address), then sends HELLO, CONFIG, PINGs of several sizes,
READ, and a LOAD of a blank figure into slot 16 (the last slot, which no game uses), then takes it
off again. Every frame from the Wii is printed with the time it arrived, so a missing or late reply
shows exactly which request and which direction is failing.
"""
from __future__ import annotations

import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skyportal import figures as F  # noqa: E402
from skyportal import link as L  # noqa: E402

NAMES = {v: k for k, v in vars(L).items() if k.startswith("MSG_") and isinstance(v, int)}


def main() -> int:
    host = sys.argv[1] if len(sys.argv) > 1 else None
    if not host:
        found = L.discover_wii(timeout=3.0)
        if not found:
            print("No Wii answered the network search. Is the game running on cIOS 247?")
            return 1
        host = found[0].ip
    print(f"connecting to {host}:{L.WII_TCP_PORT}")
    t0 = time.monotonic()
    s = socket.create_connection((host, L.WII_TCP_PORT), timeout=3)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    s.settimeout(0.05)
    dec = L.FrameDecoder()

    def stamp() -> str:
        return f"{time.monotonic() - t0:7.3f}s"

    def pump(seconds: float, want: int | None = None) -> bool:
        end = time.monotonic() + seconds
        got = False
        while time.monotonic() < end:
            try:
                data = s.recv(4096)
            except socket.timeout:
                continue
            if not data:
                print(stamp(), "connection closed by the Wii")
                return got
            for t, p in dec.feed(data):
                name = NAMES.get(t, hex(t))
                if t == L.MSG_EV_LOG:
                    print(stamp(), "  log:", p.decode("utf-8", "replace"))
                else:
                    print(stamp(), f"  <- {name} ({len(p)} bytes) {p[:12].hex(' ')}")
                if want is not None and t == want:
                    got = True
                    end = min(end, time.monotonic() + 0.2)
        return got

    def request(label: str, msg: int, payload: bytes, want: int, wait: float = 6.0) -> None:
        frame = L.encode_frame(msg, payload)
        sent = time.monotonic()
        for i in range(0, len(frame), 256):
            s.sendall(frame[i:i + 256])
        print(stamp(), f"-> {label} ({len(frame)} bytes)")
        ok = pump(wait, want)
        print(stamp(), f"   {label}: {'REPLY in %.0f ms' % ((time.monotonic() - sent) * 1000) if ok else 'NO REPLY'}")

    pump(1.5)  # the module's log history arrives first
    request("HELLO", L.MSG_HELLO, b"", L.MSG_INFO)
    request("CONFIG", L.MSG_CONFIG, bytes([10, 0, 0]), L.MSG_ACK)
    for n in (4, 64, 200):
        request(f"PING {n}", L.MSG_PING, bytes(range(n)), L.MSG_PONG)
    request("READ slot 1", L.MSG_READ, bytes([0]), L.MSG_FIGURE)
    blank = F.create_figure(16, 0)  # a blank Spyro, into the last slot (index 15)
    request("LOAD slot 16", L.MSG_LOAD, bytes([15]) + blank, L.MSG_ACK, wait=10)
    request("REMOVE slot 16", L.MSG_REMOVE, bytes([15]), L.MSG_ACK)
    print(stamp(), "listening 5 s for anything else…")
    pump(5)
    s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
