"""Portal design concepts (not wired into the app): a two-tier stone ring with
square buttresses capped by metal pyramid points, after the user's sketch.

Renders five stone treatments to <out>/concept_<n>.png and a contact sheet.
Usage: python portal_concepts.py <photos dir> <out dir>
"""
import math
import random
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient, QTransform)

PHOTOS = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
app = QGuiApplication([])
from PySide6.QtGui import QFontDatabase
QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\segoeui.ttf")
_cache = {}


def photo(name):
    if name not in _cache:
        _cache[name] = QPixmap(str(PHOTOS / f"{name}.jpg"))
    return _cache[name]


# light: from the upper left, a little toward the viewer (x right, y toward viewer, z up)
L = (-0.55, 0.45, 0.70)
_n = math.sqrt(sum(v * v for v in L))
L = tuple(v / _n for v in L)
AMB = 0.32


def lambert(nx, ny, nz):
    return AMB + (1 - AMB) * max(0.0, nx * L[0] + ny * L[1] + nz * L[2])


class Ring:
    def __init__(self, w, h):
        self.R = min(w * 0.40, h * 0.62)
        self.cx = w / 2
        self.ry = self.R * 0.40           # camera elevation
        self.H = self.R * 0.44            # wall height
        self.h1 = self.R * 0.19           # upper course (big blocks)
        self.base = h * 0.5 + self.R * 0.36  # screen y of the ground at the ring's centre line

    def pt(self, a, r, z):
        return QPointF(self.cx + self.R * r * math.cos(a), self.base + self.ry * r * math.sin(a) - z)


def quad_path(pts):
    path = QPainterPath(pts[0])
    for q in pts[1:]:
        path.lineTo(q)
    path.closeSubpath()
    return path


def arc_face(ring, a0, a1, r, z0, z1, steps=8):
    """A curved vertical face at radius r from angle a0 to a1, between heights z0 and z1."""
    top = [ring.pt(a0 + (a1 - a0) * k / steps, r, z1) for k in range(steps + 1)]
    bot = [ring.pt(a0 + (a1 - a0) * k / steps, r, z0) for k in range(steps, -1, -1)]
    return quad_path(top + bot)


def top_face(ring, a0, a1, r0, r1, z, steps=8):
    outer = [ring.pt(a0 + (a1 - a0) * k / steps, r1, z) for k in range(steps + 1)]
    inner = [ring.pt(a0 + (a1 - a0) * k / steps, r0, z) for k in range(steps, -1, -1)]
    return quad_path(outer + inner)


def radial_face(ring, a, r0, r1, z0, z1):
    return quad_path([ring.pt(a, r0, z1), ring.pt(a, r1, z1), ring.pt(a, r1, z0), ring.pt(a, r0, z0)])


class Painter:
    def __init__(self, p, style, ring):
        self.p, self.s, self.ring = p, style, ring

    def stone(self, path, light, seed, scale=1.0):
        p, s = self.p, self.s
        brush = QBrush(photo(s["texture"]))
        t = QTransform()
        rnd = random.Random(seed)
        t.translate(rnd.uniform(0, 700), rnd.uniform(0, 700))
        t.scale(s.get("tex_scale", 0.55) * scale, s.get("tex_scale", 0.55) * scale)
        brush.setTransform(t)
        p.setPen(Qt.NoPen)
        p.setBrush(brush)
        p.drawPath(path)
        if s.get("lift"):  # raise a very dark photo's tones so the stone's form reads
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_Screen)
            p.setBrush(QColor(s["lift"]))
            p.drawPath(path)
            p.restore()
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        tint = QColor(s["tint"])
        var = rnd.uniform(-0.07, 0.07)  # every stone a slightly different shade
        k = max(0.0, min(1.0, light * s.get("contrast", 1.0) + var))
        p.setBrush(QColor(int(tint.red() * k), int(tint.green() * k), int(tint.blue() * k)))
        p.drawPath(path)
        p.restore()
        if s.get("moss") and rnd.random() < s["moss"]:
            self.moss(path, rnd)

    def moss(self, path, rnd):
        """Moss in the stone's shade: dark olive, feathered edges, gathered low and on tops."""
        p = self.p
        b = path.boundingRect()
        brush = QBrush(photo("moss"))
        t = QTransform()
        t.translate(rnd.uniform(0, 600), rnd.uniform(0, 600))
        t.scale(0.3, 0.3)
        brush.setTransform(t)
        p.save()
        p.setClipPath(path)
        p.setPen(Qt.NoPen)
        for _ in range(2):
            x = b.x() + rnd.random() * b.width()
            y = b.y() + b.height() * rnd.uniform(0.4, 1.0)
            r = max(b.width(), b.height()) * rnd.uniform(0.2, 0.45)
            for k, op in ((1.0, 0.18), (0.75, 0.22), (0.5, 0.3)):  # soft falloff
                mask = QPainterPath()
                mask.addEllipse(QPointF(x, y), r * k, r * k * 0.55)
                p.setOpacity(op)
                p.setBrush(brush)
                p.drawPath(mask)
        p.setOpacity(1.0)
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        p.setBrush(QColor("#9a9a86"))
        p.drawPath(path)
        p.restore()

    def edge(self, path, alpha):
        self.p.setPen(QPen(QColor(255, 255, 255, int(alpha)), 1.0))
        self.p.setBrush(Qt.NoBrush)
        self.p.drawPath(path)

    def outline(self, path, alpha=110):
        self.p.setPen(QPen(QColor(0, 0, 0, alpha), 1.0))
        self.p.setBrush(Qt.NoBrush)
        self.p.drawPath(path)

    def metal(self, path, light, seed, spec):
        p, s = self.p, self.s
        brush = QBrush(photo("metal_brushed"))
        t = QTransform()
        t.rotate(random.Random(seed).uniform(-30, 30))
        t.scale(0.6, 0.6)
        brush.setTransform(t)
        p.setPen(Qt.NoPen)
        p.setBrush(brush)
        p.drawPath(path)
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        tint = QColor(s.get("metal", "#d6dbe2"))
        k = max(0.0, min(1.0, light))
        p.setBrush(QColor(int(tint.red() * k), int(tint.green() * k), int(tint.blue() * k)))
        p.drawPath(path)
        p.restore()
        if spec > 0:  # a sharp specular streak on faces turned to the light
            b = path.boundingRect()
            g = QLinearGradient(b.topLeft(), b.bottomRight())
            g.setColorAt(0.25, QColor(255, 255, 255, 0))
            g.setColorAt(0.45, QColor(255, 255, 255, int(170 * spec)))
            g.setColorAt(0.6, QColor(255, 255, 255, 0))
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_Screen)
            p.setBrush(g)
            p.drawPath(path)
            p.restore()
        p.setPen(QPen(QColor(0, 0, 0, 140), 0.8))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)


def render(style, w=1100, h=760):
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    # a plain studio backdrop, so only the stone is judged
    bg = QRadialGradient(QPointF(w * 0.5, h * 0.42), w * 0.75)
    bg.setColorAt(0.0, QColor("#3a3d44"))
    bg.setColorAt(1.0, QColor("#15161a"))
    p.fillRect(0, 0, w, h, bg)
    ring = Ring(w, h)
    P = Painter(p, style, ring)
    R, H, h1 = ring.R, ring.H, ring.h1
    z_floor = H - h1 * 0.55
    rnd = random.Random(3)

    # ground shadow
    p.save()
    p.translate(ring.cx, ring.base + R * 0.02)
    p.scale(1.0, ring.ry / R)
    sh = QRadialGradient(QPointF(0, 0), R * 1.25)
    sh.setColorAt(0.75, QColor(0, 0, 0, 150))
    sh.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(sh)
    p.drawEllipse(QPointF(0, 0), R * 1.25, R * 1.25)
    p.restore()

    # pillars: 8 square buttresses, standing proud of the wall and above it
    n_p = 8
    p_off = 0.2
    p_ang = [p_off + 2 * math.pi * k / n_p for k in range(n_p)]
    p_half = 0.085  # half width in radians
    p_r0, p_r1 = 0.84, 1.07
    p_top = H + R * 0.05

    def in_pillar(a):
        for pa in p_ang:
            d = (a - pa + math.pi) % (2 * math.pi) - math.pi
            if abs(d) < p_half + 0.01:
                return True
        return False

    # ---- floor inside the ring: smooth stone, a soft light at its edge
    floor = QPainterPath()
    floor.addEllipse(QRectF(ring.cx - R * 0.86, ring.base - z_floor - ring.ry * 0.86, R * 1.72, ring.ry * 1.72))
    P.stone(floor, 0.45, 77, scale=1.4)
    p.save()
    p.setClipPath(floor)
    p.translate(ring.cx, ring.base - z_floor)
    p.scale(1.0, ring.ry / R)
    glow = QRadialGradient(QPointF(0, 0), R * 0.86)
    glow.setColorAt(0.7, QColor(170, 210, 255, 0))
    glow.setColorAt(1.0, QColor(170, 210, 255, 80))
    p.setCompositionMode(QPainter.CompositionMode_Screen)
    p.setPen(Qt.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(0, 0), R * 0.86, R * 0.86)
    p.restore()

    # ---- faces, painted back to front
    faces = []  # (depth, kind, data)
    n1 = 22  # big blocks in the upper course
    gap = 0.005
    for k in range(n1):
        a0 = 2 * math.pi * k / n1 + gap
        a1 = 2 * math.pi * (k + 1) / n1 - gap
        am = (a0 + a1) / 2
        if in_pillar(am):
            continue
        depth = math.sin(am)
        faces.append((depth - 0.001, "inner_upper", (a0, a1, k)))
        faces.append((depth, "top_upper", (a0, a1, k)))
        faces.append((depth + 0.001, "outer_upper", (a0, a1, k)))
    rows = 3
    n2 = 40
    for j in range(rows):
        for k in range(n2):
            off = (0.5 if j % 2 else 0.0)
            a0 = 2 * math.pi * (k + off) / n2 + gap * 0.8
            a1 = 2 * math.pi * (k + off + 1) / n2 - gap * 0.8
            am = (a0 + a1) / 2
            if in_pillar(am):
                continue
            faces.append((math.sin(am) + 0.0005, "brick", (a0, a1, j, k)))
    for k, pa in enumerate(p_ang):
        faces.append((math.sin(pa) + 0.01, "pillar", (pa, k)))
    faces.sort(key=lambda f: f[0])

    # mortar behind every course: the joints show mortar, never empty space
    def mortar(path, light):
        P.stone(path, light * 0.38, 9999, scale=1.6)
    mortar(arc_face(ring, math.pi, 2 * math.pi, 0.86, z_floor, H, steps=48), 0.8)
    mortar(top_face(ring, 0, 2 * math.pi, 0.86, 1.0, H, steps=96), 1.0)
    mortar(arc_face(ring, 0, math.pi, 0.995, 0, H, steps=48), 0.9)

    lower_top = H - h1
    brick_h = lower_top / rows
    for depth, kind, data in faces:
        if kind == "inner_upper":
            a0, a1, k = data
            am = (a0 + a1) / 2
            if math.sin(am) >= 0:
                continue  # inner faces only show on the far side
            face = arc_face(ring, a0, a1, 0.86, z_floor, H)
            P.stone(face, lambert(-math.cos(am), -math.sin(am), 0) * 0.9, 1000 + k)
            P.outline(face, 90)
        elif kind == "top_upper":
            a0, a1, k = data
            face = top_face(ring, a0, a1, 0.86, 1.0, H)
            P.stone(face, lambert(0, 0, 1), 2000 + k)
            P.outline(face, 80)
        elif kind == "outer_upper":
            a0, a1, k = data
            am = (a0 + a1) / 2
            if math.sin(am) < -0.05:
                continue
            face = arc_face(ring, a0, a1, 1.0, lower_top, H)
            P.stone(face, lambert(math.cos(am), math.sin(am), 0), 3000 + k)
            P.edge(arc_face(ring, a0, a1, 1.0, H - 1.2, H), 60)  # the worn top arris catches light
            P.outline(face, 110)
        elif kind == "brick":
            a0, a1, j, k = data
            am = (a0 + a1) / 2
            if math.sin(am) < -0.05:
                continue
            z0 = j * brick_h + 1.0
            z1 = (j + 1) * brick_h - 1.0
            face = arc_face(ring, a0, a1, 0.99, z0, z1, steps=4)
            P.stone(face, lambert(math.cos(am), math.sin(am), 0) * 0.92, 4000 + j * 100 + k, scale=0.8)
            P.outline(face, 120)
        elif kind == "pillar":
            pa, k = data
            a0, a1 = pa - p_half, pa + p_half
            s_ = math.sin(pa)
            # side faces (the one turned to the viewer shows)
            for a_side, sign in ((a0, -1), (a1, 1)):
                tx, ty = -math.sin(a_side) * sign, math.cos(a_side) * sign
                if ty > -0.2:
                    face = radial_face(ring, a_side, p_r0 if s_ < 0 else 1.0, p_r1, 0 if s_ >= 0 else z_floor, p_top)
                    P.stone(face, lambert(tx, ty, 0) * 0.95, 5000 + k * 3 + (sign > 0))
                    P.outline(face, 120)
            if s_ < 0:  # far pillars: their inner face shows above the floor
                face = arc_face(ring, a0, a1, p_r0, z_floor, p_top, steps=4)
                P.stone(face, lambert(-math.cos(pa), -math.sin(pa), 0) * 0.9, 5100 + k)
                P.outline(face, 120)
            else:
                face = arc_face(ring, a0, a1, p_r1, 0, p_top, steps=4)
                P.stone(face, lambert(math.cos(pa), math.sin(pa), 0), 5200 + k)
                P.edge(arc_face(ring, a0, a1, p_r1, lower_top - 1, lower_top + 1, steps=4), 40)
                P.outline(face, 130)
                # a course line where the pillar's two blocks meet
                p.setPen(QPen(QColor(0, 0, 0, 120), 1.2))
                p.drawPath(arc_face(ring, a0, a1, p_r1, lower_top, lower_top, steps=4))
            top = top_face(ring, a0, a1, p_r0, p_r1, p_top, steps=4)
            P.stone(top, lambert(0, 0, 1), 5300 + k)
            P.outline(top, 120)
            # the metal point: a four-sided pyramid on the pillar's cap
            inset = 0.12
            ia0, ia1 = a0 + p_half * inset, a1 - p_half * inset
            ir0, ir1 = p_r0 + (p_r1 - p_r0) * inset, p_r1 - (p_r1 - p_r0) * inset
            corners = {"oa0": ring.pt(ia0, ir1, p_top), "oa1": ring.pt(ia1, ir1, p_top),
                       "ia0": ring.pt(ia0, ir0, p_top), "ia1": ring.pt(ia1, ir0, p_top)}
            mr = (ir0 + ir1) / 2
            apex = ring.pt(pa, mr, p_top + R * 0.15)
            pyr = [("outer", corners["oa0"], corners["oa1"], (math.cos(pa), math.sin(pa))),
                   ("inner", corners["ia1"], corners["ia0"], (-math.cos(pa), -math.sin(pa))),
                   ("side0", corners["ia0"], corners["oa0"], (math.sin(pa), -math.cos(pa))),
                   ("side1", corners["oa1"], corners["ia1"], (-math.sin(pa), math.cos(pa)))]
            # draw the faces turned away first
            pyr.sort(key=lambda f: f[3][1])
            for name, q0, q1, (nx, ny) in pyr:
                if ny < -0.6 and s_ >= 0:
                    continue
                nz = 0.62
                ln = math.sqrt(nx * nx + ny * ny + nz * nz)
                lt = lambert(nx / ln, ny / ln, nz / ln)
                tri = quad_path([q0, q1, apex])
                P.metal(tri, lt * 1.05, 6000 + k * 4 + len(name), max(0.0, lt - 0.62) * 2.2)
    p.setPen(QColor(220, 222, 228))
    f = QFont("Segoe UI")
    f.setPointSizeF(15)
    p.setFont(f)
    p.drawText(QRectF(28, h - 56, w - 56, 34), Qt.AlignLeft | Qt.AlignVCenter, style["label"])
    p.end()
    return img


STYLES = [
    dict(label="1  Weathered limestone", texture="rock_dark", tint="#ece6dc", tex_scale=0.5),
    dict(label="2  Dark granite", texture="rock_granite", tint="#e8ebf0", tex_scale=0.55, contrast=1.1, lift="#4a4e58"),
    dict(label="3  Mossy ruin", texture="rock_dark", tint="#d8d6cc", tex_scale=0.5, moss=0.55),
    dict(label="4  Sandstone", texture="rock_dark", tint="#f0c995", tex_scale=0.5, metal="#e0c9a6"),
    dict(label="5  Blue slate", texture="rock_dark", tint="#a9b8cf", tex_scale=0.45, contrast=1.1),
]

sheet = QImage(1100 * 2, 760 * 3, QImage.Format_ARGB32_Premultiplied)
sheet.fill(QColor("#111216"))
sp = QPainter(sheet)
for i, st in enumerate(STYLES):
    im = render(st)
    im.save(str(OUT / f"concept_{i + 1}.png"))
    sp.drawImage((i % 2) * 1100, (i // 2) * 760, im)
    print("wrote", i + 1)
sp.end()
sheet.scaled(1100, 1140, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(OUT / "concepts_sheet.png"))
