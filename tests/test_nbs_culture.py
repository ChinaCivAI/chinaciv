"""The 文化 yield and the museum and library province fields (sources/nbs_culture.py, build/china_stats.py)."""

import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path

from pipeline import check
from pipeline.build import china_stats as cs
from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.sources import SOURCES
from pipeline.sources import nbs_culture as nc

INCOMING = ROOT.parent / "incoming" / "web-v3" / "culture-province"
MUNICIPALITIES = ("北京", "天津", "上海", "重庆")


def tables():
    by_id = {s.id: s for s in SOURCES}
    return {sid: by_id[sid].process() for sid in cs.NBS_SOURCES}


def rows():
    return cs.merge_rows(tables())


def years():
    return cs.merge_years(tables())


def figures():
    y = years()
    return {name: cs.province_figures(row, y) for name, row in rows().items()}


def printed(path):
    """{name: row} of a CSV, in the file's own words (全国, 中央 and the provinces by full name)."""
    with open(path, newline="", encoding="utf-8") as f:
        return {r[1]: r for r in list(csv.reader(f))[1:]}


class CultureYield(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fig = figures()

    def test_31_provinces_have_a_culture_value(self):
        self.assertEqual(len(self.fig), 31)
        for name, f in self.fig.items():
            self.assertIsInstance(f["yields"]["culture"], int, name)
            self.assertGreater(f["yields"]["culture"], 0, name)

    def test_pinned_values_read_from_the_csv(self):
        for name, want in {"北京": 391505, "天津": 54006, "河北": 189019, "西藏": 13695, "青海": 16728}.items():
            self.assertEqual(self.fig[name]["yields"]["culture"], want, name)

    def test_the_printed_national_figure_is_not_read_into_any_province_or_derived_from_it(self):
        t = printed(nc.CULTURE_PATH)
        self.assertEqual(t["全国"][3], "5194530")
        self.assertNotIn(5194530, [f["yields"]["culture"] for f in self.fig.values()])
        # the reader keeps the printed 全国 row apart from the provinces
        proc = [s for s in SOURCES if s.id == "nbs_ec5_t1_8"][0].process()
        self.assertEqual(proc["printed_nation"], {"culture_workers": "5194530"})
        self.assertNotIn("全国", proc["rows"])
        # the 31 provinces add up to it exactly (the check also fails if they ever stop doing so)
        self.assertEqual(sum(f["yields"]["culture"] for f in self.fig.values()), 5194530)
        self.assertEqual(cs.total_of(list(self.fig.values()), years())["yields"]["culture"], 5194530)

    def test_yield_metadata(self):
        y = {y["key"]: y for y in cs.YIELDS}["culture"]
        self.assertEqual((y["label"], y["unit"]), ("文化", "workers"))
        self.assertEqual(y["description"], "文化、体育和娱乐业法人单位从业人员数，第五次全国经济普查，标准时点 2023 年 12 月 31 日。只统计法人单位。")
        self.assertEqual(y["source"], "国务院第五次全国经济普查领导小组办公室《中国经济普查年鉴2023》表1-8")
        self.assertIn("从业人员数不包含兼营第二、三产业活动的农、林、牧、渔业法人单位，不包含中国人民银行、金融监管总局、中国证监会、铁路运输部门负责普查的单位", y["scope_note"])
        self.assertIn("综合卷中综合篇和企业篇汇总表，均不包含少量无分组标识的单位数据。", y["scope_note"])
        self.assertTrue(y["link"].startswith("https://www.stats.gov.cn/"))
        self.assertNotIn("无数据", y["description"])

    def test_printed_book_title_matches_the_copy(self):
        t = printed(nc.CULTURE_PATH)
        self.assertIn("《中国经济普查年鉴2023》", t["全国"][11])
        self.assertIn("A1-08.jpg", t["全国"][12])

    def test_no_taiwan_hong_kong_macau_values(self):
        f = cs.province_figures(None, years())
        self.assertIsNone(f["yields"]["culture"])
        for k in ("museum_count", "museum_visits", "library_count", "library_holdings"):
            self.assertIsNone(f[k], k)


class MuseumsAndLibraries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fig = figures()

    def test_pinned_values(self):
        bj, xz = self.fig["北京"], self.fig["西藏"]
        self.assertEqual((bj["museum_count"], bj["museum_visits"], bj["library_count"], bj["library_holdings"]), (69, 2679, 19, 3675))
        self.assertEqual((xz["museum_count"], xz["library_count"], xz["library_holdings"]), (15, 82, 318))

    def test_tibet_visits_stay_zero_as_printed(self):
        self.assertEqual(self.fig["西藏"]["museum_visits"], 0)
        self.assertEqual(printed(nc.MUSEUM_PATH)["西藏自治区"][7], "0")
        self.assertIn("西藏一栏原表印为 0", cs.FIELDS["museum_visits"]["note"])
        others = [n for n, f in self.fig.items() if f["museum_visits"] == 0]
        self.assertEqual(others, ["西藏"])

    def test_blank_cells_stay_null_and_the_central_row_is_not_added(self):
        self.assertIsNone(nc.number(None))
        self.assertEqual(nc.number("0"), 0)
        self.assertEqual(nc.number("651395.1"), 651395.1)
        proc = [s for s in SOURCES if s.id == "nbs_yearbook2024_t23_28"][0].process()
        self.assertEqual(proc["printed_central"], {"museum_count": "5", "museum_visits": "2785"})
        self.assertEqual(proc["printed_nation"], {"museum_count": "4508", "museum_visits": "120045"})
        self.assertEqual(len(proc["rows"]), 31)
        # the 31 provinces plus 中央 reach the printed 机构 total; 中央 is in no province
        self.assertEqual(sum(f["museum_count"] for f in self.fig.values()) + 5, 4508)
        # a blank cell in a copied column is read as None, not 0
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.csv"
            src = nc.MUSEUM_PATH.read_text(encoding="utf-8").splitlines()
            cells = next(csv.reader([src[3]]))  # 河北 in the museum file
            cells[7] = ""
            out = [src[0], src[1], src[2]] + [",".join(f'"{c}"' if "," in c or '"' in c else c for c in cells)] + src[4:]
            p.write_text("\n".join(out) + "\n", encoding="utf-8")
            t = nc.read_table(p, nc.MUSEUM_COLS)
            self.assertIsNone(t["rows"]["北京"]["museum_visits"])

    def test_library_provinces_do_not_add_up_to_the_printed_national_row(self):
        self.assertEqual(sum(f["library_count"] for f in self.fig.values()), 3245)
        self.assertEqual(sum(f["library_holdings"] for f in self.fig.values()), 139186)
        t = printed(nc.LIBRARY_PATH)
        self.assertEqual((t["全国"][2], t["全国"][3]), ("3246", "143609"))
        for k in ("library_count", "library_holdings"):
            note = cs.FIELDS[k]["note"]
            self.assertIn("31 个省的合计与原表印的全国行不相等（公共图书馆 3245 对 3246；总藏量 139186 对 143609），原表没有印出说明。", note)
        self.assertNotIn("国家图书馆", json.dumps(cs.FIELDS, ensure_ascii=False))  # the gap is not attributed

    def test_fields_registered_with_units_as_printed(self):
        self.assertEqual({k: cs.FIELDS[k]["unit"] for k in ("museum_count", "museum_visits", "library_count", "library_holdings")},
                         {"museum_count": "个", "museum_visits": "万人次", "library_count": "个", "library_holdings": "万册件"})
        self.assertEqual(cs.FIELDS["library_count"]["label"], "公共图书馆")

    def test_data_copy_note_corrections(self):
        lib = printed(nc.LIBRARY_PATH)["全国"][5]
        self.assertIn("原表共18列，此处取2列", lib)
        self.assertNotIn("原表另有18列", lib)
        eco = printed(nc.CULTURE_PATH)["全国"][10]
        self.assertIn("少量无分组标识的单位数据", eco)
        self.assertIn("表题为法人单位", eco)
        self.assertNotIn("不含个体经营户", eco)

    def test_copies_differ_from_the_verified_files_only_where_recorded(self):
        # ec5 and library: only the 数据口径 cell (column 10 and 5) of every row changed; museum: no cell changed.
        if not INCOMING.exists():
            self.skipTest("the verified folder is not on this machine")
        pairs = [(nc.CULTURE_PATH, "ec5_1-8_culture_sports_entertainment_employees.csv", 10),
                 (nc.MUSEUM_PATH, "yb2024_23-28_state_museum.csv", None),
                 (nc.LIBRARY_PATH, "yb2024_23-25_public_library.csv", 5)]
        for mine, theirs, basis in pairs:
            a = list(csv.reader(open(mine, encoding="utf-8", newline="")))
            b = list(csv.reader(open(INCOMING / theirs, encoding="utf-8", newline="")))
            self.assertEqual(len(a), len(b), theirs)
            changed = 0
            for ra, rb in zip(a, b):
                self.assertEqual(len(ra), len(rb))
                diff = [i for i, (x, y) in enumerate(zip(ra, rb)) if x != y]
                if diff:
                    changed += 1
                    self.assertEqual(diff, [basis], (theirs, ra[:2]))
            self.assertEqual(changed, 0 if basis is None else 32, theirs)


class Served(unittest.TestCase):
    """The built files (run `python -m pipeline all --offline` first)."""

    @classmethod
    def setUpClass(cls):
        cls.states = json.loads((WEB_DATA / "states.json").read_text(encoding="utf-8"))
        cls.cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        cls.nation = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))

    def test_municipalities_show_the_province_figures(self):
        by_name = {c["name"]: c for c in self.cities if c.get("type") == "直辖市"}
        states = {s["name"]: s for s in self.states}
        self.assertEqual(sorted(by_name), sorted(MUNICIPALITIES))
        for name, c in by_name.items():
            s = states[name]
            self.assertEqual(c["yields"]["culture"], s["yields"]["culture"], name)
            self.assertIsNotNone(c["yields"]["culture"], name)
            for k in ("museum_count", "museum_visits", "library_count", "library_holdings"):
                self.assertEqual(c[k], s[k], (name, k))
                self.assertIsNotNone(c[k], (name, k))

    def test_other_cities_stay_null(self):
        others = [c for c in self.cities if c.get("type") != "直辖市"]
        self.assertGreater(len(others), 300)
        for c in others:
            self.assertIsNone(c["yields"]["culture"], c["name"])
            for k in ("museum_count", "museum_visits", "library_count", "library_holdings"):
                self.assertIsNone(c[k], (c["name"], k))

    def test_nation_block_and_fields(self):
        n = self.nation
        self.assertEqual(n["nation"]["yields"]["culture"], 5194530)
        for k in ("museum_count", "museum_visits", "library_count", "library_holdings"):
            self.assertIn(k, n["fields"])
            self.assertIsNone(n["nation"][k])  # no sum: the printed 全国 rows are not sums of the provinces
        self.assertNotIn("无数据：还没有选定", json.dumps(n, ensure_ascii=False))

    def test_ranks_for_culture(self):
        have = sorted(s["ranks"]["culture"] for s in self.states if s["ranks"]["culture"] is not None)
        self.assertEqual(have, list(range(1, 32)))
        top = next(s for s in self.states if s["ranks"]["culture"] == 1)
        self.assertEqual(top["name"], "广东")

    def test_no_working_paths_in_the_served_files(self):
        for name in ("states.json", "cities.json", "nation.json", "sources.json"):
            text = (WEB_DATA / name).read_text(encoding="utf-8")
            for bad in ("refs/", "/Users/", "incoming/", "qwen-agent"):
                self.assertNotIn(bad, text, (name, bad))


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.states = json.loads((WEB_DATA / "states.json").read_text(encoding="utf-8"))

    def run_check(self, states, paths=None):
        r = check.Report(quiet=True)
        check.check_culture_provinces(r, states, paths)
        return r

    def test_real_data_passes(self):
        r = self.run_check(self.states)
        self.assertFalse(r.failed, r.lines)

    def test_a_changed_value_fails(self):
        st = copy.deepcopy(self.states)
        st[0]["yields"]["culture"] += 1
        self.assertTrue(any("differ from the CSV" in m for lv, m in self.run_check(st).lines if lv == "FAIL"))

    def test_a_zero_where_the_csv_has_none_fails(self):
        st = copy.deepcopy(self.states)
        st[0]["library_count"] = 0
        self.assertTrue(self.run_check(st).failed)

    def test_tibet_zero_is_allowed_because_the_csv_prints_it(self):
        xz = next(s for s in self.states if s["name"] == "西藏")
        self.assertEqual(xz["museum_visits"], 0)
        self.assertFalse(self.run_check(self.states).failed)


if __name__ == "__main__":
    unittest.main()
