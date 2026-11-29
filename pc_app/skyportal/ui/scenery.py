"""Skylands scenery, drawn in code: sky, soft clouds, floating islands, moon, aurora.

Everything is procedural (seeded, so every run draws the same world) and
textured with the noise tiles in textures.py; no artwork is used. Colours come
from the current theme's `sky` block.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from . import textures as X


def _c(css: str, alpha: float | None = None) -> QColor:
    css = css.strip()
    if css.startswith("rgba("):  # 'rgba(r,g,b,a)' with alpha 0..1 (QColor doesn't parse it)
        r, g, b, a = (float(x) for x in css[5:-1].split(","))
        c = QColor(int(r), int(g), int(b), int(round(a * 255)))
    else:
        c = QColor(css)
    if alpha is not None:
        c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t), int(a.alpha() + (b.alpha() - a.alpha()) * t))


def _alpha(c: QColor, a: float) -> QColor:
    c = QColor(c)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


# --- clouds: many feathered puffs, lit from above, shaded beneath --------------------
def draw_cloud(p: QPainter, cx: float, cy: float, w: float, sky: dict, seed: int, alpha: float = 1.0,
               flat: float = 0.45) -> None:
    rnd = random.Random(seed)
    top, shade = _c(sky["cloud"]), _c(sky["cloud_shade"])
    rim = _c(sky.get("cloud_rim", sky["cloud"]))
    sun_dx = sky.get("light_dx", -0.4)
    puffs = []
    n = 26 + int(w / 18)
    for _ in range(n):
        # denser and taller toward the middle; a flatter base
        u = rnd.gauss(0, 0.28)
        x = cx + u * w
        hump = math.exp(-(u * 2.4) ** 2)
        y = cy - abs(rnd.gauss(0, 0.16)) * w * hump - rnd.random() * w * 0.04
        r = w * (0.05 + 0.10 * hump) * (0.6 + rnd.random() * 0.7)
        puffs.append((x, y, r))
    puffs.sort(key=lambda q: -q[1])  # lower puffs first, the lit crowns on top
    p.save()
    p.setPen(Qt.NoPen)
    for x, y, r in puffs:
        height = max(0.0, min(1.0, (cy - y) / (w * 0.28)))
        side = 0.5 + 0.5 * max(-1.0, min(1.0, (x - cx) / (w * 0.5) * -sun_dx * 2))
        col = _mix(shade, top, 0.35 + 0.65 * height)
        col = _mix(col, rim, 0.25 * side * height)
        g = QRadialGradient(QPointF(x - r * 0.15 * -sun_dx, y - r * 0.2), r)
        g.setColorAt(0.0, _alpha(col, 0.55 * alpha))
        g.setColorAt(0.55, _alpha(col, 0.38 * alpha))
        g.setColorAt(1.0, _alpha(col, 0.0))
        p.setBrush(g)
        p.drawEllipse(QPointF(x, y), r, r)
    # a soft flat base where the cloud sits on cooler air
    base = QRadialGradient(QPointF(cx, cy), w * 0.55)
    base.setColorAt(0.0, _alpha(shade, 0.35 * alpha))
    base.setColorAt(1.0, _alpha(shade, 0.0))
    p.save()
    p.translate(cx, cy)
    p.scale(1.0, flat * 0.35)
    p.translate(-cx, -cy)
    p.setBrush(base)
    p.drawEllipse(QPointF(cx, cy), w * 0.55, w * 0.55)
    p.restore()
    p.restore()


# --- floating islands --------------------------------------------------------------
def island_paths(cx: float, top_y: float, w: float, seed: int, depth: float = 0.8):
    """(turf top, rock underside) for a floating island `w` wide. The underside is a
    rounded mass of rock with a few spires hanging from it, `depth * w` deep at most."""
    rnd = random.Random(seed)
    ry = w * 0.14
    top = QPainterPath()
    pts = []
    for i in range(64):
        a = 2 * math.pi * i / 64
        k = 1.0 + 0.03 * math.sin(a * 3 + seed) + 0.018 * math.sin(a * 7 + seed * 2) + 0.01 * math.sin(a * 17)
        pts.append(QPointF(cx + w / 2 * k * math.cos(a), top_y + ry * k * math.sin(a)))
    top.moveTo(pts[0])
    for pt in pts[1:]:
        top.lineTo(pt)
    top.closeSubpath()
    # hanging spires: a few gaussian bumps of different widths along the underside
    spires = [(rnd.uniform(-0.6, 0.6), rnd.uniform(0.06, 0.15), rnd.uniform(0.3, 0.75)) for _ in range(5)]
    spires.append((rnd.uniform(-0.2, 0.2), 0.45, 0.55))  # the main body: broad, not a cone
    n = 72
    under = QPainterPath()
    under.moveTo(cx - w / 2, top_y)
    prev = None
    for i in range(n + 1):
        u = -1 + 2 * i / n
        body = max(0.0, 1 - abs(u) ** 2.4) ** 0.5
        spike = max(sp_a * math.exp(-((u - sp_c) / sp_w) ** 2) for sp_c, sp_w, sp_a in spires)
        d = depth * w * (0.42 * body + 0.58 * spike * body ** 0.5)
        d += (rnd.random() - 0.5) * w * 0.018 * body  # broken, fractured edge
        x = cx + u * w / 2 * (1 + 0.02 * math.sin(u * 9 + seed))
        y = top_y + ry * math.sqrt(max(0.0, 1 - u * u)) * 0.6 + d
        pt = QPointF(x, y)
        if prev is None:
            under.lineTo(pt)
        else:
            mid = QPointF((prev.x() + x) / 2, (prev.y() + y) / 2)
            under.quadTo(prev, mid)
        prev = pt
    under.lineTo(cx + w / 2, top_y)
    under.closeSubpath()
    return top, under


def draw_rock_island(p: QPainter, cx: float, top_y: float, w: float, depth: float, tex: dict, seed: int,
                     haze: float = 0.0, haze_color: str = "#c3dcef", night_tint: str | None = None,
                     key_dx: float = -0.5, roots: bool = True) -> None:
    """A floating island in photographic textures, lit by one key light from the
    side `key_dx` points to (-1 left .. 1 right), faded by `haze` toward `haze_color`."""
    rnd = random.Random(seed * 13 + 5)
    top, under = island_paths(cx, top_y, w, seed, depth)
    ry = w * 0.14
    bottom = top_y + depth * w
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    # rock: the photo, then one key light, then shade toward the base
    X.fill_photo(p, under, tex.get("rock", "rock_dark"), scale=max(0.25, w / 1300),
                 offset=QPointF(seed * 97 % 700, seed * 41 % 700))
    lx = cx + key_dx * w * 0.5
    key = QLinearGradient(lx, top_y, cx - key_dx * w * 0.5, bottom)
    key.setColorAt(0.0, QColor(240, 240, 240))
    key.setColorAt(0.5, QColor(160, 160, 165))
    key.setColorAt(1.0, QColor(70, 70, 78))
    _multiply(p, under, key)
    ao = QLinearGradient(0, top_y, 0, bottom)
    ao.setColorAt(0.0, QColor(90, 90, 90))      # in the shadow of the turf
    ao.setColorAt(0.14, QColor(255, 255, 255))
    ao.setColorAt(1.0, QColor(150, 150, 160))
    _multiply(p, under, ao)
    if roots and haze < 0.5:  # roots hanging from under the turf
        p.save()
        p.setClipPath(under)
        for k in range(int(6 + w / 60)):
            x0 = cx + (rnd.random() - 0.5) * w * 0.85
            y0 = top_y + ry * 0.5 * rnd.random() + w * 0.02
            ln = w * (0.04 + rnd.random() * 0.1)
            path = QPainterPath(QPointF(x0, y0))
            path.cubicTo(QPointF(x0 + rnd.uniform(-6, 6), y0 + ln * 0.4),
                         QPointF(x0 + rnd.uniform(-10, 10), y0 + ln * 0.7),
                         QPointF(x0 + rnd.uniform(-8, 8), y0 + ln))
            p.setPen(QPen(QColor(30, 24, 18, 170), max(0.7, w * 0.003), Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.restore()
    # earth under the turf
    soil = QPainterPath(top).translated(0, w * 0.018)
    X.fill_photo(p, soil, tex.get("soil", "soil"), scale=max(0.2, w / 2400))
    _multiply(p, soil, QColor(110, 100, 92))
    if night_tint:  # night falls on the rock and earth before the turf goes on, so it never covers the grass
        for path in (under, soil):
            _multiply(p, path, _c(night_tint))
    # turf: the photo, lit by the same key light, darker toward its rim
    X.fill_photo(p, top, tex.get("grass", "grass"), scale=max(0.2, w / 2000), offset=QPointF(cx, top_y))
    tl = QRadialGradient(QPointF(cx + key_dx * w * 0.25, top_y - ry * 0.4), w * 0.62)
    tl.setColorAt(0.0, QColor(255, 255, 255))
    tl.setColorAt(0.7, QColor(200, 200, 200))
    tl.setColorAt(1.0, QColor(110, 110, 110))
    _multiply(p, top, tl)
    if night_tint:
        # moonlit turf: only lightly cooled, then a soft wash of moonlight so it stays green, not black
        _multiply(p, top, QColor(150, 168, 200))
        moon = QRadialGradient(QPointF(cx + key_dx * w * 0.25, top_y - ry * 0.3), w * 0.6)
        moon.setColorAt(0.0, QColor(110, 130, 170, 90))
        moon.setColorAt(1.0, QColor(50, 62, 95, 30))
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        p.setPen(Qt.NoPen)
        p.setBrush(moon)
        p.drawPath(top)
        p.restore()
    if haze > 0:  # aerial perspective: more air in front of the lower, farther rock
        hz = _c(haze_color)
        hg = QLinearGradient(0, top_y - ry, 0, bottom)
        hg.setColorAt(0.0, _alpha(hz, haze * 0.85))
        hg.setColorAt(1.0, _alpha(hz, min(1.0, haze * 1.15)))
        p.setPen(Qt.NoPen)
        p.setBrush(hg)
        p.drawPath(under.united(top))
    p.restore()


def _multiply(p: QPainter, path: QPainterPath, brush) -> None:
    p.save()
    p.setCompositionMode(QPainter.CompositionMode_Multiply)
    p.setPen(Qt.NoPen)
    p.setBrush(brush)
    p.drawPath(path)
    p.restore()


def draw_mist(p: QPainter, cx: float, cy: float, w: float, color: str, alpha: float, seed: int) -> None:
    """A low, soft band of mist (feathered puffs, no outline)."""
    rnd = random.Random(seed)
    col = _c(color)
    p.save()
    p.setPen(Qt.NoPen)
    for _ in range(18):
        x = cx + rnd.gauss(0, w * 0.28)
        y = cy + rnd.gauss(0, w * 0.03)
        r = w * (0.08 + rnd.random() * 0.12)
        g = QRadialGradient(QPointF(x, y), r)
        g.setColorAt(0.0, _alpha(col, alpha))
        g.setColorAt(1.0, _alpha(col, 0.0))
        p.save()
        p.translate(x, y)
        p.scale(1.0, 0.35)
        p.translate(-x, -y)
        p.setBrush(g)
        p.drawEllipse(QPointF(x, y), r, r)
        p.restore()
    p.restore()


def _tree(p: QPainter, x: float, y: float, h: float, sky: dict, haze: float, rnd: random.Random) -> None:
    hz = _c(sky["haze"])
    trunk = _mix(_c(sky["rock_dark"]), hz, haze)
    p.setPen(QPen(trunk, max(1.0, h * 0.06), Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(x, y), QPointF(x + h * 0.03, y - h * 0.55))
    light = _mix(_c(sky["tree_light"]), hz, haze)
    dark = _mix(_c(sky["tree"]), hz, haze)
    p.setPen(Qt.NoPen)
    for _ in range(int(14 + h / 3)):  # foliage: many small soft clusters, lit from the upper left
        ox = rnd.gauss(0, h * 0.18)
        oy = -h * 0.62 + rnd.gauss(0, h * 0.14)
        r = h * (0.08 + rnd.random() * 0.09)
        lit = max(0.0, min(1.0, 0.5 - ox / (h * 0.5) * 0.4 - (oy + h * 0.62) / (h * 0.4) * 0.4))
        g = QRadialGradient(QPointF(x + ox - r * 0.3, y + oy - r * 0.3), r * 1.2)
        g.setColorAt(0.0, _mix(dark, light, lit))
        g.setColorAt(1.0, _mix(dark, light, lit * 0.4))
        p.setBrush(g)
        p.drawEllipse(QPointF(x + ox, y + oy), r, r)


def draw_island(p: QPainter, cx: float, top_y: float, w: float, sky: dict, seed: int,
                haze: float = 0.0, trees: bool = True, waterfall: bool = False, depth: float = 0.8) -> None:
    """A floating island; `haze` 0..1 fades it toward the sky for distance."""
    rnd = random.Random(seed * 7 + 3)
    hz = _c(sky["haze"])

    def col(css: str) -> QColor:
        return _mix(_c(css), hz, haze)

    top, under = island_paths(cx, top_y, w, seed, depth)
    detail = haze < 0.5
    p.save()
    p.setPen(Qt.NoPen)
    # rock underside: lit from the upper left, then grain, veins and strata
    rg = QLinearGradient(cx - w / 2, top_y, cx + w * 0.3, top_y + w * depth)
    rg.setColorAt(0.0, col(sky["rock_light"]))
    rg.setColorAt(0.5, col(sky["rock"]))
    rg.setColorAt(1.0, col(sky["rock_dark"]))
    p.setBrush(rg)
    p.drawPath(under)
    if detail:
        X.overlay(p, under, "grain", 0.4, scale=0.6, offset=QPointF(seed * 13, seed * 7))
        X.overlay(p, under, "ridge", 0.22, scale=max(0.6, w / 300), mode=QPainter.CompositionMode_Multiply,
                  offset=QPointF(seed * 5, 0))
        p.save()
        p.setClipPath(under)
        for k in range(1, 7):  # uneven strata
            yy = top_y + w * depth * (k / 7.5) ** 1.1
            band = QPainterPath()
            band.moveTo(cx - w, yy)
            x = cx - w
            while x < cx + w:
                x += w * 0.06
                band.lineTo(x, yy + (rnd.random() - 0.5) * w * 0.03)
            p.setPen(QPen(_alpha(col(sky["rock_dark"]), 0.35), max(1.0, w * 0.005)))
            p.setBrush(Qt.NoBrush)
            p.drawPath(band)
        for k in range(4):  # crevices running down the rock
            X.crack(p, QPointF(cx + (rnd.random() - 0.5) * w * 0.7, top_y + w * 0.08), w * depth * 0.5,
                    math.pi / 2 + rnd.uniform(-0.3, 0.3), _alpha(col(sky["rock_dark"]).darker(140), 0.55),
                    max(1.0, w * 0.008), seed * 17 + k)
        # contact shadow under the grass
        ao = QLinearGradient(0, top_y, 0, top_y + w * 0.14)
        ao.setColorAt(0.0, QColor(0, 0, 0, 120))
        ao.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(ao)
        p.drawPath(under)
        p.restore()
    if waterfall:
        wx = cx + w * (0.12 + rnd.random() * 0.15)
        fall_h = w * depth * 1.4
        p.save()
        for k in range(7):  # streaks of falling water
            sx = wx + (rnd.random() - 0.5) * w * 0.035
            wg = QLinearGradient(0, top_y, 0, top_y + fall_h)
            wg.setColorAt(0.0, _alpha(col(sky["water"]), 0.75))
            wg.setColorAt(1.0, _alpha(col(sky["water"]), 0.0))
            p.setPen(QPen(QBrush(wg), max(1.0, w * 0.006) * (0.6 + rnd.random()), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(sx, top_y + w * 0.04), QPointF(sx + (rnd.random() - 0.5) * 4, top_y + fall_h))
        mist = QRadialGradient(QPointF(wx, top_y + fall_h * 0.75), w * 0.12)
        mist.setColorAt(0.0, _alpha(col(sky["water"]), 0.35))
        mist.setColorAt(1.0, _alpha(col(sky["water"]), 0.0))
        p.setPen(Qt.NoPen)
        p.setBrush(mist)
        p.drawEllipse(QPointF(wx, top_y + fall_h * 0.75), w * 0.12, w * 0.12)
        p.restore()
    # a band of earth under the turf, then the turf itself
    soil = QPainterPath(top)
    p.setBrush(col(sky["soil"]))
    p.drawPath(soil.translated(0, w * 0.025))
    tg = QRadialGradient(QPointF(cx - w * 0.18, top_y - w * 0.1), w * 0.62)
    tg.setColorAt(0.0, col(sky["grass_light"]))
    tg.setColorAt(0.7, col(sky["grass"]))
    tg.setColorAt(1.0, col(sky["grass_dark"]))
    p.setBrush(tg)
    p.drawPath(top)
    if detail:
        X.overlay(p, top, "mottle", 0.38, scale=max(0.5, w / 380), offset=QPointF(seed * 3, seed * 11))
        X.overlay(p, top, "grain", 0.25, scale=0.5)
        # grass tufts along the front edge, hanging over the soil
        p.save()
        ry = w * 0.16
        blade_dark, blade_light = col(sky["grass_dark"]), col(sky["grass_light"])
        for i in range(int(w / 3)):
            a = math.pi * (0.04 + 0.92 * rnd.random())
            x = cx - math.cos(a) * w / 2 * 0.99
            y = top_y + math.sin(a) * ry * 0.99
            ln = w * (0.008 + rnd.random() * 0.014)
            ang = math.pi / 2 + rnd.uniform(-0.5, 0.5)
            p.setPen(QPen(_mix(blade_dark, blade_light, rnd.random()), max(0.8, w * 0.002)))
            p.drawLine(QPointF(x, y - ln * 0.4), QPointF(x + math.cos(ang) * ln, y + math.sin(ang) * ln))
        p.restore()
    if trees:
        for _ in range(rnd.randint(1, 3)):
            tx = cx + (rnd.random() - 0.5) * w * 0.55
            ty = top_y + (rnd.random() - 0.5) * w * 0.08
            _tree(p, tx, ty, w * (0.14 + rnd.random() * 0.12), sky, haze, rnd)
    if sky.get("glow") and not haze > 0.6:  # a lantern glowing on the island
        gx = cx + (rnd.random() - 0.5) * w * 0.4
        gy = top_y - w * 0.04
        gl = QRadialGradient(QPointF(gx, gy), w * 0.1)
        gl.setColorAt(0.0, _c(sky["glow"], 0.8 * (1 - haze)))
        gl.setColorAt(0.2, _c(sky["glow"], 0.35 * (1 - haze)))
        gl.setColorAt(1.0, _c(sky["glow"], 0.0))
        p.setPen(Qt.NoPen)
        p.setBrush(gl)
        p.drawEllipse(QPointF(gx, gy), w * 0.1, w * 0.1)
        p.setBrush(_c("#fff1cc", 1 - haze))
        p.drawEllipse(QPointF(gx, gy), max(1.2, w * 0.006), max(1.2, w * 0.006))
    p.restore()


# --- moon, stars, light rays, aurora ---------------------------------------------------
def _moon(p: QPainter, x: float, y: float, r: float, css: str) -> None:
    halo = QRadialGradient(QPointF(x, y), r * 7)
    halo.setColorAt(0.0, _c(css, 0.35))
    halo.setColorAt(0.2, _c(css, 0.12))
    halo.setColorAt(1.0, _c(css, 0.0))
    p.setPen(Qt.NoPen)
    p.setBrush(halo)
    p.drawEllipse(QPointF(x, y), r * 7, r * 7)
    disc = QPainterPath()
    disc.addEllipse(QPointF(x, y), r, r)
    g = QRadialGradient(QPointF(x - r * 0.3, y - r * 0.3), r * 1.3)
    g.setColorAt(0.0, _c("#ffffff"))
    g.setColorAt(0.7, _c(css))
    g.setColorAt(1.0, _c(css).darker(125))
    p.setBrush(g)
    p.drawPath(disc)
    X.overlay(p, disc, "mottle", 0.55, scale=r / 90, mode=QPainter.CompositionMode_Multiply, offset=QPointF(x, y))
    X.overlay(p, disc, "grain", 0.25, scale=r / 160)


def _aurora(p: QPainter, w: float, h: float, bands: list, seed: int) -> None:
    rnd = random.Random(seed)
    p.save()
    p.setCompositionMode(QPainter.CompositionMode_Plus)
    for k, (css, y0, amp) in enumerate(bands):
        ph = rnd.random() * 6
        base = _c(css)
        x = -20.0
        while x < w + 20:
            u = x / w
            y = h * y0 + math.sin(u * 5.0 + ph) * h * amp + math.sin(u * 13 + ph * 2) * h * amp * 0.3
            tall = h * (0.10 + 0.08 * (0.5 + 0.5 * math.sin(u * 9 + ph)))
            bright = 0.18 + 0.22 * (0.5 + 0.5 * math.sin(u * 23 + ph * 3)) * (0.5 + 0.5 * math.sin(u * 4 + ph))
            g = QLinearGradient(0, y, 0, y - tall)
            g.setColorAt(0.0, _alpha(base, bright))
            g.setColorAt(0.25, _alpha(base, bright * 0.7))
            g.setColorAt(1.0, _alpha(base.lighter(130), 0.0))
            p.setPen(QPen(QBrush(g), 3.2))
            p.drawLine(QPointF(x, y + 3), QPointF(x, y - tall))
            x += 2.5
    p.restore()


def draw_photo_island(p: QPainter, cx: float, top_y: float, w: float, sky: dict, seed: int, haze: float,
                      night: bool, tints: dict) -> None:
    """A distant floating island: the same rock and turf as the portal's, deep in the air."""
    draw_rock_island(p, cx, top_y, w, 0.7, tints, seed, haze=haze, haze_color=sky["haze"],
                     night_tint=tints.get("night_tint") if night else None, key_dx=sky.get("light_dx", -0.5),
                     roots=False)
    draw_mist(p, cx, top_y + w * 0.42, w * 1.4, sky.get("mist_color", sky["haze"]), 0.35 + 0.2 * haze, seed)


def draw_sky(p: QPainter, w: int, h: int, sky: dict, tints: dict | None = None, night: bool = False) -> None:
    if sky.get("photo"):
        pm = X.photo(sky["photo"])
        # cover the window, keeping the horizon near the bottom
        k = max(w / pm.width(), h / pm.height())
        dw, dh = pm.width() * k, pm.height() * k
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(QRectF((w - dw) / 2, h - dh, dw, dh), pm, QRectF(pm.rect()))
        p.restore()
        tint = sky.get("photo_tint")
        if tint:  # deepen the night photo toward a real night sky
            g = QLinearGradient(0, 0, 0, h)
            g.setColorAt(0.0, _c(tint[0]))
            g.setColorAt(1.0, _c(tint[1]))
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_Multiply)
            p.fillRect(0, 0, w, h, g)
            p.restore()
        for k_, (fx, fy, fw) in enumerate(sky.get("far_islands", ())):
            draw_photo_island(p, w * fx, h * fy, min(w, h) * fw * 1.35, sky, 200 + k_, 0.42, night, tints or {})
        for k_, (fx, fy, fw, _wf) in enumerate(sky.get("near_islands", ())):
            draw_photo_island(p, w * fx, h * fy, min(w, h) * fw, sky, 400 + k_, 0.3, night, tints or {})
        return
    _draw_sky_painted(p, w, h, sky)
def _draw_sky_painted(p: QPainter, w: int, h: int, sky: dict) -> None:
    g = QLinearGradient(0, 0, 0, h)
    stops = sky["gradient"]
    for i, css in enumerate(stops):
        g.setColorAt(i / (len(stops) - 1), _c(css))
    p.fillRect(0, 0, w, h, g)
    full = QPainterPath()
    full.addRect(QRectF(0, 0, w, h))
    X.overlay(p, full, "mottle", 0.06, scale=4.0)  # breaks up banding like a real sky
    rnd = random.Random(42)
    if sky.get("stars"):
        p.setPen(Qt.NoPen)
        for _ in range(int(w * h / 1400)):
            x, y = rnd.random() * w, (rnd.random() ** 1.3) * h * 0.75
            m = rnd.random() ** 4
            r = 0.35 + m * 1.4
            tint = rnd.choice(("#ffffff", "#ffffff", "#dfe8ff", "#fff1d8"))
            p.setBrush(_c(tint, 0.25 + 0.75 * (1 - y / h) * (0.4 + m)))
            p.drawEllipse(QPointF(x, y), r, r)
            if m > 0.55:  # a few bright stars with a soft bloom
                b = QRadialGradient(QPointF(x, y), r * 6)
                b.setColorAt(0.0, _c(tint, 0.25))
                b.setColorAt(1.0, _c(tint, 0.0))
                p.setBrush(b)
                p.drawEllipse(QPointF(x, y), r * 6, r * 6)
    if sky.get("aurora"):
        _aurora(p, w, h, sky["aurora"], 5)
    bx, by, br = w * sky.get("body_x", 0.78), h * sky.get("body_y", 0.16), min(w, h) * sky.get("body_r", 0.06)
    if sky.get("sun"):
        sun = _c(sky["sun"])
        glow = QRadialGradient(QPointF(bx, by), br * 9)
        glow.setColorAt(0.0, _alpha(sun, 0.9))
        glow.setColorAt(0.12, _alpha(sun, 0.45))
        glow.setColorAt(0.4, _alpha(sun, 0.12))
        glow.setColorAt(1.0, _alpha(sun, 0.0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(bx, by), br * 9, br * 9)
        if sky.get("rays"):  # light shafts through the haze
            p.save()
            for k in range(14):
                a = math.radians(rnd.uniform(25, 155))
                spread = math.radians(rnd.uniform(1.5, 4.5))
                ln = max(w, h) * 1.2
                ray = QPainterPath(QPointF(bx, by))
                ray.lineTo(bx + math.cos(a - spread) * ln, by + math.sin(a - spread) * ln)
                ray.lineTo(bx + math.cos(a + spread) * ln, by + math.sin(a + spread) * ln)
                ray.closeSubpath()
                rg = QRadialGradient(QPointF(bx, by), ln * 0.7)
                rg.setColorAt(0.0, _alpha(sun, 0.16))
                rg.setColorAt(1.0, _alpha(sun, 0.0))
                p.setBrush(rg)
                p.drawPath(ray)
            p.restore()
    if sky.get("moon"):
        _moon(p, bx, by, br, sky["moon"])
    # far cloud sea along the horizon
    sea_y = h * sky.get("sea_y", 0.9)
    for k in range(int(w / 70) + 4):
        draw_cloud(p, -60 + k * 70 + rnd.random() * 30, sea_y + rnd.random() * 24, 180 + rnd.random() * 90,
                   sky, 100 + k, alpha=0.8)
    for k, (fx, fy, fw) in enumerate(sky.get("far_islands", ())):
        draw_island(p, w * fx, h * fy, min(w, h) * fw, sky, 200 + k, haze=0.65, trees=True, depth=0.7)
    for k, (fx, fy, fw) in enumerate(sky.get("clouds", ())):
        draw_cloud(p, w * fx, h * fy, min(w, h) * fw, sky, 300 + k, alpha=0.95)
    for k, (fx, fy, fw, wf) in enumerate(sky.get("near_islands", ())):
        draw_island(p, w * fx, h * fy, min(w, h) * fw, sky, 400 + k, haze=0.22, waterfall=wf, depth=0.85)
    if sky.get("mist"):  # low mist drifting across
        for k in range(5):
            draw_cloud(p, w * (0.1 + k * 0.22), h * (0.55 + 0.08 * (k % 2)), w * 0.35, sky, 500 + k, alpha=0.35,
                       flat=0.2)
    tint = sky.get("tint")
    if tint:
        p.fillRect(0, 0, w, h, _c(tint))
