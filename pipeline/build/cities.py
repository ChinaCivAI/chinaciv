"""Cities = the official list of China's cities (prefecture level and above), plus Taiwan from Natural Earth.

The set is the 340 rows of `data/manual/prefectures_geo.csv` (source `geonames_prefectures`): the 333 prefecture-level
units, the 4 municipalities, Hong Kong and Macau, with coordinates from GeoNames, and Taipei. Taiwan has no official list
here, so its cities stay Natural Earth's 1:10m populated places (Taipei is the CSV's row and Natural Earth's place, kept
once, as Natural Earth's). Every other Natural Earth place on the mainland is dropped.

Each city keeps its true position (x, y) and gets one land cell for its banner: the cell under the place, snapped to the
nearest land cell of its own province when that is water, foreign or another province's (the province is the CSV's
province code; for Taiwan it is the Natural Earth country code), and nudged up to 2 rings away when a more important
city already holds it. `cell_adjust` records what happened to each city's cell.

Names: `name_zh` is the short Chinese name, `name_full` the full one (大理白族自治州). `name_en` is Natural Earth's English
name when a Natural Earth place of the same Chinese name exists, else null (nothing is romanised by guesswork).
Population: Natural Earth's POP_MAX only when a Natural Earth place of the same Chinese name lies in the SAME province
(GeoNames' own population column is never used); `data/manual/prefectures_stats.csv`, if present, wins over it
(`population_source` says which; a census figure also carries `population_note`, the publisher line of its CSV row).
Pinyin (`pinyin*` fields) comes from `data/manual/pinyin_v5.csv`, matched by short name. Missing is null, never 0. There is no other economic source, so economic fields,
growth and the population series are null; GDP is read from the stats file when it has it. The footprint is the banner
cell alone and `counties` is empty. Provincial capitals come from the explicit PROVINCE_CAPITALS list below (and must
agree with the CSV's flags), not from Natural Earth's flags. Cities are listed in label-priority order (`label_rank`):
national capital, municipalities, provincial capitals (with Hong Kong and Macau), then by population where known, then
by code. See docs/DATA_CONTRACTS.md.

The four municipalities (直辖市: 北京, 天津, 上海, 重庆) are the one case where the city IS the province-level unit (city
code 310000, province code 31, one boundary). They take the province record of states.json as their own figures
(`adopt_province_figures`, run after the ranks): yields, gdp, gdp_year, gdp_by_industry, employed, the three-sector jobs
(`jobs_by_sector`; the city `jobs` field is the 20-industry schema and stays null), income, grain, R&D, electricity,
colleges and land shares, with `figures_from: "province"`. Ranks among cities stay null for them (only four cities would
have the figure); the province-level ranks are kept apart as `province_ranks` out of `province_rank_of`.
"""

from __future__ import annotations

import csv
import json
import math
from decimal import Decimal, InvalidOperation

from ..core.geo import BandShape, MapProjection, ShapeIndex
from ..core.hexgrid import HexGrid
from ..core.paths import ROOT, WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from .city_census_people import attach_census_people, read_census_people
from .city_economy import attach_economy, read_all_records
from .city_living import attach_air, attach_house, read_air168, read_house70
from . import city_urban
from .culture_lists import attach_culture_lists, build_culture_lists, counts as culture_counts, read_famous, read_heritage, read_scenic
from .yields import YIELDS, economy

REQUIRES = ["_world", "natural_earth", "geonames_prefectures", "cn_city_census2020", "cn_city_pinyin", "cn_city_economy2023",
            "cn_city_census_people_2020", "cn_city_house70_2023_12", "cn_city_air168_2023", "cn_famous_cities", "cn_world_heritage", "cn_scenic_5a",
            "cn_mohurd_build_2025", "cn_mohurd_metro_2025", "cn_municipal_bulletins_2025", "caac_airports_2025", "mot_ports_2025", "states.json"]
PRODUCES = ["cities.json"]  # nation.json is written by build/states.py (the province totals)

REGION_OF_A3 = {"TWN": "71", "HKG": "81", "MAC": "82"}
NATIONAL_CAPITAL = ("CHN", "Admin-0 capital")  # Beijing
# Provincial capitals: an explicit list (province code → Natural Earth NAME_ZH of its capital), not Natural Earth's
# FEATURECLA, which marks Fushun (Liaoning) and Zhaotong (Yunnan) as admin-1 capitals and Beijing only as the national
# capital. The 31 mainland provincial-level capitals (a municipality is its own capital) plus Taipei for Taiwan.
# Hong Kong and Macau are not in the list. The build fails unless each one matches exactly one place in its province.
PROVINCE_CAPITALS = {
    "11": "北京", "12": "天津", "13": "石家庄", "14": "太原", "15": "呼和浩特", "21": "沈阳", "22": "长春",
    "23": "哈尔滨", "31": "上海", "32": "南京", "33": "杭州", "34": "合肥", "35": "福州", "36": "南昌", "37": "济南",
    "41": "郑州", "42": "武汉", "43": "长沙", "44": "广州", "45": "南宁", "46": "海口", "50": "重庆", "51": "成都",
    "52": "贵阳", "53": "昆明", "54": "拉萨", "61": "西安", "62": "兰州", "63": "西宁", "64": "银川", "65": "乌鲁木齐",
    "71": "台北",
}


def ring_search(grid: HexGrid, start: int, max_rings: int):
    """Yield (ring, cell) for every cell within `max_rings` steps of `start`, nearest rings first."""
    seen = {start}
    frontier = [start]
    yield 0, start
    for ring in range(1, max_rings + 1):
        nxt = []
        for c in frontier:
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
                    yield ring, n
        frontier = nxt


def nearest_land(grid: HexGrid, owner: list[int], cell: int, x: float, y: float, state: int, max_rings=10):
    """Nearest Chinese land cell to (x, y) that belongs to `state`: the first ring holding one, plus one more ring.
    If `state` has no cell within `max_rings`, the nearest Chinese land cell of any province. -1 if there is none."""
    own_ring = other_ring = None
    own = other = None
    for ring, c in ring_search(grid, cell, max_rings):
        if own_ring is not None and ring > own_ring + 1:
            break
        if owner[c] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(c))
        d = math.hypot(cx - x, cy - y)
        if owner[c] == state:
            own_ring = ring if own_ring is None else own_ring
            if own is None or d < own[0]:
                own = (d, c)
        elif other_ring is None or ring <= other_ring + 1:
            other_ring = ring if other_ring is None else other_ring
            if other is None or d < other[0]:
                other = (d, c)
    best = own or other
    return best[1] if best else -1


def province_at(idx: ShapeIndex, codes: list[str], x: float, y: float) -> str | None:
    """GB/T 2260 code of the province outline containing map point (x, y), or None."""
    k = idx.locate(x, y)
    return codes[k] if k >= 0 else None


def free_cell(grid: HexGrid, owner, taken: set, cell: int, x: float, y: float, state: int, max_rings=2):
    """Nearest untaken land cell within `max_rings`, preferring `state`; None if there is none."""
    best = None
    for ring, c in ring_search(grid, cell, max_rings):
        if owner[c] < 0 or c in taken:
            continue
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != state, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else None


PEERS = 5
RANK_KEYS = ["population", "gdp", "gdp_per_capita", "growth"] + [y["key"] for y in YIELDS]


def is_census(c: dict) -> bool:
    """The cohort for population ranks and peers: a 2020 census count (Natural Earth estimates are another measure)."""
    return c.get("population_source") == "census2020" and c.get("population") is not None


def add_ranks(cities: list[dict]) -> None:
    """ranks: 1 = highest among all cities, null where the value is null (cities are sorted by population,
    so ties keep population order). Exception, `population`: ranked among the census-2020 cities only (null for an
    estimate or no figure), standard competition ranking, so equal populations share the smaller rank (the same rule
    as web/js/populationRank.js). peers: the PEERS census cities closest in population (by ratio); none for a city
    that is not a census city."""
    def value(c, key):
        if key == "gdp_per_capita":
            return c["gdp"] / c["population"] if c.get("gdp") is not None and c.get("population") else None
        if key == "population":
            return c["population"] if is_census(c) else None
        if key in ("gdp", "growth"):
            return c.get(key)
        return c["yields"].get(key)

    for c in cities:
        c["ranks"] = {}
    for key in RANK_KEYS:
        have = [c for c in cities if value(c, key) is not None]
        have.sort(key=lambda c: -value(c, key))  # stable: ties stay in population order
        for r, c in enumerate(have, 1):
            c["ranks"][key] = r
        if key == "population":
            for c in have:
                c["ranks"][key] = 1 + sum(1 for o in have if o["population"] > c["population"])
        for c in cities:
            c["ranks"].setdefault(key, None)
    census = [c for c in cities if is_census(c)]
    for c in cities:
        if not is_census(c):
            c["peers"] = []
            continue
        lp = math.log(c["population"])
        near = sorted((abs(math.log(o["population"]) - lp), k) for k, o in enumerate(census) if o is not c)
        c["peers"] = [census[k]["id"] for _, k in near[:PEERS]]


# Province fields a municipality takes over unchanged (same meaning, same source and year as in states.json).
MUNICIPALITY_FIELDS = ["yields", "gdp", "gdp_year", "gdp_by_industry", "employed", "stats_year", "population_year", "years",
                       "disposable_income",
                       "grain_output", "rd_spending", "electricity", "colleges", "museum_count", "museum_visits", "library_count",
                       "library_holdings", "land"]


def adopt_province_figures(cities: list[dict], states: list[dict]) -> int:
    """For each 直辖市 take the province-level record (matched by the first two digits of the city code) as the city's
    own figures. Call after `add_ranks`: the ranks among cities stay null for these four, because only four cities
    would have the figure; `province_ranks` carries the rank among the provinces with data instead. Fields whose schema
    differs are not forced: the city `jobs` stays the (null) 20-industry object and the province's three sectors go to
    `jobs_by_sector`. Returns how many cities were filled."""
    by_code = {s["code"]: s for s in states}
    of = sum(1 for s in states if (s.get("yields") or {}).get("gold") is not None)
    n = 0
    for c in cities:
        if c.get("type") != MUNICIPALITY:
            continue
        st = by_code.get(c["code"][:2])
        if st is None or st.get("population") is None:
            raise RuntimeError(f"{c['name']}: no province-level record with figures for code {c['code'][:2]}")
        if c["gdp"] is not None:
            raise RuntimeError(f"{c['name']}: already has its own GDP; refusing to overwrite it with the province's")
        if c["population_source"] != "census2020" or c["population"] != st["population"]:
            raise RuntimeError(f"{c['name']}: the city census population differs from the province's; they must be one figure")
        for k in MUNICIPALITY_FIELDS:
            v = st.get(k)
            c[k] = dict(v) if isinstance(v, dict) else v
        c["jobs_by_sector"] = dict(st["jobs"])
        c["province_ranks"] = dict(st["ranks"])
        c["province_rank_of"] = of
        c["figures_from"] = "province"
        n += 1
    return n


STATS_PATH = ROOT / "data" / "manual" / "prefectures_stats.csv"
STATS_HEADER = ["code", "pop_2020_census", "gdp_2023_yi"]
STATS_HEADER_SOURCE = STATS_HEADER + ["pop_source"]  # the optional fourth column: who published the census figure
PINYIN_PATH = ROOT / "data" / "manual" / "pinyin_v5.csv"
PINYIN_HEADER = ["名称", "官方全称", "带声调拼音", "不带声调拼音", "首字母缩写", "读音待确认", "官方罗马字母拼写", "备注"]
CENSUS_NOTE = "2020 年第七次全国人口普查"  # shown as the source of a census population (population_source "census2020")
YI = Decimal(10) ** 8  # one 亿 yuan
MUNICIPALITY = "直辖市"
SAR_CODES = {"810000", "820000"}  # Hong Kong and Macau: label priority of a provincial capital, flag stays false


def read_stats(path=STATS_PATH) -> dict[str, dict]:
    """The optional per-city figures file: {code: {"population": int|None, "gdp": int|None, "source": str|None}}
    (gdp in yuan).

    Columns code, pop_2020_census (persons), gdp_2023_yi (亿元) and, optionally, pop_source (the publisher line of the
    census figure). A blank cell is None (missing); a figure that is not a positive number is an error (a missing figure
    is never written as 0). No file means no figures: {}."""
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    if not rows or rows[0] not in (STATS_HEADER, STATS_HEADER_SOURCE):
        raise ValueError(f"{path}: expected header {STATS_HEADER} (plus pop_source), got {rows[0] if rows else 'nothing'}")
    width = len(rows[0])
    out: dict[str, dict] = {}
    for r in rows[1:]:
        if len(r) != width:
            raise ValueError(f"{path}: row {r} does not have {width} cells")
        code = r[0].strip()
        if code in out:
            raise ValueError(f"{path}: duplicate code {code}")
        vals = []
        for cell in r[1:3]:
            cell = cell.strip()
            try:
                v = Decimal(cell) if cell else None
            except InvalidOperation:
                raise ValueError(f"{path}: {code}: {cell!r} is not a number") from None
            if v is not None and v <= 0:
                raise ValueError(f"{path}: {code}: {cell!r} must be positive (leave the cell blank for no figure)")
            vals.append(v)
        pop, gdp = vals
        source = r[3].strip() or None if width == 4 else None
        out[code] = {"population": None if pop is None else int(pop),
                     "gdp": None if gdp is None else int(gdp * YI),
                     "source": source if pop is not None else None}
    return out


def read_pinyin(path=PINYIN_PATH) -> dict[str, dict]:
    """The optional pinyin file: {short name: {pinyin, pinyin_plain, pinyin_initials, pinyin_roman, pinyin_unsure}}.

    `pinyin` is the toned form, `pinyin_plain` the lowercase toneless one (syllables spaced), `pinyin_roman` the official
    romanisation where the file gives one. `pinyin_unsure` is true for a name whose reading 读音待确认 flags as unconfirmed:
    it stays searchable, but the map does not display its toned form. A blank cell is None. No file means {}."""
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    if not rows or rows[0] != PINYIN_HEADER:
        raise ValueError(f"{path}: expected header {PINYIN_HEADER}, got {rows[0] if rows else 'nothing'}")
    out: dict[str, dict] = {}
    for r in rows[1:]:
        if len(r) != len(PINYIN_HEADER):
            raise ValueError(f"{path}: row {r} does not have {len(PINYIN_HEADER)} cells")
        name = r[0].strip()
        if name in out:
            raise ValueError(f"{path}: duplicate name {name}")
        if r[5].strip() not in ("是", "否"):
            raise ValueError(f"{path}: {name}: 读音待确认 must be 是 or 否, got {r[5]!r}")
        out[name] = {"pinyin": r[2].strip() or None, "pinyin_plain": r[3].strip().lower() or None,
                     "pinyin_initials": r[4].strip().lower() or None, "pinyin_roman": r[6].strip() or None,
                     "pinyin_unsure": r[5].strip() == "是"}
    return out


def _near(rows, p):
    """The NE place in `rows` closest to the (lon, lat) of prefecture row `p`."""
    return min(rows, key=lambda q: (q["lon"] - p["lon"]) ** 2 + (q["lat"] - p["lat"]) ** 2)


def make_cities(prefectures: list[dict], ne_places: list[dict], stats: dict | None = None,
                pinyin: dict | None = None) -> list[dict]:
    """City records (without x, y, cell, ranks or order) from the prefecture rows and Natural Earth places.

    `ne_places`: Natural Earth places, each with `_region` (GB/T 2260 province code of the place, or None). Mainland, Hong
    Kong and Macau cities are the prefecture rows; Taiwan's are the Natural Earth places in region 71, with Taipei
    named from its row. Pure: no grid, no files."""
    stats = stats or {}
    pinyin = pinyin or {}
    by_name: dict[str, list[dict]] = {}
    for p in ne_places:
        if p["name_zh"]:
            by_name.setdefault(p["name_zh"], []).append(p)
    cities = []

    def blank(**kw):
        c = {"metro": None, "states": [], "province_capital": False, "capital": False, **economy({}),
             "growth": None, "growth_years": None, "counties": [], "pop_series": None, "cell_adjust": None,
             "population_note": None, "pinyin": None, "pinyin_plain": None, "pinyin_initials": None,
             "pinyin_roman": None, "pinyin_unsure": False,
             # filled by city_economy.attach_economy for the cities of the economy files (qwen_city_gdp_v11.csv, web_city_gdp_v*.csv, web_city_latest_*.csv): the newest year's record; never computed
             "city_economy": None,
             # filled by city_living.attach_house / attach_air (data/manual/qwen_city_house70_v14.csv, qwen_city_air168_v14.csv); never computed
             "house_price_index": None, "air_quality_rank": None,
             # filled by city_census_people.attach_census_people (data/manual/web_city_census_people_v1.csv): strings as printed; never computed
             "census_people": None,
             # filled by culture_lists.attach_culture_lists (data/manual/web_culture_{famous_cities,world_heritage,scenic_5a}.csv); never computed
             "culture_lists": None,
             # filled by city_urban.attach (data/manual/mohurd_city_{build,metro}_2025.csv and the airport and port tables) and attach_municipal
             # (data/manual/web_municipal_bulletin_2024_2025.csv): strings as printed; never computed
             "urban": None, "municipal_figures": None,
             # filled only for the four municipalities by adopt_province_figures
             "figures_from": None, "stats_year": None, "population_year": None, "years": None, "jobs_by_sector": None, "disposable_income": None,
             "grain_output": None, "rd_spending": None, "electricity": None, "colleges": None, "museum_count": None,
             "museum_visits": None, "library_count": None, "library_holdings": None, "land": None,
             "province_ranks": None, "province_rank_of": None}
        c.update(kw)
        return c

    for row in prefectures:
        region = row["province_code"][:2]
        if region == "71":
            hits = [p for p in ne_places if p["_region"] == "71" and p["name_zh"] == row["name_short"]]
            if len(hits) != 1:
                raise RuntimeError(f"{row['name_short']} (Taiwan): {len(hits)} Natural Earth places of that name")
            continue  # built below with the other Taiwan places; named from this row
        same = [p for p in by_name.get(row["name_short"], []) if p["_region"] == region]
        anywhere = [p for p in by_name.get(row["name_short"], []) if p["_region"] != "71"]
        ne_pop = _near(same, row) if same else None  # same province only: the wrong 白城 / 大理 do not carry over
        ne_name = _near(same or anywhere, row) if (same or anywhere) else None
        st = stats.get(row["code"]) or {}
        pop, src, note = None, None, None
        if st.get("population") is not None:
            pop, src, note = st["population"], "census2020", st.get("source")
        elif ne_pop is not None and ne_pop["pop_max"] is not None:
            pop, src = ne_pop["pop_max"], "natural_earth"
        c = blank(
            id=f"cn{row['code']}", name=row["name_short"], name_zh=row["name_short"],
            name_en=ne_name["name_en"] if ne_name else None, full=row["name_full"], name_full=row["name_full"],
            code=row["code"], type=row["type"], capital=row["code"] == "110000",
            population=pop, population_source=src, population_note=note, _region=region, _lon=row["lon"],
            _lat=row["lat"], _flag=row["provincial_capital"], **pinyin.get(row["name_short"], {}),
        )
        if st.get("gdp") is not None:
            c["gdp"], c["gdp_year"] = st["gdp"], 2023
        cities.append(c)

    taipei = next((r for r in prefectures if r["province_code"][:2] == "71"), None)
    for p in ne_places:
        if p["_region"] != "71":
            continue
        row = taipei if taipei and p["name_zh"] == taipei["name_short"] else None
        cities.append(blank(
            id=f"ne{p['ne_id']}", name=p["name_zh"] or p["name_en"], name_zh=p["name_zh"], name_en=p["name_en"],
            full=row["name_full"] if row else (p["name_zh"] or p["name_en"]), name_full=row["name_full"] if row else None,
            code=None, type=row["type"] if row else None, population=p["pop_max"],
            population_source="natural_earth" if p["pop_max"] is not None else None, _region="71", _lon=p["lon"],
            _lat=p["lat"], _flag=bool(row and row["provincial_capital"]),
            **(pinyin.get(p["name_zh"], {}) if row else {}),  # only Taipei: the file has no other Taiwan city
        ))
    for code, name_zh in PROVINCE_CAPITALS.items():
        hits = [c for c in cities if c["name_zh"] == name_zh and c["_region"] == code]
        if len(hits) != 1:
            raise RuntimeError(f"provincial capital {name_zh} ({code}): {len(hits)} matching places")
        hits[0]["province_capital"] = True
    flagged = {(c["name_zh"], c["_region"]) for c in cities if c.pop("_flag")}
    listed = {(name, code) for code, name in PROVINCE_CAPITALS.items()}
    if flagged != listed:
        raise RuntimeError(f"the CSV's provincial-capital flags differ from PROVINCE_CAPITALS: {sorted(flagged ^ listed)}")
    return cities


def label_tier(c: dict) -> int:
    """0 national capital, 1 municipality, 2 provincial capital (Hong Kong and Macau included), 3 other with a
    population, 4 the rest."""
    if c["capital"]:
        return 0
    if c["type"] == MUNICIPALITY:
        return 1
    if c["province_capital"] or c["code"] in SAR_CODES:
        return 2
    return 3 if c["population"] is not None else 4


def order_cities(cities: list[dict]) -> None:
    """Sort in place by label priority and set `label_tier` and `label_rank` (1 = most important). Inside a tier the
    cities with a known population come first, biggest first; the rest follow by code (Natural Earth ids last)."""
    for c in cities:
        c["label_tier"] = label_tier(c)
    cities.sort(key=lambda c: (c["label_tier"], c["population"] is None, -(c["population"] or 0),
                               c["code"] is None, c["code"] or "", c["id"]))
    for k, c in enumerate(cities, 1):
        c["label_rank"] = k


def place(cities: list[dict], world: dict, proj: MapProjection, grid: HexGrid, abbr_of: dict) -> dict:
    """Give each city (in label order) its banner cell; sets x, y, cell, states, footprint, cell_adjust and drops the
    `_` working keys. Returns the lists of names the build reports."""
    owner = world["owner"]
    state_index = {code: i for i, code in enumerate(world["states"])}
    owner_set = set(owner)
    taken: set[int] = set()
    rep = {"outside": [], "snapped_water": [], "snapped_region": [], "moved": [], "shared": []}
    for c in cities:
        region = c.pop("_region")
        x, y = proj(c.pop("_lon"), c.pop("_lat"))
        cell = grid.cell_at(x, y)
        if cell < 0:
            raise RuntimeError(f"{c['name']}: outside the map rectangle")
        c["x"], c["y"] = round(x, 1), round(y, 1)
        want = state_index[region]
        adjust = None
        if owner[cell] < 0 or (owner[cell] != want and want in owner_set):
            was_water = owner[cell] < 0
            cell = nearest_land(grid, owner, cell, x, y, want)
            if cell < 0:
                raise RuntimeError(f"{c['name']}: no Chinese land cell within 10 rings")
            adjust = "snapped_water" if was_water else "snapped_region"
        if cell in taken:
            alt = free_cell(grid, owner, taken, cell, x, y, want)
            if alt is None:
                adjust = adjust or "shared"
            else:
                cell = alt
                adjust = adjust or "moved"
        if adjust:
            rep[adjust].append(c["name"])
        taken.add(cell)
        c["cell"] = cell
        c["cell_adjust"] = adjust
        c["states"] = [abbr_of[region]]
        c["footprint"] = [cell]
    return rep


def build() -> None:
    world = load_interim("_world")
    ne = load_interim_payload("natural_earth")["data"]
    prefectures = load_interim("geonames_prefectures")["rows"]
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    abbr_of = {p["code"]: p["abbr"] for p in ne["provinces"]}
    # A Natural Earth place's province is the outline around it (Taiwan, Hong Kong and Macau by the place's country
    # code), not the owner of its cell: a 25 km hex can hold places of two provinces.
    prov_codes = [p["code"] for p in ne["provinces"]]
    prov_idx = ShapeIndex([BandShape([[proj(lon, lat) for lon, lat in r] for r in p["rings"]]) for p in ne["provinces"]])
    places = []
    for p in ne["places"]:
        x, y = proj(p["lon"], p["lat"])
        places.append({**p, "_region": REGION_OF_A3.get(p["adm0_a3"]) or province_at(prov_idx, prov_codes, x, y)})

    stats = read_stats()
    pinyin = read_pinyin()
    cities = make_cities(prefectures, places, stats, pinyin)
    order_cities(cities)
    rep = place(cities, world, proj, grid, abbr_of)
    add_ranks(cities)
    states = json.loads((WEB_DATA / "states.json").read_text(encoding="utf-8"))
    n_muni = adopt_province_figures(cities, states)
    econ_all, econ_left_out = read_all_records()
    econ_unmatched = attach_economy(cities, econ_all)
    econ = [c for c in cities if c.get("city_economy")]
    if econ_unmatched:
        raise RuntimeError(f"city economy rows with a code that is not on the city list: {', '.join(econ_unmatched)}")

    people = read_census_people()
    people_unmatched = attach_census_people(cities, people)
    if people_unmatched:
        raise RuntimeError(f"census people rows with a code that is not on the city list: {', '.join(people_unmatched)}")

    house, house_left = read_house70()
    air = read_air168()
    unmatched = attach_house(cities, house) + attach_air(cities, air)
    if unmatched:
        raise RuntimeError(f"house price / air quality rows with a code that is not on the city list: {', '.join(unmatched)}")

    culture = build_culture_lists(read_famous(), read_heritage(), read_scenic(), {c["code"] for c in cities})
    culture_unmatched = attach_culture_lists(cities, culture)
    if culture_unmatched:
        raise RuntimeError(f"culture list rows with a code that is not on the city list: {', '.join(culture_unmatched)}")

    urban_res = city_urban.attach(cities, city_urban.read_build(), city_urban.read_metro()[0],
                                  load_interim("caac_airports_2025")["rows"], load_interim("mot_ports_2025")["rows"], city_urban.hub_sources())
    if urban_res["unmatched_build"]:
        raise RuntimeError(f"city construction rows with a code that is not on the city list: {', '.join(urban_res['unmatched_build'])}")
    muni_unmatched = city_urban.attach_municipal(cities, city_urban.read_municipal())
    if muni_unmatched:
        raise RuntimeError(f"municipal rows with a code that is not on the city list: {', '.join(muni_unmatched)}")

    unused = sorted(set(stats) - {c["code"] for c in cities})
    caps = [c["name"] for c in cities if c["capital"]]
    pcaps = sum(c["province_capital"] for c in cities)
    by_src = {s: sum(c["population_source"] == s for c in cities) for s in ("census2020", "natural_earth", None)}
    n_ne_dropped = sum(1 for p in places if p["_region"] != "71")
    print(f"    {len(cities)} cities ({len(cities) - sum(c['id'].startswith('ne') for c in cities)} from the prefecture list, "
          f"{sum(c['id'].startswith('ne') for c in cities)} Taiwan places from Natural Earth); "
          f"national capital: {', '.join(caps) or 'none'}; {pcaps} provincial capitals; "
          f"{n_ne_dropped} Natural Earth mainland/HK/Macau places replaced by the list")
    print(f"    {n_muni} municipalities carry their province-level figures (figures_from: province); no ranks among cities")
    by_year = {}
    for c in econ:
        by_year[c["city_economy"]["year"]] = by_year.get(c["city_economy"]["year"], 0) + 1
    print(f"    city economy (newest year per city: {', '.join(f'{y} {n}' for y, n in sorted(by_year.items(), reverse=True))}): {len(econ)} cities carry city_economy (panel only; no rank, lens or banner uses it); "
          f"left out (province-direct county-level units, or rows with no figures yet): {', '.join(x['name'] for x in econ_left_out) or 'none'}")
    print(f"    census 人口结构 (2020): {len(people)} cities carry census_people (panel only; strings as printed, no rank, lens or sum)")
    print(f"    house price indices (2023-12): {len(house)} cities carry house_price_index; left out: "
          f"{', '.join(x['name'] for x in house_left) or 'none'}; air quality rank (2023): {len(air)} cities carry air_quality_rank")
    cc = culture_counts(cities)
    print(f"    culture lists: {cc['cities']} cities carry culture_lists (famous_city {cc['famous_city']}, famous_within {cc['famous_within']}, "
          f"world_heritage {cc['world_heritage']}, scenic_5a {cc['scenic_5a']}; city screen only, no lens or rank)")
    uc = city_urban.counts(cities)
    print(f"    urban (2025): {uc['build']} cities carry 城市建设 figures, {uc['metro']} 轨道交通, {uc['airports']} with airports, {uc['ports']} with ports; "
          f"{uc['municipal']} municipalities carry bulletin figures; left out of the metro table: "
          f"{'、'.join([*city_urban.read_metro()[1], *(n for _, n in urban_res['unmatched_metro'])])} (no code or a county-level code); "
          f"airports/ports not placed on a city: {'、'.join(urban_res['unplaced_hubs']) or 'none'}")
    n_py = sum(c["pinyin"] is not None for c in cities)
    missing_py = [c["name"] for c in cities if c["pinyin"] is None and c["id"].startswith("cn")]
    print(f"    pinyin: {n_py} of {len(cities)} cities" + (f"; no pinyin row for {', '.join(missing_py)}" if missing_py else "")
          + f"; {sum(c['pinyin_unsure'] for c in cities)} flagged 读音待确认 (toned form not shown)")
    print(f"    population: {by_src['census2020']} from the stats file, {by_src['natural_earth']} Natural Earth POP_MAX, "
          f"{by_src[None]} null" + (f"; stats codes not in the list (ignored): {', '.join(unused)}" if unused else ""))
    for label, items in (
        ("snapped off water/foreign cells", rep["snapped_water"]),
        ("snapped into their own province's land (their cell was another province's)", rep["snapped_region"]),
        ("moved to a free neighbouring cell", rep["moved"]),
        ("still sharing a cell", rep["shared"]),
    ):
        if items:
            print(f"    {len(items)} {label}: {', '.join(items)}")
    write_web("cities.json", cities)
