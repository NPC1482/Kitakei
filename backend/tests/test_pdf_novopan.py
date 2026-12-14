"""Test bộ đọc PDF 金物位置図.

- snap_span: luôn chạy.
- Chạy thật trên bản vẽ: đặt biến môi trường KITAKEI_SAMPLE_PDF trỏ tới
  「20251205新規金物位置図GraceKIS-Kさいたま市浦和区領家22-1.pdf」 (cần pymupdf).
"""
import collections
import os
import unittest
from decimal import Decimal

from app.pdf_novopan import fitz, snap_span


class SnapSpan(unittest.TestCase):
    def test_grid_values(self):
        self.assertEqual(snap_span(682.1), (Decimal("682.5"), True))
        self.assertEqual(snap_span(909.1), (Decimal("910"), True))
        self.assertEqual(snap_span(804.3), (Decimal("805"), True))   # 910 − 105
        self.assertEqual(snap_span(1364.0), (Decimal("1365"), True))

    def test_off_grid_flagged(self):
        value, ok = snap_span(760.0)
        self.assertFalse(ok)


SAMPLE = os.environ.get("KITAKEI_SAMPLE_PDF")


@unittest.skipUnless(fitz is not None and SAMPLE and os.path.exists(SAMPLE), "cần pymupdf + KITAKEI_SAMPLE_PDF")
class GraceKISRyoke22(unittest.TestCase):
    def test_counts_match_manual_check(self):
        from takeoff import novopan_sheets
        from app.pdf_novopan import read_pdf, spans_by_floor

        floors = spans_by_floor(read_pdf(SAMPLE))
        got = {k: collections.Counter(float(x) for x in v) for k, v in floors.items()}
        self.assertEqual(got["1階"], collections.Counter({682.5: 6, 805.0: 6, 910.0: 2}))
        self.assertEqual(got["2階"], collections.Counter({682.5: 4, 805.0: 2}))
        self.assertEqual(got["3階"], collections.Counter({805.0: 2, 910.0: 2}))
        self.assertEqual([novopan_sheets(floors[f]).value for f in ("1階", "2階", "3階")], [14, 6, 4])


if __name__ == "__main__":
    unittest.main()
