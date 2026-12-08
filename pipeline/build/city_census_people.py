"""The 2020 census 人口结构 of each prefecture-level city, read from a local table and attached to `cities.json`.

File: `data/manual/web_city_census_people_v1.csv` (146 rows: 河北, 辽宁, 江苏, 福建, 山东, 湖北, 湖南, 广东, 广西, 四川; each cell
read from the province's own 第七次全国人口普查公报 and checked cell by cell). Columns: the share of the population aged
0–14, 15–59, 60 and over, and 65 and over (%), the urban share (%), the urban and rural populations (people), the number
of people with 大专及以上 education per 100,000, and the sex ratio (女=100).

Every figure is kept as the string printed in the file (`13.70` stays `13.70`, `11.4` stays `11.4`); a blank cell is
`None` and is not shown, never 0. Nothing is computed, rounded, summed or ranked. The 名称 column is a short name; a row
joins its city on the 6-digit 行政区划代码, and the short name must be the start of the city's full name (a check, not a
join). The 原表直链 cell may hold several links, separated by " ; ".

The four municipalities and the Taiwan places are not in the file and carry no block.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from ..core.paths import ROOT

REL = "data/manual/web_city_census_people_v1.csv"
PATH = ROOT / REL
YEAR = 2020
N_ROWS = 146
HEADER = ["行政区划代码", "名称", "省", "占比_0_14", "占比_15_59", "占比_60以上", "占比_65以上", "城镇人口比重", "城镇人口_人", "乡村人口_人",
          "每10万人大专及以上_人", "性别比", "来源公报", "原表直链", "口径"]
# file column -> key of the served block; a figure is a string as printed, or None
FIGURES = {"占比_0_14": "age_0_14", "占比_15_59": "age_15_59", "占比_60以上": "age_60_plus", "占比_65以上": "age_65_plus",
           "城镇人口比重": "urban_share", "城镇人口_人": "urban_pop", "乡村人口_人": "rural_pop",
           "每10万人大专及以上_人": "college_per_100k", "性别比": "sex_ratio"}
PERCENT = {"占比_0_14", "占比_15_59", "占比_60以上", "占比_65以上", "城镇人口比重"}
COUNT = {"城镇人口_人", "乡村人口_人", "每10万人大专及以上_人"}
FORBIDDEN = ("refs/", "/Users/", "incoming/", "qwen-agent")  # a researcher's working path never reaches the reader
_PCT = re.compile(r"\d{1,3}(\.\d+)?")
_INT = re.compile(r"\d+")


def split_urls(cell: str, code: str) -> list[str]:
    urls = [u.strip() for u in re.split(r"\s*[;；]\s*", cell.strip()) if u.strip()]
    bad = [u for u in urls if not re.fullmatch(r"https?://\S+", u)]
    if bad:
        raise ValueError(f"{code}: 原表直链 is not a list of http(s) links: {bad[:2]}")
    return urls


def _cell_ok(col: str, v: str) -> bool:
    if col in PERCENT:
        return bool(_PCT.fullmatch(v)) and 0 < float(v) <= 100
    if col in COUNT:
        return bool(_INT.fullmatch(v)) and int(v) > 0
    return bool(_PCT.fullmatch(v)) and 50 < float(v) < 200  # 性别比 (女=100)


def read_census_people(path: Path = PATH) -> dict[str, dict]:
    """{city code: block} for every row of the file. A malformed cell, a duplicate code or a working path is an error."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    if not rows or rows[0] != HEADER:
        raise ValueError(f"{path.name}: expected header {HEADER}, got {rows[0] if rows else 'nothing'}")
    out: dict[str, dict] = {}
    for r in rows[1:]:
        if len(r) != len(HEADER):
            raise ValueError(f"{path.name}: row {r[:2]} has {len(r)} cells, expected {len(HEADER)}")
        d = dict(zip(HEADER, r))  # cells are kept exactly as printed (no strip, no rounding)
        code = d["行政区划代码"]
        if not re.fullmatch(r"\d{6}", code) or not d["名称"]:
            raise ValueError(f"{path.name}: bad code or name in row {r[:2]}")
        if code in out:
            raise ValueError(f"{path.name}: duplicate code {code}")
        block: dict = {"year": YEAR, "name_in_table": d["名称"]}
        for col, key in FIGURES.items():
            v = d[col]
            if v != v.strip():
                raise ValueError(f"{code}: {col} {v!r} has spaces around it")
            if v and not _cell_ok(col, v):
                raise ValueError(f"{code}: {col} {v!r} is not a well-formed figure")
            block[key] = v or None
        if not any(block[k] for k in FIGURES.values()):
            raise ValueError(f"{code}: a row with no figure at all")
        if not d["来源公报"] or not d["口径"]:
            raise ValueError(f"{code}: 来源公报 and 口径 must be filled")
        urls = split_urls(d["原表直链"], code)
        if not urls:
            raise ValueError(f"{code}: 原表直链 is empty")
        block.update(source=d["来源公报"], basis=d["口径"], source_url=urls[0], source_urls=urls)
        if any(bad in str(block) for bad in FORBIDDEN):
            raise ValueError(f"{code}: a working path in the row")
        out[code] = block
    if len(out) != N_ROWS:
        raise ValueError(f"{path.name}: expected {N_ROWS} rows, got {len(out)}")
    return out


def attach_census_people(cities: list[dict], blocks: dict[str, dict]) -> list[str]:
    """Set `census_people` on each city whose code is in `blocks` (joined on the code, never on the name); returns the
    codes that matched no city (the build refuses them). The short name in the file must begin the city's full name."""
    by_code = {c.get("code"): c for c in cities}
    unmatched = []
    for code, rec in blocks.items():
        c = by_code.get(code)
        if c is None:
            unmatched.append(code)
            continue
        rec = dict(rec)
        name = rec.pop("name_in_table")
        if not c["name_full"].startswith(name):
            raise RuntimeError(f"{code}: the file calls it {name}, the city list {c['name_full']}")
        c["census_people"] = rec
    return unmatched


def check(web_dir: Path) -> list[tuple[str, str]]:
    """Every row of the file is served on the city with its code, figures equal to the cells (None where blank)."""
    import json

    if not PATH.exists():
        return [("NOTE", f"{PATH.name} is absent: nothing to compare")]
    cities = json.loads((web_dir / "cities.json").read_text(encoding="utf-8"))
    if not any("census_people" in c for c in cities):
        return [("NOTE", "cities.json carries no census_people field: nothing to compare")]
    blocks = read_census_people()
    served = {c.get("code"): c.get("census_people") for c in cities}
    bad = []
    for code, want in blocks.items():
        got = served.get(code)
        if not got:
            bad.append(f"{code}: not served")
            continue
        for k, v in want.items():
            if k != "name_in_table" and got.get(k) != v:
                bad.append(f"{code} {k}: served {got.get(k)!r}, file {v!r}")
    extra = sorted(code for code, b in served.items() if b and code not in blocks)
    if extra:
        bad.append(f"served for codes that are not in the file: {extra[:5]}")
    if bad:
        return [("FAIL", f"{len(bad)} difference(s) between cities.json and {PATH.name}: " + "; ".join(bad[:5]))]
    return [("PASS", f"{len(blocks)} census_people blocks served equal their rows in {PATH.name}")]
