"""China's ports and airports (HUBS-1): the two local transcriptions, the builder's infrastructure.json, its check."""

import json
import unittest
from decimal import Decimal

from pipeline.build import infrastructure_cn as inf
from pipeline.core.paths import WEB_DATA
from pipeline.sources import SOURCES
from pipeline.sources.cn_hubs import UNDER_ONE

BY_ID = {s.id: s for s in SOURCES}


def rows(source_id):
    return BY_ID[source_id].process()["rows"]


class Sources(unittest.TestCase):
    def test_row_counts(self):
        self.assertEqual(len(rows("caac_airports_2025")), 268)
        self.assertEqual(len(rows("mot_ports_2025")), 65)

    def test_airport_totals(self):
        a = rows("caac_airports_2025")
        # the CAAC table's own 合计 row: 1,529,045,687 passengers, 12,447,526 movements, 21,864,226.64 t
        self.assertEqual(sum(int(r["passengers"]) for r in a if r["passengers"] is not None), 1529045687)
        self.assertEqual(sum(int(r["movements"]) for r in a if r["movements"] is not None), 12447526)
        # airport cargo and mail, tonnes; 24 blanks are no data and add nothing
        self.assertEqual(sum(Decimal(r["cargo_t"]) for r in a if r["cargo_t"] is not None), Decimal("21864226.64"))

    def test_blank_passengers_stay_none(self):
        # 2025 table: 连城/冠豸山 has no passengers or movements, 黔东南/黎平 no passengers
        a = {r["name"]: r for r in rows("caac_airports_2025")}
        self.assertIsNone(a["连城/冠豸山"]["passengers"])
        self.assertIsNone(a["连城/冠豸山"]["movements"])
        self.assertIsNone(a["黔东南/黎平"]["passengers"])

    def test_under_one_cells(self):
        # the 2025 table's "…" means not published: blank, no "<1" marker anywhere
        marks = {(r["name"], k) for r in rows("mot_ports_2025") for k in ("foreign_wan", "teu_wan") if r[k] == UNDER_ONE}
        self.assertEqual(marks, set())
        p = {r["name"]: r for r in rows("mot_ports_2025")}
        self.assertIsNone(p["佳木斯港"]["teu_wan"])
        self.assertTrue(all(r["foreign_wan"] is None for r in p.values()))  # not in the 2025 table

    def test_no_port_row_is_a_subtotal(self):
        provinces = {"辽宁", "河北", "天津", "山东", "上海", "江苏", "浙江", "福建", "广东", "广西", "海南", "黑龙江", "安徽", "江西",
                     "河南", "湖北", "湖南", "重庆", "四川", "贵州", "云南"}
        names = [r["name"] for r in rows("mot_ports_2025")]
        self.assertFalse([n for n in names if n.endswith(("合计", "总计"))])
        self.assertFalse([n for n in names if n in provinces or n.startswith(("其中", "全国"))])
        self.assertEqual(len(names), len({(r["name"], r["coastal"]) for r in rows("mot_ports_2025")}))

    def test_blank_stays_none(self):
        a = rows("caac_airports_2025")
        self.assertEqual(sum(r["cargo_t"] is None for r in a), 24)
        self.assertFalse(any(r["cargo_t"] == "0" for r in a))


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / "infrastructure.json").read_text())
        cls.owner = json.loads((WEB_DATA / "world.json").read_text())["owner"]

    def test_counts_and_empty_roads(self):
        self.assertEqual(len(self.doc["airports"]), 268)
        self.assertEqual(len(self.doc["ports"]), 65)
        self.assertEqual(self.doc["roads"], [])
        self.assertEqual(self.doc["rail"], [])

    def test_totals_survive_the_build(self):
        self.assertEqual(sum(a["passengers"] for a in self.doc["airports"] if a["passengers"] is not None), 1529045687)
        self.assertEqual(sum(a["movements"] for a in self.doc["airports"] if a["movements"] is not None), 12447526)
        self.assertEqual(sum(Decimal(repr(a["cargo_t"])) for a in self.doc["airports"] if a["cargo_t"] is not None),
                         Decimal("21864226.64"))
        self.assertEqual(sum(Decimal(repr(p["cargo_wan"])) for p in self.doc["ports"]),
                         sum(Decimal(r["cargo_wan"]) for r in rows("mot_ports_2025")))

    def test_under_one_marker_kept(self):
        marks = [(p["name"], k) for p in self.doc["ports"] for k in ("foreign_wan", "teu_wan") if p[k] == UNDER_ONE]
        self.assertEqual(len(marks), 0)

    def test_no_zero_where_the_source_is_blank(self):
        for a in self.doc["airports"]:
            self.assertNotEqual(a["cargo_t"], 0, a["name"])
        blank = [a for a in self.doc["airports"] if a["cargo_t"] is None]
        self.assertEqual(len(blank), 24)
        for p in self.doc["ports"]:
            for k in ("foreign_wan", "teu_wan"):
                self.assertNotEqual(p[k], 0, (p["name"], k))

    def test_every_placed_hub_is_on_china_land(self):
        placed = [s for s in self.doc["airports"] + self.doc["ports"] if s["cell"] is not None]
        self.assertGreaterEqual(len(placed), 333 - 5)
        for s in placed:
            self.assertGreaterEqual(self.owner[s["cell"]], 0, s["name"])
            self.assertIsNotNone(s["x"], s["name"])

    def test_unplaced_have_no_position(self):
        for s in self.doc["airports"] + self.doc["ports"]:
            if s["cell"] is None:
                self.assertIsNone(s["x"])
                self.assertIsNone(s["y"])

    def test_tiers_and_ranks(self):
        self.assertEqual(sorted(a["rank"] for a in self.doc["airports"]), list(range(1, 269)))
        self.assertEqual(sorted(p["rank"] for p in self.doc["ports"]), list(range(1, 66)))
        self.assertEqual(sum(a["tier"] == 0 for a in self.doc["airports"]), 15)
        self.assertEqual(sum(p["tier"] == 0 for p in self.doc["ports"]), 9)

    def test_no_subtotal_port_in_the_built_file(self):
        for p in self.doc["ports"]:
            self.assertFalse(p["name"].endswith(("合计", "总计")), p["name"])

    def test_check_passes(self):
        out = inf.check(WEB_DATA)
        self.assertFalse([m for lvl, m in out if lvl == "FAIL"], out)


class Check(unittest.TestCase):
    def test_check_catches_a_zero(self):
        import tempfile
        from pathlib import Path
        doc = json.loads((WEB_DATA / "infrastructure.json").read_text())
        doc["airports"][5]["cargo_t"] = 0
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "infrastructure.json").write_text(json.dumps(doc))
            (Path(d) / "world.json").write_text((WEB_DATA / "world.json").read_text())
            out = inf.check(Path(d))
        self.assertTrue(any(lvl == "FAIL" and "is 0" in m for lvl, m in out), out)


if __name__ == "__main__":
    unittest.main()
