"""Số tấm Novopan (ノボパン) — dùng chung nhà riêng và căn hộ, tính RIÊNG TỪNG TẦNG.

Nguồn: 手順書 20250915 trang 19–26; Q&A 20250411 #1 (qua KodateTakeoff, rule NOVO-01/02).

Quy tắc:
- Tấm rộng 910 mm. Mỗi ký hiệu △ ở khoảng cách cột (柱間) d cần: floor(d ÷ 910) tấm nguyên
  và một mảnh rộng r = d − 910 × floor(d ÷ 910) nếu r > 0.
- Mảnh r phải cắt từ một tấm mới, TRỪ KHI có mảnh dư đúng bằng r. Cắt r từ tấm mới sinh ra mảnh dư 910 − r,
  nên hai mảnh r₁ + r₂ = 910 dùng chung một tấm. Không ghép nhiều mảnh dư, không cắt nhỏ mảnh dư.
  (Đó là lý do 1365×2 ra 3 tấm, còn 1010×2 ra 4 tấm: 100 ≠ 810.)

Cách tính (không phụ thuộc thứ tự): gom các mảnh r theo cặp bù (r, 910 − r). Mỗi tấm cắt phục vụ nhiều nhất
một mảnh nhỏ và một mảnh lớn của cùng cặp → số tấm cắt của cặp = max(n_nhỏ, n_lớn); riêng r = 455 (tự bù với
chính nó) = ceil(n ÷ 2).
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from fractions import Fraction

from .num import Number, fmt, to_fraction
from .result import Calc

SHEET_MM = Fraction(910)


def novopan_sheets(spans_mm: Iterable[Number], *, sheet_mm: Number = SHEET_MM) -> Calc:
    """Số tấm Novopan của MỘT tầng.

    spans_mm: 柱間 (mm) của MỖI ký hiệu △ — một ký hiệu một phần tử, lặp lại nếu có nhiều vị trí cùng khoảng
    cách. Truyền số đo đã xác nhận (910, 682.5, 1137.5, 1365…); core không tự làm tròn số đo ước lượng.
    """
    sheet = to_fraction(sheet_mm)
    if sheet <= 0:
        raise ValueError("bề rộng tấm phải > 0")
    spans = [to_fraction(s) for s in spans_mm]
    if any(s <= 0 for s in spans):
        raise ValueError("柱間 phải lớn hơn 0")

    full = 0
    pieces: Counter[Fraction] = Counter()          # phần lẻ r → số vị trí cần mảnh r
    for span in spans:
        whole = span // sheet
        full += int(whole)
        rem = span - whole * sheet
        if rem > 0:
            pieces[rem] += 1

    cut = 0
    shared = 0
    offcuts: Counter[Fraction] = Counter()         # mảnh dư KHÔNG dùng hết
    for key in sorted({min(r, sheet - r) for r in pieces}):
        small, large = pieces.get(key, 0), pieces.get(sheet - key, 0)
        if key * 2 == sheet:                       # r = 455: tự bù với chính nó
            cut += -(-small // 2)
            shared += small // 2
            if small % 2:
                offcuts[key] += 1
        else:
            cut += max(small, large)
            shared += min(small, large)
            if small > large:
                offcuts[sheet - key] += small - large
            elif large > small:
                offcuts[key] += large - small

    value = full + cut
    breakdown = Counter(spans)
    text = ", ".join(f"{fmt(b)}mm×{n}" for b, n in sorted(breakdown.items(), reverse=True))
    formula = f"{text} → {value}" if spans else "0"
    return Calc(
        value=value,
        formula=formula,
        parts={
            "full_sheets": full,
            "cut_sheets": cut,
            "shared_cuts": shared,                 # số tấm cắt phục vụ cả mảnh nhỏ lẫn mảnh lớn
            "offcuts_mm": {float(k): n for k, n in sorted(offcuts.items())},
            "spans_mm": {float(k): n for k, n in sorted(breakdown.items(), reverse=True)},
        },
    )
