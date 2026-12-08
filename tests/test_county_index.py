"""web/data/county_index.json: county -> prefecture hints for the search, only for counties the repo's own table names."""
import csv
import json
import unittest
from pathlib import Path

from pipeline.build import county_index

ROOT = Path(__file__).resolve().parents[1]


class CountyIndexTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cities = json.loads((ROOT / "web/data/cities.json").read_text(encoding="utf-8"))
        cls.rows = county_index.rows(cls.cities)

    def test_rows_come_only_from_the_source_table(self):
        with open(county_index.SOURCE_CSV, encoding="utf-8-sig", newline="") as f:
            table = {(r["县区名称"], r["所属地级市"]) for r in csv.DictReader(f)}
        by_id = {c["id"]: c["name_full"] for c in self.cities}
        self.assertEqual({(n, by_id[i]) for n, i in self.rows}, table)

    def test_known_county_maps_and_unlisted_ones_are_absent(self):
        d = dict(self.rows)
        by_name = {c["name_full"]: c["id"] for c in self.cities}
        self.assertEqual(d["乐昌市"], by_name["韶关市"])
        for unlisted in ("昆山市", "义乌市", "邳州市"):  # no table in the repo names their prefecture: never guessed
            self.assertNotIn(unlisted, d)

    def test_written_file_matches_the_builder(self):
        data = json.loads((ROOT / "web/data/county_index.json").read_text(encoding="utf-8"))
        self.assertEqual(data["rows"], self.rows)

    def test_unknown_prefecture_raises(self):
        bad = ROOT / "tests" / "__pycache__" / "bad_county.csv"
        bad.write_text("县级代码,所属地级市,县区名称\n1,不存在市,某县\n", encoding="utf-8")
        try:
            with self.assertRaises(ValueError):
                county_index.rows(self.cities, bad)
        finally:
            bad.unlink()


if __name__ == "__main__":
    unittest.main()
