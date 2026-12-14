"""Số học chính xác dùng chung: mọi phép tính đi qua Fraction để làm tròn LÊN không bị sai số float.

Ví dụ 63250 mm ÷ 1000 ÷ 20 = 3.1625 → 4; 51.35 ÷ 1.65 không bao giờ ra 31.121212... kiểu nhị phân.
"""
from __future__ import annotations

import math
from collections.abc import Iterable
from decimal import Decimal
from fractions import Fraction
from typing import Union

Number = Union[int, float, str, Decimal, Fraction]


def to_fraction(value: Number) -> Fraction:
    """Đổi sang Fraction. float đi qua str() để 682.5 → 1365/2 chứ không phải số nhị phân gần đúng."""
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool):
        raise TypeError("bool không phải số đo")
    if isinstance(value, (int, Decimal)):
        return Fraction(value)
    if isinstance(value, (float, str)):
        return Fraction(str(value).strip())
    raise TypeError(f"không đổi được sang số: {value!r}")


def total(values: Number | Iterable[Number]) -> Fraction:
    """Một số, hoặc tổng của một danh sách số (ví dụ các cạnh chu vi)."""
    if isinstance(values, (int, float, str, Decimal, Fraction)):
        return to_fraction(values)
    return sum((to_fraction(v) for v in values), Fraction(0))


def ceil_int(value: Number) -> int:
    """Làm tròn lên số nguyên, chính xác."""
    return math.ceil(to_fraction(value))


def round_half_up(value: Number, places: int = 2) -> Fraction:
    """Làm tròn nửa lên (như tay làm trên bản vẽ): 29.455 → 29.46. Chỉ dùng cho số hiển thị / 床下断熱材."""
    scale = 10 ** places
    return Fraction(math.floor(to_fraction(value) * scale + Fraction(1, 2)), scale)


def fmt(value: Number, places: int = 2) -> str:
    """Định dạng để ghi lên bản vẽ: 910 → '910', 682.50 → '682.5', 3.1625 → '3.16'.

    Nếu làm tròn hiển thị biến số lẻ thành số nguyên (3.001 → '3') thì tăng số chữ số, để phép tính ghi
    trên bản vẽ không mâu thuẫn với kết quả làm tròn lên.
    """
    exact = to_fraction(value)
    if exact.denominator == 1:
        return str(exact.numerator)
    digits = places
    for digits in (places, 3, 4, 6):
        shown = round_half_up(exact, digits)
        if shown.denominator != 1:      # vẫn còn phần lẻ → đủ chữ số
            break
    return format(float(shown), f".{digits}f").rstrip("0").rstrip(".") or "0"
