"""2020 census 人口结构 per city: the reader (strings as printed, blanks stay None), the one edited clause, the join on the
code, the built cities.json, the source entry and the builder check."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import city_census_people as P
from pipeline.core.paths import ROOT, WEB_DATA

IN = ROOT.parent / "incoming" / "web-v5" / "census-people" / "prefecture_census_people.csv"
OLD = "PDF文字层错位，百分数用-raw文字重组，需与版面核对"
NEW = "百分数已对照公报版面图片核对"


def csv_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.reader(f))


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blocks = P.read_census_people()
        cls.rows = {r[0]: r for r in csv_rows(P.PATH)[1:]}

    def test_146_rows_ten_provinces(self):
        self.assertEqual(len(self.blocks), 146)
        self.assertEqual(len({r[2] for r in self.rows.values()}), 10)

    def test_figures_are_the_printed_strings(self):
        self.assertEqual(self.blocks["320100"]["age_65_plus"], "13.70")  # trailing zero kept
        self.assertEqual(self.blocks["210100"]["age_0_14"], "11.4")  # short form kept
        self.assertEqual(self.blocks["430100"]["urban_pop"], "8300000")
        self.assertEqual(self.blocks["130100"]["sex_ratio"], "100.60")
        for code, b in self.blocks.items():
            for col, key in P.FIGURES.items():
                self.assertEqual(b[key], self.rows[code][P.HEADER.index(col)] or None, (code, key))
                self.assertTrue(b[key] is None or isinstance(b[key], str))

    def test_blank_cells_are_none_not_zero(self):
        b = self.blocks["450100"]  # 广西: education only
        self.assertEqual([k for k in P.FIGURES.values() if b[k]], ["college_per_100k"])
        self.assertIsNone(b["age_0_14"])
        self.assertIsNone(self.blocks["130100"]["urban_share"])

    def test_only_hunan_has_urban_figures(self):
        have = {self.rows[c][2] for c, b in self.blocks.items() if b["urban_share"] or b["urban_pop"]}
        self.assertEqual(have, {"湖南省"})

    def test_links_and_basis(self):
        b = self.blocks["130100"]
        self.assertEqual(len(b["source_urls"]), 4)
        self.assertEqual(b["source_url"], b["source_urls"][0])
        self.assertTrue(all(u.startswith("https://") for u in b["source_urls"]))
        self.assertIn(NEW, b["basis"])
        self.assertNotIn("-raw", json.dumps(self.blocks, ensure_ascii=False))
        for bad in P.FORBIDDEN:
            self.assertNotIn(bad, json.dumps(self.blocks, ensure_ascii=False))

    def test_only_the_hebei_clause_differs_from_the_delivered_file(self):
        if not IN.exists():
            self.skipTest("delivered file not present")
        a, b = csv_rows(IN), csv_rows(P.PATH)
        self.assertEqual(len(a), len(b))
        diffs = [(i, j) for i, (x, y) in enumerate(zip(a, b)) for j, (p, q) in enumerate(zip(x, y)) if p != q]
        self.assertEqual(len(diffs), 11)
        for i, j in diffs:
            self.assertEqual(a[i][2], "河北省")
            self.assertEqual(j, P.HEADER.index("口径"))
            self.assertEqual(a[i][j].replace(OLD, NEW), b[i][j])

    def _read(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            p.write_text(text, encoding="utf-8")
            return P.read_census_people(p)

    def test_malformed_cells_fail(self):
        head = ",".join(P.HEADER)
        good = "130100,石家庄,河北省,19.48,62.48,18.04,12.52,,,,20739,100.60,公报,https://x.cn/a,口径"
        with self.assertRaises(ValueError):  # wrong row count
            self._read(head + "\n" + good + "\n")
        for bad in ("19.4.8", "-1", "abc", "0"):
            with self.assertRaises(ValueError, msg=bad):
                self._read_one(head, good.replace("19.48", bad))

    def _read_one(self, head, row):
        # the row-count check comes last, so a malformed cell is reported before it
        try:
            self._read(head + "\n" + row + "\n")
        except ValueError as e:
            if "expected 146 rows" in str(e):
                self.fail("the malformed cell was not rejected")
            raise


class Join(unittest.TestCase):
    def test_join_is_on_the_code_and_unmatched_codes_are_returned(self):
        cities = [{"code": "430100", "name_full": "长沙市"}, {"code": "999999", "name_full": "别处"}]
        blocks = {"430100": {"name_in_table": "长沙", "age_0_14": "16.64"}, "111111": {"name_in_table": "长沙"}}
        self.assertEqual(P.attach_census_people(cities, blocks), ["111111"])
        self.assertEqual(cities[0]["census_people"], {"age_0_14": "16.64"})
        self.assertNotIn("census_people", cities[1])

    def test_a_short_name_that_does_not_start_the_full_name_is_an_error(self):
        with self.assertRaises(RuntimeError):
            P.attach_census_people([{"code": "430100", "name_full": "长沙市"}], {"430100": {"name_in_table": "株洲"}})


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))

    def test_146_cities_carry_the_block_and_nothing_else_does(self):
        have = [c for c in self.cities if c["census_people"]]
        self.assertEqual(len(have), 146)
        for c in self.cities:
            if c["figures_from"] == "province" or not c["id"].startswith("cn"):
                self.assertIsNone(c["census_people"], c["name"])

    def test_served_blocks_equal_the_file(self):
        self.assertEqual([lvl for lvl, _ in P.check(WEB_DATA)], ["PASS"])

    def test_source_is_registered_with_its_file(self):
        src = {s["id"]: s for s in json.loads((WEB_DATA / "sources.json").read_text(encoding="utf-8"))}
        s = src["cn_city_census_people_2020"]
        self.assertEqual(s["files"][0]["file"], "data/manual/web_city_census_people_v1.csv")
        for bad in P.FORBIDDEN:
            self.assertNotIn(bad, json.dumps(s, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
