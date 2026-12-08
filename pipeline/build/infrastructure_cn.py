"""China's ports and airports for the map layer (infrastructure.json, hubs part only).

Same file shape as the US builder (infrastructure.py, disabled), so web/js/ext/layers reads it unchanged: `ports` and
`airports` are filled, `roads` and `rail` are empty (the layer tolerates that; there is no Chinese road or rail data).

Data: the Civil Aviation Administration's 2025 airport table (268 airports: passengers, cargo and mail, movements) and
the Ministry of Transport's 2025 port table (65 ports: cargo, containers; the 2025 table has no foreign-trade column), from
pipeline/sources/cn_hubs.py. Neither table has coordinates.

Position: each facility is placed at its CITY, not at the facility. The city is the row's six-digit code, looked up in
cities.json (id `cn<code>`, the prefecture list's point and its land cell). A row listing several cities uses the first
and keeps the rest in `cities`. A code that is not a city (a county-level city or a province-direct county) is placed
at the prefecture whose first four digits match it, when the list has one (喀什 653101 → 喀什地区 653100); otherwise the
facility stays in the file with `cell` null and is not drawn. No coordinate is ever guessed.

Missing values: a blank source cell is null, never 0. The Ministry's "…" (not published) is blank too; the "<1" marker is kept in the code for tables that use it, and none is used for 2025.

Tiers (icon size): airports by 2025 passengers, ports by 2025 cargo; see AIRPORT_TIERS and PORT_TIERS. Zoom levels at
which each shows are in web/js/ext/layers/model.js (SITE_RULES).
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ..sources.cn_hubs import UNDER_ONE

REQUIRES = ["_world", "cities.json", "caac_airports_2025", "mot_ports_2025"]
PRODUCES = ["infrastructure.json"]

# Passengers a year (people-times) → icon tier 0 largest. 15 / 26 / 38 / 189 airports.
AIRPORT_TIERS = [(30_000_000, "年旅客吞吐量 3000 万人次及以上"), (10_000_000, "1000 万至不足 3000 万人次"),
                 (2_000_000, "200 万至不足 1000 万人次"), (0, "不足 200 万人次")]
# Cargo a year in 万吨 → icon tier 0 largest. 9 / 13 / 43 ports.
PORT_TIERS = [(50_000, "年货物吞吐量 5 亿吨及以上"), (20_000, "2 亿至不足 5 亿吨"), (0, "不足 2 亿吨")]

RULES = {
    "airports": "民航局 2025 年全国民用运输机场生产统计公报附件中的 268 个运输机场，按旅客吞吐量排名。图标按所在城市的位置"
                "标注，不是机场本身的位置；一个城市有几个机场时，图标错开排在相邻格子里。",
    "ports": "交通运输部 2025 年港口货物、集装箱吞吐量表中的 65 个港口。图标按所在城市的位置标注，不是港口本身的位置"
             "（长江、运河沿线的港口尤其只是大致位置）；一个港口跨几个城市时，按第一个城市标注。",
}


def num(text: str | None):
    """Exact decimal text → int when whole, else float (digits kept); None stays None."""
    if text is None:
        return None
    d = Decimal(text)
    return int(d) if d == d.to_integral_value() and "." not in text else float(d)


def tier_of(value, tiers) -> int:
    for k, (floor, _) in enumerate(tiers):
        if value >= floor:
            return k
    return len(tiers) - 1


class Anchors:
    """A facility's city: code → cities.json row, with the parent-prefecture fallback."""

    def __init__(self, cities: list[dict], owner: list[int]):
        self.by_code = {c["code"]: c for c in cities if c.get("code")}
        self.owner = owner

    def find(self, codes: list[str]) -> dict | None:
        code = codes[0]
        c = self.by_code.get(code)
        how = "city"
        if c is None:
            same = sorted(k for k in self.by_code if k[:4] == code[:4] and k[4:] == "00")
            if len(same) != 1:
                return None
            c, how = self.by_code[same[0]], "parent"
        if not (isinstance(c.get("cell"), int) and self.owner[c["cell"]] >= 0):
            return None
        return {"code": c["code"], "name": c["name_full"], "cell": c["cell"], "x": c["x"], "y": c["y"], "how": how}


def _site_position(a: dict | None) -> dict:
    if a is None:
        return {"cell": None, "x": None, "y": None, "anchor": None, "anchor_code": None, "anchor_how": None}
    return {"cell": a["cell"], "x": a["x"], "y": a["y"], "anchor": a["name"], "anchor_code": a["code"],
            "anchor_how": a["how"]}


def _cities(row: dict) -> list[str]:
    return [c.strip() for c in row["city"].split(";")]


def make_airports(rows: list[dict], anchors: Anchors) -> list[dict]:
    out = []
    for r in sorted(rows, key=lambda r: r["rank"]):
        pax = None if r["passengers"] is None else int(r["passengers"])
        out.append({
            "id": f"ap{r['rank']:03d}", "name": r["name"], "province": r["province"], "city": _cities(r)[0],
            "cities": _cities(r), "codes": r["codes"], "rank": r["rank"], "year": r["year"],
            "passengers": pax, "cargo_t": num(r["cargo_t"]),
            "movements": None if r["movements"] is None else int(r["movements"]),
            "tier": tier_of(pax or 0, AIRPORT_TIERS), **_site_position(anchors.find(r["codes"])),
        })
    return out


def make_ports(rows: list[dict], anchors: Anchors) -> list[dict]:
    order = sorted(range(len(rows)), key=lambda k: (-Decimal(rows[k]["cargo_wan"]), k))
    rank = {k: i + 1 for i, k in enumerate(order)}
    out = []
    for k in order:
        r = rows[k]
        cargo = num(r["cargo_wan"])
        out.append({
            "id": f"pt{rank[k]:02d}", "name": r["name"], "province": r["province"], "city": _cities(r)[0],
            "cities": _cities(r), "codes": r["codes"], "rank": rank[k], "year": r["year"],
            "type": "coastal" if r["coastal"] else "inland", "cargo_wan": cargo,
            "foreign_wan": UNDER_ONE if r["foreign_wan"] == UNDER_ONE else num(r["foreign_wan"]),
            "teu_wan": UNDER_ONE if r["teu_wan"] == UNDER_ONE else num(r["teu_wan"]),
            "tier": tier_of(cargo, PORT_TIERS), **_site_position(anchors.find(r["codes"])),
        })
    return out


def build() -> None:
    world = load_interim("_world")
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    anchors = Anchors(cities, world["owner"])
    airports = make_airports(load_interim("caac_airports_2025")["rows"], anchors)
    ports = make_ports(load_interim("mot_ports_2025")["rows"], anchors)
    doc = {
        "version": 1,
        "vintage": {"ports": "交通运输部 2025 年港口货物、集装箱吞吐量", "airports": "民航局 2025 年全国民用运输机场生产统计公报"},
        "sources": ["mot_ports_2025", "caac_airports_2025"],
        "rules": RULES,
        "road_classes": [], "rail_tiers": [],
        "tiers": {"airports": [t for _, t in AIRPORT_TIERS], "ports": [t for _, t in PORT_TIERS]},
        "roads": [], "rail": [],
        "ports": ports, "airports": airports,
    }
    write_web("infrastructure.json", doc)
    off = [f"{s['name']}（{s['codes'][0]}）" for s in airports + ports if s["cell"] is None]
    parent = [s["name"] for s in airports + ports if s["anchor_how"] == "parent"]
    print(f"    {len(airports)} airports, {len(ports)} ports; {len(off)} left off the map (no city point): {', '.join(off) or 'none'}"
          f"; {len(parent)} placed at the parent prefecture: {', '.join(parent) or 'none'}")


# ------------------------------------------------------------------ check


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "infrastructure.json"
    if not path.exists():
        return [("NOTE", "infrastructure.json not built (optional)")]
    out = []
    doc = json.loads(path.read_text())
    for k in ("version", "vintage", "sources", "roads", "rail", "ports", "airports"):
        if k not in doc:
            out.append(("FAIL", f"infrastructure.json lacks '{k}'"))
    if out:
        return out
    wpath = Path(web_dir) / "world.json"
    world = json.loads(wpath.read_text()) if wpath.exists() else None
    owner = (world or {}).get("owner") or []
    n = len(owner)
    for key, want, nums in (("airports", 268, ("passengers", "cargo_t", "movements", "rank")),
                            ("ports", 65, ("cargo_wan", "foreign_wan", "teu_wan", "rank"))):
        sites = doc[key]
        probs = []
        if len(sites) != want:
            probs.append(f"{len(sites)} rows, expected {want}")
        if len({s.get("id") for s in sites}) != len(sites):
            probs.append("duplicate ids")
        for s in sites:
            c = s.get("cell")
            if c is not None and (not isinstance(c, int) or not 0 <= c < n or owner[c] < 0):
                probs.append(f"{s.get('id')}: cell {c!r} is not China land")
            if (c is None) != (s.get("x") is None):
                probs.append(f"{s.get('id')}: cell and x/y disagree")
            for k in nums:
                v = s.get(k)
                if v is not None and v != UNDER_ONE and (isinstance(v, bool) or not isinstance(v, (int, float))):
                    probs.append(f"{s.get('id')}: {k} is {v!r}")
                if v == 0 and k != "rank":
                    probs.append(f"{s.get('id')}: {k} is 0 (a blank must be null)")
        if probs:
            out.append(("FAIL", f"infrastructure.json {key}: {len(probs)} problems, e.g. {probs[:3]}"))
        else:
            placed = sum(s["cell"] is not None for s in sites)
            out.append(("PASS", f"infrastructure.json {key}: {len(sites)} rows, {placed} on the map"))
    marks = [(s["name"], k) for s in doc["ports"] for k in ("foreign_wan", "teu_wan") if s.get(k) == UNDER_ONE]
    out.append(("PASS" if not marks else "FAIL", f"infrastructure.json ports: {len(marks)} cells marked under 1: {marks}"))
    subtotal = [s["name"] for s in doc["ports"] if s["name"].endswith(("合计", "总计"))]
    out.append(("PASS" if not subtotal else "FAIL", f"infrastructure.json ports: {len(subtotal)} subtotal rows: {subtotal}"))
    if doc["roads"] or doc["rail"]:
        out.append(("FAIL", "infrastructure.json: roads and rail must be empty in the China build"))
    return out
