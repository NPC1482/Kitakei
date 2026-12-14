"""Hạng mục nhà căn hộ (アパート): AKW-50, BR-75, màng LA (水切りシート), trụ đỡ sàn nhựa (プラ束).

Nguồn: 手順書 20250915 trang 43–64 và "00. Tổng hợp công thức.xlsx" (sheet アパート). KodateTakeoff không làm
căn hộ nên chưa có bản đối chiếu độc lập; các ví dụ trong tài liệu là test.

Số đo vào là mm, kết quả cuộn (本) / cái (個). Mọi phép chia cuộn làm tròn LÊN (mỗi cuộn dài 20 m).
Template Excel có sẵn ô trung gian cho các số ở đây: 笠木全長/箇所数/長さ (CapLength) và サッシ幅寸法/個数/下端寸法 (SillLength).
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from .num import Number, ceil_int, fmt, to_fraction, total
from .result import Calc

ROLL_M = 20                    # 1 cuộn băng keo / màng dài 20 m
LOCATION_ALLOWANCE_MM = 400    # cộng 400 mm cho mỗi vị trí lắp nắp / mỗi khung cửa
SASH_HEIGHT_LIMIT_MM = 1800    # chỉ tính khung cao DƯỚI 1800 (1800 trở lên bị loại — ví dụ 16018 không tính)
POST_PITCH_MM = 455            # bước lưới trụ đỡ sàn nhựa


# ------------------------------------------------------------------ AKW-50
def apartments_from_ub(ub_per_floor: Iterable[int]) -> int:
    """Số căn = tổng số UB (phòng tắm lắp ghép) các tầng: [3, 3, 3] → 9."""
    counts = list(ub_per_floor)
    if any((not isinstance(n, int)) or n < 0 for n in counts):
        raise ValueError("số UB mỗi tầng phải là số nguyên ≥ 0")
    return sum(counts)


def akw50_rolls(apartments: int) -> Calc:
    """AKW-50 (băng keo chống thấm một mặt) = số căn × 2 + số căn ÷ 2, làm tròn lên. 9 căn → 18 + 4.5 → 23."""
    if not isinstance(apartments, int) or apartments < 0:
        raise ValueError("số căn phải là số nguyên ≥ 0")
    a, b = 2 * apartments, Fraction(apartments, 2)
    value = ceil_int(a + b)
    return Calc(value=value, formula=f"{apartments}×2 + {apartments}÷2 = {fmt(a)} + {fmt(b)} = {fmt(a + b)} → {value}",
                parts={"a": a, "b": float(b)})


# ------------------------------------------------------------------ 笠木 (nắp đỉnh tường)
@dataclass(frozen=True)
class CapLength:
    """Chiều dài nắp đỉnh tường tính toán (笠木長さ) = tổng nắp nhôm + số vị trí × 400."""

    total_mm: Fraction        # 笠木全長
    locations: int            # 笠木施工箇所数
    length_mm: Fraction       # 笠木長さ


def wall_cap_length(cap_lengths_mm: Number | Iterable[Number], locations: int) -> CapLength:
    """Tổng chiều dài các nắp nhôm (ban công, mái bằng, tường lửng buồng thang…) cộng số vị trí × 400 mm.

    - Thang gỗ: nắp tại buồng thang cũng bằng gỗ → KHÔNG đưa vào cap_lengths_mm.
    - Có lỗ chờ ống thoát nước mưa: coi như có nắp nhôm, đưa vào; không ghi chiều dài thì người phụ trách ước
      tính (thường 150–400 mm).
    - Đếm riêng vị trí: tường lửng không liền nhau; nắp ở các bộ phận khác nhau (ban công vs mái bằng);
      tường lửng liền nhau nhưng khác chiều cao.
    """
    if not isinstance(locations, int) or locations < 0:
        raise ValueError("số vị trí lắp nắp phải là số nguyên ≥ 0")
    cap_total = total(cap_lengths_mm)
    if cap_total < 0:
        raise ValueError("chiều dài nắp không được âm")
    return CapLength(cap_total, locations, cap_total + locations * LOCATION_ALLOWANCE_MM)


def _mm(value: Number | CapLength | "SillLength") -> Fraction:
    inner = getattr(value, "length_mm", None)
    return inner if inner is not None else to_fraction(value)


# ------------------------------------------------------------------ BR-75
def br75_rolls(perimeter_mm: Number | Iterable[Number], apartments: int, cap_length_mm: Number | CapLength) -> Calc:
    """BR-75 (băng keo hai mặt chống thấm, kín khí) = c + d + e + f.

    c = chu vi tầng 1 (m) ÷ 20          d = số căn (cả tòa)
    e = chiều dài nắp (m) × 2 ÷ 20      f = số căn ÷ 5
    perimeter_mm: chu vi tầng 1 theo đường tường ngoài (gồm buồng thang, phần lồi/lõm; không gồm trong ban công)
    — một số, hoặc danh sách các cạnh. Thang thép: thêm cả hai mặt tường trong buồng thang (trừ tường chung với
    phòng khác); thang gỗ: buồng thang là một phòng, chỉ tính đường bao ngoài.
    cap_length_mm: CapLength hoặc số mm (đã gồm vị trí × 400).
    """
    if not isinstance(apartments, int) or apartments < 0:
        raise ValueError("số căn phải là số nguyên ≥ 0")
    per_m = total(perimeter_mm) / 1000
    cap_m = _mm(cap_length_mm) / 1000
    if per_m < 0 or cap_m < 0:
        raise ValueError("số đo không được âm")
    c_exact, e_exact = per_m / ROLL_M, cap_m * 2 / ROLL_M
    c, d, e, f = ceil_int(c_exact), apartments, ceil_int(e_exact), ceil_int(Fraction(apartments, 5))
    value = c + d + e + f
    formula = "\n".join([
        f"c: {fmt(per_m, 3)}m ÷ {ROLL_M} = {fmt(c_exact)} → {c}",
        f"d: {apartments}",
        f"e: {fmt(cap_m, 3)}m × 2 ÷ {ROLL_M} = {fmt(e_exact)} → {e}",
        f"f: {apartments} ÷ 5 = {fmt(Fraction(apartments, 5))} → {f}",
        f"{c} + {d} + {e} + {f} = {value}",
    ])
    return Calc(value=value, formula=formula, parts={"c": c, "d": d, "e": e, "f": f})


# ------------------------------------------------------------------ khung cửa (サッシ)
def parse_sash_code(code: str) -> tuple[int, int]:
    """Mã khung cửa → (rộng, cao) mm. 5 số: 3 số rộng ×10, 2 số cao ×100 ('16520' → 1650×2000).
    6 số: 3 số rộng ×10, 3 số cao ×10 ('069023' → 690×230). Phải là chuỗi để giữ số 0 đầu ('02609')."""
    if not isinstance(code, str):
        raise TypeError(f"mã khung cửa phải là chuỗi để giữ số 0 đầu (vd '02609'), nhận {code!r}")
    s = code.strip()
    if not s.isdecimal():
        raise ValueError(f"mã khung cửa chỉ gồm chữ số: {code!r}")
    if len(s) == 5:
        return int(s[:3]) * 10, int(s[3:]) * 100
    if len(s) == 6:
        return int(s[:3]) * 10, int(s[3:]) * 10
    raise ValueError(f"mã khung cửa phải 5 hoặc 6 chữ số: {code!r}")


@dataclass(frozen=True)
class Sash:
    code: str
    qty: int = 1
    main_entrance: bool = False      # 玄関ドア — luôn loại


@dataclass(frozen=True)
class SillLength:
    """Chiều dài mép dưới khung cửa (サッシ下端寸法) = tổng rộng khung thuộc phạm vi + số khung × 400."""

    width_mm: Fraction                                   # サッシ幅寸法
    count: int                                           # サッシ個数
    length_mm: Fraction                                  # サッシ下端寸法
    counted: dict[str, int] = field(default_factory=dict)    # mã → số lượng được tính
    excluded: dict[str, int] = field(default_factory=dict)   # mã → số lượng bị loại (cao ≥ 1800 hoặc cửa chính)


def sill_length(sashes: Iterable[Sash | tuple[str, int]]) -> SillLength:
    """Gom các khung cửa của MỌI tầng (mặt bằng, đối chiếu mặt đứng). Chỉ tính khung cao < 1800 và không phải
    cửa chính; cửa sổ sát sàn / cửa ra ban công (cao 1800–2000+) bị loại."""
    width = Fraction(0)
    count = 0
    counted: dict[str, int] = {}
    excluded: dict[str, int] = {}
    for item in sashes:
        s = item if isinstance(item, Sash) else Sash(*item)
        if not isinstance(s.qty, int) or s.qty < 0:
            raise ValueError(f"số lượng khung {s.code!r} phải là số nguyên ≥ 0")
        w, h = parse_sash_code(s.code)
        if s.main_entrance or h >= SASH_HEIGHT_LIMIT_MM:
            excluded[s.code] = excluded.get(s.code, 0) + s.qty
        else:
            width += w * s.qty
            count += s.qty
            counted[s.code] = counted.get(s.code, 0) + s.qty
    return SillLength(width, count, width + count * LOCATION_ALLOWANCE_MM, counted, excluded)


# ------------------------------------------------------------------ màng LA
def la_rolls(cap_length_mm: Number | CapLength, sill_length_mm: Number | SillLength) -> Calc:
    """Màng chống thấm hắt nước LA (水切りシート) = g + h.
    g = chiều dài nắp (m) ÷ 20;  h = chiều dài mép dưới khung cửa (m) ÷ 20 (mỗi số làm tròn lên)."""
    cap_m, sill_m = _mm(cap_length_mm) / 1000, _mm(sill_length_mm) / 1000
    if cap_m < 0 or sill_m < 0:
        raise ValueError("số đo không được âm")
    g_exact, h_exact = cap_m / ROLL_M, sill_m / ROLL_M
    g, h = ceil_int(g_exact), ceil_int(h_exact)
    formula = "\n".join([
        f"g: {fmt(cap_m, 3)}m ÷ {ROLL_M} = {fmt(g_exact)} → {g}",
        f"h: {fmt(sill_m, 3)}m ÷ {ROLL_M} = {fmt(h_exact)} → {h}",
        f"{g} + {h} = {g + h}",
    ])
    return Calc(value=g + h, formula=formula, parts={"g": g, "h": h})


# ------------------------------------------------------------------ trụ đỡ sàn nhựa (プラ束)
def posts_in_room(width_mm: Number, depth_mm: Number, *, pitch_mm: Number = POST_PITCH_MM) -> int:
    """Số giao điểm lưới 455 mm BÊN TRONG một phòng chữ nhật: (ceil(rộng ÷ 455) − 1) × (ceil(sâu ÷ 455) − 1).
    Bắt đầu kẻ từ tường nào cũng cho cùng số lượng. Ví dụ 洗面室 1365 × 1592.5 → 2 × 3 = 6 trụ.

    Suy ra từ ví dụ 2.17㎡ → 6 trụ; chưa có công thức viết ra trong tài liệu (xem README, mục còn mở)."""
    pitch = to_fraction(pitch_mm)
    w, d = to_fraction(width_mm), to_fraction(depth_mm)
    if w <= 0 or d <= 0 or pitch <= 0:
        raise ValueError("kích thước phòng và bước lưới phải lớn hơn 0")
    return max(ceil_int(w / pitch) - 1, 0) * max(ceil_int(d / pitch) - 1, 0)


def plastic_posts(rooms: Sequence[tuple[Number, Number]]) -> Calc:
    """Tổng trụ đỡ sàn nhựa của các phòng (洗面脱衣室・トイレ giáp UB của CHÍNH căn đó, tầng 2 trở lên; thường có
    ghi 'FL+200'). Mỗi phòng là (rộng_mm, sâu_mm); phòng không chữ nhật → chia thành các hình chữ nhật hoặc tự đếm."""
    per_room = [posts_in_room(w, d) for w, d in rooms]
    value = sum(per_room)
    formula = " + ".join(str(n) for n in per_room) + f" = {value}" if per_room else "0"
    return Calc(value=value, formula=formula, parts={"per_room": per_room})
