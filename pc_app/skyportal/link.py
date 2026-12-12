"""Serial link to the bridge (see firmware/src/link.h for the wire format)."""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable

FIGURE_SIZE = 1024
BAUD = 115200

MSG_HELLO, MSG_LOAD, MSG_REMOVE, MSG_READ, MSG_CONFIG, MSG_CLEAR, MSG_PING = range(1, 8)
MSG_INFO, MSG_ACK, MSG_FIGURE, MSG_PONG = 0x81, 0x82, 0x84, 0x87
MSG_EV_WRITE, MSG_EV_LED, MSG_EV_USB, MSG_EV_ACTIVE, MSG_EV_CMD, MSG_EV_BOOT, MSG_EV_LOG = range(0x90, 0x97)
MSG_ERROR = 0xEE

USB_STATES = {0: "not connected", 1: "connected", 2: "suspended"}


def crc8(data: bytes, crc: int = 0) -> int:
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def encode_frame(msg_type: int, payload: bytes = b"") -> bytes:
    body = bytes([msg_type, len(payload) & 0xFF, len(payload) >> 8]) + bytes(payload)
    return b"\xA5\x5A" + body + bytes([crc8(body)])


class FrameDecoder:
    """Incremental decoder; feed() returns a list of (type, payload)."""

    MAX_PAYLOAD = 1100

    def __init__(self) -> None:
        self._buf = bytearray()
        self.bad_frames = 0

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        self._buf += data
        out = []
        while True:
            i = self._buf.find(b"\xA5\x5A")
            if i < 0:
                # keep a trailing A5 in case the 5A is still on its way
                del self._buf[: max(0, len(self._buf) - 1)]
                return out
            if i:
                del self._buf[:i]
            if len(self._buf) < 5:
                return out
            length = self._buf[3] | (self._buf[4] << 8)
            if length > self.MAX_PAYLOAD:
                self.bad_frames += 1
                del self._buf[:2]
                continue
            total = 5 + length + 1
            if len(self._buf) < total:
                return out
            body = bytes(self._buf[2 : 5 + length])
            if crc8(body) == self._buf[5 + length]:
                out.append((body[0], body[3:]))
                del self._buf[:total]
            else:
                self.bad_frames += 1
                del self._buf[:2]


@dataclass
class BridgeInfo:
    proto: int
    fw_version: str
    slots: int
    usb_state: int
    active: bool
    status_interval_ms: int
    loaded_mask: int
    log_cmds: bool
    platform: int = 0  # 0 = Pico over serial, 1 = Wii IOS module over Wi-Fi

    @property
    def is_wii(self) -> bool:
        return self.platform == 1


class BridgeError(Exception):
    pass


class TcpTransport:
    """Serial-port-like wrapper around a TCP socket (used for the Wii over Wi-Fi).
    Unlike pyserial's socket:// backend it never discards data on open."""

    def __init__(self, sock) -> None:
        self._sock = sock

    @classmethod
    def connect(cls, url: str, timeout: float = 1.5) -> "TcpTransport":  # a LAN answers in ms
        import socket

        host, _, port = url[len("socket://"):].rpartition(":")
        sock = socket.create_connection((host, int(port)), timeout=timeout)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        # TCP keep-alive: probe after 5 s of silence, every 1 s.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, "SIO_KEEPALIVE_VALS"):
            try:
                sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 5000, 1000))
            except OSError:
                pass
        sock.settimeout(0.05)
        return cls(sock)

    def read(self, n: int = 1) -> bytes:
        import socket

        try:
            data = self._sock.recv(n)
        except socket.timeout:
            return b""
        if not data:
            raise ConnectionError("the Wii closed the connection")
        return data

    SEGMENT = 256  # small pieces: the Wii's Wi-Fi loses large packets far more often

    def write(self, data: bytes) -> int:
        for i in range(0, len(data), self.SEGMENT):
            self._sock.sendall(data[i : i + self.SEGMENT])
        return len(data)

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


class Bridge:
    """Talks to the bridge. Events are delivered to on_event(type, payload)
    from the reader thread; requests are synchronous and thread-safe."""

    def __init__(self, port, on_event: Callable[[int, bytes], None] | None = None):
        # port: a pyserial URL/port name ("COM5", "socket://host:1234") or an
        # already-open serial-like object (used by demo mode and tests).
        self._port_spec = port
        self._ser = None
        self._on_event = on_event or (lambda t, p: None)
        self._replies: queue.Queue[tuple[int, bytes]] = queue.Queue()
        self._req_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.decoder = FrameDecoder()
        self.error: Exception | None = None

    # -- lifecycle --
    def open(self) -> None:
        if isinstance(self._port_spec, str) and self._port_spec.startswith("socket://"):
            self._ser = TcpTransport.connect(self._port_spec)
        elif isinstance(self._port_spec, str):
            import serial  # pyserial

            self._ser = serial.serial_for_url(self._port_spec, baudrate=BAUD, timeout=0.05)
            # Drop stale bytes on a serial port. Never on a network link: the
            # Wii sends its log history the moment we connect.
            if "://" not in self._port_spec:
                try:
                    self._ser.reset_input_buffer()
                except Exception:
                    pass
        else:
            self._ser = self._port_spec
        self._stop.clear()
        self._thread = threading.Thread(target=self._reader, name="bridge-reader", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None

    @property
    def is_open(self) -> bool:
        return self._ser is not None and self.error is None

    def _reader(self) -> None:
        while not self._stop.is_set():
            try:
                data = self._ser.read(4096)
            except Exception as e:  # unplugged
                self.error = e
                self._on_event(-1, str(e).encode())
                return
            if not data:
                continue
            for t, p in self.decoder.feed(data):
                if t >= 0x90 and t != MSG_ERROR:
                    try:
                        self._on_event(t, p)
                    except Exception:
                        pass
                else:
                    self._replies.put((t, p))

    # -- requests --
    def _request(self, msg_type: int, payload: bytes, expect: int, timeout: float = 1.5,
                 retries: int = 2, match=None) -> bytes:
        """Send a request and wait for its reply. `match(payload)` must accept the
        reply, so a late answer to an earlier request is never mistaken for this one."""
        if isinstance(self._ser, TcpTransport):
            # TCP already re-sends lost data; sending the request again would only
            # queue a duplicate (a second LOAD re-places the figure). Wait instead.
            timeout, retries = timeout * (retries + 1), 0
        with self._req_lock:
            for attempt in range(retries + 1):
                while not self._replies.empty():
                    self._replies.get_nowait()
                ser = self._ser
                if ser is None or self.error is not None or self._stop.is_set():
                    raise BridgeError("not connected")
                try:
                    ser.write(encode_frame(msg_type, payload))
                except Exception as e:
                    raise BridgeError(f"connection lost: {e}") from e
                deadline = time.monotonic() + timeout
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    if self.error is not None or self._stop.is_set():
                        raise BridgeError("connection lost")
                    try:
                        t, p = self._replies.get(timeout=min(remaining, 0.1))
                    except queue.Empty:
                        continue
                    if t == MSG_ERROR and p and p[0] == msg_type:
                        raise BridgeError(f"bridge rejected request 0x{msg_type:02X} (code {p[1]})")
                    if t != expect:
                        continue
                    if expect == MSG_ACK and not (p and p[0] == msg_type):
                        continue
                    if match is not None and not match(p):
                        continue  # stale reply to an earlier request
                    return p
            raise BridgeError("no reply from bridge (check wiring / port)")

    def hello(self, timeout: float = 1.0, retries: int = 2) -> BridgeInfo:
        p = self._request(MSG_HELLO, b"", MSG_INFO, timeout=timeout, retries=retries)
        return BridgeInfo(
            proto=p[0], fw_version=f"{p[1]}.{p[2]}", slots=p[3], usb_state=p[4],
            active=bool(p[5]), status_interval_ms=p[6] | (p[7] << 8),
            loaded_mask=p[8] | (p[9] << 8), log_cmds=bool(p[10]) if len(p) > 10 else False,
            platform=p[11] if len(p) > 11 else 0)

    def load(self, slot: int, data: bytes) -> bool:
        if len(data) != FIGURE_SIZE:
            raise ValueError("figure must be 1024 bytes")
        p = self._request(MSG_LOAD, bytes([slot]) + bytes(data), MSG_ACK, timeout=3.0,
                          match=lambda r: len(r) > 2 and r[1] == slot)
        return bool(p[2])

    def remove(self, slot: int) -> bool:
        return bool(self._request(MSG_REMOVE, bytes([slot]), MSG_ACK,
                                  match=lambda r: len(r) > 2 and r[1] == slot)[2])

    def read(self, slot: int) -> tuple[bool, bytes]:
        p = self._request(MSG_READ, bytes([slot]), MSG_FIGURE, timeout=3.0,
                          match=lambda r: len(r) >= 2 + FIGURE_SIZE and r[0] == slot)
        return bool(p[1]), bytes(p[2 : 2 + FIGURE_SIZE])

    def configure(self, status_interval_ms: int, log_cmds: bool) -> None:
        iv = max(1, min(1000, int(status_interval_ms)))
        self._request(MSG_CONFIG, bytes([iv & 0xFF, iv >> 8, 1 if log_cmds else 0]), MSG_ACK)

    def clear(self) -> None:
        self._request(MSG_CLEAR, b"", MSG_ACK)

    def ping(self, data: bytes | None = None, timeout: float = 1.5, retries: int = 2) -> bytes:
        self._ping_seq = (getattr(self, "_ping_seq", 0) + 1) & 0xFFFFFFFF
        data = data if data is not None else b"ping" + self._ping_seq.to_bytes(4, "big")
        return self._request(MSG_PING, data, MSG_PONG, timeout=timeout, retries=retries,
                             match=lambda r: r == data)

    @property
    def url(self):
        return self._port_spec


def list_serial_ports() -> list[tuple[str, str]]:
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    ports = []
    for p in sorted(list_ports.comports(), key=lambda p: p.device):
        ports.append((p.device, p.description or p.device))
    return ports


def find_bridge(ports: list[str] | None = None) -> str | None:
    """Probe serial ports for a bridge; returns the port name or None."""
    for dev in ports if ports is not None else [d for d, _ in list_serial_ports()]:
        b = Bridge(dev)
        try:
            b.open()
            b.hello(timeout=0.6, retries=1)
            return dev
        except Exception:
            pass
        finally:
            b.close()
    return None


# --- Wi-Fi (Wii IOS module) -------------------------------------------------

WII_TCP_PORT = 30777
WII_UDP_PORT = 30778


@dataclass
class WiiFound:
    ip: str
    port: int
    version: str

    @property
    def url(self) -> str:
        return f"socket://{self.ip}:{self.port}"


def _broadcast_addresses() -> list[str]:
    import socket

    addrs = {"255.255.255.255"}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                addrs.add(".".join(ip.split(".")[:3] + ["255"]))  # assume a /24 home network
    except OSError:
        pass
    return sorted(addrs)


def discover_wii(timeout: float = 1.2, port: int = WII_UDP_PORT,
                 targets: list[str] | None = None, also: tuple[str, ...] = ()) -> list[WiiFound]:
    """Broadcast 'SKYPORTAL?' and collect replies from Wii consoles running the module. `also`:
    addresses asked directly as well (the Wii's last address: on a real network the Wii answered
    a direct search while broadcasts went unanswered)."""
    import socket

    found: dict[str, WiiFound] = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind(("", 0))
        for addr in list(targets or _broadcast_addresses()) + list(also):
            try:
                s.sendto(b"SKYPORTAL?", (addr, port))
            except OSError:
                pass
        deadline = time.monotonic() + timeout
        while (remaining := deadline - time.monotonic()) > 0:
            s.settimeout(remaining)
            try:
                data, (src, _p) = s.recvfrom(64)
            except (socket.timeout, OSError):
                break
            if data.startswith(b"SKYPORTAL!") and len(data) >= 20:
                tcp_port = (data[18] << 8) | data[19]
                found[src] = WiiFound(src, tcp_port, f"{data[11]}.{data[12]}")
    finally:
        s.close()
    return list(found.values())
