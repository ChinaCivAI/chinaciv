"""Update log (build/updates_page.py): newest first, grouped by date, html escaping, banned words and a missing date stop
the build, and the shipped changelog.csv is clean."""

import tempfile
import unittest
from pathlib import Path

from pipeline.build import updates_page as up

CIV = Path(__file__).resolve().parent.parent
HEAD = "date,version,summary_zh\n"


class UpdatesPageTest(unittest.TestCase):
    def build(self, csv_text: str) -> str:
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "web").mkdir()
            (d / "web" / "index.html").write_text('<link rel="canonical" href="https://example.test/">', encoding="utf-8")
            c = d / "changelog.csv"
            c.write_text(HEAD + csv_text, encoding="utf-8")
            up.build(c, d / "web", "https://example.test")
            return (d / "web" / "updates" / "index.html").read_text(encoding="utf-8")

    def test_newest_first_and_grouped(self):
        text = self.build("2026-12-05,v1,甲\n2026-12-07,v3,丙\n2026-12-05,v2,乙\n2026-12-06,,丁\n")
        pos = [text.index(f"<h2>{d}</h2>") for d in ("2026-12-07", "2026-12-06", "2026-12-05")]
        self.assertEqual(pos, sorted(pos))
        self.assertEqual(text.count("<h2>2026-12-05</h2>"), 1)
        self.assertLess(text.index("乙"), text.index("甲"))  # within a date the later row first
        self.assertIn(up.TITLE, text)
        self.assertIn(up.LEAD, text)
        self.assertIn('<meta name="robots" content="noindex, nofollow">', text)
        self.assertIn('href="/"', text)

    def test_escapes_html(self):
        text = self.build('2026-12-05,v1,"<script>x</script> & ""q"""\n')
        self.assertNotIn("<script>", text)
        self.assertIn("&lt;script&gt;", text)
        self.assertIn("&amp;", text)

    def test_banned_words_raise(self):
        for w in ("Qwen", "KIMI", "claude", "Vercel", "CloudFlare"):
            with self.subTest(w=w), self.assertRaises(ValueError):
                self.build(f"2026-12-05,v1,新增数据 {w}\n")

    def test_missing_date_raises(self):
        with self.assertRaises(ValueError):
            self.build(",v1,新增数据\n")

    def test_missing_summary_raises(self):
        with self.assertRaises(ValueError):
            self.build("2026-12-05,v1,\n")

    def test_shipped_changelog_is_clean(self):
        rows = up.read_rows(CIV / "data" / "manual" / "changelog.csv")
        self.assertTrue(rows)
        for r in rows:
            self.assertLess(len(r["summary"]), 60, r)


if __name__ == "__main__":
    unittest.main()


class FeedTest(unittest.TestCase):
    """The Atom feed: one entry per date, the page links it, and no invented old values."""

    def build(self, csv_text: str):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "web").mkdir()
            (d / "web" / "index.html").write_text('<link rel="canonical" href="https://example.test/">', encoding="utf-8")
            c = d / "changelog.csv"
            c.write_text(HEAD + csv_text, encoding="utf-8")
            up.build(c, d / "web", "https://example.test")
            return ((d / "web" / "updates" / "index.html").read_text(encoding="utf-8"),
                    (d / "web" / "updates" / "feed.xml").read_text(encoding="utf-8"))

    def test_feed_parses_with_one_entry_per_date_and_page_links_it(self):
        import xml.etree.ElementTree as ET
        page, feed = self.build("2026-12-05,v1,甲\n2026-12-07,v3,丙\n2026-12-05,v2,乙\n")
        root = ET.fromstring(feed)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entries = root.findall("a:entry", ns)
        self.assertEqual(len(entries), 2)
        ids = [e.find("a:id", ns).text for e in entries]
        self.assertEqual(len(set(ids)), 2)
        self.assertTrue(all(i.startswith("tag:") for i in ids))
        self.assertIn("/updates/feed.xml", page)
        self.assertIn('rel="alternate" type="application/atom+xml"', page)

    def test_city_lines_never_show_an_old_value(self):
        page, _ = self.build("2026-12-05,v1,甲\n")
        self.assertNotIn("→", page)

    def test_shipped_city_lines_have_a_source_link_and_no_arrow(self):
        text = (CIV / "web" / "updates" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("→", text)
        self.assertGreater(text.count('rel="noopener'), 100)


class CountsTest(unittest.TestCase):
    def test_a_dates_earlier_count_is_dropped_and_the_last_kept(self):
        rows = [{"date": "2026-12-07", "version": "", "summary": "有经济数据的城市增至 324 个，其中 266 个", "order": 1},
                {"date": "2026-12-07", "version": "", "summary": "其他", "order": 2},
                {"date": "2026-12-07", "version": "", "summary": "有经济数据的城市增至 311 个，其中 174 个", "order": 3}]
        text = " ".join(r["summary"] for _, g in up.grouped(rows) for r in g)
        self.assertIn("324", text)
        self.assertNotIn("311", text)
        self.assertIn("其他", text)

    def test_latest_dates_count_equals_the_current_data(self):
        import json
        rows = up.read_rows(CIV / "data" / "manual" / "changelog.csv")
        latest = max(r["date"] for r in rows)
        counts = [r["summary"] for _, g in up.grouped(rows) for r in g if r["date"] == latest and up.COUNT_RE.search(r["summary"])]
        self.assertEqual(len(counts), 1)
        econ = [c["city_economy"] for c in json.loads((CIV / "web" / "data" / "cities.json").read_text(encoding="utf-8")) if c.get("city_economy")]
        n, lead = len(econ), sum(1 for e in econ if e["year"] == 2025)
        self.assertIn(f"增至 {n} 个，其中 {lead} 个首行为 2025", counts[0])
