"""Export the app's element glyph outlines (skyportal/ui/glyphs.py) as polygons for Blender.

Writes tools/blender/glyphs.json: {element: [[[x, y], ...], ...]} in -1..1, y up. Holes are
separate polygons (Blender fills 2D curves even-odd, so they come out as holes).

    python tools/blender/export_glyphs.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QPainterPathStroker  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from skyportal.ui import glyphs as G  # noqa: E402


def main() -> None:
    QApplication.instance() or QApplication([])
    S = 100.0  # flatten curves at a large size, so they come out smooth
    rect = QRectF(-S, -S, 2 * S, 2 * S)
    out = {}
    for el in G.ELEMENTS:
        path, stroke = G.element_path(el, rect)
        if stroke:  # a line glyph (Air): give its strokes a width
            st = QPainterPathStroker()
            st.setWidth(0.26 * S)
            st.setCapStyle(Qt.RoundCap)
            st.setJoinStyle(Qt.RoundJoin)
            path = st.createStroke(path)
        path = path.simplified()
        polys = []
        for poly in path.toSubpathPolygons():
            pts = [[round(p.x() / S, 4), round(-p.y() / S, 4)] for p in poly]
            if len(pts) > 2 and pts[0] == pts[-1]:
                pts.pop()
            area = 0.5 * abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])))
            if len(pts) > 2 and area > 0.004:  # drop slivers left over from unions
                polys.append(pts)
        out[el] = polys
    (HERE / "glyphs.json").write_text(json.dumps(out), encoding="utf-8")
    print({k: [len(p) for p in v] for k, v in out.items()})


if __name__ == "__main__":
    main()
