"""Đối chiếu với quy tắc đang chạy trong KodateTakeoff 1.1.0 (nhà riêng). Bỏ qua nếu không có thư mục đó."""
import os
import random
import sys
import unittest

KODATE_APP = os.environ.get("KODATE_APP", r"D:\1号棟\KodateTakeoff_source\app")


def _load():
    if not os.path.isdir(KODATE_APP):
        return None
    sys.path.insert(0, os.path.abspath(KODATE_APP))
    try:
        import kodate.rules.novopan as kn
        import kodate.rules.underfloor as ku
    except Exception:          # thiếu phụ thuộc → không đối chiếu được
        return None
    finally:
        sys.path.pop(0)
    return kn, ku


KODATE = _load()


@unittest.skipIf(KODATE is None, "không tìm thấy KodateTakeoff_source/app (đặt KODATE_APP để chỉ đường dẫn)")
class ParityWithKodate(unittest.TestCase):
    def test_novopan_random_multisets(self):
        from takeoff import novopan_sheets
        kn, _ = KODATE
        pool = [227.5, 455, 682.5, 910, 1137.5, 1365, 1820, 805, 620, 1010, 100, 810, 290, 105, 1500, 2275]
        rng = random.Random(20261214)
        for _ in range(1500):
            spans = [rng.choice(pool) for _ in range(rng.randint(0, 24))]
            self.assertEqual(novopan_sheets(spans).value, kn.novopan_sheets(spans)["sheets"], spans)

    def test_packs_for_every_quarter_sheet(self):
        from takeoff import packs_for
        _, ku = KODATE
        for i in range(0, 4 * 130):
            sheets = i / 4
            self.assertEqual(packs_for(sheets), ku.packs_for(sheets), sheets)


if __name__ == "__main__":
    unittest.main()
