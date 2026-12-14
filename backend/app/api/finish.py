"""Người 2 — bước cuối: ghi phép tính lên bản vẽ và đóng gói gửi trả.

POST /api/cases/{id}/annotate   ghi phép tính (+ vòng/khung) của một hạng mục lên một trang bản vẽ → output/*.pdf
POST /api/cases/{id}/package    ZIP file trong output/ + nháp email .eml (KHÔNG gửi) → package/
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..deps import get_store
from ..errors import AppError
from ..models import Case
from ..services.annotate import Mark, annotate_pdf
from ..services.package import build_draft, make_zip, write_eml
from ..services.takeoff import Takeoff
from ..storage import CaseNotFound, CaseStore, safe_folder_name

router = APIRouter(prefix="/api/cases/{case_id}", tags=["finish"])


class MarkBody(BaseModel):
    kind: str                      # "circle" | "rect"
    x: float
    y: float
    w: float = 20                  # circle: bán kính
    h: float = 20


class AnnotateBody(BaseModel):
    key: str                       # hạng mục có phép tính để ghi
    drawing_id: str
    page: int = 1
    x: float = 24                  # điểm PDF, theo trang như đang hiển thị
    y: float = 24
    fontsize: float = 12
    marks: list[MarkBody] = Field(default_factory=list)


class PackageBody(BaseModel):
    requester: str                                              # người gửi yêu cầu (ô To)
    thread_addresses: list[str] = Field(default_factory=list)   # mọi địa chỉ trong thư yêu cầu
    cc_fixed: list[str] = Field(default_factory=list)           # Cc cố định
    subject: Optional[str] = None


def _load(store: CaseStore, case_id: str) -> Case:
    try:
        return store.load(case_id)
    except CaseNotFound:
        raise HTTPException(404, f"Không có hồ sơ {case_id}")


def _takeoff(case: Case) -> Takeoff:
    data = case.results.get("takeoff")
    if not data:
        raise AppError("takeoff_missing", "Hồ sơ chưa tạo bóc tách.", 409)
    return Takeoff.from_dict(data)


@router.post("/annotate")
def annotate(case_id: str, body: AnnotateBody, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    t = _takeoff(case)
    if body.key not in t.items:
        raise AppError("unknown_item", f"Hạng mục {body.key!r} không có trong hồ sơ.", 404)
    result = t.items[body.key].result
    if result is None or not result.formula:
        raise AppError("no_formula", f"{body.key} chưa có phép tính để ghi.", 409)
    d = case.drawing(body.drawing_id)
    if d is None:
        raise AppError("drawing_not_found", f"Không có bản vẽ {body.drawing_id}", 404)
    stem = safe_folder_name(f"{case.project_name}_{body.key}")
    out = store.resolve(case_id, f"output/{stem}_{body.drawing_id}_p{body.page}.pdf")
    annotate_pdf(store.resolve(case_id, d.file), out, body.page, f"{body.key}\n{result.formula}",
                 x=body.x, y=body.y, fontsize=body.fontsize,
                 marks=[Mark(m.kind, m.x, m.y, m.w, m.h) for m in body.marks])      # type: ignore[arg-type]
    return {"file": f"output/{out.name}"}


@router.post("/package")
def package(case_id: str, body: PackageBody, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    out_dir = store.resolve(case_id, "output")
    files = sorted(p for p in out_dir.glob("*") if p.is_file()) if out_dir.exists() else []
    if not any(p.suffix == ".xlsx" for p in files):
        raise AppError("not_exported", "Chưa xuất Excel — xuất trước khi đóng gói.", 409)
    stem = safe_folder_name(case.project_name)
    pkg = store.resolve(case_id, "package")
    draft = build_draft(case.project_name, pkg / f"{stem}.zip", body.requester, body.thread_addresses,
                        body.cc_fixed, body.subject)       # kiểm tra người nhận TRƯỚC khi tạo file
    zip_path = make_zip(files, pkg / f"{stem}.zip")
    eml = write_eml(draft, zip_path, pkg / f"{stem}.eml")
    return {"zip": f"package/{zip_path.name}", "eml": f"package/{eml.name}", "to": draft.to, "cc": draft.cc,
            "subject": draft.subject, "sent": False}
