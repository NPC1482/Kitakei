# backend

FastAPI (Python ≥ 3.10). Gọi `core/` (gói `takeoff`) để tính.

## Chạy

Từ thư mục gốc: `pip install -r requirements.txt`, rồi `run_server.bat` (API) hoặc `run_tests.bat` (toàn bộ test).
Tính từ JSON: `cd backend; python -m app.cli examples\nha_rieng.json` (xem `app/cli.py`).

## Test

```powershell
cd backend
$env:PYTHONPATH = "..\core"
python -B -m unittest discover -s tests -t . -v
# thêm dữ liệu thật (không commit):
#   $env:KITAKEI_SAMPLE_ZIP = "...\GraceKIS-K領家22-1.zip"
#   $env:KITAKEI_SAMPLE_PDF = "...\20251205新規金物位置図GraceKIS-K....pdf"
```

## Người 1 — hồ sơ và đầu vào

| File | Việc |
|---|---|
| `app/main.py` | `create_app(settings)`, `/health`, đổi `AppError` → JSON `{code, detail}`, gắn `api.ROUTERS` |
| `app/settings.py` | Biến môi trường `KITAKEI_*`: `DATA_ROOT`, `TEMPLATE`, giới hạn upload, DPI ảnh |
| `app/models.py` | Cấu trúc `case.json` (`Case`, `Drawing`, `Classification`, `Extracted`) |
| `app/storage.py` | `<DATA_ROOT>/<ngày>/<công trình>/case.json`, ghi nguyên tử, xoá mềm `_trash/` |
| `app/intake.py` | Giải nén ZIP: tên Shift-JIS, ZIP lồng, zip-slip, file rác, giới hạn |
| `app/classify.py` | Nhà riêng/căn hộ (「アパート」), 17 loại bản vẽ, bản vẽ thiếu, loại thang |
| `app/pdf_text.py` | Tiêu đề/tầng/tỷ lệ từng trang, tên công trình, bảng diện tích, mã khung cửa, UB設置階, hãng cách nhiệt |
| `app/pdf_novopan.py` | Đọc ▽ trên 金物位置図 → 柱間 theo tầng + PDF đã khoanh (chỉ là gợi ý) |
| `app/pipeline.py` | ZIP → hồ sơ đã phân loại |
| `app/api/cases.py` | API hồ sơ |
| `app/api/takeoff.py` | Nối hồ sơ ↔ `services/takeoff` + `services/excel_writer` |
| `app/cli.py` | Tính từ file JSON (`examples/`), tuỳ chọn ghi Excel |

## Người 2 — tính toán và đầu ra

| File | Việc |
|---|---|
| `app/services/takeoff.py` | `compute_item` (gọi core), `Takeoff`: nhập số đo, xác nhận / mở lại, `excel_values()`, `to_dict()/from_dict()` để lưu vào `case.json` |
| `app/services/excel_writer.py` | `fill_workbook(template, out, tên, "house"/"apartment", values)`: không ghi đè, kiểm tra nhãn mẫu |
| `app/errors.py` | `AppError(code, message, status)` để API đổi thành phản hồi |
| `assets/template/` | Mẫu Excel hiện hành (入数6枚, từ 2026-12-04), nguồn: KodateTakeoff |

Quy tắc xác nhận:
- Phải có tên người làm.
- Còn `issues` thì không xác nhận được.
- Kết quả 0 phải ghi lý do.
- Đã xác nhận thì phải mở lại mới sửa được.
- Chỉ xuất được khi mọi hạng mục bắt buộc đã xác nhận.

## API

| | Đường dẫn | Việc |
|---|---|---|
| POST | `/api/cases` | tải ZIP/PDF (+ `project_name`, `received_date`, `due_date`, `house_type` tuỳ chọn) |
| GET | `/api/cases`, `/api/cases/{id}` | danh sách / chi tiết |
| PATCH | `/api/cases/{id}` | sửa tên, loại nhà, loại thang, hạn, trạng thái |
| POST | `/api/cases/{id}/reprocess` | phân loại lại |
| DELETE | `/api/cases/{id}?hard=false` | xoá (mặc định vào `_trash/`) |
| GET | `/api/cases/{id}/drawings`, `…/{did}/file`, `…/{did}/pages/{n}` | bản vẽ, PDF gốc, ảnh trang |
| POST/GET | `/api/cases/{id}/takeoff` | tạo / xem bóc tách (+ gợi ý đầu vào) |
| PUT | `/api/cases/{id}/takeoff/items/{key}` | nhập số đo → kết quả |
| POST | `…/items/{key}/apply-hint`, `…/confirm`, `…/reopen` | dùng gợi ý / xác nhận / mở lại |
| POST | `/api/cases/{id}/takeoff/export` | ghi Excel vào `output/` |
| GET | `/api/cases/{id}/output/{file}` | tải file kết quả |

Gợi ý (`hints`) tạo khi `POST /takeoff`:
- `novopan_*`: 柱間 tự đọc trên 金物位置図, kèm PDF đã khoanh trong `output/`.
- `mirafoam`: 0 nếu 仕様書 ghi UB設置階 ≠ 1階, kèm lý do có sẵn.
- `underfloor`: 1階床面積 và 車庫 lấy từ 求積図; **số tấm 割付 luôn phải nhập tay**.
- `la_sashes`: mã khung cửa đọc được (căn hộ).
- `stair_type`: loại cầu thang.

Gợi ý chỉ là đầu vào đề xuất. Người làm vẫn phải xem lại và bấm xác nhận.
