"""Kiểu kết quả chung của mọi hạng mục."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Calc:
    """Kết quả tính một hạng mục.

    value    : số lượng cuối cùng (đã làm tròn lên) để nhập vào Excel; None nếu chưa tính được / bị chặn.
    formula  : phép tính để ghi lên bản vẽ ("căn cứ và cách tính"), chỉ gồm số và ký hiệu toán.
    parts    : các số trung gian (c, d, e, f, số tấm theo diện tích…) để giao diện hiển thị / đối chiếu.
    warnings : cần người làm đọc và kiểm tra, nhưng vẫn có value.
    issues   : lỗi chặn — người làm phải sửa đầu vào trước khi xác nhận (value thường là None).
    """

    value: int | None
    formula: str = ""
    parts: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.value is not None and not self.issues
