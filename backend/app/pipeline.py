"""Ghép 1.2 → 1.4 → 1.3: ZIP → hồ sơ đã phân loại (case.json).

Đây là đầu ra của người 1. Người 2 đọc case.json (models.Case) để biết:
loại nhà, bản vẽ nào ở trang nào (tầng, tỷ lệ), diện tích, mã khung cửa, tầng UB, loại thang.
"""
from __future__ import annotations

import shutil
import uuid
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from . import classify as C
from . import pdf_text as T
from .intake import add_single_pdf, extract_zip
from .models import Case, CaseStatus, Drawing, Evidence, Extracted, HouseType, PageInfo, StairType
from .settings import Settings
from .storage import CaseStore, new_case_id

AREA_PRIORITY = ("kyuseki", "heimen", "isho", "haichi")   # 求積図 thắng khi các bản vẽ ghi khác nhau


def today(settings: Settings) -> date:
    try:
        return datetime.now(ZoneInfo(settings.timezone)).date()
    except Exception:   # Windows thiếu gói tzdata → dùng giờ máy, không làm hỏng việc nhận hồ sơ
        return datetime.now().date()


def _scan_drawings(case_dir: Path, files: list[Path]) -> tuple[list[Drawing], list[str], dict[str, T.DrawingText], list[str]]:
    drawings, others, texts, warnings = [], [], {}, []
    pdfs = sorted((f for f in files if f.suffix.lower() == ".pdf"), key=lambda p: str(p))
    for i, rel in enumerate(pdfs, 1):
        did = f"d{i:02d}"
        path = case_dir / "drawings" / rel
        try:
            dt = T.read_pdf(path)
        except Exception as exc:  # PDF hỏng/khoá
            warnings.append(f"Không đọc được {rel.name}: {exc}")
            dt = None
        dtype, source = C.classify_drawing(rel.name, dt)
        fdate, rev = C.file_meta(rel.name)
        pages = []
        if dt:
            texts[did] = dt
            # file 金物位置図 có trang ghi chú không có tầng → giữ nguyên None
            pages = [PageInfo(page=p.page, title=p.title, scale=p.scale, floor=p.floor,
                              rotation=p.rotation, has_text=p.has_text) for p in dt.pages]
        drawings.append(Drawing(
            id=did, file=str(Path("drawings") / rel).replace("\\", "/"), name=rel.name,
            type=dtype, type_label=C.TYPE_LABEL[dtype], type_source=source,
            revision=rev, file_date=fdate, pages=pages, size_bytes=path.stat().st_size,
        ))
    others = [str(Path("drawings") / f).replace("\\", "/") for f in files if f.suffix.lower() != ".pdf"]
    return drawings, others, texts, warnings


def _project_name(user_name: Optional[str], drawings: list[Drawing], texts: dict, zip_name: str) -> tuple[str, str, list[dict]]:
    candidates: list[dict] = []
    for d in drawings:
        n = C.project_name_from_filename(d.name)
        if n:
            candidates.append({"name": n, "source": "filename", "drawing_id": d.id})
    for did, dt in texts.items():
        candidates.extend(T.project_names_from_text(dt, did))
    if user_name and user_name.strip():
        return user_name.strip(), "user", candidates
    for source in ("filename", "title"):
        names = Counter(c["name"] for c in candidates if c["source"] == source)
        if names:
            return names.most_common(1)[0][0], source, candidates
    stem = Path(zip_name).stem.strip() or "khong_ten"
    return stem, "zip", candidates


def _extract(drawings: list[Drawing], texts: dict[str, T.DrawingText], candidates: list[dict]) -> tuple[Extracted, list[str]]:
    ex = Extracted(project_name_candidates=candidates)
    warnings: list[str] = []
    by_type = {d.id: d.type for d in drawings}

    # diện tích: theo thứ tự ưu tiên loại bản vẽ; ghi nhận nếu các bản vẽ lệch nhau
    ordered = sorted(texts, key=lambda did: (AREA_PRIORITY.index(by_type[did]) if by_type[did] in AREA_PRIORITY else 99, did))
    for did in ordered:
        for key, val in T.extract_areas(texts[did], did).items():
            if key not in ex.areas:
                ex.areas[key] = val
            elif abs(ex.areas[key].value - val.value) > 0.005:
                warnings.append(
                    f"Diện tích '{key}' lệch giữa các bản vẽ: {ex.areas[key].value} ({ex.areas[key].evidence.drawing_id}) "
                    f"và {val.value} ({did}) — đang dùng {ex.areas[key].value}."
                )
    for did, dt in texts.items():
        if by_type[did] in ("heimen", "ritsumen", "isho"):
            ex.sash_codes.extend(T.extract_sash_codes(dt, did))
        if by_type[did] == "shiyosho":
            info = T.extract_spec_info(dt)
            ex.ub_floor = ex.ub_floor or info.get("ub_floor")
            ex.insulation_maker = ex.insulation_maker or info.get("insulation_maker")
        for p in dt.pages:
            if not p.has_text and p.has_images:
                ex.scanned_pages.append(Evidence(drawing_id=did, page=p.page, text="trang scan — không đọc được chữ"))
    return ex, warnings


def build_case(store: CaseStore, settings: Settings, upload_path: Path, upload_name: str, *,
               project_name: Optional[str] = None, received_date: Optional[date] = None,
               due_date: Optional[date] = None, house_type: Optional[HouseType] = None) -> Case:
    received = received_date or today(settings)
    staging = store.staging / uuid.uuid4().hex
    try:
        (staging / "input").mkdir(parents=True)
        is_pdf = upload_name.lower().endswith(".pdf")
        if is_pdf:
            res = add_single_pdf(upload_path, upload_name, staging / "drawings")
        else:
            res = extract_zip(upload_path, staging / "drawings", settings)
        saved_input = staging / "input" / Path(upload_name).name
        shutil.copyfile(upload_path, saved_input)

        drawings, others, texts, warnings = _scan_drawings(staging, res.files)
        name, name_source, candidates = _project_name(project_name, drawings, texts, upload_name)

        final_dir = store.allocate_dir(received, name)
        shutil.move(str(staging), str(final_dir))
        for sub in ("output", "cache/pages"):
            (final_dir / sub).mkdir(parents=True, exist_ok=True)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    now = datetime.now().astimezone()
    case = Case(
        id=new_case_id(received), project_name=name, project_name_source=name_source,
        received_date=received, due_date=due_date, created_at=now, updated_at=now,
        source_zip=f"input/{Path(upload_name).name}",
        root=str(final_dir.relative_to(store.root)).replace("\\", "/"),
        drawings=drawings, other_files=others, intake_warnings=res.warnings + warnings,
        extracted=Extracted(project_name_candidates=candidates),
    )
    _classify_and_extract(case, texts, house_type)
    return store.save(case, final_dir)


def _classify_and_extract(case: Case, texts: dict[str, T.DrawingText], house_type: Optional[HouseType]) -> None:
    cl = C.classify_case(case.project_name, case.drawings, texts, forced_house_type=house_type)
    ex, warn = _extract(case.drawings, texts, case.extracted.project_name_candidates or [])
    # tên trong bản vẽ khác tên đang dùng → nhắc (vd 22-1 vs 22期1)
    title_names = {c["name"] for c in ex.project_name_candidates if c["source"] == "title"}
    if title_names and case.project_name not in title_names:
        warn.append(f"Tên công trình trên khung tên bản vẽ: {', '.join(sorted(title_names))} — đối chiếu với email yêu cầu.")
    if ex.scanned_pages:
        warn.append(f"{len(ex.scanned_pages)} trang là bản scan (không có chữ) — phải đọc bằng mắt.")
    others = [d for d in case.drawings if d.type == "other"]
    if others:
        warn.append("Chưa nhận ra loại bản vẽ: " + ", ".join(d.name for d in others))
    if case.classification and case.classification.stair_type_overridden:
        cl.stair_type = case.classification.stair_type
        cl.stair_type_overridden = True
    case.classification = cl
    case.extracted = ex
    case.warnings = list(dict.fromkeys(warn))
    needs = bool(cl.missing_required) or (cl.house_type == HouseType.apartment and cl.stair_type == StairType.unknown)
    if case.status in (CaseStatus.received, CaseStatus.classified, CaseStatus.needs_check):
        case.status = CaseStatus.needs_check if needs else CaseStatus.classified


def reprocess(store: CaseStore, case: Case) -> Case:
    """Chạy lại phân loại + đọc chữ (sau khi sửa tay tên/loại nhà hoặc thêm bản vẽ)."""
    texts = {}
    for d in case.drawings:
        try:
            texts[d.id] = T.read_pdf(store.resolve(case.id, d.file))
        except Exception:
            continue
    forced = case.classification.house_type if (case.classification and case.classification.house_type_overridden) else None
    _classify_and_extract(case, texts, forced)
    return store.save(case)
