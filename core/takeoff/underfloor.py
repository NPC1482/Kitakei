"""Vật liệu cách nhiệt dưới sàn 床下断熱材 (パラマウント硝子 / マグ・イゾベール) — chỉ nhà riêng.

QUY TẮC HIỆN HÀNH (khách đổi nhà cung cấp 2026-12-04, theo KodateTakeoff rule UFI-01..05; thay cho
công thức cũ "÷ 1.65 ÷ 3 hoặc 4" trong 手順書 20250915):
- UFI-01  diện tích thi công = 1階床面積 − phần nằm ngoài nhà (ポーチ…) − phần không thi công
          (玄関, SIC / 土間収納, UB, ビルトインガレージ, 補い壁…).
- UFI-02  số tấm theo diện tích = diện tích ÷ 0.82 (tấm 910×910, làm tròn 2 số, nửa lên);
          số kiện = ceil(số tấm ÷ 6), cho cả hai hãng.
- UFI-03  số kiện CUỐI luôn tính từ số tấm 割付 (xếp tấm trên 基礎伏図, đếm theo tấm 910×910, có thể lẻ).
          Số tấm theo diện tích chỉ để đối chiếu: chênh ≥ 2 tấm là có chỗ làm sai → chặn (issues).
- UFI-05  số tấm nằm trong [6k − 1, 6k] → cộng thêm 1 kiện (53 hoặc 54 tấm → 9 + 1 = 10 kiện; 52.9 → 9).

Công thức cũ vẫn tính được bằng tham số: board_area_m2=1.65, pack_size=3 (hoặc 4), bump=False.
"""
from __future__ import annotations

from collections.abc import Iterable
from fractions import Fraction

from .num import Number, ceil_int, fmt, round_half_up, to_fraction
from .result import Calc

BOARD_AREA_M2 = Fraction("0.82")
PACK_SIZE = 6
MAX_SHEET_DIFF = Fraction(2)        # chênh số tấm (diện tích vs 割付) từ ngưỡng này trở lên → chặn
NEAR_FULL_SHEETS = Fraction(1)      # thiếu không quá ngần này tấm là đầy kiện → +1 kiện


def packs_for(sheets: Number, size: int = PACK_SIZE, *, bump: bool = True) -> tuple[int, bool]:
    """(số kiện, có cộng thêm 1 không) từ số tấm: ceil(tấm ÷ 入数), +1 nếu tấm ∈ [6k − 1, 6k]."""
    s = to_fraction(sheets)
    if s < 0:
        raise ValueError("số tấm không được âm")
    base = ceil_int(s / size)
    bumped = bump and s > 0 and base * size - s <= NEAR_FULL_SHEETS
    return base + (1 if bumped else 0), bumped


def underfloor(
    floor_area_m2: Number,
    *,
    outside_m2: Iterable[Number] = (),
    excluded_m2: Iterable[Number] = (),
    layout_sheets: Number | None = None,
    pack_size: int = PACK_SIZE,
    board_area_m2: Number = BOARD_AREA_M2,
    bump: bool = True,
) -> Calc:
    """Số kiện 床下断熱材 (giá trị này nhập cho CẢ HAI ô パラマウント và マグ khi cùng 入数).

    floor_area_m2 : 1階床面積 đọc trên 求積図.
    outside_m2    : các phần nằm ngoài nhà cần trừ (ポーチ…).
    excluded_m2   : các phần không thi công (玄関, SIC, UB 3.31…).
    layout_sheets : số tấm xếp được trên 基礎伏図 (割付), giữ nguyên số lẻ. None → chưa tính được số kiện cuối.

    parts luôn có (khi tính được diện tích): net_area_m2, sheets_by_area, packs_by_area; khi có 割付 thêm
    sheets_by_layout, packs_by_layout, sheet_diff, consistent, bump, note.
    """
    floor = to_fraction(floor_area_m2)
    deductions = [to_fraction(x) for x in (*outside_m2, *excluded_m2)]
    if floor <= 0:
        raise ValueError("diện tích 1階 phải lớn hơn 0")
    if any(d < 0 for d in deductions):
        raise ValueError("diện tích trừ không được âm")
    board = to_fraction(board_area_m2)

    net = floor - sum(deductions, Fraction(0))
    if net <= 0:
        return Calc(value=None, parts={"net_area_m2": float(net)},
                    issues=("Diện tích sau khi trừ không lớn hơn 0, kiểm tra lại các phần trừ.",))

    sheets_area = round_half_up(net / board, 2)
    packs_area, _ = packs_for(sheets_area, pack_size, bump=bump)
    expr = fmt(floor) + "".join(f"−{fmt(d)}" for d in deductions)
    if deductions:
        expr = f"({expr})"
    formula = f"{expr} ÷ {fmt(board)} = {fmt(sheets_area)}"
    parts: dict = {
        "net_area_m2": float(net),
        "sheets_by_area": float(sheets_area),
        "packs_by_area": packs_area,
        "pack_size": pack_size,
    }

    if layout_sheets is None:
        return Calc(value=None, formula=formula, parts=parts,
                    issues=("Chưa có số tấm xếp được (割付) trên 基礎伏図 để tính số kiện cuối.",))
    layout = to_fraction(layout_sheets)
    if layout < 0:
        raise ValueError("số tấm 割付 không được âm")
    formula += f"\nlayout = {fmt(layout)}"
    if layout == 0:
        return Calc(value=None, formula=formula, parts=parts,
                    issues=("Số tấm 割付 bằng 0 nhưng diện tích thi công lớn hơn 0: kiểm tra lại các ô xếp tấm.",))

    packs_layout, bumped = packs_for(layout, pack_size, bump=bump)
    diff = abs(sheets_area - layout)
    consistent = diff < MAX_SHEET_DIFF
    parts.update(sheets_by_layout=float(layout), packs_by_layout=packs_layout,
                 sheet_diff=float(diff), consistent=consistent, bump=bumped)
    if not consistent:
        return Calc(value=None, formula=formula, parts=parts, issues=(
            f"Số tấm theo diện tích ({fmt(sheets_area)}) và theo 割付 ({fmt(layout)}) chênh {fmt(diff)} tấm — "
            f"từ {fmt(MAX_SHEET_DIFF)} tấm trở lên là có chỗ làm sai. Kiểm tra diện tích, các phần trừ và các ô xếp tấm.",))

    warnings: list[str] = []
    if bumped:
        top = (packs_layout - 1) * pack_size
        parts["note"] = (f"{fmt(layout)} tấm nằm trong khoảng {top - 1}~{top} → cộng thêm 1 kiện: "
                         f"{packs_layout - 1} + 1 = {packs_layout} kiện.")
    if packs_layout != packs_area:
        warnings.append(f"Số kiện theo diện tích ({packs_area}) khác theo 割付 ({packs_layout}); dùng số theo 割付.")
    return Calc(value=packs_layout, formula=formula, parts=parts, warnings=tuple(warnings))
