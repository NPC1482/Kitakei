"""Ghi căn cứ và phép tính lên bản vẽ PDF (「Save As」sang file mới trong output/ — không sửa bản gốc, không ghi đè).

Toạ độ nhận vào là điểm PDF (1 điểm = 1/72 inch) theo trang NHƯ ĐANG HIỂN THỊ (đã xoay) — cùng hệ với ảnh trang
mà giao diện vẽ (ảnh px ÷ dpi × 72). Hàm tự đổi về toạ độ gốc của trang khi trang bị xoay.
Chữ dùng font CJK có sẵn của PyMuPDF nên ghi được cả tiếng Nhật.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Literal

import pymupdf

from ..errors import AppError

FONT = "japan"
RED = (1, 0, 0)
Color = tuple[float, float, float]


@dataclass(frozen=True)
class Mark:
    """Hình đánh dấu vị trí đã bóc tách: vòng tròn (x, y, r) hoặc hình chữ nhật (x, y, w, h)."""
    kind: Literal["circle", "rect"]
    x: float
    y: float
    w: float = 20          # circle: bán kính = w
    h: float = 20
    color: Color = RED


def _text_box(page: pymupdf.Page, text: str, x: float, y: float, fontsize: float) -> pymupdf.Rect:
    lines = text.splitlines() or [""]
    width = max(pymupdf.get_text_length(ln, fontname=FONT, fontsize=fontsize) for ln in lines) + 12
    width = min(width, page.rect.width - x - 4)
    return pymupdf.Rect(x, y, x + width, y + len(lines) * fontsize * 1.35 + 8)


def annotate_pdf(src: str | Path, dst: str | Path, page_no: int, text: str, *, x: float = 24, y: float = 24,
                 fontsize: float = 12, marks: Iterable[Mark] = ()) -> Path:
    """Chép `src` → `dst`, ghi `text` (phép tính, nhiều dòng) và các `marks` lên trang `page_no` (từ 1)."""
    src, dst = Path(src), Path(dst)
    if dst.exists():
        raise AppError("output_exists", f"File {dst.name} đã tồn tại — không ghi đè.", 409)
    if not src.is_file():
        raise AppError("drawing_missing", f"Không thấy bản vẽ {src.name}", 404)
    if not str(text or "").strip():
        raise AppError("annotation_empty", "Chưa có phép tính để ghi lên bản vẽ.", 400)
    with pymupdf.open(str(src)) as doc:
        if not 1 <= page_no <= doc.page_count:
            raise AppError("bad_page", f"{src.name} chỉ có {doc.page_count} trang", 400)
        page = doc[page_no - 1]
        to_raw = page.derotation_matrix                      # toạ độ hiển thị → toạ độ gốc của trang
        view_rect = _text_box(page, text, x, y, fontsize)
        box = view_rect * to_raw
        box.normalize()
        page.draw_rect(box, color=RED, fill=(1, 1, 1), width=0.8, fill_opacity=0.85)
        if page.rotation == 0:
            page.insert_textbox(box + (4, 3, -2, 0), text, fontname=FONT, fontsize=fontsize, color=RED)
        else:                                                # trang xoay: chèn theo hướng hiển thị
            page.insert_textbox(box, text, fontname=FONT, fontsize=fontsize, color=RED,
                                rotate=(360 - page.rotation) % 360)
        for m in marks:
            if m.kind == "circle":
                p = pymupdf.Point(m.x, m.y) * to_raw
                page.draw_circle(p, m.w, color=m.color, width=1.5)
            elif m.kind == "rect":
                r = pymupdf.Rect(m.x, m.y, m.x + m.w, m.y + m.h) * to_raw
                r.normalize()
                page.draw_rect(r, color=m.color, width=1.5)
            else:
                raise AppError("bad_mark", f"Loại hình không hợp lệ: {m.kind!r}", 400)
        data = doc.tobytes(garbage=3, deflate=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(dst, "xb") as fh:
            fh.write(data)
    except FileExistsError:
        raise AppError("output_exists", f"File {dst.name} đã tồn tại — không ghi đè.", 409) from None
    return dst
