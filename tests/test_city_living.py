"""Three official tables wired into the build: 70-city house price indices, air-quality ranks of the 168 key cities, and
Beijing's 16-district economy (yearbook 2024). Readers, pinned values, null handling, the exclusions, the one deliberate
difference from a delivered file, and the built files."""

import csv
import json
import re
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from pipeline.build import city_detail as cd
from pipeline.build import city_living as L
from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.sources import cn_city_detail_bj_econ as bje

INCOMING = ROOT.parent / "incoming"
HOUSE_IN = INCOMING / "v14-bundle" / "city_living_house70.csv"
AIR_IN = INCOMING / "v14-bundle" / "city_living.csv"
BJ_IN = INCOMING / "web-v3" / "beijing-yearbook" / "bj_district_yearbook.csv"
PARAPHRASE = "原表注：该市站点受人为干扰，对当月六项污染物浓度作最大值替代处理"


def built_cities():
    return {c["code"]: c for c in json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))}


class House70(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blocks, cls.left = L.read_house70()

    def test_70_rows_read_69_attached_and_dali_left_out(self):
        self.assertEqual(len(self.blocks), 69)
        self.assertEqual([x["code"] for x in self.left], ["532900"])  # 大理白族自治州: the table covers its urban districts only
        self.assertNotIn("532900", self.blocks)
        self.assertIn("市辖区", self.left[0]["why"])

    def test_municipalities_are_in(self):
        for code in ("110000", "120000", "310000", "500000"):
            self.assertIn(code, self.blocks)

    def test_pinned_values_are_indices_with_one_decimal(self):
        b = self.blocks["110000"]
        self.assertEqual(b["new"], {"mom": 100.0, "yoy": 101.7, "avg": 103.5})
        self.assertEqual(b["used"], {"mom": 98.8, "yoy": 97.8, "avg": 101.6})
        self.assertEqual(b["period"], "2023年12月")

    def test_note_and_source_are_the_printed_ones(self):
        for b in self.blocks.values():
            self.assertEqual(b["note"], "调查范围：各城市的市辖区，不包括县。")
            self.assertTrue(b["source_url"].startswith("https://"))
            self.assertIn("70个大中城市商品住宅销售价格变动情况", b["source_table"])

    def test_every_value_is_a_printed_cell(self):
        with open(L.HOUSE_PATH, newline="", encoding="utf-8-sig") as f:
            rows = {r["6位行政区划代码"]: r for r in csv.DictReader(f)}
        for code, b in self.blocks.items():
            for (kind, k), col in L.HOUSE_COLUMNS.items():
                self.assertEqual(Decimal(str(b[kind][k])), Decimal(rows[code][col]), (code, col))

    def test_copy_is_byte_identical_to_the_delivered_file(self):
        if not HOUSE_IN.exists():
            self.skipTest("delivered file not present")
        self.assertEqual(L.HOUSE_PATH.read_bytes(), HOUSE_IN.read_bytes())

    def test_a_non_index_cell_fails(self):
        text = L.HOUSE_PATH.read_text(encoding="utf-8-sig").replace("101.7", "n/a", 1)
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "h.csv"
            p.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                L.read_house70(p)


class Air168(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blocks = L.read_air168()

    def test_43_ranks_20_front_and_23_back(self):
        self.assertEqual(len(self.blocks), 43)
        ends = [b["end"] for b in self.blocks.values()]
        self.assertEqual((ends.count("front"), ends.count("back")), (20, 23))

    def test_ranks_are_positive_and_texts_never_negative(self):
        for b in self.blocks.values():
            self.assertGreater(b["rank"], 0)
            self.assertNotIn("-", b["text"])
            self.assertEqual(b["of"], 168)
            self.assertTrue(b["text"].startswith("168个重点城市中"))
            self.assertEqual(b["title"], "2023年1—12月168个重点城市空气质量排名前20位和后20位城市名单")

    def test_ties_say_并列_and_others_do_not(self):
        by = {b["name_in_table"]: b for b in self.blocks.values()}
        self.assertTrue(by["珠海市"]["tie"])
        self.assertEqual(by["珠海市"]["text"], "168个重点城市中并列第10名")
        self.assertEqual(by["昆明市"]["text"], "168个重点城市中第14名")
        self.assertTrue(all(("并列" in b["text"]) == b["tie"] for b in self.blocks.values()))
        self.assertTrue(any(b["end"] == "back" and b["tie"] for b in self.blocks.values()))
        self.assertTrue(all(b["text"].startswith("168个重点城市中倒数") or b["text"].startswith("168个重点城市中并列倒数")
                            for b in self.blocks.values() if b["end"] == "back"))

    def test_footnote_only_for_绵阳_and_长沙_and_it_is_the_printed_one(self):
        withnote = {c for c, b in self.blocks.items() if b["note"]}
        self.assertEqual(withnote, {"510700", "430100"})
        for c in withnote:
            self.assertEqual(self.blocks[c]["note"], L.AIR_FOOTNOTE)
            self.assertTrue(self.blocks[c]["note"].startswith("注：* 绵阳市科技城新区"))
        self.assertNotIn("原表注", json.dumps(self.blocks, ensure_ascii=False))

    def test_exactly_two_cells_differ_from_the_delivered_file(self):
        if not AIR_IN.exists():
            self.skipTest("delivered file not present")
        a = list(csv.reader(AIR_IN.read_text(encoding="utf-8-sig").splitlines()))
        b = list(csv.reader(L.AIR_PATH.read_text(encoding="utf-8-sig").splitlines()))
        self.assertEqual(len(a), len(b))
        diff = [(i, j) for i, (ra, rb) in enumerate(zip(a, b)) for j, (x, y) in enumerate(zip(ra, rb)) if x != y]
        self.assertEqual(len(diff), 2)
        for i, j in diff:
            self.assertEqual((a[i][j], b[i][j]), (PARAPHRASE, L.AIR_FOOTNOTE))
            self.assertIn(a[i][0], ("绵阳市", "长沙市"))

    def test_a_negative_front_rank_fails(self):
        text = L.AIR_PATH.read_text(encoding="utf-8-sig")
        row = next(r for r in csv.reader(text.splitlines()) if r[3] == "前20位")
        bad = text.replace(f",{row[2]},前20位", f",-{row[2]},前20位", 1)
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "a.csv"
            p.write_text(bad, encoding="utf-8")
            with self.assertRaises(ValueError):
                L.read_air168(p)


class BeijingEconomy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = bje.read_economy()
        cls.doc = json.loads((WEB_DATA / "city_detail_110000.json").read_text(encoding="utf-8"))

    def rows(self):
        return {r["name"]: r["values"] for r in self.doc["economy"]["rows"]}

    def test_16_districts_and_pinned_values(self):
        self.assertEqual(len(self.src["districts"]), 16)
        r = self.rows()
        self.assertEqual(len(r), 16)
        self.assertEqual(r["东城区"]["gdp"]["value"], 3574.3466)
        self.assertEqual(r["顺义区"]["revenue"]["value"], 174.9748)

    def test_blank_cells_stay_null(self):
        r = self.rows()
        for n in ("东城区", "西城区", "石景山区"):
            self.assertIsNone(r[n]["primary"]["value"], n)
        for n in ("东城区", "西城区", "朝阳区", "丰台区", "石景山区", "海淀区"):
            self.assertIsNone(r[n]["income_rural"]["value"], n)
        self.assertIsNotNone(r["朝阳区"]["primary"]["value"])

    def test_万元_shift_keeps_every_digit(self):
        with open(bje.PATH, newline="", encoding="utf-8-sig") as f:
            cells = {r["区名"]: r for r in csv.DictReader(f)}
        for name, vals in self.rows().items():
            for key in ("gdp", "primary", "secondary", "tertiary", "revenue"):
                cell = cells[name][bje.COLUMNS[key][0]].strip()
                v = vals[key]["value"]
                if not cell:
                    self.assertIsNone(v)
                else:
                    self.assertEqual(Decimal(repr(v)) * 10000, Decimal(cell), (name, key))

    def test_units_and_decimals_are_as_printed(self):
        m = {x["key"]: x for x in self.doc["economy"]["metrics"]}
        self.assertEqual((m["retail"]["unit"], m["income"]["unit"], m["gdp"]["unit"]), ("亿元", "元", "亿元"))
        self.assertEqual(m["gdp"]["source_unit"], "万元")

    def test_notes_are_quoted_exactly(self):
        notes = "\n".join(self.doc["economy"]["notes"])
        for q in ("地区生产总值各区合计数不等于全市是由于各区的数据中扣除了划归市一级核算部分。",
                  "各区一般公共预算收入为区级口径，故分区数据之和不等于全市。",
                  "社会消费品零售总额按产业在地口径核算。",
                  "2023年地区生产总值数据为初步核算数据。",
                  "原表单位万元，照原数移位为亿元，未四舍五入"):
            self.assertIn(q, notes)
        self.assertIn("表3-41", notes)
        self.assertIn("与表3-40", notes)

    def test_source_line_and_links(self):
        e = self.doc["economy"]
        self.assertIn("北京市统计局、国家统计局北京调查总队《北京区域统计年鉴2024》", e["source"])
        self.assertEqual(e["source_url"], "https://nj.tjj.beijing.gov.cn/nj/qxnj/2024/zk/indexch.htm")
        self.assertEqual([x["label"] for x in e["links"]], ["表3-10", "表3-11", "表3-33", "表3-40", "表3-41", "表3-42"])

    def test_nothing_is_computed(self):
        keys = {k for r in self.doc["economy"]["rows"] for k in r["values"]}
        self.assertEqual(keys, set(bje.COLUMNS))
        self.assertFalse(any("share" in k or "per_" in k or "total" in k for k in keys))

    def test_copy_is_byte_identical_and_a_bad_sum_fails(self):
        if BJ_IN.exists():
            self.assertEqual(bje.PATH.read_bytes(), BJ_IN.read_bytes())
        full = next(d for d in self.src["districts"] if d["primary"] is not None)  # a district whose three sectors are printed
        text = bje.PATH.read_text(encoding="utf-8-sig").replace(f",{full['gdp']},", f",{int(full['gdp']) + 1},", 1)
        old = bje.PATH
        with tempfile.TemporaryDirectory() as t:
            bje.PATH = Path(t) / "b.csv"
            bje.PATH.write_text(text, encoding="utf-8")
            try:
                with self.assertRaises(ValueError):
                    bje.read_economy()
            finally:
                bje.PATH = old


class Built(unittest.TestCase):
    def test_cities_json_carries_69_house_and_43_air_blocks(self):
        cs = built_cities()
        self.assertEqual(sum(1 for c in cs.values() if c["house_price_index"]), 69)
        self.assertEqual(sum(1 for c in cs.values() if c["air_quality_rank"]), 43)
        self.assertIsNone(cs["532900"]["house_price_index"])

    def test_no_local_path_in_the_served_blocks(self):
        cs = built_cities()
        text = json.dumps([[c["house_price_index"], c["air_quality_rank"]] for c in cs.values()], ensure_ascii=False)
        text += (WEB_DATA / "city_detail_110000.json").read_text(encoding="utf-8")
        for bad in ("refs/", "/Users/", "incoming/", "qwen-agent"):
            self.assertNotIn(bad, text)

    def test_sources_are_registered(self):
        ids = {x["id"] for x in json.loads((WEB_DATA / "sources.json").read_text(encoding="utf-8"))}
        for sid in ("cn_city_house70_2023_12", "cn_city_air168_2023", "bj_district_yearbook_2024"):
            self.assertIn(sid, ids)

    def test_doc_registry(self):
        self.assertIn("bj_district_yearbook_2024", cd.REQUIRES)


if __name__ == "__main__":
    unittest.main()
