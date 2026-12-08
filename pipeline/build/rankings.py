"""City rankings: static pages web/rank/index.html and web/rank/<slug>/index.html, and the rank line of each city page.

One page per measure: a full ranked table of the cities that have the figure, each row with its own data year. Nothing
is invented, estimated or computed: a value is exactly what the city data (cities.json) carries, taken the way the city
lenses take it (build/lenses_cn.py: `_newest` for the economy figures, the 2020 census count for population,
build/shuangyiliu.py for the 双一流 count; the four 直辖市 take the national table's figure for GDP only, as the lens
city_gdp does).

* A city with no value is not ranked and never shown as 0; it is listed under 无数据 and counted ("N 个城市有数据，M 个无数据").
* Ties share a rank (1, 2, 2, 4: standard competition ranking, exact equality of the values).
* Cities' newest figures come from different years (2023, 2024, 2025). Every row shows its own year and the page says that
  years differ and are not strictly comparable. For the economy figures a second table, 同年 (BASE_YEAR, 2023, the
  year with the widest coverage: a test keeps that true), ranks each city's record of that one year; a city with no
  record of that year (the 直辖市, whose only GDP is the 2024 national-table figure) is not in it. Population is one
  year (the 2020 census) and 双一流 one list (2022), so they have one table.
* 双一流: a mainland city with none is a real 0 and ranks last, tied; the zero cities are not listed one by one
  ("其余 N 个城市为 0"). 港澳台 are outside the list: no value, under 无数据.

Pages are noindex, load css/citypage.css and a small js/rankFilter.js (the province filter and the city search; no counter; the
tables are complete without it), and carry the privacy line like the city pages.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from ..core.paths import WEB_DATA
from . import city_urban as urban
from . import lenses_cn
from . import shuangyiliu as syl
from .city_economy import BASE_YEAR
from .city_pages import (CODE, _enc_url, how_to_cite_html, COMPARE_LINK_TEXT, COMPARE_PATH, FOOT_LINE, PRIVACY_LINE, SITE_NAME, _states_by_abbr, exact, page_problems, province_label,
                         site_origin)

REQUIRES = ["cities.json", "states.json"]
PRODUCES: list[str] = []  # writes web/rank/, not a named file: it is always rebuilt

INDEX_TITLE = "城市排行"
MARK_PRELIM, MARK_SCOPE, MARK_MUNI = "＊", "†", "‡"
NOTE_PRELIM = f"{MARK_PRELIM} 来源标明这个数字是初步核算数。"
NOTE_SCOPE = f"{MARK_SCOPE} 只是伊犁州直的数字，不是全州（来源的口径）。"
NOTE_MUNI = f"{MARK_MUNI} 直辖市没有分市公报数字：地区生产总值取国家统计局分省数字（《中国统计年鉴2025》表 3-9），年份见本行。"
ECON_SOURCE = "各市国民经济和社会发展统计公报、省统计年鉴（逐市的原表和链接见各城市页）"
MUNI_SOURCE = "；直辖市：国家统计局《中国统计年鉴2025》表 3-9 分省数字"
CENSUS_SOURCE = "国家统计局 2020 年第七次人口普查（分市常住人口，只用普查数，不用估计数）"
SYL_SOURCE = ("教育部、财政部、国家发展改革委：教研函〔2022〕1号 附件1（<a href=\"" + syl.LINK_SYL + "\" target=\"_blank\" rel=\"noopener noreferrer\">第二轮“双一流”建设高校及建设学科名单</a>）；"
              "教育部：<a href=\"" + syl.LINK_GXMD + "\" target=\"_blank\" rel=\"noopener noreferrer\">全国普通高等学校名单</a>（截至 2026 年 6 月 17 日），"
              "学校所在地只在正是该市本名时才算（县级市等不放）")
URBAN_NOTE = {
    "metro-km": "年鉴的轨道交通表只列有（或在建）轨道交通的城市；没有列的城市不是 0，不排名。",
    "airport-passengers": "一个城市有几个机场时相加；机场列了几个城市的（嘉峪关/酒泉、揭阳/潮汕）不拆分，不计入任何一个城市，这些城市的数字可能偏低或无数据。没有运输机场的城市不是 0，不排名。",
    "port-cargo": "一个城市有几个港口时相加；港口列了几个城市的（北部湾港、宁波舟山港）不拆分，不计入任何一个城市，这些城市的数字可能偏低或无数据。不在这张表里的城市不是 0，不排名。",
    "park-green": "年鉴表 1-1-1 所印的两位小数；没有这一格的城市不是 0，不排名。",
}


def _link(url: str, text: str) -> str:
    return f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{html.escape(text)}</a>'


def source_html(m: dict) -> str:
    """The footer source of a measure as HTML: the official name with a link to the original file (双一流 and the 城市建设 measures)."""
    if m["kind"] == "syl":
        return m["source"]
    if m["kind"] == "urban":
        name, url = urban.hub_sources().get(m["hub"]) if m.get("hub") else (urban.YEARBOOK, urban.MOHURD_LINK)
        return f'{_esc(name)}（{_link(url, "原表")}）。{_esc(URBAN_NOTE[m["slug"]])}'
    return _esc(m["source"]) + (_esc(MUNI_SOURCE) if m.get("muni_gdp") else "")


FORBIDDEN = ("refs/", "/Users/", "incoming/", "qwen", "verify", "kimi", "scratchpad")  # never in a generated file (case-insensitive)


def _econ(field: str, slug: str, name: str, unit: str, lens: str | None, muni_gdp: bool = False) -> dict:
    return {"slug": slug, "name": name, "unit": unit, "kind": "econ", "field": field, "lens": lens, "muni_gdp": muni_gdp, "source": ECON_SOURCE}


MEASURES = [
    _econ("gdp_yi", "gdp", "地区生产总值", "亿元", "city_gdp", muni_gdp=True),
    _econ("gdp_per_capita_yuan", "gdp-per-capita", "人均地区生产总值", "元", "city_gdp_pc"),
    {"slug": "population", "name": "常住人口（2020 年普查）", "unit": "人", "kind": "census", "lens": "city_population", "source": CENSUS_SOURCE},
    _econ("income_urban_yuan", "income-urban", "城镇居民人均可支配收入", "元", "city_income_urban"),
    _econ("income_rural_yuan", "income-rural", "农村居民人均可支配收入", "元", "city_income_rural"),
    _econ("retail_yi", "retail", "社会消费品零售总额", "亿元", None),
    _econ("budget_revenue_yi", "budget-revenue", "一般公共预算收入", "亿元", None),
    {"slug": "shuangyiliu", "name": "“双一流”建设高校", "unit": "所", "kind": "syl", "lens": "city_syl", "source": SYL_SOURCE},
    {"slug": "metro-km", "name": "轨道交通运营里程", "unit": "公里", "kind": "urban", "lens": "city_metro_km", "get": urban.metro_km, "source": urban.YEARBOOK},
    {"slug": "airport-passengers", "name": "机场旅客吞吐量", "unit": "人次", "kind": "urban", "lens": "city_airport_pax", "get": urban.airport_passengers,
     "hub": "airports", "source": "中国民用航空局《2025年全国民用运输机场生产统计公报》附件"},
    {"slug": "port-cargo", "name": "港口货物吞吐量", "unit": "万吨", "kind": "urban", "lens": "city_port_cargo", "get": urban.port_cargo,
     "hub": "ports", "source": "交通运输部《2025年港口货物、集装箱吞吐量》"},
    {"slug": "park-green", "name": "人均公园绿地面积", "unit": "平方米", "kind": "urban", "lens": "city_park_green", "get": urban.build_value("park_green_m2"),
     "source": urban.YEARBOOK},
]
BY_SLUG = {m["slug"]: m for m in MEASURES}
VIEW_LATEST, VIEW_SAME = "latest", "same"


# ---------------------------------------------------------------- the value of one city

def cell(city: dict, m: dict, view: str = VIEW_LATEST, syl_counts=None) -> dict | None:
    """{value, year, prelim, scope, muni} of the city for the measure, or None (no value: never 0).
    latest: the newest record that has the figure (lenses_cn._newest); same: the record of BASE_YEAR that has it."""
    kind = m["kind"]
    if kind == "econ":
        for rec in lenses_cn._records(city):
            if rec.get(m["field"]) is None or (view == VIEW_SAME and rec.get("year") != BASE_YEAR):
                continue
            out = {"value": rec[m["field"]], "year": rec["year"], "prelim": m["field"] in (rec.get("preliminary") or []),
                   "scope": bool(rec.get("scope_label")), "muni": False}
            if rec.get("source_url"):
                out["url"] = rec["source_url"]  # the record's own source address, for the per-row 来源 link
            return out
        gdp = city.get("gdp")
        if (view == VIEW_LATEST and m["muni_gdp"] and city.get("figures_from") == "province" and isinstance(gdp, (int, float))
                and not isinstance(gdp, bool) and city.get("gdp_year") and not city.get("gdp_estimated")):
            return {"value": gdp / 1e8, "year": city["gdp_year"], "prelim": city["gdp_year"] == 2024, "scope": False, "muni": True}  # yuan -> 亿元; 2024 is from 《中国统计年鉴2025》表 3-9, whose note says 表中数据为初步核算数
        return None
    if view == VIEW_SAME:
        return None
    if kind == "census":
        v, y = lenses_cn._census_population(city)
    elif kind == "urban":
        v, y = m["get"](city)
    else:
        v, y = syl.city_value(city, syl_counts)
    return None if v is None else {"value": v, "year": y, "prelim": False, "scope": False, "muni": False}


def competition_ranks(values: list) -> list[int]:
    """Standard competition ranks of values already sorted best first: [5, 3, 3, 1] -> [1, 2, 2, 4]."""
    out: list[int] = []
    for i, v in enumerate(values):
        out.append(out[-1] if i and v == values[i - 1] else i + 1)
    return out


def rank_table(cities: list[dict], m: dict, view: str = VIEW_LATEST, syl_counts=None) -> dict:
    """The ranking of one measure in one view over `cities` (all of the map's cities, in file order; ties keep that order).
    {rows: [{rank, city, cell}], zeros: [city], nodata: [city], n_data, rank_zero}: `rows` are ranked cities (value > 0 for
    the 双一流 count); `zeros` the 双一流 cities with a real 0 (they share rank `rank_zero`, not listed one by one); `nodata` have no value."""
    got, nodata = [], []
    for c in cities:
        v = cell(c, m, view, syl_counts)
        (nodata if v is None else got).append((c, v))
    zeros = [c for c, v in got if m["kind"] == "syl" and v["value"] == 0]
    got = [(c, v) for c, v in got if not (m["kind"] == "syl" and v["value"] == 0)]
    got.sort(key=lambda cv: -cv[1]["value"])  # stable: ties keep the file's order
    ranks = competition_ranks([v["value"] for _, v in got])
    rows = [{"rank": r, "city": c, "cell": v} for r, (c, v) in zip(ranks, got)]
    return {"rows": rows, "zeros": zeros, "nodata": [c for c, _ in nodata], "n_data": len(rows) + len(zeros),
            "rank_zero": len(rows) + 1 if zeros else None}


def build_tables(cities: list[dict], syl_counts=None) -> dict[str, dict]:
    """{slug: {"measure", "latest": table, "same": table | None}} (a same-year table only for the economy figures)."""
    out = {}
    for m in MEASURES:
        out[m["slug"]] = {"measure": m, VIEW_LATEST: rank_table(cities, m, VIEW_LATEST, syl_counts),
                          VIEW_SAME: rank_table(cities, m, VIEW_SAME, syl_counts) if m["kind"] == "econ" else None}
    return out


def city_ranks(tables: dict[str, dict]) -> dict[str, list[dict]]:
    """{city code: [{slug, name, unit, rank, of, value, year, same: {rank, of, year} | None}]} in the order of MEASURES;
    a measure the city has no value for is absent."""
    out: dict[str, list[dict]] = {}
    for slug, t in tables.items():
        by = {}
        for r in t[VIEW_LATEST]["rows"]:
            by[r["city"]["code"]] = (r["rank"], r["cell"])
        for c in t[VIEW_LATEST]["zeros"]:
            by[c["code"]] = (t[VIEW_LATEST]["rank_zero"], {"value": 0, "year": syl.YEAR})
        same = {r["city"]["code"]: r for r in t[VIEW_SAME]["rows"]} if t[VIEW_SAME] else {}
        for code, (rank, v) in by.items():
            s = same.get(code)
            out.setdefault(code, []).append({
                "slug": slug, "name": t["measure"]["name"], "unit": t["measure"]["unit"], "rank": rank, "of": t[VIEW_LATEST]["n_data"],
                "value": v["value"], "year": v["year"],
                "same": {"rank": s["rank"], "of": t[VIEW_SAME]["n_data"], "year": BASE_YEAR} if s else None})
    order = {m["slug"]: i for i, m in enumerate(MEASURES)}
    for lst in out.values():
        lst.sort(key=lambda r: order[r["slug"]])
    return out


# ---------------------------------------------------------------- pages

def _esc(s) -> str:
    return html.escape(str(s), quote=True)


def _fmt(m: dict, v) -> str:
    return str(v) if m["kind"] == "syl" else exact(v)


def city_link(c: dict) -> str:
    code = str(c.get("code") or "")
    return f'<a href="/c/{_esc(code)}/">{_esc(c["name"])}</a>' if CODE.match(code) else _esc(c["name"])


def rank_block_html(items: list[dict]) -> str:
    """The small block of a city page: the city's rank in each measure it has a value for (server-written HTML)."""
    if not items:
        return ""
    lis = []
    for it in items:
        year = f"{it['year']} 年"
        if it["slug"] == "shuangyiliu":  # a count: say it; a real 0 ties with every other zero city
            line = f"{it['value']} 所（{year}），{'并列' if it['value'] == 0 else '全国'}第 {it['rank']} / 共 {it['of']} 个有数据的城市"
        else:
            line = f"全国第 {it['rank']} / 共 {it['of']} 个有数据的城市（{year}）"
        same = f"；{it['same']['year']} 年同年：第 {it['same']['rank']} / 共 {it['same']['of']}" if it["same"] else ""
        lis.append(f'<li><a href="/rank/{it["slug"]}/">{_esc(it["name"])}</a> {_esc(line)}{_esc(same)}</li>')
    return ('    <section class="cp-sec cp-rank"><h2>全国排名</h2>\n'
            f'      <ul class="rk-list">{"".join(lis)}</ul>\n'
            '      <p class="muted">名次是在有这项数字的城市中排的；各市取自己最新的年份，年份不同，不能严格比较。'
            '<a href="/rank/">全部排行</a></p></section>\n')


def _head(title: str, desc: str, origin: str, path: str) -> str:
    full = f"{title} · {SITE_NAME}"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(full)}</title>
  <meta name="robots" content="noindex, nofollow">
  <meta name="description" content="{_esc(desc)}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{_esc(origin)}{path}">
  <meta property="og:site_name" content="{SITE_NAME}">
  <meta property="og:locale" content="zh_CN">
  <meta property="og:title" content="{_esc(full)}">
  <meta property="og:description" content="{_esc(desc)}">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="{_esc(full)}">
  <meta name="twitter:description" content="{_esc(desc)}">
  <link rel="icon" href="/favicon.ico" sizes="32x32">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <link rel="stylesheet" href="/css/citypage.css">
</head>
"""


def _years_text(t: dict) -> str:
    years: dict[int, int] = {}
    for r in t["rows"]:
        years[r["cell"]["year"]] = years.get(r["cell"]["year"], 0) + 1
    return "、".join(f"{y} 年 {n} 个" for y, n in sorted(years.items(), reverse=True))


def counts_sentence(t: dict, total: int, m: dict) -> str:
    n, miss = t["n_data"], len(t["nodata"])
    s = f"{n} 个城市有数据，{miss} 个无数据（地图上共 {total} 个城市）。"
    if t["zeros"]:
        s += f"其中 {len(t['rows'])} 个城市至少有 1 所，排名；其余 {len(t['zeros'])} 个城市为 0，并列第 {t['rank_zero']}，不逐个列出。"
    return s


def _table_html(t: dict, m: dict, provs: dict, heading: str, anchor: str, intro: str, total: int, none_why: str) -> str:
    rows = []
    marks = set()
    for r in t["rows"]:
        c, v = r["city"], r["cell"]
        mk = (MARK_PRELIM if v["prelim"] else "") + (MARK_SCOPE if v["scope"] else "") + (MARK_MUNI if v["muni"] else "")
        marks.update(x for x, on in ((MARK_PRELIM, v["prelim"]), (MARK_SCOPE, v["scope"]), (MARK_MUNI, v["muni"])) if on)
        prov = provs.get(c["code"]) or ""
        src = f' <a class="rk-src" href="{_esc(_enc_url(v["url"]))}" target="_blank" rel="noopener noreferrer">来源</a>' if v.get("url") else ""
        rows.append(f'<tr data-prov="{_esc(prov)}" data-name="{_esc(c["name"])}"><td class="rk-n">{r["rank"]}</td>'
                    f'<th scope="row" class="rk-city">{city_link(c)}<small>{_esc(prov)}</small></th>'
                    f'<td class="rk-v">{_esc(_fmt(m, v["value"]))}{mk} <small>{_esc(m["unit"])}</small></td><td class="rk-y">{v["year"]}{src}</td></tr>')
    foot = "".join(f'<p class="muted">{note}</p>' for mark, note in ((MARK_PRELIM, NOTE_PRELIM), (MARK_SCOPE, NOTE_SCOPE), (MARK_MUNI, NOTE_MUNI)) if mark in marks)
    table = ('<div class="cv-qx-scroll rk-scroll"><table class="cv-qx-t rk-t"><thead><tr><th scope="col">名次</th><th scope="col">城市</th>'
             f'<th scope="col">数值</th><th scope="col">年份</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>') if rows else \
        '<p class="cp-note">没有可排名的城市。</p>'
    zero = ""
    if t["zeros"]:
        zero = (f'<p class="rk-zero">其余 {len(t["zeros"])} 个城市为 0（名单全国完整，没有建设高校的城市是真正的 0），并列第 {t["rank_zero"]}，不逐个列出。</p>')
    names = "、".join(city_link(c) for c in t["nodata"])
    nodata = (f'<details class="rk-none"><summary>无数据的 {len(t["nodata"])} 个城市</summary><p class="muted">{_esc(none_why)}</p><p>{names}</p></details>'
              if t["nodata"] else "")
    return (f'    <section class="cp-sec" id="{anchor}"><h2>{_esc(heading)}</h2>\n'
            f'      <p class="rk-count">{_esc(counts_sentence(t, total, m))}</p>\n      <p class="muted">{intro}</p>\n'
            f'      {table}\n      {foot}{zero}\n      {nodata}</section>\n')


def checked_date(codes) -> str | None:
    """The oldest 最近核对 date among `codes` (a ranking's cities), only when every one has a date; else None."""
    from . import city_checked as cc

    return cc.oldest(codes, cc.effective())


def marks_html(*tables) -> str:
    """The ＊ † ‡ notes of the marks that occur in `tables`, the footer's exact words, near the top of the page."""
    on = {mk for t in tables if t for r in t["rows"] for mk, flag in ((MARK_PRELIM, r["cell"]["prelim"]), (MARK_SCOPE, r["cell"]["scope"]), (MARK_MUNI, r["cell"]["muni"])) if flag}
    notes = [note for mk, note in ((MARK_PRELIM, NOTE_PRELIM), (MARK_SCOPE, NOTE_SCOPE), (MARK_MUNI, NOTE_MUNI)) if mk in on]
    return f'    <div class="rk-marks">{"".join(f"<p>{n}</p>" for n in notes)}</div>\n' if notes else ""


def filter_bar(t: dict, provs: dict) -> str:
    """The sticky filter bar: a province <select> and a city search box. Hidden until js/rankFilter.js shows it, so a page without
    script has no dead control (the tables are complete either way)."""
    names = sorted({provs.get(r["city"]["code"]) or "" for r in t["rows"]} - {""})
    opts = "".join(f'<option value="{_esc(n)}">{_esc(n)}</option>' for n in names)
    return ('    <div class="rk-bar" id="rk-bar" hidden>\n'
            f'      <label>省份<select id="rk-prov"><option value="">全部省份</option>{opts}</select></label>\n'
            '      <label>城市<input id="rk-find" type="search" placeholder="搜索城市" autocomplete="off"></label>\n'
            '      <span id="rk-status" class="rk-status" role="status" aria-live="polite"></span>\n    </div>\n')


def checked_line(codes) -> str:
    date = checked_date(codes)
    return f'    <p class="cp-checked">最近核对 {date}（本榜各市中最早的一次核对）</p>\n' if date else ""


def measure_page(slug: str, tables: dict, provs: dict, cities: list[dict], origin: str) -> str:
    total = len(cities)
    t, m = tables[slug], tables[slug]["measure"]
    latest, same = t[VIEW_LATEST], t[VIEW_SAME]
    title = f"{m['name']}排行"
    desc = f"{m['name']}：{counts_sentence(latest, total, m)}每行注明数据年份；各市年份不同，不能严格比较。"
    go = f"/#lens={m['lens']}" if m["lens"] else "/"
    go_text = f"打开地图，查看{m['name']}" if m["lens"] else "打开地图"
    if m["kind"] == "econ":
        years = _years_text(latest)
        note = (f"各市的年份不同（{years}），数字不能严格比较：每行都注明它自己的年份。每个城市取这项数字最新的一年；"
                f"某项数字没有印在最新的公报里时，取更早年份印出的那一年。想要严格同年的比较，看下面的 {BASE_YEAR} 年同年表（{BASE_YEAR} 年是数字最全的一年）。")
        jump = f'<p class="cp-links rk-jump"><a class="cp-btn cp-ghost" href="#latest">各市最新数字</a><a class="cp-btn cp-ghost" href="#y{BASE_YEAR}">{BASE_YEAR} 年同年表</a></p>'
    elif m["kind"] == "census":
        note = "全部是 2020 年第七次人口普查的同一年数字，可以直接比较。没有普查分市数字的城市不排名（不用估计数）。"
        jump = ""
    elif m["kind"] == "urban":
        note = f"全部是 {urban.YEAR} 年的同一份官方表，可以直接比较。{URBAN_NOTE[slug]}"
        jump = ""
    else:
        note = f"这是 {syl.YEAR} 年的一份名单，同一年，可以直接比较。名单只含内地高校，港澳台的城市无数据，不是 0。{syl.description_tail(cities)}"
        jump = ""
    body = _table_html(latest, m, provs, "各市最新数字" if m["kind"] == "econ" else f"{m['name']}排行", "latest",
                       "各市取自己最新的年份，年份见每行。" if m["kind"] == "econ" else "按数值从大到小，数值相同的并列同一名次。",
                       total, _none_why(m, VIEW_LATEST))
    if same:
        body += _table_html(same, m, provs, f"{BASE_YEAR} 年同年表", f"y{BASE_YEAR}",
                            f"每个城市都取 {BASE_YEAR} 年的记录，同一年，可以直接比较；没有 {BASE_YEAR} 年记录的城市不在表内。", total, _none_why(m, VIEW_SAME))
    compare = f'<p class="cp-links"><a class="cp-btn cp-ghost" href="{COMPARE_PATH}">{COMPARE_LINK_TEXT}</a></p>\n    ' if slug == "gdp" else ""
    cite_date = checked_date([r["city"]["code"] for r in latest["rows"]]) if m["kind"] == "econ" else None
    cite = how_to_cite_html(f"{title} · {SITE_NAME}", re.sub(r"<[^>]+>", "", m["source"]) + (MUNI_SOURCE if m.get("muni_gdp") else ""), cite_date)
    return (_head(title, desc, origin, f"/rank/{slug}/") + f"""<body class="cp rk">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{SITE_NAME}</a><a class="cp-all" href="/rank/">全部排行</a><a class="cp-all" href="/c/">全部城市</a></p>
      <h1>{_esc(title)}</h1>
    </header>
{filter_bar(latest, provs)}
    <p class="cp-desc">{_esc(counts_sentence(latest, total, m))}</p>
{checked_line([r["city"]["code"] for r in latest["rows"]]) if m["kind"] == "econ" else ""}    <p class="cp-note rk-years">{_esc(note)}</p>
{marks_html(latest, same)}    <p class="cp-links"><a class="cp-btn" href="{_esc(go)}">{_esc(go_text)}</a><a class="cp-btn cp-ghost" href="/">全国地图</a></p>
    {jump}
    {compare}<main id="rank">
{body}    </main>
{cite}    <footer class="cp-foot2"><p>数据来源：{source_html(m)}。</p><p>{_esc(FOOT_LINE)}</p><p>{_esc(PRIVACY_LINE)}</p></footer>
  </div>
  <script src="/js/rankFilter.js" defer></script>
</body>
</html>
""")


def _none_why(m: dict, view: str) -> str:
    if m["kind"] == "econ":
        return ("没有这项数字的城市不排名，也不记为 0。" if view == VIEW_LATEST else
                f"这些城市没有 {BASE_YEAR} 年的这项数字（不排名，也不记为 0）；直辖市只有国家统计局分省数字，年份是它自己的最新年。")
    if m["kind"] == "census":
        return "这些城市没有 2020 年普查的分市常住人口（只有估计数，或什么都没有）：估计数不用，不排名。"
    if m["kind"] == "urban":
        return "这些城市没有这项官方数字（不在这张表里，或这一格是空的）：不排名，也不记为 0。"
    return "港澳台的城市在这份名单之外，没有这项数字，不是 0。"


def index_page(tables: dict, total: int, origin: str) -> str:
    desc = f"{len(MEASURES)} 项城市排行：每个数字都注明出处和年份，没有的数字不排名。"
    lis = []
    for m in MEASURES:
        t = tables[m["slug"]][VIEW_LATEST]
        yrs = sorted({r["cell"]["year"] for r in t["rows"]} | ({syl.YEAR} if t["zeros"] else set()))
        years = (f"{yrs[0]}–{yrs[-1]} 年，各市取自己最新的年份" if len(yrs) > 1 else f"{yrs[0]} 年，同一年") if yrs else ""
        same = f"；另有 {BASE_YEAR} 年同年表" if tables[m["slug"]][VIEW_SAME] else ""
        lis.append(f'<li><a class="rk-card" href="/rank/{m["slug"]}/"><b>{_esc(m["name"])}</b>'
                   f'<span>{_esc(counts_sentence(t, total, m).split("（")[0])}</span><span>{_esc(years + same)}</span></a></li>')
    return (_head(INDEX_TITLE, desc, origin, "/rank/") + f"""<body class="cp rk">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{SITE_NAME}</a><a class="cp-all" href="/c/">全部城市</a><a class="cp-all" href="/updates/">更新记录</a></p>
      <h1>{INDEX_TITLE}</h1>
    </header>
    <p class="cp-desc">{_esc(desc)}</p>
    <p class="cp-note rk-years">不同城市的数字来自不同年份（2023、2024、2025 年），不能严格比较：每个排行的每一行都注明年份，经济数字另有 {BASE_YEAR} 年同年表。没有数字的城市不排名，也不记为 0。</p>
    <p class="cp-links"><a class="cp-btn" href="/">打开地图</a><a class="cp-btn cp-ghost" href="/c/">全部城市</a></p>
    <main id="ranks"><ul class="rk-index">{"".join(lis)}</ul></main>
    <footer class="cp-foot2"><p>{_esc(FOOT_LINE)}</p><p>{_esc(PRIVACY_LINE)}</p></footer>
  </div>
</body>
</html>
""")


# ---------------------------------------------------------------- build and check

def _inputs(web_data: Path):
    cities = json.loads((web_data / "cities.json").read_text(encoding="utf-8"))
    states = _states_by_abbr(web_data)
    provs = {c["code"]: province_label(c, states) for c in cities if CODE.match(str(c.get("code") or ""))}
    return cities, provs


def build_pages(cities: list[dict], provs: dict, origin: str, rank_dir: Path) -> dict:
    """Write rank_dir/index.html and rank_dir/<slug>/index.html; returns the tables."""
    tables = build_tables(cities)
    rank_dir.mkdir(parents=True, exist_ok=True)
    (rank_dir / "index.html").write_text(index_page(tables, len(cities), origin), encoding="utf-8")
    for m in MEASURES:
        d = rank_dir / m["slug"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(measure_page(m["slug"], tables, provs, cities, origin), encoding="utf-8")
    return tables


def build(web_data: Path = WEB_DATA, web: Path | None = None, origin: str | None = None) -> int:
    web = web or web_data.parent
    origin = origin or site_origin(web / "index.html")
    cities, provs = _inputs(web_data)
    rank_dir = web / "rank"
    tables = build_pages(cities, provs, origin, rank_dir)
    keep = {m["slug"] for m in MEASURES}
    for old in sorted(rank_dir.iterdir()):  # a measure that is gone leaves no stale page
        if old.is_dir() and old.name not in keep and (old / "index.html").is_file():
            (old / "index.html").unlink()
            old.rmdir()
    print(f"    {len(MEASURES)} rankings and an index in web/rank/: " +
          ", ".join(f"{m['name']} {tables[m['slug']][VIEW_LATEST]['n_data']}" for m in MEASURES))
    return len(MEASURES)


def forbidden_in(text: str) -> list[str]:
    low = text.lower()
    return [f for f in FORBIDDEN if f.lower() in low]


def check(web_dir: Path) -> list[tuple[str, str]]:
    """Every measure has a page and the index lists it; each page is noindex, carries the privacy line, the counts sentence
    (which adds up to the cities of the map), the years note and no forbidden string; every /c/ link has a city page; a
    missing web/rank/ is a NOTE."""
    cities_path = web_dir / "cities.json"
    web = web_dir.parent
    rank_dir = web / "rank"
    if not cities_path.exists():
        return [("NOTE", "cities.json missing: no rankings to check")]
    if not rank_dir.is_dir():
        return [("NOTE", "web/rank/ not built yet (pipeline build rankings): no rankings to check")]
    cities, provs = _inputs(web_dir)
    tables = build_tables(cities)
    bad: list[str] = []
    pages = [(rank_dir / "index.html", "index")] + [(rank_dir / m["slug"] / "index.html", m["slug"]) for m in MEASURES]
    for path, name in pages:
        if not path.is_file():
            bad.append(f"{name}: no page")
            continue
        text = path.read_text(encoding="utf-8")
        for prob in page_problems(text):
            bad.append(f"{name}: {prob}")
        for f in forbidden_in(text):
            bad.append(f"{name}: carries {f!r}")
        for code in set(re.findall(r'href="/c/(\d{6})/"', text)):
            if not (web / "c" / code / "index.html").is_file():
                bad.append(f"{name}: links to /c/{code}/, which has no page")
        if name == "index":
            for m in MEASURES:
                if f'href="/rank/{m["slug"]}/"' not in text:
                    bad.append(f"index: does not list {m['slug']}")
            continue
        t = tables[name][VIEW_LATEST]
        if counts_sentence(t, len(cities), tables[name]["measure"]) not in text:
            bad.append(f"{name}: the counts sentence is not the data's")
        if len(t["rows"]) + len(t["zeros"]) + len(t["nodata"]) != len(cities):
            bad.append(f"{name}: ranked + zero + no-data cities do not add up to the {len(cities)} cities of the map")
        if text.count('<td class="rk-n">') != len(t["rows"]) + (len(tables[name][VIEW_SAME]["rows"]) if tables[name][VIEW_SAME] else 0):
            bad.append(f"{name}: the number of table rows is not the data's")
        if "不能严格比较" not in text and tables[name]["measure"]["kind"] == "econ":
            bad.append(f"{name}: no note that the years differ")
    if bad:
        return [("FAIL", f"{len(bad)} problem(s): " + "; ".join(bad[:6]) + (" ..." if len(bad) > 6 else ""))]
    return [("PASS", f"{len(MEASURES)} rankings and an index: counts add up to the {len(cities)} cities, noindex, years noted, "
                     f"every /c/ link has a page, no forbidden string")]
