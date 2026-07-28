"""Bốn trang chức năng: tạo nhóm & chia page, quản lý nhóm, BM đối tác, cài đặt."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import app as fb
import tasks
import widgets as w

#: Thứ tự các chế độ chia page, khớp với thứ tự nút trên SegmentedControl.
MODES = ("even", "fixed", "manual")

#: Nguồn lấy ID đối tác nhận page, khớp thứ tự nút trên SegmentedControl.
PARTNER_SOURCES = ("checked", "own_bm", "manual")

#: Nguồn lấy danh sách page đem chia, khớp thứ tự nút trên SegmentedControl.
PAGE_SOURCES = ("all", "manual")


class BasePage(QWidget):
    """Khung trang: tiêu đề, mô tả, vùng nội dung cuộn được."""

    title = ""
    subtitle = ""
    icon_name = ""

    def __init__(self, ctx: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 16)
        outer.setSpacing(16)

        head = QHBoxLayout()
        head.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        label = QLabel(self.title)
        label.setObjectName("PageTitle")
        titles.addWidget(label)
        if self.subtitle:
            sub = QLabel(self.subtitle)
            sub.setObjectName("PageSubtitle")
            titles.addWidget(sub)
        head.addLayout(titles)
        head.addStretch(1)
        self.head = head
        outer.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        # AsNeeded thay vì AlwaysOff: cửa sổ hẹp thì cuộn, không bao giờ cắt mất nút.
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        container = QWidget()
        container.setObjectName("Content")
        self.content = QVBoxLayout(container)
        self.content.setContentsMargins(0, 0, 6, 0)
        self.content.setSpacing(16)
        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

    # Trang con ghi đè để đồng bộ lại khi dữ liệu dùng chung (page / nhóm) đổi,
    # dù thay đổi đó do trang khác gây ra.
    def on_data_changed(self) -> None:
        pass


# --------------------------------------------------------------------------- #
# Trang 1 — Tạo nhóm & chia page
# --------------------------------------------------------------------------- #

class CreateGroupPage(BasePage):
    title = "Tạo nhóm & chia page"
    subtitle = "Tạo hàng loạt nhóm trong BM rồi phân bổ page vào từng nhóm."
    icon_name = "plus-circle"

    def __init__(self, ctx: Any, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self.plan: list[dict] = []

        self.content.addLayout(self._build_stats())

        columns = QHBoxLayout()
        columns.setSpacing(16)
        columns.addWidget(self._build_left_column(), 0)
        columns.addWidget(self._build_plan_card(), 1)
        self.content.addLayout(columns, 1)

        self._restore_from_config()
        self._sync_mode()

    # -- dựng giao diện ----------------------------------------------------- #
    def _build_stats(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)

        self.stat_pages = w.StatBox("Page trong BM")
        self.stat_groups = w.StatBox("Nhóm sẽ tạo")
        self.stat_assign = w.StatBox("Tổng lượt gán")
        self.stat_avg = w.StatBox("TB mỗi nhóm")
        for box in (self.stat_pages, self.stat_groups, self.stat_assign, self.stat_avg):
            row.addWidget(box, 1)

        self.load_pages_button = w.button("Tải page", "download", "Primary")
        self.load_pages_button.setToolTip("Tải toàn bộ Fanpage của BM đang chọn")
        self.load_pages_button.setMinimumHeight(62)
        self.load_pages_button.clicked.connect(self._load_pages)
        row.addWidget(self.load_pages_button, 0)
        return row

    def _build_left_column(self) -> QWidget:
        column = QWidget()
        column.setMinimumWidth(330)
        column.setMaximumWidth(400)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        card = w.Card("Thiết lập nhóm", icon_name="layers")

        preview = w.button(
            "Xem trước", "grid", "Primary", tooltip="Dựng bảng phân chia page vào các nhóm"
        )
        preview.clicked.connect(self._build_preview)
        card.add_header_widget(preview)

        # --- Tên các nhóm ---
        generator = QHBoxLayout()
        generator.setSpacing(8)
        self.prefix_input = QLineEdit()
        self.prefix_input.setPlaceholderText("Tiền tố, vd: A")
        self.count_input = QSpinBox()
        self.count_input.setRange(1, 500)
        self.count_input.setPrefix("× ")
        self.count_input.setFixedWidth(74)
        generate = w.button("Sinh nhanh", "wand", tooltip="Tạo tên theo tiền tố + số thứ tự")
        generate.clicked.connect(self._generate_names)
        generator.addWidget(self.prefix_input, 1)
        generator.addWidget(self.count_input)
        generator.addWidget(generate)
        card.add(generator)

        self.names_input = QPlainTextEdit()
        self.names_input.setPlaceholderText("Mỗi dòng một tên nhóm\nA1\nA2\nA3")
        self.names_input.setMinimumHeight(92)
        self.names_input.setMaximumHeight(124)  # không cho ô tự giãn đẩy thẻ dài ra
        self.names_input.textChanged.connect(self._update_stats)
        card.add(self.names_input)

        self.existing_hint = w.hint("")
        self.existing_hint.setVisible(False)
        card.add(self.existing_hint)

        # --- Cách chia page ---
        card.add(w.divider())

        self.mode_control = w.SegmentedControl(["Chia đều", "Số lượng", "Thủ công"])
        self.mode_control.changed.connect(lambda *_: self._sync_mode())
        card.add(self.mode_control)

        self.mode_hint = w.hint("")
        card.add(self.mode_hint)

        fixed_row = QHBoxLayout()
        fixed_row.setSpacing(8)
        self.per_group_label = QLabel("Page mỗi nhóm")
        self.per_group_input = QSpinBox()
        self.per_group_input.setRange(1, 100000)
        self.per_group_input.setFixedWidth(96)
        fixed_row.addWidget(self.per_group_label)
        fixed_row.addWidget(self.per_group_input)
        fixed_row.addStretch(1)
        card.add(fixed_row)

        self.allow_duplicate_check = QCheckBox("Cho phép trùng page")
        self.allow_duplicate_check.setToolTip(
            "Khi hết page sẽ quay vòng lại từ đầu, các nhóm có thể chứa page giống nhau."
        )
        self.shuffle_check = QCheckBox("Xáo trộn")
        self.shuffle_check.setToolTip("Xáo trộn thứ tự page trước khi chia vào các nhóm.")
        checks = QHBoxLayout()
        checks.setSpacing(12)
        checks.addWidget(self.allow_duplicate_check)
        checks.addWidget(self.shuffle_check)
        checks.addStretch(1)
        card.add(checks)

        layout.addWidget(card)
        layout.addStretch(1)
        return column

    def _build_plan_card(self) -> QWidget:
        card = w.Card(
            "Bảng phân chia",
            "Nhấn đúp vào dòng để sửa tên hoặc danh sách page.",
            "grid",
        )

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        edit_pages = w.button("Sửa page", "edit", tooltip="Sửa danh sách ID page của nhóm đang chọn")
        remove_row = w.button("Xoá dòng", "trash")
        clear_all = w.button("Xoá hết", "", "Ghost")
        edit_pages.clicked.connect(self._edit_selected_pages)
        remove_row.clicked.connect(self._remove_selected_rows)
        clear_all.clicked.connect(self._clear_plan)
        toolbar.addWidget(edit_pages)
        toolbar.addWidget(remove_row)
        toolbar.addWidget(clear_all)
        toolbar.addStretch(1)
        card.add(toolbar)

        self.start_button = w.button("Bắt đầu tạo nhóm", "play", "Primary")
        self.start_button.clicked.connect(self._start)
        card.add_header_widget(self.start_button)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Tên nhóm", "Số page", "ID page"])
        w.configure_table(self.table, stretch_column=2)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked)
        self.table.setMinimumHeight(240)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.doubleClicked.connect(self._on_double_click)
        card.add(self.table)

        self.empty_hint = w.hint(
            "Chưa có dữ liệu. Nhập tên nhóm rồi bấm “Xem trước”."
        )
        card.add(self.empty_hint)
        return card

    # -- trạng thái --------------------------------------------------------- #
    def _restore_from_config(self) -> None:
        config = self.ctx.config
        self.prefix_input.setText(config.get("group_prefix"))
        self.count_input.setValue(int(config.get("group_count")))
        self.per_group_input.setValue(int(config.get("per_group")))
        self.allow_duplicate_check.setChecked(bool(config.get("allow_duplicate")))
        self.shuffle_check.setChecked(bool(config.get("shuffle")))
        self.mode_control.set_current_index(MODES.index(config.get("split_mode"))
                                            if config.get("split_mode") in MODES else 0)

    def _persist(self) -> None:
        self.ctx.config.update(
            {
                "group_prefix": self.prefix_input.text().strip(),
                "group_count": self.count_input.value(),
                "per_group": self.per_group_input.value(),
                "allow_duplicate": self.allow_duplicate_check.isChecked(),
                "shuffle": self.shuffle_check.isChecked(),
                "split_mode": self._mode(),
            }
        )
        self.ctx.config.save()

    def _mode(self) -> str:
        return MODES[max(0, self.mode_control.current_index())]

    def _sync_mode(self) -> None:
        mode = self._mode()
        fixed = mode == "fixed"
        manual = mode == "manual"
        self.per_group_label.setEnabled(fixed)
        self.per_group_input.setEnabled(fixed)
        self.allow_duplicate_check.setEnabled(fixed)
        self.shuffle_check.setEnabled(not manual)
        self.mode_hint.setText(
            {
                "even": "Chia hết page của BM cho các nhóm, phần lẻ dồn vào nhóm cuối.",
                "fixed": "Mỗi nhóm nhận đúng N page tính từ đầu danh sách.",
                "manual": "Bảng tạo ra sẽ để trống, bạn tự dán ID page cho từng nhóm.",
            }[mode]
        )

    def _names(self) -> list[str]:
        return [
            line.strip()
            for line in self.names_input.toPlainText().splitlines()
            if line.strip()
        ]

    def on_data_changed(self) -> None:
        self.stat_pages.set_value(len(self.ctx.pages))
        self._update_stats()

    # -- hành động ---------------------------------------------------------- #
    def _generate_names(self) -> None:
        prefix = self.prefix_input.text().strip() or "Nhóm"
        names = [f"{prefix}{index}" for index in range(1, self.count_input.value() + 1)]
        self.names_input.setPlainText("\n".join(names))
        self._persist()

    def _load_pages(self) -> None:
        self.ctx.ensure_pages(force=True)

    def _build_preview(self) -> None:
        names = self._names()
        if not names:
            self.ctx.notify("Hãy nhập ít nhất một tên nhóm.", "warn")
            return

        mode = self._mode()
        # Thiếu page thì tự tải rồi quay lại dựng bảng, không bắt người dùng bấm thêm.
        if mode != "manual" and not self.ctx.pages:
            self.ctx.ensure_pages(then=self._build_preview)
            return

        page_ids = [page["id"] for page in self.ctx.pages]
        self.plan = tasks.build_plan(
            names,
            page_ids,
            mode,
            per_group=self.per_group_input.value(),
            allow_duplicate=self.allow_duplicate_check.isChecked(),
            shuffle=self.shuffle_check.isChecked(),
        )
        self._refresh_table()
        self._persist()

        if mode == "manual":
            self.ctx.notify(
                "Đã tạo bảng trống — nhấn đúp từng dòng để dán ID page.", "info"
            )
        else:
            self.ctx.notify(
                f"Đã chia {sum(len(item['pages']) for item in self.plan)} lượt page "
                f"vào {len(self.plan)} nhóm.",
                "ok",
            )

    def _refresh_table(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.plan))
        for row, item in enumerate(self.plan):
            name_cell = QTableWidgetItem(item["name"])
            name_cell.setFlags(name_cell.flags() | Qt.ItemIsEditable)

            count_cell = QTableWidgetItem(str(len(item["pages"])))
            count_cell.setFlags(count_cell.flags() & ~Qt.ItemIsEditable)
            count_cell.setTextAlignment(Qt.AlignCenter)

            preview_cell = QTableWidgetItem(self._preview_text(item["pages"]))
            preview_cell.setFlags(preview_cell.flags() & ~Qt.ItemIsEditable)
            preview_cell.setForeground(w.dim_color())

            self.table.setItem(row, 0, name_cell)
            self.table.setItem(row, 1, count_cell)
            self.table.setItem(row, 2, preview_cell)
        self.table.blockSignals(False)

        self.empty_hint.setVisible(not self.plan)
        self._update_stats()

    @staticmethod
    def _preview_text(page_ids: list[str]) -> str:
        if not page_ids:
            return "— chưa có page —"
        head = ", ".join(page_ids[:4])
        return head if len(page_ids) <= 4 else f"{head}, … (+{len(page_ids) - 4})"

    def _update_stats(self) -> None:
        group_count = len(self.plan) or len(self._names())
        assigned = sum(len(item["pages"]) for item in self.plan)
        self.stat_groups.set_value(group_count)
        self.stat_assign.set_value(assigned)
        self.stat_avg.set_value(round(assigned / group_count) if group_count else 0)

        # Đối chiếu với các nhóm BM đang có (dữ liệu chung với tab Quản lý).
        existing = {group["name"] for group in self.ctx.groups}
        clashes = [name for name in self._names() if name in existing]
        if clashes:
            self.existing_hint.setText(
                f"⚠ {len(clashes)} tên đã tồn tại trong BM ({', '.join(clashes[:3])}"
                f"{'…' if len(clashes) > 3 else ''}) — Facebook cho phép trùng tên."
            )
        elif existing:
            self.existing_hint.setText(f"BM hiện có {len(existing)} nhóm.")
        else:
            self.existing_hint.setText("")
        self.existing_hint.setVisible(bool(self.existing_hint.text()))

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 0 and 0 <= item.row() < len(self.plan):
            self.plan[item.row()]["name"] = item.text().strip()

    def _on_double_click(self, index) -> None:
        if index.column() != 0:
            self._edit_pages_at(index.row())

    def _edit_selected_pages(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            self.ctx.notify("Hãy chọn một dòng trong bảng.", "warn")
            return
        self._edit_pages_at(row)

    def _edit_pages_at(self, row: int) -> None:
        if not 0 <= row < len(self.plan):
            return
        item = self.plan[row]
        dialog = w.PageIdsDialog(item["name"], item["pages"], self)
        if dialog.exec() == QDialog.Accepted:
            item["pages"] = dialog.page_ids()
            self._refresh_table()

    def _remove_selected_rows(self) -> None:
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            if 0 <= row < len(self.plan):
                del self.plan[row]
        self._refresh_table()

    def _clear_plan(self) -> None:
        self.plan = []
        self._refresh_table()

    def _start(self) -> None:
        if not self.ctx.require_connection():
            return
        if not self.plan:
            self.ctx.notify("Chưa có bảng phân chia — bấm “Xem trước”.", "warn")
            return

        nameless = [item for item in self.plan if not item["name"]]
        if nameless:
            self.ctx.notify("Có nhóm chưa đặt tên, hãy kiểm tra lại bảng.", "warn")
            return

        empty = sum(1 for item in self.plan if not item["pages"])
        message = f"Tạo {len(self.plan)} nhóm trong BM đang chọn?"
        if empty:
            message += f"\n\n{empty} nhóm chưa có page — sẽ chỉ được tạo rỗng."

        confirm = w.ConfirmDialog("Xác nhận tạo nhóm", message, "Bắt đầu", self)
        if confirm.exec() != QDialog.Accepted:
            return

        settings = tasks.RunSettings.from_config(self.ctx.config)
        worker = tasks.Worker(
            tasks.task_create_groups,
            self.ctx.cookie,
            self.ctx.info_token,
            self.ctx.bm_id,
            [dict(item) for item in self.plan],
            settings,
        )

        def done(result: dict) -> None:
            created = len(result["created"])
            failed = len(result["errors"])
            self.ctx.notify(
                f"Hoàn tất: {created} nhóm thành công, {failed} lỗi.",
                "ok" if not failed else "warn",
            )
            if created:
                self.ctx.after_groups_created()

        self.ctx.run_worker(worker, done, "Đang tạo nhóm...")


# --------------------------------------------------------------------------- #
# Trang 2 — Quản lý nhóm
# --------------------------------------------------------------------------- #

class ManageGroupPage(BasePage):
    title = "Quản lý nhóm"
    subtitle = "Xem, tìm kiếm, bổ sung page hoặc xoá các nhóm hiện có của BM."
    icon_name = "grid"

    def __init__(self, ctx: Any, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)

        self.refresh_button = w.button("Tải lại", "refresh")
        self.refresh_button.clicked.connect(self.reload)
        self.head.addWidget(self.refresh_button)

        card = w.Card("Danh sách nhóm trong BM", icon_name="layers")

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search_input = w.search_box("Tìm theo tên hoặc ID nhóm...")
        self.search_input.textChanged.connect(self._apply_filter)
        toolbar.addWidget(self.search_input, 1)

        select_all = w.button("Chọn tất cả", "check")
        clear_selection = w.button("Bỏ chọn", "", "Ghost")
        select_all.clicked.connect(lambda: self._set_all_checked(True))
        clear_selection.clicked.connect(lambda: self._set_all_checked(False))
        toolbar.addWidget(select_all)
        toolbar.addWidget(clear_selection)
        card.add(toolbar)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["", "Tên nhóm", "ID nhóm"])
        w.configure_table(self.table, stretch_column=1)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 42)
        self.table.setMinimumHeight(220)
        card.add(self.table)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.count_label = w.hint("Chưa tải dữ liệu.")
        actions.addWidget(self.count_label, 1)

        share_button = w.button(
            "Chia page", "download", tooltip="Chia page của BM vào các nhóm đã tick"
        )
        share_button.clicked.connect(self._share_pages)
        delete_button = w.button(
            "Xoá nhóm", "trash", "Danger", tooltip="Xoá vĩnh viễn các nhóm đã tick"
        )
        delete_button.clicked.connect(self._delete_selected)
        actions.addWidget(share_button)
        actions.addWidget(delete_button)
        card.add(actions)

        self.content.addWidget(card, 1)

    # -- dữ liệu ------------------------------------------------------------ #
    @property
    def groups(self) -> list[dict]:
        """Danh sách nhóm dùng chung với cửa sổ chính (không giữ bản sao riêng)."""
        return self.ctx.groups

    def on_data_changed(self) -> None:
        self._refresh_table()

    def reload(self) -> None:
        self.ctx.ensure_groups(force=True)

    def _refresh_table(self) -> None:
        # Giữ lại các nhóm đang tick: bảng được dựng lại mỗi khi dữ liệu chung đổi
        # (vd vừa tự tải xong danh sách page), không được làm mất lựa chọn.
        checked = self._checked_ids()

        self.table.setRowCount(len(self.groups))
        for row, group in enumerate(self.groups):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Checked if group["id"] in checked else Qt.Unchecked)

            name = QTableWidgetItem(group["name"])
            group_id = QTableWidgetItem(group["id"])
            group_id.setForeground(w.dim_color())

            self.table.setItem(row, 0, check)
            self.table.setItem(row, 1, name)
            self.table.setItem(row, 2, group_id)

        pages_note = (
            f" · {len(self.ctx.pages)} page khả dụng để chia"
            if self.ctx.pages
            else " · chưa tải page"
        )
        self.count_label.setText(
            f"{len(self.groups)} nhóm trong BM này.{pages_note}"
            if self.groups
            else "Chưa có nhóm nào — bấm “Tải lại” hoặc tạo mới ở tab bên."
        )
        self._apply_filter()

    def _apply_filter(self) -> None:
        needle = self.search_input.text().strip().lower()
        for row, group in enumerate(self.groups):
            haystack = f"{group['name']} {group['id']}".lower()
            self.table.setRowHidden(row, bool(needle) and needle not in haystack)

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.Checked if checked else Qt.Unchecked
        for row in range(self.table.rowCount()):
            if not self.table.isRowHidden(row):
                self.table.item(row, 0).setCheckState(state)

    def _checked_ids(self) -> set[str]:
        """Đọc ID đang tick từ chính bảng — không phụ thuộc chỉ số dòng, nên vẫn
        đúng cả khi danh sách nhóm vừa thay đổi."""
        ids = set()
        for row in range(self.table.rowCount()):
            check = self.table.item(row, 0)
            id_cell = self.table.item(row, 2)
            if check and id_cell and check.checkState() == Qt.Checked:
                ids.add(id_cell.text())
        return ids

    def _selected_groups(self) -> list[dict]:
        checked = self._checked_ids()
        return [group for group in self.groups if group["id"] in checked]

    # -- hành động ---------------------------------------------------------- #
    def _delete_selected(self) -> None:
        if not self.ctx.require_connection():
            return
        selected = self._selected_groups()
        if not selected:
            self.ctx.notify("Chưa chọn nhóm nào để xoá.", "warn")
            return

        preview = "\n".join(f"• {group['name']}" for group in selected[:8])
        if len(selected) > 8:
            preview += f"\n• … và {len(selected) - 8} nhóm khác"
        confirm = w.ConfirmDialog(
            "Xác nhận xoá nhóm",
            f"Xoá vĩnh viễn {len(selected)} nhóm sau khỏi BM?\n\n{preview}\n\n"
            "Page bên trong nhóm không bị xoá khỏi BM.",
            "Xoá nhóm",
            self,
        )
        if confirm.exec() != QDialog.Accepted:
            return

        settings = tasks.RunSettings.from_config(self.ctx.config)
        worker = tasks.Worker(
            tasks.task_remove_groups,
            self.ctx.cookie,
            self.ctx.info_token,
            self.ctx.bm_id,
            selected,
            settings,
        )

        def done(result: dict) -> None:
            self.ctx.notify(
                f"Đã xoá {len(result['removed'])} nhóm, {len(result['errors'])} lỗi.",
                "ok" if not result["errors"] else "warn",
            )
            self.ctx.ensure_groups(force=True)  # lấy lại từ server cho chắc

        self.ctx.run_worker(worker, done, "Đang xoá nhóm...")

    def _share_pages(self) -> None:
        if not self.ctx.require_connection():
            return
        selected = self._selected_groups()
        if not selected:
            self.ctx.notify("Chưa chọn nhóm nào.", "warn")
            return
        # Chưa có page thì tự tải rồi mở lại hộp thoại, không đẩy việc sang tab khác.
        if not self.ctx.pages:
            self.ctx.ensure_pages(then=self._share_pages)
            return

        dialog = DistributeDialog(len(selected), len(self.ctx.pages), self)
        if dialog.exec() != QDialog.Accepted:
            return

        options = dialog.options()
        page_ids = [page["id"] for page in self.ctx.pages]
        chunks = tasks.build_plan(
            [group["name"] for group in selected],
            page_ids,
            options["mode"],
            per_group=options["per_group"],
            allow_duplicate=options["allow_duplicate"],
            shuffle=options["shuffle"],
        )
        plan = [
            {"id": group["id"], "name": group["name"], "pages": chunk["pages"]}
            for group, chunk in zip(selected, chunks)
        ]

        settings = tasks.RunSettings.from_config(self.ctx.config)
        worker = tasks.Worker(
            tasks.task_share_pages,
            self.ctx.cookie,
            self.ctx.info_token,
            self.ctx.bm_id,
            plan,
            settings,
        )

        def done(result: dict) -> None:
            self.ctx.notify(
                f"Đã thêm {result['shared']} lượt page, {len(result['errors'])} lỗi.",
                "ok" if not result["errors"] else "warn",
            )

        self.ctx.run_worker(worker, done, "Đang thêm page vào nhóm...")


class DistributeDialog(QDialog):
    """Hỏi cách chia page khi thêm vào các nhóm có sẵn."""

    def __init__(self, group_count: int, page_count: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Chia page vào nhóm đã chọn")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(12)

        title = QLabel("Chia page vào nhóm đã chọn")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        layout.addWidget(w.hint(f"{page_count} page sẽ được chia cho {group_count} nhóm."))

        self.mode_even = QRadioButton("Chia đều — phần lẻ dồn vào nhóm cuối")
        self.mode_fixed = QRadioButton("Theo số lượng — mỗi nhóm N page")
        self.mode_even.setChecked(True)
        layout.addWidget(self.mode_even)
        layout.addWidget(self.mode_fixed)

        row = QHBoxLayout()
        row.addSpacing(24)
        row.addWidget(QLabel("Page mỗi nhóm"))
        self.per_group_input = QSpinBox()
        self.per_group_input.setRange(1, 100000)
        self.per_group_input.setValue(max(1, page_count // max(1, group_count)))
        self.per_group_input.setFixedWidth(100)
        row.addWidget(self.per_group_input)
        row.addStretch(1)
        layout.addLayout(row)

        self.allow_duplicate_check = QCheckBox("Cho phép nhóm trùng page (quay vòng khi hết)")
        self.shuffle_check = QCheckBox("Xáo trộn thứ tự page trước khi chia")
        layout.addWidget(self.allow_duplicate_check)
        layout.addWidget(self.shuffle_check)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Bắt đầu")
        buttons.button(QDialogButtonBox.Ok).setObjectName("Primary")
        buttons.button(QDialogButtonBox.Cancel).setText("Huỷ")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.mode_fixed.toggled.connect(self._sync)
        self._sync()

    def _sync(self) -> None:
        self.per_group_input.setEnabled(self.mode_fixed.isChecked())
        self.allow_duplicate_check.setEnabled(self.mode_fixed.isChecked())

    def options(self) -> dict:
        return {
            "mode": "fixed" if self.mode_fixed.isChecked() else "even",
            "per_group": self.per_group_input.value(),
            "allow_duplicate": self.allow_duplicate_check.isChecked(),
            "shuffle": self.shuffle_check.isChecked(),
        }


# --------------------------------------------------------------------------- #
# Trang 3 — BM đối tác
# --------------------------------------------------------------------------- #

class PartnerPage(BasePage):
    title = "BM đối tác"
    subtitle = "Xem đối tác của BM gốc, chia page sang đối tác hoặc gỡ đối tác."
    icon_name = "share"

    def __init__(self, ctx: Any, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)

        self.refresh_button = w.button("Tải lại", "refresh")
        self.refresh_button.clicked.connect(self.reload)
        self.head.addWidget(self.refresh_button)

        self.content.addLayout(self._build_stats())

        columns = QHBoxLayout()
        columns.setSpacing(16)
        columns.addWidget(self._build_share_card(), 0)
        columns.addWidget(self._build_partner_card(), 1)
        self.content.addLayout(columns, 1)

        self._sync_partner_source()
        self._sync_page_source()

    # -- dựng giao diện ----------------------------------------------------- #
    def _build_stats(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.stat_partners = w.StatBox("Đối tác của BM")
        self.stat_pages = w.StatBox("Page trong BM")
        self.stat_targets = w.StatBox("Đối tác sẽ nhận")
        self.stat_share = w.StatBox("Page sẽ chia")
        for box in (self.stat_partners, self.stat_pages, self.stat_targets, self.stat_share):
            row.addWidget(box, 1)
        return row

    def _build_share_card(self) -> QWidget:
        column = QWidget()
        column.setMinimumWidth(340)
        column.setMaximumWidth(420)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        card = w.Card("Chia page sang đối tác", icon_name="share")

        self.share_button = w.button("Chia page", "play", "Primary")
        self.share_button.setToolTip("Chia danh sách page bên dưới sang các BM đối tác đã chọn")
        self.share_button.clicked.connect(self._share_pages)
        card.add_header_widget(self.share_button)

        # --- Đối tác nhận page ---
        card.add(w.section_label("Đối tác nhận"))
        self.partner_source = w.SegmentedControl(["Đã tick", "BM của cookie", "Nhập tay"])
        self.partner_source.changed.connect(lambda *_: self._sync_partner_source())
        card.add(self.partner_source)

        self.own_bm_combo = QComboBox()
        self.own_bm_combo.setMinimumHeight(36)
        self.own_bm_combo.setPlaceholderText("Kết nối cookie để tải danh sách BM")
        self.own_bm_combo.currentIndexChanged.connect(lambda *_: self._update_stats())
        card.add(self.own_bm_combo)

        self.partner_ids_input = QPlainTextEdit()
        self.partner_ids_input.setPlaceholderText("Mỗi dòng một ID BM đối tác\n1424281276385197")
        self.partner_ids_input.setMinimumHeight(72)
        self.partner_ids_input.setMaximumHeight(84)
        self.partner_ids_input.textChanged.connect(self._update_stats)
        card.add(self.partner_ids_input)

        self.partner_hint = w.hint("")
        card.add(self.partner_hint)

        # --- Page đem chia ---
        card.add(w.divider())
        card.add(w.section_label("Page đem chia"))

        self.page_source = w.SegmentedControl(["Tất cả page của BM", "Nhập tay"])
        self.page_source.changed.connect(lambda *_: self._sync_page_source())
        card.add(self.page_source)

        self.page_ids_input = QPlainTextEdit()
        self.page_ids_input.setPlaceholderText("Mỗi dòng một ID page\n100012345678901")
        self.page_ids_input.setMinimumHeight(72)
        self.page_ids_input.setMaximumHeight(96)
        self.page_ids_input.textChanged.connect(self._update_stats)
        card.add(self.page_ids_input)

        self.load_pages_button = w.button("Tải page của BM", "download")
        self.load_pages_button.clicked.connect(lambda: self.ctx.ensure_pages(force=True))
        card.add(self.load_pages_button)

        self.page_hint = w.hint("")
        card.add(self.page_hint)

        layout.addWidget(card)
        layout.addStretch(1)
        return column

    def _build_partner_card(self) -> QWidget:
        card = w.Card(
            "Danh sách BM đối tác",
            "Tick chọn để chia page hoặc gỡ khỏi BM gốc.",
            "users",
        )

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search_input = w.search_box("Tìm theo tên hoặc ID đối tác...")
        self.search_input.textChanged.connect(self._apply_filter)
        toolbar.addWidget(self.search_input, 1)

        select_all = w.button("Chọn tất cả", "check")
        clear_selection = w.button("Bỏ chọn", "", "Ghost")
        select_all.clicked.connect(lambda: self._set_all_checked(True))
        clear_selection.clicked.connect(lambda: self._set_all_checked(False))
        toolbar.addWidget(select_all)
        toolbar.addWidget(clear_selection)
        card.add(toolbar)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["", "Tên đối tác", "ID đối tác"])
        w.configure_table(self.table, stretch_column=1)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 42)
        self.table.setMinimumHeight(180)
        self.table.itemChanged.connect(lambda *_: self._update_stats())
        card.add(self.table)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.count_label = w.hint("Chưa tải dữ liệu.")
        actions.addWidget(self.count_label, 1)

        remove_button = w.button(
            "Gỡ đối tác", "trash", "Danger", tooltip="Xoá các BM đối tác đã tick khỏi BM gốc"
        )
        remove_button.clicked.connect(self._remove_selected)
        actions.addWidget(remove_button)
        card.add(actions)
        return card

    # -- trạng thái --------------------------------------------------------- #
    @property
    def partners(self) -> list[dict]:
        """Danh sách đối tác dùng chung với cửa sổ chính (không giữ bản sao riêng)."""
        return self.ctx.partners

    def reload(self) -> None:
        self.ctx.ensure_partners(force=True)

    def on_data_changed(self) -> None:
        self._fill_own_bm_combo()
        self._refresh_table()

    def _partner_source(self) -> str:
        return PARTNER_SOURCES[max(0, self.partner_source.current_index())]

    def _page_source(self) -> str:
        return PAGE_SOURCES[max(0, self.page_source.current_index())]

    def _sync_partner_source(self) -> None:
        source = self._partner_source()
        self.own_bm_combo.setVisible(source == "own_bm")
        self.partner_ids_input.setVisible(source == "manual")
        self.partner_hint.setText(
            {
                "checked": "Lấy các đối tác đang tick ở bảng bên phải.",
                "own_bm": "Chia sang một BM khác của chính cookie này — không cần là đối tác sẵn có.",
                "manual": "Tự dán ID BM nhận page, mỗi dòng một ID.",
            }[source]
        )
        self._update_stats()

    def _sync_page_source(self) -> None:
        manual = self._page_source() == "manual"
        self.page_ids_input.setVisible(manual)
        self.load_pages_button.setVisible(not manual)
        self.page_hint.setText(
            "Tự dán ID page, mỗi dòng một ID."
            if manual
            else "Chia toàn bộ page của BM gốc — thiếu thì tự tải khi bấm “Chia page”."
        )
        self._update_stats()

    def _fill_own_bm_combo(self) -> None:
        """Danh sách BM của cookie, bỏ BM gốc đang chọn."""
        current = self.own_bm_combo.currentData()
        self.own_bm_combo.blockSignals(True)
        self.own_bm_combo.clear()
        for bm_id, name in self.ctx.businesses.items():
            if bm_id != self.ctx.bm_id:
                self.own_bm_combo.addItem(f"{name}  ·  {bm_id}", bm_id)
        index = self.own_bm_combo.findData(current)
        self.own_bm_combo.setCurrentIndex(index if index >= 0 else 0)
        self.own_bm_combo.blockSignals(False)

    def _refresh_table(self) -> None:
        # Giữ lại các đối tác đang tick khi bảng được dựng lại (vd vừa tải xong page).
        checked = self._checked_ids()

        self.table.blockSignals(True)
        self.table.setRowCount(len(self.partners))
        for row, partner in enumerate(self.partners):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Checked if partner["id"] in checked else Qt.Unchecked)

            name = QTableWidgetItem(partner["name"])
            partner_id = QTableWidgetItem(partner["id"])
            partner_id.setForeground(w.dim_color())

            self.table.setItem(row, 0, check)
            self.table.setItem(row, 1, name)
            self.table.setItem(row, 2, partner_id)
        self.table.blockSignals(False)

        self.count_label.setText(
            f"{len(self.partners)} đối tác của BM này."
            if self.partners
            else "Chưa có đối tác nào — bấm “Tải lại” để lấy từ Facebook."
        )
        self._apply_filter()
        self._update_stats()

    def _apply_filter(self) -> None:
        needle = self.search_input.text().strip().lower()
        for row, partner in enumerate(self.partners):
            haystack = f"{partner['name']} {partner['id']}".lower()
            self.table.setRowHidden(row, bool(needle) and needle not in haystack)

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.Checked if checked else Qt.Unchecked
        for row in range(self.table.rowCount()):
            if not self.table.isRowHidden(row):
                self.table.item(row, 0).setCheckState(state)

    def _checked_ids(self) -> set[str]:
        """Đọc ID đang tick từ chính bảng — vẫn đúng khi danh sách vừa đổi."""
        ids = set()
        for row in range(self.table.rowCount()):
            check = self.table.item(row, 0)
            id_cell = self.table.item(row, 2)
            if check and id_cell and check.checkState() == Qt.Checked:
                ids.add(id_cell.text())
        return ids

    def _checked_partners(self) -> list[dict]:
        checked = self._checked_ids()
        return [partner for partner in self.partners if partner["id"] in checked]

    def _targets(self) -> list[dict]:
        """Các BM sẽ nhận page, theo nguồn đang chọn."""
        source = self._partner_source()
        if source == "checked":
            targets = self._checked_partners()
        elif source == "own_bm":
            bm_id = self.own_bm_combo.currentData()
            targets = (
                [{"id": bm_id, "name": self.ctx.businesses.get(bm_id, bm_id)}] if bm_id else []
            )
        else:
            names = {partner["id"]: partner["name"] for partner in self.partners}
            targets = [
                {"id": partner_id, "name": names.get(partner_id, partner_id)}
                for partner_id in fb.parse_page_ids(self.partner_ids_input.toPlainText())
            ]
        # Chia page cho chính BM gốc là vô nghĩa và Facebook sẽ báo lỗi.
        return [target for target in targets if target["id"] != self.ctx.bm_id]

    def _page_ids(self) -> list[str]:
        if self._page_source() == "manual":
            return fb.parse_page_ids(self.page_ids_input.toPlainText())
        return [page["id"] for page in self.ctx.pages]

    def _update_stats(self) -> None:
        self.stat_partners.set_value(len(self.partners))
        self.stat_pages.set_value(len(self.ctx.pages))
        self.stat_targets.set_value(len(self._targets()))
        self.stat_share.set_value(len(self._page_ids()))

    # -- hành động ---------------------------------------------------------- #
    def _share_pages(self) -> None:
        if not self.ctx.require_connection():
            return

        targets = self._targets()
        if not targets:
            self.ctx.notify("Chưa chọn BM đối tác nào để nhận page.", "warn")
            return

        # Chưa có page thì tự tải rồi quay lại, không bắt người dùng bấm thêm.
        if self._page_source() == "all" and not self.ctx.pages:
            self.ctx.ensure_pages(then=self._share_pages)
            return

        page_ids = self._page_ids()
        if not page_ids:
            self.ctx.notify("Chưa có ID page nào để chia.", "warn")
            return

        preview = "\n".join(f"• {target['name']}" for target in targets[:8])
        if len(targets) > 8:
            preview += f"\n• … và {len(targets) - 8} BM khác"
        confirm = w.ConfirmDialog(
            "Xác nhận chia page",
            f"Chia {len(page_ids)} page của BM gốc sang {len(targets)} BM sau?\n\n{preview}\n\n"
            "Page vẫn thuộc BM gốc, đối tác chỉ được cấp quyền quản lý.",
            "Chia page",
            self,
        )
        if confirm.exec() != QDialog.Accepted:
            return

        settings = tasks.RunSettings.from_config(self.ctx.config)
        worker = tasks.Worker(
            tasks.task_share_pages_to_partners,
            self.ctx.cookie,
            self.ctx.info_token,
            self.ctx.bm_id,
            targets,
            page_ids,
            settings,
        )

        def done(result: dict) -> None:
            self.ctx.notify(
                f"Đã chia {result['shared']} lượt page, {len(result['errors'])} lỗi.",
                "ok" if not result["errors"] else "warn",
            )
            # BM vừa nhận page có thể trở thành đối tác mới -> lấy lại danh sách.
            self.ctx.ensure_partners(force=True)

        self.ctx.run_worker(worker, done, "Đang chia page sang đối tác...")

    def _remove_selected(self) -> None:
        if not self.ctx.require_connection():
            return
        selected = self._checked_partners()
        if not selected:
            self.ctx.notify("Chưa tick đối tác nào để gỡ.", "warn")
            return

        preview = "\n".join(f"• {partner['name']}" for partner in selected[:8])
        if len(selected) > 8:
            preview += f"\n• … và {len(selected) - 8} đối tác khác"
        confirm = w.ConfirmDialog(
            "Xác nhận gỡ đối tác",
            f"Gỡ {len(selected)} BM đối tác sau khỏi BM gốc?\n\n{preview}\n\n"
            "Đối tác sẽ mất toàn bộ quyền với tài sản đã được chia.",
            "Gỡ đối tác",
            self,
        )
        if confirm.exec() != QDialog.Accepted:
            return

        settings = tasks.RunSettings.from_config(self.ctx.config)
        worker = tasks.Worker(
            tasks.task_remove_partners,
            self.ctx.cookie,
            self.ctx.info_token,
            self.ctx.bm_id,
            selected,
            settings,
        )

        def done(result: dict) -> None:
            self.ctx.notify(
                f"Đã gỡ {len(result['removed'])} đối tác, {len(result['errors'])} lỗi.",
                "ok" if not result["errors"] else "warn",
            )
            self.ctx.ensure_partners(force=True)  # lấy lại từ server cho chắc

        self.ctx.run_worker(worker, done, "Đang gỡ đối tác...")


# --------------------------------------------------------------------------- #
# Trang 4 — Cài đặt
# --------------------------------------------------------------------------- #

class SettingsPage(BasePage):
    title = "Cài đặt"
    subtitle = "Điều chỉnh tốc độ chạy, giao diện và cách lưu cookie."
    icon_name = "sliders"

    def __init__(self, ctx: Any, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)

        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(self._build_performance_card(), 1)

        side = QVBoxLayout()
        side.setSpacing(16)
        side.addWidget(self._build_appearance_card())
        side.addWidget(self._build_security_card())
        side.addStretch(1)
        row.addLayout(side, 1)
        self.content.addLayout(row)

        actions = QHBoxLayout()
        actions.addStretch(1)
        reset = w.button("Khôi phục mặc định", "refresh")
        save = w.button("Lưu cài đặt", "save", "Primary")
        reset.clicked.connect(self._reset)
        save.clicked.connect(self._save)
        actions.addWidget(reset)
        actions.addWidget(save)
        self.content.addLayout(actions)
        self.content.addStretch(1)

        self._load()

    def _build_performance_card(self) -> QWidget:
        card = w.Card(
            "Hiệu năng & giới hạn",
            "Chạy quá nhanh dễ bị Facebook chặn — nên giữ delay tối thiểu 1 giây.",
            "sliders",
        )
        form = QFormLayout()
        form.setSpacing(11)
        form.setLabelAlignment(Qt.AlignLeft)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.threads_input = QSpinBox()
        self.threads_input.setRange(1, 20)
        self.threads_input.setSuffix("  luồng")

        self.delay_min_input = QDoubleSpinBox()
        self.delay_min_input.setRange(0, 120)
        self.delay_min_input.setSingleStep(0.5)
        self.delay_min_input.setSuffix("  giây")

        self.delay_max_input = QDoubleSpinBox()
        self.delay_max_input.setRange(0, 300)
        self.delay_max_input.setSingleStep(0.5)
        self.delay_max_input.setSuffix("  giây")

        self.batch_input = QSpinBox()
        self.batch_input.setRange(1, 500)
        self.batch_input.setSuffix("  page / request")
        self.batch_input.setToolTip(
            "Chỉ áp dụng khi chia page vào nhóm tài sản.\n"
            "Chia page sang BM đối tác luôn gửi trọn danh sách trong 1 request."
        )

        self.retry_input = QSpinBox()
        self.retry_input.setRange(0, 10)
        self.retry_input.setSuffix("  lần")

        self.timeout_input = QSpinBox()
        self.timeout_input.setRange(5, 300)
        self.timeout_input.setSuffix("  giây")

        form.addRow("Số luồng chạy song song", self.threads_input)
        form.addRow("Delay tối thiểu", self.delay_min_input)
        form.addRow("Delay tối đa", self.delay_max_input)
        form.addRow("Số page mỗi request", self.batch_input)
        form.addRow("Số lần thử lại khi lỗi", self.retry_input)
        form.addRow("Thời gian chờ mạng", self.timeout_input)
        card.add(form)
        card.add(
            w.hint(
                "Delay được lấy ngẫu nhiên trong khoảng tối thiểu – tối đa sau mỗi "
                "thao tác để hành vi trông tự nhiên hơn."
            )
        )
        return card

    def _build_appearance_card(self) -> QWidget:
        card = w.Card("Giao diện", "Áp dụng ngay khi thay đổi.", "sun")
        form = QFormLayout()
        form.setSpacing(11)
        self.theme_input = QComboBox()
        self.theme_input.addItem("Tối (mặc định)", "dark")
        self.theme_input.addItem("Sáng", "light")
        self.theme_input.currentIndexChanged.connect(self._on_theme_changed)
        form.addRow("Tông màu", self.theme_input)
        card.add(form)
        return card

    def _build_security_card(self) -> QWidget:
        card = w.Card(
            "Cookie & dữ liệu",
            "Cookie được lưu ở config.json ngay cạnh chương trình.",
            "key",
        )
        self.remember_check = QCheckBox("Ghi nhớ cookie cho lần mở sau")
        card.add(self.remember_check)

        forget = w.button("Xoá cookie đã lưu", "trash", "Danger")
        forget.clicked.connect(self._forget_cookie)
        card.add(forget)
        card.add(
            w.hint(
                "Máy dùng chung thì nên tắt ghi nhớ — ai mở được file config.json "
                "cũng đăng nhập được tài khoản của bạn."
            )
        )
        return card

    # -- đồng bộ cấu hình --------------------------------------------------- #
    def _load(self) -> None:
        config = self.ctx.config
        self.threads_input.setValue(int(config.get("threads")))
        self.delay_min_input.setValue(float(config.get("delay_min")))
        self.delay_max_input.setValue(float(config.get("delay_max")))
        self.batch_input.setValue(int(config.get("batch_size")))
        self.retry_input.setValue(int(config.get("retry")))
        self.timeout_input.setValue(int(config.get("timeout")))
        self.remember_check.setChecked(bool(config.get("remember_cookie")))
        index = self.theme_input.findData(config.get("theme"))
        self.theme_input.setCurrentIndex(max(0, index))

    def _save(self) -> None:
        if self.delay_max_input.value() < self.delay_min_input.value():
            self.delay_max_input.setValue(self.delay_min_input.value())

        self.ctx.config.update(
            {
                "threads": self.threads_input.value(),
                "delay_min": self.delay_min_input.value(),
                "delay_max": self.delay_max_input.value(),
                "batch_size": self.batch_input.value(),
                "retry": self.retry_input.value(),
                "timeout": self.timeout_input.value(),
                "remember_cookie": self.remember_check.isChecked(),
                "theme": self.theme_input.currentData(),
            }
        )
        fb.DEFAULT_TIMEOUT = self.timeout_input.value()
        self.ctx.config.save()
        self.ctx.notify("Đã lưu cài đặt.", "ok")

    def _reset(self) -> None:
        from config import DEFAULTS

        keep_cookie = self.ctx.config.get("cookie")
        self.ctx.config.update({k: v for k, v in DEFAULTS.items() if k != "cookie"})
        self.ctx.config.set("cookie", keep_cookie)
        self._load()
        self._save()
        self.ctx.apply_theme(self.ctx.config.get("theme"))

    def _on_theme_changed(self) -> None:
        name = self.theme_input.currentData()
        self.ctx.config.set("theme", name)
        self.ctx.config.save()
        self.ctx.apply_theme(name)

    def _forget_cookie(self) -> None:
        self.ctx.config.set("cookie", "")
        self.ctx.config.set("remember_cookie", False)
        self.remember_check.setChecked(False)
        self.ctx.config.save()
        self.ctx.notify("Đã xoá cookie khỏi cấu hình.", "ok")
