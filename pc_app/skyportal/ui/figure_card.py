"""The selected spot on the portal: a slim bar under the stage with the
figure's saved data and what you can do with it."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QToolButton, QVBoxLayout, QWidget

from .. import figstats as S
from .. import figures as F
from . import glyphs as G
from .collection import KIND_LABEL


class _Stat(QWidget):
    def __init__(self, label: str) -> None:
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.value = QLabel("—")
        self.value.setObjectName("statValue")
        lab = QLabel(label)
        lab.setObjectName("statLabel")
        v.addWidget(self.value)
        v.addWidget(lab)

    def set(self, text: str) -> None:
        self.value.setText(text or "—")


def describe(info) -> str:
    """'Magic Skylander from Spyro's Adventure', with its version ('Series 2', 'Chase') and,
    for a trap, the villain it holds."""
    kind = KIND_LABEL.get(info.kind, info.kind or "figure")
    game = F.GAME_NAMES.get(info.game, info.game or "")
    element = info.element if info.element and info.element != "Other" else ""
    first = f"{element} {kind}" if element else kind[:1].upper() + kind[1:]
    text = f"{first} from {game}" if game else first
    badge = getattr(info, "badge", "")
    if badge and badge.startswith(("Series", "LightCore", "Chase", "Variant")) and badge != "Series 1":
        text += f" · {badge}"
    if getattr(info, "villain", ""):
        text += f" · holding {info.villain}"
    if not getattr(info, "exact", True):
        text += " · unlisted variant"
    return text


class FigureCard(QFrame):
    toggleRequested = Signal()
    removeRequested = Signal()
    revealRequested = Signal()
    replaceRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("figureBar")
        root = QHBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(14)
        self.token = QLabel()
        self.token.setFixedSize(64, 64)
        root.addWidget(self.token, 0, Qt.AlignVCenter)

        col = QVBoxLayout()
        col.setSpacing(1)
        self.name = QLabel("Empty spot")
        self.name.setObjectName("figName")
        self.meta = QLabel("")
        self.meta.setObjectName("subtitle")
        self.meta.setWordWrap(True)
        col.addWidget(self.name)
        col.addWidget(self.meta)

        self.stats_box = QWidget()
        sh = QHBoxLayout(self.stats_box)
        sh.setContentsMargins(0, 4, 0, 0)
        sh.setSpacing(26)
        self.st_gold = _Stat("Gold")
        self.st_level = _Stat("Level")
        self.st_time = _Stat("Played")
        self.st_saves = _Stat("Saves")
        self.st_saves.setToolTip("How often the game saved to this figure since SkyPortal started")
        for w in (self.st_gold, self.st_level, self.st_time, self.st_saves):
            sh.addWidget(w)
        sh.addStretch(1)
        col.addWidget(self.stats_box)
        root.addLayout(col, 1)

        self.toggle_btn = QPushButton("Lift off")
        self.toggle_btn.setObjectName("primary")
        self.toggle_btn.setMinimumWidth(116)
        self.toggle_btn.clicked.connect(self.toggleRequested)
        self.replace_btn = QPushButton("Choose file…")
        self.replace_btn.setObjectName("quiet")
        self.replace_btn.clicked.connect(self.replaceRequested)
        self.more_btn = QToolButton()
        self.more_btn.setObjectName("more")
        self.more_btn.setText("More")
        self.more_btn.setPopupMode(QToolButton.InstantPopup)
        more = QMenu(self.more_btn)
        self.reveal_act = more.addAction("Show file in Explorer", self.revealRequested.emit)
        self.more_btn.setMenu(more)
        # figures go on and off the portal only by dragging, so there are no buttons for it
        self.toggle_btn.hide()
        self.replace_btn.hide()
        root.addWidget(self.more_btn, 0, Qt.AlignVCenter)
        self.show_slot(0, None)

    def show_slot(self, index: int, slot) -> None:
        if slot is None or slot.path is None:
            self.token.setPixmap(G.token_pixmap("Other", 64, "", True))
            self.name.setText("No Skylander on the portal" if index == 0 else "Player 2 is free")
            self.meta.setText("Drag a Skylander from your collection onto the portal. Drag it off again to "
                              "take it off.")
            self.name.setToolTip("")
            self.stats_box.hide()
            self.more_btn.hide()
            return
        info = slot.info
        el = info.element or "Other"
        self.token.setPixmap(G.token_pixmap(el, 64, info.kind, False))
        self.name.setText(info.name)
        stats = None
        try:
            stats = S.read_stats(bytes(slot.data)) if slot.data is not None else None
        except Exception:
            stats = None
        nick = stats.nickname if stats and stats.nickname and stats.nickname != info.name else ""
        self.meta.setText(describe(info) + (f", nicknamed “{nick}”" if nick else ""))
        state = f"On the portal for Player {index + 1}"
        if getattr(slot, "lift_pending", ""):
            state = "Waiting for the game to save before taking it off"
            self.meta.setText(state + "…")
        self.name.setToolTip(f"{state}\n{slot.path}" + (f"\nLast placed: {stats.last_placed}" if stats else ""))
        if stats:
            self.st_gold.set(f"{stats.money:,}")
            self.st_time.set(stats.playtime)
            self.st_level.set(str(stats.hero_level) if stats.hero_level else "")
        else:
            for w in (self.st_gold, self.st_time, self.st_level):
                w.set("")
        self.st_saves.set(str(slot.writes))
        self.stats_box.show()
        self.more_btn.show()
