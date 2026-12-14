"""1.1 + 1.5 — API hồ sơ, chạy trên thư mục dữ liệu tạm."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

from tests._fixtures import apartment_set, kodate_set, make_zip


class Api(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "data"
        self.client = TestClient(create_app(Settings(data_root=self.root, max_upload_mb=5)))

    def _upload(self, files: dict, name="yeu_cau.zip", cp932=False, **form):
        z = make_zip(self.tmp / name, files, cp932=cp932)
        with open(z, "rb") as f:
            return self.client.post("/api/cases", files={"file": (name, f, "application/zip")}, data=form)

    def test_health(self):
        self.assertEqual(self.client.get("/health").json()["status"], "ok")

    def test_create_kodate_case(self):
        r = self._upload(kodate_set(self.tmp / "src"), cp932=True, received_date="2026-12-14", due_date="2026-12-16")
        self.assertEqual(r.status_code, 201, r.text)
        c = r.json()
        self.assertEqual(c["project_name"], "KIS東久留米市浅間町8期1")
        self.assertEqual(c["project_name_source"], "filename")
        self.assertEqual(c["root"], "20261214/KIS東久留米市浅間町8期1")
        self.assertEqual(c["classification"]["house_type"], "kodate")
        self.assertEqual(c["classification"]["missing_required"], [])
        self.assertEqual(c["status"], "classified")
        self.assertEqual({d["type"] for d in c["drawings"]}, {"kanamono", "kiso", "kyuseki", "heimen"})
        kana = next(d for d in c["drawings"] if d["type"] == "kanamono")
        self.assertEqual([p["floor"] for p in kana["pages"]], ["1階", "2階"])
        self.assertEqual(c["extracted"]["areas"]["floor_1"]["value"], 56.31)
        self.assertEqual({s["code"] for s in c["extracted"]["sash_codes"]}, {"16520", "069023"})
        # thư mục theo ngày / công trình + case.json trên đĩa
        case_dir = self.root / "20261214" / "KIS東久留米市浅間町8期1"
        self.assertTrue((case_dir / "case.json").exists())
        self.assertTrue((case_dir / "input" / "yeu_cau.zip").exists())
        self.assertTrue((case_dir / "output").is_dir())
        self.assertEqual(json.loads((case_dir / "case.json").read_text(encoding="utf-8"))["id"], c["id"])

    def test_user_project_name_wins_and_same_name_gets_suffix(self):
        files = kodate_set(self.tmp / "src")
        a = self._upload(files, project_name="Tên theo email", received_date="2026-12-14").json()
        b = self._upload(files, project_name="Tên theo email", received_date="2026-12-14").json()
        self.assertEqual(a["project_name_source"], "user")
        self.assertEqual(a["root"], "20261214/Tên theo email")
        self.assertEqual(b["root"], "20261214/Tên theo email_2")

    def test_apartment_missing_and_stair(self):
        files = apartment_set(self.tmp / "src")
        files.pop(next(k for k in files if k.startswith("立面図")))
        c = self._upload(files).json()
        cl = c["classification"]
        self.assertEqual(cl["house_type"], "apartment")
        self.assertEqual([m["type"] for m in cl["missing_required"]], ["ritsumen"])
        self.assertEqual(cl["stair_type"], "steel")
        self.assertEqual(c["status"], "needs_check")

    def test_list_get_patch_reprocess(self):
        c = self._upload(kodate_set(self.tmp / "src")).json()
        lst = self.client.get("/api/cases").json()
        self.assertEqual([x["id"] for x in lst], [c["id"]])
        self.assertEqual(self.client.get(f"/api/cases/{c['id']}").json()["id"], c["id"])
        # ép thành căn hộ → danh sách bản vẽ thiếu tính lại theo căn hộ
        r = self.client.patch(f"/api/cases/{c['id']}", json={"house_type": "apartment", "due_date": "2026-12-20"}).json()
        self.assertEqual(r["classification"]["house_type"], "apartment")
        self.assertTrue(r["classification"]["house_type_overridden"])
        self.assertIn("ritsumen", [m["type"] for m in r["classification"]["missing_required"]])
        self.assertEqual(r["due_date"], "2026-12-20")
        # sửa tay loại thang được giữ sau reprocess
        self.client.patch(f"/api/cases/{c['id']}", json={"stair_type": "wood"})
        r = self.client.post(f"/api/cases/{c['id']}/reprocess").json()
        self.assertEqual(r["classification"]["stair_type"], "wood")
        self.assertEqual(r["classification"]["house_type"], "apartment")

    def test_drawings_file_and_page_png(self):
        c = self._upload(kodate_set(self.tmp / "src")).json()
        ds = self.client.get(f"/api/cases/{c['id']}/drawings", params={"type": "kanamono"}).json()
        self.assertEqual(len(ds), 1)
        did = ds[0]["id"]
        r = self.client.get(f"/api/cases/{c['id']}/drawings/{did}/file")
        self.assertEqual(r.headers["content-type"], "application/pdf")
        r = self.client.get(f"/api/cases/{c['id']}/drawings/{did}/pages/2", params={"dpi": 50})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"\x89PNG"))
        self.assertEqual(self.client.get(f"/api/cases/{c['id']}/drawings/{did}/pages/9").status_code, 404)
        self.assertEqual(self.client.get(f"/api/cases/{c['id']}/drawings/d99/pages/1").status_code, 404)

    def test_delete_soft_then_404(self):
        c = self._upload(kodate_set(self.tmp / "src")).json()
        r = self.client.delete(f"/api/cases/{c['id']}").json()
        self.assertTrue(r["deleted"])
        self.assertTrue(any((self.root / "_trash").iterdir()))
        self.assertEqual(self.client.get(f"/api/cases/{c['id']}").status_code, 404)
        self.assertEqual(self.client.get("/api/cases").json(), [])

    def test_bad_uploads(self):
        r = self.client.post("/api/cases", files={"file": ("a.txt", b"x", "text/plain")})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/cases", files={"file": ("a.zip", b"not a zip", "application/zip")})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/cases", files={"file": ("a.zip", b"0" * (6 * 1024 * 1024), "application/zip")})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(list((self.root / "_staging").iterdir()), [])   # không để rác


SAMPLE_ZIP = os.environ.get("KITAKEI_SAMPLE_ZIP")


@unittest.skipUnless(SAMPLE_ZIP and os.path.exists(SAMPLE_ZIP), "đặt KITAKEI_SAMPLE_ZIP = ZIP bộ GraceKIS-K 領家22-1")
class RealGraceKIS(unittest.TestCase):
    def test_real_set(self):
        tmp = Path(tempfile.mkdtemp())
        client = TestClient(create_app(Settings(data_root=tmp)))
        with open(SAMPLE_ZIP, "rb") as f:
            c = client.post("/api/cases", files={"file": ("grace.zip", f, "application/zip")}).json()
        self.assertEqual(c["project_name"], "GraceKIS-Kさいたま市浦和区領家22-1")
        self.assertEqual(c["classification"]["house_type"], "kodate")
        self.assertEqual(c["extracted"]["ub_floor"], "2階")
        a = {k: v["value"] for k, v in c["extracted"]["areas"].items()}
        self.assertEqual((a["floor_1"], a["garage"], a["interior_1f"]), (45.5, 11.69, 28.77))
        kana = next(d for d in c["drawings"] if d["type"] == "kanamono")
        self.assertEqual([p["floor"] for p in kana["pages"][:3]], ["1階", "2階", "3階"])


if __name__ == "__main__":
    unittest.main()
