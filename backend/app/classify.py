"""1.3 — Phân loại hồ sơ: nhà riêng/căn hộ, loại từng bản vẽ, bản vẽ bắt buộc còn thiếu, loại cầu thang."""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from .models import Classification, Drawing, Evidence, HouseType, MissingDrawing, StairType
from .pdf_text import DrawingText, squeeze

# ------------------------------------------------------------------ loại bản vẽ
# Thứ tự quan trọng: từ khoá dài/đặc thù trước (基礎断面図 phải vào kiso, không vào danmen).
DRAWING_TYPES: list[tuple[str, str, tuple[str, ...]]] = [
    ("kanamono", "金物位置図", ("金物位置図", "耐力壁・金物", "耐力壁金物", "耐力壁")),
    ("kiso", "基礎伏図", ("基礎伏図", "基礎断面図", "基礎図")),
    ("kozo", "構造伏図", ("構造伏図", "土台伏図", "床伏図", "小屋伏図", "梁伏図", "母屋伏図", "軸組図")),
    ("kyuseki", "求積図", ("求積図", "面積表")),
    ("heimen", "平面図", ("平面詳細図", "平面図")),
    ("ritsumen", "立面図", ("立面図",)),
    ("kanabakari", "矩計図", ("矩計図",)),
    ("danmen", "断面図", ("断面図",)),
    ("haichi", "配置図", ("配置図",)),
    ("color", "カラースキム", ("カラースキム", "仕上表", "仕上げ表")),
    ("shiyosho", "仕様書", ("仕様書",)),
    ("shomei", "照明計画図", ("照明計画",)),
    ("denki", "電気図", ("電気設備図", "電気図", "電灯コンセント", "設備図")),
    ("tenkai", "展開図", ("展開図",)),
    ("isho", "意匠図", ("意匠図", "意匠")),   # bộ bản vẽ kiến trúc (thường gồm 平面図/立面図)
    ("yane", "屋根伏図", ("屋根伏図",)),
    ("other", "その他", ()),
]
TYPE_LABEL = {code: label for code, label, _ in DRAWING_TYPES}

_DATE_PREFIX = re.compile(r"^(\d{8})")
_REVISION = re.compile(r"(新規|変更|最終)")


def _nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "")


def type_from_text(text: str) -> Optional[str]:
    t = squeeze(text)
    for code, _, words in DRAWING_TYPES:
        if any(w in t for w in words):
            return code
    return None


def classify_drawing(name: str, dt: Optional[DrawingText]) -> tuple[str, str]:
    """Trả về (mã loại, nguồn). Ưu tiên tên file, sau đó tiêu đề trong khung tên trang 1."""
    code = type_from_text(name.rsplit(".", 1)[0])
    if code:
        return code, "filename"
    if dt:
        for p in dt.pages:
            if p.title:
                code = type_from_text(p.title)
                if code:
                    return code, "title"
    return "other", "unknown"


def file_meta(name: str) -> tuple[Optional[str], Optional[str]]:
    base = _nfkc(name)
    d = _DATE_PREFIX.match(base)
    r = _REVISION.search(base)
    return (d.group(1) if d else None), (r.group(1) if r else None)


def project_name_from_filename(name: str) -> Optional[str]:
    """'20251205新規立面図GraceKIS-Kさいたま市浦和区領家22-1.pdf' → 'GraceKIS-Kさいたま市浦和区領家22-1'."""
    base = _nfkc(name).rsplit(".", 1)[0]
    base = _DATE_PREFIX.sub("", base)
    base = re.sub(r"^[_\-\s【\[]*(新規|変更|最終)?(図)?[】\]_\-\s]*", "", base)
    for _, _, words in DRAWING_TYPES:
        for w in sorted(words, key=len, reverse=True):
            if w in base:
                before, after = base.split(w, 1)
                after = re.sub(r"^\d?[_\-\s・.]*", "", after)   # 仕様書②… → NFKC thành 仕様書2…
                for cand in (after, before):
                    cand = cand.strip(" _-・.")
                    if cand and re.search(r"[市区町村郡]|アパート|KIS", cand):
                        return cand
                return None
    return None


# ------------------------------------------------------------------ nhà riêng / căn hộ

def house_type(project_name: str, file_names: list[str]) -> tuple[HouseType, str]:
    """Hướng dẫn tr.15: tên công trình có 「アパート」 → nhà căn hộ."""
    if "アパート" in _nfkc(project_name):
        return HouseType.apartment, "Tên công trình có 「アパート」."
    hits = [n for n in file_names if "アパート" in _nfkc(n)]
    if hits:
        return HouseType.apartment, f"Tên file có 「アパート」: {hits[0]}"
    return HouseType.kodate, "Tên công trình không có 「アパート」 → nhà riêng."


# ------------------------------------------------------------------ bản vẽ cần cho từng hạng mục
# (hạng mục, loại bản vẽ, bắt buộc?, loại có thể thay thế). Theo hướng dẫn tr.13–15, 19–63.
# ⚠ Xác nhận lại với mentor danh sách "bắt buộc" trên trang 13 (bản dịch chưa ghi rõ từng loại).
REQUIREMENTS = {
    HouseType.kodate: [
        ("Novopan", "kanamono", True, None),
        ("Mirafoam", "kiso", True, None),
        ("Mirafoam / cách nhiệt sàn (vị trí UB, phần trừ)", "heimen", True, ("isho", "shomei")),
        ("Cách nhiệt sàn (diện tích sàn tầng 1)", "kyuseki", True, ("heimen", "isho")),
    ],
    HouseType.apartment: [
        ("Novopan", "kanamono", True, None),
        ("AKW-50 / BR-75 / LA / trụ nhựa", "heimen", True, ("isho",)),
        ("Nắp đỉnh tường, khung cửa (đối chiếu)", "ritsumen", True, ("isho",)),
        ("Loại cầu thang (BR-75)", "shiyosho", False, ("heimen", "isho")),
    ],
}


def missing_drawings(ht: HouseType, drawings: list[Drawing]) -> tuple[list[MissingDrawing], list[MissingDrawing]]:
    have = {d.type for d in drawings}
    grouped: dict[tuple[str, bool], dict] = {}
    for item, dtype, required, substitute in REQUIREMENTS[ht]:
        g = grouped.setdefault((dtype, required), {"needed_for": [], "substitute": substitute})
        g["needed_for"].append(item)
    req, opt = [], []
    for (dtype, required), g in grouped.items():
        if dtype in have:
            continue
        sub = next((x for x in (g["substitute"] or ()) if x in have), None)
        label = TYPE_LABEL[dtype]
        if sub:
            msg = f"Thiếu {label}; có thể dùng {TYPE_LABEL[sub]} thay — kiểm tra đủ thông tin không."
        elif required:
            msg = f"Thiếu {label} (bắt buộc) — liên hệ người phụ trách KITAKEI."
        else:
            msg = f"Thiếu {label} — nên xin thêm."
        m = MissingDrawing(type=dtype, type_label=label, needed_for=g["needed_for"], substitute=sub and TYPE_LABEL[sub], message=msg)
        (req if required and not sub else opt).append(m)
    return req, opt


# ------------------------------------------------------------------ loại cầu thang (căn hộ)

def stair_type(texts: list[tuple[str, DrawingText]]) -> tuple[StairType, list[Evidence]]:
    """Hướng dẫn tr.46–48:
    - 「鉄骨階段」 → thang thép.
    - 「木階段」 → thang gỗ.
    - Chỉ có 「長尺シート」: có thể là thang gỗ, nhưng nếu ghi chú chỉ phần hành lang trong buồng thang
      thì vẫn là thang thép → để unknown cho người làm xác nhận.
    """
    ev: dict[str, list[Evidence]] = {"鉄骨階段": [], "木階段": [], "長尺シート": []}
    for drawing_id, dt in texts:
        for p in dt.pages:
            t = squeeze(p.text)
            for w in ev:
                if w in t:
                    ev[w].append(Evidence(drawing_id=drawing_id, page=p.page, text=w))
    if ev["鉄骨階段"] and not ev["木階段"]:
        return StairType.steel, ev["鉄骨階段"]
    if ev["木階段"] and not ev["鉄骨階段"]:
        return StairType.wood, ev["木階段"]
    return StairType.unknown, ev["鉄骨階段"] + ev["木階段"] + ev["長尺シート"]


def classify_case(project_name: str, drawings: list[Drawing], texts: dict[str, DrawingText],
                  forced_house_type: Optional[HouseType] = None) -> Classification:
    if forced_house_type:
        ht, reason, overridden = forced_house_type, "Người dùng chọn.", True
    else:
        ht, reason = house_type(project_name, [d.name for d in drawings])
        overridden = False
    counts: dict[str, int] = {}
    for d in drawings:
        counts[d.type] = counts.get(d.type, 0) + 1
    req, opt = missing_drawings(ht, drawings)
    cl = Classification(house_type=ht, house_type_reason=reason, house_type_overridden=overridden,
                        drawing_counts=counts, missing_required=req, missing_optional=opt)
    if ht == HouseType.apartment:
        src = [(d.id, texts[d.id]) for d in drawings if d.id in texts and d.type in ("heimen", "shiyosho", "kanabakari", "danmen", "color")]
        cl.stair_type, cl.stair_evidence = stair_type(src)
    return cl
