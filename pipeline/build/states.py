"""Provinces (the map's "states"): label anchor, land-cover shares and NBS statistics; and nation.json.

The 34 provincial-level divisions of world.json `states`, in the same order (GB/T 2260 code). The 31 mainland
provinces get the NBS figures (2020 census population; 2024 GDP, employment and most of the rest, 2023 culture, museums and libraries; each
field keeps its own year, see build/china_stats.py),
matched to the CSV's rows by the short Chinese name, one to one. Taiwan, Hong Kong and Macau are always null.
Growth is null (no growth source). Ranks are among the 31 provinces with data. nation.json's totals are the sum of
the 31 provinces, labelled as such: NBS's national figures differ slightly. Missing data is null, never 0.

The label anchor is the province's "pole of inaccessibility" on the hex map (the hex farthest from the border, by hex
steps, or one nearly as deep that fits a bigger name), turned along the province's long axis when that helps, and
sized to fit the run of the province's own hexes through the anchor. `size` assumes ~1 em per Chinese character
(0.6 em for Latin ones); the 14 km minimum can exceed very small regions (Macau), so the frontend still clamps or
hides those labels.
"""

from __future__ import annotations

import math
from collections import deque

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from . import china_stats as cs

REQUIRES = ["_world", "natural_earth", *cs.NBS_SOURCES]
PRODUCES = ["states.json", "nation.json"]

# What each source field is called in the sentence that names the fields whose year differs from the GDP year.
FIELD_NAMES = {"culture_workers": "文化从业人员", "museum_count": "国有博物馆", "museum_visits": "国有博物馆参观人次",
               "library_count": "公共图书馆", "library_holdings": "公共图书馆总藏量",
               "grain_output": "粮食总产量", "rd_spending": "研发经费"}

MIN_LABEL_KM, MAX_LABEL_KM = 14.0, 110.0  # suggested font height range, map km


def em_width(name: str) -> float:
    """Label width in em: 1 per CJK character, 0.6 per other character."""
    return sum(1.0 if ord(ch) >= 0x2E80 else 0.6 for ch in name)


def label_anchor(grid: HexGrid, owner: list[int], s: int, name: str) -> dict | None:
    """{x, y, angle, size} for state index `s`, or None if it owns no hex (e.g. DC).

    angle: degrees, clockwise on screen (y down), in (-90, 90]. size: suggested font height in map km.
    """
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
    # Multi-source BFS from the border hexes inward.
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        if len(nb) < 6 or any(owner[n] != s for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if owner[n] == s and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)

    # Principal axis of the hex centres. Labels stay horizontal unless tilting them
    # along a clearly elongated state (at most 45°) allows a much bigger name.
    sxx = sum((p[0] - mx) ** 2 for p in pts.values())
    syy = sum((p[1] - my) ** 2 for p in pts.values())
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts.values())
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)  # (-90°, 90°], clockwise on screen
    angles = [0.0] + ([theta] if 1 <= abs(math.degrees(theta)) <= 45 else [])
    step = grid.radius / 4

    def reach(x: float, y: float, ux: float, uy: float) -> float:
        """Distance (km) from (x, y) along (ux, uy) before leaving the state's hexes."""
        t = 0.0
        while True:
            c = grid.cell_at(x + (t + step) * ux, y + (t + step) * uy)
            if c < 0 or owner[c] != s:
                return t + step / 2
            t += step

    def fit(c: int, t: float) -> float:
        """Font height (km) for a label centred on hex c at angle t: the name's width (see em_width)
        over 90% of the local run through c, and no taller than 80% of the local breadth.
        The run is then re-measured along the label's top and bottom edges (twice), so the
        whole box, not just its centre line, stays inside the state."""
        (x, y), ux, uy = pts[c], math.cos(t), math.sin(t)
        across = 2 * min(reach(x, y, -uy, ux), reach(x, y, uy, -ux))
        h, offsets = 0.8 * across, [0.0]
        for _ in range(3):
            along = min(
                2 * min(reach(x - o * uy, y + o * ux, ux, uy), reach(x - o * uy, y + o * ux, -ux, -uy))
                for o in offsets
            )
            h = min(h, 0.9 * along / max(em_width(name), 2.4))
            offsets = [0.0, h / 2, -h / 2]
        return h

    # Candidates: the pole of inaccessibility and hexes nearly as deep; pick the one (and angle)
    # that fits the biggest label, a tilted label only if it is 25% bigger than a flat one.
    far = max(dist.values())
    best = None
    for c in cells:
        if dist[c] < far - 1:
            continue
        for t in angles:
            size = fit(c, t) / (1.25 if t else 1.0)
            score = (round(size), -math.hypot(pts[c][0] - mx, pts[c][1] - my))
            if best is None or score > best[0]:
                best = (score, c, t, size * (1.25 if t else 1.0))
    _, pole, angle, size = best
    px, py = pts[pole]
    return {
        "x": round(px, 1),
        "y": round(py, 1),
        "angle": round(math.degrees(angle), 1),
        "size": round(max(MIN_LABEL_KM, min(MAX_LABEL_KM, size)), 1),
    }


PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]


def land_shares(world: dict, s: int) -> dict | None:
    """Mean world `pct` (0..100) over the province's cells with land-cover samples, as 0..1 fractions."""
    pct, cover, owner = world.get("pct"), world.get("cover"), world["owner"]
    if not pct or not cover:
        return None
    cells = [i for i, o in enumerate(owner) if o == s and cover[i]]
    if not cells:
        return None
    return {k: round(sum(pct[k][i] for i in cells) / len(cells) / 100, 3) for k in PCT_KEYS}


def add_ranks(states: list[dict]) -> None:
    """ranks: per yield, 1 = largest among the provinces with a value (ties keep code order); null where null. Each yield
    has one year for all provinces, so a rank never compares two years."""
    for y in cs.YIELDS:
        k = y["key"]
        have = sorted((s for s in states if s["yields"][k] is not None), key=lambda s: -s["yields"][k])
        for s in states:
            s["ranks"][k] = None
        for r, s in enumerate(have, 1):
            s["ranks"][k] = r


def build() -> None:
    world = load_interim("_world")
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    meta = {p["code"]: p for p in load_interim("natural_earth")["provinces"]}
    tables = {sid: load_interim(sid) for sid in cs.NBS_SOURCES}
    rows = cs.merge_rows(tables)
    years = cs.merge_years(tables)

    # The CSV's 31 rows and the map's provinces with statistics must match one to one, by short name.
    with_stats = {meta[c]["name"]: c for c in world["states"] if not meta[c]["null_stats"]}
    if set(rows) != set(with_stats):
        raise ValueError(f"NBS rows and map provinces differ: only in CSV {sorted(set(rows) - set(with_stats))}, "
                         f"only on the map {sorted(set(with_stats) - set(rows))}")

    states = []
    for i, code in enumerate(world["states"]):
        p = meta[code]
        states.append(
            {
                "code": code,
                "abbr": p["abbr"],
                "abbr_zh": p["abbr_zh"],
                "name": p["name"],
                "name_zh": p["name_zh"],
                "name_en": p["name_en"],
                **cs.province_figures(None if p["null_stats"] else rows[p["name"]], years),
                "growth": None,
                "growth_years": None,
                "ranks": {},
                "label": label_anchor(grid, owner, i, p["name"]),
                "land": land_shares(world, i),
                "energy": None,
            }
        )
    add_ranks(states)
    write_web("states.json", states)
    no_label = [s["abbr"] for s in states if not s["label"]]
    print(f"    {len(states)} provinces, {len(rows)} with NBS figures"
          + (f"; no hexes (no label anchor): {', '.join(no_label)}" if no_label else ""))

    ne_vintage = load_interim_payload("natural_earth")["vintage"]
    pop_vintage = load_interim_payload("nbs_census2020")["vintage"]
    gdp_vintage = load_interim_payload("nbs_yearbook2025_t3_9")["vintage"]
    yields, fields = cs.resolve(years)
    # The rest of the figures are 国家统计局 data of one year each; the years that are not the GDP year are named.
    other = sorted({(y, k) for k, y in years.items() if k != "population" and y != years["gdp"]})
    other_text = "；".join(f"{y} 年：" + "、".join(sorted({FIELD_NAMES[k] for yy, k in other if yy == y})) for y in sorted({y for y, _ in other}))
    write_web(
        "nation.json",
        {
            "vintage": f"31 个省、自治区、直辖市（不含香港、澳门特别行政区和台湾省）合计：人口为{pop_vintage}；其余为国家统计局 {years['gdp']} 年数据（{other_text}）",
            "year": years["gdp"],
            "population_vintage": f"{pop_vintage}，国家统计局",
            "gdp_vintage": gdp_vintage,
            "city_vintage": f"地级行政区坐标为 GeoNames（CC BY 4.0）；{ne_vintage} 居民点，人口为 POP_MAX 估计值（年份不一，未注明单一年份），对不上的城市无人口数据",
            "total_label": "31 个省（区、市）合计",
            "total_note": "合计为国家统计局各表中 31 个省、自治区、直辖市（不含香港、澳门特别行政区和台湾省）之和，不是全国数：两者因四舍五入和未分省部分略有出入。"
            f"人口为 {years['population']} 年普查数，多数为 {years['gdp']} 年数，{other_text}。",
            "nation": cs.total_of([s for s in states if s["population"] is not None], years),
            "yields": yields,
            "industries": cs.INDUSTRIES,
            "gdp_industries": cs.INDUSTRIES,
            "fields": fields,
            "currency": "CNY",
        },
    )
