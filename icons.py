"""Bộ icon dạng nét (stroke) vẽ từ SVG nội tuyến — không cần file ảnh ngoài.

Icon được tô màu theo tham số nên dùng lại được cho cả tông sáng lẫn tối.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

try:
    from PySide6.QtSvg import QSvgRenderer
except ImportError:  # QtSvg thiếu -> vẫn chạy, chỉ là không có icon
    QSvgRenderer = None  # type: ignore[assignment]


_STROKE = (
    'fill="none" stroke="{color}" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round"'
)

# Tập icon 24x24 theo phong cách nét mảnh, bo tròn.
PATHS: dict[str, str] = {
    "layers": '<path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 13 9 5 9-5"/>',
    "plus-circle": '<circle cx="12" cy="12" r="9"/><path d="M12 8.5v7M8.5 12h7"/>',
    "grid": (
        '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/>'
        '<rect x="13.5" y="3.5" width="7" height="7" rx="2"/>'
        '<rect x="3.5" y="13.5" width="7" height="7" rx="2"/>'
        '<rect x="13.5" y="13.5" width="7" height="7" rx="2"/>'
    ),
    "sliders": (
        '<path d="M5 21v-7M5 10V3M12 21v-9M12 8V3M19 21v-5M19 12V3"/>'
        '<path d="M2.5 14h5M9.5 8h5M16.5 16h5"/>'
    ),
    "key": (
        '<circle cx="7.5" cy="15.5" r="3.5"/>'
        '<path d="m10 13 8.5-8.5M16 7l2.5 2.5M13.5 9.5 16 12"/>'
    ),
    "refresh": (
        '<path d="M20.5 12a8.5 8.5 0 1 1-2.6-6.1"/>'
        '<path d="M20.5 4v5h-5"/>'
    ),
    "play": '<path d="M7.5 5.5v13l11-6.5-11-6.5Z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2.5"/>',
    "trash": (
        '<path d="M4 6.5h16M9.5 6.5V4.5A1 1 0 0 1 10.5 3.5h3a1 1 0 0 1 1 1v2"/>'
        '<path d="M6.5 6.5 7.5 20a1 1 0 0 0 1 1h7a1 1 0 0 0 1-1l1-13.5"/>'
        '<path d="M10 10.5v6M14 10.5v6"/>'
    ),
    "download": '<path d="M12 3.5v11M7.5 10.5 12 15l4.5-4.5"/><path d="M4 17v2.5h16V17"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7"/>',
    "check-circle": '<circle cx="12" cy="12" r="9"/><path d="m8 12.2 2.8 2.8L16 9.5"/>',
    "alert": (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M12 7.5v5.5"/><circle cx="12" cy="16.3" r="0.9" fill="{color}"/>'
    ),
    "info": (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M12 11v5.5"/><circle cx="12" cy="7.8" r="0.9" fill="{color}"/>'
    ),
    "terminal": '<path d="M5 7.5 9 12l-4 4.5"/><path d="M12 17h7"/>',
    "shuffle": (
        '<path d="M3.5 6.5h4l9 11h4M3.5 17.5h4l3-3.7M14 8.2l2.5-1.7h4"/>'
        '<path d="m18 3.5 2.5 3-2.5 3M18 14.5l2.5 3-2.5 3"/>'
    ),
    "wand": (
        '<path d="m4 20 10-10M13.5 5.5 15 4M18 8l1.5-1.5M16 3v-.5M20.5 11h.5"/>'
        '<path d="m13 7 4 4"/>'
    ),
    "edit": (
        '<path d="M12 20h8"/>'
        '<path d="M16.5 4.5a2.1 2.1 0 0 1 3 3L8 19l-4 1 1-4 11.5-11.5Z"/>'
    ),
    "copy": (
        '<rect x="9" y="9" width="11" height="11" rx="2.5"/>'
        '<path d="M5.5 15H5a1.5 1.5 0 0 1-1.5-1.5V5A1.5 1.5 0 0 1 5 3.5h8.5A1.5 1.5 0 0 1 15 5v.5"/>'
    ),
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2'
        'M5.2 5.2l1.4 1.4M17.4 17.4l1.4 1.4M18.8 5.2l-1.4 1.4M6.6 17.4l-1.4 1.4"/>'
    ),
    "moon": '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/>',
    "save": (
        '<path d="M4.5 5.5A1 1 0 0 1 5.5 4.5h10L19.5 8.5v10a1 1 0 0 1-1 1h-13a1 1 0 0 1-1-1Z"/>'
        '<path d="M8 4.5v5h7v-5M8 19.5v-5h8v5"/>'
    ),
    "users": (
        '<circle cx="9" cy="8" r="3.5"/>'
        '<path d="M2.5 20a6.5 6.5 0 0 1 13 0"/>'
        '<path d="M16 4.8a3.5 3.5 0 0 1 0 6.4M17.5 14.2A6.5 6.5 0 0 1 21.5 20"/>'
    ),
    "flag": '<path d="M5 21V4.5"/><path d="M5 5h11l-1.8 3.5L16 12H5"/>',
    "eye": (
        '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z"/>'
        '<circle cx="12" cy="12" r="3"/>'
    ),
    "eye-off": (
        '<path d="M9.9 5.9A9.6 9.6 0 0 1 12 5.5c6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-3.5 4.2'
        'M6.4 7.7A17 17 0 0 0 2.5 12S6 18.5 12 18.5a9.4 9.4 0 0 0 3.4-.6"/>'
        '<path d="M10 10a2.8 2.8 0 0 0 4 4M3.5 3.5l17 17"/>'
    ),
    "share": (
        '<circle cx="18" cy="5" r="2.8"/><circle cx="6" cy="12" r="2.8"/>'
        '<circle cx="18" cy="19" r="2.8"/>'
        '<path d="m8.5 10.6 7-4.2M8.5 13.4l7 4.2"/>'
    ),
    "link": (
        '<path d="M10 13.5a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1.2 1.2"/>'
        '<path d="M14 10.5a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1.2-1.2"/>'
    ),
}

_cache: dict[tuple[str, str, int], QIcon] = {}


def icon(name: str, color: str = "#E8EDF7", size: int = 20) -> QIcon:
    """Trả về :class:`QIcon` cho tên icon; tên lạ -> icon rỗng."""
    key = (name, color, size)
    if key in _cache:
        return _cache[key]

    pixmap = pixmap_for(name, color, size)
    result = QIcon(pixmap) if pixmap else QIcon()
    _cache[key] = result
    return result


def pixmap_for(name: str, color: str = "#E8EDF7", size: int = 20) -> QPixmap | None:
    """Render icon ra pixmap (đã nhân theo DPI logic 2x cho nét mịn)."""
    body = PATHS.get(name)
    if body is None or QSvgRenderer is None:
        return None

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'width="{size}" height="{size}" {_STROKE.format(color=color)}>'
        f"{body.format(color=color)}</svg>"
    )

    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    # Vẽ vào đúng khung pixmap. Phải render TRƯỚC khi gán devicePixelRatio: nếu gán
    # trước, QPainter co hệ toạ độ về size×size trong khi QSvgRenderer vẫn nhắm tới
    # viewport size*scale -> hình bị phóng gấp đôi và cắt mất 3/4.
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(
        painter, QRectF(0, 0, size * scale, size * scale)
    )
    painter.end()

    pixmap.setDevicePixelRatio(scale)
    return pixmap


def app_icon(accent: str = "#5B8CFF", size: int = 64) -> QIcon:
    """Logo ứng dụng: khối bo tròn màu nhấn + icon layers trắng bên trong."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(accent))
    painter.drawRoundedRect(0, 0, size, size, size * 0.28, size * 0.28)
    painter.end()

    glyph = pixmap_for("layers", "#FFFFFF", int(size * 0.58))
    if glyph:
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        offset = (size - glyph.width() / glyph.devicePixelRatio()) / 2
        painter.drawPixmap(int(offset), int(offset), glyph)
        painter.end()

    return QIcon(pixmap)


def checkmark_file(color: str = "#FFFFFF", size: int = 14) -> str:
    """Ghi dấu tick ra file PNG tạm để QSS ``image: url(...)`` dùng được.

    QSS không nhận data-URI, nên đây là cách gọn nhất để ô checkbox có dấu tick
    đúng màu theo từng tông giao diện.
    """
    target = Path(tempfile.gettempdir()) / f"bmtool_check_{color.lstrip('#')}_{size}.png"
    if not target.exists():
        pixmap = pixmap_for("check", color, size)
        if pixmap is None:
            return ""
        pixmap.save(str(target), "PNG")
    return target.as_posix()
