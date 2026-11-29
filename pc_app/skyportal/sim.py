"""Software bridge + pretend Wii game, for demo mode and tests.

PortalCore mirrors firmware/src/portal.c and SimBridge mirrors
firmware/src/link.c, so the app can be exercised end to end without hardware.
The test suite checks the Python and C implementations against each other.
"""
from __future__ import annotations

import threading
import time

from . import link as L

SLOTS = 16
FIGURE_SIZE = 1024
FIG_NOT_PRESENT, FIG_PRESENT, FIG_REMOVING, FIG_ADDED = 0, 1, 2, 3


class PortalCore:
    def __init__(self) -> None:
        self.data = [bytearray(FIGURE_SIZE) for _ in range(SLOTS)]
        self.loaded = [False] * SLOTS
        self.status = [0] * SLOTS
        self.queues: list[list[int]] = [[] for _ in range(SLOTS)]
        self.active = False
        self.counter = 0
        self.responses: list[tuple[int, bytes]] = []
        self.status_interval_ms = 5
        self.response_delay_ms = 0
        self.now = 0
        self.last_status_ms = 0
        self.status_now = False
        # callbacks
        self.on_write = lambda slot, block, data: None
        self.on_led = lambda side, r, g, b: None
        self.on_active = lambda active: None
        self.on_command = lambda buf: None

    def _q(self, slot: int, st: int) -> None:
        q = self.queues[slot]
        if len(q) < 4:
            q.append(st)
        else:
            q[3] = st

    def _push(self, b: bytes) -> None:
        if len(self.responses) < 16:
            self.responses.append((self.now, bytes(b[:32]).ljust(32, b"\0")))

    def _set_active(self, active: bool) -> None:
        if active == self.active:
            return
        if active:
            for i in range(SLOTS):
                if self.status[i] & 1:
                    self._q(i, FIG_ADDED)
                    self._q(i, FIG_PRESENT)
        else:
            for i in range(SLOTS):
                if self.queues[i]:
                    self.status[i] = self.queues[i][-1]
                    self.queues[i] = []
                self.status[i] &= 1
        self.active = active
        self.on_active(active)

    def handle_command(self, cmd: bytes) -> None:
        if not cmd:
            return
        buf = bytes(cmd[:32]).ljust(32, b"\0")
        self.on_command(bytes(cmd[:32]))
        c = chr(buf[0])
        if c == "A":
            self._push(bytes([0x41, buf[1], 0xFF, 0x77]))
            self._set_active(True)  # like Dolphin/RPCS3: 'A' always activates
        elif c == "C":
            self.on_led(1, buf[1], buf[2], buf[3])
        elif c == "J":
            self._push(b"J")
            self.on_led(buf[1], buf[2], buf[3], buf[4])
        elif c == "L":
            self.on_led(3 if buf[1] == 1 else buf[1], buf[2], buf[3], buf[4])
        elif c == "M":
            self._push(bytes([0x4D, buf[1], 0x00, 0x19]))
        elif c == "Q":
            slot, block = buf[1] & 0x0F, buf[2]
            r = bytearray([0x51, 0x01, block]) + bytes(16)
            if block < 64 and self.status[slot] & 1:
                r[1] = 0x10 | slot
                r[3:19] = self.data[slot][block * 16 : block * 16 + 16]
            self._push(bytes(r))
        elif c == "R":
            self._push(bytes([0x52, 0x02, 0x1B]))
        elif c == "S":
            self.status_now = True
        elif c == "W":
            slot, block = buf[1] & 0x0F, buf[2]
            r = bytearray([0x57, 0x01, block])
            if block < 64 and self.status[slot] & 1:
                r[1] = 0x10 | slot
                self.data[slot][block * 16 : block * 16 + 16] = buf[3:19]
                self.on_write(slot, block, bytes(buf[3:19]))
            self._push(bytes(r))

    def _build_status(self) -> bytes:
        bits = 0
        for i in range(SLOTS - 1, -1, -1):
            if self.queues[i]:
                self.status[i] = self.queues[i].pop(0)
            bits = (bits << 2) | (self.status[i] & 3)
        out = bytearray(32)
        out[0] = 0x53
        out[1:5] = bits.to_bytes(4, "little")
        out[5] = self.counter
        self.counter = (self.counter + 1) & 0xFF
        out[6] = 1 if self.active else 0
        return bytes(out)

    def next_report(self, now_ms: int) -> bytes | None:
        self.now = now_ms
        if self.responses:
            if ((now_ms - self.responses[0][0]) & 0xFFFFFFFF) < self.response_delay_ms:
                return None
            return self.responses.pop(0)[1]
        if self.status_now or ((now_ms - self.last_status_ms) & 0xFFFFFFFF) >= self.status_interval_ms:
            self.status_now = False
            self.last_status_ms = now_ms
            return self._build_status()
        return None

    def load(self, slot: int, data: bytes) -> bool:
        if slot >= SLOTS:
            return False
        self.data[slot][:] = data
        self.queues[slot] = []
        if self.loaded[slot]:
            self.status[slot] = FIG_REMOVING
            self._q(slot, FIG_REMOVING)
            self._q(slot, FIG_NOT_PRESENT)
        else:
            self.status[slot] = FIG_ADDED
        self.loaded[slot] = True
        self._q(slot, FIG_ADDED)
        self._q(slot, FIG_PRESENT)
        return True

    def remove(self, slot: int) -> bool:
        if slot >= SLOTS or not self.loaded[slot]:
            return False
        self.loaded[slot] = False
        self.queues[slot] = []
        self.status[slot] = FIG_REMOVING
        self._q(slot, FIG_REMOVING)
        self._q(slot, FIG_NOT_PRESENT)
        return True


class SimBridge:
    """A serial-port-like object that behaves like the bridge firmware."""

    def __init__(self, with_game: bool = True, platform: int = 0) -> None:
        self.platform = platform
        self.fw = (2, 0) if platform == 1 else (1, 0)
        self.portal = PortalCore()
        self.usb_state = 0
        self.log_cmds = False
        self._out = bytearray()
        self._cv = threading.Condition()
        self._dec = L.FrameDecoder()
        self._closed = False
        self.portal.on_write = self._ev_write
        self.portal.on_led = lambda s, r, g, b: self._send(L.MSG_EV_LED, bytes([s, r, g, b]))
        self.portal.on_active = lambda a: self._send(L.MSG_EV_ACTIVE, bytes([1 if a else 0]))
        self.portal.on_command = self._ev_cmd
        self.lock = threading.RLock()  # guards portal state across threads
        self._send(L.MSG_EV_BOOT, bytes([1, 1, 0]))
        self.game = FakeWiiGame(self) if with_game else None

    # serial-like interface
    def write(self, data: bytes) -> int:
        with self.lock:
            for t, p in self._dec.feed(bytes(data)):
                self._handle(t, p)
        return len(data)

    def read(self, n: int = 1) -> bytes:
        with self._cv:
            if not self._out and not self._closed:
                self._cv.wait(timeout=0.05)
            out = bytes(self._out[:n])
            del self._out[:n]
            return out

    def close(self) -> None:
        self._closed = True
        if self.game:
            self.game.stop()
        with self._cv:
            self._cv.notify_all()

    def _send(self, t: int, p: bytes) -> None:
        with self._cv:
            self._out += L.encode_frame(t, p)
            self._cv.notify_all()

    def _ev_write(self, slot: int, block: int, data: bytes) -> None:
        self._send(L.MSG_EV_WRITE, bytes([slot, block]) + data)

    def _ev_cmd(self, buf: bytes) -> None:
        if self.log_cmds and buf[:1] not in (b"C", b"L"):  # like link.c: light changes aren't logged
            self._send(L.MSG_EV_CMD, buf)

    def set_usb_state(self, state: int) -> None:
        if state != self.usb_state:
            self.usb_state = state
            self._send(L.MSG_EV_USB, bytes([state]))

    def _handle(self, t: int, p: bytes) -> None:
        pc = self.portal
        if t == L.MSG_HELLO:
            mask = sum(1 << i for i in range(SLOTS) if pc.loaded[i])
            iv = pc.status_interval_ms
            self._send(L.MSG_INFO, bytes([1, self.fw[0], self.fw[1], SLOTS, self.usb_state,
                                          1 if pc.active else 0, iv & 0xFF, iv >> 8, mask & 0xFF,
                                          mask >> 8, 1 if self.log_cmds else 0, self.platform]))
        elif t == L.MSG_LOAD:
            if len(p) != 1 + FIGURE_SIZE:
                self._send(L.MSG_ERROR, bytes([t, 1]))
            else:
                self._send(L.MSG_ACK, bytes([t, p[0], 1 if pc.load(p[0], p[1:]) else 0]))
        elif t == L.MSG_REMOVE:
            self._send(L.MSG_ACK, bytes([t, p[0], 1 if pc.remove(p[0]) else 0]))
        elif t == L.MSG_READ:
            s = p[0]
            self._send(L.MSG_FIGURE, bytes([s, 1 if pc.loaded[s] else 0]) + bytes(pc.data[s]))
        elif t == L.MSG_CONFIG:
            pc.status_interval_ms = max(1, p[0] | (p[1] << 8))
            self.log_cmds = bool(p[2])
            self._send(L.MSG_ACK, bytes([t, 0, 1]))
        elif t == L.MSG_CLEAR:
            for i in range(SLOTS):
                pc.remove(i)
            self._send(L.MSG_ACK, bytes([t, 0, 1]))
        elif t == L.MSG_PING:
            self._send(L.MSG_PONG, p)
        else:
            self._send(L.MSG_ERROR, bytes([t, 2]))


class FakeWiiGame:
    """Pretends to be a Skylanders game on a Wii: plugs in, activates the
    portal, reads every figure placed on it and occasionally saves progress."""

    def __init__(self, bridge: SimBridge, save_every_s: float = 6.0) -> None:
        self.bridge = bridge
        self.save_every_s = save_every_s
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="fake-wii", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _cmd(self, cmd: bytes, reply: bool = True) -> bytes | None:
        """Send a command and wait for its (non-status) reply. Status reports
        that arrive meanwhile are kept for the main loop."""
        with self.bridge.lock:
            self.bridge.portal.handle_command(cmd)
        if not reply:
            return None
        for _ in range(50):
            rep = self._poll()
            if rep and rep[0] != 0x53:
                return rep
            if rep:
                self._pending.append(rep)
            time.sleep(0.002)
        return None

    def _poll(self) -> bytes | None:
        with self.bridge.lock:
            return self.bridge.portal.next_report(int(time.monotonic() * 1000))

    def _run(self) -> None:
        self._pending: list[bytes] = []
        time.sleep(0.8)
        self.bridge.set_usb_state(1)  # "plugged into the Wii"
        time.sleep(0.3)
        self._cmd(b"R")
        self._cmd(b"A")
        self._cmd(bytes([0x43, 0x00, 0x30, 0xFF]), reply=False)  # blue glow
        known: dict[int, int] = {}
        last_save = time.monotonic()
        while not self._stop.is_set():
            reports = self._pending
            self._pending = []
            rep = self._poll()
            if rep:
                reports.append(rep)
            for rep in reports:
                if rep[0] != 0x53:
                    continue
                bits = int.from_bytes(rep[1:5], "little")
                for slot in range(SLOTS):
                    st = (bits >> (slot * 2)) & 3
                    if st == FIG_ADDED:
                        self._read_figure(slot)
                        known[slot] = 1
                        self._cmd(bytes([0x4A, 0x01, 0x00, 0xFF, 0x00, 0xF4, 0x01]))  # flash green
                    elif st == FIG_REMOVING:
                        known.pop(slot, None)
                        self._cmd(bytes([0x4A, 0x01, 0xFF, 0x40, 0x00, 0xF4, 0x01]))  # orange
            if known and time.monotonic() - last_save > self.save_every_s:
                last_save = time.monotonic()
                slot = next(iter(known))
                self._save_progress(slot)
            time.sleep(0.01)

    def _save_progress(self, slot: int) -> None:
        """'Save progress' like a game would: decrypt, add some gold and play
        time, stamp 'last placed', re-encrypt and write the changed blocks."""
        from . import figstats

        raw = self._read_figure(slot)
        if len(raw) != FIGURE_SIZE:
            return
        plain = bytearray(figstats.decrypt_figure(raw))
        area = 0x80
        money = int.from_bytes(plain[area + 3:area + 5], "little")
        plain[area + 3:area + 5] = min(65000, money + 25).to_bytes(2, "little")
        played = int.from_bytes(plain[area + 5:area + 9], "little")
        plain[area + 5:area + 9] = (played + 90).to_bytes(4, "little")
        t = time.localtime()
        plain[area + 0x50:area + 0x56] = bytes([t.tm_min, t.tm_hour, t.tm_mday, t.tm_mon]) + t.tm_year.to_bytes(2, "little")
        enc = figstats.encrypt_figure(bytes(plain))
        for block in (area // 16, (area + 0x50) // 16):
            self._cmd(bytes([0x57, 0x10 | slot, block]) + enc[block * 16:block * 16 + 16])

    def _read_figure(self, slot: int) -> bytes:
        out = bytearray()
        for block in range(64):
            rep = self._cmd(bytes([0x51, 0x10 | slot, block]))
            if not rep or rep[1] != 0x10 | slot:
                break
            out += rep[3:19]
        return bytes(out)


class SimWiiServer:
    """A pretend Wii running the SkyPortal IOS module: TCP link server plus the
    UDP discovery responder, backed by SimBridge. Used by tests and demos."""

    def __init__(self, tcp_port: int = 0, udp_port: int = 0, with_game: bool = False,
                 response_delay_ms: int = 22) -> None:
        import socket

        self.bridge = SimBridge(with_game=with_game, platform=1)
        self.bridge.portal.response_delay_ms = response_delay_ms
        self._tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._tcp.bind(("127.0.0.1", tcp_port))
        self._tcp.listen(1)
        self.tcp_port = self._tcp.getsockname()[1]
        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.bind(("127.0.0.1", udp_port))
        self.udp_port = self._udp.getsockname()[1]
        self._stop = threading.Event()
        self.client = None
        self.frozen = False  # simulate a Wi-Fi stall: connection open, nothing gets through
        for fn in (self._serve_tcp, self._serve_udp):
            threading.Thread(target=fn, daemon=True).start()

    def _serve_udp(self) -> None:
        self._udp.settimeout(0.2)
        while not self._stop.is_set():
            try:
                data, src = self._udp.recvfrom(64)
            except OSError:
                continue
            if data.startswith(b"SKYPORTAL?"):
                reply = b"SKYPORTAL!" + bytes([1, 2, 0, 1, 127, 0, 0, 1,
                                                self.tcp_port >> 8, self.tcp_port & 255])
                self._udp.sendto(reply, src)

    def _serve_tcp(self) -> None:
        self._tcp.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self._tcp.accept()
            except OSError:
                continue
            self.client = conn
            conn.settimeout(0.05)
            self.bridge._send(L.MSG_EV_LOG, b"net: SkyPortal app connected")
            while not self._stop.is_set():
                if self.frozen:
                    time.sleep(0.05)
                    continue
                out = self.bridge.read(4096)
                try:
                    if out:
                        conn.sendall(out)
                    data = conn.recv(4096)
                    if not data:
                        break
                    self.bridge.write(data)
                except TimeoutError:
                    continue
                except OSError:
                    break
            conn.close()
            self.client = None

    def drop_client(self) -> None:
        """Simulate the Wii reloading IOS (e.g. a game starting)."""
        if self.client:
            try:
                self.client.shutdown(2)
            except OSError:
                pass

    def close(self) -> None:
        self._stop.set()
        self.drop_client()
        self._tcp.close()
        self._udp.close()
        self.bridge.close()
