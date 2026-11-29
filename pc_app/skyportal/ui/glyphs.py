"""Original vector artwork for SkyPortal (element glyphs, figure tokens, app icon).

Everything is drawn with QPainter at runtime -- no third-party or game artwork
is used or shipped.
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QTransform,
                           QPainterPathStroker, QPen, QPixmap, QRadialGradient)

ELEMENT_COLORS = {
    "Magic": "#b76cf2",
    "Water": "#3fa9f5",
    "Fire": "#ff6a3d",
    "Earth": "#b88346",
    "Air": "#8fdcff",
    "Life": "#68d445",
    "Undead": "#a59ac8",
    "Tech": "#f5a524",
    "Light": "#ffe36b",
    "Dark": "#7b62d6",
    "Other": "#c7cde6",
}
GILT_STOPS = ("#fff1b8", "#f6c64f", "#9a6415", "#e7b347", "#fff1b8")
ELEMENTS = ["Magic", "Water", "Fire", "Earth", "Air", "Life", "Undead", "Tech", "Light", "Dark", "Other"]


def element_color(element: str) -> QColor:
    return QColor(ELEMENT_COLORS.get(element, ELEMENT_COLORS["Other"]))


def _star(cx: float, cy: float, r: float, points: int = 5, inner: float = 0.45) -> QPainterPath:
    p = QPainterPath()
    for i in range(points * 2):
        rad = r if i % 2 == 0 else r * inner
        a = -math.pi / 2 + i * math.pi / points
        pt = QPointF(cx + rad * math.cos(a), cy + rad * math.sin(a))
        p.moveTo(pt) if i == 0 else p.lineTo(pt)
    p.closeSubpath()
    return p


def _skull_and_bones(cx: float, cy: float, s: float) -> QPainterPath:
    """A skull over two crossed bones, with a thin gap so the skull sits in front."""
    sy = cy - s * 0.2                                   # the skull's centre, above the bones' crossing
    skull = QPainterPath()
    skull.addEllipse(QPointF(cx, sy - s * 0.12), s * 0.56, s * 0.5)   # cranium
    cheeks = QPainterPath()                             # cheekbones narrowing to the jaw
    cheeks.moveTo(cx - s * 0.5, sy)
    cheeks.cubicTo(cx - s * 0.5, sy + s * 0.25, cx - s * 0.36, sy + s * 0.3, cx - s * 0.3, sy + s * 0.34)
    cheeks.lineTo(cx + s * 0.3, sy + s * 0.34)
    cheeks.cubicTo(cx + s * 0.36, sy + s * 0.3, cx + s * 0.5, sy + s * 0.25, cx + s * 0.5, sy)
    cheeks.closeSubpath()
    jaw = QPainterPath()
    jaw.addRoundedRect(QRectF(cx - s * 0.28, sy + s * 0.22, s * 0.56, s * 0.34), s * 0.1, s * 0.1)
    skull = skull.united(cheeks).united(jaw)
    holes = QPainterPath()
    for side in (-1, 1):                                # eye sockets, tilted toward the nose
        eye = QPainterPath()
        eye.addEllipse(QPointF(0, 0), s * 0.17, s * 0.13)
        holes = holes.united(QTransform().translate(cx + side * s * 0.22, sy - s * 0.02).rotate(side * 14).map(eye))
    nose = QPainterPath()
    nose.moveTo(cx, sy + s * 0.12)
    nose.lineTo(cx - s * 0.07, sy + s * 0.25)
    nose.lineTo(cx + s * 0.07, sy + s * 0.25)
    nose.closeSubpath()
    holes = holes.united(nose)
    for k in (-1, 0, 1):                                # gaps between the teeth
        holes.addRect(QRectF(cx + k * s * 0.1 - s * 0.02, sy + s * 0.38, s * 0.04, s * 0.18))
    holes.setFillRule(Qt.WindingFill)
    skull = skull.subtracted(holes.simplified())

    bones = QPainterPath()
    by, half, thick, knob = cy + s * 0.5, s * 0.82, s * 0.13, s * 0.1
    for ang in (30, -30):
        bone = QPainterPath()
        bone.addRect(QRectF(-half, -thick / 2, 2 * half, thick))
        for end in (-1, 1):
            for side in (-1, 1):
                bone.addEllipse(QPointF(end * half, side * knob * 0.75), knob, knob)
        bone.setFillRule(Qt.WindingFill)
        bones = bones.united(QTransform().translate(cx, by).rotate(ang).map(bone.simplified()))
    gap = QPainterPathStroker()
    gap.setWidth(s * 0.12)
    outline = QPainterPath()
    outline.addEllipse(QPointF(cx, sy - s * 0.12), s * 0.56, s * 0.5)
    outline = outline.united(cheeks).united(jaw)
    bones = bones.subtracted(outline.united(gap.createStroke(outline)))
    return skull.united(bones)


def element_path(element: str, rect: QRectF) -> tuple[QPainterPath, bool]:
    """Path for an element glyph inside rect. Returns (path, stroke_only)."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    cx, cy = x + w / 2, y + h / 2
    s = min(w, h) / 2
    p = QPainterPath()
    if element == "Magic":  # a four-pointed sparkle with a tilted orbit running through it
        spark = _star(cx, cy, s * 0.98, points=4, inner=0.2)
        orbit = QPainterPath()
        orbit.addEllipse(QPointF(0, 0), s * 0.94, s * 0.36)
        hole = QPainterPath()
        hole.addEllipse(QPointF(0, 0), s * 0.78, s * 0.24)
        ring = orbit.subtracted(hole)
        upper = QPainterPath()
        upper.addRect(QRectF(-s * 1.2, -s * 1.2, s * 2.4, s * 1.2))
        tf = QTransform().translate(cx, cy).rotate(-28)
        back, front = tf.map(ring.intersected(upper)), tf.map(ring.subtracted(upper))
        gap = QPainterPathStroker()
        gap.setWidth(s * 0.12)
        # the orbit runs behind the sparkle at the back and across it at the front,
        # with a thin gap where they cross, so it reads as a ring around a star
        back = back.subtracted(spark.united(gap.createStroke(spark)))
        spark = spark.subtracted(front.united(gap.createStroke(front)))
        return spark.united(back).united(front), False
    if element == "Water":  # droplet
        p.moveTo(cx, cy - s)
        p.cubicTo(cx + s * 0.25, cy - s * 0.45, cx + s * 0.8, cy - s * 0.05, cx + s * 0.8, cy + s * 0.3)
        p.arcTo(QRectF(cx - s * 0.8, cy - s * 0.5, s * 1.6, s * 1.6), 0, -180)
        p.cubicTo(cx - s * 0.8, cy - s * 0.05, cx - s * 0.25, cy - s * 0.45, cx, cy - s)
        return p, False
    if element == "Fire":  # flame
        p.moveTo(cx, cy - s)
        p.cubicTo(cx + s * 0.95, cy - s * 0.2, cx + s * 0.85, cy + s * 0.95, cx, cy + s)
        p.cubicTo(cx - s * 0.85, cy + s * 0.95, cx - s * 0.9, cy + s * 0.05, cx - s * 0.35, cy - s * 0.3)
        p.cubicTo(cx - s * 0.3, cy + s * 0.05, cx - s * 0.05, cy + s * 0.15, cx + s * 0.05, cy - s * 0.1)
        p.cubicTo(cx + s * 0.15, cy - s * 0.45, cx - s * 0.05, cy - s * 0.7, cx, cy - s)
        return p, False
    if element == "Earth":  # twin peaks
        p.moveTo(cx - s, cy + s * 0.7)
        p.lineTo(cx - s * 0.35, cy - s * 0.55)
        p.lineTo(cx - s * 0.05, cy)
        p.lineTo(cx + s * 0.35, cy - s * 0.85)
        p.lineTo(cx + s, cy + s * 0.7)
        p.closeSubpath()
        return p, False
    if element == "Air":  # three gusts
        for i, (yo, ln) in enumerate(((-0.5, 1.5), (0.0, 1.9), (0.5, 1.3))):
            yy = cy + yo * s
            left = cx - s
            p.moveTo(left, yy)
            p.lineTo(left + ln * s * 0.75, yy)
            p.arcTo(QRectF(left + ln * s * 0.75 - s * 0.22, yy - s * 0.44, s * 0.44, s * 0.44), -90, 270)
        return p, True
    if element == "Life":  # leaf
        p.moveTo(cx - s * 0.85, cy + s * 0.85)
        p.cubicTo(cx - s * 0.9, cy - s * 0.3, cx - s * 0.1, cy - s * 0.95, cx + s * 0.9, cy - s * 0.9)
        p.cubicTo(cx + s * 0.95, cy + s * 0.1, cx + s * 0.3, cy + s * 0.9, cx - s * 0.85, cy + s * 0.85)
        return p, False
    if element == "Undead":  # skull and crossbones
        return _skull_and_bones(cx, cy, s), False
    if element == "Tech":  # gear
        teeth = 8
        for i in range(teeth * 2):
            a = i * math.pi / teeth
            r = s if i % 2 == 0 else s * 0.72
            a1, a2 = a - math.pi / teeth / 2, a + math.pi / teeth / 2
            p1 = QPointF(cx + r * math.cos(a1), cy + r * math.sin(a1))
            p2 = QPointF(cx + r * math.cos(a2), cy + r * math.sin(a2))
            if i == 0:
                p.moveTo(p1)
            else:
                p.lineTo(p1)
            p.lineTo(p2)
        p.closeSubpath()
        hole = QPainterPath()
        hole.addEllipse(QPointF(cx, cy), s * 0.3, s * 0.3)
        return p.subtracted(hole), False
    if element == "Light":  # sun
        p.addEllipse(QPointF(cx, cy), s * 0.45, s * 0.45)
        rays = 8
        for i in range(rays):
            a = i * 2 * math.pi / rays
            tip = QPointF(cx + s * math.cos(a), cy + s * math.sin(a))
            l = QPointF(cx + s * 0.6 * math.cos(a - 0.2), cy + s * 0.6 * math.sin(a - 0.2))
            r = QPointF(cx + s * 0.6 * math.cos(a + 0.2), cy + s * 0.6 * math.sin(a + 0.2))
            ray = QPainterPath(l)
            ray.lineTo(tip)
            ray.lineTo(r)
            ray.closeSubpath()
            p = p.united(ray)
        return p, False
    if element == "Dark":  # crescent moon
        p.addEllipse(QPointF(cx, cy), s * 0.9, s * 0.9)
        bite = QPainterPath()
        bite.addEllipse(QPointF(cx + s * 0.45, cy - s * 0.25), s * 0.75, s * 0.75)
        return p.subtracted(bite), False
    # Other: diamond
    p.moveTo(cx, cy - s)
    p.lineTo(cx + s * 0.7, cy)
    p.lineTo(cx, cy + s)
    p.lineTo(cx - s * 0.7, cy)
    p.closeSubpath()
    return p, False


def draw_glyph(painter: QPainter, element: str, rect: QRectF, color: QColor) -> None:
    path, stroke = element_path(element, rect)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    if stroke:
        pen = QPen(color, max(1.5, rect.width() * 0.11), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
    else:
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
    painter.drawPath(path)
    painter.restore()


def _rim_gradient(rect: QRectF, stops=None) -> QLinearGradient:
    g = QLinearGradient(rect.topLeft(), QPointF(rect.x() + rect.width() * 0.35, rect.bottom()))
    for t, c in zip((0.0, 0.3, 0.55, 0.8, 1.0), stops or GILT_STOPS):
        g.setColorAt(t, QColor(c))
    return g


def _shape(painter: QPainter, rect: QRectF, square: bool) -> None:
    if square:
        painter.drawRoundedRect(rect, rect.width() * 0.18, rect.width() * 0.18)
    else:
        painter.drawEllipse(rect)


def _shape_path(rect: QRectF, square: bool) -> QPainterPath:
    path = QPainterPath()
    if square:
        path.addRoundedRect(rect, rect.width() * 0.18, rect.width() * 0.18)
    else:
        path.addEllipse(rect)
    return path


def _muted(col: QColor, dark_ground: bool) -> QColor:
    """Element colour toned down to a natural pigment (less saturated, never neon)."""
    h, s, v, a = col.getHsvF()
    h = max(0.0, h)
    return QColor.fromHsvF(h, s * 0.72, min(1.0, v * (0.95 if dark_ground else 0.8)), a)


def draw_emboss(painter: QPainter, element: str, rect: QRectF, col: QColor, dark_ground: bool) -> None:
    """The element glyph pressed into metal: a dark lower edge, a lit upper edge,
    then the pigment with a top-to-bottom sheen."""
    path, stroke = element_path(element, rect)
    s = rect.width()
    if stroke:  # outline glyphs (air) become solid strokes for the relief
        st = QPainterPathStroker()
        st.setWidth(max(1.5, s * 0.12))
        st.setCapStyle(Qt.RoundCap)
        st.setJoinStyle(Qt.RoundJoin)
        path = st.createStroke(path)
    off = max(0.6, s * 0.035)
    painter.save()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(0, 0, 0, 150 if dark_ground else 110))
    painter.drawPath(path.translated(off, off))
    painter.setBrush(QColor(255, 255, 255, 70 if dark_ground else 120))
    painter.drawPath(path.translated(-off * 0.7, -off * 0.7))
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0.0, col.lighter(135))
    g.setColorAt(0.55, col)
    g.setColorAt(1.0, col.darker(140))
    painter.setBrush(g)
    painter.drawPath(path)
    painter.restore()


def draw_token(painter: QPainter, center: QPointF, radius: float, element: str,
               dim: bool = False, kind: str = "") -> None:
    """A figure medallion: a brushed-metal rim, an enamel face with grain, and the
    element glyph embossed in its pigment (or the user's own element emblem)."""
    from . import textures as X
    from . import theme as T

    if not _IMAGES:  # the figure stand-ins made in Blender (unless you chose your own emblems)
        from . import stage as ST
        box = QRectF(center.x() - radius * 1.1, center.y() - radius * 1.1, radius * 2.2, radius * 2.2)
        if ST.draw_figure(painter, box, kind, element, dim):
            return
    th = T.current
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    square = kind in ("Item", "Trap", "Trophy")
    col = _muted(element_color(element), True)
    if dim:
        painter.setOpacity(0.5)
        g = (col.red() + col.green() + col.blue()) // 3
        col = QColor(g, g, g)
    outer = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
    # soft contact shadow
    sh = QRadialGradient(center + QPointF(radius * 0.08, radius * 0.18), radius * 1.15)
    sh.setColorAt(0.75, QColor(0, 0, 0, 110 if th.dark else 70))
    sh.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.setPen(Qt.NoPen)
    painter.setBrush(sh)
    painter.drawEllipse(center + QPointF(radius * 0.08, radius * 0.18), radius * 1.15, radius * 1.15)
    # brushed-metal rim: a conical sweep of light and dark
    rim_stops = th.coin_rim
    cg = QConicalGradient(center, 135)
    for t, c in ((0.0, rim_stops[0]), (0.12, rim_stops[1]), (0.3, rim_stops[2]), (0.5, rim_stops[3]),
                 (0.62, rim_stops[1]), (0.8, rim_stops[2]), (1.0, rim_stops[0])):
        cg.setColorAt(t, QColor(c))
    painter.setBrush(cg)
    _shape(painter, outer, square)
    rim_path = _shape_path(outer, square)
    X.overlay(painter, rim_path, "grain", 0.25, scale=radius / 60)
    rim = max(1.5, radius * 0.14)
    face = outer.adjusted(rim, rim, -rim, -rim)
    # bevel between rim and face
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor(0, 0, 0, 120), max(1.0, radius * 0.05)))
    _shape(painter, face.adjusted(-0.5, -0.5, 0.5, 0.5), square)
    fg = QRadialGradient(center + QPointF(-radius * 0.25, -radius * 0.3), radius * 1.15)
    fg.setColorAt(0.0, QColor(th.coin_face[0]))
    fg.setColorAt(0.6, QColor(th.coin_face[1]))
    fg.setColorAt(1.0, QColor(th.coin_face[2]))
    painter.setPen(Qt.NoPen)
    painter.setBrush(fg)
    face_path = _shape_path(face, square)
    painter.drawPath(face_path)
    X.overlay(painter, face_path, "mottle", 0.35, scale=radius / 70, offset=center)
    # glossy enamel: one soft highlight, under the glyph or emblem
    hl = QRadialGradient(center + QPointF(-radius * 0.35, -radius * 0.45), radius * 0.7)
    hl.setColorAt(0.0, QColor(255, 255, 255, 50))
    hl.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(hl)
    painter.drawPath(face_path)
    img = _IMAGES.get(element)
    if img is not None:
        if dim:
            img = _GRAY[element]
        ir = face.width() * 0.44
        painter.drawImage(QRectF(center.x() - ir, center.y() - ir, ir * 2, ir * 2), img)
    else:
        gr = radius * 0.46
        draw_emboss(painter, element, QRectF(center.x() - gr, center.y() - gr, gr * 2, gr * 2), col, True)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, 90), max(0.8, radius * 0.025)))
    _shape(painter, outer.adjusted(radius * 0.03, radius * 0.03, -radius * 0.03, -radius * 0.03), square)
    painter.restore()


@lru_cache(maxsize=256)
def token_pixmap(element: str, size: int, kind: str = "", dim: bool = False) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    draw_token(p, QPointF(size / 2, size / 2), size / 2 - 1, element, dim, kind)
    p.end()
    return pm


def user_emblems() -> bool:
    """True when the user has pointed SkyPortal at their own element emblems."""
    return bool(_IMAGES)


@lru_cache(maxsize=64)
def glyph_icon(element: str, size: int = 20) -> QIcon:
    if element in _IMAGES:
        return QIcon(token_pixmap(element, size))
    from . import stage as ST
    med = ST.element_image(element)
    if med is not None:  # the element medallion made in Blender
        pm = QPixmap.fromImage(med.scaled(size * 2, size * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        pm.setDevicePixelRatio(2.0)
        return QIcon(pm)
    from . import theme as T

    pm = QPixmap(size * 2, size * 2)  # drawn at 2x for a crisp relief
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    draw_emboss(p, element, QRectF(2, 2, size - 4, size - 4), _muted(element_color(element), T.current.dark),
                T.current.dark)
    p.end()
    return QIcon(pm)


# --- optional user-supplied element emblems ---------------------------------
# These are loaded at runtime from the user's own files and are never bundled
# with SkyPortal.
_IMAGES: dict[str, QImage] = {}
_GRAY: dict[str, QImage] = {}
EMBLEM_PATTERN = "{element}SymbolSkylanders.png"


def find_element_images(folder: Path) -> dict[str, Path]:
    """Element emblem files in a folder: <Element>/<Element>SymbolSkylanders.png,
    <Element>SymbolSkylanders.png or <Element>.png."""
    found: dict[str, Path] = {}
    folder = Path(folder)
    for el in ELEMENTS:
        name = EMBLEM_PATTERN.format(element=el)
        for cand in (folder / el / name, folder / name, folder / f"{el}.png", folder / f"{el.lower()}.png"):
            if cand.is_file():
                found[el] = cand
                break
    return found


def set_element_images(folder: Path | None) -> list[str]:
    """Use emblem images from folder (None = built-in artwork). Returns the elements loaded."""
    _IMAGES.clear()
    _GRAY.clear()
    if folder:
        for el, path in find_element_images(Path(folder)).items():
            img = QImage(str(path))
            if img.isNull():
                continue
            img = img.convertToFormat(QImage.Format_ARGB32).scaled(
                256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            _IMAGES[el] = img
            gray = img.convertToFormat(QImage.Format_Grayscale8).convertToFormat(QImage.Format_ARGB32)
            gray.setAlphaChannel(img.convertToFormat(QImage.Format_Alpha8))
            _GRAY[el] = gray
    token_pixmap.cache_clear()
    glyph_icon.cache_clear()
    return sorted(_IMAGES)


def draw_app_logo(painter: QPainter, rect: QRectF) -> None:
    """SkyPortal logo: a glowing portal ring with a spark in the middle."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    c = rect.center()
    r = min(rect.width(), rect.height()) / 2
    glow = QRadialGradient(c, r)
    glow.setColorAt(0.55, QColor(255, 236, 200, 60))
    glow.setColorAt(1.0, QColor(255, 236, 200, 0))
    painter.setPen(Qt.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(c, r, r)
    ring = QLinearGradient(rect.topLeft(), rect.bottomRight())
    ring.setColorAt(0, QColor("#f4efe2"))
    ring.setColorAt(0.5, QColor("#b9a98a"))
    ring.setColorAt(1, QColor("#6f6350"))
    painter.setPen(QPen(QBrush(ring), r * 0.2))
    painter.setBrush(QColor("#1e2a3a"))
    painter.drawEllipse(c, r * 0.68, r * 0.68)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#fff4cf"))
    painter.drawPath(_star(c.x(), c.y(), r * 0.38, 4, 0.32))
    painter.restore()


def ui_icon(name: str, size: int = 22, color: str = "#f7e6bd") -> QIcon:
    """Small drawn interface icons ("gear", "refresh") that don't depend on fonts."""
    pm = QPixmap(size * 2, size * 2)  # drawn at 2x for crisp edges
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    col = QColor(color)
    r = QRectF(2, 2, size - 4, size - 4)
    if name == "gear":
        path, _ = element_path("Tech", r)
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPath(path)
    elif name == "refresh":
        pen = QPen(col, size * 0.12, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        inner = r.adjusted(size * 0.1, size * 0.1, -size * 0.1, -size * 0.1)
        p.drawArc(inner, 60 * 16, 290 * 16)
        c = inner.center()
        rad = inner.width() / 2
        a = math.radians(60)
        tip = QPointF(c.x() + rad * math.cos(a), c.y() - rad * math.sin(a))
        head = QPainterPath(tip + QPointF(-size * 0.02, -size * 0.2))
        head.lineTo(tip + QPointF(size * 0.2, size * 0.04))
        head.lineTo(tip + QPointF(-size * 0.16, size * 0.12))
        head.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPath(head)
    p.end()
    return QIcon(pm)


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        draw_app_logo(p, QRectF(0, 0, size, size))
        p.end()
        icon.addPixmap(pm)
    return icon
