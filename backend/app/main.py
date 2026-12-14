"""1.1 — Khung FastAPI.

Chạy:   uvicorn app.main:app --reload            (tài liệu API: http://127.0.0.1:8000/docs)
Test:   create_app(Settings(data_root=...))       (mỗi test một thư mục dữ liệu riêng)
"""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .api import ROUTERS
from .errors import AppError
from .settings import Settings, get_settings
from .storage import CaseStore


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="Ukitake — KITAKEI 図面拾い出し",
        version=__version__,
        description="Nhận ZIP bản vẽ → hồ sơ đã phân loại (case.json) → bóc tách khối lượng.",
    )
    app.state.settings = settings
    app.state.store = CaseStore(settings.data_root)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError):
        # lỗi nghiệp vụ của người 2 (services/) → JSON có mã để giao diện hiển thị
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "detail": exc.message})

    for router in ROUTERS:
        app.include_router(router)

    @app.get("/health", tags=["system"])
    def health():
        return {"status": "ok", "version": __version__, "data_root": str(settings.data_root)}

    _mount_frontend(app, settings)
    return app


def _mount_frontend(app: FastAPI, settings: Settings) -> None:
    """Phục vụ giao diện đã build (npm run build → frontend/dist) để chỉ cần chạy một server.

    Khi phát triển giao diện thì dùng `npm run dev` (cổng 5173, proxy /api về đây) thay vì bản build.
    """
    dist = settings.frontend_dist
    index = dist / "index.html"
    if not index.is_file():
        return
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        # /api/... không khớp route nào → 404 JSON như bình thường, không trả trang giao diện
        if path.startswith("api/") or path == "api":
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        f = (dist / path).resolve()
        if path and f.is_file() and dist.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(index)   # đường dẫn của React Router (/cases/…) → index.html


app = create_app()
