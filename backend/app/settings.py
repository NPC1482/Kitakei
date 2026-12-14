"""Cấu hình chạy server — đọc từ biến môi trường (tiền tố KITAKEI_).

Ví dụ (Windows PowerShell):
    $env:KITAKEI_DATA_ROOT = "\\\\192.168.166.80\\BPO_Prj\\JOB\\2. DATA ENTRY JP\\2.34 KITAKEI\\4. ZUMEN\\3. 本番\\1. Data"
    uvicorn app.main:app --reload
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(f"KITAKEI_{name}", default)


@dataclass(frozen=True)
class Settings:
    # Thư mục gốc chứa hồ sơ: <DATA_ROOT>/<YYYYMMDD>/<tên công trình>/case.json
    data_root: Path = field(default_factory=lambda: Path(_env("DATA_ROOT", "./data")).resolve())

    # Giới hạn ZIP tải lên (chống file quá lớn / zip bomb)
    max_upload_mb: int = field(default_factory=lambda: int(_env("MAX_UPLOAD_MB", "300")))
    max_unzipped_mb: int = field(default_factory=lambda: int(_env("MAX_UNZIPPED_MB", "1500")))
    max_files: int = field(default_factory=lambda: int(_env("MAX_FILES", "500")))

    # Mẫu Excel (người 2): backend/assets/template/ケイアイスター不動産 積算.xlsx
    template_path: Path = field(default_factory=lambda: Path(_env(
        "TEMPLATE", str(Path(__file__).resolve().parent.parent / "assets" / "template" / "ケイアイスター不動産 積算.xlsx")
    )))

    # Giao diện đã build (frontend/dist). Có thư mục này thì backend phục vụ luôn giao diện ở "/".
    frontend_dist: Path = field(default_factory=lambda: Path(_env(
        "FRONTEND_DIST", str(Path(__file__).resolve().parents[2] / "frontend" / "dist")
    )))

    # Ảnh trang PDF
    render_dpi: int = field(default_factory=lambda: int(_env("RENDER_DPI", "110")))
    render_dpi_max: int = field(default_factory=lambda: int(_env("RENDER_DPI_MAX", "300")))

    # Ngày giờ dùng múi giờ Việt Nam để đặt thư mục theo "ngày nhận yêu cầu"
    timezone: str = field(default_factory=lambda: _env("TIMEZONE", "Asia/Ho_Chi_Minh"))

    # CORS cho giao diện web chạy ở cổng khác (phân tách bằng dấu phẩy)
    cors_origins: tuple = field(
        default_factory=lambda: tuple(o.strip() for o in _env("CORS_ORIGINS", "*").split(",") if o.strip())
    )

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def max_unzipped_bytes(self) -> int:
        return self.max_unzipped_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
