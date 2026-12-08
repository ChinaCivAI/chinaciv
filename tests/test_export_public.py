"""The public export drops dev files and adds the no-index files."""
import tempfile
import unittest
from pathlib import Path

from tools.export_public import build, cache_headers, prune_unreferenced_images


class ExportPublicTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "out"
        cls.code = build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_build_ok(self):
        self.assertEqual(self.code, 0)

    def test_dev_and_tests_absent(self):
        self.assertFalse((self.out / "dev").exists())
        self.assertFalse((self.out / "og-image.png").exists())
        self.assertEqual(list(self.out.rglob("*.test.mjs")), [])

    def test_added_files(self):
        self.assertIn("Disallow: /", (self.out / "robots.txt").read_text())
        self.assertIn("X-Robots-Tag", (self.out / "vercel.json").read_text())

    def test_index_noindex(self):
        self.assertIn('<meta name="robots" content="noindex, nofollow">', (self.out / "index.html").read_text())

    def test_data(self):
        self.assertTrue((self.out / "data" / "cities.json").exists())

    def test_unreferenced_images_left_out(self):
        # the parked opening's pictures are named only by css/opening.css, which index.html does not link
        self.assertFalse((self.out / "img" / "opening-wide.jpg").exists())
        self.assertFalse((self.out / "img" / "opening-tall.jpg").exists())
        self.assertTrue((self.out / "img" / "share.jpg").exists())

    def test_prune_keeps_named_images_only(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "img").mkdir()
            (out / "css").mkdir()
            (out / "js").mkdir()
            for n in ("a.jpg", "b.jpg", "c.jpg", "d.jpg"):
                (out / "img" / n).write_bytes(b"x")
            (out / "index.html").write_text('<link rel="stylesheet" href="css/s.css"><meta content="https://x/img/a.jpg">')
            (out / "css" / "s.css").write_text('.x{background:url("../img/b.jpg")}')
            (out / "css" / "parked.css").write_text('.y{background:url("../img/d.jpg")}')
            (out / "js" / "m.js").write_text('const p = "img/c.jpg";')
            (out / "other.txt").write_text("d.jpg")
            self.assertEqual(prune_unreferenced_images(out), ["img/d.jpg"])
            self.assertEqual(sorted(p.name for p in (out / "img").iterdir()), ["a.jpg", "b.jpg", "c.jpg"])

    def test_cache_headers_follow_versioning(self):
        h = (self.out / "_headers").read_text()
        imm = "Cache-Control: public, max-age=31536000, immutable"
        short = "Cache-Control: public, max-age=3600, stale-while-revalidate=86400"
        self.assertIn("X-Content-Type-Options: nosniff", h)  # the existing lines stay
        # every script and stylesheet address carries ?v=, so js/ and css/ may be immutable ...
        self.assertIn(f"/js/*\n  {imm}", h)
        self.assertIn(f"/css/*\n  {imm}", h)
        # ... images, data and the root icons are named without a version
        for path in ("/img/*", "/data/*", "/favicon.ico", "/apple-touch-icon.png"):
            self.assertIn(f"{path}\n  {short}", h)
        self.assertNotRegex(h, r"(?m)^/\*\n  Cache-Control")  # HTML keeps the default revalidation
        self.assertEqual(h.count(imm), 2)

    def test_unversioned_import_keeps_js_short(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "js").mkdir()
            (out / "css").mkdir()
            (out / "js" / "a.js").write_text('import "./b.js?v=1";\n')
            (out / "js" / "b.js").write_text('import "./c.js";\n')  # no version: a stale c.js could be served for a year
            (out / "js" / "c.js").write_text("")
            (out / "css" / "s.css").write_text("")
            (out / "index.html").write_text('<script type="module" src="js/a.js?v=1"></script><link rel="stylesheet" href="css/s.css?v=1">')
            h = cache_headers(out)
            self.assertIn("/js/*\n  Cache-Control: public, max-age=3600", h)
            self.assertIn("/css/*\n  Cache-Control: public, max-age=31536000, immutable", h)


if __name__ == "__main__":
    unittest.main()
