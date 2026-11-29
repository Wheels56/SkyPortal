"""The Portal of Power, for two players.

The artwork (portal_art.py) is the approved design after the user's sketch: a
ring wall of textured stone with ten darker buttresses and steel points around
a milky-white platform with a moulded swirl, on a floating rock. The platform
takes the element colour of the Skylander on it, or splits in half with a soft
blend when two are on it.

Player 1's Skylander stands in the middle; drag a second one on and the two
stand side by side. Dragging is the only way on and off: drop a figure onto the
portal to place it, drag it off and let go anywhere else to take it off.

Traps, items and vehicles have a smaller portal of their own on the next island
(up to three on it at once). The collection's two tabs pan the view across to it
and back.
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QDrag, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import glyphs as G
from . import portal_art as PA
from . import stage as ST
from . import textures as X
from . import theme as T

MIME_FIGURE = "application/x-skyportal-figure"  # payload: file path or "db:<id>:<variant>"
MIME_SLOT = "application/x-skyportal-slot"      # payload: slot index
PLAYERS = 2
GEAR_SLOTS = 3                                  # the small portal: traps, items and vehicles
GEAR_FIRST = PLAYERS                            # its spots follow the players' (slots 2-4)
PAN_SECONDS = 0.8
TILT = math.sin(math.radians(PA.ELEV))          # vertical squash of the platform (camera height)


def _rgb(c) -> QColor:
    return QColor(*c) if not isinstance(c, QColor) else c


def _lit(c: QColor) -> bool:
    return c.red() + c.green() + c.blue() > 30


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


def _alpha(c: QColor, a: float) -> QColor:
    c = QColor(c)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _shade(p: QPainter, path: QPainterPath, brush, mode=QPainter.CompositionMode_Multiply,
           opacity: float = 1.0) -> None:
    p.save()
    p.setCompositionMode(mode)
    p.setOpacity(opacity)
    p.setPen(Qt.NoPen)
    p.setBrush(brush)
    p.drawPath(path)
    p.restore()


class PortalView(QWidget):
    slotSelected = Signal(int)
    figureDropped = Signal(int, str)       # slot, MIME_FIGURE payload
    slotMoved = Signal(int, int)           # from, to
    removeRequested = Signal(int)          # a figure was dragged off the portal
    contextRequested = Signal(int, QPointF)
    geometryChanged = Signal()             # size or place changed (the stage backdrop follows)
    cameraChanged = Signal()               # the view is panning (the stage backdrop follows)
    focusChanged = Signal(str)             # "main" or "gear": which portal the view is on

    def __init__(self, parent=None, slots: int = PLAYERS) -> None:
        super().__init__(parent)
        self.n = PLAYERS + GEAR_SLOTS
        self.focus = "main"                # which portal the view is on
        self._pan_from: str | None = None  # panning from this portal to self.focus
        self._pan_start = 0.0
        self._gtint = [QColor(255, 255, 255), QColor(255, 255, 255)]  # the small portal's colours
        self._gtint_amt = 0.0
        self.slots: list = []
        self.selected = 0
        self.active = False
        self.connected = False
        self.leds = {"left": (0, 0, 0), "right": (0, 0, 0), "trap": (0, 0, 0)}
        self._light = {"left": QColor(60, 60, 70), "right": QColor(60, 60, 70)}
        self._tint = [QColor(255, 255, 255), QColor(255, 255, 255)]  # the platform's colours, easing
        self._tint_amt = 0.0
        self._flash: dict[int, float] = {}
        self._placed_at: dict[int, float] = {}
        self._last_writes: dict[int, int] = {}
        self._last_placed: dict[int, bool] = {}
        self._hover = -1
        self._dragging_in = False
        self._drop_target = -1
        self._press_slot = -1
        self._press_pos = QPointF()
        self._phase = 0.0
        self._born = time.monotonic()  # the one entrance: the portal's light comes up once on load
        self.setMinimumSize(380, 340)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    # ------------------------------------------------------------ state
    def set_state(self, slots, leds, active: bool, connected: bool) -> None:
        now = time.monotonic()
        for i, s in enumerate(slots[: self.n]):
            w = getattr(s, "writes", 0)
            if w > self._last_writes.get(i, 0):
                self._flash[i] = now
            self._last_writes[i] = w
            placed = bool(getattr(s, "path", None)) and bool(getattr(s, "placed", False))
            if placed and not self._last_placed.get(i, False):
                self._placed_at[i] = now
            self._last_placed[i] = placed
        self.slots = list(slots[: self.n])
        self.leds = dict(leds)
        self.active = active
        self.connected = connected
        self.update()

    def set_selected(self, i: int) -> None:
        self.selected = i
        self.update()

    def _target_light(self, key: str) -> QColor:
        c = _rgb(self.leds.get(key, (0, 0, 0)))
        if _lit(c):
            return c
        th = T.current
        return QColor(th.idle_light) if self.connected else QColor(th.off_light)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.033) % 1000
        for k in self._light:
            self._light[k] = _mix(self._light[k], self._target_light(k), 0.15)
        tl, tr_ = self._platform_targets()  # the platform fades to the figures' element colours
        if tl is None:
            self._tint_amt += (0.0 - self._tint_amt) * 0.12
        else:
            self._tint[0] = _mix(self._tint[0], tl, 0.14)
            self._tint[1] = _mix(self._tint[1], tr_, 0.14)
            self._tint_amt += (1.0 - self._tint_amt) * 0.12
        gl, gr = self._platform_targets("gear")
        if gl is None:
            self._gtint_amt += (0.0 - self._gtint_amt) * 0.12
        else:
            self._gtint[0] = _mix(self._gtint[0], gl, 0.14)
            self._gtint[1] = _mix(self._gtint[1], gr, 0.14)
            self._gtint_amt += (1.0 - self._gtint_amt) * 0.12
        if self._pan_from is not None:  # sliding across to the other portal
            if time.monotonic() - self._pan_start >= PAN_SECONDS:
                self._pan_from = None
            self.cameraChanged.emit()
        now = time.monotonic()
        self._flash = {k: v for k, v in self._flash.items() if now - v < 1.2}
        self._placed_at = {k: v for k, v in self._placed_at.items() if now - v < 0.9}
        if self.isVisible():
            self.update()

    # ------------------------------------------------------------ geometry
    PORTAL_SCALE = 0.75  # the portal against the stage: three quarters of the rock's own scale

    def _stage(self):
        """(scale, top of the floating rock): the rock and the figures' size follow this."""
        w, h = self.width(), self.height()
        S = max(110.0, min(w * 0.44, h * 0.62))
        return S, h * 0.07 + S * 0.74 + S * math.sin(math.radians(PA.ELEV)) * 0.45

    def _frame(self) -> "PA.Frame":
        """The portal artwork's placement: centred on the floating rock, with room above
        for the figures' names."""
        S, rock_top = self._stage()
        R = S * self.PORTAL_SCALE
        base = rock_top - R * math.sin(math.radians(PA.ELEV)) * 0.45
        return PA.Frame(self.width() / 2, base, R)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self.geometryChanged.emit()

    def moveEvent(self, ev) -> None:
        super().moveEvent(ev)
        self.geometryChanged.emit()

    # ------------------------------------------------------------ the two portals and the pan
    @property
    def panning(self) -> bool:
        return self._pan_from is not None

    def has_gear(self) -> bool:
        return self._stage_on() and ST.has("gear")

    def pan_to(self, portal: str) -> None:
        """Glide the view across to a portal ("main" or "gear")."""
        if portal not in ST.PORTALS or portal == self.focus or (portal == "gear" and not ST.has("gear")):
            return
        self._pan_from = self.focus
        self._pan_start = time.monotonic()
        self.focus = portal
        self.focusChanged.emit(portal)
        self.cameraChanged.emit()
        self.update()

    def _pan_e(self) -> float:
        t = min(1.0, (time.monotonic() - self._pan_start) / PAN_SECONDS)
        return t * t * (3 - 2 * t)  # ease in and out

    def _slide(self, portal: str, win_w: float) -> float | None:
        """How far a portal's shot is slid across the window (None: not on screen). Each portal
        has its own shot; a pan slides one out and the other in, like the camera turning."""
        if self._pan_from is None:
            return 0.0 if portal == self.focus else None
        e = self._pan_e()
        way = 1 if self.focus == "gear" else -1  # the small portal is to the left: the view swings left
        if portal == self._pan_from:
            return way * e * win_w
        if portal == self.focus:
            return -way * (1 - e) * win_w
        return None

    def _stage_on(self) -> bool:
        th = T.current
        return th.bg_style == "sky" and ST.available(th.dark)

    def _view(self):
        """(window width, window height, this view's rectangle in the window)."""
        root = self.window().centralWidget() if self.window() else None
        view = root.portal_rect() if root is not None and hasattr(root, "portal_rect") else None
        if view is None:  # not inside the main window: this widget is the whole window
            return self.width(), self.height(), QRectF(0, 0, self.width(), self.height())
        return root.width(), root.height(), view

    def backdrops(self, win_w: float, win_h: float, view: QRectF) -> list:
        """The shots to draw behind the window now, as (portal, transform in window pixels)."""
        out = []
        for portal in (self._pan_from, self.focus):
            if portal is None or (portal == "gear" and not ST.has("gear")):
                continue
            off = self._slide(portal, win_w)
            if off is not None:
                out.append((portal, ST.transform(win_w, win_h, view, portal).shifted(off, 0)))
        return out

    def _xf(self, portal: str | None = None, shown: bool = True):
        """A portal's shot in this widget's coordinates (default: the one the view is on), or None
        when the theme draws its own scenery, or (with `shown`) that shot isn't on screen."""
        if not self._stage_on():
            return None
        portal = portal or self.focus
        if portal == "gear" and not ST.has("gear"):
            return None
        win_w, win_h, view = self._view()
        off = self._slide(portal, win_w)
        if off is None:
            if shown:
                return None
            off = 0.0
        return ST.transform(win_w, win_h, view, portal).shifted(off - view.x(), -view.y())

    @staticmethod
    def portal_of(i: int) -> str:
        return "main" if i < PLAYERS else "gear"

    def _plat(self, portal: str = "main"):
        """(centre of a portal's platform, half-width, half-height) in this widget."""
        xf = self._xf(portal, shown=False)
        if xf is not None:
            pt = ST.part(portal) or ST.part("main")
            c = xf.map(*pt["platform_center"])
            return c, pt["axis_x"][0] * pt["platform_radius"] * xf.scale, \
                pt["axis_toward"][1] * pt["platform_radius"] * xf.scale
        f = self._frame()
        rx, ry = f.floor_radii()
        return f.floor_center(), rx, ry

    def _gear_on(self) -> list[int]:
        return [k for k in range(GEAR_FIRST, GEAR_FIRST + GEAR_SLOTS) if self._occupied(k)]

    def _tilt(self, portal: str = "main") -> float:
        _c, rx, ry = self._plat(portal)
        return ry / rx if rx else TILT

    def _geom(self):
        """(centre of the platform, R, platform half-height, wall height): kept for callers."""
        c, rx, ry = self._plat()
        return c, rx / PA.R_IN, ry, 0.0

    def _occupied(self, i: int) -> bool:
        return i < len(self.slots) and self.slots[i] is not None and self.slots[i].path is not None

    def _two_up(self) -> bool:
        """Two spots shown: Player 2 has a figure, or one is being dragged on beside Player 1."""
        return self._occupied(1) or (self._dragging_in and self._occupied(0))

    def _surface_point(self, i: int) -> QPointF:
        if self.portal_of(i) == "gear":  # one, two or three across the small portal
            c, rx, ry = self._plat("gear")
            on = self._gear_on() or [i]
            spread = {1: [0.0], 2: [-0.42, 0.42], 3: [-0.56, 0.0, 0.56]}[len(on)]
            k = on.index(i) if i in on else 0
            return QPointF(c.x() + rx * spread[k], c.y() + ry * 0.1)
        c, rx, ry = self._plat()
        if not self._two_up():
            return QPointF(c.x(), c.y() + ry * 0.1)
        return QPointF(c.x() + rx * (-0.42 if i == 0 else 0.42), c.y() + ry * 0.1)

    def token_radius(self, i: int = 0) -> float:
        if self._stage_on():
            return self._figure_side(i) * 0.33
        return self._stage()[0] * 0.14  # figures keep their size on the smaller portal

    def _figure_side(self, i: int = 0) -> float:
        """Size of a figure stand-in's picture standing on its platform."""
        if self.portal_of(i) == "gear":
            n = max(1, len(self._gear_on()))
            return self._plat("gear")[1] * {1: 0.85, 2: 0.7, 3: 0.56}[n]
        return self._plat()[1] * 0.78

    def _figure_rect(self, i: int, kind: str = "", element: str = "") -> QRectF:
        """Where a stand-in's picture goes so its base stands on the spot."""
        sp = self._surface_point(i)
        side = self._figure_side(i)
        cb = ST.content_box(kind, element)
        top = sp.y() + side * 0.05 - (cb.y() + cb.height()) * side
        return QRectF(sp.x() - side / 2, top, side, side)

    def slot_center(self, i: int) -> QPointF:
        sp = self._surface_point(i)
        if self._stage_on():
            s = self.slots[i] if i < len(self.slots) else None
            info = s.info if s is not None and getattr(s, "info", None) else None
            r = self._figure_rect(i, info.kind if info else "", info.element if info else "")
            cb = ST.content_box(info.kind if info else "", info.element if info else "")
            return QPointF(r.center().x(), r.y() + (cb.y() + cb.height() / 2) * r.height())
        return QPointF(sp.x(), sp.y() - self.token_radius() * 1.02)

    def _visible(self, i: int) -> bool:
        if self._stage_on() and self._xf(self.portal_of(i)) is None:
            return False  # that portal's shot isn't on screen
        if self.portal_of(i) == "gear":
            return self.has_gear() and self._occupied(i)
        return i == 0 or self._two_up()

    def slot_at(self, pos: QPointF) -> int:
        for i in range(self.n):
            if not self._visible(i):
                continue
            d = self.slot_center(i) - pos
            if math.hypot(d.x(), d.y()) <= self.token_radius(i) * 1.15:
                return i
        return -1

    def _portal_rect(self, portal: str) -> QRectF | None:
        xf = self._xf(portal)
        pt = ST.part(portal) if xf is not None else None
        if pt is None:
            return None
        x0, y0, x1, y1 = pt["portal_bounds"]
        tr = self.token_radius(0 if portal == "main" else GEAR_FIRST)
        return QRectF(xf.map(x0, y0), xf.map(x1, y1)).adjusted(-tr, -tr * 3, tr, tr)

    def portal_at(self, pos: QPointF) -> str | None:
        """Which portal is under a point (None: neither)."""
        for portal in ("main", "gear"):
            r = self._portal_rect(portal)
            if r is not None and r.contains(pos):
                return portal
        return None

    def _over_portal(self, pos: QPointF) -> bool:
        xf = self._xf()
        if xf is not None:
            return self.portal_at(pos) is not None
        f = self._frame()
        if abs(pos.x() - f.cx) > max(f.R * 1.1, self.token_radius() * 3):
            return False
        return f.top_y() - self.token_radius() * 2 <= pos.y() <= f.base + f.ry * 1.1

    # ------------------------------------------------------------ painting
    def _platform_targets(self, portal: str = "main"):
        """The element colours a platform should show: (left, right) or (None, None). The small
        portal takes its outermost figures' colours."""
        if portal == "gear":
            on = self._gear_on()
            cols = [G.element_color(self.slots[i].info.element or "Other") for i in on if self.slots[i].info]
            if not cols:
                return None, None
            return cols[0], cols[-1]
        cols = [G.element_color(self.slots[i].info.element or "Other")
                if self._occupied(i) and self.slots[i].info else None for i in range(PLAYERS)]
        a, b = cols[0], cols[1] if len(cols) > 1 else None
        if a is None and b is None:
            return None, None
        if a is None or b is None:
            one = a or b
            return one, one
        return a, b

    def paintEvent(self, _ev) -> None:
        th = T.current
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        f = self._frame()
        on = self.connected
        pulse = 0.9 + 0.1 * math.sin(self._phase * 2 * math.pi * 0.3) if self.active else (0.8 if on else 0.6)
        t = min(1.0, (time.monotonic() - self._born) / 1.2)
        pulse *= 0.3 + 0.7 * (1 - (1 - t) ** 3)  # the one entrance: the platform lights up once on load
        tex = th.textures
        sky = th.sky or {}
        night = th.night_tint if th.dark else None

        amt = self._tint_amt
        white = QColor(255, 255, 255)
        left = _mix(white, self._tint[0], amt) if amt > 0.01 else None
        right = _mix(white, self._tint[1], amt) if amt > 0.01 else None
        xf = self._xf()
        if self._stage_on():  # the portals are in the rendered stage: wash their platforms in the colours
            gx = self._xf("gear")
            g_amt = self._gtint_amt
            if gx is not None and g_amt > 0.01:
                self._paint_platform_tint(p, gx, _mix(white, self._gtint[0], g_amt),
                                          _mix(white, self._gtint[1], g_amt), pulse * g_amt, "gear")
            mx = self._xf("main")
            if mx is not None and left is not None:
                self._paint_platform_tint(p, mx, left, right, pulse * amt)
        else:
            from . import scenery

            # the floating rock the portal stands on
            S, rock_top = self._stage()
            scenery.draw_rock_island(p, f.cx, rock_top, S * 2.15, 0.3, tex, seed=7, night_tint=night,
                                     key_dx=sky.get("light_dx", -0.5))
            # the portal, its platform washed in the figures' element colours
            PA.draw(p, f, left, right, glow=pulse * amt, texture=tex.get("stone", "rock_dark"), night=night)

        now = time.monotonic()
        order = sorted((i for i in range(self.n) if self._visible(i)), key=lambda i: self._surface_point(i).x())
        if self._stage_on() and ST.front_layer(th.dark) is not None:
            # figures stand inside their ring: each portal's front goes over its own figures
            for portal in ("gear", "main"):
                front = ST.front_layer(th.dark, portal)
                xf = self._xf(portal)
                if front is None or xf is None:
                    continue
                for i in order:
                    if self.portal_of(i) == portal:
                        self._paint_spot(p, i, now, pulse, part="figure")
                fr = ST.front_rect_px(portal)
                p.drawImage(QRectF(xf.map(fr.x(), fr.y()), xf.map(fr.x() + fr.width(), fr.y() + fr.height())),
                            front)
            for i in order:
                self._paint_spot(p, i, now, pulse, part="labels")
        else:
            for i in order:
                self._paint_spot(p, i, now, pulse)
        p.end()

    def _paint_platform_tint(self, p: QPainter, xf, left: QColor, right: QColor, glow: float,
                             portal: str = "main") -> None:
        """The element colours soaking into a rendered platform: one colour, or split in half
        with a soft seam; then a little light from inside it. Both through the platform mask."""
        mask = ST.platform_mask(portal)
        if mask is None:
            return
        i = ST.part(portal)
        mr = ST.mask_rect_px(portal)
        cx, cy = i["platform_center"][0] - mr.x(), i["platform_center"][1] - mr.y()
        rx = i["axis_x"][0] * i["platform_radius"]
        ry = i["axis_toward"][1] * i["platform_radius"]
        target = QRectF(xf.map(mr.x(), mr.y()), xf.map(mr.x() + mr.width(), mr.y() + mr.height()))

        def layer(fill) -> "QImage":
            from PySide6.QtGui import QImage
            img = QImage(mr.width(), mr.height(), QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing)
            fill(q)
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            q.drawImage(0, 0, mask)
            q.end()
            return img

        def wash(q: QPainter) -> None:
            g = QLinearGradient(cx - rx, 0, cx + rx, 0)
            tl, tr_ = QColor(left).lighter(115), QColor(right).lighter(115)
            g.setColorAt(0.0, tl)
            g.setColorAt(0.42, tl)
            g.setColorAt(0.58, tr_)  # the soft seam between the two players
            g.setColorAt(1.0, tr_)
            q.fillRect(0, 0, mr.width(), mr.height(), g)

        def light(q: QPainter) -> None:
            q.translate(cx, cy)
            q.scale(1.0, ry / rx)
            for col, dx in ((left, -0.45), (right, 0.45)):
                g = QRadialGradient(QPointF(dx * rx, 0), rx * 0.9)
                c = QColor(col)
                c.setAlpha(int(120 * glow))
                g.setColorAt(0.0, c)
                c.setAlpha(0)
                g.setColorAt(1.0, c)
                q.setPen(Qt.NoPen)
                q.setBrush(g)
                q.drawEllipse(QPointF(dx * rx, 0), rx * 0.9, rx * 0.9)

        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        p.setOpacity(0.6 + 0.25 * glow)
        p.drawImage(target, layer(wash))
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        p.setOpacity(1.0)
        p.drawImage(target, layer(light))
        p.restore()

    def _paint_spot(self, p: QPainter, i: int, now: float, pulse: float, part: str = "all") -> None:
        """One player's spot: `part` is "figure" (the figure and its light), "labels" (its name
        and the save flash, drawn over the portal's front) or "all"."""
        th = T.current
        s = self.slots[i] if i < len(self.slots) else None
        sp = self._surface_point(i)
        sc = self.slot_center(i)
        tr = self.token_radius(i)
        tilt = self._tilt(self.portal_of(i))
        hover = i == self._hover or i == self._drop_target
        label_font = T.display_font(max(11.0, tr * 0.24))
        small_font = T.body_font(max(8.5, tr * 0.14))
        player = f"Player {i + 1}" if i < PLAYERS else ""
        if s is None or s.path is None:  # an empty spot: nothing drawn, the platform speaks for itself
            return
        info = s.info
        el = info.element if info and info.element else "Other"
        ec = G.element_color(el)
        kind = info.kind if info else ""
        stand = self._stage_on() and not G.user_emblems() and ST.figure_image(kind, el) is not None
        fr = self._figure_rect(i, kind, el) if stand else None
        name_top = fr.y() + ST.content_box(kind, el).y() * fr.height() if stand else sc.y() - tr
        if part in ("all", "figure"):
            # contact shadow and the element's light on the pad
            p.save()
            p.translate(sp)
            p.scale(1.0, tilt * 1.3)
            g = QRadialGradient(QPointF(0, 0), tr * 1.5)
            g.setColorAt(0.0, _alpha(ec, 0.45 * pulse))
            g.setColorAt(1.0, _alpha(ec, 0.0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(0, 0), tr * 1.5, tr * 1.5)
            sh = QRadialGradient(QPointF(0, 0), tr * 0.9)
            sh.setColorAt(0.0, QColor(0, 0, 0, 170))
            sh.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setBrush(sh)
            p.drawEllipse(QPointF(0, 0), tr * 0.9, tr * 0.9)
            p.restore()
            if stand:  # a stand-in standing on the platform, lit for the time of day
                if i == self.selected:
                    p.save()
                    p.translate(sp)
                    p.scale(1.0, tilt)
                    p.setPen(QPen(_alpha(QColor(255, 255, 255), 0.6), 1.6))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(QPointF(0, 0), fr.width() * 0.4, fr.width() * 0.4)
                    p.restore()
                ST.draw_figure(p, fr, kind, el, night=th.dark)
            else:
                if i == self.selected:
                    p.setPen(QPen(_alpha(QColor(255, 255, 255), 0.55), 1.4))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(sc, tr + 6, tr + 6)
                G.draw_token(p, sc, tr, el, dim=False, kind=kind)
            if i in self._placed_at:  # a brief swell of light as the figure lands
                t = (now - self._placed_at[i]) / 0.9
                fl = QRadialGradient(sc, tr * (1.3 + t))
                fl.setColorAt(0.0, _alpha(ec.lighter(150), 0.45 * (1 - t)))
                fl.setColorAt(1.0, _alpha(ec, 0.0))
                p.save()
                p.setCompositionMode(QPainter.CompositionMode_Screen)
                p.setPen(Qt.NoPen)
                p.setBrush(fl)
                p.drawEllipse(sc, tr * (1.3 + t), tr * (1.3 + t))
                p.restore()
        if part not in ("all", "labels"):
            return
        if i in self._flash:  # the game just saved to this figure
            t = (now - self._flash[i]) / 1.2
            p.setPen(QPen(_alpha(QColor(th.accent), 1 - t), 2))
            p.setBrush(Qt.NoBrush)
            rr = tr * (1.08 + 0.45 * t)
            p.drawEllipse(sc, rr, rr)
        # the figure's name above it, the player below the pad spot
        name = info.name if info else "?"
        if i >= PLAYERS:  # on the small portal: the short name (no edition in brackets), a smaller label
            name = name.split(" (")[0]
            label_font = T.display_font(max(10.0, tr * 0.3))
        fm = QFontMetrics(label_font)
        room = tr * (5.2 if i >= PLAYERS else 3.4)
        name = fm.elidedText(name, Qt.ElideRight, int(room))
        lr = QRectF(sc.x() - room / 2 - 4, name_top - fm.height() - 8, room + 8, fm.height())
        p.setFont(label_font)
        p.setPen(QColor(0, 0, 0, 140))
        p.drawText(lr.translated(0, 1.5), Qt.AlignCenter, name)
        p.setPen(QColor(255, 255, 255))
        p.drawText(lr, Qt.AlignCenter, name)
        if self._two_up() and player:
            p.setFont(small_font)
            fm2 = QFontMetrics(small_font)
            pr = QRectF(sp.x() - tr * 2, sp.y() + tr * 0.38, tr * 4, fm2.height())
            p.setPen(_alpha(QColor(255, 255, 255), 0.8))
            p.drawText(pr, Qt.AlignCenter, player)

    # ------------------------------------------------------------ mouse
    def mouseMoveEvent(self, ev) -> None:
        pos = ev.position()
        if self._press_slot >= 0 and (ev.buttons() & Qt.LeftButton):
            d = pos - self._press_pos
            src = self._press_slot
            s = self.slots[src] if src < len(self.slots) else None
            if math.hypot(d.x(), d.y()) > 8 and s is not None and s.path is not None:
                drag = QDrag(self)
                md = QMimeData()
                md.setData(MIME_SLOT, str(src).encode())
                drag.setMimeData(md)
                el = s.info.element if s.info else "Other"
                drag.setPixmap(G.token_pixmap(el, int(self.token_radius(src) * 2), s.info.kind if s.info else ""))
                drag.setHotSpot(drag.pixmap().rect().center())
                self._press_slot = -1
                result = drag.exec(Qt.MoveAction)
                if result == Qt.IgnoreAction:  # let go off the portal: take it off
                    self.removeRequested.emit(src)
                return
        h = self.slot_at(pos)
        if h != self._hover:
            self._hover = h
            occupied = h >= 0 and self._occupied(h)
            self.setCursor(Qt.OpenHandCursor if occupied else Qt.ArrowCursor)
            if occupied:
                s = self.slots[h]
                self.setToolTip(f"{s.info.name} (Player {h + 1})\nDrag off the portal to take it off")
            else:
                self.setToolTip("Drag a Skylander from your collection onto the portal" if h >= 0 else "")
            self.update()

    def leaveEvent(self, _ev) -> None:
        self._hover = -1
        self.update()

    def mousePressEvent(self, ev) -> None:
        i = self.slot_at(ev.position())
        if i < 0:
            return
        if ev.button() == Qt.LeftButton:
            self._press_slot = i
            self._press_pos = ev.position()
            self.set_selected(i)
            self.slotSelected.emit(i)
        elif ev.button() == Qt.RightButton and self._occupied(i):
            self.set_selected(i)
            self.slotSelected.emit(i)
            self.contextRequested.emit(i, ev.globalPosition())

    def mouseReleaseEvent(self, _ev) -> None:
        self._press_slot = -1

    # ------------------------------------------------------------ drops
    def gear_slot(self) -> int:
        """Where a trap, item or vehicle goes: the first free spot on the small portal, else the last."""
        for k in range(GEAR_FIRST, GEAR_FIRST + GEAR_SLOTS):
            if not self._occupied(k):
                return k
        return GEAR_FIRST + GEAR_SLOTS - 1

    def _drop_slot(self, pos: QPointF, src: int = -1) -> int:
        """Where a drop lands: Player 1 first; beside Player 1 is Player 2. Over the small portal
        (or anywhere while the view is on it): a spot on the small portal. The main window then
        sends each kind of figure to its own portal."""
        if src >= GEAR_FIRST:
            return src  # (the small portal's figures keep their order)
        if src < 0 and (self.portal_at(pos) == "gear" or (self.focus == "gear" and self.portal_at(pos) != "main")):
            return self.gear_slot()
        if src >= 0:  # moving a figure already on the portal: swap sides when dropped across
            c = self._geom()[0]
            if src == 0 and pos.x() > c.x() + self.token_radius() * 0.5:
                return 1
            if src == 1 and pos.x() < c.x() - self.token_radius() * 0.5:
                return 0
            return src
        if not self._occupied(0):
            return 0
        if self.slot_at(pos) == 0:
            return 0  # dropped right on Player 1: replace
        return 1

    def dragEnterEvent(self, ev) -> None:
        md = ev.mimeData()
        if md.hasFormat(MIME_FIGURE) or md.hasFormat(MIME_SLOT) or md.hasUrls():
            self._dragging_in = not md.hasFormat(MIME_SLOT)
            ev.acceptProposedAction()

    def dragMoveEvent(self, ev) -> None:
        md = ev.mimeData()
        pos = ev.position()
        if md.hasFormat(MIME_SLOT):
            if self._over_portal(pos):
                self._drop_target = self._drop_slot(pos, int(bytes(md.data(MIME_SLOT)).decode()))
                ev.acceptProposedAction()
            else:  # off the portal: letting go here takes the figure off
                self._drop_target = -1
                ev.ignore()
        else:
            self._drop_target = self._drop_slot(pos)
            ev.acceptProposedAction()
        self.update()

    def dragLeaveEvent(self, _ev) -> None:
        self._drop_target = -1
        self._dragging_in = False
        self.update()

    def dropEvent(self, ev) -> None:
        md = ev.mimeData()
        pos = ev.position()
        self._dragging_in = False
        self._drop_target = -1
        self.update()
        if md.hasFormat(MIME_SLOT):
            src = int(bytes(md.data(MIME_SLOT)).decode())
            if not self._over_portal(pos):
                ev.ignore()
                return
            dst = self._drop_slot(pos, src)
            if dst != src:
                self.slotMoved.emit(src, dst)
            ev.acceptProposedAction()
            return
        slot = self._drop_slot(pos)
        if md.hasFormat(MIME_FIGURE):
            self.figureDropped.emit(slot, bytes(md.data(MIME_FIGURE)).decode())
        elif md.hasUrls():
            for url in md.urls():
                if url.isLocalFile():
                    self.figureDropped.emit(slot, url.toLocalFile())
                    break
        ev.acceptProposedAction()
