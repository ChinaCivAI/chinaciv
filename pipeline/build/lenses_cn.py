"""China lenses: per-hex map colourings from MODIS land cover and the NBS province tables (lenses.json).

Same file shape as the US builder (lenses.py, disabled), so web/js/ui/lenses.js reads it unchanged. `values` has one
entry per hex, index `row * cols + col` (the world.json `owner` index, length cols × rows); null = no data, never 0.

* Land lenses: the hex's MODIS land-cover shares (world `pct`, whole percent) as 0..1 fractions, on every hex of a
  provincial-level division that has land-cover samples (Taiwan, Hong Kong and Macau included: MODIS covers them).
  Foreign and water hexes are null. Colours span the 2nd–98th percentile of the hex values (his rule).
* City lenses (fill "city", LENSES-2): each land hex belongs to the nearest city seed of its own province (the banner
  cell centre of the 364 cities of cities.json; schematic, no prefecture boundaries exist here). A city's value is its
  newest record in `city_economy` / `city_economy_years` that has the field, with that record's year; null stays null.
  The file carries `city_cells` + `city_ids` once and per lens `city_values` / `city_years` (no per-hex `values`: the
  browser expands them).
* Province lenses: every hex of a province carries the province's value, so the map reads as 31 flat fills. Values
  come from the NBS transcription (data/manual/nbs_provinces_2024.csv via sources/nbs_provinces.py). Land area is
  map-derived: the province's land hexes × the hex area. Taiwan, Hong Kong and Macau are null (no NBS row). Colours span
  the min and max of the 31 values, rounded outward (31 points make percentiles meaningless). Each figure's year is a
  per-field property of the data (`years`, from the CSV column names); the descriptions and legend labels below are
  templates with `{y[field]}` placeholders filled from it. A lens that divides two figures of different years says so.
"""

from __future__ import annotations

import json
import math
from decimal import Decimal

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from . import china_stats as cs
from . import city_urban as urban
from . import shuangyiliu as syl

REQUIRES = ["_world", "natural_earth", *cs.NBS_SOURCES, "cities.json", "cn_shuangyiliu_2022", "cn_gaoxiao_mingdan_2026",
            "cn_mohurd_build_2025", "cn_mohurd_metro_2025", "caac_airports_2025", "mot_ports_2025"]  # cities.json: the city lenses read each city's newest figures
PRODUCES = ["lenses.json"]

LAND_SOURCE = "modis_landcover"
LAND_LABEL = "MODIS 土地覆盖 2024"
NO_DATA = "资料暂缺：这里用的国家统计局分省表不含香港、澳门特别行政区和台湾省。"
WHOLE = "整个省的数值，不是这个格子的：同一省的格子颜色相同。"
LAND_DOMAIN_NOTE = "颜色覆盖各格数值的第 2 到第 98 百分位，超出的画成两端的颜色。"
PROVINCE_DOMAIN_NOTE = "颜色从 31 个省（区、市）的最小值到最大值。"

GROUPS = [
    {"id": "city", "name": "城市", "icon": "d-commercial-hub"},
    {"id": "people", "name": "人口", "icon": "g-people"},
    {"id": "prosperity", "name": "富裕", "icon": "g-prosperity"},
    {"id": "industry", "name": "产业", "icon": "y-production"},
    {"id": "resources", "name": "资源", "icon": "resources"},
    {"id": "knowledge", "name": "知识", "icon": "g-knowledge"},
    {"id": "land", "name": "土地", "icon": "g-land"},
]

# Land lenses: id → (world pct keys summed, metadata). Ramps for forest, farmland and developed are his.
LAND_LENSES = {
    "forest": (["forest"], {
        "name": "森林", "icon": "l-forest", "emoji": "🌲",
        "ramp": ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"],
        "description": "格内陆地被森林（落叶林、常绿林、混交林）覆盖的比例。",
    }),
    "farmland": (["crop", "pasture"], {
        "name": "农田", "icon": "l-farmland", "emoji": "🚜",
        "ramp": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
        "description": "格内陆地中耕地与牧场（农田和农田、自然植被镶嵌）合计的比例。",
    }),
    "developed": (["developed"], {
        "name": "建成区", "icon": "l-developed", "emoji": "🏙️",
        "ramp": ["#121218", "#2c2c3c", "#4b4b66", "#727294", "#a3a3c2", "#e2e2f0"],
        "description": "格内陆地中城市和建设用地的比例。",
    }),
    "grass": (["grass"], {
        "name": "草地", "icon": "l-grass", "emoji": "🌿",
        "ramp": ["#10180c", "#24391b", "#3f5e2a", "#668a3e", "#9fbf6a", "#e0f0b8"],
        "description": "格内陆地被草地覆盖的比例（中国的草地远多于原版美国地图）。",
    }),
}

D = Decimal


def _div(a, b):
    return None if a is None or b is None or b == 0 else a / b


# Province lenses: id → (row, land km² → Decimal value or None; metadata; sources; rounding digits of the stored value).
# `row` holds the CSV's exact decimal text in the CSV's units (亿元, 万人, 万吨, 亿千瓦时).
PROVINCE_LENSES = {
    "density": (
        lambda r, km2: _div(D(r["population"]), km2),
        {
            "group": "people", "name": "人口密度", "icon": "l-people", "emoji": "👥",
            "unit": "人/平方公里（推算）", "format": "int", "scale": "log", "higher_is": "neutral",
            "ramp": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"],
            "description": "推算值：2020 年第七次人口普查常住人口 ÷ 本图推算的陆地面积（该省陆地格子数 × 每格面积，"
            "不是官方面积，小省误差大）。",
        },
        ["nbs_census2020"], 1,
    ),
    "income": (
        lambda r, km2: D(r["disposable_income"]),
        {
            "group": "prosperity", "name": "居民收入", "icon": "l-income", "emoji": "💵",
            "unit": "元", "format": "cny", "scale": "linear", "higher_is": "good", "exact": True,
            "ramp": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
            "description": "{y[disposable_income]} 年全体居民人均可支配收入，单位元（《中国统计年鉴2025》表6-18）。",
        },
        ["nbs_yearbook2025_t6_18"], 0,
    ),
    "gdp_pc": (
        lambda r, km2: _div(D(r["gdp"]) * cs.YI, D(r["population"])),  # yuan per person; province_values → 万元
        {
            "group": "prosperity", "name": "人均生产总值", "icon": "y-gold", "emoji": "💰",
            "unit": "万元（推算）", "format": "float", "scale": "linear", "higher_is": "good", "digits": 2,
            "ramp": ["#2a1a05", "#5c3a0c", "#9a6a17", "#d1a12e", "#f1d36a", "#fff6cc"],
            "description": "推算值：{y[gdp]} 年地区生产总值（初步核算数）÷ {y[population]} 年普查常住人口，单位万元。分子是 {y[gdp]} 年数，分母是 {y[population]} 年数，"
            "两者年份不同，只作省际比较，不是官方人均生产总值。",
        },
        ["nbs_yearbook2025_t3_9", "nbs_census2020"], 2,
    ),
    "primary_share": (
        lambda r, km2: _div(D(r["gdp_primary"]), D(r["gdp"])),
        {
            "group": "industry", "name": "第一产业占比", "icon": "i-agriculture", "emoji": "🌾",
            "unit": "%（推算）", "format": "pct", "scale": "linear", "higher_is": "neutral", "digits": 1,
            "ramp": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
            "description": "推算值：{y[gdp]} 年第一产业（农、林、牧、渔业）增加值 ÷ {y[gdp]} 年地区生产总值（《中国统计年鉴2025》表3-9，初步核算数）。",
        },
        ["nbs_yearbook2025_t3_9"], 4,
    ),
    "secondary_share": (
        lambda r, km2: _div(D(r["gdp_secondary"]), D(r["gdp"])),
        {
            "group": "industry", "name": "第二产业占比", "icon": "i-manufacturing", "emoji": "🏭",
            "unit": "%（推算）", "format": "pct", "scale": "linear", "higher_is": "neutral", "digits": 1,
            "ramp": ["#1f0d05", "#4a1f0b", "#7f3a12", "#b8601d", "#e39a4a", "#fbd9a8"],
            "description": "推算值：{y[gdp]} 年第二产业（工业和建筑业）增加值 ÷ {y[gdp]} 年地区生产总值（《中国统计年鉴2025》表3-9，初步核算数）。",
        },
        ["nbs_yearbook2025_t3_9"], 5,  # 4 digits tie 辽宁 and 四川 (0.3527) on the 2024 figures
    ),
    "tertiary_share": (
        lambda r, km2: _div(D(r["gdp_tertiary"]), D(r["gdp"])),
        {
            "group": "industry", "name": "第三产业占比", "icon": "i-finance", "emoji": "🏦",
            "unit": "%（推算）", "format": "pct", "scale": "linear", "higher_is": "neutral", "digits": 1,
            "ramp": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"],
            "description": "推算值：{y[gdp]} 年第三产业（服务业）增加值 ÷ {y[gdp]} 年地区生产总值（《中国统计年鉴2025》表3-9，初步核算数）。",
        },
        ["nbs_yearbook2025_t3_9"], 4,
    ),
    "farm_jobs": (
        lambda r, km2: _div(D(r["jobs_primary"]), D(r["employed"])),
        {
            "group": "industry", "name": "农业就业占比", "icon": "l-farm-jobs", "emoji": "🧑‍🌾",
            "unit": "%（推算）", "format": "pct", "scale": "linear", "higher_is": "neutral", "digits": 1,
            "ramp": ["#1c1a05", "#45410f", "#76701d", "#a8a033", "#d4ce62", "#f8f6c4"],
            "description": "推算值：{y[employed]} 年末第一产业就业人员 ÷ {y[employed]} 年末就业人员合计（《中国统计年鉴2025》表4-3）。",
        },
        ["nbs_yearbook2025_t4_3"], 4,
    ),
    "grain_pc": (
        lambda r, km2: _div(D(r["grain_output"]) * D(10) ** 7, D(r["population"])),  # 万吨 → 公斤
        {
            "group": "resources", "name": "人均粮食产量", "icon": "y-food", "emoji": "🌾",
            "unit": "公斤/人（推算）", "format": "int", "scale": "log", "higher_is": "neutral",
            "ramp": ["#1c1405", "#46330b", "#7a5a14", "#b08a22", "#d9bd4f", "#f7ecb0"],
            "description": "推算值：{y[grain_output]} 年粮食总产量（国家统计局 {y[grain_output]} 年粮食产量公告，表2）÷ {y[population]} 年普查常住人口，"
            "单位公斤/人。两者年份不同。",
        },
        ["nbs_grain2025", "nbs_census2020"], 2,  # 1 decimal ties 天津 and 青海 (201.4) on the 2025 figures
    ),
    "power": (
        lambda r, km2: D(r["electricity"]),
        {
            "group": "resources", "name": "发电量", "icon": "l-power", "emoji": "⚡",
            "unit": "亿千瓦时", "format": "float", "scale": "log", "higher_is": "neutral", "exact": True,
            "ramp": ["#14161f", "#2e2a4a", "#5b3466", "#93405f", "#cf6a4a", "#f4b860"],
            "description": "{y[electricity]} 年发电量（全部电源），沿用原表单位亿千瓦时（《中国统计年鉴2025》表9-19）。是全省总量，不是人均。",
        },
        ["nbs_yearbook2025_t9_19"], 2,
    ),
    "rd_intensity": (
        lambda r, km2: _div(D(r["rd_spending_gdp_year"]), D(r["gdp"])),  # both the GDP year, not the newer R&D year
        {
            "group": "knowledge", "name": "研发强度", "icon": "y-science", "emoji": "🔬",
            "unit": "%（推算）", "format": "pct", "scale": "linear", "higher_is": "neutral", "digits": 2,
            "ramp": ["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"],
            "description": "推算值：{y[rd_spending_gdp_year]} 年 R&D 经费（《{y[rd_spending_gdp_year]}年全国科技经费投入统计公报》附表2「{y[rd_spending_gdp_year]}年R&D经费（亿元）」）"
            "÷ {y[gdp]} 年地区生产总值（《中国统计年鉴2025》表3-9，初步核算数）。两个数取同一年；面板上的研发经费是更新的 {y[rd_spending]} 年数。",
        },
        ["nbs_rd2024", "nbs_yearbook2025_t3_9"], 5,
    ),
    "colleges": (
        lambda r, km2: _div(D(r["colleges"]) * D(10) ** 6, D(r["population"])),
        {
            "group": "knowledge", "name": "高等学校", "icon": "l-degrees", "emoji": "🎓",
            "unit": "所/百万人（推算）", "format": "float", "scale": "linear", "higher_is": "neutral", "digits": 2,
            "ramp": ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"],
            "description": "推算值：{y[colleges]} 年普通高等学校数（《中国统计年鉴2025》表21-15）÷ {y[population]} 年普查常住人口 × 100 万，"
            "单位所/百万人。两者年份不同。",
        },
        ["nbs_yearbook2025_t21_15", "nbs_census2020"], 3,  # 3 decimals keep the 31 values distinct
    ),
}

# City lenses (LENSES-2): id → (value function (city → (value, year) | (None, None)), metadata, sources, source label).
CITY_NOTE = "按“离哪个城市最近”给格子上色，只在本省内比较；这是示意，不是行政区划边界。"
CITY_NO_DATA = "灰色：这个城市没有这项官方数字（或没有对应的数据）。"
CITY_SOURCE_LABEL = "各市国民经济和社会发展统计公报、省统计年鉴（逐市来源见城市页）"
CITY_CENSUS_LABEL = "国家统计局 2020 年第七次人口普查（分市常住人口）"
CENSUS_YEAR = 2020


def _records(city: dict) -> list[dict]:
    """The city's economy records, newest first (the headline `city_economy`, then `city_economy_years`)."""
    return [r for r in [city.get("city_economy"), *(city.get("city_economy_years") or [])] if r]


def _newest(field: str):
    def get(city: dict):
        for rec in _records(city):
            if rec.get(field) is not None:
                return rec[field], rec["year"]
        return None, None
    return get


def _gap(city: dict):
    """urban ÷ rural income of the newest record that has both (never mixed across years), 2 decimals."""
    for rec in _records(city):
        u, r = rec.get("income_urban_yuan"), rec.get("income_rural_yuan")
        if u is not None and r is not None and r > 0:
            return round(u / r, 2), rec["year"]
    return None, None


def _census_population(city: dict):
    return (city["population"], CENSUS_YEAR) if city.get("population") is not None and city.get("population_source") == "census2020" else (None, None)


CITY_LENSES = {
    "city_gdp_pc": (_newest("gdp_per_capita_yuan"), {
        "name": "人均地区生产总值", "icon": "y-gold", "emoji": "💰", "unit": "元", "format": "cny", "scale": "log", "higher_is": "good", "exact": True,
        "ramp": ["#2a1a05", "#5c3a0c", "#9a6a17", "#d1a12e", "#f1d36a", "#fff6cc"],
        "description": "各市人均地区生产总值，单位元（各市公报或省统计年鉴所列数字，不是本图推算）。",
    }, ["cn_city_economy2023"], CITY_SOURCE_LABEL),
    "city_gdp": (_newest("gdp_yi"), {
        "name": "地区生产总值", "icon": "y-gdp", "emoji": "🏙️", "unit": "亿元", "format": "float", "scale": "log", "higher_is": "neutral", "exact": True,
        "ramp": ["#2a1a05", "#5c3a0c", "#9a6a17", "#d1a12e", "#f1d36a", "#fff6cc"],
        "description": "各市地区生产总值，单位亿元（各市公报或省统计年鉴所列数字）。是全市总量，不是人均。",
    }, ["cn_city_economy2023"], CITY_SOURCE_LABEL),
    "city_income_urban": (_newest("income_urban_yuan"), {
        "name": "城镇居民人均可支配收入", "icon": "l-income", "emoji": "💵", "unit": "元", "format": "cny", "scale": "linear", "higher_is": "good", "exact": True,
        "ramp": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
        "description": "各市城镇居民人均可支配收入，单位元（各市公报或省统计年鉴所列数字）。",
    }, ["cn_city_economy2023"], CITY_SOURCE_LABEL),
    "city_income_rural": (_newest("income_rural_yuan"), {
        "name": "农村居民人均可支配收入", "icon": "l-farm-jobs", "emoji": "🧑‍🌾", "unit": "元", "format": "cny", "scale": "linear", "higher_is": "good", "exact": True,
        "ramp": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
        "description": "各市农村居民人均可支配收入，单位元（各市公报或省统计年鉴所列数字）。",
    }, ["cn_city_economy2023"], CITY_SOURCE_LABEL),
    "city_income_gap": (_gap, {
        "name": "城乡收入比", "icon": "l-poverty", "emoji": "⚖️", "unit": "倍（推算）", "format": "float", "scale": "linear", "higher_is": "neutral", "digits": 2,
        "ramp": ["#14161f", "#2e2a4a", "#5b3466", "#93405f", "#cf6a4a", "#f4b860"],
        "description": "推算值：城镇居民人均可支配收入 ÷ 农村居民人均可支配收入，取自同一年的同一条记录，保留 2 位小数；任何一项缺失就不算。",
    }, ["cn_city_economy2023"], CITY_SOURCE_LABEL),
    "city_population": (_census_population, {
        "name": "常住人口（2020 年普查）", "icon": "l-people", "emoji": "👥", "unit": "人", "format": "float", "scale": "log", "higher_is": "neutral", "exact": True,
        "ramp": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"],
        "description": "2020 年第七次人口普查的各市常住人口（只用普查数，不用估计数）。",
    }, ["cn_city_census2020"], CITY_CENSUS_LABEL),
    "city_syl": (syl.city_value, {
        "name": "“双一流”建设高校", "icon": "l-degrees", "emoji": "🎓", "unit": "所", "format": "int", "scale": "linear", "higher_is": "neutral",
        "domain": [0, 8],  # the ramp clamps above 8 (the legend says ≥ 8): 北京's 34 would otherwise flatten every other city
        "ramp": ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"],
        "description": "各市的第二轮“双一流”建设高校数，单位所（教研函〔2022〕1号 附件1，2022 年名单）；学校所在地取教育部《全国普通高等学校名单》"
        "（截至 2026 年 6 月 17 日，2026-06-18 通知），只在所在地正是该市本名时才算（县级市等不放）。名单全国完整：没有建设高校的城市记为 0。"
        "名单只含内地高校，港澳台的城市无数据。",
    }, ["cn_shuangyiliu_2022", "cn_gaoxiao_mingdan_2026"], "教育部、财政部、国家发展改革委：教研函〔2022〕1号；教育部：全国普通高等学校名单（2026 年 6 月）"),
}

URBAN_LABEL = "住房和城乡建设部《2025年城市建设统计年鉴》"
URBAN_NO_DATA = "灰色：这个城市没有这项官方数字（年鉴没有列这个城市，或这一格是空的）。"
CITY_LENSES.update({
    "city_metro_km": (urban.metro_km, {
        "name": "轨道交通运营里程", "icon": "t-rail", "emoji": "🚇", "unit": "公里", "format": "float", "scale": "log", "higher_is": "neutral", "exact": True,
        "ramp": ["#0b1f2a", "#0f4a5c", "#127a82", "#2fb08f", "#9be0a8", "#f1ffd0"],
        "description": "各市已建成的城市轨道交通线路长度，单位公里（年鉴表 7-1-1 的“合计”，含地铁、轻轨、有轨等各种制式）。"
        "年鉴的轨道交通表只列有（或在建）轨道交通的城市：没有列的城市不是 0，显示为无数据；漳州、眉山只列了在建线路，没有建成里程，也无数据。",
        "no_data": "灰色：年鉴的轨道交通表没有列这个城市（没有建成线路，或没有这一格）；不是 0。",
    }, ["cn_mohurd_metro_2025"], URBAN_LABEL),
    "city_green_cover": (urban.build_value("green_cover_pct"), {
        "name": "建成区绿化覆盖率", "icon": "l-forest", "emoji": "🌳", "unit": "%", "format": "float", "scale": "linear", "higher_is": "good", "exact": True,
        "ramp": ["#10210f", "#1f4a1c", "#2f7d2c", "#5fae45", "#a8d86a", "#eefaa0"],
        "description": "各市建成区绿化覆盖率，单位 %（年鉴表 1-1-1 所印的两位小数）。",
        "no_data": URBAN_NO_DATA,
    }, ["cn_mohurd_build_2025"], URBAN_LABEL),
    "city_park_green": (urban.build_value("park_green_m2"), {
        "name": "人均公园绿地面积", "icon": "w-park", "emoji": "🏞️", "unit": "平方米", "format": "float", "scale": "linear", "higher_is": "good", "exact": True,
        "ramp": ["#0e1f1a", "#1b4a3a", "#2a7a58", "#4fb07a", "#9ee0a2", "#eaffc9"],
        "description": "各市人均公园绿地面积，单位平方米（年鉴表 1-1-1 所印的两位小数）。",
        "no_data": URBAN_NO_DATA,
    }, ["cn_mohurd_build_2025"], URBAN_LABEL),
    "city_airport_pax": (urban.airport_passengers, {
        "name": "机场旅客吞吐量", "icon": "t-airport", "emoji": "✈️", "unit": "人次", "format": "float", "scale": "log", "higher_is": "neutral", "exact": True,
        "ramp": ["#0a1530", "#17306b", "#2a5db0", "#4f93d8", "#a3cdf0", "#fff3c4"],
        "description": "各市运输机场的年旅客吞吐量，单位人次（民航局《2025年全国民用运输机场生产统计公报》附件）；一个城市有几个机场时相加。"
        "没有运输机场的城市不是 0，显示为无数据。",
        "no_data": "灰色：这个城市没有运输机场的数字（没有运输机场、机场列了几个城市，或统计表这一格是空的）；不是 0。",
    }, ["caac_airports_2025"], "中国民用航空局《2025年全国民用运输机场生产统计公报》附件"),
    "city_port_cargo": (urban.port_cargo, {
        "name": "港口货物吞吐量", "icon": "t-port", "emoji": "⚓", "unit": "万吨", "format": "float", "scale": "log", "higher_is": "neutral", "exact": True,
        "ramp": ["#071a26", "#0c3d57", "#12708a", "#2fa7a0", "#8fd9b8", "#f4ffd6"],
        "description": "各市港口的年货物吞吐量，单位万吨（交通运输部《2025年港口货物、集装箱吞吐量》）；一个城市有几个港口时相加。"
        "没有列入这张表的城市不是 0，显示为无数据。",
        "no_data": "灰色：这个城市没有这项港口数字（不在交通运输部的港口表里，或港口列了几个城市）；不是 0。",
    }, ["mot_ports_2025"], "交通运输部《2025年港口货物、集装箱吞吐量》"),
})


def city_vintage(years: list) -> str:
    """The generated sentences closing a city lens description: the years the cities' values come from and how many
    cities have none. Counted from the data, never typed."""
    got = [y for y in years if y is not None]
    by = sorted({y: got.count(y) for y in got}.items(), reverse=True)
    parts = "，".join(f"{y} 年 {n} 个" for y, n in by)
    tail = "；不同年份之间不能直接比较。" if len(by) > 1 else "。"
    return f"各市取自己最新的年份：{parts}{tail}{len(years) - len(got)} 个城市无数据。"


def city_cells(world: dict, cities: list[dict], abbrs: list[str]) -> list[int]:
    """Per hex: the index in `cities` of the nearest city seed of the hex's own province, or -1 (water, foreign, or a
    province with no city). A seed is the centre of the city's banner cell; ties go to the earlier city. `abbrs` is the
    abbreviation of each of the world's provinces, in order (a city's `states` holds one)."""
    grid = HexGrid(**world["grid"])
    at = {a: s for s, a in enumerate(abbrs)}
    seeds: dict[int, list] = {}
    for k, c in enumerate(cities):
        s = at.get(c["states"][0]) if c.get("states") else None
        if s is not None:
            seeds.setdefault(s, []).append((k, *grid.center(*grid.col_row(c["cell"]))))
    out = []
    for i, o in enumerate(world["owner"]):
        if o < 0 or o not in seeds:
            out.append(-1)
            continue
        x, y = grid.center(*grid.col_row(i))
        out.append(min(seeds[o], key=lambda s: ((s[1] - x) ** 2 + (s[2] - y) ** 2, s[0]))[0])
    return out


# The short source label the legend shows (the sources' own vintages are partly English); one per lens.
PROVINCE_LABELS = {
    "density": "国家统计局 {y[population]} 年人口普查 · 本图推算面积",
    "income": "国家统计局《中国统计年鉴2025》· {y[disposable_income]} 年",
    "gdp_pc": "国家统计局：生产总值 {y[gdp]} 年 · 人口 {y[population]} 年",
    "primary_share": "国家统计局《中国统计年鉴2025》· {y[gdp]} 年",
    "secondary_share": "国家统计局《中国统计年鉴2025》· {y[gdp]} 年",
    "tertiary_share": "国家统计局《中国统计年鉴2025》· {y[gdp]} 年",
    "farm_jobs": "国家统计局《中国统计年鉴2025》· {y[employed]} 年末",
    "grain_pc": "国家统计局：粮食 {y[grain_output]} 年 · 人口 {y[population]} 年",
    "power": "国家统计局《中国统计年鉴2025》· {y[electricity]} 年",
    "rd_intensity": "国家统计局、科学技术部、财政部：R&D {y[rd_spending_gdp_year]} 年 · 生产总值 {y[gdp]} 年",
    "colleges": "国家统计局：学校 {y[colleges]} 年 · 人口 {y[population]} 年",
}


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits (as lenses.py, the US builder)."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward (his rule, as lenses.py)."""
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


def hex_area_km2(radius: float) -> float:
    """Area of one pointy-top hex of circumradius `radius` km."""
    return 1.5 * math.sqrt(3) * radius**2


def province_values(rows: dict[str, dict], land_km2: dict[str, float]) -> dict[str, dict[str, float | None]]:
    """{lens id: {province name: value}} for the 31 provinces in `rows` (exact CSV decimal text, CSV units).

    land_km2: the map-derived land area of each province. Shares are 0..1 fractions; gdp_pc is in 万元."""
    out = {}
    for lid, (fn, meta, _, digits) in PROVINCE_LENSES.items():
        vals = {}
        for name, row in rows.items():
            km2 = land_km2.get(name)
            v = fn(row, D(repr(km2)) if km2 else None)
            if v is not None and lid == "gdp_pc":
                v = v / cs.WAN  # yuan per person → 万元
            vals[name] = None if v is None else round(float(v), digits)
        out[lid] = vals
    return out


def minmax_domain(values, log: bool) -> list[float] | None:
    """[min, max] of the non-null values rounded outward (2 significant digits); positive values only on a log scale."""
    vals = [v for v in values if v is not None and (v > 0 or not log)]
    if not vals:
        return None
    return [nice(min(vals), False), nice(max(vals), True)]


def land_values(pct: dict, owner: list[int], cover: list[int], keys: list[str]) -> list[float | None]:
    """Per hex: the summed land-cover shares as a 0..1 fraction on province hexes with land-cover samples, else null."""
    return [round(sum(pct[k][i] for k in keys) / 100, 2) if owner[i] >= 0 and cover[i] else None
            for i in range(len(owner))]


def build_doc(world: dict, provinces: dict[str, dict], rows: dict[str, dict], vintage: str,
              years: dict[str, int], cities: list[dict] | None = None) -> dict:
    """The lenses.json document. world: the _world interim; provinces: code → Natural Earth province record
    (name, null_stats); rows: NBS rows by short province name; years: {field: data year} from the sources;
    cities: cities.json in its order (adds the city lenses, `city_cells` and `city_ids`)."""
    owner, n = world["owner"], len(world["owner"])
    area = hex_area_km2(world["grid"]["radius"])
    names = [provinces[c]["name"] for c in world["states"]]
    with_stats = {provinces[c]["name"] for c in world["states"] if not provinces[c]["null_stats"]}
    if set(rows) != with_stats:
        raise ValueError(f"NBS rows and map provinces differ: {sorted(set(rows) ^ with_stats)}")
    hexes = [0] * len(names)
    for o in owner:
        if o >= 0:
            hexes[o] += 1
    land_km2 = {names[s]: hexes[s] * area for s in range(len(names)) if hexes[s]}
    by_lens = province_values(rows, land_km2)

    lenses = []
    for lid, (_, meta, sources, _) in PROVINCE_LENSES.items():
        per_state = [by_lens[lid].get(nm) if nm in rows else None for nm in names]
        values = [per_state[o] if o >= 0 else None for o in owner]
        lenses.append({
            "id": lid, **meta, "fill": "province", "source": sources[0], "sources": sources,
            "source_label": PROVINCE_LABELS[lid].format(y=years), "no_data": NO_DATA,
            "description": f"{meta['description'].format(y=years)}{WHOLE}{NO_DATA}这三地显示为无数据。{PROVINCE_DOMAIN_NOTE}",
            "domain": minmax_domain(list(by_lens[lid].values()), meta["scale"] == "log"),
            "values": values,
        })
    pct, cover = world.get("pct"), world.get("cover") or [1] * n
    if pct:
        for lid, (keys, meta) in LAND_LENSES.items():
            values = land_values(pct, owner, cover, keys)
            lenses.append({
                "id": lid, "group": "land", **meta, "unit": "占陆地比例", "format": "pct", "scale": "linear",
                "higher_is": "neutral", "source": LAND_SOURCE, "sources": [LAND_SOURCE], "source_label": LAND_LABEL,
                "description": f"{meta['description']}MODIS 2024 年土地覆盖（500 米），每格约 200 个采样点。"
                f"境外和水域格子无数据。{LAND_DOMAIN_NOTE}",
                "domain": percentile_domain(values, False) or [0, 1],
                "values": values,
            })
    else:
        print("    _world has no land-cover shares (pct): land lenses skipped")
    extra = {}
    if cities:
        cells = city_cells(world, cities, [provinces[c]["abbr"] for c in world["states"]])
        lenses = city_lenses(cities, province_gdp(cities, rows, years)) + lenses
        extra = {"city_cells": cells, "city_ids": [c["id"] for c in cities]}
    groups = [g for g in GROUPS if any(l["group"] == g["id"] for l in lenses)]
    return {"vintage": vintage, "groups": groups, **extra, "lenses": lenses}


def province_gdp(cities: list[dict], rows: dict[str, dict], years: dict[str, int]) -> dict[int, tuple]:
    """{city index: (亿元, year)} for the municipalities (`figures_from: "province"`): the NBS table 3-9 prints the province's
    GDP in 亿元, so the printed text is read as is (no rounding, no yuan round trip). Absent row or figure: not listed.
    Only GDP: no official per-capita GDP or urban/rural income of a province is in the build (never computed)."""
    return {k: (float(rows[c["name"]]["gdp"]), years["gdp"]) for k, c in enumerate(cities)
            if c.get("figures_from") == "province" and c.get("name") in rows and rows[c["name"]].get("gdp") not in (None, "")}


def city_lenses(cities: list[dict], muni_gdp: dict[int, tuple] | None = None) -> list[dict]:
    """The city lenses (fill "city"): one value and year per city, in the order of `cities`; null stays null.
    muni_gdp fills city_gdp for a municipality that has no city figure (see province_gdp)."""
    out = []
    for lid, (fn, meta, sources, label) in CITY_LENSES.items():
        got = [fn(c) for c in cities]
        used = []
        if lid == "city_gdp":
            for k, v in (muni_gdp or {}).items():
                if got[k][0] is None:
                    got[k] = v
                    used.append(cities[k]["name"])
            if used:
                sources = [*sources, "nbs_yearbook2025_t3_9"]
        note = f"{'、'.join(used)}用的是国家统计局分省数字（年份见提示）。" if used else ""
        if lid == "city_syl":
            note = syl.description_tail(cities)
        elif lid in ("city_airport_pax", "city_port_cargo"):
            note = urban.hub_note(cities, "airports" if lid == "city_airport_pax" else "ports")
        vals, yrs = [g[0] for g in got], [g[1] for g in got]
        out.append({
            "id": lid, "group": "city", **meta, "fill": "city", "source": sources[0], "sources": sources, "source_label": label,
            "no_data": meta.get("no_data", CITY_NO_DATA),
            "description": f"{meta['description']}{CITY_NOTE}柱状图数的是城市个数。{note}{city_vintage(yrs)}",
            "domain": meta.get("domain") or minmax_domain(vals, meta["scale"] == "log"),
            "city_values": vals, "city_years": yrs,
        })
    return out


def build() -> None:
    world = load_interim("_world")
    provinces = {p["code"]: p for p in load_interim("natural_earth")["provinces"]}
    tables = {sid: load_interim(sid) for sid in cs.NBS_SOURCES}
    rows, years = cs.merge_rows(tables), cs.merge_years(tables)
    vintage = f"MODIS 土地覆盖 2024；国家统计局：人口 {years['population']} 年普查，其余按各字段自己的年份"
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    doc = build_doc(world, provinces, rows, vintage, years, cities)
    write_web("lenses.json", doc)
    print(f"    {len(doc['lenses'])} lenses in {len(doc['groups'])} groups: {', '.join(l['id'] for l in doc['lenses'])}")
