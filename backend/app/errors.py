"""Lỗi nghiệp vụ có mã và HTTP status, để API (người 1) chuyển thẳng thành phản hồi."""
from __future__ import annotations


class AppError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status
