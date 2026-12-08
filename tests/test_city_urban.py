"""城市建设, 轨道交通, airport, port and 直辖市 bulletin figures on a city (cities.json `urban`, `municipal_figures`): the readers
(strings as the sheet printed them, blanks stay blank), the copies of the verified deliveries, the join on the code, the
generated lenses, ranking and city page, and the builder check."""

import csv
import hashlib
import json
import unittest

from pipeline.build import city_urban as U
from pipeline.build import rankings as rk
from pipeline.core.paths import ROOT, WEB_DATA

INCOMING = ROOT.parent / "incoming"
FORBIDDEN = ("refs/", "/Users/", "incoming/", "qwen", "kimi", "scratchpad")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = U.read_build()
        cls.metro, cls.no_code = U.read_metro()
        cls.muni = U.read_municipal()

    def test_row_counts(self):
        self.assertEqual((len(self.build), len(self.metro) + len(self.no_code), sum(len(v) for v in self.muni.values())), (U.N_BUILD, U.N_METRO, U.N_MUNI))

    def test_the_two_verified_k11_files_are_copied_unchanged(self):
        for mine, theirs in ((U.BUILD_PATH, "city_build.csv"), (U.METRO_PATH, "city_metro.csv")):
            src = INCOMING / "kimi-k11" / theirs
            if src.exists():
                self.assertEqual(sha(mine), sha(src), theirs)

    def test_figures_are_the_printed_strings(self):
        gz = self.build["440100"]["figures"]
        self.assertEqual((gz["road_km"], gz["green_cover_pct"], gz["park_green_m2"]), ("14462.42", "44.28", "18.93"))
        self.assertEqual(self.metro["440100"]["figures"]["built_km"], "787.53")
        self.assertEqual(self.metro["110000"]["figures"]["building_km"], "150.00")  # trailing zeros kept
        self.assertEqual(self.build["440600"]["figures"]["sewage_pct"], "105.01")  # the sheet prints it; not altered

    def test_a_blank_stays_blank(self):
        self.assertIsNone(self.metro["350600"]["figures"]["built_km"])  # 漳州: lines under construction only
        self.assertEqual(self.metro["350600"]["figures"]["building_km"], "9.86")
        for b in list(self.build.values()) + list(self.metro.values()):
            for v in b["figures"].values():
                self.assertNotEqual(v, "0", "a blank is never turned into 0")

    def test_no_code_rows_are_left_out_and_named(self):
        self.assertIn("沈抚改革创新示范区", self.no_code)

    def test_municipal_flags_and_blanks(self):
        rows = [r for rs in self.muni.values() for r in rs]
        self.assertEqual({r["preliminary"] for r in rows} - {True, False, None}, set())
        for r in rows:
            self.assertEqual(r["value"] is None, r["unit"] is None)
        sh = {(r["year"], r["label"]): r for r in self.muni["310000"]}
        self.assertIs(sh[(2024, "人均生产总值")]["preliminary"], False)  # the yearbook figure is final
        self.assertIsNone(sh[(2025, "人均生产总值")]["value"])

    def test_the_k12a_copy_has_only_the_three_audited_flag_corrections(self):
        src = next((INCOMING / "kimi-k12" / "A").glob("*.csv"), None)
        if src is None:
            self.skipTest("the delivery folder is not on this machine")
        with U.MUNI_PATH.open(encoding="utf-8-sig") as a, src.open(encoding="utf-8-sig") as b:
            mine, theirs = list(csv.reader(a)), list(csv.reader(b))
        self.assertEqual(len(mine), len(theirs))
        diff = [(a, b) for a, b in zip(mine, theirs) if a != b]
        self.assertEqual(len(diff), 3)
        for a, b in diff:
            self.assertEqual([i for i in range(len(a)) if a[i] != b[i]], [5])  # only the 是否初步核算 column


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        cls.by = {c["code"]: c for c in cls.cities}
        cls.lenses = {l["id"]: l for l in json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]}

    def test_counts(self):
        n = U.counts(self.cities)
        self.assertEqual(sum(1 for c in self.cities if (c.get("urban") or {}).get("build")), U.N_BUILD)
        self.assertEqual(sum(1 for c in self.cities if c.get("municipal_figures")), 3)
        self.assertTrue(n)

    def test_the_block_names_year_source_table_and_an_https_original(self):
        u = self.by["440100"]["urban"]
        self.assertEqual(u["year"], 2025)
        for blk in (u["build"], u["metro"]):
            self.assertTrue(blk["source"] and blk["table"] and blk["source_url"].startswith("https://"))
        for h in u["airports"] + u["ports"]:
            self.assertTrue(h["source"] and h["source_url"].startswith("https://") and h["year"] == 2025)

    def test_no_working_path_or_vendor_name(self):
        text = json.dumps([[c.get("urban"), c.get("municipal_figures")] for c in self.cities], ensure_ascii=False).lower()
        for bad in FORBIDDEN:
            self.assertNotIn(bad, text)

    def test_the_metro_lens_leaves_unlisted_cities_empty(self):
        l = self.lenses["city_metro_km"]
        for k, c in enumerate(self.cities):
            got = l["city_values"][k]
            want = (((c.get("urban") or {}).get("metro") or {}).get("figures") or {}).get("built_km")
            self.assertEqual(got, float(want) if want is not None else None, c["name"])
        self.assertIn("不是 0", l["description"])

    def test_a_joint_facility_is_in_no_city_total(self):
        for lid, kind in (("city_airport_pax", "airports"), ("city_port_cargo", "ports")):
            for k, c in enumerate(self.cities):
                items = (c.get("urban") or {}).get(kind) or []
                if items and all(i.get("with") for i in items):
                    self.assertIsNone(self.lenses[lid]["city_values"][k], (lid, c["name"]))

    def test_ranking_measures_match_the_cities(self):
        tables = rk.build_tables(self.cities)
        for slug in ("metro-km", "airport-passengers", "port-cargo", "park-green"):
            t = tables[slug]["latest"]
            self.assertTrue(t["rows"], slug)
            self.assertTrue(all(r["cell"]["year"] == 2025 and r["cell"]["value"] > 0 for r in t["rows"]), slug)
        top = tables["metro-km"]["latest"]["rows"][0]
        self.assertEqual((top["city"]["name"], top["cell"]["value"]), ("北京", 909.0))

    def test_city_page_data_carries_the_blocks(self):
        d = json.loads((WEB_DATA / "c" / "310000.json").read_text(encoding="utf-8"))
        self.assertTrue(d["municipal_figures"] and d["urban"])
        self.assertIsNone(json.loads((WEB_DATA / "c" / "320100.json").read_text(encoding="utf-8"))["municipal_figures"])  # only 天津, 重庆, 上海


class OpenData(unittest.TestCase):
    def test_json_download_carries_the_blocks_and_leaves_blanks_out(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import open_data

        def one(code):
            return open_data.city_json(json.loads((WEB_DATA / "c" / f"{code}.json").read_text(encoding="utf-8")), "https://example.test")

        gz = one("440100")["urban"]
        self.assertEqual((gz["year"], gz["figures"]["road_km"]["value"], gz["figures"]["metro_built_km"]["value"]), (2025, 14462.42, 787.53))
        self.assertTrue(gz["figures"]["road_km"]["source_url"].startswith("https://"))
        self.assertEqual(gz["airports"][0]["figures"]["passengers"]["value"], 83582952)
        zz = one("350600")["urban"]["figures"]  # 漳州: no lines in operation
        self.assertNotIn("metro_built_km", zz)
        self.assertEqual(zz["metro_building_km"]["value"], 9.86)
        sh = one("310000")["municipal_figures"]
        self.assertTrue(any(r["value"] is None for r in sh) and all(r["source_url"].startswith("https://") for r in sh))
        self.assertIsNone(one("320100")["municipal_figures"])


if __name__ == "__main__":
    unittest.main()
