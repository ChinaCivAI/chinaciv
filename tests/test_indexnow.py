"""tools/indexnow.py: payloads are built offline; nothing is posted unless --post."""

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CIV = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CIV / "tools"))
import indexnow as ix  # noqa: E402

KEY = "0123456789abcdef0123456789abcdef"
SITEMAP = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           '  <url><loc>https://chinaciv.ai/</loc><lastmod>2026-12-07</lastmod></url>\n'
           '  <url><loc>https://chinaciv.ai/c/440600/</loc><lastmod>2026-12-07</lastmod></url>\n'
           '  <url><loc>https://chinaciv.ai/c/370100/?a=1&amp;b=2</loc><lastmod>2026-12-06</lastmod></url>\n</urlset>\n')


class IndexNowTest(unittest.TestCase):
    def export(self, d: Path, sitemap=SITEMAP, key=KEY):
        (d / "sitemap.xml").write_text(sitemap, encoding="utf-8")
        (d / f"{key}.txt").write_text(key, encoding="utf-8")
        (d / "robots.txt").write_text("User-agent: *\n", encoding="utf-8")
        return d

    def test_payload_shape(self):
        with tempfile.TemporaryDirectory() as d:
            out = self.export(Path(d))
            new = ix.read_sitemap(out / "sitemap.xml")
            self.assertEqual(new["https://chinaciv.ai/c/370100/?a=1&b=2"], "2026-12-06")  # entities are unescaped
            body, = ix.payloads("https://chinaciv.ai/", ix.find_key(out), ix.changed(new, None))
            self.assertEqual(body["host"], "chinaciv.ai")
            self.assertEqual(body["key"], KEY)
            self.assertEqual(body["keyLocation"], f"https://chinaciv.ai/{KEY}.txt")
            self.assertEqual(len(body["urlList"]), 3)

    def test_only_changed_urls(self):
        old = {"https://chinaciv.ai/": "2026-12-07", "https://chinaciv.ai/c/440600/": "2026-12-05"}
        new = {"https://chinaciv.ai/": "2026-12-07", "https://chinaciv.ai/c/440600/": "2026-12-07", "https://chinaciv.ai/c/1/": "2026-12-07"}
        self.assertEqual(ix.changed(new, old), ["https://chinaciv.ai/c/440600/", "https://chinaciv.ai/c/1/"])
        self.assertEqual(len(ix.changed(new, None)), 3)

    def test_chunks_and_host_check(self):
        urls = [f"https://chinaciv.ai/c/{i}/" for i in range(ix.MAX_URLS + 5)]
        bodies = ix.payloads("https://chinaciv.ai", KEY, urls)
        self.assertEqual([len(b["urlList"]) for b in bodies], [ix.MAX_URLS, 5])
        with self.assertRaises(ValueError):
            ix.payloads("https://chinaciv.ai", KEY, ["https://other.example/x"])

    def test_key_file_must_hold_its_own_name(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / f"{KEY}.txt").write_text("something else", encoding="utf-8")
            with self.assertRaises(ValueError):
                ix.find_key(d)

    def test_dry_run_sends_nothing(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ix, "post", side_effect=AssertionError("posted")):
            out = self.export(Path(d))
            self.assertEqual(ix.main([str(out)]), 0)

    def test_the_shipped_key_file_is_valid(self):
        keys = [p for p in (CIV / "web").glob("*.txt") if re.fullmatch(r"[0-9a-f]{32}", p.stem)]
        self.assertEqual(len(keys), 1)
        self.assertEqual(keys[0].read_text(encoding="utf-8"), keys[0].stem)


if __name__ == "__main__":
    unittest.main()
