# Ukitake — công cụ bóc tách khối lượng KITAKEI

| Thư mục | Vai trò | Trạng thái |
|---|---|---|
| `core/` | Lõi tính toán (Python thuần, có test) | Xong: 7 hạng mục |
| `backend/` | API FastAPI: nhận hồ sơ, phân loại, gọi core, xuất Excel/PDF/ZIP | Chưa làm |
| `frontend/` | React + TypeScript + pdf.js: đánh dấu trên bản vẽ | Chưa làm |
| `docs/` | Quy tắc nghiệp vụ, API | `rules.md` |

Chạy test lõi: `cd core; python -B -m unittest discover -s tests -t . -v`

Không commit bản vẽ của khách hay file xuất (đã chặn trong `.gitignore`).
