"""Province history: four yearbook series per province, year by year, written to `web/data/province_history.json`.

Source: `data/manual/web_province_history_v1.csv`, 10,323 rows read cell by cell from the images of the 《中国统计年鉴》
volumes 2014-2025 (the delivered file `incoming/web-v5/province-history/province_history.csv`, copied unchanged). Four
indicators for the 31 provinces, one row per (indicator, year, province, volume):

  population   分地区年末人口数        万人  2002-2024  (volumes print different values for some years: the bureau revised the series)
  urban_share  分地区年末城镇人口比重  %    2005-2024
  gdp          地区生产总值            亿元  2009-2024
  income       分地区居民人均可支配收入 元    2013-2024

The one rule: for each (province, indicator, year) the row of the LARGEST 年鉴卷 that prints that year is kept, with its
value string exactly as printed ("1423", "86.5", "48458.0" stay so). Volumes are never blended and the other volumes are
not kept in the web file. Nothing is computed from the values: no growth rate, no sum, no rank. A year an indicator does
not cover is simply absent from its series (the page prints a dash, never 0).

The table number, table title, original-table link and 备注 are the same for every province of one (indicator, volume), so
the file carries them once, in `volumes`, for the volumes that were chosen at least once; a point carries its year, value
and volume only. The map's province record (`states.json`) is not touched: the file is about 100 kB and is read only when a
province panel opens. Taiwan, Hong Kong and Macau are not in the CSV and have no entry.

2025 bulletin row (18 provinces): `data/manual/web_province_bulletin_2025.csv` (the verified file, copied unchanged) holds the
2025 figures of 18 provinces from each province's own 2025 statistical bulletin, for the same four indicators (the columns
年末常住人口_万人, 城镇化率_%, 地区生产总值_亿元, 居民人均可支配收入_元; the other columns are ignored). A bulletin point is added only
for a (province, indicator, year) that no yearbook volume prints: the yearbook always wins. An empty cell is no point. A bulletin
point is {year: 2025, value, bulletin: true} with no volume; the province's source is in the top-level `bulletins`. Values stay
the printed strings; nothing is computed or filled from elsewhere. `indicators.*.last` stays the yearbook's last year (2024).

Two more series, grain and R&D, are not yearbook series and sit apart from `indicators` (so `indicators.*.last` stays 2024):

  grain  粮食总产量  万吨  2018-2025   each year from its own 国家统计局 notice (title and link in `extra.grain.sources`)
  rd     研发经费    亿元  2014-2025   each year from that year's 《全国科技经费投入统计公报》 (`extra.rd.sources`)

Sources (copies kept under data/manual/, the delivered files named here only):
  grain 2014-2023  `web_province_grain_history_v1.csv` = incoming/web-v8/grain-history/province_grain_history.csv, unchanged; only
                   2018-2023 are served. The 2018 notice says the 2017 data were revised after the third agricultural census and the
                   revised province figures are not printed, so the 2014-2017 notice figures do not compare with 2018 on: they are
                   read and checked but never served (the page says so). The 全国总计 rows are ignored.
  grain 2024       `web_province_grain_2024.csv` = the 2024 grain rows of incoming/web-v7/grain-rd-2024/grain_rd.csv (value, notice title, link).
  grain 2025       `nbs_provinces_2024.csv` column 粮食总产量_2025_万吨 (the notice's title and link are constants below).
  R&D 2016-2025    `province_rd_history_v23.csv` = incoming/v23-bundle/province_rd_history.csv, unchanged; only the R&D经费_亿元 column is
                   read (the 投入强度 column is never served: later bulletins revise it, and the one 修订 row, a 2015 national figure, is
                   ignored); the 发布日期 column is not used anywhere (six of its dates are wrong); bulletins are cited by title.
  R&D 2015         `web_province_rd_2015.csv`: 附表2 of the 2015 bulletin read a second time from incoming/v23-bundle/refs/v23/rd2015.doc
                   (textutil), 31 of 31 values equal to the first reader's incoming/v23-bundle/verify/rd_2014_2015_found.csv. No official
                   address of that .doc is on file, so the 2015 source is cited by title without a link.
  R&D 2014         `web_province_rd_2014.csv` = the 2014 rows of incoming/v24b-bundle/unz/province_rd_2014_2015.csv (31 of 31 re-read against
                   附表2 of the 2014 bulletin, 国家统计局 科学技术部 财政部, 2015年11月23日); same columns as the 2016-2025 file, the link is the bulletin's PDF.
Values are the printed strings; nothing is rounded, converted or computed; an absent cell stays absent (a dash on the page). The 2025 grain
and the 2025 and 2024 R&D values equal their cells in `nbs_provinces_2024.csv` (columns 粮食总产量_2025_万吨, R&D经费_2025_亿元,
R&D经费_2024_亿元; `check()` and the build both assert it).

File shape:
  {version, indicators: {key: {name, label, unit, first, last}},
   volumes: {key: {"2025": {table, title, url, note}}},
   provinces: {"110000": {name, series: {key: [{year, value, volume} | {year, value, bulletin: true}, ...ascending by year]}}},
   bulletins: {"110000": {year: 2025, title, url, basis}},
   extra: {grain|rd: {name, label, unit, first, last, sources: {"2018": {title, url?}}}}}
and the two extra series sit in the same `series` object as {year, value} points (a point has no volume).
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from ..core.paths import ROOT, WEB_DATA
from ..core.store import load_interim, write_web

REL = "data/manual/web_province_history_v1.csv"
PATH = ROOT / REL
OUT = "province_history.json"
BULLETIN_REL = "data/manual/web_province_bulletin_2025.csv"
BULLETIN_PATH = ROOT / BULLETIN_REL

REQUIRES = ["natural_earth", "cn_province_history"]
PRODUCES = [OUT]

HEADER = ["省代码", "省名", "指标", "年份", "数值", "单位", "年鉴卷", "表号", "表题", "原表直链", "备注"]
N_ROWS, N_PROVINCES = 10323, 31
# key -> (name in the 指标 column, label, unit, first year, last year)
INDICATORS = {
    "population": ("分地区年末人口数", "年末人口", "万人", 2002, 2024),
    "urban_share": ("分地区年末城镇人口比重", "城镇人口比重", "%", 2005, 2024),
    "gdp": ("地区生产总值", "地区生产总值", "亿元", 2009, 2024),
    "income": ("分地区居民人均可支配收入", "居民人均可支配收入", "元", 2013, 2024),
}
KEY_OF = {v[0]: k for k, v in INDICATORS.items()}
BULLETIN_YEAR = 2025
BULLETIN_HEADER = ["地区", "数据年份", "地区生产总值_亿元", "第一产业_亿元", "第二产业_亿元", "第三产业_亿元", "人均地区生产总值_元", "年末常住人口_万人",
                   "城镇化率_%", "居民人均可支配收入_元", "城镇居民人均可支配收入_元", "农村居民人均可支配收入_元", "口径", "来源表", "原表直链", "本地文件"]
# indicator key -> column of the bulletin CSV (only these four are read)
BULLETIN_COLUMN = {"population": "年末常住人口_万人", "urban_share": "城镇化率_%", "gdp": "地区生产总值_亿元", "income": "居民人均可支配收入_元"}
# checked counts of the bulletin file
N_BULLETIN_PROVINCES = 22
N_BULLETIN_POINTS = 84
N_BULLETIN_BY_KEY = {"gdp": 22, "population": 21, "urban_share": 20, "income": 21}
VOLUMES = range(2014, 2026)

# --- grain and R&D (not yearbook series) ---
GRAIN_HISTORY_REL = "data/manual/web_province_grain_history_v1.csv"
GRAIN_2024_REL = "data/manual/web_province_grain_2024.csv"
RD_HISTORY_REL = "data/manual/province_rd_history_v23.csv"
RD_2015_REL = "data/manual/web_province_rd_2015.csv"
RD_2014_REL = "data/manual/web_province_rd_2014.csv"
NBS_REL = "data/manual/nbs_provinces_2024.csv"
# key -> (name, label as the rest of the site names it, unit, first year, last year)
EXTRA = {
    "grain": ("粮食总产量", "粮食总产量", "万吨", 2018, 2025),
    "rd": ("研发经费", "研发经费", "亿元", 2014, 2025),
}
GRAIN_SHOWN = range(2018, 2024)  # of the 2014-2023 notices; 2014-2017 are read and checked, never served
GRAIN_2025 = ("国家统计局关于2025年粮食产量数据的公告", "https://www.stats.gov.cn/sj/zxfb/202512/t20251212_1962049.html")
GRAIN_HEADER = ["地区", "行政区划代码", "数据年份", "播种面积", "播种面积单位", "总产量", "总产量单位", "单位面积产量", "单产单位", "公告标题", "发布日期",
                "原文直链", "表题原文", "表注原文", "两次读取一致", "备注"]
GRAIN_2024_HEADER = ["地区", "数据年份", "粮食总产量_万吨", "公告标题", "原文直链"]
RD_HEADER = ["地区", "行政区划代码", "数据年份", "R&D经费_亿元", "R&D经费投入强度_%", "公报标题", "发布日期", "原文直链", "附表表题原文", "栏目名原文",
             "表注原文", "口径"]
RD_2015_HEADER = ["地区", "数据年份", "R&D经费_亿元", "公报标题"]
# NBS columns that must equal the served cells: (series key, year) -> column
NBS_COLUMN = {("grain", 2025): "粮食总产量_2025_万吨", ("rd", 2025): "R&D经费_2025_亿元", ("rd", 2024): "R&D经费_2024_亿元"}
N_EXTRA_POINTS = {"grain": 31 * 8, "rd": 31 * 12}
NUMBER = re.compile(r"\d+(\.\d+)?")
FORBIDDEN = ("incoming/", "/Users/", "refs/", "qwen-agent")


def read_rows(path: Path = PATH) -> list[dict]:
    """The CSV as dicts keyed by the header, cells stripped of nothing (values are kept exactly); every cell is checked."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        table = [r for r in csv.reader(f) if r]
    if table[0] != HEADER:
        raise ValueError(f"{path.name}: expected header {HEADER}, got {table[0]}")
    rows = []
    for r in table[1:]:
        if len(r) != len(HEADER):
            raise ValueError(f"{path.name}: row {r[:4]} has {len(r)} cells, expected {len(HEADER)}")
        d = dict(zip(HEADER, r))
        if not re.fullmatch(r"\d{2}0000", d["省代码"]):
            raise ValueError(f"{path.name}: 省代码 {d['省代码']!r} is not a province code")
        key = KEY_OF.get(d["指标"])
        if key is None:
            raise ValueError(f"{path.name}: unknown 指标 {d['指标']!r}")
        if d["单位"] != INDICATORS[key][2]:
            raise ValueError(f"{path.name}: {d['指标']} has unit {d['单位']!r}, expected {INDICATORS[key][2]!r}")
        if not NUMBER.fullmatch(d["数值"]):
            raise ValueError(f"{path.name}: {d['省名']} {d['指标']} {d['年份']}: value {d['数值']!r} is not a printed number")
        if not (d["年份"].isdigit() and d["年鉴卷"].isdigit() and int(d["年鉴卷"]) in VOLUMES):
            raise ValueError(f"{path.name}: bad 年份 or 年鉴卷 in row {r[:7]}")
        if not d["原表直链"].startswith("https://") or not d["表号"]:
            raise ValueError(f"{path.name}: {d['省名']} {d['指标']} {d['年鉴卷']}: table number or link missing")
        rows.append(d)
    return rows


def read_bulletin_rows(path: Path = BULLETIN_PATH) -> list[dict]:
    """The bulletin CSV as dicts keyed by its header; the year, the four number cells and the link are checked."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        table = [r for r in csv.reader(f) if r]
    if table[0] != BULLETIN_HEADER:
        raise ValueError(f"{path.name}: expected header {BULLETIN_HEADER}, got {table[0]}")
    rows, names = [], set()
    for r in table[1:]:
        if len(r) != len(BULLETIN_HEADER):
            raise ValueError(f"{path.name}: row {r[:2]} has {len(r)} cells, expected {len(BULLETIN_HEADER)}")
        d = dict(zip(BULLETIN_HEADER, r))
        if d["数据年份"] != str(BULLETIN_YEAR):
            raise ValueError(f"{path.name}: {d['地区']} 数据年份 is {d['数据年份']!r}, expected {BULLETIN_YEAR}")
        for k, col in BULLETIN_COLUMN.items():
            if d[col] != "" and not NUMBER.fullmatch(d[col]):
                raise ValueError(f"{path.name}: {d['地区']} {col}: value {d[col]!r} is not a printed number")
        if not re.match(r"https?://", d["原表直链"]):
            raise ValueError(f"{path.name}: {d['地区']}: link {d['原表直链']!r} is not http(s)")
        if not d["来源表"] or not d["口径"]:
            raise ValueError(f"{path.name}: {d['地区']}: 来源表 or 口径 is empty")
        if d["地区"] in names:
            raise ValueError(f"{path.name}: {d['地区']} appears twice")
        names.add(d["地区"])
        rows.append(d)
    return rows


def add_bulletin(provinces: dict[str, dict], bulletin_rows: list[dict]) -> dict[str, dict]:
    """Add the bulletin points to `provinces` (in place) for each (province, indicator, year) no yearbook volume prints, and
    return {省代码: {year, title, url, basis}} for the provinces that got at least one point. An unknown 地区 is an error."""
    code_of = {p["name"]: c for c, p in provinces.items()}
    bulletins: dict[str, dict] = {}
    for d in bulletin_rows:
        code = code_of.get(d["地区"])
        if code is None:
            raise ValueError(f"bulletin file: {d['地区']!r} is not a province of the yearbook file")
        added = False
        for k, col in BULLETIN_COLUMN.items():
            if d[col] == "":
                continue
            series = provinces[code]["series"][k]
            if any(pt["year"] == BULLETIN_YEAR for pt in series):
                continue  # a yearbook volume prints it: the yearbook wins
            series.append({"year": BULLETIN_YEAR, "value": d[col], "bulletin": True})
            added = True
        if added:
            bulletins[code] = {"year": BULLETIN_YEAR, "title": d["来源表"], "url": d["原表直链"], "basis": d["口径"]}
    return bulletins


def select(rows: list[dict]) -> dict[str, dict]:
    """{省代码: {name, series: {key: [{year, value, volume}]}}} by the one rule: the largest 年鉴卷 that prints the year."""
    best: dict[tuple, dict] = {}
    seen: set[tuple] = set()
    for d in rows:
        cell = (d["省代码"], KEY_OF[d["指标"]], int(d["年份"]))
        full = (*cell, int(d["年鉴卷"]))
        if full in seen:
            raise ValueError(f"duplicate row for {full}")
        seen.add(full)
        if cell not in best or int(d["年鉴卷"]) > int(best[cell]["年鉴卷"]):
            best[cell] = d
    out: dict[str, dict] = {}
    for (code, key, year), d in sorted(best.items()):
        p = out.setdefault(code, {"name": d["省名"], "series": {k: [] for k in INDICATORS}})
        if p["name"] != d["省名"]:
            raise ValueError(f"{code}: two names {p['name']} and {d['省名']}")
        p["series"][key].append({"year": year, "value": d["数值"], "volume": int(d["年鉴卷"])})
    return out


def volume_meta(rows: list[dict], provinces: dict[str, dict]) -> dict[str, dict]:
    """{key: {volume: {table, title, url, note}}} for the volumes chosen at least once; one value per (indicator, volume)."""
    used = {(k, p_pt["volume"]) for p in provinces.values() for k, pts in p["series"].items() for p_pt in pts}
    meta: dict[tuple, tuple] = {}
    for d in rows:
        k, v = KEY_OF[d["指标"]], int(d["年鉴卷"])
        if (k, v) not in used:
            continue
        one = (d["表号"], d["表题"], d["原表直链"], d["备注"])
        if meta.setdefault((k, v), one) != one:
            raise ValueError(f"{d['指标']} volume {v}: table, title, link or note differs between rows")
    out: dict[str, dict] = {k: {} for k in INDICATORS}
    for (k, v), (table, title, url, note) in sorted(meta.items()):
        out[k][str(v)] = {"table": table, "title": title, "url": url, "note": note}
    return out


def _csv_dicts(path: Path, header: list[str]) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        table = [r for r in csv.reader(f) if r]
    if table[0] != header:
        raise ValueError(f"{path.name}: expected header {header}, got {table[0]}")
    for r in table[1:]:
        if len(r) != len(header):
            raise ValueError(f"{path.name}: row {r[:3]} has {len(r)} cells, expected {len(header)}")
    return [dict(zip(header, r)) for r in table[1:]]


def _number(path: Path, who: str, v: str) -> str:
    if not NUMBER.fullmatch(v):
        raise ValueError(f"{path.name}: {who}: value {v!r} is not a printed number")
    return v


def _source(sources: dict, year: int, title: str, url: str | None, path: Path) -> None:
    """One notice or bulletin per year: every province of that year must name the same title and link."""
    if not title or (url and not url.startswith("https://")):
        raise ValueError(f"{path.name}: {year}: title missing or link is not https")
    one = {"title": title, **({"url": url} if url else {})}
    if sources.setdefault(str(year), one) != one:
        raise ValueError(f"{path.name}: {year}: two different notices or bulletins")


def load_extra(base: Path = ROOT) -> dict:
    """{key: {"cells": {(省名, year): value string}, "codes": {省名: 省代码 or None}, "sources": {year: {title, url?}}}} for the two
    extra series, exactly as the CSVs print them. Grain 2014-2017 are validated but left out; 全国总计 and the 修订 row are ignored."""
    grain: dict[tuple, str] = {}
    codes: dict[str, str] = {}
    gsrc: dict[str, dict] = {}
    path = base / GRAIN_HISTORY_REL
    seen = set()
    for d in _csv_dicts(path, GRAIN_HEADER):
        if d["地区"] == "全国总计":
            continue
        y = int(d["数据年份"])
        if not re.fullmatch(r"\d{2}0000", d["行政区划代码"]) or not 2014 <= y <= 2023 or d["总产量单位"] != "万吨":
            raise ValueError(f"{path.name}: bad code, year or unit in row {d['地区']} {d['数据年份']}")
        if (d["地区"], y) in seen:
            raise ValueError(f"{path.name}: {d['地区']} {y} appears twice")
        seen.add((d["地区"], y))
        _number(path, f"{d['地区']} {y}", d["总产量"])
        if codes.setdefault(d["地区"], d["行政区划代码"]) != d["行政区划代码"]:
            raise ValueError(f"{path.name}: {d['地区']} has two codes")
        if f"{y}年粮食产量" not in d["公告标题"]:
            raise ValueError(f"{path.name}: {d['地区']} {y}: title {d['公告标题']!r} is not that year's notice")
        _source(gsrc, y, d["公告标题"], d["原文直链"], path)
        if y in GRAIN_SHOWN:
            grain[(d["地区"], y)] = d["总产量"]
    if len(seen) != 31 * 10:
        raise ValueError(f"{path.name}: expected 310 province-year rows, got {len(seen)}")
    gsrc = {y: s for y, s in gsrc.items() if int(y) in GRAIN_SHOWN}
    path = base / GRAIN_2024_REL
    n = 0
    for d in _csv_dicts(path, GRAIN_2024_HEADER):
        if d["数据年份"] != "2024" or d["地区"] not in codes:
            raise ValueError(f"{path.name}: unexpected row {d['地区']} {d['数据年份']}")
        grain[(d["地区"], 2024)] = _number(path, d["地区"], d["粮食总产量_万吨"])
        _source(gsrc, 2024, d["公告标题"], d["原文直链"], path)
        n += 1
    if n != 31:
        raise ValueError(f"{path.name}: expected 31 rows, got {n}")
    path = base / NBS_REL
    for d in _csv_dicts(path, _nbs_header(path)):
        if d["地区"] in codes:
            grain[(d["地区"], 2025)] = _number(path, d["地区"], d["粮食总产量_2025_万吨"])
    _source(gsrc, 2025, GRAIN_2025[0], GRAIN_2025[1], path)

    rd: dict[tuple, str] = {}
    rsrc: dict[str, dict] = {}
    path = base / RD_HISTORY_REL
    n = 0
    for d in _csv_dicts(path, RD_HEADER):
        if d["地区"] == "全国":
            if not d["口径"].startswith("修订") or d["R&D经费_亿元"]:
                raise ValueError(f"{path.name}: unexpected 全国 row {d['数据年份']}")
            continue
        y = int(d["数据年份"])
        if d["口径"] or d["地区"] not in codes or codes[d["地区"]] != d["行政区划代码"] or not 2016 <= y <= 2025:
            raise ValueError(f"{path.name}: unexpected row {d['地区']} {d['数据年份']}")
        if (d["地区"], y) in rd:
            raise ValueError(f"{path.name}: {d['地区']} {y} appears twice")
        rd[(d["地区"], y)] = _number(path, f"{d['地区']} {y}", d["R&D经费_亿元"])
        if d["公报标题"] != f"{y}年全国科技经费投入统计公报":
            raise ValueError(f"{path.name}: {d['地区']} {y}: title {d['公报标题']!r}")
        _source(rsrc, y, d["公报标题"], d["原文直链"], path)
        n += 1
    if n != 310:
        raise ValueError(f"{path.name}: expected 310 province rows, got {n}")
    path = base / RD_2015_REL
    n = 0
    for d in _csv_dicts(path, RD_2015_HEADER):
        if d["数据年份"] != "2015" or d["地区"] not in codes or (d["地区"], 2015) in rd:
            raise ValueError(f"{path.name}: unexpected row {d['地区']} {d['数据年份']}")
        rd[(d["地区"], 2015)] = _number(path, d["地区"], d["R&D经费_亿元"])
        _source(rsrc, 2015, d["公报标题"], None, path)  # no official address on file: cited by title only
        n += 1
    if n != 31:
        raise ValueError(f"{path.name}: expected 31 rows, got {n}")
    path = base / RD_2014_REL
    n = 0
    for d in _csv_dicts(path, RD_HEADER):
        if (d["数据年份"] != "2014" or d["口径"] or d["地区"] not in codes or codes[d["地区"]] != d["行政区划代码"]
                or d["公报标题"] != "2014年全国科技经费投入统计公报" or (d["地区"], 2014) in rd):
            raise ValueError(f"{path.name}: unexpected row {d['地区']} {d['数据年份']}")
        rd[(d["地区"], 2014)] = _number(path, d["地区"], d["R&D经费_亿元"])
        _source(rsrc, 2014, d["公报标题"], d["原文直链"], path)
        n += 1
    if n != 31:
        raise ValueError(f"{path.name}: expected 31 rows, got {n}")
    return {"grain": {"cells": grain, "sources": gsrc}, "rd": {"cells": rd, "sources": rsrc}, "codes": codes}


def _nbs_header(path: Path) -> list[str]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return next(csv.reader(f))


def nbs_problems(cells: dict[str, dict[tuple, str]], base: Path = ROOT) -> list[str]:
    """Where a served 2025 grain / 2025 or 2024 R&D cell differs from nbs_provinces_2024.csv (string for string)."""
    path = base / NBS_REL
    nbs = {d["地区"]: d for d in _csv_dicts(path, _nbs_header(path))}
    bad = []
    for (key, year), col in NBS_COLUMN.items():
        for name in {n for n, _ in cells[key]}:
            if cells[key].get((name, year)) != nbs[name][col]:
                bad.append(f"{name} {key} {year}")
    return bad


def add_extra(doc: dict, base: Path = ROOT) -> dict:
    """Add the grain and R&D series to every province of `doc` (in place) and `doc["extra"]`; returns the loaded cells."""
    ex = load_extra(base)
    code_of = {p["name"]: c for c, p in doc["provinces"].items()}
    if set(ex["codes"]) != set(code_of) or any(code_of[n] != c for n, c in ex["codes"].items()):
        raise ValueError("grain/R&D files: the 31 provinces differ from the yearbook file's")
    for key in EXTRA:
        for p in doc["provinces"].values():
            p["series"][key] = []
        for (name, year), value in sorted(ex[key]["cells"].items(), key=lambda kv: (kv[0][1], kv[0][0])):
            doc["provinces"][code_of[name]]["series"][key].append({"year": year, "value": value})
    bad = nbs_problems({k: ex[k]["cells"] for k in EXTRA}, base)
    if bad:
        raise ValueError(f"grain/R&D differ from {NBS_REL}: {bad[:5]}")
    doc["extra"] = {k: {"name": n, "label": lab, "unit": u, "first": a, "last": b,
                        "sources": dict(sorted(ex[k]["sources"].items()))} for k, (n, lab, u, a, b) in EXTRA.items()}
    return ex


def build_doc(rows: list[dict], bulletin_rows: list[dict] | None = None) -> dict:
    provinces = select(rows)
    volumes = volume_meta(rows, provinces)
    doc = {
        "version": 1,
        "indicators": {k: {"name": n, "label": lab, "unit": u, "first": a, "last": b} for k, (n, lab, u, a, b) in INDICATORS.items()},
        "volumes": volumes,
        "provinces": provinces,
    }
    if bulletin_rows:
        doc["bulletins"] = add_bulletin(provinces, bulletin_rows)
    return doc


def build() -> None:
    rows = read_rows()
    if len(rows) != N_ROWS:
        raise ValueError(f"{PATH.name}: expected {N_ROWS} rows, got {len(rows)}")
    bulletin_rows = read_bulletin_rows()
    doc = build_doc(rows, bulletin_rows)
    # join on the build's province codes (natural_earth's two-digit code + "0000"); an unknown code stops the build
    known = {p["code"] + "0000": p["name"] for p in load_interim("natural_earth")["provinces"] if not p["null_stats"]}
    unknown = sorted(set(doc["provinces"]) - set(known))
    if unknown:
        raise ValueError(f"province history: codes not among the map's provinces: {unknown}")
    for code, p in doc["provinces"].items():
        if p["name"] != known[code]:
            raise ValueError(f"province history: {code} is {p['name']} in the file but {known[code]} on the map")
    if len(doc["provinces"]) != N_PROVINCES:
        raise ValueError(f"province history: expected {N_PROVINCES} provinces, got {len(doc['provinces'])}")
    n = sum(len(pts) for p in doc["provinces"].values() for pts in p["series"].values())
    nb = sum(1 for p in doc["provinces"].values() for pts in p["series"].values() for pt in pts if pt.get("bulletin"))
    if len(doc["bulletins"]) != N_BULLETIN_PROVINCES or nb != N_BULLETIN_POINTS:
        raise ValueError(f"province history: expected {N_BULLETIN_POINTS} bulletin points in {N_BULLETIN_PROVINCES} provinces, "
                         f"got {nb} in {len(doc['bulletins'])}")
    add_extra(doc)
    ne = {k: sum(len(p["series"][k]) for p in doc["provinces"].values()) for k in EXTRA}
    if ne != N_EXTRA_POINTS:
        raise ValueError(f"province history: expected {N_EXTRA_POINTS} grain/R&D points, got {ne}")
    text = json.dumps(doc, ensure_ascii=False)
    for bad in FORBIDDEN:
        if bad in text:
            raise ValueError(f"province history: the served file shows a working path ({bad})")
    write_web(OUT, doc)  # only after every check above: a failed build leaves the previous file in place
    print(f"    province history: {len(doc['provinces'])} provinces, {n - nb} yearbook points from {len(rows)} rows "
          f"+ {nb} 2025 bulletin points in {len(doc['bulletins'])} provinces + {ne['grain']} grain and {ne['rd']} R&D points")


def check(web_dir: Path = WEB_DATA) -> list[tuple[str, str]]:
    """Builder check: all 31 provinces carry all four series over exactly their yearbook years, optionally followed by one 2025
    bulletin point; every served yearbook value is the CSV's value for the chosen volume (the largest one that prints the cell);
    every bulletin point equals its cell in the bulletin CSV, there are exactly 68 in 18 provinces, each such province has a
    `bulletins` entry, and no bulletin point sits where a yearbook volume prints the year."""
    path = web_dir / OUT
    if not path.exists():
        return [("NOTE", f"{OUT} is absent: nothing to check")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    provs = doc.get("provinces", {})
    if len(provs) != N_PROVINCES:
        out.append(("FAIL", f"{OUT}: {len(provs)} provinces, expected {N_PROVINCES}"))
    bad = []
    for code, p in provs.items():
        for k, (_, _, _, first, last) in INDICATORS.items():
            years = [pt["year"] for pt in p.get("series", {}).get(k, []) if not pt.get("bulletin")]
            if years != list(range(first, last + 1)):
                bad.append(f"{p.get('name')} {k}: years {years[:1]}..{years[-1:]} ({len(years)})")
    out.append(("FAIL", f"{len(bad)} series without the full year range: " + "; ".join(bad[:4])) if bad
               else ("PASS", f"{len(provs)} provinces carry all four series over exactly their years (2002-2024 / 2005-2024 / 2009-2024 / 2013-2024)"))
    if not PATH.exists():
        return out + [("NOTE", f"{REL} is absent: nothing to compare")]
    rows = read_rows(PATH)
    by_cell: dict[tuple, dict[int, str]] = {}
    for d in rows:
        by_cell.setdefault((d["省代码"], KEY_OF[d["指标"]], int(d["年份"])), {})[int(d["年鉴卷"])] = d["数值"]
    wrong, n = [], 0
    for code, p in provs.items():
        for k, pts in p["series"].items():
            if k not in INDICATORS:
                continue
            for pt in pts:
                if pt.get("bulletin"):
                    continue
                n += 1
                vols = by_cell.get((code, k, pt["year"]), {})
                if not vols or pt["volume"] != max(vols) or pt["value"] != vols[pt["volume"]] or not isinstance(pt["value"], str):
                    wrong.append(f"{p['name']} {k} {pt['year']}")
    meta_missing = [f"{k} {pt['volume']}" for p in provs.values() for k, pts in p["series"].items() for pt in pts
                    if k in INDICATORS and not pt.get("bulletin") and str(pt["volume"]) not in doc.get("volumes", {}).get(k, {})]
    if wrong or meta_missing:
        out.append(("FAIL", f"{len(wrong)} served value(s) differ from {PATH.name} or are not from the largest volume: "
                            + "; ".join(wrong[:5]) + (f"; volumes without a table entry: {meta_missing[:3]}" if meta_missing else "")))
    else:
        out.append(("PASS", f"{n} served points equal their cells in {PATH.name}, each from the largest volume that prints the year"))
    out.extend(_check_bulletin(doc, provs, by_cell))
    out.extend(_check_extra(doc, provs))
    text = json.dumps(doc, ensure_ascii=False)
    if any(b in text for b in FORBIDDEN):
        out.append(("FAIL", f"{OUT} shows a working path"))
    return out


def _check_bulletin(doc: dict, provs: dict, by_cell: dict) -> list[tuple[str, str]]:
    if not BULLETIN_PATH.exists():
        return [("NOTE", f"{BULLETIN_REL} is absent: nothing to compare")]
    cells = {d["地区"]: d for d in read_bulletin_rows(BULLETIN_PATH)}
    bulletins = doc.get("bulletins", {})
    problems, n, with_points, by_key = [], 0, set(), {}
    for code, p in provs.items():
        for k, pts in p["series"].items():
            ordered = [pt["year"] for pt in pts]
            if ordered != sorted(set(ordered)):
                problems.append(f"{p['name']} {k}: years not ascending or repeated")
            for pt in pts:
                if not pt.get("bulletin"):
                    continue
                n += 1
                with_points.add(code)
                by_key[k] = by_key.get(k, 0) + 1
                row = cells.get(p["name"])
                if (pt["year"] != BULLETIN_YEAR or "volume" in pt or row is None or pt["value"] != row[BULLETIN_COLUMN[k]]
                        or not isinstance(pt["value"], str)):
                    problems.append(f"{p['name']} {k}: bulletin point differs from its cell")
                if by_cell.get((code, k, pt["year"])):
                    problems.append(f"{p['name']} {k} {pt['year']}: a yearbook volume prints this year")
    for code in with_points:
        b = bulletins.get(code)
        row = cells.get(provs[code]["name"])
        if not b or row is None or (b.get("year"), b.get("title"), b.get("url"), b.get("basis")) != (BULLETIN_YEAR, row["来源表"], row["原表直链"], row["口径"]):
            problems.append(f"{provs[code]['name']}: bulletins entry missing or differs from the CSV")
    if set(bulletins) - with_points:
        problems.append(f"bulletins entries without a point: {sorted(set(bulletins) - with_points)}")
    if n != N_BULLETIN_POINTS or len(with_points) != N_BULLETIN_PROVINCES or by_key != N_BULLETIN_BY_KEY:
        problems.append(f"{n} bulletin points in {len(with_points)} provinces {by_key}, expected {N_BULLETIN_POINTS} in {N_BULLETIN_PROVINCES} {N_BULLETIN_BY_KEY}")
    if problems:
        return [("FAIL", "2025 bulletin points: " + "; ".join(problems[:5]))]
    return [("PASS", f"{n} 2025 bulletin points in {len(with_points)} provinces equal their cells in {BULLETIN_PATH.name}, none where a yearbook volume prints the year")]


def _check_extra(doc: dict, provs: dict) -> list[tuple[str, str]]:
    """Grain (2018-2025) and R&D (2014-2025): every province has exactly those years, every served value is its CSV cell as printed,
    the excluded grain years 2014-2017 are absent, each year names its own notice or bulletin, and the 2025 grain and the 2025 and
    2024 R&D values equal nbs_provinces_2024.csv."""
    if any(not (ROOT / rel).exists() for rel in (GRAIN_HISTORY_REL, GRAIN_2024_REL, RD_HISTORY_REL, RD_2015_REL, RD_2014_REL, NBS_REL)):
        return [("NOTE", "a grain or R&D file is absent: nothing to compare")]
    ex = load_extra()
    problems = []
    for key, (_, _, _, first, last) in EXTRA.items():
        meta = doc.get("extra", {}).get(key)
        if not meta or meta.get("first") != first or meta.get("last") != last:
            problems.append(f"{key}: extra entry missing or wrong range")
            continue
        if meta["sources"] != dict(sorted(ex[key]["sources"].items())) or set(meta["sources"]) != {str(y) for y in range(first, last + 1)}:
            problems.append(f"{key}: sources differ from the CSVs or miss a year")
        for code, p in provs.items():
            pts = p["series"].get(key, [])
            if [pt["year"] for pt in pts] != list(range(first, last + 1)):
                problems.append(f"{p['name']} {key}: years {[pt['year'] for pt in pts][:1]}..{[pt['year'] for pt in pts][-1:]}")
            for pt in pts:
                if (set(pt) != {"year", "value"} or not isinstance(pt["value"], str)
                        or pt["value"] != ex[key]["cells"].get((p["name"], pt["year"]))):
                    problems.append(f"{p['name']} {key} {pt['year']}: differs from its CSV cell")
    if any(pt["year"] < 2018 for p in provs.values() for pt in p["series"].get("grain", [])):
        problems.append("grain before 2018 is served")
    bad = nbs_problems({k: {(p["name"], pt["year"]): pt["value"] for p in provs.values() for pt in p["series"][k]} for k in EXTRA})
    if bad:
        problems.append(f"differs from {NBS_REL}: {bad[:3]}")
    counts = {k: sum(len(p["series"].get(k, [])) for p in provs.values()) for k in EXTRA}
    if counts != N_EXTRA_POINTS:
        problems.append(f"{counts} points, expected {N_EXTRA_POINTS}")
    if problems:
        return [("FAIL", "grain / R&D series: " + "; ".join(problems[:5]))]
    return [("PASS", f"{counts['grain']} grain points (2018-2025, 2014-2017 not served) and {counts['rd']} R&D points (2014-2025) equal their CSV cells, "
                     f"each year names its own notice or bulletin, and equal {Path(NBS_REL).name} where it prints them")]
