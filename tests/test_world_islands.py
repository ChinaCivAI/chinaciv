"""Island hexes forced as land (world.force_islands), island and sea labels, and the southern frame: pure logic on a
small grid, then the built web/data/world.json."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import world
from pipeline.core.geo import MapProjection
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA

# The origin and columns of the public map before the frame was extended south (5 Dec 2026). Shared links carry map
# km (#at=x,y,zoom), so these must never change.
PUBLIC_ORIGIN = {"min_x": -2623.2195587334068, "max_y": 2076.189977130465, "margin": 200.0}
PUBLIC_COLS, PUBLIC_ROWS_BEFORE = 122, 120


class ForceIslandsTest(unittest.TestCase):
    def setUp(self):
        self.grid = HexGrid(25.0, 10, 10)
        self.proj = lambda lon, lat: (lon, lat)  # map km = the "lon, lat" given here
        self.owner = [world.WATER] * self.grid.size
        self.water = [world.OCEAN] * self.grid.size
        self.codes = ["44", "46", "71"]

    def run_points(self, points):
        return world.force_islands(self.grid, self.proj, self.owner, self.water, self.codes, points)

    def test_hex_at_the_point_becomes_land_of_the_province(self):
        out = self.run_points([("a", "甲岛", "甲岛", 100.0, 120.0, "46")])
        c = self.grid.cell_at(100.0, 120.0)
        self.assertEqual(out, [{"key": "a", "name": "甲岛", "cell": c, "state": 1, "lon": 100.0, "lat": 120.0}])
        self.assertEqual((self.owner[c], self.water[c]), (1, world.LAND))
        self.assertEqual(sum(o >= 0 for o in self.owner), 1)

    def test_label_only_place_gets_no_hex(self):
        self.assertEqual(self.run_points([("s", "暗沙", None, 100.0, 120.0, "46")]), [])
        self.assertTrue(all(o == world.WATER for o in self.owner))

    def test_point_outside_the_frame_is_an_error(self):
        with self.assertRaises(RuntimeError):
            self.run_points([("x", "乙岛", "乙岛", 5000.0, 5000.0, "46")])

    def test_never_takes_a_hex_from_another_province(self):
        c = self.grid.cell_at(100.0, 120.0)
        self.owner[c], self.water[c] = 0, world.LAND
        with self.assertRaises(RuntimeError):
            self.run_points([("a", "甲岛", "甲岛", 100.0, 120.0, "46")])
        self.run_points([("a", "甲岛", "甲岛", 100.0, 120.0, "44")])  # same province: fine
        self.assertEqual(self.owner[c], 0)

    def test_table_is_labelled_as_reference_points(self):
        keys = [p[0] for p in world.ISLAND_REFERENCE_POINTS]
        self.assertEqual(keys, ["diaoyu", "dongsha", "xisha", "zhongsha", "nansha", "zengmu", "penghu", "jinmen", "mazu"])
        zengmu = next(p for p in world.ISLAND_REFERENCE_POINTS if p[0] == "zengmu")
        self.assertIsNone(zengmu[2])  # a submerged shoal: label only


class DashLineLoaderTest(unittest.TestCase):
    """The optional dash line: drawn only for exactly 10 sourced segments. Fixtures live in a temp folder, never in data/."""

    def load(self, content):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "scs_dash_line.json"
            if content is not None:
                p.write_text(json.dumps(content))
            return world.load_dash_line(lambda lon, lat: (lon * 10, lat * 10), p)

    def segs(self, n, source="fixture"):
        return [{"id": i, "coords": [[100.0, 5.0], [101.5, 6.25]], "source": source} for i in range(1, n + 1)]

    def test_missing_file_draws_nothing_with_a_note(self):
        out, note = self.load(None)
        self.assertEqual(out, [])
        self.assertIn("not drawn", note)

    def test_zero_and_nine_segments_draw_nothing(self):
        for n in (0, 9, 11):
            out, note = self.load(self.segs(n))
            self.assertEqual(out, [], n)
            self.assertIn("need exactly 10", note)

    def test_ten_sourced_segments_are_accepted_and_projected(self):
        out, note = self.load(self.segs(10))
        self.assertEqual(len(out), 10)
        self.assertEqual(out[0], {"id": 1, "pts": [[1000.0, 50.0], [1015.0, 62.5]]})
        self.assertIn("10 segments drawn", note)

    def test_a_segment_without_a_source_or_coordinates_draws_nothing(self):
        for bad in ({"source": ""}, {"source": "  "}, {"source": None}, {"coords": [[1, 2]]}, {"coords": [[1, "x"], [2, 3]]}):
            segs = self.segs(10)
            segs[4] = {**segs[4], **bad}
            out, _ = self.load(segs)
            self.assertEqual(out, [], bad)

    def test_the_real_data_folder_holds_no_dash_line_file_unless_supplied(self):
        # Geometry comes later from the official standard map; until then the shipped map has an empty list.
        if not world.DASH_LINE_PATH.exists() and (WEB_DATA / "world.json").exists():
            self.assertEqual(json.loads((WEB_DATA / "world.json").read_text())["dash_line"], [])


@unittest.skipUnless((WEB_DATA / "world.json").exists(), "web/data/world.json not built")
class BuiltWorldIslandsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = json.loads((WEB_DATA / "world.json").read_text())
        p = cls.w["projection"]
        cls.proj = MapProjection(p["min_x"], p["max_y"], p["margin"])
        cls.grid = HexGrid(cls.w["grid"]["radius"], cls.w["grid"]["cols"], cls.w["grid"]["rows"])
        cls.codes = [s["code"] for s in cls.w["states"]]

    def test_origin_and_columns_unchanged(self):
        p = self.w["projection"]
        self.assertEqual({k: p[k] for k in PUBLIC_ORIGIN}, PUBLIC_ORIGIN)
        self.assertEqual(self.w["grid"]["cols"], PUBLIC_COLS)
        self.assertGreaterEqual(self.w["grid"]["rows"], PUBLIC_ROWS_BEFORE)

    def test_frame_reaches_the_southern_point(self):
        self.assertGreaterEqual(self.grid.cell_at(*self.proj(*world.FRAME_SOUTH_POINT)), 0)
        zengmu = next(p for p in world.ISLAND_REFERENCE_POINTS if p[0] == "zengmu")
        self.assertGreaterEqual(self.grid.cell_at(*self.proj(zengmu[3], zengmu[4])), 0)

    def test_every_island_hex_is_land_of_its_province(self):
        want = {p[2]: p for p in world.ISLAND_REFERENCE_POINTS if p[2] is not None}
        got = {it["name"]: it for it in self.w["islands"]}
        self.assertEqual(set(got), set(want))
        for name, (_k, _l, _n, lon, lat, code) in want.items():
            it = got[name]
            self.assertEqual(it["cell"], self.grid.cell_at(*self.proj(lon, lat)), name)
            self.assertEqual(self.codes[it["state"]], code, name)
            self.assertEqual(self.w["owner"][it["cell"]], it["state"], name)
            self.assertEqual(self.w["water"][it["cell"]], world.LAND, name)

    def test_jinmen_and_mazu_are_fujian_land(self):
        got = {it["name"]: it for it in self.w["islands"]}
        fujian = self.codes.index("35")
        for name, lon, lat in [("金门", 118.32, 24.44), ("马祖", 119.95, 26.16)]:
            it = got[name]
            self.assertEqual(it["state"], fujian, name)
            self.assertEqual(it["cell"], self.grid.cell_at(*self.proj(lon, lat)), name)
            self.assertEqual((self.w["owner"][it["cell"]], self.w["water"][it["cell"]]), (fujian, world.LAND), name)

    def test_huangyan_has_its_own_label_beside_the_zhongsha_one(self):
        labels = {l["text"]: l for l in self.w["map_labels"] if l["kind"] == "island"}
        hy, zs = labels["黄岩岛"], labels["中沙群岛"]
        self.assertFalse(hy["marker"])
        self.assertEqual((hy["x"], hy["y"]), (zs["x"], zs["y"]))  # same point; the label layer sets them apart
        hex_ = self.grid.cell_at(hy["x"], hy["y"])
        self.assertEqual(self.w["owner"][hex_], self.codes.index("46"))
        self.assertEqual(self.w["water"][hex_], world.LAND)

    def test_labels(self):
        labels = self.w["map_labels"]
        islands = {l["text"] for l in labels if l["kind"] == "island"}
        seas = {l["text"] for l in labels if l["kind"] == "sea"}
        self.assertEqual(islands, {"钓鱼岛", "东沙群岛", "西沙群岛", "中沙群岛", "黄岩岛", "南沙群岛", "曾母暗沙", "澎湖列岛", "金门", "马祖"})
        self.assertEqual(seas, {"南海", "东海", "黄海", "渤海"})
        self.assertEqual([l["text"] for l in labels if l.get("marker")], ["曾母暗沙"])
        for l in labels:
            self.assertTrue(0 <= l["x"] <= self.w["width"] and 0 <= l["y"] <= self.w["height"], l["text"])
        for l in labels:  # sea names stand on water
            if l["kind"] == "sea":
                self.assertNotEqual(self.w["water"][self.grid.cell_at(l["x"], l["y"])], world.LAND, l["text"])


if __name__ == "__main__":
    unittest.main()
