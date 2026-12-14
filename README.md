# Ukitake — công cụ bóc tách khối lượng KITAKEI

Một dự án thống nhất: **người 1 (Quang)** hồ sơ và đầu vào + **người 2 (Son)** tính toán và đầu ra.

| Thư mục | Vai trò | Trạng thái |
|---|---|---|
| `core/` | Lõi tính toán `takeoff` (Python thuần): Novopan, Mirafoam, 床下断熱材, AKW-50, BR-75, LA, プラ束 | Xong (Son) |
| `backend/app/` | API FastAPI: nhận ZIP, phân loại, đọc PDF (Quang) · takeoff + xác nhận + Excel (Son) · API nối hai phần | Chạy được; **chưa có** xuất PDF/ZIP kết quả |
| `backend/app/cli.py` | Tính từ file JSON không cần server | Chạy được |
| `frontend/` | React + TypeScript + Vite + pdf.js: danh sách hồ sơ, xem bản vẽ, nhập/xác nhận, xuất Excel | Khung chạy được (đã build sẵn `dist/`) |
| `packaging/` | Đóng gói thành app Windows `Ukitake.exe` (launcher + cấu hình PyInstaller + icon) | Chạy được; build bằng `build_app.bat` |
| `docs/` | Quy tắc nghiệp vụ | `rules.md` |

## Cài và chạy (Windows)

```powershell
pip install -r requirements.txt      # cài core + backend (kèm thư viện test)
run_tests.bat                        # TOÀN BỘ test của cả hai người (hoặc: python run_tests.py -v)
run_server.bat                       # giao diện → http://127.0.0.1:8000   ·   API → http://127.0.0.1:8000/docs
cd backend; python -m app.cli examples\nha_rieng.json                       # tính từ JSON
python -m app.cli examples\GraceKIS-K_urawa_ryoke22-1.json --excel out.xlsx --worker "Quang"
```

Chỉ chạy test lõi: `cd core; python -B -m unittest discover -s tests -t . -v`

Sửa giao diện (cần Node): xem `frontend/README.md` (`npm run dev`).

Chưa cài `-e` thì `run_tests.py` / `run_server.bat` tự đặt `PYTHONPATH` = `core;backend`.

## Ứng dụng Windows (Ukitake.exe)

Người dùng cuối **không cần cài Python hay Node**: nhấp đúp `Ukitake.exe` → app tự chạy server ở máy mình
(chỉ 127.0.0.1, máy khác không vào được), mở giao diện trên trình duyệt và hiện cửa sổ nhỏ
*Mở giao diện · Thư mục dữ liệu · Xem log*. Đóng cửa sổ là tắt app. Mở lần hai khi đang chạy → chỉ mở lại giao diện.

**Tạo app** (máy Windows có Python 3.10+; Node có thì build lại giao diện, không có thì dùng `frontend/dist` sẵn):

```bat
build_app.bat        :: tạo .venv-build → cài thư viện → chạy test → PyInstaller → tự kiểm tra bản .exe
```

Kết quả: `dist\Ukitake\Ukitake.exe` (cả thư mục `dist\Ukitake\` đi cùng nhau) và `dist\Ukitake.zip` để gửi người khác.

| | |
|---|---|
| Dữ liệu hồ sơ, Excel xuất ra | `Documents\Ukitake\data\` (đổi bằng biến môi trường `KITAKEI_DATA_ROOT`, vd ổ mạng) |
| Log khi có lỗi | `Documents\Ukitake\logs\ukitake.log` |
| Tự kiểm tra bản đã build | `Ukitake.exe --self-test [file.zip] --report kq.txt` (mã thoát 0 = đạt) |
| Chạy không cửa sổ | `Ukitake.exe --no-gui` · cổng cố định `--port 9000` · không mở trình duyệt `--no-browser` |

Lưu ý: app chưa ký số nên lần đầu Windows SmartScreen có thể báo "Windows protected your PC" →
*More info → Run anyway*. Cập nhật app: thay cả thư mục `Ukitake\`, dữ liệu trong `Documents` vẫn giữ.

## Luồng làm việc qua API

1. `POST /api/cases` — tải ZIP bản vẽ → hồ sơ `<DATA_ROOT>/<ngày>/<công trình>/case.json`, đã phân loại (người 1).
2. `POST /api/cases/{id}/takeoff` — tạo bóc tách theo loại nhà + tầng; kèm **gợi ý** đầu vào (Novopan đọc từ PDF, Mirafoam theo UB設置階, diện tích theo 求積図).
3. `PUT …/takeoff/items/{key}` hoặc `POST …/apply-hint` — nhập số đo → kết quả (core).
4. `POST …/items/{key}/confirm` — người làm xác nhận (tên bắt buộc; 0 phải có lý do).
5. `POST /api/cases/{id}/takeoff/export` — ghi Excel mẫu vào `output/`.

Chi tiết: `backend/README.md`, quy tắc: `core/README.md`, `docs/rules.md`.

Không commit bản vẽ của khách hay file xuất (đã chặn trong `.gitignore`).
