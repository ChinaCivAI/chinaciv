"""Beijing's district-level detail (the researcher's batch V11), read from three local CSV transcriptions.

`data/manual/qwen_bj_districts_v11.csv` (16 districts), `qwen_bj_city_v11.csv` (51 city-wide indicators) and
`qwen_bj_history_v11.csv` (31 population points) are byte-for-byte copies of the files `bj_districts.csv`, `bj_city.csv` and
`bj_history.csv` that came back from Qwen. The numbers come from the 北京统计年鉴 2024 (tables 1-1, 1-3, 3-1, 3-2, 3-4,
3-5; image tables, transcribed by the researcher) and the 北京市第七次全国人口普查公报（第二号）. Nothing here downloads.

Same rules as `cn_city_detail.py` (Shanghai), with these differences:
* The history file has its header row FIRST and holds two kinds of rows: the seven census moments (表3-1) and the year-end
  figures of 2000 to 2023 (表3-2). The years 2000, 2010 and 2020 occur in both. The two are kept apart as the file's 口径
  column says and are never merged into one series; every figure keeps its unit (万人, as printed).
* The districts file has five columns the yearbook has no table for (GDP, budget revenue, retail, income, area). They are
  empty. If one is ever filled, reading fails until the builder has a column and a source line for it.
* The file's own 数据来源 and 未取到项说明 cells name the researcher's working folder; they are never read into the page.
* A blank cell is None, never 0. Five cells differ from the delivered files after a re-read of the yearbook images
  (incoming/v11-bundle/VERIFY-beijing.md): 乡村人口 of 东城, 西城 and 石景山 is blank in table 3-4 (delivered as 0.0);
  建筑业总产值 is 14318.5 (delivered 4021.1, the row of another indicator); 地区货物进出口总值 5187.5 is in 亿美元 (delivered 亿元).
"""

from __future__ import annotations

import csv
import re
from decimal import Decimal

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo
from .cn_city_detail import SEE_TABLE, _local_file, _num, read_rows  # the Shanghai module's own helpers

DISTRICTS_REL = "data/manual/qwen_bj_districts_v11.csv"
INDICATORS_REL = "data/manual/qwen_bj_city_v11.csv"
HISTORY_REL = "data/manual/qwen_bj_history_v11.csv"
DISTRICTS_PATH, INDICATORS_PATH, HISTORY_PATH = (ROOT / p for p in (DISTRICTS_REL, INDICATORS_REL, HISTORY_REL))

N_DISTRICTS = 16
# Totals of the source tables (their 全市 rows and the census bulletin, as the researcher records them; V11 notes 1.2). The
# 16 districts must add to each of them exactly, or reading fails.
POP_2020_TOTAL = 21_893_095
TOTALS = {"pop2023_wan": 2185.8, "births": 122_935, "deaths": 133_999, "subdistricts": 165, "towns": 143, "townships": 35}

DISTRICT_COLS = {
    "code": "行政区划代码", "name": "区名", "pop2023_wan": "2023年末常住人口_万人", "migrants_wan": "外来常住人口_万人",
    "urban_wan": "城镇人口_万人", "rural_wan": "乡村人口_万人", "density": "人口密度_人每平方公里", "births": "出生人数_人",
    "deaths": "死亡人数_人", "subdistricts": "街道办事处数", "towns": "建制镇数", "townships": "建制乡数",
    "pop2020": "七普常住人口_2020_人",
}
INT_KEYS = {"pop2020", "density", "births", "deaths", "subdistricts", "towns", "townships"}
# Columns the file carries for tables the yearbook does not have; all blank today.
NOT_AVAILABLE = ["2023年地区生产总值_亿元", "2023年一般公共预算收入_亿元", "2023年社会消费品零售总额_亿元", "居民人均可支配收入_元",
                 "行政区域面积_平方公里"]
NOTE_COLS = ["数据来源", "未取到项说明"]
INDICATOR_HEADER = ["指标名", "数值", "单位", "年份", "表号", "来源"]
HISTORY_HEADER = ["年份", "常住人口", "单位", "口径", "来源与说明"]
CENSUS_YEARS = [1953, 1964, 1982, 1990, 2000, 2010, 2020]
YEAR_END_FIRST, YEAR_END_LAST = 2000, 2023
UNITS = ("万人",)
YEAR_END = "年末常住人口"  # the 口径 cell of a year-end row; a census row's starts with 第 and holds 全国人口普查
PER_PREV_YEAR = "上年=100"  # an index row has no unit; its name says what it is


def read_districts() -> list[dict]:
    with open(DISTRICTS_PATH, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        want = [*DISTRICT_COLS.values(), *NOT_AVAILABLE, *NOTE_COLS]
        missing = [c for c in want if c not in (rd.fieldnames or [])]
        if missing:
            raise ValueError(f"{DISTRICTS_REL}: columns missing: {missing}")
        rows = list(rd)
    if len(rows) != N_DISTRICTS:
        raise ValueError(f"{DISTRICTS_REL}: expected {N_DISTRICTS} rows, got {len(rows)}")
    out = []
    for r in rows:
        filled = [c for c in NOT_AVAILABLE if r[c].strip()]
        if filled:
            raise ValueError(f"{DISTRICTS_REL}: {r['区名']}: {filled} now hold figures; add a column and a source line for them")
        d = {k: (r[c].strip() if k in ("code", "name") else _num(r[c], k in INT_KEYS)) for k, c in DISTRICT_COLS.items()}
        for k in ("code", "name", "pop2020", "pop2023_wan"):
            if d[k] in (None, ""):
                raise ValueError(f"{DISTRICTS_REL}: {d['name'] or r}: required cell {k} is blank")
        out.append(d)
    if sum(d["pop2020"] for d in out) != POP_2020_TOTAL:
        raise ValueError(f"{DISTRICTS_REL}: the 16 census populations do not add to {POP_2020_TOTAL}")
    for k, want_total in TOTALS.items():
        got = sum(d[k] or 0 for d in out)
        if round(got, 1) != want_total:
            raise ValueError(f"{DISTRICTS_REL}: the 16 values of {k} add to {got}, the table says {want_total}")
    return out


def read_indicators() -> tuple[list[dict], list[str]]:
    rows = read_rows(INDICATORS_PATH, INDICATOR_HEADER)[1:]
    out, skipped = [], []
    for name, text, unit, year, table, src in (tuple(c.strip() for c in r) for r in rows):
        if text == SEE_TABLE or not text:
            skipped.append(name)
            continue
        m = re.match(r"表\d+-\d+", table)
        if not (m and (unit or PER_PREV_YEAR in name) and year and src):
            raise ValueError(f"{INDICATORS_REL}: {name}: table number, unit, year or source missing")
        out.append({"name": name, "label": name.replace("_", "：", 1), "text": text, "value": _num(text), "unit": unit,
                    "year": int(year), "table_no": m.group(0), "table": table, "source": src})
    return out, skipped


def read_history() -> list[dict]:
    """The file's rows in the file's order: the census rows, then the year-end rows. Never one merged series: 2000, 2010 and
    2020 occur in both kinds, and each kind must be one ascending run of its own."""
    rows = read_rows(HISTORY_PATH, HISTORY_HEADER)[1:]
    out = []
    for year, pop, unit, basis, _note in (tuple(c.strip() for c in r) for r in rows):
        if not pop:
            raise ValueError(f"{HISTORY_REL}: {year}: population is blank")
        if unit not in UNITS:
            raise ValueError(f"{HISTORY_REL}: {year}: unit {unit!r} is not one of {UNITS}")
        census = basis.startswith("第") and "全国人口普查" in basis
        if not census and basis != YEAR_END:
            raise ValueError(f"{HISTORY_REL}: {year}: 口径 {basis!r} is neither a census nor {YEAR_END}")
        # the stated unit is kept (万人 as printed); the text is the cell as written ("1538.0" keeps its decimal)
        out.append({"year": int(year), "value": float(Decimal(pop)), "text": pop, "unit": unit, "basis": basis,
                    "census": census, "status": ""})
    census_years = [h["year"] for h in out if h["census"]]
    end_years = [h["year"] for h in out if not h["census"]]
    if census_years != CENSUS_YEARS:
        raise ValueError(f"{HISTORY_REL}: census years are {census_years}, expected {CENSUS_YEARS}")
    if end_years != list(range(YEAR_END_FIRST, YEAR_END_LAST + 1)):
        raise ValueError(f"{HISTORY_REL}: year-end years are not {YEAR_END_FIRST}-{YEAR_END_LAST} in one run: {end_years}")
    if [h["census"] for h in out] != [True] * len(census_years) + [False] * len(end_years):
        raise ValueError(f"{HISTORY_REL}: the census rows must come first, then the year-end rows")
    return out


class BeijingDistrictDetail2024(Source):
    info = SourceInfo(
        id="bj_district_detail_2024",
        title="北京市各区常住人口、人口密度、出生与死亡人数、街镇乡数；全市主要指标；历次人口普查与年末常住人口",
        publisher="北京市统计局；北京市民政局；北京市第七次全国人口普查领导小组办公室",
        homepage="https://nj.tjj.beijing.gov.cn/nj/main/2024-tjnj/zk/left.htm",
        license="版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。",
        description="16 个区的七普常住人口（合计 21,893,095，与全市一致）、2023 年末常住人口、外来常住人口、城镇与乡村人口、"
        "人口密度、出生与死亡人数、街道、镇、乡数（北京统计年鉴 2024 表 3-4、3-5、1-1）；全市年鉴指标（表 1-3）；"
        "七次人口普查人口（表 3-1）与 2000 至 2023 年年末常住人口（表 3-2），两种口径分开列出。年鉴表为图片，由研究员转录，"
        "各列合计与原表全市行逐项相等；《北京统计年鉴 2024》没有分区的地区生产总值、财政收入、社会消费品零售总额、居民收入和面积表，"
        "这些列为空，页面不显示。空格是无数据，不当作 0。区界线、坐标本轮没有。",
        used_for=["城市详情（北京分区）"],
    )

    def fetch(self, force=False):
        for path, rel in ((DISTRICTS_PATH, DISTRICTS_REL), (INDICATORS_PATH, INDICATORS_REL), (HISTORY_PATH, HISTORY_REL)):
            if not path.exists():
                raise FileNotFoundError(f"{rel} is missing; it is a local transcription and cannot be downloaded")

    def local_files(self) -> list[dict]:
        return [_local_file(p, r) for p, r in ((DISTRICTS_PATH, DISTRICTS_REL), (INDICATORS_PATH, INDICATORS_REL),
                                                (HISTORY_PATH, HISTORY_REL))]

    def process(self):
        indicators, skipped = read_indicators()
        return {"vintage": "北京统计年鉴 2024；北京市七普公报（研究员批次 V11）", "districts": read_districts(),
                "indicators": indicators, "indicators_skipped": skipped, "history": read_history()}
