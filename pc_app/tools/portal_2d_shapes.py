"""Portal shape variations (2D design sheet, not wired into the app), after the
user's sketch, seen from the low three-quarter angle ("C").

The wall and the buttresses have the sketch's depth: at the bottom they slope in
toward the middle, then a ledge juts back out and the wall rises straight up.
The buttresses are a darker stone than the walls. Two greys per stone, ink
outlines, steel points, a milky-white floor with a moulded swirl.

    python tools/portal_2d_shapes.py <out dir>
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QGuiApplication, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)

WALL = (QColor("#bcc0c5"), QColor("#7d8187"))       # walls and bricks: lit, shade
BUTT = (QColor("#8a8e94"), QColor("#555960"))       # buttresses: a darker stone
MORTAR = QColor("#3a3d42")
INK = QColor("#202226")
FLOOR = ("#f4f4f1", "#e6e6e2", "#cfcfcb")
METAL = ("#f3f5f8", "#c4cad2", "#8d949e", "#5d636c")

_L = (-0.6, 0.45, 0.66)  # light from the upper left, a little toward the viewer
_n = math.sqrt(sum(x * x for x in _L))
L = tuple(x / _n for x in _L)


def tone(stone, nx, ny, nz, bias=0.0):
    return stone[0] if nx * L[0] + ny * L[1] + nz * L[2] > 0.18 + bias else stone[1]


class View:
    def __init__(self, w, h, shape, elev=16.0, spin=8.0):
        e = math.radians(elev)
        self.tilt, self.hk, self.spin = math.sin(e), math.cos(e), math.radians(spin)
        self.R = w * 0.36
        self.ry = self.R * self.tilt
        self.cx = w / 2
        self.H = self.R * shape["height"]
        self.base = h * 0.62 + self.H * self.hk * 0.25

    def pt(self, a, r, z):
        a += self.spin
        return QPointF(self.cx + self.R * r * math.cos(a), self.base + self.ry * r * math.sin(a) - z * self.hk)

    def depth(self, a):
        return math.sin(a + self.spin)

    def normal(self, a, outward=True):
        a += self.spin
        s = 1 if outward else -1
        return s * math.cos(a), s * math.sin(a)


def poly(pts):
    path = QPainterPath(pts[0])
    for q in pts[1:]:
        path.lineTo(q)
    path.closeSubpath()
    return path


def fill(p, path, color, width=1.3):
    p.setPen(QPen(INK, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(color)
    p.drawPath(path)


def band(v, a0, a1, r0, z0, r1, z1, steps=8):
    """A face from angle a0 to a1: radius r0 at height z0 up to radius r1 at z1 (sloped if r0 != r1)."""
    top = [v.pt(a0 + (a1 - a0) * k / steps, r1, z1) for k in range(steps + 1)]
    bot = [v.pt(a0 + (a1 - a0) * k / steps, r0, z0) for k in range(steps, -1, -1)]
    return top, bot


def face_normal(v, a, r0, z0, r1, z1, outward=True):
    """Normal of a (possibly sloped) face: leans down when the bottom is further in."""
    nx, ny = v.normal(a, outward)
    dr = (r1 - r0) * v.R * (1 if outward else -1)
    dz = max(1e-6, z1 - z0)
    k = math.hypot(dz, dr)
    return nx * dz / k, ny * dz / k, -dr / k


FLAT = {"on": False}


def chamfered(p, v, stone, a0, a1, r0, z0, r1, z1, outward=True, bevel=0.16):
    """A block face with a chamfer all round: four angled facets round a flat centre
    (or one flat face when the shape asks for flat stones)."""
    if FLAT["on"]:
        plain(p, v, stone, a0, a1, r0, z0, r1, z1, outward, steps=8)
        return
    am = (a0 + a1) / 2
    nx, ny, nz = face_normal(v, am, r0, z0, r1, z1, outward)
    da, dz = (a1 - a0) * bevel * 0.6, (z1 - z0) * bevel
    inset = 0.012 * (1 if outward else -1)
    o_top, o_bot = band(v, a0, a1, r0, z0, r1, z1)
    ri0 = r0 + (r1 - r0) * bevel - inset
    ri1 = r1 - (r1 - r0) * bevel - inset
    i_top, i_bot = band(v, a0 + da, a1 - da, ri0, z0 + dz, ri1, z1 - dz)
    tx, ty = -ny, nx
    fill(p, poly(o_top + i_top[::-1]), tone(stone, nx * 0.6, ny * 0.6, 0.8))
    fill(p, poly(o_bot + i_bot[::-1]), tone(stone, nx * 0.6, ny * 0.6, -0.8))
    fill(p, poly([o_top[0], i_top[0], i_bot[-1], o_bot[-1]]), tone(stone, nx * 0.6 - tx * 0.8, ny * 0.6 - ty * 0.8, 0))
    fill(p, poly([o_top[-1], i_top[-1], i_bot[0], o_bot[0]]), tone(stone, nx * 0.6 + tx * 0.8, ny * 0.6 + ty * 0.8, 0))
    fill(p, poly(i_top + i_bot), tone(stone, nx, ny, nz))


def plain(p, v, stone, a0, a1, r0, z0, r1, z1, outward=True, steps=4, bias=0.0):
    nx, ny, nz = face_normal(v, (a0 + a1) / 2, r0, z0, r1, z1, outward)
    top, bot = band(v, a0, a1, r0, z0, r1, z1, steps)
    fill(p, poly(top + bot), tone(stone, nx, ny, nz, bias), 1.1)


def ring_top(p, v, stone, a0, a1, rin, rout, z, steps=8):
    outer = [v.pt(a0 + (a1 - a0) * k / steps, rout, z) for k in range(steps + 1)]
    inner = [v.pt(a0 + (a1 - a0) * k / steps, rin, z) for k in range(steps, -1, -1)]
    fill(p, poly(outer + inner), stone[0])


def pyramid(p, v, am, half, r0, r1, z, height):
    a0, a1 = am - half, am + half
    c = [v.pt(a0, r1, z), v.pt(a1, r1, z), v.pt(a1, r0, z), v.pt(a0, r0, z)]
    apex = v.pt(am, (r0 + r1) / 2, z + height)
    nx, ny = v.normal(am)
    tx, ty = -ny, nx
    faces = [((c[0], c[1]), (nx, ny)), ((c[1], c[2]), (tx, ty)), ((c[2], c[3]), (-nx, -ny)), ((c[3], c[0]), (-tx, -ty))]
    faces.sort(key=lambda f: f[1][1])
    for (q0, q1), (fx, fy) in faces:
        lit = fx * L[0] + fy * L[1] + 0.62 * L[2]
        g = QLinearGradient(q0, apex)
        if lit > 0.45:
            g.setColorAt(0.0, QColor(METAL[1]))
            g.setColorAt(0.55, QColor(METAL[0]))
            g.setColorAt(1.0, QColor(METAL[1]))
        elif lit > 0.1:
            g.setColorAt(0.0, QColor(METAL[2]))
            g.setColorAt(1.0, QColor(METAL[1]))
        else:
            g.setColorAt(0.0, QColor(METAL[3]))
            g.setColorAt(1.0, QColor(METAL[2]))
        p.setPen(QPen(INK, 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(g)
        p.drawPath(poly([q0, q1, apex]))


def swirl_floor(p, v, rin, z):
    floor = QPainterPath()
    floor.addEllipse(QRectF(v.cx - v.R * rin, v.base - z * v.hk - v.ry * rin, 2 * v.R * rin, 2 * v.ry * rin))
    p.save()
    p.translate(v.cx, v.base - z * v.hk)
    p.scale(1.0, v.tilt)
    fg = QRadialGradient(QPointF(-v.R * 0.15, -v.R * 0.2), v.R * rin * 1.15)
    fg.setColorAt(0.0, QColor(FLOOR[0]))
    fg.setColorAt(0.75, QColor(FLOOR[1]))
    fg.setColorAt(1.0, QColor(FLOOR[2]))
    p.setPen(Qt.NoPen)
    p.setBrush(fg)
    p.drawEllipse(QPointF(0, 0), v.R * rin, v.R * rin)
    rr = v.R * rin
    for arm in range(5):
        path = QPainterPath()
        for k in range(120):
            t = k / 119
            r = rr * (0.04 + 0.9 * t)
            a = 2 * math.pi * arm / 5 + 3.4 * t + 0.25 * math.sin(t * 9 + arm)
            q = QPointF(math.cos(a) * r, math.sin(a) * r)
            path.moveTo(q) if k == 0 else path.lineTo(q)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(150, 150, 145, 55), rr * 0.05, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path.translated(rr * 0.012, rr * 0.016))
        p.setPen(QPen(QColor(255, 255, 255, 120), rr * 0.035, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    p.restore()
    p.setPen(QPen(INK, 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawPath(floor)


def render(shape, w=1200, h=760):
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    bg = QRadialGradient(QPointF(w / 2, h * 0.45), w * 0.75)
    bg.setColorAt(0.0, QColor("#34373d"))
    bg.setColorAt(1.0, QColor("#17181b"))
    p.fillRect(0, 0, w, h, bg)
    v = View(w, h, shape)
    FLAT["on"] = shape.get("flat", False)
    H = v.H
    top_h = v.R * shape["top_course"]
    lt = H - top_h                   # where the ledge is
    ledge = shape["ledge"]           # how far the ledge juts past the sloped band
    batter = shape["batter"]         # how far the bottom slopes in toward the middle
    rin = 0.84
    z_floor = H - top_h * 0.45
    r_band_top = 1.0 - ledge
    r_band_bot = r_band_top - batter
    n_p = shape["buttresses"]
    p_half = shape["butt_width"] / 2
    p_out = 1.0 + shape["butt_proud"]
    p_top = H + v.R * shape["butt_extra"]
    p_ang = [0.2 + 2 * math.pi * k / n_p for k in range(n_p)]
    gap = 0.006
    rows = shape["rows"]

    # shadow on the ground
    p.save()
    p.translate(v.cx, v.base)
    p.scale(1.0, v.tilt)
    sh = QRadialGradient(QPointF(0, 0), v.R * 1.25)
    sh.setColorAt(0.75, QColor(0, 0, 0, 150))
    sh.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(sh)
    p.drawEllipse(QPointF(0, 0), v.R * 1.25, v.R * 1.25)
    p.restore()

    # mortar behind everything, so no joint ever shows the background
    full = (0.0, 2 * math.pi)
    back = (math.pi - v.spin, 2 * math.pi - v.spin)
    front = (-v.spin, math.pi - v.spin)

    def backing(path):
        p.setPen(Qt.NoPen)
        p.setBrush(MORTAR)
        p.drawPath(path)
    t1, b1 = band(v, *back, rin, z_floor, rin, H, 64)
    backing(poly(t1 + b1))
    swirl_floor(p, v, rin, z_floor)
    outer = [v.pt(full[0] + (full[1] - full[0]) * k / 128, 1.0, H) for k in range(129)]
    inner = [v.pt(full[0] + (full[1] - full[0]) * k / 128, rin, H) for k in range(128, -1, -1)]
    p.setPen(Qt.NoPen)
    p.setBrush(MORTAR)
    p.drawPath(poly(outer + inner))
    t1, b1 = band(v, *front, r_band_bot, 0, r_band_top, lt, 64)
    backing(poly(t1 + b1))
    t1, b1 = band(v, *front, 1.0, lt, 1.0, H, 64)
    backing(poly(t1 + b1))

    items = []
    # the big blocks: they fill each span between two buttresses exactly
    for k, pa in enumerate(p_ang):
        start = pa + p_half
        end = p_ang[(k + 1) % n_p] - p_half + (2 * math.pi if k == n_p - 1 else 0)
        m = max(2, round((end - start) / shape["block_span"]))
        for q in range(m):
            a0 = start + (end - start) * q / m + gap
            a1 = start + (end - start) * (q + 1) / m - gap
            am = (a0 + a1) / 2
            d = v.depth(am)

            def block(a0=a0, a1=a1, d=d):
                if d < 0:
                    chamfered(p, v, WALL, a0, a1, rin, z_floor, rin, H, outward=False, bevel=0.13)
                if d >= -0.2:  # close the wall's ends where the ring turns away from us
                    chamfered(p, v, WALL, a0, a1, 1.0, lt, 1.0, H)
                ring_top(p, v, WALL, a0, a1, rin, 1.0, H)
            items.append((d, block))
            # the sloped band of bricks below the ledge, in courses
            if d >= 0:
                n_b = max(2, round((a1 - a0) / shape["brick_span"]))
                zb = lt / rows
                for j in range(rows):
                    off = 0.5 if j % 2 else 0.0
                    for b in range(n_b + 1):
                        ba0 = a0 + (a1 - a0) * max(0.0, (b - off) / n_b)
                        ba1 = a0 + (a1 - a0) * min(1.0, (b + 1 - off) / n_b)
                        if ba1 - ba0 < 0.01:
                            continue

                        def brick(ba0=ba0, ba1=ba1, j=j):
                            z0, z1 = j * zb + 0.8, (j + 1) * zb - 0.8
                            r0 = r_band_bot + (r_band_top - r_band_bot) * (z0 / lt)
                            r1 = r_band_bot + (r_band_top - r_band_bot) * (z1 / lt)
                            # under the ledge the bricks are in shade unless squarely in the light
                            plain(p, v, WALL, ba0 + gap * 0.6, ba1 - gap * 0.6, r0, z0, r1, z1, steps=3,
                                  bias=0.22 if j == rows - 1 else 0.12)
                        items.append((d - 0.01, brick))
    # the buttresses: darker stone, same undercut-and-ledge profile, steel points on top
    for k, pa in enumerate(p_ang):
        d = v.depth(pa)

        def butt(pa=pa, d=d):
            a0, a1 = pa - p_half, pa + p_half
            nx, ny = v.normal(pa)
            tx, ty = -ny, nx
            pb_top = p_out - ledge
            pb_bot = pb_top - batter
            if d >= 0:
                for a_side, s in ((a0, -1), (a1, 1)):  # the side turned toward us, following the profile
                    if ty * s > -0.25:
                        prof_out = [v.pt(a_side, pb_bot, 0), v.pt(a_side, pb_top, lt), v.pt(a_side, p_out, lt),
                                    v.pt(a_side, p_out, p_top)]
                        prof_in = [v.pt(a_side, rin, p_top), v.pt(a_side, 1.0, lt), v.pt(a_side, r_band_top, lt),
                                   v.pt(a_side, r_band_bot, 0)]
                        fill(p, poly(prof_out + prof_in), tone(BUTT, tx * s, ty * s, 0))
                chamfered(p, v, BUTT, a0, a1, pb_bot, 0, pb_top, lt, bevel=0.1)
                chamfered(p, v, BUTT, a0, a1, p_out, lt, p_out, p_top, bevel=0.14)
            else:
                for a_side, s in ((a0, -1), (a1, 1)):
                    if ty * s > -0.25:
                        fill(p, poly([v.pt(a_side, rin - 0.04, p_top), v.pt(a_side, p_out, p_top),
                                      v.pt(a_side, p_out, z_floor), v.pt(a_side, rin - 0.04, z_floor)]),
                             tone(BUTT, tx * s, ty * s, 0))
                chamfered(p, v, BUTT, a0, a1, rin - 0.04, z_floor, rin - 0.04, p_top, outward=False, bevel=0.12)
            cap = ([v.pt(a0 + (a1 - a0) * q / 4, p_out, p_top) for q in range(5)]
                   + [v.pt(a0 + (a1 - a0) * q / 4, rin - 0.04, p_top) for q in range(4, -1, -1)])
            fill(p, poly(cap), BUTT[0])
            pyramid(p, v, pa, p_half * 0.82, rin - 0.04 + 0.025, p_out - 0.025, p_top, v.R * shape["point"])
        items.append((d + 0.02, butt))
    for _d, draw in sorted(items, key=lambda it: it[0]):
        draw()

    f = QFont("Segoe UI")
    f.setPointSizeF(14)
    p.setFont(f)
    p.setPen(QColor("#d9dbe0"))
    p.drawText(QRectF(24, h - 50, w - 48, 30), Qt.AlignLeft | Qt.AlignVCenter, shape["label"])
    p.end()
    return img


BASE = dict(height=0.42, top_course=0.17, ledge=0.035, batter=0.06, buttresses=8, butt_width=0.2, butt_proud=0.075,
            butt_extra=0.06, point=0.17, rows=3, block_span=0.3, brick_span=0.13)
SHAPES = [
    dict(BASE, label="1  Gentle: a small ledge, a light slope in at the base"),
    dict(BASE, label="2  Deep undercut: a big ledge over a steep slope", ledge=0.06, batter=0.12),
    dict(BASE, label="3  Tall crown: a deeper top course over a short base", top_course=0.24, height=0.44, ledge=0.05,
         batter=0.08, rows=2),
    dict(BASE, label="4  Watchtowers: taller, wider buttresses and bigger points", butt_extra=0.12, butt_width=0.24,
         butt_proud=0.1, point=0.22, ledge=0.045, batter=0.09),
    dict(BASE, label="5  Ten buttresses: more, slimmer towers and a low profile", buttresses=10, butt_width=0.17,
         height=0.36, top_course=0.15, ledge=0.04, batter=0.08, point=0.15, block_span=0.26),
]

# shape 2, refined: shorter spikes, flat stones, one brick row fewer (so shorter overall)
_ROW = (0.42 - 0.17) / 3
REFINED = dict(BASE, ledge=0.06, batter=0.08, rows=2, height=0.42 - _ROW, flat=True, point=0.10)  # same slope angle
REFINED_SET = [
    dict(REFINED, label="A  Shape 2, refined: short spikes"),
    dict(REFINED, label="B  Shorter, broader spikes", point=0.075),
    dict(REFINED, label="C  Short spikes, slimmer buttresses", butt_width=0.17, point=0.09),
]

TEN_SET = [
    dict(REFINED, label="1  Ten buttresses, B's width, spikes like A", buttresses=10, point=0.10, block_span=0.26),
    dict(REFINED, label="2  Ten slimmer buttresses, spikes like A", buttresses=10, butt_width=0.17, point=0.095,
         block_span=0.26),
]

if __name__ == "__main__":
    out = Path(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "ten":
        app = QGuiApplication([])
        QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\segoeui.ttf")
        out.mkdir(parents=True, exist_ok=True)
        for i, shape in enumerate(TEN_SET):
            render(shape).save(str(out / f"ten_{i + 1}.png"))
        print("done")
        sys.exit(0)
    if len(sys.argv) > 2 and sys.argv[2] == "refined":
        app = QGuiApplication([])
        QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\segoeui.ttf")
        out.mkdir(parents=True, exist_ok=True)
        for i, shape in enumerate(REFINED_SET):
            render(shape).save(str(out / f"refined_{'ABC'[i]}.png"))
        print("done")
        sys.exit(0)
    out.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication([])
    QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\segoeui.ttf")
    for i, shape in enumerate(SHAPES):
        render(shape).save(str(out / f"shape_{i + 1}.png"))
    print("done")
