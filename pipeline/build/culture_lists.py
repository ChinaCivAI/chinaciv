"""Three official culture lists, attached to the cities of the map as `culture_lists` (city screen only).

Files in `data/manual/` (copies of the verified files in incoming/web-v3/culture-lists/, re-read row by row against the
sources and the 民政部 2023 县以上行政区划代码 table, 2026-12-05), each row carrying the 6-digit code of the prefecture it
belongs to:

* `web_culture_famous_cities.csv`: 国家历史文化名城, 147 rows (国家文物局名录 134 + 13 later 国务院批复). Complete to the
  2026-07-21 notice (潍坊). A row whose 是否县级单位 is 是 is a county, county-level city or district: it is shown in its
  prefecture as `famous_within` and NEVER makes the prefecture itself a 名城. Only a row marked 否 (the name is the
  prefecture-level unit or municipality) sets `famous_city`.
* `web_culture_world_heritage.csv`: 世界遗产 in China, 61 rows (截至 2026-07-25). 34 rows have a prefecture code; the 27 without
  one (sites spanning several places, sites whose location the sources do not print, the 15 natural sites that carry only
  an English name) are placed nowhere. A row whose name has no Chinese character is never shown, even with a code.
* `web_culture_scenic_5a.csv`: 国家 5A 级旅游景区, 359 rows (文化和旅游部数据服务, 2025 年 3 月载入, 含 2024-12-26 公告). 348
  rows have a prefecture code; 11 have none and are placed nowhere.

Two corrections were made to the copies and nowhere else (the originals stay in incoming/): 寿县 is under 淮南 (340400, 民政部
2023 table: 寿县 340422), not 六安; the 兵团十师185团白沙湖景区 row has no prefecture (the source files it under 兵团).

Absence shows nothing: the lists are national, but a prefecture with no coded row is not provably zero (some rows have no
prefecture), so nothing is asserted for it: no 否, no 0. Nothing is counted, ranked or summed across cities.

A city's `culture_lists` is null, or:
  famous_city    null | {name, batch, doc_no, url}   (batch / doc_no as printed; doc_no and url may be null)
  famous_within  [{name, batch, doc_no, url}]        (county-level 名城 inside the prefecture)
  world_heritage [{name, category, year}]            (year as printed, e.g. "1997, 2000")
  scenic_5a      null | {count, items: [{name, year}]}  (count >= 1; names and 评定年份 as printed)
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from ..core.paths import ROOT

FAMOUS_REL = "data/manual/web_culture_famous_cities.csv"
HERITAGE_REL = "data/manual/web_culture_world_heritage.csv"
SCENIC_REL = "data/manual/web_culture_scenic_5a.csv"
FAMOUS_PATH, HERITAGE_PATH, SCENIC_PATH = (ROOT / r for r in (FAMOUS_REL, HERITAGE_REL, SCENIC_REL))

FAMOUS_HEADER = ["名城名称", "批次或批复日期", "批复文号", "省", "地级代码", "地级名称", "是否县级单位", "归属依据", "来源直链"]
HERITAGE_HEADER = ["名称", "类别", "列入年份", "所在省", "地级代码", "归属依据", "来源直链"]
SCENIC_HEADER = ["景区名称", "省", "地级代码", "地级名称", "归属依据", "评定年份", "来源直链"]
N_FAMOUS, N_HERITAGE, N_SCENIC = 147, 61, 359

# Official list pages (from the verified notes). The reader's source line links to these.
LINK_FAMOUS = "https://www.ncha.gov.cn/col/col2269/index.html"
LINK_5A = "https://sjfw.mct.gov.cn/site/dataservice/base"
LINK_HERITAGE = "https://whc.unesco.org/en/statesparties/cn/"

FORBIDDEN = ("refs/", "/Users/", "incoming/", "qwen-agent")  # working paths never reach the reader
CJK = re.compile(r"[㐀-鿿]")
CODE = re.compile(r"^\d{6}$")
CATEGORIES = ("文化", "自然", "混合")


def _rows(path: Path, header: list[str], n: int) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"{path.name} is missing; it is a local file")
    with open(path, newline="", encoding="utf-8-sig") as f:
        table = [r for r in csv.reader(f) if r]
    if table[0] != header:
        raise ValueError(f"{path.name}: expected header {header}, got {table[0]}")
    out = []
    for r in table[1:]:
        if len(r) != len(header):
            raise ValueError(f"{path.name}: row {r[:2]} has {len(r)} cells, expected {len(header)}")
        d = {h: c.strip() for h, c in zip(header, r)}
        code = d["地级代码"]
        if code and not CODE.match(code):
            raise ValueError(f"{path.name}: {r[0]!r}: 地级代码 {code!r} is not six digits")
        out.append(d)
    if len(out) != n:
        raise ValueError(f"{path.name}: expected {n} rows, got {len(out)}")
    return out


def read_famous(path: Path = FAMOUS_PATH) -> list[dict]:
    rows = _rows(path, FAMOUS_HEADER, N_FAMOUS)
    for d in rows:
        if d["是否县级单位"] not in ("是", "否"):
            raise ValueError(f"{path.name}: {d['名城名称']}: 是否县级单位 {d['是否县级单位']!r} is neither 是 nor 否")
        if not d["地级代码"] or not d["批次或批复日期"]:
            raise ValueError(f"{path.name}: {d['名城名称']}: 地级代码 and 批次或批复日期 are required")
    ids = [(d["名城名称"], d["地级代码"]) for d in rows]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path.name}: a 名城 appears twice")
    whole = [d["地级代码"] for d in rows if d["是否县级单位"] == "否"]
    if len(set(whole)) != len(whole):
        raise ValueError(f"{path.name}: two prefecture-level rows for one prefecture")
    return rows


def read_heritage(path: Path = HERITAGE_PATH) -> list[dict]:
    rows = _rows(path, HERITAGE_HEADER, N_HERITAGE)
    for d in rows:
        if d["类别"] not in CATEGORIES:
            raise ValueError(f"{path.name}: {d['名称']}: 类别 {d['类别']!r}")
        if not d["列入年份"]:
            raise ValueError(f"{path.name}: {d['名称']}: 列入年份 is required")
    return rows


def read_scenic(path: Path = SCENIC_PATH) -> list[dict]:
    rows = _rows(path, SCENIC_HEADER, N_SCENIC)
    for d in rows:
        if not d["景区名称"] or not d["评定年份"]:
            raise ValueError(f"{path.name}: {d['景区名称']!r}: 景区名称 and 评定年份 are required")
    return rows


def placed_heritage(rows: list[dict]) -> list[dict]:
    """The heritage rows that are shown: a prefecture code and a Chinese name (an English-only name is never shown)."""
    return [d for d in rows if d["地级代码"] and CJK.search(d["名称"])]


def notice_url(cell: str) -> str | None:
    """The 国务院 notice link of a 来源直链 cell (the list page itself is the source line's link), else None."""
    for u in re.split(r"\s*;\s*", cell.strip()):
        if u.startswith(("http://", "https://")) and "gov.cn" in u and "ncha.gov.cn" not in u:
            return u
    return None


def famous_entry(d: dict) -> dict:
    return {"name": d["名城名称"], "batch": d["批次或批复日期"], "doc_no": d["批复文号"] or None, "url": notice_url(d["来源直链"])}


def heritage_entry(d: dict) -> dict:
    return {"name": d["名称"], "category": d["类别"], "year": d["列入年份"]}


def scenic_entry(d: dict) -> dict:
    return {"name": d["景区名称"], "year": d["评定年份"]}


def build_culture_lists(famous: list[dict], heritage: list[dict], scenic: list[dict], codes: set[str]) -> dict[str, dict]:
    """{city code: culture_lists} for the cities with at least one entry. A coded row whose code is not a city of the map is
    an error (it would otherwise disappear unseen)."""
    out: dict[str, dict] = {}

    def slot(code: str) -> dict:
        if code not in codes:
            raise ValueError(f"culture lists: code {code} is not on the city list")
        return out.setdefault(code, {"famous_city": None, "famous_within": [], "world_heritage": [], "scenic_5a": None})

    for d in famous:
        s = slot(d["地级代码"])
        if d["是否县级单位"] == "否":
            s["famous_city"] = famous_entry(d)
        else:
            s["famous_within"].append(famous_entry(d))
    for d in placed_heritage(heritage):
        slot(d["地级代码"])["world_heritage"].append(heritage_entry(d))
    for d in scenic:
        if d["地级代码"]:
            s = slot(d["地级代码"])
            s["scenic_5a"] = s["scenic_5a"] or {"count": 0, "items": []}
            s["scenic_5a"]["items"].append(scenic_entry(d))
            s["scenic_5a"]["count"] += 1
    text = json.dumps(out, ensure_ascii=False)
    for bad in FORBIDDEN:
        if bad in text:
            raise ValueError(f"culture lists: a served text shows a working path ({bad})")
    return out


def attach_culture_lists(cities: list[dict], lists: dict[str, dict]) -> list[str]:
    """Set `culture_lists` on each city whose code is in `lists`; returns the codes that matched no city (the build refuses them)."""
    by_code = {c.get("code"): c for c in cities}
    unmatched = []
    for code, rec in lists.items():
        if code in by_code:
            by_code[code]["culture_lists"] = rec
        else:
            unmatched.append(code)
    return unmatched


def counts(cities: list[dict]) -> dict[str, int]:
    cl = [c["culture_lists"] for c in cities if c.get("culture_lists")]
    return {"cities": len(cl), "famous_city": sum(bool(x["famous_city"]) for x in cl),
            "famous_within": sum(bool(x["famous_within"]) for x in cl),
            "world_heritage": sum(bool(x["world_heritage"]) for x in cl), "scenic_5a": sum(bool(x["scenic_5a"]) for x in cl)}


def check(web_dir: Path) -> list[tuple[str, str]]:
    """Every served entry equals its CSV row and every placeable CSV row is served once; no county-level row makes a
    prefecture a 名城; no English-only heritage name and no working path is served."""
    cities = json.loads((web_dir / "cities.json").read_text(encoding="utf-8"))
    if not any("culture_lists" in c for c in cities):
        return [("NOTE", "cities.json carries no culture_lists field: nothing to compare")]
    served = {c.get("code"): c.get("culture_lists") for c in cities}
    famous, heritage, scenic = read_famous(), read_heritage(), read_scenic()
    bad: list[str] = []

    def entries(code, key):
        v = (served.get(code) or {}).get(key)
        return v

    n_exp = {"famous_city": 0, "famous_within": 0, "world_heritage": 0, "scenic_5a": 0}
    for d in famous:
        code = d["地级代码"]
        if d["是否县级单位"] == "否":
            n_exp["famous_city"] += 1
            if entries(code, "famous_city") != famous_entry(d):
                bad.append(f"{d['名城名称']} ({code}): famous_city differs from its row")
        else:
            n_exp["famous_within"] += 1
            if famous_entry(d) not in (entries(code, "famous_within") or []):
                bad.append(f"{d['名城名称']} ({code}): not served in famous_within")
    for d in placed_heritage(heritage):
        n_exp["world_heritage"] += 1
        if heritage_entry(d) not in (entries(d["地级代码"], "world_heritage") or []):
            bad.append(f"{d['名称']} ({d['地级代码']}): not served in world_heritage")
    per5a: dict[str, list[dict]] = {}
    for d in scenic:
        if d["地级代码"]:
            n_exp["scenic_5a"] += 1
            per5a.setdefault(d["地级代码"], []).append(scenic_entry(d))
    for code, items in per5a.items():
        s5 = entries(code, "scenic_5a")
        if not s5 or s5["items"] != items or s5["count"] != len(items):
            bad.append(f"{code}: scenic_5a differs from its rows")
    # the other direction: nothing is served that has no row
    n_srv = {"famous_city": 0, "famous_within": 0, "world_heritage": 0, "scenic_5a": 0}
    for code, cl in served.items():
        if not cl:
            continue
        if cl["famous_city"]:
            n_srv["famous_city"] += 1
            county = [d for d in famous if d["地级代码"] == code and d["名城名称"] == cl["famous_city"]["name"] and d["是否县级单位"] == "是"]
            if county:
                bad.append(f"{code}: famous_city is the county-level row {cl['famous_city']['name']}")
        n_srv["famous_within"] += len(cl["famous_within"])
        n_srv["world_heritage"] += len(cl["world_heritage"])
        n_srv["scenic_5a"] += cl["scenic_5a"]["count"] if cl["scenic_5a"] else 0
        if cl["scenic_5a"] is not None and cl["scenic_5a"]["count"] < 1:
            bad.append(f"{code}: scenic_5a count must be at least 1 (absence shows nothing)")
        if not any([cl["famous_city"], cl["famous_within"], cl["world_heritage"], cl["scenic_5a"]]):
            bad.append(f"{code}: an empty culture_lists must be null")
        for w in cl["world_heritage"]:
            if not CJK.search(w["name"]):
                bad.append(f"{code}: a heritage name without Chinese is served")
    if n_srv != n_exp:
        bad.append(f"served entry counts {n_srv} differ from the coded rows {n_exp}")
    if bad:
        return [("FAIL", f"{len(bad)} problem(s) in culture_lists vs the CSVs: " + "; ".join(bad[:5]))]
    n = counts(cities)
    return [("PASS", f"culture_lists equal the CSV rows: {n_exp['famous_city']} 名城 prefectures, {n_exp['famous_within']} county-level 名城, "
                     f"{n_exp['world_heritage']} 世界遗产, {n_exp['scenic_5a']} 5A rows served"),
            ("PASS", f"culture_lists on {n['cities']} cities: famous_city {n['famous_city']}, famous_within {n['famous_within']}, "
                     f"world_heritage {n['world_heritage']}, scenic_5a {n['scenic_5a']}")]
