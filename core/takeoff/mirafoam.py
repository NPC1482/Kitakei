"""Tấm cách nhiệt móng Mirafoam (ミラフォーム) — chỉ nhà riêng.

Nguồn: 手順書 20250915 trang 27–30 (qua KodateTakeoff, rule MIRA-01..04).
Số tấm = tổng chiều dài các cạnh được tính (mm) ÷ 1820, làm tròn lên.

Phạm vi các cạnh (do người làm xác định trên 基礎伏図): quanh UB và phòng rửa mặt/thay đồ tầng 1; móng nhô
vào trong phạm vi vẫn tính. UB ở tầng 2 hoặc tầng 1 không có UB → không có cạnh nào → 0 tấm.
"""
from __future__ import annotations

from collections.abc import Iterable

from .num import Number, ceil_int, fmt, to_fraction
from .result import Calc

BOARD_MM = 1820


def mirafoam_sheets(lengths_mm: Iterable[Number]) -> Calc:
    """lengths_mm: chiều dài (mm) từng cạnh được tính. Rỗng → 0 (kèm cảnh báo để người làm ghi lý do)."""
    lengths = [to_fraction(x) for x in lengths_mm]
    if any(x <= 0 for x in lengths):
        raise ValueError("chiều dài cạnh phải lớn hơn 0")
    if not lengths:
        return Calc(value=0, formula="0", parts={"total_mm": 0},
                    warnings=("Không có cạnh nào: ghi 0 và nêu lý do (vd 1階にUBなし).",))
    total_mm = sum(lengths)
    quotient = total_mm / BOARD_MM
    value = ceil_int(quotient)
    terms = "+".join(fmt(x) for x in lengths)
    return Calc(
        value=value,
        formula=f"({terms}) ÷ {BOARD_MM} = {fmt(quotient)} → {value}",
        parts={"total_mm": float(total_mm), "quotient": float(quotient)},
    )
