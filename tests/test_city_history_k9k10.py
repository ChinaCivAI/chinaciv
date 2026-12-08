"""K9/K10 city history (docs/spec/HISTORY-K9K10.md): data/manual/city_history_<abbr>_<k9|k10>.csv, wired in city_pages.

Every 数值 is re-derived here from the Kimi files and the blind re-reads (the verified value is the blind one where the two differ
as numbers, else Kimi's string), independently of tools/build_history_k9k10.py.
"""

import csv
import json
import re
import unittest
from decimal import Decimal, InvalidOperation
from pathlib import Path

from pipeline.build import city_pages as cp

CIV = Path(__file__).resolve().parent.parent
ROOT = CIV.parent
MANUAL = CIV / "data" / "manual"
INCOMING = ROOT / "incoming"
AUDIT = ROOT / "audit" / "2026-12-07"
LANES = [("k9a", "kimi-k9"), ("k9b", "kimi-k9"), ("k9c", "kimi-k9"),
         ("k10a", "kimi-k10"), ("k10b", "kimi-k10"), ("k10c", "kimi-k10")]
FILES = {abbr: MANUAL / f"city_history_{abbr}_{lane}.csv" for abbr, lane, _ in cp.CITY_HISTORY_K9K10}
# Kimi's 省 for each file
PROV = {"js": "江苏", "zj": "浙江", "sd": "山东", "sc": "四川", "fj": "福建", "hn": "湖南", "he": "河北", "jx": "江西",
        "gx": "广西", "hi": "海南", "yn": "云南省", "gs": "甘肃省"}
UNITS = {"地区生产总值": "亿元", "年末常住人口": "万人", "城镇居民人均可支配收入": "元", "农村居民人均可支配收入": "元"}
ALIASES = {"大理州": "大理白族自治州", "德宏州": "德宏傣族景颇族自治州", "怒江州": "怒江傈僳族自治州",
           "文山州": "文山壮族苗族自治州", "楚雄州": "楚雄彝族自治州", "红河州": "红河哈尼族彝族自治州",
           "西双版纳州": "西双版纳傣族自治州", "迪庆州": "迪庆藏族自治州", "湘西州": "湘西土家族苗族自治州",
           "湘西自治州": "湘西土家族苗族自治州", "临夏州": "临夏回族自治州", "甘南州": "甘南藏族自治州"}


def rows(abbr):
    with FILES[abbr].open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def all_rows():
    return [(abbr, r) for abbr in FILES for r in rows(abbr)]


def verified_source_rows():
    """Every Kimi row with its verified value."""
    out = []
    for lane, folder in LANES:
        with (INCOMING / folder / f"city_history_{lane}.csv").open(encoding="utf-8-sig", newline="") as f:
            kimi = list(csv.DictReader(f))
        with (AUDIT / f"{lane}_blind.csv").open(encoding="utf-8-sig", newline="") as f:
            blind = list(csv.DictReader(f))
        assert len(kimi) == len(blind), lane
        for k, b in zip(kimi, blind):
            kv, bv = k["数值（照原文）"].strip(), b["数值（照原文）"].strip()
            try:
                same = Decimal(kv) == Decimal(bv)
            except InvalidOperation:
                same = kv == bv
            if kv == bv + ".0":  # Kimi's string carries an xls float artefact; the blind re-read has the printed form
                kv = bv
            out.append({**k, "_lane": lane, "_value": kv if same else bv})
    return out


def same_indicator(key, s):
    """Whether a Kimi row can be the source of key: by its 指标名, or for a bare income name by its table title."""
    name = re.sub(r"[（(].*", "", s["指标名（照原文）"]).strip()
    title = re.sub(r"^\s*\d+-\d+\s*", "", s["表号和表名全名"])
    if key == "地区生产总值":
        return name in {"地区生产总值", "生产总值"}
    if key == "年末常住人口":
        return name in {"年末常住人口", "年末常住人口数", "常住人口"}
    side, other = ("城镇", ("农村", "农民")) if key.startswith("城镇") else ("农村", ("城镇",))
    if side in name or (side == "农村" and "农民" in name):
        return "可支配收入" in name or name in {side, side + "居民"}
    return name in {"可支配收入", "人均可支配收入"} and side in title and not any(o in title for o in other)


def norm(name):
    return re.sub(r"[\s 　#]", "", name)


HAVE_SOURCES = INCOMING.is_dir() and AUDIT.is_dir() and (AUDIT / "k10a_blind.csv").is_file()


class K9K10FilesTest(unittest.TestCase):
    def test_no_gdp_before_2019_from_a_volume_before_2020(self):
        for abbr, r in all_rows():
            if r["指标"] == "地区生产总值" and int(r["年份"]) < 2019:
                self.assertGreaterEqual(int(re.search(r"(\d{4})》", r["年鉴卷"]).group(1)), 2020, (abbr, r))

    def test_no_value_ends_in_a_bare_dot_zero_from_yunnan(self):
        for r in rows("yn"):
            self.assertFalse(r["数值"].endswith(".0"), r)

    def test_yunnan_income_2020_to_2024_is_wired(self):
        got = {(r["指标"], int(r["年份"])) for r in rows("yn") if r["地级代码"] == "530100"}
        for year in range(2020, 2025):
            self.assertIn(("城镇居民人均可支配收入", year), got)
            self.assertIn(("农村居民人均可支配收入", year), got)

    def test_every_file_is_registered_and_present(self):
        registered = {p for p, *_ in cp.CITY_HISTORY_FILES}
        for path in FILES.values():
            self.assertTrue(path.is_file(), path)
            self.assertIn(path, registered)

    def test_four_keys_their_units_and_volume_form(self):
        for abbr, r in all_rows():
            self.assertEqual(UNITS.get(r["指标"]), r["单位"], (abbr, r))
            self.assertRegex(r["年鉴卷"], r"^《[^《》]+20\d\d》$")
            self.assertRegex(r["表号"], r"^\d+-\d+$")
            self.assertRegex(r["数值"], r"^\d+(\.\d+)?$")

    def test_no_duplicate_city_indicator_year(self):
        seen = set()
        for abbr, r in all_rows():
            k = (r["地级代码"], r["指标"], r["年份"])
            self.assertNotIn(k, seen, (abbr, k))
            seen.add(k)

    def test_population_only_from_2020_and_from_2021_or_later_volumes(self):
        for abbr, r in all_rows():
            if r["指标"] == "年末常住人口":
                self.assertGreaterEqual(int(r["年份"]), 2020, r)
                self.assertGreaterEqual(int(re.search(r"(20\d\d)》", r["年鉴卷"]).group(1)), 2021, r)

    def test_held_provinces_volumes_and_indicators_are_absent(self):
        held_prefixes = ("34", "63", "64", "65")  # 安徽, 青海, 宁夏, 新疆
        for abbr, r in all_rows():
            self.assertFalse(r["地级代码"].startswith(held_prefixes), r)
            self.assertNotIn(r["年鉴卷"], {"《江苏统计年鉴2015》", "《江苏统计年鉴2018》", "《江苏统计年鉴2020》"})
            if abbr == "hi":
                self.assertNotEqual(r["指标"], "地区生产总值", r)
            if abbr == "js":
                self.assertNotEqual(r["指标"], "年末常住人口", r)  # 3-6 prints no 年末; the site leaves 江苏 population empty
        for p in MANUAL.glob("city_history_*_k*.csv"):
            self.assertNotRegex(p.name, r"_(ah|nx|qh|xj)_")

    def test_no_k9k10_city_is_in_an_older_history_file(self):
        h = cp.load_city_history()  # raises on a code in two files
        for abbr, r in all_rows():
            self.assertIn(r["地级代码"], h)

    def test_sichuan_quote_and_notes_carry_the_volume(self):
        h = cp.load_city_history()
        notes = h["510100"]["notes"]
        self.assertIn(f"《四川统计年鉴2024》表 9-7、9-11 注：“{cp.SC_INCOME_QUOTE}”", notes)
        self.assertIn("《四川统计年鉴2025》表 2-7 注：本表按当年价格计算。", notes)
        self.assertNotIn(cp.K9K10_POP, h["370100"]["notes"])  # 山东 has no population rows
        self.assertIn(cp.K9K10_POP, h["330100"]["notes"])
        for code, blk in h.items():
            for n in blk["notes"]:
                self.assertFalse(n.isascii(), (code, n))
                self.assertNotIn("a)", n)  # the English translations are not carried

    def test_named_corrected_cells(self):
        want = {("510900", "农村居民人均可支配收入", "2017"): "13579",  # 遂宁
                ("450100", "城镇居民人均可支配收入", "2016"): "30728",  # 南宁
                ("450100", "农村居民人均可支配收入", "2016"): "11398",
                ("450700", "地区生产总值", "2017"): None,  # 钦州: corrected to 1309.82, then dropped (2019 年前, 《广西统计年鉴2018》)
                ("450100", "城镇居民人均可支配收入", "2014"): "26540",
                ("450900", "年末常住人口", "2023"): "582.41"}  # 玉林
        got = {(r["地级代码"], r["指标"], r["年份"]): r["数值"] for _, r in all_rows()}
        for k, v in want.items():
            self.assertEqual(got.get(k), v, k)

    def test_served_page_matches_the_file(self):
        for code in ("330100", "450100", "530100"):  # 杭州, 南宁, 昆明
            page = json.loads((cp.WEB_DATA / "c" / f"{code}.json").read_text(encoding="utf-8"))["history"]
            served = {(i["key"], p["year"]): p["value"] for i in page["indicators"] for p in i["series"]}
            for _, r in all_rows():
                if r["地级代码"] == code:
                    self.assertEqual(served.get((r["指标"], int(r["年份"]))), r["数值"], r)

    def test_no_vendor_or_path_in_the_files(self):
        for path in FILES.values():
            text = path.read_text(encoding="utf-8").lower()
            for bad in ("kimi", "qwen", "claude", "/users/", "incoming/", "refs/", "http"):
                self.assertNotIn(bad, text, path.name)


@unittest.skipUnless(HAVE_SOURCES, "incoming/ or audit/ is not on this machine")
class K9K10VerifiedValueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = verified_source_rows()
        cls.cities = {c["code"]: c for c in json.loads((CIV / "web" / "data" / "cities.json").read_text(encoding="utf-8"))}

    def names(self, code):
        c = self.cities[code]
        out = {c["full"], c["name"], c["name"] + "市"} if c.get("full") else {c["name"], c["name"] + "市"}
        out |= {a for a, full in ALIASES.items() if full in out}
        return out

    def test_every_value_equals_a_verified_source_cell(self):
        index = {}
        for s in self.src:
            vy = re.search(r"(20\d\d)", s["年鉴卷名"])
            tab = re.match(r"\s*(\d+-\d+)", s["表号和表名全名"])
            if vy and tab:
                index.setdefault((s["省"], s["年份"].strip(), vy.group(1), tab.group(1)), []).append(s)
        n = 0
        for abbr, r in all_rows():
            vy = re.search(r"(20\d\d)》", r["年鉴卷"]).group(1)
            cands = [s for s in index.get((PROV[abbr], r["年份"], vy, r["表号"]), [])
                     if norm(s["地区名（照原文）"]) in self.names(r["地级代码"]) and same_indicator(r["指标"], s)]
            self.assertTrue(cands, (abbr, r))
            self.assertIn(r["数值"], {s["_value"] for s in cands}, (abbr, r))
            n += 1
        self.assertGreater(n, 4000)


if __name__ == "__main__":
    unittest.main()
