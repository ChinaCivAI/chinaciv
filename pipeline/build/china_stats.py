"""The China build's game-concept → real-data mapping, and the province figures, in one place.

As in the original map, a yield is a name given to a real figure:

* Gold = gross regional product (yuan), NBS yearbook 2025 table 3-9 (2024, preliminary).
* Food = primary-sector employment; Production = secondary-sector employment (table 4-3, end of 2024).
* Science = R&D spending (yuan), 2025 national R&D bulletin, annex table 2.
* Culture = workers in culture, sports and entertainment (门类 R), 第五次全国经济普查 table 1-8, legal units, 2023-12-31.
  Cities other than the four municipalities have no comparable city table, so their culture stays null.

Not every field has the same year: population is the 2020 census, grain and R&D 2025, most of the rest 2024, and culture, museums and
libraries 2023 (no 2024 source). The year of each field is read from its source (`merge_years`) and carried to the
built JSON (`years`, `stats_year`, `gdp_year`, the `year` of each yield and field), never typed twice. Taiwan, Hong
Kong and Macau are always null (none of these tables covers them). Missing data is null, never 0. Helper module: no build().
"""

from __future__ import annotations

from decimal import Decimal

from ..sources.nbs_culture import SCOPE_ECON, SCOPE_GROUP, number
from .yields import economy

# The NBS sources (pipeline/sources/nbs_provinces.py), one per publisher table.
NBS_SOURCES = ["nbs_census2020", "nbs_yearbook2025_t3_9", "nbs_yearbook2025_t4_3", "nbs_yearbook2025_t6_18",
               "nbs_yearbook2025_t9_19", "nbs_yearbook2025_t21_15", "nbs_grain2025", "nbs_rd2025", "nbs_rd2024", "nbs_ec5_t1_8",
               "nbs_yearbook2024_t23_28", "nbs_yearbook2024_t23_25"]
YI = Decimal(10) ** 8  # 亿
WAN = Decimal(10) ** 4  # 万
# The 文化 yield and the museum and library fields (sources/nbs_culture.py): row key → states.json key. Kept in the
# publisher's units; a blank printed cell is null.
CULTURE_FIELDS = ["culture_workers", "museum_count", "museum_visits", "library_count", "library_holdings"]
SECTORS = ["primary", "secondary", "tertiary"]

# User-facing text is Simplified Chinese (context/PLAYERS.md rules 1-8). `{year}` in a text is filled from the data
# year of the field the yield or field is made from (`year_of`), by `resolve`.
INDUSTRIES = {
    "primary": "第一产业（农、林、牧、渔业）",
    "secondary": "第二产业（工业和建筑业）",
    "tertiary": "第三产业（服务业）",
}

# Templates: `year_of` names the source field whose data year the yield has; `resolve(years)` returns the real ones.
YIELDS = [
    {
        "key": "food", "icon": "y-food", "emoji": "🌾", "label": "粮食", "color": "#7fbf3f", "unit": "workers",
        "industries": ["primary"], "year_of": "jobs_primary",
        "source": "国家统计局《中国统计年鉴2025》表4-3「分地区就业人员构成(2024年底数)」（{year} 年末）",
        "description": "第一产业（农、林、牧、渔业）就业人员数，{year} 年末。",
    },
    {
        "key": "production", "icon": "y-production", "emoji": "⚙️", "label": "生产力", "color": "#d9823b",
        "unit": "workers", "industries": ["secondary"], "year_of": "jobs_secondary",
        "source": "国家统计局《中国统计年鉴2025》表4-3「分地区就业人员构成(2024年底数)」（{year} 年末）",
        "description": "第二产业（工业和建筑业）就业人员数，{year} 年末。",
    },
    {
        "key": "gold", "icon": "y-gold", "emoji": "💰", "label": "金币", "color": "#f2c94c", "unit": "cny",
        "industries": [], "year_of": "gdp",
        "source": "国家统计局《中国统计年鉴2025》表3-9「地区生产总值(2024年)」（{year} 年，初步核算数）",
        "description": "地区生产总值，{year} 年，单位元。原表注：「注：表中数据为初步核算数。」「本表绝对数按当年价格计算，指数按不变价格计算。」",
    },
    {
        "key": "science", "icon": "y-science", "emoji": "🔬", "label": "科技", "color": "#4fa3e0", "unit": "cny",
        "industries": [], "year_of": "rd_spending",
        "source": "国家统计局、科学技术部、财政部《2025年全国科技经费投入统计公报》附表2，「R&D经费（亿元）」一栏",
        "description": "R&D 经费，{year} 年，单位元。",
    },
    {
        "key": "culture", "icon": "y-culture", "emoji": "🎭", "label": "文化", "color": "#b07ce0", "unit": "workers",
        "industries": [], "year_of": "culture_workers",
        "source": "国务院第五次全国经济普查领导小组办公室《中国经济普查年鉴2023》表1-8",
        "description": "文化、体育和娱乐业法人单位从业人员数，第五次全国经济普查，标准时点 2023 年 12 月 31 日。只统计法人单位。",
        "scope_note": f"{SCOPE_ECON}。{SCOPE_GROUP}",
        "link": "https://www.stats.gov.cn/sj/pcsj/jjpc/5jp/zk/html/A1-08.jpg",
    },
]

LIBRARY_GAP_NOTE = "31 个省的合计与原表印的全国行不相等（公共图书馆 3245 对 3246；总藏量 139186 对 143609），原表没有印出说明。"

# Province figures shown beside the yields: key → label, unit, the publisher's unit note, and `year_of` (the source
# field whose data year the figure has; here the key itself).
FIELDS = {
    "disposable_income": {"label": "居民人均可支配收入", "unit": "cny",
                          "note": "全体居民人均可支配收入，单位元（《中国统计年鉴2025》表6-18「分地区居民人均可支配收入」，{year} 年一栏）。"},
    "grain_output": {"label": "粮食总产量", "unit": "万吨",
                     "note": "粮食总产量，沿用原表单位万吨（《国家统计局关于{year}年粮食产量数据的公告》表2，总产量一栏，2025-12-12）。"
                     "原表注：「注：此表中部分数据因四舍五入，分省合计数与全国数略有差异。」"},
    "rd_spending": {"label": "研发经费", "unit": "cny",
                    "note": "R&D 经费，单位元（《{year}年全国科技经费投入统计公报》附表2，「R&D经费（亿元）」一栏，2026-10-16）。"},
    "electricity": {"label": "发电量", "unit": "亿千瓦时",
                    "note": "全部发电量（不只是水电），沿用原表单位亿千瓦时（《中国统计年鉴2025》表9-19「分地区主要能源产品产量」，{year} 年）。"},
    "colleges": {"label": "普通及职业高等学校", "unit": "所",
                 "note": "普通本科、职业本科和高职（专科）院校合计（《中国统计年鉴2025》表21-15「分地区普通、职业高等学校情况(2024年)」，学校数一栏）。"},
    "museum_count": {"label": "国有博物馆", "unit": "个",
                     "note": "国有博物馆机构数，单位个（《中国统计年鉴2024》表23-28）。原表另印一行「中央」，没有加到任何一个省里。"},
    "museum_visits": {"label": "国有博物馆参观人次", "unit": "万人次",
                      "note": "国有博物馆参观人次，沿用原表单位万人次（《中国统计年鉴2024》表23-28）。"
                      "西藏一栏原表印为 0。原表另印一行「中央」，没有加到任何一个省里。"},
    "library_count": {"label": "公共图书馆", "unit": "个",
                      "note": "公共图书馆机构数，单位个（《中国统计年鉴2024》表23-25）。" + LIBRARY_GAP_NOTE},
    "library_holdings": {"label": "公共图书馆总藏量", "unit": "万册件",
                         "note": "公共图书馆总藏量，沿用原表单位万册件（《中国统计年鉴2024》表23-25）。" + LIBRARY_GAP_NOTE},
}


def merge_years(tables: dict[str, dict]) -> dict[str, int]:
    """{source field: data year} from the sources' own `years` (read from their column names or table years)."""
    out: dict[str, int] = {}
    for sid in NBS_SOURCES:
        for field, year in tables[sid]["years"].items():
            if out.setdefault(field, year) != year:
                raise ValueError(f"{field}: two years {out[field]} and {year}")
    return out


def resolve(years: dict[str, int]) -> tuple[list[dict], dict[str, dict]]:
    """(yields, fields) for nation.json: the templates with each one's `year` and `{year}` filled from `years`."""
    yields = []
    for y in YIELDS:
        yr = years[y["year_of"]]
        out = {k: (v.format(year=yr) if isinstance(v, str) else v) for k, v in y.items() if k != "year_of"}
        yields.append({**out, "year": yr})
    fields = {}
    for k, f in FIELDS.items():
        yr = years[k]
        fields[k] = {**f, "note": f["note"].format(year=yr), "year": yr}
    return yields, fields


def _yuan(yi: str) -> int:
    return int(Decimal(yi) * YI)


def _persons(wan: str) -> int:
    return int(Decimal(wan) * WAN)


def merge_rows(tables: dict[str, dict]) -> dict[str, dict]:
    """{source id: interim data} → {province short name: {field: exact decimal text}}."""
    out: dict[str, dict] = {}
    for sid in NBS_SOURCES:
        for name, vals in tables[sid]["rows"].items():
            out.setdefault(name, {}).update(vals)
    return out


def province_figures(row: dict | None, years: dict[str, int]) -> dict:
    """The province's fields for states.json; every value null when `row` is None (Taiwan, Hong Kong, Macau).
    `years` ({source field: year}, `merge_years`) goes into the record's `years`, `population_year`, `stats_year` (the
    employment table's year-end) and `gdp_year`."""
    base = economy({})
    if row is None:
        return {**base, "jobs": {k: None for k in SECTORS}, "gdp_by_industry": None,
                "population_year": None, "stats_year": None, "years": None, "rd_spending_gdp_year": None,
                **{k: None for k in FIELDS}}
    jobs = {k: _persons(row[f"jobs_{k}"]) for k in SECTORS}
    culture = {k: number(row[k]) for k in CULTURE_FIELDS}
    gdp = _yuan(row["gdp"])
    rd = _yuan(row["rd_spending"])
    return {
        **base,
        "population": int(Decimal(row["population"])),
        "population_year": years["population"],
        "stats_year": years["employed"],
        "years": dict(years),
        "employed": _persons(row["employed"]),
        "jobs": jobs,
        "gdp": gdp,
        "gdp_year": years["gdp"],
        "gdp_by_industry": {k: _yuan(row[f"gdp_{k}"]) for k in SECTORS},
        "yields": {"food": jobs["primary"], "production": jobs["secondary"], "gold": gdp, "science": rd,
                   "culture": culture["culture_workers"]},
        "disposable_income": int(Decimal(row["disposable_income"])),
        "grain_output": float(row["grain_output"]),
        "rd_spending": rd,
        # R&D of the GDP year: only for shares of GDP (the 研发强度 lens and the 科技 report), never shown as an amount.
        "rd_spending_gdp_year": _yuan(row["rd_spending_gdp_year"]),
        "electricity": float(row["electricity"]),
        "colleges": int(Decimal(row["colleges"])),
        **{k: v for k, v in culture.items() if k != "culture_workers"},
    }


def total_of(rows: list[dict], years: dict[str, int]) -> dict:
    """The nation.json `nation` block: the sum over the provinces with data. Per-person income has no sum: null."""
    def add(key):
        vals = [r[key] for r in rows]
        return None if not vals or any(v is None for v in vals) else (round(sum(vals), 2) if isinstance(vals[0], float) else sum(vals))

    nation = {**economy({}), "growth": None, "growth_years": None}
    nation.update({
        "population": add("population"),
        "population_year": years["population"],
        "stats_year": years["employed"],
        "years": dict(years),
        "employed": add("employed"),
        "jobs": {k: sum(r["jobs"][k] for r in rows) for k in SECTORS},
        "gdp": add("gdp"),
        "gdp_year": years["gdp"],
        "gdp_by_industry": {k: sum(r["gdp_by_industry"][k] for r in rows) for k in SECTORS},
        "yields": {y["key"]: (None if any(r["yields"][y["key"]] is None for r in rows)
                              else sum(r["yields"][y["key"]] for r in rows)) for y in YIELDS},
        "disposable_income": None,
        "grain_output": add("grain_output"),
        "rd_spending": add("rd_spending"),
        "rd_spending_gdp_year": add("rd_spending_gdp_year"),
        "electricity": add("electricity"),
        "colleges": add("colleges"),
        # No sum: the printed 全国 rows of tables 23-28 (and the 中央 row) and 23-25 are not the sum of the provinces.
        "museum_count": None, "museum_visits": None, "library_count": None, "library_holdings": None,
    })
    return nation
