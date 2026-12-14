# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: đóng gói Ukitake thành thư mục dist/Ukitake/ (Ukitake.exe + _internal/).
# Chạy qua build_app.bat (Windows) hoặc:  pyinstaller packaging/ukitake.spec --noconfirm
#
# Dạng "một thư mục" (onedir) thay vì một file .exe: mở nhanh hơn nhiều (PyMuPDF ~60 MB không phải giải nén
# mỗi lần chạy) và ít bị phần mềm diệt virus chặn nhầm.
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve().parent          # gốc dự án (SPECPATH = thư mục packaging/)
FRONTEND_DIST = ROOT / "frontend" / "dist"
TEMPLATE = ROOT / "backend" / "assets" / "template" / "ケイアイスター不動産 積算.xlsx"

if not (FRONTEND_DIST / "index.html").is_file():
    raise SystemExit("Chưa có frontend/dist — chạy `npm run build` trong frontend/ trước (build_app.bat tự làm nếu có Node).")
if not TEMPLATE.is_file():
    raise SystemExit(f"Thiếu mẫu Excel: {TEMPLATE}")

datas = [
    (str(FRONTEND_DIST), "frontend_dist"),
    (str(TEMPLATE), "assets/template"),
    (str(ROOT / "packaging" / "ukitake.png"), "assets"),
]
binaries = []
hiddenimports = (
    collect_submodules("app")                # backend (người 1 + người 2)
    + collect_submodules("takeoff")          # core (người 2)
    + collect_submodules("uvicorn")
    + ["python_multipart", "multipart", "openpyxl"]
)
for pkg in ("pymupdf", "tzdata"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "backend"), str(ROOT / "core")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    # thư viện không dùng mà PyMuPDF/hook có thể kéo theo nếu có sẵn trong môi trường build
    excludes=["pytest", "IPython", "matplotlib", "PIL", "PyQt5", "PySide6", "cv2", "scipy", "onnxruntime",
              "pandas", "numpy", "fontTools", "pymupdf.mupdf_test"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Ukitake",
    icon=str(ROOT / "packaging" / "ukitake.ico"),
    console=False,          # không hiện cửa sổ đen; log ghi vào Documents\Ukitake\logs\ukitake.log
    upx=False,              # UPX hay bị diệt virus báo nhầm
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Ukitake")
