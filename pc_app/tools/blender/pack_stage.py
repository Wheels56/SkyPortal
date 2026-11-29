"""Trim each rendered platform mask (as an 8-bit greyscale PNG) and front picture to its
portal's area, and record where they sit in stage.json. Run after render_stage.py.

    python tools/blender/pack_stage.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

STAGE = Path(__file__).resolve().parents[2] / "skyportal" / "ui" / "stage"


def _alpha8(img: QImage) -> QImage:
    out = QImage(img.width(), img.height(), QImage.Format_Grayscale8)
    for y in range(img.height()):
        for x in range(img.width()):
            a = img.pixelColor(x, y).alpha()
            out.setPixel(x, y, (a << 16) | (a << 8) | a)
    return out


def main() -> int:
    """Each portal has its own shot: the main one keeps the plain names, the small portal's are
    prefixed "gear-"."""
    QApplication.instance() or QApplication([])
    info = json.loads((STAGE / "stage.json").read_text(encoding="utf-8"))
    for prefix, part in (("", info), ("gear-", info.get("gear"))):
        if part is None:
            continue
        x0, y0, x1, y1 = part["portal_bounds"]
        mask_file = STAGE / f"{prefix}platform-mask.png"
        mask = QImage(str(mask_file)).convertToFormat(QImage.Format_ARGB32)
        if mask.width() == part["size"][0]:  # not packed yet
            pad = 24
            rect = QRect(int(x0) - pad, int(y0) - pad, int(x1 - x0) + 2 * pad, int(y1 - y0) + 2 * pad)
            _alpha8(mask.copy(rect)).save(str(mask_file))
            part["mask_rect"] = [rect.x(), rect.y(), rect.width(), rect.height()]
        fpad = 60
        front = QRect(int(x0) - fpad, int(y0) - fpad, int(x1 - x0) + 2 * fpad, int(y1 - y0) + 2 * fpad)
        for tod in ("day", "night"):
            f = STAGE / f"{prefix}portal-front-{tod}.png"
            img = QImage(str(f))
            if not img.isNull() and img.width() == part["size"][0]:
                img.copy(front).save(str(f))
        part["front_rect"] = [front.x(), front.y(), front.width(), front.height()]
    (STAGE / "stage.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print(info.get("mask_rect"), info.get("gear", {}).get("mask_rect"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
