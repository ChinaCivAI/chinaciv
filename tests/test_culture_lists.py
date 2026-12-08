"""The three culture lists (build/culture_lists.py, sources/cn_culture_lists.py): 名城, 世界遗产, 国家 5A 级旅游景区."""

import csv
import hashlib
import json
import unittest

from pipeline import check
from pipeline.build import culture_lists as cl
from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.sources import SOURCES

IN = ROOT.parent / "incoming" / "web-v3" / "culture-lists"
# the copies in data/manual/ (the verified files with the two corrections, see the module docstring)
PINNED = {
    cl.FAMOUS_PATH: "1317dde9552cadee5abb43405f52eeabec032e904274aa6e99f40dbd82fb833c",
    cl.HERITAGE_PATH: "9b493de072679459263e6386c099f8dfff7aa94d0e32745c41cd2b656876eaf2",
    cl.SCENIC_PATH: "312a9e73baabda6503175884c57df702e5ca8529fbccf0bc47cf0cea21faef00",
}


def cities():
    return json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))


def by_code():
    return {c["code"]: c for c in cities()}


class FilesTest(unittest.TestCase):
    def test_pinned(self):
        for path, want in PINNED.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), want, path.name)

    def test_only_two_corrections_against_the_verified_files(self):
        if not IN.exists():
            self.skipTest("incoming/ is not here")
        for mine, theirs, changed in ((cl.FAMOUS_PATH, "famous_cities.csv", {"寿县"}),
                                      (cl.HERITAGE_PATH, "world_heritage.csv", set()),
                                      (cl.SCENIC_PATH, "scenic_5a.csv", {"兵团十师185团白沙湖景区（阿勒泰地区）"})):
            with open(mine, encoding="utf-8-sig") as f1, open(IN / theirs, encoding="utf-8-sig") as f2:
                a, b = list(csv.reader(f1)), list(csv.reader(f2))
            self.assertEqual(len(a), len(b))
            self.assertEqual({x[0] for x, y in zip(a, b) if x != y}, changed)

    def test_row_counts(self):
        self.assertEqual((len(cl.read_famous()), len(cl.read_heritage()), len(cl.read_scenic())), (147, 61, 359))
        self.assertEqual(sum(1 for d in cl.read_famous() if d["是否县级单位"] == "是"), 50)
        self.assertEqual(len(cl.placed_heritage(cl.read_heritage())), 34)
        self.assertEqual(sum(1 for d in cl.read_scenic() if d["地级代码"]), 348)


class CorrectionsTest(unittest.TestCase):
    def test_shouxian_is_under_huainan_not_liuan(self):
        row = [d for d in cl.read_famous() if d["名城名称"] == "寿县"][0]
        self.assertEqual((row["地级代码"], row["地级名称"]), ("340400", "淮南市"))
        c = by_code()
        self.assertEqual([e["name"] for e in c["340400"]["culture_lists"]["famous_within"]], ["寿县"])
        self.assertIsNone(c["340400"]["culture_lists"]["famous_city"])
        self.assertTrue(all(e["name"] != "寿县" for e in (c["341500"]["culture_lists"] or {}).get("famous_within", [])))

    def test_the_185_regiment_row_is_placed_nowhere(self):
        row = [d for d in cl.read_scenic() if d["景区名称"].startswith("兵团十师185团")][0]
        self.assertEqual((row["地级代码"], row["地级名称"]), ("", ""))
        for c in cities():
            names = [i["name"] for i in ((c["culture_lists"] or {}).get("scenic_5a") or {"items": []})["items"]]
            self.assertFalse(any("185团" in n for n in names), c["name"])
        self.assertEqual(sum(bool(d["地级代码"]) for d in cl.read_scenic()), 348)


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codes = set(by_code())
        cls.built = cl.build_culture_lists(cl.read_famous(), cl.read_heritage(), cl.read_scenic(), cls.codes)

    def test_a_county_row_never_makes_its_prefecture_a_famous_city(self):
        jining = self.built["370800"]
        self.assertIsNone(jining["famous_city"])
        self.assertEqual([e["name"] for e in jining["famous_within"]], ["曲阜", "邹城"])
        for code, rec in self.built.items():
            if rec["famous_city"]:
                rows = [d for d in cl.read_famous() if d["地级代码"] == code and d["名城名称"] == rec["famous_city"]["name"]]
                self.assertEqual([d["是否县级单位"] for d in rows], ["否"], code)
        # 酒泉 (敦煌), 十堰 (no 名城 row) and 凉山 (会理): only within, or nothing
        self.assertIsNone(self.built["620900"]["famous_city"])
        self.assertEqual([e["name"] for e in self.built["620900"]["famous_within"]], ["敦煌"])
        self.assertIsNone(self.built["513400"]["famous_city"])

    def test_municipalities_and_a_prefecture_with_both(self):
        self.assertEqual(self.built["110000"]["famous_city"]["name"], "北京")
        self.assertEqual(len(self.built["110000"]["world_heritage"]), 4)  # 周口店, 颐和园, 天坛, 中轴线
        self.assertEqual(self.built["500000"]["famous_city"]["name"], "重庆")
        self.assertEqual(self.built["460100"]["famous_city"]["name"], "海口")
        self.assertEqual([e["name"] for e in self.built["460100"]["famous_within"]], ["琼山"])

    def test_famous_batch_and_notice_as_printed(self):
        e = self.built["654000"]["famous_within"]
        self.assertEqual([x["name"] for x in e], ["特克斯县", "伊宁"])
        self.assertEqual(e[0]["doc_no"], "国函〔2007〕45号")
        self.assertEqual(e[0]["batch"], "增补(国务院批复成文日期2007年05月06日)")
        self.assertTrue(e[0]["url"].startswith("https://www.gov.cn/"))
        self.assertIsNone(self.built["110000"]["famous_city"]["doc_no"])
        self.assertEqual(self.built["110000"]["famous_city"]["batch"], "第一批")

    def test_heritage_only_the_34_coded_chinese_named_rows(self):
        n = sum(len(r["world_heritage"]) for r in self.built.values())
        self.assertEqual(n, 34)
        coded = {(d["名称"], d["地级代码"]) for d in cl.read_heritage() if d["地级代码"]}
        served = {(w["name"], code) for code, r in self.built.items() for w in r["world_heritage"]}
        self.assertEqual(coded, served)
        self.assertEqual({w["year"] for r in self.built.values() for w in r["world_heritage"] if w["name"].startswith("苏州")}, {"1997, 2000"})

    def test_natural_site_english_names_are_shown_nowhere(self):
        english = [d["名称"] for d in cl.read_heritage() if not cl.CJK.search(d["名称"])]
        self.assertEqual(len(english), 15)
        text = json.dumps(self.built, ensure_ascii=False) + (WEB_DATA / "cities.json").read_text(encoding="utf-8")
        for name in english:
            self.assertNotIn(name, text)
        # even with a code, an English-only name is not placed
        rows = [dict(d, 地级代码="610100") for d in cl.read_heritage() if not cl.CJK.search(d["名称"])]
        self.assertEqual(cl.placed_heritage(rows), [])

    def test_blank_code_rows_are_unplaced(self):
        blank = [d for d in cl.read_heritage() if not d["地级代码"]]
        self.assertEqual(len(blank), 27)
        served = {w["name"] for r in self.built.values() for w in r["world_heritage"]}
        for d in blank:
            self.assertNotIn(d["名称"], served, d["名称"])  # 长城, 大运河, 武夷山…
        text = json.dumps(self.built, ensure_ascii=False)
        scenic_blank = [d["景区名称"] for d in cl.read_scenic() if not d["地级代码"]]
        self.assertEqual(len(scenic_blank), 11)
        for n in scenic_blank:
            self.assertNotIn(n, text)

    def test_5a_counts_and_absence(self):
        xian = self.built["610100"]["scenic_5a"]
        want = [d for d in cl.read_scenic() if d["地级代码"] == "610100"]
        self.assertEqual(xian["count"], len(want))
        self.assertEqual([i["name"] for i in xian["items"]], [d["景区名称"] for d in want])
        self.assertEqual(self.built["110000"]["scenic_5a"]["count"], 9)
        for rec in self.built.values():
            if rec["scenic_5a"] is not None:
                self.assertGreaterEqual(rec["scenic_5a"]["count"], 1)
                self.assertEqual(rec["scenic_5a"]["count"], len(rec["scenic_5a"]["items"]))

    def test_every_code_is_on_the_map_and_unknown_codes_are_refused(self):
        self.assertTrue(set(self.built) <= self.codes)
        with self.assertRaises(ValueError):
            cl.build_culture_lists(cl.read_famous(), cl.read_heritage(), cl.read_scenic(), self.codes - {"370800"})

    def test_no_empty_record_and_no_working_path(self):
        for code, r in self.built.items():
            self.assertTrue(r["famous_city"] or r["famous_within"] or r["world_heritage"] or r["scenic_5a"], code)
        text = json.dumps(self.built, ensure_ascii=False)
        for bad in cl.FORBIDDEN:
            self.assertNotIn(bad, text)


class ServedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = by_code()

    def test_counts_served(self):
        n = cl.counts(list(self.c.values()))
        self.assertEqual(n, {"cities": 246, "famous_city": 97, "famous_within": 44, "world_heritage": 29, "scenic_5a": 214})

    def test_the_five_cities(self):
        self.assertEqual([e["name"] for e in self.c["370800"]["culture_lists"]["famous_within"]], ["曲阜", "邹城"])
        self.assertEqual(self.c["340400"]["culture_lists"]["famous_within"][0]["name"], "寿县")
        self.assertEqual(self.c["610100"]["culture_lists"]["famous_city"]["name"], "西安")
        self.assertIsNone(self.c["370800"]["culture_lists"]["famous_city"])

    def test_a_city_with_nothing_is_null(self):
        nothing = [c for c in self.c.values() if not c["culture_lists"]]
        self.assertEqual(len(nothing) + 246, len(self.c))

    def test_builder_check_passes(self):
        out = cl.check(WEB_DATA)
        self.assertEqual([lvl for lvl, _ in out], ["PASS", "PASS"], out)

    def test_builder_check_fails_when_a_county_row_is_served_as_the_prefecture(self):
        import shutil
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            data = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
            for c in data:
                if c["code"] == "370800":
                    c["culture_lists"]["famous_city"] = dict(c["culture_lists"]["famous_within"][0])
            Path(d, "cities.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            out = cl.check(Path(d))
            self.assertEqual(out[0][0], "FAIL")

    def test_shape_check_in_check_py(self):
        r = check.Report()
        good = {"famous_city": None, "famous_within": [], "world_heritage": [], "scenic_5a": {"count": 1, "items": [{"name": "x", "year": "2024年"}]}}
        check._check_city_culture_lists(r, "c", {"culture_lists": good})
        self.assertEqual(r.count("FAIL"), 0)
        for bad in ({**good, "scenic_5a": {"count": 0, "items": []}}, {**good, "scenic_5a": None}, {"famous_city": None}):
            r = check.Report()
            check._check_city_culture_lists(r, "c", {"culture_lists": bad})
            self.assertGreater(r.count("FAIL"), 0, bad)


class SourcesTest(unittest.TestCase):
    def test_registered_with_links_and_hashes(self):
        src = {s.id: s for s in SOURCES}
        for sid, path, home in (("cn_famous_cities", cl.FAMOUS_PATH, cl.LINK_FAMOUS), ("cn_world_heritage", cl.HERITAGE_PATH, cl.LINK_HERITAGE),
                                ("cn_scenic_5a", cl.SCENIC_PATH, cl.LINK_5A)):
            s = src[sid]
            self.assertEqual(s.info.homepage, home)
            self.assertEqual(s.local_files()[0]["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            for bad in cl.FORBIDDEN:
                self.assertNotIn(bad, s.info.description)
        self.assertIn("没有对应到单一地级行政区", src["cn_world_heritage"].info.description)

    def test_the_screen_text_matches_the_files(self):
        js = (ROOT / "web" / "js" / "ui" / "cultureLists.js").read_text(encoding="utf-8")
        n = len(cl.read_heritage())
        placed = len(cl.placed_heritage(cl.read_heritage()))
        self.assertIn(f"共 {n} 项，其中 {n - placed} 项跨地或未能对应到单一地级市，未标注", js)
        for u in (cl.LINK_FAMOUS, cl.LINK_5A, cl.LINK_HERITAGE):
            self.assertIn(u, js)

    def test_nothing_under_web_shows_a_working_path(self):
        import re
        bad = re.compile(r"qwen-agent|/home/user|refs/v[0-9]|incoming/")
        for p in (ROOT / "web").rglob("*"):
            if p.is_file() and p.suffix in {".js", ".json", ".html", ".css", ".mjs"}:
                self.assertIsNone(bad.search(p.read_text(encoding="utf-8", errors="ignore")), str(p))


if __name__ == "__main__":
    unittest.main()
