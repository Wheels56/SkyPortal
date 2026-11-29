"""SkyPortal themes.

SkyPortal is a working tool, so a theme lends only four things: type, palette,
density and one signature move. The layout, navigation and controls are the
same in every theme. Every theme is a sky over floating islands (scenery.py,
textured with textures.py) with a weathered stone portal standing on its own
island; the game's light colours glow through the cracks between the stones.

  morning   clear morning over granite        dawn     misty dawn, mossy limestone
  starlit   moonlit night on slate            aurora   northern lights over basalt

Fonts (fonts/): Lilita One, Nunito, Bungee, IM FELL English (SIL Open Font
License, fonts/OFL.txt) and Luckiest Guy (Apache 2.0).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

FONT_DIR = Path(__file__).with_name("fonts")


@dataclass
class Theme:
    key: str
    name: str
    blurb: str
    dark: bool
    # shell
    ground: str
    ground2: str
    bg_style: str            # lift | spotlight | card | paper | halftone
    header: str
    header_text: str
    surface: str
    raised: str
    well: str
    line: str
    line_strong: str
    text: str
    muted: str
    heading: str
    accent: str
    accent_hi: str
    accent_press: str
    accent_ink: str
    display: str
    display_pt: float        # size of headings (stage, collection, figure name)
    wordmark_pt: float
    body: str = "Nunito"
    r_sm: int = 8
    r_md: int = 12
    r_lg: int = 18
    border_w: int = 1        # control and surface border width
    surface_border: str = ""  # defaults to line
    # portal
    wall: tuple = ("#0d1240", "#2b3786", "#3a49a4", "#26307a", "#0b103a")
    plat: tuple = ("#34479e", "#1d2866", "#111851")
    top_edge: str = "#0c113d"
    rim: tuple = ("#fff1b8", "#f6c64f", "#9a6415", "#e7b347", "#fff1b8")
    idle_light: str = "#6f86ff"
    off_light: str = "#39427a"
    outline: str = ""        # ink outline on portal and coins (comic, field)
    outline_w: float = 0.0
    spotlight: bool = False  # display: a cone of light from above
    backer: bool = False     # blister: printed card behind the portal
    engraving: bool = False  # field: hatched line work, watercolour light
    halftone: bool = False   # comic: halftone dot shading
    sparks: bool = True
    # coins
    coin_face: tuple = ("#2f3f96", "#1b2562", "#0a0f33")
    coin_rim: tuple = ("#fff1b8", "#f6c64f", "#9a6415", "#e7b347", "#fff1b8")
    coin_dome: bool = False  # blister bubble highlight
    flat_coins: bool = False
    # name tag on the portal: pill | label | sticker | caption | bubble
    tag: str = "pill"
    tag_bg: str = "#0d1324"
    tag_fg: str = "#e9edf7"
    tag_line: str = "rgba(255,255,255,0.16)"
    # collection tiles
    tile: str = "rgba(255,255,255,0.025)"
    tile_hover: str = "rgba(255,255,255,0.05)"
    tile_line: str = "rgba(255,255,255,0.07)"
    tile_text: str = ""
    swatches: tuple = field(default_factory=tuple)  # for the theme picker
    # Skylands: the sky behind everything and the stone portal
    sky: dict = field(default_factory=dict)
    rocky: bool = False      # stone-block walls with light through the cracks
    runes: bool = False      # glowing runes on the stones (arcane)
    carved: bool = False     # carved bands on the stones (ruins)
    stone: tuple = ("#b9c0cb", "#8c95a4", "#5a6272", "#2e3441")  # light, mid, dark, mortar
    moss: bool = False       # moss on the stones (dawn)
    frost: bool = False      # frost on the stone edges (moonlit)
    realistic: bool = False  # textured stone, medallion coins, embossed glyphs
    textures: dict = field(default_factory=lambda: dict(rock="rock_dark", stone="rock_dark", rim="rock_dark",
                                                        grass="grass", soil="soil", pad="rock_granite"))
    night_tint: str = "#ffffff"  # multiplied over every lit surface at night


def _swatch(t: Theme) -> tuple:
    return (t.ground, t.surface, t.accent, t.heading)


THEMES: dict[str, Theme] = {}


def _add(t: Theme) -> None:
    t.swatches = _swatch(t)
    if not t.surface_border:
        t.surface_border = t.line
    if not t.tile_text:
        t.tile_text = t.text
    THEMES[t.key] = t


DEFAULT = "morning"

_DAY_UI = dict(
    dark=False, header="rgba(250,248,243,0.92)", header_text="#1f2a3c", surface="rgba(250,248,243,0.90)",
    raised="#ffffff", well="rgba(255,255,255,0.85)", line="rgba(31,42,60,0.12)", line_strong="rgba(31,42,60,0.24)",
    text="#1f2a3c", muted="#566176", body="Segoe UI", display="IM FELL English", display_pt=20, wordmark_pt=20,
    r_sm=6, r_md=8, r_lg=12, tag="pill", tag_fg="#1f2a3c", tag_bg="rgba(250,248,243,0.95)",
    tag_line="rgba(31,42,60,0.22)", tile="rgba(255,255,255,0.55)", tile_hover="rgba(255,255,255,0.9)",
    tile_line="rgba(31,42,60,0.10)", sparks=False, rocky=True, realistic=True,
)
_NIGHT_UI = dict(
    dark=True, header="rgba(7,11,24,0.88)", header_text="#e4ebf7", surface="rgba(9,14,30,0.86)",
    raised="#18213a", well="rgba(5,9,20,0.8)", line="rgba(214,226,245,0.10)", line_strong="rgba(214,226,245,0.22)",
    text="#e4ebf7", muted="#9eabc4", body="Segoe UI", display="IM FELL English", display_pt=20, wordmark_pt=20,
    r_sm=6, r_md=8, r_lg=12, tag="pill", tag_fg="#e4ebf7", tag_bg="rgba(7,11,24,0.92)",
    tag_line="rgba(214,226,245,0.25)", tile="rgba(255,255,255,0.03)", tile_hover="rgba(255,255,255,0.07)",
    tile_line="rgba(214,226,245,0.08)", sparks=True, rocky=True, realistic=True,
)

_add(Theme(
    key="morning", name="Day", blurb="Morning sky; weathered limestone on a floating rock.", **_DAY_UI,
    ground="#8fc3ea", ground2="#fbe5c0", bg_style="sky", heading="#1f3f74",
    accent="#c8862a", accent_hi="#d99a3e", accent_press="#b0731d", accent_ink="#ffffff",
    rim=("#c7c9c6", "#a8aba8", "#727672", "#979b97", "#d2d4d0"), plat=("#e8f7ff", "#a9d8f0", "#5a8fb5"),
    idle_light="#9fdcff", off_light="#a9b0b8", stone=("#c2c4bf", "#9a9d98", "#666a66", "#2f3230"),
    coin_face=("#3c4148", "#24282e", "#121519"), coin_rim=("#f1efe8", "#bdb9ae", "#7f7b71", "#d4d0c6", "#f6f4ee"),
    sky=dict(photo="sky_day", photo_tint=None, gradient=("#3f86cf", "#7fb6e4", "#c5e1f4", "#f7e7c8"), sun=None, body_x=0.84, body_y=0.1,
             body_r=0.035, light_dx=0.55, mist_color="#e8f1fa", cloud="#ffffff", cloud_shade="#b7c7d8", cloud_rim="#fffaf0",
             haze="#c3dcef", rock="#7d6b58", rock_light="#a8937a", rock_dark="#43382d", soil="#5b4632",
             grass="#5d8f3b", grass_light="#8db85a", grass_dark="#3d6b2a", tree="#2f5a26", tree_light="#7aa64a",
             water="#e6f6ff", sea_y=0.9,
             far_islands=((0.12, 0.30, 0.15), (0.56, 0.21, 0.09), (0.9, 0.44, 0.12)),
             clouds=((0.30, 0.18, 0.34), (0.72, 0.36, 0.24), (0.05, 0.6, 0.28), (0.95, 0.72, 0.32)),
             near_islands=((0.06, 0.83, 0.28, True), (0.97, 0.58, 0.22, False))),
))

_add(Theme(
    key="starlit", name="Night", blurb="The Milky Way; dark granite under starlight.", **_NIGHT_UI,
    ground="#070b1f", ground2="#14274f", bg_style="sky", heading="#dfe8f6",
    accent="#c9d6ea", accent_hi="#dde6f3", accent_press="#b0c0d8", accent_ink="#0b1324",
    rim=("#8a93a3", "#66707f", "#383f4b", "#59616f", "#9aa3b2"), plat=("#e4f1ff", "#7aa6d6", "#1c355e"),
    idle_light="#a8d8ff", off_light="#38445e", stone=("#5e6676", "#434a58", "#272c36", "#0c0f15"), frost=True,
    night_tint="#56617f", textures=dict(rock="rock_dark", stone="rock_dark", rim="rock_dark", grass="grass",
                                         soil="soil", pad="rock_dark"),
    coin_face=("#2a3242", "#181e2a", "#0a0d14"), coin_rim=("#eef2f8", "#aeb8c6", "#5f6979", "#c8d0dc", "#f4f7fb"),
    sky=dict(photo="sky_night", photo_tint=("#5a6a98", "#3a4a78"), gradient=("#03050f", "#0a1330", "#13254c", "#1f3a63"), moon=None, body_x=0.8, body_y=0.15,
             body_r=0.055, stars=True, light_dx=-0.35, mist_color="#2a3658", cloud="#4d6185", cloud_shade="#18233d", cloud_rim="#c6d6f2",
             haze="#15264a", rock="#2f3746", rock_light="#4b5668", rock_dark="#151a23", soil="#1d2128",
             grass="#28413f", grass_light="#3f6460", grass_dark="#1a2d2c", tree="#1c302d", tree_light="#46695f",
             water="#a9c8ef", glow="#ffcf7a", sea_y=0.9,
             far_islands=((0.12, 0.3, 0.15), (0.5, 0.23, 0.1), (0.93, 0.47, 0.12)),
             clouds=((0.36, 0.15, 0.3), (0.72, 0.4, 0.22), (0.05, 0.64, 0.26)),
             near_islands=((0.05, 0.83, 0.27, True), (0.97, 0.58, 0.21, False)), tint="rgba(3,5,15,0.10)"),
))

# --- the current theme's tokens, as module names widgets read at paint time ----
current: Theme = THEMES[DEFAULT]
OK, WARN, BAD, BUSY = "#3fae4a", "#e08a2e", "#d64545", "#3c8fd6"
STATE_COLORS: dict = {}


def apply(key: str) -> Theme:
    """Switch the module's tokens to theme `key` (unknown keys fall back to the default)."""
    global current, INK_0, INK_1, INK_2, INK_3, LINE, LINE_STRONG, TEXT, MUTED, GILT, GILT_HI, GILT_LO, GILT_INK
    global PARCHMENT, NIGHT, LAPIS, LAPIS_HI, WELL, INK, BG, PANEL, PANEL_2, BORDER, ACCENT, ACCENT_DIM
    global DISPLAY, BODY, R_SM, R_MD, R_LG, STATE_COLORS, OK, WARN, BAD, BUSY
    t = current = THEMES.get(key, THEMES[DEFAULT])
    INK_0, INK_1, INK_2, INK_3 = t.ground, t.header, t.surface, t.raised
    LINE, LINE_STRONG = t.line, t.line_strong
    TEXT, MUTED = t.text, t.muted
    GILT, GILT_HI, GILT_LO, GILT_INK = t.accent, t.accent_hi, t.accent_press, t.accent_ink
    PARCHMENT = t.heading
    NIGHT, LAPIS, LAPIS_HI, WELL, INK = t.ground, t.surface, t.raised, t.well, t.ground
    BG, PANEL, PANEL_2, BORDER = t.ground, t.surface, t.raised, t.line_strong
    ACCENT, ACCENT_DIM = t.accent, t.accent_press
    DISPLAY, BODY = t.display, t.body
    R_SM, R_MD, R_LG = t.r_sm, t.r_md, t.r_lg
    if t.dark:
        OK, WARN, BAD, BUSY = "#5fd068", "#ffb36b", "#ff6b5e", "#8fdcff"
    else:
        OK, WARN, BAD, BUSY = "#2e9e3e", "#d9822b", "#d23c3c", "#2f7fd0"
    STATE_COLORS = {"ok": OK, "warn": WARN, "bad": BAD, "busy": BUSY, "idle": MUTED}
    return t


apply(DEFAULT)


def qcolor(css: str):
    """QColor from '#rrggbb' or 'rgba(r,g,b,a)' with alpha 0..1."""
    from PySide6.QtGui import QColor

    css = css.strip()
    if css.startswith("rgba("):
        r, g, b, a = (float(x) for x in css[5:-1].split(","))
        return QColor(int(r), int(g), int(b), int(round(a * 255)))
    return QColor(css)


def load_fonts() -> bool:
    """Register the bundled fonts. Returns False if any could not be loaded."""
    from PySide6.QtGui import QFontDatabase

    ok = True
    # the realistic themes read in the system's own UI face; load it by file so it is
    # found everywhere (it is not bundled), else fall back to the bundled Nunito
    import os

    windir = os.environ.get("WINDIR", r"C:\Windows")
    for f in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):
        path = os.path.join(windir, "Fonts", f)
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)
    for t in THEMES.values():
        if t.body not in QFontDatabase.families():
            t.body = "Nunito"
    global BODY
    BODY = current.body
    for f in ("LilitaOne-Regular.ttf", "Nunito-Regular.ttf", "Nunito-Bold.ttf", "Bungee-Regular.ttf",
              "IMFellEnglish-Regular.ttf", "LuckiestGuy-Regular.ttf"):
        if QFontDatabase.addApplicationFont(str(FONT_DIR / f)) < 0:
            ok = False
    return ok


def display_font(pt: float):
    from PySide6.QtGui import QFont

    f = QFont(DISPLAY)
    f.setPointSizeF(pt)
    f.setStyleStrategy(QFont.PreferAntialias)
    return f


def body_font(pt: float, bold: bool = False):
    from PySide6.QtGui import QFont

    f = QFont(BODY)
    f.setPointSizeF(pt)
    f.setBold(bold)
    return f


def arrow_path() -> str:
    """The combo-box chevron, drawn in the theme's muted colour."""
    import tempfile

    p = Path(tempfile.gettempdir()) / f"skyportal-arrow-{current.key}.svg"
    try:
        p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="8" viewBox="0 0 12 8">'
                     f'<path d="M1 1.2 6 6.6 11 1.2" fill="none" stroke="{current.muted}" stroke-width="2" '
                     'stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
    except OSError:  # read-only install (e.g. inside the exe): use the bundled one
        return (FONT_DIR / "arrow.svg").as_posix()
    return p.as_posix()


def stylesheet() -> str:
    t = current
    bw = t.border_w
    hover = "rgba(255,255,255,0.06)" if t.dark else "rgba(20,20,40,0.05)"
    press = "rgba(255,255,255,0.10)" if t.dark else "rgba(20,20,40,0.09)"
    disabled = "#5c6580" if t.dark else "#9aa0ae"
    arrow = arrow_path()
    return f"""
* {{ font-family: "{t.body}", "Segoe UI", sans-serif; font-size: 10.5pt; color: {t.text}; }}
QMainWindow {{ background: {t.ground}; }}
QDialog, QMessageBox, QInputDialog {{ background: {t.surface}; }}
QToolTip {{ background: {t.raised}; color: {t.text}; border: 1px solid {t.line_strong}; padding: 6px 9px; border-radius: {t.r_sm}px; }}

QFrame#panel, QFrame#figureBar {{ background: {t.surface}; border: {bw}px solid {t.surface_border}; border-radius: {t.r_lg}px; }}
QFrame#topbar {{ background: {t.header}; border: none; border-bottom: {bw}px solid {t.line}; }}
QFrame#topbar QLabel#wordmark {{ color: {t.header_text}; }}
QFrame#topbar QLabel#tagline {{ color: {t.header_text}; }}
QFrame#activity {{ background: {t.header}; border-top: 1px solid {t.line}; }}

QLabel#wordmark {{ font-family: "{t.display}"; font-size: {t.wordmark_pt}pt; color: {t.heading}; }}
QLabel#tagline {{ font-size: 10pt; }}
QLabel#subtitle, QLabel#hint, QLabel#count {{ color: {t.muted}; font-size: 10pt; }}
QLabel#stageHint {{ color: {t.heading}; font-size: 10pt; }}
QLabel#sectionTitle, QLabel#stageTitle, QLabel#figName {{ font-family: "{t.display}"; font-size: {t.display_pt}pt; color: {t.heading}; }}
QLabel#statValue {{ font-size: 12pt; font-weight: 700; color: {t.text}; }}
QLabel#statLabel {{ color: {t.muted}; font-size: 10pt; }}
QLabel#emptyState {{ color: {t.muted}; font-size: 10.5pt; padding: 20px; }}

QPushButton, QToolButton#more {{
  background: {"transparent" if t.dark else t.surface}; border: {bw}px solid {t.line_strong}; border-radius: {t.r_sm}px;
  padding: 6px 16px; min-height: 22px; font-weight: 700;
}}
QPushButton:hover, QToolButton#more:hover {{ background: {hover}; }}
QPushButton:pressed, QToolButton#more:pressed {{ background: {press}; }}
QPushButton:disabled {{ color: {disabled}; border-color: {t.line}; }}
QPushButton#primary {{ background: {t.accent}; color: {t.accent_ink}; border: {bw}px solid {t.accent if bw == 1 else t.accent_ink}; }}
QPushButton#primary:hover {{ background: {t.accent_hi}; }}
QPushButton#primary:pressed {{ background: {t.accent_press}; }}

QPushButton#iconChip {{
  background: {"transparent" if t.dark else t.surface}; border: 1px solid {t.line}; border-radius: {t.r_sm}px;
  padding: 2px; min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px;
}}
QPushButton#iconChip:hover {{ background: {hover}; border-color: {t.line_strong}; }}
QPushButton#iconChip:checked {{ background: {t.raised}; border: 2px solid {t.accent if t.dark else t.text}; }}
QPushButton#segmentLeft, QPushButton#segmentRight {{
  background: {"transparent" if t.dark else t.surface}; border: 1px solid {t.line_strong}; padding: 7px 10px;
  font-weight: 700; color: {t.muted};
}}
QPushButton#segmentLeft {{ border-top-left-radius: {t.r_md}px; border-bottom-left-radius: {t.r_md}px; border-right: none; }}
QPushButton#segmentRight {{ border-top-right-radius: {t.r_md}px; border-bottom-right-radius: {t.r_md}px; }}
QPushButton#segmentLeft:hover, QPushButton#segmentRight:hover {{ background: {hover}; color: {t.text}; }}
QPushButton#segmentLeft:checked, QPushButton#segmentRight:checked {{
  background: {t.raised}; color: {t.text}; border-color: {t.accent if t.dark else t.text};
}}

QToolButton {{ background: transparent; border: none; border-radius: {t.r_sm}px; padding: 6px 8px; font-weight: 700; }}
QToolButton:hover {{ background: {hover}; }}
QFrame#topbar QToolButton:hover {{ background: {"rgba(255,255,255,0.10)" if t.header != t.surface else hover}; }}
QToolButton#activityToggle {{ color: {t.muted}; }}
QToolButton#activityToggle:hover {{ color: {t.text}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QToolButton#connection {{ background: {t.well if not t.dark else "transparent"}; border: {bw}px solid {t.line_strong}; border-radius: {t.r_md}px; }}
QToolButton#connection:hover {{ background: {t.raised}; }}

QLineEdit, QComboBox, QSpinBox {{
  background: {t.well}; border: {bw}px solid {t.line_strong}; border-radius: {t.r_sm}px; padding: 6px 11px;
  selection-background-color: {t.accent}; selection-color: {t.accent_ink};
}}
QLineEdit:focus, QComboBox:focus, QComboBox:on {{ border: {max(bw, 1)}px solid {t.accent if t.dark else t.text}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{arrow}"); width: 12px; height: 8px; margin-right: 10px; }}
QComboBox QAbstractItemView {{ background: {t.raised}; border: 1px solid {t.line_strong}; padding: 4px;
                               selection-background-color: {hover}; selection-color: {t.text}; outline: none; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {disabled}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: {min(4, t.r_sm)}px; border: {bw}px solid {t.line_strong}; background: {t.well}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border: {bw}px solid {t.accent if bw == 1 else t.accent_ink}; }}
QRadioButton {{ spacing: 8px; }}
QRadioButton::indicator {{ width: 15px; height: 15px; border-radius: 8px; border: 1px solid {t.line_strong}; background: {t.well}; }}
QRadioButton::indicator:checked {{ background: {t.accent}; border: 4px solid {t.well}; }}

QListView {{ background: transparent; border: none; outline: none; }}
QPlainTextEdit {{
  background: {t.well}; border: 1px solid {t.line}; border-radius: {t.r_md}px; padding: 4px;
  font-family: "Cascadia Mono", "Consolas", monospace; font-size: 9pt; color: {t.text};
  selection-background-color: {t.accent}; selection-color: {t.accent_ink};
}}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {t.line_strong}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenu {{ background: {t.raised}; border: 1px solid {t.line_strong}; border-radius: {t.r_md}px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: {min(6, t.r_sm)}px; color: {t.text}; }}
QMenu::item:selected {{ background: {hover}; }}
QMenu::item:disabled {{ color: {t.muted}; }}
QMenu::separator {{ height: 1px; background: {t.line}; margin: 5px 8px; }}
QMenu::indicator {{ width: 8px; height: 8px; margin-left: 6px; border-radius: 4px; }}
QMenu::indicator:checked {{ background: {t.accent if t.dark else t.text}; }}
"""


STYLESHEET = stylesheet()
