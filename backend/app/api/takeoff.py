"""Nối hồ sơ (người 1) với bóc tách + Excel (người 2, app/services).

GET    /api/cases/{id}/takeoff                          trạng thái bóc tách + gợi ý đầu vào
POST   /api/cases/{id}/takeoff                          tạo bóc tách cho hồ sơ (loại nhà + tầng lấy từ phân loại)
PUT    /api/cases/{id}/takeoff/items/{key}              nhập số đo → tính (services.takeoff.set_inputs)
POST   /api/cases/{id}/takeoff/items/{key}/apply-hint   dùng gợi ý làm đầu vào (vẫn phải xác nhận)
POST   /api/cases/{id}/takeoff/items/{key}/confirm      xác nhận (cần tên người làm; 0 phải có lý do)
POST   /api/cases/{id}/takeoff/items/{key}/reopen       mở lại để sửa
POST   /api/cases/{id}/takeoff/export                   ghi Excel mẫu → output/ (chỉ khi mọi hạng mục đã xác nhận)
GET    /api/cases/{id}/output/{file}                    tải file trong output/

Trạng thái lưu ở case.results["takeoff"] (Takeoff.to_dict()), gợi ý ở case.results["takeoff_hints"].
Gợi ý KHÔNG tự thành kết quả: người làm phải bấm apply-hint/nhập tay rồi xác nhận.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import FileResponse
from ..models import BaseModel

from ..deps import get_store, settings_dep
from ..errors import AppError
from ..models import Case, CaseStatus, HouseType
from ..services.excel_writer import fill_workbook
from ..services.takeoff import Takeoff
from ..settings import Settings
from ..storage import CaseNotFound, CaseStore, safe_folder_name

router = APIRouter(prefix="/api/cases", tags=["takeoff"])

BUILDING = {HouseType.kodate: "house", HouseType.apartment: "apartment"}
FLOOR_CODE = {"1階": "1f", "2階": "2f", "3階": "3f", "PH階": "ph", "PH": "ph"}
PACK_SIZES = {"paramount": 6, "mag": 6}        # theo mẫu hiện hành (入数6枚) và core/underfloor.PACK_SIZE


# ------------------------------------------------------------------ kiểu phản hồi (để frontend sinh kiểu TS)

class CalcOut(BaseModel):
    value: Optional[int] = None
    formula: str = ""
    parts: dict[str, Any] = {}
    warnings: list[str] = []
    issues: list[str] = []


class ItemStateOut(BaseModel):
    inputs: dict[str, Any] = {}
    result: Optional[CalcOut] = None
    confirmed: bool = False
    confirmed_by: Optional[str] = None
    confirmed_at: Optional[str] = None
    zero_reason: Optional[str] = None


class ExportOut(BaseModel):
    file: str
    at: str


class TakeoffState(BaseModel):
    exists: bool
    building: Optional[str] = None          # "house" | "apartment"
    floors: list[str] = []
    required: list[str] = []
    unconfirmed: list[str] = []
    items: dict[str, ItemStateOut] = {}
    # gợi ý: novopan_*/mirafoam/underfloor → {inputs, note, zero_reason?}; la_sashes, stair_type, _novopan_warning
    hints: dict[str, Any] = {}
    export: Optional[ExportOut] = None


class ItemResult(BaseModel):
    key: str
    result: Optional[CalcOut] = None
    ok: bool
    inputs: Optional[dict[str, Any]] = None
    zero_reason_hint: Optional[str] = None


class ItemConfirmed(ItemStateOut):
    key: str
    unconfirmed: list[str]


class ItemReopened(BaseModel):
    key: str
    unconfirmed: list[str]


class ConfirmBody(BaseModel):
    worker: str
    zero_reason: Optional[str] = None


class CreateBody(BaseModel):
    floors: Optional[list[str]] = None        # vd ["1f","2f","3f"]; để trống = lấy từ 金物位置図
    overwrite: bool = False
    detect_novopan: bool = True               # đọc ▽ trên 金物位置図 để gợi ý 柱間


# ------------------------------------------------------------------ tiện ích

def _load(store: CaseStore, case_id: str) -> Case:
    try:
        return store.load(case_id)
    except CaseNotFound:
        raise HTTPException(404, f"Không có hồ sơ {case_id}")


def _takeoff(case: Case) -> Takeoff:
    data = case.results.get("takeoff")
    if not data:
        raise AppError("takeoff_missing", "Hồ sơ chưa tạo bóc tách — gọi POST /takeoff trước.", 409)
    return Takeoff.from_dict(data)


def _save(store: CaseStore, case: Case, t: Takeoff) -> Case:
    case.results["takeoff"] = t.to_dict()
    return store.save(case)


def _floors_from_case(case: Case) -> list[str]:
    floors = []
    for d in case.drawings_of("kanamono"):
        for p in d.pages:
            code = FLOOR_CODE.get(p.floor or "")
            if code and code not in floors:
                floors.append(code)
    if not floors:
        for d in case.drawings_of("kozo"):
            for p in d.pages:
                code = FLOOR_CODE.get(p.floor or "")
                if code and code not in floors:
                    floors.append(code)
        if floors and "1f" not in floors:
            floors.insert(0, "1f")
    if not floors:                          # 金物位置図/構造図 không ghi tầng → dùng các trang 平面図 đã nhận tầng
        for d in case.drawings_of("heimen"):
            for p in d.pages:
                code = FLOOR_CODE.get(p.floor or "")
                if code and code not in floors:
                    floors.append(code)
    order = ["1f", "2f", "3f", "ph"]
    return sorted(floors, key=order.index)


def _hints(store: CaseStore, case: Case, building: str, detect_novopan: bool) -> dict[str, Any]:
    """Gợi ý đầu vào từ những gì người 1 đã đọc được. Mỗi gợi ý có 'inputs' + 'note' (căn cứ)."""
    h: dict[str, Any] = {}
    ex = case.extracted

    if detect_novopan and case.drawings_of("kanamono"):
        try:
            from ..pdf_novopan import annotate, read_pdf, spans_by_floor

            d = case.drawings_of("kanamono")[0]
            src = store.resolve(case.id, d.file)
            pages = read_pdf(str(src))
            out = store.resolve(case.id, f"output/{safe_folder_name(Path(d.name).stem)}_ノボパン拾い.pdf")
            if not out.exists():
                annotate(str(src), str(out), pages)
            for floor, spans in spans_by_floor(pages).items():
                code = FLOOR_CODE.get(floor)
                if code:
                    groups = Counter(float(s) for s in spans)
                    h[f"novopan_{code}"] = {
                        "inputs": {"spans_mm": [float(s) for s in spans]},
                        "note": f"Tự đọc ▽ trên {d.name} ({floor}): "
                                + ", ".join(f"{k:g}×{v}" for k, v in sorted(groups.items()))
                                + f". Kiểm tra trên output/{out.name}.",
                    }
            unsure = [m for r in pages for m in r.marks if m.span_mm is None or not m.span_standard]
            if unsure:
                h["_novopan_warning"] = f"{len(unsure)} ký hiệu ▽ chưa xác định chắc 柱間 — đo tay."
        except Exception as exc:   # PDF scan / không có pymupdf → bỏ gợi ý, không chặn
            h["_novopan_warning"] = f"Không tự đọc được 金物位置図: {exc}"

    if building == "house":
        if ex.ub_floor and ex.ub_floor != "1階":
            h["mirafoam"] = {"inputs": {"lengths_mm": []},
                             "zero_reason": f"UB設置階 = {ex.ub_floor} → 1階にUBなし",
                             "note": "仕様書: UB không ở tầng 1 → không có Mirafoam."}
        area = ex.areas.get("floor_1_house") or ex.areas.get("floor_1")
        if area:
            excluded = []
            notes = [f"1階床面積 {area.value} ({area.evidence.text})"]
            if "floor_1_house" in ex.areas:
                notes.append(f"đã là phần nhà ở, không gồm 車庫 (tổng cả 車庫 {ex.areas['floor_1'].value})")
            elif "garage" in ex.areas:
                excluded.append(ex.areas["garage"].value)
                notes.append(f"trừ 車庫 {ex.areas['garage'].value}")
            if "interior_1f" in ex.areas and "residential_1f" in ex.areas:
                rest = round(ex.areas["residential_1f"].value - ex.areas["interior_1f"].value, 2)
                if rest > 0:
                    notes.append(f"住宅部分 − 室内部分 = {rest} m² (thường là ポーチ/玄関土間 — xác nhận rồi thêm vào outside_m2/excluded_m2)")
            h["underfloor"] = {
                "inputs": {"floor_area_m2": area.value, "excluded_m2": excluded, "outside_m2": [], "layout_sheets": None},
                "note": "; ".join(notes) + ". Còn thiếu: 玄関/SIC/UB tầng 1 nếu có, và số tấm 割付 trên 基礎伏図.",
            }
    else:
        codes = Counter(s.code for s in ex.sash_codes)
        if codes:
            h["la_sashes"] = {
                "sashes": [{"code": c, "qty": n} for c, n in sorted(codes.items())],
                "note": "Mã khung cửa đọc trên 平面図/立面図 (số lần xuất hiện ≠ số khung thật nếu một khung hiện ở nhiều bản vẽ) — đối chiếu tay, đánh dấu cửa chính.",
            }
        if case.classification and case.classification.stair_type:
            h["stair_type"] = case.classification.stair_type.value
    return h


def _state(case: Case) -> dict[str, Any]:
    data = case.results.get("takeoff")
    if not data:
        return {"exists": False, "hints": case.results.get("takeoff_hints", {})}
    t = Takeoff.from_dict(data)
    return {
        "exists": True,
        "building": t.building,
        "floors": t.floors,
        "required": t.required,
        "unconfirmed": t.unconfirmed(),
        "items": data["items"],
        "hints": case.results.get("takeoff_hints", {}),
        "export": case.results.get("export"),
    }


# ------------------------------------------------------------------ API

@router.get("/{case_id}/takeoff", response_model=TakeoffState)
def get_takeoff(case_id: str, store: CaseStore = Depends(get_store)):
    return _state(_load(store, case_id))


@router.post("/{case_id}/takeoff", status_code=201, response_model=TakeoffState)
def create_takeoff(case_id: str, body: CreateBody = Body(default_factory=CreateBody), store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    if case.results.get("takeoff") and not body.overwrite:
        raise AppError("takeoff_exists", "Hồ sơ đã có bóc tách — gửi overwrite=true để làm lại từ đầu.", 409)
    if not case.classification:
        raise AppError("not_classified", "Hồ sơ chưa phân loại.", 409)
    building = BUILDING[case.classification.house_type]
    floors = [f.lower() for f in (body.floors or _floors_from_case(case))]
    if not floors:
        raise AppError("floors_unknown", "Không xác định được các tầng từ 金物位置図 — gửi floors, vd [\"1f\",\"2f\"].", 400)
    t = Takeoff(building, floors)
    case.results["takeoff_hints"] = _hints(store, case, building, body.detect_novopan)
    _save(store, case, t)
    return _state(case)


@router.put("/{case_id}/takeoff/items/{key}", response_model=ItemResult)
def set_inputs(case_id: str, key: str, inputs: dict[str, Any] = Body(...), store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    t = _takeoff(case)
    calc = t.set_inputs(key, inputs)
    _save(store, case, t)
    return {"key": key, "result": t.to_dict()["items"][key]["result"], "ok": calc.ok}


@router.post("/{case_id}/takeoff/items/{key}/apply-hint", response_model=ItemResult)
def apply_hint(case_id: str, key: str, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    hint = case.results.get("takeoff_hints", {}).get(key)
    if not hint or "inputs" not in hint:
        raise AppError("no_hint", f"Không có gợi ý cho {key}.", 404)
    t = _takeoff(case)
    inputs = {k: v for k, v in hint["inputs"].items() if v is not None}
    calc = t.set_inputs(key, inputs)
    _save(store, case, t)
    return {"key": key, "inputs": inputs, "result": t.to_dict()["items"][key]["result"], "ok": calc.ok,
            "zero_reason_hint": hint.get("zero_reason")}


@router.post("/{case_id}/takeoff/items/{key}/confirm", response_model=ItemConfirmed)
def confirm(case_id: str, key: str, body: ConfirmBody, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    t = _takeoff(case)
    t.confirm(key, body.worker, body.zero_reason)
    _save(store, case, t)
    return {"key": key, **t.to_dict()["items"][key], "unconfirmed": t.unconfirmed()}


@router.post("/{case_id}/takeoff/items/{key}/reopen", response_model=ItemReopened)
def reopen(case_id: str, key: str, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    t = _takeoff(case)
    t.reopen(key)
    _save(store, case, t)
    return {"key": key, "unconfirmed": t.unconfirmed()}


@router.post("/{case_id}/takeoff/export", response_model=ExportOut)
def export(case_id: str, store: CaseStore = Depends(get_store), settings: Settings = Depends(settings_dep)):
    case = _load(store, case_id)
    t = _takeoff(case)
    values = t.excel_values()                                  # chặn nếu còn hạng mục chưa xác nhận
    name = safe_folder_name(case.project_name)
    out = store.resolve(case.id, f"output/{name}.xlsx")
    if out.exists():                                            # excel_writer không ghi đè → tạo bản mới
        out = out.with_name(f"{name}_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
    fill_workbook(settings.template_path, out, case.project_name, t.building, values,
                  pack_sizes=PACK_SIZES if t.building == "house" else None)
    case.results["export"] = {"file": f"output/{out.name}", "at": datetime.now().astimezone().isoformat()}
    case.status = CaseStatus.calculated
    store.save(case)
    return case.results["export"]


@router.get("/{case_id}/output/{filename}")
def download_output(case_id: str, filename: str, store: CaseStore = Depends(get_store)):
    case = _load(store, case_id)
    try:
        path = store.resolve(case.id, f"output/{filename}")
    except PermissionError:
        raise HTTPException(400, "Tên file không hợp lệ")
    if not path.is_file():
        raise HTTPException(404, f"Không có output/{filename}")
    return FileResponse(path, filename=filename)
