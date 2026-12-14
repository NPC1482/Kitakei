"""API tính/xuất trên hồ sơ mẫu 0105 (nhà riêng 2 tầng). Bỏ qua nếu thiếu fastapi/httpx hoặc thiếu dữ liệu mẫu.
Số đo ở đây là số minh họa để chạy cả luồng, KHÔNG phải kết quả đúng của hồ sơ."""
import glob
import tempfile
import unittest
from pathlib import Path

try:
    import openpyxl
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.settings import Settings
    HAVE_API = True
except ImportError:
    HAVE_API = False

REPO = Path(__file__).resolve().parents[2]
ZIPS = glob.glob(str(REPO / "0105" / "**" / "*.zip"), recursive=True)


@unittest.skipUnless(HAVE_API and ZIPS, "thiếu fastapi/httpx/openpyxl hoặc dữ liệu mẫu 0105")
class ApiFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = TestClient(create_app(Settings(data_root=Path(self.tmp.name))))
        with open(ZIPS[0], "rb") as f:
            r = self.c.post("/api/cases", files={"file": (Path(ZIPS[0]).name, f, "application/zip")})
        self.assertEqual(r.status_code, 201, r.text)
        self.cid = r.json()["id"]
        self.base = f"/api/cases/{self.cid}/takeoff"

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, key, inputs):
        r = self.c.put(f"{self.base}/items/{key}", json={"inputs": inputs})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["result"]

    def confirm(self, key, reason=None):
        return self.c.post(f"{self.base}/items/{key}/confirm", json={"worker": "Test", "zero_reason": reason})

    def test_initial_state(self):
        j = self.c.get(self.base).json()
        self.assertEqual(j["building"], "house")
        self.assertEqual(j["floors"], ["1f", "2f"])
        self.assertEqual(j["required"], ["novopan_1f", "novopan_2f", "mirafoam", "underfloor"])
        self.assertIn("areas", j["suggestions"])

    def test_export_blocked_until_confirmed(self):
        r = self.c.post(f"{self.base}/export")
        self.assertEqual((r.status_code, r.json()["code"]), (409, "not_confirmed"))

    def test_bad_input_and_blocked_confirm(self):
        self.assertTrue(self.put("novopan_1f", {"spans_mm": [0]})["issues"])
        r = self.confirm("novopan_1f")
        self.assertEqual((r.status_code, r.json()["code"]), (409, "item_blocked"))

    def test_unknown_item_is_404(self):
        r = self.c.put(f"{self.base}/items/br75", json={"inputs": {}})
        self.assertEqual(r.status_code, 404)

    def test_full_flow_to_excel(self):
        self.assertEqual(self.put("novopan_1f", {"spans_mm": [1365, 1365, 910]})["value"], 4)
        self.put("novopan_2f", {"spans_mm": [910, 682.5]})
        self.put("mirafoam", {"lengths_mm": []})                        # UB ở 2階 → 0
        self.put("underfloor", {"floor_area_m2": 45.64, "excluded_m2": [1.65], "layout_sheets": 55})
        self.assertEqual(self.confirm("mirafoam").json()["code"], "zero_needs_reason")
        for key in ("novopan_1f", "novopan_2f", "underfloor"):
            self.assertEqual(self.confirm(key).status_code, 200)
        self.assertEqual(self.confirm("mirafoam", "UB ở 2階 → 0枚").status_code, 200)

        locked = self.c.put(f"{self.base}/items/mirafoam", json={"inputs": {"lengths_mm": [1820]}})
        self.assertEqual(locked.status_code, 409)

        r = self.c.post(f"{self.base}/export")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["values"]["underfloor_paramount"], 10)
        xlsx = Path(self.tmp.name).glob("*/*/output/*.xlsx")
        ws = openpyxl.load_workbook(next(xlsx)).worksheets[0]
        self.assertEqual(ws["B2"].value, "GraceKIS-K清瀬市野塩13-1")
        self.assertEqual([ws[c].value for c in ("C22", "C23", "C24", "C25", "C26", "C27")], [0, 10, 10, 4, 2, 0])

        again = self.c.post(f"{self.base}/export")                       # không ghi đè
        self.assertEqual(again.status_code, 409)
        self.assertEqual(self.c.get(f"/api/cases/{self.cid}").json()["status"], "calculated")

    def test_annotate_and_package(self):
        self.assertEqual(self.c.post(f"{self.base}/annotate", json={"key": "novopan_1f", "drawing_id": "d01"}).json()["code"], "no_formula")
        self.put("novopan_1f", {"spans_mm": [1365, 1365, 910]})
        did = self.c.get(f"/api/cases/{self.cid}/drawings").json()[0]["id"]
        r = self.c.post(f"{self.base}/annotate", json={"key": "novopan_1f", "drawing_id": did, "page": 1,
                                                       "marks": [{"kind": "circle", "x": 200, "y": 200, "w": 12}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue((Path(self.tmp.name).glob("*/*/" + r.json()["file"])).__next__().exists())
        pk = {"requester": "a@kitakei.co.jp", "thread_addresses": ["b@kitakei.co.jp"]}
        self.assertEqual(self.c.post(f"{self.base}/package", json=pk).json()["code"], "not_exported")
        for k, v in (("novopan_2f", {"spans_mm": [910]}), ("mirafoam", {"lengths_mm": [1820]}),
                     ("underfloor", {"floor_area_m2": 45.64, "excluded_m2": [], "layout_sheets": 56})):
            self.put(k, v)
        for k in ("novopan_1f", "novopan_2f", "mirafoam", "underfloor"):
            self.confirm(k)
        self.assertEqual(self.c.post(f"{self.base}/export").status_code, 200)
        bad = self.c.post(f"{self.base}/package", json={**pk, "thread_addresses": ["x@gmail.com"]})
        self.assertEqual((bad.status_code, bad.json()["code"]), (409, "external_recipient"))
        self.assertFalse(list(Path(self.tmp.name).glob("*/*/package/*")))     # chặn trước khi tạo file
        ok = self.c.post(f"{self.base}/package", json=pk)
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertFalse(ok.json()["sent"])
        names = {p.suffix for p in Path(self.tmp.name).glob("*/*/package/*")}
        self.assertEqual(names, {".zip", ".eml"})

    def test_state_survives_reload(self):
        self.put("novopan_1f", {"spans_mm": [910]})
        self.confirm("novopan_1f")
        j = self.c.get(self.base).json()
        self.assertTrue(j["items"]["novopan_1f"]["confirmed"])

    def test_set_floors_keeps_inputs(self):
        self.put("novopan_1f", {"spans_mm": [910]})
        j = self.c.put(f"{self.base}/floors", json={"floors": ["1f", "2f", "3f"]}).json()
        self.assertIn("novopan_3f", j["required"])
        self.assertEqual(j["items"]["novopan_1f"]["inputs"], {"spans_mm": [910]})


if __name__ == "__main__":
    unittest.main()
