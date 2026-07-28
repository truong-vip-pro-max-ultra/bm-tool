"""Lưu / đọc cấu hình người dùng (config.json cạnh file chương trình)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _base_dir() -> Path:
    """Thư mục chứa chương trình — cạnh file .exe khi đã đóng gói Nuitka."""
    # Nuitka đặt '__compiled__' vào module đã biên dịch; PyInstaller đặt sys.frozen.
    if "__compiled__" in globals() or getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


CONFIG_PATH = _base_dir() / "config.json"

DEFAULTS: dict[str, Any] = {
    "cookie": "",
    "remember_cookie": True,
    "last_bm_id": "",
    "threads": 3,
    "delay_min": 1.0,
    "delay_max": 2.5,
    "timeout": 30,
    "retry": 1,
    "batch_size": 50,
    "theme": "dark",
    "group_prefix": "Nhóm",
    "group_count": 3,
    "split_mode": "even",
    "per_group": 50,
    "allow_duplicate": False,
    "shuffle": False,
}


class Config:
    """Kho cấu hình dạng key-value, tự ghi xuống đĩa khi ``save()``."""

    def __init__(self, path: Path = CONFIG_PATH) -> None:
        self.path = path
        self.data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(raw, dict):
            # Chỉ nhận các khoá đã biết để file cũ không làm hỏng cấu hình mới.
            self.data.update({k: v for k, v in raw.items() if k in DEFAULTS})

    def save(self) -> None:
        payload = dict(self.data)
        if not payload.get("remember_cookie"):
            payload["cookie"] = ""
        try:
            self.path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass  # Không cho lỗi ghi file làm sập ứng dụng.

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def update(self, values: dict[str, Any]) -> None:
        self.data.update(values)

    # Tiện dùng cho tầng task
    @property
    def delay_range(self) -> tuple[float, float]:
        low = float(self.get("delay_min"))
        high = float(self.get("delay_max"))
        return (low, high) if high >= low else (high, low)
