"""Danh sách router. Thêm router mới vào ROUTERS — không cần sửa main.py."""
from .cases import router as cases_router
from .finish import router as finish_router
from .takeoff import router as takeoff_router

ROUTERS = [
    cases_router,      # người 1: hồ sơ và đầu vào
    takeoff_router,    # nối hồ sơ ↔ services/takeoff + excel_writer (người 2)
    finish_router,     # annotate PDF + package ZIP/.eml (người 2)
]
