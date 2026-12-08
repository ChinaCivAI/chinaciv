"""Two city-level tables from official releases, read from local transcriptions and attached to `cities.json`.

* `house_price_index` (国家统计局《2023年12月份70个大中城市商品住宅销售价格变动情况》表1 and 表2, December 2023):
  six index values per city, as printed: 新建商品住宅 and 二手住宅, each 环比 (上月=100), 同比 (上年同月=100) and
  1—12月平均 (上年同期=100). They are indices, not prices. The table's own note (附注1) says the survey covers each
  city's 市辖区, not its counties. File: `data/manual/qwen_city_house70_v14.csv` (70 rows, byte-identical to the
  delivered `city_living_house70.csv`; 420 values re-read against the page, 0 mismatches). The row for 大理 is NOT
  attached: its code 532900 is 大理白族自治州, a whole prefecture, while the table covers the urban districts of 大理
  only, so the six values cannot stand for the unit on the map (see `EXCLUDED`). 69 cities carry the block; 北京,
  天津, 上海 and 重庆 are among them.
* `air_quality_rank` (生态环境部, 「2023年1—12月168个重点城市空气质量排名前20位和后20位城市名单」, 附表2 of the release of
  2024-01-25): only the 43 cities that appear in the table's two lists get a block; the other cities of the 168 are not
  in the table and get nothing. File: `data/manual/qwen_city_air168_v14.csv` (43 rows). The delivered file's
  备注 for 绵阳 and 长沙 was a paraphrase labelled 原表注; the copy holds the printed footnote instead (two cells differ
  from the delivered file; `tests/test_city_living.py`). The page does not say what the ranking is based on, so none
  is named. In the file a place in the 后20位 list is a negative number (-1 = 倒数第1); here it is stored as the
  positive count from the bottom with `end: "back"`, so no negative number reaches the page.

Nothing is computed, rounded or converted. A figure that is not a number is an error.
"""

from __future__ import annotations

import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..core.paths import ROOT

HOUSE_REL = "data/manual/qwen_city_house70_v14.csv"
AIR_REL = "data/manual/qwen_city_air168_v14.csv"
HOUSE_PATH, AIR_PATH = ROOT / HOUSE_REL, ROOT / AIR_REL

HOUSE_PERIOD = "2023年12月"
HOUSE_SCOPE_NOTE = "调查范围：各城市的市辖区，不包括县。"  # 附注1 of the release, as printed
HOUSE_COLUMNS = {
    ("new", "mom"): "新建商品住宅_环比_上月=100", ("new", "yoy"): "新建商品住宅_同比_上年同月=100",
    ("new", "avg"): "新建商品住宅_1-12月平均_上年同期=100",
    ("used", "mom"): "二手住宅_环比_上月=100", ("used", "yoy"): "二手住宅_同比_上年同月=100",
    ("used", "avg"): "二手住宅_1-12月平均_上年同期=100",
}
HOUSE_HEADER = ["城市", "6位行政区划代码", "指标中文原名", *HOUSE_COLUMNS.values(), "统计期", "发布机构", "原表", "原表格式", "原文直链"]
N_HOUSE = 70
# code -> why the row is not attached to a city of the map
EXCLUDED = {
    "532900": "大理：代码 532900 是大理白族自治州；表中只有大理的市辖区，不包括县，六个数不能代表整个自治州",
}

AIR_HEADER = ["城市", "6位行政区划代码", "2023年空气质量排名", "排名区间", "指标中文原名", "统计期", "发布机构", "原表", "原表格式",
              "原文直链", "备注"]
N_AIR = 43
AIR_OF = 168
AIR_YEAR = 2023
AIR_TITLE = "2023年1—12月168个重点城市空气质量排名前20位和后20位城市名单"  # the title above the printed table
AIR_LISTS = {"前20位": ("front", "排名前20位"), "后20位（倒数）": ("back", "排名后20位")}
# the printed footnote (注:) that the 绵阳 and 长沙 rows carry in the 备注 column
AIR_FOOTNOTE = ("注：* 绵阳市科技城新区的高新区自来水公司站点4月和5月、长沙市开福区的伍家岭站点6月受到严重人为干扰，"
                "对所在城市当月六项污染物浓度进行了最大值替代处理。")
AIR_FOOTNOTE_CITIES = {"510700", "430100"}  # 绵阳, 长沙


def _rows(path: Path, header: list[str]) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    if not rows or rows[0] != header:
        raise ValueError(f"{path.name}: expected header {header}, got {rows[0] if rows else 'nothing'}")
    out = []
    for r in rows[1:]:
        if len(r) != len(header):
            raise ValueError(f"{path.name}: row {r[:2]} has {len(r)} cells, expected {len(header)}")
        out.append(dict(zip(header, (c.strip() for c in r))))
    return out


def _one(rows: list[dict], col: str, path: Path) -> str:
    vals = {r[col] for r in rows}
    if len(vals) != 1 or not next(iter(vals)):
        raise ValueError(f"{path.name}: column {col} must hold one non-blank value in every row, got {sorted(vals)[:3]}")
    return vals.pop()


def _index(code: str, col: str, cell: str) -> float:
    # an index as printed: one decimal, e.g. 100.0 or 97.8; the page shows it with that one decimal
    if not re.fullmatch(r"\d{2,3}\.\d", cell):
        raise ValueError(f"{code}: {col} {cell!r} is not an index with one decimal")
    v = Decimal(cell)
    if v <= 0:
        raise ValueError(f"{code}: {col} {cell!r} must be positive")
    return float(v)


def read_house70(path: Path = HOUSE_PATH) -> tuple[dict[str, dict], list[dict]]:
    """({city code: block}, [rows left out: {code, name, why}]). 70 rows, 69 blocks (大理 is left out)."""
    rows = _rows(path, HOUSE_HEADER)
    if len(rows) != N_HOUSE:
        raise ValueError(f"{path.name}: expected {N_HOUSE} rows, got {len(rows)}")
    period, table, url = (_one(rows, c, path) for c in ("统计期", "原表", "原文直链"))
    if period != HOUSE_PERIOD or _one(rows, "发布机构", path) != "国家统计局" or not url.startswith("https://"):
        raise ValueError(f"{path.name}: period, publisher or link is not what the page says")
    out, left = {}, []
    for r in rows:
        code, name = r["6位行政区划代码"], r["城市"]
        if not re.fullmatch(r"\d{6}", code) or not name:
            raise ValueError(f"{path.name}: bad code or name in row {r['城市']!r}")
        if code in out or any(x["code"] == code for x in left):
            raise ValueError(f"{path.name}: duplicate code {code}")
        if code in EXCLUDED:
            left.append({"code": code, "name": name, "why": EXCLUDED[code]})
            continue
        block = {"period": period, "name_in_table": name}
        for kind in ("new", "used"):
            block[kind] = {k: _index(code, col, r[col]) for (kd, k), col in HOUSE_COLUMNS.items() if kd == kind}
        block.update(note=HOUSE_SCOPE_NOTE, source_table=table, source_url=url)
        out[code] = block
    return out, left


def read_air168(path: Path = AIR_PATH) -> dict[str, dict]:
    """{city code: block} for the 43 cities in the table's two lists."""
    rows = _rows(path, AIR_HEADER)
    if len(rows) != N_AIR:
        raise ValueError(f"{path.name}: expected {N_AIR} rows, got {len(rows)}")
    table, url, period = (_one(rows, c, path) for c in ("原表", "原文直链", "统计期"))
    if f"{AIR_OF}个重点城市" not in _one(rows, "指标中文原名", path) or _one(rows, "发布机构", path) != "生态环境部" \
            or not url.startswith("https://"):
        raise ValueError(f"{path.name}: indicator, publisher or link is not what the page says")
    parsed = []
    for r in rows:
        code = r["6位行政区划代码"]
        if r["排名区间"] not in AIR_LISTS:
            raise ValueError(f"{path.name}: {r['城市']}: unknown list {r['排名区间']!r}")
        end, label = AIR_LISTS[r["排名区间"]]
        try:
            n = int(r["2023年空气质量排名"])
        except ValueError:
            raise ValueError(f"{path.name}: {r['城市']}: rank {r['2023年空气质量排名']!r} is not a whole number") from None
        if (end == "front") != (n > 0) or n == 0 or abs(n) > AIR_OF:
            raise ValueError(f"{path.name}: {r['城市']}: rank {n} does not fit the list {r['排名区间']}")
        note = r["备注"]
        if bool(note) != (code in AIR_FOOTNOTE_CITIES) or (note and note != AIR_FOOTNOTE):
            raise ValueError(f"{path.name}: {r['城市']}: 备注 must be the printed footnote for 绵阳 and 长沙 and blank elsewhere")
        parsed.append((code, r["城市"], end, label, abs(n), note))
    out: dict[str, dict] = {}
    for code, name, end, label, rank, note in parsed:
        if code in out:
            raise ValueError(f"{path.name}: duplicate code {code}")
        tie = sum(1 for p in parsed if p[2] == end and p[4] == rank) > 1
        text = f"{AIR_OF}个重点城市中{'并列' if tie else ''}{'' if end == 'front' else '倒数'}第{rank}名"
        out[code] = {"year": AIR_YEAR, "period": period, "of": AIR_OF, "end": end, "list": label, "rank": rank, "tie": tie,
                     "text": text, "title": AIR_TITLE, "note": note or None, "name_in_table": name,
                     "source_table": table, "source_url": url}
    return out


def _attach(cities: list[dict], blocks: dict[str, dict], key: str) -> list[str]:
    by_code = {c.get("code"): c for c in cities}
    unmatched = []
    for code, rec in blocks.items():
        c = by_code.get(code)
        if c is None:
            unmatched.append(code)
            continue
        name = rec["name_in_table"]
        if name not in (c["name"], c["name_full"]):
            raise RuntimeError(f"{code}: the table calls it {name}, the city list {c['name']} / {c['name_full']}")
        c[key] = rec
    return unmatched


def attach_house(cities: list[dict], blocks: dict[str, dict]) -> list[str]:
    """Set `house_price_index` on each city whose code is in `blocks`; returns the codes that matched no city."""
    return _attach(cities, blocks, "house_price_index")


def attach_air(cities: list[dict], blocks: dict[str, dict]) -> list[str]:
    """Set `air_quality_rank` on each city whose code is in `blocks`; returns the codes that matched no city."""
    return _attach(cities, blocks, "air_quality_rank")
