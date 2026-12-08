"""西宁 and 海西 2023 in data/manual/web_city_base_k13_2023.csv and 西宁 2025 in web_city_latest_k7_2025.csv (ruling 35: a Wayback
Machine copy of an official .gov.cn page counts as official; the archived address is the official page itself and the saved copy
matches the archive byte for byte, audit/2026-12-07/wayback_wiring.md). Every wired cell equals the audited value
(audit/2026-12-07/k13b_rerun_reread.csv; k7_blind.csv for 西宁 2025); the source names web.archive.org and the gov.cn address.
果洛 prints GDP in 万元 and is already live from web_city_base_k7_2023.csv: it is not in the K13 file a second time."""

import csv
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "data" / "manual"
AUDIT = ROOT.parent / "audit" / "2026-12-07"
RENAMED = {"地区生产总值(亿元)": "地区生产总值_亿元", "第一产业增加值(亿元)": "第一产业_亿元", "第二产业增加值(亿元)": "第二产业_亿元",
           "第三产业增加值(亿元)": "第三产业_亿元", "人均地区生产总值(元)": "人均地区生产总值_元", "年末常住人口(万人)": "年末常住人口_万人",
           "一般公共预算收入(亿元)": "一般公共预算收入_亿元", "社会消费品零售总额(亿元)": "社会消费品零售总额_亿元",
           "城镇居民人均可支配收入(元)": "城镇居民人均可支配收入_元", "农村居民人均可支配收入(元)": "农村居民人均可支配收入_元"}
FIGURE_COLS = list(RENAMED.values()) + ["财政总收入_亿元", "全体居民人均可支配收入_元"]
OFFICIAL = {"630100": "http://tjj.qinghai.gov.cn/tjData/cityBulletin/202408/P020240807361750511851.pdf",
            "632800": "http://tjj.qinghai.gov.cn/tjData/cityBulletin/202408/t20240807_317447.html"}
STAMP = {"630100": "20241210215454", "632800": "20241210213303"}
ARCHIVE_DATE = "2024-12-10"
BLANK = {"630100": ("人均地区生产总值_元", "财政总收入_亿元", "全体居民人均可支配收入_元"),
         "632800": ("人均地区生产总值_元", "财政总收入_亿元", "全体居民人均可支配收入_元")}


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class WaybackWiringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = {r["行政区划代码"]: r for r in read(MANUAL / "web_city_base_k13_2023.csv")}
        cls.k7 = {r["行政区划代码"]: r for r in read(MANUAL / "web_city_latest_k7_2025.csv")}

    def test_the_two_rows_are_there_and_果洛_is_not_doubled(self):
        self.assertTrue(set(OFFICIAL) <= set(self.base))
        self.assertNotIn("632600", self.base)  # already in web_city_base_k7_2023.csv with the same four figures
        self.assertIn("632600", {r["行政区划代码"] for r in read(MANUAL / "web_city_base_k7_2023.csv")})

    def test_source_names_the_archive_and_the_official_address(self):
        for code, url in OFFICIAL.items():
            r = self.base[code]
            self.assertEqual(r["原表直链"], f"https://web.archive.org/web/{STAMP[code]}/{url}", code)
            self.assertIn("web.archive.org", r["数据口径"], code)
            self.assertIn(url, r["数据口径"], code)
            self.assertIn(f"存档日期{ARCHIVE_DATE}", r["数据口径"], code)
            self.assertIn("tjj.qinghai.gov.cn", r["原表直链"], code)
            self.assertEqual(r["数据年份"], "2023", code)

    def test_each_wired_cell_equals_the_audited_value(self):
        audited = {}
        for x in read(AUDIT / "k13b_rerun_reread.csv"):
            if x["code"] in OFFICIAL and x["match"] == "是" and x["field"] in RENAMED:
                audited[(x["code"], RENAMED[x["field"]])] = x["original"].strip()
        for code in OFFICIAL:
            written = {c: self.base[code][c] for c in FIGURE_COLS if self.base[code][c]}
            self.assertTrue(written, code)
            for col, v in written.items():
                self.assertEqual(v, audited.get((code, col)), (code, col))  # digit for digit
            for col in BLANK[code]:
                self.assertEqual(self.base[code][col], "", (code, col))
        self.assertEqual(self.base["630100"]["一般公共预算收入_亿元"], "144.09")
        self.assertEqual(self.base["632800"]["一般公共预算收入_亿元"], "129.72")  # 地方 figure, not the 247.81 with the central share

    def test_西宁_2025_is_the_blind_read(self):
        r = self.k7["630100"]
        self.assertEqual(r["数据年份"], "2025")
        self.assertEqual(r["原表直链"], "https://tjj.qinghai.gov.cn/tjData/cityBulletin/202605/P020260515566721426674.pdf")
        self.assertEqual(r["一般公共预算收入_亿元"], "103.7")  # 地方; 213.4 includes the central share
        blind = {x["行政区划代码"]: x for x in read(AUDIT / "k7_blind.csv")}["630100"]
        names = {"地区生产总值_亿元": "地区生产总值(亿元)", "第一产业_亿元": "第一产业增加值(亿元)", "第二产业_亿元": "第二产业增加值(亿元)",
                 "第三产业_亿元": "第三产业增加值(亿元)", "年末常住人口_万人": "年末常住人口(万人)", "一般公共预算收入_亿元": "一般公共预算收入(亿元)",
                 "社会消费品零售总额_亿元": "社会消费品零售总额(亿元)", "城镇居民人均可支配收入_元": "城镇居民人均可支配收入(元)",
                 "农村居民人均可支配收入_元": "农村居民人均可支配收入(元)"}
        for col, name in names.items():
            self.assertEqual(r[col], blind[name], col)
        for col in ("人均地区生产总值_元", "财政总收入_亿元", "全体居民人均可支配收入_元"):
            self.assertEqual(r[col], "", col)


if __name__ == "__main__":
    unittest.main()
