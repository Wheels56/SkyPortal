"""Figure collection browser (filters inspired by Dolphin's Skylanders Manager)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QMimeData, QModelIndex, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen, QRadialGradient,
                           QStandardItem, QStandardItemModel)
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QListView, QPushButton, QStyle, QStyledItemDelegate, QToolButton, QToolTip,
                               QVBoxLayout, QWidget)

from .. import figures as F
from . import glyphs as G
from . import theme as T
from .portal_view import MIME_FIGURE

GAMES = [("SpyrosAdv", "Spyro's Adventure", "SSA"), ("Giants", "Giants", "Giants"),
         ("SwapForce", "Swap Force", "Swap Force"), ("TrapTeam", "Trap Team", "Trap Team"),
         ("Superchargers", "SuperChargers", "SuperChargers"), ("Imaginators", "Imaginators", "Imaginators")]
# The collection's two halves: the characters (for the players' portal) and the traps, items and
# vehicles (for the small portal), each with its own kinds of figure to filter by.
GROUPS = {
    "characters": ("Skylanders", [
        ("All Skylanders", None),
        ("Giants", {"Giant"}),
        ("Swappers", {"Swapper"}),
        ("Trap Masters", {"TrapMaster"}),
        ("Sidekicks / Minis", {"Mini"}),
        ("Creation Crystals", {"Crystal"}),
    ]),
    "gear": ("Traps, items & vehicles", [
        ("All traps, items & vehicles", None),
        ("Traps", {"Trap"}),
        ("Magic items", {"Item"}),
        ("Vehicles", {"Vehicle"}),
        ("Trophies", {"Trophy"}),
    ]),
}
TYPE_FILTERS = GROUPS["characters"][1]  # (kept for callers that list the character filters)
KIND_LABEL = {"Skylander": "Skylander", "Giant": "Giant", "Swapper": "Swapper", "TrapMaster": "Trap Master",
              "Mini": "Sidekick", "Item": "Magic item", "Trap": "Trap", "Vehicle": "Vehicle", "Trophy": "Trophy",
              "Crystal": "Creation Crystal", "Unreleased": "unreleased figure"}
ROLE_ENTRY = Qt.UserRole + 1


def _qcolor(css: str) -> QColor:
    """QColor from '#rrggbb' or 'rgba(r,g,b,a)' (alpha 0..1)."""
    css = css.strip()
    if css.startswith("rgba("):
        r, g, b, a = (float(x) for x in css[5:-1].split(","))
        return QColor(int(r), int(g), int(b), int(round(a * 255)))
    return QColor(css)


def describe_entry(e) -> str:
    kind = KIND_LABEL.get(e.info.kind, e.info.kind or "figure")
    game = F.GAME_NAMES.get(e.info.game, e.info.game or "")
    first = f"{e.info.element} {kind}" if e.info.element else kind.capitalize()
    return f"{first} from {game}" if game else first


@dataclass
class Entry:
    info: F.FigureInfo
    path: Path | None  # None = not in your collection (can be created)
    on_portal: bool = False
    title: str = ""                       # a character's tile: its name ("Bash"), standing for...
    members: list | None = None           # ...all its versions (Bash, Bash (Series 2), Legendary Bash)

    @property
    def label(self) -> str:
        return self.title or self.info.name

    @property
    def payload(self) -> str:
        return str(self.path) if self.path else f"db:{self.info.figure_id}:{self.info.variant}"


class _Model(QStandardItemModel):
    def mimeTypes(self):
        return [MIME_FIGURE]

    def mimeData(self, indexes):
        md = QMimeData()
        for ix in indexes:
            e = ix.data(ROLE_ENTRY)
            if e:
                md.setData(MIME_FIGURE, e.payload.encode())
                break
        return md


class _Delegate(QStyledItemDelegate):
    """A figure tile: its coin, its name, and whether it's on the portal."""

    TILE = QSize(96, 112)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.cell = QSize(self.TILE)

    def sizeHint(self, option, index) -> QSize:
        return self.cell

    def paint(self, p: QPainter, option, index: QModelIndex) -> None:
        e: Entry = index.data(ROLE_ENTRY)
        r = QRectF(option.rect).adjusted(3, 3, -3, -3)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        owned = e.path is not None
        ec = G.element_color(e.info.element or "Other")
        # tile
        th = T.current
        bw = max(1.0, th.border_w * 0.75)
        if selected:
            p.setPen(QPen(QColor(th.accent if th.dark else th.text), bw + 0.75))
            p.setBrush(_qcolor(th.tile_hover))
        elif hover:
            p.setPen(QPen(_qcolor(th.line_strong), bw))
            p.setBrush(_qcolor(th.tile_hover))
        elif owned:
            p.setPen(QPen(_qcolor(th.tile_line), bw))
            p.setBrush(_qcolor(th.tile))
        else:
            p.setPen(QPen(_qcolor(th.tile_line), bw, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), T.R_MD, T.R_MD)
        coin = 54
        cc = QPointF(r.center().x(), r.y() + 10 + coin / 2)
        if e.on_portal:  # lit like it is on the portal
            g = QRadialGradient(cc, coin * 0.95)
            glow = QColor(ec)
            glow.setAlpha(150)
            g.setColorAt(0.0, glow)
            g.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(cc, coin * 0.95, coin * 0.95)
        G.draw_token(p, cc, coin / 2, e.info.element or "Other", dim=not owned, kind=e.info.kind)
        if not owned:  # a plus badge: this one can be created
            br = QRectF(cc.x() + coin * 0.2, cc.y() + coin * 0.12, 20, 20)
            p.setPen(QPen(QColor(th.accent_ink if th.border_w > 1 else th.accent_hi), 1.2))
            p.setBrush(QColor(th.accent))
            p.drawEllipse(br)
            p.setPen(QPen(QColor(th.accent_ink), 2.2, Qt.SolidLine, Qt.RoundCap))
            c2 = br.center()
            p.drawLine(QPointF(c2.x() - 4.5, c2.y()), QPointF(c2.x() + 4.5, c2.y()))
            p.drawLine(QPointF(c2.x(), c2.y() - 4.5), QPointF(c2.x(), c2.y() + 4.5))
        # name, up to two lines (a character's tile: one line, and how many versions it has)
        f = T.body_font(9.75)
        p.setFont(f)
        p.setPen(QColor(th.tile_text if owned else th.muted))
        tr = QRectF(r.x() + 5, cc.y() + coin / 2 + 4, r.width() - 10, r.bottom() - (cc.y() + coin / 2 + 4) - 3)
        fm = QFontMetrics(f)
        words = e.label
        if e.members:
            p.drawText(tr, Qt.AlignHCenter | Qt.AlignTop, fm.elidedText(words, Qt.ElideRight, int(tr.width())))
            small = T.body_font(8.5)
            p.setFont(small)
            p.setPen(QColor(th.muted))
            p.drawText(tr.adjusted(0, fm.height(), 0, 0), Qt.AlignHCenter | Qt.AlignTop, f"{len(e.members)} versions")
        else:
            if fm.horizontalAdvance(words) > tr.width() * 2 - 10:
                words = fm.elidedText(words, Qt.ElideRight, int(tr.width() * 2 - 10))
            p.drawText(tr, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, words)
        p.restore()

    def helpEvent(self, ev, view, option, index) -> bool:
        e: Entry = index.data(ROLE_ENTRY)
        if e is not None and ev.type() == ev.Type.ToolTip:
            lines = [e.label, describe_entry(e)]
            if e.members:
                lines.append(f"{len(e.members)} versions: click to choose one")
            lines.append(f"File: {e.path.name}" if e.path else "Not in your folder. Drag it onto the portal to create a blank one.")
            if e.on_portal:
                lines.append("On the portal now")
            QToolTip.showText(ev.globalPos(), "\n".join(lines), view)
            return True
        return super().helpEvent(ev, view, option, index)


class _Grid(QListView):
    """Icon grid whose cells stretch to fill the width exactly."""

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        # leave room for the scrollbar whether or not it is showing, so columns never jump
        w = self.width() - 2 * self.frameWidth() - self.style().pixelMetric(QStyle.PM_ScrollBarExtent) - 4
        cols = max(2, w // 100)
        cell = QSize(w // cols, 116)
        d = self.itemDelegate()
        if isinstance(d, _Delegate) and d.cell != cell:
            d.cell = cell
            self.setGridSize(cell)


class CollectionPanel(QFrame):
    placeRequested = Signal(object)     # Entry (owned)
    createRequested = Signal(object)    # Entry (not owned)
    folderRequested = Signal()
    refreshRequested = Signal()
    groupChanged = Signal(str)          # "characters" or "gear": which half of the collection is shown

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self._owned: list[Entry] = []
        self._portal_paths: set[str] = set()
        self.group = "characters"
        self.open_char: str | None = None  # a character whose versions are listed
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 12)
        v.setSpacing(9)

        head = QHBoxLayout()
        t = QLabel("Collection")
        t.setObjectName("sectionTitle")
        head.addWidget(t)
        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("count")
        self.count_lbl.setContentsMargins(0, 0, 0, 2)
        head.addWidget(self.count_lbl)
        head.addStretch(1)
        self.folder_btn = QToolButton()
        self.folder_btn.setText("Folder…")
        self.folder_btn.setToolTip("Choose the folder that holds your figure files")
        self.folder_btn.clicked.connect(self.folderRequested)
        head.addWidget(self.folder_btn)
        refresh = self.refresh_btn = QToolButton()
        refresh.setObjectName("symbol")
        refresh.setIcon(G.ui_icon("refresh", 18, T.current.text))
        refresh.setIconSize(QSize(18, 18))
        refresh.setToolTip("Rescan the figure folder")
        refresh.clicked.connect(self.refreshRequested)
        head.addWidget(refresh)
        v.addLayout(head)

        tabs = QHBoxLayout()  # Skylanders | Traps, items & vehicles
        tabs.setSpacing(0)
        self.group_btns: dict[str, QPushButton] = {}
        for i, (key, (label, _filters)) in enumerate(GROUPS.items()):
            b = QPushButton(label.replace("&", "&&"))  # (a lone & would underline the next letter)
            b.setObjectName("segmentLeft" if i == 0 else "segmentRight")
            b.setCheckable(True)
            b.setChecked(key == self.group)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, key=key: self.set_group(key))
            tabs.addWidget(b, 1)
            self.group_btns[key] = b
        v.addLayout(tabs)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search figures by name or file…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.rebuild)
        v.addWidget(self.search)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.game_box = QComboBox()
        self.game_box.addItem("All games", None)
        for key, full, _short in GAMES:
            self.game_box.addItem(full, key)
        self.game_box.currentIndexChanged.connect(self.rebuild)
        row.addWidget(self.game_box, 1)
        self.type_box = QComboBox()
        self._fill_types()
        self.type_box.currentIndexChanged.connect(self.rebuild)
        row.addWidget(self.type_box, 1)
        v.addLayout(row)

        els = QHBoxLayout()
        els.setSpacing(4)
        self.el_btns: dict[str, QPushButton] = {}
        for el in G.ELEMENTS:
            b = QPushButton()
            b.setObjectName("iconChip")
            b.setCheckable(True)
            b.setIcon(G.glyph_icon(el, 20))
            b.setIconSize(QSize(18, 18))
            b.setToolTip(f"Show {el} figures" if el != "Other" else "Show figures with no element")
            b.toggled.connect(self.rebuild)
            els.addWidget(b)
            self.el_btns[el] = b
        els.addStretch(1)
        v.addLayout(els)

        # a character's versions: a way back, and whose they are
        self.versions_bar = QWidget()
        vb = QHBoxLayout(self.versions_bar)
        vb.setContentsMargins(0, 0, 0, 0)
        self.back_btn = QToolButton()
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(lambda: self.open_versions(None))
        vb.addWidget(self.back_btn)
        self.versions_lbl = QLabel("")
        self.versions_lbl.setObjectName("count")
        vb.addWidget(self.versions_lbl, 1)
        self.versions_bar.hide()
        v.addWidget(self.versions_bar)

        self.model = _Model(self)
        self.view = _Grid()
        self.view.setModel(self.model)
        self.view.setItemDelegate(_Delegate(self.view))
        self.view.setViewMode(QListView.IconMode)
        self.view.setResizeMode(QListView.Adjust)
        self.view.setMovement(QListView.Static)
        self.view.setGridSize(_Delegate.TILE)
        self.view.setSpacing(0)
        self.view.setWordWrap(True)
        self.view.setMouseTracking(True)
        self.view.setUniformItemSizes(True)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QAbstractItemView.DragOnly)
        self.view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.view.clicked.connect(self._clicked)
        v.addWidget(self.view, 1)
        self.empty = QLabel("")
        self.empty.setObjectName("emptyState")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.hide()
        v.addWidget(self.empty, 1)
        self.empty_btn = QPushButton("Choose figure folder…")
        self.empty_btn.setObjectName("quiet")
        self.empty_btn.clicked.connect(self.folderRequested)
        self.empty_btn.hide()
        v.addWidget(self.empty_btn, 0, Qt.AlignHCenter)
        v.addSpacing(6)

        foot = QHBoxLayout()
        self.owned_only = QCheckBox("Only figures I have")
        self.owned_only.setChecked(True)
        self.owned_only.setToolTip("Untick to browse every Wii figure and create blank ones")
        self.owned_only.toggled.connect(self.rebuild)
        foot.addWidget(self.owned_only)
        foot.addStretch(1)
        self.hint = hint = QLabel("Drag a Skylander onto the portal")
        hint.setObjectName("hint")
        foot.addWidget(hint)
        v.addLayout(foot)

    def _fill_types(self) -> None:
        self.type_box.blockSignals(True)
        self.type_box.clear()
        for label, _ in GROUPS[self.group][1]:
            self.type_box.addItem(label)
        self.type_box.blockSignals(False)

    def set_group(self, group: str, announce: bool = True) -> None:
        """Show the Skylanders, or the traps, items and vehicles."""
        if group not in GROUPS:
            return
        changed = group != self.group
        self.group = group
        if changed:
            self.open_char = None
        for key, b in self.group_btns.items():
            b.setChecked(key == group)
        if changed:
            self._fill_types()
            self.hint.setText("Drag a Skylander onto the portal" if group == "characters"
                              else "Drag onto the small portal")
            self.rebuild()
            if announce:
                self.groupChanged.emit(group)

    def refresh_icons(self) -> None:
        self.refresh_btn.setIcon(G.ui_icon("refresh", 18, T.current.text))
        for el, b in self.el_btns.items():
            b.setIcon(G.glyph_icon(el, 20))
        self.view.viewport().update()

    def set_data(self, owned: list[Entry], portal_paths: set[str], folder: Path) -> None:
        self._owned = owned
        self._portal_paths = portal_paths
        self.folder_btn.setToolTip(f"Figure folder: {folder}\nClick to choose another folder")
        self.rebuild()

    def selected_entry(self) -> Entry | None:
        ix = self.view.currentIndex()
        return ix.data(ROLE_ENTRY) if ix.isValid() else None

    def _clicked(self, ix: QModelIndex) -> None:
        """A character with several versions: list them to choose from."""
        e: Entry = ix.data(ROLE_ENTRY)
        if e is not None and e.members:
            self.open_versions(e.title)

    def open_versions(self, character: str | None) -> None:
        """List one character's versions (None: back to all the characters)."""
        self.open_char = character
        self.rebuild()
        self.view.scrollToTop()

    def _activated(self, ix: QModelIndex) -> None:
        e: Entry = ix.data(ROLE_ENTRY)
        if e is None:
            return
        (self.placeRequested if e.path else self.createRequested).emit(e)

    def rebuild(self) -> None:
        q = self.search.text().strip().lower()
        game = self.game_box.currentData()
        games = {game} if game else set()
        els = {k for k, b in self.el_btns.items() if b.isChecked()}
        filters = GROUPS[self.group][1]
        kinds = filters[max(0, min(self.type_box.currentIndex(), len(filters) - 1))][1]
        gear_tab = self.group == "gear"
        entries: list[Entry] = []
        owned_keys = set()
        for e in self._owned:
            e.on_portal = str(e.path.resolve()) in self._portal_paths
            entries.append(e)
            owned_keys.add((e.info.figure_id, e.info.variant))
        if not self.owned_only.isChecked():
            entries += [Entry(f, None) for f in F.all_figures() if (f.figure_id, f.variant) not in owned_keys]

        def keep(e: Entry) -> bool:
            if e.info.gear != gear_tab:
                return False
            if games and e.info.game not in games:
                return False
            if els and (e.info.element or "Other") not in els:
                return False
            if kinds and e.info.kind not in kinds:
                return False
            if q:
                hay = f"{e.info.name} {e.path.stem if e.path else ''}".lower()
                return all(w in hay for w in q.split())
            return True

        kept = [e for e in entries if keep(e)]

        def plainest(e: Entry):  # yours first, then on the portal, then the plainest version
            return (e.path is None, not e.on_portal, e.info.variant & 0x0FFF, e.info.variant, e.info.name.lower())

        groups: dict[str, list[Entry]] = {}
        for e in kept:
            groups.setdefault(e.info.group, []).append(e)
        if self.open_char is not None and self.open_char in groups:
            shown = sorted(groups[self.open_char], key=plainest)  # one character's versions
            label = GROUPS[self.group][0]
            self.back_btn.setText(f"‹  All {label.lower() if self.group == 'gear' else label}")
            n = len(shown)
            self.versions_lbl.setText(f"{self.open_char}: {n} version{'s' if n != 1 else ''}")
            self.versions_bar.show()
        else:
            self.open_char = None
            self.versions_bar.hide()
            shown = []
            for name, members in groups.items():  # one tile per character
                members.sort(key=plainest)
                if len(members) == 1:
                    shown.append(members[0])
                else:
                    rep = members[0]
                    shown.append(Entry(rep.info, rep.path, any(m.on_portal for m in members), name, members))
            shown.sort(key=lambda e: (all(m.path is None for m in (e.members or [e])), e.label.lower()))
        current = self.selected_entry()
        self.model.clear()
        for e in shown:
            it = QStandardItem()
            it.setData(e, ROLE_ENTRY)
            it.setData(e.label, Qt.DisplayRole)
            it.setEditable(False)
            it.setDragEnabled(True)
            self.model.appendRow(it)
        if current:
            for row in range(self.model.rowCount()):
                if self.model.item(row).data(ROLE_ENTRY).payload == current.payload:
                    self.view.setCurrentIndex(self.model.index(row, 0))
                    break
        n_owned = sum(1 for e in kept if e.path)
        nothing = not shown
        self.view.setVisible(not nothing)
        self.empty.setVisible(nothing)
        self.empty_btn.setVisible(nothing and not self._owned)
        if not self._owned:
            self.empty.setText("No figures in your folder yet.\n\nPut your figure files (.sky, .bin or .dmp) in a "
                               "folder, or untick “Only figures I have” to create blank ones.")
        else:
            self.empty.setText("No figures match these filters.")
        if self.owned_only.isChecked():
            self.count_lbl.setText(f"{n_owned} of {len(self._owned)}" if n_owned != len(self._owned)
                                   else f"{len(self._owned)} figures")
        else:
            self.count_lbl.setText(f"{len(kept)} shown, {len(self._owned)} yours")
