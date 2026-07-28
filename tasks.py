"""Tầng tác vụ: chạy API trong luồng nền, hỗ trợ đa luồng / delay / huỷ giữa chừng."""

from __future__ import annotations

import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Sequence

from PySide6.QtCore import QThread, Signal

import app as fb

INFO, OK, WARN, ERROR = "info", "ok", "warn", "error"


class TaskCancelled(Exception):
    """Người dùng bấm dừng giữa chừng."""


# --------------------------------------------------------------------------- #
# Chia page vào nhóm
# --------------------------------------------------------------------------- #

def split_even(page_ids: Sequence[str], group_count: int) -> list[list[str]]:
    """Chia đều page cho ``group_count`` nhóm, phần lẻ dồn hết vào nhóm cuối.

    vd 200 page / 3 nhóm -> 66, 66, 68.
    """
    if group_count <= 0:
        return []
    pages = list(page_ids)
    per_group = len(pages) // group_count
    chunks: list[list[str]] = []
    cursor = 0
    for index in range(group_count):
        take = per_group if index < group_count - 1 else len(pages) - cursor
        chunks.append(pages[cursor : cursor + take])
        cursor += take
    return chunks


def split_fixed(
    page_ids: Sequence[str],
    group_count: int,
    per_group: int,
    allow_duplicate: bool = False,
) -> list[list[str]]:
    """Mỗi nhóm nhận đúng ``per_group`` page.

    Khi hết page: ``allow_duplicate=True`` sẽ quay vòng lại từ đầu (các nhóm
    được phép trùng page), ngược lại nhóm cuối chỉ nhận phần còn lại.
    """
    if group_count <= 0 or per_group <= 0:
        return []
    pages = list(page_ids)
    if not pages:
        return [[] for _ in range(group_count)]

    chunks: list[list[str]] = []
    cursor = 0
    for _ in range(group_count):
        if allow_duplicate:
            chunk = [pages[(cursor + offset) % len(pages)] for offset in range(per_group)]
            cursor += per_group
        else:
            chunk = pages[cursor : cursor + per_group]
            cursor += per_group
        chunks.append(chunk)
    return chunks


def build_plan(
    names: Sequence[str],
    page_ids: Sequence[str],
    mode: str,
    per_group: int = 0,
    allow_duplicate: bool = False,
    shuffle: bool = False,
) -> list[dict]:
    """Dựng kế hoạch ``[{'name': ..., 'pages': [...]}, ...]``.

    Args:
        mode: ``'even'`` chia đều · ``'fixed'`` theo số lượng · ``'manual'`` để trống
              cho người dùng tự nhập.
    """
    pages = list(page_ids)
    if shuffle:
        pages = pages[:]
        random.shuffle(pages)

    if mode == "manual":
        chunks: list[list[str]] = [[] for _ in names]
    elif mode == "fixed":
        chunks = split_fixed(pages, len(names), per_group, allow_duplicate)
    else:
        chunks = split_even(pages, len(names))

    return [
        {"name": name, "pages": chunks[index] if index < len(chunks) else []}
        for index, name in enumerate(names)
    ]


# --------------------------------------------------------------------------- #
# Worker
# --------------------------------------------------------------------------- #

@dataclass
class RunSettings:
    """Tham số điều tiết tốc độ, lấy từ tab Cài đặt."""

    threads: int = 3
    delay_min: float = 1.0
    delay_max: float = 2.5
    batch_size: int = 50
    retry: int = 1

    @classmethod
    def from_config(cls, config) -> "RunSettings":
        return cls(
            threads=max(1, int(config.get("threads"))),
            delay_min=float(config.delay_range[0]),
            delay_max=float(config.delay_range[1]),
            batch_size=max(1, int(config.get("batch_size"))),
            retry=max(0, int(config.get("retry"))),
        )


class Worker(QThread):
    """Chạy một hàm tác vụ trong luồng nền và phát tín hiệu về UI.

    Hàm tác vụ nhận chính worker làm tham số đầu tiên để có thể ``log()``,
    ``progress()`` và kiểm tra ``check_cancel()``.
    """

    log = Signal(str, str)          # (nội dung, mức độ)
    progress = Signal(int, int)     # (đã xong, tổng)
    finished_ok = Signal(object)    # kết quả
    failed = Signal(str)

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self._cancelled = False

    # -- API cho hàm tác vụ ------------------------------------------------- #
    def cancel(self) -> None:
        self._cancelled = True

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def check_cancel(self) -> None:
        if self._cancelled:
            raise TaskCancelled

    def emit_log(self, message: str, level: str = INFO) -> None:
        self.log.emit(message, level)

    def sleep_delay(self, settings: RunSettings) -> None:
        """Nghỉ ngẫu nhiên trong khoảng delay, vẫn phản hồi lệnh huỷ."""
        total = random.uniform(settings.delay_min, settings.delay_max)
        step = 0.1
        elapsed = 0.0
        while elapsed < total:
            self.check_cancel()
            time.sleep(min(step, total - elapsed))
            elapsed += step

    def call_with_retry(self, settings: RunSettings, fn: Callable[[], Any], label: str) -> Any:
        """Gọi API, thử lại tối đa ``settings.retry`` lần nếu lỗi."""
        last_error: Exception | None = None
        for attempt in range(settings.retry + 1):
            self.check_cancel()
            try:
                return fn()
            except fb.FacebookApiError as exc:
                last_error = exc
                if attempt < settings.retry:
                    self.emit_log(f"{label} lỗi ({exc}) — thử lại lần {attempt + 1}...", WARN)
                    self.sleep_delay(settings)
        raise last_error if last_error else RuntimeError(label)

    # -- vòng đời QThread --------------------------------------------------- #
    def run(self) -> None:
        try:
            result = self._fn(self, *self._args, **self._kwargs)
        except TaskCancelled:
            self.log.emit("Đã dừng theo yêu cầu.", WARN)
            self.failed.emit("")
        except fb.FacebookApiError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - không để lỗi lạ giết luồng im lặng
            self.failed.emit(f"Lỗi không mong đợi: {exc}")
        else:
            self.finished_ok.emit(result)


# --------------------------------------------------------------------------- #
# Các tác vụ cụ thể
# --------------------------------------------------------------------------- #

def task_connect(worker: Worker, cookie: str) -> dict:
    """Lấy token + danh sách BM."""
    worker.emit_log("Đang xác thực cookie...", INFO)
    info_token = fb.get_info_token(cookie)
    worker.emit_log(f"Xác thực thành công · UID {info_token['user_id']}", OK)

    worker.emit_log("Đang tải danh sách Business Manager...", INFO)
    businesses = fb.get_list_business_manager(cookie, info_token)
    worker.emit_log(f"Tìm thấy {len(businesses)} BM.", OK)
    return {"info_token": info_token, "businesses": businesses}


def task_load_pages(worker: Worker, cookie: str, info_token: dict, bm_id: str) -> list[dict]:
    worker.emit_log("Đang tải danh sách Page của BM...", INFO)

    def report(count: int) -> None:
        worker.check_cancel()
        worker.progress.emit(count, 0)
        worker.emit_log(f"...đã tải {count} page", INFO)

    pages = fb.get_list_fanpage_bm(cookie, info_token, bm_id, on_progress=report)
    worker.emit_log(f"Tổng cộng {len(pages)} page.", OK)
    return pages


def task_load_groups(worker: Worker, cookie: str, info_token: dict, bm_id: str) -> list[dict]:
    worker.emit_log("Đang tải danh sách nhóm của BM...", INFO)
    groups = fb.get_list_group_bm(cookie, info_token, bm_id)
    worker.emit_log(f"Tìm thấy {len(groups)} nhóm.", OK)
    return groups


def task_create_groups(
    worker: Worker,
    cookie: str,
    info_token: dict,
    bm_id: str,
    plan: list[dict],
    settings: RunSettings,
) -> dict:
    """Tạo từng nhóm rồi đẩy page vào nhóm đó, chạy song song theo số luồng."""
    total = len(plan)
    done = 0
    created: list[dict] = []
    errors: list[str] = []

    def handle_one(item: dict) -> dict:
        worker.check_cancel()
        name = item["name"]
        pages = list(item.get("pages") or [])

        group_id = worker.call_with_retry(
            settings,
            lambda: fb.create_group_bm(cookie, info_token, bm_id, name),
            f"Tạo nhóm '{name}'",
        )
        worker.emit_log(f"Đã tạo nhóm '{name}' · ID {group_id}", OK)
        worker.sleep_delay(settings)

        shared = 0
        if pages:
            def on_batch(current: int, batch_total: int) -> None:
                worker.emit_log(f"'{name}': đã thêm {current}/{batch_total} page", INFO)

            shared = worker.call_with_retry(
                settings,
                lambda: fb.share_page_to_group_bm(
                    cookie,
                    info_token,
                    bm_id,
                    group_id,
                    pages,
                    batch_size=settings.batch_size,
                    on_batch=on_batch,
                ),
                f"Thêm page vào '{name}'",
            )
            worker.emit_log(f"'{name}': hoàn tất {shared} page.", OK)
            worker.sleep_delay(settings)

        return {"name": name, "id": group_id, "pages": shared}

    with ThreadPoolExecutor(max_workers=settings.threads) as pool:
        for item, result in zip(plan, pool.map(_safe(handle_one), plan)):
            done += 1
            worker.progress.emit(done, total)
            if isinstance(result, Exception):
                if isinstance(result, TaskCancelled):
                    continue
                message = f"Nhóm '{item['name']}' thất bại: {result}"
                errors.append(message)
                worker.emit_log(message, ERROR)
            else:
                created.append(result)

    worker.check_cancel()
    return {"created": created, "errors": errors}


def task_remove_groups(
    worker: Worker,
    cookie: str,
    info_token: dict,
    bm_id: str,
    groups: list[dict],
    settings: RunSettings,
) -> dict:
    """Xoá nhiều nhóm, chạy song song theo số luồng."""
    total = len(groups)
    done = 0
    removed: list[dict] = []
    errors: list[str] = []

    def handle_one(group: dict) -> dict:
        worker.check_cancel()
        worker.call_with_retry(
            settings,
            lambda: fb.remove_group_bm(cookie, info_token, bm_id, group["id"]),
            f"Xoá nhóm '{group['name']}'",
        )
        worker.emit_log(f"Đã xoá nhóm '{group['name']}' · ID {group['id']}", OK)
        worker.sleep_delay(settings)
        return group

    with ThreadPoolExecutor(max_workers=settings.threads) as pool:
        for group, result in zip(groups, pool.map(_safe(handle_one), groups)):
            done += 1
            worker.progress.emit(done, total)
            if isinstance(result, Exception):
                if isinstance(result, TaskCancelled):
                    continue
                message = f"Xoá nhóm '{group['name']}' thất bại: {result}"
                errors.append(message)
                worker.emit_log(message, ERROR)
            else:
                removed.append(result)

    return {"removed": removed, "errors": errors}


def task_share_pages(
    worker: Worker,
    cookie: str,
    info_token: dict,
    bm_id: str,
    plan: list[dict],
    settings: RunSettings,
) -> dict:
    """Đẩy page vào các nhóm **đã có sẵn** (mỗi item cần khoá ``id``)."""
    total = len(plan)
    done = 0
    errors: list[str] = []
    shared_total = 0

    def handle_one(item: dict) -> int:
        worker.check_cancel()
        name = item.get("name") or item["id"]

        def on_batch(current: int, batch_total: int) -> None:
            worker.emit_log(f"'{name}': đã thêm {current}/{batch_total} page", INFO)

        count = worker.call_with_retry(
            settings,
            lambda: fb.share_page_to_group_bm(
                cookie,
                info_token,
                bm_id,
                item["id"],
                item.get("pages") or [],
                batch_size=settings.batch_size,
                on_batch=on_batch,
            ),
            f"Thêm page vào '{name}'",
        )
        worker.emit_log(f"'{name}': hoàn tất {count} page.", OK)
        worker.sleep_delay(settings)
        return count

    with ThreadPoolExecutor(max_workers=settings.threads) as pool:
        for item, result in zip(plan, pool.map(_safe(handle_one), plan)):
            done += 1
            worker.progress.emit(done, total)
            if isinstance(result, Exception):
                if isinstance(result, TaskCancelled):
                    continue
                message = f"Nhóm '{item.get('name')}' thất bại: {result}"
                errors.append(message)
                worker.emit_log(message, ERROR)
            else:
                shared_total += result

    return {"shared": shared_total, "errors": errors}


def task_load_partners(worker: Worker, cookie: str, info_token: dict, bm_id: str) -> list[dict]:
    worker.emit_log("Đang tải danh sách BM đối tác...", INFO)
    partners = fb.get_list_partner_bm(cookie, info_token, bm_id)
    worker.emit_log(f"Tìm thấy {len(partners)} đối tác.", OK)
    return partners


def task_share_pages_to_partners(
    worker: Worker,
    cookie: str,
    info_token: dict,
    bm_id: str,
    partners: list[dict],
    page_ids: list[str],
    settings: RunSettings,
) -> dict:
    """Chia cùng một danh sách page sang nhiều BM đối tác."""
    total = len(partners)
    done = 0
    errors: list[str] = []
    shared_total = 0

    def handle_one(partner: dict) -> int:
        worker.check_cancel()
        name = partner.get("name") or partner["id"]
        # Cố ý gửi trọn danh sách trong 1 request: chia lô nhiều request liên tiếp
        # sang cùng một BM đối tác dễ bị Facebook khoá BM.
        worker.emit_log(f"'{name}': đang chia {len(page_ids)} page trong 1 request...", INFO)

        count = worker.call_with_retry(
            settings,
            lambda: fb.share_page_partner_bm(
                cookie,
                info_token,
                bm_id,
                partner["id"],
                page_ids,
            ),
            f"Chia page sang '{name}'",
        )
        worker.emit_log(f"'{name}': hoàn tất {count} page.", OK)
        worker.sleep_delay(settings)
        return count

    with ThreadPoolExecutor(max_workers=settings.threads) as pool:
        for partner, result in zip(partners, pool.map(_safe(handle_one), partners)):
            done += 1
            worker.progress.emit(done, total)
            if isinstance(result, Exception):
                if isinstance(result, TaskCancelled):
                    continue
                message = f"Đối tác '{partner.get('name') or partner['id']}' thất bại: {result}"
                errors.append(message)
                worker.emit_log(message, ERROR)
            else:
                shared_total += result

    return {"shared": shared_total, "errors": errors}


def task_remove_partners(
    worker: Worker,
    cookie: str,
    info_token: dict,
    bm_id: str,
    partners: list[dict],
    settings: RunSettings,
) -> dict:
    """Gỡ nhiều BM đối tác khỏi BM gốc."""
    total = len(partners)
    done = 0
    removed: list[dict] = []
    errors: list[str] = []

    def handle_one(partner: dict) -> dict:
        worker.check_cancel()
        name = partner.get("name") or partner["id"]
        worker.call_with_retry(
            settings,
            lambda: fb.remove_partner_bm(cookie, info_token, bm_id, partner["id"]),
            f"Gỡ đối tác '{name}'",
        )
        worker.emit_log(f"Đã gỡ đối tác '{name}' · ID {partner['id']}", OK)
        worker.sleep_delay(settings)
        return partner

    with ThreadPoolExecutor(max_workers=settings.threads) as pool:
        for partner, result in zip(partners, pool.map(_safe(handle_one), partners)):
            done += 1
            worker.progress.emit(done, total)
            if isinstance(result, Exception):
                if isinstance(result, TaskCancelled):
                    continue
                message = f"Gỡ đối tác '{partner.get('name') or partner['id']}' thất bại: {result}"
                errors.append(message)
                worker.emit_log(message, ERROR)
            else:
                removed.append(result)

    return {"removed": removed, "errors": errors}


def _safe(fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
    """Bọc hàm để lỗi của một item không làm hỏng cả pool — trả về Exception."""

    def wrapper(item: Any) -> Any:
        try:
            return fn(item)
        except Exception as exc:  # noqa: BLE001
            return exc

    return wrapper
