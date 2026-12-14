"""Launcher của app Windows: tự kiểm tra (server + giao diện + mẫu Excel) chạy được từ mã nguồn."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "packaging" / "launcher.py"


@unittest.skipUnless((ROOT / "frontend" / "dist" / "index.html").is_file(), "chưa build frontend/dist")
class LauncherSelfTest(unittest.TestCase):
    def test_self_test_passes(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("KITAKEI_")}
        args = [sys.executable, str(LAUNCHER), "--self-test"]
        sample = os.environ.get("KITAKEI_SAMPLE_ZIP")
        if sample:
            args.append(sample)
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "kq.txt"
            r = subprocess.run(args + ["--report", str(report)], env=env, capture_output=True, timeout=300)
            text = report.read_text(encoding="utf-8") if report.exists() else r.stderr.decode("utf-8", "replace")
        self.assertEqual(r.returncode, 0, text)
        self.assertIn("TỰ KIỂM TRA: ĐẠT", text)


if __name__ == "__main__":
    unittest.main()
