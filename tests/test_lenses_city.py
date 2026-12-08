"""City lenses (LENSES-2, pipeline/build/lenses_cn.py): each hex goes to the nearest city seed of its own province;
values and years are the newest record that has the field; null stays null; the built web/data/lenses.json agrees."""

import json
import re
import unittest

from pipeline.build import lenses_cn as L
from pipeline.core.paths import WEB_DATA

IDS = ["city_gdp_pc", "city_gdp", "city_income_urban", "city_income_rural", "city_income_gap", "city_population", "city_syl",
       "city_metro_km", "city_green_cover", "city_park_green", "city_airport_pax", "city_port_cargo"]


def rec(year, **kw):
    return {"year": year, **kw}


class Values(unittest.TestCase):
    def test_newest_record_with_the_field_and_its_year(self):
        c = {"city_economy": rec(2025, gdp_yi=None, income_urban_yuan=5), "city_economy_years": [rec(2024, gdp_yi=7.0), rec(2023, gdp_yi=6.0)]}
        self.assertEqual(L._newest("gdp_yi")(c), (7.0, 2024))
        self.assertEqual(L._newest("income_urban_yuan")(c), (5, 2025))
        self.assertEqual(L._newest("income_rural_yuan")(c), (None, None))
        self.assertEqual(L._newest("gdp_yi")({"city_economy": None}), (None, None))

    def test_gap_is_one_records_ratio_never_mixed_across_years(self):
        c = {"city_economy": rec(2025, income_urban_yuan=60000, income_rural_yuan=None),
             "city_economy_years": [rec(2024, income_urban_yuan=None, income_rural_yuan=20000), rec(2023, income_urban_yuan=57000, income_rural_yuan=30000)]}
        self.assertEqual(L._gap(c), (1.9, 2023))  # 2025 lacks rural, 2024 lacks urban: neither is mixed with another year
        self.assertEqual(L._gap({"city_economy": rec(2025, income_urban_yuan=70000, income_rural_yuan=30000)}), (2.33, 2025))
        self.assertEqual(L._gap({"city_economy": rec(2025, income_urban_yuan=70000, income_rural_yuan=None)}), (None, None))

    def test_population_only_from_the_census(self):
        self.assertEqual(L._census_population({"population": 5, "population_source": "census2020"}), (5, 2020))
        self.assertEqual(L._census_population({"population": 5, "population_source": "natural_earth"}), (None, None))
        self.assertEqual(L._census_population({"population": None, "population_source": "census2020"}), (None, None))

    def test_vintage_sentence_counts_from_the_data(self):
        self.assertEqual(L.city_vintage([2025, 2025, 2024, None, 2023, 2025]),
                         "各市取自己最新的年份：2025 年 3 个，2024 年 1 个，2023 年 1 个；不同年份之间不能直接比较。1 个城市无数据。")
        self.assertEqual(L.city_vintage([2020, None]), "各市取自己最新的年份：2020 年 1 个。1 个城市无数据。")


class Municipalities(unittest.TestCase):
    cities = [{"name": "北京", "figures_from": "province", "city_economy": None}, {"name": "天津", "figures_from": "province"},
              {"name": "成都", "city_economy": rec(2025, gdp_yi=100.0)}, {"name": "怀化", "city_economy": None}]
    rows = {"北京": {"gdp": "49843.1"}, "天津": {"gdp": None}, "成都": {"gdp": "1"}, "怀化": {"gdp": "2"}}

    def test_filled_from_the_printed_province_figure_with_its_own_year(self):
        self.assertEqual(L.province_gdp(self.cities, self.rows, {"gdp": 2024}), {0: (49843.1, 2024)})  # 天津 has no figure; others are not municipalities
        lens = L.city_lenses(self.cities, {0: (49843.1, 2024)})[1]
        self.assertEqual((lens["city_values"], lens["city_years"]), ([49843.1, None, 100.0, None], [2024, None, 2025, None]))
        self.assertIn("北京用的是国家统计局分省数字（年份见提示）。", lens["description"])
        self.assertNotIn("天津", lens["description"])
        self.assertIn("2024 年 1 个", lens["description"])
        self.assertIn("nbs_yearbook2025_t3_9", lens["sources"])

    def test_a_city_figure_wins_and_no_other_lens_uses_province_figures(self):
        lenses = {l["id"]: l for l in L.city_lenses(self.cities, {0: (1.0, 2024), 2: (9.0, 2024)})}
        self.assertEqual(lenses["city_gdp"]["city_values"][2], 100.0)
        for lid, l in lenses.items():
            if lid != "city_gdp":  # no official per-capita GDP or urban/rural income of a province is in the build: null, never computed
                self.assertEqual(l["city_values"][0], None, lid)
                self.assertNotIn("分省数字", l["description"], lid)
                self.assertNotIn("nbs_yearbook2025_t3_9", l["sources"], lid)

    def test_nothing_filled_means_no_sentence_and_no_extra_source(self):
        lens = L.city_lenses(self.cities, {})[1]
        self.assertNotIn("分省数字", lens["description"])
        self.assertEqual(lens["sources"], ["cn_city_economy2023"])


class Cells(unittest.TestCase):
    def test_nearest_seed_in_the_same_province_only(self):
        # 4 cols × 1 row of hexes, radius 25: province 0 owns cells 0-1, province 1 owns cell 2, cell 3 is water.
        world = {"grid": {"radius": 25.0, "cols": 4, "rows": 1}, "owner": [0, 0, 1, -1]}
        cities = [{"states": ["AA"], "cell": 0}, {"states": ["AA"], "cell": 1}, {"states": ["BB"], "cell": 2}, {"states": ["CC"], "cell": 3}]
        self.assertEqual(L.city_cells(world, cities, ["AA", "BB"]), [0, 1, 2, -1])
        # province 1 has no seed: its hex gets no city rather than borrowing a neighbour's
        self.assertEqual(L.city_cells(world, cities[:2], ["AA", "BB"]), [0, 1, -1, -1])


@unittest.skipUnless((WEB_DATA / "lenses.json").exists() and (WEB_DATA / "cities.json").exists(), "web/data not built")
class BuiltFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / "lenses.json").read_text())
        cls.cities = json.loads((WEB_DATA / "cities.json").read_text())
        cls.world = json.loads((WEB_DATA / "world.json").read_text())
        cls.by_id = {l["id"]: l for l in cls.doc["lenses"]}

    def test_shape(self):
        self.assertEqual(self.doc["groups"][0]["id"], "city")
        self.assertEqual([l["id"] for l in self.doc["lenses"] if l.get("fill") == "city"], IDS)
        self.assertEqual(self.doc["city_ids"], [c["id"] for c in self.cities])
        self.assertEqual(len(self.doc["city_cells"]), len(self.world["owner"]))
        for i in IDS:
            l = self.by_id[i]
            self.assertNotIn("values", l, i)
            self.assertEqual(len(l["city_values"]), len(self.cities), i)
            self.assertEqual(len(l["city_years"]), len(self.cities), i)
            self.assertIn(l["sources"][0], ("cn_city_economy2023", "cn_city_census2020", "cn_shuangyiliu_2022",
                                         "cn_mohurd_metro_2025", "cn_mohurd_build_2025", "caac_airports_2025", "mot_ports_2025"), i)
            self.assertIn(L.CITY_NOTE, l["description"], i)

    def test_every_land_hex_has_a_city_of_its_own_province(self):
        abbr = [s["abbr"] for s in self.world["states"]]
        seeded = {c["states"][0] for c in self.cities}
        for h, (o, k) in enumerate(zip(self.world["owner"], self.doc["city_cells"])):
            if o < 0:
                self.assertEqual(k, -1)
            elif abbr[o] in seeded:
                self.assertGreaterEqual(k, 0, h)
                self.assertEqual(self.cities[k]["states"][0], abbr[o], h)
            else:
                self.assertEqual(k, -1)
        self.assertTrue(all(s["abbr"] in seeded for s in self.world["states"]))  # every province has a seed
        for k, c in enumerate(self.cities):  # a city's own banner cell is its own (unless two banners share one cell)
            if sum(d["cell"] == c["cell"] for d in self.cities) == 1:
                self.assertEqual(self.doc["city_cells"][c["cell"]], k, c["name"])

    def test_values_are_the_newest_record_and_null_stays_null(self):
        fields = {"city_gdp_pc": "gdp_per_capita_yuan", "city_gdp": "gdp_yi", "city_income_urban": "income_urban_yuan", "city_income_rural": "income_rural_yuan"}
        for lid, f in fields.items():
            l = self.by_id[lid]
            for c, v, y in zip(self.cities, l["city_values"], l["city_years"]):
                recs = [r for r in [c.get("city_economy"), *(c.get("city_economy_years") or [])] if r and r.get(f) is not None]
                if recs:
                    self.assertEqual((v, y), (recs[0][f], recs[0]["year"]), f"{lid} {c['name']}")
                elif lid == "city_gdp" and c.get("figures_from") == "province":
                    self.assertIsNotNone(v, c["name"])  # municipalities: NBS province figure (test_municipalities)
                else:
                    self.assertEqual((v, y), (None, None), f"{lid} {c['name']}")
            self.assertNotIn(0, l["city_values"], lid)

    def test_municipalities_use_their_own_2025_bulletin_row(self):
        # since 8 Dec 2026 the four 直辖市 have a city_economy row (web_city_latest_muni_2025.csv): the lens reads it like any city's;
        # the NBS provincial figure (2024) is only the fallback of a municipality without one
        fields = {"city_gdp": "gdp_yi", "city_gdp_pc": "gdp_per_capita_yuan", "city_income_urban": "income_urban_yuan", "city_income_rural": "income_rural_yuan"}
        for k, c in enumerate(self.cities):
            if c["name"] in ("北京", "天津", "上海", "重庆"):
                self.assertEqual(c["city_economy"]["year"], 2025, c["name"])
                for lid, f in fields.items():
                    self.assertEqual((self.by_id[lid]["city_values"][k], self.by_id[lid]["city_years"][k]),
                                     (c["city_economy"][f], 2025) if c["city_economy"].get(f) is not None else (None, None), (c["name"], lid))

    def test_gap_and_population(self):
        g = self.by_id["city_income_gap"]
        for c, v, y in zip(self.cities, g["city_values"], g["city_years"]):
            recs = [r for r in [c.get("city_economy"), *(c.get("city_economy_years") or [])] if r and r.get("income_urban_yuan") is not None and r.get("income_rural_yuan") is not None]
            self.assertEqual((v, y), (round(recs[0]["income_urban_yuan"] / recs[0]["income_rural_yuan"], 2), recs[0]["year"]) if recs else (None, None), c["name"])
        self.assertIn("推算", g["unit"])
        self.assertIn("推算", g["description"])
        p = self.by_id["city_population"]
        for c, v in zip(self.cities, p["city_values"]):
            self.assertEqual(v, c["population"] if c["population_source"] == "census2020" else None, c["name"])

    def test_taiwan_cities_have_no_figures(self):
        tw = [k for k, c in enumerate(self.cities) if c["states"] == ["TW"]]
        self.assertTrue(tw)
        for i in IDS:
            self.assertTrue(all(self.by_id[i]["city_values"][k] is None and self.by_id[i]["city_years"][k] is None for k in tw), i)

    def test_description_counts_equal_the_data(self):
        for i in IDS:
            l = self.by_id[i]
            said = {int(y): int(n) for y, n in re.findall(r"(\d{4}) 年 (\d+) 个", l["description"].split("各市取自己最新的年份")[1])}
            have = {}
            for y in l["city_years"]:
                if y is not None:
                    have[y] = have.get(y, 0) + 1
            self.assertEqual(said, have, i)
            self.assertIn(f"{l['city_values'].count(None)} 个城市无数据。", l["description"], i)
            self.assertTrue(l["description"].endswith("个城市无数据。"), i)
            self.assertNotIn("全省数值", l["description"], i)


if __name__ == "__main__":
    unittest.main()
