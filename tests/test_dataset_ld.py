"""City and ranking pages of the indexable export each carry exactly one parseable Dataset block with the full field set."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from tools.export_public import build

HOST = "https://chinaciv.ai"
BLOCK = re.compile(r'<script type="application/ld\+json">\n(.*?)\n</script>', re.S)
NEED = ("name", "description", "url", "inLanguage", "license", "creditText", "isAccessibleForFree", "temporalCoverage", "spatialCoverage", "distribution", "isBasedOn")


def datasets(path: Path):
    return [d for d in (json.loads(m.replace("<\\/", "</")) for m in BLOCK.findall(path.read_text(encoding="utf-8"))) if d.get("@type") == "Dataset"]


class DatasetLdTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "out"
        cls.code = build(cls.out, canonical=HOST, index=True, brand=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def one(self, rel):
        ds = datasets(self.out / rel / "index.html")
        self.assertEqual(len(ds), 1, rel)
        d = ds[0]
        for k in NEED:
            self.assertIn(k, d, f"{rel}: {k}")
        self.assertTrue(d["isAccessibleForFree"])
        self.assertEqual(d["url"], f"{HOST}/{rel}/")
        urls = [x["contentUrl"] for x in d["distribution"]]
        self.assertEqual([x["encodingFormat"] for x in d["distribution"]], ["text/csv", "application/json"])
        self.assertTrue(all(u.startswith(HOST + "/") for u in urls), urls)
        self.assertEqual(urls[0], HOST + "/data/cities.csv")
        return d

    def test_city_page(self):
        d = self.one("c/320500")
        self.assertEqual(d["distribution"][1]["contentUrl"], HOST + "/api/v1/c/320500.json")
        self.assertTrue(d["name"].startswith("苏州"))
        self.assertEqual(d["spatialCoverage"]["@type"], "Place")
        based = d["isBasedOn"] if isinstance(d["isBasedOn"], list) else [d["isBasedOn"]]
        self.assertTrue(all(isinstance(u, str) and u.startswith("http") for u in based))
        self.assertGreater(len(based), 1)

    def test_rank_pages(self):
        d = self.one("rank/gdp")
        self.assertEqual(d["distribution"][1]["contentUrl"], HOST + "/api/v1/rank/gdp.json")
        self.assertEqual(d["spatialCoverage"]["name"], "中国")

    def test_rank_index(self):
        ds = datasets(self.out / "rank" / "index.html")
        self.assertEqual(len(ds), 1)
        d = ds[0]
        self.assertEqual(d["url"], f"{HOST}/rank/")
        self.assertEqual(d["spatialCoverage"]["name"], "中国")
        self.assertEqual(d["distribution"][0]["contentUrl"], HOST + "/data/cities.csv")
