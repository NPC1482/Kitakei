import tempfile
import unittest
from pathlib import Path

import openpyxl

from app.errors import AppError
from app.services.excel_writer import fill_workbook, label_pack_size

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "template" / "ケイアイスター不動産 積算.xlsx"
HOUSE = {"mirafoam": 9, "underfloor_paramount": 11, "underfloor_mag": 11, "novopan_1f": 3, "novopan_2f": 0}
APT = {"novopan_1f": 4, "akw50": 23, "br75": 21, "la": 4, "plastic_posts": 12,
       "cap_total_mm": 37311, "cap_locations": 18, "sash_width_mm": 11940, "sash_count": 15}


class ExcelWriter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "公事.xlsx"

    def tearDown(self):
        self.tmp.cleanup()

    def sheet(self):
        return openpyxl.load_workbook(self.out).worksheets[0]

    def test_house(self):
        fill_workbook(TEMPLATE, self.out, "KIS清瀬市", "house", HOUSE, {"paramount": 6, "mag": 6})
        ws = self.sheet()
        self.assertEqual(ws["B2"].value, "KIS清瀬市")
        self.assertEqual([ws[c].value for c in ("C22", "C23", "C24", "C25", "C26", "C27")], [9, 11, 11, 3, 0, 0])
        self.assertIsNone(ws["C6"].value)                      # khối căn hộ để trống
        self.assertEqual(ws["C15"].value, "=C13+C14*400")      # công thức mẫu còn nguyên

    def test_apartment(self):
        fill_workbook(TEMPLATE, self.out, "アパート", "apartment", APT)
        ws = self.sheet()
        got = [ws[c].value for c in ("C6", "C7", "C9", "C10", "C11", "C12", "C13", "C14", "C16", "C17")]
        self.assertEqual(got, [4, 0, 23, 21, 4, 12, 37311, 18, 11940, 15])
        self.assertEqual(ws["C18"].value, "=C16+C17*400")
        self.assertIsNone(ws["C22"].value)                     # khối nhà riêng để trống

    def test_ph_row_for_house(self):
        fill_workbook(TEMPLATE, self.out, "x", "house", {**HOUSE, "novopan_ph": 2})
        ws = self.sheet()
        self.assertEqual((ws["B28"].value, ws["C28"].value, ws["D28"].value), ("ノボパン（PH階）", 2, "枚"))

    def test_never_overwrites(self):
        fill_workbook(TEMPLATE, self.out, "x", "house", HOUSE)
        with self.assertRaises(AppError) as cm:
            fill_workbook(TEMPLATE, self.out, "x", "house", HOUSE)
        self.assertEqual(cm.exception.code, "output_exists")

    def test_validation(self):
        bad = [
            ({**HOUSE, "mirafoam": None}, "excel_missing_value"),
            ({**HOUSE, "mirafoam": 9.5}, "excel_bad_value"),
            ({**HOUSE, "mirafoam": -1}, "excel_bad_value"),
            ({**HOUSE, "mirafoam": True}, "excel_bad_value"),
            ({**HOUSE, "br75": 1}, "excel_unknown_key"),
        ]
        for values, code in bad:
            with self.subTest(code=code, values=values), self.assertRaises(AppError) as cm:
                fill_workbook(TEMPLATE, self.out, "x", "house", values)
            self.assertEqual(cm.exception.code, code)
            self.assertFalse(self.out.exists())
        with self.assertRaises(AppError):
            fill_workbook(TEMPLATE, self.out, " ", "house", HOUSE)
        with self.assertRaises(AppError):
            fill_workbook(TEMPLATE, self.out, "x", "villa", HOUSE)

    def test_pack_label_mismatch_blocks(self):
        with self.assertRaises(AppError) as cm:
            fill_workbook(TEMPLATE, self.out, "x", "house", HOUSE, {"paramount": 3, "mag": 6})
        self.assertEqual(cm.exception.code, "template_layout")

    def test_wrong_template_layout(self):
        wb = openpyxl.load_workbook(TEMPLATE)
        wb.worksheets[0]["B22"] = "別の項目"
        bad = Path(self.tmp.name) / "bad.xlsx"
        wb.save(bad)
        with self.assertRaises(AppError) as cm:
            fill_workbook(bad, self.out, "x", "house", HOUSE)
        self.assertEqual(cm.exception.code, "template_layout")

    def test_label_pack_size(self):
        self.assertEqual(label_pack_size("床下断熱材（パラマウント硝子・入数６枚）"), 6)
        self.assertIsNone(label_pack_size("ミラフォーム"))


if __name__ == "__main__":
    unittest.main()
