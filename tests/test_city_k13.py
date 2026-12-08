"""data/manual/web_city_base_k13_2023.csv (太原, 汉中) and web_city_latest_k13_2025.csv (抚顺, 哈尔滨, 大庆, 宜宾, 毕节, 昌都,
昌吉, 阿克苏): every written cell is the printed value of the independent re-read (audit/2026-12-07/k13b_k8c_reread.csv);
the held cities and the cells left blank on purpose are absent."""

import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "data" / "manual"
REREAD = ROOT.parent / "audit" / "2026-12-07" / "k13b_k8c_reread.csv"
BASE, LATEST = MANUAL / "web_city_base_k13_2023.csv", MANUAL / "web_city_latest_k13_2025.csv"
WIRED = {"140100": 2023, "610700": 2023, "210400": 2025, "230100": 2025, "230600": 2025, "511500": 2025, "520500": 2025,
         "540300": 2025, "652300": 2025, "652900": 2025}
HELD = {"451200": "河池", "540200": "日喀则", "632600": "果洛", "653200": "和田", "141000": "临汾"}
WAYBACK = {"630100", "632800"}  # 西宁 and 海西 sit in the same base file; they are tested in test_city_wayback.py (ruling 35)
BLANK_ON_PURPOSE = {  # their GDP scope includes 兵团 while the other indicators do not; 哈尔滨's income basis changed from 市本级 to 全市
    "652300": ("地区生产总值_亿元", "第一产业_亿元", "第二产业_亿元", "第三产业_亿元", "人均地区生产总值_元"),
    "652900": ("地区生产总值_亿元", "第一产业_亿元", "第二产业_亿元", "第三产业_亿元", "人均地区生产总值_元"),
    "230100": ("城镇居民人均可支配收入_元", "农村居民人均可支配收入_元", "全体居民人均可支配收入_元"),
}
FIGURE_COLS = ["地区生产总值_亿元", "第一产业_亿元", "第二产业_亿元", "第三产业_亿元", "人均地区生产总值_元", "年末常住人口_万人",
               "一般公共预算收入_亿元", "财政总收入_亿元", "社会消费品零售总额_亿元", "城镇居民人均可支配收入_元",
               "农村居民人均可支配收入_元", "全体居民人均可支配收入_元"]
RENAMED = {"地区生产总值(亿元)": "地区生产总值_亿元", "第一产业增加值(亿元)": "第一产业_亿元", "第二产业增加值(亿元)": "第二产业_亿元",
           "第三产业增加值(亿元)": "第三产业_亿元", "人均地区生产总值(元)": "人均地区生产总值_元", "年末常住人口(万人)": "年末常住人口_万人",
           "一般公共预算收入(亿元)": "一般公共预算收入_亿元", "社会消费品零售总额(亿元)": "社会消费品零售总额_亿元",
           "城镇居民人均可支配收入(元)": "城镇居民人均可支配收入_元", "农村居民人均可支配收入(元)": "农村居民人均可支配收入_元"}


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class K13Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {r["行政区划代码"]: r for r in read(BASE) + read(LATEST) if r["行政区划代码"] not in WAYBACK}

    def test_exactly_the_ten_wired_city_years(self):
        self.assertEqual({c: int(r["数据年份"]) for c, r in self.rows.items()}, WIRED)
        self.assertEqual([r["行政区划代码"] for r in read(BASE)], ["140100", "610700", "630100", "632800"])
        self.assertEqual(len(read(LATEST)), 8)
        self.assertEqual({c for c in HELD} & set(self.rows), set())

    def test_every_written_cell_is_a_printed_value_of_the_reread(self):
        if not REREAD.exists():
            self.skipTest("audit/2026-12-07 is not on this machine")
        printed = {}
        for x in read(REREAD):
            col = RENAMED.get(x["指标"], x["指标"])
            ok = x["是否一致"] == "是" and x["标签是否正确"] == "是" and x["是否https官方原件"].startswith("是")
            if col in FIGURE_COLS and ok and x["原文数值"].strip() not in ("", "空值"):
                printed[(x["行政区划代码"], int(x["年份"]), col)] = x["原文数值"].strip()
        written = {}
        for code, r in self.rows.items():
            for col in FIGURE_COLS:
                if r[col]:
                    written[(code, int(r["数据年份"]), col)] = r[col]
        self.assertTrue(written)
        for key, value in written.items():
            self.assertEqual(value, printed.get(key), key)  # digit for digit, and the re-read vouches for it
        for key, value in printed.items():
            if key[0] in WIRED and key[2] not in BLANK_ON_PURPOSE.get(key[0], ()):
                self.assertEqual(written.get(key), value, key)  # nothing the re-read vouches for is left out, except on purpose

    def test_cells_left_blank_on_purpose(self):
        for code, cols in BLANK_ON_PURPOSE.items():
            for col in cols:
                self.assertEqual(self.rows[code][col], "", (code, col))
        self.assertEqual(self.rows["652300"]["年末常住人口_万人"], "164.12")
        self.assertEqual(self.rows["652900"]["社会消费品零售总额_亿元"], "382.31")
        self.assertEqual(self.rows["610700"]["地区生产总值_亿元"], "")  # 汉中 prints a growth rate only
        self.assertEqual(self.rows["140100"]["年末常住人口_万人"], "")

    def test_links_are_https_and_no_vendor_or_working_path(self):
        for code, r in self.rows.items():
            self.assertTrue(r["原表直链"].startswith("https://"), code)
            self.assertNotRegex(r["原表直链"], r"[（）\s]")
            for col in ("数据口径", "来源表", "原表直链", "表注原文"):
                self.assertNotRegex(r[col], r"(?i)kimi|qwen|claude|moonshot|refs/|incoming/|/Users/", (code, col))
        self.assertTrue(self.rows["520500"]["原表直链"].endswith(".pdf"))  # the bulletin itself, not the page that lists it
        self.assertTrue(self.rows["540300"]["原表直链"].endswith(".pdf"))

    def test_the_served_cities_carry_exactly_these_cells(self):
        cities = {c["code"]: c for c in json.loads((ROOT / "web" / "data" / "cities.json").read_text(encoding="utf-8"))}
        keys = dict(zip(FIGURE_COLS, ["gdp_yi", "primary_yi", "secondary_yi", "tertiary_yi", "gdp_per_capita_yuan", "population_wan",
                                      "budget_revenue_yi", "fiscal_total_yi", "retail_yi", "income_urban_yuan", "income_rural_yuan", "income_all_yuan"]))
        for code, r in self.rows.items():
            year = int(r["数据年份"])
            c = cities[code]
            e = next(x for x in [c["city_economy"], *(c.get("city_economy_years") or [])] if x["year"] == year)
            for col, key in keys.items():
                self.assertEqual(e[key], float(r[col]) if r[col] else None, (code, key))
            self.assertEqual(e["source_urls"], [r["原表直链"]])
        for code in ("140100",):  # a base only: nothing newer, so it leads and has no other years
            self.assertEqual(cities[code]["city_economy"]["year"], 2023)
            self.assertNotIn("city_economy_years", cities[code])
        for code in ("210400", "230100", "230600", "511500", "520500", "540300", "652300", "652900", "610700"):  # 610700 (汉中) leads with 2025 since web_city_latest_rescue_2025.csv
            self.assertEqual(cities[code]["city_economy"]["year"], 2025)
            self.assertTrue(cities[code]["city_economy_years"])



class NoGdpDescriptionTest(unittest.TestCase):
    """A city with bulletin figures but no GDP must not be described as having no economy data."""

    def test_described_by_the_figures_it_has(self):
        import re, html
        from pathlib import Path
        for code in ("652300", "652900"):  # 汉中 has a GDP since web_city_latest_rescue_2025.csv
            p = Path(__file__).resolve().parents[1] / "web" / "c" / code / "index.html"
            if not p.exists():
                self.skipTest("pages not built")
            d = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', p.read_text(encoding="utf-8")).group(1))
            self.assertIn("暂无地区生产总值", d)
            self.assertNotIn("暂无经济数据", d)
            self.assertIn("居民人均可支配收入", d)


if __name__ == "__main__":
    unittest.main()
