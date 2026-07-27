"""Bảng màu + stylesheet cho toàn ứng dụng.

QSS được sinh từ một dict màu duy nhất nên đổi tông sáng/tối chỉ là đổi palette,
không phải sửa style ở nhiều chỗ.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

DARK = {
    "bg": "#0E1320",
    "sidebar": "#121828",
    "surface": "#171E30",
    "surface_alt": "#1D2639",
    "hover": "#222C42",
    "border": "#2A3550",
    "text": "#E8EDF7",
    "text_dim": "#8E9BB5",
    "text_faint": "#66738D",
    "accent": "#5B8CFF",
    "accent_hover": "#6F9BFF",
    "accent_press": "#4A79E8",
    "accent_soft": "#1B2A4D",
    "success": "#3DD68C",
    "warning": "#F5B942",
    "danger": "#FF6B6B",
    "danger_hover": "#FF8585",
    "shadow": "#080B14",
}

LIGHT = {
    "bg": "#F4F6FB",
    "sidebar": "#FFFFFF",
    "surface": "#FFFFFF",
    "surface_alt": "#F7F9FD",
    "hover": "#EDF1F9",
    "border": "#DDE3EE",
    "text": "#1B2437",
    "text_dim": "#5A6784",
    "text_faint": "#8B98B0",
    "accent": "#3B76F6",
    "accent_hover": "#5288F8",
    "accent_press": "#2A62DC",
    "accent_soft": "#E7EFFF",
    "success": "#16A46B",
    "warning": "#C98207",
    "danger": "#E24A4A",
    "danger_hover": "#EE6060",
    "shadow": "#C9D2E3",
}

PALETTES = {"dark": DARK, "light": LIGHT}

#: Palette đang áp dụng — widget đọc để tô màu icon cho khớp giao diện.
COLORS: dict = dict(DARK)

FONT_STACK = '"Segoe UI Variable", "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif'
MONO_STACK = '"Cascadia Mono", "JetBrains Mono", Consolas, "Courier New", monospace'


def palette_for(name: str) -> dict:
    return PALETTES.get(name, DARK)


def apply_theme(app: QApplication, name: str = "dark") -> dict:
    """Áp dụng palette + stylesheet cho toàn app, trả về dict màu đang dùng."""
    colors = palette_for(name)
    COLORS.clear()
    COLORS.update(colors)
    app.setStyle("Fusion")
    app.setPalette(_qpalette(colors))
    app.setStyleSheet(build_stylesheet(colors))
    return colors


def _qpalette(c: dict) -> QPalette:
    """QPalette nền tảng để các widget do Qt tự vẽ (popup, tooltip) không bị lệch màu."""
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(c["bg"]))
    palette.setColor(QPalette.WindowText, QColor(c["text"]))
    palette.setColor(QPalette.Base, QColor(c["surface"]))
    palette.setColor(QPalette.AlternateBase, QColor(c["surface_alt"]))
    palette.setColor(QPalette.Text, QColor(c["text"]))
    palette.setColor(QPalette.Button, QColor(c["surface"]))
    palette.setColor(QPalette.ButtonText, QColor(c["text"]))
    palette.setColor(QPalette.Highlight, QColor(c["accent"]))
    palette.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ToolTipBase, QColor(c["surface_alt"]))
    palette.setColor(QPalette.ToolTipText, QColor(c["text"]))
    palette.setColor(QPalette.PlaceholderText, QColor(c["text_faint"]))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(c["text_faint"]))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(c["text_faint"]))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(c["text_faint"]))
    return palette


def build_stylesheet(c: dict) -> str:
    """Sinh QSS. Cố ý KHÔNG đặt background cho ``QWidget`` chung để tránh
    các popup / viewport bị đè nền sai."""
    import icons  # import muộn: cần QApplication đã tồn tại mới vẽ được pixmap

    check_icon = icons.checkmark_file("#FFFFFF", 13)
    check_rule = f"image: url({check_icon});" if check_icon else ""

    return f"""
/* ---------- nền tảng ---------- */
* {{
    font-family: {FONT_STACK};
    font-size: 13px;
    outline: none;
}}
QWidget {{
    color: {c['text']};
}}
QMainWindow, QDialog {{
    background: {c['bg']};
}}
QToolTip {{
    background: {c['surface_alt']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 6px 9px;
}}

/* ---------- khung chứa ---------- */
#Sidebar {{
    background: {c['sidebar']};
    border-right: 1px solid {c['border']};
}}
#Header {{
    background: {c['sidebar']};
    border-bottom: 1px solid {c['border']};
}}
#Content {{
    background: {c['bg']};
}}
#Card {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 14px;
}}
#CardTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {c['text']};
}}
#CardSubtitle {{
    font-size: 12px;
    color: {c['text_dim']};
}}
#Divider {{
    background: {c['border']};
    max-height: 1px;
    border: none;
}}
#BrandName {{
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.3px;
    color: {c['text']};
}}
#BrandTag {{
    font-size: 11px;
    color: {c['text_faint']};
}}
#PageTitle {{
    font-size: 20px;
    font-weight: 700;
}}
#PageSubtitle {{
    font-size: 12.5px;
    color: {c['text_dim']};
}}
#SectionLabel {{
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.1px;
    color: {c['text_faint']};
}}
#Hint {{
    font-size: 11.5px;
    color: {c['text_faint']};
}}

/* ---------- điều hướng ---------- */
#NavButton {{
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13.5px;
    font-weight: 500;
    color: {c['text_dim']};
}}
#NavButton:hover {{
    background: {c['hover']};
    color: {c['text']};
}}
#NavButton:checked {{
    background: {c['accent_soft']};
    color: {c['accent']};
    font-weight: 600;
}}

/* ---------- nút ---------- */
QPushButton {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 9px;
    padding: 8px 16px;
    color: {c['text']};
    font-weight: 500;
}}
QPushButton:hover {{
    background: {c['hover']};
    border-color: {c['accent']};
}}
QPushButton:pressed {{
    background: {c['border']};
}}
QPushButton:disabled {{
    color: {c['text_faint']};
    border-color: {c['border']};
    background: {c['surface']};
}}
QPushButton#Primary {{
    background: {c['accent']};
    border: 1px solid {c['accent']};
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton#Primary:hover {{
    background: {c['accent_hover']};
    border-color: {c['accent_hover']};
}}
QPushButton#Primary:pressed {{
    background: {c['accent_press']};
}}
QPushButton#Primary:disabled {{
    background: {c['surface_alt']};
    border-color: {c['border']};
    color: {c['text_faint']};
}}
QPushButton#Danger {{
    background: transparent;
    border: 1px solid {c['danger']};
    color: {c['danger']};
    font-weight: 600;
}}
QPushButton#Danger:hover {{
    background: {c['danger']};
    color: #FFFFFF;
}}
QPushButton#Ghost {{
    background: transparent;
    border: 1px solid transparent;
    color: {c['text_dim']};
    padding: 6px 10px;
}}
QPushButton#Ghost:hover {{
    background: {c['hover']};
    color: {c['text']};
}}
QPushButton#IconOnly {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 7px;
}}
QPushButton#IconOnly:hover {{
    background: {c['hover']};
}}

/* ---------- dải nút chọn-một ---------- */
#Segmented {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 10px;
}}
QPushButton#Segment {{
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 6px 8px;
    font-size: 12.5px;
    font-weight: 500;
    color: {c['text_dim']};
}}
QPushButton#Segment:hover {{
    background: {c['hover']};
    color: {c['text']};
}}
QPushButton#Segment:checked {{
    background: {c['accent']};
    color: #FFFFFF;
    font-weight: 600;
}}

/* ---------- nhập liệu ---------- */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 9px;
    padding: 8px 11px;
    color: {c['text']};
    selection-background-color: {c['accent']};
    selection-color: #FFFFFF;
}}
QLineEdit:hover, QPlainTextEdit:hover, QSpinBox:hover,
QDoubleSpinBox:hover, QComboBox:hover {{
    border-color: {c['text_faint']};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: {c['accent']};
    background: {c['surface']};
}}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    color: {c['text_faint']};
    background: {c['surface']};
}}
QPlainTextEdit, QTextEdit {{
    padding: 10px 11px;
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
}}
QComboBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {c['text_dim']};
    width: 0;
    height: 0;
    margin-right: 10px;
}}
QComboBox QAbstractItemView {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 9px;
    padding: 4px;
    color: {c['text']};
    selection-background-color: {c['accent_soft']};
    selection-color: {c['accent']};
    outline: none;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    background: transparent;
    border: none;
    width: 16px;
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-bottom: 5px solid {c['text_dim']};
    margin-right: 6px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {c['text_dim']};
    margin-right: 6px;
}}

/* ---------- lựa chọn ---------- */
QCheckBox, QRadioButton {{
    spacing: 9px;
    color: {c['text']};
    padding: 3px 0;
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 17px;
    height: 17px;
    border: 1px solid {c['border']};
    background: {c['surface_alt']};
}}
QCheckBox::indicator {{ border-radius: 5px; }}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{
    border-color: {c['accent']};
}}
QCheckBox::indicator:checked {{
    background: {c['accent']};
    border-color: {c['accent']};
    {check_rule}
}}
QRadioButton::indicator:checked {{
    background: {c['surface_alt']};
    border: 5px solid {c['accent']};
}}

/* ---------- bảng ---------- */
QTableWidget, QTableView {{
    background: {c['surface']};
    alternate-background-color: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 11px;
    gridline-color: {c['border']};
    color: {c['text']};
    selection-background-color: {c['accent_soft']};
    selection-color: {c['text']};
}}
QTableWidget::item, QTableView::item {{
    padding: 7px 9px;
    border: none;
}}
QTableWidget::item:selected, QTableView::item:selected {{
    background: {c['accent_soft']};
    color: {c['text']};
}}
QHeaderView {{
    background: transparent;
}}
QHeaderView::section {{
    background: {c['surface_alt']};
    color: {c['text_dim']};
    border: none;
    border-bottom: 1px solid {c['border']};
    border-right: 1px solid {c['border']};
    padding: 9px;
    font-weight: 600;
    font-size: 12px;
}}
QHeaderView::section:last {{
    border-right: none;
}}
QTableCornerButton::section {{
    background: {c['surface_alt']};
    border: none;
    border-bottom: 1px solid {c['border']};
}}

/* ---------- thanh cuộn ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: 11px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['border']};
    border-radius: 5px;
    min-height: 34px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['text_faint']};
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 11px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {c['border']};
    border-radius: 5px;
    min-width: 34px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {c['text_faint']};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0; width: 0; border: none; background: none;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}

/* ---------- vùng cuộn (tránh lỗi nền trong suốt) ---------- */
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QAbstractScrollArea::corner {{
    background: transparent;
    border: none;
}}

/* ---------- tiến trình ---------- */
QProgressBar {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 7px;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: {c['accent']};
    border-radius: 6px;
}}

/* ---------- nhật ký ---------- */
#LogView {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 11px;
    font-family: {MONO_STACK};
    font-size: 12px;
    padding: 8px;
}}

/* ---------- chip trạng thái ---------- */
#StatusChip {{
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 11.5px;
    font-weight: 600;
    background: {c['surface_alt']};
    color: {c['text_dim']};
    border: 1px solid {c['border']};
}}
#StatBox {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 11px;
}}
#StatValue {{
    font-size: 21px;
    font-weight: 700;
    color: {c['text']};
}}
#StatLabel {{
    font-size: 11px;
    color: {c['text_dim']};
    letter-spacing: 0.4px;
}}

/* ---------- splitter ---------- */
QSplitter::handle {{
    background: transparent;
}}
QSplitter::handle:vertical {{
    height: 8px;
}}
QSplitter::handle:horizontal {{
    width: 8px;
}}

/* ---------- menu ---------- */
QMenu {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 5px;
}}
QMenu::item {{
    padding: 7px 22px 7px 14px;
    border-radius: 7px;
    color: {c['text']};
}}
QMenu::item:selected {{
    background: {c['accent_soft']};
    color: {c['accent']};
}}
"""
