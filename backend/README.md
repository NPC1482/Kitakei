# backend

FastAPI (Python 3.12). Gọi `core/` để tính; xem cây dự án trong README gốc.

## Đã có (người 2: tính toán và đầu ra)

| File | Việc |
|---|---|
| `app/services/takeoff.py` | `compute_item` (gọi core), `Takeoff`: nhập số đo, xác nhận / mở lại, `excel_values()`, `to_dict()/from_dict()` để lưu vào `case.json` |
| `app/services/excel_writer.py` | `fill_workbook(template, out, tên, "house"/"apartment", values)` — không ghi đè, kiểm tra nhãn mẫu |
| `app/errors.py` | `AppError(code, message, status)` để API đổi thành phản hồi |
| `assets/template/` | Mẫu Excel hiện hành (入数6枚, từ 2026-12-04), nguồn: KodateTakeoff |

Quy tắc xác nhận: cần tên người làm; còn `issues` thì chặn; kết quả 0 phải có lý do; đã xác nhận thì phải mở lại mới sửa;
chỉ xuất được khi mọi hạng mục bắt buộc đã xác nhận.

## Chạy test

```powershell
cd backend
$env:PYTHONPATH = "..\core"      # hoặc: pip install -e ..\core
python -B -m unittest discover -s tests -t . -v
```
