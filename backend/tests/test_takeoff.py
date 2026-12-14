import json
import unittest

from app.errors import AppError
from app.services.takeoff import Takeoff, compute_item, required_items


def house():
    t = Takeoff("house", ["1f", "2f"])
    t.set_inputs("novopan_1f", {"spans_mm": [1365, 1365]})
    t.set_inputs("novopan_2f", {"spans_mm": []})
    t.set_inputs("mirafoam", {"lengths_mm": [1820, 5005, 1820, 4095, 910, 910, 910]})
    t.set_inputs("underfloor", {"floor_area_m2": 56.31, "excluded_m2": [1.65, 3.31], "layout_sheets": 62})
    return t


def apartment():
    t = Takeoff("apartment", ["1f", "2f", "3f"])
    for f in ("1f", "2f", "3f"):
        t.set_inputs(f"novopan_{f}", {"spans_mm": [910]})
    t.set_inputs("akw50", {"ub_per_floor": [3, 3, 3]})
    cap = {"cap_lengths_mm": [8325.5, 16375, 12610.5], "cap_locations": 18}
    t.set_inputs("br75", {"perimeter_mm": 63250, "apartments": 10, **cap})
    t.set_inputs("la", {**cap, "sashes": [{"code": "15013", "qty": 1}, {"code": "02609", "qty": 2},
                                          {"code": "15013", "qty": 2}, {"code": "11911", "qty": 2},
                                          {"code": "03603", "qty": 3}, {"code": "11911", "qty": 2},
                                          {"code": "03603", "qty": 3}]})
    t.set_inputs("plastic_posts", {"rooms": [[1365, 1592.5], [1365, 1592.5]]})
    return t


class Compute(unittest.TestCase):
    def test_missing_input_becomes_issue(self):
        r = compute_item("novopan_1f", {})
        self.assertIsNone(r.value)
        self.assertIn("spans_mm", r.issues[0])

    def test_invalid_input_becomes_issue(self):
        self.assertTrue(compute_item("novopan_1f", {"spans_mm": [0]}).issues)
        self.assertTrue(compute_item("la", {"cap_lengths_mm": [1], "cap_locations": 1,
                                            "sashes": [{"code": 2609}]}).issues)

    def test_unknown_item(self):
        with self.assertRaises(AppError):
            compute_item("nope", {})

    def test_values(self):
        h, a = house(), apartment()
        self.assertEqual(h.items["novopan_1f"].result.value, 3)
        self.assertEqual(h.items["mirafoam"].result.value, 9)
        self.assertEqual(h.items["underfloor"].result.value, 11)
        self.assertEqual([a.items[k].result.value for k in ("akw50", "br75", "la")], [23, 21, 4])
        self.assertEqual(a.items["plastic_posts"].result.value, 12)


class Workflow(unittest.TestCase):
    def test_required_items(self):
        self.assertEqual(required_items("house", ["1f", "ph"]), ["novopan_1f", "novopan_ph", "mirafoam", "underfloor"])
        with self.assertRaises(AppError):
            required_items("apartment", ["1f", "ph"])
        with self.assertRaises(AppError):
            required_items("villa", ["1f"])

    def test_cannot_export_until_all_confirmed(self):
        t = house()
        with self.assertRaises(AppError) as cm:
            t.excel_values()
        self.assertEqual(cm.exception.code, "not_confirmed")

    def test_confirm_needs_worker_and_no_issues(self):
        t = house()
        with self.assertRaises(AppError) as cm:
            t.confirm("mirafoam", "")
        self.assertEqual(cm.exception.code, "worker_missing")
        t.set_inputs("underfloor", {"floor_area_m2": 56.31, "excluded_m2": [1.65, 3.31]})   # thiếu 割付
        with self.assertRaises(AppError) as cm:
            t.confirm("underfloor", "An")
        self.assertEqual(cm.exception.code, "item_blocked")

    def test_zero_needs_reason(self):
        t = house()
        with self.assertRaises(AppError) as cm:
            t.confirm("novopan_2f", "An")
        self.assertEqual(cm.exception.code, "zero_needs_reason")
        st = t.confirm("novopan_2f", "An", "2階にノボパンなし → 0枚")
        self.assertEqual(st.zero_reason, "2階にノボパンなし → 0枚")

    def test_confirmed_item_is_locked_until_reopened(self):
        t = house()
        t.confirm("mirafoam", "An")
        with self.assertRaises(AppError) as cm:
            t.set_inputs("mirafoam", {"lengths_mm": [1820]})
        self.assertEqual(cm.exception.code, "item_confirmed")
        t.reopen("mirafoam")
        self.assertEqual(t.set_inputs("mirafoam", {"lengths_mm": [1820]}).value, 1)
        self.assertFalse(t.items["mirafoam"].confirmed)

    def test_floor_not_in_case_rejected(self):
        with self.assertRaises(AppError) as cm:
            house().set_inputs("novopan_3f", {"spans_mm": [910]})
        self.assertEqual(cm.exception.code, "item_not_required")

    def test_item_of_other_building_rejected(self):
        with self.assertRaises(AppError) as cm:
            house().set_inputs("br75", {})
        self.assertEqual(cm.exception.code, "unknown_item")

    def test_house_excel_values(self):
        t = house()
        t.confirm("novopan_1f", "An"); t.confirm("novopan_2f", "An", "なし")
        t.confirm("mirafoam", "An"); t.confirm("underfloor", "An")
        self.assertEqual(t.excel_values(), {
            "novopan_1f": 3, "novopan_2f": 0, "mirafoam": 9, "underfloor_paramount": 11, "underfloor_mag": 11})

    def test_apartment_excel_values(self):
        t = apartment()
        for k in t.required:
            t.confirm(k, "An")
        v = t.excel_values()
        self.assertEqual((v["akw50"], v["br75"], v["la"], v["plastic_posts"]), (23, 21, 4, 12))
        self.assertEqual((v["cap_total_mm"], v["cap_locations"], v["sash_width_mm"], v["sash_count"]),
                         (37311, 18, 11940, 15))

    def test_roundtrip_through_json(self):
        t = house()
        t.confirm("mirafoam", "An")
        back = Takeoff.from_dict(json.loads(json.dumps(t.to_dict())))
        self.assertTrue(back.items["mirafoam"].confirmed)
        self.assertEqual(back.items["underfloor"].result.value, 11)
        self.assertEqual(back.unconfirmed(), t.unconfirmed())


if __name__ == "__main__":
    unittest.main()
