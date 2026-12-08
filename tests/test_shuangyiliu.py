"""“双一流”建设高校 by city (pipeline/build/shuangyiliu.py): the join by school name, the count per city, real zeros
and the lens wiring."""

import hashlib
import json
import unittest

from pipeline.build import lenses_cn as L
from pipeline.build import shuangyiliu as sy
from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.sources import SOURCES


def syl(*names):
    return [{"学校名称": n} for n in names]


def md(*pairs):
    return [{"学校名称": n, "所在地": w} for n, w in pairs]


class Join(unittest.TestCase):
    def test_exact_bracket_and_unmatched(self):
        got = sy.join(syl("甲大学", "乙大学（华东）", "丙学院", "丁大学"),
                      md(("甲大学", "苏州市"), ("乙大学(华东)", "青岛市"), ("丙大学", "北京市"), ("丁大学（北京）", "北京市")))
        self.assertEqual([(j["name"], j["how"], j["where"]) for j in got],
                         [("甲大学", "exact", "苏州市"), ("乙大学（华东）", "bracket", "青岛市"), ("丙学院", None, None), ("丁大学", None, None)])

    def test_an_ambiguous_normalised_name_is_not_guessed(self):
        got = sy.join(syl("甲大学 (东)"), md(("甲大学（东）", "苏州市"), ("甲大学(东)", "青岛市")))
        self.assertEqual((got[0]["how"], got[0]["where"]), (None, None))

    def test_count_per_city_zero_outside_and_not_placed(self):
        joined = sy.join(syl("甲", "乙", "丙", "丁"), md(("甲", "苏州市"), ("乙", "苏州市"), ("丙", "石河子市")))
        counts = sy.counts_by_place(joined)
        self.assertEqual(sy.city_value({"name_full": "苏州市", "states": ["JS"]}, counts), (2, 2022))
        self.assertEqual(sy.city_value({"name_full": "无锡市", "states": ["JS"]}, counts), (0, 2022))
        self.assertEqual(sy.city_value({"name_full": "台北市", "states": ["TW"]}, counts), (None, None))
        self.assertEqual(sy.city_value({"name_full": None, "states": ["JS"]}, counts), (None, None))
        p = sy.placement(joined, [{"name_full": "苏州市"}])
        self.assertEqual(p["placed"], 2)
        self.assertEqual([n for n, _ in p["not_placed"]], ["丙", "丁"])


class Files(unittest.TestCase):
    def test_the_unmatched_schools_of_the_real_files_are_listed(self):
        joined = sy.join(sy.read_syl(), sy.read_gxmd())
        self.assertEqual(len(joined), 147)
        self.assertEqual([j["name"] for j in joined if j["where"] is None], ["上海体育学院", "国防科技大学", "海军军医大学", "空军军医大学"])

    def test_sources_are_registered_with_hashes(self):
        src = {s.id: s for s in SOURCES}
        for sid, rel in (("cn_shuangyiliu_2022", sy.SYL_REL), ("cn_gaoxiao_mingdan_2026", sy.GXMD_REL)):
            self.assertEqual(src[sid].local_files()[0]["sha256"], hashlib.sha256((ROOT / rel).read_bytes()).hexdigest())
            self.assertIn(sid, L.REQUIRES)


@unittest.skipUnless((WEB_DATA / "lenses.json").exists() and (WEB_DATA / "cities.json").exists(), "web/data not built")
class BuiltLens(unittest.TestCase):
    def test_wiring_counts_and_zeros(self):
        doc = json.loads((WEB_DATA / "lenses.json").read_text())
        cities = json.loads((WEB_DATA / "cities.json").read_text())
        l = {x["id"]: x for x in doc["lenses"]}["city_syl"]
        self.assertEqual((l["group"], l["fill"], l["unit"], l["format"], l["scale"]), ("city", "city", "所", "int", "linear"))
        by_name = {c["name"]: v for c, v in zip(cities, l["city_values"])}
        self.assertEqual((by_name["北京"], by_name["苏州"]), (34, 1))
        for c, v, y in zip(cities, l["city_values"], l["city_years"]):
            outside = c["states"][0] in sy.OUTSIDE
            self.assertEqual((v is None, y), (outside, None if outside else 2022), c["name"])
        placed = sy.placement(sy.join(sy.read_syl(), sy.read_gxmd()), cities)["placed"]
        self.assertEqual(sum(v or 0 for v in l["city_values"]), placed)
        self.assertIn("名单全国完整：没有建设高校的城市记为 0", l["description"])
        self.assertIn(f"名单共 147 所，放到地图上的城市的有 {placed} 所，没有放到的有 {147 - placed} 所", l["description"])


if __name__ == "__main__":
    unittest.main()
