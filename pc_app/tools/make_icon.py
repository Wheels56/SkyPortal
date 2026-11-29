"""Render the SkyPortal logo (original artwork, drawn in code) to assets/skyportal.ico/.png."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from skyportal.ui.glyphs import draw_app_logo  # noqa: E402

app = QApplication([])
out = Path(__file__).resolve().parents[1] / "assets"
out.mkdir(exist_ok=True)
img = QImage(256, 256, QImage.Format_ARGB32)
img.fill(Qt.transparent)
p = QPainter(img)
draw_app_logo(p, QRectF(0, 0, 256, 256))
p.end()
img.save(str(out / "skyportal.png"))
from PIL import Image  # noqa: E402

Image.open(out / "skyportal.png").save(out / "skyportal.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", out / "skyportal.ico")
