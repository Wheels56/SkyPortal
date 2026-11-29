"""Procedural textures (pure Python, cached): tileable fractal value noise.

Used as overlays: draw a shape in its colour, then lay a noise tile over it
with an Overlay or Multiply composition so it reads as stone, rock, grass or
cloud instead of flat paint. Each texture is generated once per run.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPixmap, QTransform


def _lattice(rnd: random.Random, n: int) -> list[list[float]]:
    return [[rnd.random() for _ in range(n)] for _ in range(n)]


def _fbm(size: int, seed: int, base: int, octaves: int, persistence: float, ridged: bool = False) -> list[float]:
    """Tileable fractal value noise, values 0..1, row-major size*size."""
    rnd = random.Random(seed)
    out = [0.0] * (size * size)
    amp, total = 1.0, 0.0
    cells = base
    for _ in range(octaves):
        g = _lattice(rnd, cells)
        step = size / cells
        for y in range(size):
            fy = y / step
            y0 = int(fy) % cells
            y1 = (y0 + 1) % cells
            ty = fy - int(fy)
            ty = ty * ty * (3 - 2 * ty)
            row0, row1 = g[y0], g[y1]
            o = y * size
            for x in range(size):
                fx = x / step
                x0 = int(fx) % cells
                x1 = (x0 + 1) % cells
                tx = fx - int(fx)
                tx = tx * tx * (3 - 2 * tx)
                a = row0[x0] + (row0[x1] - row0[x0]) * tx
                b = row1[x0] + (row1[x1] - row1[x0]) * tx
                v = a + (b - a) * ty
                if ridged:
                    v = 1.0 - abs(v * 2 - 1)
                out[o + x] += v * amp
        total += amp
        amp *= persistence
        cells *= 2
    return [v / total for v in out]


def _to_image(vals: list[float], size: int, contrast: float) -> QImage:
    img = QImage(size, size, QImage.Format_RGB32)
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    for y in range(size):
        o = y * size
        for x in range(size):
            v = (vals[o + x] - lo) / span
            v = 0.5 + (v - 0.5) * contrast
            g = max(0, min(255, int(v * 255)))
            img.setPixel(x, y, 0xFF000000 | (g << 16) | (g << 8) | g)
    return img


@lru_cache(maxsize=16)
def noise_pixmap(kind: str) -> QPixmap:
    """grain: fine speckle (stone, rock); mottle: broad patches (grass, moss, cloud);
    ridge: veined cracks (stone)."""
    if kind == "grain":
        vals = _fbm(160, 11, 20, 3, 0.6)
        return QPixmap.fromImage(_to_image(vals, 160, 1.6))
    if kind == "ridge":
        vals = _fbm(192, 23, 4, 4, 0.55, ridged=True)
        vals = [v ** 6 for v in vals]
        return QPixmap.fromImage(_to_image(vals, 192, 1.0))
    vals = _fbm(192, 7, 4, 5, 0.55)  # mottle
    return QPixmap.fromImage(_to_image(vals, 192, 1.4))


def overlay(p: QPainter, path: QPainterPath, kind: str = "grain", strength: float = 0.35, scale: float = 1.0,
            mode=QPainter.CompositionMode_Overlay, offset: QPointF = QPointF(0, 0)) -> None:
    """Lay a noise texture over `path` (already painted) at `strength` 0..1."""
    brush = QBrush(noise_pixmap(kind))
    if kind == "grain":
        scale = min(scale, 0.9)  # grain is never enlarged; it would turn blocky
    t = QTransform()
    t.translate(offset.x(), offset.y())
    t.scale(scale, scale)
    brush.setTransform(t)
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setClipPath(path, Qt.IntersectClip)
    p.setCompositionMode(mode)
    p.setOpacity(strength)
    p.setPen(Qt.NoPen)
    p.setBrush(brush)
    p.drawPath(path)
    p.restore()


def speckle(p: QPainter, path: QPainterPath, color: QColor, count: int, size: float, seed: int) -> None:
    """Scatter small flecks (mica, lichen, dust) inside `path`."""
    rect = path.boundingRect()
    rnd = random.Random(seed)
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    p.setPen(Qt.NoPen)
    for _ in range(count):
        x = rect.x() + rnd.random() * rect.width()
        y = rect.y() + rnd.random() * rect.height()
        c = QColor(color)
        c.setAlphaF(color.alphaF() * (0.3 + rnd.random() * 0.7))
        p.setBrush(c)
        r = size * (0.4 + rnd.random())
        p.drawEllipse(QPointF(x, y), r, r * (0.6 + rnd.random() * 0.4))
    p.restore()


def crack(p: QPainter, start: QPointF, length: float, angle: float, color: QColor, width: float, seed: int,
          branches: int = 2) -> None:
    """A hairline crack: a jittered polyline that thins out, with a branch or two."""
    from PySide6.QtGui import QPen

    rnd = random.Random(seed)
    pts = [start]
    a = angle
    seg = length / 8
    for _ in range(8):
        a += rnd.uniform(-0.6, 0.6)
        last = pts[-1]
        pts.append(QPointF(last.x() + math.cos(a) * seg, last.y() + math.sin(a) * seg))
    for i in range(len(pts) - 1):
        w = width * (1 - i / len(pts)) + 0.3
        p.setPen(QPen(color, w, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(pts[i], pts[i + 1])
    for b in range(branches):
        k = rnd.randint(2, 6)
        if k < len(pts):
            crack(p, pts[k], length * 0.35, a + rnd.choice((-1, 1)) * rnd.uniform(0.6, 1.2), color, width * 0.6,
                  seed + 31 * (b + 1), branches=0)


# --- photographic textures (CC0, see photos/SOURCES.md) ----------------------------
PHOTO_DIR = __import__("pathlib").Path(__file__).with_name("photos")


@lru_cache(maxsize=32)
def photo(name: str) -> QPixmap:
    """A photo texture by file stem (e.g. 'rock_dark'); a grey tile if missing."""
    pm = QPixmap(str(PHOTO_DIR / f"{name}.jpg"))
    if pm.isNull():
        pm = QPixmap(64, 64)
        pm.fill(QColor(128, 128, 128))
    return pm


def photo_brush(name: str, scale: float = 1.0, offset: QPointF = QPointF(0, 0)) -> QBrush:
    brush = QBrush(photo(name))
    t = QTransform()
    t.translate(offset.x(), offset.y())
    t.scale(scale, scale)
    brush.setTransform(t)
    return brush


def fill_photo(p: QPainter, path: QPainterPath, name: str, scale: float = 1.0,
               offset: QPointF = QPointF(0, 0), opacity: float = 1.0, mode=None) -> None:
    """Fill `path` with a photo texture (optionally blended with `mode`)."""
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if mode is not None:
        p.setCompositionMode(mode)
    p.setOpacity(opacity)
    p.setPen(Qt.NoPen)
    p.setBrush(photo_brush(name, scale, offset))
    p.drawPath(path)
    p.restore()
