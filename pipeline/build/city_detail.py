"""City detail files: the district-level section of a city's page (分区), one file per city.

Writes `web/data/city_detail_<code>.json` for each city in CITIES and `web/data/city_detail.json`, a small index
({"ids": ["310000"]}) that the page reads once, so a city without a file costs no request for a missing one.
(The page's loader accepts only [a-z0-9_-] names, so the per-city file is `city_detail_310000.json`, not a folder.)

Shape of a city file (every block carries its own source line and notes; nothing is computed except where the field
says `derived`):

    {version, code, name, vintage, sources: [source ids], caveats: [...],
     districts:  {columns: [{key, label, unit, basis?, derived?, tip?}], rows: [{code, name, <key>: number | null}], total_pop_2020, source, notes},
     economy:    {metrics: [{key, label, unit}], rows: [{code, name, values: {key: {value, basis?, held_back?}}}], source, notes},
     indicators: {groups: [name], rows: [{group, label, text, value, unit, year, table_no, table}], source, notes},
     history:    {rows: [{year, value, text, unit, basis, census, status}], source, notes}}
(history values keep the unit of their own row: 人 for the censuses of 2000, 2010, 2020 and for 2023, 万人 otherwise)

A missing number is null (the page prints 无数据), never 0. To add another city, write its source module like
pipeline/sources/cn_city_detail.py (or cn_city_detail_bj.py), give it a config like SH and BJ below (columns with
key/label/unit/year/tip, indicator groups, source lines) and one entry in CITIES and BUILDERS; the page needs no change.
A column that is empty for every district is left out of the file's column list. A block a city has no data for is left out of
its file, and the page then leaves the block out too. 北京's economy block comes from a second source (the regional yearbook,
`bj_district_yearbook_2024`): its metrics carry `decimals` (how many the page prints, so no digit is rounded away), `source_unit` and
`table`, and the block carries `title`, `source_url` and `links` ({label, url} per table). 北京's history has two series
(`history.split`: the census moments and the year-end figures, kept apart, the years 2000, 2010 and 2020 occurring in both).

Guangdong's 21 cities (`gd_doc`, source `gd_city_detail_2024`, 《广东统计年鉴2025》 2024 figures) have `indicators` (the city's own tables,
grouped by table; each carries a table number and the table's printed note) and, for the 19 that have counties, `districts` (one row per
县、市、区, one column per figure of tables 23-1 to 23-14, each column with its own printed decimals in `decimals`; `row_label`, `title`).
There is no `history` and no `economy` block and no census column; 东莞 and 中山 have no county tables and so no `districts` block.
"""

from __future__ import annotations

import json
from functools import partial
from pathlib import Path

from ..core.store import load_interim, write_web
from ..sources import cn_city_detail as sa
from ..sources import cn_city_detail_bj as bj
from ..sources import cn_city_detail_bj_econ as bje
from ..sources import cn_city_detail_gd as gd

# the 21 prefecture-level cities of Guangdong (one source file for all: `gd_city_detail_2024`)
GD_SOURCE = "gd_city_detail_2024"
GD_CITIES = {"440100": "广州", "440200": "韶关", "440300": "深圳", "440400": "珠海", "440500": "汕头", "440600": "佛山",
             "440700": "江门", "440800": "湛江", "440900": "茂名", "441200": "肇庆", "441300": "惠州", "441400": "梅州",
             "441500": "汕尾", "441600": "河源", "441700": "阳江", "441800": "清远", "441900": "东莞", "442000": "中山",
             "445100": "潮州", "445200": "揭阳", "445300": "云浮"}

# code → (source id, name); BUILDERS below maps the code to the function that shapes its file
CITIES = {"310000": ("sh_district_detail_2024", "上海"), "110000": ("bj_district_detail_2024", "北京"),
          **{code: (GD_SOURCE, name) for code, name in GD_CITIES.items()}}

# a city whose file also needs a second source: code → source id (its payload is handed to the builder as `extra`)
EXTRA_SOURCES = {"110000": "bj_district_yearbook_2024"}

REQUIRES = list(dict.fromkeys([sid for sid, _ in CITIES.values()] + list(EXTRA_SOURCES.values())))
PRODUCES = ["city_detail.json"] + [f"city_detail_{code}.json" for code in CITIES]

# Table 2.12 is titled 第七次人口普查常住人口分地区年龄构成 (read on tjj.sh.gov.cn, 5 Dec 2026): 2020 census, residents.
AGE_DERIVED_TIP = "推算：按年鉴表2.12（2020 年七普常住人口分年龄）人数计算"

DISTRICT_COLUMNS = [
    {"key": "pop2020", "label": "常住人口", "unit": "人", "tip": "2020 年第七次全国人口普查"},
    {"key": "share2020", "label": "占全市", "unit": "%", "tip": "七普常住人口占全市比重（文件所列，一位小数）"},
    {"key": "area_km2", "label": "面积", "unit": "平方公里"},
    {"key": "subdistricts", "label": "街道", "unit": "个"},
    {"key": "towns", "label": "镇", "unit": "个"},
    {"key": "pop2023_wan", "label": "2023年末常住人口", "unit": "万人", "tip": "2023 年末常住人口（上海统计年鉴 2024 表2.2）"},
    {"key": "migrants_wan", "label": "外来常住", "unit": "万人", "tip": "2023 年外来常住人口（上海统计年鉴 2024 表2.2）"},
    {"key": "revenue", "label": "一般公共预算收入", "unit": "亿元", "basis": "区级",
     "tip": "2023 年一般公共预算收入，区级口径（上海统计年鉴 2024 表4.3）"},
    {"key": "college_per100k", "label": "大专及以上", "unit": "人/10万人", "tip": "2020 年七普每十万人中大专及以上文化程度人口"},
    {"key": "age60", "label": "60岁及以上", "unit": "%", "derived": True, "year": 2020, "tip": AGE_DERIVED_TIP},
]
ECON_METRICS = [
    {"key": "gdp", "label": "地区生产总值", "unit": "亿元"},
    {"key": "industry", "label": "规模以上工业总产值", "unit": "亿元"},
    {"key": "retail", "label": "社会消费品零售总额", "unit": "亿元"},
]
# City-wide indicator groups, in display order; every indicator name must be listed (a new name fails the build).
INDICATOR_GROUPS = {
    "人口": ["户籍人口出生率", "户籍人口死亡率", "户籍人口自然增长率"],
    "经济与贸易": ["居民人均可支配收入", "全社会用电量", "进出口总额", "进口总额", "出口总额"],
    "交通与港口": ["轨道交通运营线路条数", "轨道交通运营线路长度", "轨道交通运营里程（客运周转口径）", "轨道交通运营车辆",
               "旅客发送量", "旅客发送量_铁路", "旅客发送量_公路", "旅客发送量_港口", "旅客发送量_机场",
               "港口货物吞吐量", "港口货物吞吐量_进口", "港口货物吞吐量_出口", "港口外贸货物吞吐量",
               "港口货物吞吐量_外贸进口", "港口货物吞吐量_外贸出口"],
    "教育科技": ["普通高等学校在校学生数", "专利授权量", "R&D经费内部支出", "R&D人员全时当量"],
    "卫生": ["医疗卫生机构数", "医院数", "卫生技术人员数", "医生数", "护师护士数", "医疗卫生机构床位数"],
}


def _grouped(indicators: list[dict], groups: dict[str, list[str]] = INDICATOR_GROUPS) -> list[dict]:
    """The indicators in the order of `groups` (a city's INDICATOR_GROUPS-like dict), each with its group name."""
    group_of = {n: g for g, names in groups.items() for n in names}
    unknown = [i["name"] for i in indicators if i["name"] not in group_of]
    if unknown:
        raise ValueError(f"city indicators without a group in INDICATOR_GROUPS: {unknown}")
    rank = {n: k for k, n in enumerate(n for names in groups.values() for n in names)}
    return [{"group": group_of[i["name"]], **{k: i[k] for k in ("label", "text", "value", "unit", "year", "table_no", "table")}}
            for i in sorted(indicators, key=lambda i: rank[i["name"]])]


def _shown(columns: list[dict], rows: list[dict]) -> list[dict]:
    """The columns that hold a figure for at least one district; a column empty for every district is not shown."""
    return [c for c in columns if any(r.get(c["key"]) is not None for r in rows)]


# Districts shown in the economy block, in the researcher's order of evidence: the three bulletins, then 徐汇 (no figure).
ECON_ORDER = ["浦东新区", "黄浦区", "静安区", "徐汇区"]


def sh_doc(payload: dict) -> dict:
    ds = payload["districts"]
    rows = [{k: d[k] for k in ("code", "name", *(c["key"] for c in DISTRICT_COLUMNS))} for d in ds]
    columns = _shown(DISTRICT_COLUMNS, rows)
    # all four age shares are carried; the table shows 60+, the others are for the page's hover or later use
    for row, d in zip(rows, ds):
        for k in ("age0_14", "age15_59", "age65", "share2010", "townships"):
            row[k] = d[k]
    by_name = {d["name"]: d for d in ds}
    econ_rows = []
    for name in ECON_ORDER:
        d = by_name[name]
        values = {}
        for m in ECON_METRICS:
            k = m["key"]
            v = {"value": d[k]}
            if d.get(f"{k}_held_back"):
                v["held_back"] = True
            values[k] = v
        econ_rows.append({"code": d["code"], "name": name, "values": values})
    hist = payload["history"]
    year2020 = next(h for h in hist if h["year"] == 2020)
    rev_sum = round(sum(d["revenue"] for d in ds), 2)
    skipped = payload["indicators_skipped"]

    return {
        "districts": {
            "columns": columns, "rows": rows, "total_pop_2020": sum(d["pop2020"] for d in ds),
            "census_source": "上海市第七次全国人口普查公报（第二号）表1。",
            "source": "常住人口：上海市第七次全国人口普查公报（第二号）表1；占全市比重：研究员文件所列，原样保留一位小数，未重算；"
                      "街道数、镇数：上海市民政局区划统计表（2024-07-31）；面积、2023 年末常住人口、外来常住人口：上海统计年鉴 2024 表2.2；"
                      "一般公共预算收入（2023 年，区级口径）：上海统计年鉴 2024 表4.3「主要年份区级一般公共预算收支」；"
                      "每 10 万人大专及以上：上海统计年鉴 2024 表2.13；60 岁及以上占比：推算，按上海统计年鉴 2024 表2.12 的各年龄段人数除以合计计算。",
            "notes": ["16 个区的七普常住人口相加等于全市 24,870,895 人，差 0。",
                      "面积、2023 年末常住人口、外来常住人口三项，16 个区相加分别等于年鉴全市数（6,340.50 平方公里、2,487.45 万人、1,007.28 万人）。",
                      f"16 个区的一般公共预算收入（区级口径）相加 {rev_sum:,.2f} 亿元，年鉴表4.3 总计行为 {sa.REVENUE_TABLE_TOTAL:,.2f} 亿元，"
                      "差 0.01 亿元（四舍五入）；16 个区同取表4.3 的区级口径，彼此可比，但不是全口径财政收入。",
                      "崇明区另有乡 2 个；其余区该列在文件中为空，这里不显示。"],
        },
        "economy": {
            "metrics": ECON_METRICS, "rows": econ_rows,
            "source": "2023 年上海市浦东新区、黄浦区、静安区国民经济和社会发展统计公报（各区统计部门发布）。",
            "notes": ["只有 3 个区取到了 2023 年的统计公报数字（浦东、黄浦、静安）；年鉴没有分区生产总值表，其余 12 个区还没有取到公报。",
                      "一般公共预算收入已移到上面的各区一览（16 个区都有，区级口径）。",
                      "徐汇区的地区生产总值来自徐汇区人民政府网站的一篇文章，不是统计公报，证据级别较低，"
                      "这里按无数据处理，没有采用。"],
        },
        "indicators": {
            "groups": list(INDICATOR_GROUPS), "rows": _grouped(payload["indicators"]),
            "source": "上海统计年鉴 2024（上海市统计局），表号见各项。",
            "notes": ([f"{'、'.join(skipped)}：原表数值没有转录，不显示。"] if skipped else []) +
                     ["各项都是 2023 年数字，单位照原表，没有换算。"],
        },
        "history": {
            "rows": [{k: h[k] for k in ("year", "value", "text", "unit", "basis", "census", "status")} for h in hist],
            "source": "1953、1964、1982、1990 年：上海统计年鉴 2024 表2.15「历次人口普查资料」（万人）；"
                      "2000、2010 年：上海市第六次全国人口普查公报引用（人）；2020 年：第七次全国人口普查公报（第二号）表1（人）；"
                      "其余年份：上海统计年鉴 2024 表2.1「户数、人口、人口密度」年末常住人口（万人）；2023 年：表2.2 全市合计 2487.45 万人。",
            "notes": ["1953、1964、1982、1990、2000、2010、2020 年是人口普查数（普查时点），其余年份是年末常住人口，两者口径不同，不能直接连成一条增长线。",
                      "每个数字都按它在文件里的单位显示：普查 2000、2010、2020 年为「人」，1953 至 1990 年普查和逐年年末数为「万人」；"
                      "条形长度统一按万人换算后绘制，只用于画图，不改任何数字。",
                      "2023 年一行在文件里写作 24,874,500 人，原表是 2487.45 万人（表2.2），后四位是补的零，不是更精确的数。",
                      "2010 年用 23,019,148 人（六普公报快速汇总原文）；曾见的另一个数 23,019,196 没有在任何公报原文中找到出处，不采用。",
                      "2020 年用七普公报的 24,870,895 人；年鉴表2.15 的七普数是 2487.09 万人，两者一致，位数不同。"],
        },
        "caveats": [
            "年龄构成是推算：研究员用年鉴表2.12 的各年龄段人数除以合计得出，原表没有占比。",
            "徐汇区地区生产总值来自区政府网站文章，非统计公报，未采用。",
            "一般公共预算收入是年鉴表4.3 的区级口径，16 个区同口径；不是全口径财政收入，也不等于各区公报里的数字。",
            f"2020 年七普 16 区合计 {year2020['value']:,} 人，与全市数一致。",
        ],
    }

# ---------------------------------------------------------------- Beijing

BJ_YEARBOOK = "北京统计年鉴 2024"
BJ_COLUMNS = [
    {"key": "pop2020", "label": "常住人口", "unit": "人", "tip": "2020 年第七次全国人口普查"},
    {"key": "pop2023_wan", "label": "2023年末常住人口", "unit": "万人", "decimals": 1, "tip": f"2023 年末常住人口（{BJ_YEARBOOK} 表3-4）"},
    {"key": "migrants_wan", "label": "外来常住", "unit": "万人", "decimals": 1, "tip": f"2023 年外来常住人口（{BJ_YEARBOOK} 表3-4）"},
    {"key": "urban_wan", "label": "城镇人口", "unit": "万人", "decimals": 1, "tip": f"2023 年城镇常住人口（{BJ_YEARBOOK} 表3-4）"},
    {"key": "rural_wan", "label": "乡村人口", "unit": "万人", "decimals": 1, "tip": f"2023 年乡村常住人口（{BJ_YEARBOOK} 表3-4）"},
    {"key": "density", "label": "人口密度", "unit": "人/平方公里", "tip": f"2023 年人口密度（{BJ_YEARBOOK} 表3-4）"},
    {"key": "births", "label": "出生人数", "unit": "人", "tip": f"2023 年（{BJ_YEARBOOK} 表3-5）"},
    {"key": "deaths", "label": "死亡人数", "unit": "人", "tip": f"2023 年（{BJ_YEARBOOK} 表3-5）"},
    {"key": "subdistricts", "label": "街道", "unit": "个"},
    {"key": "towns", "label": "镇", "unit": "个"},
    {"key": "townships", "label": "乡", "unit": "个"},
]
BJ_INDICATOR_GROUPS = {
    "人口": ["年末常住人口", "城镇人口", "年末户籍人口", "登记结婚对数", "离婚对数"],
    "经济与财政": ["地区生产总值", "人均地区生产总值", "一般公共预算收入", "一般公共预算支出", "规模以上工业总产值（当年价格）",
               "规模以上工业资产总计", "建筑业总产值", "农林牧渔业总产值（当年价格）", "社会消费品零售总额"],
    "收入与价格": ["全市居民人均可支配收入", "全市居民人均消费支出", "城镇非私营单位在岗职工平均工资", "年末实有城镇登记失业人员",
               "居民消费价格指数（上年=100）", "工业生产者出厂价格指数（上年=100）"],
    "贸易、旅游与金融": ["地区货物进出口总值", "实际利用外商直接投资额", "入境游客人数", "国内游客人数", "国际旅游收入", "国内旅游收入",
                 "金融机构本外币存款余额", "金融机构本外币贷款余额", "原保险保费收入", "证券市场交易额"],
    "资源与城市运行": ["能源消费总量", "水资源总量", "城市绿化覆盖率", "全社会用电量", "自来水销售总量", "居民燃气用户", "公共交通客运量", "污水处理率"],
    "教育科技": ["研究与试验发展经费内部支出", "技术合同成交总额", "专利授权量", "在校生数", "专任教师数", "公共图书馆总藏数"],
    "卫生与社保": ["医疗卫生机构个数", "医疗机构实有床位数", "医疗卫生技术人员数", "执业（助理）医师", "注册护士",
               "参加企业职工基本养老保险人数", "参加职工基本医疗保险人数"],
}


BJ_BOOK = "北京区域统计年鉴2024"
SHIFT_NOTE = "原表单位万元，照原数移位为亿元，未四舍五入。"
# the six districts whose 城镇居民 income table 3-41 prints the same figure as table 3-40 (checked at build time)
BJ_CENTRAL = ["东城区", "西城区", "朝阳区", "丰台区", "石景山区", "海淀区"]
# (key, label, unit shown, decimals shown: all the digits the figure has, tip)
BJ_ECON_METRICS = [
    ("gdp", "地区生产总值", "亿元", 4, "表3-10，2023 年为初步核算数"),
    ("primary", "第一产业", "亿元", 4, "地区生产总值按产业分，表3-10"),
    ("secondary", "第二产业", "亿元", 4, "地区生产总值按产业分，表3-10"),
    ("tertiary", "第三产业", "亿元", 4, "地区生产总值按产业分，表3-10"),
    ("revenue", "一般公共预算收入", "亿元", 4, "区级口径，表3-11"),
    ("retail", "社会消费品零售总额", "亿元", 1, "表3-33，按产业在地口径核算"),
    ("income", "居民人均可支配收入", "元", 0, "表3-40"),
    ("income_urban", "城镇居民人均可支配收入", "元", 0, "表3-41"),
    ("income_rural", "农村居民人均可支配收入", "元", 0, "表3-42"),
]
BJ_ECON_NOTES = [
    "表3-10 附注：地区生产总值各区合计数不等于全市是由于各区的数据中扣除了划归市一级核算部分。",
    "表3-11 附注：各区一般公共预算收入为区级口径，故分区数据之和不等于全市。",
    "表3-33 附注：社会消费品零售总额按产业在地口径核算。",
    "第三章简要说明：2023年地区生产总值数据为初步核算数据。",
    SHIFT_NOTE[:-1] + "（地区生产总值、三次产业和一般公共预算收入）。社会消费品零售总额原表单位就是亿元，居民人均可支配收入单位是元，都没有换算。",
    "第一产业：东城区、西城区、石景山区在表3-10 中该格为空白，显示为无数据，不当作 0。",
    "农村居民人均可支配收入：表3-42 没有列出东城区、西城区、朝阳区、丰台区、石景山区、海淀区，显示为无数据。",
    "这六个区的城镇居民人均可支配收入，在表3-41 中印的数与表3-40 的居民人均可支配收入相同（原表如此，未调整）。",
    "本页没有计算占全市的比重、人均值或合计：分区数据之和不等于全市，原表也没有这些数。",
]


def bj_economy(extra: dict, districts: list[dict]) -> dict:
    """The 北京 economy block from the regional yearbook payload; `districts` (the district file's rows) must agree on codes
    and names, in the same order. Each 万元 figure moves its decimal point four places (Decimal text, so every digit stays)."""
    from decimal import Decimal

    ds = extra["districts"]
    if [(d["code"], d["name"]) for d in ds] != [(d["code"], d["name"]) for d in districts]:
        raise ValueError("北京 yearbook districts differ from the district file's codes or names")
    unit_in_book = {k: v[4] for k, v in bje.COLUMNS.items()}

    def value(key: str, cell):
        if cell is None:
            return None
        d = Decimal(cell)
        return float(d.scaleb(-4)) if unit_in_book[key] == "万元" else float(d)

    for d in ds:  # the note about table 3-41 must stay true
        if (d["name"] in BJ_CENTRAL) != (d["income_rural"] is None) or (d["name"] in BJ_CENTRAL and d["income"] != d["income_urban"]):
            raise ValueError(f"北京 {d['name']}: the income tables no longer fit the note on tables 3-40, 3-41 and 3-42")
    rows = [{"code": d["code"], "name": d["name"], "values": {k: {"value": value(k, d[k])} for k, *_ in BJ_ECON_METRICS}} for d in ds]
    metrics = [{"key": k, "label": label, "unit": unit, "decimals": dec, "tip": tip,
                **({"source_unit": "万元"} if unit_in_book[k] == "万元" else {}), "table": bje.COLUMNS[k][3]}
               for k, label, unit, dec, tip in BJ_ECON_METRICS]
    nos = list(extra["tables"])
    return {
        "title": f"2023 年经济 · {len(rows)} 个区",
        "metrics": metrics, "rows": rows,
        "source": f"北京市统计局、国家统计局北京调查总队《{BJ_BOOK}》表{'、'.join(n[1:] for n in nos)}（2023 年；原表为图片，"
                  "由本项目逐格转录并复核）。",
        "source_url": bje.INDEX_URL,
        "links": [{"label": n, "url": extra["tables"][n][1]} for n in nos],
        "notes": BJ_ECON_NOTES,
    }


def bj_doc(payload: dict, extra: dict | None = None) -> dict:
    ds = payload["districts"]
    rows = [{k: d[k] for k in ("code", "name", *(c["key"] for c in BJ_COLUMNS))} for d in ds]
    columns = _shown(BJ_COLUMNS, rows)
    hist = payload["history"]
    census = [h for h in hist if h["census"]]
    skipped = payload["indicators_skipped"]
    return {
        "districts": {
            "columns": columns, "rows": rows, "total_pop_2020": sum(d["pop2020"] for d in ds),
            "census_source": "北京市第七次全国人口普查公报（第二号）。",
            "source": "常住人口（七普，2020 年）：北京市第七次全国人口普查公报（第二号）；2023 年末常住人口、外来常住人口、城镇与乡村人口、"
                      f"人口密度：{BJ_YEARBOOK} 表3-4；出生与死亡人数：表3-5；街道、镇、乡数：表1-1。年鉴表为图片，由研究员转录。",
            "notes": ["16 个区的七普常住人口相加等于全市 21,893,095 人，差 0。",
                      "2023 年末常住人口、出生人数、死亡人数、街道、镇、乡的 16 个区相加，各等于年鉴全市行"
                      f"（{bj.TOTALS['pop2023_wan']} 万人、{bj.TOTALS['births']:,} 人、{bj.TOTALS['deaths']:,} 人、"
                      f"{bj.TOTALS['subdistricts']} 个、{bj.TOTALS['towns']} 个、{bj.TOTALS['townships']} 个）。",
                      "七普常住人口（2020 年 11 月 1 日零时）与 2023 年末常住人口口径不同，不能相减当作增长。",
                      "乡村人口列中的 0.0 是年鉴原表所印；原表为空的镇数、乡数显示为无数据，不当作 0。",
                      f"{BJ_YEARBOOK} 没有分区的地区生产总值、财政收入、社会消费品零售总额、居民收入和面积表，这些列没有数据，页面不显示；"
                      f"分区的经济数字见下面的“2023 年经济”，取自另一本书《{BJ_BOOK}》。"],
        },
        **({"economy": bj_economy(extra, ds)} if extra else {}),
        "indicators": {
            "groups": list(BJ_INDICATOR_GROUPS), "rows": _grouped(payload["indicators"], BJ_INDICATOR_GROUPS),
            "source": f"{BJ_YEARBOOK}（北京市统计局）表1-3「主要年份国民经济和社会发展总量指标」2023 年列。",
            "notes": ([f"{'、'.join(skipped)}：原表没有数值，不显示。"] if skipped else []) +
                     ["各项都是 2023 年数字，单位照原表，没有换算；价格指数是上年=100。"],
        },
        "history": {
            "split": True,
            "rows": [{k: h[k] for k in ("year", "value", "text", "unit", "basis", "census", "status")} for h in hist],
            "source": f"人口普查数（1953、1964、1982、1990、2000、2010、2020 年）：{BJ_YEARBOOK} 表3-1「历次全国人口普查人口」；"
                      f"年末常住人口（2000 至 2023 年）：{BJ_YEARBOOK} 表3-2。数字单位均为万人，照原表。",
            "notes": ["上面是普查时点的人口，下面是年末常住人口，两种口径分开列出，不连成一条线。",
                      "2000、2010、2020 年两种口径各有一个数（普查 1356.9、1961.2、2189.3 万人；年末 1363.6、1961.9、2189.0 万人），"
                      "两者不同是口径不同，不是错误。",
                      "每个数字保留原表的小数位（如 1538.0 保留 .0）；条形长度只用于画图，不改数字。"],
        },
        "caveats": [
            "年鉴表为图片，数字由研究员转录；各列合计与原表全市行相等。",
            f"2020 年七普 16 区合计 {sum(d['pop2020'] for d in ds):,} 人，与全市数一致。",
        ],
    }

# ---------------------------------------------------------------- Guangdong (21 prefecture-level cities)

# the delivery's loose labels, made exact from the printed headers (VERIFY.md, task 2)
GD_LABELS = {
    ("5-7", "全部投资"): "固定资产投资增速：全部投资", ("5-7", "项目"): "固定资产投资增速：项目", ("5-7", "房地产开发"): "固定资产投资增速：房地产开发",
    ("19-8", "高中"): "高中在校学生数", ("19-8", "初中"): "初中在校学生数",
    ("16-3", "城镇"): "按城乡分：城镇", ("16-3", "乡村"): "按城乡分：乡村",
    ("3-9", "男"): "按性别分：男", ("3-9", "女"): "按性别分：女", ("3-9", "男比例"): "按性别分：男比例", ("3-9", "女比例"): "按性别分：女比例",
}
# table 8-5 prints the same 2024 revenue and expenditure as 8-3 (checked per city at build time): shown once, as 8-3
# table 16-4 prints the same 2024 社会消费品零售总额 as 16-3 (same check): shown once, as 16-3
GD_SAME_AS = {("8-5", "地方一般公共预算收入"): ("8-3", "地方一般公共预算收入"), ("8-5", "地方一般公共预算支出"): ("8-3", "地方一般公共预算支出"),
              ("16-4", "社会消费品零售总额"): ("16-3", "社会消费品零售总额")}


def _gd_label(table_no: str, name: str) -> str:
    """The delivery's label, exact; a printed `#` means 其中 (of which)."""
    if (table_no, name) in GD_LABELS:
        return GD_LABELS[(table_no, name)]
    if name.startswith("#"):
        return "其中：" + name[1:]
    if "#" in name:
        a, b = name.split("#", 1)
        return f"{a}：其中{b}"
    return name


def _gd_number(text: str):
    return float(text) if "." in text else int(text)


def _gd_decimals(texts: list[str]) -> int:
    ds = {len(t.split(".")[1]) if "." in t else 0 for t in texts}
    if len(ds) > 1:
        raise ValueError(f"a column prints its figures with different decimals: {sorted(ds)}")
    return ds.pop() if ds else 0


def _gd_note(table_no: str, note: str) -> str:
    return f"表{table_no} {note}"


def gd_districts(counties: dict) -> dict:
    """The county block of one city: one column per (table, indicator) that holds a figure for at least one county."""
    cols, n = [], {}
    for meta in counties["columns"]:
        no = meta["table_no"]
        k = n[no] = n.get(no, -1) + 1
        cols.append((f"t{no.replace('-', '_')}_{k}", meta))
    rows, texts_of = [], {key: [] for key, _ in cols}
    for c in counties["rows"]:
        row = {"code": c["code"], "name": c["name"]}
        have = {(t, i): text for t, i, text, _ in c["cells"]}
        for key, m in cols:
            text = have[(m["table_no"], m["indicator"])]
            row[key] = None if text is None else _gd_number(text)
            if text is not None:
                texts_of[key].append(text)
        rows.append(row)
    columns, dropped, notes_for = [], [], {}
    for key, m in cols:
        if not texts_of[key]:
            dropped.append(m["indicator"])
            continue
        columns.append({"key": key, "label": m["indicator"], "unit": m["unit"], "year": m["year"],
                        "decimals": _gd_decimals(texts_of[key]),
                        "tip": f"{m['year']} 年，{gd.BOOK}表{m['table_no']} {m['title']}"})
        if m["note"]:
            notes_for[m["table_no"]] = m["note"]
    notes = [_gd_note(no, note) for no, note in sorted(notes_for.items(), key=lambda kv: [int(x) for x in kv[0].split("-")])]
    notes.append("原表为空白、写作“原表无”或印成“…”的格子显示为无数据，不当作 0。")
    if dropped:
        notes.append(f"{'、'.join(dropped)}：本市各县（市、区）原表均无数据，不显示。")
    notes.append("县级表没有印各市小计行；本页没有计算合计、占全市比重或人均值。")
    return {
        "title": f"各县（市、区）一览 · {len(rows)} 个县（市、区）", "row_label": "县（市、区）",
        "columns": columns, "rows": rows,
        "source": f"{gd.BOOK}（广东省统计局）分县（市、区）表 23-1 至 23-14，{gd.YEAR} 年；表号与表题见列名的提示。",
        "notes": notes,
    }


def gd_doc(code: str, payload: dict) -> dict:
    """The file of one Guangdong city from `gd_city_detail_2024` (see the module docstring)."""
    city = payload["cities"][code]
    if city["name"] != GD_CITIES[code] + "市":
        raise ValueError(f"{code}: the source calls it {city['name']}, the builder {GD_CITIES[code]}市")
    rows = city["rows"]
    by_cell = {(r["table_no"], r["indicator"]): r for r in rows}
    shown, skipped, same = [], [], []
    for r in rows:
        key = (r["table_no"], r["indicator"])
        if key in GD_SAME_AS:
            twin = by_cell[GD_SAME_AS[key]]
            if twin["text"] != r["text"]:
                raise ValueError(f"{code} {key}: table {key[0]} no longer prints the same figure as {GD_SAME_AS[key][0]}")
            same.append(key)
            continue
        if r["text"] is None:
            skipped.append(_gd_label(*key))
            continue
        shown.append(r)
    groups = list(dict.fromkeys(f"表{r['table_no']} {r['title']}" for r in shown))
    ind_rows = [{"group": f"表{r['table_no']} {r['title']}", "label": _gd_label(r["table_no"], r["indicator"]),
                 "text": r["text"], "value": _gd_number(r["text"]), "unit": r["unit"], "year": r["year"],
                 "table_no": f"表{r['table_no']}", "table": f"{gd.BOOK}表{r['table_no']} {r['title']}"} for r in shown]
    table_notes = {}
    for r in shown:
        if r["note"]:
            table_notes[r["table_no"]] = r["note"]
    ind_notes = [_gd_note(no, note) for no, note in table_notes.items()]
    if same:
        ind_notes.append("表8-5 另印有与表8-3 相同的 2024 年地方一般公共预算收入和支出，不重复显示；两张表的数不能相加。")
        ind_notes.append("表16-4 另印有与表16-3 相同的 2024 年社会消费品零售总额，不重复显示；两张表的数不能相加。")
    if skipped:
        ind_notes.append(f"{'、'.join(skipped)}：原表该格空白，不显示，不当作 0。")
    if not any(r["table_no"] == "1-18" for r in rows):
        remark = next(x["remark"] for c in payload["cities"].values() for x in c["rows"] if x["table_no"] == "1-18")
        ind_notes.append(f"进出口总额（表1-18）：{remark}。")
    ind_notes.append(f"各项都是 {gd.YEAR} 年数字，单位照原表，没有换算；带“其中”的项是上一项的组成部分。")
    doc = {}
    counties = city.get("counties")
    if counties:
        doc["districts"] = gd_districts(counties)
    doc["indicators"] = {
        "title": f"全市主要指标（{gd.YEAR} 年）", "groups": groups, "rows": ind_rows,
        "source": f"{gd.BOOK}（广东省统计局），表号见各项。", "notes": ind_notes,
    }
    doc["caveats"] = [
        "数字为年鉴光盘 html 表的逐格转录；数值已与《广东统计年鉴2025》光盘原表逐格核对。",
        "县级表没有印各市小计行，各县（市、区）数之和没有与全市数比较。" if counties else
        f"{GD_CITIES[code]}没有县（市、区）级表，本页没有分县（市、区）的数字。",
    ]
    return doc


BUILDERS = {"310000": sh_doc, "110000": bj_doc, **{code: partial(gd_doc, code) for code in GD_CITIES}}


def build() -> None:
    ids = []
    for code, (sid, name) in CITIES.items():
        payload = load_interim(sid)
        extra_sid = EXTRA_SOURCES.get(code)
        built = BUILDERS[code](payload, load_interim(extra_sid)) if extra_sid else BUILDERS[code](payload)
        doc = {"version": 1, "code": code, "name": name, "vintage": payload.get("vintage"),
               "sources": [sid, *([extra_sid] if extra_sid else [])], **built}
        write_web(f"city_detail_{code}.json", doc)
        ids.append(code)
    write_web("city_detail.json", {"version": 1, "ids": ids})


# ------------------------------------------------------------------ check

def _gd_served_vs_csv(code: str, doc: dict) -> list[str]:
    """Every figure a Guangdong file serves, compared with the CSV copy it came from (value and the printed decimals)."""
    cities = gd.read_cities()
    problems = []
    src = {(r["table_no"], r["indicator"]): r for r in cities[code]["rows"]}
    served = 0
    for r in doc["indicators"]["rows"]:
        table_no = r["table_no"].removeprefix("表")
        hit = [x for x in cities[code]["rows"] if x["table_no"] == table_no and _gd_label(table_no, x["indicator"]) == r["label"]]
        if len(hit) != 1 or hit[0]["text"] != r["text"] or hit[0]["value"] != r["value"] or hit[0]["unit"] != r["unit"]:
            problems.append(f"indicator {r['label']} does not match its CSV row")
        served += 1
    if served + len([k for k in src if k in GD_SAME_AS]) + len([x for x in src.values() if x["text"] is None]) != len(src):
        problems.append("indicator rows, same-as rows and blanks do not add up to the CSV rows")
    if "districts" in doc:
        counties = gd.read_counties(cities)[code]
        by_code = {k["code"]: k for k in counties["counties"]}
        keys = {}
        n = {}
        for m in counties["columns"]:
            n[m["table_no"]] = n.get(m["table_no"], -1) + 1
            keys[f"t{m['table_no'].replace('-', '_')}_{n[m['table_no']]}"] = (m["table_no"], m["indicator"])
        if [r["code"] for r in doc["districts"]["rows"]] != [k["code"] for k in counties["counties"]]:
            problems.append("the served counties differ from the CSV counties")
        for col in doc["districts"]["columns"]:
            for r in doc["districts"]["rows"]:
                text, value = by_code[r["code"]]["cells"][keys[col["key"]]]
                if r[col["key"]] != value:
                    problems.append(f"{r['name']} {col['label']}: {r[col['key']]} is not the CSV's {value}")
                if text is not None and col["decimals"] != (len(text.split(".")[1]) if "." in text else 0):
                    problems.append(f"{col['label']}: decimals {col['decimals']} differ from the printed {text}")
    return problems



def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    index = web_dir / "city_detail.json"
    if not index.exists():
        return [("NOTE", "city_detail.json not built (optional)")]
    out = []
    ids = json.loads(index.read_text()).get("ids", [])
    for code in ids:
        path = web_dir / f"city_detail_{code}.json"
        if not path.exists():
            out.append(("FAIL", f"city_detail.json lists {code} but {path.name} is missing"))
            continue
        doc = json.loads(path.read_text())
        problems = []
        # SH and BJ carry all four blocks and a census column; a Guangdong city has indicators, and districts when it has counties
        gd_city = doc["sources"] == [GD_SOURCE]
        need = ("indicators", "caveats", "sources") if gd_city else ("districts", "indicators", "history", "caveats", "sources")
        missing = [k for k in need if k not in doc]
        if missing:
            out.append(("FAIL", f"{path.name} lacks {missing}"))
            continue
        # the economy block is optional; when present it is checked
        for k in ("districts", "economy", "indicators", "history"):
            if k in doc and not doc[k].get("source"):
                problems.append(f"block {k} has no source line")
        dist = doc.get("districts")
        rows = dist["rows"] if dist else []
        total = None
        if dist and "total_pop_2020" in dist:
            total = sum(r["pop2020"] for r in rows)
            if total != dist["total_pop_2020"]:
                problems.append(f"district populations add to {total}, not the stored total")
        if dist:
            zeros = [f"{r['name']}.{c['key']}" for r in rows for c in dist["columns"]
                     if r.get(c["key"]) == 0 and c["key"] in ("pop2020", "area_km2", "pop2023_wan")]
            if zeros:
                problems.append(f"zero where a district cannot be zero: {zeros}")
            shown_empty = [c["key"] for c in dist["columns"] if all(r.get(c["key"]) is None for r in rows)]
            if shown_empty:
                problems.append(f"columns shown with no figure in any district: {shown_empty}")
        econ = doc.get("economy")
        if econ:
            if any(v.get("held_back") and v["value"] is not None for r in econ["rows"] for v in r["values"].values()):
                problems.append("a held-back economy figure was served")
            if not any(v.get("value") is None for r in econ["rows"] for v in r["values"].values()):
                out.append(("WARN", f"{path.name}: no economy figure is null; expected the unreported ones to be"))
        text = path.read_text()
        leaks = [m for m in ("refs/", "/Users/", "incoming/", "qwen-agent") if m in text]
        if leaks:
            problems.append(f"local paths leaked into the served file: {leaks}")
        if dist and "revenue" in {c["key"] for c in dist["columns"]} and any(r.get("revenue") is None for r in rows):
            problems.append("a district has no budget revenue (V10 has all 16)")
        if gd_city:
            problems += _gd_served_vs_csv(code, doc)
        hist = doc["history"]["rows"] if "history" in doc else []
        # a split history is two runs (census moments, year ends), each ascending; a plain one is a single run
        runs = ([[h for h in hist if h["census"]], [h for h in hist if not h["census"]]] if doc.get("history", {}).get("split")
                else ([hist] if hist else []))
        for run in runs:
            years = [h["year"] for h in run]
            if not run or years != sorted(set(years)) or any(h["unit"] not in ("人", "万人") or h["value"] is None for h in run):
                problems.append("history is not ascending runs of valued points with a unit")
        out += [("FAIL", f"{path.name}: {p}") for p in problems]
        if not problems:
            out.append(("PASS", f"{path.name}: {len(rows)} districts"
                                f"{f' (sum {total:,})' if total is not None else ''}, "
                                f"{len(doc['indicators']['rows'])} indicators, {len(hist)} population points"))
    if not ids:
        out.append(("NOTE", "city_detail.json lists no city"))
    return out
