"""Hạng mục căn hộ — ví dụ trong 手順書 tr.43–64 và "00. Tổng hợp công thức.xlsx"."""
import unittest

from takeoff import (
    Sash, akw50_rolls, apartments_from_ub, br75_rolls, la_rolls, parse_sash_code, plastic_posts,
    posts_in_room, sill_length, wall_cap_length,
)


class Akw50(unittest.TestCase):
    def test_tr43(self):   # 3+3+3 = 9 căn → 18 + 4.5 = 22.5 → 23 cuộn
        self.assertEqual(apartments_from_ub([3, 3, 3]), 9)
        r = akw50_rolls(9)
        self.assertEqual(r.value, 23)
        self.assertEqual(r.formula, "9×2 + 9÷2 = 18 + 4.5 = 22.5 → 23")

    def test_formula_sheet_question(self):   # (4+4+3)=11 căn → 22 + 5.5 = 27.5 → 28
        self.assertEqual(akw50_rolls(apartments_from_ub([4, 4, 3])).value, 28)

    def test_even_and_zero(self):
        self.assertEqual(akw50_rolls(2).value, 5)
        self.assertEqual(akw50_rolls(0).value, 0)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            akw50_rolls(-1)


class WallCap(unittest.TestCase):
    def test_tr55(self):   # 8325.5 + 16375 + 12610.5 = 37311; + 18 × 400 = 44511
        cap = wall_cap_length([8325.5, 16375, 12610.5], 18)
        self.assertEqual((cap.total_mm, cap.locations, cap.length_mm), (37311, 18, 44511))

    def test_single_number_and_empty(self):
        self.assertEqual(wall_cap_length(1000, 2).length_mm, 1800)
        self.assertEqual(wall_cap_length([], 0).length_mm, 0)


class Br75(unittest.TestCase):
    def test_tr55_total_21(self):   # c=4, d=10, e=5, f=2
        cap = wall_cap_length([8325.5, 16375, 12610.5], 18)
        r = br75_rolls(63250, 10, cap)
        self.assertEqual((r.parts["c"], r.parts["d"], r.parts["e"], r.parts["f"]), (4, 10, 5, 2))
        self.assertEqual(r.value, 21)

    def test_perimeter_as_list_and_cap_as_number(self):
        r = br75_rolls([20000, 20000, 11625, 11625], 10, 44511)
        self.assertEqual(r.value, 21)

    def test_exact_multiples_do_not_round_up(self):   # 20 m, 10 m nắp ×2 = 20 m → 1 + 1; 5 căn → d 5, f 1
        r = br75_rolls(20000, 5, 10000)
        self.assertEqual((r.parts["c"], r.parts["e"], r.parts["f"], r.value), (1, 1, 1, 8))


class SashFrames(unittest.TestCase):
    def test_codes_tr56_57(self):
        self.assertEqual(parse_sash_code("16520"), (1650, 2000))
        self.assertEqual(parse_sash_code("16003"), (1600, 300))
        self.assertEqual(parse_sash_code("16018"), (1600, 1800))
        self.assertEqual(parse_sash_code("02622"), (260, 2200))
        self.assertEqual(parse_sash_code("069023"), (690, 230))

    def test_full_width_digits(self):
        self.assertEqual(parse_sash_code("１６００３"), (1600, 300))

    def test_bad_codes(self):
        with self.assertRaises(TypeError):
            parse_sash_code(2609)          # mất số 0 đầu
        with self.assertRaises(ValueError):
            parse_sash_code("2609")
        with self.assertRaises(ValueError):
            parse_sash_code("16A03")

    def test_tr61_sill_length(self):
        sashes = [("15013", 1), ("02609", 2),                      # tầng 1
                  ("15013", 2), ("11911", 2), ("03603", 3),        # tầng 2
                  ("11911", 2), ("03603", 3)]                      # tầng 3
        s = sill_length(sashes)
        self.assertEqual((s.width_mm, s.count, s.length_mm), (11940, 15, 17940))

    def test_height_1800_and_main_entrance_are_excluded(self):
        s = sill_length([Sash("16018", 2), Sash("16520", 1), Sash("08020", 1, main_entrance=True), Sash("03603", 1)])
        self.assertEqual((s.width_mm, s.count), (360, 1))
        self.assertEqual(s.excluded, {"16018": 2, "16520": 1, "08020": 1})
        self.assertEqual(s.counted, {"03603": 1})

    def test_height_just_under_1800_is_counted(self):
        self.assertEqual(sill_length([("16017", 1)]).count, 1)


class La(unittest.TestCase):
    def test_tr61_total_4(self):   # g=3 (44.511÷20=2.22), h=1 (17.94÷20=0.89)
        cap = wall_cap_length([8325.5, 16375, 12610.5], 18)
        sill = sill_length([("15013", 1), ("02609", 2), ("15013", 2), ("11911", 2), ("03603", 3),
                            ("11911", 2), ("03603", 3)])
        r = la_rolls(cap, sill)
        self.assertEqual((r.parts["g"], r.parts["h"], r.value), (3, 1, 4))

    def test_numbers_accepted(self):
        self.assertEqual(la_rolls(44511, 17940).value, 4)


class Posts(unittest.TestCase):
    def test_room_1365_x_1592_5(self):   # 洗面室 2.17㎡ (căn 201/203 tr.63 → 6 trụ; câu hỏi trong 00. Tổng hợp công thức)
        self.assertEqual(posts_in_room(1365, 1592.5), 6)

    def test_start_wall_does_not_matter_and_exact_multiple(self):
        self.assertEqual(posts_in_room(910, 910), 1)       # chỉ một đường ở 455 mỗi hướng
        self.assertEqual(posts_in_room(1000, 1000), 4)     # đường ở 455 và 910 mỗi hướng

    def test_tiny_room_has_none(self):
        self.assertEqual(posts_in_room(455, 2000), 0)

    def test_sum_of_rooms(self):
        r = plastic_posts([(1365, 1592.5), (1365, 1592.5)])
        self.assertEqual((r.value, r.formula), (12, "6 + 6 = 12"))
        self.assertEqual(plastic_posts([]).value, 0)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            posts_in_room(0, 1000)


if __name__ == "__main__":
    unittest.main()
