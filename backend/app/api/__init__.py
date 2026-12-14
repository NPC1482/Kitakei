"""Danh sách router. Người 2/3 thêm router của mình vào ROUTERS — không cần sửa main.py."""
from .cases import router as cases_router
from .takeoff import router as takeoff_router

ROUTERS = [
    cases_router,
    takeoff_router,
]
