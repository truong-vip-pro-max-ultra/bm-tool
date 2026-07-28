"""Đóng gói ứng dụng thành thư mục .exe bằng Nuitka.

Nuitka biên dịch Python sang C rồi build ra máy nhị phân, nên bản phát hành
**không kèm file .py** — khác hẳn PyInstaller (vốn chỉ nén bytecode, giải nén ra
là đọc được). Chạy: ``python build.py``

Kết quả: ``build/BM-Tool/BM-Tool.exe`` — copy nguyên thư mục đi là chạy được.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
DIST_DIR = BUILD_DIR / "main.dist"  # Nuitka đặt tên theo module gốc
FINAL_DIR = BUILD_DIR / "BM-Tool"

APP_NAME = "BM-Tool"
VERSION = "1.0.0"


def nuitka_args() -> list[str]:
    return [
        sys.executable,
        "-m",
        "nuitka",
        "main.py",
        # --- Dạng đóng gói ---
        "--standalone",              # thư mục kèm runtime, không cần cài Python
        "--enable-plugin=pyside6",   # kéo theo Qt plugin, không thì exe im lặng chết
        "--assume-yes-for-downloads",  # tự tải ccache/gcc phụ trợ nếu thiếu
        # --- Giao diện ---
        "--windows-console-mode=disable",  # ẩn cửa sổ console đen
        "--windows-icon-from-ico=app.ico",
        # --- Thông tin file ---
        f"--output-filename={APP_NAME}.exe",
        f"--output-dir={BUILD_DIR.name}",
        f"--product-name={APP_NAME}",
        f"--file-version={VERSION}",
        f"--product-version={VERSION}",
        "--file-description=Cong cu quan ly nhom tai san Facebook BM",
        # --- Dọn dẹp ---
        "--remove-output",  # xoá thư mục .build trung gian sau khi xong
    ]


def leaked_sources(folder: Path) -> list[Path]:
    """Các file .py lọt vào bản phát hành (không được có, trừ file của Qt runtime)."""
    return [path for path in folder.rglob("*.py") if "PySide6" not in path.parts]


def main() -> int:
    print(">> Sinh icon...")
    subprocess.run([sys.executable, "make_icon.py"], cwd=ROOT, check=True)

    # Xoá bản cũ để không lẫn file thừa của lần build trước.
    for folder in (DIST_DIR, FINAL_DIR):
        if folder.exists():
            shutil.rmtree(folder)

    print(">> Bien dich bang Nuitka (lan dau co the mat 5-15 phut)...")
    subprocess.run(nuitka_args(), cwd=ROOT, check=True)

    DIST_DIR.rename(FINAL_DIR)

    # config.json chua COOKIE - tuyet doi khong duoc di kem ban phat hanh.
    stray = FINAL_DIR / "config.json"
    if stray.exists():
        stray.unlink()
        print("!! Da xoa config.json lot vao ban dong goi")

    leaked = leaked_sources(FINAL_DIR)
    if leaked:
        print(f"!! CANH BAO: con {len(leaked)} file .py trong ban phat hanh:")
        for path in leaked[:10]:
            print(f"   {path.relative_to(FINAL_DIR)}")
        return 1

    exe = FINAL_DIR / f"{APP_NAME}.exe"
    size_mb = sum(p.stat().st_size for p in FINAL_DIR.rglob("*") if p.is_file()) / 1024 / 1024
    print(f">> Xong: {exe}")
    print(f">> Thu muc {FINAL_DIR.name}: {size_mb:.1f} MB, khong co file .py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
