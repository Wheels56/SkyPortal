"""Skylander figure dumps: loading, identification and creation of blank figures.

A figure is a 1 KiB MIFARE Classic 1K image (64 blocks x 16 bytes). The portal
just serves raw blocks; the game handles the encryption, so dumps are used
exactly as stored on the tag (the common .sky / .bin / .dmp format, which is
also what Dolphin and RPCS3 use).

Blank-figure creation follows Dolphin's SkylanderFigure::Create.

Identifying a figure follows Core of Light (github.com/tsapZ/SkylandersCoreOfLight and its library
github.com/tsapZ/skylanders-portal, both MIT): the toy id is the little-endian word at 0x10 and its
variant the one at 0x1C; the catalogue entry with both is the figure, and a variant the catalogue
doesn't list is shown as the plainest released version of its character. A trap also says which
villain it holds (from its save data, as Core of Light reads it).
"""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

FIGURE_SIZE = 1024
BLOCK_SIZE = 16
FIGURE_EXTENSIONS = (".sky", ".bin", ".dmp", ".dump")


@dataclass(frozen=True)
class FigureInfo:
    figure_id: int
    variant: int
    name: str
    game: str = ""
    element: str = ""
    kind: str = ""
    category: str = ""       # Core of Light's catalogue category ("Cores", "Chase Variants", "Traps"...)
    badge: str = ""          # what version of the character it is ("Series 2", "LightCore", "Chase"...)
    exact: bool = True       # False: a variant the catalogue doesn't list (shown as its plainest version)
    villain: str = ""        # a trap: the villain it holds
    character: str = ""      # whose figure it is ("Chop Chop" for "Legendary Chop Chop"): variants share it

    @property
    def group(self) -> str:
        """The name its variants are grouped under."""
        return self.character or self.name.split(" (")[0]

    @property
    def known(self) -> bool:
        return bool(self.game)

    @property
    def gear(self) -> bool:
        """Traps, items and vehicles: they go on the small portal, not a player's spot."""
        return self.kind in GEAR_KINDS


GAME_NAMES = {
    "SpyrosAdv": "Spyro's Adventure",
    "Giants": "Giants",
    "SwapForce": "Swap Force",
    "TrapTeam": "Trap Team",
    "Superchargers": "SuperChargers",
    "Imaginators": "Imaginators",
}
GEAR_KINDS = {"Trap", "Item", "Vehicle", "Trophy"}


@lru_cache(maxsize=1)
def _catalogue() -> dict[tuple[int, int], FigureInfo]:
    """Every figure the catalogue knows, unreleased ones included (they only ever stand in)."""
    path = Path(__file__).with_name("figure_db.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    db = {}
    for row in raw["figures"]:
        fid, var, name, game, element, kind = row[:6]
        category, badge = (row[6], row[7]) if len(row) > 7 else ("", "")
        character = row[8] if len(row) > 8 else ""
        db[(fid, var)] = FigureInfo(fid, var, name, game, element, kind, category, badge, character=character)
    return db


@lru_cache(maxsize=1)
def figure_db() -> dict[tuple[int, int], FigureInfo]:
    """The released figures, by (id, variant)."""
    return {k: f for k, f in _catalogue().items() if f.category != "Unreleased"}


def all_figures() -> list[FigureInfo]:
    return sorted(figure_db().values(), key=lambda f: (f.name.lower(), f.variant))


def find_figure(figure_id: int, variant: int) -> tuple[FigureInfo | None, bool]:
    """The catalogue entry for a toy: (entry, exact). Not listed with this variant: the plainest
    version of the character, as Core of Light picks it: released before unreleased, then the
    lowest variant without its high "game" nibble (no LightCore, alternate deco or series bits:
    Jet-Vac 0x1000 before the Legendary 0x1403), then the lowest variant."""
    cat = _catalogue()
    hit = cat.get((figure_id, variant))
    if hit is not None:
        return hit, True
    same = [f for (fid, _v), f in cat.items() if fid == figure_id]
    if not same:
        return None, False
    return min(same, key=lambda f: (f.category == "Unreleased", f.variant & 0x0FFF, f.variant)), False


# --- checksums / keys -------------------------------------------------------

def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def _crc48(data: bytes) -> int:
    poly = 0x42F0E1EBA9EA3693
    crc = 2 * 2 * 3 * 1103 * 12868356821
    for b in data:
        crc ^= b << 40
        for _ in range(8):
            crc = ((crc << 1) ^ poly) if crc & (1 << 47) else (crc << 1)
            crc &= 0xFFFFFFFFFFFFFFFF
    return crc & 0xFFFFFFFFFFFF


def key_a(sector: int, uid: bytes) -> int:
    """MIFARE key A for a sector, as derived by the games from the tag UID."""
    if sector == 0:
        return 73 * 2017 * 560381651
    be = _crc48(bytes(uid[:4]) + bytes([sector]))
    # byte-swap the 48-bit value
    return int.from_bytes(be.to_bytes(6, "big"), "little")


# --- figure data helpers ----------------------------------------------------

def read_ids(data: bytes) -> tuple[int, int]:
    figure_id = data[0x10] | (data[0x11] << 8)
    variant = data[0x1C] | (data[0x1D] << 8)
    return figure_id, variant


def uid_of(data: bytes) -> str:
    return data[0:4].hex().upper()


def identify(data: bytes) -> FigureInfo:
    fid, var = read_ids(data)
    entry, exact = find_figure(fid, var)
    if entry is None:
        return FigureInfo(fid, var, f"Unknown figure {fid} / {var:04X}", exact=False)
    villain = trap_villain(data) if entry.kind == "Trap" else ""
    if exact:
        return replace(entry, villain=villain) if villain else entry
    # A variant the catalogue doesn't list (an emulator's own figure, a later print): its
    # character's plainest version stands in, keeping the toy's real variant.
    base = entry.name.split(" (")[0]
    return replace(entry, variant=var, name=f"{base} (variant {var:04X})", exact=False, villain=villain)


# --- traps ----------------------------------------------------------------
# Which villain a trap holds, as Core of Light reads it (src/portal/trap_villain.cpp). A trap has
# two save areas (the 21 data blocks of sectors 2-8 and 9-15); the game writes the one it didn't
# write last, and byte 9 counts up. In the current area, byte 16 is the villain's id, and byte 0
# with byte 7 tell its variant form.
TRAP_VILLAINS = {
    1: "Chompy Mage", 2: "Dr. Krankcase", 3: "Wolfgang", 4: "Chef Pepper Jack", 5: "Nightshade", 6: "Luminous",
    7: "Golden Queen", 8: "Dreamcatcher", 9: "Gulper", 10: "Kaos", 11: "Cuckoo Clocker", 12: "Buzzer Beak",
    13: "Shield Shredder", 14: "Cross Crow", 15: "Bone Chompy", 16: "Brawl and Chain", 17: "Bomb Shell",
    18: "Masker Mind", 19: "Chill Bill", 20: "Sheep Creep", 21: "Shrednaught", 22: "Chomp Chest",
    23: "Broccoli Guy", 24: "Rage Mage", 25: "Lob Goblin", 26: "Chompy", 27: "Fisticuffs", 28: "Trolling Thunder",
    29: "Hood Sickle", 30: "Bruiser Cruiser", 31: "Brawlrus", 32: "Tussle Sprout", 33: "Krankenstein",
    34: "Scrap Shooter", 35: "Slobber Trap", 36: "Grinnade", 37: "Bad Juju", 38: "Blaster-Tron",
    39: "Tae Kwon Crow", 40: "Pain-Yatta", 41: "Smoke Scream", 42: "Eye Five", 43: "Grave Clobber",
    44: "Threatpack", 45: "Mab Lobs", 46: "Eye Scream",
}
TRAP_VILLAIN_VARIANTS = {13: "Riot Shield Shredder", 16: "Outlaw Brawl and Chain", 21: "Steampunk Shrednaught",
                         23: "Steamed Broccoli Guy", 25: "Rebel Lob Goblin", 32: "Red Hot Tussle Sprout"}


def _trap_area_blocks(area: int) -> list[int]:
    out, b = [], 8 if area == 0 else 36
    while len(out) < 21:
        if b % 4 != 3:
            out.append(b)
        b += 1
    return out


def trap_villain(data: bytes) -> str:
    """The villain a trap holds ("" for none, or if its save data can't be read)."""
    fid, _var = read_ids(data)
    if not 210 <= fid <= 220:
        return ""
    from .figstats import decrypt_figure  # (figstats imports this module)

    plain = decrypt_figure(data)
    areas = []
    for area in (0, 1):
        blocks = _trap_area_blocks(area)
        raw = b"".join(bytes(data[b * 16:b * 16 + 16]) for b in blocks)
        a = b"".join(plain[b * 16:b * 16 + 16] for b in blocks)
        head = bytearray(a[:16])
        head[14:16] = bytes([0x05, 0x00])
        ok = any(raw) and (int.from_bytes(a[14:16], "little") == crc16_ccitt(bytes(head))
                           and int.from_bytes(a[12:14], "little") == crc16_ccitt(a[16:64])
                           and int.from_bytes(a[10:12], "little") == crc16_ccitt(a[64:336]))
        areas.append(a if ok else None)
    a, b = areas
    if a is None and b is None:
        return ""
    cur = b if (b is not None and (a is None or (a[9] + 1) & 0xFF == b[9])) else a
    vid = cur[16]
    if vid == 0:
        return ""
    if cur[0] == 1 and cur[7] == vid and vid in TRAP_VILLAIN_VARIANTS:
        return TRAP_VILLAIN_VARIANTS[vid]
    return TRAP_VILLAINS.get(vid, f"villain {vid}")


def header_checksum_ok(data: bytes) -> bool:
    stored = data[0x1E] | (data[0x1F] << 8)
    return crc16_ccitt(bytes(data[0:0x1E])) == stored


def load_figure_file(path: str | os.PathLike) -> bytes:
    raw = Path(path).read_bytes()
    if len(raw) < FIGURE_SIZE:
        raise ValueError(f"{Path(path).name}: {len(raw)} bytes; a figure dump must be {FIGURE_SIZE} bytes")
    return raw[:FIGURE_SIZE]


def save_figure_file(path: str | os.PathLike, data: bytes) -> None:
    """Atomically replace the figure file (keeps any trailing bytes the file had)."""
    path = Path(path)
    tail = b""
    if path.exists():
        old = path.read_bytes()
        tail = old[FIGURE_SIZE:]
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(bytes(data[:FIGURE_SIZE]) + tail)
    os.replace(tmp, path)


def create_figure(figure_id: int, variant: int, uid: bytes | None = None) -> bytes:
    """Create a blank (never played) figure, exactly like Dolphin does."""
    d = bytearray(FIGURE_SIZE)
    # Sector trailer access bits
    d[0x36:0x3A] = (0x690F0F0F).to_bytes(4, "little")
    for sector in range(1, 16):
        off = sector * 0x40 + 0x36
        d[off:off + 4] = (0x69080F7F).to_bytes(4, "little")
    uid = bytes(uid) if uid else secrets.token_bytes(4)
    d[0:4] = uid[:4]
    d[4] = d[0] ^ d[1] ^ d[2] ^ d[3]  # BCC
    d[5], d[6] = 0x81, 0x01           # ATQA
    d[7] = 0x0F                       # SAK
    d[0x10:0x12] = figure_id.to_bytes(2, "little")
    d[0x1C:0x1E] = variant.to_bytes(2, "little")
    d[0x1E:0x20] = crc16_ccitt(bytes(d[0:0x1E])).to_bytes(2, "little")
    for sector in range(16):
        key = key_a(sector, d[0:4])
        off = sector * 64 + 48
        for j in range(6):
            d[off + (5 - j)] = (key >> (j * 8)) & 0xFF
    return bytes(d)


def safe_filename(name: str) -> str:
    keep = "".join(c if c.isalnum() or c in " -_()'." else "_" for c in name).strip()
    return keep or "figure"
