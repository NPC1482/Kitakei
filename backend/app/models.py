"""Cấu trúc dữ liệu của hồ sơ (case.json). Người 2 đọc/ghi qua các model này.

Quy ước:
- Đường dẫn trong case.json luôn TƯƠNG ĐỐI so với thư mục hồ sơ (chuyển máy/ổ mạng không hỏng).
- Mỗi lần đổi cấu trúc thì tăng SCHEMA_VERSION.
"""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel as _PydanticModel, ConfigDict, Field


class BaseModel(_PydanticModel):
    # Trong phản hồi API, trường có giá trị mặc định luôn có mặt → OpenAPI ghi là bắt buộc,
    # frontend (TypeScript sinh tự động) không phải kiểm tra undefined.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

SCHEMA_VERSION = 1


class HouseType(str, Enum):
    kodate = "kodate"        # nhà riêng 戸建て
    apartment = "apartment"  # nhà căn hộ アパート


class StairType(str, Enum):
    wood = "wood"            # 木階段 (buồng thang tính như một phòng)
    steel = "steel"          # 鉄骨階段 (tính cả hai mặt tường trong buồng thang)
    unknown = "unknown"


class CaseStatus(str, Enum):
    received = "received"        # đã giải nén
    classified = "classified"    # đã phân loại xong (đầu ra của người 1)
    needs_check = "needs_check"  # thiếu bản vẽ bắt buộc / có điểm cần xác nhận
    calculated = "calculated"    # người 2 dùng
    delivered = "delivered"      # đã gửi kết quả


class Evidence(BaseModel):
    """Chỗ lấy ra một thông tin — để người làm mở đúng trang kiểm tra."""
    drawing_id: Optional[str] = None
    page: Optional[int] = None
    text: str = ""


class AreaValue(BaseModel):
    value: float
    unit: str = "m2"
    evidence: Evidence = Field(default_factory=Evidence)


class SashCode(BaseModel):
    code: str
    width_mm: int
    height_mm: int
    counted_for_la: bool          # cao < 1800 → thuộc phạm vi màng LA (chưa loại cửa chính)
    drawing_id: str
    page: int


class PageInfo(BaseModel):
    page: int                     # đánh số từ 1
    title: Optional[str] = None   # vd "1階耐力壁・金物位置図"
    scale: Optional[int] = None   # 50 → 1/50
    floor: Optional[str] = None   # "1階" / "2階" / "3階"
    rotation: int = 0
    has_text: bool = True         # False = bản scan, không đọc chữ được


class Drawing(BaseModel):
    id: str                       # "d01", "d02"… ổn định theo thứ tự tên file
    file: str                     # đường dẫn tương đối trong hồ sơ, vd "drawings/xxx.pdf"
    name: str                     # tên file gốc
    type: str                     # mã loại: kanamono, heimen, ritsumen…
    type_label: str               # tên Nhật: 金物位置図, 平面図…
    type_source: str              # "filename" | "title" | "unknown"
    revision: Optional[str] = None  # 新規 / 変更 (từ tên file)
    file_date: Optional[str] = None  # YYYYMMDD ở đầu tên file
    pages: list[PageInfo] = Field(default_factory=list)
    size_bytes: int = 0


class MissingDrawing(BaseModel):
    type: str
    type_label: str
    needed_for: list[str]
    substitute: Optional[str] = None   # bản vẽ có thể dùng thay, nếu có trong hồ sơ
    message: str


class Classification(BaseModel):
    house_type: HouseType
    house_type_reason: str
    house_type_overridden: bool = False
    drawing_counts: dict[str, int] = Field(default_factory=dict)
    missing_required: list[MissingDrawing] = Field(default_factory=list)
    missing_optional: list[MissingDrawing] = Field(default_factory=list)
    stair_type: Optional[StairType] = None          # chỉ với nhà căn hộ
    stair_type_overridden: bool = False
    stair_evidence: list[Evidence] = Field(default_factory=list)


class Extracted(BaseModel):
    project_name_candidates: list[dict[str, Any]] = Field(default_factory=list)
    areas: dict[str, AreaValue] = Field(default_factory=dict)
    sash_codes: list[SashCode] = Field(default_factory=list)
    ub_floor: Optional[str] = None                  # "1階"/"2階" từ 仕様書 (UB設置階)
    insulation_maker: Optional[str] = None          # 使用断熱材ﾒｰｶｰ
    scanned_pages: list[Evidence] = Field(default_factory=list)


class Case(BaseModel):
    schema_version: int = SCHEMA_VERSION
    id: str
    project_name: str
    project_name_source: str            # "user" | "filename" | "title" | "zip"
    received_date: date
    due_date: Optional[date] = None
    status: CaseStatus = CaseStatus.received
    created_at: datetime
    updated_at: datetime
    source_zip: Optional[str] = None    # "input/<tên zip>"
    root: str                           # "<YYYYMMDD>/<tên công trình>" (tương đối với DATA_ROOT)
    drawings: list[Drawing] = Field(default_factory=list)
    other_files: list[str] = Field(default_factory=list)   # file không phải PDF (xlsx, ảnh…)
    classification: Optional[Classification] = None
    extracted: Extracted = Field(default_factory=Extracted)
    intake_warnings: list[str] = Field(default_factory=list)   # lúc giải nén
    warnings: list[str] = Field(default_factory=list)          # lúc phân loại/đọc chữ (tính lại mỗi lần reprocess)
    # Chỗ để người 2/3 ghi kết quả của mình mà không phải sửa model của người 1
    results: dict[str, Any] = Field(default_factory=dict)

    def drawing(self, drawing_id: str) -> Optional[Drawing]:
        return next((d for d in self.drawings if d.id == drawing_id), None)

    def drawings_of(self, type_code: str) -> list[Drawing]:
        return [d for d in self.drawings if d.type == type_code]


class CaseSummary(BaseModel):
    id: str
    project_name: str
    house_type: Optional[HouseType] = None
    received_date: date
    due_date: Optional[date] = None
    status: CaseStatus
    drawing_count: int
    missing_required: int
    updated_at: datetime


class CaseUpdate(BaseModel):
    """PATCH /api/cases/{id}: sửa tay sau khi kiểm tra."""
    project_name: Optional[str] = None
    house_type: Optional[HouseType] = None
    stair_type: Optional[StairType] = None
    due_date: Optional[date] = None
    status: Optional[CaseStatus] = None
