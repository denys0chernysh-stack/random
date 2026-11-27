"""SVG line icons recoloured at runtime (needs PyQt6's bundled QtSvg)."""
from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from config.settings import resource_path

_cache = {}


def pixmap(name, size=22, color="#e8eef8"):
    key = (name, size, color)
    if key in _cache:
        return _cache[key]
    scale = 2  # crisp on HiDPI
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    try:
        with open(resource_path(f"assets/icons/{name}.svg"), "r", encoding="utf-8") as fh:
            svg = fh.read().replace("currentColor", color)
        r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r.render(p)
        p.end()
    except OSError:
        pass
    pm.setDevicePixelRatio(scale)
    _cache[key] = pm
    return pm


def icon(name, size=22, color="#e8eef8"):
    return QIcon(pixmap(name, size, color))
