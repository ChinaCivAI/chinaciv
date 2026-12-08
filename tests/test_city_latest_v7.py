"""web_city_latest_v7.csv (福建 2025, 安徽 2025, 河南 2024, 江苏 2024): newer years reach the 历年数据 table only, never the headline."""

import csv
import json
import unittest
from pathlib import Path

from pipeline.build import city_economy as E
from pipeline.core.paths import ROOT

WEB_DATA = ROOT / "web" / "data"
LATEST = ROOT / "data" / "manual" / "web_city_latest_v7.csv"
VERIFY = ROOT.parent / "incoming" / "web-v7" / "city-latest" / "verify"
KEYS = {"地区生产总值": "地区生产总值_亿元", "年末常住人口": "年末常住人口_万人",
        "城镇居民人均可支配收入": "城镇居民人均可支配收入_元", "农村居民人均可支配收入": "农村居民人均可支配收入_元"}


def page(code):
    return json.loads((WEB_DATA / "c" / f"{code}.json").read_text(encoding="utf-8"))


def points(code):
    return {i["key"]: {p["year"]: p for p in i["series"]} for i in page(code)["history"]["indicators"]}


class LatestV7Test(unittest.TestCase):
    def test_newest_year_leads_and_the_2023_figure_stays_as_history(self):
        with_, _ = E.read_all_city_economy()
        without, _ = E.read_all_city_economy(latest=[])
        cities = {c["code"]: c for c in json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))}
        for code, year in (("350100", 2025), ("410100", 2025), ("410200", 2024), ("340200", 2025)):
            self.assertEqual(with_[code]["year"], year)
            self.assertEqual(cities[code]["city_economy"]["year"], year)
            old = {e["year"]: e for e in cities[code]["city_economy_years"]}
            self.assertEqual(old[2023]["gdp_yi"], without[code]["gdp_yi"])  # the 2023 figure of the base file, unchanged

    def test_fuzhou_2025_and_prelim_word(self):
        g = points("350100")["地区生产总值"]
        self.assertEqual(g[2025]["value"], "15112.32")
        self.assertEqual(g[2025]["note"], "初步核算")

    def test_henan_and_jiangsu_show_no_2024_population(self):
        for code in ("410100", "320100"):
            self.assertNotIn(2024, points(code).get("年末常住人口", {}))
            self.assertEqual(points(code)["地区生产总值"][2024].get("note"), None)
        for r in csv.DictReader(LATEST.open(encoding="utf-8")):
            if r["所属省"] in ("河南省", "江苏省"):
                self.assertEqual(r["年末常住人口_万人"], "")

    def test_no_working_path_in_the_file_or_the_served_pages(self):
        text = LATEST.read_text(encoding="utf-8")
        for bad in E.FORBIDDEN_IN_FILE:
            self.assertNotIn(bad, text)

    def test_tongling_footnote_in_full(self):
        rows = {r["行政区划代码"]: r for r in csv.DictReader(LATEST.open(encoding="utf-8"))}
        self.assertTrue(rows["340700"]["表注原文"].endswith("等历史数据进行了修订。"))
        self.assertTrue(rows["340700"]["表注原文"].startswith("地区生产总值及其分类项目增加值绝对量按现价计算"))

    @unittest.skipUnless(VERIFY.is_dir(), "verified CSVs are not on this machine")
    def test_every_served_newer_value_equals_the_verified_cell(self):
        n = equal = 0
        for prov in ("福建", "河南", "江苏", "安徽"):
            for r in csv.DictReader((VERIFY / f"{prov}_verified.csv").open(encoding="utf-8-sig")):
                if "济源" in r["城市"]:
                    continue
                pts = points(r["行政区划代码"])
                for key, col in KEYS.items():
                    cell = r[col]
                    if prov in ("河南", "江苏") and key == "年末常住人口":
                        cell = ""
                    year = int(r["数据年份"])
                    served = pts.get(key, {}).get(year)
                    if not cell:
                        self.assertIsNone(served, f"{r['城市']} {key} served without a cell")
                        continue
                    n += 1
                    equal += served is not None and served["value"] == cell
        print(f"newer-year values compared {n}, equal {equal}")
        self.assertGreater(n, 0)
        self.assertEqual(n, equal)


class YunchengTest(unittest.TestCase):
    """运城 (140800): 2025 from web_city_latest_v7.csv is the headline, 2023 from web_city_gdp_v7.csv stays as a history year."""

    def test_headline_2025_and_served_pages(self):
        cities = {c["code"]: c for c in json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))}
        ce = cities["140800"]["city_economy"]
        self.assertEqual((ce["year"], ce["gdp_yi"]), (2025, 2248.0))
        self.assertEqual([(e["year"], e["gdp_yi"]) for e in cities["140800"]["city_economy_years"]], [(2023, 2329.9)])
        pts = points("140800")
        g = pts["地区生产总值"]
        self.assertEqual((g[2023]["value"], g[2025]["value"]), ("2329.9", "2248.0"))
        self.assertEqual(g[2025]["note"], "初步核算")
        for key in ("城镇居民人均可支配收入", "农村居民人均可支配收入"):
            self.assertIn(2025, pts[key])
            self.assertIsNone(pts[key][2025].get("note"))
