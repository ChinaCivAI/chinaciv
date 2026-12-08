"""Shanghai's district-level detail (the researcher's batch V10), read from three local CSV transcriptions.

`data/manual/qwen_sh_districts_v10.csv` (16 districts), `qwen_sh_city_v11.csv` (33 city-wide indicators; V11 added the two
R&D rows that V10 had skipped) and `qwen_sh_history_v10.csv` (28 population points, 1953-2023; its header row is the LAST
line) are byte-for-byte copies of the files `sh_districts.csv`, `sh_city.csv` and `sh_history.csv` that came back from
Qwen (V11 delivered the districts and history files again, unchanged). The numbers come from the 2020 census bulletin, the 上海统计年鉴 2024, the
Civil Affairs bureau's list of streets and towns, and three districts' own 2023 statistical bulletins. Nothing here
downloads. (The V7 files, and the V10 city file, are kept in data/manual/superseded/.)

Rules kept here:
* A blank cell is None, never 0. An indicator row whose value is "见原表" is skipped (no number was taken). Units are
  never converted: a history point keeps the unit its row states (人 for the 2000/2010/2020 censuses and for 2023, 万人
  for the other years).
* The four age shares are the compiler's own calculation from yearbook table 2.12 head counts; they are carried as
  derived and labelled as such by the builder.
* 徐汇's GDP (2853.58) comes from a district-government web article, not a statistical bulletin. It is checked to be in
  the file and then held back: the served value is None.
* Budget revenue (V10) is the 区级 figure of yearbook table 4.3 for all 16 districts, so the districts are comparable
  with each other; the 16 add to 4458.78, the table's own total row says 4458.77 (rounding, recorded as such).
  The V7 bulletin figure for 黄浦 (803.80, 全口径) is no longer in the file.
* The history rows' free-text evidence notes name the researcher's local files; they are never copied to the page: only
  a short status word (already checked / settled / taken from the table) is kept.
"""

from __future__ import annotations

import csv
import hashlib
import re
from decimal import Decimal

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo

DISTRICTS_REL = "data/manual/qwen_sh_districts_v10.csv"
INDICATORS_REL = "data/manual/qwen_sh_city_v11.csv"
HISTORY_REL = "data/manual/qwen_sh_history_v10.csv"
DISTRICTS_PATH, INDICATORS_PATH, HISTORY_PATH = (ROOT / p for p in (DISTRICTS_REL, INDICATORS_REL, HISTORY_REL))

N_DISTRICTS = 16
POP_2020_TOTAL = 24_870_895  # the census total; the 16 districts add to it exactly
SEE_TABLE = "见原表"  # an indicator row whose value was not transcribed
HELD_BACK = {("徐汇区", "gdp")}  # (district, metric) held back from the page; see the module note
REVENUE_BASIS = "区级"  # every district's revenue cell cites yearbook table 4.3, 区级口径 (checked in read_districts)
REVENUE_TABLE_TOTAL = 4458.77  # the table's own total row, as the researcher records it (V10 notes 2.1); the 16 add to 4458.78

DISTRICT_COLS = {
    "code": "行政区划代码", "name": "区名", "pop2020": "七普常住人口_2020_人", "share2020": "七普占全市比重_2020_%",
    "share2010": "七普占全市比重_2010_%",
    "age0_14": "0-14岁人口占比_%（年鉴表2.12人数÷合计，整理者计算）", "age15_59": "15-59岁人口占比_%（同上，整理者计算）",
    "age60": "60岁及以上占比_%（同上，整理者计算）", "age65": "65岁及以上占比_%（同上，整理者计算）",
    "college_per100k": "每10万人大专及以上_人", "area_km2": "行政区域面积_平方公里", "subdistricts": "街道数", "towns": "镇数",
    "townships": "乡数", "gdp": "2023年地区生产总值_亿元", "revenue": "2023年一般公共预算收入_亿元",
    "industry": "2023年规模以上工业总产值_亿元", "retail": "2023年社会消费品零售总额_亿元",
    "pop2023_wan": "2023年末常住人口_万人", "migrants_wan": "外来常住人口_万人", "source": "数据来源",
}
INT_KEYS = {"pop2020", "college_per100k", "subdistricts", "towns", "townships"}
ECON_KEYS = ("gdp", "revenue", "industry", "retail")
# Markers each district's own source note must carry; the build fails if the researcher's file stops saying so.
SOURCE_MARKERS = ("七普公报第二号表1", "表2.2", "表2.12", "表2.13", "表4.3", "区级口径")
INDICATOR_HEADER = ["指标名", "数值", "单位", "年份", "表号", "来源"]
HISTORY_HEADER = ["年份", "常住人口_人", "单位", "普查/口径", "证据状态与来源"]
HISTORY_FIRST, HISTORY_LAST = 1953, 2023
UNITS = ("人", "万人")


def _num(cell: str, as_int: bool = False):
    """A cell as a number; blank is None. Whole numbers in INT columns become int, everything else float."""
    cell = cell.strip()
    if not cell:
        return None
    d = Decimal(cell)  # raises on anything that is not a number
    return int(d) if as_int else float(d)


def _local_file(path, rel) -> dict:
    data = path.read_bytes()
    return {"file": rel, "url": rel, "retrieved": None, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "local": True}


def read_rows(path, header=None):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    if header is not None and rows[0] != header:
        raise ValueError(f"{path.name}: unexpected header {rows[0]}")
    return rows


def read_districts() -> list[dict]:
    with open(DISTRICTS_PATH, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        missing = [c for c in DISTRICT_COLS.values() if c not in (rd.fieldnames or [])]
        if missing:
            raise ValueError(f"{DISTRICTS_REL}: columns missing: {missing}")
        rows = list(rd)
    if len(rows) != N_DISTRICTS:
        raise ValueError(f"{DISTRICTS_REL}: expected {N_DISTRICTS} rows, got {len(rows)}")
    out = []
    for r in rows:
        d = {k: (r[c].strip() if k in ("code", "name", "source") else _num(r[c], k in INT_KEYS))
             for k, c in DISTRICT_COLS.items()}
        for k in ("code", "name", "pop2020", "area_km2", "pop2023_wan"):
            if d[k] in (None, ""):
                raise ValueError(f"{DISTRICTS_REL}: {d['name'] or r}: required cell {k} is blank")
        for m in SOURCE_MARKERS:
            if m not in d["source"]:
                raise ValueError(f"{DISTRICTS_REL}: {d['name']}: the source note no longer cites {m!r}")
        if d["revenue"] is None:
            raise ValueError(f"{DISTRICTS_REL}: {d['name']}: revenue is blank; V10 has all 16")
        d["revenue_basis"] = REVENUE_BASIS
        out.append(d)
    if sum(d["pop2020"] for d in out) != POP_2020_TOTAL:
        raise ValueError(f"{DISTRICTS_REL}: the 16 census populations do not add to {POP_2020_TOTAL}")
    if abs(sum(d["revenue"] for d in out) - REVENUE_TABLE_TOTAL) > 0.02:
        raise ValueError(f"{DISTRICTS_REL}: the 16 revenues do not add to the table total {REVENUE_TABLE_TOTAL}")
    for d in out:
        for name, key in HELD_BACK:
            if d["name"] == name:
                if d[key] is None:
                    raise ValueError(f"{DISTRICTS_REL}: {name} {key} is held back but the file no longer has it")
                d[f"{key}_held_back"] = True
                d[key] = None
    return out


def read_indicators() -> tuple[list[dict], list[str]]:
    rows = read_rows(INDICATORS_PATH, INDICATOR_HEADER)[1:]
    out, skipped = [], []
    for name, text, unit, year, table, src in (tuple(c.strip() for c in r) for r in rows):
        if text == SEE_TABLE:
            skipped.append(name)
            continue
        m = re.match(r"表\d+\.\d+", table)
        if not (m and unit and year and src):
            raise ValueError(f"{INDICATORS_REL}: {name}: table number, unit, year or source missing")
        out.append({"name": name, "label": name.replace("_", "：", 1), "text": text, "value": _num(text), "unit": unit,
                    "year": int(year), "table_no": m.group(0), "table": table, "source": src})
    return out, skipped


def read_history() -> list[dict]:
    """One row per year. The file's header row is its last line, so it is found, not assumed to be first."""
    rows = read_rows(HISTORY_PATH)
    if HISTORY_HEADER in rows:
        rows.remove(HISTORY_HEADER)
    else:
        raise ValueError(f"{HISTORY_REL}: header row {HISTORY_HEADER} not found")
    out = []
    for year, pop, unit, basis, note in (tuple(c.strip() for c in r) for r in rows):
        if not pop:
            raise ValueError(f"{HISTORY_REL}: {year}: population is blank")
        if unit not in UNITS:
            raise ValueError(f"{HISTORY_REL}: {year}: unit {unit!r} is not one of {UNITS}")
        census = "人口普查" in basis
        # the stated unit is kept: a census count is a whole number of 人, a yearbook year-end figure is in 万人 as printed
        value = int(Decimal(pop)) if unit == "人" else float(Decimal(pop))
        status = note.split("：", 1)[0] if "：" in note else ""
        out.append({"year": int(year), "value": value, "text": pop, "unit": unit, "basis": basis, "census": census,
                    "status": status})
    years = [h["year"] for h in out]
    if years != sorted(set(years)) or years[0] != HISTORY_FIRST or years[-1] != HISTORY_LAST:
        raise ValueError(f"{HISTORY_REL}: years are not one ascending run {HISTORY_FIRST}-{HISTORY_LAST}: {years}")
    return out


class ShanghaiDistrictDetail2024(Source):
    info = SourceInfo(
        id="sh_district_detail_2024",
        title="上海市各区人口、面积、年龄构成、学历与 2023 年部分区经济指标；全市主要指标；历次人口普查人口",
        publisher="上海市统计局；上海市民政局；上海市黄浦区、浦东新区、静安区人民政府",
        homepage="https://tjj.sh.gov.cn/tjnj/2024tjnj/index.html",
        license="版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。",
        description="16 个区的七普常住人口（合计 24,870,895，与全市一致）、面积、街道和镇数、2023 年末常住人口、外来常住人口、"
        "2023 年区级一般公共预算收入（年鉴表 4.3）、每 10 万人大专及以上人数，以及按年鉴表 2.12 人数推算的年龄构成；"
        "黄浦、浦东、静安三个区 2023 年的统计公报数字（徐汇的地区生产总值来自区政府网站文章，不是统计公报，已留空）；"
        "全市年鉴指标；1953 至 2023 年常住人口（普查数与年末常住人口分开标注）。"
        "由研究员转录，结果合计与年鉴全市数逐项相等。空格是无数据，不当作 0。区界线、坐标本轮没有。",
        used_for=["城市详情（上海分区）"],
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
        return {"vintage": "上海统计年鉴 2024；七普公报；黄浦、浦东、静安 2023 年统计公报（研究员批次 V10）",
                "districts": read_districts(), "indicators": indicators, "indicators_skipped": skipped,
                "history": read_history()}
