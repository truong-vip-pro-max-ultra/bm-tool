"""BM Group Manager — công cụ tạo & quản lý nhóm tài sản trong Facebook BM.

Chạy: ``python main.py``
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import app as fb
import icons
import tasks
import theme
import widgets as w
from config import Config
from pages import CreateGroupPage, ManageGroupPage, PartnerPage, SettingsPage

APP_NAME = "BM Group Manager"
APP_VERSION = "1.0"


class MainWindow(QMainWindow):
    """Cửa sổ chính, đồng thời là "context" mà các trang gọi vào.

    Trang con dùng các API: :attr:`cookie`, :attr:`info_token`, :attr:`bm_id`,
    :attr:`pages`, :meth:`run_worker`, :meth:`notify`, :meth:`require_connection`.
    """

    def __init__(self, config: Config) -> None:
        super().__init__()
        self.config = config
        self.info_token: dict | None = None
        self.businesses: dict[str, str] = {}
        self.pages: list[dict] = []
        self.groups: list[dict] = []
        self.partners: list[dict] = []
        self._loaded = {"pages": False, "groups": False, "partners": False}
        self._loading = {"pages": False, "groups": False, "partners": False}
        self._after_load: dict[str, list] = {"pages": [], "groups": [], "partners": []}
        self._worker: tasks.Worker | None = None
        self._queue: list[tuple] = []

        fb.DEFAULT_TIMEOUT = int(self.config.get("timeout"))

        self.setWindowTitle(f"{APP_NAME} · v{APP_VERSION}")
        self.setMinimumSize(1240, 800)
        self.resize(1440, 900)

        self._build_ui()
        self._restore_state()

    # ------------------------------------------------------------------ #
    # Dựng giao diện
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("Content")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_sidebar())

        right = QWidget()
        right.setObjectName("Content")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(self._build_header())

        self.stack = QStackedWidget()
        self.create_page = CreateGroupPage(self)
        self.manage_page = ManageGroupPage(self)
        self.partner_page = PartnerPage(self)
        self.settings_page = SettingsPage(self)
        for page in (self.create_page, self.manage_page, self.partner_page, self.settings_page):
            self.stack.addWidget(page)

        log_container = QWidget()
        log_container.setObjectName("Content")
        log_layout = QVBoxLayout(log_container)
        log_layout.setContentsMargins(24, 0, 24, 0)
        self.log_panel = w.LogPanel()
        log_layout.addWidget(self.log_panel)

        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self.stack)
        splitter.addWidget(log_container)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([690, 132])
        self.splitter = splitter
        right_layout.addWidget(splitter, 1)

        right_layout.addWidget(self._build_footer())
        root.addWidget(right, 1)
        self.setCentralWidget(central)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(228)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 20, 16, 18)
        layout.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(11)
        logo = QLabel()
        logo.setPixmap(icons.app_icon(theme.COLORS["accent"], 38).pixmap(38, 38))
        brand.addWidget(logo)

        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("BM Manager")
        title.setObjectName("BrandName")
        tag = QLabel(f"Business Suite · v{APP_VERSION}")
        tag.setObjectName("BrandTag")
        names.addWidget(title)
        names.addWidget(tag)
        brand.addLayout(names)
        brand.addStretch(1)
        layout.addLayout(brand)
        layout.addSpacing(22)

        layout.addWidget(w.section_label("Chức năng"))
        layout.addSpacing(4)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        entries = [
            ("Tạo nhóm & chia page", "plus-circle"),
            ("Quản lý nhóm", "grid"),
            ("BM đối tác", "share"),
            ("Cài đặt", "sliders"),
        ]
        for index, (text, icon_name) in enumerate(entries):
            # '&&' vì Qt hiểu '&' là ký tự tắt và sẽ nuốt mất nó khi hiển thị.
            nav = QPushButton(f"  {text.replace('&', '&&')}")
            nav.setObjectName("NavButton")
            nav.setCheckable(True)
            nav.setCursor(Qt.PointingHandCursor)
            nav.setIconSize(QSize(18, 18))
            nav.setMinimumHeight(42)
            nav.setIcon(icons.icon(icon_name, theme.COLORS["text_dim"], 18))
            nav.setProperty("icon_name", icon_name)
            self.nav_group.addButton(nav, index)
            layout.addWidget(nav)
        self.nav_group.idClicked.connect(self._switch_page)
        self.nav_group.button(0).setChecked(True)

        layout.addStretch(1)
        layout.addWidget(w.divider())
        layout.addSpacing(10)

        self.theme_button = w.button("Đổi tông màu", "moon", "Ghost")
        self.theme_button.clicked.connect(self._toggle_theme)
        layout.addWidget(self.theme_button)
        return sidebar

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        layout = QVBoxLayout(header)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(12)

        # Hàng 1: cookie + kết nối
        cookie_row = QHBoxLayout()
        cookie_row.setSpacing(10)
        cookie_row.addWidget(w.glyph("key", "accent", 18))

        self.cookie_input = QLineEdit()
        self.cookie_input.setPlaceholderText(
            "Dán cookie Facebook tại đây (bắt buộc có c_user và xs)..."
        )
        self.cookie_input.setEchoMode(QLineEdit.Password)
        self.cookie_input.setMinimumHeight(38)
        self.cookie_input.returnPressed.connect(self._connect)
        cookie_row.addWidget(self.cookie_input, 1)

        self.reveal_button = w.icon_button("eye", "Hiện / ẩn cookie", 17)
        self.reveal_button.clicked.connect(self._toggle_cookie_visibility)
        cookie_row.addWidget(self.reveal_button)

        self.connect_button = w.button("Kết nối", "link", "Primary")
        self.connect_button.clicked.connect(self._connect)
        cookie_row.addWidget(self.connect_button)

        self.status_chip = w.StatusChip("Chưa kết nối")
        cookie_row.addWidget(self.status_chip)
        layout.addLayout(cookie_row)

        # Hàng 2: chọn BM
        bm_row = QHBoxLayout()
        bm_row.setSpacing(10)
        bm_row.addWidget(w.glyph("users", "text_dim", 18))

        bm_label = QLabel("Business Manager")
        bm_label.setObjectName("CardSubtitle")
        bm_row.addWidget(bm_label)

        self.bm_combo = QComboBox()
        self.bm_combo.setMinimumWidth(380)
        self.bm_combo.setMinimumHeight(36)
        self.bm_combo.setPlaceholderText("Kết nối cookie để tải danh sách BM")
        self.bm_combo.currentIndexChanged.connect(self._on_bm_changed)
        bm_row.addWidget(self.bm_combo)

        self.reload_bm_button = w.icon_button("refresh", "Tải lại danh sách BM", 17)
        self.reload_bm_button.clicked.connect(self._connect)
        bm_row.addWidget(self.reload_bm_button)

        bm_row.addStretch(1)
        self.bm_hint = w.hint("")
        bm_row.addWidget(self.bm_hint)
        layout.addLayout(bm_row)
        return header

    def _build_footer(self) -> QWidget:
        footer = QFrame()
        footer.setObjectName("Header")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(24, 10, 24, 10)
        layout.setSpacing(12)

        self.busy_label = QLabel("Sẵn sàng")
        self.busy_label.setObjectName("Hint")
        layout.addWidget(self.busy_label)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        layout.addWidget(self.progress, 1)

        self.progress_label = QLabel("")
        self.progress_label.setObjectName("Hint")
        layout.addWidget(self.progress_label)

        self.stop_button = w.button("Dừng", "stop", "Danger")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._stop)
        layout.addWidget(self.stop_button)
        return footer

    # ------------------------------------------------------------------ #
    # Trạng thái ứng dụng
    # ------------------------------------------------------------------ #
    def _restore_state(self) -> None:
        saved_cookie = self.config.get("cookie")
        if saved_cookie:
            self.cookie_input.setText(saved_cookie)
            self.notify("Đã nạp cookie đã lưu — bấm “Kết nối” để bắt đầu.", "info")
        else:
            self.notify(f"{APP_NAME} sẵn sàng. Dán cookie rồi bấm “Kết nối”.", "info")

    @property
    def cookie(self) -> str:
        return self.cookie_input.text().strip()

    @property
    def bm_id(self) -> str:
        return self.bm_combo.currentData() or ""

    def notify(self, message: str, level: str = "info") -> None:
        """Ghi một dòng vào nhật ký (đây cũng là kênh thông báo chính của app)."""
        self.log_panel.append(message, level)

    def require_connection(self) -> bool:
        if not self.info_token:
            self.notify("Chưa kết nối — hãy dán cookie và bấm “Kết nối”.", "warn")
            return False
        if not self.bm_id:
            self.notify("Chưa chọn Business Manager.", "warn")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Dữ liệu dùng chung (page / nhóm của BM đang chọn)
    # ------------------------------------------------------------------ #
    def ensure_pages(self, then=None, force: bool = False) -> None:
        """Bảo đảm đã có danh sách page rồi mới chạy ``then``.

        Nhờ vậy mọi nơi cần page (chia page ở tab tạo lẫn tab quản lý) đều tự
        tải khi thiếu, thay vì bắt người dùng sang tab khác bấm nút.
        """
        self._ensure("pages", tasks.task_load_pages, "Đang tải danh sách page...", then, force)

    def ensure_groups(self, then=None, force: bool = False) -> None:
        """Bảo đảm đã có danh sách nhóm rồi mới chạy ``then``."""
        self._ensure("groups", tasks.task_load_groups, "Đang tải danh sách nhóm...", then, force)

    def ensure_partners(self, then=None, force: bool = False) -> None:
        """Bảo đảm đã có danh sách BM đối tác rồi mới chạy ``then``."""
        self._ensure(
            "partners", tasks.task_load_partners, "Đang tải danh sách đối tác...", then, force
        )

    def _ensure(self, key: str, task, busy_text: str, then, force: bool) -> None:
        if not self.require_connection():
            return

        if self._loaded[key] and not force:
            if then:
                then()
            return

        if then:
            self._after_load[key].append(then)

        if self._loading[key]:
            return  # đã có một lượt tải đang chạy, cứ chờ nó xong
        self._loading[key] = True

        worker = tasks.Worker(task, self.cookie, self.info_token, self.bm_id)

        def done(items: list[dict]) -> None:
            setattr(self, key, items)
            self._loaded[key] = True
            self._loading[key] = False
            self._broadcast()
            for callback in self._take_callbacks(key):
                callback()

        def failed() -> None:
            self._loading[key] = False
            self._take_callbacks(key)

        self.run_worker(worker, done, busy_text, on_error=failed)

    def _take_callbacks(self, key: str) -> list:
        pending, self._after_load[key] = self._after_load[key], []
        return pending

    def _reset_data(self) -> None:
        self.pages = []
        self.groups = []
        self.partners = []
        self._loaded = {"pages": False, "groups": False, "partners": False}
        self._loading = {"pages": False, "groups": False, "partners": False}
        self._after_load = {"pages": [], "groups": [], "partners": []}

    def _broadcast(self) -> None:
        """Báo cho mọi trang biết dữ liệu dùng chung vừa đổi."""
        for page in (self.create_page, self.manage_page, self.partner_page, self.settings_page):
            page.on_data_changed()

    def after_groups_created(self) -> None:
        """Sau khi tạo nhóm: làm mới danh sách rồi chuyển sang tab quản lý."""
        self.ensure_groups(force=True)
        self.nav_group.button(1).setChecked(True)
        self._switch_page(1)

    def _switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for button in self.nav_group.buttons():
            color = theme.COLORS["accent"] if button.isChecked() else theme.COLORS["text_dim"]
            button.setIcon(icons.icon(button.property("icon_name"), color, 18))

        if not (self.info_token and self.bm_id):
            return
        if index == 1:
            self.ensure_groups()
        elif index == 2:
            self.ensure_partners()

    def _toggle_cookie_visibility(self) -> None:
        hidden = self.cookie_input.echoMode() == QLineEdit.Password
        self.cookie_input.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)
        self.reveal_button.setIcon(
            icons.icon("eye-off" if hidden else "eye", theme.COLORS["text_dim"], 17)
        )

    def _toggle_theme(self) -> None:
        current = self.config.get("theme")
        self.apply_theme("light" if current == "dark" else "dark")

    def apply_theme(self, name: str) -> None:
        """Đổi tông màu và tô lại icon toàn app."""
        self.config.set("theme", name)
        self.config.save()
        theme.apply_theme(QApplication.instance(), name)
        w.retint_all()

        for button in self.nav_group.buttons():
            icon_name = button.property("icon_name")
            color = theme.COLORS["accent"] if button.isChecked() else theme.COLORS["text_dim"]
            button.setIcon(icons.icon(icon_name, color, 18))

        self.theme_button.setText("  Tông sáng" if name == "dark" else "  Tông tối")
        self.setWindowIcon(icons.app_icon(theme.COLORS["accent"], 64))

        # SettingsPage có thể gọi ngược apply_theme ngay trong lúc khởi tạo (khi
        # nạp tông đã lưu), lúc đó thuộc tính settings_page chưa tồn tại.
        settings_page = getattr(self, "settings_page", None)
        if settings_page is None:
            return

        index = settings_page.theme_input.findData(name)
        if index >= 0 and settings_page.theme_input.currentIndex() != index:
            settings_page.theme_input.blockSignals(True)
            settings_page.theme_input.setCurrentIndex(index)
            settings_page.theme_input.blockSignals(False)

    # ------------------------------------------------------------------ #
    # Kết nối & chọn BM
    # ------------------------------------------------------------------ #
    def _connect(self) -> None:
        cookie = self.cookie
        if not cookie:
            self.notify("Chưa nhập cookie.", "warn")
            return

        self.config.set("cookie", cookie)
        self.config.save()

        self.status_chip.set_state("Đang kết nối", "busy")
        worker = tasks.Worker(tasks.task_connect, cookie)

        def done(result: dict) -> None:
            self.info_token = result["info_token"]
            self.businesses = result["businesses"]
            self._fill_bm_combo()
            self.status_chip.set_state(f"UID {self.info_token['user_id']}", "ok")

        def failed() -> None:
            self.info_token = None
            self.status_chip.set_state("Kết nối lỗi", "error")

        self.run_worker(worker, done, "Đang kết nối...", on_error=failed)

    def _fill_bm_combo(self) -> None:
        # Chặn tín hiệu suốt quá trình dựng lại rồi gọi tay đúng một lần, tránh
        # trường hợp chọn lại đúng BM cũ thì không có tín hiệu nào phát ra.
        self.bm_combo.blockSignals(True)
        self.bm_combo.clear()
        for bm_id, name in self.businesses.items():
            self.bm_combo.addItem(f"{name}  ·  {bm_id}", bm_id)
        index = self.bm_combo.findData(self.config.get("last_bm_id"))
        self.bm_combo.setCurrentIndex(index if index >= 0 else 0)
        self.bm_combo.blockSignals(False)

        self.bm_hint.setText(f"{len(self.businesses)} BM khả dụng")
        self._on_bm_changed()

    def _on_bm_changed(self) -> None:
        if not self.bm_id:
            return
        self.config.set("last_bm_id", self.bm_id)
        self.config.save()

        self._reset_data()
        self._broadcast()
        self.notify(f"Đang làm việc với BM: {self.bm_combo.currentText()}", "info")

        # Tải sẵn nhóm và page của BM mới — các lượt này tự xếp hàng nối nhau.
        self.ensure_groups()
        self.ensure_pages()
        # Đối tác chỉ cần khi đang đứng ở tab đó; nơi khác sẽ tải lúc chuyển tab.
        if self.stack.currentIndex() == 2:
            self.ensure_partners()

    # ------------------------------------------------------------------ #
    # Vòng đời worker
    # ------------------------------------------------------------------ #
    def run_worker(
        self,
        worker: tasks.Worker,
        on_done=None,
        busy_text: str = "Đang xử lý...",
        on_error=None,
    ) -> bool:
        """Chạy tác vụ; nếu đang bận thì xếp hàng chạy tiếp sau.

        Xếp hàng (thay vì từ chối) là điều kiện để các thao tác nối nhau được:
        vd tạo nhóm xong thì tự tải lại danh sách nhóm ngay trong callback.
        """
        if self._worker and self._worker.isRunning():
            self._queue.append((worker, on_done, busy_text, on_error))
            return True
        self._start_worker(worker, on_done, busy_text, on_error)
        return True

    def _start_worker(self, worker, on_done, busy_text: str, on_error) -> None:
        # Mỗi tín hiệu được gắn kèm chính worker phát ra nó. Nếu dùng slot chung,
        # tín hiệu 'finished' còn đọng trong hàng đợi sự kiện của worker TRƯỚC sẽ
        # chạy sau khi worker mới đã khởi động và xoá mất callback của worker mới.
        self._worker = worker

        worker.log.connect(self.log_panel.append)
        worker.progress.connect(lambda done, total, w=worker: self._on_progress(w, done, total))
        worker.finished_ok.connect(lambda result, w=worker: self._on_worker_success(w, on_done, result))
        worker.failed.connect(lambda message, w=worker: self._on_worker_failed(w, on_error, message))
        worker.finished.connect(lambda w=worker: self._on_worker_finished(w))

        self._set_busy(True, busy_text)
        worker.start()

    def _set_busy(self, busy: bool, text: str = "Sẵn sàng") -> None:
        self.busy_label.setText(text)
        self.stop_button.setEnabled(busy)
        self.connect_button.setEnabled(not busy)
        if busy:
            self.progress.setRange(0, 0)  # vạch chạy vô định cho tới khi có tổng
            self.progress_label.setText("")
        else:
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self.progress_label.setText("")

    def _on_progress(self, worker, done: int, total: int) -> None:
        if worker is not self._worker:
            return
        if total > 0:
            self.progress.setRange(0, total)
            self.progress.setValue(done)
            self.progress_label.setText(f"{done}/{total}")
        else:
            self.progress_label.setText(f"{done}")

    def _on_worker_success(self, worker, on_done, result) -> None:
        if worker is self._worker and on_done:
            on_done(result)

    def _on_worker_failed(self, worker, on_error, message: str) -> None:
        if worker is not self._worker:
            return
        if message:
            self.notify(message, "error")
        if on_error:
            on_error()

    def _on_worker_finished(self, worker) -> None:
        # Chờ luồng dừng hẳn rồi mới nhả tham chiếu; bỏ tham chiếu ngay trong
        # handler 'finished' có thể huỷ QThread khi nó chưa kết thúc thật sự.
        worker.wait()
        worker.deleteLater()

        if worker is not self._worker:
            return  # tín hiệu đến muộn của một worker cũ, không đụng vào worker hiện tại

        self._worker = None
        if self._queue:
            self._start_worker(*self._queue.pop(0))
            return
        self._set_busy(False)

    def _stop(self) -> None:
        # Bỏ luôn các tác vụ đang xếp hàng, nếu không chúng sẽ chạy tiếp sau khi dừng.
        self._queue.clear()
        for key in self._after_load:
            self._after_load[key].clear()
            self._loading[key] = False

        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self.busy_label.setText("Đang dừng...")

    def closeEvent(self, event) -> None:
        self._queue.clear()
        if self._worker is not None:
            self._worker.cancel()
            self._worker.wait(3000)
            self._worker = None
        self.config.save()
        super().closeEvent(event)


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    application = QApplication(sys.argv)
    application.setApplicationName(APP_NAME)

    config = Config()
    theme.apply_theme(application, config.get("theme"))

    window = MainWindow(config)
    window.apply_theme(config.get("theme"))
    window.show()
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
