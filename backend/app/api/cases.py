"""1.5 — API hồ sơ.

POST   /api/cases                                   tải ZIP (hoặc 1 PDF) → tạo hồ sơ đã phân loại
GET    /api/cases                                   danh sách (mới nhất trước)
GET    /api/cases/{id}                              toàn bộ case.json
PATCH  /api/cases/{id}                              sửa tay: tên, loại nhà, loại thang, hạn, trạng thái
POST   /api/cases/{id}/reprocess                    chạy lại phân loại + đọc chữ
DELETE /api/cases/{id}?hard=false                   xoá (mặc định chuyển vào _trash)
GET    /api/cases/{id}/drawings                     danh sách bản vẽ
GET    /api/cases/{id}/drawings/{did}/file          tải PDF gốc
GET    /api/cases/{id}/drawings/{did}/pages/{n}     ảnh PNG một trang (?dpi=110)
"""
from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from ..deps import get_store, settings_dep
from ..intake import IntakeError
from ..models import BaseModel, Case, CaseSummary, CaseUpdate, Drawing, HouseType
from ..pipeline import build_case, reprocess
from ..settings import Settings
from ..storage import CaseNotFound, CaseStore

router = APIRouter(prefix="/api/cases", tags=["cases"])


def _load(store: CaseStore, case_id: str) -> Case:
    try:
        return store.load(case_id)
    except CaseNotFound:
        raise HTTPException(404, f"Không có hồ sơ {case_id}")


def _drawing(case: Case, drawing_id: str) -> Drawing:
    d = case.drawing(drawing_id)
    if not d:
        raise HTTPException(404, f"Hồ sơ {case.id} không có bản vẽ {drawing_id}")
    return d


async def _save_upload(upload: UploadFile, settings: Settings) -> Path:
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in (".zip", ".pdf"):
        raise HTTPException(400, "Chỉ nhận file .zip hoặc .pdf")
    fd, tmp = tempfile.mkstemp(suffix=suffix)
    size = 0
    try:
        with open(fd, "wb") as out:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise HTTPException(413, f"File vượt {settings.max_upload_mb} MB")
                out.write(chunk)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return Path(tmp)


@router.post("", response_model=Case, status_code=201)
async def create_case(
    file: UploadFile = File(..., description="ZIP bản vẽ (hoặc 1 file PDF)"),
    project_name: Optional[str] = Form(None, description="Tên công trình theo email; để trống = tự đọc"),
    received_date: Optional[date] = Form(None, description="Ngày nhận yêu cầu (mặc định hôm nay)"),
    due_date: Optional[date] = Form(None, description="Hạn gửi kết quả"),
    house_type: Optional[HouseType] = Form(None, description="Ép loại nhà; để trống = tự nhận theo 「アパート」"),
    store: CaseStore = Depends(get_store),
    settings: Settings = Depends(settings_dep),
):
    tmp = await _save_upload(file, settings)
    try:
        return build_case(store, settings, tmp, file.filename or "upload.zip", project_name=project_name,
                          received_date=received_date, due_date=due_date, house_type=house_type)
    except IntakeError as exc:
        raise HTTPException(400, str(exc))
    finally:
        tmp.unlink(missing_ok=True)


@router.get("", response_model=list[CaseSummary])
def list_cases(received_date: Optional[date] = None, store: CaseStore = Depends(get_store)):
    items = store.summaries()
    if received_date:
        items = [s for s in items if s.received_date == received_date]
    return items


@router.get("/{case_id}", response_model=Case)
def get_case(case_id: str, store: CaseStore = Depends(get_store)):
    return _load(store, case_id)


@router.patch("/{case_id}", response_model=Case)
def update_case(case_id: str, body: CaseUpdate, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    rerun = False
    if body.project_name is not None and body.project_name.strip():
        case.project_name, case.project_name_source = body.project_name.strip(), "user"
        rerun = True
    if body.house_type is not None and case.classification:
        case.classification.house_type = body.house_type
        case.classification.house_type_overridden = True
        rerun = True
    if body.stair_type is not None and case.classification:
        case.classification.stair_type = body.stair_type
        case.classification.stair_type_overridden = True
    if body.due_date is not None:
        case.due_date = body.due_date
    if body.status is not None:
        case.status = body.status
    if rerun:
        return reprocess(store, case)   # thiếu bản vẽ / loại thang phụ thuộc loại nhà
    return store.save(case)


@router.post("/{case_id}/reprocess", response_model=Case)
def reprocess_case(case_id: str, store: CaseStore = Depends(get_store)):
    return reprocess(store, _load(store, case_id))


class DeleteResult(BaseModel):
    id: str
    deleted: bool
    hard: bool
    moved_to: Optional[str] = None


@router.delete("/{case_id}", response_model=DeleteResult)
def delete_case(case_id: str, hard: bool = False, store: CaseStore = Depends(get_store)):
    _load(store, case_id)
    moved = store.delete(case_id, hard=hard)
    return {"id": case_id, "deleted": True, "hard": hard, "moved_to": None if hard else moved.name}


@router.get("/{case_id}/drawings", response_model=list[Drawing])
def list_drawings(case_id: str, type: Optional[str] = None, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    return [d for d in case.drawings if type is None or d.type == type]


@router.get("/{case_id}/drawings/{drawing_id}/file")
def drawing_file(case_id: str, drawing_id: str, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    d = _drawing(case, drawing_id)
    return FileResponse(store.resolve(case_id, d.file), media_type="application/pdf", filename=d.name)


@router.get("/{case_id}/drawings/{drawing_id}/pages/{page}")
def page_image(
    case_id: str, drawing_id: str, page: int,
    dpi: Optional[int] = Query(None, ge=36),
    store: CaseStore = Depends(get_store),
    settings: Settings = Depends(settings_dep),
):
    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz  # type: ignore

    case = _load(store, case_id)
    d = _drawing(case, drawing_id)
    if not 1 <= page <= max(len(d.pages), 1):
        raise HTTPException(404, f"Bản vẽ {drawing_id} chỉ có {len(d.pages)} trang")
    dpi = min(dpi or settings.render_dpi, settings.render_dpi_max)
    cache = store.resolve(case_id, f"cache/pages/{drawing_id}_p{page}_{dpi}.png")
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        with fitz.open(str(store.resolve(case_id, d.file))) as doc:
            pix = doc[page - 1].get_pixmap(dpi=dpi)      # đã áp dụng xoay trang
            tmp = cache.with_suffix(".tmp")
            pix.save(str(tmp), output="png")
            tmp.replace(cache)
    return FileResponse(cache, media_type="image/png")
