"""Tính một công trình từ file JSON, không cần chạy server (thay cho `python -m kitakei_calc` cũ).

    python -m app.cli examples/nha_rieng.json
    python -m app.cli examples/nha_rieng.json --json
    python -m app.cli examples/nha_rieng.json --excel out.xlsx --worker "Quang"

JSON:
{
  "project_name": "KIS東久留米市浅間町8期1",
  "building": "house",                 // tuỳ chọn: house | apartment; trống = theo 「アパート」 trong tên
  "floors": ["1f", "2f"],              // tuỳ chọn: trống = lấy từ các khoá novopan_*
  "items": { "novopan_1f": {"spans_mm": [...]}, "mirafoam": {...}, "underfloor": {...}, ... },
  "zero_reasons": { "mirafoam": "1階にUBなし" }   // bắt buộc cho hạng mục = 0 khi xuất Excel
}
Đầu vào từng hạng mục: xem app/services/takeoff.py (giống PUT /api/cases/{id}/takeoff/items/{key}).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .errors import AppError
from .services.excel_writer import fill_workbook
from .services.takeoff import Takeoff
from .settings import get_settings

ORDER = ["1f", "2f", "3f", "ph"]


def build(spec: dict) -> Takeoff:
    name = spec.get("project_name", "")
    building = spec.get("building") or ("apartment" if "アパート" in name else "house")
    items = spec.get("items") or {}
    floors = spec.get("floors") or sorted(
        {k.split("_", 1)[1] for k in items if k.startswith("novopan_")}, key=ORDER.index)
    t = Takeoff(building, floors or ["1f"])
    for key, inputs in items.items():
        t.set_inputs(key, inputs)
    return t


def render(name: str, t: Takeoff) -> str:
    lines = [f"現場名: {name}", f"Loại: {'nhà căn hộ (アパート)' if t.building == 'apartment' else 'nhà riêng (戸建て)'}"
             f" — tầng {', '.join(t.floors)}", ""]
    width = max(len(k) for k in t.required) + 2
    for key in t.required:
        r = t.items[key].result
        value = "—" if r is None or r.value is None else str(r.value)
        lines.append(f"{key:<{width}}{value:>6}   {(r.formula if r else 'chưa nhập').splitlines()[0] if r and r.formula else ('chưa nhập' if not r else '')}")
        for w in (r.warnings if r else ()):
            lines.append(f"{'':<{width}}       ! {w}")
        for i in (r.issues if r else ()):
            lines.append(f"{'':<{width}}       ✗ {i}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tính bóc tách KITAKEI từ file JSON (dùng core/takeoff).")
    ap.add_argument("input")
    ap.add_argument("--json", action="store_true", help="In trạng thái dạng JSON (Takeoff.to_dict()).")
    ap.add_argument("--excel", help="Ghi file Excel từ mẫu (cần mọi hạng mục tính được).")
    ap.add_argument("--worker", help="Tên người làm (bắt buộc khi --excel).")
    args = ap.parse_args(argv)

    spec = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    try:
        t = build(spec)
        if args.json:
            print(json.dumps(t.to_dict(), ensure_ascii=False, indent=2, default=str))
        else:
            print(render(spec.get("project_name", ""), t))
        if args.excel:
            if not args.worker:
                raise AppError("worker_missing", "Cần --worker để xác nhận trước khi ghi Excel.", 400)
            for key in t.required:
                t.confirm(key, args.worker, (spec.get("zero_reasons") or {}).get(key))
            settings = get_settings()
            out = fill_workbook(settings.template_path, args.excel, spec["project_name"], t.building, t.excel_values(),
                                pack_sizes={"paramount": 6, "mag": 6} if t.building == "house" else None)
            print(f"\nĐã ghi: {out}")
    except AppError as exc:
        print(f"Lỗi [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
