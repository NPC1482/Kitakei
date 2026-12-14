"""(Người 1 — đọc đầu vào) Đọc bản vẽ 耐力壁・金物位置図 (PDF vector) → danh sách vị trí Novopan theo tầng.

Cần thêm thư viện:  pip install pymupdf

Cách nhận diện (đã kiểm tra trên bộ GraceKIS-K さいたま市浦和区領家22-1):
- Ký hiệu 構造用パーティクルボード (Novopan) là tam giác CÂN ▽ (cạnh ~6–7 pt ở bản 1/50).
  Ký hiệu đậm (4.0倍) = tam giác ngoài + tam giác nhỏ bên trong → vẫn là 1 tấm.
- Ký hiệu 筋違い (thanh giằng chéo) là tam giác VUÔNG ◺ → bỏ qua.
- Mỗi ký hiệu = 1 mặt ván = 1 vị trí. Tường kép có thể có 3 ký hiệu cho cùng một nhịp.
- Cạnh đáy của ▽ song song với tường; khoảng cách cột = khoảng cách tâm giữa hai cột (ô vuông ~105 mm)
  gần nhất ở hai phía ký hiệu, trên đường tường phía mũi tam giác.

Kết quả luôn phải được người làm xem lại trên file PDF đã khoanh (annotate) trước khi chốt.
"""
from __future__ import annotations

import collections
import itertools
import math
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    try:
        import fitz  # type: ignore
    except ImportError:
        fitz = None

POINT_MM = 25.4 / 72  # 1 pt trên giấy = 0.3528 mm


def _require():
    if fitz is None:
        raise RuntimeError("Cần cài PyMuPDF: pip install pymupdf")


# ------------------------------------------------------------------ hình học cơ bản

def _line_segments(page):
    out = []
    for p in page.get_drawings():
        for it in p["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                out.append((a.x, a.y, b.x, b.y))
    return out


def _triangles(segments, max_side=20.0):
    key = lambda x, y: (round(x * 2) / 2, round(y * 2) / 2)
    adj = collections.defaultdict(set)
    for x0, y0, x1, y1 in segments:
        if not (0.5 < math.dist((x0, y0), (x1, y1)) < max_side):
            continue
        a, b = key(x0, y0), key(x1, y1)
        if a != b:
            adj[a].add(b)
            adj[b].add(a)
    found = set()
    for a in adj:
        for b in adj[a]:
            for c in adj[b]:
                if c != a and a in adj[c]:
                    found.add(frozenset((a, b, c)))
    return [tuple(sorted(t)) for t in found if len(t) == 3]


def _posts(segments, lo=4.5, hi=7.5):
    """Ô vuông cột (105 mm ≈ 6 pt ở 1/50) → danh sách tâm (x, y)."""
    H, V = [], []
    for x0, y0, x1, y1 in segments:
        if abs(y0 - y1) < 0.05 and lo <= abs(x1 - x0) <= hi:
            H.append((min(x0, x1), max(x0, x1), y0))
        elif abs(x0 - x1) < 0.05 and lo <= abs(y1 - y0) <= hi:
            V.append((min(y0, y1), max(y0, y1), x0))
    out = set()
    for x0, x1, y in H:
        side = x1 - x0
        left = any(abs(v[0] - y) < 0.3 and abs(v[2] - x0) < 0.3 and abs((v[1] - v[0]) - side) < 0.6 for v in V)
        right = any(abs(v[0] - y) < 0.3 and abs(v[2] - x1) < 0.3 for v in V)
        if left and right:
            out.add((round((x0 + x1) / 2, 2), round(y + side / 2, 2)))
    return sorted(out)


def _sides(t):
    return sorted(math.dist(p, q) for p, q in itertools.combinations(t, 2))


def _is_right(t):
    s = _sides(t)
    return abs(s[0] ** 2 + s[1] ** 2 - s[2] ** 2) / s[2] ** 2 < 0.08


def _inside(small, big):
    """small có nằm trong big không (dùng nhận ký hiệu đậm)."""
    (ax, ay), (bx, by), (cx, cy) = big

    def sign(p, q, r):
        return (p[0] - r[0]) * (q[1] - r[1]) - (q[0] - r[0]) * (p[1] - r[1])

    def contains(pt):
        d1, d2, d3 = sign(pt, (ax, ay), (bx, by)), sign(pt, (bx, by), (cx, cy)), sign(pt, (cx, cy), (ax, ay))
        neg = d1 < 0 or d2 < 0 or d3 < 0
        pos = d1 > 0 or d2 > 0 or d3 > 0
        return not (neg and pos)

    return all(contains(p) for p in small)


# ------------------------------------------------------------------ chuẩn hóa kích thước

def snap_span(mm: float) -> tuple[Decimal, bool]:
    """Đưa số đo (có sai số vẽ ±3 mm) về kích thước chuẩn của lưới 910.

    Ứng viên: bội số 227.5, và bội số 227.5 ± 105 / ± 52.5 (cột lệch nửa/một bề rộng cột, vd 805 = 910 − 105).
    Trả về (giá trị, đã_khớp_chuẩn). Không khớp ứng viên nào trong 6 mm → làm tròn 5 mm và báo không chắc.
    """
    best = None
    k_max = int(mm // 227.5) + 2
    for k in range(0, k_max + 1):
        for off in (0, -105, 105, -52.5, 52.5):
            cand = k * 227.5 + off
            if cand <= 0:
                continue
            d = abs(cand - mm)
            if best is None or d < best[0]:
                best = (d, cand)
    if best and best[0] <= 6:
        return Decimal(str(best[1])), True
    return Decimal(str(round(mm / 5) * 5)), False


# ------------------------------------------------------------------ đọc từng trang

@dataclass
class NovopanMark:
    page: int
    floor: Optional[str]
    center: tuple            # toạ độ PDF (chưa xoay)
    triangle: tuple
    orientation: str         # 'V' hoặc 'H' (hướng cạnh đáy trong toạ độ PDF)
    bold: bool               # ký hiệu đậm (4.0倍)
    span_mm: Optional[Decimal] = None
    span_measured_mm: Optional[float] = None
    span_standard: bool = False
    posts: Optional[tuple] = None
    note: str = ""


@dataclass
class PageResult:
    page: int
    floor: Optional[str]
    scale: int
    marks: list = field(default_factory=list)
    ignored_outside_plan: int = 0


def _page_title(page):
    text = unicodedata.normalize("NFKC", page.get_text())
    m = re.search(r"([123])階\s*耐力壁", text)
    floor = f"{m.group(1)}階" if m else None
    s = re.search(r"\(\s*1\s*/\s*(\d+)\s*\)", text)
    scale = int(s.group(1)) if s else 50
    return floor, scale


def read_page(page, page_no: int) -> PageResult:
    floor, scale = _page_title(page)
    mm_per_pt = POINT_MM * scale
    segs = _line_segments(page)
    tris = _triangles(segs)
    posts = _posts(segs)
    result = PageResult(page_no, floor, scale)

    iso = [t for t in tris if not _is_right(t)]
    big = [t for t in iso if 5.5 <= _sides(t)[0] and _sides(t)[2] <= 8.0]
    small = [t for t in iso if _sides(t)[2] < 5.0]

    for t in big:
        base = None
        for p, q in itertools.combinations(t, 2):
            if abs(p[0] - q[0]) < 0.3:
                base = ("V", p, q)
            elif abs(p[1] - q[1]) < 0.3:
                base = ("H", p, q)
        if not base:
            continue
        ori, p, q = base
        apex = next(v for v in t if v not in (p, q))
        cx = sum(v[0] for v in t) / 3
        cy = sum(v[1] for v in t) / 3
        mark = NovopanMark(page_no, floor, (cx, cy), t, ori, any(_inside(s, t) for s in small))

        # cột nằm trên đường tường phía mũi tam giác
        axis, along = (0, 1) if ori == "V" else (1, 0)
        near = [pp for pp in posts if abs(pp[axis] - apex[axis]) <= 9]
        if not [pp for pp in posts if math.dist(pp, (cx, cy)) < 60]:
            result.ignored_outside_plan += 1   # chú giải / ngoài mặt bằng
            continue
        lines = sorted({round(pp[axis]) for pp in near}, key=lambda v: abs(v - apex[axis]))
        for lv in lines:
            on = [pp for pp in near if abs(pp[axis] - lv) <= 1]
            before = [pp for pp in on if pp[along] < (cx, cy)[along]]
            after = [pp for pp in on if pp[along] > (cx, cy)[along]]
            if before and after:
                a = max(before, key=lambda pp: pp[along])
                b = min(after, key=lambda pp: pp[along])
                measured = (b[along] - a[along]) * mm_per_pt
                mark.span_measured_mm = round(measured, 1)
                mark.span_mm, mark.span_standard = snap_span(measured)
                mark.posts = (a, b)
                if not mark.span_standard:
                    mark.note = "Khoảng cách không khớp kích thước chuẩn — đo lại trên bản vẽ."
                break
        else:
            mark.note = "Không tìm thấy cột ở hai phía — kiểm tra tay."
        result.marks.append(mark)
    return result


def read_pdf(path: str) -> list[PageResult]:
    _require()
    doc = fitz.open(path)
    pages = []
    for i, page in enumerate(doc, 1):
        r = read_page(page, i)
        if r.floor or r.marks:
            pages.append(r)
    return pages


def spans_by_floor(pages: list[PageResult]) -> dict[str, list]:
    out: dict[str, list] = {}
    for r in pages:
        key = r.floor or f"trang {r.page}"
        out.setdefault(key, []).extend(m.span_mm for m in r.marks if m.span_mm is not None)
    return out


# ------------------------------------------------------------------ ghi chú lên PDF (bước ③④ của hướng dẫn)

_COLORS = [(1, 0, 0), (0, 0.45, 1), (0, 0.6, 0), (0.85, 0.4, 0), (0.6, 0, 0.8), (0, 0.6, 0.6)]


def annotate(path: str, out_path: str, pages: list[PageResult]) -> None:
    """Khoanh từng ký hiệu Novopan (màu theo khoảng cách cột), ghi khoảng cách và bảng tổng mỗi tầng."""
    _require()
    from takeoff import novopan_sheets

    doc = fitz.open(path)
    for r in pages:
        page = doc[r.page - 1]
        spans = sorted({m.span_mm for m in r.marks if m.span_mm is not None})
        color = {s: _COLORS[i % len(_COLORS)] for i, s in enumerate(spans)}
        # khoanh từng ký hiệu
        for m in r.marks:
            c = color.get(m.span_mm, (1, 0, 1))
            cx, cy = m.center
            page.draw_circle(fitz.Point(cx, cy), 6.5, color=c, width=1.2)
            if m.posts:
                (ax, ay), (bx, by) = m.posts
                page.draw_line(fitz.Point(ax, ay), fitz.Point(bx, by), color=c, width=0.8, dashes="[2 1] 0")
        # một nhãn cho mỗi nhịp (gộp các mặt ván cùng nhịp, vd tường kép 3 mặt)
        by_span = collections.defaultdict(list)
        for m in r.marks:
            if m.posts:
                along = 1 if m.orientation == "V" else 0
                key = (m.span_mm, round(m.posts[0][along]), round(m.posts[1][along]))
            else:
                key = (None, round(m.center[0]), round(m.center[1]))
            by_span[key].append(m)
        for (span, *_), ms in by_span.items():
            c = color.get(span, (1, 0, 1))
            # đặt nhãn cạnh ký hiệu xa nhất theo hướng màn hình (phải-trên)
            view = [fitz.Point(*m.center) * page.rotation_matrix for m in ms]
            anchor = max(view, key=lambda p: p.x)
            p = fitz.Point(anchor.x + 8, anchor.y - 6) * page.derotation_matrix
            text = f"{span}" if span is not None else "?"
            if len(ms) > 1:
                text += f" x{len(ms)}"
            page.insert_text(p, text, fontsize=7, color=c, rotate=page.rotation)
        if r.marks:
            res = novopan_sheets([m.span_mm for m in r.marks if m.span_mm is not None])
            groups = collections.Counter(m.span_mm for m in r.marks if m.span_mm is not None)
            floor = (r.floor or "").replace("階", "F")
            lines = [f"NOVOPAN {floor}: {res.value} sheets (auto, check!)"]
            lines += [f"  @{s} mm x {n}" for s, n in sorted(groups.items())]
            if any(m.span_mm is None or not m.span_standard for m in r.marks):
                lines.append("  ! some spans need manual check")
            rect = page.rect
            y = 0
            for line in lines:
                p = fitz.Point(rect.width * 0.03, rect.height * 0.05 + y) * page.derotation_matrix
                page.insert_text(p, line, fontsize=10, color=(0.85, 0, 0), rotate=page.rotation)
                y += 13
    doc.save(out_path, garbage=3, deflate=True)


# ------------------------------------------------------------------ dòng lệnh

def main(argv=None) -> int:
    import argparse
    import json

    from pathlib import Path

    from takeoff import novopan_sheets

    ap = argparse.ArgumentParser(description="Đọc 耐力壁・金物位置図 PDF → số tấm Novopan theo tầng.")
    ap.add_argument("pdf", help="File PDF 金物位置図")
    ap.add_argument("--out", help="File PDF đã khoanh/ghi chú (mặc định: <tên>_ノボパン拾い.pdf cạnh file gốc)")
    ap.add_argument("--json", help="Ghi danh sách khoảng cách theo tầng ra JSON (dùng làm mục 'novopan' cho file input)")
    args = ap.parse_args(argv)

    pages = read_pdf(args.pdf)
    floors = spans_by_floor(pages)
    for r in pages:
        print(f"Trang {r.page} ({r.floor or '?'}, 1/{r.scale}): {len(r.marks)} ký hiệu Novopan")
        for m in r.marks:
            if m.note:
                print(f"   ! {m.span_mm or '?'} — {m.note}")
    total = 0
    for floor, spans in floors.items():
        res = novopan_sheets(spans)
        total += res.value or 0
        print(f"ノボパン（{floor}）: {res.value} 枚 — {res.formula}")
    print(f"Tổng: {total} 枚")

    out = args.out or str(Path(args.pdf).with_name(Path(args.pdf).stem + "_ノボパン拾い.pdf"))
    annotate(args.pdf, out, pages)
    print(f"Đã ghi bản vẽ khoanh: {out}")
    if args.json:
        Path(args.json).write_text(
            json.dumps({k: [float(x) for x in v] for k, v in floors.items()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"Đã ghi: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
