"""The map itself: hex grid, land/water, relief, land cover, provinces, rivers.

Also saves interim "_world" (grid + projection + per-cell province/water/cover)
so the other builders can drop their data onto the same hexes.

The "states" of the original US map are China's provincial-level divisions here (34, including Taiwan, Hong Kong
and Macau); the key names (`owner` = state index, `states`) are kept so the frontend reads the same shape.
There are no counties: `county` is -1 everywhere and `counties` is empty.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from ..core.geo import Albers, BandShape, MapProjection, ShapeIndex
from ..core.hexgrid import SQRT3, HexGrid
from ..core.paths import DATA
from ..core.store import load_interim, save_interim, write_web

REQUIRES = ["natural_earth", "etopo", "modis_landcover"]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = 25.0
MARGIN_KM = 200.0
MACAU_CODE = "82"
MACAU_POINT = (113.54611, 22.20056)  # lon, lat: the point of Macau in the prefecture list (GeoNames)
FIT_MIN_LAT = 18.0  # the map rectangle is fitted to province outline rings lying wholly north of this latitude
# The fitted rectangle stops at about 13°N, short of the Zhongsha and Nansha Islands and Zengmu Ansha. Rows are added at
# the bottom until this point (lon, lat) is inside the frame; the origin, the columns and every existing hex's id and
# position stay as they were, so shared links (#at=x,y,zoom in map km) keep pointing at the same places.
FRAME_SOUTH_POINT = (112.28, 3.5)

# REFERENCE POINTS FOR LABELLING, not surveyed or officially published coordinates. They are approximate positions
# supplied by the project owner (5 Dec 2026) and must be replaced with officially published coordinates when the
# project receives them. Each island below is far smaller than a 25 km hex, so no hex ever holds a majority of its
# sample points; like Macau, the hex containing the point is made land of the province named. `hex` None = label only
# (曾母暗沙 is a submerged shoal, so it gets no land hex). 金门 and 马祖 belong to 福建省 (7 Dec 2026, the owner): Natural
# Earth's admin-1 file puts Kinmen (TW-KIN) in the Taiwan record that this map merges into 台湾省, so the outlines
# disagree, but the hex ownership here follows the ruling; their hexes are open water in the grid and are made 福建 land.
# key, map label, hex name (None = label only), lon, lat, province code (GB/T 2260)
ISLAND_REFERENCE_POINTS = [
    ("diaoyu", "钓鱼岛", "钓鱼岛", 123.47, 25.74, "71"),
    ("dongsha", "东沙群岛", "东沙岛", 116.72, 20.70, "44"),
    ("xisha", "西沙群岛", "永兴岛（西沙群岛）", 112.34, 16.83, "46"),
    ("zhongsha", "中沙群岛", "黄岩岛（中沙群岛）", 117.76, 15.15, "46"),
    ("nansha", "南沙群岛", "太平岛（南沙群岛）", 114.37, 10.38, "46"),
    ("zengmu", "曾母暗沙", None, 112.28, 3.97, "46"),
    ("penghu", "澎湖列岛", "澎湖", 119.58, 23.57, "71"),
    ("jinmen", "金门", "金门", 118.32, 24.44, "35"),  # approximate island centre
    ("mazu", "马祖", "马祖", 119.95, 26.16, "35"),  # approximate island centre
]
# Extra names on a point that already has a hex (no hex of its own, no ring): key, label, lon, lat. 黄岩岛 is the hex
# under the 中沙群岛 label; its own name is placed beside it by the label layer, clear of the group name.
HEX_LABELS = [("huangyan", "黄岩岛", 117.76, 15.15)]
# Sea names: label positions only (open water, placed by eye clear of the coasts), not boundaries.
SEA_LABELS = [("渤海", 120.25, 38.85), ("黄海", 123.4, 35.4), ("东海", 125.3, 28.8), ("南海", 114.6, 18.4)]

# Cell owner codes (besides province index >= 0)
WATER, FOREIGN = -1, -2
NATIONAL = -3  # a sample point inside the national outline but in no province outline (ownership only)

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of ETOPO samples below 0 m that keeps a sea-centred hex as water
BIG_LAKE_KM2 = 600  # a Natural Earth lake at least this big always shows as at least one lake hex
LAKE_LATTICE_KM = 2.5  # spacing of the points that measure how much of a lake falls in each hex
COAST_DEPTH_M = -200
# Names and rules are shown in the browser (tooltips, Almanac), so they are written in Chinese (ZH-UI-1).
WATER_TABLE = [
    {"id": LAND, "name": "陆地", "rule": "六边形的 7 个取样点（中心加 6 个顶点方向）中至少 4 个落在 Natural Earth 的省界、国界或他国轮廓内；但中心在海上且 ETOPO1 平均高程不高于海平面，或至少一半 ETOPO1 样本低于海平面时，仍算水域（潮汐海湾保持为水）。"},
    {"id": OCEAN, "name": "海洋", "color": "#1b4266", "rule": "水深超过 200 米、且不与陆地相邻的海。"},
    {"id": COAST, "name": "近海", "color": "#2d6d97", "rule": "与陆地格相邻的海，或水深不足 200 米（ETOPO1 平均值）的海。"},
    {"id": LAKE, "name": "湖泊", "color": "#3a80b0", "rule": "水域格（7 个取样点多数不在陆地上），其中 Natural Earth 1:10m 湖泊点多于海洋点，或高于海平面。中国版另加：面积至少 600 平方公里（按简化轮廓的 Albers 面积）、却没有按上述规则得到任何格子的 Natural Earth 湖泊（鄱阳湖、洞庭湖），把含其面积最多的那一格划为湖泊，面积按 2.5 公里网格量算。"},
]

WATER_NOTE = (
    "Natural Earth 1:10m 的省界、国界、他国和湖泊轮廓（简化到约 1 公里）彼此并不完全吻合。ETOPO1 平均高程高于海平面"
    "（且低于海平面的样本不足一半）的海洋格，若 6 个邻格中至少 4 个是陆地，或同时接触中国和外国陆地，就改为陆地，"
    "并归邻格中最多的一方。中国陆地格是陆地取样点大多落在国界（Natural Earth 中国视角国家文件中的中国、香港、澳门）"
    "或某一省界内的格子；它归取样点最多的那个省。取样点都不在任何省内的格子（国界与省界有出入之处）取其中国邻格中"
    "最常见的省，反复进行直到每格都有归属。中心在海上、且 ETOPO1 平均高程不高于海平面或至少一半样本低于海平面的"
    "潮汐海湾保持为水。海洋格的高程是其低于海平面的 ETOPO1 样本平均值（即水深）。"
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # ETOPO samples below this inside a land hex are treated as sea floor
PEAKS_MEAN_M, PEAKS_STD_M = 2700, 300
MOUNTAIN_STD_M = 260
PLATEAU_MEAN_M, PLATEAU_STD_M = 2300, 150
HILLS_STD_M = 85
RELIEF_TABLE = [
    {"id": FLAT, "name": "平地", "rule": f"格内高程标准差小于 {HILLS_STD_M} 米，且平均高程低于 {PLATEAU_MEAN_M:,} 米。"},
    {"id": HILLS, "name": "丘陵", "rule": f"高程标准差不小于 {HILLS_STD_M} 米；或为高原面：平均高程不低于 {PLATEAU_MEAN_M:,} 米、标准差小于 {PLATEAU_STD_M} 米（中国版改动：青藏高原海拔高，但起伏和缓）。"},
    {"id": MOUNTAINS, "name": "山地", "rule": f"高程标准差不小于 {MOUNTAIN_STD_M} 米；或平均高程不低于 {PLATEAU_MEAN_M:,} 米、标准差不小于 {PLATEAU_STD_M} 米（中国版改动：美国版把所有高于 2,300 米的格子都算作山地）。"},
    {"id": PEAKS, "name": "高山", "rule": f"平均高程不低于 {PEAKS_MEAN_M:,} 米，且标准差不小于 {PEAKS_STD_M} 米（高山区；中国版改动：美国版只看平均高程，那样整个青藏高原都会成为高山）。"},
]
RELIEF_NOTE = (
    "取自 ETOPO1 样本（间距约 9 公里，每格约 20 个），只用高程不低于 -100 米的样本，海湾和海底不计；若没有符合的样本，"
    "则用全部样本。水域格一律为平地。丘陵或山地格中，较低的 60% 样本高差在 60 米以内且都低于 400 米的，降一级（谷底）。"
)

URBAN_MIN_PCT = 30
# id, key, name, colour, IGBP classes, rule. Ids and keys are fixed by docs/DATA_CONTRACTS.md; names and rules are
# for MODIS IGBP classes (the US map used NLCD).
COVER = [
    (1, "forest_deciduous", "阔叶林", "#4f7a35", [2, 4], "森林（IGBP 1–5 类及 8 类木本稀树草原）是最大的一组，且阔叶林（2 常绿 + 4 落叶）是其中最多的林型。"),
    (2, "forest_evergreen", "针叶林", "#2f5a3a", [1, 3], "森林是最大的一组，且针叶林（1 常绿 + 3 落叶）是其中最多的林型。"),
    (3, "forest_mixed", "混交林", "#43703f", [5, 8], "森林是最大的一组，且混交林（5）加木本稀树草原（8）是其中最多的林型。"),
    (4, "scrub", "灌丛与荒漠", "#c9b07a", [6, 7], "郁闭灌丛（6）加稀疏灌丛（7）是最大的一组。"),
    (5, "grassland", "草地", "#a9b35a", [9, 10], "草地（10）加稀树草原（9）是最大的一组。"),
    (6, "pasture", "农田与自然植被镶嵌", "#8fb04e", [14], "农田与自然植被镶嵌（14）是最大的一组（MODIS 没有牧场类；编号沿用美国版的牧场位置）。"),
    (7, "cropland", "农田", "#c2b84e", [12], "农田（12）是最大的一组。"),
    (8, "wetland", "湿地", "#4f8a6e", [11], "永久湿地（11）是最大的一组。"),
    (9, "urban", "城镇", "#8a8378", [13], f"城镇与建设用地（13）占格内陆地的 {URBAN_MIN_PCT}% 或以上，不论其他类型多少。"),
    (10, "barren", "裸地", "#bfae95", [16], "裸地（16：岩石、沙地、荒漠）是最大的一组。"),
    (11, "ice", "冰雪", "#e8eef2", [15], "永久冰雪（15）是最大的一组。"),
]
COVER_NOTE = (
    "取自 MODIS MCD12Q1 v6.1 的 IGBP 分类（2024 年，500 米），按 NASA GIBS 约 0.03°（约 3 公里）像元渲染，在每个中国"
    "格内按 3 公里网格取样（约 180 个点）。水体（IGBP 0）、未分类和无数据像元不计；各类占比按其余陆地点计算，取整到"
    "百分之一，城镇门槛用取整后的建设用地占比判断。外国格和水域的地表覆盖为 0（无）。牧场占比实为农田与自然植被镶嵌"
    "（IGBP 14）；森林占比含木本稀树草原（8）；草地占比含稀树草原（9）。"
)
# Groups competing for the dominant cover (urban is decided by its threshold first).
GROUPS = {
    "forest": (1, 2, 3, 4, 5, 8), "scrub": (6, 7), "grassland": (9, 10), "pasture": (14,), "cropland": (12,),
    "wetland": (11,), "barren": (16,), "ice": (15,),
}
FOREST_TYPES = {1: (2, 4), 2: (1, 3), 3: (5, 8)}  # cover id → IGBP classes; ties go to the lower id
GROUP_ID = {"scrub": 4, "grassland": 5, "pasture": 6, "cropland": 7, "wetland": 8, "barren": 10, "ice": 11}
URBAN_ID = 9
NOT_LAND = (0, 255)  # water, unclassified
PCT = {
    "forest": (1, 2, 3, 4, 5, 8), "crop": (12,), "pasture": (14,), "grass": (9, 10), "shrub": (6, 7),
    "wetland": (11,), "developed": (13,),
}
COVER_STEP_KM = 3.0


def classify_relief(mean: float, std: float) -> int:
    if mean >= PEAKS_MEAN_M and std >= PEAKS_STD_M:
        return PEAKS
    if std >= MOUNTAIN_STD_M or (mean >= PLATEAU_MEAN_M and std >= PLATEAU_STD_M):
        return MOUNTAINS
    if std >= HILLS_STD_M or mean >= PLATEAU_MEAN_M:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def dominant_cover(counts: Counter, land: int) -> int:
    """Cover id for a hex from its IGBP class counts (land = points that are not water, unclassified or no-data)."""
    if not land:
        return 0
    if round(100 * counts[13] / land) >= URBAN_MIN_PCT:  # same rounding as pct.developed
        return URBAN_ID
    best, best_n = None, 0
    for g, codes in GROUPS.items():  # dict order breaks ties
        n = sum(counts[c] for c in codes)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0  # only urban land below the threshold
    if best == "forest":
        return max(FOREST_TYPES, key=lambda cid: (sum(counts[c] for c in FOREST_TYPES[cid]), -cid))
    return GROUP_ID[best]


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def land_runs(pts, is_land, step: float = 2.0) -> list[list[tuple[float, float]]]:
    """Split a projected polyline (densified every `step` km) into the runs whose points satisfy is_land."""
    runs, cur = [], []
    for k, (p, q) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.dist(p, q) / step))
        for j in range(0 if k == 0 else 1, n + 1):
            t = j / n
            pt = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            if is_land(pt):
                cur.append(pt)
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def join_lines(lines: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    """Greedily join polylines whose ends meet (within `tol` km), reversing pieces as needed."""
    lines = [list(l) for l in lines]
    joined = True
    while joined:
        joined = False
        for a in range(len(lines)):
            for b in range(len(lines)):
                if a == b or not lines[a] or not lines[b]:
                    continue
                la, lb = lines[a], lines[b]
                for la2, lb2 in ((la, lb), (la, lb[::-1]), (la[::-1], lb), (la[::-1], lb[::-1])):
                    if math.dist(la2[-1], lb2[0]) <= tol:
                        lines[a] = la2 + lb2[1:]
                        lines[b] = []
                        joined = True
                        break
        lines = [l for l in lines if l]
    return lines


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def force_islands(grid, proj, owner, water, codes, points=ISLAND_REFERENCE_POINTS) -> list[dict]:
    """Make the hex holding each island's reference point land of its province (in place). Returns
    [{key, name, cell, state, lon, lat}] for the forced hexes. A point outside the frame, or on a hex that is already
    land of a different province, is an error: the table and the frame must agree, and no province loses a hex here."""
    out = []
    for key, _label, name, lon, lat, code in points:
        if name is None:
            continue
        c = grid.cell_at(*proj(lon, lat))
        if c < 0:
            raise RuntimeError(f"{name}: reference point ({lon}, {lat}) is outside the map rectangle")
        s = codes.index(code)
        if water[c] == LAND and owner[c] >= 0 and owner[c] != s:
            raise RuntimeError(f"{name}: hex {c} is already land of province {codes[owner[c]]}")
        owner[c], water[c] = s, LAND
        out.append({"key": key, "name": name, "cell": c, "state": s, "lon": lon, "lat": lat})
    return out


def map_labels(proj, islands=ISLAND_REFERENCE_POINTS, seas=SEA_LABELS) -> list[dict]:
    """Island-group and sea names for the map, at map km. `marker` is true for a label-only place (no hex of its own)."""
    out = []
    for key, label, name, lon, lat, _code in islands:
        x, y = proj(lon, lat)
        out.append({"kind": "island", "key": key, "text": label, "x": round(x, 1), "y": round(y, 1), "marker": name is None})
    for key, label, lon, lat in HEX_LABELS:
        x, y = proj(lon, lat)
        out.append({"kind": "island", "key": key, "text": label, "x": round(x, 1), "y": round(y, 1), "marker": False})
    for text, lon, lat in seas:
        x, y = proj(lon, lat)
        out.append({"kind": "sea", "text": text, "x": round(x, 1), "y": round(y, 1)})
    return out


DASH_LINE_PATH = DATA / "manual" / "scs_dash_line.json"
DASH_LINE_SEGMENTS = 10


def load_dash_line(proj, path=DASH_LINE_PATH) -> tuple[list[dict], str]:
    """The optional dash line: a JSON list of exactly 10 segments {id, coords [[lon, lat], ...], source}, each with a
    non-empty source and at least two points. Returns ([{id, pts [[x, y] in map km]}], note); anything else (no file, wrong
    count, a segment without a source or with bad coordinates) draws nothing and the note says why. No geometry ships
    with the project: it comes from the official standard map when the file is supplied."""
    path = Path(path)
    if not path.exists():
        return [], f"no {path.name}: dash line not drawn"
    try:
        raw = json.loads(path.read_text())
    except ValueError as e:
        return [], f"{path.name} is not valid JSON ({e}): dash line not drawn"
    if not isinstance(raw, list) or len(raw) != DASH_LINE_SEGMENTS:
        n = len(raw) if isinstance(raw, list) else "not a list"
        return [], f"{path.name} holds {n} segments, need exactly {DASH_LINE_SEGMENTS}: dash line not drawn"
    out = []
    for seg in raw:
        ok = isinstance(seg, dict) and isinstance(seg.get("source"), str) and seg["source"].strip()
        coords = seg.get("coords") if isinstance(seg, dict) else None
        ok = ok and isinstance(coords, list) and len(coords) >= 2 and all(
            isinstance(c, (list, tuple)) and len(c) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in c)
            for c in coords)
        if not ok:
            return [], f"{path.name} has a segment without a source or valid coordinates: dash line not drawn"
        out.append({"id": seg.get("id"), "pts": [[round(v, 1) for v in proj(lon, lat)] for lon, lat in coords]})
    return out, f"{path.name}: {len(out)} segments drawn"


def build() -> None:
    ne = load_interim("natural_earth")
    etopo = load_interim("etopo")
    lc = load_interim("modis_landcover")

    states = ne["provinces"]  # GB/T 2260 order

    # Projection: fit the provinces (mainland, Hainan, Taiwan; not the small islands further south) with a margin.
    probe = MapProjection(0, 0, 0)
    xs, ys = [], []
    for s in states:
        for ring in s["rings"]:
            if min(lat for _, lat in ring) < FIT_MIN_LAT:
                continue
            for lon, lat in ring:
                x, y = probe._albers(lon, lat)
                xs.append(x)
                ys.append(y)
    proj = MapProjection(min(xs), max(ys), MARGIN_KM)
    width = max(xs) - min(xs) + 2 * MARGIN_KM
    height = max(ys) - min(ys) + 2 * MARGIN_KM
    # Extend south only (rows added at the bottom): the origin (top-left) and the column count depend on min_x, max_y
    # and width alone, so every hex that existed before keeps its index and its centre.
    height = max(height, proj(*FRAME_SOUTH_POINT)[1])
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km")

    def shape(rings):
        return BandShape([[proj(lon, lat) for lon, lat in r] for r in rings])

    state_idx = ShapeIndex([shape(s["rings"]) for s in states])
    national = shape(ne["national"])
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=200)
    lake_idx = ShapeIndex([shape(l["rings"]) for l in ne["lakes"]])

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # ETOPO samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    for lat, lon, alt in zip(etopo["lat"], etopo["lon"], etopo["alt"]):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0:
            continue
        if alt < 0:
            below_sea[i] += 1
            below_sum[i] += alt
        for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
            st[0] += 1
            st[1] += alt
            st[2] += alt * alt
        if alt >= LAND_MIN_ALT_M:
            samples_land[i].append(alt)

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- ownership: majority of 7 sample points --------------------------------------------------
    # The centre plus six points 60% of the way to each corner. Each point is lake, a province, the national
    # outline outside every province, foreign land or other water; the majority decides (the centre breaks ties).
    offsets = [(0.0, 0.0)] + [
        (0.6 * HEX_RADIUS_KM * math.cos(math.radians(60 * k - 30)), 0.6 * HEX_RADIUS_KM * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds = []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if lake_idx.locate(x, y) >= 0:
                kinds.append("lake")
            elif (s := state_idx.locate(x, y)) >= 0:
                kinds.append(s)
            elif national.contains(x, y):
                kinds.append(NATIONAL)
            elif foreign_idx.locate(x, y) >= 0:
                kinds.append(FOREIGN)
            else:
                kinds.append("sea")
        land = [k for k in kinds if not isinstance(k, str)]
        m_all, _ = mean_std(stats_all[i])
        # Tidal bays are narrower than half a hex; keep them water when the centre is sea and the hex is
        # mostly at or below sea level in ETOPO1.
        tidal = kinds[0] == "sea" and m_all is not None and (m_all <= 0 or sea_share(i) >= TIDAL_SEA_SHARE)
        if len(land) * 2 > len(kinds) and not tidal:
            cn = [k for k in land if k != FOREIGN]
            n_foreign = len(land) - len(cn)
            if len(cn) > n_foreign or (len(cn) == n_foreign and kinds[0] != FOREIGN):
                prov = [k for k in cn if k >= 0]
                owner[i] = majority(prov, kinds[0]) if prov else NATIONAL
            else:
                owner[i] = FOREIGN
            water[i] = LAND
        else:
            wet = [k for k in kinds if isinstance(k, str)]
            # Points in neither the lake nor the land outlines are usually sea, but next to a lake they are
            # mostly gaps between the two outlines, so a lake hex needs only to be above sea level.
            above_sea = m_all is not None and m_all > 0
            lakeish = "lake" in wet and (above_sea or majority(wet, kinds[0] if kinds[0] in wet else "lake") == "lake")
            water[i] = LAKE if lakeish else OCEAN

    # Big lakes narrower than a hex (Poyang, Dongting) lose every hex to the land around them; give each lake of at
    # least BIG_LAKE_KM2 with no lake hex the hex that holds most of its area.
    lake_hexes = 0
    for lake in ne["lakes"]:
        rings = [[proj(lon, lat) for lon, lat in r] for r in lake["rings"]]
        area = sum(abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(r, r[1:]))) / 2 for r in rings)
        if area < BIG_LAKE_KM2:
            continue
        lake_shape = BandShape(rings)
        xs = [x for r in rings for x, _ in r]
        ys = [y for r in rings for _, y in r]
        hits = Counter()
        y = min(ys)
        while y <= max(ys):
            x = min(xs)
            while x <= max(xs):
                if lake_shape.contains(x, y):
                    hits[grid.cell_at(x, y)] += 1
                x += LAKE_LATTICE_KM
            y += LAKE_LATTICE_KM
        hits.pop(-1, None)
        if hits and not any(water[c] == LAKE for c in hits):
            c = hits.most_common(1)[0][0]
            owner[c], water[c] = WATER, LAKE
            lake_hexes += 1
            print(f"    big lake {lake['name']} ({area:,.0f} km²) given hex {c}")

    # Sliver fix: outlines don't meet exactly, leaving water hexes on land along borders and coasts. A non-lake water
    # hex whose ETOPO mean is above sea level becomes land if at least 4 of its neighbours are land, or if it touches
    # both Chinese and foreign land. It takes its land neighbours' majority owner.
    slivers = []
    for i in range(grid.size):
        if water[i] != OCEAN:
            continue
        m, _ = mean_std(stats_all[i])
        land_nb = [owner[j] for j in grid.neighbours(i) if water[j] == LAND]
        border = FOREIGN in land_nb and any(o != FOREIGN for o in land_nb)
        if m is not None and m > 0 and sea_share(i) < TIDAL_SEA_SHARE and (len(land_nb) >= 4 or border):
            slivers.append((i, Counter(land_nb).most_common(1)[0][0]))
    for i, o in slivers:
        owner[i], water[i] = o, LAND
    print(f"    {len(slivers)} sliver water hexes turned into land")

    # Chinese land hexes with no province point take the most common province of their province-owned neighbours,
    # in rounds, until none is left (the nearest province, in hex steps).
    unassigned = [i for i in range(grid.size) if owner[i] == NATIONAL]
    filled, rounds = len(unassigned), 0
    while unassigned:
        rounds += 1
        done = []
        for i in unassigned:
            nb = [owner[j] for j in grid.neighbours(i) if owner[j] >= 0]
            if nb:
                done.append((i, majority(nb, nb[0])))
        if not done:
            raise RuntimeError(f"{len(unassigned)} Chinese land hexes cannot reach any province")
        for i, o in done:
            owner[i] = o
        unassigned = [i for i in unassigned if owner[i] == NATIONAL]
    print(f"    {filled} Chinese hexes outside every province outline took their nearest province ({rounds} rounds)")

    # Cartographic exception: Macau (about 33 km²) is far smaller than a 25 km hex, so no hex ever holds a majority of
    # its sample points and it would have no hex at all. It is given the hex that contains its point, whatever that hex
    # was (land of another province, or sea made land), so the province can be shown, labelled and selected.
    macau = [s["code"] for s in states].index(MACAU_CODE)
    mc = grid.cell_at(*proj(*MACAU_POINT))
    if mc < 0:
        raise RuntimeError("Macau's point is outside the map rectangle")
    was = (owner[mc], water[mc])
    owner[mc], water[mc] = macau, LAND
    print(f"    Macau given hex {mc} (was owner {was[0]}, water class {was[1]})")

    # Same exception for the islands in ISLAND_REFERENCE_POINTS (approximate reference points, see there).
    islands = force_islands(grid, proj, owner, water, [s["code"] for s in states])
    for it in islands:
        print(f"    {it['name']} given hex {it['cell']} ({states[it['state']]['name_zh']})")

    dash_line, dash_note = load_dash_line(proj)
    print(f"    dash line: {dash_note}")

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size  # highest land sample (m): snow on high ranges whose mean is held down by valleys
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            relief[i] = classify_relief(max(m, 0.0), sd)
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1  # mostly flat lowland with a range at one edge
                valley_floor += 1
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000  # outside the elevation window: assume deep ocean
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class")

    # --- land cover from MODIS IGBP --------------------------------------------------------------
    rows, legend = lc["rows"], lc["legend"]
    lon0, dlon, lat0, dlat = lc["lon0"], lc["dlon"], lc["lat0"], lc["dlat"]
    ncols, nrows = lc["cols"], len(rows)
    lattice = hex_lattice(HEX_RADIUS_KM, COVER_STEP_KM)
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT}
    no_cover = 0
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        chars: Counter = Counter()
        for ox, oy in lattice:
            lon, lat = proj.inverse(cx + ox, cy + oy)
            c, r = round((lon - lon0) / dlon), round((lat - lat0) / dlat)
            if 0 <= c < ncols and 0 <= r < nrows:
                chars[rows[r][c]] += 1
        counts = Counter({legend[ch]: n for ch, n in chars.items() if legend[ch] is not None})
        land = sum(n for code, n in counts.items() if code not in NOT_LAND)
        cover[i] = dominant_cover(counts, land)
        if not land:
            no_cover += 1
            continue
        for k, codes in PCT.items():
            pct[k][i] = round(100 * sum(counts[c] for c in codes) / land)
    print(f"    {len(lattice)} land-cover points per hex; {no_cover} Chinese hexes without land-cover samples")

    # --- rivers ----------------------------------------------------------------------------------
    # Lake centerlines are kept only where they cross land hexes (reservoirs narrower than half a hex), so rivers
    # don't stop in the middle of land; over water hexes they go.
    def on_land(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] == LAND

    by_river: dict[tuple, list] = {}
    for r in ne["rivers"]:
        if r["rank"] > 8:
            continue
        line = [proj(lon, lat) for lon, lat in r["line"]]
        if (r.get("featurecla") or "").startswith("Lake Centerline"):
            parts = [run for p in clip_polyline(line, width, height) for run in land_runs(p, on_land)]
        else:
            parts = clip_polyline(line, width, height)
        by_river.setdefault((r["name"], r["rank"]), []).extend(parts)
    rivers = []
    for (name, rank), parts in by_river.items():
        for piece in join_lines(parts):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 1.0:
                continue  # a corner clipped down to nothing
            pts = simplify(piece, 4.0)
            if len(pts) >= 2:
                rivers.append({"name": name, "rank": rank, "pts": [round(v, 1) for p in pts for v in p]})

    cover_table = [{"id": 0, "key": "none", "name": "无", "rule": "水域、境外陆地，或没有 MODIS 陆地像元。"}] + [
        {"id": cid, "key": key, "name": name, "color": color, "igbp": codes, "rule": rule}
        for cid, key, name, color, codes, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    keys = ("code", "abbr", "abbr_zh", "name", "name_zh", "name_en")
    states_out = [{k: s[k] for k in keys} for s in states]
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": MARGIN_KM,
            "projection": {**proj.to_dict(), "albers": Albers().params},
            "owner": owner,
            "county": [-1] * grid.size,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": states_out,
            "counties": [],
            "rivers": rivers,
            # Hexes forced as land for islands smaller than a hex (approximate reference points, not surveyed
            # positions); the frontend leaves them out of the home-view fit so the home view stays on the mainland frame.
            "islands": [{k: it[k] for k in ("name", "cell", "state", "lon", "lat")} for it in islands],
            "map_labels": map_labels(proj),
            "dash_line": dash_line,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": [-1] * grid.size,
            "county_samples": [[] for _ in range(grid.size)],
            "states": [s["code"] for s in states],
            "counties": [],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )
