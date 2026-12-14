# Ghi chú tích hợp: người 1 (Quang) + người 2 (Son) → một dự án

Gốc: nhánh `son1` (commit cff567b) của https://github.com/NPC1482/Kitakei + toàn bộ code người 1 (`KItakei\kitakei_calc`).

## Một lệnh chạy tất cả
`python run_tests.py` (hoặc `run_tests.bat`): **136 test, 0 lỗi**. Có 4 test bỏ qua vì cần dữ liệu/chương trình ngoài repo:
- 2 test GraceKIS thật: `KITAKEI_SAMPLE_ZIP`, `KITAKEI_SAMPLE_PDF`. Đã chạy đạt khi đặt biến.
- 2 test đối chiếu KodateTakeoff: `KODATE_APP`, chỉ có trên máy Son.

| Bộ | Số test | Nguồn |
|---|---|---|
| core/tests (cũ của Son) | 59 | giữ nguyên |
| core/tests/test_quang_examples.py | 17 | test cũ của người 1 chưa có bên Son (bảng tr.25, GraceKIS, quy tắc cách nhiệt cũ, căn hộ) |
| backend/tests (cũ của Son) | 22 | giữ nguyên |
| backend/tests: test_app_api, test_app_intake_text, test_pdf_novopan | 29 | người 1 |
| backend/tests/test_api_takeoff.py | 5 | API nối hồ sơ ↔ takeoff ↔ Excel |
| backend/tests/test_cli.py | 4 | CLI JSON |

## Một lõi duy nhất: `core/takeoff` (của Son)
Lõi cũ `kitakei_calc` của người 1 đã bỏ. Lý do: lõi của Son theo quy tắc cách nhiệt sàn hiện hành (từ 2026-12-04: tấm 0.82 m², 6 tấm/kiện, theo 割付), còn lõi cũ theo công thức đã hết hiệu lực. Mọi ví dụ cũ của người 1 đều đã chuyển sang lõi chung và vẫn đạt.

| Cũ (kitakei_calc) | Bây giờ |
|---|---|
| `python -m kitakei_calc file.json` | `python -m app.cli file.json` (backend/), JSON dạng `items` (xem backend/examples) |
| `kitakei_calc.pdf_novopan` | `app/pdf_novopan.py` (dùng `takeoff.novopan_sheets`) |
| `kitakei_calc.apartment.parse_sash_code` | `takeoff.parse_sash_code` |
| `tests/test_examples.py` | `core/tests/test_quang_examples.py` + test sẵn có của Son |

## Code của Son
Không sửa logic: `core/takeoff`, `backend/app/services`, `errors.py`, mẫu Excel giữ nguyên.
Chỉ sửa tài liệu và cấu hình: các README, `backend/pyproject.toml` (thêm thư viện), `backend/app/__init__.py`, `.gitignore`.

## Thêm ở thư mục gốc
`run_tests.py`, `run_tests.bat`, `run_server.bat`, `requirements.txt` (`-e ./core`, `-e ./backend[test]`).

## Đưa lên git (gợi ý)
```
cd Kitakei_son1
git checkout -b tich-hop son1
(copy toàn bộ Kitakei_tich_hop đè vào, trừ thư mục data/)
python run_tests.py
git add . && git commit -m "Tích hợp người 1 + người 2: API hồ sơ, nối takeoff, test chung"
```
