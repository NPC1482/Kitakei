"""Nối hồ sơ (người 1) ↔ services/takeoff + excel_writer (người 2) qua API."""
import tempfile
import unittest
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

from tests._fixtures import apartment_set, kodate_set, make_zip


class TakeoffApi(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.client = TestClient(create_app(Settings(data_root=self.tmp / "data")))

    def _case(self, files):
        z = make_zip(self.tmp / "a.zip", files)
        with open(z, "rb") as f:
            return self.client.post("/api/cases", files={"file": ("a.zip", f, "application/zip")}).json()

    def test_house_full_flow_to_excel(self):
        c = self._case(kodate_set(self.tmp / "src"))
        cid = c["id"]
        st = self.client.post(f"/api/cases/{cid}/takeoff").json()
        self.assertEqual(st["building"], "house")
        self.assertEqual(st["floors"], ["1f", "2f"])                    # từ trang 金物位置図 1階/2階
        self.assertEqual(st["hints"]["underfloor"]["inputs"]["floor_area_m2"], 56.31)

        # chưa xác nhận → không xuất
        r = self.client.post(f"/api/cases/{cid}/takeoff/export")
        self.assertEqual((r.status_code, r.json()["code"]), (409, "not_confirmed"))

        put = lambda k, i: self.client.put(f"/api/cases/{cid}/takeoff/items/{k}", json=i).json()
        ok = lambda k, **b: self.client.post(f"/api/cases/{cid}/takeoff/items/{k}/confirm", json={"worker": "Quang", **b})
        self.assertEqual(put("novopan_1f", {"spans_mm": [1365, 1365]})["result"]["value"], 3)
        self.assertEqual(put("novopan_2f", {"spans_mm": []})["result"]["value"], 0)
        self.assertEqual(put("mirafoam", {"lengths_mm": [1820, 5005, 1820, 4095, 910, 910, 910]})["result"]["value"], 9)
        self.assertEqual(put("underfloor", {"floor_area_m2": 56.31, "excluded_m2": [1.65, 3.31], "layout_sheets": 62})["result"]["value"], 11)

        self.assertEqual(ok("novopan_1f").status_code, 200)
        self.assertEqual(ok("novopan_2f").json()["code"], "zero_needs_reason")
        self.assertEqual(ok("novopan_2f", zero_reason="2階 không có ▽").status_code, 200)
        self.assertEqual(ok("mirafoam").status_code, 200)
        self.assertEqual(ok("underfloor").json()["unconfirmed"], [])

        ex = self.client.post(f"/api/cases/{cid}/takeoff/export").json()
        dl = self.client.get(f"/api/cases/{cid}/{ex['file']}")
        self.assertEqual(dl.status_code, 200)
        out = self.tmp / "out.xlsx"
        out.write_bytes(dl.content)
        ws = openpyxl.load_workbook(out).worksheets[0]
        self.assertEqual([ws[a].value for a in ("B2", "C22", "C23", "C24", "C25", "C26", "C27")],
                         ["KIS東久留米市浅間町8期1", 9, 11, 11, 3, 0, 0])
        self.assertEqual(self.client.get(f"/api/cases/{cid}").json()["status"], "calculated")
        # xuất lần 2 không ghi đè
        ex2 = self.client.post(f"/api/cases/{cid}/takeoff/export").json()
        self.assertNotEqual(ex["file"], ex2["file"])

    def test_state_survives_reload_and_reopen(self):
        c = self._case(kodate_set(self.tmp / "src"))
        cid = c["id"]
        self.client.post(f"/api/cases/{cid}/takeoff", json={"floors": ["1f"]})
        self.client.put(f"/api/cases/{cid}/takeoff/items/novopan_1f", json={"spans_mm": [910]})
        self.client.post(f"/api/cases/{cid}/takeoff/items/novopan_1f/confirm", json={"worker": "Quang"})
        r = self.client.put(f"/api/cases/{cid}/takeoff/items/novopan_1f", json={"spans_mm": [1820]})
        self.assertEqual(r.json()["code"], "item_confirmed")
        self.client.post(f"/api/cases/{cid}/takeoff/items/novopan_1f/reopen")
        r = self.client.put(f"/api/cases/{cid}/takeoff/items/novopan_1f", json={"spans_mm": [1820]})
        self.assertEqual(r.json()["result"]["value"], 2)
        st = self.client.get(f"/api/cases/{cid}/takeoff").json()
        self.assertEqual(st["unconfirmed"], ["novopan_1f", "mirafoam", "underfloor"])

    def test_create_twice_needs_overwrite(self):
        cid = self._case(kodate_set(self.tmp / "src"))["id"]
        self.assertEqual(self.client.post(f"/api/cases/{cid}/takeoff").status_code, 201)
        self.assertEqual(self.client.post(f"/api/cases/{cid}/takeoff").json()["code"], "takeoff_exists")
        self.assertEqual(self.client.post(f"/api/cases/{cid}/takeoff", json={"overwrite": True}).status_code, 201)

    def test_apartment_building_and_hints(self):
        c = self._case(apartment_set(self.tmp / "src"))
        st = self.client.post(f"/api/cases/{c['id']}/takeoff").json()
        self.assertEqual(st["building"], "apartment")
        self.assertIn("akw50", st["required"])
        self.assertEqual(st["hints"]["la_sashes"]["sashes"], [{"code": "15013", "qty": 1}])
        self.assertEqual(st["hints"]["stair_type"], "steel")

    def test_unknown_item_and_missing_takeoff(self):
        cid = self._case(kodate_set(self.tmp / "src"))["id"]
        r = self.client.put(f"/api/cases/{cid}/takeoff/items/novopan_1f", json={"spans_mm": [910]})
        self.assertEqual((r.status_code, r.json()["code"]), (409, "takeoff_missing"))
        self.client.post(f"/api/cases/{cid}/takeoff")
        r = self.client.put(f"/api/cases/{cid}/takeoff/items/akw50", json={})
        self.assertEqual(r.json()["code"], "unknown_item")


if __name__ == "__main__":
    unittest.main()
