"""Ukitake.exe — chạy backend + giao diện trên máy người dùng bằng một cú nhấp đúp.

Khi mở:
  1. Nếu Ukitake đang chạy rồi → chỉ mở lại giao diện (không chạy 2 server).
  2. Chọn cổng trống (8765…8784), chạy server ở 127.0.0.1 (chỉ máy này truy cập được).
  3. Mở giao diện trên trình duyệt mặc định + cửa sổ nhỏ: Mở giao diện · Thư mục dữ liệu · Thoát.

Dữ liệu (hồ sơ, case.json, Excel xuất ra) nằm ở  Documents\\Ukitake\\data  — gỡ/cập nhật app không mất.
Đổi bằng biến môi trường KITAKEI_DATA_ROOT (vd ổ mạng \\\\192.168.166.80\\…).

Dòng lệnh:
  Ukitake.exe                     bình thường (cửa sổ + trình duyệt)
  Ukitake.exe --no-gui            chỉ server, dừng bằng Ctrl+C
  Ukitake.exe --self-test [zip] [--report kq.txt]   tự kiểm tra bản đóng gói rồi thoát (mã 0 = đạt)
  Ukitake.exe --port 9000 --no-browser
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_NAME = "Ukitake"
FROZEN = getattr(sys, "frozen", False)
TEMPLATE_NAME = "ケイアイスター不動産 積算.xlsx"


# ------------------------------------------------------------------ đường dẫn

def resource_root() -> Path:
    """Nơi chứa tài nguyên đi kèm: thư mục _internal của exe, hoặc gốc repo khi chạy từ mã nguồn."""
    if FROZEN:
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def user_home() -> Path:
    docs = Path(os.environ.get("USERPROFILE", Path.home())) / "Documents"
    return (docs if docs.is_dir() else Path.home()) / APP_NAME


def configure_env(data_root: Path | None = None) -> Path:
    """Đặt biến môi trường cho app.settings TRƯỚC khi import app (Settings đọc env)."""
    root = resource_root()
    if not FROZEN:
        sys.path[:0] = [str(root / "core"), str(root / "backend")]
        template = root / "backend" / "assets" / "template" / TEMPLATE_NAME
        frontend = root / "frontend" / "dist"
    else:
        template = root / "assets" / "template" / TEMPLATE_NAME
        frontend = root / "frontend_dist"
    data = Path(data_root or os.environ.get("KITAKEI_DATA_ROOT") or user_home() / "data")
    data.mkdir(parents=True, exist_ok=True)
    os.environ["KITAKEI_DATA_ROOT"] = str(data)
    os.environ.setdefault("KITAKEI_TEMPLATE", str(template))
    os.environ.setdefault("KITAKEI_FRONTEND_DIST", str(frontend))
    os.environ.setdefault("KITAKEI_CORS_ORIGINS", "http://127.0.0.1,http://localhost")
    return data


def setup_logging(log_dir: Path) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "ukitake.log"
    # exe không có console → sys.stdout/stderr là None; uvicorn và print sẽ lỗi nếu không chuyển hướng
    if sys.stdout is None or sys.stderr is None:
        stream = open(log_file, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or stream
        sys.stderr = sys.stderr or stream
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler(sys.stderr)],
        force=True,
    )
    return log_file


# ------------------------------------------------------------------ server

def free_port(preferred: int | None) -> int:
    candidates = [preferred] if preferred else list(range(8765, 8785))
    for port in candidates:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"Không có cổng trống trong {candidates[0]}–{candidates[-1]}.")


def health(port: int, timeout: float = 1.0) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
            return data if data.get("status") == "ok" else None
    except Exception:
        return None


class Server:
    def __init__(self, port: int):
        import uvicorn

        from app.main import create_app      # import SAU configure_env
        from app.settings import Settings

        self.port = port
        self.url = f"http://127.0.0.1:{port}"
        self.settings = Settings()
        config = uvicorn.Config(create_app(self.settings), host="127.0.0.1", port=port,
                                log_config=None, access_log=False, lifespan="off")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, name="uvicorn", daemon=True)

    def start(self, wait: float = 30) -> None:
        self._thread.start()
        deadline = time.time() + wait
        while time.time() < deadline:
            if health(self.port):
                logging.info("Server chạy ở %s (dữ liệu: %s)", self.url, self.settings.data_root)
                return
            if not self._thread.is_alive():
                break
            time.sleep(0.2)
        raise RuntimeError("Server không khởi động được — xem file log.")

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)


# ------------------------------------------------------------------ một phiên duy nhất

def lock_path(home: Path) -> Path:
    return home / "ukitake.lock"


def running_instance(home: Path) -> int | None:
    try:
        port = int(json.loads(lock_path(home).read_text(encoding="utf-8"))["port"])
    except Exception:
        return None
    return port if health(port) else None


def write_lock(home: Path, port: int) -> None:
    lock_path(home).write_text(json.dumps({"port": port, "pid": os.getpid()}), encoding="utf-8")


def remove_lock(home: Path) -> None:
    try:
        lock_path(home).unlink()
    except OSError:
        pass


def open_folder(path: Path) -> None:
    try:
        if sys.platform == "win32":
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception as exc:
        logging.warning("Không mở được thư mục %s: %s", path, exc)


# ------------------------------------------------------------------ cửa sổ

def run_window(server: Server, data: Path, log_file: Path) -> None:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(f"{APP_NAME} — KITAKEI 図面拾い出し")
    root.resizable(False, False)
    try:
        icon = resource_root() / ("assets" if FROZEN else "packaging") / "ukitake.png"
        if icon.is_file():
            root.iconphoto(True, tk.PhotoImage(file=str(icon)))
    except Exception:
        pass
    frm = ttk.Frame(root, padding=16)
    frm.grid()
    ttk.Label(frm, text=APP_NAME, font=("Segoe UI", 16, "bold")).grid(column=0, row=0, columnspan=3, sticky="w")
    ttk.Label(frm, text=f"Đang chạy tại {server.url}").grid(column=0, row=1, columnspan=3, sticky="w", pady=(4, 0))
    ttk.Label(frm, text=f"Dữ liệu: {data}", foreground="#666").grid(column=0, row=2, columnspan=3, sticky="w")
    ttk.Button(frm, text="Mở giao diện", command=lambda: webbrowser.open(server.url)).grid(column=0, row=3, pady=(12, 0), sticky="we")
    ttk.Button(frm, text="Thư mục dữ liệu", command=lambda: open_folder(data)).grid(column=1, row=3, pady=(12, 0), padx=6, sticky="we")
    ttk.Button(frm, text="Xem log", command=lambda: open_folder(log_file.parent)).grid(column=2, row=3, pady=(12, 0), sticky="we")
    ttk.Label(frm, text="Đóng cửa sổ này là tắt Ukitake.", foreground="#666").grid(column=0, row=4, columnspan=3, sticky="w", pady=(10, 0))
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()


# ------------------------------------------------------------------ tự kiểm tra (dùng sau khi build)

def self_test(sample_zip: Path | None, report: Path | None = None) -> int:
    data = configure_env(Path(tempfile.mkdtemp(prefix="ukitake_selftest_")))
    setup_logging(data.parent / "logs")
    server = Server(free_port(None))
    checks: list[tuple[str, bool, str]] = []

    def get(path: str):
        from urllib.parse import quote
        with urllib.request.urlopen(server.url + quote(path, safe="/?=&"), timeout=30) as r:
            return r.status, r.headers.get("content-type", ""), r.read()

    def call(method: str, path: str, body: dict | None = None):
        req = urllib.request.Request(server.url + path, method=method,
                                     data=json.dumps(body or {}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))

    try:
        server.start()
        st, ct, body = get("/")
        checks.append(("giao diện /", st == 200 and b"id=\"root\"" in body, ct))
        st, ct, body = get("/cases/xyz")
        checks.append(("đường dẫn giao diện /cases/…", st == 200 and b"id=\"root\"" in body, ""))
        st, ct, _ = get("/docs")
        checks.append(("tài liệu API /docs", st == 200, ""))
        checks.append(("mẫu Excel đi kèm", Path(os.environ["KITAKEI_TEMPLATE"]).is_file(), os.environ["KITAKEI_TEMPLATE"]))
        import pymupdf  # noqa: F401 — PyMuPDF có được gom vào bản build không
        checks.append(("PyMuPDF", True, pymupdf.__doc__.split("\n")[0] if pymupdf.__doc__ else ""))
        from zoneinfo import ZoneInfo
        ZoneInfo("Asia/Ho_Chi_Minh")
        checks.append(("múi giờ (tzdata)", True, ""))

        if sample_zip:
            import uuid

            boundary = uuid.uuid4().hex
            payload = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sample.zip\"\r\n"
                       f"Content-Type: application/zip\r\n\r\n").encode() + sample_zip.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
            req = urllib.request.Request(server.url + "/api/cases", data=payload, method="POST",
                                         headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
            with urllib.request.urlopen(req, timeout=300) as r:
                case = json.loads(r.read().decode("utf-8"))
            checks.append(("nhận ZIP + phân loại", bool(case.get("drawings")), f"{case['project_name']} · {len(case['drawings'])} bản vẽ"))
            t = call("POST", f"/api/cases/{case['id']}/takeoff")
            hints = [k for k in t["hints"] if k.startswith("novopan_")]
            checks.append(("tạo bóc tách + gợi ý Novopan (đọc PDF)", bool(hints), ", ".join(hints)))
            for key in t["required"]:
                if key in t["hints"] and "inputs" in t["hints"][key]:
                    call("POST", f"/api/cases/{case['id']}/takeoff/items/{key}/apply-hint")
            if "underfloor" in t["required"]:
                call("PUT", f"/api/cases/{case['id']}/takeoff/items/underfloor",
                     {"floor_area_m2": 45.5, "excluded_m2": [11.69, 5.04], "layout_sheets": 35})
            for key in t["required"]:
                call("POST", f"/api/cases/{case['id']}/takeoff/items/{key}/confirm",
                     {"worker": "self-test", "zero_reason": "self-test"})
            ex = call("POST", f"/api/cases/{case['id']}/takeoff/export")
            st, ct, body = get(f"/api/cases/{case['id']}/{ex['file']}")
            checks.append(("xuất Excel từ mẫu", st == 200 and body[:2] == b"PK", ex["file"]))
    except Exception as exc:
        checks.append(("lỗi", False, repr(exc)))
    finally:
        try:
            server.stop()
        except Exception:
            pass

    ok = all(c[1] for c in checks)
    lines = [f"[{'OK' if passed else 'LỖI'}] {name}  {info}" for name, passed, info in checks]
    lines.append("TỰ KIỂM TRA: " + ("ĐẠT" if ok else "KHÔNG ĐẠT"))
    text = "\n".join(lines)
    print(text)
    if report:   # bản .exe không có console → ghi ra file để build_app.bat đọc
        report.write_text(text + "\n", encoding="utf-8")
    return 0 if ok else 1


# ------------------------------------------------------------------ main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog=APP_NAME, description="Ukitake — công cụ bóc tách KITAKEI")
    ap.add_argument("--no-gui", action="store_true", help="chỉ chạy server (Ctrl+C để dừng)")
    ap.add_argument("--no-browser", action="store_true", help="không tự mở trình duyệt")
    ap.add_argument("--port", type=int, help="cổng cố định (mặc định: cổng trống 8765–8784)")
    ap.add_argument("--self-test", nargs="?", const="", metavar="ZIP", help="tự kiểm tra bản đóng gói rồi thoát")
    ap.add_argument("--report", help="ghi kết quả --self-test ra file")
    args = ap.parse_args(argv)

    if args.self_test is not None:
        return self_test(Path(args.self_test) if args.self_test else None, Path(args.report) if args.report else None)

    home = user_home()
    home.mkdir(parents=True, exist_ok=True)
    data = configure_env()
    log_file = setup_logging(home / "logs")

    port = running_instance(home)
    if port:
        logging.info("Ukitake đang chạy ở cổng %s — mở lại giao diện.", port)
        webbrowser.open(f"http://127.0.0.1:{port}")
        return 0

    try:
        server = Server(free_port(args.port))
        server.start()
    except Exception as exc:
        logging.exception("Không khởi động được")
        _fatal(f"Không khởi động được Ukitake:\n{exc}\n\nXem log: {log_file}")
        return 1
    write_lock(home, server.port)
    try:
        if not args.no_browser:
            webbrowser.open(server.url)
        gui = not args.no_gui
        if gui:
            try:
                run_window(server, data, log_file)
            except ImportError:
                gui = False      # Python không có tkinter → chạy kiểu console
        if not gui:
            import signal

            def _stop(*_):
                raise KeyboardInterrupt
            signal.signal(signal.SIGTERM, _stop)
            print(f"{APP_NAME} chạy ở {server.url} — dữ liệu: {data}. Nhấn Ctrl+C để dừng.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
    finally:
        server.stop()
        remove_lock(home)
    return 0


def _fatal(msg: str) -> None:
    try:
        import tkinter as tk
        from tkinter import messagebox

        r = tk.Tk()
        r.withdraw()
        messagebox.showerror(APP_NAME, msg)
        r.destroy()
    except Exception:
        print(msg, file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
