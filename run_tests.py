"""Chạy TOÀN BỘ test của dự án bằng một lệnh:   python run_tests.py   (thêm -v để xem từng test)

core/tests và backend/tests đều là package tên `tests`, nên mỗi bộ chạy trong một tiến trình riêng.
Dữ liệu thật (không có trong repo) bật thêm test khi đặt:
  KITAKEI_SAMPLE_ZIP  = ZIP bộ GraceKIS-K 領家22-1
  KITAKEI_SAMPLE_PDF  = PDF 金物位置図 của bộ đó
  KODATE_APP          = thư mục KodateTakeoff_source/app (đối chiếu quy tắc với chương trình cũ, máy Son)
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SUITES = [
    ("core (lõi tính toán — người 2)", ROOT / "core"),
    ("backend (hồ sơ — người 1, takeoff/Excel — người 2, API nối)", ROOT / "backend"),
]


def main() -> int:
    # Console Windows mặc định cp1252/cp932 → in tiếng Việt bị UnicodeEncodeError.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    verbose = "-v" in sys.argv[1:]
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "core"), str(ROOT / "backend"), env.get("PYTHONPATH", "")])
    env.setdefault("KITAKEI_DATA_ROOT", tempfile.mkdtemp(prefix="ukitake_test_"))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    total = fails = skips = 0
    ok = True
    for name, cwd in SUITES:
        cmd = [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."] + (["-v"] if verbose else [])
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = p.stderr + p.stdout
        ran = re.search(r"Ran (\d+) test", out)
        n = int(ran.group(1)) if ran else 0
        f = sum(int(x) for x in re.findall(r"(?:failures|errors)=(\d+)", out))
        s = sum(int(x) for x in re.findall(r"skipped=(\d+)", out))
        total, fails, skips = total + n, fails + f, skips + s
        status = "OK" if p.returncode == 0 else "LỖI"
        ok &= p.returncode == 0
        print(f"[{status}] {name}: {n} test, {f} lỗi, {s} bỏ qua")
        if verbose or p.returncode != 0:
            print(out)
    # frontend (vitest) — chỉ chạy khi máy có Node và đã `npm install` trong frontend/
    fe = ROOT / "frontend"
    npx = shutil.which("npx")
    if npx and (fe / "node_modules").is_dir():
        p = subprocess.run([npx, "vitest", "run"], cwd=fe, capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = p.stdout + p.stderr
        m = re.search(r"Tests\s+(?:(\d+) failed \| )?(\d+) passed", out)
        n = (int(m.group(1) or 0) + int(m.group(2))) if m else 0
        f = int(m.group(1) or 0) if m else (0 if p.returncode == 0 else 1)
        total, fails = total + n, fails + f
        ok &= p.returncode == 0
        print(f"[{'OK' if p.returncode == 0 else 'LỖI'}] frontend (vitest): {n} test, {f} lỗi")
        if verbose or p.returncode != 0:
            print(out)
    else:
        print("[--] frontend: bỏ qua (chưa có Node hoặc chưa chạy `npm install` trong frontend/)")
    print(f"\nTỔNG: {total} test, {fails} lỗi, {skips} bỏ qua → {'TẤT CẢ ĐẠT' if ok else 'CÓ LỖI'}")
    if skips:
        print("(bỏ qua = test cần dữ liệu/chương trình ngoài repo: KITAKEI_SAMPLE_ZIP, KITAKEI_SAMPLE_PDF, KODATE_APP)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
