"""City pages and cards (build/city_pages.py, build/city_card.py): escaping, a standalone page with no map, data files, null figures, estimates."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline import check
from pipeline.build import city_card, city_pages as cp

ORIGIN = "https://example.test"


def city(**kw):
    base = {"code": "370800", "id": "cn370800", "name": "济宁", "type": "地级市", "states": ["SD"], "population": 8357897,
            "population_source": "census2020", "pinyin": "jǐ níng", "pinyin_unsure": False, "gdp": None, "gdp_year": None,
            "gdp_estimated": None, "culture_lists": None,
            "city_economy": {"year": 2023, "gdp_yi": 5516.47, "gdp_per_capita_yuan": 66741.0}}
    base.update(kw)
    return base


STATES = {"SD": {"abbr": "SD", "name": "山东", "name_zh": "山东省"}, "SH": {"abbr": "SH", "name": "上海", "name_zh": "上海市"}}


class FiguresTest(unittest.TestCase):
    def test_order_and_digits(self):
        f = cp.figures(city())
        self.assertEqual([(x["label"], x["value"], x["unit"]) for x in f],
                         [("常住人口", "836", "万人"), ("地区生产总值", "5516.47", "亿元"), ("人均地区生产总值", "66,741", "元")])

    def test_compare_link_only_on_foshan_and_dongguan(self):
        for code, want in (("440600", True), ("441900", True), ("110000", False)):
            self.assertEqual("/compare/foshan-dongguan-2025/" in cp.page_html(city(code=code), ORIGIN, "广东省"), want, code)

    def test_estimate_population_is_never_used(self):
        c = city(population=172321, population_source="natural_earth")
        self.assertNotIn("常住人口", [x["label"] for x in cp.figures(c)])
        page = cp.page_html(c, ORIGIN, "山东省")
        self.assertNotIn("常住人口", page)  # an estimate is never called 常住人口
        self.assertNotIn("17 万", cp.description(c, "山东省", cp.figures(c)))  # and never used in the summary
        self.assertIn("<b>人口（估计）</b> 约 17.2 万人（估计，无单一年份）", page)  # but the page shows it, labelled, with its source
        self.assertIn("来源：Natural Earth", page)

    def test_null_figures_are_skipped_not_zero(self):
        c = city(population=None, city_economy={"year": 2023, "gdp_yi": None, "gdp_per_capita_yuan": None})
        self.assertEqual(cp.figures(c), [])
        d = cp.description(c, "山东省", [])
        for bad in ("0", "无数据", "null", "None"):
            self.assertNotIn(bad, d)
        self.assertEqual(cp.card_spec(c, "山东省")["foot_year"], None)

    def test_at_most_three_and_culture_only_when_room(self):
        cl = {"famous_city": {"name": "济宁"}, "world_heritage": [], "scenic_5a": None}
        self.assertEqual(len(cp.figures(city(culture_lists=cl))), 3)
        c = city(city_economy=None, population=None, culture_lists={"famous_city": None, "world_heritage": [{"name": "x"}, {"name": "y"}], "scenic_5a": {"count": 3}})
        f = cp.figures(c)
        self.assertEqual((f[0]["value"], f[0]["unit"]), ("世界遗产 2", "项"))
        c["culture_lists"]["world_heritage"] = []
        self.assertEqual(cp.figures(c)[0]["value"], "5A 景区 3")

    def test_municipality_gdp_from_yuan(self):
        c = city(code="310000", city_economy=None, gdp=4721870000000, gdp_year=2023)
        self.assertIn(("地区生产总值", "47,218.7"), [(x["label"], x["value"]) for x in cp.figures(c)])
        c["gdp_estimated"] = True
        self.assertNotIn("地区生产总值", [x["label"] for x in cp.figures(c)])

    def test_nothing_is_computed(self):
        # a per-capita figure is shown only when the data has it
        c = city(city_economy={"year": 2023, "gdp_yi": 100.0, "gdp_per_capita_yuan": None})
        self.assertNotIn("人均地区生产总值", [x["label"] for x in cp.figures(c)])

    def test_units(self):
        self.assertEqual(cp.persons_parts(9430), ("9430", "人"))
        self.assertEqual(cp.persons_parts(126000000), ("1.26", "亿人"))
        self.assertEqual(cp.exact(135673.2), "135,673.2")
        self.assertEqual(cp.exact(4802.6), "4802.6")


SRC = {"source_table": "《2023年济宁市国民经济和社会发展统计公报》", "source_url": "https://tjj.example.test/公报.pdf",
       "source_urls": ["https://tjj.example.test/公报.pdf"]}


class StaticContentTest(unittest.TestCase):
    """A reader that runs no script sees the headline figures with their sources, and the sibling links."""

    def page(self, **kw):
        c = city(**kw)
        data = {"siblings": [{"code": "370200", "name": "青岛"}, {"code": "370100", "name": "济南"}]}
        return cp.page_html(c, ORIGIN, "山东省", "", data)

    def test_headline_block_has_value_year_mark_and_source_link(self):
        c = city(city_economy={"year": 2025, "gdp_yi": 5516.47, "gdp_per_capita_yuan": 66741.0, "preliminary": ["gdp_yi"], **SRC})
        p = cp.page_html(c, ORIGIN, "山东省", "", {})
        self.assertIn("<li><b>常住人口</b> 836 万人（2020 年普查）", p)
        self.assertIn("<li><b>地区生产总值</b> 5516.47 亿元（2025 年，初步核算数） ", p)
        self.assertIn("<li><b>人均地区生产总值</b> 66,741 元（2025 年） ", p)
        self.assertIn('来源：<a href="https://tjj.example.test/%E5%85%AC%E6%8A%A5.pdf" target="_blank" rel="noopener noreferrer">'
                      '《2023年济宁市国民经济和社会发展统计公报》</a>', p)
        self.assertIn('<p class="cp-desc"><strong>济宁（山东省）：常住人口 836 万人（2020 年普查）</strong>；地区生产总值', p)

    def test_source_without_a_link_is_text(self):
        c = city(city_economy={"year": 2023, "gdp_yi": 100.0, "gdp_per_capita_yuan": None, "source_table": "某表", "source_url": None})
        p = cp.page_html(c, ORIGIN, "山东省", "", {})
        self.assertIn("<b>地区生产总值</b> 100 亿元（2023 年） <span class=\"cp-src\">来源：某表</span>", p)

    def test_sibling_links_are_plain_links_in_the_html(self):
        p = self.page()
        self.assertIn('<li><a data-sib="370200" href="/c/370200/">青岛</a></li><li><a data-sib="370100" href="/c/370100/">济南</a></li>', p)
        self.assertIn("<h2>同省城市</h2>", p)
        self.assertEqual(p.count("同省城市"), 1)
        self.assertIn('data-go href="/#city=cn370800', p)  # the analytics hooks stay

    def test_no_siblings_no_section(self):
        self.assertNotIn("同省城市", cp.page_html(city(), ORIGIN, "山东省", "", {"siblings": []}))

    def test_basis_does_not_repeat_the_source_title(self):
        st = "《2025年成都市国民经济和社会发展统计公报》"
        for basis, want in ((f"2025年；{st}；成都市统计局；页面发布日期", "2025年；成都市统计局；页面发布日期"),
                            (f"2025年，{st}（淄博市统计局网站），各数", "2025年（淄博市统计局网站），各数"),
                            (f"2025年，{st}，各数", "2025年，各数"),
                            ("2025年；别的", "2025年；别的")):
            out = cp.dedupe_basis({"source_table": st, "basis": basis, "gdp_yi": 1.5})
            self.assertEqual((out["basis"], out["gdp_yi"]), (want, 1.5))
        self.assertIsNone(cp.dedupe_basis(None))
        d = cp.city_data(city(city_economy={"year": 2025, "gdp_yi": 1.0, "source_table": st, "basis": f"2025年；{st}；统计局"}), [city()], "山东省")
        self.assertEqual(d["city_economy"]["basis"], "2025年；统计局")


    def test_a_source_address_holding_null_is_not_a_hole(self):
        c = city(city_economy={"year": 2023, "gdp_yi": 100.0, "source_table": "表", "source_url": "https://x.test/a?year=null&chapter=null",
                               "source_urls": ["https://x.test/a?year=null&chapter=null"]})
        self.assertEqual(cp.page_problems(cp.page_html(c, ORIGIN, "山东省", "", {})), [])
        self.assertEqual(cp.page_problems("<p>null</p>" + cp.PRIVACY_LINE + '<meta name="robots" content="noindex, nofollow">'), ["undefined/NaN/null in the page"])

    def test_markdown_twin_agrees_with_the_page_on_an_estimate(self):
        """The twin shows an estimated population as the page does, labelled 估计."""
        from tools import seo_export

        c = city(population=1048000, population_source="natural_earth")
        page = cp.page_html(c, ORIGIN, "山东省", "", {})
        self.assertIn("人口（估计）", page)
        twin = seo_export.city_markdown(cp.city_data(c, [c], "山东省"), "https://h.test")
        self.assertIn("估计", twin)


class ThinCityTest(unittest.TestCase):
    def thin(self, **kw):
        return city(code="630100", name="西宁", city_economy=None, population=1048000, population_source="natural_earth",
                    culture_lists={"famous_city": None, "world_heritage": [], "scenic_5a": {"count": 1}}, **kw)

    def test_description_says_what_exists_and_what_does_not(self):
        c = self.thin()
        self.assertEqual(cp.description(c, "青海省", cp.figures(c)), "西宁（青海省）：暂无经济数据。已有：人口（估计）约 105 万人、5A 景区 1 处。")
        p = cp.page_html(c, ORIGIN, "青海省")
        self.assertIn('<meta name="description" content="西宁（青海省）：暂无经济数据。已有：人口（估计）约 105 万人、5A 景区 1 处。">', p)
        self.assertIn('<p class="cp-desc"><strong>西宁（青海省）：暂无经济数据。</strong>已有：', p)
        self.assertNotIn("地区生产总值", p)

    def test_census_population_is_named_as_census(self):
        c = self.thin()
        c.update(population_source="census2020", population=3468000)
        self.assertIn("已有：常住人口 347 万人（2020 年普查）、5A 景区 1 处。", cp.description(c, "青海省", cp.figures(c)))

    def test_nothing_is_invented(self):
        c = self.thin()
        c.update(population=None, culture_lists=None)
        self.assertEqual(cp.description(c, "青海省", cp.figures(c)), "西宁（青海省）：暂无已核实的官方数字。在中国策略地图上看这座城市。")


class PageTest(unittest.TestCase):
    def test_how_to_cite_block(self):
        p = cp.page_html(city(), ORIGIN, "山东省", checked_on="2026-12-01")
        blk = re.search(r'<section class="cp-sec cp-howto" id="cite">.*?</section>', p, re.S).group(0)
        self.assertIn("建议引用：「ChinaCiv（chinaciv.ai），济宁 · 中国策略地图，数据来自第七次全国人口普查，核对日期 2026-12-01」", blk)
        self.assertIn(cp.CITE_LICENCE, blk)
        self.assertIn('<a href="/data/">开放数据</a>', blk)
        self.assertNotIn("核对日期", cp.page_html(city(), ORIGIN, "山东省").split('id="cite"')[1])
        self.assertLess(p.index('id="cite"'), p.index("<footer"))

    def test_standalone_page_and_tags(self):
        p = cp.page_html(city(), ORIGIN, "山东省")
        self.assertIn('<html lang="zh-CN">', p)
        self.assertIn('<title>济宁 · 中国策略地图</title>', p)
        self.assertIn('<meta property="og:site_name" content="中国策略地图">', p)
        self.assertIn('<meta property="og:title" content="济宁 · 中国策略地图">', p)
        self.assertIn('<meta name="twitter:title" content="济宁 · 中国策略地图">', p)
        self.assertIn('<a class="cp-brand" href="/c/">中国策略地图</a>', p)
        self.assertIn('<a class="cp-all" href="/c/">全部城市</a>', p)
        self.assertIn(f"<p>{cp.PRIVACY_LINE}</p>", p)
        self.assertNotIn('http-equiv="refresh"', p)
        self.assertNotIn("location.replace", p)
        self.assertIn("<h1>济宁</h1>", p)
        self.assertIn('<p class="cp-prov">山东省</p>', p)
        self.assertIn('<img class="cp-card" src="/img/c/370800.jpg"', p)
        self.assertIn('width="1200" height="630" loading="lazy"', p)
        self.assertIn('<main id="city"><p class="cp-loading">加载中…</p></main>', p)
        self.assertEqual(cp.page_problems(p), [])
        self.assertIn('href="/#city=cn370800&amp;view=city">打开地图，查看济宁</a>', p)
        self.assertIn('href="/">全国地图</a>', p)
        self.assertNotIn("中国城市数据", p)
        self.assertIn('<script type="module" src="/js/cityPage.js"></script>', p)
        self.assertIn('<link rel="stylesheet" href="/css/citypage.css">', p)
        self.assertIn("<noscript>", p)
        for banned in ("<canvas", "world.json", "main.js", "cities.json"):
            self.assertNotIn(banned, p)
        self.assertIn('<meta name="robots" content="noindex, nofollow">', p)
        self.assertIn(f'<meta property="og:image" content="{ORIGIN}/img/c/370800.jpg">', p)
        self.assertIn(f'<meta property="og:url" content="{ORIGIN}/c/370800/">', p)
        for tag in ('og:image:width" content="1200"', 'og:image:height" content="630"', 'og:type', 'og:locale" content="zh_CN"',
                    'og:site_name', 'twitter:card" content="summary_large_image"'):
            self.assertIn(tag, p)

    def test_names_are_escaped(self):
        p = cp.page_html(city(name='A"<b>&', code="123456"), ORIGIN, 'x"><script>')
        self.assertNotIn("A\"<b>", p)
        self.assertNotIn('x"><script>', p)
        self.assertIn("A&quot;&lt;b&gt;&amp;", p)

    def test_bad_code_is_refused(self):
        with self.assertRaises(ValueError):
            cp.page_html(city(code='1"><x'), ORIGIN)

    def test_no_figures_description(self):
        c = city(population=None, city_economy=None)
        p = cp.page_html(c, ORIGIN, "山东省")
        self.assertIn("济宁（山东省）：暂无已核实的官方数字。在中国策略地图上看这座城市。", p)

    def test_foot_line_equals_the_script_s(self):
        js = (Path(__file__).resolve().parent.parent / "web" / "js" / "cityPage.js").read_text(encoding="utf-8")
        self.assertIn(f'export const FOOT = "{cp.FOOT_LINE}";', js)
        self.assertIn(f'export const NO_FIGURES = "{cp.NO_FIGURES}";', js)

    def test_no_working_path(self):
        self.assertIsNone(cp.WORKING_PATH.search(cp.page_html(city(), ORIGIN, "山东省")))

    def test_province_label(self):
        self.assertEqual(cp.province_label(city(), STATES), "山东省")
        self.assertEqual(cp.province_label(city(name="上海", type="直辖市", states=["SH"]), STATES), "直辖市")
        self.assertIsNone(cp.province_label(city(states=["??"]), STATES))
        # a 地级市 that shares its name with its province (吉林市 in 吉林省) is not labelled with its type
        self.assertEqual(cp.province_label(city(name="烟台", states=["SD"], type="地级市"), {"SD": {"name": "烟台", "name_zh": "山东省"}}), "山东省")

    def test_origin_comes_from_index_html(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "index.html"
            f.write_text('<link rel="canonical" href="https://a.example/">')
            self.assertEqual(cp.site_origin(f), "https://a.example")
            f.write_text("<html></html>")
            with self.assertRaises(RuntimeError):
                cp.site_origin(f)


class BuildAndCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.web = Path(self.tmp.name) / "web"
        (self.web / "data").mkdir(parents=True)
        (self.web / "index.html").write_text('<link rel="canonical" href="https://example.test/">')
        cities = [city(), city(code=None, id="ne1", name="台北", states=["SD"], population_source="natural_earth")]
        (self.web / "data" / "cities.json").write_text(json.dumps(cities), encoding="utf-8")
        (self.web / "data" / "states.json").write_text(json.dumps(list(STATES.values())), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_check_notes_when_not_built(self):
        self.assertEqual(cp.check(self.web / "data")[0][0], "NOTE")
        self.assertEqual(cp.check(self.web / "empty")[0][0], "NOTE")

    def test_build_then_check(self):
        cp.build(self.web / "data", self.web, draw=False)
        self.assertTrue((self.web / "c" / "370800" / "index.html").is_file())
        self.assertEqual(sorted(p.name for p in (self.web / "c").iterdir()), ["370800", "index.html"], "a city without a 6-digit code gets no page")
        self.assertEqual(cp.check(self.web / "data")[0][0], "FAIL", "no card yet")
        cp.build(self.web / "data", self.web)
        from PIL import Image
        with Image.open(self.web / "img" / "c" / "370800.jpg") as im:
            self.assertEqual(im.size, (1200, 630))
        self.assertEqual(cp.check(self.web / "data")[0][0], "PASS")

    def test_index_lists_each_built_city_once(self):
        cp.build(self.web / "data", self.web, draw=False)
        text = (self.web / "c" / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>全部城市 · 中国策略地图</title>", text)
        self.assertIn("1 个城市的官方统计数字，每个数字都注明出处。", text)
        self.assertEqual(text.count('data-city="'), 1)
        self.assertIn('<a data-city="370800" href="/c/370800/">济宁</a>', text)
        self.assertIn("<h2>山东省</h2>", text)
        self.assertNotIn("台北", text)
        self.assertIn('href="/">全国地图</a>', text)
        self.assertIn(f"<p>{cp.FOOT_LINE}</p><p>{cp.PRIVACY_LINE}</p>", text)
        self.assertEqual(cp.page_problems(text), [])
        self.assertIn('<script type="module" src="/js/cityIndex.js"></script>', text)

    def test_index_groups_order(self):
        sts = [{"abbr": "SH", "name": "上海", "name_zh": "上海市"}, {"abbr": "SD", "name": "山东", "name_zh": "山东省"},
               {"abbr": "HK", "name": "香港", "name_zh": "香港特别行政区"}, {"abbr": "TW", "name": "台湾", "name_zh": "台湾省"}]
        cs = [city(code="370100", name="济南", population=1), city(code="370200", name="青岛", population=5),
              city(code="370300", name="淄博", population=None), city(code="370400", name="枣庄", population=None),
              city(code="310000", name="上海", states=["SH"]), city(code="810000", name="香港", states=["HK"])]
        g = cp.index_groups(cs, sts)
        self.assertEqual([h for h, _ in g], ["直辖市和特别行政区", "山东省"])
        self.assertEqual([c["name"] for c in g[0][1]], ["上海", "香港"])
        self.assertEqual([c["name"] for c in g[1][1]], ["青岛", "济南", "淄博", "枣庄"])
        self.assertEqual([c["code"] for c in g[1][1] if c["code"] != "370100"], [s["code"] for s in cp.siblings_of(cs[0], cs)])

    def test_check_needs_the_index_and_its_lines(self):
        cp.build(self.web / "data", self.web)
        self.assertEqual(cp.check(self.web / "data")[0][0], "PASS")
        index = self.web / "c" / "index.html"
        good = index.read_text(encoding="utf-8")
        for bad in (good.replace(cp.PRIVACY_LINE, ""),
                    good.replace('<a data-city="370800" href="/c/370800/">济宁</a>', "")):
            index.write_text(bad, encoding="utf-8")
            self.assertEqual(cp.check(self.web / "data")[0][0], "FAIL", bad[-80:])
        index.unlink()
        self.assertEqual(cp.check(self.web / "data")[0][0], "FAIL")

    def test_check_catches_a_wrong_link_a_redirect_a_map_and_a_working_path(self):
        cp.build(self.web / "data", self.web)
        page = self.web / "c" / "370800" / "index.html"
        good = page.read_text(encoding="utf-8")
        for bad in (good.replace("cn370800", "cn370801"),
                    good.replace(cp.PRIVACY_LINE, ""),
                    good.replace("</head>", '<meta http-equiv="refresh" content="0; url=/"></head>'),
                    good.replace("</body>", "<canvas></canvas></body>"),
                    good.replace("</body>", '<script src="/js/main.js"></script></body>'),
                    good.replace("/js/cityPage.js", "/js/other.js"),
                    good + "<!-- /Users/x -->"):
            page.write_text(bad, encoding="utf-8")
            self.assertEqual(cp.check(self.web / "data")[0][0], "FAIL", bad[-80:])
        page.write_text(good, encoding="utf-8")
        self.assertEqual(cp.check(self.web / "data")[0][0], "PASS")

    def test_data_file_per_city_and_the_check_needs_it(self):
        cp.build(self.web / "data", self.web)
        data = self.web / "data" / "c" / "370800.json"
        doc = json.loads(data.read_text(encoding="utf-8"))
        self.assertEqual((doc["code"], doc["name"], doc["province"], doc["siblings"]), ("370800", "济宁", "山东省", []))
        self.assertEqual(doc["city_economy"], city()["city_economy"])
        self.assertNotIn("ranks", doc)
        data.unlink()
        self.assertEqual(cp.check(self.web / "data")[0][0], "FAIL")
        cp.build(self.web / "data", self.web)
        doc["siblings"] = [{"code": "999999", "name": "x"}]
        data.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(cp.check(self.web / "data")[0][0], "FAIL", "a sibling without a page")

    def test_stale_pages_are_removed(self):
        cp.build(self.web / "data", self.web)
        (self.web / "data" / "c" / "999999.json").write_text("{}")
        (self.web / "c" / "999999").mkdir()
        (self.web / "c" / "999999" / "index.html").write_text("x")
        (self.web / "img" / "c" / "999999.jpg").write_bytes(b"x")
        cp.build(self.web / "data", self.web)
        self.assertFalse((self.web / "c" / "999999").exists())
        self.assertFalse((self.web / "img" / "c" / "999999.jpg").exists())
        self.assertFalse((self.web / "data" / "c" / "999999.json").exists())


class DataFileTest(unittest.TestCase):
    CITIES = [city(code="370100", name="济南", population=9200000), city(code="370200", name="青岛", population=10100000),
              city(code="370300", name="淄博", population=None), city(code="370400", name="枣庄", population=3900000),
              city(code="310000", name="上海", states=["SH"], figures_from="province")]

    def test_siblings_in_the_province_panel_order(self):
        sib = cp.siblings_of(self.CITIES[0], self.CITIES)
        self.assertEqual([s["name"] for s in sib], ["青岛", "枣庄", "淄博"])  # largest first, no figure last, not itself
        self.assertEqual(sib[0], {"code": "370200", "name": "青岛"})
        self.assertEqual(cp.siblings_of(self.CITIES[4], self.CITIES), [])

    def test_values_are_copied_unchanged_and_history_is_for_a_municipality_only(self):
        hist = {"indicators": {"gdp": {}}, "volumes": {"gdp": {}}, "provinces": {"310000": {"name": "上海"}, "110000": {"name": "北京"}}}
        d = cp.city_data(self.CITIES[0], self.CITIES, "山东省", hist)
        self.assertNotIn("history", d)
        self.assertEqual(d["population"], 9200000)
        m = cp.city_data(self.CITIES[4], self.CITIES, "直辖市", hist)
        self.assertEqual(list(m["history"]["provinces"]), ["310000"])
        self.assertNotIn("ranks", m)
        self.assertNotIn("bulletins", m["history"])  # no bulletin entry in this file: nothing carried

    def test_a_municipalitys_2025_bulletin_entry_travels_with_its_row(self):
        b = {"year": 2025, "title": "t", "url": "https://example.org/b", "basis": "初步核算"}
        hist = {"indicators": {}, "volumes": {}, "provinces": {"310000": {"name": "上海"}, "110000": {"name": "北京"}},
                "bulletins": {"310000": b, "110000": dict(b, title="x")}}
        m = cp.city_data(self.CITIES[4], self.CITIES, "直辖市", hist)
        self.assertEqual(m["history"]["bulletins"], {"310000": b})


class CityHistoryTest(unittest.TestCase):
    """历年数据 of the 21 Guangdong cities, from data/manual/city_history_gd_v22.csv (《广东统计年鉴2025》; 2014–2018 population and incomes: 2019)."""

    @classmethod
    def setUpClass(cls):
        cls.h = cp.load_city_history()

    def ind(self, code, label):
        return next((i for i in self.h[code]["indicators"] if i["label"] == label), None)

    def val(self, code, label, year):
        return next(p["value"] for p in self.ind(code, label)["series"] if p["year"] == year)

    def test_the_21_cities_have_a_block_and_anchors_are_exact_strings(self):
        self.assertEqual(sorted(c for c in self.h if c.startswith("44")), [f"44{n:04d}" for n in (100, 200, 300, 400, 500, 600, 700, 800, 900, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 1900, 2000)] + ["445100", "445200", "445300"])
        self.assertEqual(self.val("440100", "地区生产总值", 2023), "30723.56")
        self.assertEqual(self.val("440100", "地区生产总值", 2024), "31032.50")
        self.assertEqual(self.val("440300", "地区生产总值", 2014), "17041.93")
        self.assertEqual(self.ind("440100", "地区生产总值")["unit"], "亿元")
        self.assertEqual([p["year"] for p in self.ind("440100", "地区生产总值")["series"]], list(range(2014, 2025)))
        self.assertEqual(self.ind("440100", "地区生产总值")["source"], "《广东统计年鉴2025》表 2-15 各市地区生产总值")

    def test_source_line_names_each_volume_and_table_with_its_years(self):
        self.assertEqual(self.ind("440100", "年末常住人口")["source"],
                         "2019–2024：《广东统计年鉴2025》表 3-7 各市年末常住人口数；2018：《广东统计年鉴2024》表 3-7 各市年末常住人口数；"
                         "2016–2017：《广东统计年鉴2023》表 3-7 各市年末常住人口数；2015：《广东统计年鉴2022》表 3-7 各市年末常住人口数；"
                         "2014：《广东统计年鉴2021》表 3-7 各市年末常住人口数")
        self.assertEqual(self.ind("440100", "农村居民人均可支配收入")["source"],
                         "2019–2024：《广东统计年鉴2025》表 10-19 各市农村居民人均可支配收入；2014–2018：《广东统计年鉴2019》表 10-19 各市农村常住居民人均可支配收入")
        self.assertEqual(self.val("440100", "年末常住人口", 2024), "1897.80")
        self.assertEqual(self.val("440100", "年末常住人口", 2018), "1798.13")  # the 2024 volume, not the 2019 volume's 1490.44
        self.assertEqual([p["year"] for p in self.ind("440100", "年末常住人口")["series"]], list(range(2014, 2025)))

    def test_shenzhen_has_no_rural_series(self):
        self.assertIsNone(self.ind("440300", "农村居民人均可支配收入"))
        self.assertIsNotNone(self.ind("440100", "农村居民人均可支配收入"))
        self.assertEqual(len(self.ind("440300", "地区生产总值")["series"]), 11)

    def test_revision_note_is_kept_off_the_block_until_merge(self):
        self.assertEqual(self.h["440100"]["revision_note"], cp.REVISION_NOTE_GD)
        self.assertNotIn(cp.REVISION_NOTE_GD, self.h["440100"]["notes"])  # added by the merge, and only when a 2023 figure differs

    def test_values_are_strings_and_nothing_is_zero_filled(self):
        for blk in self.h.values():
            for i in blk["indicators"]:
                years = [p["year"] for p in i["series"]]
                self.assertEqual(len(years), len(set(years)))
                for p in i["series"]:
                    self.assertIsInstance(p["value"], str)
                    self.assertNotIn(p["value"], ("", "0", "0.0"))

    def test_only_those_cities_get_a_history_block(self):
        gz = {"code": "440100", "name": "广州", "type": "city"}
        ah = {"code": "340100", "name": "合肥", "type": "city"}  # 安徽 is held (no saved original); 济南 has history since K9
        self.assertEqual(cp.city_data(gz, [gz], "广东省", None, self.h)["history"]["indicators"], self.h["440100"]["indicators"])
        self.assertNotIn("revision_note", cp.city_data(gz, [gz], "广东省", None, self.h)["history"])
        self.assertNotIn("history", cp.city_data(ah, [ah], "安徽省", None, self.h))

    def test_no_local_path_in_the_data(self):
        text = json.dumps(self.h, ensure_ascii=False)
        for bad in ("/Users/", "incoming/", "refs/", "qwen"):
            self.assertNotIn(bad, text)


class HubeiHistoryTest(unittest.TestCase):
    """历年数据 of the 13 Hubei units on the map, from data/manual/city_history_hb_v24.csv (《湖北统计年鉴》2019–2025)."""

    CODES = [f"42{n:04d}" for n in (100, 200, 300, 500, 600, 700, 800, 900, 1000, 1100, 1200, 1300)] + ["422800"]

    @classmethod
    def setUpClass(cls):
        cls.h = cp.load_city_history()

    def ind(self, code, label):
        return next((i for i in self.h[code]["indicators"] if i["label"] == label), None)

    def test_hubei_is_served_for_13_codes_and_guangdong_is_still_there(self):
        self.assertEqual(sorted(c for c in self.h if c.startswith("42")), self.CODES)
        self.assertEqual(len([c for c in self.h if c.startswith("44")]), 21)
        for gone in ("429004", "429005", "429006", "429021"):
            self.assertNotIn(gone, self.h)

    def test_population_starts_in_2020_and_the_census_note_says_why(self):
        for code in self.CODES:
            self.assertEqual([p["year"] for p in self.ind(code, "年末常住人口")["series"]], [2020, 2021, 2022, 2023, 2024], code)
            self.assertIn(cp.HB_POP_NOTE, self.h[code]["notes"])
        self.assertIn("根据普查结果对2010-2019年数据进行修正", cp.HB_POP_NOTE)

    def test_gdp_runs_2018_to_2024_and_yichang_2024_is_the_printed_string(self):
        self.assertEqual([p["year"] for p in self.ind("420500", "地区生产总值")["series"]], list(range(2018, 2025)))
        wuhan = {p["year"]: p["value"] for p in self.ind("420100", "地区生产总值")["series"]}
        self.assertEqual(wuhan[2024], "21106.23")

    def test_enshi_has_incomes_2014_to_2024_as_printed_strings(self):
        for label in ("城镇居民人均可支配收入", "农村居民人均可支配收入"):
            s = self.ind("422800", label)["series"]
            self.assertEqual([p["year"] for p in s], list(range(2014, 2025)))
            for p in s:
                self.assertRegex(p["value"], r"^\d+$")

    def test_sources_and_notes(self):
        self.assertEqual(self.ind("420100", "地区生产总值")["source"], "《湖北统计年鉴2019》至《湖北统计年鉴2025》表 1-15 市、州生产总值（每卷一年）")
        self.assertIn("表 2-4 全省市、州、县年底人口数", self.ind("420100", "年末常住人口")["source"])
        self.assertEqual(self.ind("420100", "城镇居民人均可支配收入")["source"], "《湖北统计年鉴2025》表 9-6 市、州城镇（常住）居民年人均可支配收入")
        self.assertEqual(self.ind("420100", "农村居民人均可支配收入")["source"], "《湖北统计年鉴2025》表 9-18 市、州农村居民年人均可支配收入")
        notes = self.h["420100"]["notes"]
        self.assertEqual(len(notes), 4)
        self.assertTrue(notes[0].startswith("表 9-6 注：") and notes[1].startswith("表 9-18 注：") and notes[2] == cp.HB_POP_NOTE)
        self.assertFalse(any("平滑调整" in n or "深圳" in n for n in notes))

    def test_guangdong_hardcoded_notes_are_only_the_two_computed_ones(self):
        self.assertFalse(hasattr(cp, "POPULATION_NOTE_GD"))  # the 2014-2017 population is now served, so the "from 2018" note is gone
        self.assertEqual(cp.CITY_HISTORY_NOTES_GD, {None: [cp.GAP_NOTE_GD]})

    def test_a_city_in_two_files_is_an_error(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            a.write_text("地级代码,城市,指标,年份,数值,单位,年鉴卷,表号,表题\n420100,武汉市,地区生产总值,2018,1.00,亿元,V,1,T\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                cp.load_city_history([(a, {}, {}), (a, {}, {})])

    def test_no_local_path_in_the_data(self):
        text = json.dumps(self.h, ensure_ascii=False)
        for bad in ("/Users/", "incoming/", "refs/", "qwen"):
            self.assertNotIn(bad, text)


class GuangdongV22Test(unittest.TestCase):
    """Guangdong's 历年数据 is the v22 file, cell for cell; the revision note is driven by the data; the 2024 latest file agrees."""

    HEAD = "地级代码,城市,指标,年份,数值,单位,年鉴卷,表号,表题,原表直链,备注,表注原文\n"

    def rows(self):
        import csv
        with (cp.DATA / "manual" / "city_history_gd_v22.csv").open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def test_every_served_cell_equals_its_named_source_cell(self):
        import csv
        rows = self.rows()
        self.assertEqual(len(rows), 913)
        with (cp.DATA / "manual" / "city_history_gd_v19.csv").open(encoding="utf-8-sig", newline="") as f:
            v19 = list(csv.DictReader(f))
        expect = {(r["地级代码"], r["指标"], int(r["年份"])): r["数值"] for r in rows if not (r["指标"] == "年末常住人口" and r["年鉴卷"] == "《广东统计年鉴2019》")}
        with cp.GD_V24B_CSV.open(encoding="utf-8-sig", newline="") as f:  # the 2014-2017 population: the newest volume per year
            v24b = list(csv.DictReader(f))
        self.assertEqual(len(v24b), 84)
        self.assertEqual({(r["年份"], r["年鉴卷"]) for r in v24b}, {("2014", "《广东统计年鉴2021》"), ("2015", "《广东统计年鉴2022》"), ("2016", "《广东统计年鉴2023》"), ("2017", "《广东统计年鉴2023》")})
        for r in v24b:
            expect[(r["地级代码"], r["指标"], int(r["年份"]))] = r["数值"]
        dropped = [r for r in rows if r["指标"] == "年末常住人口" and r["年鉴卷"] == "《广东统计年鉴2019》"]
        self.assertEqual(len(dropped), 105)  # 21 cities x 2014–2018 population, never served
        for r in v19:
            if r["指标"] == "年末常住人口" and r["年份"] == "2018":
                self.assertEqual(r["年鉴卷"], "《广东统计年鉴2024》")
                expect[(r["地级代码"], r["指标"], 2018)] = r["数值"]
        served = {}
        for code in {r["地级代码"] for r in rows}:
            h = json.loads((cp.WEB_DATA / "c" / f"{code}.json").read_text(encoding="utf-8"))["history"]
            for i in h["indicators"]:
                for p in i["series"]:
                    served[(code, i["key"], p["year"])] = p["value"]
        last = {}
        for (c, k, y) in expect:
            last[(c, k)] = max(y, last.get((c, k), 0))
        extra = {key for key in served if key not in expect}
        self.assertEqual({(c, y) for (c, k, y) in extra}, {("441900", 2025), ("440200", 2025), ("441500", 2025), ("440100", 2025), ("440300", 2025), ("440500", 2025), ("440700", 2025), ("440800", 2025), ("441600", 2025), ("445300", 2025), ("441200", 2025), ("441300", 2025), ("441700", 2025), ("442000", 2025), ("440600", 2025), ("440400", 2025), ("445100", 2025)})  # + 肇庆, 惠州, 阳江, 中山 (Kimi K1 to K4)  # 东莞 (V27), 广州, 深圳, 汕头, 江门 (V28/V29), 湛江 (V31): each 2025 bulletin continues its table
        bulletin = {}
        for name in ("web_city_latest_v27_2025.csv", "web_city_latest_v28v29_2025.csv", "web_city_latest_v31_2025.csv", "web_city_latest_k1_2025.csv", "web_city_latest_v33_2025.csv", "web_city_latest_k1a_2025.csv", "web_city_latest_v34_2025.csv", "web_city_base_k3_2023.csv", "web_city_latest_k1k4_2025.csv", "web_city_base_k5_2023.csv", "web_city_latest_k5_2025.csv"):
            with (cp.DATA / "manual" / name).open(encoding="utf-8-sig", newline="") as f:
                bulletin.update({r["行政区划代码"]: r for r in csv.DictReader(f)})
        for key in extra:
            self.assertIn(served[key], bulletin[key[0]].values(), key)
        self.assertEqual({k: v for k, v in served.items() if k not in extra}, expect)
        self.assertEqual(sorted({k[2] for k in served if k not in extra and k[1] == "年末常住人口"}), list(range(2014, 2025)))

    def test_table_notes_are_the_csv_text_labelled_and_only_for_feeding_tables(self):
        import csv
        with cp.GD_NOTES_CSV.open(encoding="utf-8-sig", newline="") as f:
            tn = {(r["年鉴卷"], r["表号"]): r["表注原文"] for r in csv.DictReader(f)}
        self.assertEqual(len(tn), 10)  # 7 + the 2021, 2022 and 2023 volumes' table 3-7 (the 2014-2017 population)
        for code in ("440100", "440300"):
            notes = json.loads((cp.WEB_DATA / "c" / f"{code}.json").read_text(encoding="utf-8"))["history"]["notes"]
            for (vol, tab), text in tn.items():
                self.assertEqual(notes.count(f"{vol}表 {tab} 注：{text}"), 1, (code, vol, tab))
            self.assertIn("2.深圳因完全城市化,无相关数据。", "".join(notes))
            self.assertIn("2017年起，深圳市地区生产总值数据包含深汕合作区。", "".join(notes))
        # a table that feeds no row is not shown: the 2019 volume's 3-7 (its population rows are dropped)
        h = cp.load_city_history()["440100"]["notes"]
        self.assertFalse(any(n.startswith("《广东统计年鉴2019》表 3-7") for n in h))

    def test_gdp_gap_note_arithmetic(self):
        import csv
        from decimal import Decimal as D
        with cp.GD_PROVINCE_GDP_CSV.open(encoding="utf-8-sig", newline="") as f:
            prov = {int(r["年份"]): D(r["数值"]) for r in csv.DictReader(f)}
        gap = {y: sum(D(r["数值"]) for r in self.rows() if r["指标"] == "地区生产总值" and r["年份"] == str(y)) - prov[y] for y in prov}
        self.assertEqual([gap[y] for y in cp.GD_GAP_YEARS], [D("4491.20"), D("3523.62"), D("3029.75"), D("1635.09")])
        self.assertTrue(all(abs(gap[y]) <= D("0.02") for y in prov if y >= 2018))
        self.assertIn("1635.09 至 4491.20", cp.GAP_NOTE_GD)
        notes = json.loads((cp.WEB_DATA / "c" / "440100.json").read_text(encoding="utf-8"))["history"]["notes"]
        self.assertEqual(notes.count(cp.GAP_NOTE_GD), 1)

    def test_the_2024_latest_file_adds_no_second_copy_and_equals_the_table(self):
        import csv
        cols = {"地区生产总值_亿元": "地区生产总值", "年末常住人口_万人": "年末常住人口",
                "城镇居民人均可支配收入_元": "城镇居民人均可支配收入", "农村居民人均可支配收入_元": "农村居民人均可支配收入"}
        by = {(r["地级代码"], r["指标"], r["年份"]): r["数值"] for r in self.rows()}
        with (cp.DATA / "manual" / "city_latest_gd_2024.csv").open(encoding="utf-8-sig", newline="") as f:
            latest = list(csv.DictReader(f))
        self.assertEqual(len(latest), 21)
        for r in latest:
            self.assertEqual(r["数据年份"], "2024")
            for col, ind in cols.items():
                self.assertEqual(r[col], by.get((r["地级代码"], ind, "2024"), ""), (r["地级代码"], col))

    def test_no_working_path_in_the_published_guangdong_files(self):
        for r in self.rows()[:1]:
            for code in (r["地级代码"], "440300"):
                text = (cp.WEB_DATA / "c" / f"{code}.json").read_text(encoding="utf-8")
                for bad in ("/Users/", "incoming/", "refs/", "qwen"):
                    self.assertNotIn(bad, text)

    def test_revision_note_appears_only_when_a_2023_figure_differs(self):
        blk = {"indicators": [{"key": "地区生产总值", "label": "地区生产总值", "unit": "亿元", "source": "S",
                               "series": [{"year": 2022, "value": "100.00"}, {"year": 2023, "value": "110.50"}]}],
               "notes": ["表 2-15 注：甲。"], "revision_note": cp.REVISION_NOTE_GD}
        same = {2023: {"year": 2023, "source_table": "T", "_raw": {"gdp_yi": "110.5"}}}  # the same number, printed differently
        self.assertEqual(cp.merge_city_history(blk, same)["notes"], ["表 2-15 注：甲。"])
        diff = {2023: {"year": 2023, "source_table": "T", "_raw": {"gdp_yi": "110.40"}}}
        self.assertEqual(cp.merge_city_history(blk, diff)["notes"], ["表 2-15 注：甲。", cp.REVISION_NOTE_GD])
        self.assertEqual(cp.merge_city_history(blk, None)["notes"], ["表 2-15 注：甲。"])  # nothing to compare with
        plain = {k: v for k, v in blk.items() if k != "revision_note"}  # a file without the note (Hubei) never gets it
        self.assertEqual(cp.merge_city_history(plain, diff)["notes"], ["表 2-15 注：甲。"])

    def test_revision_note_is_on_every_city_whose_2023_differs_and_text_is_exact(self):
        cities = json.loads((cp.WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        key = {"地区生产总值": "gdp_yi", "年末常住人口": "population_wan", "城镇居民人均可支配收入": "income_urban_yuan", "农村居民人均可支配收入": "income_rural_yuan"}
        from decimal import Decimal
        differ = set()
        for r in self.rows():
            if r["年份"] == "2023":
                c = next(c for c in cities if c["code"] == r["地级代码"])
                rec = next(e for e in [c["city_economy"], *c.get("city_economy_years", [])] if e["year"] == 2023)  # the figure published before the table's volume
                top = rec[key[r["指标"]]]
                if top is not None and Decimal(str(top)) != Decimal(r["数值"]):
                    differ.add(r["地级代码"])
        self.assertEqual(len(differ), 21)
        note = "本表为《广东统计年鉴2025》的数字，其中往年数经过修订：2023 年的数与此前发布的 2023 年数（《广东统计年鉴2024》，广州为 2023 年统计公报）不同。"
        self.assertEqual(note, cp.REVISION_NOTE_GD)
        for code in {r["地级代码"] for r in self.rows()}:
            notes = json.loads((cp.WEB_DATA / "c" / f"{code}.json").read_text(encoding="utf-8"))["history"]["notes"]
            self.assertEqual(notes.count(note), 1 if code in differ else 0, code)

    def test_table_notes_come_from_the_csv_once_each(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            a.write_text(self.HEAD + "".join(
                f"440300,深圳市,地区生产总值,{y},1.0{y - 2000},亿元,《V》,2-15,T,http://x,,注：含深汕。\n" for y in (2022, 2023))
                + "440300,深圳市,年末常住人口,2023,5.0,万人,《V》,3-7,T2,http://x,,\n", encoding="utf-8-sig")
            h = cp.load_city_history([(a, {}, {})])
        self.assertEqual(h["440300"]["notes"], ["《V》表 2-15 注：注：含深汕。"])
        self.assertNotIn("revision_note", h["440300"])


class MergedHistoryTest(unittest.TestCase):
    """历年数据 extended with the city-economy record of a year the history CSV does not print (temp data only)."""

    SRC_GD = "《广东统计年鉴2024》表 2-14 各市地区生产总值"

    @staticmethod
    def econ(year, raw, table="《2025年国民经济和社会发展统计公报》"):
        return {"year": year, "source_table": table, "_raw": raw}

    def block(self):
        return {"indicators": [{"key": "地区生产总值", "label": "地区生产总值", "unit": "亿元", "source": self.SRC_GD,
                                "series": [{"year": 2022, "value": "100.50"}, {"year": 2023, "value": "110.00"}]}],
                "notes": ["表 3-7 注：测试。"]}

    def test_one_source_keeps_the_source_text_unchanged(self):
        b = self.block()
        m = cp.merge_city_history(b, {2023: self.econ(2023, {"gdp_yi": "999"})})  # 2023 is in the CSV: the CSV wins
        self.assertEqual(m, b)

    def test_extra_year_is_appended_with_a_source_line_naming_every_source_and_its_years(self):
        m = cp.merge_city_history(self.block(), {2024: self.econ(2024, {"gdp_yi": "120.60", "income_urban_yuan": "5"})})
        g = m["indicators"][0]
        self.assertEqual([p["year"] for p in g["series"]], [2022, 2023, 2024])
        self.assertEqual(g["series"][-1]["value"], "120.60")  # the string as printed, trailing zero kept
        self.assertEqual(g["source"], f"2022–2023：{self.SRC_GD}；2024：《2025年国民经济和社会发展统计公报》")
        self.assertEqual([i["key"] for i in m["indicators"]], ["地区生产总值"])  # a single-year income is no table
        self.assertEqual(m["notes"], ["表 3-7 注：测试。", "2024 年的数字不出自本表，取自各项来源所列的另一资料，口径可能与表中往年不同，不可直接比较。"])

    def test_source_line_groups_years_and_sources(self):
        cells = {2024: self.econ(2024, {"gdp_yi": "1"}), 2025: self.econ(2025, {"gdp_yi": "2"}, "表甲"), 2026: self.econ(2026, {"gdp_yi": "3"}, "表甲")}
        g = cp.merge_city_history(self.block(), cells)["indicators"][0]
        self.assertEqual(g["source"], f"2022–2023：{self.SRC_GD}；2024：《2025年国民经济和社会发展统计公报》；2025–2026：表甲")
        self.assertEqual(cp._year_runs([2014, 2015, 2016, 2025]), "2014–2016、2025")

    def test_a_city_without_a_table_needs_two_distinct_years_per_indicator(self):
        self.assertIsNone(cp.merge_city_history(None, {2023: self.econ(2023, {"gdp_yi": "5"})}))
        self.assertIsNone(cp.merge_city_history(None, {}))
        two = cp.merge_city_history(None, {2023: self.econ(2023, {"gdp_yi": "5", "population_wan": "9"}),
                                            2024: self.econ(2024, {"gdp_yi": "6.0"}, "表乙")})
        self.assertEqual([i["key"] for i in two["indicators"]], ["地区生产总值"])  # population has one year only
        self.assertEqual(two["indicators"][0]["unit"], "亿元")
        self.assertEqual(two["indicators"][0]["source"], "2023：《2025年国民经济和社会发展统计公报》；2024：表乙")
        self.assertEqual(two["notes"], ["各年数字取自各项来源所列的不同资料，口径可能不同，不可直接比较。"])  # two sources

    def test_city_data_merges_for_a_prefecture_city_and_leaves_municipalities_alone(self):
        gz = {"code": "440100", "name": "广州", "type": "city"}
        cells = {"440100": {2024: self.econ(2024, {"gdp_yi": "1.0"})}}
        d = cp.city_data(gz, [gz], "广东省", None, {"440100": self.block()}, cells)
        self.assertEqual(d["history"]["indicators"][0]["series"][-1], {"year": 2024, "value": "1.0"})
        cd = cp.city_data(gz, [gz], "广东省", None, {"440100": self.block()}, None)
        self.assertEqual(cd["history"], self.block())
        lone = {"code": "510100", "name": "成都", "type": "city"}
        self.assertNotIn("history", cp.city_data(lone, [lone], "四川省", None, None, {"510100": {2023: self.econ(2023, {"gdp_yi": "1"})}}))
        muni = {"code": "310000", "name": "上海", "type": "city", "figures_from": "province"}
        hist = {"indicators": {"a": 1}, "volumes": {}, "provinces": {"310000": {"x": 1}}}
        m = cp.city_data(muni, [muni], "直辖市", hist, None, {"310000": {2024: self.econ(2024, {"gdp_yi": "1"})}})
        self.assertEqual(m["history"]["indicators"], {"a": 1})

    def test_built_guangdong_page_is_unchanged_in_shape(self):
        doc = json.loads((Path(__file__).resolve().parent.parent / "web" / "data" / "c" / "440300.json").read_text(encoding="utf-8"))
        g = doc["history"]["indicators"][0]
        self.assertEqual(g["source"], "2014–2024：《广东统计年鉴2025》表 2-15 各市地区生产总值；2025：《深圳市2025年国民经济和社会发展统计公报》")  # the 2025 bulletin (V28) continues the table
        self.assertEqual(g["series"][0], {"year": 2014, "value": "17041.93"})


class CardTest(unittest.TestCase):
    def test_font_found_and_card_is_1200x630(self):
        self.assertIn("label", city_card.find_font())
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "x.jpg"
            city_card.render(cp.card_spec(city(name="巴音郭楞蒙古自治州很长很长很长"), "山东省"), out)
            from PIL import Image
            with Image.open(out) as im:
                self.assertEqual(im.size, (1200, 630))

    def test_card_draws_the_map_brand(self):
        from PIL import ImageDraw
        drawn: list[str] = []
        orig = ImageDraw.ImageDraw.text

        def spy(self, xy, text, *a, **k):
            drawn.append(str(text))
            return orig(self, xy, text, *a, **k)

        ImageDraw.ImageDraw.text = spy
        try:
            with tempfile.TemporaryDirectory() as d:
                city_card.render(cp.card_spec(city(), "山东省"), Path(d) / "x.jpg")
                city_card.render(cp.card_spec(city(population=None, city_economy=None), "山东省"), Path(d) / "y.jpg")
        finally:
            ImageDraw.ImageDraw.text = orig
        self.assertIn("中国策略地图", drawn)
        self.assertIn("中国策略地图 · 真实统计数据", drawn)
        for t in drawn:
            self.assertNotIn("中国城市数据", t)

    def test_discovered_by_the_check_runner(self):
        names = [n for n, _ in check.builder_checks()]
        self.assertIn("city_pages", names)


if __name__ == "__main__":
    unittest.main()


class LiaoningHeilongjiangHistoryTest(unittest.TestCase):
    """v1.18: 辽宁 and 黑龙江 历年数据 from their verified files; pre-census population and Liaoning's 2015 GDP are not shown."""

    @classmethod
    def setUpClass(cls):
        cls.h = cp.load_city_history()

    def years(self, code, key):
        return [s["year"] for it in self.h[code]["indicators"] if it["key"] == key for s in it["series"]]

    def test_liaoning_years(self):
        for code in [f"21{n:02d}00" for n in range(1, 15)]:
            self.assertEqual(self.years(code, "地区生产总值"), [2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024], code)
            pop = [2020, 2021, 2022, 2024] if code == "211200" else [2020, 2021, 2022, 2023, 2024]  # 铁岭 2023: blank in the 2024 volume's 附录2
            self.assertEqual(self.years(code, "年末常住人口"), pop, code)
            self.assertEqual(self.years(code, "城镇居民人均可支配收入"), list(range(2014, 2025)), code)
        self.assertEqual(len(self.h["210100"]["notes"]), 4)

    def test_heilongjiang_years(self):
        for code in [f"23{n:02d}00" for n in range(1, 13)] + ["232700"]:
            self.assertEqual(self.years(code, "地区生产总值"), list(range(2015, 2025)), code)
            self.assertEqual(self.years(code, "年末常住人口"), [2022, 2023, 2024], code)
            self.assertEqual(self.years(code, "农村居民人均可支配收入"), list(range(2016, 2025)), code)

    def test_printed_values(self):
        gdp = {s["year"]: s["value"] for it in self.h["210100"]["indicators"] if it["key"] == "地区生产总值" for s in it["series"]}
        self.assertEqual(gdp[2016], "5546.4")
        self.assertNotIn(2015, gdp)


class JilinHistoryTest(unittest.TestCase):
    """v1.19: 吉林 历年数据 from 《吉林统计年鉴2025》; table 3-3 prints 总人口, so no population is shown."""

    @classmethod
    def setUpClass(cls):
        cls.h = cp.load_city_history()

    def years(self, code, key):
        return [s["year"] for it in self.h[code]["indicators"] if it["key"] == key for s in it["series"]]

    def test_jilin_years(self):
        for code in ["220100", "220200", "220300", "220400", "220500", "220600", "220700", "220800", "222400"]:
            self.assertIn(2024, self.years(code, "地区生产总值"), code)
            self.assertEqual(self.years(code, "年末常住人口"), [], code)
            self.assertEqual(self.years(code, "城镇居民人均可支配收入"), list(range(2019, 2025)), code)

    def test_changchun_gdp_is_the_printed_wanyuan_shifted(self):
        g = [s for it in self.h["220100"]["indicators"] if it["key"] == "地区生产总值" for s in it["series"] if s["year"] == 2024]
        self.assertEqual(g[0]["value"], "7632.1928")  # 76321928 万元


class HistorySourceLabelTest(unittest.TestCase):
    def test_no_doubled_year_range_in_any_history_source(self):
        import re
        for f in sorted((cp.WEB_DATA / "c").glob("*.json")):
            doc = json.loads(f.read_text(encoding="utf-8"))
            h = (doc.get("history") if isinstance(doc, dict) else None) or {}
            for i in h.get("indicators", []) if isinstance(h, dict) else []:
                if isinstance(i, dict):
                    self.assertIsNone(re.search(r"\d{4}(–\d{4})?：\d{4}(–\d{4})?：", i.get("source", "")), (f.name, i.get("key")))


class HistoryMixedSourceNoteTest(unittest.TestCase):
    """A history table built only from records of different sources says so; a bulletin's revision of an earlier year is quoted."""

    def test_xinxiang_notes(self):
        import json
        d = json.loads((Path(__file__).resolve().parent.parent / "web" / "data" / "c" / "410700.json").read_text(encoding="utf-8"))
        notes = d["history"]["notes"]
        self.assertIn("各年数字取自各项来源所列的不同资料，口径可能不同，不可直接比较。", notes)
        self.assertTrue(any("2024年全市地区生产总值修订为3552.92亿元" in n for n in notes))


class HistorySourceLinksTest(unittest.TestCase):
    """The 历年数据 years taken from a city-economy record keep that record's address (ruling 31)."""

    ARCH = "https://web.archive.org/web/20241210215454/http://tjj.example.gov.cn/x.pdf"

    def merged(self):
        def rec(y, t, u):
            return {"year": y, "source_table": t, "source_url": u, "_raw": {"gdp_yi": "1"}}
        return cp.merge_city_history(None, {2023: rec(2023, "《甲2023公报》", self.ARCH), 2025: rec(2025, "《甲2025公报》", "https://a.example/2025.pdf")})

    def test_source_links_carry_years_title_and_url_and_the_source_text_is_unchanged(self):
        g = self.merged()["indicators"][0]
        self.assertEqual(g["source"], "2023：《甲2023公报》；2025：《甲2025公报》")
        self.assertEqual(g["source_links"], [
            {"years": "2023", "title": "《甲2023公报》（网页存档 2024-12-10）", "url": self.ARCH},
            {"years": "2025", "title": "《甲2025公报》", "url": "https://a.example/2025.pdf"}])

    def test_no_url_no_link(self):
        m = cp.merge_city_history(None, {y: {"year": y, "source_table": "表", "_raw": {"gdp_yi": "1"}} for y in (2023, 2025)})
        self.assertNotIn("source_links", m["indicators"][0])

    def test_xining_built_data_and_page_link_to_the_archive(self):
        import json
        root = Path(__file__).resolve().parent.parent / "web"
        d = json.loads((root / "data" / "c" / "630100.json").read_text(encoding="utf-8"))
        links = [l for i in d["history"]["indicators"] for l in i.get("source_links", [])]
        l23 = [l for l in links if l["years"] == "2023"]
        self.assertTrue(l23 and all(l["url"].startswith("https://web.archive.org/web/") and "网页存档 2024-12-10" in l["title"] for l in l23))
        page = (root / "c" / "630100" / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'href="{cp._enc_url(l23[0]["url"])}"', page)


class AskRoseTest(unittest.TestCase):
    """The citable first sentence, the 问 Rosé block and the breadcrumb: only present fields, the file's own digits, year and source."""

    SRC = "《2025年济宁市国民经济和社会发展统计公报》"
    URL = "https://example.test/jining.pdf"

    def econ(self, **kw):
        e = {"year": 2025, "gdp_yi": 5516.47, "population_wan": 835.5, "income_all_yuan": 40001.0, "income_urban_yuan": 50002.0,
             "income_rural_yuan": 30003.0, "gdp_per_capita_yuan": None, "source_table": self.SRC, "source_url": self.URL, "source_urls": [self.URL]}
        e.update(kw)
        return e

    def test_lead_sentence_has_exact_digits_year_and_source(self):
        self.assertEqual(cp.lead_sentence(city(name_full="济宁市", city_economy=self.econ())),
                         f"济宁市 2025 年地区生产总值为 5516.47 亿元（{self.SRC}）。")

    def test_rank_block_sits_right_after_the_figures_ahead_of_ask_rose_and_sources(self):
        c = city(name_full="济宁市", city_economy=self.econ())
        rank = '    <section class="cp-sec cp-rank"><h2>全国排名</h2></section>\n'
        p = cp.page_html(c, ORIGIN, "山东省", rank, {"history": {"indicators": [{"source_links": [{"years": "2023", "title": "表", "url": "https://x.test/a"}]}]}})
        order = [p.index(x) for x in ('class="cp-sec cp-figs"><h2>主要数字', "cp-rank", "历年数据来源", 'id="ask-rose"', '<main id="city">')]
        self.assertEqual(order, sorted(order))
        self.assertEqual(len(set(order)), 5)

    def test_preliminary_is_said_and_no_growth_rate_is_ever_written(self):
        c = city(name_full="济宁市", city_economy=self.econ(preliminary=["gdp_yi"]))
        self.assertIn("初步核算数", cp.lead_sentence(c))
        page = cp.page_html(c, ORIGIN, "山东省")
        for word in ("增长", "同比", "增速"):
            self.assertNotIn(word, page.split('<main id="city">')[0].split('<p class="cp-desc">')[1])

    def test_three_questions_each_with_year_and_source_link(self):
        items = cp.qa_items(city(name_full="济宁市", city_economy=self.econ()))
        self.assertEqual([i["q"] for i in items], ["济宁市的地区生产总值是多少？", "济宁市的常住人口是多少？", "济宁市的居民人均可支配收入是多少？"])
        self.assertIn("5516.47 亿元", items[0]["fact"])
        self.assertIn("835.5 万人", items[1]["fact"])
        self.assertIn("40001 元（城镇居民 50002 元，农村居民 30003 元）", items[2]["fact"])
        html = cp.qa_html(items)
        self.assertEqual(html.count("<dt>"), 3)
        self.assertEqual(html.count(f'href="{self.URL}"'), 3)
        self.assertIn(cp.ASK_NOTE, html)  # marked: from the bulletin, not live AI
        self.assertIn("不是实时 AI 回答", html)

    def test_blanks_drop_their_part(self):
        items = cp.qa_items(city(city_economy=self.econ(population_wan=None, income_all_yuan=None, income_urban_yuan=None, income_rural_yuan=None)))
        self.assertEqual([i["q"] for i in items], ["济宁的地区生产总值是多少？"])
        only_pop = cp.qa_items(city(city_economy=self.econ(gdp_yi=None, income_all_yuan=None, income_urban_yuan=None, income_rural_yuan=None)))
        self.assertEqual(len(only_pop), 1)
        self.assertIn("常住人口", only_pop[0]["q"])
        self.assertIn("年末常住人口为 835.5 万人", cp.lead_sentence(city(city_economy=self.econ(gdp_yi=None, income_all_yuan=None, income_urban_yuan=None, income_rural_yuan=None))))

    def test_no_year_or_no_source_link_means_no_answer(self):
        self.assertEqual(cp.qa_items(city(city_economy=self.econ(source_urls=[], source_url=None))), [])
        self.assertEqual(cp.qa_items(city(city_economy=self.econ(source_table=None))), [])
        self.assertIsNone(cp.lead_sentence(city(city_economy=None, gdp=None)))
        page = cp.page_html(city(city_economy=self.econ(source_urls=[], source_url=None)), ORIGIN, "山东省")
        self.assertNotIn('id="ask-rose"', page)
        self.assertNotIn('class="cp-cite"', page)

    def test_a_city_with_nothing_has_no_block_and_no_date(self):
        c = city(city_economy=None, population=None)
        page = cp.page_html(c, ORIGIN, "山东省")
        self.assertNotIn("ask-rose", page)
        self.assertNotIn("最近核对", page)

    def test_checked_line_only_when_given(self):
        self.assertNotIn("最近核对", cp.page_html(city(), ORIGIN, "山东省"))
        self.assertIn('<p class="cp-checked">最近核对 2026-12-07</p>', cp.page_html(city(), ORIGIN, "山东省", checked_on="2026-12-07"))
        self.assertEqual(cp.city_data(city(), [city()], "山东省", checked_on="2026-12-07")["checked_on"], "2026-12-07")
        self.assertNotIn("checked_on", cp.city_data(city(), [city()], "山东省"))

    def test_breadcrumb_country_province_city(self):
        page = cp.page_html(city(name_full="济宁市"), ORIGIN, "山东省")
        self.assertIn('<a href="/">全国</a>', page)
        self.assertIn('<a href="/c/#p-SD">山东省</a>', page)
        self.assertIn('<span aria-current="page">济宁市</span>', page)
        sh = cp.page_html(city(code="310000", name="上海", name_full="上海市", type="直辖市", states=["SH"]), ORIGIN, "直辖市")
        self.assertNotIn("/c/#p-", sh)  # a 直辖市 is its own province: 全国 > 上海市

    def test_shipped_pages_match_their_files(self):
        """Every built page: its lead and its answers carry the numbers of the city's own data file, and its year and source link."""
        web = Path(__file__).resolve().parent.parent / "web"
        n = 0
        for f in sorted((web / "data" / "c").glob("[0-9]*.json")):
            doc = json.loads(f.read_text(encoding="utf-8"))
            page = (web / "c" / f.stem / "index.html").read_text(encoding="utf-8")
            e = doc.get("city_economy") or {}
            cite = re.search(r'<p class="cp-cite">(.*?)</p>', page)
            if not cite:
                continue
            n += 1
            m = re.search(r"([\d.]+) 亿元|([\d.]+) 万人|为 ([\d.]+) 元", cite.group(1))
            val = float(next(g for g in m.groups() if g))
            truth = [e.get(k) for k in ("gdp_yi", "population_wan", "income_all_yuan", "income_urban_yuan", "income_rural_yuan") if e.get(k) is not None]
            if e:
                self.assertIn(val, truth, f.stem)
            else:  # a 直辖市: the page's own history cell
                self.assertAlmostEqual(val, next(float(p["value"]) for p in doc["history"]["provinces"][f.stem]["series"]["gdp"]
                                                 if re.search(rf"{p['year']} 年地区生产总值", cite.group(1))), places=2)
            dl = re.search(r'id="ask-rose">.*?<dl>(.*?)</dl>', page, re.S).group(1)
            ans = re.findall(r"<dd>(.*?)</dd>", dl, re.S)
            self.assertTrue(1 <= len(ans) <= 3, f.stem)
            for a in ans:
                self.assertRegex(a, r"20\d\d 年", f.stem)
                self.assertIn('<a href="http', a)
                self.assertNotRegex(a, r"增长|同比|增速")
            for num in re.findall(r"\d[\d.]*\d|\d", re.sub(r"<[^>]+>|20\d\d 年|《[^》]*》|\([^)]*\)", "", " ".join(a.split("来源：")[0] for a in ans))):
                self.assertIn(float(num), [float(v) for v in re.findall(r"\d[\d.]*\d|\d", json.dumps({k: v for k, v in e.items() if isinstance(v, (int, float))}))]
                              + ([float(p["value"]) for p in doc.get("history", {}).get("provinces", {}).get(f.stem, {}).get("series", {}).get("gdp", [])] if not e else []), f"{f.stem}: {num}")
        self.assertGreater(n, 300)

    def test_municipalities_use_their_own_year_label(self):
        web = Path(__file__).resolve().parent.parent / "web"
        for code in ("110000", "120000", "310000", "500000"):
            page = (web / "c" / code / "index.html").read_text(encoding="utf-8")
            self.assertRegex(re.search(r'<p class="cp-cite">(.*?)</p>', page).group(1), r"^.{2,4}市 2025 年地区生产总值为 [\d.]+ 亿元（初步核算数，《[^》]*统计公报》）")  # since 8 Dec 2026 a 直辖市 leads with its own 2025 公报 row
            self.assertEqual(page.count("<dt>"), 3, code)  # GDP, population and income, like any city with a bulletin row
            self.assertNotIn('class="cp-crumb"><a href="/">全国</a> <span aria-hidden="true">›</span> <a', page)
