"""Đọc diện tích từ bảng 床面積表 / 建築面積表 trên 求積図 (bố cục mô phỏng bản vẽ thật)."""
import tempfile
import unittest
from pathlib import Path

from app import pdf_text as T
from tests._fixtures import make_pdf


def table(x, y, title, rows, total):
    items = [(x, y, title), (x + 70, y + 20, "計(m2)")]
    items += [(x + 72, y + 30 + i * 11, r) for i, r in enumerate(rows)]
    items.append((x + 72, y + 30 + len(rows) * 11 + 12, total))
    return items


class AreaTables(unittest.TestCase):
    def read(self, items):
        d = Path(tempfile.mkdtemp())
        return T.extract_areas(T.read_pdf(make_pdf(d / "k.pdf", [items])), "d01")

    def test_floor_with_garage_has_two_tables(self):
        items = [(200, 60, "1階床面積求積図 S:1/100"), (20, 30, "1")]          # tiêu đề + số 1 của tỷ lệ: không được lấy
        items += table(450, 100, "床面積表<1階>", ["9.937200", "2.898350"], "45.64")
        items += table(450, 300, "床面積表<1階>", ["9.937200", "2.898350", "11.593400"], "60.14")
        items += table(450, 500, "床面積表<2階>", ["9.937200"], "55.48")
        items += [(600, 200, "車庫面積"), (660, 200, "14.49m2")]
        a = self.read(items)
        self.assertEqual({k: v.value for k, v in a.items()},
                         {"floor_1": 60.14, "floor_1_house": 45.64, "floor_2": 55.48, "garage": 14.49})

    def test_single_table_and_building_area(self):
        items = table(450, 100, "床面積表<1階>", ["9.937200", "2.898350"], "56.31")
        items += table(450, 300, "建築面積表", ["3.726450", "49.271950"], "60.55")
        a = self.read(items)
        self.assertEqual({k: v.value for k, v in a.items()}, {"floor_1": 56.31, "building_area": 60.55})

    def test_title_alone_gives_nothing(self):
        self.assertEqual(self.read([(200, 60, "1階床面積求積図 S:1/100")]), {})


if __name__ == "__main__":
    unittest.main()
