"""Người 2 — bóc tách và xuất kết quả của một hồ sơ.

GET    /api/cases/{id}/takeoff                         trạng thái các hạng mục + gợi ý từ bản vẽ (tự khởi tạo lần đầu)
POST   /api/cases/{id}/takeoff/annotate                ghi phép tính (+ vòng/khung đánh dấu) lên một trang bản vẽ → output/*.pdf
POST   /api/cases/{id}/takeoff/package                 ZIP output/ + nháp email .eml (không gửi) trong package/
PUT    /api/cases/{id}/takeoff/floors                  đặt lại danh sách tầng, vd {"floors": ["1f","2f"]}
PUT    /api/cases/{id}/takeoff/items/{key}             nhập số đo → tính (trả Calc: value, formula, parts, warnings, issues)
POST   /api/cases/{id}/takeoff/items/{key}/confirm     {"worker": "...", "zero_reason": "..."}
POST   /api/cases/{id}/takeoff/items/{key}/reopen
POST   /api/cases/{id}/takeoff/export                  ghi Excel vào output/ của hồ sơ (không ghi đè)

key: novopan_1f|2f|3f|ph, mirafoam, underfloor (nhà riêng); novopan_*, akw50, br75, la, plastic_posts (căn hộ).
Kết quả lưu ở case.results["takeoff"].
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..deps import get_store
from ..errors import AppError
from ..models import Case, CaseStatus, HouseType
from ..services.annotate import Mark, annotate_pdf
from ..services.excel_writer import fill_workbook
from ..services.package import build_draft, make_zip, write_eml
from ..services.takeoff import Takeoff
from ..storage import CaseNotFound, CaseStore, safe_folder_name

router = APIRouter(prefix="/api/cases/{case_id}/takeoff", tags=["takeoff"])

TEMPLATE = Path(__file__).resolve().parents[2] / "assets" / "template" / "ケイアイスター不動産 積算.xlsx"
PACK_SIZES = {"paramount": 6, "mag": 6}
KEY = "takeoff"


class InputsBody(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)


class ConfirmBody(BaseModel):
    worker: str
    zero_reason: Optional[str] = None


class FloorsBody(BaseModel):
    floors: list[str]


def _case(store: CaseStore, case_id: str) -> Case:
    try:
        return store.load(case_id)
    except CaseNotFound:
        raise AppError("case_not_found", f"Không có hồ sơ {case_id}", 404)


def building_of(case: Case) -> str:
    if not case.classification:
        raise AppError("not_classified", "Hồ sơ chưa được phân loại (loại nhà).", 409)
    return "house" if case.classification.house_type == HouseType.kodate else "apartment"


def floors_of(case: Case) -> list[str]:
    """Tầng có trong hồ sơ, theo các trang 平面図 đã nhận ra tầng (1階 → 1f); mặc định chỉ 1f."""
    found = {p.floor[0] + "f" for d in case.drawings_of("heimen") for p in d.pages
             if p.floor and p.floor[0] in "123"}
    return sorted(found) or ["1f"]


def _takeoff(case: Case) -> Takeoff:
    data = case.results.get(KEY)
    return Takeoff.from_dict(data) if data else Takeoff(building_of(case), floors_of(case))


def _save(store: CaseStore, case: Case, t: Takeoff) -> None:
    case.results[KEY] = t.to_dict()
    store.save(case)


def suggestions(case: Case) -> dict[str, Any]:
    """Số đọc được từ bản vẽ để điền sẵn — người làm vẫn phải đối chiếu."""
    ex = case.extracted
    return {
        "areas": {k: v.model_dump() for k, v in ex.areas.items()},
        "ub_floor": ex.ub_floor,
        "sash_codes": [s.model_dump() for s in ex.sash_codes],
    }


def _view(case: Case, t: Takeoff) -> dict[str, Any]:
    return {**t.to_dict(), "required": t.required, "unconfirmed": t.unconfirmed(),
            "suggestions": suggestions(case)}


@router.get("")
def get_takeoff(case_id: str, store: CaseStore = Depends(get_store)):
    case = _case(store, case_id)
    t = _takeoff(case)
    if KEY not in case.results:
        _save(store, case, t)
    return _view(case, t)


@router.put("/floors")
def set_floors(case_id: str, body: FloorsBody, store: CaseStore = Depends(get_store)):
    case = _case(store, case_id)
    old, new = _takeoff(case), Takeoff(building_of(case), body.floors)
    for k in new.items:                      # giữ lại những gì đã nhập ở hạng mục còn tồn tại
        new.items[k] = old.items.get(k, new.items[k])
    _save(store, case, new)
    return _view(case, new)


@router.put("/items/{key}")
def put_item(case_id: str, key: str, body: InputsBody, store: CaseStore = Depends(get_store)):
    case = _case(store, case_id)
    t = _takeoff(case)
    result = t.set_inputs(key, body.inputs)
    _save(store, case, t)
    return {"key": key, "result": result, "unconfirmed": t.unconfirmed()}


@router.post("/items/{key}/confirm")
def confirm_item(case_id: str, key: str, body: ConfirmBody, store: CaseStore = Depends(get_store)):
    case = _case(store, case_id)
    t = _takeoff(case)
    t.confirm(key, body.worker, body.zero_reason)
    _save(store, case, t)
    return _view(case, t)


@router.post("/items/{key}/reopen")
def reopen_item(case_id: str, key: str, store: CaseStore = Depends(get_store)):
    case = _case(store, case_id)
    t = _takeoff(case)
    t.reopen(key)
    _save(store, case, t)
    return _view(case, t)


@router.post("/export")
def export(case_id: str, store: CaseStore = Depends(get_store)):
    case = _case(store, case_id)
    t = _takeoff(case)
    values = t.excel_values()                # 409 nếu còn hạng mục chưa xác nhận
    out = store.resolve(case_id, f"output/{safe_folder_name(case.project_name)}.xlsx")
    fill_workbook(TEMPLATE, out, case.project_name, t.building, values,
                  PACK_SIZES if t.building == "house" else None)
    case.status = CaseStatus.calculated
    _save(store, case, t)
    return {"file": f"output/{out.name}", "values": values}


class MarkBody(BaseModel):
    kind: str
    x: float
    y: float
    w: float = 20
    h: float = 20


class AnnotateBody(BaseModel):
    key: str                      # hạng mục có phép tính để ghi
    drawing_id: str
    page: int = 1
    x: float = 24                 # điểm PDF, theo trang như đang hiển thị
    y: float = 24
    fontsize: float = 12
    marks: list[MarkBody] = Field(default_factory=list)


@router.post("/annotate")
def annotate(case_id: str, body: AnnotateBody, store: CaseStore = Depends(get_store)):
    case = _case(store, case_id)
    t = _takeoff(case)
    if body.key not in t.items:
        raise AppError("unknown_item", f"Hạng mục {body.key!r} không có trong hồ sơ.", 404)
    st = t.items[body.key]
    if st.result is None or not st.result.formula:
        raise AppError("no_formula", f"{body.key} chưa có phép tính để ghi.", 409)
    d = case.drawing(body.drawing_id)
    if d is None:
        raise AppError("drawing_not_found", f"Không có bản vẽ {body.drawing_id}", 404)
    stem = safe_folder_name(f"{case.project_name}_{body.key}")
    out = store.resolve(case_id, f"output/{stem}_{body.drawing_id}_p{body.page}.pdf")
    annotate_pdf(store.resolve(case_id, d.file), out, body.page, f"{body.key}\n{st.result.formula}",
                 x=body.x, y=body.y, fontsize=body.fontsize,
                 marks=[Mark(m.kind, m.x, m.y, m.w, m.h) for m in body.marks])      # type: ignore[arg-type]
    return {"file": f"output/{out.name}"}


class PackageBody(BaseModel):
    requester: str                                        # người gửi yêu cầu (ô To)
    thread_addresses: list[str] = Field(default_factory=list)   # mọi địa chỉ trong thư yêu cầu (người nhận/Cc)
    cc_fixed: list[str] = Field(default_factory=list)           # Cc cố định (Wakabayashi, ALVN…)
    subject: Optional[str] = None


@router.post("/package")
def package(case_id: str, body: PackageBody, store: CaseStore = Depends(get_store)):
    case = _case(store, case_id)
    out_dir = store.resolve(case_id, "output")
    files = sorted(p for p in out_dir.glob("*") if p.is_file()) if out_dir.exists() else []
    if not any(p.suffix == ".xlsx" for p in files):
        raise AppError("not_exported", "Chưa xuất Excel — xuất trước khi đóng gói.", 409)
    stem = safe_folder_name(case.project_name)
    pkg = store.resolve(case_id, "package")
    draft = build_draft(case.project_name, pkg / f"{stem}.zip", body.requester, body.thread_addresses,
                        body.cc_fixed, body.subject)            # kiểm tra người nhận TRƯỚC khi tạo file
    zip_path = make_zip(files, pkg / f"{stem}.zip")
    eml = write_eml(draft, zip_path, pkg / f"{stem}.eml")
    return {"zip": f"package/{zip_path.name}", "eml": f"package/{eml.name}", "to": draft.to, "cc": draft.cc,
            "subject": draft.subject, "sent": False}
