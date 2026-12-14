# backend

FastAPI (Python 3.12). Gọi `core/` để tính; xem cây dự án trong README gốc.

## Chạy server

```powershell
cd backend
pip install -e ..\core -e ".[dev]"
uvicorn app.main:app --reload          # tài liệu API: http://127.0.0.1:8000/docs
```
Dữ liệu hồ sơ ở `KITAKEI_DATA_ROOT` (mặc định `./data`).

## Người 1: hồ sơ và đầu vào
`app/{main,settings,deps,models,storage,intake,classify,pdf_text,pipeline}.py`, `app/api/cases.py`.

## Người 2: tính toán và đầu ra
`app/api/takeoff.py` — router `/api/cases/{id}/takeoff/...` (xem docstring đầu file); kết quả lưu ở `case.results["takeoff"]`.

`services/annotate.py` ghi phép tính/vòng/khung lên PDF (file mới trong `output/`); `services/package.py` tạo ZIP + nháp `.eml` (X-Unsent, KHÔNG gửi; chặn nếu thư yêu cầu có địa chỉ ngoài KITAKEI/ALVN). Cc cố định do người dùng truyền vào, không ghi cứng trong code.

### Thành phần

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
