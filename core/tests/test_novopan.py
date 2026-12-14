"""Novopan — các ví dụ trong 手順書 tr.23–26 và bản vẽ mẫu tr.26 (tổng 39 tấm)."""
import random
import unittest

from takeoff import novopan_sheets


def spans(**by_span):
    """spans(s910=17, s682_5=8) tiện cho bản vẽ mẫu; khóa dạng 's682_5'."""
    out = []
    for key, n in by_span.items():
        out += [float(key[1:].replace("_", "."))] * n
    return out


class Doc(unittest.TestCase):
    def test_1365_x2_reuses_455(self):  # tr.23
        r = novopan_sheets([1365, 1365])
        self.assertEqual(r.value, 3)
        self.assertEqual((r.parts["full_sheets"], r.parts["cut_sheets"], r.parts["shared_cuts"]), (2, 1, 1))
        self.assertEqual(r.parts["offcuts_mm"], {})

    def test_682_and_1137(self):  # tr.24: mảnh dư 227.5 bù cho 1137.5
        self.assertEqual(novopan_sheets([682.5, 682.5, 1137.5, 1137.5]).value, 4)

    def test_1010_x2_does_not_reuse_810(self):  # tr.26: 100 ≠ 810 nên mỗi vị trí một tấm mới
        r = novopan_sheets([1010, 1010])
        self.assertEqual(r.value, 4)
        self.assertEqual(r.parts["offcuts_mm"], {810.0: 2})

    def test_sample_drawing_total_39(self):  # tr.26: 柱間910×17 … 合計39枚
        sample = spans(s910=17, s805=1, s682_5=8, s620=4, s1365=2, s1137_5=2, s1010=2)
        r = novopan_sheets(sample)
        self.assertEqual(r.value, 39)
        # mảnh dư đúng như chú giải trên bản vẽ: 105×1, 227.5×(8−2), 290×4, 810×2
        self.assertEqual(r.parts["offcuts_mm"], {105.0: 1, 227.5: 6, 290.0: 4, 810.0: 2})

    def test_formula_sheet_1137_uses_leftover(self):  # 00. Tổng hợp công thức.xlsx
        self.assertEqual(novopan_sheets([682.5, 1137.5]).value, 2)


class Basics(unittest.TestCase):
    def test_whole_multiples_need_no_cutting(self):
        r = novopan_sheets([910, 1820, 2730])
        self.assertEqual((r.value, r.parts["cut_sheets"]), (6, 0))

    def test_empty_is_zero(self):
        self.assertEqual(novopan_sheets([]).value, 0)

    def test_odd_455_leaves_one_offcut(self):
        r = novopan_sheets([455, 455, 455])
        self.assertEqual(r.value, 2)
        self.assertEqual(r.parts["offcuts_mm"], {455.0: 1})

    def test_complementary_pair_shares_a_sheet(self):  # 227.5 + 682.5 = 910
        self.assertEqual(novopan_sheets([227.5, 682.5]).value, 1)

    def test_invalid_span(self):
        with self.assertRaises(ValueError):
            novopan_sheets([910, 0])
        with self.assertRaises(ValueError):
            novopan_sheets([-455])

    def test_order_does_not_matter(self):
        base = spans(s910=3, s805=2, s105=1, s682_5=4, s227_5=3, s455=3, s1010=2, s620=2, s290=1)
        want = novopan_sheets(base).value
        rng = random.Random(7)
        for _ in range(50):
            rng.shuffle(base)
            self.assertEqual(novopan_sheets(base).value, want)


if __name__ == "__main__":
    unittest.main()
