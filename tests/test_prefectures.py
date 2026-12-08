"""The prefecture-level city list: pure builder logic on synthetic rows, then the built web/data files."""

import csv
import json
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import cities as C

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "prefectures_stats.csv"


def load(*parts):
    with open(ROOT.joinpath(*parts), encoding="utf-8") as f:
        return json.load(f)


def row(code, short, full, typ, prov, lat, lon, cap=False):
    return {"code": code, "name_short": short, "name_full": full, "type": typ, "province_code": prov,
            "provincial_capital": cap, "lat": lat, "lon": lon}


def place(ne_id, zh, en, region, pop):
    return {"ne_id": ne_id, "name_zh": zh, "name_en": en, "pop_max": pop, "_region": region, "lon": 0, "lat": 0}


ROWS = [
    row("510100", "成都", "成都市", "地级市", "510000", 30.66, 104.06, cap=True),
    row("511300", "南充", "南充市", "地级市", "510000", 30.8, 106.1),
    row("532900", "大理", "大理白族自治州", "自治州", "530000", 25.6, 100.2),
    row("710000", "台北", "台北市", "地级市", "710000", 25.04, 121.56, cap=True),
]
PLACES = [
    place(1, "成都", "Chengdu", "51", 9000000),
    place(2, "大理", "Dali", "53", 500000),
    place(3, "南充", "Nanchong", "51", None),
    place(4, "大理", "Dali (Hubei)", "42", 777777),  # same name, wrong province: must not lend its figure
    place(5, "台北", "Taipei", "71", 7000000),
    place(6, "高雄", "Kaohsiung", "71", 2700000),
]


def build(stats=None):
    with mock.patch.object(C, "PROVINCE_CAPITALS", {"51": "成都", "71": "台北"}):
        return {c["name"]: c for c in C.make_cities(ROWS, PLACES, stats)}


class StatsFileTest(unittest.TestCase):
    def test_fixture_reads(self):
        s = C.read_stats(FIXTURE)
        self.assertEqual(s["510100"], {"population": 20937757, "gdp": 2207700000000, "source": None})
        self.assertEqual(s["511300"], {"population": None, "gdp": None, "source": None})  # blank cells are missing, not 0
        self.assertEqual(s["532900"]["gdp"], None)

    def test_missing_file_is_no_figures(self):
        self.assertEqual(C.read_stats(ROOT / "no-such-file.csv"), {})

    def test_zero_is_refused(self):
        bad = Path(self._testMethodName + ".csv")
        try:
            bad.write_text("code,pop_2020_census,gdp_2023_yi\n510100,0,\n")
            with self.assertRaises(ValueError):
                C.read_stats(bad)
        finally:
            bad.unlink(missing_ok=True)


class SourceColumnAndPinyinTest(unittest.TestCase):
    def write(self, text):
        path = Path(self._testMethodName + ".csv")
        self.addCleanup(path.unlink, missing_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_stats_accept_the_pop_source_column(self):
        s = C.read_stats(self.write("code,pop_2020_census,gdp_2023_yi,pop_source\n510100,20937757,,某公报\n511300,,,\n"))
        self.assertEqual(s["510100"], {"population": 20937757, "gdp": None, "source": "某公报"})
        self.assertEqual(s["511300"], {"population": None, "gdp": None, "source": None})

    def test_stats_three_columns_still_read(self):
        self.assertIsNone(C.read_stats(FIXTURE)["510100"]["source"])

    def test_census_city_carries_its_note_and_estimate_does_not(self):
        c = build({"510100": {"population": 20937757, "gdp": None, "source": "某公报"}})
        self.assertEqual((c["成都"]["population_source"], c["成都"]["population_note"]), ("census2020", "某公报"))
        self.assertEqual((c["大理"]["population_source"], c["大理"]["population_note"]), ("natural_earth", None))

    def test_pinyin_is_matched_by_short_name(self):
        py = C.read_pinyin(self.write(
            "名称,官方全称,带声调拼音,不带声调拼音,首字母缩写,读音待确认,官方罗马字母拼写,备注\n"
            "成都,成都市,chéng dū,cheng du,cd,否,,\n大理,大理白族自治州,dà lǐ,da li,dl,是,Dali,\n"))
        with mock.patch.object(C, "PROVINCE_CAPITALS", {"51": "成都", "71": "台北"}):
            c = {x["name"]: x for x in C.make_cities(ROWS, PLACES, None, py)}
        self.assertEqual((c["成都"]["pinyin"], c["成都"]["pinyin_plain"], c["成都"]["pinyin_initials"]), ("chéng dū", "cheng du", "cd"))
        self.assertFalse(c["成都"]["pinyin_unsure"])
        self.assertTrue(c["大理"]["pinyin_unsure"])
        self.assertEqual(c["大理"]["pinyin_roman"], "Dali")
        self.assertIsNone(c["南充"]["pinyin"])  # no row: null, not guessed
        self.assertIsNone(c["台北"]["pinyin"])
        self.assertIsNone(c["高雄"]["pinyin"])

    def test_pinyin_bad_flag_is_refused(self):
        with self.assertRaises(ValueError):
            C.read_pinyin(self.write("名称,官方全称,带声调拼音,不带声调拼音,首字母缩写,读音待确认,官方罗马字母拼写,备注\n成都,成都市,a,a,a,也许,,\n"))


class MakeCitiesTest(unittest.TestCase):
    def test_natural_earth_figure_only_from_same_province(self):
        c = build()
        self.assertEqual((c["大理"]["population"], c["大理"]["population_source"]), (500000, "natural_earth"))
        self.assertEqual(c["成都"]["population"], 9000000)
        self.assertEqual(c["大理"]["name_en"], "Dali")  # the same-province place, not the Hubei one

    def test_no_figure_is_null_never_zero(self):
        c = build()
        self.assertIsNone(c["南充"]["population"])
        self.assertIsNone(c["南充"]["population_source"])

    def test_stats_file_is_preferred(self):
        c = build(C.read_stats(FIXTURE))
        self.assertEqual((c["成都"]["population"], c["成都"]["population_source"]), (20937757, "census2020"))
        self.assertEqual(c["成都"]["gdp"], 2207700000000)
        self.assertEqual((c["大理"]["population"], c["大理"]["population_source"]), (3338000, "census2020"))
        self.assertIsNone(c["南充"]["population"])  # a blank stats cell falls back, and Natural Earth has none

    def test_names_and_taiwan(self):
        c = build()
        self.assertEqual(c["大理"]["name_full"], "大理白族自治州")
        self.assertEqual(c["大理"]["id"], "cn532900")
        self.assertEqual([x for x in c if c[x]["states"] == [] and c[x]["id"].startswith("ne")], ["台北", "高雄"])
        self.assertEqual(c["台北"]["name_full"], "台北市")  # named from its row, kept once
        self.assertTrue(c["台北"]["province_capital"])

    def test_label_order(self):
        c = list(build(C.read_stats(FIXTURE)).values())
        C.order_cities(c)
        names = [x["name"] for x in c]
        self.assertEqual(names[:2], ["成都", "台北"])  # provincial capitals first, bigger first
        self.assertEqual(names[-1], "南充")  # no figure: last
        self.assertEqual([x["label_rank"] for x in c], list(range(1, len(c) + 1)))


@unittest.skipUnless((ROOT / "web" / "data" / "cities.json").exists(), "web/data/cities.json is not built")
class BuiltDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = load("web", "data", "cities.json")
        cls.cities = d["cities"] if isinstance(d, dict) else d
        cls.states = load("web", "data", "states.json")
        with open(ROOT / "data" / "manual" / "prefectures_geo.csv", newline="", encoding="utf-8-sig") as f:
            cls.csv = list(csv.DictReader(f))

    def by_name(self, n):
        return [c for c in self.cities if c["name"] == n]

    def test_counts(self):
        self.assertEqual(len(self.csv), 340)
        listed = [c for c in self.cities if c["code"]]
        self.assertEqual(len(listed), 339)  # 337 mainland + 香港 + 澳门 (台北 is a Natural Earth city)
        self.assertEqual(len([c for c in listed if c["states"][0] not in ("HK", "MO")]), 337)
        self.assertEqual(len({c["id"] for c in self.cities}), len(self.cities))

    def test_per_province_counts_equal_csv(self):
        want = {}
        for r in self.csv:
            want[r["province_code"][:2]] = want.get(r["province_code"][:2], 0) + 1
        abbr_code = {s["abbr"]: s["code"] for s in self.states if s}
        got = {}
        for c in self.cities:
            if c["code"]:
                code = abbr_code[c["states"][0]]
                got[code] = got.get(code, 0) + 1
        want.pop("71")  # Taiwan comes from Natural Earth
        self.assertEqual(got, want)
        self.assertEqual((got["51"], got["53"]), (21, 16))

    def test_named_cities(self):
        abbr_code = {s["abbr"]: s["code"] for s in self.states if s}
        for name, prov in [("大理", "53"), ("延边", "22"), ("阿拉善", "15"), ("三沙", "46"), ("香港", "81"), ("澳门", "82")]:
            (c,) = self.by_name(name)
            self.assertEqual(abbr_code[c["states"][0]], prov, name)
        self.assertEqual(self.by_name("大理")[0]["name_full"], "大理白族自治州")
        self.assertEqual(len(self.by_name("台北")), 1)

    def test_population_never_zero(self):
        for c in self.cities:
            self.assertTrue(c["population"] is None or c["population"] > 0, c["name"])
            self.assertEqual(c["population"] is None, c["population_source"] is None, c["name"])
            if c["population"] is None:
                self.assertEqual(c["peers"], [])

    def test_census_figures_of_the_real_file(self):
        for name, pop in [("成都", 20937757), ("广州", 18676605), ("河池", 3417945), ("三沙", 2333), ("北京", 21893095)]:
            (c,) = self.by_name(name)
            self.assertEqual((c["population"], c["population_source"]), (pop, "census2020"), name)
            self.assertTrue(c["population_note"], name)
        (dali,) = self.by_name("大理")
        self.assertEqual((dali["population"], dali["population_source"]), (3337559, "census2020"))  # 《云南省人口普查年鉴-2020》表 1-1 (audit/2026-12-07, 7 Dec); it was on a Natural Earth estimate before
        self.assertTrue(dali["population_note"])
        for c in self.cities:
            self.assertEqual(c["population_source"] == "census2020", c["population_note"] is not None, c["name"])

    def test_blank_census_row_is_never_zero(self):
        with open(ROOT / "data" / "manual" / "prefectures_stats.csv", newline="", encoding="utf-8-sig") as f:
            blank = {r["code"] for r in csv.DictReader(f) if not r["pop_2020_census"].strip()}
        # the real file has no blank row any more (all 337 carry a census count, since 云南's 16 on 7 Dec), so the loop
        # below holds for whatever blank row it may gain again; the behaviour itself is tested on the fixture's blank row
        for c in self.cities:
            if c["code"] in blank:
                self.assertNotEqual(c["population_source"], "census2020", c["name"])
                self.assertTrue(c["population"] is None or c["population"] > 0, c["name"])
        stats = C.read_stats(FIXTURE)
        self.assertIsNone(stats["511300"]["population"])  # blank cell: missing, not 0
        nanchong = build(stats)["南充"]
        self.assertIsNone(nanchong["population"])
        self.assertIsNone(nanchong["population_source"])  # a blank census cell is never shown as a census count

    def test_yunnan_census_counts_equal_the_second_independent_read_of_table_1_1(self):
        read1 = ROOT.parent / "audit" / "2026-12-07" / "k13a_read1.csv"
        if not read1.exists():
            self.skipTest("audit/2026-12-07 is not on this machine")
        with open(read1, newline="", encoding="utf-8-sig") as f:
            rows = {r["行政区划代码"]: r["常住人口_人"] for r in csv.DictReader(f)}
        self.assertEqual(len(rows), 16)
        self.assertEqual(rows["532500"], "447.84万人")  # 红河's read file prints 万人 in the value column; its count is hard-coded below
        rows["532500"] = "4478422"
        by_code = {c["code"]: c for c in self.cities}
        for code, value in rows.items():
            self.assertTrue(code.startswith("53"), code)
            c = by_code[code]
            self.assertEqual((c["population"], c["population_source"]), (int(value), "census2020"), c["name"])
        self.assertEqual(sum(by_code[code]["population"] for code in rows), 47209277)  # the table's province total

    def test_pinyin_fields(self):
        (cd,) = self.by_name("成都")
        self.assertEqual((cd["pinyin"], cd["pinyin_plain"], cd["pinyin_initials"]), ("chéng dū", "cheng du", "cd"))
        (ll,) = self.by_name("吕梁")
        self.assertEqual(ll["pinyin"], "lǚ liáng")
        (hh,) = self.by_name("呼和浩特")
        self.assertEqual(hh["pinyin_roman"], "Hohhot")
        withpy = [c for c in self.cities if c["pinyin"] is not None]
        self.assertEqual(len(withpy), 339)
        self.assertEqual([c["name"] for c in self.cities if c["code"] and c["pinyin"] is None], ["克孜勒苏柯尔克孜"])
        self.assertTrue(all(c["pinyin_plain"] for c in withpy))

    def test_label_priority(self):
        self.assertEqual(self.cities[0]["name"], "北京")
        self.assertEqual([c["label_rank"] for c in self.cities], list(range(1, len(self.cities) + 1)))
        tiers = [c["label_tier"] for c in self.cities]
        self.assertEqual(tiers, sorted(tiers))
        self.assertEqual(sum(1 for c in self.cities if c["label_tier"] == 1), 3)  # 天津 上海 重庆 (北京 is tier 0)

    def test_macau_owns_a_hex_and_zhuhai_keeps_one(self):
        world = load("web", "data", "world.json")
        idx = next(i for i, s in enumerate(world["states"]) if s["code"] == "82")
        self.assertGreaterEqual(world["owner"].count(idx), 1)
        (zh,) = self.by_name("珠海")
        self.assertGreaterEqual(zh["cell"], 0)
        (mo,) = self.by_name("澳门")
        self.assertEqual(world["owner"][mo["cell"]], idx)
        self.assertNotEqual(zh["cell"], mo["cell"])

    def test_municipalities_carry_their_province_figures(self):
        states = {s["code"]: s for s in self.states}
        munis = [c for c in self.cities if c["type"] == "直辖市"]
        self.assertEqual(sorted(c["name"] for c in munis), ["上海", "北京", "天津", "重庆"])
        for c in munis:
            st = states[c["code"][:2]]
            self.assertEqual(c["figures_from"], "province", c["name"])
            for k in ("yields", "gdp", "gdp_year", "gdp_by_industry", "employed", "stats_year", "disposable_income",
                      "grain_output", "rd_spending", "electricity", "colleges", "land"):
                self.assertEqual(c[k], st[k], (c["name"], k))
                self.assertIsNotNone(c[k], (c["name"], k))
            self.assertEqual(c["jobs_by_sector"], st["jobs"])
            self.assertTrue(all(v is None for v in c["jobs"].values()))  # the 20-industry field is not forced
            self.assertEqual(c["population"], st["population"])  # one census figure for city and province
            self.assertEqual(c["province_ranks"], st["ranks"])
            self.assertEqual(c["province_rank_of"], sum(1 for s in self.states if s["yields"]["gold"] is not None))
            self.assertEqual(c["province_rank_of"], 31)
            # no rank among cities: only four cities would have the figure
            self.assertTrue(all(c["ranks"][k] is None for k in c["ranks"] if k != "population"), c["name"])

    def test_other_cities_have_no_province_figures(self):
        for c in self.cities:
            if c["type"] != "直辖市":
                self.assertIsNone(c["figures_from"], c["name"])
                self.assertIsNone(c["province_ranks"], c["name"])
                self.assertIsNone(c["jobs_by_sector"], c["name"])


class CheckRanksTest(unittest.TestCase):
    """pipeline.check: a municipality's province figures carry no rank among cities, and that is not a mismatch."""

    def run_check(self, muni_rank):
        from pipeline import check
        r = check.Report(quiet=True)
        cs = [{"id": "a", "population": 5, "gdp": None, "figures_from": None, "yields": {"gold": 7}, "ranks": {"population": 2, "gdp": None, "gdp_per_capita": None, "gold": 1}},
              {"id": "b", "population": 9, "gdp": 4, "figures_from": "province", "yields": {"gold": 4}, "ranks": {"population": 1, "gdp": muni_rank, "gdp_per_capita": None, "gold": None}}]
        check._check_city_ranks(r, cs, ["population", "gdp", "gdp_per_capita", "gold"])
        return [m for lvl, m in r.lines if lvl == "FAIL"]

    def test_unranked_municipality_passes(self):
        self.assertEqual(self.run_check(None), [])

    def test_ranking_a_municipality_among_cities_fails(self):
        self.assertTrue(self.run_check(1))


class AdoptProvinceFiguresTest(unittest.TestCase):
    STATE = {"code": "31", "population": 10, "yields": {"gold": 5, "food": 1}, "ranks": {"gold": 1, "food": 2},
             "jobs": {"primary": 1, "secondary": 2, "tertiary": 3}, "gdp": 5, "gdp_year": 2023, "gdp_by_industry": {"primary": 1},
             "employed": 6, "stats_year": 2023, "population_year": 2020, "disposable_income": 7, "grain_output": 1.5,
             "rd_spending": 3, "electricity": 2.5, "colleges": 4, "land": {"crop": 0.5}}

    def cities(self):
        base = {"gdp": None, "population": 10, "population_source": "census2020", "jobs": {"agriculture": None}}
        return [{**base, "name": "上海", "code": "310000", "type": "直辖市"},
                {**base, "name": "苏州", "code": "320500", "type": "地级市"}]

    def test_only_the_municipality_is_filled(self):
        cs = self.cities()
        self.assertEqual(C.adopt_province_figures(cs, [self.STATE, {"code": "32", "population": None, "yields": {}}]), 1)
        sh, sz = cs
        self.assertEqual((sh["gdp"], sh["figures_from"], sh["province_rank_of"]), (5, "province", 1))
        self.assertEqual(sh["jobs_by_sector"]["tertiary"], 3)
        self.assertEqual(sh["jobs"], {"agriculture": None})
        self.assertNotIn("figures_from", sz)

    def test_copies_do_not_alias_the_province(self):
        cs = self.cities()
        C.adopt_province_figures(cs, [self.STATE])
        cs[0]["yields"]["gold"] = 99
        self.assertEqual(self.STATE["yields"]["gold"], 5)

    def test_differing_population_is_refused(self):
        cs = self.cities()
        cs[0]["population"] = 11
        with self.assertRaises(RuntimeError):
            C.adopt_province_figures(cs, [self.STATE])

    def test_own_gdp_is_not_overwritten(self):
        cs = self.cities()
        cs[0]["gdp"] = 1
        with self.assertRaises(RuntimeError):
            C.adopt_province_figures(cs, [self.STATE])


if __name__ == "__main__":
    unittest.main()
