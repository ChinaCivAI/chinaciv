"""China lenses (pipeline/build/lenses_cn.py): province values worked by hand from the NBS CSV, domains, nulls, and
the shape of the built web/data/lenses.json."""

import json
import unittest
from decimal import Decimal

from pipeline.build import china_stats as cs
from pipeline.build import lenses_cn as L
from pipeline.core.paths import WEB_DATA
from pipeline.sources import SOURCES

NULL_PROVINCES = ("台湾", "香港", "澳门")
SHARES = ("primary_share", "secondary_share", "tertiary_share", "farm_jobs", "rd_intensity")


def nbs_rows():
    by_id = {s.id: s for s in SOURCES}
    return cs.merge_rows({sid: by_id[sid].process() for sid in cs.NBS_SOURCES})


class ProvinceValues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = nbs_rows()
        cls.area = L.hex_area_km2(25)
        cls.hexes = {name: 300 for name in cls.rows}  # a fixed land area so the hand arithmetic is simple
        cls.vals = L.province_values(cls.rows, {n: h * cls.area for n, h in cls.hexes.items()})

    def test_hand_worked_values(self):
        sc, bj, hl = self.rows["四川"], self.rows["北京"], self.rows["黑龙江"]
        # 四川 density: people / (300 hexes × hex area)
        self.assertAlmostEqual(self.vals["density"]["四川"],
                               round(int(sc["population"]) / (300 * self.area), 1), places=6)
        # 北京 gdp_pc: GDP (亿元 × 1e8) / people / 1e4 → 万元 per person
        want = float(Decimal(bj["gdp"]) * Decimal(10) ** 8 / Decimal(bj["population"]) / Decimal(10) ** 4)
        self.assertAlmostEqual(self.vals["gdp_pc"]["北京"], round(want, 2), places=6)
        self.assertAlmostEqual(self.vals["gdp_pc"]["北京"], 22.77, places=2)
        # 黑龙江 grain_pc: 万吨 × 1e7 kg / people → kg per person
        want = float(Decimal(hl["grain_output"]) * Decimal(10) ** 7 / Decimal(hl["population"]))
        self.assertAlmostEqual(self.vals["grain_pc"]["黑龙江"], round(want, 2), places=6)
        self.assertAlmostEqual(self.vals["grain_pc"]["黑龙江"], 2574.66, places=2)  # 8200.3 万吨 ÷ 31,850,088 人
        # 北京 rd_intensity: the 2024 R&D column over 2024 GDP (same year), not the 2025 R&D figure the panels show
        self.assertEqual((bj["rd_spending"], bj["rd_spending_gdp_year"], bj["gdp"]), ("3696.1", "3278.4", "49843.1"))
        self.assertAlmostEqual(self.vals["rd_intensity"]["北京"], round(3278.4 / 49843.1, 5), places=6)

    def test_source_figures_are_kept_exactly(self):
        self.assertEqual(self.vals["income"]["北京"], float(self.rows["北京"]["disposable_income"]))
        self.assertEqual(self.vals["power"]["北京"], float(self.rows["北京"]["electricity"]))

    def test_31_distinct_values_per_lens(self):
        for lid, by_name in self.vals.items():
            self.assertEqual(len(by_name), 31, lid)
            if lid == "density":
                continue  # one shared test area here; real areas are checked in BuiltFile
            self.assertNotIn(None, by_name.values(), lid)
            self.assertEqual(len(set(by_name.values())), 31, lid)

    def test_shares_are_fractions(self):
        for lid in SHARES:
            for name, v in self.vals[lid].items():
                self.assertTrue(0 <= v <= 1, f"{lid} {name} {v}")

    def test_missing_land_area_is_null_not_zero(self):
        vals = L.province_values({"四川": self.rows["四川"]}, {})
        self.assertIsNone(vals["density"]["四川"])


class Domains(unittest.TestCase):
    def test_minmax_rounds_outward(self):
        self.assertEqual(L.minmax_domain([4.73, None, 19.99], False), [4.7, 20])
        self.assertEqual(L.minmax_domain([None], False), None)
        self.assertEqual(L.minmax_domain([0, 3.2, 5130], True), [3.2, 5200])  # log drops the non-positive

    def test_land_values_are_null_off_land(self):
        pct = {"forest": [50, 50, 50, 0]}
        self.assertEqual(L.land_values(pct, [0, -1, -2, 1], [1, 1, 1, 0], ["forest"]), [0.5, None, None, None])


@unittest.skipUnless((WEB_DATA / "lenses.json").exists(), "web/data/lenses.json not built")
class BuiltFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / "lenses.json").read_text())
        cls.world = json.loads((WEB_DATA / "world.json").read_text())
        cls.states = json.loads((WEB_DATA / "states.json").read_text())

    def test_shape(self):
        self.assertEqual([g["name"] for g in self.doc["groups"]], ["城市", "人口", "富裕", "产业", "资源", "知识", "土地"])
        ids = [l["id"] for l in self.doc["lenses"]]
        self.assertEqual(len(ids), 27)  # twelve city lenses (tests/test_lenses_city.py) + 15
        self.assertEqual(ids[-4:], ["forest", "farmland", "developed", "grass"])
        n = len(self.world["owner"])
        for l in self.doc["lenses"]:
            if l.get("fill") != "city":  # a city lens has no per-hex values: the browser expands city_values
                self.assertEqual(len(l["values"]), n, l["id"])
            for k in ("name", "unit", "format", "scale", "domain", "source", "sources", "source_label", "group"):
                self.assertIn(k, l, l["id"])

    def test_province_lenses(self):
        owner = self.world["owner"]
        names = [s["name"] for s in self.states]
        for l in self.doc["lenses"]:
            if l.get("fill") != "province":
                continue
            per_state = {}
            for i, o in enumerate(owner):
                if o < 0:
                    self.assertIsNone(l["values"][i])
                else:
                    per_state.setdefault(names[o], set()).add(l["values"][i])
            for nm in NULL_PROVINCES:
                self.assertEqual(per_state.get(nm, {None}), {None}, f"{l['id']} {nm}")
            real = {nm: v for nm, vs in per_state.items() for v in vs if v is not None}
            self.assertEqual(len(real), 31, l["id"])
            self.assertEqual(len(set(real.values())), 31, l["id"])
            if l["format"] == "pct":
                self.assertTrue(all(0 <= v <= 1 for v in real.values()), l["id"])


if __name__ == "__main__":
    unittest.main()
