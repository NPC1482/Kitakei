"""Phụ thuộc dùng chung cho các router (người 2, 3 dùng y như vậy).

    from fastapi import APIRouter, Depends
    from app.deps import get_store
    from app.storage import CaseStore

    router = APIRouter(prefix="/api/cases", tags=["calc"])

    @router.post("/{case_id}/calculate")
    def calculate(case_id: str, store: CaseStore = Depends(get_store)):
        case = store.load(case_id)
        ...                                  # đọc case.drawings / case.extracted
        case.results["calc"] = {...}         # ghi kết quả vào khoá riêng của mình
        store.save(case)
"""
from __future__ import annotations

from fastapi import Request

from .settings import Settings
from .storage import CaseStore


def settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_store(request: Request) -> CaseStore:
    return request.app.state.store
