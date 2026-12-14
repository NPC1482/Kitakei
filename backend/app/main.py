"""1.1 — Khung FastAPI.

Chạy:   uvicorn app.main:app --reload            (tài liệu API: http://127.0.0.1:8000/docs)
Test:   create_app(Settings(data_root=...))       (mỗi test một thư mục dữ liệu riêng)
"""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api import ROUTERS
from .errors import AppError
from .settings import Settings, get_settings
from .storage import CaseStore


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="KITAKEI 図面拾い出し",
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
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "detail": exc.message})

    for router in ROUTERS:
        app.include_router(router)

    @app.get("/health", tags=["system"])
    def health():
        return {"status": "ok", "version": __version__, "data_root": str(settings.data_root)}

    return app


app = create_app()
