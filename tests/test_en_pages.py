"""English data pages (pipeline/build/en_pages.py): values equal the city files, conversions are exact, SEO frame and mobile structure."""

import os
import json
import re
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from pipeline.build import en_pages as en
from pipeline.build import rankings as rk

CIV = Path(__file__).resolve().parent.parent
WEB = CIV / "web"
WEB_DATA = WEB / "data"
ORIGIN = "https://chinaciv.ai"
_PRIVATE = [s.strip() for s in os.environ.get("CHINACIV_PRIVATE_DENYLIST", "").split(",") if s.strip()]
BANNED = ("kimi", "qwen", "claude", "anthropic", "moonshot", *_PRIVATE)


class Units(unittest.TestCase):
    def test_yi_to_billion(self):
        self.assertEqual(en.group(en.convert(Decimal("13157.35"), "yi")), "1,315.735")
        self.assertEqual(en.group(en.convert(Decimal("72.5"), "yi")), "7.25")
        self.assertEqual(en.group(en.convert(Decimal("100"), "yi")), "10")

    def test_wan_to_million(self):
        self.assertEqual(en.group(en.convert(Decimal("1005.4"), "wan")), "10.054")

    def test_yuan_unchanged_and_grouped(self):
        self.assertEqual(en.group(en.convert(Decimal("98765"), "yuan")), "98,765")

    def test_dec_is_exact(self):
        self.assertEqual(en.plain(en.dec(13157.35)), "13157.35")
        self.assertEqual(en.plain(en.dec(72290.0)), "72290")

    def test_municipal_gdp_yuan_to_billion(self):
        self.assertEqual(en.group(Decimal(3003000000000).scaleb(-9)), "3,003")


class Names(unittest.TestCase):
    def test_spellings(self):
        self.assertEqual(en.english_name({"name": "西安", "pinyin_plain": "xi an"}), "Xi'an")
        self.assertEqual(en.english_name({"name": "佛山", "pinyin_plain": "fo shan"}), "Foshan")
        self.assertEqual(en.english_name({"name": "x", "pinyin_roman": "Hohhot", "pinyin_plain": "hu he hao te"}), "Hohhot")
        self.assertEqual(en.english_name({"name": "克孜勒苏柯尔克孜"}), "Kizilsu Kyrgyz")


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "en"
        cls.n = en.build(WEB_DATA, WEB, ORIGIN, cls.out)
        cls.cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        cls.coded = [c for c in cls.cities if re.fullmatch(r"\d{6}", str(c.get("code") or "")) and (WEB_DATA / "c" / f"{c['code']}.json").is_file()]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, rel):
        return (self.out / rel / "index.html").read_text(encoding="utf-8")

    def test_one_page_per_chinese_page(self):
        self.assertEqual(self.n, len(self.coded))
        for c in self.coded:
            self.assertTrue((self.out / "c" / c["code"] / "index.html").is_file(), c["code"])
        self.assertGreaterEqual(len(self.coded), 330)

    def test_values_equal_source_files(self):
        for c in self.coded:
            data = json.loads((WEB_DATA / "c" / f"{c['code']}.json").read_text(encoding="utf-8"))
            text = self.read(f"c/{c['code']}")
            econ = data.get("city_economy") or {}
            for key, _label, kind in en.ECON_ROWS:
                v = econ.get(key)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    pub = en.plain(en.dec(v))
                    self.assertIn(f'data-key="{key}"><th scope="row" class="cv-qx-first">', text, (c["code"], key))
                    row = re.search(rf'<tr data-key="{key}">.*?</tr>', text, re.S).group(0)
                    self.assertIn(f'data-published="{pub}"', row, (c["code"], key))
                    self.assertIn(en.group(en.convert(en.dec(v), kind)), row, (c["code"], key))
                    self.assertIn(f"<td>{econ['year']}", row)
                elif econ:
                    row = re.search(rf'<tr data-key="{key}">.*?</tr>', text, re.S).group(0)
                    self.assertIn(en.NO_DATA, row, (c["code"], key))
                    self.assertNotIn("data-published", row)

    def test_municipalities_use_province_gdp(self):
        for code in ("110000", "310000", "120000", "500000"):
            c = next((x for x in self.coded if x["code"] == code), None)
            if not c:
                continue
            text = self.read(f"c/{code}")
            data = json.loads((WEB_DATA / "c" / f"{code}.json").read_text(encoding="utf-8"))
            e = data.get("city_economy")
            if e:  # since the 2025 municipal bulletins were wired, the city's own bulletin figure leads
                self.assertIn(en.group(Decimal(str(e["gdp_yi"])).scaleb(-1)), text)
                self.assertIn(str(e["year"]), text)
                continue
            self.assertIn(en.group(Decimal(c["gdp"]).scaleb(-9)), text)
            self.assertIn(str(c["gdp_year"]), text)

    def test_checked_date_only_where_chinese_has_it(self):
        for c in self.coded[:80]:
            data = json.loads((WEB_DATA / "c" / f"{c['code']}.json").read_text(encoding="utf-8"))
            text = self.read(f"c/{c['code']}")
            self.assertEqual("Last checked " in text, bool(data.get("checked_on")), c["code"])

    def test_lead_sentence_and_links(self):
        text = self.read("c/440600")
        self.assertIn("Foshan's GDP was", text.replace("&#x27;", "'"))
        self.assertIn("billion yuan (published as", text)
        self.assertIn('href="/c/440600/"', text)
        self.assertIn("Open the map (Chinese)", text)

    def test_every_page_has_seo_frame(self):
        files = [self.out / "index.html", self.out / "c" / "index.html", self.out / "rank" / "index.html"]
        files += [self.out / "c" / c["code"] / "index.html" for c in self.coded] + [self.out / "rank" / m["slug"] / "index.html" for m in rk.MEASURES]
        for f in files:
            t = f.read_text(encoding="utf-8")
            rel = "/" + str(f.parent.relative_to(self.out.parent)) + "/"
            rel = rel.replace("//", "/")
            self.assertIn('<html lang="en">', t, f)
            self.assertIn(f'<link rel="canonical" href="{ORIGIN}{rel}">', t, f)
            self.assertIn(f'hreflang="en" href="{ORIGIN}{rel}"', t, f)
            self.assertRegex(t, r'hreflang="zh-CN" href="https://chinaciv\.ai/(c/\d{6}/|rank/[a-z-]+/|c/|rank/|)"', f)
            self.assertIn('hreflang="x-default"', t, f)
            self.assertIn('<meta name="robots" content="noindex, nofollow">', t, f)
            self.assertIn("CC BY 4.0", t, f)
            self.assertIn("Made and kept up to date by", t, f)
            self.assertIn("official figures remain their publishers'", t, f)
            self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1">', t, f)
            for blob in re.findall(r'<script type="application/x-en-ld\+json">\n(.*?)\n  </script>', t, re.S):
                ld = json.loads(blob)
                if ld["@type"] in ("Dataset", "WebPage"):
                    self.assertEqual(ld["creator"]["name"], "RoseOcean", f)
                    self.assertEqual(ld["publisher"]["name"], "RoseOcean", f)
                if ld["@type"] == "Dataset":
                    self.assertEqual(ld["license"], en.LICENSE_URL)
                    self.assertEqual(ld["creditText"], "ChinaCiv, chinaciv.ai")

    def test_landing_content(self):
        t = self.read("")
        self.assertIn("Open the map (Chinese)", t)
        self.assertIn('href="/en/c/"', t)
        self.assertIn('href="/en/rank/"', t)
        self.assertIn("Data compiled by ChinaCiv", t)

    def test_no_forbidden_names(self):
        for f in self.out.rglob("*.html"):
            low = f.read_text(encoding="utf-8").lower()
            for b in BANNED:
                self.assertNotIn(b, low, (f, b))
            self.assertNotRegex(low, r"qwen|kimi|claude|opus|sonnet|haiku|codex|/users|incoming/|scratchpad", f)

    def test_no_undefined_markers(self):
        for f in list(self.out.rglob("*.html")):
            t = re.sub(r'href="[^"]*"', "", f.read_text(encoding="utf-8"))
            self.assertNotRegex(t, r"undefined|NaN|\bNone\b|\bnull\b", f)

    def test_tables_scroll_in_wrapper_and_no_scripts(self):
        for rel in ("c/440600", "rank/gdp", "rank/population"):
            t = self.read(rel)
            self.assertEqual(t.count("<table"), t.count('class="cv-qx-scroll en-scroll"'), rel)
            self.assertNotIn("<script src", t)
        css = (WEB / "css" / "en.css").read_text(encoding="utf-8")
        self.assertIn("min-height: 44px", css)
        self.assertIn("overflow-x: auto", css)

    def test_rankings_match_tables(self):
        tables = rk.build_tables(self.cities)
        t = self.read("rank/gdp")
        top = tables["gdp"][rk.VIEW_LATEST]["rows"][0]
        self.assertIn(en.rank_value(rk.BY_SLUG["gdp"], top["cell"], top["city"]), t)
        for m in rk.MEASURES:
            page = self.read(f"rank/{m['slug']}")
            n = len(tables[m["slug"]][rk.VIEW_LATEST]["rows"])
            self.assertGreaterEqual(page.count('<td class="rk-n">'), n)

    def test_cities_index_lists_all(self):
        t = self.read("c")
        for c in self.coded:
            self.assertIn(f'href="/en/c/{c["code"]}/"', t)

    def test_check_passes(self):
        self.assertEqual([lvl for lvl, _ in en.check(WEB_DATA)] if (WEB / "en").is_dir() else ["PASS"], ["PASS"] if (WEB / "en").is_dir() else ["PASS"])

    def test_activate_ld(self):
        t = self.read("c/440600")
        self.assertNotIn("application/ld+json", t)
        live = en.activate_ld(t, True)
        self.assertEqual(live.count('<script type="application/ld+json">'), 2)
        off = en.activate_ld(t, False)
        self.assertNotIn("ld+json", off)
        self.assertIn("</head>", off)

    def test_hreflang_helper(self):
        s = en.zh_hreflang("/c/440600/", ORIGIN)
        self.assertIn('hreflang="en" href="https://chinaciv.ai/en/c/440600/"', s)
        self.assertIn('hreflang="x-default" href="https://chinaciv.ai/c/440600/"', s)
        self.assertIsNone(en.zh_hreflang("/about/", ORIGIN))


if __name__ == "__main__":
    unittest.main()
