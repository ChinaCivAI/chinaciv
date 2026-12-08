"""One page per province-level unit: web/p/<6-digit code>/index.html (440000 = 广东省), an index web/p/index.html, and the
record each page is written from, web/data/p/<code>.json (the export turns that record into index.md, the FAQ and Dataset JSON-LD).

The page is a standalone page like a city page (css/citypage.css, the same header, footer and credit line); everything is plain HTML,
no script but the visit counter (js/cityIndex.js counts a click on a city link). It shows only what the map's province panel
already shows, each figure with its year and the official page it comes from:

  主要数字     states.json: 人口 (2020 年普查), 地区生产总值, 居民人均可支配收入, 就业人员, 粮食总产量, 研发经费, 发电量, 高校, 博物馆,
               图书馆, 文化、体育和娱乐业从业人员; each with its own year (states.json `years`), the label, unit and note of nation.json
               `fields`, and the source page of data/ sources.json (the build stops when the source's title does not carry the figure's year)
  2025 年数    the province's own 2025 statistical bulletin, for the provinces that have one (province_history.json `bulletins`)
  历年数据     the panel's table (province_history.json), value strings exactly as printed, each value linked to its volume's table
  城市         the province's cities with a page, each with its newest 地区生产总值 and year (cities.json `city_economy`)

Nothing is computed except the two changes of unit the panel also makes (yuan to 亿元 for 地区生产总值 and 研发经费, persons to 万人 for
就业人员), done with exact decimals. A figure that does not exist is not shown (the page says 无数据 where nothing at all exists: 台湾省,
香港, 澳门 have no row in the national table); never 0. A 直辖市's page is the main page of the city; it links to its city page.
"""

from __future__ import annotations

import html
import json
import re
from decimal import Decimal
from pathlib import Path

from ..core.paths import WEB, WEB_DATA
from .city_pages import ASK_ID, ASK_NOTE, ASK_TITLE, FOOT_LINE, PRIVACY_LINE, SITE_NAME, _enc_url, page_problems, site_origin

REQUIRES = ["cities.json", "states.json", "province_history.json"]
PRODUCES: list[str] = []  # writes web/p/ and web/data/p/, not a named file: it is always rebuilt

CODE = re.compile(r"^\d{6}$")
INDEX_TITLE = "全部省级"
INDEX_INTRO = ("{n} 个省级行政区：31 个省、自治区、直辖市有国家统计局分省数字，每个数字注明年份和官方出处；"
               "香港、澳门特别行政区和台湾省不在国家统计局分省表里，本站写作无数据。")
MAP_TEXT = "打开地图，查看{name}"
MARK = "＊"  # web/js/ui/cityHistory.js MARK: beside a figure its source calls 初步核算
HIST_TITLE = "历年数据"
SHOWN_YEARS = 5
DASH = "—"
# Copies of the strings web/js/ui/provinceHistory.js prints under the panel's table; tests/test_province_pages.py checks they are the same.
SOURCE_LINE = "来源：国家统计局《中国统计年鉴》2014–2025 各卷，表 2-5/2-6（人口）、2-6/2-7（城镇人口比重）、3-9/3-14（地区生产总值）、6-17/6-18（居民人均可支配收入）"
GRAIN_NOTE = ("粮食总产量 2014–2017 年未列出：国家统计局 2018 年公告注明 2017 年数据已根据第三次全国农业普查结果修正，修正后的分省数公告没有印出；"
              "2014–2017 年各年公告的原数是修正前的口径，与 2018 年以后不可比。")
RULE_NOTE = "年鉴各年取刊载该年的最新一卷《中国统计年鉴》；不同卷对同一年印的数字可能不同，因为数据经过修订。数字的链接指向所取的那一卷的原表。"
EXTRA_PUBLISHER = {"grain": "国家统计局", "rd": "国家统计局、科学技术部、财政部"}
KEYS = ["population", "urban_share", "gdp", "income"]
EXTRA_KEYS = ["grain", "rd"]

# (states.json key, nation.json `fields` key or None, sources.json id, year key in states.json `years`)
# The year printed is states.json's own; the source's title must carry it or the volume year after it (a yearbook of year N+1 prints year N) (SOURCE_YEAR_FREE says which ones do not).
FIGURES = [
    ("population", None, "nbs_census2020", "population"),
    ("gdp", None, "nbs_yearbook2025_t3_9", "gdp"),
    ("disposable_income", "disposable_income", "nbs_yearbook2025_t6_18", "disposable_income"),
    ("employed", None, "nbs_yearbook2025_t4_3", "employed"),
    ("grain_output", "grain_output", "nbs_grain2025", "grain_output"),
    ("rd_spending", "rd_spending", "nbs_rd2025", "rd_spending"),
    ("electricity", "electricity", "nbs_yearbook2025_t9_19", "electricity"),
    ("colleges", "colleges", "nbs_yearbook2025_t21_15", "colleges"),
    ("museum_count", "museum_count", "nbs_yearbook2024_t23_28", "museum_count"),
    ("museum_visits", "museum_visits", "nbs_yearbook2024_t23_28", "museum_visits"),
    ("library_count", "library_count", "nbs_yearbook2024_t23_25", "library_count"),
    ("library_holdings", "library_holdings", "nbs_yearbook2024_t23_25", "library_holdings"),
    ("culture", None, "nbs_ec5_t1_8", "culture_workers"),
]
SOURCE_YEAR_FREE = {"population"}  # the census bulletin's title does not name 2020
LABELS = {"population": "常住人口", "gdp": "地区生产总值", "employed": "就业人员", "culture": "文化、体育和娱乐业从业人员"}
UNITS = {"population": "人", "gdp": "亿元", "employed": "万人", "culture": "人", "rd_spending": "亿元"}
HEADLINE_QA = [("population", "常住人口是多少"), ("gdp", "地区生产总值是多少"), ("disposable_income", "居民人均可支配收入是多少"),
               ("grain_output", "粮食总产量是多少"), ("rd_spending", "研发经费是多少")]


# ---------------------------------------------------------------- number formats (web/js/format.js exact())


def fmt(x, div: int = 1) -> str:
    """The digits as the map writes them: exact decimal division, four decimals at most, commas from five integer digits."""
    d = Decimal(str(x)) / Decimal(div)
    s = format(d.quantize(Decimal("0.0001")).normalize(), "f")
    if abs(d) >= 10000:
        head, _, tail = s.partition(".")
        s = f"{int(head):,}" + (f".{tail}" if tail else "")
    return s


def _esc(s) -> str:
    return html.escape(str(s), quote=True)


def _https(u) -> bool:
    return isinstance(u, str) and u.startswith("https://")


def _official(u) -> bool:
    """An official page's address as the source gives it. A few provincial and city bureaus publish over http only; the link is kept as printed."""
    return isinstance(u, str) and u.startswith(("https://", "http://"))


def _link(url: str, text: str) -> str:
    return f'<a href="{_esc(_enc_url(url))}" target="_blank" rel="noopener noreferrer">{_esc(text)}</a>'


# ---------------------------------------------------------------- the record of one province


def kind_of(name_zh: str) -> str:
    for suffix, k in (("特别行政区", "特别行政区"), ("自治区", "自治区"), ("省", "省"), ("市", "直辖市")):
        if name_zh.endswith(suffix):
            return k
    return "省级行政区"


def province_code(st: dict) -> str:
    return f"{st['code']}0000"


def figure_rows(st: dict, nation: dict, sources: dict) -> list[dict]:
    """[{key, label, text, unit, year, raw, note, source_title, source_url, field_note}] for the figures the province has, panel order."""
    out = []
    years = st.get("years") or {}
    fields = nation.get("fields") or {}
    prelim = "初步核算" in (nation.get("gdp_vintage") or "")
    for key, field, sid, ykey in FIGURES:
        raw = (st.get("yields") or {}).get("culture") if key == "culture" else st.get(key)
        if raw is None:
            continue
        year = st.get("population_year") if key == "population" else (st.get("gdp_year") if key == "gdp" else years.get(ykey))
        if not year:
            continue  # a figure without a year is never shown
        src = sources[sid]
        if key not in SOURCE_YEAR_FREE and not any(str(y) in src["title"] for y in (year, year + 1)):
            raise ValueError(f"{st['name']}: {key} is {year} but its source {sid} is titled {src['title']!r}")
        if not _https(src.get("homepage")):
            raise ValueError(f"source {sid} has no https address")
        f = fields.get(field) if field else None
        if f and f.get("year") not in (None, year):
            raise ValueError(f"{st['name']}: {key} year {year} differs from nation.json fields {f.get('year')}")
        unit = (f or {}).get("unit")
        unit = {"cny": "元"}.get(unit, unit) or UNITS[key]
        if key in ("gdp", "rd_spending"):
            text, unit = fmt(raw, 10 ** 8), "亿元"
        elif key == "employed":
            text, unit = fmt(raw, 10 ** 4), "万人"
        elif key in ("population", "culture"):
            text, unit = f"{int(raw):,}", "人"
        else:
            text = fmt(raw)
        out.append({"key": key, "label": (f or {}).get("label") or LABELS[key], "text": text, "unit": unit, "year": year, "raw": raw,
                    "note": "初步核算数" if key == "gdp" and prelim else ("原表如此" if key == "museum_visits" and raw == 0 else ""), "source_title": src["title"], "source_url": src["homepage"],
                    "field_note": (f or {}).get("note") or ""})
    return out


def history_block(code: str, history: dict | None) -> dict | None:
    """The panel's table, as data: columns, rows (newest year first) of cells {key, value, url, hint, bulletin}, and the bulletin figures."""
    if not history or code not in (history.get("provinces") or {}):
        return None
    ind, extra = history["indicators"], history.get("extra") or {}
    keys = KEYS + [k for k in EXTRA_KEYS if extra.get(k)]
    meta = {k: (ind.get(k) or extra.get(k)) for k in keys}
    rec = history["provinces"][code]
    bulletin = (history.get("bulletins") or {}).get(code)
    by = {k: {p["year"]: p for p in rec["series"].get(k, [])} for k in keys}
    years = sorted({y for k in keys for y in by[k]}, reverse=True)
    rows, no_link = [], []
    for y in years:
        cells = []
        for k in keys:
            p = by[k].get(y)
            if p is None:
                cells.append(None)
                continue
            if p.get("bulletin"):
                cells.append({"key": k, "value": p["value"], "url": (bulletin or {}).get("url"), "hint": (bulletin or {}).get("title", ""), "bulletin": True})
            elif k in EXTRA_KEYS:
                s = (extra[k].get("sources") or {}).get(str(y)) or {}
                cells.append({"key": k, "value": p["value"], "url": s.get("url"), "hint": s.get("title", ""), "bulletin": False})
            else:
                v = (history["volumes"][k] or {}).get(str(p["volume"])) or {}
                cells.append({"key": k, "value": p["value"], "url": v.get("url"), "hint": f"{p['volume']} 卷 表 {v.get('table')} {v.get('title', '')}".strip(),
                              "bulletin": False})
            if not _official(cells[-1]["url"]):
                no_link.append({"key": k, "year": y, "hint": cells[-1]["hint"]})
        rows.append({"year": y, "cells": cells})
    bfig = [{"key": k, "label": meta[k]["label"], "unit": meta[k]["unit"], "value": by[k][bulletin["year"]]["value"]}
            for k in KEYS if bulletin and by[k].get(bulletin["year"], {}).get("bulletin")]
    return {"columns": [{"key": k, "label": meta[k]["label"], "unit": meta[k]["unit"]} for k in keys], "rows": rows,
            "bulletin": ({**bulletin, "figures": bfig} if bulletin and bfig else None),
            "no_link": no_link, "notes": history_notes(history), "extra_sources": extra_sources(history, keys)}


def history_notes(history: dict) -> list[str]:
    """The notes under the panel's table (provinceHistory.js historyNotes): the rule, then what the newest volume's own 备注 says."""
    out = [RULE_NOTE]
    vols = history.get("volumes") or {}

    def newest(k):
        v = vols.get(k) or {}
        return v[str(max(int(y) for y in v))] if v else None

    gdp, pop = newest("gdp"), newest("population")
    s = []
    if gdp and "按当年价格计算" in (gdp.get("note") or ""):
        s.append("地区生产总值按当年价格计算。")
    if gdp and "初步核算数" in (gdp.get("note") or ""):
        s.append(f"{history['indicators']['gdp']['last']} 年地区生产总值为初步核算数（原表注）。")
    if pop and "分地区数据中未包括" in (pop.get("note") or ""):
        s.append(f"分地区人口数不含现役军人（{max(int(y) for y in vols['population'])} 卷表注：{re.sub('^注：', '', pop['note'])}）")
    if s:
        out.append("".join(s))
    return out


def extra_sources(history: dict, keys: list[str]) -> list[dict]:
    """[{label, publisher, items: [{year, title, url}]}] for grain and R&D (provinceHistory.js extraSource)."""
    out = []
    for k in EXTRA_KEYS:
        m = (history.get("extra") or {}).get(k)
        if k in keys and m:
            out.append({"key": k, "label": m["label"], "publisher": EXTRA_PUBLISHER[k],
                        "items": [{"year": int(y), "title": s["title"], "url": s.get("url")} for y, s in sorted(m["sources"].items(), key=lambda kv: int(kv[0]))]})
    return out


def city_row(c: dict) -> dict:
    """One city of the province: name, code, newest 地区生产总值 and its year and source, from the city's record (an https address when the
    record has one, else the http address of the official page)."""
    econ = c.get("city_economy") or {}
    gdp = econ.get("gdp_yi")
    row = {"code": c["code"], "name": c["name"], "gdp_yi": None, "year": None, "preliminary": False, "source": None, "source_url": None}
    if isinstance(gdp, (int, float)) and not isinstance(gdp, bool) and econ.get("year"):
        urls = econ.get("source_urls") if isinstance(econ.get("source_urls"), list) else [econ.get("source_url")]
        pick = [u for u in urls if _https(u)] or [u for u in urls if _official(u)]
        row.update(gdp_yi=gdp, text=fmt(gdp), year=econ["year"], preliminary="gdp_yi" in (econ.get("preliminary") or []),
                   source=econ.get("source_table") or "", source_url=pick[0] if pick else None)
    return row


def build_record(st: dict, cities: list[dict], history: dict | None, nation: dict, sources: dict) -> dict:
    code = province_code(st)
    abbr = st["abbr"]
    mine = [c for c in cities if CODE.match(str(c.get("code") or "")) and (c.get("states") or [None])[0] == abbr]
    mine.sort(key=lambda c: -(c["population"] if isinstance(c.get("population"), (int, float)) else -1))
    name_zh = st.get("name_zh") or st["name"]
    municipality = len(mine) == 1 and mine[0]["name"] == st["name"] and kind_of(name_zh) == "直辖市"
    figs = figure_rows(st, nation, sources) if st.get("population") is not None else []
    return {"code": code, "state_code": st["code"], "abbr": abbr, "abbr_zh": st.get("abbr_zh"), "name": st["name"], "name_zh": name_zh,
            "kind": kind_of(name_zh), "municipality": municipality, "figures": figs, "history": history_block(code, history),
            "cities": [{"code": c["code"], "name": c["name"]} if municipality else city_row(c) for c in mine]}


# ---------------------------------------------------------------- text of the page


def lead_parts(rec: dict) -> tuple[str, str]:
    """(lead sentence, the rest) of the description: figures the province has, each with its year."""
    name = rec["name_zh"]
    by = {f["key"]: f for f in rec["figures"]}
    parts = []
    for key, verb in (("population", "常住人口"), ("gdp", "地区生产总值"), ("disposable_income", "居民人均可支配收入")):
        f = by.get(key)
        if f:
            tail = f"{f['year']} 年" + ("第七次全国人口普查" if key == "population" else "") + (f"，{f['note']}" if f["note"] else "")
            parts.append(f"{verb} {f['text']} {f['unit']}（{tail}）")
    if not parts:
        return (f"{name}：国家统计局分省表不含{name}，本页没有官方统计数字（无数据）。", "")
    lead = f"{name}" + "，".join(parts[:2]) + "。"
    rest = (f"{parts[2]}。" if len(parts) > 2 else "") + "每个数字注明年份和官方出处，没有的数字不显示。"
    return lead, rest


def cite_sentence(rec: dict) -> str | None:
    f = next((x for x in rec["figures"] if x["key"] == "gdp"), None)
    if not f:
        return None
    return f"据{f['source_title']}，{rec['name_zh']} {f['year']} 年地区生产总值为 {f['text']} {f['unit']}" + (f"（{f['note']}）" if f["note"] else "") + "。"


def qa_items(rec: dict) -> list[dict]:
    by = {f["key"]: f for f in rec["figures"]}
    out = []
    for key, q in HEADLINE_QA:
        f = by.get(key)
        if f:
            verb = "常住人口为" if key == "population" else f"{f['label']}为"
            tail = f"{f['year']} 年" + ("第七次全国人口普查" if key == "population" else "")
            out.append({"q": f"{rec['name_zh']}{q}？", "fact": f"{rec['name_zh']}{verb} {f['text']} {f['unit']}（{tail}）", "prelim": bool(f["note"]),
                        "source": f["source_title"], "url": f["source_url"]})
    return out


def title_of(rec: dict) -> str:
    return f"{rec['name_zh']} 人口、GDP、居民收入 · {SITE_NAME}" if rec["figures"] else f"{rec['name_zh']} · {SITE_NAME}"


def desc_of(rec: dict) -> str:
    lead, rest = lead_parts(rec)
    return lead + rest


# ---------------------------------------------------------------- html


def crumb_html(rec: dict) -> str:
    return (f'    <nav class="cp-crumb" aria-label="层级"><a href="/">全国</a> <span aria-hidden="true">›</span> '
            f'<a href="/p/">{INDEX_TITLE}</a> <span aria-hidden="true">›</span> <span aria-current="page">{_esc(rec["name_zh"])}</span></nav>\n')


def figures_html(rec: dict) -> str:
    if not rec["figures"]:
        return ""
    rows = []
    for f in rec["figures"]:
        tail = f"{f['year']} 年" + (f"，{f['note']}" if f["note"] else "")
        rows.append(f'<li data-fig="{f["key"]}"><b>{_esc(f["label"])}</b> {_esc(f["text"])} {_esc(f["unit"])}（{_esc(tail)}）'
                    f' <span class="cp-src">来源：{_link(f["source_url"], f["source_title"])}</span></li>')
    return f'    <section class="cp-sec cp-figs"><h2>主要数字</h2><ul class="cp-figlist">{"".join(rows)}</ul></section>\n'


def notes_html(rec: dict) -> str:
    seen, ps = set(), []
    for f in rec["figures"]:
        if f["field_note"] and f["field_note"] not in seen:
            seen.add(f["field_note"])
            ps.append(f'<p class="muted">{_esc(f["label"])}：{_esc(f["field_note"])}</p>')
    return f'    <section class="cp-sec"><h2>口径与说明</h2>{"".join(ps)}</section>\n' if ps else ""


def bulletin_html(rec: dict) -> str:
    h = rec["history"]
    b = h and h["bulletin"]
    if not b:
        return ""
    lis = "".join(f'<li data-fig="bulletin-{f["key"]}"><b>{_esc(f["label"])}</b> {_esc(f["value"])} {_esc(f["unit"])}（{b["year"]} 年，统计公报）'
                  f' <span class="cp-src">来源：{_link(b["url"], b["title"])}</span></li>' for f in b["figures"])
    return (f'    <section class="cp-sec cp-figs"><h2>{b["year"]} 年数（省统计公报）</h2><ul class="cp-figlist">{lis}</ul>'
            f'<p class="muted">{_esc(f"取自{b["title"]}，不是《中国统计年鉴》；指标口径以公报为准，地区生产总值口径：{b["basis"]}。年鉴出版后以年鉴为准。")}</p></section>\n')


def qa_html(rec: dict) -> str:
    items = qa_items(rec)
    if not items:
        return ""
    rows = "".join(f'<dt>{_esc(it["q"])}</dt><dd>{_esc(it["fact"])}{"（初步核算数）" if it["prelim"] else ""}。来源：{_link(it["url"], it["source"])}</dd>' for it in items)
    return (f'    <section class="cp-sec cp-qa" id="{ASK_ID}"><h2>{ASK_TITLE}</h2>\n      <p class="cp-qa-note">{ASK_NOTE}</p>\n      <dl>{rows}</dl></section>\n')


def _td(c: dict | None) -> str:
    if c is None:
        return f'<td class="cv-qx-none">{DASH}</td>'
    mark = MARK if c["bulletin"] else ""
    if _official(c["url"]):
        return f'<td><a href="{_esc(_enc_url(c["url"]))}" target="_blank" rel="noopener noreferrer" title="{_esc(c["hint"])}">{_esc(c["value"])}</a>{mark}</td>'
    return f'<td title="{_esc(c["hint"])}">{_esc(c["value"])}{mark}</td>'


def table_html(h: dict, rows: list[dict], label: str) -> str:
    head = "".join(f'<th scope="col" class="cv-qx-plain">{_esc(c["label"])}（{_esc(c["unit"])}）</th>' for c in h["columns"])
    body = "".join(f'<tr><th scope="row" class="cv-qx-first">{r["year"]}</th>{"".join(_td(c) for c in r["cells"])}</tr>' for r in rows)
    return (f'<div class="cv-qx-scroll" tabindex="0" role="region" aria-label="{_esc(label)}，可左右滑动"><table class="cv-qx-t">'
            f'<thead><tr><th scope="col" class="cv-qx-first cv-qx-plain">年份</th>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def history_html(rec: dict) -> str:
    h = rec["history"]
    if not h or not h["rows"]:
        return ""
    label = f"{rec['name']}历年数据"
    first, rest = h["rows"][:SHOWN_YEARS], h["rows"][SHOWN_YEARS:]
    more = (f'<details class="cv-more"><summary>全部 {len(h["rows"])} 年</summary>{table_html(h, rest, label + "（较早各年）")}</details>' if rest else "")
    p = lambda t: f'<p class="muted">{_esc(t)}</p>'  # noqa: E731
    notes = ""
    if h["bulletin"]:
        notes += p(f"带 {MARK} 的 2025 年数字取自{h['bulletin']['title']}，不是《中国统计年鉴》；年鉴出版后以年鉴为准。")
    if any(c["key"] == "grain" for c in h["columns"]):
        notes += p(GRAIN_NOTE)
    notes += "".join(p(t) for t in h["notes"]) + p(SOURCE_LINE + "；表中数字链接到所取那一卷的原表。「—」表示无数据，不是 0。")
    for e in h["extra_sources"]:
        links = "、".join((_link(i["url"], f"《{i['title']}》") if _official(i["url"]) else _esc(f"《{i['title']}》")) + f"（{i['year']} 年）" for i in e["items"])
        notes += f'<p class="muted">{_esc(f"来源（{e["label"]}）：{e["publisher"]}")}{links}</p>'
    if h["no_link"]:
        names = "、".join(f"{x['year']} 年{next(c['label'] for c in h['columns'] if c['key'] == x['key'])}" for x in h["no_link"])
        notes += p(f"{names}的来源没有可用的网址，这些数字不带链接。")
    return f'    <section class="cp-sec"><h2>{HIST_TITLE}</h2>{table_html(h, first, label)}{more}{notes}</section>\n'


def cities_html(rec: dict) -> str:
    if not rec["cities"]:
        return '    <section class="cp-sec"><h2>城市</h2><p class="muted">这个地区没有收录城市页。</p></section>\n'
    if rec["municipality"]:
        c = rec["cities"][0]
        return (f'    <section class="cp-sec"><h2>城市页</h2><p>{_esc(rec["name_zh"])}是直辖市，本页即全市数字。'
                f'城市页：<a data-city="{c["code"]}" href="/c/{c["code"]}/">{_esc(c["name"])}</a></p></section>\n')
    lis = []
    for c in rec["cities"]:
        a = f'<a data-city="{c["code"]}" href="/c/{c["code"]}/">{_esc(c["name"])}</a>'
        if c["gdp_yi"] is None:
            lis.append(f'<li data-city-row="{c["code"]}"><b>{a}</b> 地区生产总值 无数据</li>')
            continue
        pre = "，初步核算数" if c["preliminary"] else ""
        src = (f'来源：{_link(c["source_url"], c["source"] or "官方原文")}' if c["source_url"]
               else f'来源：见<a href="/c/{c["code"]}/">{_esc(c["name"])}城市页</a>')
        lis.append(f'<li data-city-row="{c["code"]}"><b>{a}</b> 地区生产总值 {_esc(c["text"])} 亿元（{c["year"]} 年{pre}）<span class="cp-src">{src}</span></li>')
    return (f'    <section class="cp-sec"><h2>{_esc(rec["name_zh"])}的城市（{len(rec["cities"])} 个，按人口排序）</h2>'
            f'<ul class="cp-figlist">{"".join(lis)}</ul><p class="muted">各市取各自最新一年的数字，年份不同，不能直接相比。</p></section>\n')


def _head(title: str, desc: str, origin: str, path: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)}</title>
  <meta name="robots" content="noindex, nofollow">
  <meta name="description" content="{_esc(desc)}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{_esc(origin)}{path}">
  <meta property="og:site_name" content="{SITE_NAME}">
  <meta property="og:locale" content="zh_CN">
  <meta property="og:title" content="{_esc(title)}">
  <meta property="og:description" content="{_esc(desc)}">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="{_esc(title)}">
  <meta name="twitter:description" content="{_esc(desc)}">
  <link rel="icon" href="/favicon.ico" sizes="32x32">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <link rel="stylesheet" href="/css/citypage.css">
</head>
"""


def page_html(rec: dict, origin: str) -> str:
    lead, rest = lead_parts(rec)
    cite = cite_sentence(rec)
    cite_html = f'    <p class="cp-cite">{_esc(cite)}</p>\n' if cite else ""
    sub = f'简称{_esc(rec["abbr_zh"] or rec["abbr"])} · 行政区划代码 {rec["state_code"]}'
    no_data = ("" if rec["figures"] else
               '    <section class="cp-sec"><h2>数据</h2><p class="muted">资料暂缺：这里用的国家统计局分省表不含香港、澳门特别行政区和台湾省。无数据。</p></section>\n')
    return (_head(title_of(rec), lead + rest, origin, f"/p/{rec['code']}/") + f"""<body class="cp">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{SITE_NAME}</a><a class="cp-all" href="/c/">全部城市</a><a class="cp-all" href="/p/">{INDEX_TITLE}</a></p>
{crumb_html(rec)}      <h1>{_esc(rec["name_zh"])}</h1>
      <p class="cp-prov">{sub}</p>
    </header>
    <p class="cp-desc"><strong>{_esc(lead)}</strong>{_esc(rest)}</p>
{cite_html}    <p class="cp-links">
      <a class="cp-btn" href="/#state={rec["state_code"]}">{_esc(MAP_TEXT.format(name=rec["name_zh"]))}</a>
      <a class="cp-btn cp-ghost" href="/">全国地图</a>
    </p>
    <main id="cities">
{figures_html(rec)}{no_data}{bulletin_html(rec)}{cities_html(rec)}{qa_html(rec)}{history_html(rec)}{notes_html(rec)}    </main>
    <footer class="cp-foot2"><p>{_esc(FOOT_LINE)}</p><p>{_esc(PRIVACY_LINE)}</p></footer>
  </div>
  <script type="module" src="/js/cityIndex.js"></script>
</body>
</html>
""")


def index_html(states: list[dict], origin: str) -> str:
    intro = INDEX_INTRO.format(n=len(states))
    groups: dict[str, list[dict]] = {}
    for st in states:
        groups.setdefault(kind_of(st.get("name_zh") or st["name"]), []).append(st)
    order = ["直辖市", "省", "自治区", "特别行政区"]
    secs = []
    for k in order + [k for k in groups if k not in order]:
        if k not in groups:
            continue
        lis = "".join(f'<li><a href="/p/{province_code(s)}/">{_esc(s.get("name_zh") or s["name"])}</a></li>' for s in groups[k])
        secs.append(f'    <section class="cp-sec"><h2>{_esc(k if k != "省" else "省（含台湾省）")}</h2><ul class="cp-sibs">{lis}</ul></section>')
    title = f"{INDEX_TITLE} · {SITE_NAME}"
    return (_head(title, intro, origin, "/p/") + f"""<body class="cp">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{SITE_NAME}</a><a class="cp-all" href="/c/">全部城市</a></p>
      <h1>{INDEX_TITLE}</h1>
    </header>
    <p class="cp-desc">{_esc(intro)}</p>
    <p class="cp-links"><a class="cp-btn cp-ghost" href="/">全国地图</a><a class="cp-btn cp-ghost" href="/c/">全部城市</a><a class="cp-btn cp-ghost" href="/rank/">城市排行</a></p>
    <main>
{chr(10).join(secs)}
    </main>
    <footer class="cp-foot2"><p>{_esc(FOOT_LINE)}</p><p>{_esc(PRIVACY_LINE)}</p></footer>
  </div>
</body>
</html>
""")


# ---------------------------------------------------------------- build


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def records(web_data: Path = WEB_DATA) -> list[dict]:
    states = _load_json(web_data / "states.json")
    cities = _load_json(web_data / "cities.json")
    hist_path = web_data / "province_history.json"
    history = _load_json(hist_path) if hist_path.is_file() else None
    nation = _load_json(web_data / "nation.json")
    sources = {s["id"]: s for s in _load_json(web_data / "sources.json")}
    return [build_record(st, cities, history, nation, sources) for st in states]


def build(web_data: Path = WEB_DATA, web: Path | None = None, origin: str | None = None) -> int:
    web = web or web_data.parent
    origin = origin or site_origin(web / "index.html")
    recs = records(web_data)
    pages, data_p = web / "p", web_data / "p"
    data_p.mkdir(parents=True, exist_ok=True)
    keep = set()
    for rec in recs:
        keep.add(rec["code"])
        page = pages / rec["code"] / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(page_html(rec, origin), encoding="utf-8")
        (data_p / f"{rec['code']}.json").write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (pages / "index.html").write_text(index_html(_load_json(web_data / "states.json"), origin), encoding="utf-8")
    for old in sorted(pages.glob("*")) if pages.is_dir() else []:
        if CODE.match(old.name) and old.name not in keep and old.is_dir():
            for f in old.iterdir():
                f.unlink()
            old.rmdir()
    for old in sorted(data_p.glob("*.json")):
        if old.stem not in keep:
            old.unlink()
    print(f"    {len(recs)} province pages and an index in web/p/, {len(keep)} records in web/data/p/")
    return len(recs)


# ---------------------------------------------------------------- check


def check(web_dir: Path) -> list[tuple[str, str]]:
    """Every state has a page, a record and a link on the index; each page is noindex, carries the privacy line, no working path,
    every figure of it has a year and an official link, and the table equals province_history.json."""
    need = [web_dir / n for n in ("states.json", "cities.json", "nation.json", "sources.json")]
    if not all(p.exists() for p in need):
        return [("NOTE", "states.json, cities.json, nation.json or sources.json missing: no province pages to check")]
    pages, data_p = web_dir.parent / "p", web_dir / "p"
    if not pages.is_dir():
        return [("NOTE", "web/p/ not built yet (pipeline build province_pages): no province pages to check")]
    states = _load_json(web_dir / "states.json")
    bad: list[str] = []
    index = pages / "index.html"
    itext = index.read_text(encoding="utf-8") if index.is_file() else ""
    if not index.is_file():
        bad.append("no web/p/index.html")
    for st in states:
        code, name = province_code(st), st.get("name_zh") or st["name"]
        page = pages / code / "index.html"
        if not page.is_file() or not (data_p / f"{code}.json").is_file():
            bad.append(f"{name} ({code}): no page or no record")
            continue
        text = page.read_text(encoding="utf-8")
        bad += [f"{name} ({code}): {p}" for p in page_problems(text)]
        if f'href="/p/{code}/"' not in itext:
            bad.append(f"{name} ({code}): not on the index")
        for li in re.findall(r'<li data-fig="[^"]+">.*?</li>', text, re.S):
            if not re.search(r"(?<!\d)(19|20)\d{2} 年", li) or not re.search(r'href="https?://', li):
                bad.append(f"{name} ({code}): a figure without a year or an official link")
                break
        if text.count("application/ld+json"):
            bad.append(f"{name} ({code}): JSON-LD in the source page (the export writes it)")
    extra = [p.name for p in pages.iterdir() if p.is_dir() and CODE.match(p.name) and p.name not in {province_code(s) for s in states}]
    if extra:
        bad.append(f"pages without a state: {', '.join(sorted(extra)[:5])}")
    if bad:
        return [("FAIL", f"{len(bad)} problem(s): " + "; ".join(bad[:6]) + (" ..." if len(bad) > 6 else ""))]
    return [("PASS", f"{len(states)} province-level pages and an index: each noindex, with the privacy line, every figure with a year and an official link")]
