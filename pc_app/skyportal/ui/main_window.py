"""SkyPortal main window."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import random

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QAction, QActionGroup, QColor, QFontMetricsF, QKeySequence, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient, QShortcut)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QLineEdit, QRadioButton, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QToolButton,
                               QVBoxLayout, QWidget)

from .. import __version__
from .. import figures as F
from ..controller import DEMO_PORT, FIND_AUTO, FIND_IP, Controller, valid_ip
from . import glyphs as G
from . import theme as T
from .collection import CollectionPanel, Entry
from .figure_card import FigureCard
from .portal_view import GEAR_FIRST, GEAR_SLOTS, PLAYERS, PortalView


class _Logo(QWidget):
    def __init__(self, size: int = 34) -> None:
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        G.draw_app_logo(p, QRectF(0, 0, self.width(), self.height()))
        p.end()


class _SkyBackground(QWidget):
    """The window ground: near-neutral ink with a faint lift where the portal stands."""

    def __init__(self) -> None:
        super().__init__()
        self._cache: QPixmap | None = None

    def resizeEvent(self, ev) -> None:
        self._cache = None
        super().resizeEvent(ev)

    def invalidate(self) -> None:
        self._cache = None
        self.update()

    portal = None  # the portal view, so the rendered stage can line up with it

    def portal_rect(self):
        """The portal view's rectangle in this widget, or None before it is laid out."""
        pv = self.portal
        if pv is None or pv.width() < 10:
            return None
        from PySide6.QtCore import QPoint, QRectF
        o = pv.mapTo(self, QPoint(0, 0))
        return QRectF(o.x(), o.y(), pv.width(), pv.height())

    def _render(self) -> QPixmap:
        th = T.current
        w, h = max(1, self.width()), max(1, self.height())
        pm = QPixmap(w, h)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(0, 0, w, h, QColor(th.ground))
        lift = QRadialGradient(QPointF(w * 0.33, h * 0.48), max(w, h) * 0.55)
        c2 = QColor(th.ground2)
        lift.setColorAt(0.0, c2)
        c2.setAlpha(0)
        lift.setColorAt(1.0, c2)
        if th.bg_style == "sky":  # Skylands: sky, clouds and floating islands
            from . import stage
            view = self.portal_rect()
            if stage.available(th.dark) and view is not None:  # the scene rendered in Blender
                for portal, xf in self.portal.backdrops(w, h, view):  # (two while the view pans)
                    stage.draw_backdrop(p, th.dark, xf, w, h, smooth=not self.portal.panning, portal=portal)
            else:
                from . import scenery
                scenery.draw_sky(p, w, h, th.sky, dict(th.textures, night_tint=th.night_tint), th.dark)
        if th.bg_style in ("lift", "spotlight", "card"):
            p.fillRect(0, 0, w, h, lift)
        if th.bg_style == "card":  # printed card: a fine dot grid
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(31, 69, 196, 26))
            for y in range(12, h, 18):
                for x in range(12 + (9 if (y // 18) % 2 else 0), w, 18):
                    p.drawEllipse(QPointF(x, y), 1.3, 1.3)
        elif th.bg_style == "paper":  # paper: soft mottling and fibres
            rnd = random.Random(11)
            p.setPen(Qt.NoPen)
            for _ in range(140):
                x, y, r = rnd.random() * w, rnd.random() * h, 30 + rnd.random() * 120
                g = QRadialGradient(QPointF(x, y), r)
                g.setColorAt(0.0, QColor(150, 120, 70, 10))
                g.setColorAt(1.0, QColor(150, 120, 70, 0))
                p.setBrush(g)
                p.drawEllipse(QPointF(x, y), r, r)
            p.setPen(QPen(QColor(120, 95, 60, 18), 1))
            for _ in range(500):
                x, y = rnd.random() * w, rnd.random() * h
                a = rnd.random() * math.pi
                ln = 3 + rnd.random() * 7
                p.drawLine(QPointF(x, y), QPointF(x + math.cos(a) * ln, y + math.sin(a) * ln))
        elif th.bg_style == "halftone":  # comic: halftone dots fading in from two corners
            p.setPen(Qt.NoPen)
            step = 14
            for y in range(0, h, step):
                for x in range(0, w, step):
                    ox = x + (step / 2 if (y // step) % 2 else 0)
                    d1 = math.hypot(ox / w, y / h)
                    d2 = math.hypot(1 - ox / w, 1 - y / h)
                    k = max(0.0, 0.55 - min(d1, d2)) / 0.55
                    if k > 0.05:
                        p.setBrush(QColor(255, 196, 0, 150))
                        p.drawEllipse(QPointF(ox, y), 5.2 * k, 5.2 * k)
        p.end()
        return pm

    def paintEvent(self, _ev) -> None:
        if self._cache is None or self._cache.size() != self.size():
            self._cache = self._render()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        p.end()


class _DayNightButton(QToolButton):
    """Switches between the day and night looks. Shows what you'll switch to."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("daynight")
        self.setFixedSize(40, 40)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        col = QColor(T.current.header_text)
        p.setPen(Qt.NoPen)
        if T.current.dark:  # offer the day: a sun
            p.setBrush(col)
            p.drawEllipse(c, 4.6, 4.6)
            p.setPen(QPen(col, 1.8, Qt.SolidLine, Qt.RoundCap))
            for k in range(8):
                a = k * math.pi / 4
                p.drawLine(QPointF(c.x() + math.cos(a) * 7.4, c.y() + math.sin(a) * 7.4),
                           QPointF(c.x() + math.cos(a) * 10, c.y() + math.sin(a) * 10))
        else:  # offer the night: a crescent moon
            moon = QPainterPath()
            moon.addEllipse(c, 8.5, 8.5)
            bite = QPainterPath()
            bite.addEllipse(QPointF(c.x() + 4.5, c.y() - 3.2), 7.2, 7.2)
            p.setBrush(col)
            p.drawPath(moon.subtracted(bite))
        p.end()


class _ConnectionButton(QToolButton):
    """One place for the link: a status light, what's connected, and a menu to
    choose how to connect."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("connection")
        self.setPopupMode(QToolButton.InstantPopup)
        self.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.setCursor(Qt.PointingHandCursor)
        self._color = QColor(T.MUTED)
        self._title = ""
        self._detail = ""
        self.setMinimumWidth(300)
        self.setFixedHeight(44)

    def set_status(self, title: str, detail: str, state: str) -> None:
        self._title, self._detail = title, detail
        self._color = QColor(T.STATE_COLORS.get(state, T.MUTED))
        self.setToolTip(f"{title}\n{detail}" if detail else title)
        self.update()

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)  # background from the stylesheet
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(20, self.height() / 2)
        glow = QRadialGradient(c, 11)
        g = QColor(self._color)
        g.setAlpha(120)
        glow.setColorAt(0, g)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, 11, 11)
        p.setBrush(self._color)
        p.drawEllipse(c, 5, 5)
        x, w = 38, self.width() - 38 - 28
        p.setFont(T.body_font(10.5, bold=True))
        p.setPen(QColor(T.TEXT))
        fm = p.fontMetrics()
        top = 5 if self._detail else (self.height() - fm.height()) // 2
        p.drawText(QRectF(x, top, w, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(self._title, Qt.ElideRight, w))
        if self._detail:
            p.setFont(T.body_font(9))
            p.setPen(QColor(T.MUTED))
            fm2 = p.fontMetrics()
            p.drawText(QRectF(x, top + fm.height() - 1, w, fm2.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       fm2.elidedText(self._detail, Qt.ElideRight, w))
        # chevron
        p.setPen(QPen(QColor(T.MUTED), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        cx, cy = self.width() - 16, self.height() / 2
        p.drawPolyline([QPointF(cx - 5, cy - 2.5), QPointF(cx, cy + 2.5), QPointF(cx + 5, cy - 2.5)])
        p.end()


class _TargetBox(QComboBox):
    """Connection target list that refreshes itself when opened (new COM ports etc.)."""

    def __init__(self, controller: Controller) -> None:
        super().__init__()
        self.c = controller
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(22)
        self.refresh()

    def refresh(self, select: str | None = None) -> None:
        current = select or self.currentText() or self.c.saved_target()
        self.blockSignals(True)
        self.clear()
        for label, kind in self.c.targets():
            self.addItem(label, kind)
        i = self.findText(current)
        self.setCurrentIndex(i if i >= 0 else 0)
        self.blockSignals(False)

    def showPopup(self) -> None:
        self.refresh()
        super().showPopup()


class WiiConnectionDialog(QDialog):
    """How SkyPortal finds the Wii: automatically (default) or at a fixed IP."""

    def __init__(self, parent, mode: str, ip: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Wii connection")
        self.setMinimumWidth(430)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(10)
        title = QLabel("How should SkyPortal find your Wii?")
        title.setObjectName("sectionTitle")
        v.addWidget(title)
        self.auto = QRadioButton("Find it automatically (recommended)")
        auto_hint = QLabel("Searches your network. Works with most home routers, even if the Wii's address changes.")
        auto_hint.setObjectName("subtitle")
        auto_hint.setWordWrap(True)
        self.by_ip = QRadioButton("Connect to this IP address:")
        self.ip = QLineEdit(ip)
        self.ip.setPlaceholderText("e.g. 192.168.1.42")
        ip_hint = QLabel("Use this if automatic search doesn't find the Wii (some routers block it). "
                         "The Wii's address appears in Activity as \"Wii: net: Wii IP address …\", "
                         "or in your router's device list.")
        ip_hint.setObjectName("subtitle")
        ip_hint.setWordWrap(True)
        group = QButtonGroup(self)
        group.addButton(self.auto)
        group.addButton(self.by_ip)
        (self.by_ip if mode == FIND_IP else self.auto).setChecked(True)
        for w in (self.auto, auto_hint, self.by_ip, self.ip, ip_hint):
            v.addWidget(w)
        self.ip.setEnabled(self.by_ip.isChecked())
        self.by_ip.toggled.connect(self.ip.setEnabled)
        self.ip.textEdited.connect(lambda _t: self.by_ip.setChecked(True))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        v.addWidget(buttons)

    def _accept(self) -> None:
        if self.by_ip.isChecked() and not valid_ip(self.ip.text()):
            QMessageBox.warning(self, "Wii connection", f"'{self.ip.text().strip()}' is not an IP address "
                                "like 192.168.1.42.")
            return
        self.accept()

    def result_values(self) -> tuple[str, str]:
        return (FIND_IP if self.by_ip.isChecked() else FIND_AUTO), self.ip.text().strip()


class MainWindow(QMainWindow):
    def __init__(self, controller: Controller | None = None) -> None:
        super().__init__()
        self.c = controller or Controller()
        self.selected = 0
        self._icons_from: Path | None = None
        T.apply(self.c.settings.data.get("theme", T.DEFAULT))
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(T.stylesheet())
        self._apply_element_icons(log=False)
        self.setWindowTitle("SkyPortal — Portal of Power for Wii")
        self.setWindowIcon(G.app_icon())
        self.resize(1280, 840)
        self.setMinimumSize(1060, 700)
        self.c.keep_players(PLAYERS, GEAR_SLOTS)  # two players and the small portal; drag on and off
        self._build()
        self.c.add_listener(self._on_controller)
        self._refresh_all()
        self._pump = QTimer(self)
        self._pump.timeout.connect(self.c.pump)
        self._pump.start(30)
        if self.c.settings.data.get("port") and self.c.settings.data.get("port") != DEMO_PORT:
            QTimer.singleShot(300, lambda: self.c.connect(self.targets.currentText()))

    # ------------------------------------------------------------ layout
    def _build(self) -> None:
        root = _SkyBackground()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        top = QFrame()
        top.setObjectName("topbar")
        th = QHBoxLayout(top)
        th.setContentsMargins(24, 10, 16, 10)
        th.setSpacing(12)
        th.addWidget(_Logo(52))  # fills the bar's height beside the wordmark
        titles = QVBoxLayout()
        titles.setSpacing(0)
        mark = QLabel("SkyPortal")
        mark.setObjectName("wordmark")
        titles.addWidget(mark)
        st = QLabel("Portal of Power for the Wii")
        st.setObjectName("tagline")
        titles.addWidget(st)
        th.addLayout(titles)
        th.addStretch(1)
        self.targets = _TargetBox(self.c)  # the choice of connection; shown through the menu
        self.targets.hide()
        self.conn = _ConnectionButton()
        self.conn_menu = QMenu(self)
        self.conn_menu.aboutToShow.connect(self._fill_connection_menu)
        self.conn.setMenu(self.conn_menu)
        th.addWidget(self.conn)
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setObjectName("primary")
        self.connect_btn.setMinimumWidth(116)
        self.connect_btn.clicked.connect(self._toggle_connect)
        th.addWidget(self.connect_btn)
        self.daynight = _DayNightButton()
        self.daynight.clicked.connect(self.toggle_day_night)
        th.addWidget(self.daynight)
        menu_btn = self.gear_btn = QToolButton()
        menu_btn.setObjectName("gear")
        menu_btn.setIcon(G.ui_icon("gear", 22, T.current.header_text))
        menu_btn.setIconSize(QSize(22, 22))
        menu_btn.setToolTip("Settings")
        menu_btn.setPopupMode(QToolButton.InstantPopup)
        menu_btn.setMenu(self._build_menu())
        th.addWidget(menu_btn)
        outer.addWidget(top)

        body = QHBoxLayout()
        body.setContentsMargins(24, 16, 24, 8)
        body.setSpacing(24)

        # stage: the portal, with no frame around it, and the selected figure below
        stage = QVBoxLayout()
        stage.setSpacing(6)
        self.portal_hint = QLabel("")  # kept so status updates still have somewhere to go; not shown
        self.portal_hint.setObjectName("stageHint")
        self.portal = PortalView(slots=PLAYERS)
        root.portal = self.portal
        self.portal.geometryChanged.connect(root.invalidate)  # keep the stage lined up with it
        self.portal.cameraChanged.connect(root.invalidate)    # and following it as it pans
        self.portal.slotSelected.connect(self._select)
        self.portal.figureDropped.connect(self._drop)
        self.portal.slotMoved.connect(self._move)
        self.portal.removeRequested.connect(self.c.take_off)
        self.portal.contextRequested.connect(self._slot_menu)
        stage.addWidget(self.portal, 1)
        self.card = FigureCard()
        self.card.revealRequested.connect(self._reveal)
        stage.addWidget(self.card, 0)
        body.addLayout(stage, 1)

        self.collection = CollectionPanel()
        self.collection.setFixedWidth(430)
        self.collection.folderRequested.connect(self._choose_folder)
        self.collection.refreshRequested.connect(self.c.refresh_library)
        # the collection's two halves follow the two portals, both ways
        self.collection.groupChanged.connect(lambda g: self.portal.pan_to("gear" if g == "gear" else "main"))
        self.portal.focusChanged.connect(
            lambda f: self.collection.set_group("gear" if f == "gear" else "characters", announce=False))
        body.addWidget(self.collection, 0)
        outer.addLayout(body, 1)

        # activity strip + log
        act = QFrame()
        act.setObjectName("activity")
        av = QVBoxLayout(act)
        av.setContentsMargins(24, 6, 24, 8)
        av.setSpacing(6)
        row = QHBoxLayout()
        self.log_toggle = QToolButton()
        self.log_toggle.setObjectName("activityToggle")
        self.log_toggle.setText("Show activity")
        self.log_toggle.setCheckable(True)
        self.log_toggle.toggled.connect(self._toggle_log)
        row.addWidget(self.log_toggle)
        self.last_log = QLabel("")
        self.last_log.setObjectName("subtitle")
        row.addWidget(self.last_log, 1)
        av.addLayout(row)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1500)
        self.log.setFixedHeight(170)
        self.log.hide()
        av.addWidget(self.log)
        outer.addWidget(act)
        self.setCentralWidget(root)

        for i in range(PLAYERS):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self._select(i))
        QShortcut(QKeySequence(Qt.Key_F11), self, activated=self.toggle_full_screen)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=lambda: self.set_full_screen(False))

    def _build_menu(self) -> QMenu:
        m = QMenu(self)
        m.addAction("Wii connection settings…", self._wii_connection_dialog)
        looks = m.addMenu("Appearance")
        self._theme_group = QActionGroup(self)
        self._theme_actions = {}
        for key, th in T.THEMES.items():
            a = looks.addAction(th.name)
            a.setCheckable(True)
            a.setToolTip(th.blurb)
            a.setChecked(key == T.current.key)
            self._theme_group.addAction(a)
            a.triggered.connect(lambda _=False, key=key: self.set_theme(key))
            self._theme_actions[key] = a
        looks.setToolTipsVisible(True)
        self.act_log_cmds = QAction("Log game commands (debug)", self, checkable=True)
        self.act_log_cmds.setChecked(bool(self.c.settings.data.get("log_cmds")))
        self.act_log_cmds.toggled.connect(
            lambda on: self.c.apply_config(int(self.c.settings.data.get("status_interval_ms", 5)), on))
        m.addAction(self.act_log_cmds)
        m.addAction("Status report interval…", self._ask_interval)
        m.addSeparator()
        self.act_full = QAction("Full screen", self, checkable=True)
        self.act_full.setShortcut(QKeySequence(Qt.Key_F11))
        self.act_full.setChecked(bool(self.c.settings.data.get("full_screen", True)))
        self.act_full.triggered.connect(self.set_full_screen)
        m.addAction(self.act_full)
        icons = m.addMenu("Element icons")
        self.act_icons_auto = QAction("From my figure folder (Skylanders Imaginators)", self, checkable=True)
        self.act_icons_builtin = QAction("Built-in artwork", self, checkable=True)
        self.act_icons_custom = QAction("Choose a folder…", self, checkable=True)
        self.act_icons_auto.triggered.connect(lambda: self._set_icon_source(""))
        self.act_icons_builtin.triggered.connect(lambda: self._set_icon_source("builtin"))
        self.act_icons_custom.triggered.connect(self._choose_icon_folder)
        for a in (self.act_icons_auto, self.act_icons_builtin, self.act_icons_custom):
            icons.addAction(a)
        self._sync_icon_menu()
        m.addSeparator()
        m.addAction("Open figure folder", lambda: self._open_path(self.c.library))
        m.addAction("Open log folder", lambda: self._open_path(self.c.log_dir))
        m.addAction("Choose figure folder…", self._choose_folder)
        m.addSeparator()
        m.addAction("About SkyPortal", self._about)
        return m

    # ------------------------------------------------------------ controller events
    def _on_controller(self, event: str, payload) -> None:
        if event == "log":
            self.log.appendPlainText(payload)
            self.last_log.setText(payload)
        elif event == "status":
            self._refresh_status()
        elif event == "slots":
            self._refresh_slots()
        elif event == "leds":
            self._refresh_portal()
        elif event == "library":
            if not self.c.settings.data.get("element_icons"):
                self._apply_element_icons()  # figure folder changed: look for emblems there
            self._refresh_collection()

    def _refresh_all(self) -> None:
        self._refresh_status()
        self._refresh_slots()
        self._refresh_collection()

    def _refresh_status(self) -> None:
        s = self.c.status_summary()
        link, link_state = s["link"]
        detail = ". ".join(t for t, _ in (s["game"], s["portal"]) if t)
        if not self.c.is_connected and not self.c.want_wifi and not self.c.connecting:
            link, link_state = "Not connected", "idle"
            detail = self.targets.currentText()
        self.conn.set_status(link, detail, link_state)
        busy = self.c.is_connected or self.c.want_wifi or self.c.connecting
        if self.c.is_connected:
            self.connect_btn.setText("Disconnect")
        elif self.c.want_wifi:
            self.connect_btn.setText("Stop")
        else:
            self.connect_btn.setText("Connect")
        # one filled button per view: Connect while nothing is connected, then the figure's own action
        role = "" if busy else "primary"
        if self.connect_btn.objectName() != role:
            self.connect_btn.setObjectName(role)
            self.connect_btn.style().unpolish(self.connect_btn)
            self.connect_btn.style().polish(self.connect_btn)
        self.targets.setEnabled(not busy)
        self.conn.setEnabled(True)
        self._refresh_portal()

    def _refresh_portal(self) -> None:
        self.portal.set_state(self.c.slots, self.c.leds, self.c.active, self.c.is_connected)
        on = sum(1 for s in self.c.slots[:PLAYERS] if s.path and s.placed)
        self.portal_hint.setText(("1 figure on it" if on == 1 else f"{on} figures on it") if on
                                 else "Drag a figure here from your collection")

    def _refresh_slots(self) -> None:
        self._refresh_portal()
        self.card.show_slot(self.selected, self.c.slots[self.selected])
        self._refresh_collection()

    def _refresh_collection(self) -> None:
        owned = [Entry(it.info, it.path) for it in self.c.library_items]
        on_portal = {str(s.path.resolve()) for s in self.c.slots if s.path and s.placed}
        self.collection.set_data(owned, on_portal, self.c.library)

    def _fill_connection_menu(self) -> None:
        m = self.conn_menu
        m.clear()
        busy = self.c.is_connected or self.c.want_wifi or self.c.connecting
        self.targets.refresh()
        group = QActionGroup(m)
        head = m.addAction("Connect with")
        head.setEnabled(False)
        for label, kind in self.c.targets():
            a = m.addAction(label)
            a.setCheckable(True)
            a.setChecked(label == self.targets.currentText())
            a.setEnabled(not busy)
            group.addAction(a)
            a.triggered.connect(lambda _=False, label=label: self._choose_target(label))
        if busy:
            note = m.addAction("Disconnect to switch")
            note.setEnabled(False)
        m.addSeparator()
        m.addAction("Wii connection settings…", self._wii_connection_dialog)

    def _choose_target(self, label: str) -> None:
        self.targets.refresh(select=label)
        self._refresh_status()

    # ------------------------------------------------------------ actions
    def _toggle_connect(self) -> None:
        if self.c.is_connected or self.c.want_wifi:
            self.c.disconnect()
        else:
            self.c.connect(self.targets.currentText())

    def _select(self, i: int) -> None:
        self.selected = i
        self.portal.set_selected(i)
        self.card.show_slot(i, self.c.slots[i])

    def _target_slot(self, info: F.FigureInfo | None = None) -> int:
        """Where a figure goes. Characters: Player 1 first, then Player 2 (replaced when both are
        taken). Traps, items and vehicles: the small portal's first free spot (else its last)."""
        if info is not None and info.gear:
            return self.portal.gear_slot()
        return 0 if self.c.slots[0].path is None else 1

    def _route(self, info: F.FigureInfo, slot: int) -> int:
        """Send each kind of figure to its own portal (panning there if it was dropped on the
        other one): traps, items and vehicles to the small portal, characters to the players'."""
        if info.gear and slot < GEAR_FIRST:
            slot = self.portal.gear_slot()
            self.portal.pan_to("gear")
        elif not info.gear and slot >= GEAR_FIRST:
            slot = self._target_slot(info)
            self.portal.pan_to("main")
        return slot

    def _place(self, slot: int, path: Path) -> None:
        try:
            self.c.place(slot, path)
        except ValueError as e:
            QMessageBox.warning(self, "SkyPortal", str(e))
            return
        self._select(slot)

    def _place_entry(self, e: Entry, slot: int | None) -> None:
        slot = self._target_slot(e.info) if slot is None else self._route(e.info, slot)
        path = e.path
        if path is None:
            path = self._create(e.info)
            if path is None:
                return
        existing = self.c.slot_of_path(path)
        if existing is not None:
            if existing != slot:
                self._move(existing, slot)
            return
        self._place(slot, path)

    def _create(self, info: F.FigureInfo) -> Path | None:
        suggested = self.c.suggested_path(info)
        box = QMessageBox(self)
        box.setWindowTitle("Create figure")
        box.setIconPixmap(G.token_pixmap(info.element or "Other", 56, info.kind))
        box.setText(f"<b>{info.name}</b> isn't in your collection yet.")
        box.setInformativeText("Create a brand-new blank figure (like one fresh out of the box)?\n\n"
                               f"It will be saved as:\n{suggested}")
        create = box.addButton("Create", QMessageBox.AcceptRole)
        save_as = box.addButton("Save as…", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked == save_as:
            p, _ = QFileDialog.getSaveFileName(self, "Save new figure", str(suggested), "Skylander figure (*.sky)")
            if not p:
                return None
            suggested = Path(p)
            if suggested.exists():
                suggested.unlink()  # the dialog already confirmed overwriting
        elif clicked != create:
            return None
        try:
            return self.c.create_figure(info, suggested)
        except OSError as e:
            QMessageBox.warning(self, "SkyPortal", f"Could not create the figure: {e}")
            return None

    def _drop(self, slot: int, payload: str) -> None:
        if payload.startswith("db:"):
            _, fid, var = payload.split(":")
            info = F.figure_db().get((int(fid), int(var)))
            if info:
                self._place_entry(Entry(info, None), slot)
            return
        p = Path(payload)
        if p.suffix.lower() not in F.FIGURE_EXTENSIONS and p.stat().st_size < F.FIGURE_SIZE:
            QMessageBox.warning(self, "SkyPortal", f"{p.name} doesn't look like a figure dump.")
            return
        try:
            slot = self._route(F.identify(F.load_figure_file(p)), slot)
        except (OSError, ValueError):
            pass
        existing = self.c.slot_of_path(p)
        if existing is not None and existing != slot:
            self._move(existing, slot)
            return
        self._place(slot, p)

    def _move(self, src: int, dst: int) -> None:
        self.c.move(src, dst)
        self._select(dst)

    def _pick_file(self, slot: int) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Choose a figure file", str(self.c.library),
                                           "Skylander figures (*.sky *.bin *.dmp *.dump);;All files (*)")
        if p:
            self._place(slot, Path(p))

    def _slot_menu(self, slot: int, pos) -> None:
        s = self.c.slots[slot]
        m = QMenu(self)
        if not s.path:
            return
        m.addAction("Show file in Explorer", self._reveal)
        m.exec(pos.toPoint())

    def _reveal(self) -> None:
        s = self.c.slots[self.selected]
        if s.path and sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(s.path)])
        elif s.path:
            self._open_path(s.path.parent)

    def _open_path(self, p: Path) -> None:
        if sys.platform == "win32":
            os.startfile(p)  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(p)])

    def _choose_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choose your figure folder", str(self.c.library))
        if d:
            self.c.set_library(Path(d))

    def _wii_connection_dialog(self) -> None:
        dlg = WiiConnectionDialog(self, self.c.wii_find, self.c.known_wii_ip())
        if dlg.exec() != QDialog.Accepted:
            return
        mode, ip = dlg.result_values()
        try:
            self.c.set_wii_find(mode, ip)
        except ValueError as e:
            QMessageBox.warning(self, "SkyPortal", str(e))
            return
        self.targets.refresh(select=self.c.wifi_label())

    def _ask_interval(self) -> None:
        cur = int(self.c.settings.data.get("status_interval_ms", 5))
        v, ok = QInputDialog.getInt(self, "Status report interval",
                                    "Milliseconds between portal status reports (advanced; default 5,\n"
                                    "the Wii module uses 10):", cur, 1, 200)
        if ok:
            self.c.apply_config(v, self.act_log_cmds.isChecked())

    # ------------------------------------------------------------ element icons
    def _icon_folder(self) -> Path | None:
        v = self.c.settings.data.get("element_icons", "")
        if v == "builtin":
            return None
        if v:
            return Path(v)
        auto = self.c.library / "Skylanders Imaginators"
        return auto if G.find_element_images(auto) else None

    def _apply_element_icons(self, log: bool = True) -> None:
        folder = self._icon_folder()
        if folder == self._icons_from and log:
            return
        self._icons_from = folder
        loaded = G.set_element_images(folder)
        if log:
            self.c.log(f"Element icons: {len(loaded)} loaded from {folder}" if loaded
                       else "Element icons: built-in artwork")
        if hasattr(self, "collection"):
            self.collection.refresh_icons()
            self._refresh_slots()

    def _sync_icon_menu(self) -> None:
        v = self.c.settings.data.get("element_icons", "")
        self.act_icons_auto.setChecked(v == "")
        self.act_icons_builtin.setChecked(v == "builtin")
        self.act_icons_custom.setChecked(v not in ("", "builtin"))

    def _set_icon_source(self, value: str) -> None:
        self.c.settings.data["element_icons"] = value
        self.c.settings.save()
        self._icons_from = object()  # force reload
        self._apply_element_icons()
        self._sync_icon_menu()

    def _choose_icon_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Folder with element emblem PNGs", str(self.c.library))
        if d and G.find_element_images(Path(d)):
            self._set_icon_source(d)
        else:
            if d:
                QMessageBox.information(self, "SkyPortal",
                                        "No element images found there. Expected files like "
                                        "Fire\\FireSymbolSkylanders.png or Fire.png.")
            self._sync_icon_menu()

    def toggle_day_night(self) -> None:
        """Cross-fade between the day and the night look."""
        dark = next((k for k, t in T.THEMES.items() if t.dark), None)
        light = next((k for k, t in T.THEMES.items() if not t.dark), None)
        target = light if T.current.dark else dark
        if target is None:
            return
        from PySide6.QtCore import QEasingCurve, QPropertyAnimation
        from PySide6.QtWidgets import QGraphicsOpacityEffect

        root = self.centralWidget()
        snap = QLabel(root)
        snap.setPixmap(root.grab())
        snap.setGeometry(0, 0, root.width(), root.height())
        snap.show()
        snap.raise_()
        self.set_theme(target)
        effect = QGraphicsOpacityEffect(snap)
        snap.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", snap)
        anim.setDuration(650)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(snap.deleteLater)
        anim.start()

    def set_theme(self, key: str) -> None:
        """Switch to another look; the layout and every control stay the same."""
        T.apply(key)
        self.c.settings.data["theme"] = T.current.key
        self.c.settings.save()
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(T.stylesheet())
        G.token_pixmap.cache_clear()
        G.glyph_icon.cache_clear()
        if key in getattr(self, "_theme_actions", {}):
            self._theme_actions[key].setChecked(True)
        self.gear_btn.setIcon(G.ui_icon("gear", 22, T.current.header_text))
        self.daynight.setToolTip("Switch to night" if not T.current.dark else "Switch to day")
        self.daynight.update()
        self.centralWidget().invalidate()
        self.collection.refresh_icons()
        self._refresh_all()
        self.update()

    def _toggle_log(self, on: bool) -> None:
        self.log.setVisible(on)
        self.log_toggle.setText("Hide activity" if on else "Show activity")

    def _about(self) -> None:
        QMessageBox.about(self, "About SkyPortal",
                          f"<b>SkyPortal {__version__}</b><br>A Skylanders Portal of Power for the Wii, "
                          "driven from your PC over Wi-Fi (cIOS module) or USB (Raspberry Pi Pico).<br><br>"
                          "Figure database and portal behaviour from the Dolphin emulator project. "
                          "Not affiliated with Activision or Nintendo.")

    # ------------------------------------------------------------ full screen
    def set_full_screen(self, on: bool) -> None:
        """Full screen (the default) or a normal window; remembered for next time."""
        if on == self.isFullScreen():
            return
        if on:
            self.showFullScreen()
        else:
            self.showNormal()
        self.act_full.setChecked(on)
        self.c.settings.data["full_screen"] = on
        try:
            self.c.settings.save()
        except Exception:
            pass

    def toggle_full_screen(self) -> None:
        self.set_full_screen(not self.isFullScreen())

    def closeEvent(self, ev) -> None:
        self._pump.stop()
        self.c.close()
        super().closeEvent(ev)


def main() -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SkyPortal.App")
        except Exception:
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("SkyPortal")
    app.setStyle("Fusion")
    T.load_fonts()
    app.setFont(T.body_font(10.5))
    app.setStyleSheet(T.stylesheet())
    app.setWindowIcon(G.app_icon())
    w = MainWindow()
    if w.c.settings.data.get("full_screen", True):  # full screen by default; F11 or Esc to leave
        w.showFullScreen()
    else:
        w.show()
    return app.exec()
