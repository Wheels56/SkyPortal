"""Test-suite: python -m unittest discover -s tests (run from pc_app/).

The C tests load firmware/host/portal_host.dll (the firmware's own portal.c +
link.c compiled for the PC by firmware/host/build_host.sh) and are skipped if
it has not been built.
"""
import ctypes
import os
import random
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="skyportal-test-")

from skyportal import figures as F  # noqa: E402
from skyportal import link as L  # noqa: E402
from skyportal.sim import FakeWiiGame, PortalCore, SimBridge  # noqa: E402

DLL_PATH = HERE.parents[1] / "firmware" / "host" / "portal_host.dll"


class PortalConfig(ctypes.Structure):
    _fields_ = [("status_interval_ms", ctypes.c_uint16), ("response_delay_ms", ctypes.c_uint16)]


def load_dll():
    if not DLL_PATH.exists():
        return None
    dll = ctypes.CDLL(str(DLL_PATH))
    dll.portal_next_report.restype = ctypes.c_bool
    dll.portal_next_report.argtypes = [ctypes.c_char_p, ctypes.c_uint32]
    dll.portal_handle_command.argtypes = [ctypes.c_char_p, ctypes.c_uint16]
    dll.shim_rx.argtypes = [ctypes.c_char_p, ctypes.c_uint]
    dll.shim_tx_take.argtypes = [ctypes.c_char_p, ctypes.c_uint]
    dll.shim_tx_take.restype = ctypes.c_uint
    dll.portal_status_bits.restype = ctypes.c_uint32
    dll.portal_set_config.argtypes = [ctypes.POINTER(PortalConfig)]
    return dll


DLL = load_dll()


class CPortal:
    """Thin wrapper over the firmware C core."""

    def __init__(self):
        DLL.portal_init()
        DLL.link_init()
        self.take()

    def cmd(self, b: bytes):
        DLL.portal_handle_command(bytes(b), len(b))

    def report(self, now):
        buf = ctypes.create_string_buffer(32)
        return buf.raw if DLL.portal_next_report(buf, now) else None

    def rx(self, data: bytes):
        DLL.shim_rx(data, len(data))

    def take(self) -> bytes:
        buf = ctypes.create_string_buffer(65536)
        n = DLL.shim_tx_take(buf, 65536)
        return buf.raw[:n]


class CSerial:
    """Serial-like object backed by the firmware C core (for link.Bridge)."""

    def __init__(self, portal: CPortal):
        self.p = portal
        self.lock = threading.Lock()

    def write(self, data):
        with self.lock:
            self.p.rx(bytes(data))
        return len(data)

    def read(self, n=1):
        with self.lock:
            out = self.p.take()
        if not out:
            time.sleep(0.005)
        return out

    def close(self):
        pass


def fig(fid=1, var=0, uid=b"\x11\x22\x33\x44"):
    return F.create_figure(fid, var, uid)


class FigureTests(unittest.TestCase):
    def test_sector0_key_is_the_known_skylanders_key(self):
        self.assertEqual(F.key_a(0, b"\0\0\0\0"), 0x4B0B20107CCB)

    def test_create_figure(self):
        d = fig(404, 0x1234)
        self.assertEqual(len(d), 1024)
        self.assertEqual(F.read_ids(d), (404, 0x1234))
        self.assertEqual(d[4], 0x11 ^ 0x22 ^ 0x33 ^ 0x44)
        self.assertTrue(F.header_checksum_ok(d))
        self.assertEqual(d[48:54], bytes.fromhex("4B0B20107CCB"))
        self.assertEqual(d[0x36:0x3A], bytes.fromhex("0F0F0F69"))
        self.assertEqual(d[0x76:0x7A], bytes.fromhex("7F0F0869"))
        # every sector trailer gets a key
        for s in range(1, 16):
            self.assertNotEqual(d[s * 64 + 48 : s * 64 + 54], bytes(6))

    def test_identify(self):
        self.assertEqual(F.identify(fig(0, 0)).name, "Whirlwind")
        self.assertTrue(F.identify(fig(0, 0x7777)).name.startswith("Whirlwind (variant"))
        self.assertGreater(len(F.all_figures()), 500)

    def test_variants_as_core_of_light_reads_them(self):
        # each listed variant is its own figure, with its version badge
        s2 = F.identify(fig(4, 0x1801))
        self.assertEqual((s2.name, s2.badge, s2.exact), ("Bash (Series 2)", "Series 2", True))
        leg = F.identify(fig(100, 0x1403))
        self.assertEqual((leg.name, leg.element), ("Legendary Jet-Vac", "Air"), "a variant takes its character's element")
        # an unlisted variant stands in as the plainest version of its character (masked low nibbles)
        odd = F.identify(fig(100, 0x2222))
        self.assertFalse(odd.exact)
        self.assertTrue(odd.name.startswith("Jet-Vac (variant 2222"))
        self.assertEqual(odd.variant, 0x2222, "the toy keeps its own variant")
        # Imaginators figures and kinds of figure for the two portals
        self.assertTrue(any(f.game == "Imaginators" for f in F.all_figures()))
        self.assertTrue(F.identify(fig(215, 0x3005)).gear)
        self.assertFalse(F.identify(fig(4, 0)).gear)

    def test_trap_villain(self):
        from skyportal import figstats as S
        plain = bytearray(F.create_figure(215, 0x3005))
        area = bytearray(336)
        area[1], area[9], area[16] = 1, 1, 4  # one villain held, sequence 1, Chef Pepper Jack
        area[10:12] = F.crc16_ccitt(bytes(area[64:336])).to_bytes(2, "little")
        area[12:14] = F.crc16_ccitt(bytes(area[16:64])).to_bytes(2, "little")
        head = bytearray(area[:16])
        head[14:16] = b"\x05\x00"
        area[14:16] = F.crc16_ccitt(bytes(head)).to_bytes(2, "little")
        for k, b in enumerate(F._trap_area_blocks(0)):
            plain[b * 16:b * 16 + 16] = area[k * 16:k * 16 + 16]
        trap = S.encrypt_figure(bytes(plain))
        info = F.identify(trap)
        self.assertEqual(info.villain, "Chef Pepper Jack")
        self.assertEqual(F.trap_villain(F.create_figure(215, 0x3005)), "", "an empty trap")

    def test_file_roundtrip_keeps_trailing_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.sky"
            p.write_bytes(fig() + b"EXTRA")
            d = bytearray(F.load_figure_file(p))
            d[200] = 0xAB
            F.save_figure_file(p, d)
            raw = p.read_bytes()
            self.assertEqual(raw[200], 0xAB)
            self.assertTrue(raw.endswith(b"EXTRA"))
            (Path(td) / "short.bin").write_bytes(b"123")
            with self.assertRaises(ValueError):
                F.load_figure_file(Path(td) / "short.bin")


class FrameTests(unittest.TestCase):
    def test_roundtrip_with_noise_and_split(self):
        frames = [(0x02, bytes(range(256)) * 4 + b"\x05"), (0x90, b"\xA5\x5A\xA5"), (0x01, b"")]
        stream = b"\x00garbage\xA5" + b"".join(L.encode_frame(t, p) for t, p in frames)
        corrupt = bytearray(L.encode_frame(0x03, b"\x01"))
        corrupt[-1] ^= 0xFF
        stream += bytes(corrupt) + L.encode_frame(0x07, b"ok")
        dec = L.FrameDecoder()
        got = []
        for i in range(0, len(stream), 7):
            got += dec.feed(stream[i : i + 7])
        self.assertEqual(got, frames + [(0x07, b"ok")])
        self.assertEqual(dec.bad_frames, 1)


def drive_script(seed):
    """A random sequence of PC operations, game commands and report polls."""
    rnd = random.Random(seed)
    ops, now = [], 0
    figs = [fig(rnd.randrange(3000), rnd.randrange(0x5000), bytes(rnd.randrange(256) for _ in range(4)))
            for _ in range(6)]
    for _ in range(400):
        r = rnd.random()
        now += rnd.randrange(0, 7)
        if r < 0.08:
            ops.append(("load", rnd.randrange(16), figs[rnd.randrange(6)]))
        elif r < 0.13:
            ops.append(("remove", rnd.randrange(16)))
        elif r < 0.55:
            c = rnd.choice("AACJLMQQQQRSVWWX")
            b = bytearray(rnd.randrange(256) for _ in range(32))
            b[0] = ord(c)
            if c == "Q" or c == "W":
                b[1] = 0x10 | rnd.randrange(16)
                b[2] = rnd.randrange(70)
            if c == "A":
                b[1] = rnd.choice([0, 1, 1])
            n = {"A": 2, "C": 4, "J": 7, "L": 5, "M": 2, "Q": 3, "R": 2, "S": 1, "V": 4, "W": 19}.get(c, 32)
            ops.append(("cmd", bytes(b[:n])))
        else:
            ops.append(("poll", now))
    return ops


@unittest.skipIf(DLL is None, "firmware host DLL not built (firmware/host/build_host.sh)")
class FirmwareCoreTests(unittest.TestCase):
    def test_python_sim_matches_firmware_byte_for_byte(self):
        for seed in range(30):
            c, py = CPortal(), PortalCore()
            delay = (0, 22, 7)[seed % 3]  # Pico uses 0 ms, the Wii module 22 ms
            DLL.portal_set_config(ctypes.byref(PortalConfig(5, delay)))
            py.response_delay_ms = delay
            for op in drive_script(seed):
                if op[0] == "load":
                    c.rx(L.encode_frame(L.MSG_LOAD, bytes([op[1]]) + op[2]))
                    py.load(op[1], op[2])
                elif op[0] == "remove":
                    c.rx(L.encode_frame(L.MSG_REMOVE, bytes([op[1]])))
                    py.remove(op[1])
                elif op[0] == "cmd":
                    c.cmd(op[1])
                    py.handle_command(op[1])
                else:
                    a, b = c.report(op[1]), py.next_report(op[1])
                    self.assertEqual(a, b, f"seed {seed}: report mismatch")
            self.assertEqual(DLL.portal_status_bits(),
                             sum((py.status[i] & 3) << (2 * i) for i in range(16)))

    def test_game_session(self):
        c = CPortal()
        d = fig(5, 0x1801)
        c.rx(L.encode_frame(L.MSG_LOAD, b"\x02" + d))
        evs = L.FrameDecoder().feed(c.take())
        self.assertIn((L.MSG_ACK, bytes([L.MSG_LOAD, 2, 1])), evs)

        c.cmd(b"R")
        self.assertEqual(c.report(0)[:3], b"R\x02\x1b")
        c.cmd(b"A\x01")
        self.assertEqual(c.report(1)[:4], b"A\x01\xff\x77")
        st = c.report(10)
        self.assertEqual(st[0], ord("S"))
        self.assertEqual((int.from_bytes(st[1:5], "little") >> 4) & 3, 3)  # slot 2: ADDED
        self.assertEqual(st[6], 1)
        st = c.report(20)
        self.assertEqual((int.from_bytes(st[1:5], "little") >> 4) & 3, 1)  # then PRESENT
        self.assertIsNone(c.report(21))  # rate limited

        data = b""
        for blk in range(64):
            c.cmd(bytes([ord("Q"), 0x12, blk]))
            r = c.report(30)
            self.assertEqual(r[:3], bytes([ord("Q"), 0x12, blk]))
            data += r[3:19]
        self.assertEqual(data, d)

        c.cmd(bytes([ord("Q"), 0x13, 0]))  # empty slot
        self.assertEqual(c.report(31)[:2], b"Q\x01")

        c.take()
        c.cmd(bytes([ord("W"), 0x12, 9]) + b"\xEE" * 16)
        self.assertEqual(c.report(32)[:3], b"W\x12\x09")
        evs = L.FrameDecoder().feed(c.take())
        self.assertIn((L.MSG_EV_WRITE, b"\x02\x09" + b"\xEE" * 16), evs)
        c.rx(L.encode_frame(L.MSG_READ, b"\x02"))
        (t, p), = [e for e in L.FrameDecoder().feed(c.take()) if e[0] == L.MSG_FIGURE]
        self.assertEqual(p[2 + 144 : 2 + 160], b"\xEE" * 16)

        c.cmd(bytes([ord("J"), 0x02, 1, 2, 3, 0xF4, 0x01]))
        self.assertEqual(c.report(33)[:1], b"J")
        self.assertIn((L.MSG_EV_LED, b"\x02\x01\x02\x03"), L.FrameDecoder().feed(c.take()))

        c.rx(L.encode_frame(L.MSG_REMOVE, b"\x02"))
        c.cmd(bytes([ord("Q"), 0x12, 0]))
        self.assertEqual(c.report(40)[:2], b"Q\x01")  # unreadable once lifted
        st = c.report(50)
        self.assertEqual((int.from_bytes(st[1:5], "little") >> 4) & 3, 2)  # REMOVING
        st = c.report(60)
        self.assertEqual((int.from_bytes(st[1:5], "little") >> 4) & 3, 0)

    def test_bridge_client_against_firmware(self):
        b = L.Bridge(CSerial(CPortal()))
        b.open()
        try:
            info = b.hello()
            self.assertEqual((info.proto, info.fw_version, info.slots), (1, "1.0", 16))
            self.assertTrue(b.load(3, fig(7)))
            self.assertEqual(b.hello().loaded_mask, 1 << 3)
            loaded, data = b.read(3)
            self.assertTrue(loaded)
            self.assertEqual(data, fig(7))
            b.configure(9, True)
            self.assertEqual(b.hello().status_interval_ms, 9)
            self.assertTrue(b.remove(3))
            self.assertFalse(b.remove(3))
            self.assertEqual(b.ping(b"abc"), b"abc")
            with self.assertRaises(L.BridgeError):
                b._request(L.MSG_LOAD, b"\x00short", L.MSG_ACK, timeout=0.3, retries=0)
            b.clear()
        finally:
            b.close()


class SimulatedSessionTests(unittest.TestCase):
    def test_fake_game_reads_and_saves_figure(self):
        sim = SimBridge(with_game=False)
        events = []
        b = L.Bridge(sim, on_event=lambda t, p: events.append((t, p)))
        b.open()
        sim.game = FakeWiiGame(sim, save_every_s=0.3)
        try:
            self.assertTrue(b.load(0, fig(4)))
            deadline = time.time() + 5
            while time.time() < deadline and not any(t == L.MSG_EV_WRITE for t, _ in events):
                time.sleep(0.05)
            kinds = {t for t, _ in events}
            self.assertIn(L.MSG_EV_USB, kinds)
            self.assertIn(L.MSG_EV_ACTIVE, kinds)
            self.assertIn(L.MSG_EV_WRITE, kinds)
            self.assertIn(L.MSG_EV_LED, kinds)
        finally:
            b.close()
            sim.close()


HID4_TEST = HERE.parents[1] / "wifi_portal" / "tests" / "hid4_test.c"


class WiiModuleHostTest(unittest.TestCase):
    """Compiles the Wii IOS module's HID v4 layer for the PC and runs its checks."""

    def test_hid4_layer(self):
        try:
            import ziglang  # noqa: F401
        except ImportError:
            self.skipTest("python -m pip install ziglang to build the C host test")
        import subprocess

        root = HERE.parents[1]
        out = Path(tempfile.mkdtemp()) / "hid4_test.exe"
        cmd = [sys.executable, "-m", "ziglang", "cc", "-O1", "-w",
               "-I", str(root / "wifi_portal" / "ios_module" / "source"),
               "-I", str(root / "firmware" / "src"),
               str(HID4_TEST), str(root / "wifi_portal" / "ios_module" / "source" / "hid4.c"),
               str(root / "firmware" / "src" / "portal.c"), "-o", str(out)]
        subprocess.run(cmd, check=True, capture_output=True)
        r = subprocess.run([str(out)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("all checks passed", r.stdout)


class WifiTests(unittest.TestCase):
    def setUp(self):
        from skyportal.sim import SimWiiServer

        self.wii = SimWiiServer()

    def tearDown(self):
        self.wii.close()

    def test_discovery(self):
        found = L.discover_wii(timeout=0.5, port=self.wii.udp_port, targets=["127.0.0.1"])
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].ip, found[0].port, found[0].version),
                         ("127.0.0.1", self.wii.tcp_port, "2.0"))

    def test_link_over_tcp(self):
        events = []
        b = L.Bridge(f"socket://127.0.0.1:{self.wii.tcp_port}", on_event=lambda t, p: events.append((t, p)))
        b.open()
        try:
            info = b.hello(timeout=2)
            self.assertTrue(info.is_wii)
            self.assertEqual(info.fw_version, "2.0")
            self.assertTrue(b.load(1, fig(30)))
            self.assertEqual(b.read(1), (True, fig(30)))
            deadline = time.time() + 2
            while time.time() < deadline and not any(t == L.MSG_EV_LOG for t, _ in events):
                time.sleep(0.05)
            self.assertIn((L.MSG_EV_LOG, b"net: SkyPortal app connected"), events)
            self.wii.drop_client()  # the Wii reloads IOS when a game starts
            deadline = time.time() + 3
            while time.time() < deadline and not any(t == -1 for t, _ in events):
                time.sleep(0.05)
            self.assertTrue(any(t == -1 for t, _ in events), "disconnect must be reported")
        finally:
            b.close()


def pump_until(c, cond, secs, extra=None):
    end = time.time() + secs
    while time.time() < end and not cond():
        c.pump()
        if extra:
            extra()
        time.sleep(0.02)
    return cond()


class ReplyMatchingTests(unittest.TestCase):
    """A late reply to an earlier request must never satisfy a newer one."""

    class _Scripted:
        def __init__(self, respond):
            self.respond = respond
            self.out = bytearray()
            self.lock = threading.Lock()

        def write(self, data):
            for t, p in L.FrameDecoder().feed(bytes(data)):
                with self.lock:
                    for rt, rp in self.respond(t, p):
                        self.out += L.encode_frame(rt, rp)
            return len(data)

        def read(self, n=1):
            with self.lock:
                out = bytes(self.out[:n])
                del self.out[:n]
            if not out:
                time.sleep(0.005)
            return out

        def close(self):
            pass

    def test_stale_pong_and_wrong_slot_ack_are_ignored(self):
        def respond(t, p):
            if t == L.MSG_PING:
                return [(L.MSG_PONG, b"ping\x00\x00\x00\x63"), (L.MSG_PONG, p)]  # stale, then the real one
            if t == L.MSG_LOAD:
                return [(L.MSG_ACK, bytes([L.MSG_LOAD, 5, 1])), (L.MSG_ACK, bytes([L.MSG_LOAD, p[0], 1]))]
            return []

        b = L.Bridge(self._Scripted(respond))
        b.open()
        try:
            self.assertTrue(b.ping(timeout=0.5, retries=0).startswith(b"ping"))
            self.assertTrue(b.load(2, fig(1)))
        finally:
            b.close()

    def test_only_stale_reply_times_out(self):
        b = L.Bridge(self._Scripted(lambda t, p: [(L.MSG_PONG, b"old")] if t == L.MSG_PING else []))
        b.open()
        try:
            with self.assertRaises(L.BridgeError):
                b.ping(timeout=0.3, retries=0)
        finally:
            b.close()


class PortalActivationTests(unittest.TestCase):
    def test_A00_does_not_deactivate_or_readd_figures(self):
        """Games send 'A' 00/01 repeatedly; like Dolphin/RPCS3 it must always mean activate."""
        py = PortalCore()
        py.load(0, fig(16))
        py.handle_command(b"A\x01")
        now = 0
        seen = []
        for _ in range(10):
            now += 30
            r = py.next_report(now)
            if r and r[0] == 0x53:
                seen.append(r[1] & 3)
        self.assertIn(3, seen)  # announced as placed once...
        py.handle_command(b"A\x00")
        py.handle_command(b"A\x01")
        later = []
        for _ in range(10):
            now += 30
            r = py.next_report(now)
            if r and r[0] == 0x53:
                later.append((r[1] & 3, r[6]))
        self.assertTrue(later)
        self.assertTrue(all(st == 1 and active == 1 for st, active in later),
                        f"...and never re-announced or deactivated: {later}")


class FigStatsTests(unittest.TestCase):
    def test_aes_known_answer(self):
        from skyportal import figstats as S

        key, pt = bytes(range(16)), bytes.fromhex("00112233445566778899aabbccddeeff")
        ct = S.aes128_encrypt_block(key, pt)
        self.assertEqual(ct.hex(), "69c4e0d86a7b0430d8cdb78070b4c55a")  # FIPS-197 C.1
        self.assertEqual(S.aes128_decrypt_block(key, ct), pt)

    def test_stats_roundtrip(self):
        from skyportal import figstats as S

        raw = fig(16, 0)  # Spyro
        self.assertEqual(S.read_stats(raw).money, 0)
        plain = bytearray(S.decrypt_figure(raw))
        plain[0x80 + 3:0x80 + 5] = (1234).to_bytes(2, "little")
        plain[0x80 + 5:0x80 + 9] = (3 * 3600 + 120).to_bytes(4, "little")
        plain[0x80 + 0x20:0x80 + 0x30] = "Sparky".encode("utf-16-le").ljust(16, b"\0")
        enc = S.encrypt_figure(bytes(plain))
        self.assertEqual(enc[:0x80], raw[:0x80], "header blocks stay in the clear")
        st = S.read_stats(enc)
        self.assertEqual((st.money, st.nickname, st.playtime), (1234, "Sparky", "3 h 02 min"))
        self.assertIsNone(S.read_stats(fig(200, 0)) if F.identify(fig(200, 0)).kind == "Item" else None)

    def test_toy_code_format(self):
        from skyportal import figstats as S

        code = S.toy_code(123456789012)
        self.assertRegex(code, r"^[2-9B-DF-HJ-NP-TV-Z]{5}-[2-9B-DF-HJ-NP-TV-Z]{5}$")


class ControllerTests(unittest.TestCase):
    def make(self, td):
        from skyportal.controller import Controller, Settings

        c = Controller(Settings(Path(td) / "settings.json"))
        c.set_library(Path(td) / "figs")
        return c

    def test_demo_session_and_files_untouched(self):
        from skyportal.controller import DEMO_PORT

        with tempfile.TemporaryDirectory() as td:
            c = self.make(td)
            lib = Path(td) / "figs"
            lib.mkdir(exist_ok=True)
            original = fig(16, 0)
            (lib / "Spyro.sky").write_bytes(original)
            c.refresh_library()
            self.assertEqual([it.info.name for it in c.library_items], ["Spyro"])
            events = []
            c.add_listener(lambda e, p: events.append(e))
            c.connect(DEMO_PORT)
            self.assertTrue(pump_until(c, lambda: c.is_connected, 5))
            c.place(0, lib / "Spyro.sky")
            self.assertTrue(pump_until(c, lambda: c.slots[0].writes > 0, 15), "demo game saves")
            self.assertTrue(c.active)
            self.assertIn("leds", events)
            from skyportal import figstats as S

            self.assertGreater(S.read_stats(bytes(c.slots[0].data)).money, 0)
            with self.assertRaises(ValueError):
                c.place(3, lib / "Spyro.sky")  # same file twice
            c.move(0, 5)
            self.assertIsNotNone(c.slots[5].path)
            self.assertIsNone(c.slots[0].path)
            c.toggle(5)
            self.assertFalse(c.slots[5].placed)
            c.disconnect()
            c.close()
            self.assertEqual((lib / "Spyro.sky").read_bytes(), original, "demo mode never writes files")

    def test_create_figure_and_suggested_path(self):
        with tempfile.TemporaryDirectory() as td:
            c = self.make(td)
            info = F.figure_db()[(16, 0)]
            p = c.suggested_path(info)
            self.assertEqual(p.name, "Spyro.sky")
            c.create_figure(info, p)
            self.assertEqual(c.suggested_path(info).name, "Spyro (2).sky")
            self.assertEqual(len(c.library_items), 1)
            with self.assertRaises(FileExistsError):
                c.create_figure(info, p)

    def test_wifi_connect_and_reconnect(self):
        from skyportal import controller as C
        from skyportal.sim import SimWiiServer

        wii = SimWiiServer()
        real_discover = L.discover_wii
        L.discover_wii = lambda *a, **k: real_discover(timeout=0.4, port=wii.udp_port, targets=["127.0.0.1"])
        old_retry = C.RETRY_SECONDS
        C.RETRY_SECONDS = 1
        logs = []
        try:
            with tempfile.TemporaryDirectory() as td:
                c = self.make(td)
                c.add_listener(lambda e, p: logs.append(p) if e == "log" else None)
                (Path(td) / "figs").mkdir(exist_ok=True)
                p = Path(td) / "figs" / "Spyro.sky"
                p.write_bytes(fig(16, 0))
                c.connect(C.WIFI_AUTO)
                self.assertTrue(pump_until(c, lambda: c.is_connected, 8), "connect over Wi-Fi")
                self.assertTrue(c.info.is_wii)
                self.assertEqual(c.status_summary()["link"][1], "ok")
                c.place(0, p)
                self.assertTrue(pump_until(c, lambda: wii.bridge.portal.loaded[0], 5), "figure sent to Wii")
                wii.drop_client()
                self.assertTrue(pump_until(c, lambda: not c.is_connected, 5), "drop noticed")
                self.assertTrue(c.want_wifi)
                self.assertEqual(c.status_summary()["link"][1], "busy")
                self.assertTrue(pump_until(c, lambda: c.is_connected, 10), "auto-reconnect")
                self.assertTrue(wii.bridge.portal.loaded[0])
                self.assertIn("Wii: net: SkyPortal app connected", logs)
                c.disconnect()
                self.assertFalse(c.want_wifi)
                c.close()
        finally:
            L.discover_wii = real_discover
            C.RETRY_SECONDS = old_retry
            wii.close()

    def test_taking_a_figure_off_saves_what_the_wii_holds(self):
        """A game write whose event never reached the app (lost in a Wi-Fi stall) is still saved
        when the figure is taken off, whether the app is connected then or not."""
        from skyportal import controller as C
        from skyportal.sim import SimWiiServer

        wii = SimWiiServer()
        real_discover = L.discover_wii
        L.discover_wii = lambda *a, **k: real_discover(timeout=0.4, port=wii.udp_port, targets=["127.0.0.1"])
        old_retry = C.RETRY_SECONDS
        C.RETRY_SECONDS = 1
        try:
            with tempfile.TemporaryDirectory() as td:
                c = self.make(td)
                (Path(td) / "figs").mkdir(exist_ok=True)
                p = Path(td) / "figs" / "Spyro.sky"
                q = Path(td) / "figs" / "Bash.sky"
                p.write_bytes(fig(16, 0))
                q.write_bytes(fig(17, 0))
                c.connect(C.WIFI_AUTO)
                self.assertTrue(pump_until(c, lambda: c.is_connected, 8))
                c.place(0, p)
                self.assertTrue(pump_until(c, lambda: wii.bridge.portal.loaded[0], 5))
                # Connected: the game's write is on the Wii only.
                wii.bridge.portal.data[0][8 * 16 : 8 * 16 + 4] = b"COIN"
                c.toggle(0)
                self.assertTrue(pump_until(c, lambda: p.read_bytes()[8 * 16 : 8 * 16 + 4] == b"COIN", 5),
                                "saved on lift-off")
                self.assertTrue(pump_until(c, lambda: not wii.bridge.portal.loaded[0], 5))
                # Disconnected: taken off while the link is down, saved at the next sync.
                c.place(1, q)
                self.assertTrue(pump_until(c, lambda: wii.bridge.portal.loaded[1], 5))
                wii.bridge.portal.data[1][8 * 16 : 8 * 16 + 4] = b"GEMS"
                wii.drop_client()
                self.assertTrue(pump_until(c, lambda: not c.is_connected, 5))
                c.clear(1)
                self.assertTrue(pump_until(c, lambda: c.is_connected, 10), "auto-reconnect")
                self.assertTrue(pump_until(c, lambda: q.read_bytes()[8 * 16 : 8 * 16 + 4] == b"GEMS", 5),
                                "saved after reconnecting")
                self.assertTrue(pump_until(c, lambda: not wii.bridge.portal.loaded[1], 5))
                # Closing the app takes figures off the portal, saving them first.
                c.clear(0)
                c.place(2, p)
                self.assertTrue(pump_until(c, lambda: wii.bridge.portal.loaded[2], 5))
                wii.bridge.portal.data[2][8 * 16 : 8 * 16 + 4] = b"EXIT"
                c.close()
                self.assertFalse(wii.bridge.portal.loaded[2], "taken off when the app closes")
                self.assertEqual(p.read_bytes()[8 * 16 : 8 * 16 + 4], b"EXIT")
                self.assertFalse(c.slots[2].placed)
        finally:
            L.discover_wii = real_discover
            C.RETRY_SECONDS = old_retry
            wii.close()

    def test_take_off_waits_for_the_games_save(self):
        """Dragging a figure off while the game is playing waits for the game's next save of it,
        then SAVE_SETTLE more; asking again, or within JUST_SAVED of a save, takes it off at once."""
        from skyportal import controller as C
        from skyportal.sim import SimWiiServer

        wii = SimWiiServer()
        real_discover = L.discover_wii
        L.discover_wii = lambda *a, **k: real_discover(timeout=0.4, port=wii.udp_port, targets=["127.0.0.1"])
        old_settle = C.SAVE_SETTLE
        C.SAVE_SETTLE = 0.5
        try:
            with tempfile.TemporaryDirectory() as td:
                c = self.make(td)
                (Path(td) / "figs").mkdir(exist_ok=True)
                p = Path(td) / "figs" / "Spyro.sky"
                q = Path(td) / "figs" / "Bash.sky"
                p.write_bytes(fig(16, 0))
                q.write_bytes(fig(17, 0))
                c.connect(C.WIFI_AUTO)
                self.assertTrue(pump_until(c, lambda: c.is_connected, 8))
                c.active = True  # the game is using the portal
                c.place(0, p)
                self.assertTrue(pump_until(c, lambda: wii.bridge.portal.loaded[0], 5))
                c.take_off(0)
                self.assertEqual(c.slots[0].lift_pending, "remove")
                pump_until(c, lambda: False, 0.8)
                self.assertTrue(wii.bridge.portal.loaded[0], "still on: no save yet")
                wii.bridge.portal.data[0][8 * 16 : 8 * 16 + 16] = b"COINCOINCOINCOIN"  # the game saves
                c._on_event(L.MSG_EV_WRITE, bytes([0, 8]) + b"COINCOINCOINCOIN")
                pump_until(c, lambda: False, 0.2)
                self.assertTrue(wii.bridge.portal.loaded[0], "still on: the save's burst may not be over")
                self.assertTrue(pump_until(c, lambda: not wii.bridge.portal.loaded[0], 5), "off after the save")
                self.assertTrue(c.slots[0].empty)
                self.assertEqual(p.read_bytes()[8 * 16 : 8 * 16 + 16], b"COINCOINCOINCOIN")
                # Asking twice: off at once.
                c.place(1, q)
                self.assertTrue(pump_until(c, lambda: wii.bridge.portal.loaded[1], 5))
                c.take_off(1)
                c.take_off(1)
                self.assertTrue(pump_until(c, lambda: not wii.bridge.portal.loaded[1], 5), "second ask: at once")
                # Just saved: no wait.
                c.place(2, q)
                self.assertTrue(pump_until(c, lambda: wii.bridge.portal.loaded[2], 5))
                c._on_event(L.MSG_EV_WRITE, bytes([2, 8]) + bytes(wii.bridge.portal.data[2][128:144]))
                c.take_off(2)
                self.assertFalse(c.slots[2].lift_pending if not c.slots[2].empty else "")
                self.assertTrue(pump_until(c, lambda: not wii.bridge.portal.loaded[2], 5), "just saved: at once")
                c.disconnect()
                c.close()
        finally:
            L.discover_wii = real_discover
            C.SAVE_SETTLE = old_settle
            wii.close()

    def test_wifi_stall_detected_and_fast_reconnect_to_last_address(self):
        from skyportal import controller as C
        from skyportal.sim import SimWiiServer

        wii = SimWiiServer()
        real_discover = L.discover_wii
        calls = []

        def discover(*a, **k):
            calls.append(1)
            return real_discover(timeout=0.4, port=wii.udp_port, targets=["127.0.0.1"])

        L.discover_wii = discover
        try:
            with tempfile.TemporaryDirectory() as td:
                c = self.make(td)
                logs = []
                c.add_listener(lambda e, p: logs.append(p) if e == "log" else None)
                c.connect(C.WIFI_AUTO)
                self.assertTrue(pump_until(c, lambda: c.is_connected, 8))
                self.assertIn(str(wii.tcp_port), c.settings.data["last_wii_url"])
                # Wi-Fi stall: socket stays open but nothing gets through.
                wii.frozen = True
                t0 = time.time()
                self.assertTrue(pump_until(c, lambda: not c.is_connected, 12), "heartbeat notices the stall")
                self.assertLess(time.time() - t0, 10)
                self.assertEqual(c.drops, 1)
                self.assertTrue(any("no reply from the Wii" in l for l in logs))
                self.assertIn("Reconnecting", c.status_summary()["link"][0])
                n_discover = len(calls)
                wii.frozen = False
                self.assertTrue(pump_until(c, lambda: c.is_connected, 12), "reconnects after the stall")
                self.assertEqual(len(calls), n_discover, "reconnect used the last address, no network search")
                self.assertIn("1 drop", c.status_summary()["link"][0])
                c.disconnect()
                c.close()
                log_files = list((Path(td) / "logs").glob("skyportal-*.log"))
                self.assertEqual(len(log_files), 1)
                self.assertIn("Wi-Fi link to the Wii dropped", log_files[0].read_text(encoding="utf-8"))
        finally:
            L.discover_wii = real_discover
            wii.close()

    def test_wii_find_mode_setting(self):
        from skyportal.controller import DEMO_PORT, FIND_AUTO, FIND_IP, WIFI_AUTO

        with tempfile.TemporaryDirectory() as td:
            c = self.make(td)
            self.assertEqual(c.wii_find, FIND_AUTO, "automatic is the default")
            self.assertEqual(c.wifi_label(), WIFI_AUTO)
            c.set_wii_find(FIND_IP, " 192.168.1.42 ")
            self.assertEqual((c.wii_find, c.wii_ip), (FIND_IP, "192.168.1.42"))
            kinds = dict(c.targets())
            self.assertEqual(kinds[c.wifi_label()], "wifi")
            self.assertIn("192.168.1.42", c.wifi_label())
            self.assertEqual([k for k in kinds.values() if k == "wifi"], ["wifi"], "one Wi-Fi entry")
            self.assertEqual(kinds[DEMO_PORT], "demo")
            with self.assertRaises(ValueError):
                c.set_wii_find(FIND_IP, "not-an-ip")
            self.assertEqual(c.wii_ip, "192.168.1.42", "bad input leaves the setting alone")
            c.set_wii_find(FIND_AUTO)
            self.assertEqual(c.wifi_label(), WIFI_AUTO)
            self.assertEqual(c.known_wii_ip(), "192.168.1.42", "IP is remembered for next time")
            c.settings.data["port"] = DEMO_PORT
            self.assertEqual(c.saved_target(), WIFI_AUTO, "never auto-start in demo mode")
            c.close()

    def test_old_wifi_settings_migrate(self):
        from skyportal.controller import FIND_IP, Controller, Settings

        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "settings.json"
            sp.write_text('{"port": "Wii over Wi-Fi at 10.0.0.7", "wii_hosts": ["10.0.0.7"]}', encoding="utf-8")
            c = Controller(Settings(sp))
            self.assertEqual((c.wii_find, c.wii_ip), (FIND_IP, "10.0.0.7"))
            self.assertEqual(c.saved_target(), c.wifi_label())
            c.close()

    def test_ip_mode_connects_directly(self):
        from skyportal.controller import FIND_IP
        from skyportal.sim import SimWiiServer

        wii = SimWiiServer()
        real_discover, real_port = L.discover_wii, L.WII_TCP_PORT
        L.discover_wii = lambda *a, **k: self.fail("IP mode must not search the network")
        L.WII_TCP_PORT = wii.tcp_port
        try:
            with tempfile.TemporaryDirectory() as td:
                c = self.make(td)
                c.set_wii_find(FIND_IP, "127.0.0.1")
                c.connect(c.wifi_label())
                self.assertTrue(pump_until(c, lambda: c.is_connected, 8), "connected by IP")
                self.assertTrue(c.info.is_wii)
                c.disconnect()
                c.close()
        finally:
            L.discover_wii, L.WII_TCP_PORT = real_discover, real_port
            wii.close()


class ElementImageTests(unittest.TestCase):
    def test_user_emblems_load_and_fallback(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtGui import QColor, QImage
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest("PySide6 not installed")
        from skyportal.ui import glyphs as G

        QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "Fire").mkdir()
            img = QImage(64, 64, QImage.Format_ARGB32)
            img.fill(QColor(255, 0, 0, 255))
            img.save(str(Path(td) / "Fire" / "FireSymbolSkylanders.png"))
            img.fill(QColor(0, 0, 255, 255))
            img.save(str(Path(td) / "Water.png"))
            self.assertEqual(sorted(G.find_element_images(Path(td))), ["Fire", "Water"])
            try:
                self.assertEqual(G.set_element_images(Path(td)), ["Fire", "Water"])
                px = G.token_pixmap("Fire", 40).toImage().pixelColor(20, 20)
                self.assertEqual((px.red(), px.blue()), (255, 0), "token uses the user's image")
                dim = G.token_pixmap("Fire", 40, "", True).toImage().pixelColor(20, 20)
                self.assertLess(dim.alpha(), 255, "lifted figures are faded")
                self.assertFalse(G.token_pixmap("Magic", 40).isNull(), "missing elements fall back")
            finally:
                self.assertEqual(G.set_element_images(None), [])


class StageArtTests(unittest.TestCase):
    """The stage and art rendered in Blender ship with the app and line up with it."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest("PySide6 not installed")
        QApplication.instance() or QApplication([])

    def test_stage_loads_and_always_covers_the_window(self):
        from PySide6.QtCore import QRectF
        from skyportal.ui import stage as ST

        self.assertTrue(ST.available(False) and ST.available(True))
        self.assertIsNotNone(ST.platform_mask())
        iw, ih = ST.info()["size"]
        for win, view in (((1280, 820), (0, 90, 800, 560)), ((900, 600), (0, 60, 500, 400)),
                          ((2560, 1400), (0, 90, 1700, 1100))):
            xf = ST.transform(win[0], win[1], QRectF(*view))
            self.assertLessEqual(xf.ox, 0.01)
            self.assertLessEqual(xf.oy, 0.01)
            self.assertGreaterEqual(iw * xf.scale + xf.ox, win[0] - 0.01, "no gap on the right")
            self.assertGreaterEqual(ih * xf.scale + xf.oy, win[1] - 0.01, "no gap at the bottom")

    def test_every_kind_and_element_has_art(self):
        from skyportal import figures as Fg
        from skyportal.ui import glyphs as G
        from skyportal.ui import stage as ST

        for el in G.ELEMENTS:
            self.assertIsNotNone(ST.element_image(el), el)
        kinds = {f.kind for f in Fg.all_figures()}
        for kind in kinds:
            for el in G.ELEMENTS:
                self.assertIsNotNone(ST.figure_image(kind, el), f"{kind} {el}")
                self.assertTrue((ST.ART_DIR / "night" / f"figure-{ST._kind(kind)}-{el.lower()}.png").exists(),
                                f"night {kind} {el}")
        for dark in (False, True):
            self.assertIsNotNone(ST.front_layer(dark), "the portal's front, drawn over the figures")


class TwoPlayerTests(unittest.TestCase):
    def test_keep_players_moves_figures_into_player_spots(self):
        with tempfile.TemporaryDirectory() as td:
            c = ControllerTests().make(td)
            lib = Path(td) / "figs"
            lib.mkdir(exist_ok=True)
            for name, fid in (("A.sky", 9), ("B.sky", 10), ("C.sky", 11)):
                (lib / name).write_bytes(fig(fid, 0))
            c.place(3, lib / "A.sky")
            c.place(5, lib / "B.sky")
            c.place(6, lib / "C.sky")
            c.keep_players(2)
            self.assertEqual({c.slots[0].path.name, c.slots[1].path.name}, {"A.sky", "B.sky"})
            self.assertTrue(all(s.path is None for s in c.slots[2:]))


class QtUiSmokeTest(unittest.TestCase):
    def test_main_window_renders_and_drives_controller(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest("PySide6 not installed")
        from skyportal.controller import DEMO_PORT
        from skyportal.ui import theme as T
        from skyportal.ui.collection import Entry
        from skyportal.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        app.setStyleSheet(T.STYLESHEET)
        with tempfile.TemporaryDirectory() as td:
            c = ControllerTests().make(td)
            lib = Path(td) / "figs"
            lib.mkdir(exist_ok=True)
            (lib / "Eruptor.sky").write_bytes(fig(9, 0))
            c.refresh_library()
            w = MainWindow(c)
            w.resize(1200, 800)
            w.show()
            self.assertEqual(w.collection.model.rowCount(), 1)
            from PySide6.QtCore import Qt
            w.collection.owned_only.setChecked(False)
            chars = w.collection.model.rowCount()
            self.assertGreater(chars, 150, "the Skylanders tab: one tile per character")
            tiles = {w.collection.model.item(r).data(Qt.UserRole + 1).label: w.collection.model.item(r).data(Qt.UserRole + 1)
                     for r in range(chars)}
            self.assertGreaterEqual(len(tiles["Bash"].members), 3, "Bash's versions share one tile")
            w.collection.open_versions("Bash")  # choosing the tile lists its versions
            names = {w.collection.model.item(r).data(Qt.UserRole + 1).info.name
                     for r in range(w.collection.model.rowCount())}
            self.assertTrue({"Bash", "Bash (Series 2)", "Legendary Bash"} <= names)
            w.collection.open_versions(None)
            self.assertEqual(w.collection.model.rowCount(), chars)
            self.assertTrue(all(not w.collection.model.item(r).data(Qt.UserRole + 1).info.gear
                                for r in range(chars)))
            w.collection.set_group("gear")
            self.assertGreater(w.collection.model.rowCount(), 50, "traps, items and vehicles")
            self.assertTrue(all(w.collection.model.item(r).data(Qt.UserRole + 1).info.gear
                                for r in range(w.collection.model.rowCount())))
            self.assertEqual(w.portal.focus, "gear", "the tab pans the view to the small portal")
            w.collection.set_group("characters")
            self.assertEqual(w.portal.focus, "main")
            w.collection.search.setText("spyro")
            self.assertTrue(all("spyro" in w.collection.model.item(r).data(0).lower()
                                for r in range(w.collection.model.rowCount())))
            w.collection.search.setText("")
            w.collection.owned_only.setChecked(True)
            c.connect(DEMO_PORT)
            pump_until(c, lambda: c.is_connected, 5, app.processEvents)
            w._place_entry(Entry(c.library_items[0].info, c.library_items[0].path), None)
            self.assertEqual(c.slots[0].info.name, "Eruptor")
            pump_until(c, lambda: c.slots[0].writes > 0, 15, app.processEvents)
            self.assertIn("Eruptor", w.card.name.text())
            self.assertEqual(w.connect_btn.text(), "Disconnect")
            img = w.grab()
            self.assertFalse(img.isNull())
            w._drop(1, str(lib / "Eruptor.sky"))  # dropping a placed figure moves it to Player 2
            self.assertIsNotNone(c.slots[1].path)
            self.assertIsNone(c.slots[0].path)
            w.portal.removeRequested.emit(1)  # dragged off the portal: taken off
            self.assertIsNone(c.slots[1].path)
            (lib / "Fire Trap.sky").write_bytes(fig(215, 0x3005))
            w._drop(0, str(lib / "Fire Trap.sky"))  # a trap dropped on the players' portal...
            self.assertIsNone(c.slots[0].path)
            self.assertIsNotNone(c.slots[2].path, "...goes on the small portal")
            self.assertEqual(w.portal.focus, "gear", "and the view pans there")
            c.disconnect()
            w.close()


if __name__ == "__main__":
    unittest.main()
