"""NBS province statistics: the local-transcription sources, china_stats' unit conversion, and check_nbs_provinces."""

import copy
import csv
import tempfile
import unittest
from pathlib import Path

from pipeline import check
from pipeline.build import china_stats as cs
from pipeline.sources import SOURCES
from pipeline.sources import nbs_culture as nc
from pipeline.sources import nbs_provinces as nbs


def nbs_tables():
    by_id = {s.id: s for s in SOURCES}
    return {sid: by_id[sid].process() for sid in cs.NBS_SOURCES}


def nbs_rows():
    """{province name: {field: decimal text}} from the repo's CSV, through the sources' process()."""
    return cs.merge_rows(nbs_tables())


def nbs_years():
    """{field: data year}, as each source reads it from its CSV column names."""
    return cs.merge_years(nbs_tables())


def states_from(rows):
    """A states.json-like list: the 31 provinces with figures plus Taiwan, Hong Kong and Macau (null)."""
    years = nbs_years()
    out = [{"code": f"{10 + i}", "abbr": f"P{i}", "name": name, **cs.province_figures(row, years)}
           for i, (name, row) in enumerate(sorted(rows.items()))]
    for code, abbr in (("71", "TW"), ("81", "HK"), ("82", "MO")):
        out.append({"code": code, "abbr": abbr, "name": abbr, **cs.province_figures(None, years)})
    return out


def run(states, csv_path=None):
    r = check.Report(quiet=True)
    check.check_nbs_provinces(r, states, csv_path)
    return r


def fails(r, text):
    return any(level == "FAIL" and text in msg for level, msg in r.lines)


class ProvinceFigures(unittest.TestCase):
    def test_unit_conversion_is_exact(self):
        row = {"population": "126012510", "gdp": "135673.2", "gdp_primary": "5540.7", "gdp_secondary": "54437.3",
               "gdp_tertiary": "75695.2", "employed": "7155", "jobs_primary": "702", "jobs_secondary": "2349",
               "jobs_tertiary": "4104", "disposable_income": "49327", "grain_output": "1285.2", "rd_spending": "4802.6", "rd_spending_gdp_year": "4600.1",
               "electricity": "6876.4", "colleges": "162", "culture_workers": "391505", "museum_count": "69",
               "museum_visits": "2679", "library_count": "19", "library_holdings": "3675"}
        f = cs.province_figures(row, nbs_years())
        self.assertEqual(f["population"], 126012510)
        self.assertEqual(f["gdp"], 13567320000000)  # 135673.2 亿元 × 1e8, no float drift
        self.assertEqual(f["gdp_by_industry"]["primary"], 554070000000)
        self.assertEqual(f["employed"], 71550000)  # 万人 × 1e4
        self.assertEqual(f["jobs"], {"primary": 7020000, "secondary": 23490000, "tertiary": 41040000})
        self.assertEqual(f["rd_spending"], 480260000000)
        self.assertEqual(f["rd_spending_gdp_year"], 460010000000)
        self.assertEqual(f["grain_output"], 1285.2)  # kept in 万吨
        self.assertEqual(f["electricity"], 6876.4)  # kept in 亿千瓦时
        self.assertEqual(f["yields"], {"food": 7020000, "production": 23490000, "gold": 13567320000000,
                                       "science": 480260000000, "culture": 391505})
        self.assertEqual((f["museum_count"], f["museum_visits"], f["library_count"], f["library_holdings"]),
                         (69, 2679, 19, 3675))
        self.assertEqual((f["population_year"], f["stats_year"], f["gdp_year"]), (2020, 2024, 2024))
        self.assertEqual((f["years"]["disposable_income"], f["years"]["grain_output"], f["years"]["rd_spending"]),
                         (2024, 2025, 2025))
        self.assertEqual((f["years"]["museum_count"], f["years"]["culture_workers"]), (2023, 2023))

    def test_no_row_is_all_null(self):
        f = cs.province_figures(None, nbs_years())
        for k in ("population", "employed", "gdp", "gdp_by_industry", "disposable_income", "grain_output",
                  "rd_spending", "electricity", "colleges", "stats_year"):
            self.assertIsNone(f[k], k)
        self.assertTrue(all(v is None for v in f["yields"].values()))
        self.assertTrue(all(v is None for v in f["jobs"].values()))

    def test_total_is_the_sum_and_income_has_none(self):
        rows = nbs_rows()
        states = [s for s in states_from(rows) if s["population"] is not None]
        t = cs.total_of(states, nbs_years())
        self.assertEqual(t["population"], sum(s["population"] for s in states))
        self.assertEqual(t["gdp"], sum(s["gdp"] for s in states))
        self.assertIsNone(t["disposable_income"])
        self.assertEqual(t["yields"]["culture"], sum(s["yields"]["culture"] for s in states))
        for k in ("museum_count", "museum_visits", "library_count", "library_holdings"):
            self.assertIsNone(t[k], k)  # the printed 全国 rows are not the sum of the provinces: no total


class Sources(unittest.TestCase):
    def test_every_table_reads_31_provinces(self):
        rows = nbs_rows()
        self.assertEqual(len(rows), 31)
        self.assertNotIn(nbs.BLANK_ROW, rows)
        self.assertTrue(all(len(v) == 20 for v in rows.values()))  # 19 shown fields + the 2024 R&D column the 研发强度 lens divides

    def test_source_info_records_reuse_and_check(self):
        by_id = {s.id: s for s in SOURCES}
        for sid in cs.NBS_SOURCES:
            info = by_id[sid].info
            self.assertEqual(info.license, nbs.REUSE)
            self.assertTrue(info.homepage.startswith("https://www.stats.gov.cn/"), sid)
            if sid == "nbs_ec5_t1_8":
                expected = nc.CHECK_ECON
            elif sid in ("nbs_yearbook2024_t23_28", "nbs_yearbook2024_t23_25"):
                expected = nc.CHECK_IMG
            elif sid.startswith("nbs_yearbook2025_"):
                expected = nbs.IMAGE_CHECK_2025
            else:
                expected = (nbs.HTML_CHECK_2025 if sid in ("nbs_grain2025", "nbs_rd2025")
                            else nbs.HTML_CHECK if sid in ("nbs_census2020", "nbs_rd2024") else nbs.IMAGE_CHECK)
            self.assertIn(expected, info.description, sid)


class CheckNbsProvinces(unittest.TestCase):
    def setUp(self):
        self.rows = nbs_rows()
        self.states = states_from(self.rows)

    def test_real_data_passes(self):
        r = run(self.states)
        self.assertFalse(r.failed, r.lines)

    def test_served_year_must_match_the_csv_column(self):
        st = copy.deepcopy(self.states)
        st[0]["years"]["gdp"] = 2023
        self.assertTrue(fails(run(st), "NBS years"))
        r = run(self.states)
        self.assertTrue(any(lvl == "PASS" and "NBS years" in m for lvl, m in r.lines))
        self.assertTrue(any(lvl == "PASS" and "NBS tourism" in m and "0 of 31" in m for lvl, m in r.lines))

    def test_zero_not_in_csv_fails(self):
        st = copy.deepcopy(self.states)
        st[0]["colleges"] = 0
        self.assertTrue(fails(run(st), "0 where the CSV does not say 0"))

    def test_sector_sum_outside_rounding_fails(self):
        st = copy.deepcopy(self.states)
        st[0]["gdp"] += int(1e8)  # +1 亿元 against the sectors; the CSV check fails too, the sum check must as well
        self.assertTrue(fails(run(st), "NBS sector sums"))
        st = copy.deepcopy(self.states)
        st[0]["jobs"]["primary"] += 20000  # +2 万人
        self.assertTrue(fails(run(st), "NBS sector sums"))

    def test_sector_sum_within_rounding_passes_the_sum_check(self):
        st = copy.deepcopy(self.states)
        st[0]["gdp"] += int(0.2e8)  # +0.2 亿元: inside the 0.3 亿元 tolerance
        self.assertFalse(fails(run(st), "NBS sector sums"))

    def test_names_must_match_one_to_one(self):
        with tempfile.TemporaryDirectory() as d:
            src = nbs.CSV_PATH
            dst = Path(d) / "renamed.csv"
            with open(src, newline="", encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))
            rows[1][0] = rows[1][0] + "X"
            with open(dst, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows(rows)
            self.assertTrue(fails(run(self.states, dst), "NBS names"))

    def test_null_regions_must_stay_null(self):
        st = copy.deepcopy(self.states)
        st[-1]["population"] = 680000
        self.assertTrue(fails(run(st), "must be null"))


if __name__ == "__main__":
    unittest.main()
