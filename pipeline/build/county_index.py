"""County → prefecture hints for the top-bar search: web/data/county_index.json.

The search finds 339 prefecture-level cities. A visitor who types a county-level name (昆山, 义乌) used to get only
"没有找到". This file maps county-level names to the prefecture-level city that holds them, but ONLY for counties the
repo's own data names: Guangdong's 122 县（市、区） from the 《广东统计年鉴2025》 county table (data/manual/web_county_gd_v24a.csv,
columns 所属地级市 and 县区名称). Nothing is guessed: a county the table does not list is not in the file, and the search
then says to search the prefecture instead.

Rows: [county name, cities.json id of the prefecture-level city].
"""

from __future__ import annotations

import csv
import json

from ..core.paths import DATA, WEB_DATA
from ..core.store import write_web

REQUIRES = ["cities.json"]
PRODUCES = ["county_index.json"]

SOURCE_CSV = DATA / "manual" / "web_county_gd_v24a.csv"
SOURCE_NOTE = "《广东统计年鉴2025》各县（市、区）表（广东 21 个地级市）"


def rows(cities: list[dict], path=SOURCE_CSV) -> list[list]:
    by_full = {c["name_full"]: c["id"] for c in cities if c.get("name_full")}
    seen, out = set(), []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            county, pref = (r["县区名称"] or "").strip(), (r["所属地级市"] or "").strip()
            if not county or county in seen:
                continue
            if pref not in by_full:
                raise ValueError(f"county_index: {county}: prefecture {pref!r} is not a city in cities.json")
            seen.add(county)
            out.append([county, by_full[pref]])
    return out


def build() -> None:
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    write_web("county_index.json", {"version": 1, "source": SOURCE_NOTE, "rows": rows(cities)})
