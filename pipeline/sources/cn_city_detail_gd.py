"""Guangdong's 21 prefecture-level cities: city-wide tables and county-level (县、市、区) tables of 《广东统计年鉴2025》.

Two local files, byte-for-byte copies of the researcher's V24A delivery (every cell re-read against the yearbook disc, 0
mismatches; `incoming/v24a-bundle/verify/VERIFY.md`): `data/manual/web_city_more_gd_v24a.csv` (1,794 rows: 21 cities, 24
tables, 2024 figures) and `data/manual/web_county_gd_v24a.csv` (3,904 rows: 122 counties, tables 23-1 to 23-14, 2024).
Nothing here downloads.

Rules kept here:
* Every figure is the 2024 column; a row of another year makes reading fail. A figure is kept as the cell's text (digits
  exactly as printed) and as a number; the builder shows the text's own decimals.
* A blank cell (city file: always with a 备注 saying the table prints nothing there), `原表无` (county file) and the one
  printed `…` are None, never 0. A cell that is none of these and not a number makes reading fail.
* Nothing is computed: no shares, sums or per-person values. The county tables print no 全省 or city subtotal row, so no
  county sum is checked. The yearbook says Shenzhen and Zhanjiang county figures do not add to the city (表23-10 note).
* 东莞 and 中山 have no counties (no row in any county table); they get no county block.
"""

from __future__ import annotations

import csv
import re
from decimal import Decimal, InvalidOperation

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo
from .cn_city_detail import _local_file

CITY_REL = "data/manual/web_city_more_gd_v24a.csv"
COUNTY_REL = "data/manual/web_county_gd_v24a.csv"
CITY_PATH, COUNTY_PATH = ROOT / CITY_REL, ROOT / COUNTY_REL

BOOK = "《广东统计年鉴2025》"
YEAR = 2024
N_CITIES, N_CITY_ROWS = 21, 1794
N_COUNTIES, N_COUNTY_ROWS = 122, 3904
CITY_HEADER = ["地级代码", "城市", "指标", "数值", "单位", "数据年份", "表号", "表题原文", "表注原文", "备注"]
COUNTY_HEADER = ["县级代码", "所属地级市", "县区名称", "指标", "数值", "单位", "数据年份", "表号", "表题原文", "表注原文"]
NO_VALUE = "原表无"  # the county file's text for a cell the table leaves blank
PRINTED_DOTS = "…"  # printed in the table where a figure is not available (江海区 禽肉产量)
TABLE_NO = re.compile(r"^\d{1,2}-\d{1,2}$")


def _csv(path, header):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.reader(f)
        if next(rd) != header:
            raise ValueError(f"{path.name}: unexpected header")
        return [dict(zip(header, r)) for r in rd if r]


def _cell(text: str, what: str):
    """(text, value): a number as printed, or (None, None) for a blank, 原表无 or … cell; anything else is an error."""
    t = text.strip()
    if t in ("", NO_VALUE, PRINTED_DOTS):
        return None, None
    try:
        v = Decimal(t)
    except InvalidOperation:
        raise ValueError(f"{what}: {t!r} is not a number") from None
    if not v.is_finite():
        raise ValueError(f"{what}: {t!r} is not a finite number")
    return t, float(v)


def read_cities() -> dict[str, dict]:
    """{prefecture code: {name, rows: [{table_no, indicator, text, value, unit, year, title, note, remark}]}}, file order."""
    rows = _csv(CITY_PATH, CITY_HEADER)
    if len(rows) != N_CITY_ROWS:
        raise ValueError(f"{CITY_REL}: expected {N_CITY_ROWS} rows, got {len(rows)}")
    out: dict[str, dict] = {}
    seen = set()
    for r in rows:
        code, name = r["地级代码"].strip(), r["城市"].strip()
        what = f"{CITY_REL}: {name} {r['表号']} {r['指标']}"
        if not re.fullmatch(r"44\d{2}00", code):
            raise ValueError(f"{what}: {code!r} is not a Guangdong prefecture code")
        if int(r["数据年份"]) != YEAR:
            raise ValueError(f"{what}: year {r['数据年份']}, expected {YEAR}")
        if not TABLE_NO.match(r["表号"].strip()) or not r["单位"].strip() or not r["表题原文"].strip():
            raise ValueError(f"{what}: table number, unit or title missing")
        key = (code, r["表号"], r["指标"])
        if key in seen:
            raise ValueError(f"{what}: the same cell twice")
        seen.add(key)
        text, value = _cell(r["数值"], what)
        if text is None and not r["备注"].strip():
            raise ValueError(f"{what}: a blank cell must carry a 备注")
        c = out.setdefault(code, {"name": name, "rows": []})
        if c["name"] != name:
            raise ValueError(f"{what}: {code} is named {c['name']} and {name}")
        c["rows"].append({"table_no": r["表号"].strip(), "indicator": r["指标"].strip(), "text": text, "value": value,
                          "unit": r["单位"].strip(), "year": YEAR, "title": r["表题原文"].strip(),
                          "note": r["表注原文"].strip(), "remark": r["备注"].strip()})
    if len(out) != N_CITIES:
        raise ValueError(f"{CITY_REL}: expected {N_CITIES} cities, got {len(out)}")
    return out


def read_counties(cities: dict[str, dict]) -> dict[str, dict]:
    """{prefecture code: {columns: [{table_no, indicator, unit, year, title, note}], counties: [{code, name, cells}]}}.

    `cells` maps (table_no, indicator) to (text, value); a city with no county row is absent. Counties are in the order of
    table 23-1; every county has every column (a blank is (None, None))."""
    rows = _csv(COUNTY_PATH, COUNTY_HEADER)
    if len(rows) != N_COUNTY_ROWS:
        raise ValueError(f"{COUNTY_REL}: expected {N_COUNTY_ROWS} rows, got {len(rows)}")
    code_of = {c["name"]: code for code, c in cities.items()}
    out: dict[str, dict] = {}
    seen = set()
    for r in rows:
        name = r["县区名称"].strip()
        what = f"{COUNTY_REL}: {r['所属地级市']} {name} {r['表号']} {r['指标']}"
        pref = code_of.get(r["所属地级市"].strip())
        code = r["县级代码"].strip()
        if pref is None:
            raise ValueError(f"{what}: the city is not in {CITY_REL}")
        if not re.fullmatch(r"44\d{4}", code) or code[:4] != pref[:4]:
            raise ValueError(f"{what}: county code {code} does not belong to {pref}")
        if int(r["数据年份"]) != YEAR:
            raise ValueError(f"{what}: year {r['数据年份']}, expected {YEAR}")
        if not TABLE_NO.match(r["表号"].strip()) or not r["单位"].strip():
            raise ValueError(f"{what}: table number or unit missing")
        key = (code, r["表号"], r["指标"])
        if key in seen:
            raise ValueError(f"{what}: the same cell twice")
        seen.add(key)
        text, value = _cell(r["数值"], what)
        col = (r["表号"].strip(), r["指标"].strip())
        p = out.setdefault(pref, {"columns": {}, "counties": {}})
        meta = {"table_no": col[0], "indicator": col[1], "unit": r["单位"].strip(), "year": YEAR,
                "title": r["表题原文"].strip(), "note": r["表注原文"].strip()}
        if p["columns"].setdefault(col, meta) != meta:
            raise ValueError(f"{what}: the column's unit, title or note differs between rows")
        cty = p["counties"].setdefault(code, {"code": code, "name": name, "cells": {}})
        if cty["name"] != name:
            raise ValueError(f"{what}: {code} is named {cty['name']} and {name}")
        cty["cells"][col] = (text, value)
    n_counties = sum(len(p["counties"]) for p in out.values())
    if n_counties != N_COUNTIES:
        raise ValueError(f"{COUNTY_REL}: expected {N_COUNTIES} counties, got {n_counties}")
    final = {}
    for pref, p in out.items():
        cols = list(p["columns"])
        for c in p["counties"].values():
            if set(c["cells"]) != set(cols):
                raise ValueError(f"{COUNTY_REL}: {c['name']} lacks some of the {len(cols)} columns")
        final[pref] = {"columns": list(p["columns"].values()), "counties": list(p["counties"].values())}
    return final


class GuangdongCityDetail2024(Source):
    info = SourceInfo(
        id="gd_city_detail_2024",
        title="广东省 21 个地级市的主要指标，及 122 个县（市、区）的 2024 年经济数字",
        publisher="广东省统计局",
        homepage="http://stats.gd.gov.cn/gdtjnj/content/post_4810393.html",
        license="版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。",
        description="《广东统计年鉴2025》的各市表（财政、消费、投资、进出口、工业、人口、收入、教育、卫生、交通、科技、农业、金融等 24 张表的 2024 年数）"
        "和分县（市、区）表 23-1 至 23-14（地区生产总值、三次产业、人均生产总值、农林牧渔业、粮食与主要农产品、规模以上工业、房地产、社会消费品零售总额、"
        "财政收支、城乡居民收入，2024 年）。数字为光盘 html 表的逐格转录，数值已与《广东统计年鉴2025》光盘原表逐格核对。空格、「原表无」和印成「…」的格子是无数据，不当作 0。"
        "东莞、中山没有县级表；县级表没有全省或各市小计行，各县数之和未与全市比较。",
        used_for=["城市详情（广东分区）"],
    )

    def fetch(self, force=False):
        for path, rel in ((CITY_PATH, CITY_REL), (COUNTY_PATH, COUNTY_REL)):
            if not path.exists():
                raise FileNotFoundError(f"{rel} is missing; it is a local transcription and cannot be downloaded")

    def local_files(self) -> list[dict]:
        return [_local_file(p, r) for p, r in ((CITY_PATH, CITY_REL), (COUNTY_PATH, COUNTY_REL))]

    def process(self):
        cities = read_cities()
        counties = read_counties(cities)
        # interim data is JSON: tuples become lists, so a county's cells are stored as a list of [table, indicator, text, value]
        return {"vintage": f"{BOOK}（研究员批次 V24A）", "cities": {code: {
            "name": c["name"], "rows": c["rows"],
            "counties": None if code not in counties else {
                "columns": counties[code]["columns"],
                "rows": [{"code": k["code"], "name": k["name"],
                          "cells": [[t, i, *cell] for (t, i), cell in k["cells"].items()]} for k in counties[code]["counties"]]}}
            for code, c in cities.items()}}
