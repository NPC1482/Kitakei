"""app.cli — tính từ JSON không cần server (thay `python -m kitakei_calc` cũ của người 1)."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import openpyxl

from app.cli import build, main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class Cli(unittest.TestCase):
    def values(self, name):
        t = build(json.loads((EXAMPLES / name).read_text(encoding="utf-8")))
        return t.building, {k: t.items[k].result.value for k in t.required}

    def test_examples(self):
        self.assertEqual(self.values("nha_rieng.json"),
                         ("house", {"novopan_1f": 4, "novopan_2f": 6, "mirafoam": 9, "underfloor": 11}))
        self.assertEqual(self.values("nha_can_ho.json"),
                         ("apartment", {"novopan_1f": 4, "novopan_2f": 4, "novopan_3f": 2, "akw50": 25,
                                        "br75": 21, "la": 4, "plastic_posts": 16}))
        self.assertEqual(self.values("GraceKIS-K_urawa_ryoke22-1.json")[1],
                         {"novopan_1f": 14, "novopan_2f": 6, "novopan_3f": 4, "mirafoam": 0, "underfloor": 7})

    def test_text_and_json_output(self):
        code, out, _ = run(str(EXAMPLES / "nha_rieng.json"))
        self.assertEqual(code, 0)
        self.assertIn("mirafoam", out)
        code, out, _ = run(str(EXAMPLES / "nha_rieng.json"), "--json")
        self.assertEqual(json.loads(out)["building"], "house")

    def test_excel(self):
        out = Path(tempfile.mkdtemp()) / "x.xlsx"
        code, _, err = run(str(EXAMPLES / "GraceKIS-K_urawa_ryoke22-1.json"), "--excel", str(out), "--worker", "Q")
        self.assertEqual(code, 0, err)
        ws = openpyxl.load_workbook(out).worksheets[0]
        self.assertEqual([ws[a].value for a in ("C22", "C23", "C25", "C26", "C27")], [0, 7, 14, 6, 4])

    def test_excel_needs_worker_and_zero_reason(self):
        out = Path(tempfile.mkdtemp()) / "x.xlsx"
        code, _, err = run(str(EXAMPLES / "GraceKIS-K_urawa_ryoke22-1.json"), "--excel", str(out))
        self.assertEqual(code, 1)
        self.assertIn("worker_missing", err)
        spec = json.loads((EXAMPLES / "GraceKIS-K_urawa_ryoke22-1.json").read_text(encoding="utf-8"))
        spec.pop("zero_reasons")
        p = Path(tempfile.mkdtemp()) / "s.json"
        p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        code, _, err = run(str(p), "--excel", str(out), "--worker", "Q")
        self.assertEqual(code, 1)
        self.assertIn("zero_needs_reason", err)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
