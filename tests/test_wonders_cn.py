"""China's World Heritage layer (WONDERS-1): placement by city, the unplaced list, the rule text, the builder's check."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import wonders_cn as wc
from pipeline.build.culture_lists import read_heritage
from pipeline.core.paths import WEB_DATA

ROWS = read_heritage()
CITIES = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
OWNER = [0] * (max(c["cell"] for c in CITIES if isinstance(c.get("cell"), int)) + 1)
DOC = wc.make(ROWS, CITIES, OWNER)


class Make(unittest.TestCase):
    def test_counts_add_up(self):
        c = DOC["counts"]
        self.assertEqual(c["total"], len(ROWS))
        self.assertEqual(c["placed"] + c["unplaced"], c["total"])
        self.assertEqual((len(DOC["wonders"]), len(DOC["unplaced"])), (c["placed"], c["unplaced"]))

    def test_placed_only_with_a_city_code(self):
        by_code = {c["code"]: c for c in CITIES}
        for w in DOC["wonders"]:
            self.assertEqual(by_code[w["city_code"]]["cell"], w["cell"])
        names = {w["name"] for w in DOC["wonders"]}
        self.assertEqual(names, {r["名称"].removesuffix(wc.MIXED_SUFFIX) for r in ROWS if r["地级代码"] in by_code})

    def test_no_coordinates_anywhere(self):
        for w in DOC["wonders"]:
            self.assertFalse(wc.FORBIDDEN_KEYS & set(w))

    def test_kind_and_order(self):
        for w in DOC["wonders"]:
            self.assertEqual(w["kind"], wc.KIND[w["category"]])
        self.assertEqual([w["order"] for w in DOC["wonders"]], list(range(1, len(DOC["wonders"]) + 1)))
        self.assertTrue(all("rank" not in w for w in DOC["wonders"]))

    def test_several_sites_share_a_city_without_duplicates(self):
        beijing = [w for w in DOC["wonders"] if w["city"].startswith("北京")]
        self.assertGreater(len(beijing), 1)
        self.assertEqual(len({w["cell"] for w in beijing}), 1)
        self.assertEqual(len({w["id"] for w in DOC["wonders"]}), len(DOC["wonders"]))

    def test_unplaced_names_never_carry_the_mixed_suffix(self):
        self.assertFalse(any(wc.MIXED_SUFFIX in u["name"] for u in DOC["unplaced"]))
        self.assertTrue(all(u["reason"] for u in DOC["unplaced"]))

    def test_rule_text_carries_the_computed_counts(self):
        c = DOC["counts"]
        self.assertEqual(DOC["rule"], wc.rule_text(c["total"], c["placed"], c["unplaced"]))
        self.assertIn(f"全部 {c['total']} 处", DOC["rule"])

    def test_unplaced_when_city_is_missing(self):
        d = wc.make(ROWS, [], OWNER)
        self.assertEqual((len(d["wonders"]), len(d["unplaced"])), (0, len(ROWS)))


class Check(unittest.TestCase):
    def _run(self, doc):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "cities.json").write_text(json.dumps(CITIES, ensure_ascii=False), encoding="utf-8")
            Path(t, "wonders.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            return wc.check(Path(t))

    def test_passes_on_the_built_doc(self):
        self.assertEqual(self._run(DOC)[0][0], "PASS")

    def test_fails_on_a_coordinate_field(self):
        bad = json.loads(json.dumps(DOC))
        bad["wonders"][0]["lat"] = 1.0
        bad["wonders"][0]["x"] = 1.0
        self.assertEqual(self._run(bad)[0][0], "FAIL")

    def test_fails_on_a_site_placed_twice(self):
        bad = json.loads(json.dumps(DOC))
        bad["wonders"].append(dict(bad["wonders"][0]))
        self.assertEqual(self._run(bad)[0][0], "FAIL")

    def test_fails_on_an_unknown_city(self):
        bad = json.loads(json.dumps(DOC))
        bad["wonders"][0]["city_code"] = "999999"
        self.assertEqual(self._run(bad)[0][0], "FAIL")


if __name__ == "__main__":
    unittest.main()
