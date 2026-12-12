"""SkyPortal application logic, independent of any GUI toolkit.

The frontend calls `pump()` regularly (every ~30 ms) from its main thread;
all state changes and listener notifications happen inside `pump()` or in
direct method calls, so listeners always run on the UI thread.

Listener events (`add_listener(fn)`, called as fn(event, payload)):
  "slots"    portal slots changed
  "status"   connection / game state changed
  "leds"     portal light colours changed
  "library"  figure collection rescanned
  "log"      payload = text line
  "error"    payload = message the UI should show prominently
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import figures as F
from . import link as L

APP_NAME = "SkyPortal"
VISIBLE_SLOTS = 8  # the wired portal tracks up to 8 figures at once
DEMO_PORT = "Demo mode (no hardware)"
WIFI_NAME = "Wii over Wi-Fi"
WIFI_AUTO = "Wii over Wi-Fi (find automatically)"  # label in auto mode (also older settings)
WIFI_PREFIX = "Wii over Wi-Fi at "                  # older settings only
FIND_AUTO, FIND_IP = "auto", "ip"


def valid_ip(ip: str) -> bool:
    parts = ip.strip().split(".")
    return len(parts) == 4 and all(x.isdigit() and 0 <= int(x) < 256 for x in parts)
RETRY_SECONDS = 3.0                 # slowest retry while waiting for the Wii
RETRY_STEPS = (0.5, 1.0, 2.0)       # quick retries right after a drop
RETRY_AFTER_DROP = 1.0              # ...then this often for DROP_FAST_WINDOW s after a drop
DROP_FAST_WINDOW = 90.0             # (the Wii's network came back ~30 s after a reset)
HEARTBEAT_SECONDS = 2.0             # Wi-Fi: ping the Wii this often...
HEARTBEAT_MISSES = 3                # ...and reconnect after this many missed replies
LOG_FILES_KEPT = 10
AUTOSAVE_DELAY = 0.7
# Taking a figure off waits for the game to save it first: the game saves a figure only now and
# then (every 30-60 s on a real Wii), and anything since its last save is lost when the figure
# leaves the portal, as on a real portal. SAVE_SETTLE: a save is a quick burst of writes (two in
# the same second on a real Wii), so take it off once the burst is over. JUST_SAVED: taking a
# figure off this soon after a save needs no wait. LIFT_WAIT_MAX: give up (nothing new to save).
SAVE_SETTLE = 0.5
JUST_SAVED = 3.0
LIFT_WAIT_MAX = 60.0


def app_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def default_library() -> Path:
    here = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    lib = here / "figures"
    try:
        lib.mkdir(parents=True, exist_ok=True)
    except OSError:
        lib = Path.home() / "Documents" / "SkyPortal figures"
        lib.mkdir(parents=True, exist_ok=True)
    return lib


@dataclass
class Slot:
    path: Path | None = None
    data: bytearray | None = None
    info: F.FigureInfo | None = None
    placed: bool = False
    dirty: bool = False
    backed_up: bool = False
    writes: int = 0
    last_write: float = field(default=0.0)
    lift_pending: str = ""       # "lift" or "remove": waiting for the game to save first
    lift_asked: float = 0.0      # when it was asked for (monotonic)
    lift_writes: int = 0         # writes seen when it was asked for

    @property
    def empty(self) -> bool:
        return self.path is None


@dataclass
class LibraryItem:
    path: Path
    info: F.FigureInfo
    uid: str


class Settings:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_dir() / "settings.json")
        self.data: dict = {"port": "", "library": "", "slots": {}, "status_interval_ms": 5,
                           "log_cmds": False, "wii_find": FIND_AUTO, "wii_ip": ""}
        try:
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except Exception:
            pass
        port = self.data.get("port", "")
        if port.startswith(WIFI_PREFIX):  # settings from older versions
            self.data["wii_find"], self.data["wii_ip"] = FIND_IP, port[len(WIFI_PREFIX):]
        hosts = self.data.pop("wii_hosts", None)
        if hosts and not self.data.get("wii_ip"):
            self.data["wii_ip"] = hosts[-1]

    def save(self) -> None:
        try:
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        except OSError:
            pass


class Controller:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        self.slots = [Slot() for _ in range(16)]
        self.bridge: L.Bridge | None = None
        self.info: L.BridgeInfo | None = None
        self.demo = False
        self.want_wifi = False  # keep reconnecting to the Wii (its IOS reloads for every game)
        self.connecting = False
        self.target = ""
        self.usb_state = 0
        self.active = False
        self.leds = {"left": (0, 0, 0), "right": (0, 0, 0), "trap": (0, 0, 0)}
        self.library_items: list[LibraryItem] = []
        self._listeners: list[Callable[[str, object], None]] = []
        self._ui_q: queue.Queue = queue.Queue()
        self._jobs: queue.Queue = queue.Queue()
        self._retry_at = 0.0
        self._retry_n = 0
        self._drop_at = 0.0  # when the Wi-Fi link last dropped (monotonic)
        self._waiting_logged = False
        self.drops = 0                 # Wi-Fi connection drops this session
        self._connected_at = 0.0
        self._log_path = self._init_log()
        self._next_autosave = 0.0
        self._unsaved: dict[int, Slot] = {}  # slot -> figure taken off while disconnected
        self.library = Path(self.settings.data.get("library") or default_library())
        if not self.library.exists():
            self.library = default_library()
        threading.Thread(target=self._worker, daemon=True, name="skyportal-jobs").start()
        self._restore_slots()
        self.refresh_library()

    # ------------------------------------------------------------ plumbing
    def add_listener(self, fn: Callable[[str, object], None]) -> None:
        self._listeners.append(fn)

    def _emit(self, event: str, payload: object = None) -> None:
        for fn in list(self._listeners):
            fn(event, payload)

    def _init_log(self) -> Path | None:
        try:
            d = self.settings.path.parent / "logs"
            d.mkdir(parents=True, exist_ok=True)
            for old in sorted(d.glob("skyportal-*.log"))[:-LOG_FILES_KEPT]:
                old.unlink()
            return d / f"skyportal-{time.strftime('%Y-%m-%d')}.log"
        except OSError:
            return None

    @property
    def log_dir(self) -> Path:
        return self.settings.path.parent / "logs"

    def log(self, text: str) -> None:
        if self._log_path:
            try:  # open/append/close per line: the file is never held locked
                with open(self._log_path, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%H:%M:%S ") + text + "\n")
            except OSError:
                pass
        self._emit("log", text)

    def _post(self, fn: Callable[[], None]) -> None:
        self._ui_q.put(fn)

    def _worker(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                job()
            except Exception as e:  # never kill the worker
                self._post(lambda e=e: self.log(f"Error: {e}"))

    def pump(self) -> None:
        """Run queued work on the caller's (UI) thread. Call every ~30 ms."""
        while True:
            try:
                fn = self._ui_q.get_nowait()
            except queue.Empty:
                break
            fn()
        now = time.monotonic()
        if self._retry_at and now >= self._retry_at:
            self._retry_at = 0.0
            if self.want_wifi and not self.bridge:
                self.connect(self.target, quiet=True)
        self._check_pending_lifts(now)
        if now >= self._next_autosave:
            self._next_autosave = now + 1.0
            for i, s in enumerate(self.slots):
                if s.dirty and now - s.last_write > AUTOSAVE_DELAY:
                    self._flush_slot(i)

    # ------------------------------------------------------------ library
    def set_library(self, path: Path) -> None:
        self.library = Path(path)
        self.settings.data["library"] = str(self.library)
        self.settings.save()
        self.refresh_library()

    def refresh_library(self) -> None:
        items: list[LibraryItem] = []
        try:
            files = sorted(p for p in self.library.rglob("*")
                           if p.suffix.lower() in F.FIGURE_EXTENSIONS and "backups" not in p.parts)
        except OSError:
            files = []
        for p in files:
            try:
                data = F.load_figure_file(p)
            except Exception:
                continue
            items.append(LibraryItem(p, F.identify(data), F.uid_of(data)))
        self.library_items = items
        self._emit("library")

    def owned_paths(self) -> dict[tuple[int, int], list[Path]]:
        owned: dict[tuple[int, int], list[Path]] = {}
        for it in self.library_items:
            owned.setdefault((it.info.figure_id, it.info.variant), []).append(it.path)
        return owned

    def create_figure(self, info: F.FigureInfo, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raise FileExistsError(f"{path.name} already exists")
        path.write_bytes(F.create_figure(info.figure_id, info.variant))
        self.log(f"Created {info.name} -> {path.name}")
        self.refresh_library()
        return path

    def suggested_path(self, info: F.FigureInfo) -> Path:
        game = F.GAME_NAMES.get(info.game, info.game or "Other")
        folder = self.library / F.safe_filename(f"Skylanders {game}")
        base = F.safe_filename(info.name)
        p = folder / f"{base}.sky"
        n = 2
        while p.exists():
            p = folder / f"{base} ({n}).sky"
            n += 1
        return p

    # ------------------------------------------------------------ slots
    def first_free_slot(self) -> int | None:
        for i in range(VISIBLE_SLOTS):
            if self.slots[i].empty:
                return i
        return None

    def slot_of_path(self, path: Path) -> int | None:
        path = Path(path).resolve()
        for i, s in enumerate(self.slots):
            if s.path and s.path.resolve() == path:
                return i
        return None

    def place(self, slot: int, path: Path) -> None:
        """Put a figure file in a slot. Raises ValueError with a user-facing message."""
        path = Path(path).resolve()
        other = self.slot_of_path(path)
        if other is not None and other != slot:
            raise ValueError(f"{path.name} is already in slot {other + 1}. "
                             "A figure can only be on the portal once.")
        try:
            data = F.load_figure_file(path)
        except Exception as e:
            raise ValueError(str(e)) from e
        self._flush_slot(slot)
        info = F.identify(data)
        if not F.header_checksum_ok(data):
            self.log(f"Warning: {path.name} has a bad header checksum; the game may reject it.")
        self.slots[slot] = Slot(path=path, data=bytearray(data), info=info, placed=True)
        self._save_slot_settings()
        where = f"for Player {slot + 1}" if not info.gear else "(the small portal)"
        self.log(f"Placed {info.name} ({path.name}) on the portal {where}")
        self._emit("slots")
        self._send_load(slot)

    def move(self, src: int, dst: int) -> None:
        """Swap two slots (the game sees lift-offs and placements)."""
        if src == dst:
            return
        a, b = self.slots[src], self.slots[dst]
        self.slots[src], self.slots[dst] = b, a
        for i, prev in ((src, a), (dst, b)):
            s = self.slots[i]
            keep = prev if prev.path and prev.placed else None
            if s.path and s.placed:
                self._send_load(i, save_first=keep)
            else:
                self._send_remove(i, save_first=keep)
        self._save_slot_settings()
        self._emit("slots")

    def _wait_for_save(self, slot: int, kind: str) -> bool:
        """Hold a lift-off until the game saves the figure. True: now waiting. Asking again while
        waiting takes it off at once."""
        s = self.slots[slot]
        if s.lift_pending:
            s.lift_pending = ""
            return False
        if not (self.bridge and self.active and s.placed and s.path) or self.demo:
            return False
        if s.writes and time.monotonic() - s.last_write < JUST_SAVED:
            return False  # the game has just saved it
        s.lift_pending, s.lift_asked, s.lift_writes = kind, time.monotonic(), s.writes
        name = s.info.name if s.info else s.path.name
        self.log(f"Waiting for the game to save {name} before taking it off (do it again to take it off now)")
        self._emit("slots")
        return True

    def _check_pending_lifts(self, now: float) -> None:
        for i, s in enumerate(self.slots):
            if not s.lift_pending:
                continue
            saved = s.writes > s.lift_writes and now - s.last_write >= SAVE_SETTLE
            gave_up = now - s.lift_asked >= LIFT_WAIT_MAX
            lost = not self.bridge
            if not (saved or gave_up or lost):
                continue
            kind, s.lift_pending = s.lift_pending, ""
            name = s.info.name if s.info else s.path.name
            if saved:
                self.log(f"The game saved {name}")
            elif gave_up:
                self.log(f"No save from the game for {name} in {LIFT_WAIT_MAX:.0f} s; taking it off")
            self.clear(i) if kind == "remove" else self.toggle(i)

    def take_off(self, slot: int) -> None:
        """The player takes a figure off (drags it off the portal): once the game has saved it."""
        if self.slots[slot].empty or self._wait_for_save(slot, "remove"):
            return
        self.clear(slot)

    def lift(self, slot: int) -> None:
        """The player lifts a figure, keeping it in its spot: once the game has saved it."""
        s = self.slots[slot]
        if s.empty or not s.placed or self._wait_for_save(slot, "lift"):
            return
        self.toggle(slot)

    def toggle(self, slot: int) -> None:
        s = self.slots[slot]
        if s.empty:
            return
        s.lift_pending = ""
        s.placed = not s.placed
        if s.placed:
            self.log(f"Put {s.info.name} back on the portal")
            self._send_load(slot)
        else:
            self.log(f"Lifted {s.info.name} off the portal")
            self._send_remove(slot, save_first=s)
        self._save_slot_settings()
        self._emit("slots")

    def clear(self, slot: int) -> None:
        s = self.slots[slot]
        if s.empty:
            return
        s.lift_pending = ""
        self._flush_slot(slot)
        was_placed = s.placed
        if was_placed and s.info is not None:
            self.log(f"Took {s.info.name} off the portal")
        self.slots[slot] = Slot()
        if was_placed:
            self._send_remove(slot, save_first=s)
        self._save_slot_settings()
        self._emit("slots")

    def keep_players(self, players: int = 2, gear: int = 0) -> None:
        """Two-player portal: keep figures that are on the portal in the first
        `players` spots (moving any from higher spots down), and take off the
        rest. Figures that were lifted off count as taken off. With `gear`, the
        next `gear` spots are the small portal's, for traps, items and vehicles:
        those figures are kept there instead."""
        keep = players + gear
        for i in range(keep):
            if self.slots[i].path and not self.slots[i].placed:
                self.clear(i)
        for i in range(len(self.slots)):
            s = self.slots[i]
            if s.path is None or s.info is None:
                continue
            on_gear = gear and s.info.gear
            home = range(players, keep) if on_gear else range(players)
            if i in home:
                continue
            free = next((k for k in home if self.slots[k].empty), None)
            if s.placed and free is not None:
                self.move(i, free)
            elif i >= keep or not s.placed or (gear and (i < players) == bool(on_gear)):
                self.clear(i)

    def lift_all(self) -> None:
        for i, s in enumerate(self.slots):
            if s.path and s.placed:
                s.placed = False
                s.lift_pending = ""
                self._send_remove(i, save_first=s)
        self._save_slot_settings()
        self._emit("slots")

    def _save_slot_settings(self) -> None:
        self.settings.data["slots"] = {str(i): {"path": str(s.path), "placed": s.placed}
                                       for i, s in enumerate(self.slots) if s.path}
        self.settings.save()

    def _restore_slots(self) -> None:
        for k, v in self.settings.data.get("slots", {}).items():
            try:
                i = int(k)
                p = Path(v["path"])
                data = F.load_figure_file(p)
                self.slots[i] = Slot(path=p, data=bytearray(data), info=F.identify(data),
                                     placed=bool(v.get("placed")))
            except Exception:
                continue

    # ------------------------------------------------------- write-back
    def _flush_slot(self, i: int) -> None:
        self._flush(self.slots[i])

    def _flush(self, s: Slot) -> None:
        if not (s.dirty and s.path and s.data is not None):
            return
        if self.demo:
            s.dirty = False  # demo-mode "saves" are never written to your files
            return
        try:
            if not s.backed_up and s.path.exists():
                bdir = s.path.parent / "backups"
                bdir.mkdir(exist_ok=True)
                shutil.copy2(s.path, bdir / f"{s.path.stem}.{time.strftime('%Y%m%d-%H%M%S')}{s.path.suffix}")
                s.backed_up = True
            F.save_figure_file(s.path, s.data)
            s.dirty = False
        except OSError as e:
            self.log(f"Could not save {s.path.name}: {e}")

    def flush_all(self) -> None:
        for i in range(len(self.slots)):
            self._flush_slot(i)

    # ------------------------------------------------------- connection
    # --- how to find the Wii: automatically (default) or at a fixed IP -------
    @property
    def wii_find(self) -> str:
        return FIND_IP if self.settings.data.get("wii_find") == FIND_IP and self.wii_ip else FIND_AUTO

    @property
    def wii_ip(self) -> str:
        ip = self.settings.data.get("wii_ip", "")
        return ip if valid_ip(ip) else ""

    def known_wii_ip(self) -> str:
        """The address the Wii had last time (handy default for IP mode)."""
        url = self.settings.data.get("last_wii_url", "")
        host = url[len("socket://"):].rpartition(":")[0] if url.startswith("socket://") else ""
        return self.wii_ip or (host if valid_ip(host) else "")

    def wifi_label(self) -> str:
        return WIFI_AUTO if self.wii_find == FIND_AUTO else f"{WIFI_NAME} ({self.wii_ip})"

    @staticmethod
    def is_wifi_target(label: str) -> bool:
        return label.startswith(WIFI_NAME)

    def set_wii_find(self, mode: str, ip: str = "") -> None:
        """Choose how the app finds the Wii. Raises ValueError for a bad IP."""
        ip = ip.strip()
        if mode == FIND_IP and not valid_ip(ip):
            raise ValueError(f"'{ip}' is not an IPv4 address like 192.168.1.23")
        self.settings.data["wii_find"] = mode
        if mode == FIND_IP:
            self.settings.data["wii_ip"] = ip
        self.settings.data["port"] = self.wifi_label()
        self.settings.save()
        self.log("Wii connection: " + ("find automatically" if mode == FIND_AUTO else f"connect to {ip}"))
        if self.want_wifi or (self.info is not None and self.info.is_wii):
            self.disconnect()
            self.connect(self.wifi_label())

    def add_wii_host(self, ip: str) -> str:  # kept for older callers
        self.set_wii_find(FIND_IP, ip)
        return self.wifi_label()

    def targets(self) -> list[tuple[str, str]]:
        """(label, kind) for every way to reach a portal. kind: wifi | serial | demo."""
        out = [(self.wifi_label(), "wifi")]
        out += [(f"{dev} — {desc}", "serial") for dev, desc in L.list_serial_ports()]
        out.append((DEMO_PORT, "demo"))
        return out

    def saved_target(self) -> str:
        saved = self.settings.data.get("port", "")
        if saved == DEMO_PORT or not saved or self.is_wifi_target(saved):
            return self.wifi_label()  # never silently start in demo mode
        for label, kind in self.targets():
            if label == saved or (kind == "serial" and label.split(" — ")[0] == saved):
                return label
        return saved

    @property
    def is_connected(self) -> bool:
        return self.bridge is not None

    def connect(self, target: str, quiet: bool = False) -> None:
        if self.bridge or self.connecting:
            return
        self.target = target
        if self.is_wifi_target(target):
            self._connect_wifi(quiet)
            return
        self.want_wifi = False
        self.demo = target == DEMO_PORT
        port = DEMO_PORT if self.demo else target.split(" — ")[0]
        self.settings.data["port"] = port
        self.settings.save()
        if self.demo:
            from .sim import SimBridge

            spec = SimBridge()
            self.log("Demo mode: a simulated bridge and Wii game. Game saves are NOT written to your files.")
        else:
            spec = port
        self._start_connect(spec, f"Could not connect on {port}")

    def _start_connect(self, spec, fail_msg: str, wifi_label: str | None = None) -> None:
        self.connecting = True
        self._emit("status")

        def on_event(t, p):
            self._post(lambda: self._on_event(t, p))

        def job():
            try:
                bridge = None
                if wifi_label is not None:
                    if self.wii_find == FIND_AUTO:
                        # Fast path: the address the Wii had last time.
                        last = self.settings.data.get("last_wii_url")
                        if last:
                            try:
                                bridge = L.Bridge(last, on_event=on_event)
                                bridge.open()
                            except Exception:
                                bridge = None
                        if bridge is None:
                            last_ip = last[len("socket://"):].rpartition(":")[0] if last else ""
                            found = L.discover_wii(also=(last_ip,) if last_ip else ())
                            if not found:
                                raise ConnectionError("no Wii answered the network search")
                            target = found[0].url
                    else:
                        target = f"socket://{self.wii_ip}:{L.WII_TCP_PORT}"
                else:
                    target = spec
                if bridge is None:
                    bridge = L.Bridge(target, on_event=on_event)
                    bridge.open()
                try:
                    info = bridge.hello(timeout=2.0 if wifi_label else 1.0)
                except Exception:
                    bridge.close()
                    raise
            except Exception as e:
                self._post(lambda e=e: self._connect_failed(e, fail_msg))
                return
            self._post(lambda: self._connected(bridge, info))

        self._jobs.put(job)

    def _connect_wifi(self, quiet: bool) -> None:
        self.demo = False
        self.want_wifi = True
        label = self.wifi_label()
        self.target = label
        self.settings.data["port"] = label
        self.settings.save()
        if not quiet:
            self.log("Looking for the Wii on your network…" if self.wii_find == FIND_AUTO
                     else f"Connecting to the Wii at {self.wii_ip}…")
        self._start_connect(None, "Wii not reachable", wifi_label=label)

    def _connect_failed(self, err: Exception, msg: str) -> None:
        self.connecting = False
        if self.want_wifi:
            if not self._waiting_logged:
                self._waiting_logged = True
                self.log(f"Wii not reachable yet ({err}). Start your Skylanders game with the "
                         f"SkyPortal cIOS; I'll keep trying.")
            self._schedule_retry()
        else:
            self.log(f"{msg}: {err}")
        self._emit("status")

    def _schedule_retry(self) -> None:
        delay = RETRY_STEPS[self._retry_n] if self._retry_n < len(RETRY_STEPS) else RETRY_SECONDS
        if self._drop_at and time.monotonic() - self._drop_at < DROP_FAST_WINDOW:
            delay = min(delay, RETRY_AFTER_DROP)
        self._retry_n += 1
        self._retry_at = time.monotonic() + delay

    def _heartbeat(self, bridge: L.Bridge) -> None:
        """Wi-Fi: ping the Wii so a dead link is noticed in seconds, not minutes."""
        misses = 0
        while self.bridge is bridge and bridge.is_open:
            if misses == 0:
                time.sleep(HEARTBEAT_SECONDS)
            if self.bridge is not bridge or not bridge.is_open:
                return
            try:
                bridge.ping(timeout=1.5, retries=0)  # numbered: stale replies never count
                misses = 0
            except Exception:
                misses += 1  # re-ping straight away
                if misses >= HEARTBEAT_MISSES:
                    self._post(lambda: self._on_event(-1, b"no reply from the Wii for 6 s") if self.bridge is bridge else None)
                    return

    def _connected(self, bridge: L.Bridge, info: L.BridgeInfo) -> None:
        self.connecting = False
        self._waiting_logged = False
        self._retry_n = 0
        self._connected_at = time.monotonic()
        self.bridge, self.info = bridge, info
        if info.is_wii and isinstance(bridge.url, str):
            self.settings.data["last_wii_url"] = bridge.url
            self.settings.save()
            threading.Thread(target=self._heartbeat, args=(bridge,), daemon=True,
                             name="skyportal-heartbeat").start()
        self.usb_state, self.active = info.usb_state, info.active
        if info.is_wii:
            self.log(f"Connected to the Wii (SkyPortal module {info.fw_version})")
        else:
            self.log(f"Connected to bridge (firmware {info.fw_version}, protocol {info.proto})")
        # Adopt the bridge's own status interval; only push the debug-log preference.
        self.settings.data["status_interval_ms"] = info.status_interval_ms
        self.apply_config(info.status_interval_ms, bool(self.settings.data.get("log_cmds")))
        self._emit("status")
        self._jobs.put(lambda: self._sync_job(info.loaded_mask))

    def _sync_job(self, bridge_mask: int) -> None:
        """Make the bridge match the app, saving anything the game wrote while
        the app was not connected."""
        b = self.bridge
        if not b:
            return
        try:
            unsaved, self._unsaved = self._unsaved, {}
            for i, old in unsaved.items():  # figures taken off or moved while disconnected
                if bridge_mask & (1 << i):
                    self._save_from_bridge(b, i, old)
            for i, s in enumerate(self.slots):
                on_bridge = bool(bridge_mask & (1 << i))
                if s.path and s.placed:
                    if on_bridge:
                        loaded, data = b.read(i)
                        same_tag = F.read_ids(data) == F.read_ids(bytes(s.data)) and data[:4] == bytes(s.data[:4])
                        if loaded and same_tag:
                            if data != bytes(s.data):
                                self._post(lambda i=i, d=data: self._adopt_bridge_data(i, d))
                            continue
                    b.load(i, bytes(s.data))
                elif on_bridge:
                    # Lifted or taken off while disconnected (or when the app last closed): keep
                    # what the game wrote to it, then take it off the Wii too.
                    self._save_from_bridge(b, i, s if s.path else None)
                    b.remove(i)
            self._post(lambda: self.log("Portal synced"))
        except Exception as e:
            self._post(lambda e=e: self.log(f"Sync failed: {e}"))

    def _adopt_bridge_data(self, i: int, data: bytes) -> None:
        s = self.slots[i]
        s.data = bytearray(data)
        s.dirty = True
        s.last_write = 0
        self.log(f"Saved game progress made while disconnected to {s.path.name}")
        self._emit("slots")

    def disconnect(self, user: bool = True, quiet: bool = False) -> None:
        if user:
            self.want_wifi = False
            self._retry_at = 0.0
        b, self.bridge = self.bridge, None
        self.info = None
        self.usb_state, self.active = 0, False
        self.flush_all()
        if b:
            threading.Thread(target=b.close, daemon=True).start()
            if not quiet:
                self.log("Disconnected")
        self._emit("status")

    def apply_config(self, interval_ms: int, log_cmds: bool) -> None:
        self.settings.data.update(status_interval_ms=int(interval_ms), log_cmds=bool(log_cmds))
        self.settings.save()
        b = self.bridge
        if b:
            self._jobs.put(lambda: self._safe(lambda: b.configure(int(interval_ms), bool(log_cmds))))

    def _send_load(self, slot: int, save_first: Slot | None = None) -> None:
        b, s = self.bridge, self.slots[slot]
        if not b:
            self._remember_unsaved(slot, save_first)
        elif s.data is not None:
            def job() -> None:
                self._save_from_bridge(b, slot, save_first)
                b.load(slot, bytes(s.data))
            self._jobs.put(lambda: self._safe(job, f"load slot {slot + 1}"))

    def _send_remove(self, slot: int, save_first: Slot | None = None) -> None:
        """Take a figure off the Wii's portal. `save_first` is the figure that was there: what the
        game last wrote to it is read back from the Wii and saved before it goes, so progress
        whose write events were lost (a Wi-Fi stall or drop) still reaches its file."""
        b = self.bridge
        if not b:
            self._remember_unsaved(slot, save_first)
            return
        def job() -> None:
            self._save_from_bridge(b, slot, save_first)
            b.remove(slot)
        self._jobs.put(lambda: self._safe(job, f"remove slot {slot + 1}"))

    def _remember_unsaved(self, slot: int, s: Slot | None) -> None:
        """Not connected: the Wii may hold newer data for this figure. Read it at the next sync."""
        if s is not None and s.path is not None and s.data is not None:
            self._unsaved.setdefault(slot, s)

    def _save_from_bridge(self, b, slot: int, s: Slot | None) -> None:
        """(Job thread.) Keep what the game last wrote to `slot` if it belongs to figure `s`."""
        if s is None or s.path is None or s.data is None:
            return
        loaded, data = b.read(slot)
        mine = bytes(s.data)
        if not loaded or len(data) != len(mine) or F.read_ids(data) != F.read_ids(mine) or data[:4] != mine[:4]:
            return
        if data == mine:
            return
        s.data[:] = data
        s.dirty = True
        s.last_write = 0
        name = s.info.name if s.info else s.path.name
        def done() -> None:
            self._flush(s)
            self.log(f"Saved {name}'s latest progress from the Wii to {s.path.name}")
            self._emit("slots")
        self._post(done)

    def _safe(self, fn, what: str = "") -> None:
        try:
            fn()
        except Exception as e:
            self._post(lambda e=e: self.log(f"Bridge error{(' (' + what + ')') if what else ''}: {e}"))

    # ------------------------------------------------------------ events
    def _on_event(self, t: int, p: bytes) -> None:
        if t == -1:
            if self.want_wifi:
                if self.bridge is None:
                    return  # already handled
                self.drops += 1
                up = time.monotonic() - self._connected_at
                reason = p.decode(errors="replace") or "connection closed"
                self.log(f"Wi-Fi link to the Wii dropped after {up:.0f} s ({reason}); reconnecting… "
                         f"[drop {self.drops} this session]")
                self.disconnect(user=False, quiet=True)
                self._drop_at = time.monotonic()
                self._retry_n = 0
                self._schedule_retry()
            else:
                self.log(f"Lost connection to bridge: {p.decode(errors='replace')}")
                self.disconnect()
        elif t == L.MSG_EV_WRITE and len(p) >= 18:
            slot, block, data = p[0], p[1], p[2:18]
            s = self.slots[slot]
            if s.data is not None:
                s.data[block * 16 : block * 16 + 16] = data
                s.dirty = True
                s.writes += 1
                s.last_write = time.monotonic()
                self._emit("slots")
        elif t == L.MSG_EV_LED and len(p) >= 4:
            side, rgb = p[0], (p[1], p[2], p[3])
            if side in (0, 1):
                self.leds["right"] = rgb
            if side in (1, 2):
                self.leds["left"] = rgb
            if side == 3:
                self.leds["trap"] = rgb
            self._emit("leds")
        elif t == L.MSG_EV_USB:
            self.usb_state = p[0]
            if self.info and self.info.is_wii:
                self.log("Game opened the portal" if p[0] == 1 else "Game closed the portal")
            else:
                self.log(f"Wii USB: {L.USB_STATES.get(p[0], p[0])}")
            self._emit("status")
        elif t == L.MSG_EV_ACTIVE:
            self.active = bool(p[0])
            self.log("Game activated the portal" if self.active else "Game deactivated the portal")
            self._emit("status")
        elif t == L.MSG_EV_LOG:
            self.log("Wii: " + p.decode("utf-8", errors="replace"))
        elif t == L.MSG_EV_CMD:
            c = chr(p[0]) if 32 <= p[0] < 127 else "?"
            self.log(f"game → portal: '{c}' {p.hex(' ')}")
        elif t == L.MSG_EV_BOOT:
            self.log("Bridge restarted; re-sending figures")
            self.usb_state, self.active = 0, False
            self._emit("status")
            if self.bridge:
                self._jobs.put(lambda: self._sync_job(0))

    # ------------------------------------------------------------ status text
    def status_summary(self) -> dict:
        """Human-readable connection state for the UI."""
        if self.bridge and self.info:
            if self.demo:
                link = ("Demo (simulated)", "warn")
            elif self.info.is_wii:
                extra = f" · {self.drops} drop{'s' if self.drops != 1 else ''}" if self.drops else ""
                link = (f"Wii over Wi-Fi · module {self.info.fw_version}{extra}", "ok")
            else:
                link = (f"Pico bridge · firmware {self.info.fw_version}", "ok")
            if self.info.is_wii:
                game = ("Game has the portal open", "ok") if self.usb_state == 1 else ("Waiting for the game", "warn")
            else:
                game = ("Plugged into the Wii", "ok") if self.usb_state == 1 else ("Not plugged into the Wii", "warn")
            portal = ("Portal active", "ok") if self.active else ("Portal idle", "idle")
        elif self.want_wifi or self.connecting:
            if self.want_wifi:
                waiting = ("Looking for the Wii…" if self.wii_find == FIND_AUTO
                           else f"Waiting for the Wii at {self.wii_ip}…")
                link = ("Reconnecting to the Wii…" if self.drops and self._retry_n < 6 else waiting, "busy")
            else:
                link = ("Connecting…", "busy")
            game = ("", "idle")
            portal = ("", "idle")
        else:
            link, game, portal = ("Not connected", "bad"), ("", "idle"), ("", "idle")
        return {"link": link, "game": game, "portal": portal}

    def close(self) -> None:
        """App exit. Figures on the portal are taken off first (as if lifted from a real portal),
        each saved from the Wii's copy on the way, so the game never keeps a figure the app has
        stopped saving. Waits at most a few seconds for that."""
        self._retry_at = 0.0
        if self.bridge and any(s.path and s.placed for s in self.slots):
            self.log("Closing: taking the figures off the portal")
            self.lift_all()
            done = threading.Event()
            self._jobs.put(done.set)
            deadline = time.monotonic() + 5
            while not done.is_set() and time.monotonic() < deadline:
                self.pump()
                time.sleep(0.02)
            self.pump()
        self.flush_all()
        self._save_slot_settings()
        if self.bridge:
            self.bridge.close()
