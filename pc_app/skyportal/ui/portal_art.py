"""The Portal of Power artwork: the approved design (a ring wall after the user's
sketch, ten darker buttresses with steel points, a milky-white platform with a
moulded swirl), seen from a low three-quarter angle.

Stones are flat faces in two greys (lit / in shade), textured with a CC0 rock
photograph; the buttresses are a darker stone than the walls. Mortar sits behind
every course, so the wall never shows a gap. The platform takes on the element
colour of the Skylanders standing on it: one colour across it, or split in half
with a soft blend when two are on it.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from . import textures as X

# the approved shape (design "B, ten buttresses, spikes like A")
SHAPE = dict(height=0.42 - (0.42 - 0.17) / 3, top_course=0.17, ledge=0.06, batter=0.08, rows=2, buttresses=10,
             butt_width=0.2, butt_proud=0.075, butt_extra=0.06, point=0.10, block_span=0.26, brick_span=0.13)
ELEV, SPIN = 16.0, 8.0
R_IN = 0.84               # inner radius of the wall = the platform's edge

WALL = (QColor("#bcc0c5"), QColor("#7d8187"))
BUTT = (QColor("#8a8e94"), QColor("#555960"))
MORTAR = QColor("#3a3d42")
MORTAR_NIGHT = QColor("#0e0f13")  # the grout goes near-black at night, so the stones stand apart
INK = QColor(32, 34, 38, 210)
FLOOR = ("#f4f4f1", "#e6e6e2", "#cfcfcb")
METAL = ("#f3f5f8", "#c4cad2", "#8d949e", "#5d636c")

_L = (-0.6, 0.45, 0.66)
_n = math.sqrt(sum(x * x for x in _L))
L = tuple(x / _n for x in _L)


class Frame:
    """Where the portal sits on screen and how it is seen."""

    def __init__(self, cx: float, base_y: float, R: float):
        e = math.radians(ELEV)
        self.tilt, self.hk, self.spin = math.sin(e), math.cos(e), math.radians(SPIN)
        self.R, self.cx, self.base = R, cx, base_y
        self.ry = R * self.tilt
        self.H = R * SHAPE["height"]
        self.top_h = R * SHAPE["top_course"]
        self.lt = self.H - self.top_h                       # the ledge
        self.z_floor = self.H - self.top_h * 0.45
        self.p_top = self.H + R * SHAPE["butt_extra"]

    def pt(self, a: float, r: float, z: float) -> QPointF:
        a += self.spin
        return QPointF(self.cx + self.R * r * math.cos(a), self.base + self.ry * r * math.sin(a) - z * self.hk)

    def box(self, a: float, u: float, t: float, z: float) -> QPointF:
        """A point on a square-sided block facing direction `a`: `u` out from the centre,
        `t` across (both in units of R), `z` up."""
        ca, sa = math.cos(a), math.sin(a)
        x, y = u * ca - t * sa, u * sa + t * ca
        return self.pt(math.atan2(y, x), math.hypot(x, y), z)

    def depth(self, a: float) -> float:
        return math.sin(a + self.spin)

    def normal(self, a: float, outward: bool = True):
        a += self.spin
        s = 1 if outward else -1
        return s * math.cos(a), s * math.sin(a)

    # the platform, for placing figures on it
    def floor_center(self) -> QPointF:
        return QPointF(self.cx, self.base - self.z_floor * self.hk)

    def floor_radii(self):
        return self.R * R_IN, self.ry * R_IN

    def top_y(self) -> float:
        """The highest point of the artwork (the spike tips)."""
        return self.base - self.ry - (self.p_top + self.R * SHAPE["point"]) * self.hk


def _poly(pts) -> QPainterPath:
    path = QPainterPath(pts[0])
    for q in pts[1:]:
        path.lineTo(q)
    path.closeSubpath()
    return path


def _tone(stone, nx, ny, nz, bias=0.0) -> QColor:
    return stone[0] if nx * L[0] + ny * L[1] + nz * L[2] > 0.18 + bias else stone[1]


class _Painter:
    def __init__(self, p: QPainter, f: Frame, tex: str, night: str | None):
        self.p, self.f, self.tex, self.night = p, f, tex, night
        self.seed = 0

    def stone(self, path: QPainterPath, color: QColor, width: float = 1.1) -> None:
        """A flat stone face: its grey, the rock photograph laid over it, an ink edge."""
        p = self.p
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPath(path)
        self.seed += 1
        X.fill_photo(p, path, self.tex, scale=self.f.R / 1100,
                     offset=QPointF((self.seed * 137) % 700, (self.seed * 59) % 700),
                     opacity=0.75, mode=QPainter.CompositionMode_Overlay)
        if self.night:
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_Multiply)
            p.setBrush(QColor(self.night))
            p.drawPath(path)
            p.restore()
        p.setPen(QPen(INK, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    def band(self, a0, a1, r0, z0, r1, z1, steps=8):
        """A curved strip of wall. `a0`/`a1` may be functions of the radius, so a stone can
        end square against a buttress's flat side."""
        f = self.f
        A0 = a0 if callable(a0) else (lambda r, v=a0: v)
        A1 = a1 if callable(a1) else (lambda r, v=a1: v)
        top = [f.pt(A0(r1) + (A1(r1) - A0(r1)) * k / steps, r1, z1) for k in range(steps + 1)]
        bot = [f.pt(A0(r0) + (A1(r0) - A0(r0)) * k / steps, r0, z0) for k in range(steps, -1, -1)]
        return top, bot

    def face(self, stone, a0, a1, r0, z0, r1, z1, outward=True, steps=8, bias=0.0) -> None:
        f = self.f
        am = (a0((r0 + r1) / 2) + a1((r0 + r1) / 2)) / 2 if callable(a0) else (a0 + a1) / 2
        nx, ny = f.normal(am, outward)
        dr = (r1 - r0) * f.R * (1 if outward else -1)
        dz = max(1e-6, z1 - z0)
        k = math.hypot(dz, dr)
        top, bot = self.band(a0, a1, r0, z0, r1, z1, steps)
        self.stone(_poly(top + bot), _tone(stone, nx * dz / k, ny * dz / k, -dr / k, bias))

    def ring_top(self, stone, a0, a1, rin, rout, z, steps=8) -> None:
        top, bot = self.band(a0, a1, rin, z, rout, z, steps)
        self.stone(_poly(top + bot), stone[0])

    def mortar(self, path: QPainterPath) -> None:
        p = self.p
        p.setPen(Qt.NoPen)
        p.setBrush(MORTAR if not self.night else MORTAR_NIGHT)
        p.drawPath(path)

    def pyramid(self, am, hw, r0, r1, z, height) -> None:
        f, p = self.f, self.p
        c = [f.box(am, r1, -hw, z), f.box(am, r1, hw, z), f.box(am, r0, hw, z), f.box(am, r0, -hw, z)]
        apex = f.box(am, (r0 + r1) / 2, 0, z + height)
        nx, ny = f.normal(am)
        tx, ty = -ny, nx
        faces = [((c[0], c[1]), (nx, ny)), ((c[1], c[2]), (tx, ty)), ((c[2], c[3]), (-nx, -ny)),
                 ((c[3], c[0]), (-tx, -ty))]
        faces.sort(key=lambda fc: fc[1][1])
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
            tri = _poly([q0, q1, apex])
            p.setPen(Qt.NoPen)  # polished steel: the shading, with the brushed grain laid over it
            p.setBrush(g)
            p.drawPath(tri)
            X.fill_photo(p, tri, "metal_brushed", scale=f.R / 900, opacity=0.45,
                         mode=QPainter.CompositionMode_Overlay)
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_Multiply)
            if self.night:
                p.setBrush(QColor(self.night).lighter(120))
                p.drawPath(tri)
            p.restore()
            p.setPen(QPen(INK, 1.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(tri)


def _platform(p: QPainter, f: Frame, left: QColor | None, right: QColor | None, glow: float,
              night: str | None) -> None:
    """The milky-white platform with its moulded swirl, washed in the figures' element colours."""
    rx, ry = f.floor_radii()
    c = f.floor_center()
    floor = QPainterPath()
    floor.addEllipse(QRectF(c.x() - rx, c.y() - ry, 2 * rx, 2 * ry))
    p.save()
    p.translate(c)
    p.scale(1.0, f.tilt)
    rr = rx
    fg = QRadialGradient(QPointF(-rr * 0.15, -rr * 0.2), rr * 1.15)
    fg.setColorAt(0.0, QColor(FLOOR[0]))
    fg.setColorAt(0.75, QColor(FLOOR[1]))
    fg.setColorAt(1.0, QColor(FLOOR[2]))
    p.setPen(Qt.NoPen)
    p.setBrush(fg)
    p.drawEllipse(QPointF(0, 0), rr, rr)
    for arm in range(5):  # the moulded swirl: soft relief, not paint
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
    if left is not None:  # the element colour soaks the translucent top; the swirl still shows
        right = right or left
        wash = QLinearGradient(c.x() - rx, 0, c.x() + rx, 0)
        tint_l = QColor(left).lighter(115)
        tint_r = QColor(right).lighter(115)
        wash.setColorAt(0.0, tint_l)
        wash.setColorAt(0.42, tint_l)
        wash.setColorAt(0.58, tint_r)  # a soft seam between the two players
        wash.setColorAt(1.0, tint_r)
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        p.setPen(Qt.NoPen)
        p.setBrush(wash)
        p.setOpacity(0.55 + 0.25 * glow)
        p.drawPath(floor)
        p.restore()
        p.save()  # light from inside the platform
        p.setClipPath(floor)
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        p.translate(c)
        p.scale(1.0, f.tilt)
        for col, dx in ((left, -0.45), (right, 0.45)):
            g = QRadialGradient(QPointF(dx * rr, 0), rr * 0.9)
            gc = QColor(col)
            gc.setAlpha(int(110 * glow))
            g.setColorAt(0.0, gc)
            gc.setAlpha(0)
            g.setColorAt(1.0, gc)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(dx * rr, 0), rr * 0.9, rr * 0.9)
        p.restore()
    elif night:
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(night).lighter(150))
        p.drawPath(floor)
        p.restore()
    p.setPen(QPen(INK, 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawPath(floor)


def draw(p: QPainter, f: Frame, left: QColor | None = None, right: QColor | None = None, glow: float = 1.0,
         texture: str = "rock_dark", night: str | None = None) -> None:
    """Paint the whole portal. `left`/`right` are the platform colours (None = plain white)."""
    s = SHAPE
    P = _Painter(p, f, texture, night)
    H, lt, z_floor, p_top = f.H, f.lt, f.z_floor, f.p_top
    ledge, batter = s["ledge"], s["batter"]
    r_band_top = 1.0 - ledge
    r_band_bot = r_band_top - batter
    n_p = s["buttresses"]
    p_half = s["butt_width"] / 2
    p_out = 1.0 + s["butt_proud"]
    p_ang = [0.2 + 2 * math.pi * k / n_p for k in range(n_p)]
    gap = 0.006
    rows = s["rows"]
    rin = R_IN

    # contact shadow under the ring
    p.save()
    p.translate(f.cx, f.base)
    p.scale(1.0, f.tilt)
    sh = QRadialGradient(QPointF(0, 0), f.R * 1.14)
    sh.setColorAt(0.84, QColor(0, 0, 0, 120))
    sh.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(sh)
    p.drawEllipse(QPointF(0, 0), f.R * 1.14, f.R * 1.14)
    p.restore()

    # mortar behind every course, so no joint ever shows what is behind the portal
    back = (math.pi - f.spin, 2 * math.pi - f.spin)
    front = (-f.spin, math.pi - f.spin)
    t1, b1 = P.band(*back, rin, z_floor, rin, H, 64)
    P.mortar(_poly(t1 + b1))
    _platform(p, f, left, right, glow, night)
    outer = [f.pt(2 * math.pi * k / 128, 1.0, H) for k in range(129)]
    inner = [f.pt(2 * math.pi * k / 128, rin, H) for k in range(128, -1, -1)]
    P.mortar(_poly(outer + inner))
    t1, b1 = P.band(*front, r_band_bot, 0, r_band_top, lt, 64)
    P.mortar(_poly(t1 + b1))
    t1, b1 = P.band(*front, 1.0, lt, 1.0, H, 64)
    P.mortar(_poly(t1 + b1))

    items = []
    hw = math.sin(p_half)                 # buttresses are square-sided: half their width, in R

    def uw(r):  # where the wall at radius r meets a buttress's flat side
        return math.sqrt(max(0.0, r * r - hw * hw))

    def side_angle(r):  # the angle (from a buttress's centre) at which the wall at radius r meets its side
        return math.asin(min(1.0, hw / r))

    seam = 0.002  # the hairline of mortar where a stone meets a buttress
    for k, pa in enumerate(p_ang):  # the big blocks fill each span between two buttresses exactly
        pb = p_ang[(k + 1) % n_p] + (2 * math.pi if k == n_p - 1 else 0)
        span = pb - pa - 2 * p_half
        m = max(2, round(span / s["block_span"]))

        def S(r, pa=pa):
            return pa + side_angle(r) + seam

        def E(r, pb=pb):
            return pb - side_angle(r) - seam

        for q in range(m):
            def a0(r, q=q, m=m, S=S, E=E):
                return S(r) + (E(r) - S(r)) * q / m + (gap if q > 0 else 0)

            def a1(r, q=q, m=m, S=S, E=E):
                return S(r) + (E(r) - S(r)) * (q + 1) / m - (gap if q < m - 1 else 0)

            d = f.depth((a0(1.0) + a1(1.0)) / 2)

            def block(a0=a0, a1=a1, d=d):
                if d < 0:
                    P.face(WALL, a0, a1, rin, z_floor, rin, H, outward=False)
                if d >= -0.2:
                    P.face(WALL, a0, a1, 1.0, lt, 1.0, H)
                P.ring_top(WALL, a0, a1, rin, 1.0, H)
            items.append((d, block))
            if d >= 0:  # the sloped band of bricks under the ledge
                n_b = max(2, round((a1(1.0) - a0(1.0)) / s["brick_span"]))
                zb = lt / rows
                for j in range(rows):
                    off = 0.5 if j % 2 else 0.0
                    for b in range(n_b + 1):
                        t0, t1 = max(0.0, (b - off) / n_b), min(1.0, (b + 1 - off) / n_b)
                        if t1 - t0 < 0.08:
                            continue

                        def ba0(r, t0=t0, a0=a0, a1=a1):
                            return a0(r) + (a1(r) - a0(r)) * t0 + (gap * 0.6 if t0 > 0 else 0)

                        def ba1(r, t1=t1, a0=a0, a1=a1):
                            return a0(r) + (a1(r) - a0(r)) * t1 - (gap * 0.6 if t1 < 1 else 0)

                        def brick(ba0=ba0, ba1=ba1, j=j):
                            z0, z1 = j * zb + 0.8, (j + 1) * zb - 0.8
                            r0 = r_band_bot + (r_band_top - r_band_bot) * (z0 / lt)
                            r1 = r_band_bot + (r_band_top - r_band_bot) * (z1 / lt)
                            P.face(WALL, ba0, ba1, r0, z0, r1, z1, steps=3,
                                   bias=0.22 if j == rows - 1 else 0.12)
                        items.append((d - 0.01, brick))

    pb_top = p_out - ledge
    pb_bot = pb_top - batter
    ui = uw(rin)  # the buttress's inner face sits flush with the inside of the wall
    for k, pa in enumerate(p_ang):  # the buttresses: darker stone, square blocks, the same profile as the wall
        d = f.depth(pa)

        def butt(pa=pa, d=d):
            nx, ny = f.normal(pa)
            tx, ty = -ny, nx

            def quad(u0, z0, u1, z1, t=hw):
                return _poly([f.box(pa, u0, -t, z0), f.box(pa, u0, t, z0), f.box(pa, u1, t, z1),
                              f.box(pa, u1, -t, z1)])

            # each side is one solid outline: the block above the wall, the part standing out from
            # the wall, and the undercut down to the ground; nothing inside the wall is drawn
            if d >= -0.5:  # near and side-on buttresses show their whole outline
                prof = ((uw(r_band_bot), 0), (pb_bot, 0), (pb_top, lt), (p_out, lt), (p_out, p_top), (ui, p_top),
                        (ui, H), (uw(1.0), H), (uw(1.0), lt), (uw(r_band_top), lt))
            else:  # far ones show only the part above the wall
                prof = ((ui, H), (ui, p_top), (p_out, p_top), (p_out, H))
            for sgn in (-1, 1):
                if ty * sgn > 0:
                    P.stone(_poly([f.box(pa, u, sgn * hw, z) for u, z in prof]), _tone(BUTT, tx * sgn, ty * sgn, 0))
            if d >= 0:
                dr, dz = (pb_top - pb_bot) * f.R, lt
                kk = math.hypot(dr, dz)
                P.stone(quad(pb_bot, 0, pb_top, lt), _tone(BUTT, nx * dz / kk, ny * dz / kk, -dr / kk))
                P.stone(quad(p_out, lt, p_out, p_top), _tone(BUTT, nx, ny, 0))
            else:
                P.stone(quad(ui, z_floor, ui, p_top), _tone(BUTT, -nx, -ny, 0))
            cap = _poly([f.box(pa, p_out, -hw, p_top), f.box(pa, p_out, hw, p_top), f.box(pa, ui, hw, p_top),
                         f.box(pa, ui, -hw, p_top)])
            P.stone(cap, BUTT[0])
            P.pyramid(pa, hw * 0.82, ui + 0.025, p_out - 0.025, p_top, f.R * s["point"])
        items.append((d + 0.02, butt))
    for _d, fn in sorted(items, key=lambda it: it[0]):
        fn()
