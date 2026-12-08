"""China's World Heritage sites for the map's wonders layer (wonders.json).

Same file shape as the US builder (wonders.py, disabled and untouched) where the frontend reads it
(web/js/ext/layers/model.js: `wonders: [{id, name, kind, cell, ...}]`), plus what the Chinese tooltip needs and an
`unplaced` list for the almanac.

Data: the 61 China rows of data/manual/web_culture_world_heritage.csv (UNESCO list; Chinese names, 所在地 and 类别 from the
Ministry of Culture and Tourism data service; interim source `cn_world_heritage`), the same file that fills each city's
文化名录 block (build/culture_lists.py). Nothing is added to it: no coordinates, no descriptions, no visitor numbers.

The published rule (text in the file's `rule`, quoted by the layer switch and the almanac): all 61 are in, none chosen.
A site is PLACED only when the file gives it exactly one 地级代码 and that code is a city of the map (cities.json, the
prefecture list). Its `cell` is that city's cell, the same method as the ports and airports (infrastructure_cn.py): the
icon belongs to the city, and the frontend's site layout (ext/layers/model.js) draws it on a free hex next to the city
tile; several sites of one city (北京 has four) are laid out around it by that same code. There is no x/y here on
purpose: the file has no coordinates and the city's point is not the site's. A site with no code (several places, a
location the sources do not print, or no Chinese name) is listed in `unplaced`, never drawn.

kind: 文化 → landmark; 自然 → natural; 混合 → natural (the tooltip says 文化与自然混合遗产, from `category`).
`order` is the inscription order (first 列入年份, earlier first, then file order) among the placed sites; it only decides
who picks a hex first and never shows as a rank. Motifs are chosen in the frontend by a keyword rule on the name.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .culture_lists import CJK, read_heritage

REQUIRES = ["_world", "cities.json", "cn_world_heritage"]
PRODUCES = ["wonders.json"]

KIND = {"文化": "landmark", "自然": "natural", "混合": "natural"}
MIXED_SUFFIX = "（文化和自然混合遗产）"  # printed on the 混合 rows' names; the category line says it instead
FORBIDDEN_KEYS = {"x", "y", "lon", "lat", "lng", "latitude", "longitude", "coords", "coordinates", "cells"}
WHC_URL = re.compile(r"https://whc\.unesco\.org/en/list/(\d+)/")
MCT_PAGE = re.compile(r"页面\s*(https://sjfw\.mct\.gov\.cn/site/dataservice/\w+)")
SHORT_CUT = re.compile(r"[（(].*?[）)]|(——|：).*$")  # plate text: drop brackets and a subtitle after ——, ：


def rule_text(total: int, placed: int, unplaced: int) -> str:
    """The published rule. The counts are computed from the data, never typed."""
    return (f"联合国教科文组织《世界遗产名录》中的中国遗产，全部 {total} 处，不作挑选。其中 {placed} 处位于单一地级市，标在该市所在格附近；"
            f"其余 {unplaced} 处跨多个地市（如长城、大运河）或来源没有印出所在地，没有官方坐标前暂不标在图上。"
            "位置是示意，不是遗产的实际坐标。")


def first_year(text: str) -> int:
    return min(int(y) for y in re.findall(r"\d{4}", text))


def make(rows: list[dict], cities: list[dict], owner: list[int]) -> dict:
    by_code = {c["code"]: c for c in cities if c.get("code")}
    placed, unplaced = [], []
    for k, d in enumerate(rows):
        c = by_code.get(d["地级代码"]) if d["地级代码"] else None
        if c is not None and not (isinstance(c.get("cell"), int) and owner[c["cell"]] >= 0):
            c = None
        urls = d["来源直链"]
        m_whc, m_mct = WHC_URL.search(urls), MCT_PAGE.search(urls)
        if c is None:
            unplaced.append({
                "name": d["名称"].removesuffix(MIXED_SUFFIX), "zh": bool(CJK.search(d["名称"])), "category": d["类别"], "year": d["列入年份"],
                "location": d["所在省"] or None,
                "reason": ("来源没有印出所在地" if not d["所在省"] else
                           "地级代码不在地图的城市表里" if d["地级代码"] else "没有对应到单一地级行政区"),
                "url": m_whc.group(0) if m_whc else None,
            })
            continue
        name = d["名称"].removesuffix(MIXED_SUFFIX)
        placed.append({
            "id": f"whc-{m_whc.group(1)}" if m_whc else f"whc-row{k + 1}",
            "name": name, "short": SHORT_CUT.sub("", name).strip() or name,
            "kind": KIND[d["类别"]], "rule": "world_heritage", "category": d["类别"], "year": d["列入年份"],
            "location": d["所在省"], "city": c["name_full"], "city_code": c["code"], "cell": c["cell"],
            "urls": {"unesco": m_whc.group(0) if m_whc else None, "mct": m_mct.group(1) if m_mct else None},
            "_key": (first_year(d["列入年份"]), k),
        })
    placed.sort(key=lambda w: w["_key"])
    for n, w in enumerate(placed, 1):
        w["order"] = n
        del w["_key"]
    text = rule_text(len(rows), len(placed), len(unplaced))
    return {
        "version": 1,
        "vintage": "联合国教科文组织《世界遗产名录》，截至 2026 年 7 月",
        "sources": ["cn_world_heritage"],
        "rule": text,
        "rules": [{"id": "world_heritage", "kind": "landmark", "curated": False, "text": text}],
        "counts": {"total": len(rows), "placed": len(placed), "unplaced": len(unplaced)},
        "wonders": placed,
        "unplaced": unplaced,
    }


def build() -> None:
    world = load_interim("_world")
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    doc = make(read_heritage(), cities, world["owner"])
    write_web("wonders.json", doc)
    c = doc["counts"]
    print(f"    {c['placed']} placed, {c['unplaced']} unplaced of {c['total']} World Heritage sites")


# ------------------------------------------------------------------ check


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "wonders.json"
    if not path.exists():
        return [("NOTE", "wonders.json not built (optional)")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for k in ("version", "vintage", "sources", "rule", "counts", "wonders", "unplaced"):
        if k not in doc:
            out.append(("FAIL", f"wonders.json lacks '{k}'"))
    if out:
        return out
    cities = {c["code"]: c for c in json.loads((Path(web_dir) / "cities.json").read_text(encoding="utf-8")) if c.get("code")}
    rows = read_heritage()
    ws, un = doc["wonders"], doc["unplaced"]
    bad: list[str] = []
    if len(ws) + len(un) != len(rows) or doc["counts"] != {"total": len(rows), "placed": len(ws), "unplaced": len(un)}:
        bad.append(f"counts: {len(ws)} placed + {len(un)} unplaced vs {len(rows)} rows in the file, counts {doc['counts']}")
    if doc["rule"] != rule_text(len(rows), len(ws), len(un)):
        bad.append("rule text does not carry the computed counts")
    ids = [w["id"] for w in ws]
    if len(set(ids)) != len(ids) or len({w["name"] for w in ws}) != len(ws):
        bad.append("a site is placed twice")
    names_un = {u["name"] for u in un}
    printed = {r["名称"].removesuffix(MIXED_SUFFIX) for r in rows}
    if not names_un <= printed or any(w["name"] in names_un for w in ws):
        bad.append("an unplaced name is not in the file, or a site is both placed and unplaced")
    expect = {r["名称"].removesuffix(MIXED_SUFFIX) for r in rows if r["地级代码"] in cities}
    got = {w["name"] for w in ws}
    if got != expect:
        bad.append(f"placed sites differ from the rows with a city code: {sorted(got ^ expect)[:3]}")
    for w in ws:
        c = cities.get(w["city_code"])
        if c is None or c["cell"] != w["cell"] or c["name_full"] != w["city"]:
            bad.append(f"{w['name']}: city {w['city_code']} is not on the map at cell {w['cell']}")
        if KIND.get(w["category"]) != w["kind"]:
            bad.append(f"{w['name']}: kind {w['kind']} does not match category {w['category']}")
        if FORBIDDEN_KEYS & set(w):
            bad.append(f"{w['name']}: carries a coordinate field {sorted(FORBIDDEN_KEYS & set(w))}")
    if [w["order"] for w in ws] != list(range(1, len(ws) + 1)):
        bad.append("order is not 1..N")
    text = json.dumps(doc, ensure_ascii=False)
    for forbidden in ("refs/", "/Users/", "incoming/", "qwen-agent"):
        if forbidden in text:
            bad.append(f"a served text shows a working path ({forbidden})")
    if bad:
        return [("FAIL", f"wonders.json: {len(bad)} problem(s): " + "; ".join(bad[:4]))]
    return [("PASS", f"wonders.json: {len(ws)} placed + {len(un)} unplaced = {len(rows)} sites in the file; every city is on the map, "
                     "no site twice, no coordinate fields")]
