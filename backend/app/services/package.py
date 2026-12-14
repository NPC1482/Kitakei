"""Đóng gói kết quả: ZIP (Excel + PDF đã ghi chú) và nháp email. Công cụ KHÔNG gửi email.

Quy tắc gửi trả (手順書 tr.66):
- To: chỉ người gửi yêu cầu.
- Cc: ông Wakabayashi, mọi địa chỉ @kitakei.co.jp, địa chỉ phía ALVN.
- Có địa chỉ ngoài KITAKEI/ALVN trong thư yêu cầu → KHÔNG trả lời.
Danh sách Cc cố định và tên miền cho phép do người dùng cấu hình (không ghi cứng địa chỉ cá nhân trong code).
"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Iterable, Optional

from ..errors import AppError

DEFAULT_DOMAINS = ("kitakei.co.jp", "altius-link.com", "altius-link.vn", "altius-link.com.vn")


def _domain(addr: str) -> str:
    return addr.rsplit("@", 1)[-1].strip().lower() if "@" in addr else ""


def _norm(addr: str) -> str:
    return addr.strip().lower()


@dataclass(frozen=True)
class EmailDraft:
    to: list[str]
    cc: list[str]
    subject: str
    body: str
    attachment: str                                 # tên file ZIP
    warnings: list[str] = field(default_factory=list)


def plan_recipients(requester: str, thread_addresses: Iterable[str] = (), cc_fixed: Iterable[str] = (),
                    allowed_domains: Iterable[str] = DEFAULT_DOMAINS) -> tuple[list[str], list[str]]:
    """(To, Cc). Từ chối nếu thư yêu cầu có địa chỉ ngoài các tên miền cho phép."""
    allowed = {d.lower() for d in allowed_domains}
    req = _norm(requester)
    if "@" not in req:
        raise AppError("bad_requester", f"Địa chỉ người gửi yêu cầu không hợp lệ: {requester!r}", 400)
    everyone = {_norm(a) for a in (req, *thread_addresses) if a.strip()}
    outside = sorted(a for a in everyone if _domain(a) not in allowed)
    if outside:
        raise AppError("external_recipient",
                       "Thư yêu cầu có địa chỉ ngoài KITAKEI/ALVN, không gửi trả lời: " + ", ".join(outside), 409)
    cc: list[str] = []
    for a in [*thread_addresses, *cc_fixed]:
        a = _norm(a)
        if a and a != req and a not in cc:
            cc.append(a)
    return [req], cc


def make_zip(files: Iterable[Path], zip_path: str | Path) -> Path:
    """Nén các file (chỉ tên file, không kèm đường dẫn). Không ghi đè ZIP đã có."""
    zip_path = Path(zip_path)
    files = [Path(f) for f in files]
    if not files:
        raise AppError("nothing_to_pack", "Không có file nào để nén (đã xuất Excel chưa?).", 409)
    if zip_path.exists():
        raise AppError("output_exists", f"File {zip_path.name} đã tồn tại — không ghi đè.", 409)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "x", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, arcname=f.name)
    return zip_path


def build_draft(project_name: str, zip_path: Path, requester: str, thread_addresses: Iterable[str] = (),
                cc_fixed: Iterable[str] = (), subject: Optional[str] = None,
                allowed_domains: Iterable[str] = DEFAULT_DOMAINS) -> EmailDraft:
    to, cc = plan_recipients(requester, thread_addresses, cc_fixed, allowed_domains)
    subj = subject or f"【積算結果】{project_name}"
    body = (f"お世話になっております。\n{project_name} の積算結果をお送りします。\n"
            "ご確認のほど、よろしくお願いいたします。\n")
    return EmailDraft(to, cc, subj, body, zip_path.name)


def write_eml(draft: EmailDraft, zip_path: Path, eml_path: str | Path) -> Path:
    """Nháp .eml (X-Unsent: 1) — Outlook mở ra như thư chưa gửi, kèm ZIP; người làm tự bấm gửi."""
    eml_path = Path(eml_path)
    if eml_path.exists():
        raise AppError("output_exists", f"File {eml_path.name} đã tồn tại — không ghi đè.", 409)
    msg = EmailMessage()
    msg["To"], msg["Subject"], msg["X-Unsent"] = ", ".join(draft.to), draft.subject, "1"
    if draft.cc:
        msg["Cc"] = ", ".join(draft.cc)
    msg.set_content(draft.body)
    msg.add_attachment(zip_path.read_bytes(), maintype="application", subtype="zip", filename=zip_path.name)
    eml_path.write_bytes(bytes(msg))
    return eml_path
