"""City economy figures (2023 file from Qwen, V11): the reader, the Hubei realignment, the short basis line, and the built cities.json."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import city_economy as E

ROOT = Path(__file__).resolve().parent.parent
GDP_CSV = ROOT / "data" / "manual" / "qwen_city_gdp_v11.csv"
WEB_CSV = ROOT / "data" / "manual" / "web_city_gdp_v1.csv"
WEB3_CSV = ROOT / "data" / "manual" / "web_city_gdp_v3.csv"
WEB4_CSV = ROOT / "data" / "manual" / "web_city_gdp_v4.csv"
WEB5_CSV = ROOT / "data" / "manual" / "web_city_gdp_v5.csv"
WEB7_CSV = ROOT / "data" / "manual" / "web_city_gdp_v7.csv"
WEB5_IN = ROOT.parent / "incoming" / "web-v4" / "xinjiang" / "city_gdp.csv"
WEB4_IN = ROOT.parent / "incoming" / "web-v4" / "gansu" / "city_gdp.csv"
WEB3_IN = ROOT.parent / "incoming" / "web-v3" / "merged" / "city_gdp_v3.csv"
INCOMING = ROOT.parent / "incoming" / "v11-bundle" / "city_gdp.csv"


def web_rows_with_figures():
    """The second file's rows that carry at least one figure (derived, because rows are appended over time)."""
    with open(WEB_CSV, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if any(r[c].strip() for c in E.NUMERIC)]


def web3_rows_with_figures():
    with open(WEB3_CSV, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if any(r[c].strip() for c in E.NUMERIC)]


def web4_rows_with_figures():
    with open(WEB4_CSV, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if any(r[c].strip() for c in E.NUMERIC)]


def web5_rows_with_figures():
    with open(WEB5_CSV, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if any(r[c].strip() for c in E.NUMERIC)]


def load(*parts):
    with open(ROOT.joinpath(*parts), encoding="utf-8") as f:
        return json.load(f)


class ReaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.econ, cls.left_out = E.read_city_economy(GDP_CSV)

    def test_counts(self):
        # V11 adds 辽宁 (14) and 黑龙江 (13) to V10's 61: 11 浙江 + 16 山东 + 13 湖北 + 21 广东 + 14 辽宁 + 13 黑龙江
        self.assertEqual(len(self.econ), 88)
        by_prov = {}
        for code in self.econ:
            by_prov[code[:2]] = by_prov.get(code[:2], 0) + 1
        self.assertEqual(by_prov, {"33": 11, "37": 16, "42": 13, "44": 21, "21": 14, "23": 13})
        self.assertEqual(sorted(x["name"] for x in self.left_out), ["仙桃市", "天门市", "潜江市", "神农架林区"])

    def test_anchors(self):
        self.assertEqual(self.econ["330100"]["gdp_yi"], 20059.0)  # 杭州
        self.assertEqual(self.econ["370200"]["gdp_yi"], 15760.34)  # 青岛
        self.assertEqual(self.econ["440100"]["gdp_yi"], 30355.73)  # 广州
        self.assertEqual(self.econ["330100"]["budget_revenue_yi"], 2616.81)
        self.assertEqual(self.econ["330100"]["income_urban_yuan"], 80587.0)

    def test_province_direct_units_have_codes_now_and_are_still_left_out(self):
        with open(GDP_CSV, encoding="utf-8-sig") as f:
            raw = {r["城市"]: r["行政区划代码"] for r in csv.DictReader(f)}
        self.assertEqual([raw[n] for n in ("仙桃市", "潜江市", "天门市", "神农架林区")], ["429004", "429005", "429006", "429021"])
        for code in ("429004", "429005", "429006", "429021"):
            self.assertNotIn(code, self.econ)

    def test_guangdong_and_shandong_new_figures(self):
        sz = self.econ["440300"]  # 深圳: no rural income in the table
        self.assertEqual(sz["gdp_yi"], 34606.4)
        self.assertEqual(sz["population_wan"], 1779.01)
        self.assertIsNone(sz["income_rural_yuan"])
        self.assertEqual(sz["income_all_yuan"], 76910.3)
        self.assertIsNone(sz["fiscal_total_yi"])
        self.assertEqual(self.econ["440600"]["retail_yi"], 3734.48)  # 佛山
        jn = self.econ["370100"]  # 济南: population and retail given; budget revenue is the printed 10608223 万元 shifted
        self.assertEqual((jn["population_wan"], jn["budget_revenue_yi"], jn["retail_yi"]), (943.67, 1060.8223, 5199.03))
        self.assertEqual(self.econ["370200"]["gdp_yi"], 15760.34)
        self.assertEqual(self.econ["440100"]["gdp_yi"], 30355.73)

    def test_left_out_row_still_read(self):
        # 神农架林区 40.80 is a county-level unit directly under the province: it is left out of the map
        with open(GDP_CSV, encoding="utf-8-sig") as f:
            raw = [r for r in csv.DictReader(f) if r["城市"] == "神农架林区"][0]
        self.assertEqual(raw["行政区划代码"], "429021")  # coded since V10, still not a city on the map
        self.assertEqual(float(raw["地区生产总值_亿元"]), 40.8)
        self.assertNotIn("", self.econ)

    def test_empty_stays_null(self):
        q = self.econ["370200"]  # 青岛: the 山东 table gives no 财政总收入 and no incomes
        for k in ("fiscal_total_yi", "income_urban_yuan", "income_rural_yuan", "income_all_yuan"):
            self.assertIsNone(q[k], k)
        self.assertIsNone(self.econ["330100"]["income_all_yuan"])  # 杭州: no all-residents income in the table
        for rec in self.econ.values():
            for k, v in rec.items():
                if k.endswith(("_yi", "_yuan", "_wan")):
                    self.assertTrue(v is None or v > 0, (k, v))

    def test_hubei_rows_are_realigned(self):
        wuhan = self.econ["420100"]
        self.assertEqual(wuhan["gdp_yi"], 20011.65)
        self.assertIsNone(wuhan["income_all_yuan"])
        self.assertEqual(wuhan["basis"], "2023年，XLS原表数值保留两位小数（原表多位小数已按四舍五入到两位）")
        # V11 oddity (reported, not fixed): the file's 来源表 cell for 湖北 now holds a basis-like sentence, not a table name
        self.assertEqual(wuhan["source_table"], "2023年；年鉴数；XLS（非图片）；社零原表多位小数保留两位")
        self.assertTrue(wuhan["source_url"].startswith("http://tjj.hubei.gov.cn/"))

    def test_every_row_has_a_source_and_a_basis(self):
        for code, rec in self.econ.items():
            self.assertTrue(rec["source_table"] and rec["basis"], code)
            self.assertEqual(rec["year"], 2023)

    def test_no_working_path_or_audit_note_reaches_the_reader(self):
        for code, rec in self.econ.items():
            for bad in ("refs/", "/Users/", "已双核", "合计", "差-", "vs"):
                self.assertNotIn(bad, rec["basis"], (code, bad))
            self.assertLessEqual(len(rec["basis"]), 140, code)

    def test_shandong_basis_is_short_and_honest(self):
        # the V11 file's wording plus the note on the revenue figure (the project never shows a rounded unit conversion)
        self.assertEqual(self.econ["370100"]["basis"], "2023年；年鉴数；图片转录（JPG）；一般公共预算收入原表单位万元，照原数移位为亿元，未四舍五入")
        self.assertEqual(self.econ["370200"]["basis"], self.econ["370100"]["basis"])

    def test_revenue_of_shandong_liaoning_heilongjiang_is_the_printed_wan_figure_shifted(self):
        # V11's other AI converted 万元 to 亿元 and rounded these provinces' 一般公共预算收入. Those 43 cells now hold the printed
        # 万元 figure (read from the yearbook tables, incoming/v11-bundle/VERIFY-city_gdp.md) with the decimal point moved four
        # places and no rounding: 沈阳 8008539 万元, 哈尔滨 3130744 万元, 济南 10608223 万元
        self.assertEqual(self.econ["210100"]["budget_revenue_yi"], 800.8539)
        self.assertEqual(self.econ["230100"]["budget_revenue_yi"], 313.0744)
        self.assertEqual(self.econ["370100"]["budget_revenue_yi"], 1060.8223)
        n = 0
        for code, rec in self.econ.items():
            if code[:2] in ("37", "21", "23"):
                n += 1
                self.assertIsNotNone(rec["budget_revenue_yi"], code)
                self.assertIn("未四舍五入", rec["basis"], code)
                self.assertNotIn("换算", rec["basis"], code)
        self.assertEqual(n, 43)
        self.assertIn("公共财政收入", self.econ["230100"]["basis"])  # 黑龙江's table calls it that

    def test_a_wrong_code_is_corrected_for_liaoning_chaoyang_only(self):
        # the delivered file codes 辽宁's 朝阳市 as 213200 (not a prefecture); the reader maps it to 211300
        self.assertIn("211300", self.econ)
        self.assertNotIn("213200", self.econ)
        self.assertEqual(self.econ["211300"]["gdp_yi"], 1043.7)
        with open(GDP_CSV, encoding="utf-8-sig") as f:
            self.assertIn("213200", [r["行政区划代码"] for r in csv.DictReader(f)])  # the file itself is left as delivered

    def test_short_basis_rule(self):
        sb = E.short_basis
        self.assertEqual(sb("2023年快报数据"), "2023年快报数据")  # nothing to drop
        self.assertEqual(sb("a；已双核：x；b"), "a；b")  # audit clause dropped
        self.assertEqual(sb("a；16市合计1亿元 vs 全省2亿元，差-1亿元，原表如此不调整；b"), "a；b")
        self.assertEqual(sb("2023年，值（四舍五入，原值见refs/hb_xls/0115.xls）"), "2023年，值（四舍五入）")
        self.assertEqual(sb("年末常住人口取自表3-4（括号内为公安户籍数，此处取推算值）；社零取自表18-18"), "年末常住人口取自表3-4；社会消费品零售总额取自表18-18")
        with self.assertRaises(ValueError):
            sb("refs/x only")  # nothing left
        with self.assertRaises(ValueError):
            sb("已双核：与原图一致")  # only an audit note: nothing honest is left to show
        self.assertEqual(sb("2023年；见/Users/me/x"), "2023年")  # a working path never survives

    def test_sectors_add_up_to_gdp_within_rounding(self):
        for code, rec in self.econ.items():
            if None in (rec["primary_yi"], rec["secondary_yi"], rec["tertiary_yi"]):
                continue  # V11's 黑龙江 rows give no sector split
            s = rec["primary_yi"] + rec["secondary_yi"] + rec["tertiary_yi"]
            self.assertLessEqual(abs(s - rec["gdp_yi"]), 1.01, code)

    def test_copy_differs_from_the_delivered_file_only_where_recorded(self):
        # 44 rows differ from the delivered file: the 43 一般公共预算收入 cells of 山东 16, 辽宁 14, 黑龙江 13 (the printed 万元
        # figure shifted, see above) with their 数据口径, 山东's 来源表 (names the three tables again), and 广州's 数据口径
        # (a bulletin figure, not a yearbook one). No other cell changed.
        if INCOMING.exists():
            with open(GDP_CSV, encoding="utf-8-sig", newline="") as f1, open(INCOMING, encoding="utf-8-sig", newline="") as f2:
                mine, theirs = list(csv.reader(f1)), list(csv.reader(f2))
            self.assertEqual(len(mine), len(theirs))
            rev, basis, table = (E.HEADER.index(k) for k in ("一般公共预算收入_亿元", "数据口径", "来源表"))
            changed = 0
            for a, b in zip(mine, theirs):
                if a != b:
                    changed += 1
                    free = (basis,) if a[0] == "440100" else (rev, basis, table) if a[0][:2] == "37" else (rev, basis)
                    self.assertTrue(a[0] == "440100" or a[0][:2] in ("37", "21", "23"), a[:3])
                    self.assertEqual([c for i, c in enumerate(a) if i not in free], [c for i, c in enumerate(b) if i not in free])
                    if a[0] != "440100":
                        self.assertEqual(round(float(a[rev]), 2), float(b[rev]))  # the delivered value was this one, rounded
            self.assertEqual(changed, 44)

    def _read(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            p.write_text(text, encoding="utf-8")
            return E.read_city_economy(p)

    def test_bad_input_is_refused(self):
        head = ",".join(E.HEADER)
        row = lambda gdp, link="https://x.example/t": f"330100,杭州市,浙江省,{gdp},1,2,3,,,,,,,,,基,表,{link}"  # noqa: E731
        self.assertEqual(self._read(head + "\n" + row("5"))[0]["330100"]["gdp_yi"], 5.0)
        for bad in ("0", "-3", "abc", ""):
            with self.assertRaises(ValueError, msg=bad):
                self._read(head + "\n" + row(bad))
        with self.assertRaises(ValueError):  # a misaligned row: the link cell does not hold a link
            self._read(head + "\n" + row("5", "not a link"))
        with self.assertRaises(ValueError):
            self._read("a,b\n1,2\n")

    def test_missing_file_is_no_figures(self):
        self.assertEqual(E.read_city_economy(ROOT / "no-such.csv"), ({}, []))


class SecondFileTest(unittest.TestCase):
    """data/manual/web_city_gdp_v1.csv: figures from provincial yearbooks, read strictly, several links per row."""

    HEAD = ",".join(E.HEADER)

    @staticmethod
    def row(code="510100", gdp="5", link="https://x.example/a.xls", cells=None):
        c = cells or [code, "成都市", "四川省", gdp, "1", "2", "3", "", "", "", "", "", "", "", "", "基", "表", link]
        return ",".join(c)

    def _read(self, *rows, strict=True):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            p.write_text(self.HEAD + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
            return E.read_city_economy(p, strict=strict)

    def test_counts_come_from_the_file(self):
        econ, left_out = E.read_city_economy(WEB_CSV, strict=True)
        have = web_rows_with_figures()
        self.assertTrue(have)
        self.assertEqual(sorted(econ), sorted(r["行政区划代码"] for r in have))
        with open(WEB_CSV, encoding="utf-8-sig") as f:
            total = len(list(csv.DictReader(f)))
        self.assertEqual(len(econ) + len(left_out), total)
        for rec in econ.values():
            self.assertEqual(rec["source_url"], rec["source_urls"][0])
            self.assertTrue(all(u.startswith(("http://", "https://")) for u in rec["source_urls"]))

    def test_no_code_in_both_files(self):
        first, _ = E.read_city_economy(GDP_CSV)
        second, _ = E.read_city_economy(WEB_CSV, strict=True)
        self.assertEqual(set(first) & set(second), set())
        merged, _ = E.read_all_city_economy(GDP_CSV, WEB_CSV, ROOT / "no-such.csv", ROOT / "no-such.csv", ROOT / "no-such.csv", ROOT / "no-such.csv", [])
        self.assertEqual(len(merged), len(first) + len(second))

    def test_duplicate_code_across_files_fails(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.csv", Path(d) / "b.csv"
            a.write_text(self.HEAD + "\n" + self.row() + "\n", encoding="utf-8")
            b.write_text(self.HEAD + "\n" + self.row() + "\n", encoding="utf-8")
            with self.assertRaises(ValueError) as cm:
                E.read_all_city_economy(a, b, ROOT / "no-such.csv", ROOT / "no-such.csv", ROOT / "no-such.csv", ROOT / "no-such.csv", [])
            self.assertIn("510100", str(cm.exception))
            b.write_text(self.HEAD + "\n" + self.row(code="510300") + "\n", encoding="utf-8")
            self.assertEqual(sorted(E.read_all_city_economy(a, b, ROOT / "no-such.csv", ROOT / "no-such.csv", ROOT / "no-such.csv", ROOT / "no-such.csv", [])[0]), ["510100", "510300"])

    def test_all_blank_row_is_skipped_and_reported(self):
        blank = ["510300", "自贡市", "四川省"] + [""] * 12 + ["基", "表", ""]
        econ, left_out = self._read(self.row(), self.row(cells=blank))
        self.assertEqual(list(econ), ["510100"])
        self.assertEqual(left_out, [{"name": "自贡市", "province": "四川省"}])

    def test_multi_url_split(self):
        u = ["https://a.example/1.xls", "http://a.example/2.xls", "https://a.example/3.xls"]
        for sep in (" ", " ; ", "；", ";", "  ；  "):
            link = f'"{sep.join(u)}"' if "," in sep else sep.join(u)
            econ, _ = self._read(self.row(link=link))
            self.assertEqual(econ["510100"]["source_urls"], u, repr(sep))
            self.assertEqual(econ["510100"]["source_url"], u[0])
        econ, _ = self._read(self.row(link=""))
        self.assertEqual((econ["510100"]["source_url"], econ["510100"]["source_urls"]), (None, []))

    def test_a_url_not_starting_with_http_fails(self):
        for link in ("ftp://x.example/a", "x.example/a.xls", "https://a.example/1 www.b.example/2"):
            with self.assertRaises(ValueError, msg=link):
                self._read(self.row(link=link))

    def test_second_file_is_strict_no_hubei_realignment(self):
        short17 = ",".join(self.row().split(",")[:14] + self.row().split(",")[15:])
        with self.assertRaises(ValueError):
            self._read(short17)
        self.assertEqual(len(self._read(short17, strict=False)[0]), 1)  # the first file would realign it

    def test_second_file_xx90_code_is_not_special(self):
        econ, left_out = self._read(self.row(code="429004"))
        self.assertIn("429004", econ)
        self.assertEqual(left_out, [])

    def test_second_file_basis_is_unchanged_without_audit_marker(self):
        # the basis contains commas: write it as real CSV
        import io
        buf = io.StringIO()
        csv.writer(buf).writerow(["510100", "成都市", "四川省", "5", "1", "2", "3"] + [""] * 8 + ["2023年，年鉴分市表，GDP为初步核算数；一般公共预算收入由万元换算为亿元", "表", "https://x.example/a"])
        econ, _ = self._read(buf.getvalue().strip())
        self.assertEqual(econ["510100"]["basis"], "2023年，年鉴分市表，GDP为初步核算数；一般公共预算收入由万元换算为亿元")

    def test_second_file_figures_must_be_positive(self):
        for bad in ("0", "-3", "abc"):
            with self.assertRaises(ValueError, msg=bad):
                self._read(self.row(gdp=bad))


PINNED_V3_SHA256 = "828954d2cb68d600ab1f42259e9701f731e0bb5514dc7929042276daf843cc16"


PINNED_V4_SHA256 = "1d6d47a085c94c6f338283e5d384739a19ee947a9ae66e9135eeda785dd59b05"
V4_CODES = ["620100", "620400", "620600", "620700", "620900", "621000", "621200", "622900", "623000"]  # 兰州 白银 武威 张掖 酒泉 庆阳 陇南 临夏 甘南


class ThirdFileTest(unittest.TestCase):
    """data/manual/web_city_gdp_v3.csv: 112 verified rows; notes word for word, no GDP needed, 伊犁州直 scope label."""

    @classmethod
    def setUpClass(cls):
        cls.econ, cls.left_out = E.read_city_economy(WEB3_CSV, strict=True, verbatim=True)
        with open(WEB3_CSV, encoding="utf-8-sig") as f:
            cls.rows = {r["行政区划代码"]: r for r in csv.DictReader(f)}

    def test_copy_is_byte_identical_to_the_verified_file(self):
        if WEB3_IN.exists():
            self.assertEqual(WEB3_CSV.read_bytes(), WEB3_IN.read_bytes())
        import hashlib
        self.assertEqual(hashlib.sha256(WEB3_CSV.read_bytes()).hexdigest(), PINNED_V3_SHA256)

    def test_counts(self):
        self.assertEqual(len(self.rows), 112)
        self.assertEqual(len(self.econ), 112)
        self.assertEqual(self.left_out, [])
        cells = sum(1 for r in self.rows.values() for c in E.NUMERIC if r[c].strip())
        self.assertEqual(cells, 1129)
        prov = {}
        for r in self.rows.values():
            prov[r["所属省"]] = prov.get(r["所属省"], 0) + 1
        self.assertEqual(prov, {"云南省": 16, "广西壮族自治区": 14, "内蒙古自治区": 12, "河北省": 11, "江西省": 11, "吉林省": 9, "贵州省": 9,
                                "山西省": 5, "陕西省": 5, "甘肃省": 5, "宁夏回族自治区": 5, "新疆维吾尔自治区": 5, "海南省": 2, "西藏自治区": 2, "青海省": 1})

    def test_no_overlap_with_the_earlier_files(self):
        first, _ = E.read_city_economy(GDP_CSV)
        second, _ = E.read_city_economy(WEB_CSV, strict=True)
        self.assertEqual(set(self.econ) & (set(first) | set(second)), set())
        merged, _ = E.read_all_city_economy()
        self.assertEqual(len(merged), len(first) + len(second) + len(self.econ) + len(E.read_city_economy(WEB4_CSV, strict=True, verbatim=True)[0]) + len(E.read_city_economy(WEB5_CSV, strict=True, verbatim=True)[0]) + len(E.read_city_economy(WEB7_CSV, strict=True, verbatim=True)[0]) + 8 + 9 + 4 + 2 + 2 + 4)  # + the 8 places new with web_city_base_k3_2023.csv, the 9 with web_city_base_k5_2023.csv, the 4 with web_city_base_k7_2023.csv and the 2 with web_city_base_k13_2023.csv (2023 rows read through LATEST_FILES)

    def test_overlap_with_an_earlier_file_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            a.write_text(",".join(E.HEADER) + "\n" + SecondFileTest.row() + "\n", encoding="utf-8")
            with self.assertRaises(ValueError) as cm:
                E.read_all_city_economy(GDP_CSV, a, a)
            self.assertIn("510100", str(cm.exception))

    def test_notes_reach_the_reader_word_for_word(self):
        for code, rec in self.econ.items():
            r = self.rows[code]
            self.assertEqual(rec["basis"], r["数据口径"], code)
            self.assertEqual(rec["source_table"], r["来源表"], code)
            self.assertEqual(rec["source_urls"], E.split_urls(r["原表直链"], code), code)
        self.assertIn("合计", self.econ["520400"]["basis"])  # a clause the older files' filter would have dropped
        self.assertIn("含梅河口市", self.econ["220500"]["basis"])  # 通化
        self.assertIn("磨憨", self.econ["530100"]["basis"])  # 昆明

    def test_blank_cells_are_null_and_a_row_without_gdp_shows_what_exists(self):
        wn = self.econ["610500"]  # 渭南: population and incomes, no GDP
        self.assertIsNone(wn["gdp_yi"])
        self.assertIsNotNone(wn["population_wan"])
        self.assertEqual(wn["income_all_yuan"], 27627.0)
        for rec in self.econ.values():
            for key in E.NUMERIC.values():
                self.assertTrue(rec[key] is None or rec[key] > 0)
        self.assertEqual([c for c, r in self.rows.items() if not r["地区生产总值_亿元"].strip()], ["610300", "610500", "610900", "611000"])

    def test_yili_carries_the_scope_label_and_nobody_else_does(self):
        self.assertEqual(self.econ["654000"]["scope_label"], "以下为伊犁州直数据，不是全州。")
        self.assertEqual([c for c, r in self.econ.items() if "scope_label" in r], ["654000"])
        self.assertTrue(self.rows["654000"]["数据口径"].startswith("伊犁州直口径"))

    def test_scope_label_follows_the_note(self):
        buf = ",".join(["654000", "伊犁哈萨克自治州", "新疆维吾尔自治区", "5"] + [""] * 11 + ["伊犁州直口径（不是全州）；x", "表", "https://x.example/a"])
        other = buf.replace("伊犁州直口径", "口径")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            p.write_text(",".join(E.HEADER) + "\n" + buf + "\n", encoding="utf-8")
            self.assertEqual(E.read_city_economy(p, True, True)[0]["654000"]["scope_label"], E.SCOPE_LABEL)
            p.write_text(",".join(E.HEADER) + "\n" + other + "\n", encoding="utf-8")
            self.assertNotIn("scope_label", E.read_city_economy(p, True, True)[0]["654000"])

    def test_a_working_path_in_the_notes_is_refused(self):
        for bad in ("refs/x", "/Users/a", "incoming/b", "qwen-agent"):
            row = ",".join(["510100", "成都市", "四川省", "5"] + [""] * 11 + [f"基 {bad}", "表", "https://x.example/a"])
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / "x.csv"
                p.write_text(",".join(E.HEADER) + "\n" + row + "\n", encoding="utf-8")
                with self.assertRaises(ValueError, msg=bad):
                    E.read_city_economy(p, True, True)

    def test_builder_check_passes_on_the_built_files(self):
        out = E.check(ROOT / "web" / "data")
        self.assertEqual([lvl for lvl, _ in out], ["PASS"] * 30)
        self.assertIn("1129 figures of 112 cities", out[0][1])


class FourthFileTest(unittest.TestCase):
    """data/manual/web_city_gdp_v4.csv: the nine 甘肃 cities not in the third file, read like the third."""

    @classmethod
    def setUpClass(cls):
        cls.econ, cls.left_out = E.read_city_economy(WEB4_CSV, strict=True, verbatim=True)
        with open(WEB4_CSV, encoding="utf-8-sig") as f:
            cls.rows = {r["行政区划代码"]: r for r in csv.DictReader(f)}

    def test_copy_is_byte_identical_to_the_verified_file(self):
        if WEB4_IN.exists():
            self.assertEqual(WEB4_CSV.read_bytes(), WEB4_IN.read_bytes())
        import hashlib
        self.assertEqual(hashlib.sha256(WEB4_CSV.read_bytes()).hexdigest(), PINNED_V4_SHA256)

    def test_counts_and_codes(self):
        self.assertEqual(len(self.rows), 9)
        self.assertEqual(len(self.econ), 9)
        self.assertEqual(self.left_out, [])
        self.assertEqual(sorted(self.econ), V4_CODES)
        self.assertEqual({r["所属省"] for r in self.rows.values()}, {"甘肃省"})

    def test_no_overlap_with_the_earlier_files(self):
        earlier = set()
        for path, kw in ((GDP_CSV, {}), (WEB_CSV, {"strict": True}), (WEB3_CSV, {"strict": True, "verbatim": True})):
            earlier |= set(E.read_city_economy(path, **kw)[0])
        self.assertEqual(set(self.econ) & earlier, set())
        merged, _ = E.read_all_city_economy()
        self.assertEqual(len(merged), len(earlier) + len(self.econ) + len(E.read_city_economy(WEB5_CSV, strict=True, verbatim=True)[0]) + len(E.read_city_economy(WEB7_CSV, strict=True, verbatim=True)[0]) + 8 + 9 + 4 + 2 + 2 + 4)  # + the 8 places new with web_city_base_k3_2023.csv, the 9 with web_city_base_k5_2023.csv, the 4 with web_city_base_k7_2023.csv and the 2 with web_city_base_k13_2023.csv (2023 rows read through LATEST_FILES)

    def test_overlap_with_the_third_file_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            a.write_text(",".join(E.HEADER) + "\n" + SecondFileTest.row() + "\n", encoding="utf-8")
            with self.assertRaises(ValueError) as cm:
                E.read_all_city_economy(GDP_CSV, WEB_CSV, a, a)
            self.assertIn("510100", str(cm.exception))

    def test_notes_reach_the_reader_word_for_word_and_blanks_stay_null(self):
        for code, rec in self.econ.items():
            r = self.rows[code]
            self.assertEqual(rec["basis"], r["数据口径"], code)
            self.assertEqual(rec["source_table"], r["来源表"], code)
            self.assertEqual(rec["source_urls"], E.split_urls(r["原表直链"], code), code)
            for col, key in E.NUMERIC.items():
                self.assertEqual(rec[key], float(r[col]) if r[col].strip() else None, (code, key))
        self.assertNotIn("scope_label", self.econ["620100"])

    def test_builder_check_passes_on_the_built_files(self):
        out = E.check(ROOT / "web" / "data")
        self.assertEqual([lvl for lvl, _ in out], ["PASS"] * 30)
        self.assertIn("figures of 9 cities", out[1][1])


PINNED_V5_SHA256 = "d65a3356a57e1e4c430da44167b76a1a01e35ef43cbb90c627034a404715bbb7"
V5_CODES = ["650100", "650400", "650500", "652300", "652900", "653000", "653100", "653200", "654200"]  # 乌鲁木齐 吐鲁番 哈密 昌吉 阿克苏 克州 喀什 和田 塔城


class FifthFileTest(unittest.TestCase):
    """data/manual/web_city_gdp_v5.csv: nine 新疆 prefecture-level units, read like the third and fourth."""

    @classmethod
    def setUpClass(cls):
        cls.econ, cls.left_out = E.read_city_economy(WEB5_CSV, strict=True, verbatim=True)
        with open(WEB5_CSV, encoding="utf-8-sig") as f:
            cls.rows = {r["行政区划代码"]: r for r in csv.DictReader(f)}

    def test_copy_is_byte_identical_to_the_verified_file(self):
        if WEB5_IN.exists():
            self.assertEqual(WEB5_CSV.read_bytes(), WEB5_IN.read_bytes())
        import hashlib
        self.assertEqual(hashlib.sha256(WEB5_CSV.read_bytes()).hexdigest(), PINNED_V5_SHA256)
        self.assertFalse(WEB5_CSV.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_counts_and_codes(self):
        self.assertEqual(len(self.rows), 9)
        self.assertEqual(len(self.econ), 9)
        self.assertEqual(self.left_out, [])
        self.assertEqual(sorted(self.econ), V5_CODES)
        self.assertEqual({r["所属省"] for r in self.rows.values()}, {"新疆维吾尔自治区"})

    def test_no_overlap_with_the_earlier_files(self):
        earlier = set()
        for path, kw in ((GDP_CSV, {}), (WEB_CSV, {"strict": True}), (WEB3_CSV, {"strict": True, "verbatim": True}),
                         (WEB4_CSV, {"strict": True, "verbatim": True})):
            earlier |= set(E.read_city_economy(path, **kw)[0])
        self.assertEqual(set(self.econ) & earlier, set())
        merged, _ = E.read_all_city_economy()
        self.assertEqual(len(merged), len(earlier) + len(self.econ) + len(E.read_city_economy(WEB7_CSV, strict=True, verbatim=True)[0]) + 8 + 9 + 4 + 2 + 2 + 4)  # + the 8 places new with web_city_base_k3_2023.csv, the 9 with web_city_base_k5_2023.csv, the 4 with web_city_base_k7_2023.csv and the 2 with web_city_base_k13_2023.csv (2023 rows read through LATEST_FILES)

    def test_overlap_with_an_earlier_file_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            a.write_text(",".join(E.HEADER) + "\n" + SecondFileTest.row() + "\n", encoding="utf-8")
            with self.assertRaises(ValueError) as cm:
                E.read_all_city_economy(GDP_CSV, WEB_CSV, WEB3_CSV, a, a)
            self.assertIn("510100", str(cm.exception))

    def test_notes_reach_the_reader_word_for_word_and_blanks_stay_null(self):
        for code, rec in self.econ.items():
            r = self.rows[code]
            self.assertEqual(rec["basis"], r["数据口径"], code)
            self.assertEqual(rec["source_table"], r["来源表"], code)
            self.assertEqual(rec["source_urls"], E.split_urls(r["原表直链"], code), code)
            for col, key in E.NUMERIC.items():
                self.assertEqual(rec[key], float(r[col]) if r[col].strip() else None, (code, key))
        self.assertNotIn("scope_label", self.econ["650100"])
        self.assertIn("十三师新星市", self.econ["650500"]["basis"])  # 哈密's note is shown, not dropped

    def test_spot_values_and_blanks(self):
        self.assertEqual(self.rows["650100"]["地区生产总值_亿元"], "4168.46")
        self.assertEqual(self.econ["650100"]["gdp_yi"], 4168.46)
        self.assertEqual(self.rows["653100"]["地区生产总值_亿元"], "1508.35")
        self.assertEqual(self.econ["653100"]["gdp_yi"], 1508.35)
        self.assertIsNone(self.econ["650500"]["population_wan"])  # blank cell: null, never 0
        self.assertIsNone(self.econ["650100"]["fiscal_total_yi"])

    def test_builder_check_passes_on_the_built_files(self):
        out = E.check(ROOT / "web" / "data")
        self.assertEqual([lvl for lvl, _ in out], ["PASS"] * 30)
        self.assertIn("figures of 9 cities", out[2][1])


class AttachTest(unittest.TestCase):
    def test_attach_and_name_check(self):
        cities = [{"code": "330100", "name_full": "杭州市"}, {"code": "999999", "name_full": "别处"}]
        rec = {"year": 2023, "gdp_yi": 1.0, "_name": "杭州市"}
        self.assertEqual(E.attach_economy(cities, {"330100": dict(rec), "111111": dict(rec)}), ["111111"])
        self.assertEqual(cities[0]["city_economy"], {"year": 2023, "gdp_yi": 1.0})
        self.assertNotIn("city_economy", cities[1])
        with self.assertRaises(RuntimeError):
            E.attach_economy(cities, {"330100": {**rec, "_name": "宁波市"}})


class BuiltCitiesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cities = load("web", "data", "cities.json")

    def test_cities_carry_it_and_the_rest_null(self):
        have = [c for c in self.cities if c["city_economy"]]
        # 88 from the first file (V11: V10's 61 + 辽宁 14 + 黑龙江 13) plus the second and third files' rows with figures
        self.assertEqual(len(have), 88 + len(web_rows_with_figures()) + len(web3_rows_with_figures()) + len(web4_rows_with_figures()) + len(web5_rows_with_figures()) + 2 + 8 + 9 + 4 + 2 + 2 + 4)  # + 运城 and 西安 (sixth file) + the 8 places new with web_city_base_k3_2023.csv + the 9 with web_city_base_k5_2023.csv + the 4 with web_city_base_k7_2023.csv + the 2 with web_city_base_k13_2023.csv (太原, 汉中)
        self.assertEqual(len(have), 332)  # 328 before the 4 municipalities of web_city_latest_muni_2025.csv (北京, 天津, 上海, 重庆, 2025 公报); 326 before the 2 new places of web_city_base_k13_2023.csv (西宁 and 海西, read from Wayback copies of tjj.qinghai.gov.cn pages, ruling 35); 324 before the 2 new places of web_city_base_k13_2023.csv (太原, 汉中); 320 before the 4 new places of web_city_base_k7_2023.csv; 311 before the 9 new places of web_city_base_k5_2023.csv; 303 before the 8 new places of web_city_base_k3_2023.csv; was 171 before the third file's 112, 283 before the fourth file's 9, 292 before the fifth file's 9, 301 before the sixth file's 1, 302 before 西安 joined the sixth file
        self.assertTrue(all(c["city_economy"] is None for c in self.cities if c not in have))
        self.assertEqual({c["city_economy"]["year"] for c in have}, {2023, 2024, 2025})  # latest year leads: the 66 cities of the LATEST_FILES show 2024 or 2025

    def test_anchors(self):
        by = {c["name"]: c for c in self.cities}
        self.assertEqual(by["杭州"]["city_economy"]["gdp_yi"], 23011.0)  # 2025 公报 (V28) leads
        self.assertEqual({e["year"]: e for e in by["杭州"]["city_economy_years"]}[2023]["gdp_yi"], 20059.0)  # the 2023 base figure stays as history
        self.assertEqual(by["青岛"]["city_economy"]["gdp_yi"], 17560.67)  # 青岛's 2025 公报 (web_city_latest_k7_2025.csv) leads; 15760.34 is its 2023 record
        self.assertEqual(by["青岛"]["city_economy"]["retail_yi"], 6960.7)  # the 2025 record leads; 6318.94 is the 2023 one
        self.assertEqual(by["深圳"]["city_economy"]["year"], 2025)  # latest year leads (深圳's 2025 公报, V28)
        self.assertEqual({e["year"]: e for e in by["深圳"]["city_economy_years"]}[2024]["gdp_yi"], 36801.87)  # 《广东统计年鉴2025》 stays as history
        self.assertEqual(by["深圳"]["city_economy_years"][-1]["year"], 2023)
        self.assertEqual(by["深圳"]["city_economy_years"][-1]["gdp_yi"], 34606.4)  # the 2023 figure stays, as a history year
        self.assertEqual(by["长治"]["city_economy"]["year"], 2023)  # its 2023 record (web_city_base_k7_2023.csv); no 2025 row exists

    def test_source_urls_on_every_city_with_figures(self):
        for c in self.cities:
            e = c["city_economy"]
            if e:
                self.assertTrue(e["source_urls"], c["name"])
                self.assertEqual(e["source_url"], e["source_urls"][0])
                self.assertTrue(all(u.startswith(("http://", "https://")) for u in e["source_urls"]))

    def test_yili_and_weinan_in_the_built_file(self):
        by = {c["code"]: c for c in self.cities}
        self.assertEqual(by["654000"]["city_economy"]["scope_label"], "以下为伊犁州直数据，不是全州。")
        self.assertEqual(by["610500"]["city_economy"]["gdp_yi"], 2231.76)  # 渭南's 2025 公报 (web_city_latest_k5_2025.csv) leads
        old = {e["year"]: e for e in by["610500"]["city_economy_years"]}
        self.assertIsNone(old[2023]["gdp_yi"])
        self.assertEqual(old[2023]["income_all_yuan"], 27627.0)

    def test_no_path_in_the_built_file(self):
        text = (ROOT / "web" / "data" / "cities.json").read_text(encoding="utf-8")
        for bad in ("refs/", "/Users/", "incoming/", "qwen-agent"):
            self.assertNotIn(bad, text)

    def test_no_lens_rank_or_banner_uses_it(self):
        # a partial lens would mislead: the city `gdp` field and the gdp ranks stay null for these cities
        for c in self.cities:
            if c["city_economy"] and c.get("figures_from") != "province":  # a 直辖市 also carries the province-level gdp (figures_from: province), kept next to its bulletin row
                self.assertIsNone(c["gdp"], c["name"])
                self.assertIsNone(c["ranks"]["gdp"], c["name"])


class SourceRegisteredTest(unittest.TestCase):
    def test_in_the_sources_page(self):
        src = {s["id"]: s for s in load("web", "data", "sources.json")}
        s = src["cn_city_economy2023"]
        self.assertEqual(s["license"], "版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。")
        self.assertEqual(s["files"][0]["file"], "data/manual/src_city_gdp_v11.csv")  # shown without the vendor prefix
        self.assertEqual(s["files"][1]["file"], "data/manual/web_city_gdp_v1.csv")
        self.assertEqual(s["files"][2]["file"], "data/manual/web_city_gdp_v3.csv")
        self.assertEqual(s["files"][3]["file"], "data/manual/web_city_gdp_v4.csv")
        self.assertIn("data/manual/web_city_gdp_v4.csv", s["description"])
        self.assertEqual(s["files"][4]["file"], "data/manual/web_city_gdp_v5.csv")
        self.assertIn("data/manual/web_city_gdp_v5.csv", s["description"])
        self.assertIn("新疆", s["description"])
        self.assertIn("统计公报", s["description"])
        for p in E.web_provinces(WEB3_CSV):
            self.assertIn(p, s["description"])
            self.assertIn(p, s["publisher"])
        first = [p for p, _ in E.economy_provinces(GDP_CSV)]
        self.assertEqual(first, ["浙江", "山东", "湖北", "广东", "辽宁", "黑龙江"])  # derived from the file, in its order
        for p in first:  # the first file's provinces, with their city counts, are named in the title and the publisher
            self.assertIn(p, s["title"])
            self.assertIn(p, s["publisher"])
        self.assertIn("辽宁 14 个", s["title"])
        self.assertIn("黑龙江 13 个", s["title"])
        self.assertIn("不四舍五入", s["description"])  # 万元 figures are shifted to 亿元, never rounded
        provs = E.web_provinces(WEB_CSV)
        self.assertTrue(provs)
        for p in provs:  # the provinces come from the file
            self.assertIn(p, s["description"])
        self.assertIn("各省统计年鉴 2024 分市表或各市 2023 年统计公报（" + "、".join(provs) + "…），由本项目直接从各省、市统计局网站取得并逐格复核", s["description"])


class StatsRefreshTest(unittest.TestCase):
    def test_census_figures_gained_and_none_changed(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import refresh_prefectures_stats as R

        out, gained, changed = R.refresh(ROOT / "data" / "manual" / "qwen_prefectures_v8.csv")
        self.assertEqual((gained, changed), ([], []))  # the stats file is already refreshed from v8
        have = [r for r in out[1:] if r[1].strip()]
        self.assertEqual(len(out) - 1, 337)
        self.assertEqual(len(have), 337)  # all 337 rows carry a census count: +16 (云南's 16 州市, 《云南省人口普查年鉴-2020》表 1-1, read twice independently, audit/2026-12-07/k13a_read1.csv and k13a_read2.csv; they sum to the table's province total 47209277); 321 after the 30 below; 193 before the v8 file, +25 (山西 11, 辽宁 14), +73 fetched and checked (incoming/web-v2/VERIFY.md), +30 (内蒙古 12, 青海 8, 陕西 10: Kimi K5A/K5B, blind re-read 7 Dec, audit/2026-12-07)
        by = {r[0]: r for r in out[1:]}
        self.assertEqual(by["140100"][1], "5304061")  # 太原
        self.assertEqual(by["210100"][1], "9027781")  # 沈阳


if __name__ == "__main__":
    unittest.main()


class PerRowYearTest(unittest.TestCase):
    """数据年份: the optional column, the per-file year, the duplicate rule, `city_economy_years` (temp fixture files only)."""

    HEAD = ",".join(E.HEADER)
    NEWHEAD = ",".join(E.HEADER + ["数据年份", "表注原文"])
    NO = ROOT / "no-such.csv"

    @staticmethod
    def row(code="510100", name="成都市", gdp="5.50", year=None, note=None):
        cells = [code, name, "四川省", gdp, "1", "2", "3", "", "", "", "", "", "100.0", "", "", "基", "表", "https://x.example/a"]
        if year is not None:
            cells += [str(year), note or ""]
        return ",".join(cells)

    def files(self, d, *texts):
        out = []
        for i, t in enumerate(texts):
            p = Path(d) / f"f{i}.csv"
            p.write_text(t, encoding="utf-8")
            out.append(p)
        return out

    def read_all(self, base, latest):
        return E.read_all_records(base, self.NO, self.NO, self.NO, self.NO, self.NO, latest)

    def test_headline_year_is_one_constant_and_old_files_are_2023(self):
        self.assertEqual(E.BASE_YEAR, 2023)
        self.assertFalse(hasattr(E, "HEADLINE_YEAR"))
        self.assertFalse(hasattr(E, "YEAR"))
        self.assertEqual([x.name for x in E.LATEST_FILES], ["web_city_latest_v7.csv", "web_city_latest_gd_2024.csv", "web_city_latest_hb_2024.csv", "web_city_latest_ln_2024.csv", "web_city_latest_hlj_2024.csv", "web_city_latest_jl_2024.csv", "web_city_latest_hb_2025.csv", "web_city_latest_v26c_2025.csv", "web_city_latest_v27_2025.csv", "web_city_latest_v28v29_2025.csv", "web_city_latest_v31_2025.csv", "web_city_latest_k1_2025.csv", "web_city_latest_v33_2025.csv", "web_city_latest_k1a_2025.csv", "web_city_latest_v34_2025.csv", "web_city_base_k3_2023.csv", "web_city_latest_k1k4_2025.csv", "web_city_base_k5_2023.csv", "web_city_latest_k5_2025.csv", "web_city_base_k7_2023.csv", "web_city_latest_k7_2025.csv", "web_city_base_k13_2023.csv", "web_city_latest_k13_2025.csv", "web_city_latest_k15_2025.csv", "web_city_latest_muni_2025.csv", "web_city_latest_rescue_2025.csv"])
        for name in ("qwen_city_gdp_v11.csv", "web_city_gdp_v1.csv", "web_city_gdp_v3.csv", "web_city_gdp_v4.csv", "web_city_gdp_v5.csv", "web_city_gdp_v7.csv"):
            self.assertEqual(E.FILE_YEARS[name], 2023)
        econ, _ = E.read_city_economy(WEB3_CSV, strict=True, verbatim=True)
        self.assertEqual({r["year"] for r in econ.values()}, {2023})

    def test_row_year_comes_from_the_column_and_is_checked(self):
        with tempfile.TemporaryDirectory() as d:
            ok, = self.files(d, self.NEWHEAD + "\n" + self.row(year=2025, note="表注") + "\n")
            recs, _ = E.read_records(ok, True, True, True)
            self.assertEqual(recs[0][1]["year"], 2025)
            self.assertEqual(recs[0][1]["table_note"], "表注")
            self.assertEqual(recs[0][1]["_raw"]["gdp_yi"], "5.50")
            for bad in ("2019", "2027", "abc", "", "2024.0"):
                p, = self.files(d, self.NEWHEAD + "\n" + self.row(year=bad) + "\n")
                with self.assertRaises(ValueError, msg=bad):
                    E.read_records(p, True, True, True)
            noyear, = self.files(d, self.HEAD + "\n" + self.row() + "\n")
            with self.assertRaises(ValueError):  # a file of newer figures must carry the column
                E.read_records(noyear, True, True, True)
            self.assertEqual(E.read_records(noyear, True, True)[0][0][1]["year"], 2023)

    def test_missing_figure_is_null_never_zero(self):
        with tempfile.TemporaryDirectory() as d:
            p, = self.files(d, self.NEWHEAD + "\n" + self.row(year=2024) + "\n")
            rec = E.read_records(p, True, True, True)[0][0][1]
            self.assertIsNone(rec["population_wan"])
            self.assertNotIn("population_wan", rec["_raw"])

    def test_same_code_and_year_in_two_files_fails_but_other_years_merge(self):
        with tempfile.TemporaryDirectory() as d:
            base, y24, y24b, y25 = self.files(
                d, self.HEAD + "\n" + self.row() + "\n", self.NEWHEAD + "\n" + self.row(year=2024) + "\n",
                self.NEWHEAD + "\n" + self.row(year=2024, gdp="6") + "\n", self.NEWHEAD + "\n" + self.row(year=2025, gdp="7") + "\n")
            with self.assertRaises(ValueError) as cm:
                self.read_all(base, [y24, y24b])
            self.assertIn("510100", str(cm.exception))
            base2 = Path(d) / "f4.csv"
            base2.write_text(self.NEWHEAD + "\n" + self.row(year=2023) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):  # a latest file may not repeat the headline year of the base file
                self.read_all(base, [base2])
            recs, _ = self.read_all(base, [y24, y25])
            self.assertEqual([r["year"] for r in recs["510100"]], [2025, 2024, 2023])
            headline, _ = E.read_all_city_economy(base, self.NO, self.NO, self.NO, self.NO, self.NO, [y24, y25])
            self.assertEqual(headline["510100"]["year"], 2025)  # the newest year is the headline

    def test_the_same_code_and_year_twice_in_a_file_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p, = self.files(d, self.NEWHEAD + "\n" + self.row(year=2024) + "\n" + self.row(year=2024) + "\n")
            with self.assertRaises(ValueError):
                E.read_records(p, True, True, True)

    def test_attach_puts_other_years_in_city_economy_years_newest_first(self):
        with tempfile.TemporaryDirectory() as d:
            base, y24, y25 = self.files(
                d, self.HEAD + "\n" + self.row() + "\n" + self.row("510300", "自贡市") + "\n",
                self.NEWHEAD + "\n" + self.row(year=2024, gdp="6") + "\n", self.NEWHEAD + "\n" + self.row(year=2025, gdp="7") + "\n")
            recs, _ = self.read_all(base, [y24, y25])
        cities = [{"code": "510100", "name_full": "成都市", "city_economy": None}, {"code": "510300", "name_full": "自贡市", "city_economy": None}]
        self.assertEqual(E.attach_economy(cities, recs), [])
        c, z = cities
        self.assertEqual(c["city_economy"]["year"], 2025)
        self.assertEqual(c["city_economy"]["gdp_yi"], 7.0)
        self.assertEqual([e["year"] for e in c["city_economy_years"]], [2024, 2023])
        self.assertEqual([e["gdp_yi"] for e in c["city_economy_years"]], [6.0, 5.5])
        for e in [c["city_economy"], *c["city_economy_years"]]:
            self.assertEqual({"basis", "source_table", "source_url", "source_urls"} <= set(e), True)
            self.assertNotIn("_raw", e)
            self.assertNotIn("_name", e)
        self.assertNotIn("city_economy_years", z)  # absent when empty

    def test_city_with_only_a_newer_year_has_it_as_headline(self):
        with tempfile.TemporaryDirectory() as d:
            y24, = self.files(d, self.NEWHEAD + "\n" + self.row(year=2024) + "\n")
            recs, _ = self.read_all(self.NO, [y24])
        cities = [{"code": "510100", "name_full": "成都市", "city_economy": None}]
        E.attach_economy(cities, recs)
        self.assertEqual(cities[0]["city_economy"]["year"], 2024)  # a city with only a newer year: that year is its headline
        self.assertNotIn("city_economy_years", cities[0])

    def test_check_file_compares_other_years_with_city_economy_years(self):
        with tempfile.TemporaryDirectory() as d:
            y24, = self.files(d, self.NEWHEAD + "\n" + self.row(year=2024, gdp="6") + "\n")
            recs, _ = self.read_all(self.NO, [y24])
            cities = [{"code": "510100", "name_full": "成都市", "city_economy": None}]
            E.attach_economy(cities, recs)
            web = Path(d) / "web"
            web.mkdir()
            (web / "cities.json").write_text(json.dumps(cities, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(E._check_file(web, y24)[0][0], "PASS")
            cities[0]["city_economy"]["gdp_yi"] = 9.0
            (web / "cities.json").write_text(json.dumps(cities, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(E._check_file(web, y24)[0][0], "FAIL")

    def test_built_cities_json_other_years_are_only_the_latest_file(self):
        cities = json.loads((ROOT / "web" / "data" / "cities.json").read_text(encoding="utf-8"))
        self.assertEqual(sum(1 for c in cities if "city_economy_years" in c), 290)  # + 汉中 (web_city_latest_rescue_2025.csv; its 2023 record becomes history); + 海口, 儋州 and 迪庆 (web_city_latest_k15_2025.csv; their 2023 record becomes history); + 西宁 (its 2025 row of web_city_latest_k7_2025.csv sits on the 2023 base, which becomes history); + 宜宾, 毕节, 昌都, 昌吉 and 阿克苏 of web_city_latest_k13_2025.csv (their 2023 record becomes history; 抚顺, 哈尔滨 and 大庆 already had 2024; 太原 and 汉中 have only their 2023 base); + 5 of the 6 cities of web_city_latest_k7_2025.csv (双鸭山 already had 2024); + 71 with web_city_base_k5_2023.csv and web_city_latest_k5_2025.csv (Kimi final lanes); + 43 of the 77 cities of web_city_latest_k1k4_2025.csv (the other 34 already had a newer year) + 阜阳 and 安庆, whose 2023 record came with web_city_base_k3_2023.csv + 7 of the 10 cities of web_city_latest_v34_2025.csv (河源, 云浮 and 葫芦岛 already had 2024) + 10 of the 13 cities of web_city_latest_v33_2025.csv and web_city_latest_k1a_2025.csv (吉林市, 韶关 and 汕尾 already had 2024) + 南充 (web_city_latest_k1_2025.csv) + 1 of the 4 cities of web_city_latest_v31_2025.csv (长春, 湛江 and one more already had 2024) + 19 of the 31 cities of web_city_latest_v28v29_2025.csv (the other 12 already had 2024) + web_city_latest_v7.csv (45) + web_city_latest_gd_2024.csv (21) + web_city_latest_hb_2024.csv (13) + web_city_latest_ln_2024.csv (14) + web_city_latest_hlj_2024.csv (13) + web_city_latest_jl_2024.csv (9) + 安康 and 攀枝花 (web_city_latest_v26c_2025.csv; its other 3 cities and the 13 of web_city_latest_hb_2025.csv already have a newer year) + 济南 and 临沂 (web_city_latest_v27_2025.csv; 东莞 already has 2024) + 石家庄 and 宝鸡 (web_city_latest_v26c_2025.csv, released once an official https page was found)
        self.assertTrue(all(c["city_economy"]["year"] in (2023, 2024, 2025) for c in cities if c.get("city_economy")))
        self.assertTrue(all(e["year"] < c["city_economy"]["year"] for c in cities for e in c.get("city_economy_years", [])))
        self.assertGreaterEqual(sum(1 for c in cities if c.get("city_economy")), 302)

    def test_guangzhou_2024_headline_carries_budget_retail_and_all_resident_income(self):
        cities = json.loads((ROOT / "web" / "data" / "cities.json").read_text(encoding="utf-8"))
        e = next(c for c in cities if c.get("id") == "440100" or c.get("code") == "440100")["city_economy"]
        c = next(c for c in cities if c.get("id") == "440100" or c.get("code") == "440100")
        self.assertEqual(e["year"], 2025)  # 广州's 2025 公报 (V28) leads; the 2024 yearbook record stays as history
        e = {x["year"]: x for x in c["city_economy_years"]}[2024]
        self.assertEqual((e["budget_revenue_yi"], e["retail_yi"], e["income_all_yuan"]), (1954.74, 10450.6, 77803.8))  # 表8-3, 表16-3, 表10-5
        self.assertIsNone(e["fiscal_total_yi"])
        for t in ("表8-3", "表16-3", "表10-5"):
            self.assertIn(t, e["source_table"])


class HeadlineGuardTest(unittest.TestCase):
    """`pipeline check` refuses a headline year that covers fewer than 302 cities (the guard against a premature switch)."""

    def run_check(self, cities):
        from pipeline import check

        r = check.Report(quiet=True)
        check._check_city_economy_headline(r, cities)
        return [lv for lv, _ in r.lines]

    def cities(self, n, year=2023, **extra):
        return [{"id": f"c{i}", "name": f"c{i}", "city_economy": {"year": year}, **extra} for i in range(n)]

    def test_coverage_floor(self):
        self.assertEqual(self.run_check(self.cities(302)), ["PASS"])
        self.assertEqual(self.run_check(self.cities(301)), ["FAIL"])
        self.assertEqual(self.run_check(self.cities(400, year=2024)), ["FAIL"])  # no city carries a 2023 record at all
        self.assertEqual(self.run_check([{"id": "x", "name": "x"}]), [])  # no city_economy field at all: nothing to guard

    def test_city_economy_years_shape(self):
        ok = self.cities(302, year=2025, city_economy_years=[{"year": 2024}, {"year": 2023}])
        self.assertEqual(self.run_check(ok), ["PASS"])
        for bad in ([{"year": 2023}, {"year": 2024}], [{"year": 2025}, {"year": 2023}], [{"year": 2023}, {"year": 2023}], [], [{"year": 2030}]):
            self.assertIn("FAIL", self.run_check(self.cities(302, year=2025, city_economy_years=bad)), msg=str(bad))
