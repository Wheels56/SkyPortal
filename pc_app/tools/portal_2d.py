"""2D portal design sheet (not wired into the app), after the user's sketch.

A ring wall in two shades of grey with dark ink outlines: a course of big
chamfered blocks on top, three rows of staggered bricks below, eight square
buttresses standing proud and capped with metal pyramid points, and a flat,
milky-white floor like the Swap Force portal's. Drawn from several camera
angles.

    python tools/portal_2d.py <out dir>
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QGuiApplication, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)

LIGHT = QColor("#b7bbc0")   # lit stone
DARK = QColor("#74787e")    # stone in shade
INK = QColor("#24262a")     # outlines
FLOOR = ("#f4f4f1", "#e6e6e2", "#cfcfcb")  # milky white, like the Swap Force portal's top
METAL = ("#f3f5f8", "#c4cad2", "#8d949e", "#5d636c")

# light from the upper left, a little toward the viewer (x right, y toward viewer, z up)
_L = (-0.6, 0.45, 0.66)
_n = math.sqrt(sum(v * v for v in _L))
L = tuple(v / _n for v in _L)


def tone(nx: float, ny: float, nz: float) -> QColor:
    """Two shades only: lit or in shade."""
    return LIGHT if nx * L[0] + ny * L[1] + nz * L[2] > 0.18 else DARK


class View:
    def __init__(self, w: int, h: int, elev_deg: float, spin_deg: float):
        e = math.radians(elev_deg)
        self.tilt = max(0.02, math.sin(e))
        self.hk = math.cos(e)
        self.spin = math.radians(spin_deg)
        self.R = min(w * 0.38, h * 0.36 / max(0.25, self.tilt * 0.9 + self.hk * 0.25))
        self.R = min(self.R, w * 0.38)
        self.ry = self.R * self.tilt
        self.cx = w / 2
        self.H = self.R * 0.42
        self.base = h * 0.5 + (self.H * self.hk) * 0.5

    def pt(self, a: float, r: float, z: float) -> QPointF:
        a += self.spin
        return QPointF(self.cx + self.R * r * math.cos(a), self.base + self.ry * r * math.sin(a) - z * self.hk)

    def depth(self, a: float) -> float:
        return math.sin(a + self.spin)

    def normal(self, a: float, outward: bool = True):
        a += self.spin
        s = 1 if outward else -1
        return (s * math.cos(a), s * math.sin(a))


def poly(pts) -> QPainterPath:
    path = QPainterPath(pts[0])
    for q in pts[1:]:
        path.lineTo(q)
    path.closeSubpath()
    return path


def arc_pts(v: View, a0: float, a1: float, r: float, z: float, steps: int = 8):
    return [v.pt(a0 + (a1 - a0) * k / steps, r, z) for k in range(steps + 1)]


def fill(p: QPainter, path: QPainterPath, color: QColor, width: float = 1.4) -> None:
    p.setPen(QPen(INK, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(color)
    p.drawPath(path)


def chamfered_wall(p: QPainter, v: View, a0: float, a1: float, r: float, z0: float, z1: float, outward: bool,
                   bevel: float = 0.18) -> None:
    """A block face with a chamfer all round: four angled facets and a flat centre."""
    nx, ny = v.normal((a0 + a1) / 2, outward)
    da = (a1 - a0) * bevel * 0.6
    dz = (z1 - z0) * bevel
    rin = r * (0.985 if outward else 1.015)  # the face sits back a little from its edges
    o_top, o_bot = arc_pts(v, a0, a1, r, z1), arc_pts(v, a0, a1, r, z0)
    i_top, i_bot = arc_pts(v, a0 + da, a1 - da, rin, z1 - dz), arc_pts(v, a0 + da, a1 - da, rin, z0 + dz)
    face = tone(nx, ny, 0)
    # facets: top leans back (lit from above), bottom leans down (shade); sides face along the wall
    tx, ty = -ny, nx  # tangent along increasing angle
    fill(p, poly(o_top + i_top[::-1]), tone(nx * 0.6, ny * 0.6, 0.8))
    fill(p, poly(o_bot + i_bot[::-1]), tone(nx * 0.6, ny * 0.6, -0.8))
    fill(p, poly([o_top[0], i_top[0], i_bot[0], o_bot[0]]), tone(nx * 0.6 - tx * 0.8, ny * 0.6 - ty * 0.8, 0))
    fill(p, poly([o_top[-1], i_top[-1], i_bot[-1], o_bot[-1]]), tone(nx * 0.6 + tx * 0.8, ny * 0.6 + ty * 0.8, 0))
    fill(p, poly(i_top + i_bot[::-1]), face)


def flat_wall(p: QPainter, v: View, a0: float, a1: float, r: float, z0: float, z1: float, outward: bool,
              steps: int = 6) -> None:
    nx, ny = v.normal((a0 + a1) / 2, outward)
    fill(p, poly(arc_pts(v, a0, a1, r, z1, steps) + arc_pts(v, a0, a1, r, z0, steps)[::-1]), tone(nx, ny, 0), 1.2)


def top_ring(p: QPainter, v: View, a0: float, a1: float, r0: float, r1: float, z: float) -> None:
    outer = arc_pts(v, a0, a1, r1, z)
    inner = arc_pts(v, a0, a1, r0, z)
    fill(p, poly(outer + inner[::-1]), LIGHT)


def pyramid(p: QPainter, v: View, a_mid: float, half: float, r0: float, r1: float, z: float, height: float) -> None:
    a0, a1 = a_mid - half, a_mid + half
    corners = [v.pt(a0, r1, z), v.pt(a1, r1, z), v.pt(a1, r0, z), v.pt(a0, r0, z)]
    apex = v.pt(a_mid, (r0 + r1) / 2, z + height)
    nx, ny = v.normal(a_mid, True)
    tx, ty = -ny, nx
    faces = [((corners[0], corners[1]), (nx, ny)), ((corners[1], corners[2]), (tx, ty)),
             ((corners[2], corners[3]), (-nx, -ny)), ((corners[3], corners[0]), (-tx, -ty))]
    faces.sort(key=lambda f: f[1][1])  # far faces first
    for (q0, q1), (fx, fy) in faces:
        lit = fx * L[0] + fy * L[1] + 0.62 * L[2]
        g = QLinearGradient(q0, apex)
        if lit > 0.45:  # polished steel catching the light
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


def render(elev: float, spin: float, label: str, w: int = 1000, h: int = 720) -> QImage:
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    bg = QRadialGradient(QPointF(w / 2, h * 0.45), w * 0.75)
    bg.setColorAt(0.0, QColor("#34373d"))
    bg.setColorAt(1.0, QColor("#17181b"))
    p.fillRect(0, 0, w, h, bg)
    v = View(w, h, elev, spin)
    H = v.H
    h_top = v.R * 0.17           # the course of big blocks
    lower = H - h_top
    rows = 3
    r_in, r_out = 0.84, 1.0
    z_floor = H - h_top * 0.45
    n_p, p_half, p_r0, p_r1 = 8, 0.10, 0.80, 1.075
    p_top = H + v.R * 0.06
    p_ang = [0.2 + 2 * math.pi * k / n_p for k in range(n_p)]

    def near_pillar(a: float, pad: float = 0.0) -> bool:
        return any(abs((a - pa + math.pi) % (2 * math.pi) - math.pi) < p_half + pad for pa in p_ang)

    # shadow on the ground
    p.save()
    p.translate(v.cx, v.base)
    p.scale(1.0, max(0.05, v.tilt))
    sh = QRadialGradient(QPointF(0, 0), v.R * 1.25)
    sh.setColorAt(0.78, QColor(0, 0, 0, 140))
    sh.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(sh)
    p.drawEllipse(QPointF(0, 0), v.R * 1.25, v.R * 1.25)
    p.restore()

    # the floor: a milky white disc, a little shade where it meets the wall
    floor = QPainterPath()
    floor.addEllipse(QRectF(v.cx - v.R * r_in, v.base - z_floor * v.hk - v.ry * r_in, 2 * v.R * r_in, 2 * v.ry * r_in))
    p.save()
    p.translate(v.cx, v.base - z_floor * v.hk)
    p.scale(1.0, max(0.02, v.tilt))
    fg = QRadialGradient(QPointF(-v.R * 0.15, -v.R * 0.2), v.R * r_in * 1.15)
    fg.setColorAt(0.0, QColor(FLOOR[0]))
    fg.setColorAt(0.75, QColor(FLOOR[1]))
    fg.setColorAt(1.0, QColor(FLOOR[2]))
    p.setPen(Qt.NoPen)
    p.setBrush(fg)
    p.drawEllipse(QPointF(0, 0), v.R * r_in, v.R * r_in)
    p.restore()
    # the moulded swirl in the floor (as on the Swap Force portal): faint relief, not paint
    p.save()
    p.setClipPath(floor)
    p.translate(v.cx, v.base - z_floor * v.hk)
    p.scale(1.0, max(0.02, v.tilt))
    rr = v.R * r_in
    arms = 5
    for arm in range(arms):
        base_a = 2 * math.pi * arm / arms
        path = QPainterPath()
        for k in range(120):
            t = k / 119
            r = rr * (0.04 + 0.9 * t)
            a = base_a + 3.4 * t + 0.25 * math.sin(t * 9 + arm)  # a loose, cloud-like spiral
            q = QPointF(math.cos(a) * r, math.sin(a) * r)
            path.moveTo(q) if k == 0 else path.lineTo(q)
        width = rr * 0.05
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(150, 150, 145, 55), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path.translated(rr * 0.012, rr * 0.016))  # the groove's shadow
        p.setPen(QPen(QColor(255, 255, 255, 120), width * 0.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)                                      # the raised ridge catching the light
    p.restore()
    p.setPen(QPen(INK, 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawPath(floor)

    # a continuous backing behind the front half, so the wall's ends never show the background
    a_lo, a_hi = -v.spin - 0.02, math.pi - v.spin + 0.02
    fill(p, poly(arc_pts(v, a_lo, a_hi, 0.995, H, 48) + arc_pts(v, a_lo, a_hi, 0.995, 0, 48)[::-1]), DARK, 1.2)
    items = []  # (depth, draw function)
    gap = 0.006
    tops = []  # the big blocks fill each span between two buttresses exactly
    for k, pa in enumerate(p_ang):
        start = pa + p_half
        end = p_ang[(k + 1) % n_p] - p_half + (2 * math.pi if k == n_p - 1 else 0)
        m = max(2, round((end - start) / 0.3))
        for q in range(m):
            tops.append((start + (end - start) * q / m + gap, start + (end - start) * (q + 1) / m - gap))
    for a0, a1 in tops:
        am = (a0 + a1) / 2
        d = v.depth(am)

        def big(a0=a0, a1=a1, d=d):
            if d < 0:
                chamfered_wall(p, v, a0, a1, r_in, z_floor, H, outward=False, bevel=0.14)
            top_ring(p, v, a0, a1, r_in, r_out, H)
            if d >= 0.0:
                chamfered_wall(p, v, a0, a1, r_out, lower, H, outward=True)
        items.append((d, big))
    n_b = 36
    for j in range(rows):
        for k in range(n_b):
            off = 0.5 if j % 2 else 0.0
            a0 = 2 * math.pi * (k + off) / n_b + gap
            a1 = 2 * math.pi * (k + off + 1) / n_b - gap
            am = (a0 + a1) / 2
            d = v.depth(am)
            if near_pillar(am, 0.01) or d < 0.02:
                continue
            zb = lower / rows

            def brick(a0=a0, a1=a1, j=j):
                flat_wall(p, v, a0, a1, 0.99, j * zb, (j + 1) * zb, True, steps=3)
            items.append((d - 0.01, brick))
    for k, pa in enumerate(p_ang):
        d = v.depth(pa)

        def pillar(pa=pa, d=d):
            a0, a1 = pa - p_half, pa + p_half
            nx, ny = v.normal(pa, True)
            tx, ty = -ny, nx
            for a_side, s in ((a0, -1), (a1, 1)):  # the side turned toward us
                if ty * s > -0.25:
                    z0 = 0 if d >= 0 else z_floor
                    r0 = 1.0 if d >= 0 else p_r0
                    fill(p, poly([v.pt(a_side, r0, p_top), v.pt(a_side, p_r1, p_top), v.pt(a_side, p_r1, z0),
                                  v.pt(a_side, r0, z0)]), tone(tx * s, ty * s, 0))
            if d < 0:
                chamfered_wall(p, v, a0, a1, p_r0, z_floor, p_top, outward=False, bevel=0.12)
            else:
                chamfered_wall(p, v, a0, a1, p_r1, lower, p_top, outward=True, bevel=0.14)
                chamfered_wall(p, v, a0, a1, p_r1, 0, lower, outward=True, bevel=0.1)
            cap = arc_pts(v, a0, a1, p_r1, p_top, 4) + arc_pts(v, a0, a1, p_r0, p_top, 4)[::-1]
            fill(p, poly(cap), LIGHT)
            pyramid(p, v, pa, p_half * 0.82, p_r0 + 0.025, p_r1 - 0.025, p_top, v.R * 0.17)
        items.append((d + 0.02, pillar))
    for _d, draw in sorted(items, key=lambda it: it[0]):
        draw()

    f = QFont("Segoe UI")
    f.setPointSizeF(14)
    p.setFont(f)
    p.setPen(QColor("#d9dbe0"))
    p.drawText(QRectF(24, h - 50, w - 48, 30), Qt.AlignLeft | Qt.AlignVCenter, label)
    p.end()
    return img


VIEWS = [
    (30, 0, "A  Three-quarter, high (as in the sketch)"),
    (30, 22, "B  Three-quarter, turned a little"),
    (16, 8, "C  Low three-quarter"),
    (52, 0, "D  High three-quarter"),
    (8, 0, "E  Near eye level"),
    (82, 0, "F  From above"),
]

if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication([])
    QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\segoeui.ttf")
    sheet = QImage(1000 * 2, 720 * 3, QImage.Format_ARGB32_Premultiplied)
    sp = QPainter(sheet)
    for i, (elev, spin, label) in enumerate(VIEWS):
        im = render(elev, spin, label)
        im.save(str(out / f"portal2d_{'ABCDEF'[i]}.png"))
        sp.drawImage((i % 2) * 1000, (i // 2) * 720, im)
    sp.end()
    sheet.scaled(1200, 1296, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(out / "portal2d_sheet.png"))
    print("done")
