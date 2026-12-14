# frontend

React 19 + TypeScript 5.9 + Vite 8 + pdf.js 6. Giao diện cho người làm bóc tách: nhận ZIP → xem bản vẽ → nhập/xác nhận → xuất Excel.

## Dùng bản đã build (không cần Node)

`frontend/dist/` đã build sẵn. Chạy `run_server.bat` ở thư mục gốc rồi mở **http://127.0.0.1:8000** — backend phục vụ luôn giao diện.

## Phát triển giao diện (cần Node ≥ 20)

```powershell
cd frontend
npm install                 # lần đầu
npm run dev                 # http://127.0.0.1:5173 — tự tải lại khi sửa code; /api chuyển sang backend :8000
npm test                    # vitest
npm run typecheck
npm run build               # → dist/ (backend tự dùng bản mới)
npm run gen:api             # sau khi đổi API ở backend: sinh lại src/api/schema.d.ts
```

Backend vẫn phải chạy (`run_server.bat`). Đổi địa chỉ backend: `$env:VITE_API_TARGET="http://…:8000"`.

## Cấu trúc

| File | Việc |
|---|---|
| `src/api/schema.d.ts` | Kiểu TypeScript **sinh tự động** từ `openapi.json` — không sửa tay |
| `src/api/types.ts` | Tên gọn: `Case`, `Drawing`, `TakeoffState`… |
| `src/api/client.ts` | `request()` + `ApiError` (gom lỗi `{code, detail}`, lỗi 422, mất kết nối) |
| `src/api/endpoints.ts` | Một hàm cho mỗi endpoint (`api.createCase`, `api.confirm`…) |
| `src/lib/itemForms.ts` | Form nhập từng hạng mục ↔ `inputs` của backend (có test) |
| `src/lib/labels.ts` | Nhãn Nhật/Việt cho mã hạng mục, trạng thái, diện tích |
| `src/lib/hooks.ts` | `useAsync`, `useWorker` (tên người làm, nhớ trong trình duyệt) |
| `src/pdf/PdfPage.tsx` | Vẽ một trang PDF + lớp phủ SVG; đổi toạ độ PDF ↔ màn hình ↔ PyMuPDF (backend) |
| `src/pages/CaseListPage.tsx` | Danh sách hồ sơ + tải ZIP |
| `src/pages/CaseDetailPage.tsx` | Thông tin hồ sơ · danh sách bản vẽ · xem bản vẽ · bảng bóc tách |
| `src/components/TakeoffPanel.tsx` | Gợi ý → nhập → Tính → Xác nhận / Mở lại → Xuất Excel |

## Việc tiếp theo

- [ ] Vẽ lên lớp phủ các ký hiệu ▽ backend đã nhận (cần API trả toạ độ — `pdf_novopan` đã có sẵn) và cho sửa/bỏ từng ký hiệu.
- [ ] Đo 柱間 bằng cách nhấp hai cột trên bản vẽ (`onClickPdf` trả toạ độ PyMuPDF; cần tỷ lệ trang từ `pages[].scale`).
- [ ] Đếm 割付 tấm 910×910 trên 基礎伏図 bằng lưới kéo thả.
- [ ] Sửa tay tên công trình / loại nhà / loại thang (`api.updateCase` đã có).
- [ ] Đóng gói ZIP trả khách (backend chưa có).
