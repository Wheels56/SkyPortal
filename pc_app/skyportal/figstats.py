"""Read-only decoding of a figure's saved data (nickname, money, hero level...).

Skylander figures encrypt their data blocks with AES-128, using a per-block key
derived from public data: MD5(block 0 + block 1 + block index + the string
" Copyright (C) 2010 Activision. All Rights Reserved. "). Field offsets follow
Dolphin's SkylanderFigure::GetData. Nothing here writes to figures.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from . import figures as F

# --- minimal AES-128 (decrypt + encrypt for tests) ---------------------------
_SBOX = [0] * 256
_INV = [0] * 256


def _init_tables() -> None:
    p = q = 1
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)  # p *= 3
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09  # q /= 3
        x = q ^ (q << 1 | q >> 7) ^ (q << 2 | q >> 6) ^ (q << 3 | q >> 5) ^ (q << 4 | q >> 4)
        x = (x ^ 0x63) & 0xFF
        _SBOX[p] = x
        _INV[x] = p
        if p == 1:
            break
    _SBOX[0] = 0x63
    _INV[0x63] = 0


_init_tables()


def _xt(a: int) -> int:
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _mul(a: int, b: int) -> int:
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xt(a)
        b >>= 1
    return r


def _expand(key: bytes) -> list[list[int]]:
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    rcon = 1
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [_SBOX[b] for b in t[1:] + t[:1]]
            t[0] ^= rcon
            rcon = _xt(rcon)
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [sum(w[r * 4:r * 4 + 4], []) for r in range(11)]


def aes128_decrypt_block(key: bytes, block: bytes) -> bytes:
    rk = _expand(key)
    s = [block[i] ^ rk[10][i] for i in range(16)]
    for rnd in range(9, -1, -1):
        s = [s[(i - 4 * (i % 4)) % 16] for i in range(16)]  # inverse shift rows
        s = [_INV[b] for b in s]
        s = [s[i] ^ rk[rnd][i] for i in range(16)]
        if rnd:
            out = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                out += [_mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9),
                        _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13),
                        _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11),
                        _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)]
            s = out
    return bytes(s)


def aes128_encrypt_block(key: bytes, block: bytes) -> bytes:
    rk = _expand(key)
    s = [block[i] ^ rk[0][i] for i in range(16)]
    for rnd in range(1, 11):
        s = [_SBOX[b] for b in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]  # shift rows
        if rnd != 10:
            out = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                out += [_mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3],
                        a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3],
                        a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3),
                        _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)]
            s = out
        s = [s[i] ^ rk[rnd][i] for i in range(16)]
    return bytes(s)


# --- figure crypto -----------------------------------------------------------
_HASH_CONST = b" Copyright (C) 2010 Activision. All Rights Reserved. "


def _block_key(data: bytes, block: int) -> bytes:
    return hashlib.md5(bytes(data[0:0x20]) + bytes([block]) + _HASH_CONST).digest()


def _is_plain_block(block: int) -> bool:
    return block < 8 or (block + 1) % 4 == 0  # header blocks and sector trailers


def decrypt_figure(data: bytes) -> bytes:
    out = bytearray(data[:F.FIGURE_SIZE])
    for b in range(64):
        chunk = bytes(data[b * 16:b * 16 + 16])
        if _is_plain_block(b) or not any(chunk):
            continue
        out[b * 16:b * 16 + 16] = aes128_decrypt_block(_block_key(data, b), chunk)
    return bytes(out)


def encrypt_figure(plain: bytes) -> bytes:
    out = bytearray(plain[:F.FIGURE_SIZE])
    for b in range(64):
        if _is_plain_block(b):
            continue
        out[b * 16:b * 16 + 16] = aes128_encrypt_block(_block_key(plain, b), bytes(plain[b * 16:b * 16 + 16]))
    return bytes(out)


TOY_CODE_CHARS = "23456789BCDFGHJKLMNPQRSTVWXYZ"


def toy_code(code: int) -> str:
    if code == 0:
        return ""
    digits = []
    for _ in range(10):
        digits.append(code % 29)
        code //= 29
    s = "".join(TOY_CODE_CHARS[d] for d in reversed(digits))
    return s[:5] + "-" + s[5:]


@dataclass
class FigureStats:
    nickname: str
    money: int
    hero_level: int
    playtime_s: int
    last_placed: str
    toy_code: str

    @property
    def playtime(self) -> str:
        h, rem = divmod(self.playtime_s, 3600)
        m = rem // 60
        return f"{h} h {m:02d} min" if h else f"{m} min"


CHARACTER_KINDS = {"Skylander", "Giant", "Swapper", "TrapMaster", "Mini"}


def read_stats(data: bytes) -> FigureStats | None:
    """Decode a character figure's saved progress, or None for items/traps/vehicles."""
    info = F.identify(data)
    if info.kind not in CHARACTER_KINDS:
        return None
    d = decrypt_figure(data)
    if not any(d[0x80:0x80 + 0x40 * 4]) and not any(d[0x240:0x240 + 0x40 * 4]):
        return FigureStats("", 0, 0, 0, "never", toy_code(int.from_bytes(d[0x14:0x1C], "little")))
    area = 0x80 if (d[0x89] + 1) & 0xFF != d[0x249] else 0x240

    def u16(o):
        return int.from_bytes(d[area + o:area + o + 2], "little")

    nick_raw = bytes(d[area + 0x20:area + 0x30]) + bytes(d[area + 0x40:area + 0x50])
    nickname = nick_raw.decode("utf-16-le", errors="ignore").split("\0")[0].strip()
    mi, hr, day, mon = d[area + 0x50], d[area + 0x51], d[area + 0x52], d[area + 0x53]
    year = u16(0x54)
    placed = f"{year:04d}-{mon:02d}-{day:02d} {hr:02d}:{mi:02d}" if year and 1 <= mon <= 12 else "never"
    playtime = int.from_bytes(d[area + 0x05:area + 0x09], "little")
    if u16(0x03) > 65000 or playtime > 100_000 * 3600:
        return None  # not plausible: data area unreadable or corrupted
    return FigureStats(
        nickname=nickname,
        money=u16(0x03),
        hero_level=u16(0x5A),
        playtime_s=int.from_bytes(d[area + 0x05:area + 0x09], "little"),
        last_placed=placed,
        toy_code=toy_code(int.from_bytes(d[0x14:0x1C], "little")),
    )
