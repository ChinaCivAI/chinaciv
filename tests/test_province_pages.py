"""Province pages (/p/<6-digit code>/, pipeline/build/province_pages.py): every province-level unit has a page; every figure shows its year and an
official link; every value equals the data file it is written from; no vendor or working-path names; one Dataset block per exported page;
the export adds the Markdown twin, the sitemap and llms.txt entries and the city pages' link to their province."""
import html
import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline.build import province_pages as pp
from tools.export_public import build

CIV = Path(__file__).resolve().parent.parent
WEB = CIV / "web"
DATA = WEB / "data"
HOST = "https://chinaciv.example"
FORBIDDEN = re.compile(r"refs/|/Users/|incoming/|qwen|kimi|claude|anthropic|opus|sonnet|haiku|codex|scratchpad|VERIFY", re.I)
BLOCK = re.compile(r'<script type="application/ld\+json">\n(.*?)\n</script>', re.S)
FIG = re.compile(r'<li data-fig="([^"]+)">(.*?)</li>', re.S)
YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2} 年")


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def text_of(code):
    return (WEB / "p" / code / "index.html").read_text(encoding="utf-8")


STATES = load("states.json")
HISTORY = load("province_history.json")
CODES = [f"{s['code']}0000" for s in STATES]
MAINLAND = [c for c, s in zip(CODES, STATES) if s.get("population") is not None]
# links that the source itself gives only over http (kept as printed, not upgraded): the province bulletins and city GDP pages
HTTP_ONLY = ({b["url"] for b in HISTORY["bulletins"].values() if not b["url"].startswith("https://")}
             | {u for c in load("cities.json") for u in ((c.get("city_economy") or {}).get("source_urls") or [(c.get("city_economy") or {}).get("source_url")])
                if isinstance(u, str) and u.startswith("http://")})


class ProvincePagesTest(unittest.TestCase):
    def test_every_province_has_a_page_a_record_and_an_index_link(self):
        self.assertEqual(len(CODES), 34)
        index = (WEB / "p" / "index.html").read_text(encoding="utf-8")
        for st, code in zip(STATES, CODES):
            self.assertTrue((WEB / "p" / code / "index.html").is_file(), code)
            self.assertTrue((DATA / "p" / f"{code}.json").is_file(), code)
            self.assertIn(f'href="/p/{code}/"', index, code)
            self.assertIn(f"<h1>{html.escape(st.get('name_zh') or st['name'])}</h1>", text_of(code))
        self.assertEqual(sorted(p.name for p in (WEB / "p").iterdir() if p.is_dir()), sorted(CODES))

    def test_page_shape_matches_city_pages(self):
        for code in CODES:
            t = text_of(code)
            self.assertIn('<link rel="stylesheet" href="/css/citypage.css">', t)
            self.assertIn('class="cp-brand" href="/c/">中国策略地图</a>', t)
            self.assertIn(pp.PRIVACY_LINE, t)
            self.assertIn(pp.FOOT_LINE, t)
            self.assertIn('<footer class="cp-foot2">', t)
            self.assertIn('<nav class="cp-crumb"', t)
            self.assertIn('<meta name="robots" content="noindex, nofollow">', t)
            self.assertEqual(pp.page_problems(t), [], code)
            self.assertNotIn("application/ld+json", t)

    def test_every_figure_has_a_year_and_an_official_link(self):
        for code in MAINLAND:
            t = text_of(code)
            figs = FIG.findall(t)
            self.assertGreaterEqual(len(figs), 12, code)
            for key, li in figs:
                self.assertRegex(li, YEAR, f"{code} {key}: no year")
                hrefs = re.findall(r'href="(https?://[^"]+)"', li)
                self.assertTrue(hrefs, f"{code} {key}: no official link")
                for h in hrefs:
                    h = html.unescape(h)
                    self.assertTrue(h.startswith("https://") or h in {pp._enc_url(u) for u in HTTP_ONLY} | HTTP_ONLY, f"{code} {key}: {h}")
            for u in re.findall(r'<li data-city-row="\d{6}">.*?</li>', t, re.S):
                if "无数据" not in u:
                    self.assertRegex(u, YEAR)

    def test_figures_equal_their_data_file(self):
        nation = load("nation.json")
        for st in STATES:
            code = f"{st['code']}0000"
            rec = json.loads((DATA / "p" / f"{code}.json").read_text(encoding="utf-8"))
            by = {f["key"]: f for f in rec["figures"]}
            if st.get("population") is None:
                self.assertEqual(by, {}, code)
                self.assertIn("无数据", text_of(code))
                continue
            self.assertEqual(by["population"]["raw"], st["population"])
            self.assertEqual(by["gdp"]["raw"], st["gdp"])
            self.assertEqual(by["population"]["year"], st["population_year"])
            self.assertEqual(by["gdp"]["year"], st["gdp_year"])
            for key in ("disposable_income", "employed", "grain_output", "rd_spending", "electricity", "colleges", "museum_count", "museum_visits",
                        "library_count", "library_holdings"):
                if st.get(key) is not None:
                    self.assertEqual(by[key]["raw"], st[key], f"{code} {key}")
            if (st.get("yields") or {}).get("culture") is not None:
                self.assertEqual(by["culture"]["raw"], st["yields"]["culture"])
            # the digits on the page are the data's digits (exact decimals, a unit change only)
            t = html.unescape(text_of(code))
            for k, f in by.items():
                self.assertIn(f"{f['text']} {f['unit']}（{f['year']} 年", t, f"{code} {k}")
            self.assertIn(nation["fields"]["grain_output"]["label"], t)
            self.assertEqual(by["gdp"]["text"], pp.fmt(st["gdp"], 10 ** 8))

    def test_history_table_equals_province_history(self):
        for code in MAINLAND:
            rec = json.loads((DATA / "p" / f"{code}.json").read_text(encoding="utf-8"))
            h = rec["history"]
            series = HISTORY["provinces"][code]["series"]
            keys = [c["key"] for c in h["columns"]]
            self.assertEqual(keys[:4], pp.KEYS)
            n = 0
            for row in h["rows"]:
                for k, cell in zip(keys, row["cells"]):
                    pts = {p["year"]: p for p in series.get(k, [])}
                    if cell is None:
                        self.assertNotIn(row["year"], pts, f"{code} {k} {row['year']}")
                    else:
                        self.assertEqual(cell["value"], pts[row["year"]]["value"], f"{code} {k} {row['year']}")
                        n += 1
                        if cell["bulletin"]:
                            self.assertTrue(pts[row["year"]].get("bulletin"))
            self.assertEqual(n, sum(len(series.get(k, [])) for k in keys), code)  # no point left out, none added
            t = text_of(code)
            self.assertEqual(len(re.findall(r"<tr><th scope=\"row\" class=\"cv-qx-first\">", t)), len(h["rows"]), code)
            for row in h["rows"]:
                for cell in row["cells"]:
                    if cell:
                        self.assertIn(f">{html.escape(cell['value'])}<", t)
            if code in HISTORY["bulletins"]:
                self.assertIn(f'{HISTORY["bulletins"][code]["year"]} 年数（省统计公报）', t)

    def test_blank_is_a_dash_never_zero(self):
        for code in MAINLAND:
            t = text_of(code)
            for td in re.findall(r'<td class="cv-qx-none">(.*?)</td>', t):
                self.assertEqual(td, pp.DASH)
        self.assertIn("无数据", text_of("710000"))

    def test_city_lists(self):
        cities = load("cities.json")
        for st, code in zip(STATES, CODES):
            t = text_of(code)
            mine = [c for c in cities if re.fullmatch(r"\d{6}", str(c.get("code") or "")) and (c.get("states") or [None])[0] == st["abbr"]]
            for c in mine:
                self.assertIn(f'href="/c/{c["code"]}/"', t, f"{code}: {c['name']}")
            self.assertEqual(len(re.findall(r'data-city="\d{6}"', t)), len(mine), code)
            for c in mine:
                e = c.get("city_economy") or {}
                if isinstance(e.get("gdp_yi"), (int, float)) and len(mine) > 1:
                    self.assertIn(f"{pp.fmt(e['gdp_yi'])} 亿元（{e['year']} 年", html.unescape(t), c["name"])
        for muni, city in (("110000", "110000"), ("310000", "310000"), ("120000", "120000"), ("500000", "500000")):
            if (WEB / "c" / city).is_dir():
                self.assertIn(f'href="/c/{city}/"', text_of(muni))

    def test_notes_equal_the_panel(self):
        js = (WEB / "js" / "ui" / "provinceHistory.js").read_text(encoding="utf-8")
        self.assertIn(pp.SOURCE_LINE, js)
        self.assertIn(pp.GRAIN_NOTE, js)
        self.assertIn(pp.MARK, (WEB / "js" / "ui" / "cityHistory.js").read_text(encoding="utf-8"))
        for k, v in pp.EXTRA_PUBLISHER.items():
            self.assertIn(v, js)

    def test_no_forbidden_names(self):
        for code in CODES:
            for p in (WEB / "p" / code / "index.html", DATA / "p" / f"{code}.json"):
                self.assertIsNone(FORBIDDEN.search(p.read_text(encoding="utf-8")), f"{p.name} {code}")
        self.assertIsNone(FORBIDDEN.search((WEB / "p" / "index.html").read_text(encoding="utf-8")))


class ProvinceExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "out"
        build(cls.out, canonical=HOST, index=True, brand=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_one_dataset_per_page_and_the_rest_of_the_head(self):
        for code in CODES:
            t = (self.out / "p" / code / "index.html").read_text(encoding="utf-8")
            blocks = [json.loads(m.replace("<\\/", "</")) for m in BLOCK.findall(t)]
            self.assertEqual([b["@type"] for b in blocks].count("Dataset"), 1, code)
            self.assertEqual([b["@type"] for b in blocks].count("FAQPage"), 1 if code in MAINLAND else 0, code)
            self.assertEqual([b["@type"] for b in blocks].count("BreadcrumbList"), 1, code)
            ds = next(b for b in blocks if b["@type"] == "Dataset")
            self.assertEqual(ds["url"], f"{HOST}/p/{code}/")
            self.assertEqual([x["encodingFormat"] for x in ds["distribution"]], ["text/markdown", "application/json"])
            self.assertEqual("temporalCoverage" in ds, code in MAINLAND, code)  # no figures, no years
            self.assertIn(f'<link rel="canonical" href="{HOST}/p/{code}/">', t)
            self.assertIn('<meta name="robots" content="index, follow">', t)
            self.assertIn("roseocean.ai", t)  # the credit line
            self.assertIn(f'<link rel="alternate" type="text/markdown" href="{HOST}/p/{code}/index.md">', t)

    def test_markdown_twin_holds_the_figures(self):
        for code in MAINLAND:
            md = (self.out / "p" / code / "index.md").read_text(encoding="utf-8")
            rec = json.loads((DATA / "p" / f"{code}.json").read_text(encoding="utf-8"))
            for f in rec["figures"]:
                self.assertIn(f"{f['label']}：{f['text']} {f['unit']}（{f['year']} 年", md)
                self.assertIn(f["source_url"], md)
            self.assertIsNone(FORBIDDEN.search(md))
        self.assertIn("无数据", (self.out / "p" / "710000" / "index.md").read_text(encoding="utf-8"))

    def test_sitemap_llms_and_city_crumb(self):
        sm = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        for code in CODES:
            self.assertIn(f"<loc>{HOST}/p/{code}/</loc>", sm)
        self.assertIn(f"<loc>{HOST}/p/</loc>", sm)
        llms = (self.out / "llms.txt").read_text(encoding="utf-8")
        self.assertIn(f"{HOST}/p/<6-digit administrative code>/", llms)
        self.assertIn(f"{HOST}/p/<code>/index.md", llms)
        foshan = (self.out / "c" / "440600" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<a href="/p/440000/">广东省</a>', foshan)
        self.assertNotIn("/c/#p-GD", foshan)
        ld = [json.loads(m.replace("<\\/", "</")) for m in BLOCK.findall(foshan)]
        crumb = next(b for b in ld if b["@type"] == "BreadcrumbList")
        self.assertIn(f"{HOST}/p/440000/", [i["item"] for i in crumb["itemListElement"]])
        self.assertIn('href="/p/"', (self.out / "c" / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
