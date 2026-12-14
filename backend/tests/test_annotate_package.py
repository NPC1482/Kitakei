"""annotate (ghi phép tính lên PDF) và package (ZIP + nháp email)."""
import tempfile
import unittest
import zipfile
from email import policy
from email.parser import BytesParser
from pathlib import Path

try:
    import pymupdf
    HAVE_PDF = True
except ImportError:
    HAVE_PDF = False

from app.errors import AppError
from app.services.package import build_draft, make_zip, plan_recipients, write_eml


def make_pdf(path, rotation=0):
    doc = pymupdf.open()
    page = doc.new_page(width=842, height=595)
    page.insert_text((100, 100), "plan", fontsize=20)
    page.set_rotation(rotation)
    doc.save(str(path))
    doc.close()


@unittest.skipUnless(HAVE_PDF, "thiếu pymupdf")
class Annotate(unittest.TestCase):
    def setUp(self):
        from app.services.annotate import Mark, annotate_pdf
        self.Mark, self.annotate = Mark, annotate_pdf
        self.tmp = Path(tempfile.mkdtemp())
        self.src = self.tmp / "a.pdf"

    def text_of(self, p):
        with pymupdf.open(str(p)) as d:
            return d[0].get_text()

    def test_writes_japanese_formula_and_keeps_source(self):
        make_pdf(self.src)
        before = self.src.read_bytes()
        out = self.annotate(self.src, self.tmp / "o" / "a_out.pdf", 1, "ノボパン 1階\n(1820+910) ÷ 910 = 3 → 3",
                            marks=[self.Mark("circle", 300, 300, 15), self.Mark("rect", 400, 200, 50, 30)])
        t = self.text_of(out)
        self.assertIn("ノボパン", t)
        self.assertIn("÷ 910", t)
        self.assertIn("plan", t)
        self.assertEqual(self.src.read_bytes(), before)

    def test_rotated_page_still_contains_text(self):
        make_pdf(self.src, rotation=90)
        out = self.annotate(self.src, self.tmp / "r.pdf", 1, "A = 12 → 12")
        self.assertIn("12", self.text_of(out))

    def test_refuses_overwrite_bad_page_empty_text(self):
        make_pdf(self.src)
        out = self.tmp / "x.pdf"
        self.annotate(self.src, out, 1, "t")
        for args, code in (((self.src, out, 1, "t"), "output_exists"),
                           ((self.src, self.tmp / "y.pdf", 5, "t"), "bad_page"),
                           ((self.src, self.tmp / "z.pdf", 1, "  "), "annotation_empty"),
                           ((self.tmp / "none.pdf", self.tmp / "w.pdf", 1, "t"), "drawing_missing")):
            with self.assertRaises(AppError) as cm:
                self.annotate(*args)
            self.assertEqual(cm.exception.code, code)

    def test_bad_mark_kind(self):
        make_pdf(self.src)
        with self.assertRaises(AppError):
            self.annotate(self.src, self.tmp / "m.pdf", 1, "t", marks=[self.Mark("star", 1, 1)])


class Package(unittest.TestCase):
    ALLOWED = ("kitakei.co.jp", "altius-link.vn")

    def test_recipients(self):
        to, cc = plan_recipients("a@kitakei.co.jp", ["b@kitakei.co.jp", "A@kitakei.co.jp", "c@altius-link.vn"],
                                 ["boss@kitakei.co.jp", "b@kitakei.co.jp"], self.ALLOWED)
        self.assertEqual(to, ["a@kitakei.co.jp"])
        self.assertEqual(cc, ["b@kitakei.co.jp", "c@altius-link.vn", "boss@kitakei.co.jp"])

    def test_external_address_blocks(self):
        with self.assertRaises(AppError) as cm:
            plan_recipients("a@kitakei.co.jp", ["x@gmail.com"], (), self.ALLOWED)
        self.assertEqual((cm.exception.code, cm.exception.status), ("external_recipient", 409))
        with self.assertRaises(AppError):
            plan_recipients("a@gmail.com", (), (), self.ALLOWED)
        with self.assertRaises(AppError):
            plan_recipients("khong-co-a-cong", (), (), self.ALLOWED)

    def test_zip_and_eml(self):
        tmp = Path(tempfile.mkdtemp())
        f1, f2 = tmp / "kq.xlsx", tmp / "ghi chú.pdf"
        f1.write_bytes(b"x"), f2.write_bytes(b"y")
        z = make_zip([f1, f2], tmp / "pkg" / "kq.zip")
        self.assertEqual(sorted(zipfile.ZipFile(z).namelist()), ["ghi chú.pdf", "kq.xlsx"])
        with self.assertRaises(AppError):
            make_zip([f1], z)
        with self.assertRaises(AppError):
            make_zip([], tmp / "e.zip")
        d = build_draft("Grace清瀬", z, "a@kitakei.co.jp", ["b@kitakei.co.jp"], allowed_domains=self.ALLOWED)
        eml = write_eml(d, z, tmp / "pkg" / "kq.eml")
        msg = BytesParser(policy=policy.default).parsebytes(eml.read_bytes())
        self.assertEqual((msg["To"], msg["Cc"], msg["X-Unsent"]), ("a@kitakei.co.jp", "b@kitakei.co.jp", "1"))
        self.assertIn("Grace清瀬", msg["Subject"])
        self.assertEqual([p.get_filename() for p in msg.iter_attachments()], ["kq.zip"])
        with self.assertRaises(AppError):
            write_eml(d, z, eml)


@unittest.skipUnless(HAVE_PDF, "thiếu pymupdf")
class FinishApi(unittest.TestCase):
    """POST /annotate và /package qua API, trên hồ sơ giả lập (nhà riêng)."""

    def setUp(self):
        from fastapi.testclient import TestClient
        from app.main import create_app
        from app.settings import Settings
        from tests._fixtures import kodate_set, make_zip as zip_of
        self.tmp = Path(tempfile.mkdtemp())
        self.c = TestClient(create_app(Settings(data_root=self.tmp / "data")))
        z = zip_of(self.tmp / "a.zip", kodate_set(self.tmp / "src"))
        with open(z, "rb") as f:
            self.cid = self.c.post("/api/cases", files={"file": ("a.zip", f, "application/zip")}).json()["id"]
        self.c.post(f"/api/cases/{self.cid}/takeoff")
        self.base = f"/api/cases/{self.cid}"

    def test_annotate_then_package_blocked_then_ok(self):
        t = f"{self.base}/takeoff"
        did = self.c.get(f"{self.base}/drawings").json()[0]["id"]
        r = self.c.post(f"{self.base}/annotate", json={"key": "novopan_1f", "drawing_id": did})
        self.assertEqual((r.status_code, r.json()["code"]), (409, "no_formula"))
        self.c.put(f"{t}/items/novopan_1f", json={"spans_mm": [1365, 1365, 910]})
        r = self.c.post(f"{self.base}/annotate", json={"key": "novopan_1f", "drawing_id": did,
                                                       "marks": [{"kind": "circle", "x": 200, "y": 200, "w": 12}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(list(self.tmp.glob("data/*/*/" + r.json()["file"]))), 1)

        pk = {"requester": "a@kitakei.co.jp", "thread_addresses": ["b@kitakei.co.jp"]}
        self.assertEqual(self.c.post(f"{self.base}/package", json=pk).json()["code"], "not_exported")
        self.c.put(f"{t}/items/novopan_2f", json={"spans_mm": [910]})
        self.c.put(f"{t}/items/mirafoam", json={"lengths_mm": [1820]})
        self.c.put(f"{t}/items/underfloor", json={"floor_area_m2": 56.31, "excluded_m2": [], "layout_sheets": 68})
        for k in ("novopan_1f", "novopan_2f", "mirafoam", "underfloor"):
            self.c.post(f"{t}/items/{k}/confirm", json={"worker": "Test"})
        self.assertEqual(self.c.post(f"{t}/export").status_code, 200)
        bad = self.c.post(f"{self.base}/package", json={**pk, "thread_addresses": ["x@gmail.com"]})
        self.assertEqual((bad.status_code, bad.json()["code"]), (409, "external_recipient"))
        self.assertEqual(list(self.tmp.glob("data/*/*/package/*")), [])
        ok = self.c.post(f"{self.base}/package", json=pk)
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertFalse(ok.json()["sent"])
        self.assertEqual({p.suffix for p in self.tmp.glob("data/*/*/package/*")}, {".zip", ".eml"})


if __name__ == "__main__":
    unittest.main()
