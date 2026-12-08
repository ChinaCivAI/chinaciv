"""城市建设、轨道交通、机场与港口 on the city (cities.json `urban`) and the 直辖市's own bulletin figures (`municipal_figures`).

Three local files in `data/manual/`, all exactly as printed (a figure is the string the table prints; nothing is rounded,
summed, converted or ranked here):

* `mohurd_city_build_2025.csv`: 住房和城乡建设部《2025年城市建设统计年鉴》 (2026-10-10), tables 1-1-1 and 8-1-1, 296 cities x 7 indicators
  (the sheet's two-decimal values; 道路长度 and 道路面积 are the table totals, not the 建成区 sub-columns; 污水处理率 is the plain rate).
* `mohurd_city_metro_2025.csv`: the same yearbook, tables 7-1-1 (建成) and 7-2-1 (在建), 58 rows. 沈抚改革创新示范区 has no code in the
  sheet and 句容市, 都江堰市, 蒙自市 are county-level codes that are not on the map: they are left out and named in the build log.
  A city that is not in the table has no metro block (the table lists the cities that have or are building a line: absence is not 0).
* `web_municipal_bulletin_2024_2025.csv`: the 天津, 重庆 and 上海 bulletin figures of 2024 and 2025. The yearbook figure of 上海 2024 is final (否; the
  source cell said 未标注), and a blank value carries no 初步核算 flag.

The airports and ports are the already wired CAAC 2025 and 交通运输部 2025 tables (data/manual/airports_2025.csv, ports_2025.csv),
placed on the city by code (the parent prefecture when the code is a county, as the map's own layer does). A facility that
lists several cities (宁波舟山港, 北部湾港, 潮汕机场, 嘉峪关 and 酒泉 ...) is shown on each of them as a joint figure and is
never added to any city's total (`with` names the other cities).
"""

from __future__ import annotations

import csv
import re
from decimal import Decimal
from pathlib import Path

from ..core.paths import ROOT

BUILD_REL = "data/manual/mohurd_city_build_2025.csv"
METRO_REL = "data/manual/mohurd_city_metro_2025.csv"
MUNI_REL = "data/manual/web_municipal_bulletin_2024_2025.csv"
BUILD_PATH, METRO_PATH, MUNI_PATH = ROOT / BUILD_REL, ROOT / METRO_REL, ROOT / MUNI_REL
YEAR = 2025
YEARBOOK = "住房和城乡建设部《2025年城市建设统计年鉴》"
MOHURD_LINK = "https://www.mohurd.gov.cn/cms_files/filemanager/1150240553/attach/202610/c8f8b7790dff4fd7979eec33b11ba886.xls"
N_BUILD, N_METRO, N_MUNI = 296, 58, 26
NO_CODE = {"沈抚改革创新示范区"}  # a metro row with no 行政区划代码 in the sheet

BUILD_HEADER = ["行政区划代码", "城市（年鉴原名）", "所属省", "道路长度（公里）", "道路面积（万平方米）", "供水普及率（%）", "燃气普及率（%）",
                "污水处理率（%）", "建成区绿化覆盖率（%）", "人均公园绿地面积（平方米）", "数据年份", "来源表（表号和表名）", "原表直链"]
# file column -> (key served, label, unit)
BUILD_FIGURES = {
    "道路长度（公里）": ("road_km", "道路长度", "公里"), "道路面积（万平方米）": ("road_area_wan_m2", "道路面积", "万平方米"),
    "供水普及率（%）": ("water_pct", "供水普及率", "%"), "燃气普及率（%）": ("gas_pct", "燃气普及率", "%"),
    "污水处理率（%）": ("sewage_pct", "污水处理率", "%"), "建成区绿化覆盖率（%）": ("green_cover_pct", "建成区绿化覆盖率", "%"),
    "人均公园绿地面积（平方米）": ("park_green_m2", "人均公园绿地面积", "平方米"),
}
BUILD_PCT = {"water_pct", "gas_pct", "green_cover_pct"}  # 污水处理率 is printed above 100 for a few cities (佛山 105.01): kept as printed
METRO_HEADER = ["行政区划代码", "城市（年鉴原名）", "所属省", "建成线路长度（公里）", "在建线路长度（公里）", "建成车站数（个）", "在建车站数（个）",
                "数据年份", "来源表（表号和表名）", "原表直链"]
METRO_FIGURES = {
    "建成线路长度（公里）": ("built_km", "建成线路长度", "公里"), "在建线路长度（公里）": ("building_km", "在建线路长度", "公里"),
    "建成车站数（个）": ("built_stations", "建成车站数", "个"), "在建车站数（个）": ("building_stations", "在建车站数", "个"),
}
MUNI_HEADER = ["直辖市", "年份", "指标名", "数值", "单位", "是否初步核算", "来源全名", "原表直链"]
MUNI_CODES = {"天津": "120000", "重庆": "500000", "上海": "310000"}
FORBIDDEN = ("refs/", "/Users/", "incoming/", "qwen-agent", "kimi")  # a researcher's working path or vendor name never reaches the reader
_TWO_DP = re.compile(r"\d+\.\d{2}")
_INT = re.compile(r"\d+")
_DEC = re.compile(r"\d+(\.\d+)?")


def _table(path: Path, header: list[str], n: int) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"{path.name} is missing; it is a local file")
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    if rows[0] != header:
        raise ValueError(f"{path.name}: expected header {header}, got {rows[0]}")
    out = []
    for r in rows[1:]:
        if len(r) != len(header):
            raise ValueError(f"{path.name}: row {r[:2]} has {len(r)} cells, expected {len(header)}")
        if any(c != c.strip() for c in r):
            raise ValueError(f"{path.name}: row {r[:2]} has a cell with spaces around it")
        if any(bad in c for c in r for bad in FORBIDDEN):
            raise ValueError(f"{path.name}: row {r[:2]} shows a working path or a vendor name")
        out.append(dict(zip(header, r)))
    if len(out) != n:
        raise ValueError(f"{path.name}: expected {n} rows, got {len(out)}")
    return out


def _link(url: str, what: str) -> str:
    if not re.fullmatch(r"https://\S+", url):
        raise ValueError(f"{what}: 原表直链 must be an https link, got {url!r}")
    return url


def read_build(path: Path = BUILD_PATH) -> dict[str, dict]:
    """{city code: {"figures": {key: text | None}, "table", "source_url", "name_in_table"}}; a blank cell is None (no data, never 0)."""
    out: dict[str, dict] = {}
    for d in _table(path, BUILD_HEADER, N_BUILD):
        code = d["行政区划代码"]
        if not re.fullmatch(r"\d{6}", code) or code in out:
            raise ValueError(f"{path.name}: bad or duplicate code {code!r}")
        if d["数据年份"] != str(YEAR) or not d["来源表（表号和表名）"]:
            raise ValueError(f"{path.name}: {code}: year or table is wrong")
        figs = {}
        for col, (key, _, _) in BUILD_FIGURES.items():
            v = d[col]
            if v and not _TWO_DP.fullmatch(v):
                raise ValueError(f"{path.name}: {code} {col} {v!r} is not a two-decimal figure")
            if v and key in BUILD_PCT and not 0 <= float(v) <= 100:
                raise ValueError(f"{path.name}: {code} {col} {v!r} is outside 0 to 100")
            figs[key] = v or None
        out[code] = {"figures": figs, "table": d["来源表（表号和表名）"], "source_url": _link(d["原表直链"], f"{path.name} {code}"),
                     "name_in_table": d["城市（年鉴原名）"]}
    return out


def read_metro(path: Path = METRO_PATH) -> tuple[dict[str, dict], list[str]]:
    """({city code: block}, the names of the rows with no code). A county-level code is kept here; the attach step reports it."""
    out: dict[str, dict] = {}
    no_code = []
    for d in _table(path, METRO_HEADER, N_METRO):
        code, name = d["行政区划代码"], d["城市（年鉴原名）"]
        if d["数据年份"] != str(YEAR) or not d["来源表（表号和表名）"]:
            raise ValueError(f"{path.name}: {name}: year or table is wrong")
        figs = {}
        for col, (key, _, _) in METRO_FIGURES.items():
            v = d[col]
            ok = _TWO_DP.fullmatch(v) if key.endswith("_km") else _INT.fullmatch(v)
            if v and not ok:
                raise ValueError(f"{path.name}: {name} {col} {v!r} is not well-formed")
            figs[key] = v or None
        if not any(figs.values()):
            raise ValueError(f"{path.name}: {name}: a row with no figure")
        if not code:
            if name not in NO_CODE:
                raise ValueError(f"{path.name}: {name} has no code")
            no_code.append(name)
            continue
        if not re.fullmatch(r"\d{6}", code) or code in out:
            raise ValueError(f"{path.name}: bad or duplicate code {code!r}")
        out[code] = {"figures": figs, "table": d["来源表（表号和表名）"], "source_url": _link(d["原表直链"], f"{path.name} {name}"),
                     "name_in_table": name}
    return out, no_code


def read_municipal(path: Path = MUNI_PATH) -> dict[str, list[dict]]:
    """{city code: [{year, label, value (text | None), unit, preliminary (True | False | None), source, source_url}]} in file order."""
    out: dict[str, list[dict]] = {}
    for d in _table(path, MUNI_HEADER, N_MUNI):
        code = MUNI_CODES.get(d["直辖市"])
        if code is None or not re.fullmatch(r"20\d\d", d["年份"]):
            raise ValueError(f"{path.name}: bad municipality or year in {d['直辖市']} {d['年份']}")
        v, flag = d["数值"], d["是否初步核算"]
        if v and not _DEC.fullmatch(v):
            raise ValueError(f"{path.name}: {d['直辖市']} {d['年份']} {d['指标名']}: {v!r} is not a number")
        if flag not in ("是", "否", ""):
            raise ValueError(f"{path.name}: {d['直辖市']} {d['年份']} {d['指标名']}: flag {flag!r}")
        if bool(v) != bool(flag) or bool(v) != bool(d["单位"]):
            raise ValueError(f"{path.name}: {d['直辖市']} {d['年份']} {d['指标名']}: value, unit and flag must be blank together")
        out.setdefault(code, []).append({
            "year": int(d["年份"]), "label": d["指标名"], "value": v or None, "unit": d["单位"] or None,
            "preliminary": None if not flag else flag == "是", "source": d["来源全名"], "source_url": _link(d["原表直链"], f"{path.name} {d['指标名']}")})
    return out


# ---------------------------------------------------------------- airports and ports

def hub_sources() -> dict:
    """The source name and link of the two hub tables (the same on every row of the file)."""
    from ..sources import cn_hubs as h

    ap = h._read(h.AIRPORTS_PATH, h.AIRPORT_HEADER)[0]
    pt = h._read(h.PORTS_PATH, h.PORT_HEADER)[0]
    return {"airports": (ap[10].strip(), ap[11].strip()), "ports": (pt[9].strip(), pt[10].strip())}


def _place(code: str, by_code: dict) -> dict | None:
    """The city with the code, or the one parent prefecture of a county code (same first 4 digits, ending 00, unique)."""
    c = by_code.get(code)
    if c is not None:
        return c
    same = sorted(k for k in by_code if k[:4] == code[:4] and k[4:] == "00")
    return by_code[same[0]] if len(same) == 1 else None


def attach(cities: list[dict], build: dict, metro: dict, airports: list[dict], ports: list[dict], sources: dict) -> dict:
    """Set `urban` on each city that has any of the four blocks (joined on the code, never on the name). Returns
    {"unmatched_build": [...], "unmatched_metro": [(code, name)], "unplaced_hubs": [names]}; the build refuses an unmatched build row."""
    by_code = {c.get("code"): c for c in cities if c.get("code")}
    blocks: dict[str, dict] = {}

    def block(c):
        return blocks.setdefault(c["code"], {"year": YEAR, "build": None, "metro": None, "airports": [], "ports": []})

    unmatched_build, unmatched_metro = [], []
    for code, rec in build.items():
        c = by_code.get(code)
        if c is None:
            unmatched_build.append(code)
            continue
        if not c["name_full"].startswith(rec["name_in_table"].rstrip("市")) and not rec["name_in_table"].startswith(c["name"]):
            raise RuntimeError(f"{code}: the yearbook calls it {rec['name_in_table']}, the city list {c['name_full']}")
        block(c)["build"] = {"figures": rec["figures"], "source": YEARBOOK, "table": rec["table"], "source_url": rec["source_url"]}
    for code, rec in metro.items():
        c = by_code.get(code)
        if c is None:
            unmatched_metro.append((code, rec["name_in_table"]))
            continue
        block(c)["metro"] = {"figures": rec["figures"], "source": YEARBOOK, "table": rec["table"], "source_url": rec["source_url"]}
    unplaced = []
    for kind, rows in (("airports", airports), ("ports", ports)):
        src, url = sources[kind]
        for r in rows:
            codes = r["codes"]
            cs = [_place(code, by_code) for code in codes]
            if any(c is None for c in cs):
                unplaced.append(r["name"])
            names = [c["name_full"] for c in cs if c is not None]
            rec = ({"name": r["name"], "year": r["year"], "passengers": r["passengers"], "cargo_t": r["cargo_t"], "movements": r["movements"]}
                   if kind == "airports" else
                   {"name": r["name"], "year": r["year"], "cargo_wan": r["cargo_wan"], "foreign_wan": r["foreign_wan"], "teu_wan": r["teu_wan"],
                    "type": "沿海" if r["coastal"] else "内河"})
            for c in cs:
                if c is None:
                    continue
                other = [n for n in names if n != c["name_full"]]
                block(c)[kind].append({**rec, "with": other or None, "source": src, "source_url": url})
    for c in cities:
        c["urban"] = blocks.get(c.get("code"))
    return {"unmatched_build": unmatched_build, "unmatched_metro": unmatched_metro, "unplaced_hubs": sorted(set(unplaced))}


def attach_municipal(cities: list[dict], rows: dict[str, list[dict]]) -> list[str]:
    by_code = {c.get("code"): c for c in cities}
    unmatched = []
    for code, items in rows.items():
        c = by_code.get(code)
        if c is None:
            unmatched.append(code)
        else:
            c["municipal_figures"] = items
    return unmatched


def counts(cities: list[dict]) -> dict:
    u = [c["urban"] for c in cities if c.get("urban")]
    return {"cities": len(u), "build": sum(1 for x in u if x["build"]), "metro": sum(1 for x in u if x["metro"]),
            "airports": sum(1 for x in u if x["airports"]), "ports": sum(1 for x in u if x["ports"]),
            "municipal": sum(1 for c in cities if c.get("municipal_figures"))}


# ---------------------------------------------------------------- lens and ranking values

def build_value(key: str):
    """Lens value function: (the printed figure as a float, 2025) or (None, None) for a blank or a city outside the table."""
    def get(city: dict):
        v = (((city.get("urban") or {}).get("build") or {}).get("figures") or {}).get(key)
        return (float(v), YEAR) if v is not None else (None, None)
    return get


def metro_km(city: dict):
    v = (((city.get("urban") or {}).get("metro") or {}).get("figures") or {}).get("built_km")
    return (float(v), YEAR) if v is not None else (None, None)


def _own_sum(items: list[dict], field: str):
    """The sum over the facilities that list one city only; None when there is none, or one of them has no figure (never a partial sum)."""
    own = [i for i in items if not i.get("with")]
    if not own or any(i[field] is None for i in own):
        return None
    return float(sum(Decimal(i[field]) for i in own))


def airport_passengers(city: dict):
    v = _own_sum((city.get("urban") or {}).get("airports") or [], "passengers")
    return (v, YEAR) if v is not None else (None, None)


def port_cargo(city: dict):
    v = _own_sum((city.get("urban") or {}).get("ports") or [], "cargo_wan")
    return (v, YEAR) if v is not None else (None, None)


def hub_note(cities: list[dict], kind: str) -> str:
    """The generated sentence of a hub lens description: how many facilities are joint and so in no city's total."""
    joint = sorted({i["name"] for c in cities for i in ((c.get("urban") or {}).get(kind) or []) if i.get("with")})
    what = "机场" if kind == "airports" else "港口"
    return (f"{len(joint)} 个{what}列了几个城市（{'、'.join(joint)}），不拆分，也不计入任何一个城市的合计；这些城市的数字因此可能偏低或无数据。"
            if joint else "")
