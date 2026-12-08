"""Province history: the manual copy equals the delivered file, the one selection rule (largest yearbook volume that prints
the year), values kept verbatim, the join on the map's provinces, and the built file."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import province_history as P
from pipeline.core.paths import ROOT, WEB_DATA

DELIVERED = ROOT.parent / "incoming" / "web-v5" / "province-history" / "province_history.csv"


def _cells(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [r for r in csv.reader(f) if r]


def row(code="110000", name="北京", ind="分地区年末人口数", year=2002, value="1423", unit="万人", vol=2014, table="2-5",
        title="t", url="https://example.org/a.jpg", note=""):
    return dict(zip(P.HEADER, [code, name, ind, str(year), value, unit, str(vol), table, title, url, note]))


class Copy(unittest.TestCase):
    @unittest.skipUnless(DELIVERED.exists(), "the delivered file is not in incoming/")
    def test_manual_copy_equals_the_delivered_file_cell_for_cell(self):
        self.assertEqual(_cells(P.PATH), _cells(DELIVERED))

    def test_ten_thousand_rows_four_indicators_31_provinces(self):
        rows = P.read_rows()
        self.assertEqual(len(rows), 10323)
        self.assertEqual({r["指标"] for r in rows}, {v[0] for v in P.INDICATORS.values()})
        self.assertEqual(len({r["省代码"] for r in rows}), 31)


class Selection(unittest.TestCase):
    def test_largest_volume_wins_and_volumes_are_not_blended(self):
        rows = [row(vol=2014, value="1000"), row(vol=2021, value="1200"), row(vol=2016, value="1100"),
                row(year=2003, vol=2014, value="1456")]
        s = P.select(rows)["110000"]["series"]["population"]
        self.assertEqual(s, [{"year": 2002, "value": "1200", "volume": 2021}, {"year": 2003, "value": "1456", "volume": 2014}])

    def test_values_stay_the_printed_strings(self):
        rows = [row(ind="地区生产总值", unit="亿元", value="48458.0", year=2020, vol=2021, table="3-9"),
                row(ind="分地区年末城镇人口比重", unit="%", value="86.5", year=2020, vol=2021, table="2-6")]
        p = P.select(rows)["110000"]["series"]
        self.assertEqual(p["gdp"][0]["value"], "48458.0")
        self.assertEqual(p["urban_share"][0]["value"], "86.5")
        self.assertTrue(all(isinstance(pt["value"], str) for pts in p.values() for pt in pts))

    def test_a_duplicate_row_is_an_error(self):
        with self.assertRaises(ValueError):
            P.select([row(), row()])

    def test_one_table_entry_per_indicator_and_volume(self):
        rows = [row(), row(year=2003, note="different")]
        with self.assertRaises(ValueError):
            P.build_doc(rows)

    def test_reader_refuses_a_non_number_a_wrong_unit_and_a_bad_code(self):
        for bad in (row(value="n/a"), row(value="-3"), row(unit="亿元"), row(code="11")):
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / "x.csv"
                with open(f, "w", newline="", encoding="utf-8") as h:
                    w = csv.writer(h)
                    w.writerow(P.HEADER)
                    w.writerow([bad[k] for k in P.HEADER])
                with self.assertRaises(ValueError):
                    P.read_rows(f)


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / P.OUT).read_text(encoding="utf-8"))

    def test_31_provinces_full_year_ranges_no_taiwan_hk_macau(self):
        self.assertEqual(len(self.doc["provinces"]), 31)
        for code in ("710000", "810000", "820000"):
            self.assertNotIn(code, self.doc["provinces"])
        for p in self.doc["provinces"].values():
            for k, (_, _, _, a, b) in P.INDICATORS.items():
                self.assertEqual([pt["year"] for pt in p["series"][k] if not pt.get("bulletin")], list(range(a, b + 1)), (p["name"], k))

    def test_pinned_values_and_volumes(self):
        bj = self.doc["provinces"]["110000"]["series"]
        self.assertEqual(bj["population"][0], {"year": 2002, "value": "1423", "volume": 2014})
        self.assertEqual(bj["population"][-2], {"year": 2024, "value": "2183", "volume": 2025})
        self.assertEqual(bj["gdp"][0], {"year": 2009, "value": "12153.03", "volume": 2014})
        self.assertEqual(bj["income"][-2], {"year": 2024, "value": "85415", "volume": 2025})

    def test_newest_population_note_is_the_printed_one(self):
        self.assertEqual(self.doc["volumes"]["population"]["2025"]["note"], "注：全国总人口包括现役军人数，分地区数据中未包括。")

    def test_builder_check_passes(self):
        levels = [lvl for lvl, _ in P.check(WEB_DATA)]
        self.assertEqual(set(levels), {"PASS"})

    def test_no_working_path_is_served(self):
        text = (WEB_DATA / P.OUT).read_text(encoding="utf-8")
        for bad in ("incoming/", "/Users/", "refs/", "qwen-agent"):
            self.assertNotIn(bad, text)


def brow(name="北京", year=2025, gdp="52073.4", pop="2180.0", urban="88.3", income="89090", basis="初步核算",
         title="北京2025年国民经济和社会发展统计公报", url="https://example.org/b.html"):
    d = dict.fromkeys(P.BULLETIN_HEADER, "")
    d.update({"地区": name, "数据年份": str(year), "地区生产总值_亿元": gdp, "年末常住人口_万人": pop, "城镇化率_%": urban,
              "居民人均可支配收入_元": income, "口径": basis, "来源表": title, "原表直链": url})
    return d


class Bulletin(unittest.TestCase):
    def doc(self, *brows, rows=None):
        return P.build_doc(rows or [row(year=2024, vol=2025, value="2183")], list(brows))

    def test_the_bulletin_copy_equals_the_verified_file_byte_for_byte(self):
        # 13 provinces from web-v7, then 5 from v25e (四川's 口径 is its own printed phrase): the combined copy is the file
        v7 = ROOT.parent / "incoming" / "web-v7" / "province-latest" / "verify" / "verified.csv"
        src = ROOT.parent / "incoming" / "v25e-bundle" / "verify" / "bulletin_2025_combined.csv"
        if not (src.exists() and v7.exists()):
            self.skipTest("the verified files are not in incoming/")
        v8 = ROOT.parent / "incoming" / "web-v8" / "province-2025" / "province_2025.csv"  # then 广东, 宁夏, 新疆 (fetched 6 Dec 2026)
        if not v8.exists():
            self.skipTest("the web-v8 file is not in incoming/")
        import csv, io
        got = P.BULLETIN_PATH.read_bytes()
        self.assertTrue(got.startswith(src.read_bytes()))
        tail = list(csv.reader(io.StringIO(got[len(src.read_bytes()):].decode("utf-8"))))
        want = list(csv.reader(v8.open(encoding="utf-8-sig", newline="")))[1:]
        k12 = ROOT.parent / "incoming" / "kimi-k12" / "verified" / "province_2025_k12.csv"  # then 重庆 (Kimi K12A, 7 Dec 2026)
        if not k12.exists():
            self.skipTest("the kimi-k12 file is not in incoming/")
        want += list(csv.reader(k12.open(encoding="utf-8-sig", newline="")))[1:]
        self.assertEqual([r[:-1] for r in tail if r], [r[:-1] for r in want])  # all but 本地文件, a working path
        self.assertTrue(src.read_bytes().startswith(v7.read_bytes()))

    def test_point_added_where_no_volume_prints_the_year_and_values_stay_verbatim(self):
        doc = self.doc(brow(pop="2180.0"))
        pt = doc["provinces"]["110000"]["series"]["population"][-1]
        self.assertEqual(pt, {"year": 2025, "value": "2180.0", "bulletin": True})
        self.assertEqual(doc["bulletins"]["110000"], {"year": 2025, "title": "北京2025年国民经济和社会发展统计公报",
                                                       "url": "https://example.org/b.html", "basis": "初步核算"})

    def test_a_yearbook_row_always_wins(self):
        doc = self.doc(brow(pop="9999"), rows=[row(year=2025, vol=2025, value="2183")])
        self.assertEqual(doc["provinces"]["110000"]["series"]["population"], [{"year": 2025, "value": "2183", "volume": 2025}])

    def test_an_empty_cell_is_no_point_and_a_province_without_points_has_no_entry(self):
        doc = self.doc(brow(pop="", urban="", income="", gdp="1"))
        s = doc["provinces"]["110000"]["series"]
        self.assertEqual([pt["year"] for pt in s["population"]], [2024])
        self.assertEqual(s["gdp"], [{"year": 2025, "value": "1", "bulletin": True}])
        self.assertEqual(self.doc(brow(pop="", urban="", income="", gdp=""))["bulletins"], {})

    def test_unknown_name_bad_year_bad_number_and_bad_link_are_errors(self):
        for bad in (brow(name="火星"), ):
            with self.assertRaises(ValueError):
                self.doc(bad)
        for bad in (brow(year=2024), brow(gdp="5,2"), brow(url="ftp://x"), brow(title="")):
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / "x.csv"
                with open(f, "w", newline="", encoding="utf-8") as h:
                    w = csv.writer(h)
                    w.writerow(P.BULLETIN_HEADER)
                    w.writerow([bad[k] for k in P.BULLETIN_HEADER])
                with self.assertRaises(ValueError):
                    P.read_bulletin_rows(f)

    def test_the_real_file_reads_as_22_rows(self):
        rows = P.read_bulletin_rows()
        self.assertEqual(len(rows), 22)


class BulletinBuilt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / P.OUT).read_text(encoding="utf-8"))
        cls.pts = [(c, k, pt) for c, p in cls.doc["provinces"].items() for k, v in p["series"].items() for pt in v if pt.get("bulletin")]

    def test_80_points_in_21_provinces_by_indicator(self):
        self.assertEqual(len(self.pts), 84)
        self.assertEqual(len({c for c, _, _ in self.pts}), 22)
        self.assertEqual(set(self.doc["bulletins"]), {c for c, _, _ in self.pts})
        for k, n in P.N_BULLETIN_BY_KEY.items():
            self.assertEqual(sum(1 for _, kk, _ in self.pts if kk == k), n, k)

    def test_pinned_verbatim_values(self):
        s = lambda c: self.doc["provinces"][c]["series"]
        self.assertEqual(s("310000")["gdp"][-1], {"year": 2025, "value": "56708.71", "bulletin": True})
        self.assertEqual(s("110000")["population"][-1], {"year": 2025, "value": "2180.0", "bulletin": True})
        self.assertEqual(s("420000")["gdp"][-1], {"year": 2025, "value": "62660.90", "bulletin": True})
        self.assertEqual(s("310000")["urban_share"][-1]["year"], 2024)  # 上海: empty cell, no 2025 point
        self.assertEqual(s("220000")["population"][-1]["year"], 2024)   # 吉林: empty cell
        self.assertEqual(s("220000")["gdp"][-1]["year"], 2025)

    def test_bulletin_entry_and_basis_verbatim(self):
        self.assertEqual(self.doc["bulletins"]["430000"]["basis"], "根据地区生产总值统一核算结果")
        self.assertTrue(self.doc["bulletins"]["370000"]["url"].startswith("http://"))
        self.assertEqual(self.doc["bulletins"]["110000"]["title"], "北京2025年国民经济和社会发展统计公报")

    def test_yearbook_range_stays_2024_and_no_bulletin_point_carries_a_volume(self):
        self.assertEqual({v["last"] for v in self.doc["indicators"].values()}, {2024})
        self.assertTrue(all("volume" not in pt for _, _, pt in self.pts))
        self.assertNotIn("本地文件", json.dumps(self.doc, ensure_ascii=False))


INCOMING = ROOT.parent / "incoming"


class Extra(unittest.TestCase):
    """Grain (2018-2025) and R&D (2014-2025): copies, selection, the excluded grain years, and the NBS cross-check."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / P.OUT).read_text(encoding="utf-8"))
        cls.ex = P.load_extra()

    def test_manual_copies_equal_the_delivered_files(self):
        for rel, src in ((P.GRAIN_HISTORY_REL, INCOMING / "web-v8" / "grain-history" / "province_grain_history.csv"),
                         (P.RD_HISTORY_REL, INCOMING / "v23-bundle" / "province_rd_history.csv")):
            if not src.exists():
                self.skipTest("the delivered file is not in incoming/")
            self.assertEqual((ROOT / rel).read_bytes(), src.read_bytes(), rel)

    def test_every_served_cell_is_its_csv_cell_string_for_string(self):
        for key, n in P.N_EXTRA_POINTS.items():
            served = {(p["name"], pt["year"]): pt["value"] for p in self.doc["provinces"].values() for pt in p["series"][key]}
            self.assertEqual(served, self.ex[key]["cells"])
            self.assertEqual(len(served), n)
            self.assertTrue(all(isinstance(v, str) for v in served.values()))

    def test_years_per_province(self):
        for p in self.doc["provinces"].values():
            self.assertEqual([pt["year"] for pt in p["series"]["grain"]], list(range(2018, 2026)), p["name"])
            self.assertEqual([pt["year"] for pt in p["series"]["rd"]], list(range(2014, 2026)), p["name"])
            for pt in p["series"]["grain"] + p["series"]["rd"]:
                self.assertEqual(set(pt), {"year", "value"})

    def test_grain_2014_2017_are_in_the_csv_but_not_served(self):
        years = {int(r["数据年份"]) for r in P._csv_dicts(ROOT / P.GRAIN_HISTORY_REL, P.GRAIN_HEADER)}
        self.assertEqual(years, set(range(2014, 2024)))
        self.assertEqual({y for _, y in self.ex["grain"]["cells"]}, set(range(2018, 2026)))
        self.assertEqual(set(self.doc["extra"]["grain"]["sources"]), {str(y) for y in range(2018, 2026)})
        text = json.dumps(self.doc, ensure_ascii=False)
        for y in (2014, 2015, 2016, 2017):
            self.assertNotIn(f"关于{y}年粮食产量", text)

    def test_the_2025_grain_and_the_2025_and_2024_rd_equal_the_nbs_csv(self):
        self.assertEqual(P.nbs_problems({k: self.ex[k]["cells"] for k in P.EXTRA}), [])
        self.assertEqual(P.nbs_problems({"grain": {("北京", 2025): "1"}, "rd": {}}), ["北京 grain 2025"])

    def test_notice_titles_and_links_per_year(self):
        g = self.doc["extra"]["grain"]["sources"]
        self.assertEqual(g["2018"]["title"], "国家统计局关于2018年粮食产量的公告")
        for y in range(2019, 2026):
            self.assertEqual(g[str(y)]["title"], f"国家统计局关于{y}年粮食产量数据的公告")
            self.assertTrue(g[str(y)]["url"].startswith("https://www.stats.gov.cn/"))
        r = self.doc["extra"]["rd"]["sources"]
        self.assertEqual(r["2015"], {"title": "2015年全国科技经费投入统计公报"})  # no address on file: no link
        self.assertEqual(r["2014"]["title"], "2014年全国科技经费投入统计公报")
        self.assertTrue(r["2014"]["url"].startswith("https://www.most.gov.cn/"))
        for y in range(2016, 2026):
            self.assertEqual(r[str(y)]["title"], f"{y}年全国科技经费投入统计公报")
            self.assertTrue(r[str(y)]["url"].startswith("https://"))

    def test_intensity_dates_and_working_paths_are_never_served(self):
        text = json.dumps(self.doc["extra"], ensure_ascii=False) + json.dumps([p["series"]["rd"] for p in self.doc["provinces"].values()])
        for bad in ("投入强度", "发布日期", "incoming/", "/Users/", "refs/", "qwen"):
            self.assertNotIn(bad, text)

    def test_pinned_values(self):
        s = lambda c, k: self.doc["provinces"][c]["series"][k]
        self.assertEqual(s("230000", "grain")[-1], {"year": 2025, "value": "8200.3"})
        self.assertEqual(s("230000", "grain")[0], {"year": 2018, "value": "7507"})
        self.assertEqual(s("110000", "rd")[0], {"year": 2014, "value": "1268.8"})  # the 2014 bulletin, 31 of 31 provinces
        self.assertEqual(s("110000", "rd")[1], {"year": 2015, "value": "1384.0"})
        self.assertEqual(s("230000", "rd")[0], {"year": 2014, "value": "161.3"})
        self.assertEqual(s("110000", "rd")[-1], {"year": 2025, "value": "3696.1"})

    def test_yearbook_series_and_indicators_are_untouched(self):
        self.assertEqual(list(self.doc["indicators"]), ["population", "urban_share", "gdp", "income"])
        self.assertEqual({v["last"] for v in self.doc["indicators"].values()}, {2024})

    def test_a_bad_grain_row_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "data" / "manual").mkdir(parents=True)
            for rel in (P.GRAIN_HISTORY_REL, P.GRAIN_2024_REL, P.RD_HISTORY_REL, P.RD_2015_REL, P.RD_2014_REL, P.NBS_REL):
                (base / rel).write_bytes((ROOT / rel).read_bytes())
            P.load_extra(base)  # the copies load
            f = base / P.GRAIN_2024_REL
            f.write_text(f.read_text(encoding="utf-8").replace("57.6", "n/a"), encoding="utf-8")
            with self.assertRaises(ValueError):
                P.load_extra(base)


if __name__ == "__main__":
    unittest.main()
