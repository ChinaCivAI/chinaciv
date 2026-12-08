"""The open-data layer of the indexable export (tools/open_data.py): /data/, cities.csv, cities-open.json, llms-full.txt.

Every value must equal the city file it comes from (web/data/c/<code>.json), a blank stays blank, the licence line is in
every file and in the Dataset JSON-LD, the dates agree with data/manual/city_checked.csv, and no model, vendor or personal
name reaches any of the new outputs."""
import os
import csv
import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline.build import city_checked
from tools import open_data
from tools.export_public import build

CIV = Path(__file__).resolve().parent.parent
HOST = "https://chinaciv.example"
_PRIVATE = [s.strip() for s in os.environ.get("CHINACIV_PRIVATE_DENYLIST", "").split(",") if s.strip()]
NAMES = re.compile("|".join(["kimi", "qwen", "claude", "anthropic", "moonshot", "千问", "通义"] + [re.escape(s) for s in _PRIVATE]), re.I)
ECON_KEYS = ["gdp_yi", "primary_yi", "secondary_yi", "tertiary_yi", "gdp_per_capita_yuan", "population_wan", "budget_revenue_yi",
             "retail_yi", "income_urban_yuan", "income_rural_yuan", "income_all_yuan"]


def read_csv(path: Path):
    with open(path, encoding="utf-8") as f:
        lines = list(f)
    comments = [l for l in lines if l.startswith("#")]  # must stay empty: the licence note lives in cities-README.txt
    return comments, list(csv.DictReader(lines))


class OpenDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.default, cls.on = base / "default", base / "on"
        assert build(cls.default) == 0
        assert build(cls.on, canonical=HOST, index=True, brand=True) == 0
        cls.files = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted((CIV / "web" / "data" / "c").glob("[0-9]*.json"))}
        cls.cities = {c["code"]: c for c in json.loads((CIV / "web" / "data" / "cities.json").read_text(encoding="utf-8"))}
        cls.comments, cls.rows = read_csv(cls.on / "data" / "cities.csv")
        cls.doc = json.loads((cls.on / "data" / open_data.JSON_NAME).read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def expected_economy(self, code):
        """What the city's page shows: its file's city_economy; a 直辖市's is the national-table GDP (cities.json gdp, year)."""
        e = self.files[code].get("city_economy")
        if e:
            return e
        c = self.cities[code]
        if c.get("figures_from") == "province" and isinstance(c.get("gdp"), (int, float)) and not c.get("gdp_estimated"):
            return {"year": c["gdp_year"], "gdp_yi": round(c["gdp"] / 1e8, 2)}
        return {}

    # ---- values equal the city files
    def test_every_city_is_in_both_downloads(self):
        pages = sorted(p.parent.name for p in (self.on / "c").glob("[0-9]*/index.html"))
        self.assertGreater(len(pages), 300)
        self.assertEqual(sorted(r["code"] for r in self.rows), pages)
        self.assertEqual(sorted(c["code"] for c in self.doc["cities"]), pages)
        self.assertEqual(self.doc["meta"]["city_count"], len(pages))

    def test_csv_values_equal_the_city_files(self):
        for r in self.rows:
            d, e = self.files[r["code"]], self.expected_economy(r["code"])
            self.assertEqual(r["name"], d["name"])
            self.assertEqual(r["page_url"], f"{HOST}/c/{r['code']}/")
            census = d.get("population_source") == "census2020"
            self.assertEqual(r["population_census"], str(d["population"]) if census else "", r["code"])
            self.assertEqual(r["economy_year"], str(e["year"]) if e.get("year") and e else "", r["code"])
            for k in ECON_KEYS:
                if e.get(k) is None:
                    self.assertEqual(r[k], "", f"{r['code']} {k}: a blank must stay blank")
                else:
                    self.assertAlmostEqual(float(r[k]), float(e[k]), places=6, msg=f"{r['code']} {k}")
            if e.get("source_url") or d.get("city_economy"):
                self.assertEqual(r["economy_source_url"], (d.get("city_economy") or {}).get("source_url", r["economy_source_url"]), r["code"])
            self.assertEqual(r["checked_on"], d.get("checked_on") or "", r["code"])

    def test_json_values_equal_the_city_files(self):
        n_fig = 0
        for c in self.doc["cities"]:
            d, e = self.files[c["code"]], self.expected_economy(c["code"])
            census = d.get("population_source") == "census2020"
            if census:
                self.assertEqual((c["population"]["value"], c["population"]["year"]), (d["population"], d.get("population_year") or 2020), c["code"])
            else:
                self.assertIsNone(c["population"], c["code"])
            have = {k for k in ECON_KEYS if e.get(k) is not None}
            self.assertEqual(set((c["economy"] or {}).get("figures", {})), have, f"{c['code']}: a figure that is not in the file, or a missing one")
            for k, f in ((c["economy"] or {}).get("figures") or {}).items():
                n_fig += 1
                self.assertAlmostEqual(f["value"], float(e[k]), places=6, msg=f"{c['code']} {k}")
                self.assertEqual(f["year"], e["year"])
                self.assertEqual(f["source_url"], (d.get("city_economy") or {}).get("source_url") or f["source_url"])
                if d.get("city_economy"):
                    self.assertTrue(str(f["source_url"]).startswith("http"), f"{c['code']} {k}: no source link")
                    self.assertEqual(f["preliminary"], k in set(d["city_economy"].get("preliminary") or []))
            cp = d.get("census_people")
            self.assertEqual(bool(c["census_people"]), bool(cp), c["code"])
            for k, f in ((c["census_people"] or {}).get("figures") or {}).items():
                self.assertEqual(f["value"], cp[k], f"{c['code']} {k}")
                self.assertEqual(f["year"], cp["year"])
            self.assertEqual(c["checked_on"], d.get("checked_on"), c["code"])
        self.assertGreater(n_fig, 2000)

    def test_dates_come_from_city_checked_and_agree_everywhere(self):
        eff = city_checked.effective()
        sitemap = (self.on / "sitemap.xml").read_text(encoding="utf-8")
        for c in self.doc["cities"]:
            code = c["code"]
            self.assertEqual(c["checked_on"], eff.get(code), code)
            page = (self.on / "c" / code / "index.html").read_text(encoding="utf-8")
            shown = re.search(r'<p class="cp-checked">最近核对 (\d{4}-\d\d-\d\d)</p>', page)
            self.assertEqual(shown.group(1) if shown else None, eff.get(code), code)
            ds = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', page, re.S) if '"Dataset"' in b]
            self.assertEqual([b.get("dateModified") for b in ds], [eff.get(code)], code)
            url = f"{HOST}/c/{code}/"
            self.assertRegex(sitemap, rf"<loc>{re.escape(url)}</loc>" + (rf"<lastmod>{eff[code]}</lastmod>" if code in eff else r"</url>"))
            md = (self.on / "c" / code / "index.md").read_text(encoding="utf-8")
            self.assertEqual("最近核对" in md, code in eff, code)
        newest = max(eff.values())
        self.assertEqual(self.doc["meta"]["newest_checked_on"], newest)
        self.assertRegex(sitemap, rf"<loc>{HOST}/data/</loc><lastmod>{newest}</lastmod>")
        page = (self.on / "data" / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<p class="cp-checked">最近核对 {newest}</p>', page)
        self.assertIn(f'"dateModified": "{newest}"', page)

    # ---- licence
    def test_licence_line_in_every_file(self):
        o = self.on
        self.assertIn(open_data.LICENCE_EN, (o / "llms.txt").read_text(encoding="utf-8"))
        self.assertIn(open_data.LICENCE_ZH, (o / "llms.txt").read_text(encoding="utf-8"))
        self.assertIn(open_data.LICENCE_ZH, (o / "sources" / "index.html").read_text(encoding="utf-8").replace("&quot;", '"').replace("&#x27;", "'"))
        self.assertIn(open_data.LICENCE_EN, (o / "llms-full.txt").read_text(encoding="utf-8"))
        self.assertIn(open_data.LICENCE_ZH, (o / "llms-full.txt").read_text(encoding="utf-8"))
        self.assertIn(open_data.LICENCE_ZH, (o / "data" / "index.html").read_text(encoding="utf-8").replace(
            f'<a href="{open_data.LICENSE_URL}" rel="license noopener">{open_data.LICENSE_URL}</a>', open_data.LICENSE_URL))
        self.assertEqual(self.comments, [])
        self.assertTrue((o / "data" / "cities.csv").read_text(encoding="utf-8").startswith("code,name,"))
        text = (o / "data" / "cities-README.txt").read_text(encoding="utf-8")
        self.assertIn(open_data.LICENCE_ZH, text)
        self.assertIn(open_data.LICENCE_EN, text)
        self.assertIn(f"canonical: {HOST}/data/cities.csv", text)
        self.assertEqual((self.doc["meta"]["license"], self.doc["meta"]["license_url"], self.doc["meta"]["attribution"]),
                         ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/", "ChinaCiv, chinaciv.ai"))
        self.assertEqual(self.doc["meta"]["canonical"], f"{HOST}/data/{open_data.JSON_NAME}")
        for p in sorted((o / "c").glob("[0-9]*/index.md")):
            self.assertIn(open_data.LICENCE_EN, p.read_text(encoding="utf-8"), p.parent.name)

    def test_attribution_is_fixed_and_not_the_test_host(self):
        self.assertEqual(open_data.ATTRIBUTION, "ChinaCiv, chinaciv.ai")
        self.assertIn('署名“ChinaCiv, chinaciv.ai”', open_data.LICENCE_ZH)

    def test_license_in_dataset_jsonld_only(self):
        n = 0
        for p in sorted(self.on.rglob("*.html")):
            for b in re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', p.read_text(encoding="utf-8"), re.S):
                ld = json.loads(b)
                if ld["@type"] == "Dataset":
                    n += 1
                    self.assertEqual((ld["license"], ld["creditText"]), (open_data.LICENSE_URL, open_data.ATTRIBUTION), p)
                else:
                    self.assertNotIn("license", ld, p)
        self.assertGreater(n, 340)

    def test_data_page_dataset_jsonld(self):
        page = (self.on / "data" / "index.html").read_text(encoding="utf-8")
        ld = next(json.loads(b) for b in re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', page, re.S) if '"Dataset"' in b)
        self.assertEqual(ld["creator"]["name"], "RoseOcean")
        self.assertEqual(ld["url"], f"{HOST}/data/")
        self.assertEqual(ld["temporalCoverage"], "2020/2025")
        self.assertEqual({d["encodingFormat"]: d["contentUrl"] for d in ld["distribution"]},
                         {"text/csv": f"{HOST}/data/cities.csv", "application/json": f"{HOST}/data/{open_data.JSON_NAME}"})
        for d in ld["distribution"]:
            self.assertTrue((self.on / d["contentUrl"][len(HOST) + 1:]).is_file(), d)
        self.assertTrue(all(isinstance(b, str) and b.startswith("http") for b in ld["isBasedOn"]), ld["isBasedOn"])
        self.assertIn("https://www.stats.gov.cn/", ld["isBasedOn"])
        self.assertNotIn("各省、市统计局和政府网站", json.dumps(ld, ensure_ascii=False))
        n_econ = sum(1 for d in self.doc["cities"] if d["economy"])
        self.assertIn(f"其中{n_econ}个城市有经济数据", ld["description"])
        self.assertIn(f"{n_econ} 个城市有经济数据", page)
        self.assertNotIn('comment="#"', page)
        self.assertIn("cities-README.txt", page)
        self.assertIn('<meta name="robots" content="index, follow">', page)
        self.assertIn(f'<link rel="canonical" href="{HOST}/data/">', page)

    # ---- llms-full.txt
    def test_llms_full_has_a_block_per_city_with_year_source_and_page(self):
        text = (self.on / "llms-full.txt").read_text(encoding="utf-8")
        blocks = re.split(r"\n(?=## )", text)[1:]
        self.assertEqual(len(blocks), len(self.rows))
        for r, b in zip(self.rows, blocks):
            self.assertTrue(b.startswith(f"## {r['name']}（{r['code']}）"), r["code"])
            self.assertIn(f"Page: {HOST}/c/{r['code']}/", b)
            if r["economy_year"]:
                self.assertIn(f"（{r['economy_year']} 年", b)
                self.assertIn(f"<{r['economy_source_url']}>", b)
                self.assertIn(f"{float(r['gdp_yi']):,}" if r["gdp_yi"] else "", b)
            else:
                self.assertIn("无数据", b)
        self.assertIn(f"{HOST}/llms-full.txt", (self.on / "llms.txt").read_text(encoding="utf-8"))

    # ---- names
    def test_no_vendor_or_personal_names_in_new_outputs(self):
        outs = [self.on / "data" / "index.html", self.on / "data" / "cities.csv", self.on / "data" / open_data.JSON_NAME,
                self.on / "llms-full.txt", self.on / "llms.txt", self.on / "sources" / "index.html"]
        outs += sorted((self.on / "c").glob("[0-9]*/index.md"))
        for p in outs:
            m = NAMES.search(p.read_text(encoding="utf-8"))
            self.assertIsNone(m, f"{p.relative_to(self.on)} names {m and m.group(0)!r}")
        self.assertIsNone(NAMES.search(open_data.LICENCE_ZH + open_data.LICENCE_EN + open_data.PAGE_DESC))

    # ---- the default export is unchanged
    def test_default_export_has_none_of_it(self):
        for rel in ("data/index.html", f"data/{open_data.JSON_NAME}", "llms-full.txt", "data/cities.csv"):
            self.assertFalse((self.default / rel).exists(), rel)


if __name__ == "__main__":
    unittest.main()
