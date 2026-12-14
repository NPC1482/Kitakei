import unittest

from takeoff import mirafoam_sheets


class Mirafoam(unittest.TestCase):
    def test_doc_example(self):  # tr.29: 15470 ÷ 1820 = 8.5 → 9
        r = mirafoam_sheets([1820, 5005, 1820, 4095, 910, 910, 910])
        self.assertEqual(r.value, 9)
        self.assertEqual(r.formula, "(1820+5005+1820+4095+910+910+910) ÷ 1820 = 8.5 → 9")

    def test_formula_sheet_example(self):  # 00. Tổng hợp công thức.xlsx: 戸建て → 7枚
        self.assertEqual(mirafoam_sheets([1820, 4550, 910, 910, 910, 3640]).value, 7)

    def test_exact_multiple_is_not_rounded_up(self):
        self.assertEqual(mirafoam_sheets([1820, 1820]).value, 2)

    def test_just_over_rounds_up(self):
        self.assertEqual(mirafoam_sheets([1821]).value, 2)

    def test_no_segments_is_zero_with_warning(self):
        r = mirafoam_sheets([])
        self.assertEqual(r.value, 0)
        self.assertTrue(r.warnings)

    def test_invalid_length(self):
        with self.assertRaises(ValueError):
            mirafoam_sheets([1820, -1])


if __name__ == "__main__":
    unittest.main()
