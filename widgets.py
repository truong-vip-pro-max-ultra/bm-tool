"""Các thành phần giao diện dùng lại: thẻ, chip trạng thái, ô nhật ký, hộp thoại.

Icon của mọi widget tạo qua module này được đăng ký để :func:`retint_all` tô lại
màu khi người dùng đổi tông sáng/tối — không cần khởi động lại ứng dụng.
"""

from __future__ import annotations

import html
import time
import weakref
from typing import Iterable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import icons
import theme

LEVEL_COLOR = {
    "info": "text_dim",
    "ok": "success",
    "warn": "warning",
    "error": "danger",
}


# --------------------------------------------------------------------------- #
# Đăng ký icon để tô lại khi đổi tông màu
# --------------------------------------------------------------------------- #

_TINTABLE: list[tuple[weakref.ref, dict]] = []


def _register(widget: QWidget, spec: dict) -> None:
    _apply_tint(widget, spec)
    _TINTABLE.append((weakref.ref(widget), spec))


def _apply_tint(widget: QWidget, spec: dict) -> None:
    colors = theme.COLORS
    kind = spec["type"]

    if kind == "button":
        style = spec.get("style", "")
        color = {
            "Primary": "#FFFFFF",
            "Danger": colors["danger"],
            "Ghost": colors["text_dim"],
        }.get(style, colors["text"])
        widget.setIcon(icons.icon(spec["name"], color, spec["size"]))
    elif kind == "icon_button":
        widget.setIcon(icons.icon(spec["name"], colors[spec.get("role", "text_dim")], spec["size"]))
    elif kind == "pixmap":
        pixmap = icons.pixmap_for(spec["name"], colors[spec.get("role", "text")], spec["size"])
        if pixmap:
            widget.setPixmap(pixmap)
    elif kind == "action":
        spec["action"].setIcon(
            icons.icon(spec["name"], colors[spec.get("role", "text_faint")], spec["size"])
        )
    elif kind == "self":
        widget.refresh_theme()


def retint_all() -> None:
    """Tô lại toàn bộ icon đã đăng ký theo palette hiện hành."""
    alive: list[tuple[weakref.ref, dict]] = []
    for ref, spec in _TINTABLE:
        widget = ref()
        if widget is None:
            continue
        try:
            _apply_tint(widget, spec)
        except RuntimeError:  # đối tượng C++ đã bị huỷ
            continue
        alive.append((ref, spec))
    _TINTABLE[:] = alive


# --------------------------------------------------------------------------- #
# Thành phần cơ bản
# --------------------------------------------------------------------------- #

def button(text: str = "", icon_name: str = "", kind: str = "", tooltip: str = "") -> QPushButton:
    """Nút chuẩn của app. ``kind``: ``''`` · ``Primary`` · ``Danger`` · ``Ghost``."""
    widget = QPushButton(f"  {text}" if text and icon_name else text)
    if kind:
        widget.setObjectName(kind)
    widget.setCursor(Qt.PointingHandCursor)
    widget.setMinimumHeight(36)
    if tooltip:
        widget.setToolTip(tooltip)
    if icon_name:
        widget.setIconSize(QSize(17, 17))
        _register(widget, {"type": "button", "name": icon_name, "style": kind, "size": 17})
    return widget


def icon_button(icon_name: str, tooltip: str = "", size: int = 18, role: str = "text_dim") -> QPushButton:
    widget = QPushButton()
    widget.setObjectName("IconOnly")
    widget.setIconSize(QSize(size, size))
    widget.setFixedSize(QSize(size + 16, size + 16))
    widget.setToolTip(tooltip)
    widget.setCursor(Qt.PointingHandCursor)
    _register(widget, {"type": "icon_button", "name": icon_name, "size": size, "role": role})
    return widget


def glyph(icon_name: str, role: str = "accent", size: int = 18) -> QLabel:
    """Nhãn chỉ chứa icon."""
    label = QLabel()
    label.setFixedSize(QSize(size, size))
    label.setScaledContents(True)
    _register(label, {"type": "pixmap", "name": icon_name, "role": role, "size": size})
    return label


def section_label(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setObjectName("SectionLabel")
    return label


def hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Hint")
    label.setWordWrap(True)
    return label


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFrameShape(QFrame.HLine)
    line.setFixedHeight(1)
    return line


def search_box(placeholder: str = "Tìm kiếm...") -> QLineEdit:
    field = QLineEdit()
    field.setPlaceholderText(placeholder)
    field.setClearButtonEnabled(True)
    field.setMinimumHeight(36)
    action = QAction(field)
    field.addAction(action, QLineEdit.LeadingPosition)
    _register(field, {"type": "action", "name": "search", "action": action, "size": 16})
    return field


class Card(QFrame):
    """Khung nội dung bo góc có tiêu đề; thêm widget con qua ``add()``."""

    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        icon_name: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 18)
        outer.setSpacing(12)

        self.header = QHBoxLayout()
        self.header.setSpacing(10)

        if icon_name:
            self.header.addWidget(glyph(icon_name, "accent", 18), 0, Qt.AlignTop)

        if title or subtitle:
            titles = QVBoxLayout()
            titles.setSpacing(2)
            if title:
                label = QLabel(title)
                label.setObjectName("CardTitle")
                titles.addWidget(label)
            if subtitle:
                sub = QLabel(subtitle)
                sub.setObjectName("CardSubtitle")
                sub.setWordWrap(True)
                titles.addWidget(sub)
            self.header.addLayout(titles, 1)
        else:
            self.header.addStretch(1)

        outer.addLayout(self.header)

        self.body = QVBoxLayout()
        self.body.setSpacing(11)
        outer.addLayout(self.body, 1)

    def add_header_widget(self, widget: QWidget) -> None:
        self.header.addWidget(widget)

    def add(self, item) -> None:
        if isinstance(item, QWidget):
            self.body.addWidget(item)
        else:
            self.body.addLayout(item)


class SegmentedControl(QFrame):
    """Dải nút chọn-một kiểu tab — gọn hơn nhóm radio, hợp với cột hẹp."""

    changed = Signal(int)

    def __init__(self, options: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Segmented")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for index, text in enumerate(options):
            segment = QPushButton(text)
            segment.setObjectName("Segment")
            segment.setCheckable(True)
            segment.setCursor(Qt.PointingHandCursor)
            segment.setMinimumHeight(30)
            self.group.addButton(segment, index)
            layout.addWidget(segment, 1)

        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self.changed.emit)

    def current_index(self) -> int:
        return self.group.checkedId()

    def set_current_index(self, index: int) -> None:
        button = self.group.button(index)
        if button:
            button.setChecked(True)


class StatBox(QFrame):
    """Ô số liệu nhỏ: giá trị lớn + nhãn."""

    def __init__(self, label: str, value: str = "0", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatBox")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(1)

        self.value_label = QLabel(value)
        self.value_label.setObjectName("StatValue")
        self.text_label = QLabel(label.upper())
        self.text_label.setObjectName("StatLabel")

        layout.addWidget(self.value_label)
        layout.addWidget(self.text_label)

    def set_value(self, value) -> None:
        self.value_label.setText(str(value))


class StatusChip(QLabel):
    """Chip hiển thị trạng thái kết nối / tiến trình."""

    def __init__(self, text: str = "Chưa kết nối", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatusChip")
        self.setAlignment(Qt.AlignCenter)
        self._text = text
        self._kind = "idle"
        self.refresh_theme()
        _register(self, {"type": "self"})

    def set_state(self, text: str, kind: str = "idle") -> None:
        self._text = text
        self._kind = kind
        self.refresh_theme()

    def refresh_theme(self) -> None:
        colors = theme.COLORS
        accent = {
            "idle": colors["text_dim"],
            "busy": colors["warning"],
            "ok": colors["success"],
            "error": colors["danger"],
        }.get(self._kind, colors["text_dim"])
        border = colors["border"] if self._kind == "idle" else accent

        self.setText(f"●  {self._text}")
        self.setStyleSheet(
            f"#StatusChip {{ color: {accent}; background: {colors['surface_alt']};"
            f" border: 1px solid {border}; }}"
        )


class LogPanel(QWidget):
    """Ô nhật ký có tô màu theo mức độ."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(6)
        header.addWidget(section_label("Nhật ký hoạt động"))
        header.addStretch(1)

        self.copy_button = icon_button("copy", "Sao chép nhật ký", 16)
        self.clear_button = icon_button("trash", "Xoá nhật ký", 16)
        header.addWidget(self.copy_button)
        header.addWidget(self.clear_button)
        layout.addLayout(header)

        self.view = QPlainTextEdit()
        self.view.setObjectName("LogView")
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(4000)
        self.view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.view, 1)

        self.copy_button.clicked.connect(self._copy)
        self.clear_button.clicked.connect(self.view.clear)

    def append(self, message: str, level: str = "info") -> None:
        colors = theme.COLORS
        color = colors[LEVEL_COLOR.get(level, "text_dim")]
        stamp = time.strftime("%H:%M:%S")
        self.view.appendHtml(
            f'<span style="color:{colors["text_faint"]}">{stamp}</span>&nbsp;&nbsp;'
            f'<span style="color:{color}">{html.escape(message)}</span>'
        )
        scrollbar = self.view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.view.toPlainText())
        self.append("Đã sao chép nhật ký vào clipboard.", "ok")


# --------------------------------------------------------------------------- #
# Hộp thoại
# --------------------------------------------------------------------------- #

class PageIdsDialog(QDialog):
    """Sửa danh sách ID page của một nhóm — mỗi dòng một ID."""

    def __init__(
        self,
        group_name: str,
        page_ids: Iterable[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Danh sách page · {group_name}")
        self.setMinimumSize(460, 520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(11)

        title = QLabel(group_name)
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        layout.addWidget(hint("Mỗi dòng một ID page — có thể dán thẳng từ Excel."))

        self.editor = QPlainTextEdit("\n".join(page_ids))
        self.editor.setPlaceholderText("100012345678901\n100098765432109")
        layout.addWidget(self.editor, 1)

        self.counter = hint("")
        layout.addWidget(self.counter)
        self.editor.textChanged.connect(self._update_counter)
        self._update_counter()

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        save = buttons.button(QDialogButtonBox.Save)
        save.setText("Lưu")
        save.setObjectName("Primary")
        buttons.button(QDialogButtonBox.Cancel).setText("Huỷ")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_counter(self) -> None:
        self.counter.setText(f"{len(self.page_ids())} ID hợp lệ")

    def page_ids(self) -> list[str]:
        import app as fb

        return fb.parse_page_ids(self.editor.toPlainText())


class ConfirmDialog(QDialog):
    """Hộp thoại xác nhận cho hành động ảnh hưởng tới dữ liệu thật."""

    def __init__(
        self,
        title: str,
        message: str,
        confirm_text: str = "Xác nhận",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 18)
        layout.setSpacing(16)

        row = QHBoxLayout()
        row.setSpacing(13)
        row.addWidget(glyph("alert", "warning", 26), 0, Qt.AlignTop)

        text = QLabel(message)
        text.setWordWrap(True)
        row.addWidget(text, 1)
        layout.addLayout(row)

        actions = QHBoxLayout()
        actions.addStretch(1)
        cancel = button("Huỷ")
        confirm = button(confirm_text, "check", "Primary")
        cancel.clicked.connect(self.reject)
        confirm.clicked.connect(self.accept)
        confirm.setDefault(True)
        actions.addWidget(cancel)
        actions.addWidget(confirm)
        layout.addLayout(actions)


# --------------------------------------------------------------------------- #
# Tiện ích bảng
# --------------------------------------------------------------------------- #

def configure_table(table, stretch_column: int = 1) -> None:
    """Cấu hình chung: chọn theo dòng, ẩn header dọc, cột cuối co giãn."""
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.ExtendedSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(38)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    table.horizontalHeader().setSectionResizeMode(stretch_column, QHeaderView.Stretch)


def dim_color() -> QColor:
    return QColor(theme.COLORS["text_dim"])
