"""The rendered stage and artwork made in Blender (tools/blender/).

- The stage: the Skylands scene with the portal, as a backdrop for Day and Night, a
  mask of the visible platform (so the app can wash it in element colours), and where
  the platform sits in the picture (stage/stage.json).
- The art: element medallions and figure stand-ins (art/), all original.

The backdrop covers the whole window and is lined up so the portal lands in the
middle of the portal view, at a size that suits the view. Both the window background
and the portal view use transform() so they always agree.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

HERE = Path(__file__).resolve().parent
STAGE_DIR = HERE / "stage"
ART_DIR = HERE / "art"


# ---------------------------------------------------------------- the stage
@dataclass
class Xform:
    """Image pixels -> widget pixels: p * scale + offset."""
    scale: float
    ox: float
    oy: float

    def map(self, x: float, y: float) -> QPointF:
        return QPointF(x * self.scale + self.ox, y * self.scale + self.oy)

    def shifted(self, dx: float, dy: float) -> "Xform":
        return Xform(self.scale, self.ox + dx, self.oy + dy)


@lru_cache(maxsize=1)
def info() -> dict | None:
    try:
        return json.loads((STAGE_DIR / "stage.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _backdrop_file(dark: bool, portal: str = "main") -> Path:
    name = "stage" if portal == "main" else "stage-gear"
    return STAGE_DIR / f"{name}-{'night' if dark else 'day'}.jpg"


def available(dark: bool) -> bool:
    return info() is not None and _backdrop_file(dark).exists()


@lru_cache(maxsize=4)
def backdrop(dark: bool, portal: str = "main") -> QImage:
    """A portal's shot: each portal has its own, taken facing it, so its island stands level."""
    return QImage(str(_backdrop_file(dark, portal)))


PORTALS = ("main", "gear")   # the players' portal, and the small one for traps, items and vehicles


def part(portal: str = "main") -> dict | None:
    """One portal's place in the picture: platform centre, axes, bounds, mask and front rects."""
    i = info()
    if i is None:
        return None
    return i if portal == "main" else i.get("gear")


def has(portal: str) -> bool:
    return part(portal) is not None and _backdrop_file(False, portal).exists()


def _prefix(portal: str) -> str:
    return "" if portal == "main" else "gear-"


@lru_cache(maxsize=4)
def front_layer(dark: bool, portal: str = "main") -> QImage | None:
    """The front of a portal (wall, bricks, buttresses, points in front of the platform), drawn
    over the figures so they stand inside the ring. In stage pixels, at its front_rect."""
    pt = part(portal)
    if pt is None or "front_rect" not in pt:
        return None
    img = QImage(str(STAGE_DIR / f"{_prefix(portal)}portal-front-{'night' if dark else 'day'}.png"))
    return None if img.isNull() else img


def front_rect_px(portal: str = "main") -> QRect:
    return QRect(*part(portal)["front_rect"])


@lru_cache(maxsize=2)
def platform_mask(portal: str = "main") -> QImage | None:
    """A portal's visible platform as an alpha mask (in stage pixels, at its mask_rect)."""
    img = QImage(str(STAGE_DIR / f"{_prefix(portal)}platform-mask.png"))
    if img.isNull():
        return None
    img = img.convertToFormat(QImage.Format_Grayscale8)
    img.reinterpretAsFormat(QImage.Format_Alpha8)  # the grey level becomes the alpha
    return img


def mask_rect_px(portal: str = "main") -> QRect:
    return QRect(*part(portal)["mask_rect"])


def platform_rx_px(portal: str = "main") -> float:
    pt = part(portal)
    return pt["axis_x"][0] * pt["platform_radius"]


def focus(view: QRectF, portal: str = "main") -> tuple[float, float, float]:
    """The stage point to put at the middle of the portal view, and the scale, for a portal."""
    pt = part(portal) or part("main")
    want_r = max(60.0, min(view.width() * 0.2, view.height() * 0.27))   # main portal radius in the view
    if portal == "gear":
        want_r *= 1.05  # the small portal, shown about as large (it holds up to three figures)
    cx, cy = pt["platform_center"]
    return cx, cy, want_r / pt["axis_x"][0]


def transform(win_w: float, win_h: float, view: QRectF, portal: str = "main") -> Xform:
    """Where a portal's shot goes in a window, given the portal view's rectangle in it: the
    portal in the middle of the view at a comfortable size, never leaving a gap at the edges."""
    pt = part(portal) or info()
    iw, ih = pt.get("size", info()["size"])
    cx, cy, s = focus(view, portal)
    s = max(s, win_w / iw, win_h / ih)
    tx, ty = view.x() + view.width() / 2, view.y() + view.height() * 0.5
    ox = min(0.0, max(win_w - iw * s, tx - cx * s))
    oy = min(0.0, max(win_h - ih * s, ty - cy * s))
    return Xform(s, ox, oy)


def draw_backdrop(p: QPainter, dark: bool, xf: Xform, w: int, h: int, smooth: bool = True,
                  portal: str = "main") -> None:
    """Draw the visible part of a portal's shot (only that part is scaled, so a pan stays quick)."""
    img = backdrop(dark, portal)
    src = QRectF(-xf.ox / xf.scale, -xf.oy / xf.scale, w / xf.scale, h / xf.scale)
    dst = QRectF(0, 0, w, h)
    if xf.ox > 0:  # (sliding in during a pan: part of the window is still the other shot)
        src.setLeft(0)
        dst.setLeft(xf.ox)
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform, smooth)
    p.drawImage(dst, img, src)
    p.restore()


# ---------------------------------------------------------------- the art
_KINDS = {"skylander", "giant", "mini", "swapper", "trap", "trapmaster", "vehicle", "item", "trophy"}


def _kind(kind: str) -> str:
    k = (kind or "").replace(" ", "").lower()
    return k if k in _KINDS else "skylander"


@lru_cache(maxsize=256)
def figure_image(kind: str, element: str, night: bool = False) -> QImage | None:
    """A figure stand-in; `night` gives the moonlit version (falling back to the day one)."""
    name = f"figure-{_kind(kind)}-{(element or 'Other').lower()}.png"
    if night:
        img = QImage(str(ART_DIR / "night" / name))
        if not img.isNull():
            return img
    img = QImage(str(ART_DIR / name))
    return None if img.isNull() else img


@lru_cache(maxsize=16)
def element_image(element: str) -> QImage | None:
    img = QImage(str(ART_DIR / f"element-{(element or 'Other').lower()}.png"))
    return None if img.isNull() else img


@lru_cache(maxsize=128)
def content_box(kind: str, element: str) -> QRectF:
    """The opaque part of a figure image, as fractions of its size (so it can stand on a spot)."""
    img = figure_image(kind, element)
    if img is None:
        return QRectF(0, 0, 1, 1)
    a = img.convertToFormat(QImage.Format_ARGB32)
    w, h = a.width(), a.height()
    xs, ys = [], []
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            if a.pixelColor(x, y).alpha() > 40:
                xs.append(x)
                ys.append(y)
    if not xs:
        return QRectF(0, 0, 1, 1)
    return QRectF(min(xs) / w, min(ys) / h, (max(xs) - min(xs)) / w, (max(ys) - min(ys)) / h)


@lru_cache(maxsize=256)
def _grey(kind: str, element: str) -> QImage | None:
    """The stand-in in grey (for figures you don't have), keeping its shape."""
    img = figure_image(kind, element)
    if img is None:
        return None
    grey = img.convertToFormat(QImage.Format_Grayscale8).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    out = QImage(img.size(), QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    q = QPainter(out)
    q.drawImage(0, 0, grey)
    q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    q.drawImage(0, 0, img)
    q.end()
    return out


def draw_figure(p: QPainter, rect: QRectF, kind: str, element: str, dim: bool = False,
                night: bool = False) -> bool:
    """Draw a figure stand-in fitted into rect; False if there is no art for it."""
    img = figure_image(kind, element, night)
    if img is None:
        return False
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if dim:
        p.setOpacity(0.45)
        img = _grey(kind, element)
    side = min(rect.width(), rect.height())
    p.drawImage(QRectF(rect.center().x() - side / 2, rect.center().y() - side / 2, side, side), img)
    p.restore()
    return True


def fit(size: QSizeF, box: QRectF) -> QRectF:
    s = min(box.width() / size.width(), box.height() / size.height())
    return QRectF(box.center().x() - size.width() * s / 2, box.center().y() - size.height() * s / 2,
                  size.width() * s, size.height() * s)
