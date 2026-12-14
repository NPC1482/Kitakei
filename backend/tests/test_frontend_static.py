"""Backend phục vụ giao diện đã build (frontend/dist) ở "/" — không ảnh hưởng /api."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


class FrontendStatic(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.dist = tmp / "dist"
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "index.html").write_text("<!doctype html><div id=root></div>", encoding="utf-8")
        (self.dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
        self.c = TestClient(create_app(Settings(data_root=tmp / "data", frontend_dist=self.dist)))

    def test_index_and_spa_routes(self):
        for path in ("/", "/cases/20261214-abc"):
            r = self.c.get(path)
            self.assertEqual(r.status_code, 200)
            self.assertIn("id=root", r.text)

    def test_assets(self):
        r = self.c.get("/assets/app.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("javascript", r.headers["content-type"])

    def test_api_untouched(self):
        self.assertEqual(self.c.get("/api/cases").json(), [])
        self.assertEqual(self.c.get("/api/khong-co").status_code, 404)
        self.assertEqual(self.c.get("/health").json()["status"], "ok")

    def test_no_path_escape(self):
        r = self.c.get("/../../etc/passwd")
        self.assertNotIn("root:", r.text)

    def test_without_dist_no_ui(self):
        c = TestClient(create_app(Settings(data_root=Path(tempfile.mkdtemp()), frontend_dist=Path("/khong/co"))))
        self.assertEqual(c.get("/").status_code, 404)


if __name__ == "__main__":
    unittest.main()
