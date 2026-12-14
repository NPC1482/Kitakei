"""床下断熱材 — quy tắc hiện hành (÷0.82 ÷6, +1 kiện, 割付 quyết định) và công thức cũ của 手順書 qua tham số."""
import unittest

from takeoff import packs_for, underfloor


class PacksFor(unittest.TestCase):
    def test_near_full_pack_gets_one_extra(self):  # UFI-05
        self.assertEqual(packs_for(53), (10, True))
        self.assertEqual(packs_for(54), (10, True))
        self.assertEqual(packs_for(52.9), (9, False))
        self.assertEqual(packs_for(6), (2, True))

    def test_not_near_full(self):
        self.assertEqual(packs_for(31), (6, False))
        self.assertEqual(packs_for(0), (0, False))

    def test_bump_can_be_disabled(self):
        self.assertEqual(packs_for(54, bump=False), (9, False))

    def test_negative(self):
        with self.assertRaises(ValueError):
            packs_for(-1)


class Current(unittest.TestCase):
    def test_layout_decides_packs(self):
        # 56.31 − 1.65 − 3.31 = 51.35 ÷ 0.82 = 62.62 tấm; 割付 62 → ceil(62/6)=11, 66−62=4 > 1 nên không +1
        r = underfloor(56.31, excluded_m2=[1.65, 3.31], layout_sheets=62)
        self.assertEqual(r.value, 11)
        self.assertEqual(r.parts["sheets_by_area"], 62.62)
        self.assertEqual(r.parts["packs_by_area"], 11)
        self.assertTrue(r.parts["consistent"])
        self.assertEqual(r.formula, "(56.31−1.65−3.31) ÷ 0.82 = 62.62\nlayout = 62")
        self.assertEqual(r.issues, ())

    def test_bump_note_when_layout_near_full(self):
        # 58.26 − 1.65 − 3.31 = 53.3 ÷ 0.82 = 65.00 tấm; 割付 65 ∈ [65, 66] → 11 + 1 = 12 kiện
        r = underfloor(58.26, excluded_m2=[1.65, 3.31], layout_sheets=65)
        self.assertEqual(r.value, 12)
        self.assertTrue(r.parts["bump"])
        self.assertIn("11 + 1 = 12", r.parts["note"])

    def test_layout_fractional_is_kept(self):
        r = underfloor(56.31, excluded_m2=[1.65, 3.31], layout_sheets=62.5)
        self.assertEqual(r.parts["sheets_by_layout"], 62.5)

    def test_missing_layout_blocks_but_reports_area_figures(self):
        r = underfloor(56.31, excluded_m2=[1.65, 3.31])
        self.assertIsNone(r.value)
        self.assertEqual(r.parts["packs_by_area"], 11)
        self.assertTrue(r.issues)

    def test_big_mismatch_between_area_and_layout_blocks(self):  # UFI-03: chênh ≥ 2 tấm
        r = underfloor(56.31, excluded_m2=[1.65, 3.31], layout_sheets=58)
        self.assertIsNone(r.value)
        self.assertFalse(r.parts["consistent"])
        self.assertTrue(r.issues)

    def test_difference_just_under_two_is_ok(self):
        r = underfloor(56.31, excluded_m2=[1.65, 3.31], layout_sheets=60.7)   # |62.62 − 60.7| = 1.92
        self.assertIsNotNone(r.value)

    def test_zero_layout_blocks(self):
        self.assertTrue(underfloor(56.31, excluded_m2=[1.65], layout_sheets=0).issues)

    def test_deductions_larger_than_floor(self):
        r = underfloor(5, excluded_m2=[6], layout_sheets=3)
        self.assertIsNone(r.value)
        self.assertTrue(r.issues)

    def test_outside_and_excluded_are_both_deducted(self):
        r = underfloor(60, outside_m2=[2.5], excluded_m2=[1.65, 3.31], layout_sheets=65)
        self.assertEqual(r.parts["net_area_m2"], 52.54)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            underfloor(0)
        with self.assertRaises(ValueError):
            underfloor(50, excluded_m2=[-1])


class LegacyRuleFromManual(unittest.TestCase):
    """Công thức cũ trong 手順書 (÷1.65 ÷3, không +1 kiện): các ví dụ tr.35–36 và 00. Tổng hợp công thức.xlsx."""

    legacy = dict(board_area_m2=1.65, pack_size=3, bump=False)

    def test_tr35(self):   # 51.35 ÷ 1.65 = 31.12 → 11 kiện
        r = underfloor(56.31, excluded_m2=[1.65, 3.31], **self.legacy)
        self.assertEqual(r.parts["sheets_by_area"], 31.12)
        self.assertEqual(r.parts["packs_by_area"], 11)

    def test_tr36(self):   # 48.61 ÷ 1.65 = 29.46 → 10 kiện
        r = underfloor(54.33, excluded_m2=[3.31, 2.34, 0.07], **self.legacy)
        self.assertEqual(r.parts["sheets_by_area"], 29.46)
        self.assertEqual(r.parts["packs_by_area"], 10)

    def test_formula_sheet(self):   # 25.16 ÷ 1.65 ÷ 3 = 5.08 → 6 kiện
        r = underfloor(30.12, excluded_m2=[1.65, 3.31], **self.legacy)
        self.assertEqual(r.parts["packs_by_area"], 6)

    def test_tr37_layout_31(self):   # 割付 31 → 31 ÷ 3 = 10.33 → 11
        r = underfloor(56.31, excluded_m2=[1.65, 3.31], layout_sheets=31, **self.legacy)
        self.assertEqual(r.value, 11)


if __name__ == "__main__":
    unittest.main()
