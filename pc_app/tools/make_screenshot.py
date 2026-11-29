"""Render docs/screenshot.png: the app in demo mode with a few blank figures.

Uses only built-in artwork (never your own element images) and fresh blank
figures in a temporary folder, so the picture is safe to publish.

    python tools/make_screenshot.py [output.png] [theme] [players] [gear]

With "gear", a trap, a magic item and a vehicle go on the small portal, and the shot
shows the view panned across to it.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from skyportal import figures as F  # noqa: E402
from skyportal.controller import DEMO_PORT, Controller, Settings  # noqa: E402
from skyportal.ui import glyphs as G  # noqa: E402
from skyportal.ui import theme as T  # noqa: E402
from skyportal.ui.main_window import MainWindow  # noqa: E402

FIGURES = ["Spyro", "Eruptor", "Gill Grunt", "Stealth Elf", "Trigger Happy", "Bash", "Camo", "Cynder",
           "Chop Chop", "Drobot", "Boomer", "Dino-Rang"]
ON_PORTAL = ["Spyro", "Eruptor"]  # Player 1, Player 2
GEAR = [(215, 0x3005), (200, 0), (3223, 0x4000)]  # a fire trap, a magic item and a vehicle (small portal)


def pump(app, seconds: float, c: Controller) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        c.pump()
        app.processEvents()
        time.sleep(0.02)


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent.parent / "docs" / "screenshot.png"
    theme = sys.argv[2] if len(sys.argv) > 2 else T.DEFAULT
    players = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    gear = len(sys.argv) > 4 and sys.argv[4] == "gear"
    versions = sys.argv[5] if len(sys.argv) > 5 else ""  # a character whose versions to list
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    T.load_fonts()
    app.setFont(T.body_font(10.5))
    T.apply(theme)
    app.setStyleSheet(T.stylesheet())
    with tempfile.TemporaryDirectory() as td:
        settings = Settings(Path(td) / "settings.json")
        settings.data["element_icons"] = "builtin"
        settings.data["theme"] = theme
        c = Controller(settings)
        lib = Path(td) / "figures"
        lib.mkdir()
        c.set_library(lib)
        by_name = {}
        for info in F.all_figures():
            if info.name in FIGURES and info.game == "SpyrosAdv" and info.name not in by_name:
                by_name[info.name] = info
        for name in FIGURES:
            if name in by_name:
                c.create_figure(by_name[name], lib / f"{name}.sky")
        gear_files = []
        if gear:
            db = F.figure_db()
            for key in GEAR:
                info = db.get(key) or next(f for f in F.all_figures() if f.figure_id == key[0])
                path = lib / f"{info.name.replace(':', '')}.sky"
                c.create_figure(info, path)
                gear_files.append(path)
        c.refresh_library()
        G.set_element_images(None)
        w = MainWindow(c)
        w.resize(1280, 820)
        w.show()
        c.connect(DEMO_PORT)
        pump(app, 1.5, c)
        items = {it.info.name: it for it in c.library_items}
        for i, name in enumerate(ON_PORTAL[:players]):
            c.place(i, items[name].path)
        for k, path in enumerate(gear_files):
            c.place(2 + k, path)
        if gear:
            w.portal.pan_to("gear")
            pump(app, 1.2, c)
        pump(app, 4.0, c)
        w._select(2 if gear else 0)
        if versions:
            w.collection.owned_only.setChecked(False)
            w.collection.open_versions(versions)
        pump(app, 1.5, c)
        out.parent.mkdir(parents=True, exist_ok=True)
        w.grab().save(str(out))
        print(f"wrote {out}")
        c.disconnect()
        w.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
