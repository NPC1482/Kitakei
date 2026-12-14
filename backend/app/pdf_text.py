"""1.4 — Đọc chữ trong PDF bản vẽ (PyMuPDF).

Bản vẽ CAD hay có:
- chữ xoay dọc (trang xoay 90° hoặc dòng chữ hướng (0,-1)),
- nhãn và giá trị là HAI đoạn chữ riêng (`1F床面積;      m2` và `45.50` đặt vào khoảng trống),
- chữ cách từng ký tự (`基 礎 伏 図`).
Vì vậy mọi đoạn chữ được quy về "hệ toạ độ đọc": u = dọc theo dòng, v = vuông góc dòng.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore

from .models import AreaValue, Evidence, SashCode

# ------------------------------------------------------------------ chuẩn hoá chữ

_CJK_GAP = re.compile(r"(?<=[^\x00-\x7F])[ 　]+(?=[^\x00-\x7F])")
_CJK_DIGIT_GAP = re.compile(r"(?<=[^\x00-\x7F])[ 　]+(?=\d)|(?<=\d)[ 　]+(?=[^\x00-\x7F（(])")


def norm(text: str) -> str:
    """NFKC (全角→半角, ｶﾅ→カナ) + bỏ khoảng trắng chen giữa chữ Nhật."""
    t = unicodedata.normalize("NFKC", text or "")
    t = t.replace("㎡", "m2")
    t = _CJK_GAP.sub("", t)
    return t.strip()


def squeeze(text: str) -> str:
    """Bỏ cả khoảng trắng giữa chữ Nhật và số — dùng cho tên công trình/tiêu đề."""
    return _CJK_DIGIT_GAP.sub("", norm(text))


# ------------------------------------------------------------------ đoạn chữ theo hệ toạ độ đọc

@dataclass
class Span:
    text: str           # đã norm()
    u0: float
    u1: float
    v: float            # tâm theo phương vuông góc dòng
    h: float            # chiều cao chữ
    dir: tuple
    size: float
    bbox: tuple


@dataclass
class PageText:
    page: int
    rotation: int
    spans: list[Span]
    text: str           # toàn trang, đã norm()
    has_text: bool
    has_images: bool
    title: Optional[str] = None
    scale: Optional[int] = None
    floor: Optional[str] = None


@dataclass
class DrawingText:
    path: Path
    pages: list[PageText] = field(default_factory=list)

    @property
    def all_text(self) -> str:
        return "\n".join(p.text for p in self.pages)


def _spans(page) -> list[Span]:
    out = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            dx, dy = line.get("dir", (1, 0))
            for s in line.get("spans", []):
                t = norm(s.get("text", ""))
                if not t:
                    continue
                x0, y0, x1, y1 = s["bbox"]
                corners = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
                us = [x * dx + y * dy for x, y in corners]
                vs = [-x * dy + y * dx for x, y in corners]
                out.append(
                    Span(t, min(us), max(us), (min(vs) + max(vs)) / 2, max(vs) - min(vs),
                         (round(dx, 2), round(dy, 2)), s.get("size", 0.0), (x0, y0, x1, y1))
                )
    return out


_TITLE = re.compile(r"(.{2,40}?図)\s*[\(（]\s*1\s*/\s*(\d{2,3})\s*[\)）]")
_FLOOR = re.compile(r"([1-3])\s*(?:階|F)(?![a-zA-Z])")


def _title(spans: list[Span]) -> tuple[Optional[str], Optional[int]]:
    best = None
    for s in spans:
        m = _TITLE.search(squeeze(s.text))
        if m:
            title = m.group(1).strip(" ・:：")
            cand = (s.size, len(title), title, int(m.group(2)))
            if best is None or cand[:2] > best[:2]:
                best = cand
    if best:
        return best[2], best[3]
    return None, None


def read_pdf(path: Path) -> DrawingText:
    doc = fitz.open(str(path))
    dt = DrawingText(Path(path))
    try:
        for i, page in enumerate(doc, 1):
            spans = _spans(page)
            text = "\n".join(s.text for s in spans)
            title, scale = _title(spans)
            floor = None
            if title:
                m = _FLOOR.search(title)
                floor = f"{m.group(1)}階" if m else None
            dt.pages.append(
                PageText(
                    page=i, rotation=page.rotation, spans=spans, text=text,
                    has_text=bool(text.strip()), has_images=bool(page.get_images()),
                    title=title, scale=scale, floor=floor,
                )
            )
    finally:
        doc.close()
    return dt


# ------------------------------------------------------------------ ghép nhãn ↔ giá trị

_NUM = re.compile(r"^\d{1,4}(?:\.\d{1,3})?$")


def value_after(spans: list[Span], label: Span, max_gap: float = 80) -> Optional[Span]:
    """Số đầu tiên trên CÙNG dòng, từ đầu nhãn trở đi (kể cả nằm trong khoảng trống của nhãn)."""
    tol = max(3.0, label.h * 0.6)
    cands = [
        s for s in spans
        if s is not label and _NUM.match(s.text) and s.dir == label.dir
        and abs(s.v - label.v) < tol and label.u0 - 2 <= s.u0 <= label.u1 + max_gap
    ]
    return min(cands, key=lambda s: s.u0) if cands else None


def value_below(spans: list[Span], label: Span, max_gap: float = 30) -> Optional[Span]:
    """Đoạn chữ ngay dưới nhãn (bảng có tiêu đề cột) — cùng hướng, chồng lấn theo u."""
    cands = [
        s for s in spans
        if s is not label and s.dir == label.dir and label.v < s.v <= label.v + max_gap
        and min(s.u1, label.u1) - max(s.u0, label.u0) > 0
    ]
    return min(cands, key=lambda s: s.v) if cands else None


# ------------------------------------------------------------------ diện tích (求積図)

# key → regex nhãn (đã norm). Nhóm 1 (nếu có) = tầng.
_AREA_LABELS = [
    ("floor_{}", re.compile(r"^([1-3])\s*(?:F|階)\s*床面積(?!求積図|表)")),   # bỏ tiêu đề 「1階床面積求積図 S:1/100」(số 1 của tỷ lệ)
    ("building_area", re.compile(r"^建築面積(?!求積図|表)")),
    ("total_floor_area", re.compile(r"^延べ?床面積")),
    ("garage", re.compile(r"^車庫\s*[;；:：]")),
    ("site_area", re.compile(r"^敷地面積")),
    ("residential_area", re.compile(r"^住宅床面積")),
]
# Giá trị nằm luôn trong một đoạn chữ: "45.50-11.69=33.81(住宅部分)", "車庫面積 11.69m2", "1階床面積 56.31m2"
_AREA_INLINE = [
    ("residential_1f", re.compile(r"=\s*(\d+(?:\.\d+)?)\s*\(住宅部分\)")),
    ("interior_1f", re.compile(r"=\s*(\d+(?:\.\d+)?)\s*\(室内部分\)")),
    ("garage", re.compile(r"車庫面積\s*(\d+(?:\.\d+)?)")),
    ("floor_{}", re.compile(r"([1-3])\s*(?:F|階)\s*床面積\s*[;；:：]?\s*(\d+(?:\.\d+)?)\s*m2")),
]


_TABLE_TITLE = re.compile(r"^(?:床面積表\s*[<＜(（]\s*([1-3])\s*階\s*[>＞)）]|(建築面積表))$")
_TOTAL = re.compile(r"^\d+\.\d{1,2}$")             # dòng tổng ghi 2 số lẻ; các dòng chi tiết ghi 6 số lẻ
_M2 = re.compile(r"^(\d+(?:\.\d+)?)\s*m2$")


def _table_totals(p: PageText) -> list[tuple[str, float, str]]:
    """Mỗi bảng 「床面積表<N階>」/「建築面積表」: tổng = số cuối cột 計(m2) ngay dưới tiêu đề (trước tiêu đề bảng kế).

    Một tầng có thể có 2 bảng (không/ có 車庫) → trả về cả hai. Trả (khoá, giá trị, căn cứ)."""
    titles = [(s, _TABLE_TITLE.match(s.text)) for s in p.spans]
    titles = [(s, m) for s, m in titles if m and s.dir == (1.0, 0.0)]
    out = []
    for s, m in titles:
        below = [t.v for t, _ in titles if t is not s and t.v > s.v and abs(t.u0 - s.u0) < 40]
        limit = min(below, default=float("inf"))
        col = [c for c in p.spans if c.dir == s.dir and s.v < c.v < limit and s.u0 + 20 <= c.u0 <= s.u0 + 150
               and re.match(r"^\d+\.\d+$", c.text)]
        if not col:
            continue
        last = max(col, key=lambda c: c.v)
        if _TOTAL.match(last.text):
            out.append((f"floor_{m.group(1)}" if m.group(1) else "building_area", float(last.text), f"{s.text} 計 {last.text}"))
    return out


def extract_areas(dt: DrawingText, drawing_id: str) -> dict[str, AreaValue]:
    found: dict[str, AreaValue] = {}

    def put(key: str, value: str, page: int, text: str):
        if key not in found:
            found[key] = AreaValue(value=float(value), evidence=Evidence(drawing_id=drawing_id, page=page, text=text))

    for p in dt.pages:                 # ưu tiên các bảng 床面積表 (số đã được tổng hợp trên bản vẽ)
        per: dict[str, list[tuple[float, str]]] = {}
        for key, val, text in _table_totals(p):
            per.setdefault(key, []).append((val, text))
        for key, vals in per.items():
            big = max(vals)
            put(key, str(big[0]), p.page, big[1])
            if len(vals) > 1 and min(vals)[0] < big[0]:      # tầng có 車庫: bảng nhỏ = phần nhà ở, không tính 車庫
                put(key + "_house", str(min(vals)[0]), p.page, min(vals)[1])
        for lab in p.spans:
            if lab.text == "車庫面積":
                v = next((c for c in sorted(p.spans, key=lambda c: c.u0) if c is not lab and _M2.match(c.text)
                          and abs(c.v - lab.v) < 4 and lab.u1 - 2 <= c.u0 <= lab.u1 + 120), None)
                if v:
                    put("garage", _M2.match(v.text).group(1), p.page, f"車庫面積 {v.text}")

    for p in dt.pages:
        for s in p.spans:
            for key, rx in _AREA_INLINE:
                m = rx.search(s.text)
                if m:
                    if "{}" in key:
                        put(key.format(m.group(1)), m.group(2), p.page, s.text)
                    else:
                        put(key, m.group(1), p.page, s.text)
            for key, rx in _AREA_LABELS:
                m = rx.search(s.text)
                if not m:
                    continue
                k = key.format(m.group(1)) if "{}" in key else key
                inline = re.search(r"[;；:：]\s*(\d+(?:\.\d+)?)", s.text)
                if inline:
                    put(k, inline.group(1), p.page, s.text)
                    continue
                v = value_after(p.spans, s)
                if v:
                    put(k, v.text, p.page, f"{s.text} → {v.text}")
    return found


# ------------------------------------------------------------------ tên công trình

SERIES = ["GraceKIS", "LIGARE", "Re・Terrechez", "Re・Terreshez", "Terrechez", "Terrace", "Teracce",
          "Style", "IKI", "アーバンスタイル", "CRAFTPiT", "KIS"]
_PLACE = re.compile(r"[都道府県市区町村郡]")
_NAME_IN_TEXT = re.compile(
    r"((?:" + "|".join(re.escape(s) for s in SERIES) + r")[^\s]{0,12}?[^\s]*?[市区町村郡][^\s]{1,25}?\d+(?:期\s?\d+|-\d+)?)"
)


def project_names_from_text(dt: DrawingText, drawing_id: str) -> list[dict]:
    out = []
    for p in dt.pages:
        for s in p.spans:
            t = squeeze(s.text)
            m = _NAME_IN_TEXT.search(t)
            if m:
                out.append({"name": m.group(1).replace(" ", ""), "source": "title",
                            "drawing_id": drawing_id, "page": p.page})
            elif "アパート" in t and _PLACE.search(t) and len(t) <= 40:
                out.append({"name": t, "source": "title", "drawing_id": drawing_id, "page": p.page})
    return out


# ------------------------------------------------------------------ mã khung cửa (サッシ)

_SASH = re.compile(r"^(\d{5}|\d{6})$")


def extract_sash_codes(dt: DrawingText, drawing_id: str) -> list[SashCode]:
    """Ứng viên mã khung cửa trên 平面図/立面図 (16520 → 1650×2000, 069023 → 690×230).

    Lọc bằng kích thước hợp lý; vẫn cần người làm đối chiếu (số khác 5 chữ số có thể lọt vào).
    """
    from takeoff import parse_sash_code

    out = []
    for p in dt.pages:
        for s in p.spans:
            if not _SASH.match(s.text):
                continue
            w, h = parse_sash_code(s.text)
            if not (150 <= w <= 3600 and 150 <= h <= 2600):
                continue
            out.append(SashCode(code=s.text, width_mm=int(w), height_mm=int(h),
                                counted_for_la=h < 1800, drawing_id=drawing_id, page=p.page))
    return out


# ------------------------------------------------------------------ 仕様書: tầng đặt UB, hãng cách nhiệt

def extract_spec_info(dt: DrawingText) -> dict:
    info: dict = {}
    for p in dt.pages:
        for s in p.spans:
            if "UB設置階" in s.text and "ub_floor" not in info:
                below = value_below(p.spans, s)
                if below:
                    m = re.search(r"([1-3])\s*階", below.text)
                    if m:
                        info["ub_floor"] = f"{m.group(1)}階"
            m = re.search(r"使用断熱材メーカー\s*[:：]\s*(\S+)", s.text)
            if m and "insulation_maker" not in info:
                info["insulation_maker"] = m.group(1)
    return info


def find_keywords(dt: DrawingText, words: Iterable[str]) -> Counter:
    c: Counter = Counter()
    for p in dt.pages:
        for w in words:
            c[w] += squeeze(p.text).count(w)
    return c
