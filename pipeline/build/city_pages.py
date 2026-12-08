"""One shareable address and one preview card per city: web/c/<6-digit code>/index.html and web/img/c/<code>.jpg.

Link previews (WeChat, iMessage, X) never see the `#` part of an address, so `/#city=cn370800&view=city` always shows the
site's one generic card. A page at `/c/370800/` carries its own title, description and picture in its head and is a
standalone page about the city: no map of China (no canvas, no world.json, no main.js). Its name, province, description,
card and its links (to the city on the map, to the map, to the index) are written into the HTML; js/cityPage.js fills the figures from web/data/c/<code>.json (written here
too: the city's own record, restricted to what the page shows, plus the names of its province's other cities). web/c/index.html
lists every city that has a page, by province (server-written, no script but the visit counter). The pages are noindex.

Figures on a card and in a description are real ones only, in this order, the first three that exist:
  1. 常住人口: the 2020 census count only (`population_source == "census2020"`); an estimate (Natural Earth) is never used
  2. 地区生产总值 (its year printed beside it: the city's newest year for `city_economy.gdp_yi`, "，初步核算数" after it when the source calls it so; the four 直辖市, which take their province's
     record, use `gdp` and its `gdp_year`, now 2024, in yuan written in 亿元 (a change of unit, not a computation); never when `gdp_estimated` is set
  3. 人均地区生产总值: `city_economy.gdp_per_capita_yuan`
  4. 文化名录: 国家历史文化名城, else 世界遗产 N 项, else 国家 5A 级旅游景区 N 处 (the count of the listed items)
A figure that is null is skipped, never printed as 0 or 无数据. Nothing is computed from other figures. A city with no
figure gets a card with its name and province only.

Only cities with a 6-digit 国家统计局 code get a page (339 of 364: the 25 Taiwan cities have none).

Digits are written as the site writes them (web/js/format.js: persons(), exact(); a head count here is split into number and unit).
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from urllib.parse import quote

from ..core.paths import DATA, WEB, WEB_DATA
from . import city_checked

REQUIRES = ["cities.json", "states.json", "province_history.json"]
PRODUCES: list[str] = []  # writes web/c/, web/img/c/ and web/data/c/, not a named file: it is always rebuilt

CODE = re.compile(r"^\d{6}$")
# 历年数据 files: the 21 Guangdong cities (2014–2024: 《广东统计年鉴2025》, and 《广东统计年鉴2019》 for 2014–2018 incomes;
# population 2019–2024 from 2025, 2018 from 《广东统计年鉴2024》 and 2014–2017 from the 2021, 2022 and 2023 volumes (the newest volume printing each year), data/manual/city_history_gd_v22.csv, city_history_gd_v19.csv, web_city_pop_gd_adjusted_v24b.csv) and the 13 Hubei units on the map (《湖北统计年鉴》2019–2025,
# data/manual/city_history_hb_v24.csv: incomes 2014–2024 from the 2025 volume; GDP 2018–2024 and population 2020–2024, one volume a year); each cell verified against the printed table
CITY_HISTORY_GD_CSV = DATA / "manual" / "city_history_gd_v22.csv"
CITY_HISTORY_HB_CSV = DATA / "manual" / "city_history_hb_v24.csv"
# Liaoning (14 cities, 《辽宁统计年鉴》2016–2025) and Heilongjiang (13 units, 2020 and 2022–2025 volumes),
# data/manual/city_history_ln_v24.csv and city_history_hlj_v24.csv: each (city, indicator, year) from the newest volume printing it,
# each cell verified against the printed table
CITY_HISTORY_LN_CSV = DATA / "manual" / "city_history_ln_v26.csv"  # v24 plus 2019 from 《辽宁统计年鉴2020》 (V26D)
# Jilin (9 市州, 《吉林统计年鉴2025》 tables 20-2, 10-9, 10-10; 2024 population in the headline file from table 20-4)
CITY_HISTORY_JL_CSV = DATA / "manual" / "city_history_jl_v26.csv"
CITY_HISTORY_HLJ_CSV = DATA / "manual" / "city_history_hlj_v24.csv"
CITY_HISTORY_ORDER = ["地区生产总值", "年末常住人口", "城镇居民人均可支配收入", "农村居民人均可支配收入"]
# the city-economy figure (city_economy.NUMERIC key) that continues each indicator in a year the history CSV does not print
CITY_HISTORY_ECON_KEY = {"地区生产总值": "gdp_yi", "年末常住人口": "population_wan",
                         "城镇居民人均可支配收入": "income_urban_yuan", "农村居民人均可支配收入": "income_rural_yuan"}
CITY_HISTORY_UNITS = {"地区生产总值": "亿元", "年末常住人口": "万人", "城镇居民人均可支配收入": "元", "农村居民人均可支配收入": "元"}
# the yearbook's own table notes, verbatim, shown under the table: per file, {None: every city of the file, code: that city}; a
# file with a 表注原文 column (Guangdong) brings its own, so it needs none here
GD_PROVINCE_GDP_CSV = DATA / "manual" / "city_history_gd_province_gdp.csv"  # 《广东统计年鉴2025》表 2-2, the province totals
GD_NOTES_CSV = DATA / "manual" / "city_history_gd_notes.csv"  # 年鉴卷, 表号, 表题, 表注原文: the yearbook tables' own notes
GD_V19_CSV = DATA / "manual" / "city_history_gd_v19.csv"  # 《广东统计年鉴2024》: the 2018 population row
GD_V24B_CSV = DATA / "manual" / "web_city_pop_gd_adjusted_v24b.csv"  # 2014–2017 population, 七普调整后: the 2021 (2014), 2022 (2015) and 2023 (2016–2017) volumes
# Population before the 2020 census adjustment is not comparable with the years after it: v22's 2014–2018 population rows (the
# 2019 volume) are never shown; 2018 comes from the 2024 volume (v19) and 2014–2017 from the 2021–2023 volumes (v24b: each prints its
# years on the adjusted basis, and the volumes agree where they overlap).
GD_DROP = {("年末常住人口", "《广东统计年鉴2019》")}
GD_ADD = [(GD_V19_CSV, "年末常住人口", {2018}), (GD_V24B_CSV, "年末常住人口", {2014, 2015, 2016, 2017})]
GD_GAP_YEARS = (2014, 2015, 2016, 2017)
# 《广东统计年鉴2025》第 2 篇 国民经济核算 简要说明 五, copied from the disc's directory/02/brief-description.html (the page does not say it explains the gap)
GD_BRIEF_QUOTE = "分市的国民经济核算历史数据在2018年以前采取分级核算方式，2018年及以后采取统一核算方式核算。"
GAP_NOTE_GD = ("2014–2017 年 21 市地区生产总值相加，比同卷表 2-2 的全省数多 1635.09 至 4491.20 亿元（原表如此）；2018 年以后相差不超过 0.02 亿元。"
               f"《广东统计年鉴2025》第 2 篇 国民经济核算 简要说明 五 原文：“{GD_BRIEF_QUOTE}”该说明没有就这一差额作出解释。")
CITY_HISTORY_NOTES_GD: dict = {None: [GAP_NOTE_GD]}
# under a Guangdong table whose 2023 figure differs from the 2023 record published before it (the base file's), when it does
REVISION_NOTE_GD = "本表为《广东统计年鉴2025》的数字，其中往年数经过修订：2023 年的数与此前发布的 2023 年数（《广东统计年鉴2024》，广州为 2023 年统计公报）不同。"
# 2018 and 2019 population (the 2019 and 2020 volumes) were printed before the 2020 census revision, so they are not shown
HB_POP_NOTE = ("年末常住人口从 2020 年起列出：《湖北统计年鉴2021》表 2-1 注：“因2020年开展第七次全国人口普查，根据普查结果对2010-2019年数据进行修正。”"
               "修正后的 2018、2019 年分市州数未在已核对的各卷中印出，修正前的数与其后各年不可比，故不列。")
CITY_HISTORY_NOTES_HB = {
    None: ["表 9-6 注：2013年前分城镇和农村开展住户调查，指标为城镇居民人均可支配收入。2014年起使用城乡一体化住户收支与生活状况调查数据，指标改为城镇常住居民人均可支配收入。",
           "表 9-18 注：2013年前分城镇和农村开展住户调查，指标为农民人均纯收入。2014年起使用城乡一体化住户收支与生活状况调查数据，指标改为农村常住居民人均可支配收入。",
           HB_POP_NOTE,
           "地区生产总值每卷一年：2018—2023 年是各卷当年的印数，2018、2019 年印在第四次全国经济普查修订之前，各年都没有按第五次全国经济普查修订，与 2024 年不可直接比较。"],
}
# Hubei's GDP and population come one year per yearbook volume, so the table title differs per row: one source line each
CITY_HISTORY_SOURCES_HB = {
    "地区生产总值": "《湖北统计年鉴2019》至《湖北统计年鉴2025》表 1-15 市、州生产总值（每卷一年）",
    "年末常住人口": "《湖北统计年鉴2021》至《湖北统计年鉴2025》表 2-4 全省市、州、县年底人口数（常住人口列，每卷一年）",
}
# Liaoning: population before 2020 (2016–2019 volumes, 附录2) was printed before the 2020 census revision, and 2015 GDP (2016
# volume) sits on the other side of a step that table 3-8 does not explain: neither is shown
LN_DROP = {("年末常住人口", f"《辽宁统计年鉴{v}》") for v in (2016, 2017, 2018, 2019)} | {("地区生产总值", "《辽宁统计年鉴2016》")}
CITY_HISTORY_NOTES_LN = {
    None: ["《辽宁统计年鉴2025》表 3-1 注 2：“按照我国国民经济核算数据修订制度和国际通行做法，在第五次全国经济普查后，对1992年-2023年地区生产总值历史数据进行了系统修订。2024年相关数据为快报数据。”（全省表的注；分市表 3-8 没有表注）",
           "地区生产总值从 2016 年起列出：表 3-8 的 2015 年数（《辽宁统计年鉴2016》）与 2016 年数之间落差很大，原表没有说明，故不列。2019 年的地区生产总值取自《辽宁统计年鉴2020》，与 2018 年数（《辽宁统计年鉴2019》）之间落差较大，原表没有说明，两年不可直接比较。",
           "年末常住人口从 2020 年起列出：2015—2018 年的数印在第七次全国人口普查之前的各卷，与其后各年不可比，故不列。",
           "地区生产总值每年取印出该年的那一卷：2016—2023 年是各卷当年的印数，没有按第五次全国经济普查修订；2024 年取自《辽宁统计年鉴2025》。2023 年与 2024 年之间口径不同，不可直接比较。"],
}
CITY_HISTORY_SOURCES_LN = {
    "地区生产总值": "《辽宁统计年鉴2017》至《辽宁统计年鉴2025》表 3-8 各地区生产总值（每年取印出该年的最新一卷）",
    "年末常住人口": "《辽宁统计年鉴2021》至《辽宁统计年鉴2025》附录2 省辖市基本情况（常住人口，每卷一年；缺 2019 年）",
}
CITY_HISTORY_NOTES_HLJ = {
    None: ["《黑龙江统计年鉴2025》表 3-7 注：“1.本表绝对数按当年价格计算，指数按不变价格计算。2.各地地区生产总值绝对数、指数为第五次全国经济普查衔接修订后的数据。”2015—2018 年取自较早各卷，为第四次全国经济普查衔接修订后的数据，与 2019 年以后不可直接比较。",
           "《黑龙江统计年鉴2025》表 5-8 注：“注：为使数据更具代表性，自2020年起数据替换为全口径数据。”所以 2019 年与 2020 年的收入之间口径不同。",
           "表 2-6 注：“注：本表为全省年度人口抽样调查推算数据。”年末常住人口只列 2022—2024 年：更早各卷同一表印的不是常住人口。"],
}
CITY_HISTORY_SOURCES_HLJ = {
    "地区生产总值": "《黑龙江统计年鉴2020》《黑龙江统计年鉴2022》至《黑龙江统计年鉴2025》表 3-7 分地区生产总值和指数（2019—2024 年取 2025 卷）",
    "年末常住人口": "《黑龙江统计年鉴2023》至《黑龙江统计年鉴2025》表 2-6 分地区年末人口数（每卷一年）",
    "城镇居民人均可支配收入": "《黑龙江统计年鉴2020》《黑龙江统计年鉴2022》至《黑龙江统计年鉴2025》表 5-8 分地区城乡常住居民人均可支配收入（每年取已读各卷中印出该年的最新一卷；2021 卷未读到）",
    "农村居民人均可支配收入": "《黑龙江统计年鉴2020》《黑龙江统计年鉴2022》至《黑龙江统计年鉴2025》表 5-8 分地区城乡常住居民人均可支配收入（每年取已读各卷中印出该年的最新一卷；2021 卷未读到）",
}
CITY_HISTORY_NOTES_JL = {
    None: ["《吉林统计年鉴2025》表 20-2 注：“注：各市县相加不等于地区数。”原表单位为万元，这里移动小数点换算为亿元，不另行四舍五入。",
           "地区生产总值：2023 年取自《吉林统计年鉴2024》，2024 年取自《吉林统计年鉴2025》表 20-2；两卷之间原表没有说明是否按第五次全国经济普查修订，两年不可直接比较。"],
}
CITY_HISTORY_SOURCES_JL = {
    "地区生产总值": "《吉林统计年鉴2025》表 20-2 各市县地区生产总值（2024年）",
}
# K9/K10 provinces (docs/spec/HISTORY-K9K10.md): data/manual/city_history_<abbr>_<k9|k10>.csv, written by tools/build_history_k9k10.py
# from the blind-verified K9/K10 rows (audit/2026-12-07/history_k9k10_wiring.md); each (city, indicator, year) from the newest
# volume that prints it, population from 2020 and from the 2021 or later volumes only. Notes the tables print themselves come
# in through the files' 表注原文 column (only those read in the saved originals).
K9K10_NEWEST = "每年的数取自印出该年的最新一卷；后出的卷会修订往年的数，取自不同卷的年份之间不一定可直接比较。"


def k9k10_gdp(first, vols):
    return f"地区生产总值从 {first} 年起列出，取自{vols}。"


def k9k10_vols(prov, first=2020):
    return f"《{prov}统计年鉴{first}》至《{prov}统计年鉴2025》"


# GDP strung from one volume per year (each volume prints only its own year)
K9K10_GDP_CHAIN = "地区生产总值每年的数取自次年出版的一卷，没有按后出各卷的修订（包括经济普查修订）调整，相邻年份之间不一定可直接比较。"
K9K10_REST = f"其余各项：{K9K10_NEWEST}"
K9K10_POP = "年末常住人口从 2020 年起列出：2020 年以前的数，各卷在第七次全国人口普查前后口径不同，故不列。"
SC_INCOME_QUOTE = ("由于全省乡镇行政区划和村级建制调整后，各地城乡属性和统计口径发生了较大变化，因此，2022年开展住户调查样本轮换后，"
                   "2023年全省各市（州）居民收支数据按城乡属性变化后的新口径进行核算，与2022年同期数不可比。")
HE_GDP_SCOPE = ("地区生产总值：石家庄市的数含辛集市，保定市的数含定州市和雄安新区（2020—2024 年，据《河北统计年鉴2021》至"
                "《河北统计年鉴2025》表 3-8 表注）。")
# (abbr, lane, notes): a list for every city of the file, or {None: [...], code: [...]} for one city as well
CITY_HISTORY_K9K10 = [
    ("js", "k9", [K9K10_NEWEST, k9k10_gdp(2018, "《江苏统计年鉴2025》"),
                  "缺《江苏统计年鉴2015》《江苏统计年鉴2018》《江苏统计年鉴2020》所印的年份：这三卷的原表未能核对，故不列。"]),
    ("zj", "k9", [k9k10_gdp(2019, k9k10_vols("浙江")), K9K10_GDP_CHAIN, K9K10_REST, K9K10_POP]),
    ("sd", "k9", {None: [K9K10_NEWEST, k9k10_gdp(2019, "《山东统计年鉴2020》《山东统计年鉴2021》和《山东统计年鉴2023》至《山东统计年鉴2025》")],
                  "370100": ["居民人均可支配收入：2018 年及以前各卷另列莱芜市，2018 年及以前的数不含莱芜。"]}),
    ("sc", "k9", [f"城镇和农村居民人均可支配收入：{K9K10_NEWEST}", K9K10_POP,
                  f"《四川统计年鉴2024》表 9-7、9-11 注：“{SC_INCOME_QUOTE}”"]),
    ("fj", "k9", [k9k10_gdp(2019, k9k10_vols("福建")), K9K10_GDP_CHAIN, K9K10_REST, K9K10_POP]),
    ("hn", "k9", [k9k10_gdp(2019, k9k10_vols("湖南")), K9K10_GDP_CHAIN, K9K10_REST, K9K10_POP]),
    ("he", "k9", [k9k10_gdp(2019, k9k10_vols("河北")), K9K10_GDP_CHAIN, HE_GDP_SCOPE, K9K10_REST]),
    ("jx", "k10", [K9K10_GDP_CHAIN, K9K10_REST]),
    ("gx", "k10", [k9k10_gdp(2019, k9k10_vols("广西")), K9K10_GDP_CHAIN, K9K10_REST, K9K10_POP]),
    ("hi", "k10", [K9K10_NEWEST, K9K10_POP]),
    ("yn", "k10", [k9k10_gdp(2019, k9k10_vols("云南")), K9K10_GDP_CHAIN, K9K10_REST]),
    ("gs", "k10", [K9K10_NEWEST, "年末常住人口从 2021 年起列出：2020 年以前的数，各卷在第七次全国人口普查前后口径不同，故不列；"
                                 "《甘肃发展年鉴2021》的人口表不在所存原件之中，故 2020 年也不列。"]),
]
# (csv, notes, source overrides, optional note for a 2023 figure that differs from the page's headline year): a city in two files is a build error
CITY_HISTORY_GD_OPTS = {"revision_note": REVISION_NOTE_GD, "drop": GD_DROP, "add": GD_ADD, "table_notes": GD_NOTES_CSV}
CITY_HISTORY_FILES = [(CITY_HISTORY_GD_CSV, CITY_HISTORY_NOTES_GD, {}, CITY_HISTORY_GD_OPTS),
                      (CITY_HISTORY_HB_CSV, CITY_HISTORY_NOTES_HB, CITY_HISTORY_SOURCES_HB),
                      (CITY_HISTORY_LN_CSV, CITY_HISTORY_NOTES_LN, CITY_HISTORY_SOURCES_LN, {"drop": LN_DROP}),
                      (CITY_HISTORY_HLJ_CSV, CITY_HISTORY_NOTES_HLJ, CITY_HISTORY_SOURCES_HLJ),
                      (CITY_HISTORY_JL_CSV, CITY_HISTORY_NOTES_JL, CITY_HISTORY_SOURCES_JL)] + [
                      (DATA / "manual" / f"city_history_{abbr}_{lane}.csv", notes if isinstance(notes, dict) else {None: notes}, {})
                      for abbr, lane, notes in CITY_HISTORY_K9K10]
SITE_NAME = "中国策略地图"
INDEX_TITLE = "全部城市"
INDEX_INTRO = "{n} 个城市的官方统计数字，每个数字都注明出处。"
NO_FIGURES = "暂无已核实的官方数字。"
# the source line of js/cityPage.js (FOOT), written again here for the index; a test keeps the two equal
FOOT_LINE = "数据来自国家统计局、各省市统计局等公开来源，每个数字旁注明出处；没有的数字不显示；估计值都标明“估计”。"
# 如何引用 on city and ranking pages. The licence sentence is tools/open_data.py's LICENCE_ZH word for word (a test keeps them equal).
CITE_TITLE = "如何引用"
CITE_LICENCE = ("本站整理的数据表（选取与编排）采用 CC BY 4.0 许可（https://creativecommons.org/licenses/by/4.0/），转载请署名“ChinaCiv, chinaciv.ai”；"
                "表中的官方数字，著作权和使用条件仍归其发布机构。")
CITE_DEFAULT_SOURCE = "国家统计局、各省市统计局等公开来源"
COMPARE_PATH = "/compare/foshan-dongguan-2025/"  # built by tools/build_compare.py
COMPARE_LINK_TEXT = "佛山和东莞，谁更大？2025 年统计公报对比"
COMPARE_CODES = ("440600", "441900")
PRIVACY_LINE = "本站使用不带 Cookie 的访问统计，只统计页面和功能的使用次数，以及来源页面、所在国家或地区和设备类型，不记录个人信息。"
GROUP_SPECIAL = "直辖市和特别行政区"
PROV_ID = "p-"  # id of a province section on /c/: p-GD; the 直辖市 and 特别行政区 group is p-special
IMG_W, IMG_H = 1200, 630
CARD_ALT = "{name}：{site}的城市卡片"


# ---------------------------------------------------------------- number formats (web/js/format.js)


def zh_units(n: float, sig: int = 4) -> str:
    """format.js zhUnits(): 万 / 亿 / 万亿 with `sig` significant figures, trailing zeros dropped."""
    a = abs(n)
    d, unit = (1e12, " 万亿") if a >= 1e12 else (1e8, " 亿") if a >= 1e8 else (1e4, " 万") if a >= 1e4 else (1, "")
    if d == 1:
        return str(round(n))
    x = n / d
    ax = abs(x)
    dec = max(0, sig - (4 if ax >= 1000 else 3 if ax >= 100 else 2 if ax >= 10 else 1))
    t = f"{x:.{dec}f}"
    if d < 1e12 and abs(float(t)) >= 1e4:
        return zh_units(d * 1e4 if n > 0 else -d * 1e4, sig)
    if dec and "." in t:
        t = t.rstrip("0").rstrip(".")
    return t + unit


def persons_parts(n: float) -> tuple[str, str]:
    """(number, unit) of a head count as persons() writes it: ("836", "万人"), ("9430", "人")."""
    c = zh_units(n, 3)
    m = re.match(r"^(.*?)\s*([万亿]+)$", c)
    return (m.group(1), m.group(2) + "人") if m else (c, "人")


def exact(n: float, d: float = 1) -> str:
    """format.js exact(): the table's digits, grouped with commas from five integer digits, four decimals at most."""
    v = round(n / d, 4)
    if v == int(v):
        v = int(v)
    return f"{v:,}" if abs(v) >= 1e4 else str(v)


# ---------------------------------------------------------------- the figures of one city


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def figures(city: dict) -> list[dict]:
    """The (at most three) figures of a city: [{label, value, unit, note, year}], see the module docstring."""
    out: list[dict] = []
    econ = city.get("city_economy") or {}
    pop = _num(city.get("population"))
    if pop is not None and city.get("population_source") == "census2020":
        out.append({"label": "常住人口", "value": persons_parts(pop)[0], "unit": persons_parts(pop)[1], "note": "2020 年普查", "year": 2020})
    year = econ.get("year") or city.get("gdp_year")
    gdp_yi = _num(econ.get("gdp_yi"))
    if gdp_yi is None and _num(city.get("gdp")) is not None and not city.get("gdp_estimated") and not econ:
        gdp_yi = city["gdp"] / 1e8
    if gdp_yi is not None and year and not city.get("gdp_estimated"):
        pre = "，初步核算数" if ("gdp_yi" in (econ.get("preliminary") or [])
                              or (not econ and year == 2024)) else ""  # 直辖市 2024: 《中国统计年鉴2025》表 3-9 注 表中数据为初步核算数
        out.append({"label": "地区生产总值", "value": exact(gdp_yi), "unit": "亿元", "note": f"{year} 年{pre}", "year": year})
    pc = _num(econ.get("gdp_per_capita_yuan"))
    if pc is not None:
        pre = "，初步核算数" if "gdp_per_capita_yuan" in (econ.get("preliminary") or []) else ""
        out.append({"label": "人均地区生产总值", "value": exact(pc), "unit": "元", "note": f"{econ.get('year')} 年{pre}" if econ.get("year") else "",
                    "year": econ.get("year")})
    cl = city.get("culture_lists") or {}
    if cl.get("famous_city"):
        out.append({"label": "文化名录", "value": "国家历史文化名城", "unit": "", "note": "", "year": None})
    elif cl.get("world_heritage"):
        out.append({"label": "文化名录", "value": f"世界遗产 {len(cl['world_heritage'])}", "unit": "项", "note": "", "year": None})
    elif (cl.get("scenic_5a") or {}).get("count"):
        out.append({"label": "文化名录", "value": f"5A 景区 {cl['scenic_5a']['count']}", "unit": "处", "note": "", "year": None})
    return out[:3]


def province_label(city: dict, states_by_abbr: dict) -> str | None:
    """The province's full name (山东省); for a 直辖市, whose province record is the city itself, the city's type."""
    abbr = (city.get("states") or [None])[0]
    st = states_by_abbr.get(abbr)
    if not st:
        return None
    short = st.get("name")
    if short and short == city.get("name") and city.get("type") in ("直辖市", "特别行政区"):  # 吉林 the 地级市 is in 吉林省
        return city.get("type")
    return st.get("name_zh") or short


def target_hash(code: str) -> str:
    return f"/#city=cn{code}&view=city"


NO_ECONOMY = "暂无经济数据"
NO_GDP = "暂无地区生产总值"
ECONOMY_LABELS = (("population_wan", "年末常住人口"), ("budget_revenue_yi", "一般公共预算收入"), ("retail_yi", "社会消费品零售总额"),
                  (("income_all_yuan", "income_urban_yuan", "income_rural_yuan"), "居民人均可支配收入"))


def economy_items(city: dict) -> list[str]:
    """The economy figures a city without GDP does have, by name only (the page shows the numbers), led by their year."""
    econ = city.get("city_economy") or {}
    names = [label for keys, label in ECONOMY_LABELS
             if any(_num(econ.get(k)) is not None for k in ((keys,) if isinstance(keys, str) else keys))]
    if not names:
        return []
    return [f"{econ['year']} 年{names[0]}" if econ.get("year") else names[0]] + names[1:]


def _fig_text(f: dict) -> str:
    txt = f"{f['value']}{(' ' + f['unit']) if f['unit'] else ''}" if f["label"] == "文化名录" else f"{f['label']} {f['value']}{(' ' + f['unit']) if f['unit'] else ''}"
    return txt + (f"（{f['note']}）" if f["note"] else "")


def estimate_population(city: dict) -> tuple[str, str] | None:
    """(number, unit) of a population that is an estimate (not a census count), as the page's own script writes it after 约; None without one."""
    pop = _num(city.get("population"))
    if pop is None or city.get("population_source") == "census2020":
        return None
    return persons_parts(pop)


def held_items(city: dict, figs: list[dict]) -> list[str]:
    """What a city with no economy figures does have, each as the page shows it; an estimate is labelled 估计."""
    out: list[str] = []
    pop = _num(city.get("population"))
    if pop is not None:
        n, u = persons_parts(pop)
        out.append(f"常住人口 {n} {u}（2020 年普查）" if city.get("population_source") == "census2020" else f"人口（估计）约 {n} {u}")
    if city.get("census_people"):
        out.append("人口结构（2020 年普查）")
    out += [_fig_text(f) for f in figs if f["label"] == "文化名录"]
    if city.get("house_price_index"):
        out.append("房价指数")
    if city.get("air_quality_rank"):
        out.append("空气质量排名")
    if (city.get("urban") or {}).get("build") or (city.get("urban") or {}).get("metro"):
        out.append("城市建设与交通（2025 年）")
    if city.get("municipal_figures"):
        out.append("直辖市主要指标")
    return out


def is_thin(figs: list[dict]) -> bool:
    """A city with no 地区生产总值 and no 人均地区生产总值 to show."""
    return not any(f["label"] in ("地区生产总值", "人均地区生产总值") for f in figs)


def description_parts(city: dict, province: str | None, figs: list[dict]) -> tuple[str, str]:
    """(the first line, the rest) of the summary; the page writes the first line in bold, the meta description joins both."""
    where = f"{city['name']}" + (f"（{province}）" if province else "")
    if is_thin(figs):
        held = held_items(city, figs)
        if not held:
            return f"{where}：暂无已核实的官方数字。", "在中国策略地图上看这座城市。"
        econ = economy_items(city)
        if econ:
            return f"{where}：{NO_GDP}。", f"已有：{'、'.join(econ + held)}。"
        return f"{where}：{NO_ECONOMY}。", f"已有：{'、'.join(held)}。"
    parts = [_fig_text(f) for f in figs]
    return f"{where}：{parts[0]}", ("；" + "；".join(parts[1:]) if len(parts) > 1 else "") + "。数据来自公开的官方来源。"


def description(city: dict, province: str | None, figs: list[dict]) -> str:
    lead, rest = description_parts(city, province, figs)
    return lead + rest


def foot_year(figs: list[dict]) -> str | None:
    years = sorted({f["year"] for f in figs if f.get("year")})
    return ("数据年份 " + " · ".join(str(y) for y in years)) if years else None


def card_spec(city: dict, province: str | None) -> dict:
    figs = figures(city)
    pin = city.get("pinyin") if city.get("pinyin") and not city.get("pinyin_unsure") else None  # as cityPanel.js
    return {"name": city["name"], "pinyin": pin, "sub": province, "figures": figs, "foot_year": foot_year(figs)}


# ---------------------------------------------------------------- the page


# ---------------------------------------------------------------- the headline block and the sibling links, written into the HTML

SIB_TITLE = "同省城市"  # the same words as js/cityPage.js
HEAD_TITLE = "主要数字"


def _enc_url(u: str) -> str:
    """JavaScript's encodeURI(), as the script writes the links it shows."""
    return quote(u, safe="!#$&'()*+,/:;=?@[]~-._")


def _urls(econ: dict) -> list[str]:
    lst = econ.get("source_urls") if isinstance(econ.get("source_urls"), list) else [econ.get("source_url")]
    return [u for u in lst if isinstance(u, str) and re.match(r"https?://", u)]


def municipal_source(city: dict, data: dict | None) -> tuple[str, list[str]] | None:
    """(source name, links) of a 直辖市's 地区生产总值: the 《中国统计年鉴》 volume that prints `gdp_year` in the page's own 历年数据 table
    (the figure must equal the table's cell). None when the data does not show it."""
    h = (data or {}).get("history") or {}
    year = city.get("gdp_year")
    ser = (((h.get("provinces") or {}).get(city["code"]) or {}).get("series") or {}).get("gdp") or []
    cell = next((p for p in ser if p.get("year") == year and not p.get("bulletin")), None)
    vol = ((h.get("volumes") or {}).get("gdp") or {}).get(str(cell.get("volume"))) if cell else None
    if not vol:
        return None
    return (f"国家统计局《中国统计年鉴》{cell['volume']} 卷 表 {vol.get('table')} {vol.get('title')}",
            [vol["url"]] if re.match(r"https?://", vol.get("url") or "") else [])


def headline_items(city: dict, figs: list[dict], data: dict | None = None) -> list[dict]:
    """[{label, text, source, urls}]: the population (a census count, else the estimate, labelled 估计), 地区生产总值 and
    人均地区生产总值 the summary already carries, each with its source name and links as the script's own sections show them."""
    econ = city.get("city_economy") or {}
    out: list[dict] = []
    for f in figs:
        if f["label"] == "常住人口":
            out.append({"label": "常住人口", "text": f"{f['value']} {f['unit']}（{f['note']}）",
                        "source": city.get("population_note") or "第七次全国人口普查", "urls": []})
    est = estimate_population(city)
    if est:
        out.append({"label": "人口（估计）", "text": f"约 {est[0]} {est[1]}（估计，无单一年份）", "source": "Natural Earth", "urls": []})
    for f in figs:
        if f["label"] not in ("地区生产总值", "人均地区生产总值"):
            continue
        source, urls = econ.get("source_table"), _urls(econ)
        if not econ and f["label"] == "地区生产总值":
            source, urls = (municipal_source(city, data) or (None, []))
        text = f"{f['value']} {f['unit']}" + (f"（{f['note']}）" if f["note"] else "")
        out.append({"label": f["label"], "text": text, "source": source, "urls": urls})
    return out


def headline_html(items: list[dict]) -> str:
    """The headline figures with their sources, as plain HTML (no script needed): <li><b>label</b> value <span>来源：<a>name</a></span>."""
    esc = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    rows = []
    for it in items:
        if not it["source"]:
            src = ""
        elif not it["urls"]:
            src = f'来源：{esc(it["source"])}'
        else:
            multi = len(it["urls"]) > 1
            src = "来源：" + " ".join(
                f'<a href="{esc(_enc_url(u))}" target="_blank" rel="noopener noreferrer">{esc(it["source"])}{f" 原表 {i + 1}" if multi else ""}</a>'
                for i, u in enumerate(it["urls"]))
        rows.append(f'<li><b>{esc(it["label"])}</b> {esc(it["text"])}' + (f' <span class="cp-src">{src}</span>' if src else "") + "</li>")
    if not rows:
        return ""
    return f'    <section class="cp-sec cp-figs"><h2>{HEAD_TITLE}</h2><ul class="cp-figlist">{"".join(rows)}</ul></section>\n'


def history_links_html(history: dict | None) -> str:
    """The 历年数据 sources that have an address, as plain HTML: <li>2023：<a>title</a></li>, each (years, title, url) once."""
    if not history or not isinstance(history.get("indicators"), list):
        return ""
    esc = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    seen: list[tuple] = []
    for it in history["indicators"]:
        for l in it.get("source_links") or []:
            k = (l["years"], l["title"], l["url"])
            if k not in seen:
                seen.append(k)
    if not seen:
        return ""
    lis = "".join(f'<li>{esc(y)}：<a href="{esc(_enc_url(u))}" target="_blank" rel="noopener noreferrer">{esc(t)}</a></li>' for y, t, u in seen)
    return f'    <section class="cp-sec cp-figs"><h2>历年数据来源</h2><ul class="cp-figlist">{lis}</ul></section>\n'


def siblings_html(siblings: list[dict]) -> str:
    """The 同省城市 links, the same markup js/cityPage.js writes (data-sib keeps the analytics event working)."""
    if not siblings:
        return ""
    esc = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    lis = "".join(f'<li><a data-sib="{esc(x["code"])}" href="/c/{esc(x["code"])}/">{esc(x["name"])}</a></li>' for x in siblings)
    return f'<section class="cp-sec"><h2>{SIB_TITLE}</h2><ul class="cp-sibs">{lis}</ul></section>'




# ---------------------------------------------------------------- the citable first sentence, the prepared Q&As, the breadcrumb

ASK_ID = "ask-rose"
ASK_TITLE = "问 Rosé"
ASK_NOTE = "以下问答直接取自官方统计公报或统计年鉴上的数字，不是实时 AI 回答。"
CHECKED_LABEL = "最近核对"


def _plain(n) -> str:
    """exact() without the thousands commas: the digits as the source prints them, e.g. 13157.35 (the sentence is quoted by crawlers)."""
    return (n if isinstance(n, str) else exact(n)).replace(",", "")


def _econ_flag(econ: dict, key: str) -> str:
    return "初步核算数" if key in (econ.get("preliminary") or []) else ""


def qa_items(city: dict, data: dict | None = None) -> list[dict]:
    """The prepared facts of a city, only from fields that are present: 地区生产总值, 常住人口 (the bulletin's 年末常住人口),
    居民人均可支配收入. Each is {q, fact, year, prelim, source, urls}; one without a year, a source or a source link is dropped
    (an answer must carry both). No growth rate and nothing computed: the files hold none. A 直辖市 has only its 地区生产总值,
    with its own year (`gdp_year`) and the 《中国统计年鉴》 table that prints it."""
    name = city.get("name_full") or city["name"]
    econ = city.get("city_economy") or {}
    figs = figures(city)
    out: list[dict] = []
    gdp = next((f for f in figs if f["label"] == "地区生产总值"), None)
    if gdp and gdp.get("year"):
        source, urls = (econ.get("source_table"), _urls(econ)) if econ else (municipal_source(city, data) or (None, []))
        out.append({"q": f"{name}的地区生产总值是多少？", "fact": f"{name} {gdp['year']} 年地区生产总值为 {_plain(gdp['value'])} 亿元",
                    "year": gdp["year"], "prelim": _econ_flag(econ, "gdp_yi"), "source": source, "urls": urls})
    year = econ.get("year")
    pop = _num(econ.get("population_wan"))
    if pop is not None:
        out.append({"q": f"{name}的常住人口是多少？", "fact": f"{name} {year} 年年末常住人口为 {_plain(pop)} 万人", "year": year,
                    "prelim": _econ_flag(econ, "population_wan"), "source": econ.get("source_table"), "urls": _urls(econ)})
    inc = {k: _num(econ.get(k)) for k in ("income_all_yuan", "income_urban_yuan", "income_rural_yuan")}
    if inc["income_all_yuan"] is not None:
        parts = [f"{lab} {_plain(inc[k])} 元" for k, lab in (("income_urban_yuan", "城镇居民"), ("income_rural_yuan", "农村居民")) if inc[k] is not None]
        fact = f"{name} {year} 年居民人均可支配收入为 {_plain(inc['income_all_yuan'])} 元" + (f"（{'，'.join(parts)}）" if parts else "")
        out.append({"q": f"{name}的居民人均可支配收入是多少？", "fact": fact, "year": year,
                    "prelim": _econ_flag(econ, "income_all_yuan"), "source": econ.get("source_table"), "urls": _urls(econ)})
    elif inc["income_urban_yuan"] is not None or inc["income_rural_yuan"] is not None:
        parts = [f"{lab}人均可支配收入为 {_plain(inc[k])} 元" for k, lab in (("income_urban_yuan", "城镇居民"), ("income_rural_yuan", "农村居民")) if inc[k] is not None]
        out.append({"q": f"{name}的居民人均可支配收入是多少？", "fact": f"{name} {year} 年" + "，".join(parts), "year": year,
                    "prelim": _econ_flag(econ, "income_urban_yuan") or _econ_flag(econ, "income_rural_yuan"),
                    "source": econ.get("source_table"), "urls": _urls(econ)})
    return [i for i in out if i["year"] and i["source"] and i["urls"]]


def lead_sentence(city: dict, data: dict | None = None) -> str | None:
    """The first citable sentence: the first prepared fact with its year and source title, e.g.
    「佛山市 2025 年地区生产总值为 13157.35 亿元（《2025年佛山市国民经济和社会发展统计公报》）。」; None when the city has none."""
    items = qa_items(city, data)
    if not items:
        return None
    it = items[0]
    return f"{it['fact']}（{'初步核算数，' if it['prelim'] else ''}{it['source']}）。"


def qa_html(items: list[dict]) -> str:
    """The 问 Rosé block: <dl> of <dt>question</dt><dd>answer。来源：<a>title</a></dd>; empty without an item."""
    if not items:
        return ""
    esc = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    rows = []
    for it in items:
        link = " ".join(f'<a href="{esc(_enc_url(u))}" target="_blank" rel="noopener noreferrer">{esc(it["source"])}</a>' for u in it["urls"][:1])
        rows.append(f'<dt>{esc(it["q"])}</dt><dd>{esc(it["fact"])}{"（初步核算数）" if it["prelim"] else ""}。来源：{link}</dd>')
    return (f'    <section class="cp-sec cp-qa" id="{ASK_ID}"><h2>{ASK_TITLE}</h2>\n'
            f'      <p class="cp-qa-note">{ASK_NOTE}</p>\n      <dl>{"".join(rows)}</dl></section>\n')


def crumb_html(city: dict, province: str | None) -> str:
    """全国 › 省 › 市 (a 直辖市 or 特别行政区 is its own province: 全国 › 市). The province link goes to its section of /c/."""
    esc = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    name = city.get("name_full") or city["name"]
    abbr = (city.get("states") or [None])[0]
    special = (not province) or province in ("直辖市", "特别行政区")
    mid = "" if special or not abbr else f' <span aria-hidden="true">›</span> <a href="/c/#{PROV_ID}{esc(abbr)}">{esc(province)}</a>'
    return (f'    <nav class="cp-crumb" aria-label="层级"><a href="/">全国</a>{mid} <span aria-hidden="true">›</span> '
            f'<span aria-current="page">{esc(name)}</span></nav>\n')


def checked_html(date: str | None) -> str:
    return f'    <p class="cp-checked">{CHECKED_LABEL} {date}</p>\n' if date else ""


def how_to_cite_html(page_title: str, source: str, date: str | None = None) -> str:
    """The 如何引用 block: a suggested citation line, the licence sentence of /data/ and a link to /data/ (server-written, no script)."""
    esc = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    when = f"，核对日期 {date}" if date else ""
    line = f"ChinaCiv（chinaciv.ai），{page_title}，数据来自{source or CITE_DEFAULT_SOURCE}{when}"
    return (f'    <section class="cp-sec cp-howto" id="cite"><h2>{CITE_TITLE}</h2>\n'
            f'      <p class="cp-howto-line">建议引用：「{esc(line)}」</p>\n'
            f'      <p class="muted">{esc(CITE_LICENCE)}完整数据与许可见<a href="/data/">开放数据</a>。</p></section>\n')


def site_origin(index_html: Path | None = None) -> str:
    """The site's origin, read from the canonical link of web/index.html (the one place it is written)."""
    index_html = index_html or WEB / "index.html"
    m = re.search(r'<link\s+rel="canonical"\s+href="(https?://[^/"]+)', index_html.read_text(encoding="utf-8"))
    if not m:
        raise RuntimeError(f"{index_html}: no <link rel=\"canonical\" href=\"https://...\"> to take the site origin from")
    return m.group(1)


def page_html(city: dict, origin: str, province: str | None = None, rank_html: str = "", data: dict | None = None,
              checked_on: str | None = None) -> str:
    code = city["code"]
    if not CODE.match(code):
        raise ValueError(f"{city.get('name')}: code {code!r} is not 6 digits")
    esc = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    name = city["name"]
    title = f"{name} · {SITE_NAME}"
    figs = figures(city)
    lead, rest = description_parts(city, province, figs)
    desc = lead + rest
    items = headline_items(city, figs, data)
    fig_block = headline_html(items)  # headline figures first, then 全国排名, then the sources and 问 Rosé
    rest_block = history_links_html((data or {}).get("history")) + qa_html(qa_items(city, data))
    sources = "、".join(dict.fromkeys(it["source"] for it in items if it.get("source")))
    cite_block = how_to_cite_html(f"{name} · {SITE_NAME}", sources, checked_on)
    lead_cite = lead_sentence(city, data)
    cite_html = f'    <p class="cp-cite">{esc(lead_cite)}</p>\n' if lead_cite else ""
    sibs = siblings_html((data or {}).get("siblings") or [])
    page_url = f"{origin}/c/{code}/"
    image = f"{origin}/img/c/{code}.jpg"
    alt = CARD_ALT.format(name=name, site=SITE_NAME)
    go = target_hash(code)
    compare_html = (f'    <p class="cp-links"><a class="cp-btn cp-ghost" href="{COMPARE_PATH}">{COMPARE_LINK_TEXT}</a></p>\n'
                    if code in COMPARE_CODES else "")
    prov_line = f'\n      <p class="cp-prov">{esc(province)}</p>' if province else ""
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="robots" content="noindex, nofollow">
  <meta name="description" content="{esc(desc)}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{esc(page_url)}">
  <meta property="og:site_name" content="{SITE_NAME}">
  <meta property="og:locale" content="zh_CN">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(desc)}">
  <meta property="og:image" content="{esc(image)}">
  <meta property="og:image:width" content="{IMG_W}">
  <meta property="og:image:height" content="{IMG_H}">
  <meta property="og:image:alt" content="{esc(alt)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(title)}">
  <meta name="twitter:description" content="{esc(desc)}">
  <meta name="twitter:image" content="{esc(image)}">
  <link rel="stylesheet" href="/css/citypage.css">
</head>
<body class="cp">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{SITE_NAME}</a><a class="cp-all" href="/c/">全部城市</a></p>
{crumb_html(city, province)}      <h1>{esc(name)}</h1>{prov_line}
    </header>
    <p class="cp-desc"><strong>{esc(lead)}</strong>{esc(rest)}</p>
{cite_html}{checked_html(checked_on)}    <img class="cp-card" src="/img/c/{code}.jpg" alt="{esc(alt)}" width="{IMG_W}" height="{IMG_H}" loading="lazy">
    <p class="cp-links">
      <a class="cp-btn" data-go href="{esc(go)}">打开地图，查看{esc(name)}</a>
      <a class="cp-btn cp-ghost" href="/">全国地图</a>
    </p>
    <noscript><p class="cp-note">这一页的数字需要打开脚本才能显示。可以直接<a href="{esc(go)}">打开地图，查看{esc(name)}</a>。</p></noscript>
{fig_block}{rank_html}{rest_block}{compare_html}    <main id="city"><p class="cp-loading">加载中…</p>{sibs}</main>
{cite_block}    <footer class="cp-foot2"><p>{esc(PRIVACY_LINE)}</p></footer>
  </div>
  <script type="module" src="/js/cityPage.js"></script>
</body>
</html>
"""


# ---------------------------------------------------------------- the index (web/c/index.html)


def _pop_order(cities: list[dict]) -> list[dict]:
    """The province panel's order (statePanel.js): by population, largest first, a city with no figure last; ties keep
    the file's order. The same key siblings_of() uses."""
    return sorted(cities, key=lambda c: -(c["population"] if isinstance(c.get("population"), (int, float)) else -1))


def index_groups(cities: list[dict], states: list[dict]) -> list[tuple[str, list[dict]]]:
    """[(heading, cities)] in the order of states.json. A 直辖市 or 特别行政区 (a state whose only city carries its name)
    goes to the first group, 「直辖市和特别行政区」, in that order; every other state is a section of its own. A state
    with no city that has a page (台湾) is left out. Each city appears once, under its first state."""
    by_state: dict[str, list[dict]] = {}
    for c in cities:
        by_state.setdefault((c.get("states") or [None])[0], []).append(c)
    special: list[dict] = []
    groups: list[tuple[str, list[dict]]] = []
    for st in states:
        cs = by_state.get(st["abbr"], [])
        if not cs:
            continue
        if len(cs) == 1 and cs[0]["name"] == st.get("name"):
            special.append(cs[0])
        else:
            groups.append((st.get("name_zh") or st["name"], _pop_order(cs)))
    return ([(GROUP_SPECIAL, special)] if special else []) + groups


def index_html(cities: list[dict], states: list[dict], origin: str) -> str:
    esc = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    intro = INDEX_INTRO.format(n=len(cities))
    idx_title = f"{INDEX_TITLE} · {SITE_NAME}"
    secs = []
    for heading, cs in index_groups(cities, states):
        items = "".join(f'<li><a data-city="{esc(c["code"])}" href="/c/{esc(c["code"])}/">{esc(c["name"])}</a></li>' for c in cs)
        gid = "special" if heading == GROUP_SPECIAL else (cs[0].get("states") or [""])[0]
        secs.append(f'    <section class="cp-sec" id="{PROV_ID}{esc(gid)}"><h2>{esc(heading)}</h2><ul class="cp-sibs">{items}</ul></section>')
    body = "\n".join(secs)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(idx_title)}</title>
  <meta name="robots" content="noindex, nofollow">
  <meta name="description" content="{esc(intro)}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{esc(origin)}/c/">
  <meta property="og:site_name" content="{SITE_NAME}">
  <meta property="og:locale" content="zh_CN">
  <meta property="og:title" content="{esc(idx_title)}">
  <meta property="og:description" content="{esc(intro)}">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="{esc(idx_title)}">
  <meta name="twitter:description" content="{esc(intro)}">
  <link rel="stylesheet" href="/css/citypage.css">
</head>
<body class="cp">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{SITE_NAME}</a></p>
      <h1>{INDEX_TITLE}</h1>
    </header>
    <p class="cp-desc">{esc(intro)}</p>
    <p class="cp-links"><a class="cp-btn cp-ghost" href="/">全国地图</a><a class="cp-btn cp-ghost" href="/rank/">城市排行</a></p>
    <main id="cities">
{body}
    </main>
    <footer class="cp-foot2"><p>{esc(FOOT_LINE)}</p><p>{esc(PRIVACY_LINE)}</p></footer>
  </div>
  <script type="module" src="/js/cityIndex.js"></script>
</body>
</html>
"""


# ---------------------------------------------------------------- the data file of one city (web/data/c/<code>.json)

# The fields js/cityPage.js renders, copied from cities.json unchanged. No rank is written: the app computes the
# population rank on the client from all 364 cities (populationRank.js), and this page does not load them.
DATA_FIELDS = ["code", "name", "name_full", "type", "population", "population_source", "population_year", "population_note",
               "city_economy", "census_people", "culture_lists", "house_price_index", "air_quality_rank", "urban", "municipal_figures"]


def siblings_of(city: dict, cities: list[dict]) -> list[dict]:
    """The other cities of the city's province that have a page, in the order the province panel lists them
    (statePanel.js: by population, largest first, a city with no figure last; ties keep the file's order)."""
    abbr = (city.get("states") or [None])[0]
    if abbr is None:
        return []
    same = [c for c in cities if c["code"] != city["code"] and abbr in (c.get("states") or [])]
    same.sort(key=lambda c: -(c["population"] if isinstance(c.get("population"), (int, float)) else -1))
    return [{"code": c["code"], "name": c["name"]} for c in same]


def load_city_history(files: list | None = None) -> dict[str, dict]:
    """{city code: history block}, read from `files` (CITY_HISTORY_FILES: [(csv, notes, source overrides[, options])]; options: revision_note, drop {(indicator, volume)} rows never shown, add [(csv, indicator, years)] rows taken from another file, table_notes csv). Values
    stay the printed strings; a missing cell is simply absent. A city in two files is an error. Block shape:
    {"indicators": [{"key", "label", "unit", "source", "series": [{"year", "value"}]}], "notes": [...]}; series run oldest
    first and the page sorts them. (Not the municipalities' block, whose "indicators" is an object.) An indicator whose rows
    come from more than one volume or table (no override) gets a source line naming each with its years, newest first; a
    file's 表注原文 cells become the city's notes ("表 N 注：…", once each); `table_notes` adds, for each volume and table that feeds
    an indicator (any city's row of it), "《卷》表 N 注：…" once; `revision_note` is kept for `merge_city_history`."""
    import csv

    out: dict[str, dict] = {}
    for path, notes, sources, *rest in (CITY_HISTORY_FILES if files is None else files):
        if not path.is_file():
            continue
        opts = (rest[0] if rest else None) or {}
        by: dict[str, dict[str, dict]] = {}
        srcs: dict[tuple, dict[str, list[int]]] = {}  # (code, indicator) -> source text -> years
        csv_notes: dict[str, list[str]] = {}
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = [r for r in csv.DictReader(f) if (r["指标"], r["年鉴卷"]) not in opts.get("drop", ())]
        for apath, aind, ayears in opts.get("add", ()):
            with apath.open(encoding="utf-8-sig", newline="") as f:
                rows += [r for r in csv.DictReader(f) if r["指标"] == aind and int(r["年份"]) in ayears]
        feeds: dict[str, dict[tuple, int]] = {}  # indicator -> (volume, table) -> newest year it feeds
        for r in rows:
            fd = feeds.setdefault(r["指标"], {})
            fd[(r["年鉴卷"], r["表号"])] = max(fd.get((r["年鉴卷"], r["表号"]), 0), int(r["年份"]))
        tnotes: dict[tuple, str] = {}
        if opts.get("table_notes"):
            with opts["table_notes"].open(encoding="utf-8-sig", newline="") as f:
                tnotes = {(r["年鉴卷"], r["表号"]): r["表注原文"] for r in csv.DictReader(f)}
        table_lines: list[str] = []
        for key in CITY_HISTORY_ORDER:
            for (vol, tab), _ in sorted(feeds.get(key, {}).items(), key=lambda kv: -kv[1]):
                line = f"{vol}表 {tab} 注：{tnotes[(vol, tab)]}" if (vol, tab) in tnotes else None
                if line and line not in table_lines:
                    table_lines.append(line)
        for r in rows:
            ind = by.setdefault(r["地级代码"], {}).setdefault(r["指标"], {
                "key": r["指标"], "label": r["指标"], "unit": r["单位"], "source": "", "series": []})
            if any(p["year"] == int(r["年份"]) for p in ind["series"]):
                raise ValueError(f"duplicate {r['地级代码']} {r['指标']} {r['年份']} in {path.name}")
            ind["series"].append({"year": int(r["年份"]), "value": r["数值"]})
            text = f"{r['年鉴卷']}表 {r['表号']} {r['表题']}"
            srcs.setdefault((r["地级代码"], r["指标"]), {}).setdefault(text, []).append(int(r["年份"]))
            note = (r.get("表注原文") or "").strip()
            if note:
                line = note if note.startswith("表") else f"{r['年鉴卷']}表 {r['表号']} 注：{note}"
                if line not in csv_notes.setdefault(r["地级代码"], []):
                    csv_notes[r["地级代码"]].append(line)
        for code, inds in by.items():
            if code in out:
                raise ValueError(f"{code} is in more than one city history file ({path.name})")
            items = [inds[k] for k in CITY_HISTORY_ORDER if k in inds]
            for it in items:
                it["series"].sort(key=lambda p: p["year"])
                groups = srcs[(code, it["key"])]
                if sources.get(it["key"]):
                    it["source"] = sources[it["key"]]
                elif len(groups) == 1:
                    it["source"] = next(iter(groups))
                else:
                    it["source"] = "；".join(f"{_year_runs(ys)}：{t}" for t, ys in sorted(groups.items(), key=lambda g: -max(g[1])))
            out[code] = {"indicators": items, "notes": table_lines + notes.get(None, []) + notes.get(code, []) + csv_notes.get(code, [])}
            if opts.get("revision_note"):
                out[code]["revision_note"] = opts["revision_note"]
    return out


def _year_runs(years: list[int]) -> str:
    """[2014, 2015, 2016, 2025] -> "2014–2016、2025" (one year alone is just the year)."""
    runs: list[list[int]] = []
    for y in sorted(years):
        if runs and y == runs[-1][-1] + 1:
            runs[-1].append(y)
        else:
            runs.append([y])
    return "、".join(str(r[0]) if len(r) == 1 else f"{r[0]}–{r[-1]}" for r in runs)


PRELIM = "初步核算"


def _archive_title(title: str, url: str) -> str:
    """A web.archive.org link says so in its text: `title（网页存档 2024-12-10）`, the date being the address's own timestamp."""
    m = re.match(r"https?://web\.archive\.org/web/(\d{4})(\d{2})(\d{2})\d{6}", url or "")
    return f"{title}（网页存档 {m.group(1)}-{m.group(2)}-{m.group(3)}）" if m else title


def merge_city_history(block: dict | None, econ_cells: dict[int, dict] | None) -> dict | None:
    """The 历年数据 block of a 地级市: the history CSV's years first; for a year it does not print, the city-economy record of
    that year (`econ_cells`: {year: record with `_raw`, the figure cells as printed, and `_prelim`}) if it has the figure. An indicator needs
    at least two distinct years, and the section at least one indicator; a single year never makes a table. When more than one
    source is used, the indicator's `source` names each with its years ("2014–2023：…；2025：…"); one source keeps its text. A block
    with a `revision_note` (never served as such) adds it to the notes when one of its figures for the headline year differs from
    the one in `econ_cells` (the page's own 2023 figures)."""
    inds = {i["key"]: i for i in (block or {}).get("indicators", [])}
    items = []
    added: set[int] = set()  # years taken from the city-economy record, not the table
    for key in CITY_HISTORY_ORDER:
        base = inds.get(key)
        series = list(base["series"]) if base else []
        used: dict[str, list[int]] = {}  # source text -> years
        links: dict[tuple[str, str], list[int]] = {}  # (title, url) of the city-economy years -> years
        if base:
            used[base["source"]] = [p["year"] for p in series]
        have = {p["year"] for p in series}
        for year, rec in sorted((econ_cells or {}).items()):
            cell = (rec.get("_raw") or {}).get(CITY_HISTORY_ECON_KEY[key])
            if year in have or not cell:
                continue
            point = {"year": year, "value": cell}
            prelim = rec.get("_prelim")  # the file says per figure; a file without the column says it in its texts
            key_econ = CITY_HISTORY_ECON_KEY[key]
            # A file without the column says it only in free text, where 初步核算 is about the GDP accounts: mark GDP alone.
            if (key_econ in prelim) if prelim is not None else (
                    key == "地区生产总值" and PRELIM in f"{rec.get('basis', '')}{rec.get('table_note', '')}"):
                point["note"] = PRELIM  # shown beside the figure: this figure is a preliminary count
            series.append(point)
            used.setdefault(rec["source_table"], []).append(year)
            if re.match(r"https?://", rec.get("source_url") or ""):
                links.setdefault((rec["source_table"], rec["source_url"]), []).append(year)
            if base:
                added.add(year)
        if len({p["year"] for p in series}) < 2:
            continue
        series.sort(key=lambda p: p["year"])
        # a source text that already names its years per volume ("2019–2024：…；2018：…") keeps them, unprefixed
        source = next(iter(used)) if len(used) == 1 else "；".join(
            src if re.match(r"\d{4}(–\d{4})?：", src) else f"{_year_runs(ys)}：{src}" for src, ys in used.items())
        item = {"key": key, "label": key, "unit": base["unit"] if base else CITY_HISTORY_UNITS[key],
                "source": source, "series": series}
        if links:
            item["source_links"] = [{"years": _year_runs(ys), "title": _archive_title(t, u), "url": u}
                                    for (t, u), ys in sorted(links.items(), key=lambda kv: min(kv[1]))]
        items.append(item)
    if not items:
        return None
    notes = list((block or {}).get("notes", []))
    if (block or {}).get("revision_note") and _differs_from_headline(items, econ_cells):
        notes.append(block["revision_note"])
    if added:
        notes.append(f"{_year_runs(sorted(added))} 年的数字不出自本表，取自各项来源所列的另一资料，口径可能与表中往年不同，不可直接比较。")
    elif not block and any("；" in it["source"] for it in items):
        notes.append("各年数字取自各项来源所列的不同资料，口径可能不同，不可直接比较。")
    # a bulletin that says an earlier year was revised: quote its sentence, since the table keeps the figure as first printed
    for year, rec in sorted((econ_cells or {}).items()):
        for sent in re.findall(r"[^。；]*\d{4}年[^。；]*修订为[^。]*。", rec.get("table_note") or ""):
            notes.append(f"{rec['source_table']}注：“{sent.strip()}”表中往年数字是各自来源所印的数。")
    return {"indicators": items, "notes": notes}


def _differs_from_headline(items: list[dict], econ_cells: dict[int, dict] | None) -> bool:
    """Whether any indicator's BASE_YEAR (2023) figure in the table is a different number from the city-economy record of that year
    (the one published before the table's volume; no longer the page's headline when a newer year leads)."""
    from decimal import Decimal
    from .city_economy import BASE_YEAR

    raw = ((econ_cells or {}).get(BASE_YEAR) or {}).get("_raw") or {}
    for it in items:
        shown = next((p["value"] for p in it["series"] if p["year"] == BASE_YEAR), None)
        top = raw.get(CITY_HISTORY_ECON_KEY[it["key"]])
        if shown and top and Decimal(shown) != Decimal(top):
            return True
    return False


def dedupe_basis(econ: dict | None) -> dict | None:
    """A copy of the city-economy record whose `basis` no longer repeats the `source_table` title (the script's source line prints
    "来源：<source_table>；<basis>", and 238 bases name the bulletin again): the title is cut out of the basis with one neighbouring
    separator; every other character, and every figure, is kept. Other records are returned unchanged."""
    if not econ or not econ.get("source_table") or econ["source_table"] not in (econ.get("basis") or ""):
        return econ
    st, b = econ["source_table"], econ["basis"]
    i = b.index(st)
    j = i + len(st)
    if b[j:j + 1] in ("；", "，"):
        b = b[:i] + b[j + 1:]
    elif i and b[i - 1] in ("；", "，"):
        b = b[:i - 1] + b[j:]
    else:
        b = b[:i] + b[j:]
    return {**econ, "basis": b}


def city_data(city: dict, cities: list[dict], province: str | None, history: dict | None = None,
              city_history: dict | None = None, econ_cells: dict[str, dict[int, dict]] | None = None,
              checked_on: str | None = None) -> dict:
    """What the page needs of one city. `history` (province_history.json) is used for a 直辖市 only (a city whose
    figures_from is "province"): its own series and the indicator and volume entries provinceHistory.js reads.
    `econ_cells` ({city code: {year: city-economy record with `_raw`}}) extends a 地级市's 历年数据 (`merge_city_history`)."""
    out = {k: city[k] for k in DATA_FIELDS if k in city}
    if out.get("city_economy"):
        out["city_economy"] = dedupe_basis(out["city_economy"])
    out["province"] = province
    if checked_on:
        out["checked_on"] = checked_on
    out["siblings"] = siblings_of(city, cities)
    if city.get("figures_from") == "province" and history and city["code"] in (history.get("provinces") or {}):
        out["history"] = {"indicators": history["indicators"], "volumes": history["volumes"],
                          "provinces": {city["code"]: history["provinces"][city["code"]]}}
        if history.get("extra"):  # grain and R&D: their labels, units and per-year notices travel with the series
            out["history"]["extra"] = history["extra"]
        if city["code"] in (history.get("bulletins") or {}):  # the 2025 bulletin row's source travels with it
            out["history"]["bulletins"] = {city["code"]: history["bulletins"][city["code"]]}
    else:
        merged = merge_city_history((city_history or {}).get(city["code"]), (econ_cells or {}).get(city["code"]))
        if merged:
            out["history"] = merged
    return out


def load_econ_cells() -> dict[str, dict[int, dict]]:
    """{city code: {year: record}} of every year in the city-economy files, the records still carrying `_raw`."""
    from .city_economy import read_all_records

    recs, _ = read_all_records()
    return {code: {r["year"]: r for r in rs} for code, rs in recs.items()}


# ---------------------------------------------------------------- build


def _states_list(web_data: Path) -> list[dict]:
    return json.loads((web_data / "states.json").read_text(encoding="utf-8"))


def _states_by_abbr(web_data: Path) -> dict:
    return {s["abbr"]: s for s in _states_list(web_data)}


def _load(web_data: Path):
    """(the cities that have a 6-digit code, states by abbreviation). The 25 Taiwan cities (Natural Earth ids, no
    国家统计局 code) get no page."""
    cities = json.loads((web_data / "cities.json").read_text(encoding="utf-8"))
    return [c for c in cities if CODE.match(str(c.get("code") or ""))], _states_by_abbr(web_data)


def build(web_data: Path = WEB_DATA, web: Path | None = None, origin: str | None = None, draw=True) -> int:
    """Write a page (and, with draw=True, a card) for every city; delete the pages and cards of cities that are gone."""
    from . import city_card, rankings

    web = web or web_data.parent
    origin = origin or site_origin(web / "index.html")
    cities, states = _load(web_data)
    if draw:
        city_card.find_font()  # fail at once, with the message, before any file is written
    pages, imgs, data_c = web / "c", web / "img" / "c", web_data / "c"
    hist_path = web_data / "province_history.json"
    history = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.is_file() else None
    city_history = load_city_history()
    econ_cells = load_econ_cells()
    checked = city_checked.effective()
    # the rank of each city in each ranking (build/rankings.py), over every city of the map, written into the page's HTML
    ranks = rankings.city_ranks(rankings.build_tables(json.loads((web_data / "cities.json").read_text(encoding="utf-8"))))
    data_c.mkdir(parents=True, exist_ok=True)
    keep = set()
    for c in cities:
        code = c["code"]
        keep.add(code)
        prov = province_label(c, states)
        page = pages / code / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        data = city_data(c, cities, prov, history, city_history, econ_cells, checked.get(code))
        page.write_text(page_html(c, origin, prov, rankings.rank_block_html(ranks.get(code, [])), data, checked.get(code)), encoding="utf-8")
        (data_c / f"{code}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        if draw:
            city_card.render(card_spec(c, prov), imgs / f"{code}.jpg")
    (pages / "index.html").write_text(index_html(cities, _states_list(web_data), origin), encoding="utf-8")
    for old in sorted(pages.glob("*")) if pages.is_dir() else []:
        if CODE.match(old.name) and old.name not in keep and old.is_dir():
            for f in old.iterdir():
                f.unlink()
            old.rmdir()
    for old in sorted(imgs.glob("*.jpg")) if imgs.is_dir() else []:
        if old.stem not in keep:
            old.unlink()
    for old in sorted(data_c.glob("*.json")):
        if old.stem not in keep:
            old.unlink()
    total = sum(p.stat().st_size for p in imgs.glob("*.jpg")) if imgs.is_dir() else 0
    sizes = sorted(p.stat().st_size for p in data_c.glob("*.json"))
    print(f"    {len(cities)} pages and an index in web/c/, {len(sizes)} data files in web/data/c/ ({sum(sizes) / 1e6:.2f} MB, "
          f"{sizes[0] if sizes else 0}/{sizes[len(sizes) // 2] if sizes else 0}/{sizes[-1] if sizes else 0} bytes min/median/max), "
          f"{len(list(imgs.glob('*.jpg'))) if imgs.is_dir() else 0} cards in web/img/c/ "
          f"({total / 1e6:.1f} MB), font {city_card.find_font()['label'] if draw else '-'}")
    return len(cities)


# ---------------------------------------------------------------- check

WORKING_PATH = re.compile(r"incoming/|/Users/|refs/v\d|qwen-agent|127\.0\.0\.1|localhost")


def page_problems(text: str) -> list[str]:
    """What must hold of any city page or of the index: the privacy line, noindex, no working path, no undefined."""
    out = []
    if PRIVACY_LINE not in text:
        out.append("no privacy line")
    if '<meta name="robots" content="noindex, nofollow">' not in text:
        out.append("not noindex")
    if WORKING_PATH.search(text):
        out.append("page carries a working path")
    # a source address may itself hold the word (临沧's official page: ?year=null&chapter=null), so links are not scanned
    if re.search(r"undefined|NaN|\bnull\b", re.sub(r'href="[^"]*"', "", text)):
        out.append("undefined/NaN/null in the page")
    return out


def check(web_dir: Path) -> list[tuple[str, str]]:
    """Every city has a page, a data file and a 1200x630 card; the page is a standalone page (no redirect, no map: no
    canvas, world.json or main.js), loads js/cityPage.js and css/citypage.css, links to its own city on the map and to
    the index, carries the privacy line, is noindex, carries no working path, and shows a
    population only for a census count; every sibling in a data file has a page; web/c/index.html lists exactly the
    cities that have a page, each once. A missing output (no c/ folder at all) is a NOTE."""
    cities_path, states_path = web_dir / "cities.json", web_dir / "states.json"
    if not cities_path.exists() or not states_path.exists():
        return [("NOTE", "cities.json or states.json missing: no city pages to check")]
    web = web_dir.parent
    pages, imgs, data_c = web / "c", web / "img" / "c", web_dir / "c"
    if not pages.is_dir():
        return [("NOTE", "web/c/ not built yet (pipeline build city_pages): no city pages to check")]
    cities, _ = _load(web_dir)
    codes = {c["code"] for c in cities}
    bad: list[str] = []
    checked = city_checked.effective()
    try:
        from PIL import Image
    except ImportError:
        Image = None
    for c in cities:
        code, name = c["code"], c["name"]
        page = pages / code / "index.html"
        if not page.is_file():
            bad.append(f"{name} ({code}): no page")
            continue
        text = page.read_text(encoding="utf-8")
        if 'http-equiv="refresh"' in text or "location.replace" in text:
            bad.append(f"{name} ({code}): the page still redirects")
        if "/js/cityPage.js" not in text or "/css/citypage.css" not in text:
            bad.append(f"{name} ({code}): the page does not load js/cityPage.js and css/citypage.css")
        for banned in ("<canvas", "world.json", "main.js", "cities.json"):
            if banned in text:
                bad.append(f"{name} ({code}): the page names {banned}")
        if f'href="{target_hash(code).replace("&", "&amp;")}"' not in text:
            bad.append(f"{name} ({code}): the map link does not point at its own city")
        if 'href="/c/"' not in text:
            bad.append(f"{name} ({code}): no link to the index")
        for prob in page_problems(text):
            bad.append(f"{name} ({code}): {prob}")
        if c.get("population_source") != "census2020" and "常住人口" in text:
            bad.append(f"{name} ({code}): a population that is not a census count is shown")
        data = data_c / f"{code}.json"
        if not data.is_file():
            bad.append(f"{name} ({code}): no data/c/{code}.json")
        else:
            raw = data.read_text(encoding="utf-8")
            if WORKING_PATH.search(raw):
                bad.append(f"{name} ({code}): data file carries a working path")
            doc = json.loads(raw)
            lost = [s["code"] for s in doc.get("siblings", []) if s.get("code") not in codes]
            if lost:
                bad.append(f"{name} ({code}): siblings without a page: {', '.join(lost[:3])}")
            if doc.get("code") != code:
                bad.append(f"{name} ({code}): data file is for {doc.get('code')}")
            shown = re.search(rf'<p class="cp-checked">{CHECKED_LABEL} (\d{{4}}-\d{{2}}-\d{{2}})</p>', text)
            if (shown.group(1) if shown else None) != checked.get(code) or doc.get("checked_on") != checked.get(code):
                bad.append(f"{name} ({code}): the 最近核对 date on the page or in the data file is not the one in city_checked.csv")
            if text.count("<dt>") != len(qa_items(c, doc)):
                bad.append(f"{name} ({code}): the 问 Rosé block does not match the city's facts")
            if text.count("data-sib=") != len(doc.get("siblings", [])):
                bad.append(f"{name} ({code}): the page's own sibling links are not the data file's {len(doc.get('siblings', []))}")
            if not is_thin(figures(c)) and 'class="cp-figs"' not in text.replace("cp-sec cp-figs", 'class="cp-figs"'):
                bad.append(f"{name} ({code}): no headline block with sources in the HTML")
        card = imgs / f"{code}.jpg"
        if not card.is_file():
            bad.append(f"{name} ({code}): no card")
        elif Image is not None:
            with Image.open(card) as im:
                if im.size != (IMG_W, IMG_H):
                    bad.append(f"{name} ({code}): card is {im.size[0]}x{im.size[1]}, not {IMG_W}x{IMG_H}")
    index = pages / "index.html"
    if not index.is_file():
        bad.append("no web/c/index.html")
    else:
        itext = index.read_text(encoding="utf-8")
        for prob in page_problems(itext):
            bad.append(f"index: {prob}")
        if "/js/cityIndex.js" not in itext or "/css/citypage.css" not in itext:
            bad.append("index: does not load js/cityIndex.js and css/citypage.css")
        listed = re.findall(r'<a data-city="(\d{6})" href="/c/\1/">', itext)
        if sorted(listed) != sorted(codes):
            bad.append(f"index lists {len(listed)} cities ({len(set(listed))} different), not the {len(codes)} that have a page")
        if INDEX_INTRO.format(n=len(codes)) not in itext:
            bad.append("index: the intro does not carry the real city count")
    extra = [p.name for p in pages.iterdir() if p.is_dir() and CODE.match(p.name) and p.name not in codes]
    extra += [p.stem for p in data_c.glob("*.json") if p.stem not in codes] if data_c.is_dir() else []
    if extra:
        bad.append(f"pages or data files without a city: {', '.join(sorted(extra)[:5])}")
    if bad:
        return [("FAIL", f"{len(bad)} problem(s): " + "; ".join(bad[:6]) + (" ..." if len(bad) > 6 else ""))]
    size = sum(p.stat().st_size for p in imgs.glob("*.jpg"))
    return [("PASS", f"{len(cities)} cities: each has a standalone page (no redirect, no map), a data file, a {IMG_W}x{IMG_H} card "
                     f"({size / 1e6:.1f} MB in all), noindex, no working path; the index lists all {len(codes)} once"
                     + ("" if Image else "; card sizes not checked (Pillow missing)"))]
