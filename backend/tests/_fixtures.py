"""Tạo PDF / ZIP giả lập cho test (không dùng dữ liệu khách)."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pymupdf as fitz


def make_pdf(path: Path, pages: list[list[tuple]], landscape: bool = True) -> Path:
    """pages: mỗi trang là danh sách (x, y, text[, rotate]). Chữ Nhật dùng font CJK có sẵn của PyMuPDF."""
    doc = fitz.open()
    for items in pages:
        page = doc.new_page(width=842, height=595) if landscape else doc.new_page()
        for it in items:
            x, y, text = it[:3]
            rotate = it[3] if len(it) > 3 else 0
            page.insert_text((x, y), text, fontname="japan", fontsize=9, rotate=rotate)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path


class _CP932Info(zipfile.ZipInfo):
    """Mô phỏng ZIP tạo trên Windows Nhật: tên file Shift-JIS, không có cờ UTF-8."""

    def _encodeFilenameFlags(self):
        return self.filename.encode("cp932"), self.flag_bits & ~0x800


def make_zip(path: Path, files: dict[str, bytes], cp932: bool = False) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            info = _CP932Info(name) if cp932 else zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return path


def zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def kodate_set(tmp: Path, name: str = "KIS東久留米市浅間町8期1") -> dict[str, bytes]:
    """Bộ nhà riêng tối thiểu: 金物位置図 (2 tầng), 基礎伏図, 求積図, 平面図."""
    out = {}
    specs = {
        f"20251205新規金物位置図{name}.pdf": [
            [(40, 560, "1階耐力壁・金物位置図(1/50)"), (40, 30, name)],
            [(40, 560, "2階耐力壁・金物位置図(1/50)")],
        ],
        f"20251205新規基礎伏図{name}.pdf": [[(40, 560, "基礎伏図(1/50)")]],
        f"20251205新規求積図{name}.pdf": [[
            (40, 560, "求積図(1/100)"),
            (40, 100, "1F床面積;          m2"), (110, 100, "56.31"),
            (40, 120, "2F床面積;          m2"), (110, 120, "40.57"),
            (40, 140, "車庫;"), (80, 140, "0"),
        ]],
        f"20251205新規平面図{name}.pdf": [[(40, 560, "1階平面図(1/50)"), (300, 300, "16520"), (350, 300, "069023")]],
    }
    for fname, pages in specs.items():
        out[fname] = make_pdf(tmp / fname, pages).read_bytes()
    return out


def apartment_set(tmp: Path, name: str = "新築アパート 越谷市東大沢アパート2-1", stair: str = "鉄骨階段") -> dict[str, bytes]:
    out = {}
    specs = {
        f"金物位置図_{name}.pdf": [[(40, 560, "1階耐力壁・金物位置図(1/50)")]],
        f"平面図_{name}.pdf": [[(40, 560, "1階平面図(1/50)"), (200, 200, stair), (300, 300, "15013")]],
        f"立面図_{name}.pdf": [[(40, 560, "南側立面図(1/100)")]],
    }
    for fname, pages in specs.items():
        out[fname] = make_pdf(tmp / fname, pages).read_bytes()
    return out
