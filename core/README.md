# takeoff_core — lõi tính toán bóc tách KITAKEI

Thư viện Python thuần (chỉ dùng thư viện chuẩn, Python ≥ 3.10): nhận số đo đã đọc từ bản vẽ, trả **số lượng cuối**
và **phép tính để ghi lên bản vẽ**. Không đọc PDF, không ghi Excel, không có giao diện — các phần đó (M2–M6) gọi vào đây.

```powershell
cd D:\1号棟\takeoff_core
python -B -m unittest discover -s tests -t . -v        # 59 test
```

In công thức ra console Windows cần `$env:PYTHONIOENCODING = "utf-8"` (công thức có `→ − × ÷`).

## Dùng thế nào

```python
from takeoff import *

novopan_sheets([1365, 1365, 1137.5, 682.5]).value                       # 5  (mỗi tầng một lần gọi)
mirafoam_sheets([1820, 5005, 1820, 4095, 910, 910, 910]).value          # 9
underfloor(56.31, excluded_m2=[1.65, 3.31], layout_sheets=62).value     # 11 kiện (cho cả hai hãng)

cap  = wall_cap_length([8325.5, 16375, 12610.5], locations=18)          # 笠木: .total_mm .locations .length_mm
sill = sill_length([("15013", 1), ("02609", 2), Sash("08020", 1, main_entrance=True)])   # サッシ下端
akw50_rolls(apartments_from_ub([3, 3, 3])).value                        # 23
br75_rolls(63250, apartments=10, cap_length_mm=cap).value               # 21 (c=4 d=10 e=5 f=2)
la_rolls(cap, sill).value
plastic_posts([(1365, 1592.5)]).value                                   # 6
```

Mọi hàm trả `Calc`: `value` (None nếu chưa tính được), `formula` (ghi lên bản vẽ), `parts` (số trung gian),
`warnings` (đọc và kiểm tra), `issues` (chặn xác nhận). Số đo sai kiểu/âm → `ValueError`; vi phạm quy tắc nghiệp vụ
(thiếu 割付, lệch ≥ 2 tấm…) → `issues`. Tính bằng `Fraction` nên làm tròn lên không sai số (63.25 ÷ 20 = 3.1625 → 4).

| Hạng mục | Hàm | Công thức (làm tròn lên) | Nguồn |
|---|---|---|---|
| Novopan (từng tầng) | `novopan_sheets` | floor(d÷910) tấm + mảnh lẻ; hai mảnh r₁+r₂=910 dùng chung một tấm | 手順書 tr.19–26, Q&A 20250411 #1 |
| Mirafoam | `mirafoam_sheets` | Σ cạnh (mm) ÷ 1820 | tr.27–30 |
| 床下断熱材 | `underfloor` | (S₁ − phần trừ) ÷ 0.82 → tấm; kiện = ceil(割付 ÷ 6), +1 nếu ∈ [6k−1, 6k]; lệch ≥ 2 tấm thì chặn | UFI-01..05 (2026-12-04) |
| AKW-50 | `akw50_rolls` | căn×2 + căn÷2 | tr.43 |
| BR-75 | `br75_rolls` | c+d+e+f: chu vi÷20m, căn, nắp×2÷20m, căn÷5 | tr.45–55 |
| Màng LA | `la_rolls` | nắp÷20m + mép dưới khung cửa÷20m | tr.56–61 |
| Trụ đỡ sàn nhựa | `plastic_posts` | giao điểm lưới 455 trong phòng | tr.62–64 (suy ra, xem dưới) |

## Khác với 手順書 20250915 (bản PDF)

- **床下断熱材 đã đổi** từ 2026-12-04: ÷0.82 ÷6 (không còn ÷1.65 ÷3/4), +1 kiện gần đầy, số kiện cuối theo 割付.
  Công thức cũ vẫn gọi được: `underfloor(..., board_area_m2=1.65, pack_size=3, bump=False)`.
- Các câu hỏi mở trong bản tóm tắt đầu tiên đã có đáp án từ code đang chạy và bảng công thức của nhóm:
  Novopan chỉ dùng lại mảnh dư khi hai mảnh cộng đúng 910; khung cửa cao **≥ 1800 bị loại** (`高さ1800以上`).

## Còn mở (cần xác nhận với người soạn tài liệu / KITAKEI)

1. **Trụ đỡ sàn nhựa**: tài liệu chỉ có hình. Công thức `(ceil(rộng÷455)−1)×(ceil(sâu÷455)−1)` khớp ví dụ 1365×1592.5 = 6 trụ,
   nhưng ví dụ 4 trụ (căn 202) và phòng không chữ nhật chưa kiểm chứng được.
2. **Căn hộ chưa có đối chiếu độc lập**: KodateTakeoff không làm アパート; các hàm căn hộ chỉ đối chiếu với ví dụ trong 手順書.
3. **Mã khung cửa 6 số** (`069023` → 690×230): suy ra từ đúng một ví dụ.
4. Số thập phân hiển thị trong `formula` làm tròn nửa lên (2.2255 → 2.23); tài liệu hay cắt bớt (2.22). Không ảnh hưởng kết quả.

## Liên quan tới các thư mục cũ trong D:\1号棟

`kitakei_calc/` (lõi cũ, quy tắc 2025-09) và `KodateTakeoff_source/` (app nhà riêng 1.1.0) **không bị sửa**. Test
`tests/test_parity_kodate.py` đối chiếu Novopan (1500 tập ngẫu nhiên) và `packs_for` với `KodateTakeoff_source/app`;
tự bỏ qua nếu thư mục đó không có (hoặc đặt biến môi trường `KODATE_APP`).
