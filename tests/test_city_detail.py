"""District detail for Shanghai (V10 batch, city file V11) and Beijing (V11 batch): the local transcriptions, the builder's files, its check."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import city_detail as cd
from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.sources import SOURCES
from pipeline.sources import cn_city_detail as sh
from pipeline.sources import cn_city_detail_bj as bj
from pipeline.sources import cn_city_detail_gd as gd

BY_ID = {s.id: s for s in SOURCES}
BUNDLE = ROOT.parent / "incoming" / "v11-bundle"  # V11 repeats the Shanghai files (districts and history unchanged; the city file gained the R&D rows)


def payload():
    return BY_ID["sh_district_detail_2024"].process()


class Source(unittest.TestCase):
    def test_registered_with_the_licence_line(self):
        s = BY_ID["sh_district_detail_2024"]
        self.assertEqual(s.info.license, "版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。")
        self.assertEqual(len(s.local_files()), 3)

    def test_sixteen_districts_and_the_census_total(self):
        d = payload()["districts"]
        self.assertEqual(len(d), 16)
        self.assertEqual(sum(r["pop2020"] for r in d), 24870895)
        self.assertEqual(round(sum(r["area_km2"] for r in d), 2), 6340.50)
        self.assertEqual(round(sum(r["pop2023_wan"] for r in d), 2), 2487.45)
        self.assertEqual(round(sum(r["migrants_wan"] for r in d), 2), 1007.28)

    def test_xuhui_gdp_is_held_back_and_blank_stays_none(self):
        d = {r["name"]: r for r in payload()["districts"]}
        self.assertIsNone(d["徐汇区"]["gdp"])
        self.assertTrue(d["徐汇区"]["gdp_held_back"])
        self.assertEqual(d["黄浦区"]["gdp"], 3157.30)
        self.assertEqual(d["浦东新区"]["gdp"], 16715.15)
        self.assertEqual(d["静安区"]["gdp"], 2846.03)
        # only three districts have bulletin economy figures; revenue (table 4.3) is separate and has all 16
        with_econ = {r["name"] for r in d.values() if any(r[k] is not None for k in ("gdp", "industry", "retail"))}
        self.assertEqual(with_econ, {"黄浦区", "浦东新区", "静安区"})
        self.assertFalse(any(r[k] == 0 for r in d.values() for k in sh.ECON_KEYS))

    def test_revenue_is_the_district_level_figure_for_all_16(self):
        d = {r["name"]: r for r in payload()["districts"]}
        self.assertTrue(all(r["revenue"] is not None and r["revenue_basis"] == "区级" for r in d.values()))
        self.assertEqual(d["黄浦区"]["revenue"], 282.18)  # V7's 803.80 (全口径) is gone
        self.assertEqual(d["浦东新区"]["revenue"], 1300.81)
        self.assertEqual(d["崇明区"]["revenue"], 102.65)
        self.assertEqual(round(sum(r["revenue"] for r in d.values()), 2), 4458.78)

    def test_33_indicators_none_skipped(self):
        p = payload()
        self.assertEqual(len(p["indicators"]), 33)  # 31 in V10; V11 filled in the two R&D rows that V10 had skipped
        self.assertEqual(p["indicators_skipped"], [])
        self.assertTrue(all(i["table_no"].startswith("表") and i["unit"] and i["year"] == 2023 for i in p["indicators"]))

    def test_history_is_28_points_with_units_kept_and_the_2010_figure_settled(self):
        h = {r["year"]: r for r in payload()["history"]}
        self.assertEqual(sorted(h), [1953, 1964, 1982, 1990] + list(range(2000, 2024)))
        self.assertEqual((h[1953]["value"], h[1953]["unit"]), (620.44, "万人"))
        self.assertEqual((h[2000]["value"], h[2000]["unit"]), (16737734, "人"))
        self.assertEqual((h[2010]["value"], h[2010]["unit"]), (23019148, "人"))
        self.assertEqual((h[2012]["value"], h[2012]["text"], h[2012]["unit"]), (2398.5, "2398.50", "万人"))
        self.assertEqual({y for y, r in h.items() if r["census"]}, {1953, 1964, 1982, 1990, 2000, 2010, 2020})
        self.assertEqual(h[2010]["status"], "已定案")
        self.assertNotIn("other_official", h[2010])

    def test_copies_are_byte_identical_to_the_bundle(self):
        pairs = [(sh.DISTRICTS_PATH, "sh_districts.csv"), (sh.INDICATORS_PATH, "sh_city.csv"), (sh.HISTORY_PATH, "sh_history.csv")]
        for mine, name in pairs:
            theirs = BUNDLE / name
            if theirs.exists():
                self.assertEqual(mine.read_bytes(), theirs.read_bytes(), name)

    def test_history_header_is_found_at_the_end(self):
        rows = sh.read_rows(sh.HISTORY_PATH)
        self.assertEqual(rows[-1], sh.HISTORY_HEADER)
        self.assertEqual(rows[0][0], "1953")

    def test_a_changed_district_total_fails_loudly(self):
        with tempfile.TemporaryDirectory() as t:
            bad = Path(t) / "d.csv"
            with open(sh.DISTRICTS_PATH, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            rows[1][2] = str(int(rows[1][2]) + 1)
            with open(bad, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows(rows)
            old = sh.DISTRICTS_PATH
            sh.DISTRICTS_PATH = bad
            try:
                with self.assertRaises(ValueError):
                    sh.read_districts()
            finally:
                sh.DISTRICTS_PATH = old


class Builder(unittest.TestCase):
    def doc(self):
        return cd.sh_doc(payload())

    def test_blocks_and_sources(self):
        d = self.doc()
        for k in ("districts", "economy", "indicators", "history"):
            self.assertTrue(d[k]["source"], k)
        self.assertEqual(len(d["districts"]["rows"]), 16)
        self.assertEqual(len(d["indicators"]["rows"]), 33)  # V11: +2 R&D rows
        self.assertEqual(len(d["history"]["rows"]), 28)

    def test_new_columns_and_their_labels(self):
        cols = {c["key"]: c for c in self.doc()["districts"]["columns"]}
        self.assertEqual((cols["revenue"]["unit"], cols["revenue"]["basis"]), ("亿元", "区级"))
        self.assertIn("表4.3", cols["revenue"]["tip"])
        self.assertEqual(cols["pop2023_wan"]["label"], "2023年末常住人口")
        self.assertIn("表4.3", self.doc()["districts"]["source"])

    def test_indicators_are_grouped_in_order(self):
        d = self.doc()["indicators"]
        self.assertEqual(d["groups"], ["人口", "经济与贸易", "交通与港口", "教育科技", "卫生"])
        seen = [r["group"] for r in d["rows"]]
        self.assertEqual(seen, sorted(seen, key=d["groups"].index))
        self.assertEqual({g: seen.count(g) for g in d["groups"]}, {"人口": 3, "经济与贸易": 5, "交通与港口": 15, "教育科技": 4, "卫生": 6})  # 教育科技 had 2; V11 added the two R&D rows

    def test_an_ungrouped_indicator_fails_the_build(self):
        with self.assertRaises(ValueError):
            cd._grouped([{"name": "新指标"}])

    def test_age_column_is_labelled_derived(self):
        col = next(c for c in self.doc()["districts"]["columns"] if c["key"] == "age60")
        self.assertTrue(col["derived"])
        self.assertIn("按年鉴表2.12", col["tip"]); self.assertEqual(col["year"], 2020)

    def test_held_back_figure_is_not_in_the_file(self):
        d = self.doc()
        xu = next(r for r in d["economy"]["rows"] if r["name"] == "徐汇区")
        self.assertEqual(xu["values"]["gdp"], {"value": None, "held_back": True})
        self.assertNotIn("2853.58", json.dumps(d, ensure_ascii=False))
        self.assertIn("没有采用", "".join(d["economy"]["notes"]))

    def test_history_units_are_not_converted_and_notes_name_the_2010_choice(self):
        d = self.doc()["history"]
        r = {h["year"]: h for h in d["rows"]}
        self.assertEqual((r[1953]["value"], r[1953]["unit"]), (620.44, "万人"))
        self.assertEqual((r[2020]["value"], r[2020]["unit"]), (24870895, "人"))
        notes = "".join(d["notes"])
        self.assertIn("23,019,148", notes)
        self.assertIn("不采用", notes)

    def test_no_local_path_reaches_the_served_doc(self):
        text = json.dumps(self.doc(), ensure_ascii=False)
        for bad in ("refs/", "/Users/", "incoming/", "sh_census2010"):
            self.assertNotIn(bad, text)

    def test_registry_matches_the_files(self):
        self.assertEqual(cd.PRODUCES, ["city_detail.json", "city_detail_310000.json", "city_detail_110000.json"]
                         + [f"city_detail_{c}.json" for c in cd.GD_CITIES])
        self.assertEqual(len(cd.GD_CITIES), 21)
        # one source file serves all 21 Guangdong cities, so it is required once
        self.assertEqual(cd.REQUIRES, ["sh_district_detail_2024", "bj_district_detail_2024", "gd_city_detail_2024", "bj_district_yearbook_2024"])


def bj_payload():
    return BY_ID["bj_district_detail_2024"].process()


class BeijingSource(unittest.TestCase):
    def test_registered_with_three_local_files(self):
        s = BY_ID["bj_district_detail_2024"]
        self.assertEqual(s.info.license, "版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。")
        self.assertEqual([f["file"] for f in s.local_files()],
                         ["data/manual/qwen_bj_districts_v11.csv", "data/manual/qwen_bj_city_v11.csv", "data/manual/qwen_bj_history_v11.csv"])

    def test_sixteen_districts_census_sum_and_table_totals(self):
        d = {r["name"]: r for r in bj_payload()["districts"]}
        self.assertEqual(len(d), 16)
        self.assertEqual(sum(r["pop2020"] for r in d.values()), 21893095)
        self.assertEqual(d["朝阳区"]["pop2023_wan"], 344.6)
        self.assertEqual(round(sum(r["pop2023_wan"] for r in d.values()), 1), 2185.8)

    def test_blank_cells_stay_none(self):
        d = {r["name"]: r for r in bj_payload()["districts"]}
        self.assertIsNone(d["东城区"]["towns"])      # the core districts have no 建制镇 cell
        self.assertIsNone(d["东城区"]["townships"])
        self.assertIsNone(d["东城区"]["rural_wan"])  # blank in table 3-4 (the delivered file had 0.0; corrected)
        self.assertEqual(d["东城区"]["subdistricts"], 17)

    def test_copies_differ_from_the_bundle_only_in_the_five_corrected_cells(self):
        # history is byte-identical; districts differ in 3 lines (乡村人口 of 东城, 西城, 石景山: blank, not 0.0) and the
        # indicators in 2 (建筑业总产值 14318.5; 地区货物进出口总值 in 亿美元): incoming/v11-bundle/VERIFY-beijing.md
        for mine, name, n in ((bj.DISTRICTS_PATH, "bj_districts.csv", 3), (bj.INDICATORS_PATH, "bj_city.csv", 2), (bj.HISTORY_PATH, "bj_history.csv", 0)):
            theirs = BUNDLE / name
            if theirs.exists():
                a, b = mine.read_bytes().splitlines(), theirs.read_bytes().splitlines()
                self.assertEqual(len(a), len(b), name)
                self.assertEqual(sum(x != y for x, y in zip(a, b)), n, name)

    def test_the_two_corrected_indicators(self):
        rows = {i["name"]: i for i in bj_payload()["indicators"]}
        self.assertEqual(rows["建筑业总产值"]["value"], 14318.5)
        self.assertEqual((rows["地区货物进出口总值"]["value"], rows["地区货物进出口总值"]["unit"]), (5187.5, "亿美元"))

    def test_history_two_kinds_never_merged(self):
        h = bj_payload()["history"]
        census = [r for r in h if r["census"]]
        ends = [r for r in h if not r["census"]]
        self.assertEqual([r["year"] for r in census], [1953, 1964, 1982, 1990, 2000, 2010, 2020])
        self.assertEqual([r["year"] for r in ends], list(range(2000, 2024)))
        for y in (2000, 2010, 2020):  # in both kinds, with different values
            self.assertNotEqual(next(r["value"] for r in census if r["year"] == y), next(r["value"] for r in ends if r["year"] == y))
        self.assertTrue(all(r["unit"] == "万人" for r in h))

    def test_an_added_column_figure_fails_loudly(self):
        with tempfile.TemporaryDirectory() as t:
            bad = Path(t) / "d.csv"
            with open(bj.DISTRICTS_PATH, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            rows[1][rows[0].index("2023年地区生产总值_亿元")] = "1"
            with open(bad, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows(rows)
            old = bj.DISTRICTS_PATH
            bj.DISTRICTS_PATH = bad
            try:
                with self.assertRaises(ValueError):
                    bj.read_districts()
            finally:
                bj.DISTRICTS_PATH = old


class BeijingBuilder(unittest.TestCase):
    def doc(self):
        return cd.bj_doc(bj_payload())

    def test_sixteen_rows_census_sum_and_no_empty_column(self):
        d = self.doc()["districts"]
        self.assertEqual(len(d["rows"]), 16)
        self.assertEqual(d["total_pop_2020"], 21893095)
        self.assertEqual(sum(r["pop2020"] for r in d["rows"]), 21893095)
        keys = [c["key"] for c in d["columns"]]
        self.assertEqual(keys, ["pop2020", "pop2023_wan", "migrants_wan", "urban_wan", "rural_wan", "density", "births", "deaths",
                                "subdistricts", "towns", "townships"])
        for c in d["columns"]:  # a column is shown only when some district has a figure
            self.assertTrue(any(r[c["key"]] is not None for r in d["rows"]), c["key"])
        for absent in ("gdp", "revenue", "retail", "area_km2", "age60"):
            self.assertNotIn(absent, keys)

    def test_nulls_stay_null_and_chaoyang_is_344_6(self):
        rows = {r["name"]: r for r in self.doc()["districts"]["rows"]}
        self.assertEqual(rows["朝阳区"]["pop2023_wan"], 344.6)
        self.assertIsNone(rows["东城区"]["towns"])
        self.assertIsNone(rows["东城区"]["rural_wan"])

    def test_no_economy_block_without_the_yearbook_and_every_block_has_a_source(self):
        d = self.doc()  # the V11 batch alone has no economy tables; the yearbook file is added in build()
        self.assertNotIn("economy", d)
        for k in ("districts", "indicators", "history"):
            self.assertTrue(d[k]["source"], k)
        self.assertEqual(len(d["indicators"]["rows"]), 51)
        self.assertEqual(len(d["history"]["rows"]), 31)

    def test_history_is_split_and_keeps_each_row_basis(self):
        h = self.doc()["history"]
        self.assertTrue(h["split"])
        self.assertEqual({r["basis"] for r in h["rows"] if not r["census"]}, {"年末常住人口"})
        self.assertTrue(all("全国人口普查" in r["basis"] for r in h["rows"] if r["census"]))
        self.assertEqual(next(r for r in h["rows"] if r["year"] == 2020 and not r["census"])["text"], "2189.0")  # printed decimal kept

    def test_every_indicator_is_grouped_and_units_not_converted(self):
        d = self.doc()["indicators"]
        self.assertEqual(d["groups"], list(cd.BJ_INDICATOR_GROUPS))
        gdp = next(r for r in d["rows"] if r["label"] == "地区生产总值")
        self.assertEqual((gdp["text"], gdp["unit"], gdp["year"]), ("43760.7", "亿元", 2023))

    def test_nothing_is_computed_and_no_local_path_reaches_the_doc(self):
        text = json.dumps(self.doc(), ensure_ascii=False)
        for bad in ("refs/", "/Users/", "incoming/", "qwen-agent", "age60"):
            self.assertNotIn(bad, text)

    def test_served_file_has_the_yearbook_economy_and_no_question_column(self):
        doc = json.loads((WEB_DATA / "city_detail_110000.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["code"], "110000")
        self.assertEqual(len(doc["economy"]["rows"]), 16)
        self.assertIn("110000", json.loads((WEB_DATA / "city_detail.json").read_text())["ids"])


BUNDLE_GD = ROOT.parent / "incoming" / "v24a-bundle" / "unz"


def _rows(path):
    """The CSV read independently of the source module (plain csv, no validation)."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


class GuangdongSource(unittest.TestCase):
    def test_registered_with_the_licence_line_and_two_local_files(self):
        s = BY_ID["gd_city_detail_2024"]
        self.assertEqual(s.info.license, "版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。")
        self.assertEqual(len(s.local_files()), 2)

    def test_counts(self):
        p = BY_ID["gd_city_detail_2024"].process()["cities"]
        self.assertEqual(len(p), 21)
        self.assertEqual(sum(len(c["rows"]) for c in p.values()), 1794)
        with_counties = {k for k, c in p.items() if c["counties"]}
        self.assertEqual(len(with_counties), 19)
        self.assertEqual(set(p) - with_counties, {"441900", "442000"})  # 东莞 and 中山 have no county tables
        self.assertEqual(sum(len(c["counties"]["rows"]) for c in p.values() if c["counties"]), 122)
        self.assertEqual(len(p["440100"]["counties"]["columns"]), 32)

    def test_copies_are_byte_identical_to_the_delivery(self):
        for mine, name in ((gd.CITY_PATH, "city_more_gd.csv"), (gd.COUNTY_PATH, "county_gd.csv")):
            theirs = BUNDLE_GD / name
            if theirs.exists():
                self.assertEqual(mine.read_bytes(), theirs.read_bytes(), name)

    def test_blank_cells_are_none_never_zero(self):
        p = BY_ID["gd_city_detail_2024"].process()["cities"]
        blanks = [(c["name"], r["table_no"], r["indicator"]) for c in p.values() for r in c["rows"] if r["text"] is None]
        self.assertTrue(blanks)
        self.assertTrue(all(r["value"] is None for c in p.values() for r in c["rows"] if r["text"] is None))
        self.assertTrue(all(r["remark"] for c in p.values() for r in c["rows"] if r["text"] is None))
        # the one printed "…" (江海区 禽肉产量) and the cells the table leaves out are None
        jm = next(k for k in p["440700"]["counties"]["rows"] if k["name"] == "江海区")
        self.assertEqual([c for c in jm["cells"] if c[1] == "禽肉产量"][0][2:], [None, None])

    def test_figures_are_the_cells_text_as_printed(self):
        p = BY_ID["gd_city_detail_2024"].process()["cities"]["440100"]
        r = {(x["table_no"], x["indicator"]): x for x in p["rows"]}
        self.assertEqual(r[("8-3", "地方一般公共预算收入")]["text"], "1954.74")
        self.assertEqual(r[("8-3", "地方一般公共预算支出")]["text"], "2782.50")  # the trailing zero is the table's own
        self.assertEqual(r[("8-3", "地方一般公共预算支出")]["value"], 2782.5)

    def _patched(self, edit):
        """Run read_cities on a modified copy of the city CSV."""
        rows = _rows(gd.CITY_PATH)
        edit(rows)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "c.csv"
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=gd.CITY_HEADER)
                w.writeheader()
                w.writerows(rows)
            old = gd.CITY_PATH
            gd.CITY_PATH = path
            try:
                return gd.read_cities()
            finally:
                gd.CITY_PATH = old

    def test_a_row_of_another_year_fails(self):
        with self.assertRaises(ValueError):
            self._patched(lambda rows: rows[0].update({"数据年份": "2023"}))

    def test_a_non_number_fails(self):
        with self.assertRaises(ValueError):
            self._patched(lambda rows: rows[0].update({"数值": "约1954"}))

    def test_a_blank_without_a_remark_fails(self):
        with self.assertRaises(ValueError):
            self._patched(lambda rows: rows[0].update({"数值": "", "备注": ""}))

    def test_a_cell_twice_fails(self):
        with self.assertRaises(ValueError):
            self._patched(lambda rows: rows[1].update({k: rows[0][k] for k in ("地级代码", "城市", "表号", "指标")}))


class GuangdongBuilder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = BY_ID["gd_city_detail_2024"].process()
        cls.city_csv = _rows(gd.CITY_PATH)
        cls.county_csv = _rows(gd.COUNTY_PATH)

    def doc(self, code):
        return cd.gd_doc(code, self.payload)

    def test_guangzhou_blocks(self):
        d = self.doc("440100")
        self.assertEqual(set(d), {"districts", "indicators", "caveats"})  # no census, no history, no economy block
        self.assertEqual(len(d["districts"]["rows"]), 11)
        self.assertEqual(d["districts"]["row_label"], "县（市、区）")
        self.assertTrue(d["districts"]["source"] and d["indicators"]["source"])
        self.assertNotIn("pop2020", {c["key"] for c in d["districts"]["columns"]})
        self.assertEqual(len(d["indicators"]["rows"]), 80)  # was 81 before 表16-4 was shown once

    def test_every_district_figure_equals_the_csv_cell(self):
        for code, c in self.payload["cities"].items():
            if not c["counties"]:
                continue
            d = self.doc(code)
            cols = d["districts"]["columns"]
            by_label = {}
            n = {}
            for m in c["counties"]["columns"]:
                n[m["table_no"]] = n.get(m["table_no"], -1) + 1
                by_label[f"t{m['table_no'].replace('-', '_')}_{n[m['table_no']]}"] = (m["table_no"], m["indicator"])
            csv_cells = {(r["县级代码"], r["表号"], r["指标"]): r["数值"].strip() for r in self.county_csv}
            served = 0
            for row in d["districts"]["rows"]:
                for col in cols:
                    t, i = by_label[col["key"]]
                    printed = csv_cells[(row["code"], t, i)]
                    if printed in ("", "原表无", "…"):
                        self.assertIsNone(row[col["key"]], (code, row["name"], i))
                    else:
                        self.assertEqual(row[col["key"]], float(printed), (code, row["name"], i))
                        self.assertEqual(col["decimals"], len(printed.split(".")[1]) if "." in printed else 0, (code, i))
                        served += 1
            self.assertGreater(served, 0, code)

    def test_every_indicator_equals_the_csv_row_and_the_counts_add_up(self):
        csv_rows = {(r["地级代码"], r["表号"], r["指标"]): r for r in self.city_csv}
        for code in cd.GD_CITIES:
            d = self.doc(code)
            mine = [r for r in self.city_csv if r["地级代码"] == code]
            blanks = [r for r in mine if r["数值"].strip() == ""]
            twins = [r for r in mine if (r["表号"] == "8-5" and r["指标"] in ("地方一般公共预算收入", "地方一般公共预算支出"))
                     or (r["表号"] == "16-4" and r["指标"] == "社会消费品零售总额")]
            self.assertEqual(len(d["indicators"]["rows"]), len(mine) - len(blanks) - len(twins), code)
            for r in d["indicators"]["rows"]:
                self.assertEqual(r["year"], 2024)
                self.assertIsInstance(r["value"], float if "." in r["text"] else int)
                self.assertEqual(r["value"], float(r["text"]))
            texts = {(r["table_no"].removeprefix("表"), r["text"]) for r in d["indicators"]["rows"]}
            for r in mine:
                if r["数值"].strip() and r not in twins:
                    self.assertIn((r["表号"], r["数值"].strip()), texts, (code, r["指标"]))
            self.assertEqual(csv_rows[(code, "8-3", "地方一般公共预算收入")]["数值"],
                             next(x["text"] for x in d["indicators"]["rows"] if x["label"] == "地方一般公共预算收入"))

    def test_table_8_5_is_not_shown_twice_and_says_so(self):
        d = self.doc("440100")
        self.assertFalse([r for r in d["indicators"]["rows"] if r["table_no"] == "表8-5"])
        self.assertIn("表8-5 另印有与表8-3 相同", "".join(d["indicators"]["notes"]))

    def test_table_16_4_retail_is_not_shown_twice_and_says_so(self):
        for code in cd.GD_CITIES:
            d = self.doc(code)
            self.assertFalse([r for r in d["indicators"]["rows"] if r["table_no"] == "表16-4"], code)
            self.assertEqual(len([r for r in d["indicators"]["rows"] if r["label"] == "社会消费品零售总额"]), 1, code)
            self.assertIn("表16-4 另印有与表16-3 相同", "".join(d["indicators"]["notes"]))
            self.assertNotIn("独立复核", "".join(d["caveats"]))
            self.assertIn("光盘原表逐格核对", "".join(d["caveats"]))

    def test_table_16_4_that_differs_fails_the_build(self):
        import copy
        p = copy.deepcopy(self.payload)
        for r in p["cities"]["440100"]["rows"]:
            if (r["table_no"], r["indicator"]) == ("16-4", "社会消费品零售总额"):
                r["text"] = "1.00"
        with self.assertRaises(ValueError):
            cd.gd_doc("440100", p)

    def test_table_8_5_that_differs_fails_the_build(self):
        import copy
        p = copy.deepcopy(self.payload)
        for r in p["cities"]["440100"]["rows"]:
            if (r["table_no"], r["indicator"]) == ("8-5", "地方一般公共预算收入"):
                r["text"] = "1.00"
        with self.assertRaises(ValueError):
            cd.gd_doc("440100", p)

    def test_labels_are_made_exact(self):
        labels = {r["label"] for r in self.doc("440100")["indicators"]["rows"]}
        self.assertIn("固定资产投资增速：全部投资", labels)
        self.assertIn("高中在校学生数", labels)
        self.assertIn("按性别分：男比例", labels)
        self.assertIn("其中：医院(床位)", labels)
        self.assertIn("R&D活动人员：其中企业", labels)
        self.assertFalse([l for l in labels if "#" in l])

    def test_blank_cells_are_left_out_and_named(self):
        d = self.doc("440200")  # 韶关: 简易铺装路面 is blank
        self.assertNotIn("简易铺装路面", {r["label"] for r in d["indicators"]["rows"]})
        self.assertIn("简易铺装路面：原表该格空白，不显示，不当作 0", "".join(d["indicators"]["notes"]))
        self.assertFalse([r for r in d["indicators"]["rows"] if r["value"] == 0 and r["label"] in ("等外路", "简易铺装路面", "未铺装路面")])

    def test_table_1_18_covers_nine_cities_and_the_others_say_so(self):
        has = {c for c in cd.GD_CITIES if any(r["table_no"] == "表1-18" for r in self.doc(c)["indicators"]["rows"])}
        self.assertEqual(len(has), 9)
        other = next(c for c in cd.GD_CITIES if c not in has)
        self.assertIn("其余12市原表无", "".join(self.doc(other)["indicators"]["notes"]))
        self.assertNotIn("其余12市原表无", "".join(self.doc(next(iter(has)))["indicators"]["notes"]))

    def test_table_notes_are_the_printed_ones(self):
        notes = "".join(self.doc("440100")["districts"]["notes"])
        self.assertIn("表23-1 注：海丰县不包含深汕合作区地区生产总值数据。", notes)
        self.assertIn("表23-10 注：湛江含市直数据，深圳含深汕合作区数据，分县区合计小于全市。", notes)
        self.assertIn("深圳市因完成城市化，无农村居民相关数据", notes)
        self.assertIn("不当作 0", notes)
        self.assertIn("没有计算合计", notes)

    def test_a_column_empty_for_every_county_is_dropped_and_named(self):
        d = self.doc("440100")
        self.assertNotIn("糖蔗产量", {c["label"] for c in d["districts"]["columns"]})
        self.assertIn("糖蔗产量：本市各县（市、区）原表均无数据，不显示。", d["districts"]["notes"])
        self.assertEqual(len(d["districts"]["columns"]), 31)

    def test_dongguan_and_zhongshan_have_no_districts_block(self):
        for code in ("441900", "442000"):
            d = self.doc(code)
            self.assertNotIn("districts", d)
            self.assertIn("没有县（市、区）级表", "".join(d["caveats"]))
            self.assertEqual(len(d["indicators"]["rows"]), 80)  # was 81 before 表16-4 was shown once

    def test_mixed_decimals_in_one_column_fail(self):
        with self.assertRaises(ValueError):
            cd._gd_decimals(["1.0", "2"])

    def test_the_wrong_city_name_fails(self):
        import copy
        p = copy.deepcopy(self.payload)
        p["cities"]["440100"]["name"] = "佛山市"
        with self.assertRaises(ValueError):
            cd.gd_doc("440100", p)

    def test_no_local_path_reaches_a_served_doc(self):
        for code in cd.GD_CITIES:
            text = json.dumps(self.doc(code), ensure_ascii=False)
            for bad in ("refs/", "/Users/", "incoming/", "qwen-agent", "v24a"):
                self.assertNotIn(bad, text, code)

    def test_check_compares_served_files_with_the_csv(self):
        if not (WEB_DATA / "city_detail_440100.json").exists():
            self.skipTest("not built")
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "city_detail.json").write_text(json.dumps({"ids": ["440100"]}))
            doc = json.loads((WEB_DATA / "city_detail_440100.json").read_text())
            (t / "city_detail_440100.json").write_text(json.dumps(doc))
            self.assertFalse([m for lvl, m in cd.check(t) if lvl == "FAIL"])
            doc["districts"]["rows"][0]["t23_1_0"] += 1
            (t / "city_detail_440100.json").write_text(json.dumps(doc))
            self.assertTrue([m for lvl, m in cd.check(t) if lvl == "FAIL"])
            doc["districts"]["rows"][0]["t23_1_0"] -= 1
            doc["indicators"]["rows"][0]["value"] += 1
            (t / "city_detail_440100.json").write_text(json.dumps(doc))
            self.assertTrue([m for lvl, m in cd.check(t) if lvl == "FAIL"])


class Served(unittest.TestCase):
    def test_check_passes_on_the_built_files(self):
        if not (WEB_DATA / "city_detail.json").exists():
            self.skipTest("web/data/city_detail.json is not built")
        lines = cd.check(WEB_DATA)
        self.assertFalse([m for lvl, m in lines if lvl == "FAIL"], lines)
        self.assertTrue(any(lvl == "PASS" for lvl, _ in lines))

    def test_check_fails_when_a_held_back_value_is_served(self):
        if not (WEB_DATA / "city_detail_310000.json").exists():
            self.skipTest("not built")
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "city_detail.json").write_text(json.dumps({"ids": ["310000"]}))
            doc = json.loads((WEB_DATA / "city_detail_310000.json").read_text())
            doc["economy"]["rows"][3]["values"]["gdp"] = {"value": 2853.58, "held_back": True}
            (t / "city_detail_310000.json").write_text(json.dumps(doc))
            self.assertTrue(any(lvl == "FAIL" for lvl, _ in cd.check(t)))


if __name__ == "__main__":
    unittest.main()
