"""Sinh ``app.ico`` từ chính logo trong :mod:`icons` — chạy trước khi đóng gói.

Vẽ lại ``icons.app_icon`` ở nhiều kích thước rồi gộp vào một file .ico đa độ
phân giải, để icon trên taskbar / Explorer đều nét. Chạy: ``python make_icon.py``
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Vẽ pixmap không cần màn hình thật (chạy được cả trong CI / terminal).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

import icons  # noqa: E402
import theme  # noqa: E402

#: Các cỡ Windows dùng: 16 cho tab, 32/48 cho Explorer, 256 cho icon lớn.
SIZES = (16, 32, 48, 64, 128, 256)
OUTPUT = Path(__file__).with_name("app.ico")


def _png_bytes(size: int) -> bytes:
    """Render logo ở một kích thước và trả về PNG dạng bytes."""
    pixmap = icons.app_icon(theme.COLORS["accent"], size).pixmap(size, size)
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    pixmap.save(buffer, "PNG")
    return bytes(buffer.data())


def main() -> int:
    from io import BytesIO

    from PIL import Image

    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    frames = [Image.open(BytesIO(_png_bytes(size))).convert("RGBA") for size in SIZES]
    del app

    # Pillow tự nhúng mọi cỡ trong ``sizes`` lấy từ ảnh lớn nhất, nhưng ảnh vẽ
    # riêng từng cỡ sắc nét hơn -> truyền thẳng danh sách qua append_images.
    frames[-1].save(OUTPUT, format="ICO", sizes=[(s, s) for s in SIZES], append_images=frames[:-1])
    # Console Windows mặc định cp1252 -> in ASCII cho khỏi UnicodeEncodeError.
    print(f"OK: {OUTPUT} ({OUTPUT.stat().st_size} bytes, {len(SIZES)} sizes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
