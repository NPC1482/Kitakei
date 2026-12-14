"""Ghi kết quả vào bản sao Excel mẫu「ケイアイスター不動産 積算.xlsx」(nhà riêng và căn hộ).

Chỉ ghi: B2 (tên công trình), cột C của khối đúng loại công trình, và (nhà riêng có tầng PH) dòng 28.
Khối còn lại để trống; C15/C18 là công thức của mẫu nên không ghi. Không bao giờ ghi đè file đã có.
"""
from __future__ import annotations

import io
import numbers
import re
import unicodedata
from copy import copy
from fractions import Fraction
from pathlib import Path
from typing import Any, Mapping, Optional

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from ..errors import AppError

CASE_NAME_CELL = "B2"

HOUSE_CELLS: dict[str, str] = {
    "mirafoam": "C22", "underfloor_paramount": "C23", "underfloor_mag": "C24",
    "novopan_1f": "C25", "novopan_2f": "C26", "novopan_3f": "C27",
}
APARTMENT_CELLS: dict[str, str] = {
    "novopan_1f": "C6", "novopan_2f": "C7", "novopan_3f": "C8",
    "akw50": "C9", "br75": "C10", "la": "C11", "plastic_posts": "C12",
    "cap_total_mm": "C13", "cap_locations": "C14",      # C15 = công thức của mẫu
    "sash_width_mm": "C16", "sash_count": "C17",         # C18 = công thức của mẫu
}
CELLS = {"house": HOUSE_CELLS, "apartment": APARTMENT_CELLS}
REQUIRED = {
    "house": ("mirafoam", "underfloor_paramount", "underfloor_mag"),
    "apartment": ("akw50", "br75", "la", "plastic_posts", "cap_total_mm", "cap_locations",
                  "sash_width_mm", "sash_count"),
}
FLOOR_KEYS = ("novopan_1f", "novopan_2f", "novopan_3f")   # thiếu → 0
INTEGER_KEYS = {"mirafoam", "underfloor_paramount", "underfloor_mag", *FLOOR_KEYS, "akw50", "br75", "la",
                "plastic_posts", "cap_locations", "sash_count", "novopan_ph"}   # còn lại (mm) cho phép số lẻ
PH_KEY, PH_ROW, PH_STYLE_ROW, PH_LABEL, PH_UNIT = "novopan_ph", 28, 27, "ノボパン（PH階）", "枚"

# Nhãn cột B phải chứa chuỗi này — chặn ghi nhầm ô nếu mẫu đổi bố cục.
EXPECTED_LABELS = {
    "house": {"B21": "戸建て", "B22": "ミラフォ", "B23": "パラマウント", "B24": "マグ",
              "B25": "ノボパン（1階）", "B26": "ノボパン（2階）", "B27": "ノボパン（3階）"},
    "apartment": {"B5": "アパート", "B6": "ノボパン（1階）", "B7": "ノボパン（2階）", "B8": "ノボパン（3階）",
                  "B9": "AKW-50", "B10": "BR-75", "B11": "LA", "B12": "プラ束", "B13": "笠木全長",
                  "B14": "笠木施工箇所数", "B16": "サッシ幅寸法", "B17": "サッシ個数"},
}
PACK_LABEL_CELLS = {"paramount": "B23", "mag": "B24"}
_PACK_RE = re.compile(r"入数\s*(\d+)\s*枚")
_HINT = "Dùng mẫu đi kèm trong backend/assets/template hoặc sửa lại mẫu cho đúng bố cục."


def fill_workbook(template_path: str | Path, out_path: str | Path, case_name: str, building: str,
                  values: Mapping[str, Any], pack_sizes: Optional[Mapping[str, int]] = None) -> Path:
    """Tạo `out_path` từ mẫu, ghi tên công trình và số lượng; trả về đường dẫn file đã tạo.

    building: "house" (nhà riêng) hoặc "apartment" (căn hộ). pack_sizes ({"paramount": 6, "mag": 6}) có
    thì nhãn「入数N枚」ở B23/B24 phải khớp (chỉ với nhà riêng).
    """
    if building not in CELLS:
        raise AppError("bad_building", f"Loại công trình không hợp lệ: {building!r}", 400)
    template_path, out_path = Path(template_path), Path(out_path)
    if out_path.exists():
        raise AppError("output_exists", f"File {out_path.name} đã tồn tại — không ghi đè.", 409)
    if not template_path.is_file():
        raise AppError("template_missing", f"Không tìm thấy mẫu Excel: {template_path}", 500)
    if not str(case_name or "").strip():
        raise AppError("case_name_empty", "Chưa có tên công trình để ghi vào ô B2.", 400)

    cleaned = _clean(building, values)
    wb = openpyxl.load_workbook(template_path)
    ws = wb.worksheets[0]
    _check_layout(ws, building)
    if building == "house" and pack_sizes is not None:
        _check_pack_labels(ws, pack_sizes)

    ws[CASE_NAME_CELL] = case_name
    for key, cell in CELLS[building].items():
        ws[cell] = cleaned[key]
    if PH_KEY in cleaned:
        _write_ph_row(ws, cleaned[PH_KEY])
    _save_new(wb, out_path)
    return out_path


def _number(key: str, value: Any) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (numbers.Real, Fraction)):
        raise AppError("excel_bad_value", f"Giá trị {key} không phải số: {value!r}", 400)
    num = Fraction(value) if not isinstance(value, Fraction) else value
    if num < 0:
        raise AppError("excel_bad_value", f"Giá trị {key} không được âm: {value!r}", 400)
    if key in INTEGER_KEYS:
        if num.denominator != 1:
            raise AppError("excel_bad_value", f"Giá trị {key} phải là số nguyên: {value!r}", 400)
        return int(num)
    return int(num) if num.denominator == 1 else float(num)


def _clean(building: str, values: Mapping[str, Any]) -> dict[str, int | float]:
    allowed = set(CELLS[building]) | ({PH_KEY} if building == "house" else set())
    unknown = sorted(set(values) - allowed)
    if unknown:
        raise AppError("excel_unknown_key", f"Khóa không hợp lệ cho {building}: {', '.join(unknown)}", 400)
    missing = [k for k in REQUIRED[building] if values.get(k) is None]
    if missing:
        raise AppError("excel_missing_value", f"Chưa có số lượng cho: {', '.join(missing)} — không tự ghi 0.", 400)
    cleaned = {k: _number(k, values[k]) for k in REQUIRED[building]}
    for k in FLOOR_KEYS:
        cleaned[k] = 0 if values.get(k) is None else _number(k, values[k])
    if values.get(PH_KEY) is not None:
        cleaned[PH_KEY] = _number(PH_KEY, values[PH_KEY])
    return cleaned


def _check_layout(ws: Worksheet, building: str) -> None:
    for cell, needle in EXPECTED_LABELS[building].items():
        label = str(ws[cell].value or "")
        if needle not in label:
            raise AppError("template_layout",
                           f"Mẫu Excel không đúng bố cục: ô {cell} là「{label}」, cần chứa「{needle}」. {_HINT}", 409)
    ph = ws.cell(PH_ROW, 2).value
    if building == "house" and ph not in (None, "") and "PH" not in str(ph):
        raise AppError("template_layout", f"Mẫu Excel không đúng bố cục: dòng {PH_ROW} đã có「{ph}」. {_HINT}", 409)


def label_pack_size(label: Any) -> Optional[int]:
    """Số N trong「入数N枚」(chấp nhận chữ số toàn độ rộng); không ghi → None."""
    m = _PACK_RE.search(unicodedata.normalize("NFKC", str(label or "")))
    return int(m.group(1)) if m else None


def _check_pack_labels(ws: Worksheet, pack_sizes: Mapping[str, int]) -> None:
    for brand, cell in PACK_LABEL_CELLS.items():
        size, written = pack_sizes.get(brand), label_pack_size(ws[cell].value)
        if size is None or written is None or written == int(size):
            continue
        raise AppError("template_layout",
                       f"Mẫu ghi「{ws[cell].value}」ở ô {cell} (入数{written}枚) nhưng tính {int(size)} tấm/kiện. "
                       f"Không xuất để nhãn và số không lệch nhau. {_HINT}", 409)


def _write_ph_row(ws: Worksheet, sheets: int) -> None:
    for col in range(1, ws.max_column + 1):
        src = ws.cell(PH_STYLE_ROW, col)
        if src.has_style:
            ws.cell(PH_ROW, col)._style = copy(src._style)
    ws.row_dimensions[PH_ROW].height = ws.row_dimensions[PH_STYLE_ROW].height
    ws.cell(PH_ROW, 2, PH_LABEL)
    ws.cell(PH_ROW, 3, sheets)
    ws.cell(PH_ROW, 4, PH_UNIT)


def _save_new(wb: openpyxl.Workbook, out_path: Path) -> None:
    buf = io.BytesIO()
    wb.save(buf)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(out_path, "xb") as fh:
            fh.write(buf.getvalue())
    except FileExistsError:
        raise AppError("output_exists", f"File {out_path.name} đã tồn tại — không ghi đè.", 409) from None
