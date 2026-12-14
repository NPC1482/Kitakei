"""Lưu/đọc hồ sơ trên đĩa.

Bố cục một hồ sơ (giống quy ước thư mục trong hướng dẫn: theo ngày nhận → theo công trình):

    <DATA_ROOT>/
      20261214/
        GraceKIS-Kさいたま市浦和区領家22-1/
          case.json          ← toàn bộ thông tin hồ sơ (models.Case)
          input/             ← file ZIP gốc, giữ nguyên
          drawings/          ← file đã giải nén
          output/            ← kết quả bóc tách (người 2/3 ghi vào đây)
          cache/pages/       ← ảnh PNG các trang (tạo khi xem)
      _staging/              ← giải nén tạm trước khi biết tên công trình
      _trash/                ← hồ sơ đã xoá (xoá mềm)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import unicodedata
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Iterator, Optional

from .models import Case, CaseSummary

CASE_FILE = "case.json"
RESERVED = {"_staging", "_trash"}
_WIN_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WIN_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


class CaseNotFound(KeyError):
    pass


def safe_folder_name(name: str, max_len: int = 80) -> str:
    """Tên thư mục hợp lệ trên Windows, giữ chữ Nhật/Việt."""
    text = unicodedata.normalize("NFC", name or "").strip()
    text = _WIN_FORBIDDEN.sub("_", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if not text:
        text = "khong_ten"
    if text.upper() in _WIN_RESERVED_NAMES:
        text = f"_{text}"
    return text[:max_len].rstrip(" .")


def new_case_id(received: date) -> str:
    return f"{received:%Y%m%d}-{uuid.uuid4().hex[:6]}"


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp_", suffix=path.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class CaseStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._index: dict[str, Path] = {}

    # ---------------------------------------------------------------- thư mục
    @property
    def staging(self) -> Path:
        p = self.root / "_staging"
        p.mkdir(exist_ok=True)
        return p

    @property
    def trash(self) -> Path:
        p = self.root / "_trash"
        p.mkdir(exist_ok=True)
        return p

    def allocate_dir(self, received: date, project_name: str) -> Path:
        """<root>/<YYYYMMDD>/<tên công trình>; trùng tên thì thêm _2, _3…"""
        day = self.root / f"{received:%Y%m%d}"
        day.mkdir(parents=True, exist_ok=True)
        base = safe_folder_name(project_name)
        candidate = day / base
        n = 2
        while candidate.exists():
            candidate = day / f"{base}_{n}"
            n += 1
        return candidate

    def case_dir(self, case_id: str) -> Path:
        with self._lock:
            path = self._index.get(case_id)
            if path is not None and (path / CASE_FILE).exists():
                return path
            self._reindex()
            if case_id not in self._index:
                raise CaseNotFound(case_id)
            return self._index[case_id]

    def _reindex(self) -> None:
        self._index.clear()
        for f in self.root.glob(f"*/*/{CASE_FILE}"):
            if f.parent.parent.name in RESERVED:
                continue
            try:
                cid = json.loads(f.read_text(encoding="utf-8")).get("id")
            except (OSError, json.JSONDecodeError):
                continue
            if cid:
                self._index[cid] = f.parent

    # ---------------------------------------------------------------- đọc / ghi
    def save(self, case: Case, case_dir: Optional[Path] = None) -> Case:
        with self._lock:
            target = case_dir or self.case_dir(case.id)
            case.updated_at = datetime.now().astimezone()
            atomic_write_text(target / CASE_FILE, case.model_dump_json(indent=2))
            self._index[case.id] = target
            return case

    def load(self, case_id: str) -> Case:
        path = self.case_dir(case_id) / CASE_FILE
        return Case.model_validate_json(path.read_text(encoding="utf-8"))

    def iter_cases(self) -> Iterator[Case]:
        with self._lock:
            self._reindex()
            paths = list(self._index.values())
        for p in paths:
            try:
                yield Case.model_validate_json((p / CASE_FILE).read_text(encoding="utf-8"))
            except Exception:  # hồ sơ hỏng không làm chết cả danh sách
                continue

    def summaries(self) -> list[CaseSummary]:
        out = []
        for c in self.iter_cases():
            cl = c.classification
            out.append(
                CaseSummary(
                    id=c.id,
                    project_name=c.project_name,
                    house_type=cl.house_type if cl else None,
                    received_date=c.received_date,
                    due_date=c.due_date,
                    status=c.status,
                    drawing_count=len(c.drawings),
                    missing_required=len(cl.missing_required) if cl else 0,
                    updated_at=c.updated_at,
                )
            )
        out.sort(key=lambda s: (s.received_date, s.updated_at), reverse=True)
        return out

    def delete(self, case_id: str, hard: bool = False) -> Path:
        """Mặc định chuyển vào _trash/ (khôi phục được). hard=True xoá hẳn."""
        with self._lock:
            src = self.case_dir(case_id)
            self._index.pop(case_id, None)
            if hard:
                shutil.rmtree(src)
                return src
            dest = self.trash / f"{datetime.now():%Y%m%d_%H%M%S}_{case_id}_{src.name}"
            shutil.move(str(src), str(dest))
            day = src.parent
            if day.exists() and not any(day.iterdir()):
                day.rmdir()
            return dest

    def resolve(self, case_id: str, relative: str) -> Path:
        """Đường dẫn tuyệt đối của file trong hồ sơ; chặn thoát ra ngoài thư mục hồ sơ."""
        base = self.case_dir(case_id).resolve()
        p = (base / relative).resolve()
        if base != p and base not in p.parents:
            raise PermissionError("Đường dẫn nằm ngoài hồ sơ.")
        return p
