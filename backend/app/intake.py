"""1.2 — Nhận ZIP: giải nén an toàn vào thư mục hồ sơ.

Xử lý các tình huống hay gặp với ZIP từ email Nhật:
- Tên file mã Shift-JIS (cp932) không có cờ UTF-8 → Python đọc ra chữ lỗi; đọc lại bằng cp932.
- ZIP lồng trong ZIP (tải từ link chia sẻ) → giải nén thêm một cấp.
- File rác của Mac/Windows (__MACOSX, .DS_Store, Thumbs.db) → bỏ.
- Đường dẫn độc hại (../, ổ đĩa tuyệt đối) → từ chối (zip-slip).
- ZIP có mật khẩu → báo lỗi rõ ràng.
- Giới hạn số file / tổng dung lượng sau giải nén (chống zip bomb).
"""
from __future__ import annotations

import io
import shutil
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .settings import Settings
from .storage import safe_folder_name

JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}
JUNK_DIRS = {"__macosx"}
KEEP_SUFFIXES = {".pdf", ".xlsx", ".xlsm", ".xls", ".csv", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".dwg", ".dxf", ".docx", ".txt"}


class IntakeError(ValueError):
    """Lỗi dữ liệu đầu vào — API trả 400 với thông báo này."""


@dataclass
class IntakeResult:
    files: list[Path] = field(default_factory=list)     # tương đối với dest
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    total_bytes: int = 0


def decode_name(info: zipfile.ZipInfo) -> str:
    name = info.filename
    if not (info.flag_bits & 0x800):          # không có cờ UTF-8
        try:
            raw = name.encode("cp437")
        except UnicodeEncodeError:
            return name
        for enc in ("cp932", "utf-8"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
    return name


def _safe_parts(name: str) -> list[str] | None:
    name = unicodedata.normalize("NFC", name.replace("\\", "/"))
    p = PurePosixPath(name)
    if p.is_absolute() or (p.parts and ":" in p.parts[0]):
        return None
    parts = [x for x in p.parts if x not in ("", ".")]
    if any(x == ".." for x in parts):
        return None
    return [safe_folder_name(x, max_len=150) for x in parts]


def _is_junk(parts: list[str]) -> bool:
    return any(p.lower() in JUNK_DIRS for p in parts[:-1]) or parts[-1].lower() in JUNK_NAMES or parts[-1].startswith("._")


def _extract(zf: zipfile.ZipFile, dest: Path, prefix: list[str], res: IntakeResult, settings: Settings, depth: int) -> None:
    for info in zf.infolist():
        if info.is_dir():
            continue
        name = decode_name(info)
        parts = _safe_parts(name)
        if parts is None:
            raise IntakeError(f"ZIP chứa đường dẫn không an toàn: {name}")
        if not parts or _is_junk(parts):
            continue
        if info.flag_bits & 0x1:
            raise IntakeError(f"ZIP có mật khẩu ({name}) — cần mật khẩu hoặc file không khoá.")
        suffix = Path(parts[-1]).suffix.lower()

        if suffix == ".zip" and depth < 1:
            data = zf.read(info)
            res.total_bytes += len(data)
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as inner:
                    _extract(inner, dest, prefix + parts[:-1] + [Path(parts[-1]).stem], res, settings, depth + 1)
            except zipfile.BadZipFile:
                res.warnings.append(f"ZIP lồng bị hỏng, bỏ qua: {name}")
            continue
        if suffix not in KEEP_SUFFIXES:
            res.skipped.append(name)
            continue

        res.total_bytes += info.file_size
        if res.total_bytes > settings.max_unzipped_bytes:
            raise IntakeError(f"Dung lượng sau giải nén vượt {settings.max_unzipped_mb} MB.")
        if len(res.files) >= settings.max_files:
            raise IntakeError(f"ZIP có quá {settings.max_files} file.")

        rel = Path(*prefix, *parts)
        target = dest / rel
        n = 2
        while target.exists():                      # trùng tên sau khi làm sạch
            target = target.with_name(f"{Path(parts[-1]).stem}_{n}{suffix}")
            n += 1
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out, length=1024 * 1024)
        res.files.append(target.relative_to(dest))


def extract_zip(zip_path: Path, dest: Path, settings: Settings) -> IntakeResult:
    res = IntakeResult()
    dest.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            bad = zf.testzip()
            if bad:
                raise IntakeError(f"ZIP bị hỏng ở file: {bad}")
            _extract(zf, dest, [], res, settings, 0)
    except zipfile.BadZipFile as exc:
        raise IntakeError("File tải lên không phải ZIP hợp lệ.") from exc
    if not res.files:
        raise IntakeError("ZIP không có file bản vẽ nào (PDF/Excel/ảnh).")
    if not any(f.suffix.lower() == ".pdf" for f in res.files):
        res.warnings.append("ZIP không có file PDF nào.")
    if res.skipped:
        res.warnings.append(f"Bỏ qua {len(res.skipped)} file không phải bản vẽ: {', '.join(res.skipped[:5])}")
    return res


def add_single_pdf(pdf_path: Path, original_name: str, dest: Path) -> IntakeResult:
    """Cho phép tải lên một PDF lẻ thay vì ZIP."""
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / safe_folder_name(original_name, max_len=150)
    shutil.copyfile(pdf_path, target)
    return IntakeResult(files=[target.relative_to(dest)], total_bytes=target.stat().st_size)
