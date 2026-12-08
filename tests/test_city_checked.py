"""最近核对 (build/city_checked.py, data/manual/city_checked.csv, tools/city_checked.py): a date appears only where the CSV holds it
for the batch that still supplies the city's newest record; it travels page -> data file; no city gets a date from anywhere else."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import city_checked as cc

CIV = Path(__file__).resolve().parent.parent
WEB = CIV / "web"
sys.path.insert(0, str(CIV / "tools"))
import city_checked as tool  # noqa: E402

MUNICIPALITIES = ("110000", "120000", "310000", "500000")


def write(d: Path, text: str) -> Path:
    p = d / "c.csv"
    p.write_text("# comment\ncode,checked_on,batch\n" + text, encoding="utf-8")
    return p


class ReadTest(unittest.TestCase):
    def test_bad_rows_raise(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for text in ("12345,2026-12-07,a.csv\n", "110000,2026-12-7,a.csv\n", "110000,2026-12-07,\n",
                         "110000,2026-12-07,a.csv\n110000,2026-12-06,a.csv\n"):
                with self.assertRaises(ValueError, msg=text):
                    cc.read(write(d, text))

    def test_effective_drops_a_row_whose_batch_no_longer_supplies_the_city(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(Path(d), "370800,2026-12-05,old.csv\n370100,2026-12-06,new.csv\n")
            self.assertEqual(cc.effective(p, {"370800": "newer.csv", "370100": "new.csv"}), {"370100": "2026-12-06"})

    def test_oldest_needs_every_city(self):
        ch = {"1": "2026-12-07", "2": "2026-12-05"}
        self.assertEqual(cc.oldest(["1", "2"], ch), "2026-12-05")
        self.assertIsNone(cc.oldest(["1", "2", "3"], ch))
        self.assertIsNone(cc.oldest([], ch))


class ShippedCsvTest(unittest.TestCase):
    def test_every_row_is_a_real_city_and_a_real_batch(self):
        rows = cc.read()
        codes = {c["code"] for c in json.loads((WEB / "data" / "cities.json").read_text(encoding="utf-8"))}
        for code, (date, batch) in rows.items():
            self.assertIn(code, codes)
            self.assertTrue((CIV / "data" / "manual" / batch).is_file(), batch)
            self.assertTrue("2026-12-01" <= date <= "2026-12-31", f"{code}: {date}")  # nothing before the project's first re-read
        self.assertEqual(set(MUNICIPALITIES) & set(rows), set(MUNICIPALITIES))  # since 8 Dec 2026 the four 直辖市 have a city-economy row (web_city_latest_muni_2025.csv) and a date

    def test_no_city_gets_a_date_the_csv_does_not_hold(self):
        eff = cc.effective()
        rows = cc.read()
        self.assertTrue(eff)
        for code, date in eff.items():
            self.assertEqual(rows[code][0], date)
        for f in sorted((WEB / "data" / "c").glob("[0-9]*.json")):
            doc = json.loads(f.read_text(encoding="utf-8"))
            self.assertEqual(doc.get("checked_on"), eff.get(f.stem), f.stem)
            page = (WEB / "c" / f.stem / "index.html").read_text(encoding="utf-8")
            shown = re.search(r"最近核对 (\d{4}-\d{2}-\d{2})", page)
            self.assertEqual(shown.group(1) if shown else None, eff.get(f.stem), f.stem)

    def test_municipalities_are_dated_like_any_city(self):
        for code in MUNICIPALITIES:
            page = (WEB / "c" / code / "index.html").read_text(encoding="utf-8")
            self.assertRegex(page, r"最近核对 \d{4}-\d{2}-\d{2}")
            self.assertIn("checked_on", (WEB / "data" / "c" / f"{code}.json").read_text(encoding="utf-8"))


class AddToolTest(unittest.TestCase):
    def test_add_writes_the_batch_and_replaces_an_older_row(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(Path(d), "370800,2026-12-05,old.csv\n370100,2026-12-06,keep.csv\n")
            with mock.patch.object(cc, "CHECKED", p), mock.patch.object(cc, "current_sources", lambda latest=None: {"370800": "new.csv", "370100": "keep.csv", "440600": "new.csv"}):
                self.assertEqual(tool.add("new.csv", "2026-12-08", "HANDOFF 8 Dec"), 2)
                rows = cc.read(p)
            self.assertEqual(rows["370800"], ("2026-12-08", "new.csv"))
            self.assertEqual(rows["440600"], ("2026-12-08", "new.csv"))
            self.assertEqual(rows["370100"], ("2026-12-06", "keep.csv"))
            self.assertIn("# new.csv: HANDOFF 8 Dec", p.read_text(encoding="utf-8"))

    def test_add_refuses_a_batch_that_supplies_no_city(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(Path(d), "")
            with mock.patch.object(cc, "CHECKED", p), mock.patch.object(cc, "current_sources", lambda latest=None: {"370800": "x.csv"}):
                with self.assertRaises(SystemExit):
                    tool.add("nothing.csv", "2026-12-08")


if __name__ == "__main__":
    unittest.main()
