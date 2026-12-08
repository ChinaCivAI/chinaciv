"""City rankings (build/rankings.py): ordering, ties, nulls never ranked, counts, years, 双一流 zeros, forbidden strings,
links to the city pages, and the rank line of each city page agreeing with the ranking pages."""

import json
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from pipeline import check
from pipeline.build import city_pages as cp, rankings as rk
from pipeline.build.city_economy import BASE_YEAR

CIV = Path(__file__).resolve().parent.parent
WEB, WEB_DATA = CIV / "web", CIV / "web" / "data"
ORIGIN = "https://example.test"
GDP, PC, POP, SYL, RETAIL = (rk.BY_SLUG[s] for s in ("gdp", "gdp-per-capita", "population", "shuangyiliu", "retail"))


def rec(year, **kw):
    base = {"year": year, "gdp_yi": None, "gdp_per_capita_yuan": None, "retail_yi": None}
    base.update(kw)
    return base


def city(code, name, newest=None, older=(), **kw):
    c = {"code": code, "id": f"cn{code}", "name": name, "name_full": name + "市", "type": "地级市", "states": ["SD"],
         "population": None, "population_source": None, "gdp": None, "gdp_year": None, "gdp_estimated": None,
         "city_economy": newest, "city_economy_years": list(older) or None}
    c.update(kw)
    return c


def sample():
    return [
        city("100001", "甲", rec(2025, gdp_yi=300.0, preliminary=["gdp_yi"]), [rec(2023, gdp_yi=250.0, gdp_per_capita_yuan=90000.0)]),
        city("100002", "乙", rec(2023, gdp_yi=200.0, gdp_per_capita_yuan=50000.0)),
        city("100003", "丙", rec(2024, gdp_yi=200.0), [rec(2023, gdp_yi=180.0)]),  # ties 乙 on the newest figure
        city("100004", "丁", rec(2023, gdp_yi=100.0)),
        city("100005", "戊"),  # no economy record at all
        city("100006", "己", rec(2023, gdp_yi=None, gdp_per_capita_yuan=1.0)),  # the figure itself is null
        city("100007", "庚", rec(2025, gdp_yi=50.0, scope_label="以下为伊犁州直数据，不是全州。")),
        city("110000", "京", None, type="直辖市", states=["BJ"], figures_from="province", gdp=4984310000000, gdp_year=2024,
             population=21893095, population_source="census2020"),
    ]


class CellAndRankTest(unittest.TestCase):
    def test_competition_ranks(self):
        self.assertEqual(rk.competition_ranks([9, 7, 7, 7, 3, 3, 1]), [1, 2, 2, 2, 5, 5, 7])
        self.assertEqual(rk.competition_ranks([]), [])

    def test_latest_takes_the_newest_record_that_has_the_figure(self):
        c = sample()
        self.assertEqual(rk.cell(c[0], GDP)["year"], 2025)
        self.assertEqual(rk.cell(c[0], PC), {"value": 90000.0, "year": 2023, "prelim": False, "scope": False, "muni": False})  # not in 2025: the 2023 one, with its own year
        self.assertTrue(rk.cell(c[0], GDP)["prelim"])
        self.assertFalse(rk.cell(c[0], PC)["prelim"])
        self.assertTrue(rk.cell(c[6], GDP)["scope"])

    def test_missing_is_none_never_zero(self):
        c = sample()
        for k in (4, 5):
            self.assertIsNone(rk.cell(c[k], GDP))
        self.assertIsNone(rk.cell(c[3], PC))
        self.assertIsNone(rk.cell(c[4], POP))
        z = city("100009", "零", rec(2023, gdp_yi=0.0))
        self.assertEqual(rk.cell(z, GDP)["value"], 0.0)  # a recorded 0 is a value; only None is missing

    def test_same_year_view_uses_only_the_base_year_record(self):
        c = sample()
        self.assertEqual((rk.cell(c[0], GDP, rk.VIEW_SAME)["value"], rk.cell(c[0], GDP, rk.VIEW_SAME)["year"]), (250.0, BASE_YEAR))
        self.assertIsNone(rk.cell(c[6], GDP, rk.VIEW_SAME))  # only a 2025 record
        self.assertIsNone(rk.cell(c[7], GDP, rk.VIEW_SAME), "a 直辖市's only GDP is the 2024 national figure: not a 2023 value")

    def test_municipality_gdp_is_the_national_figure_in_yi_and_only_for_gdp(self):
        c = sample()
        v = rk.cell(c[7], GDP)
        self.assertEqual((v["value"], v["year"], v["muni"]), (49843.1, 2024, True))
        self.assertIsNone(rk.cell(c[7], PC))
        self.assertIsNone(rk.cell(c[7], RETAIL))
        c[7]["gdp_estimated"] = True
        self.assertIsNone(rk.cell(c[7], GDP))

    def test_population_is_the_census_count_only(self):
        c = sample()
        self.assertEqual(rk.cell(c[7], POP)["value"], 21893095)
        e = city("100010", "估", population=5, population_source="natural_earth")
        self.assertIsNone(rk.cell(e, POP))

    def test_table_order_ties_and_nulls(self):
        t = rk.rank_table(sample(), GDP)
        got = [(r["rank"], r["city"]["name"], r["cell"]["value"]) for r in t["rows"]]
        self.assertEqual(got, [(1, "京", 49843.1), (2, "甲", 300.0), (3, "乙", 200.0), (3, "丙", 200.0), (5, "丁", 100.0), (6, "庚", 50.0)])
        self.assertEqual(sorted(c["name"] for c in t["nodata"]), ["己", "戊"])
        self.assertEqual(t["n_data"], 6)
        self.assertEqual(t["n_data"] + len(t["nodata"]), len(sample()))
        ranked = {r["city"]["name"] for r in t["rows"]}
        self.assertFalse(ranked & {c["name"] for c in t["nodata"]})

    def test_same_year_table_counts_add_up(self):
        t = rk.rank_table(sample(), GDP, rk.VIEW_SAME)
        self.assertEqual([r["city"]["name"] for r in t["rows"]], ["甲", "乙", "丙", "丁"])
        self.assertEqual([r["rank"] for r in t["rows"]], [1, 2, 3, 4])
        self.assertEqual(t["n_data"] + len(t["nodata"]), len(sample()))


class ShuangyiliuTest(unittest.TestCase):
    def cities(self):
        mk = lambda code, name, st="SD": {"code": code, "name": name, "name_full": name + "市", "states": [st]}  # noqa: E731
        return [mk("100001", "甲"), mk("100002", "乙"), mk("100003", "丙"), mk("100004", "丁"), mk("100005", "戊"),
                {"code": "810000", "name": "香港", "name_full": "香港特别行政区", "states": ["HK"]},
                {"code": None, "name": "台北", "name_full": "台北市", "states": ["TW"]}]

    def test_zero_is_real_for_the_mainland_and_null_outside(self):
        counts = Counter({"甲市": 5, "乙市": 5, "丙市": 2})
        t = rk.rank_table(self.cities(), SYL, syl_counts=counts)
        self.assertEqual([(r["rank"], r["city"]["name"], r["cell"]["value"]) for r in t["rows"]], [(1, "甲", 5), (1, "乙", 5), (3, "丙", 2)])
        self.assertEqual(sorted(c["name"] for c in t["zeros"]), ["丁", "戊"])
        self.assertEqual(t["rank_zero"], 4)
        self.assertEqual(sorted(c["name"] for c in t["nodata"]), ["台北", "香港"])
        self.assertEqual(t["n_data"], 5)
        self.assertEqual(t["n_data"] + len(t["nodata"]), 7)
        self.assertEqual(rk.counts_sentence(t, 7, SYL), "5 个城市有数据，2 个无数据（地图上共 7 个城市）。其中 3 个城市至少有 1 所，排名；其余 2 个城市为 0，并列第 4，不逐个列出。")

    def test_page_does_not_list_zero_cities_and_says_so(self):
        cs = self.cities()
        tables = {"shuangyiliu": {"measure": SYL, "latest": rk.rank_table(cs, SYL, rk.VIEW_LATEST, Counter({"甲市": 5})), "same": None}}
        page = rk.measure_page("shuangyiliu", tables, {}, cs, ORIGIN)
        self.assertIn("其余 4 个城市为 0", page)
        for name in ("乙", "丙", "丁", "戊"):
            self.assertNotIn(f">{name}<", page)
        self.assertIn("无数据的 2 个城市", page)
        self.assertNotIn("0 所", page.split("<tbody>")[1].split("</tbody>")[0])


class PageTest(unittest.TestCase):
    def setUp(self):
        self.cs = sample()
        self.tables = rk.build_tables(self.cs)
        self.provs = {c["code"]: "山东省" for c in self.cs}

    def page(self, slug="gdp"):
        return rk.measure_page(slug, self.tables, self.provs, self.cs, ORIGIN)

    def test_compare_link_on_gdp_ranking_only(self):
        self.assertIn('href="/compare/foshan-dongguan-2025/"', self.page("gdp"))
        self.assertNotIn("/compare/", self.page("population") if "population" in self.tables else "")

    def test_counts_years_note_and_nodata(self):
        p = self.page()
        self.assertIn("6 个城市有数据，2 个无数据（地图上共 8 个城市）。", p)
        self.assertIn("不能严格比较", p)
        self.assertIn("无数据的 2 个城市", p)
        self.assertIn('id="y2023"', p)
        self.assertIn("4 个城市有数据，4 个无数据", p)  # the same-year table
        self.assertEqual(p.count('<td class="rk-n">'), 6 + 4)

    def test_every_row_has_its_year_and_marks(self):
        p = self.page()
        self.assertEqual(p.count('class="rk-y">'), 10)
        self.assertIn("300 <small>亿元</small>".replace("300", "300＊"), p)  # 初步核算 mark beside the figure
        self.assertIn("50†", p)
        self.assertIn("49,843.1＊‡", p)  # 2024 figures in 《中国统计年鉴2025》表 3-9 are 初步核算数
        self.assertIn(rk.NOTE_PRELIM, p)
        self.assertIn(rk.NOTE_SCOPE, p)
        self.assertIn(rk.NOTE_MUNI, p)
        self.assertNotIn(rk.NOTE_SCOPE, self.page("gdp-per-capita"))

    def test_noindex_privacy_no_script_no_forbidden(self):
        index = rk.index_page(self.tables, len(self.cs), ORIGIN)
        for p in [index] + [self.page(m["slug"]) for m in rk.MEASURES if m["kind"] != "syl"]:
            self.assertEqual(cp.page_problems(p), [])
            self.assertIn('<meta name="robots" content="noindex, nofollow">', p)
            self.assertEqual(rk.forbidden_in(p), [])
            self.assertEqual(re.findall(r"<script[^>]*>", p), [] if p is index else ['<script src="/js/rankFilter.js" defer>'])
            self.assertIn('<link rel="stylesheet" href="/css/citypage.css">', p)
            self.assertIn(cp.PRIVACY_LINE, p)
            self.assertIn('width=device-width', p)

    def test_sticky_filter_bar_and_rows_carry_province_and_name(self):
        p = self.page("gdp")
        bar = re.search(r'<div class="rk-bar" id="rk-bar" hidden>.*?</div>', p, re.S).group(0)  # hidden until the script shows it
        self.assertIn('<select id="rk-prov"><option value="">全部省份</option><option value="山东省">山东省</option></select>', bar)
        self.assertIn('<input id="rk-find" type="search"', bar)
        self.assertLess(p.index('id="rk-bar"'), p.index('<main id="rank">'))
        # the table is complete without the script: every ranked city has its row, with its province shown in the row
        self.assertEqual(p.count('<tr data-prov="山东省" data-name='), p.count('<td class="rk-n">'))
        self.assertIn('<small>山东省</small>', p)
        self.assertIn(".rk-bar { position: sticky; top: 0;", (WEB / "css" / "citypage.css").read_text(encoding="utf-8"))
        self.assertTrue((WEB / "js" / "rankFilter.js").is_file())

    def test_marks_are_explained_at_the_top_with_the_footer_words(self):
        p = self.page("gdp")
        top = p.split('<main id="rank">')[0]
        for note in (rk.NOTE_PRELIM, rk.NOTE_SCOPE, rk.NOTE_MUNI):
            self.assertIn(f"<p>{note}</p>", top)
            self.assertIn(f'<p class="muted">{note}</p>', p)  # the footer keeps them
        self.assertIn("不能严格比较", top)
        self.assertNotIn("rk-marks", self.page("gdp-per-capita"))  # no mark in that table, no note

    def test_per_row_source_link_only_where_the_record_has_an_address(self):
        cs = [city("100001", "甲", rec(2025, gdp_yi=300.0, source_url="https://stats.example.test/a b.html")), city("100002", "乙", rec(2025, gdp_yi=200.0))]
        p = rk.measure_page("gdp", rk.build_tables(cs), {}, cs, ORIGIN)
        self.assertEqual(p.count('class="rk-src"'), 1)
        self.assertIn('<td class="rk-y">2025 <a class="rk-src" href="https://stats.example.test/a%20b.html" target="_blank" rel="noopener noreferrer">来源</a></td>', p)
        self.assertEqual(rk.cell(cs[1], GDP), {"value": 200.0, "year": 2025, "prelim": False, "scope": False, "muni": False})  # no address: no key

    def test_how_to_cite_block_on_a_ranking_page(self):
        p = self.page("gdp")
        blk = re.search(r'<section class="cp-sec cp-howto" id="cite">.*?</section>', p, re.S).group(0)
        self.assertIn("建议引用：「ChinaCiv（chinaciv.ai），地区生产总值排行 · 中国策略地图，数据来自各市国民经济和社会发展统计公报", blk)
        self.assertIn(cp.CITE_LICENCE, blk)
        self.assertIn('<a href="/data/">开放数据</a>', blk)
        self.assertLess(p.index('id="cite"'), p.index("<footer"))

    def test_licence_sentence_is_the_data_page_s(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("open_data_t", CIV / "tools" / "open_data.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(cp.CITE_LICENCE, mod.LICENCE_ZH)

    def test_city_links_only_for_cities_with_a_code(self):
        cs = self.cs + [{"code": None, "name": "无码", "states": ["TW"]}]
        t = rk.build_tables(cs)
        p = rk.measure_page("gdp", t, {}, cs, ORIGIN)
        self.assertIn("无码", p)
        self.assertNotIn('href="/c/None/"', p)
        self.assertIn('<a href="/c/100001/">甲</a>', p)

    def test_names_are_escaped(self):
        cs = [city("100001", 'A"<b>&', rec(2023, gdp_yi=1.0))]
        p = rk.measure_page("gdp", rk.build_tables(cs), {}, cs, ORIGIN)
        self.assertNotIn("<b>", p)
        self.assertIn("A&quot;&lt;b&gt;&amp;", p)

    def test_rank_block_agrees_with_the_tables(self):
        ranks = rk.city_ranks(self.tables)
        jia = {r["slug"]: r for r in ranks["100001"]}
        self.assertEqual((jia["gdp"]["rank"], jia["gdp"]["of"], jia["gdp"]["year"]), (2, 6, 2025))
        self.assertEqual((jia["gdp"]["same"]["rank"], jia["gdp"]["same"]["of"]), (1, 4))
        self.assertNotIn("population", jia)
        # no economy value anywhere: nothing but the real-zero 双一流 line
        self.assertEqual([r["slug"] for r in ranks["100005"]], ["shuangyiliu"])
        block = rk.rank_block_html(ranks["100001"])
        self.assertIn("全国第 2 / 共 6 个有数据的城市（2025 年）", block)
        self.assertIn('href="/rank/gdp/"', block)
        self.assertEqual(rk.rank_block_html([]), "")

    def test_a_tied_city_gets_the_shared_rank(self):
        ranks = rk.city_ranks(self.tables)
        self.assertEqual([next(r for r in ranks[c] if r["slug"] == "gdp")["rank"] for c in ("100002", "100003")], [3, 3])

    def test_check_passes_on_a_built_tree_and_fails_on_a_broken_one(self):
        with tempfile.TemporaryDirectory() as d:
            web = Path(d) / "web"
            (web / "data").mkdir(parents=True)
            (web / "index.html").write_text('<link rel="canonical" href="https://example.test/">')
            (web / "data" / "cities.json").write_text(json.dumps(self.cs), encoding="utf-8")
            (web / "data" / "states.json").write_text(json.dumps([{"abbr": "SD", "name": "山东", "name_zh": "山东省"}, {"abbr": "BJ", "name": "京", "name_zh": "京"}]), encoding="utf-8")
            self.assertEqual(rk.check(web / "data")[0][0], "NOTE")
            rk.build(web / "data", web)
            self.assertEqual(rk.check(web / "data")[0][0], "FAIL", "the links point at city pages that are not built")
            for c in self.cs:
                (web / "c" / c["code"]).mkdir(parents=True)
                (web / "c" / c["code"] / "index.html").write_text("x")
            self.assertEqual(rk.check(web / "data")[0][0], "PASS")
            page = web / "rank" / "gdp" / "index.html"
            good = page.read_text(encoding="utf-8")
            for bad in (good.replace('content="noindex, nofollow"', 'content="index"'), good + "<!-- Kimi -->", good + "<!-- /Users/x -->",
                        good.replace("6 个城市有数据", "7 个城市有数据"), good.replace("不能严格比较", "")):
                page.write_text(bad, encoding="utf-8")
                self.assertEqual(rk.check(web / "data")[0][0], "FAIL", bad[-60:])
            page.write_text(good, encoding="utf-8")
            (web / "rank" / "retail" / "index.html").unlink()
            self.assertEqual(rk.check(web / "data")[0][0], "FAIL")

    def test_discovered_by_the_check_runner(self):
        self.assertIn("rankings", [n for n, _ in check.builder_checks()])


@unittest.skipUnless((WEB_DATA / "cities.json").is_file() and (WEB / "c" / "index.html").is_file(), "needs the built web/ (cities.json, web/c/)")
class RealDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "rank"
        _, provs = rk._inputs(WEB_DATA)
        cls.tables = rk.build_pages(cls.cities, provs, ORIGIN, cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def pages(self):
        return [self.out / "index.html"] + [self.out / m["slug"] / "index.html" for m in rk.MEASURES]

    def test_twelve_measures_and_each_adds_up(self):
        self.assertEqual(len(rk.MEASURES), 12)
        for slug, t in self.tables.items():
            for view in ("latest", "same"):
                x = t[view]
                if x:
                    self.assertEqual(len(x["rows"]) + len(x["zeros"]) + len(x["nodata"]), len(self.cities), (slug, view))
                    self.assertEqual(x["n_data"], len(x["rows"]) + len(x["zeros"]))

    def test_ranked_values_never_null_and_descending_with_ties(self):
        for slug, t in self.tables.items():
            for x in [t["latest"], t["same"]]:
                if not x:
                    continue
                vals = [r["cell"]["value"] for r in x["rows"]]
                self.assertTrue(all(v is not None for v in vals), slug)
                self.assertEqual(vals, sorted(vals, reverse=True), slug)
                for i, r in enumerate(x["rows"]):
                    first = next(j for j, q in enumerate(x["rows"]) if q["cell"]["value"] == r["cell"]["value"])
                    self.assertEqual(r["rank"], first + 1, (slug, r["city"]["name"]))

    def test_values_are_the_cities_own_and_the_lens_values(self):
        doc = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        by_id = {l["id"]: l for l in doc["lenses"]}
        pos = {cid: i for i, cid in enumerate(doc["city_ids"])}
        for m in rk.MEASURES:
            if not m["lens"]:
                continue
            lens = by_id[m["lens"]]
            t = self.tables[m["slug"]]["latest"]
            got = {r["city"]["id"]: (r["cell"]["value"], r["cell"]["year"]) for r in t["rows"]}
            got.update({c["id"]: (0, rk.syl.YEAR) for c in t["zeros"]})
            want = {cid: (lens["city_values"][pos[cid]], lens["city_years"][pos[cid]]) for cid in pos if lens["city_values"][pos[cid]] is not None}
            self.assertEqual(got, want, m["slug"])

    def test_same_year_is_the_widest_year_for_every_economy_figure(self):
        for m in rk.MEASURES:
            if m["kind"] != "econ":
                continue
            years = Counter()
            for c in self.cities:
                years.update({r["year"] for r in rk.lenses_cn._records(c) if r.get(m["field"]) is not None})
            self.assertEqual(max(years, key=years.get), BASE_YEAR, (m["slug"], years))
            self.assertEqual(self.tables[m["slug"]]["same"]["n_data"], years[BASE_YEAR])

    def test_each_same_year_row_is_a_base_year_record(self):
        for m in rk.MEASURES:
            if m["kind"] == "econ":
                self.assertTrue(all(r["cell"]["year"] == BASE_YEAR for r in self.tables[m["slug"]]["same"]["rows"]))

    def test_no_forbidden_string_in_any_generated_page(self):
        for p in self.pages():
            self.assertEqual(rk.forbidden_in(p.read_text(encoding="utf-8")), [], p)

    def test_every_city_link_resolves_to_a_city_page(self):
        n = 0
        for p in self.pages():
            for code in re.findall(r'href="/c/(\d{6})/"', p.read_text(encoding="utf-8")):
                n += 1
                self.assertTrue((WEB / "c" / code / "index.html").is_file(), (p, code))
        self.assertGreater(n, 1000)

    def test_pages_are_noindex_with_a_privacy_line_and_a_scrolling_table(self):
        for p in self.pages():
            text = p.read_text(encoding="utf-8")
            self.assertEqual(cp.page_problems(text), [], p)
            if p.parent.name != "rank":
                self.assertIn("rk-scroll", text)
        css = (WEB / "css" / "citypage.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.cv-qx-scroll \{[^}]*overflow-x: auto")

    def test_built_files_are_the_ones_the_builder_writes(self):
        live = WEB / "rank"
        if not live.is_dir():
            self.skipTest("web/rank not built")
        for p in self.pages():
            rel = p.relative_to(self.out)
            real = cp.site_origin()
            self.assertEqual((live / rel).read_text(encoding="utf-8"),
                             p.read_text(encoding="utf-8").replace(ORIGIN, real), str(rel))

    def test_rank_line_on_each_city_page_agrees_with_the_ranking_pages(self):
        ranks = rk.city_ranks(self.tables)
        # what the ranking pages (as written to disk) say: code -> {slug: rank}, read back from the HTML
        said: dict[str, dict[str, int]] = {}
        for m in rk.MEASURES:
            text = (self.out / m["slug"] / "index.html").read_text(encoding="utf-8")
            latest = text.split('id="y2023"')[0]
            for rank, code in re.findall(r'<td class="rk-n">(\d+)</td><th scope="row" class="rk-city"><a href="/c/(\d{6})/">', latest):
                said.setdefault(code, {})[m["slug"]] = int(rank)
        checked = 0
        for c in self.cities:
            code = c["code"]
            if not cp.CODE.match(str(code or "")):
                continue
            page = (WEB / "c" / code / "index.html").read_text(encoding="utf-8")
            block = re.search(r'<section class="cp-sec cp-rank">.*?</section>', page, re.S)
            items = ranks.get(code, [])
            if not items:
                self.assertIsNone(block, code)
                continue
            self.assertIsNotNone(block, f"{code}: no rank block in web/c/{code}/ (rebuild city_pages)")
            self.assertEqual(block.group(0).strip(), rk.rank_block_html(items).strip(), code)
            for it in items:
                if it["value"] != 0 or it["slug"] != "shuangyiliu":
                    self.assertEqual(said[code][it["slug"]], it["rank"], (code, it["slug"]))
                else:
                    self.assertNotIn("shuangyiliu", said.get(code, {}))
                checked += 1
        self.assertGreater(checked, 2000)

    def test_taiwan_hk_mo_have_no_syl_value_and_mainland_zero_is_a_zero(self):
        t = self.tables["shuangyiliu"]["latest"]
        out = {c["name"] for c in t["nodata"]}
        self.assertTrue({"香港", "澳门", "台北"} <= out)
        self.assertFalse({c["name"] for c in t["zeros"]} & out)
        self.assertEqual(t["rows"][0]["city"]["name"], "北京")
        self.assertEqual(t["rows"][0]["cell"]["value"], 34)

    def test_municipalities_follow_the_lens(self):
        # since 8 Dec 2026 the four 直辖市 lead with their own 2025 bulletin row (web_city_latest_muni_2025.csv): ranked like any city,
        # with the 初步核算 mark; the NBS provincial figure (muni) is only the fallback of a municipality without a row
        t = self.tables["gdp"]["latest"]
        munis = {r["city"]["name"]: r["cell"] for r in t["rows"] if r["city"].get("figures_from") == "province"}
        self.assertEqual(set(munis), {"北京", "上海", "天津", "重庆"})
        self.assertTrue(all(not c["muni"] and c["year"] == 2025 and c["prelim"] for c in munis.values()))
        fields = {"gdp": "gdp_yi", "gdp-per-capita": "gdp_per_capita_yuan", "income-urban": "income_urban_yuan", "income-rural": "income_rural_yuan",
                  "retail": "retail_yi", "budget-revenue": "budget_revenue_yi"}
        import json
        cities = json.loads((Path(__file__).resolve().parent.parent / "web" / "data" / "cities.json").read_text(encoding="utf-8"))
        econ = {c["name"]: c["city_economy"] for c in cities if c.get("figures_from") == "province"}
        for slug, f in fields.items():
            got = {r["city"]["name"]: r["cell"]["value"] for r in self.tables[slug]["latest"]["rows"] if r["city"]["name"] in econ}
            self.assertEqual(got, {n: e[f] for n, e in econ.items() if e.get(f) is not None}, slug)


if __name__ == "__main__":
    unittest.main()
