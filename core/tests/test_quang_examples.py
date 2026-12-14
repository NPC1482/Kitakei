"""Ví dụ từ bộ test cũ của người 1 (kitakei_calc/tests/test_examples.py), chuyển sang lõi chung `takeoff`.

Chỉ giữ những ca test_novopan/test_apartment/... chưa có. Ca nào thuộc quy tắc cũ của 床下断熱材
(1.65 m², 3/4 tấm/kiện, ưu tiên diện tích khi 割付 không chia hết) thì chạy bằng tham số kiểu cũ — quy tắc
hiện hành (0.82 m², 6 tấm/kiện, luôn theo 割付) nằm ở test_underfloor.
"""
import unittest
from fractions import Fraction

from takeoff import (
    akw50_rolls, apartments_from_ub, br75_rolls, la_rolls, mirafoam_sheets, novopan_sheets, parse_sash_code,
    plastic_posts, posts_in_room, Sash, sill_length, underfloor, wall_cap_length,
)


class NovopanTr25Table(unittest.TestCase):
    """Bảng tr.25 "phần còn thiếu / phần dư". Lõi không nhận "phần dư có sẵn", nên phần dư được TẠO RA bằng
    các vị trí khác trong cùng tầng; đáp án = số tấm của các vị trí tạo dư + số tấm mới của dòng trong bảng."""

    def check(self, producers, needed, producer_sheets, row_answer):
        self.assertEqual(novopan_sheets(producers).value, producer_sheets)
        self.assertEqual(novopan_sheets(producers + needed).value, producer_sheets + row_answer)

    def test_row1_offcuts_are_not_combined(self):
        # dư 455 + 227.5 + 227.5 (= 910) vẫn không thay được một tấm 910 → 1 tấm mới
        self.check([455, 682.5, 682.5], [910], 3, 1)

    def test_row2_exact_offcut_is_reused(self):
        # dư 682.5 × 2, cần 682.5 → 0 tấm mới
        self.check([227.5, 227.5], [682.5], 2, 0)

    def test_row3_no_offcut_fits(self):
        # dư 600 (từ mảnh 310), cần 750 × 2 → 2 tấm mới
        self.check([310], [750, 750], 1, 2)

    def test_row4_one_offcut_plus_one_sheet(self):
        # dư 455 × 1, cần 455 × 3 → dùng 1 mảnh dư + 1 tấm (910 = 455 + 455)
        self.check([455], [455, 455, 455], 1, 1)

    def test_row5_bigger_offcut_is_not_cut_down(self):
        # dư 682.5 × 5, cần 455 + 227.5 (cộng lại = 682.5) → vẫn 2 tấm mới
        self.check([227.5] * 5, [455, 227.5], 5, 2)


class NovopanGraceKIS(unittest.TestCase):
    """Bản vẽ thật GraceKIS-Kさいたま市浦和区領家22-1 (đếm tay + đọc PDF khớp nhau)."""

    def test_floors(self):
        self.assertEqual(novopan_sheets([682.5] * 6 + [805] * 6 + [910] * 2).value, 14)
        self.assertEqual(novopan_sheets([682.5] * 4 + [805] * 2).value, 6)
        self.assertEqual(novopan_sheets([805] * 2 + [910] * 2).value, 4)

    def test_wide_span_1820_is_two_sheets(self):
        self.assertEqual(novopan_sheets([1820]).value, 2)


class Mirafoam(unittest.TestCase):
    def test_two_exact_boards(self):
        self.assertEqual(mirafoam_sheets([1820, 1820]).value, 2)


class UnderfloorOldRule(unittest.TestCase):
    """Quy tắc trong 手順書 20250915 (trước 2026-12-04): 1.65 m²/tấm, 3 tấm/kiện, không +1."""

    OLD = dict(board_area_m2=Fraction("1.65"), pack_size=3, bump=False)

    def test_tr38_layout_divisible(self):
        # 30.11 tấm theo diện tích, xếp được 30 → 30 ÷ 3 = 10 kiện
        net = Fraction("30.11") * Fraction("1.65")
        self.assertEqual(underfloor(net, layout_sheets=30, **self.OLD).value, 10)

    def test_old_rule_with_mag_4_per_pack(self):
        # template cũ ghi マグ 入数4枚: 31.12 ÷ 4 = 7.78 → 8 kiện (khi 割付 31)
        r = underfloor(56.31, excluded_m2=[1.65, 3.31], layout_sheets=31,
                       board_area_m2=Fraction("1.65"), pack_size=4, bump=False)
        self.assertEqual(r.value, 8)

    def test_negative_net_area_blocks(self):
        r = underfloor(5, excluded_m2=[6], layout_sheets=1)
        self.assertIsNone(r.value)
        self.assertTrue(r.issues)


class Apartment(unittest.TestCase):
    def test_akw50_even_units(self):
        self.assertEqual(akw50_rolls(10).value, 25)

    def test_ub_count(self):
        self.assertEqual(apartments_from_ub([3, 3, 4]), 10)

    def test_codes_with_three_digit_height(self):
        self.assertEqual(parse_sash_code("069023"), (690, 230))
        self.assertEqual(parse_sash_code("16018"), (1600, 1800))

    def test_tr57_mixed_sashes(self):
        s = sill_length([Sash("16003"), Sash("16018"), Sash("02622"), Sash("069023")])
        self.assertEqual((s.count, s.width_mm), (2, 2290))

    def test_guide_numbers_full_building(self):
        cap = wall_cap_length([8325.5, 16375, 12610.5], 18)
        self.assertEqual(br75_rolls(63250, 10, cap).value, 21)
        sill = sill_length([Sash("15013", 1), Sash("02609", 2), Sash("15013", 2), Sash("11911", 2),
                            Sash("03603", 3), Sash("11911", 2), Sash("03603", 3)])
        self.assertEqual(la_rolls(cap, sill).value, 4)

    def test_posts_from_dimensions(self):
        self.assertEqual(posts_in_room(1365, 1365), 4)
        self.assertEqual(posts_in_room(1365, 1820), 6)
        self.assertEqual(plastic_posts([(1365, 1820), (1365, 1365), (1365, 1820)]).value, 16)


if __name__ == "__main__":
    unittest.main()
