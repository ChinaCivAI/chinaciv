"""Search and answer-engine switches of tools/export_public.py: off by default, and correct when on."""
import html
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.build_sources_page import build_page
from tools.export_public import build

CIV = Path(__file__).resolve().parent.parent
HOST = "https://chinaciv.example"
FORBIDDEN = re.compile(r"refs/|/Users/|incoming/|qwen|VERIFY|kimi|scratchpad", re.I)


def html_pages(out: Path):
    return [p for p in sorted(out.rglob("*.html")) if p.relative_to(out).as_posix() != "404.html"]


def path_of(out: Path, p: Path) -> str:
    rel = p.relative_to(out).as_posix()
    return "/" + rel[: -len("index.html")] if rel.endswith("index.html") else "/" + rel


def visible(text: str) -> str:
    text = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", text, flags=re.S | re.I)
    return html.unescape(re.sub(r"<[^>]+>", " ", text))


def strings(obj, key=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from strings(v, k)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v, key)
    elif isinstance(obj, str) and key not in ("@context", "@type", "url", "isBasedOn", "item", "license", "contentUrl"):
        yield obj


def meta(text: str, key: str) -> str:
    m = re.search(rf'<meta\s+name="{key}"\s+content="([^"]*)"', text)
    return html.unescape(m.group(1)) if m else ""


class SeoExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.default, cls.on = base / "default", base / "on"
        assert build(cls.default) == 0
        assert build(cls.on, canonical=HOST, index=True, brand=True) == 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # ---- default export: nothing changes
    def test_default_stays_noindex_everywhere(self):
        for p in html_pages(self.default) + [self.default / "404.html"]:
            text = p.read_text(encoding="utf-8")
            self.assertEqual(len(re.findall(r'<meta\s+name="robots"', text)), 1, p)
            self.assertIn('content="noindex, nofollow"', text, p)
            self.assertNotIn("application/ld+json", text, p)
            self.assertNotIn("manifest.webmanifest", text, p)

    def test_default_files(self):
        self.assertEqual((self.default / "robots.txt").read_text(), "User-agent: *\nDisallow: /\n")
        for name in ("sitemap.xml", "llms.txt", "manifest.webmanifest"):
            self.assertFalse((self.default / name).exists(), name)
        self.assertIn("X-Robots-Tag", (self.default / "vercel.json").read_text())
        self.assertIn("X-Robots-Tag", (self.default / "_headers").read_text())

    def test_default_canonical_and_name_unchanged(self):
        index = (self.default / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="canonical" href="https://civchina.vercel.app/">', index)
        self.assertIn("<title>中国策略地图：", index)
        self.assertNotIn("ChinaCiv", index)
        self.assertNotIn("<noscript>", index)

    def test_index_needs_canonical(self):
        with self.assertRaises(SystemExit):
            build(Path(self.tmp.name) / "bad", index=True)
        r = subprocess.run([sys.executable, str(CIV / "tools" / "export_public.py"), "--out", str(Path(self.tmp.name) / "bad2"), "--index"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--index requires --canonical", r.stderr)

    # ---- switched on
    def test_one_canonical_one_robots_on_host(self):
        for p in html_pages(self.on):
            text = p.read_text(encoding="utf-8")
            want = HOST + path_of(self.on, p)
            self.assertEqual(re.findall(r'<link rel="canonical" href="([^"]+)"', text), [want], p)
            self.assertEqual(re.findall(r'<meta property="og:url" content="([^"]+)"', text), [want], p)
            self.assertEqual(re.findall(r'<meta name="robots" content="([^"]+)"', text), ["index, follow"], p)
            self.assertNotIn("civchina.vercel.app", text, p)
            self.assertNotIn("civ.roseocean.ai", text, p)
            self.assertIn('<meta property="og:site_name" content="ChinaCiv">', text, p)
            self.assertIn('rel="manifest"', text, p)
            self.assertIn("ChinaCiv", re.search(r"<title>(.*?)</title>", text, re.S).group(1), p)

    def test_404_stays_noindex(self):
        self.assertIn("noindex", (self.on / "404.html").read_text(encoding="utf-8"))

    def test_headers_do_not_cancel_robots_meta(self):
        self.assertNotIn("X-Robots-Tag", (self.on / "vercel.json").read_text())
        self.assertNotIn("X-Robots-Tag", (self.on / "_headers").read_text())
        json.loads((self.on / "vercel.json").read_text())

    def test_robots_sitemap_llms_manifest(self):
        robots = (self.on / "robots.txt").read_text()
        self.assertTrue(robots.startswith("User-agent: *\nAllow: /\n") and robots.endswith(f"Sitemap: {HOST}/sitemap.xml\n"))
        locs = re.findall(r"<loc>([^<]+)</loc>", (self.on / "sitemap.xml").read_text(encoding="utf-8"))
        want = sorted(HOST + path_of(self.on, p) for p in html_pages(self.on))
        self.assertEqual(sorted(locs), want)
        for u in locs:
            self.assertTrue(u.startswith(HOST + "/"))
            rel = u[len(HOST) + 1:]
            self.assertTrue((self.on / rel / "index.html").is_file() if rel.endswith("/") or not rel else (self.on / rel).is_file(), u)
        llms = (self.on / "llms.txt").read_text(encoding="utf-8")
        for needle in ("/c/<6-digit", "/rank/<measure>/", "/sources/", "/about/", "无数据", "usaciv"):
            self.assertIn(needle, llms)
        man = json.loads((self.on / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(man["name"], "ChinaCiv")

    def test_jsonld_valid_and_figures_on_page(self):
        seen = {"WebSite": 0, "Dataset": 0, "WebPage": 0, "FAQPage": 0, "BreadcrumbList": 0}
        for p in html_pages(self.on):
            text = p.read_text(encoding="utf-8")
            blocks = re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', text, re.S)
            path = path_of(self.on, p)
            expect = 1 if (path == "/" or re.fullmatch(r"/c/\d{6}/|/rank/[a-z0-9-]+/|/compare/[a-z0-9-]+/|/c/|/rank/|/updates/|/about/|/data/|/p/\d{6}/", path)) else 0
            if re.fullmatch(r"/c/\d{6}/|/p/\d{6}/", path):  # plus the page's own FAQPage (its 问 Rosé block) and BreadcrumbList
                expect += ('id="ask-rose"' in text) + ('class="cp-crumb"' in text)
            self.assertEqual(len(blocks), expect, p)
            page_text = visible(text)
            for b in blocks:
                ld = json.loads(b)
                seen[ld["@type"]] += 1
                self.assertEqual("license" in ld, ld["@type"] == "Dataset")  # the licence sits on datasets only (tests/test_open_data.py)
                if ld["@type"] in ("FAQPage", "BreadcrumbList"):  # they describe the page, not a dataset: no creator
                    self.assertNotIn("creator", ld)
                else:
                    self.assertEqual(ld["creator"]["name"], "RoseOcean")  # ruling 36: creator and publisher are RoseOcean
                if ld["@type"] == "Dataset":
                    self.assertTrue(ld["isAccessibleForFree"])
                for s in strings(ld):
                    for num in re.findall(r"\d[\d,.]*\d|\d", s):
                        self.assertIn(num.rstrip(",."), page_text, f"{p}: {num} not on page")
        self.assertEqual(seen["WebSite"], 1)
        self.assertGreater(seen["Dataset"], 300)
        site = json.loads(re.search(r'ld\+json">\n(.*?)\n</script>', (self.on / "index.html").read_text(encoding="utf-8"), re.S).group(1))
        self.assertEqual((site["name"], site["alternateName"], site["inLanguage"], site["url"]), ("ChinaCiv", "中国文明地图", "zh-CN", HOST + "/"))

    def test_every_page_has_absolute_og_image(self):
        for p in html_pages(self.on):
            text = p.read_text(encoding="utf-8")
            m = re.search(r'<meta property="og:image" content="([^"]+)"', text)
            self.assertTrue(m and m.group(1).startswith(HOST + "/img/"), p.relative_to(self.on))
            self.assertTrue((self.on / m.group(1)[len(HOST) + 1:]).is_file(), p.relative_to(self.on))

    def test_default_adds_no_og_image_or_ai_files(self):
        self.assertNotIn("og:image", (self.default / "rank" / "gdp" / "index.html").read_text(encoding="utf-8"))
        self.assertFalse((self.default / "data" / "cities.csv").exists())
        self.assertFalse((self.default / "c" / "110000" / "index.md").exists())
        self.assertEqual((self.default / "robots.txt").read_text(), "User-agent: *\nDisallow: /\n")

    def test_robots_names_ai_crawlers_with_content_signal(self):
        t = (self.on / "robots.txt").read_text()
        for bot in ("GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "Bytespider", "Baiduspider", "YisouSpider",
                    "Sogou web spider", "360Spider", "Applebot", "Amazonbot"):
            self.assertRegex(t, rf"User-agent: {re.escape(bot)}\nAllow: /\n")
        self.assertIn("Content-Signal: search=yes, ai-input=yes, ai-train=yes", t)
        self.assertNotIn("Disallow: /\n", t)
        self.assertIn(f"Sitemap: {HOST}/sitemap.xml", t)

    def test_city_markdown_twins_and_csv(self):
        pages = [p.parent.name for p in (self.on / "c").glob("[0-9]*/index.html")]
        self.assertGreater(len(pages), 300)
        for code in pages:
            md = (self.on / "c" / code / "index.md").read_text(encoding="utf-8")
            self.assertIn(f"{HOST}/c/{code}/", md)
            self.assertNotRegex(md, FORBIDDEN)
            self.assertIn(f'href="{HOST}/c/{code}/index.md"', (self.on / "c" / code / "index.html").read_text(encoding="utf-8"))
        gz = (self.on / "c" / "440100" / "index.md").read_text(encoding="utf-8")
        self.assertRegex(gz, r"地区生产总值：[\d,.]+ 亿元（\d{4} 年")
        self.assertIn("http", gz)
        import csv
        rows = list(csv.DictReader(l for l in (self.on / "data" / "cities.csv").open(encoding="utf-8") if not l.startswith("#")))
        self.assertEqual(sorted(r["code"] for r in rows), sorted(pages))
        for r in rows:
            if r["gdp_yi"]:
                self.assertTrue(r["economy_source_url"].startswith("http") and r["economy_year"], r["code"])
        self.assertNotRegex((self.on / "data" / "cities.csv").read_text(encoding="utf-8"), FORBIDDEN)

    def test_csv_and_markdown_linked_from_sources_and_llms(self):
        self.assertIn("/data/cities.csv", (self.on / "sources" / "index.html").read_text(encoding="utf-8"))
        ll = (self.on / "llms.txt").read_text(encoding="utf-8")
        self.assertIn(f"{HOST}/data/cities.csv", ll)
        self.assertIn("index.md", ll)
        self.assertRegex(ll, r"[\u4e00-\u9fff]")

    def test_no_faq_on_about(self):
        self.assertNotIn("FAQPage", (self.on / "about" / "index.html").read_text(encoding="utf-8"))

    def test_map_noscript_block(self):
        text = (self.on / "index.html").read_text(encoding="utf-8")
        block = re.search(r"<noscript>(.*?)</noscript>", text, re.S).group(1)
        for href in ("/c/", "/rank/", "/sources/", "/about/"):
            self.assertIn(f'href="{href}"', block)
        self.assertIn('<h1 class="sr-only">ChinaCiv 中国文明地图</h1>', text)

    def test_city_title_rule(self):
        t = re.search(r"<title>(.*?)</title>", (self.on / "c" / "110000" / "index.html").read_text(encoding="utf-8")).group(1)
        self.assertEqual(t, "北京 GDP、人口、收入（2025）· ChinaCiv")
        no_year = [p for p in (self.on / "c").glob("[0-9]*/index.html") if "地区生产总值" not in p.read_text(encoding="utf-8")]
        self.assertTrue(no_year)
        t = re.search(r"<title>(.*?)</title>", no_year[0].read_text(encoding="utf-8")).group(1)
        self.assertNotIn("（", t)
        self.assertNotIn("GDP", t)  # no economy figure: no GDP in the title
        self.assertTrue(t.endswith("· ChinaCiv"))

    def test_no_forbidden_strings_in_generated_files(self):
        for root in (self.on, self.default):
            for p in root.rglob("*"):
                if p.is_file() and p.suffix in (".html", ".txt", ".xml", ".webmanifest"):
                    self.assertIsNone(FORBIDDEN.search(p.read_text(encoding="utf-8")), p)
        self.assertIsNone(FORBIDDEN.search((self.on / "vercel.json").read_text()))

    # ---- /sources/
    # ---- municipalities, titles, credit, counts, no model names
    def _rec(self, code):
        return json.loads((self.on / "data" / "c" / f"{code}.json").read_text(encoding="utf-8"))

    def _csv_rows(self):
        import csv
        return {r["code"]: r for r in csv.DictReader(l for l in (self.on / "data" / "cities.csv").read_text(encoding="utf-8").splitlines() if not l.startswith("#"))}

    def test_municipalities_carry_what_their_page_shows(self):
        rows = self._csv_rows()
        cities = {c["code"]: c for c in json.loads((self.on / "data" / "cities.json").read_text(encoding="utf-8"))}
        for code in ("110000", "120000", "310000", "500000"):
            row, md = rows[code], (self.on / "c" / code / "index.md").read_text(encoding="utf-8")
            e = self._rec(code)["city_economy"]  # the city's own 2025 bulletin leads (web_city_latest_muni_2025.csv)
            page = visible((self.on / "c" / code / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(row["economy_year"], str(e["year"]))
            self.assertAlmostEqual(float(row["gdp_yi"]), e["gdp_yi"], places=2)
            self.assertIn(f"{float(row['gdp_yi']):,}", page.replace(" ", ""))  # the headline on the page
            self.assertEqual(row["economy_source_url"], e["source_url"])
            self.assertTrue(row["economy_source_url"].startswith("https://"), code)
            self.assertIn(f"<{row['economy_source_url']}>", md)
            self.assertTrue(row["population_census"], code)
            self.assertNotIn("无数据", md.split("## 经济")[1].split("Method")[0])

    def test_blank_stays_blank_and_markdown_matches_csv(self):
        rows = self._csv_rows()
        for code, r in rows.items():
            d = self._rec(code)
            md = (self.on / "c" / code / "index.md").read_text(encoding="utf-8")
            if not r["economy_year"]:
                self.assertIn("- 无数据（官方来源未找到或未录入）", md, code)
                self.assertEqual(r["gdp_yi"], "", code)
            else:
                self.assertIn(f"Year: {r['economy_year']}.", md, code)
            if not r["population_census"]:
                self.assertRegex(md, r"## 人口 / Population\n\n- (无数据|人口（估计）：约 [\d,]+ 万人（估计)", code)  # an estimate is labelled, never a census count
            else:
                self.assertEqual(d.get("population_source"), "census2020", code)
        for code in ("632800",):  # 海西 gained its 2023 record with web_city_base_k13_2023.csv (Wayback copy of the official page, ruling 35)
            self.assertEqual(rows[code]["economy_year"], "2023")

    def test_default_export_has_no_municipal_economy_or_ai_files(self):
        self.assertFalse((self.default / "data" / "cities.csv").exists())

    def test_sitemap_lastmod_only_where_there_is_an_evidence_date(self):
        sm = (self.on / "sitemap.xml").read_text(encoding="utf-8")
        self.assertRegex(sm, r"<loc>[^<]+/c/370800/</loc><lastmod>\d{4}-\d\d-\d\d</lastmod>")
        self.assertRegex(sm, r"<loc>[^<]+/c/310000/</loc><lastmod>\d{4}-\d\d-\d\d</lastmod>")  # a municipality has one since its bulletin was wired (city_checked.csv)
        self.assertRegex(sm, r"<loc>[^<]+/updates/</loc></url>")  # no date, no lastmod: never the build day

    def test_no_economy_no_gdp_or_year_in_title_or_description(self):
        n = 0
        for code, r in self._csv_rows().items():
            if r["economy_year"]:
                continue
            text = (self.on / "c" / code / "index.html").read_text(encoding="utf-8")
            title = re.search(r"<title>(.*?)</title>", text, re.S).group(1)
            desc = meta(text, "description")
            self.assertNotRegex(title, r"GDP|\d{4}", code)
            self.assertNotIn("地区生产总值", desc, code)
            n += 1
        self.assertGreater(n, 0)

    def test_credit_line_on_every_page_and_link(self):
        link = '<a href="https://roseocean.ai/rose?utm_source=chinaciv&amp;utm_medium=footer">Rosé</a> 制作并持续更新 · Rosé 是瑰洋 RoseOcean 的 AI · 数字来自官方统计，逐项附原文链接 · 示意图，非测绘地图'
        for p in html_pages(self.on) + [self.on / "404.html"]:
            if path_of(self.on, p).startswith("/en/"):  # English pages carry their own English credit line
                self.assertNotIn("由 " + link, p.read_text(encoding="utf-8"), p)
                continue
            self.assertIn("由 " + link, p.read_text(encoding="utf-8"), p)
        self.assertNotIn("rel=", re.search(r'<a href="https://roseocean.ai/rose[^>]*>', (self.on / "index.html").read_text(encoding="utf-8")).group(0))
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(build(Path(t) / "o", canonical=HOST, index=True, brand=True, credit_link="https://roseocean.ai/"), 0)
            for rel in ("index.html", "c/110000/index.html", "404.html"):
                self.assertIn('<a href="https://roseocean.ai/">Rosé</a> 制作并持续更新', (Path(t) / "o" / rel).read_text(encoding="utf-8"), rel)

    def test_creator_and_publisher_in_jsonld(self):
        org = {"@type": "Organization", "name": "RoseOcean", "url": "https://roseocean.ai/"}
        for rel in ("index.html", "c/110000/index.html", "c/index.html", "rank/index.html", "rank/gdp/index.html", "updates/index.html",
                    "about/index.html", "compare/foshan-dongguan-2025/index.html"):
            f = self.on / rel
            lds = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', f.read_text(encoding="utf-8"), re.S)]
            self.assertTrue(lds, rel)
            for l in lds:
                if l["@type"] in ("FAQPage", "BreadcrumbList"):
                    continue
                self.assertEqual(l.get("creator"), org, rel)
                self.assertEqual(l.get("publisher"), org, rel)

    def test_compare_dataset_numbers_come_from_the_city_files(self):
        text = (self.on / "compare/foshan-dongguan-2025/index.html").read_text(encoding="utf-8")
        ld = next(json.loads(b) for b in re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', text, re.S))
        self.assertEqual(ld["@type"], "Dataset")
        files = [(self.on / "data/c" / f"{c}.json").read_text(encoding="utf-8") for c in ("440600", "441900")]
        vals = set()
        for t in files:
            e = json.loads(t)["city_economy"]
            vals |= {f"{v:,.2f}".rstrip("0").rstrip(".") for v in e.values() if isinstance(v, float)} | {f"{int(v):,}" for v in e.values() if isinstance(v, (int, float)) and v == int(v)}
        nums = re.findall(r"\d[\d,]*\.?\d*", ld["description"].replace("2025", ""))
        self.assertTrue(nums)
        for n in nums:
            n = n.rstrip(",.")
            self.assertIn(n, vals, n)

    def test_about_host_rewrite_only_in_meta_and_jsonld(self):
        text = (self.on / "about/index.html").read_text(encoding="utf-8")
        self.assertIn(f'og:image" content="{HOST}/img/share.jpg"', text)
        self.assertIn("https://chinaciv.ai/", visible(text) + text.split("<body", 1)[1])
        self.assertNotIn('content="https://chinaciv.ai', text)

    def test_jsonld_description_carries_the_disclaimer(self):
        for rel in ("index.html", "c/110000/index.html"):
            text = (self.on / rel).read_text(encoding="utf-8")
            lds = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', text, re.S)]
            self.assertTrue(any("示意图，非测绘地图，未经审图" in l.get("description", "") for l in lds), rel)

    def test_one_count_named_for_what_it_measures(self):
        n_pages = len(list((self.on / "c").glob("[0-9]*/index.html")))
        home = re.search(r"<title>(.*?)</title>", (self.on / "index.html").read_text(encoding="utf-8")).group(1)
        m = re.search(r"(\d+) 个城市页，(\d+) 个城市有经济数据", home)
        self.assertTrue(m, home)
        self.assertEqual(int(m.group(1)), n_pages)
        for rel, pat in (("c/index.html", r"{a} 个城市页，其中 {b} 个城市有经济数据"), ("llms.txt", r"{a} city pages in all \({b} of those cities have economy figures\)")):
            t = (self.on / rel).read_text(encoding="utf-8")
            self.assertRegex(t, pat.format(a=m.group(1), b=m.group(2)), rel)
        self.assertNotIn(f"{n_pages} 个城市的官方统计", (self.on / "c" / "index.html").read_text(encoding="utf-8"))

    def test_no_model_or_working_path_names_anywhere(self):
        pat = re.compile(r"qwen|kimi|claude|opus|sonnet|haiku|codex|/Users|incoming/|scratchpad", re.I)
        for p in sorted(self.on.rglob("*")):
            if not p.is_file() or p.suffix in (".jpg", ".png", ".webp", ".woff2", ".ttf", ".otf", ".ico"):
                continue
            t = p.read_text(encoding="utf-8", errors="ignore")
            if p.name == "robots.txt":  # the crawler names are the only allowed hits (ClaudeBot, Claude-User, Claude-SearchBot)
                t = re.sub(r"(?m)^User-agent: .*$", "", t)
            self.assertIsNone(pat.search(t), f"{p.relative_to(self.on)}: {pat.search(t) and pat.search(t).group(0)}")
        src = (self.on / "data" / "sources.json").read_text(encoding="utf-8")
        self.assertIn("src_bj_districts_v11.csv", src)

    def test_sources_page(self):
        src = json.loads((CIV / "web" / "data" / "sources.json").read_text(encoding="utf-8"))
        self.assertEqual((CIV / "web" / "sources" / "index.html").read_text(encoding="utf-8"), build_page(src),
                         "run: uv run python tools/build_sources_page.py")
        text = (self.on / "sources" / "index.html").read_text(encoding="utf-8")
        for needle in ("无数据", "不估算", "年份各不相同", "示意图", "没有经过官方的地图审核"):
            self.assertIn(needle, text.replace("，", "，"))
        self.assertEqual(text.count("<li><h3>"), len(src))
        self.assertNotIn("data/manual", text)
        for s in src:
            for f in s.get("files", []):
                self.assertNotIn(f["sha256"], text)
                self.assertNotIn(f["file"], text)
        d = (self.default / "sources" / "index.html").read_text(encoding="utf-8")
        self.assertIn('content="noindex, nofollow"', d)

    def test_x_cards_icons_wordmark_and_manifest_icons(self):
        for rel in ("rank/index.html", "rank/gdp/index.html", "sources/index.html", "updates/index.html"):
            text = (self.on / rel).read_text(encoding="utf-8")
            self.assertIn('<meta name="twitter:card" content="summary_large_image">', text, rel)
            self.assertNotIn('content="summary"', text, rel)
            self.assertIn('<meta property="og:image:width" content="1200">', text, rel)
            self.assertIn('<meta property="og:image:height" content="630">', text, rel)
        for p in html_pages(self.on):
            text = p.read_text(encoding="utf-8")
            self.assertIn('rel="icon" href="/favicon.ico"', text, p)
            self.assertIn('rel="apple-touch-icon" href="/apple-touch-icon.png"', text, p)
        for name in ("favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png"):
            self.assertTrue((self.on / name).is_file(), name)
        m = json.loads((self.on / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(m["display"], "browser")
        self.assertEqual([i["src"] for i in m["icons"]], ["/icon-192.png", "/icon-512.png"])
        index = (self.on / "index.html").read_text(encoding="utf-8")
        self.assertIn('<span class="brand-text">ChinaCiv</span>', index)
        self.assertIn('<div class="tb-title" aria-hidden="true">ChinaCiv</div>', index)
        default = (self.default / "index.html").read_text(encoding="utf-8")
        self.assertIn('<span class="brand-text">中国</span>', default)  # the default export keeps the old brand line
        self.assertNotIn("tb-title", default)


if __name__ == "__main__":
    unittest.main()


class CheckedDateTest(unittest.TestCase):
    """dateModified, sitemap lastmod and the visible 最近核对 date are one and the same date; FAQ questions are the page's own."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.on = Path(cls.tmp.name) / "on"
        assert build(cls.on, canonical=HOST, index=True, brand=True) == 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ld(self, page):
        return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]

    def test_date_modified_and_lastmod_equal_the_visible_date(self):
        sitemap = (self.on / "sitemap.xml").read_text(encoding="utf-8")
        n = 0
        for f in sorted((self.on / "c").glob("[0-9]*/index.html")):
            page = f.read_text(encoding="utf-8")
            m = re.search(r'<p class="cp-checked">最近核对 (\d{4}-\d\d-\d\d)</p>', page)
            ds = [b for b in self.ld(page) if b.get("@type") == "Dataset"]
            if not m:
                self.assertTrue(all("dateModified" not in b or b["dateModified"] for b in ds))
                continue
            n += 1
            self.assertEqual([b["dateModified"] for b in ds], [m.group(1)] * len(ds), f.parent.name)
            url = f"{HOST}/c/{f.parent.name}/"
            self.assertRegex(sitemap, rf"<loc>{re.escape(url)}</loc>\s*<lastmod>{m.group(1)}</lastmod>")
        self.assertGreater(n, 300)

    def test_faq_questions_are_the_pages_own_and_crumbs_run_country_province_city(self):
        for code in ("370800", "440600", "310000"):
            page = (self.on / "c" / code / "index.html").read_text(encoding="utf-8")
            blocks = {b["@type"]: b for b in self.ld(page) if b.get("@type") in ("FAQPage", "BreadcrumbList")}
            dts = [html.unescape(t) for t in re.findall(r"<dt>(.*?)</dt>", page)]
            self.assertEqual([q["name"] for q in blocks["FAQPage"]["mainEntity"]], dts, code)
            names = [i["name"] for i in blocks["BreadcrumbList"]["itemListElement"]]
            self.assertEqual(names[0], "全国")
            self.assertEqual(len(names), 2 if code == "310000" else 3, code)


class EnglishHooksTest(unittest.TestCase):
    """The /en/ pages in the indexable export: live JSON-LD, hreflang both ways, sitemap lastmod, one English link, no Chinese credit."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.on, cls.default = Path(cls.tmp.name) / "on", Path(cls.tmp.name) / "default"
        assert build(cls.on, canonical=HOST, index=True, brand=True) == 0
        assert build(cls.default) == 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_ld_live_on_index_and_gone_otherwise(self):
        en = (self.on / "en" / "c" / "440600" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<script type="application/ld+json">', en)
        self.assertNotIn("x-en-ld+json", en)
        for p in (self.default / "en").rglob("*.html"):
            t = p.read_text(encoding="utf-8")
            self.assertNotIn('type="application/ld+json"', t, p)  # inert (x-en-ld+json) at most

    def test_hreflang_both_ways(self):
        zh = (self.on / "c" / "440600" / "index.html").read_text(encoding="utf-8")
        en = (self.on / "en" / "c" / "440600" / "index.html").read_text(encoding="utf-8")
        for t in (zh, en):
            self.assertIn(f'hreflang="en" href="{HOST}/en/c/440600/"', t)
            self.assertIn(f'hreflang="zh-CN" href="{HOST}/c/440600/"', t)
        self.assertEqual(zh.count('hreflang="en" href='), 1)

    def test_one_english_link_on_chinese_pages(self):
        for rel, target in (("c/440600/index.html", "/en/c/440600/"), ("c/index.html", "/en/c/"), ("rank/gdp/index.html", "/en/rank/gdp/")):
            t = (self.on / rel).read_text(encoding="utf-8")
            self.assertEqual(len(re.findall(r'<p class="cp-en">', t)), 1, rel)
            self.assertIn(f'<p class="cp-en"><a href="{target}" hreflang="en" lang="en">English</a></p>', t, rel)
        self.assertNotIn('class="cp-en"', (self.default / "c" / "440600" / "index.html").read_text(encoding="utf-8"))

    def test_sitemap_lastmod_for_english_matches_chinese(self):
        sm = (self.on / "sitemap.xml").read_text(encoding="utf-8")
        n = 0
        for f in sorted((self.on / "en" / "c").glob("[0-9]*/index.html")):
            code = f.parent.name
            m = re.search(r'<p class="cp-checked">Last checked (\d{4}-\d\d-\d\d)</p>', f.read_text(encoding="utf-8"))
            self.assertIn(f"<loc>{HOST}/en/c/{code}/</loc>", sm, code)
            if m:
                n += 1
                self.assertIn(f"<loc>{HOST}/en/c/{code}/</loc><lastmod>{m.group(1)}</lastmod>", sm, code)
                self.assertIn(f"<loc>{HOST}/c/{code}/</loc><lastmod>{m.group(1)}</lastmod>", sm, code)
        self.assertGreater(n, 0)

    def test_llms_txt_lists_english_section(self):
        t = (self.on / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("## English", t)
        self.assertIn(f"{HOST}/en/c/", t)

    def test_no_chinese_credit_on_english_pages(self):
        t = (self.on / "en" / "c" / "440600" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("制作并持续更新", t)
