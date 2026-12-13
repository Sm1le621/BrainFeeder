"""image://icon/<name>/<rrggbb> — SVG icons recoloured on the fly (needed for the dark theme).

Icons in qml/icons are drawn with the stroke colours #2E2E38 / #6E6E7C; those are replaced by the
requested colour. Multicolour icons (e.g. google.svg) keep their own colours.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer

from brainfeeder import config

_BASE_COLOURS = ("#2E2E38", "#6E6E7C")
_DEFAULT_PX = 64


@lru_cache(maxsize=64)
def _svg_text(name: str) -> str:
    path = config.QML_DIR / "icons" / f"{name}.svg"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def recolour(svg: str, colour: str) -> str:
    for base in _BASE_COLOURS:
        svg = svg.replace(base, colour).replace(base.lower(), colour)
    return svg


class IconProvider(QQuickImageProvider):
    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Pixmap)

    def requestPixmap(self, id_: str, size: QSize, requested: QSize) -> QPixmap:  # noqa: N802 - Qt API
        name, _, colour = id_.partition("/")
        colour = "#" + colour.lstrip("#")[-6:] if colour else _BASE_COLOURS[0]
        w = requested.width() if requested.width() > 0 else _DEFAULT_PX
        h = requested.height() if requested.height() > 0 else _DEFAULT_PX
        pixmap = QPixmap(w, h)
        pixmap.fill(Qt.GlobalColor.transparent)
        svg = _svg_text(name)
        if svg:
            renderer = QSvgRenderer(QByteArray(recolour(svg, colour).encode()))
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            renderer.render(painter, QRectF(0, 0, w, h))
            painter.end()
        if size is not None:
            size.setWidth(w)
            size.setHeight(h)
        return pixmap
