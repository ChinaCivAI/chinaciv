"""The static JSON API (tools/api_v1.py): every value equals the open-data table, every city has a file, the rank files are the
ranking build's, the OpenAPI file lists every path, CORS is in _headers, no vendor name."""
import csv
import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline.build import rankings as rk
from tools import api_v1
from tools.export_public import build

CIV = Path(__file__).resolve().parent.parent
HOST = "https://chinaciv.example"
NAMES = re.compile(r"kimi|qwen|claude|anthropic|moonshot|千问|通义", re.I)


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


class ApiV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "on"
        assert build(cls.out, canonical=HOST, index=True, brand=True) == 0
        cls.api = cls.out / "api" / "v1"
        cls.cities = load(cls.api / "cities.json")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_cities_equal_open_data(self):
        opened = {c["code"]: c for c in load(self.out / "data" / "cities-open.json")["cities"]}
        self.assertEqual(self.cities["count"], len(opened))
        self.assertEqual(self.cities["licence"], "https://creativecommons.org/licenses/by/4.0/")
        self.assertEqual(self.cities["version"], "v1")
        for c in self.cities["cities"]:
            o = opened[c["code"]]
            for blk in ("economy", "census_people"):
                a, b = c[blk], o[blk]
                self.assertEqual(a is None, b is None, c["code"])
                for k, f in ((a or {}).get("figures") or {}).items():
                    self.assertEqual(f["value"], b["figures"][k]["value"], (c["code"], k))
                    self.assertEqual(f["year"], b["figures"][k]["year"])
                    self.assertIn("preliminary", f)
            self.assertEqual((c["population"] or {}).get("value"), (o["population"] or {}).get("value"))

    def test_economy_equals_csv(self):
        with open(self.out / "data" / "cities.csv", encoding="utf-8") as f:
            rows = {r["code"]: r for r in csv.DictReader(f)}
        by = {c["code"]: c for c in self.cities["cities"]}
        for code, r in rows.items():
            figs = (by[code]["economy"] or {}).get("figures") or {}
            for k, f in figs.items():
                self.assertEqual(float(r[k]), float(f["value"]), (code, k))
            for k in ("gdp_yi", "retail_yi"):
                if r[k] == "":
                    self.assertNotIn(k, figs)  # a blank stays blank, never 0

    def test_every_city_has_a_file(self):
        files = {p.stem for p in (self.api / "c").glob("*.json")}
        self.assertEqual(files, {c["code"] for c in self.cities["cities"]})
        n_hist = 0
        for c in self.cities["cities"]:
            one = load(self.api / "c" / f"{c['code']}.json")["city"]
            self.assertEqual(one["page"], f"{HOST}/c/{c['code']}/")
            self.assertIn("en_page", one)
            for k in ("economy", "census_people", "population"):
                self.assertEqual(one[k], c[k])
            for ind in one["history"] or []:
                n_hist += 1
                for s in ind["series"]:
                    self.assertEqual(set(s) >= {"year", "value", "unit", "source", "source_url", "preliminary"}, True)
        self.assertGreater(n_hist, 100)

    def test_history_equals_page_data(self):
        d = load(CIV / "web" / "data" / "c" / "130100.json")
        one = load(self.api / "c" / "130100.json")["city"]["history"]
        for it, got in zip(d["history"]["indicators"], one):
            self.assertEqual([(s["year"], float(s["value"])) for s in it["series"]], [(s["year"], float(s["value"])) for s in got["series"]])
            self.assertEqual([bool(s.get("note")) for s in it["series"]], [s["preliminary"] for s in got["series"]])

    def test_rank_files_match_ranking_build(self):
        cities = load(CIV / "web" / "data" / "cities.json")
        tables = rk.build_tables(cities)
        for m in rk.MEASURES:
            doc = load(self.api / "rank" / f"{m['slug']}.json")
            rows = tables[m["slug"]][rk.VIEW_LATEST]["rows"]
            self.assertEqual([(r["rank"], r["code"], r["value"], r["year"]) for r in doc["rows"]],
                             [(r["rank"], r["city"]["code"], r["cell"]["value"], r["cell"]["year"]) for r in rows], m["slug"])
            self.assertTrue(all(r["unit"] == m["unit"] for r in doc["rows"]))
        self.assertEqual(len(list((self.api / "rank").glob("*.json"))), len(rk.MEASURES))

    def test_openapi_lists_every_path(self):
        spec = load(self.api / "openapi.json")
        self.assertTrue(spec["openapi"].startswith("3.1"))
        self.assertEqual(spec["servers"], [{"url": HOST}])
        paths = set(spec["paths"])
        self.assertEqual(paths, {"/api/v1/index.json", "/api/v1/cities.json", "/api/v1/c/{code}.json", "/api/v1/rank/{measure}.json", "/api/v1/openapi.json"})
        self.assertEqual(set(spec["paths"]["/api/v1/rank/{measure}.json"]["get"]["parameters"][0]["schema"]["enum"]), {m["slug"] for m in rk.MEASURES})
        listed = {e["path"] for e in load(self.api / "index.json")["endpoints"]}
        for p in paths - {"/api/v1/rank/{measure}.json"}:
            self.assertIn(p, listed)

    def test_headers_and_mentions(self):
        h = (self.out / "_headers").read_text(encoding="utf-8")
        i = h.index("/api/*")
        block = h[i:].split("\n\n")[0]
        self.assertIn("Access-Control-Allow-Origin: *", block)
        self.assertIn("application/json; charset=utf-8", block)
        self.assertNotIn("immutable", block)
        self.assertNotIn("X-Robots-Tag", h)
        self.assertIn("/api/v1/", (self.out / "llms.txt").read_text(encoding="utf-8"))
        self.assertIn("JSON 接口：", (self.out / "data" / "index.html").read_text(encoding="utf-8"))

    def test_no_vendor_names(self):
        for p in self.api.rglob("*.json"):
            self.assertIsNone(NAMES.search(p.read_text(encoding="utf-8")), p.name)


if __name__ == "__main__":
    unittest.main()
