"""Generate the Iris Transcode app icon (PNG, ICO, ICNS) with Qt — no external artwork needed.

Usage:  python scripts/make_icon.py
Writes src/iris_transcode/assets/icon.png (runtime window icon) and packaging/icons/iris-transcode.{png,ico,icns}.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

ROOT = Path(__file__).resolve().parents[1]


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 256.0

    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor("#6f9bff"))
    grad.setColorAt(1, QColor("#3b5bdb"))
    p.setBrush(grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 56 * s, 56 * s)

    # play triangle
    tri = QPainterPath()
    tri.moveTo(QPointF(96 * s, 64 * s))
    tri.lineTo(QPointF(176 * s, 112 * s))
    tri.lineTo(QPointF(96 * s, 160 * s))
    tri.closeSubpath()
    p.setBrush(QColor("#ffffff"))
    p.drawPath(tri)

    # progress/download bar
    pen = QPen(QColor("#ffffff"), 16 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(72 * s, 200 * s), QPointF(184 * s, 200 * s))
    p.end()
    return img


def main() -> int:
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    assets = ROOT / "src" / "iris_transcode" / "assets"
    icons = ROOT / "packaging" / "icons"
    assets.mkdir(parents=True, exist_ok=True)
    icons.mkdir(parents=True, exist_ok=True)

    big = render(1024)
    render(256).save(str(assets / "icon.png"))
    big.save(str(icons / "iris-transcode.png"))
    # Qt's ICO writer stores one image; 256 px is what Windows Explorer uses at large sizes.
    if not render(256).save(str(icons / "iris-transcode.ico"), "ICO"):
        print("aviso: não foi possível gerar .ico", file=sys.stderr)
    if not big.save(str(icons / "iris-transcode.icns"), "ICNS"):
        print("aviso: não foi possível gerar .icns (o build macOS usa o .png)", file=sys.stderr)
    print(f"ícones gerados em {icons} e {assets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
