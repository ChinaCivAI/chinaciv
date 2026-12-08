"""“双一流”建设高校 by city (the lens `city_syl`, built in lenses_cn.py).

Two official files in `data/manual/`, both exactly as printed:

* `moe_shuangyiliu_2022.csv`: the 147 schools of 教研函〔2022〕1号 附件1 (第二轮“双一流”建设高校及建设学科名单).
* `moe_gaoxiao_mingdan_2026.csv`: 教育部《全国普通高等学校名单》（截至 2026 年 6 月 17 日）, 2,952 schools with their 所在地.

Join: a 双一流 school is matched to the 名单 by its exact 学校名称. The only tolerated difference is bracket style
(（） vs ()) and whitespace; any other difference leaves the school unmatched and listed (never guessed). A matched school
is placed on a city only when its 所在地 is that city's own full name (cities.json `name_full`, e.g. 苏州市); a 所在地
that is a county-level city or an abbreviation (石河子市, 临夏州) is not placed, because the project has no county → prefecture
table for the whole country. Nothing is guessed: placed + not placed = 147, and both numbers are said in the lens description.

The official list is complete for the mainland, so a mainland city with no school has a real 0. Hong Kong, Macau and Taiwan
are outside the 名单 and stay null.
"""

from __future__ import annotations

import csv
import re
from collections import Counter

from ..core.paths import ROOT

SYL_REL = "data/manual/moe_shuangyiliu_2022.csv"
GXMD_REL = "data/manual/moe_gaoxiao_mingdan_2026.csv"
YEAR = 2022  # the year of the list
N_SYL, N_GXMD = 147, 2952
SYL_HEADER = ["序号", "学校名称", "建设学科", "学科数", "原文备注", "来源表", "原表直链"]
GXMD_HEADER = ["学校名称", "学校标识码", "主管部门", "所在地", "办学层次", "来源表", "原表直链"]
LINK_SYL = "http://www.moe.gov.cn/srcsite/A22/s7065/202202/W020220214318455516037.pdf"
LINK_GXMD = "http://www.moe.gov.cn/jyb_xxgk/s5743/s5744/202606/t20260618_1441074.html"
LINK_GXMD_XLS = "http://www.moe.gov.cn/jyb_xxgk/s5743/s5744/202606/W020260618416094865984.xls"
GXMD_XLS_SHA256 = "29c40f083b639888e429cf40b68f9a75782d1ce81131c99aabca65b65b36eaea"
GXMD_XLS_BYTES = 464896
OUTSIDE = {"TW", "HK", "MO"}  # not in the 名单: no value, never 0

_BRACKETS = str.maketrans({"（": "(", "）": ")", "［": "[", "］": "]"})


def norm(name: str) -> str:
    """学校名称 compared without bracket style or whitespace (and nothing else)."""
    return re.sub(r"\s+", "", name.translate(_BRACKETS))


def _read(rel: str, header: list[str], n: int) -> list[dict]:
    path = ROOT / rel
    if not path.exists():
        raise FileNotFoundError(f"{rel} is missing; it is a local file")
    with open(path, newline="", encoding="utf-8-sig") as f:
        table = [r for r in csv.reader(f) if r]
    if table[0] != header:
        raise ValueError(f"{rel}: expected header {header}, got {table[0]}")
    out = []
    for r in table[1:]:
        if len(r) != len(header):
            raise ValueError(f"{rel}: row {r[:2]} has {len(r)} cells, expected {len(header)}")
        out.append({h: c.strip() for h, c in zip(header, r)})
    if len(out) != n:
        raise ValueError(f"{rel}: expected {n} rows, got {len(out)}")
    return out


def read_syl() -> list[dict]:
    return _read(SYL_REL, SYL_HEADER, N_SYL)


def read_gxmd() -> list[dict]:
    return _read(GXMD_REL, GXMD_HEADER, N_GXMD)


def join(syl: list[dict], gxmd: list[dict]) -> list[dict]:
    """One row per 双一流 school, in list order: {name, listed_as, how, where}.
    how: "exact" | "bracket" (only bracket style / whitespace differs) | None (no match; where is None).
    A name that matches two 名单 rows after normalising is left unmatched rather than guessed."""
    by_exact = {r["学校名称"]: r for r in gxmd}
    by_norm: dict[str, list[dict]] = {}
    for r in gxmd:
        by_norm.setdefault(norm(r["学校名称"]), []).append(r)
    out = []
    for s in syl:
        name = s["学校名称"]
        row, how = by_exact.get(name), "exact"
        if row is None:
            hits = by_norm.get(norm(name), [])
            row, how = (hits[0], "bracket") if len(hits) == 1 else (None, None)
        out.append({"name": name, "listed_as": row["学校名称"] if row else None, "how": how if row else None,
                    "where": row["所在地"] if row else None})
    return out


def counts_by_place(joined: list[dict]) -> Counter:
    """{所在地 as printed: number of 双一流 schools} over the matched schools."""
    return Counter(j["where"] for j in joined if j["where"])


def placement(joined: list[dict], cities: list[dict]) -> dict:
    """Which schools land on a city of the map (their 所在地 is a city's own `name_full`) and which do not.
    {"placed": n, "not_placed": [(name, reason)]}; reasons: 未在名单中找到同名学校 | 所在地“X”不是地图上的地级单位。"""
    full = {c["name_full"] for c in cities if c.get("name_full")}
    not_placed = []
    placed = 0
    for j in joined:
        if j["where"] is None:
            not_placed.append((j["name"], "未在名单中找到同名学校"))
        elif j["where"] not in full:
            not_placed.append((j["name"], f"所在地“{j['where']}”不是地图上的地级单位"))
        else:
            placed += 1
    return {"placed": placed, "not_placed": not_placed}


_COUNTS: Counter | None = None


def _counts() -> Counter:
    global _COUNTS
    if _COUNTS is None:
        _COUNTS = counts_by_place(join(read_syl(), read_gxmd()))
    return _COUNTS


def city_value(city: dict, counts: Counter | None = None):
    """(schools, 2022) of one city: the count of 双一流 schools whose 所在地 is the city's own name; 0 for a mainland city
    with none (the list is complete); (None, None) for a city outside the 名单 (港澳台) or without a full name."""
    if not city.get("name_full") or set(city.get("states") or []) & OUTSIDE:
        return None, None
    return (_counts() if counts is None else counts).get(city["name_full"], 0), YEAR


def description_tail(cities: list[dict]) -> str:
    """The generated sentence of the lens description: how many of the 147 schools are placed and which are not (and why)."""
    p = placement(join(read_syl(), read_gxmd()), cities)
    miss = "；".join(f"{n}（{why}）" for n, why in p["not_placed"])
    return (f"名单共 {N_SYL} 所，放到地图上的城市的有 {p['placed']} 所，没有放到的有 {len(p['not_placed'])} 所"
            f"{'：' + miss if miss else ''}。"
            f"{'这些学校所在城市的数字因此可能偏低。' if miss else ''}")
