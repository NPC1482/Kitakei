"""1.2 intake, 1.3 classify, 1.4 pdf_text."""
import tempfile
import unittest
from pathlib import Path

from app.classify import classify_drawing, house_type, missing_drawings, project_name_from_filename, stair_type
from app.intake import IntakeError, extract_zip
from app.models import Drawing, HouseType, StairType
from app.pdf_text import extract_areas, extract_sash_codes, extract_spec_info, norm, read_pdf, squeeze
from app.settings import Settings
from app.storage import safe_folder_name

from tests._fixtures import make_pdf, make_zip, zip_bytes


def _settings(root: Path, **kw) -> Settings:
    return Settings(data_root=root, **kw)


class Intake(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_cp932_names_decoded(self):
        z = make_zip(self.tmp / "a.zip", {"領家22-1/20251205新規立面図領家22-1.pdf": b"%PDF-1.4"}, cp932=True)
        res = extract_zip(z, self.tmp / "out", _settings(self.tmp))
        self.assertEqual([str(p).replace("\\", "/") for p in res.files], ["領家22-1/20251205新規立面図領家22-1.pdf"])

    def test_junk_skipped_and_other_types_reported(self):
        z = make_zip(self.tmp / "a.zip", {"x.pdf": b"%PDF", "__MACOSX/._x.pdf": b"j", "Thumbs.db": b"j", "a.exe": b"MZ"})
        res = extract_zip(z, self.tmp / "out", _settings(self.tmp))
        self.assertEqual([p.name for p in res.files], ["x.pdf"])
        self.assertEqual(res.skipped, ["a.exe"])

    def test_zip_slip_rejected(self):
        z = make_zip(self.tmp / "a.zip", {"../evil.pdf": b"%PDF"})
        with self.assertRaises(IntakeError):
            extract_zip(z, self.tmp / "out", _settings(self.tmp))

    def test_nested_zip_one_level(self):
        inner = zip_bytes({"b.pdf": b"%PDF"})
        z = make_zip(self.tmp / "a.zip", {"inner.zip": inner, "a.pdf": b"%PDF"})
        res = extract_zip(z, self.tmp / "out", _settings(self.tmp))
        self.assertEqual(sorted(str(p).replace("\\", "/") for p in res.files), ["a.pdf", "inner/b.pdf"])

    def test_limits(self):
        z = make_zip(self.tmp / "a.zip", {f"{i}.pdf": b"%PDF" for i in range(5)})
        with self.assertRaises(IntakeError):
            extract_zip(z, self.tmp / "out", _settings(self.tmp, max_files=3))

    def test_not_a_zip(self):
        bad = self.tmp / "a.zip"
        bad.write_bytes(b"not zip")
        with self.assertRaises(IntakeError):
            extract_zip(bad, self.tmp / "out", _settings(self.tmp))

    def test_safe_folder_name(self):
        self.assertEqual(safe_folder_name('A:B/C*D?"E<F>|. '), "A_B_C_D__E_F__")
        self.assertEqual(safe_folder_name("CON"), "_CON")
        self.assertEqual(safe_folder_name("GraceKIS-Kさいたま市浦和区領家22-1"), "GraceKIS-Kさいたま市浦和区領家22-1")


class Classify(unittest.TestCase):
    def test_drawing_types_from_filename(self):
        cases = {
            "20251205新規金物位置図X.pdf": "kanamono", "20251205新規基礎伏図X.pdf": "kiso",
            "20251205新規構造伏図X.pdf": "kozo", "20251205新規求積図X.pdf": "kyuseki",
            "1階平面詳細図.pdf": "heimen", "20251205新規立面図X.pdf": "ritsumen",
            "20251205新規断面図X.pdf": "danmen", "20251205新規矩計図X.pdf": "kanabakari",
            "20251205新規仕様書②X.pdf": "shiyosho", "20251205新規照明計画図X.pdf": "shomei",
            "_最終図_一宮市新生1期A_01.意匠.pdf": "isho", "拾い出し参考.pdf": "other",
        }
        for name, code in cases.items():
            self.assertEqual(classify_drawing(name, None)[0], code, name)

    def test_project_name_from_filename(self):
        f = project_name_from_filename
        self.assertEqual(f("20251205新規立面図GraceKIS-Kさいたま市浦和区領家22-1.pdf"), "GraceKIS-Kさいたま市浦和区領家22-1")
        self.assertEqual(f("20251205新規仕様書②GraceKIS-Kさいたま市浦和区領家22-1.pdf"), "GraceKIS-Kさいたま市浦和区領家22-1")
        self.assertEqual(f("_最終図_一宮市新生1期A_01.意匠.pdf"), "一宮市新生1期A_01")
        self.assertIsNone(f("拾い出し参考.pdf"))

    def test_house_type(self):
        self.assertEqual(house_type("新築アパート見積り依頼 越谷市東大沢アパート2-1", [])[0], HouseType.apartment)
        self.assertEqual(house_type("KIS東久留米市浅間町8期1", [])[0], HouseType.kodate)
        self.assertEqual(house_type("越谷市X", ["ｱﾊﾟｰﾄ_平面図.pdf"])[0], HouseType.apartment)  # ｶﾅ半角 → NFKC

    def _d(self, t):
        return Drawing(id=t, file=f"drawings/{t}.pdf", name=f"{t}.pdf", type=t, type_label=t, type_source="filename")

    def test_missing_required(self):
        req, opt = missing_drawings(HouseType.kodate, [self._d("kanamono"), self._d("kiso")])
        self.assertEqual({m.type for m in req}, {"heimen", "kyuseki"})
        req, opt = missing_drawings(HouseType.kodate, [self._d("kanamono"), self._d("kiso"), self._d("heimen")])
        self.assertEqual(req, [])
        self.assertEqual(opt[0].type, "kyuseki")          # thay được bằng 平面図
        self.assertEqual(opt[0].substitute, "平面図")


class PdfText(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_norm(self):
        self.assertEqual(norm("基 礎 伏 図 （ 1/50）"), "基礎伏図 ( 1/50)")
        self.assertEqual(norm("ﾏｸﾞｲｿﾞﾍﾞｰﾙ"), "マグイゾベール")
        self.assertEqual(squeeze("GraceKIS-Kさ い た ま 市 浦 和 区 領 家 22期 1"), "GraceKIS-Kさいたま市浦和区領家22期1")

    def test_title_scale_floor(self):
        p = make_pdf(self.tmp / "a.pdf", [[(40, 560, "２階耐力壁・金物位置図（1/50）")], [(40, 560, "基 礎 伏 図 （ 1/50）")]])
        dt = read_pdf(p)
        self.assertEqual((dt.pages[0].title, dt.pages[0].scale, dt.pages[0].floor), ("2階耐力壁・金物位置図", 50, "2階"))
        self.assertEqual((dt.pages[1].title, dt.pages[1].scale, dt.pages[1].floor), ("基礎伏図", 50, None))

    def test_area_value_in_label_gap_and_vertical_text(self):
        p = make_pdf(self.tmp / "a.pdf", [[
            (40, 100, "1F床面積;          m2"), (110, 100, "45.50"),        # giá trị nằm trong khoảng trống của nhãn
            (300, 400, "車庫;", 90), (300, 370, "11.69", 90),              # chữ xoay dọc, giá trị nằm sau nhãn
            (40, 200, "45.50-11.69=33.81(住宅部分)"),
            (40, 220, "①+②=28.77(室内部分)"),
        ]])
        areas = {k: v.value for k, v in extract_areas(read_pdf(p), "d01").items()}
        self.assertEqual(areas, {"floor_1": 45.5, "garage": 11.69, "residential_1f": 33.81, "interior_1f": 28.77})

    def test_sash_codes(self):
        p = make_pdf(self.tmp / "a.pdf", [[(100, 100, "16520"), (200, 100, "069023"), (300, 100, "99999"), (400, 100, "10,010")]])
        codes = extract_sash_codes(read_pdf(p), "d01")
        self.assertEqual([(c.code, c.width_mm, c.height_mm, c.counted_for_la) for c in codes],
                         [("16520", 1650, 2000, False), ("069023", 690, 230, True)])

    def test_spec_ub_floor_and_maker(self):
        p = make_pdf(self.tmp / "a.pdf", [[
            (100, 100, "UBタイプ"), (160, 100, "UB設置階"), (220, 100, "玄関収納"),
            (100, 115, "[階上用]"), (165, 115, "2階"), (220, 115, "I型"),
            (100, 300, "●使用断熱材ﾒｰｶｰ:ﾏｸﾞｲｿﾞﾍﾞｰﾙ"),
        ]])
        self.assertEqual(extract_spec_info(read_pdf(p)), {"ub_floor": "2階", "insulation_maker": "マグイゾベール"})

    def test_stair_type(self):
        def dt(text):
            return ("d01", read_pdf(make_pdf(self.tmp / f"{abs(hash(text))}.pdf", [[(100, 100, text)]])))
        self.assertEqual(stair_type([dt("鉄骨階段")])[0], StairType.steel)
        self.assertEqual(stair_type([dt("木階段")])[0], StairType.wood)
        self.assertEqual(stair_type([dt("長尺シート")])[0], StairType.unknown)   # tr.48: cần xem tay
        self.assertEqual(stair_type([dt("階段")])[0], StairType.unknown)


if __name__ == "__main__":
    unittest.main()
