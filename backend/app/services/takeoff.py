"""Tính từng hạng mục (gọi core/), trạng thái xác nhận, và gom giá trị để ghi Excel.

Không biết gì về HTTP hay nơi lưu: `Takeoff` là một đối tượng thuần, `to_dict()/from_dict()` để người 1 lưu vào
case.json. Người làm luôn là người xác nhận — công cụ chỉ tính và chặn khi còn lỗi.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Optional

from takeoff import (
    Calc, Sash, akw50_rolls, apartments_from_ub, br75_rolls, la_rolls, mirafoam_sheets, novopan_sheets,
    plastic_posts, sill_length, underfloor, wall_cap_length,
)

from ..errors import AppError

BUILDINGS = ("house", "apartment")
FLOORS = ("1f", "2f", "3f", "ph")
HOUSE_ITEMS = ("mirafoam", "underfloor")
APARTMENT_ITEMS = ("akw50", "br75", "la", "plastic_posts")


def novopan_key(floor: str) -> str:
    return f"novopan_{floor.lower()}"


def allowed_items(building: str) -> set[str]:
    _check_building(building)
    extra = HOUSE_ITEMS if building == "house" else APARTMENT_ITEMS
    floors = FLOORS if building == "house" else FLOORS[:3]      # PH chỉ có ở nhà riêng
    return {novopan_key(f) for f in floors} | set(extra)


def required_items(building: str, floors: list[str]) -> list[str]:
    """Các hạng mục phải xác nhận trước khi xuất: mọi tầng có thật (kể cả xác nhận 0) + hạng mục theo loại nhà."""
    _check_building(building)
    bad = [f for f in floors if f.lower() not in FLOORS or (building == "apartment" and f.lower() == "ph")]
    if bad:
        raise AppError("bad_floor", f"Tầng không hợp lệ cho {building}: {', '.join(bad)}", 400)
    extra = HOUSE_ITEMS if building == "house" else APARTMENT_ITEMS
    return [novopan_key(f) for f in floors] + list(extra)


def _check_building(building: str) -> None:
    if building not in BUILDINGS:
        raise AppError("bad_building", f"Loại công trình không hợp lệ: {building!r}", 400)


# ------------------------------------------------------------------ tính
def _req(inputs: Mapping[str, Any], name: str) -> Any:
    if name not in inputs or inputs[name] is None:
        raise KeyError(name)
    return inputs[name]


def _novopan(i):
    return novopan_sheets(_req(i, "spans_mm"))


def _mirafoam(i):
    return mirafoam_sheets(_req(i, "lengths_mm"))


def _underfloor(i):
    return underfloor(_req(i, "floor_area_m2"), outside_m2=i.get("outside_m2") or (),
                      excluded_m2=i.get("excluded_m2") or (), layout_sheets=i.get("layout_sheets"))


def _akw50(i):
    if i.get("apartments") is not None:
        return akw50_rolls(i["apartments"])
    return akw50_rolls(apartments_from_ub(_req(i, "ub_per_floor")))


def _cap(i):
    return wall_cap_length(_req(i, "cap_lengths_mm"), _req(i, "cap_locations"))


def _with_cap(calc: Calc, cap) -> Calc:
    return replace(calc, parts={**calc.parts, "cap_total_mm": float(cap.total_mm), "cap_locations": cap.locations})


def _br75(i):
    cap = _cap(i)
    return _with_cap(br75_rolls(_req(i, "perimeter_mm"), _req(i, "apartments"), cap), cap)


def _la(i):
    cap = _cap(i)
    sashes = [Sash(s["code"], s.get("qty", 1), bool(s.get("main_entrance", False))) for s in _req(i, "sashes")]
    sill = sill_length(sashes)
    calc = _with_cap(la_rolls(cap, sill), cap)
    return replace(calc, parts={**calc.parts, "sash_width_mm": float(sill.width_mm), "sash_count": sill.count,
                                "sash_excluded": dict(sill.excluded)})


def _posts(i):
    return plastic_posts([tuple(r) for r in _req(i, "rooms")])


_COMPUTE: dict[str, Callable[[Mapping[str, Any]], Calc]] = {
    "mirafoam": _mirafoam, "underfloor": _underfloor,
    "akw50": _akw50, "br75": _br75, "la": _la, "plastic_posts": _posts,
}
_INPUT_HINT = {"spans_mm": "danh sách 柱間 (mm)", "lengths_mm": "danh sách chiều dài cạnh (mm)"}


def compute_item(key: str, inputs: Mapping[str, Any]) -> Calc:
    """Tính một hạng mục. Đầu vào thiếu/sai → Calc có `issues` (không ném lỗi) để giao diện hiển thị."""
    fn = _novopan if key.startswith("novopan_") else _COMPUTE.get(key)
    if fn is None:
        raise AppError("unknown_item", f"Không có hạng mục {key!r}", 404)
    try:
        return fn(inputs)
    except KeyError as e:
        name = e.args[0]
        return Calc(value=None, issues=(f"Thiếu đầu vào「{name}」{('(' + _INPUT_HINT[name] + ')') if name in _INPUT_HINT else ''}.",))
    except (ValueError, TypeError) as e:
        return Calc(value=None, issues=(f"Đầu vào không hợp lệ: {e}",))


# ------------------------------------------------------------------ trạng thái
@dataclass
class ItemState:
    inputs: dict[str, Any] = field(default_factory=dict)
    result: Optional[Calc] = None
    confirmed: bool = False
    confirmed_by: Optional[str] = None
    confirmed_at: Optional[str] = None
    zero_reason: Optional[str] = None


class Takeoff:
    """Kết quả bóc tách của MỘT công trình: building + các tầng + trạng thái từng hạng mục."""

    def __init__(self, building: str, floors: list[str],
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.required = required_items(building, floors)
        self.building, self.floors = building, [f.lower() for f in floors]
        self.items: dict[str, ItemState] = {k: ItemState() for k in self.required}
        self._clock = clock

    def _state(self, key: str) -> ItemState:
        if key not in self.items:
            if key in allowed_items(self.building):
                raise AppError("item_not_required", f"Hạng mục {key} không có trong hồ sơ này (tầng không tồn tại?).", 409)
            raise AppError("unknown_item", f"Hạng mục {key!r} không thuộc loại công trình {self.building}.", 404)
        return self.items[key]

    def set_inputs(self, key: str, inputs: Mapping[str, Any]) -> Calc:
        st = self._state(key)
        if st.confirmed:
            raise AppError("item_confirmed", f"{key} đã xác nhận — bấm Mở lại trước khi sửa.", 409)
        st.inputs = dict(inputs)
        st.result = compute_item(key, st.inputs)
        return st.result

    def confirm(self, key: str, worker: str, zero_reason: Optional[str] = None) -> ItemState:
        st = self._state(key)
        if not str(worker or "").strip():
            raise AppError("worker_missing", "Chưa có tên người làm — không xác nhận được.", 400)
        result = compute_item(key, st.inputs)        # tính lại: không xác nhận số cũ
        st.result = result
        if result.value is None or result.issues:
            raise AppError("item_blocked", "Còn lỗi chặn: " + " ".join(result.issues or ("chưa có kết quả",)), 409)
        if result.value == 0 and not str(zero_reason or "").strip():
            raise AppError("zero_needs_reason", f"{key} bằng 0: phải ghi lý do (vd 1階にUBなし → 0枚).", 409)
        st.confirmed, st.confirmed_by = True, worker.strip()
        st.confirmed_at = self._clock().isoformat()
        st.zero_reason = zero_reason.strip() if result.value == 0 else None
        return st

    def reopen(self, key: str) -> None:
        st = self._state(key)
        st.confirmed, st.confirmed_by, st.confirmed_at, st.zero_reason = False, None, None, None

    def unconfirmed(self) -> list[str]:
        return [k for k in self.required if not self.items[k].confirmed]

    def excel_values(self) -> dict[str, Any]:
        """Giá trị cho excel_writer.fill_workbook; từ chối nếu còn hạng mục chưa xác nhận."""
        todo = self.unconfirmed()
        if todo:
            raise AppError("not_confirmed", f"Chưa xác nhận: {', '.join(todo)}", 409)
        r = {k: self.items[k].result for k in self.required}
        values: dict[str, Any] = {k: v.value for k, v in r.items() if k.startswith("novopan_")}
        if self.building == "house":
            values["mirafoam"] = r["mirafoam"].value
            values["underfloor_paramount"] = values["underfloor_mag"] = r["underfloor"].value
            return values
        values.update(akw50=r["akw50"].value, br75=r["br75"].value, la=r["la"].value,
                      plastic_posts=r["plastic_posts"].value)
        la = r["la"].parts
        values.update(cap_total_mm=la["cap_total_mm"], cap_locations=la["cap_locations"],
                      sash_width_mm=la["sash_width_mm"], sash_count=la["sash_count"])
        return values

    # lưu / nạp (người 1 gọi để ghi case.json)
    def to_dict(self) -> dict[str, Any]:
        data = {"building": self.building, "floors": self.floors,
                "items": {k: {**asdict(s), "result": asdict(s.result) if s.result else None}
                          for k, s in self.items.items()}}
        return json.loads(json.dumps(data))      # khóa số (vd 810.0) → chuỗi, an toàn để lưu case.json

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], **kw) -> "Takeoff":
        t = cls(data["building"], data["floors"], **kw)
        for k, s in data["items"].items():
            res = s.get("result")
            t.items[k] = ItemState(
                inputs=s["inputs"], confirmed=s["confirmed"], confirmed_by=s["confirmed_by"],
                confirmed_at=s["confirmed_at"], zero_reason=s["zero_reason"],
                result=Calc(res["value"], res["formula"], res["parts"], tuple(res["warnings"]), tuple(res["issues"]))
                if res else None)
        return t
