"""Ghi schema OpenAPI của backend ra file (không cần chạy server).

    python backend/scripts/export_openapi.py [đường_dẫn_ra]     (mặc định: frontend/openapi.json)

Frontend sinh kiểu TypeScript từ file này: `cd frontend; npm run gen:api`.
Chạy lại mỗi khi đổi API (models.py, api/*.py) rồi commit cả openapi.json lẫn src/api/schema.d.ts.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "core")]

from app.main import create_app          # noqa: E402
from app.settings import Settings        # noqa: E402

out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "frontend" / "openapi.json"
spec = create_app(Settings(data_root=Path(tempfile.mkdtemp()))).openapi()
out.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Đã ghi {out} ({len(spec['paths'])} đường dẫn)")
