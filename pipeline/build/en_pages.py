"""English data pages: web/en/index.html, web/en/c/ (index and one page per city) and web/en/rank/ (index and one page per measure).

The owner approved (7 Dec 2026, ruling 36 D2): English data pages generated from the same checked city files; the map and the
home page stay Chinese. Nothing here is new data: every value is read from web/data/c/<code>.json (the city's own record, written
by build/city_pages.py) and web/data/cities.json, and the rankings come from build/rankings.py's tables. A blank is "No data",
never filled in. Nothing is estimated.

Units. The Chinese files hold 亿元 (100 million yuan) and 万人 (10,000 persons). The English pages write them in billion yuan
and million persons by moving the decimal point (÷10 and ÷100, exact `Decimal` arithmetic, no rounding), and each converted
row says what the source published ("published: 13,157.35 × 100 million yuan"); `data-published` on the cell carries the
source's own digits. Yuan and persons are written as they are, with thousands separators.

Names. The English name of a city is its `pinyin_roman` (the official spelling, e.g. Hohhot) when the file has one, else its
toneless pinyin joined and capitalised (an apostrophe before a syllable that starts with a, e or o: Xi'an). Two cities
that would read the same (Fuzhou, Suzhou, Taizhou, Yulin, Yichun) carry their province in a heading. Provinces use `name_en`
of states.json.

Pages are noindex in the source, like the Chinese ones (tools/seo_export.py turns that into index for the public export), carry
canonical, an hreflang pair (en and zh-CN) with x-default pointing at the Chinese page, and JSON-LD naming RoseOcean as creator.
The page loads css/citypage.css and css/en.css and no script.
"""

from __future__ import annotations

import os
import html
import json
import re
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

from ..core.paths import WEB, WEB_DATA
from . import city_checked
from . import rankings as rk
from . import shuangyiliu as syl
from .city_economy import BASE_YEAR
from .city_pages import CODE, municipal_source, site_origin

REQUIRES = ["cities.json", "states.json"]
PRODUCES: list[str] = []  # writes web/en/, not a named file: always rebuilt
RUN_LAST = True  # after city_pages, which writes the data files read here

SITE = "ChinaCiv"
EN = "/en"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
ATTRIBUTION = "ChinaCiv, chinaciv.ai"
LICENCE_LINE = (f'Data compiled by ChinaCiv, <a href="{LICENSE_URL}">CC BY 4.0</a>, chinaciv.ai; '
                "official figures remain their publishers'.")
CREDIT_LINK = "https://roseocean.ai/rose?utm_source=chinaciv&utm_medium=footer"
CREDIT_LINE = (f'Made and kept up to date by <a href="{CREDIT_LINK.replace('&', '&amp;')}">Rosé</a>, RoseOcean\'s AI. Every figure comes from official '
               "statistics with a link to its source. Schematic map, not a surveyed map.")
ORG = {"@type": "Organization", "name": "RoseOcean", "url": "https://roseocean.ai/"}
NO_DATA = "No data"
FORBIDDEN = ("refs/", "/Users/", "incoming/", "qwen", "kimi", "claude", "anthropic", "moonshot", "scratchpad")

NAME_OVERRIDE = {"克孜勒苏柯尔克孜": "Kizilsu Kyrgyz"}  # the one city with no pinyin in cities.json
TYPE_EN = {"地级市": "Prefecture-level city", "自治州": "Autonomous prefecture", "地区": "Prefecture", "直辖市": "Municipality",
           "盟": "League", "特别行政区": "Special administrative region"}
GROUP_SPECIAL = "Municipalities and special administrative regions"
SCOPE_EN = {"以下为伊犁州直数据，不是全州。": "These figures cover only the area administered directly by the Ili prefecture, not the whole prefecture."}

# (key in city_economy, label, unit kind): yi = 100 million yuan, wan = 10,000 persons, yuan = yuan
ECON_ROWS = [
    ("gdp_yi", "GDP", "yi"), ("primary_yi", "Primary industry value added", "yi"), ("secondary_yi", "Secondary industry value added", "yi"),
    ("tertiary_yi", "Tertiary industry value added", "yi"), ("gdp_per_capita_yuan", "GDP per capita", "yuan"),
    ("population_wan", "Resident population at year end", "wan"), ("budget_revenue_yi", "General public budget revenue", "yi"),
    ("fiscal_total_yi", "Total fiscal revenue", "yi"), ("retail_yi", "Total retail sales of consumer goods", "yi"),
    ("income_all_yuan", "Per capita disposable income, all residents", "yuan"),
    ("income_urban_yuan", "Per capita disposable income, urban residents", "yuan"),
    ("income_rural_yuan", "Per capita disposable income, rural residents", "yuan"),
]
UNITS = {"yi": ("100 million yuan", "billion yuan", -1), "wan": ("10,000 persons", "million persons", -2), "yuan": ("yuan", "yuan", 0)}
CENSUS_ROWS = [("age_0_14", "Aged 0-14, share of population", "%"), ("age_15_59", "Aged 15-59, share of population", "%"),
               ("age_60_plus", "Aged 60 and over, share of population", "%"), ("age_65_plus", "Aged 65 and over, share of population", "%"),
               ("urban_share", "Urban population share", "%"), ("college_per_100k", "People with college education or above, per 100,000", ""),
               ("sex_ratio", "Sex ratio (men per 100 women)", "")]
MEASURE_EN = {
    "gdp": "GDP", "gdp-per-capita": "GDP per capita", "population": "Resident population (2020 census)",
    "income-urban": "Urban residents' per capita disposable income", "income-rural": "Rural residents' per capita disposable income",
    "retail": "Total retail sales of consumer goods", "budget-revenue": "General public budget revenue",
    "shuangyiliu": "“Double First-Class” universities",
    "metro-km": "Urban rail transit in operation", "airport-passengers": "Airport passengers",
    "port-cargo": "Port cargo throughput", "park-green": "Park green space per person",
}
MEASURE_UNIT_EN = {"亿元": "billion yuan", "元": "yuan", "人": "persons", "所": "universities", "公里": "km", "人次": "passengers",
                   "万吨": "10,000 tonnes", "平方米": "square metres per person"}
URBAN_SOURCE_EN = {
    "metro-km": "Ministry of Housing and Urban-Rural Development, China Urban Construction Statistical Yearbook 2025 (table 7-1-1, completed lines)",
    "park-green": "Ministry of Housing and Urban-Rural Development, China Urban Construction Statistical Yearbook 2025 (table 1-1-1)",
    "airport-passengers": "Civil Aviation Administration of China, 2025 national civil transport airport production statistics (annex: throughput ranking)",
    "port-cargo": "Ministry of Transport, 2025 port cargo and container throughput",
}
URBAN_NOTE_EN = {
    "metro-km": "The yearbook table lists only cities with rail transit in operation or under construction; a city not listed is not 0 and is not ranked.",
    "park-green": "Figures as printed to two decimals; a city with no figure in the table is not 0 and is not ranked.",
    "airport-passengers": "A city with several airports shows their sum. Airports listed under several cities (Jiayuguan/Jiuquan, Jieyang/Chaoshan) are not split and count for no city, so those cities may show a low figure or none. A city with no transport airport is not 0 and is not ranked.",
    "port-cargo": "A city with several ports shows their sum. Ports listed under several cities (Beibu Gulf Port, Ningbo-Zhoushan Port) are not split and count for no city, so those cities may show a low figure or none. A city not in the table is not 0 and is not ranked.",
}
ECON_SOURCE = "Statistical bulletins of each city and provincial statistical yearbooks (each city page links the original tables)"
MUNI_SOURCE = "; municipalities: National Bureau of Statistics, China Statistical Yearbook 2025, table 3-9 (provincial figures)"
CENSUS_SOURCE = "National Bureau of Statistics, 7th national population census 2020 (resident population by city; census counts only, never estimates)"
SYL_SOURCE = ('Ministry of Education, Ministry of Finance and National Development and Reform Commission, second round of '
              f'"Double First-Class" universities (<a href="{syl.LINK_SYL}" target="_blank" rel="noopener noreferrer">official list</a>); '
              f'Ministry of Education, <a href="{syl.LINK_GXMD}" target="_blank" rel="noopener noreferrer">list of regular higher education institutions</a>. '
              "A school counts for a city only when its location is exactly that city's name, so a few schools are not placed and a city's count can be low")
MARK_PRELIM, MARK_SCOPE, MARK_MUNI = "*", "†", "‡"
NOTE_PRELIM = f"{MARK_PRELIM} The source calls this figure preliminary."
NOTE_SCOPE = f"{MARK_SCOPE} Covers only the area administered directly by the Ili prefecture, not the whole prefecture."
NOTE_MUNI = (f"{MARK_MUNI} Municipalities have no city-level bulletin figure here: the GDP is the National Bureau of Statistics provincial figure "
             "(China Statistical Yearbook 2025, table 3-9); the year is shown on the row.")


# ---------------------------------------------------------------- numbers


def dec(v) -> Decimal:
    """A number of the data files as the exact decimal it is written with (floats through repr, never through binary)."""
    d = Decimal(repr(v)) if isinstance(v, float) else Decimal(str(v))
    if -d.as_tuple().exponent > 6:  # a float artifact, never in the data: keep six places
        d = Decimal(repr(round(v, 6)))
    return d


def plain(d: Decimal) -> str:
    """The digits without exponent or trailing zeros: Decimal('72290.0') -> '72290'."""
    s = format(d.normalize(), "f")
    return s if s != "-0" else "0"


def group(d: Decimal) -> str:
    """plain() with commas in the integer part from four digits: 1315.735 -> '1,315.735'."""
    s = plain(d)
    neg = s.startswith("-")
    ip, _, fp = s.lstrip("-").partition(".")
    ip = f"{int(ip):,}"
    return ("-" if neg else "") + ip + ("." + fp if fp else "")


def convert(d: Decimal, kind: str) -> Decimal:
    """Published unit -> the unit the English pages show (exact: a move of the decimal point)."""
    return d.scaleb(UNITS[kind][2])


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def zh(s) -> str:
    return f'<span lang="zh-CN">{esc(s)}</span>'


def enc_url(u: str) -> str:
    return quote(u, safe="!#$&'()*+,/:;=?@[]~-._")


def urls_of(econ: dict) -> list[str]:
    lst = econ.get("source_urls") if isinstance(econ.get("source_urls"), list) else [econ.get("source_url")]
    return [u for u in lst if isinstance(u, str) and re.match(r"https?://", u)]


def source_html(title, urls) -> str:
    """The source title (a publication's own Chinese title) with its link(s); a second link reads `link 2`."""
    if not title:
        return "–"
    if not urls:
        return zh(title)
    out = f'<a href="{esc(enc_url(urls[0]))}" target="_blank" rel="noopener noreferrer" lang="zh-CN">{esc(title)}</a>'
    for i, u in enumerate(urls[1:], start=2):
        out += f' <a href="{esc(enc_url(u))}" target="_blank" rel="noopener noreferrer">link {i}</a>'
    return out


# ---------------------------------------------------------------- names


def english_name(city: dict) -> str | None:
    """Foshan, Xi'an, Hohhot; None when the file holds no spelling (a few Taiwan cities)."""
    if city.get("name") in NAME_OVERRIDE:
        return NAME_OVERRIDE[city["name"]]
    if city.get("pinyin_roman"):
        return city["pinyin_roman"]
    syl_list = (city.get("pinyin_plain") or "").split()
    if not syl_list:
        return None
    out = syl_list[0]
    for s in syl_list[1:]:
        out += ("'" if s[0] in "aeo" else "") + s
    return out.capitalize()


def label_en(city: dict) -> str:
    """The English name, or the Chinese name in a lang span when there is none (never an invented spelling)."""
    return esc(english_name(city)) if english_name(city) else zh(city["name"])


class Names:
    """English names of the cities and provinces of one build, and which names are shared (Fuzhou x2)."""

    def __init__(self, cities: list[dict], states: dict[str, dict]):
        self.states = states
        self.cities = {c["code"]: c for c in cities if c.get("code")}
        counts: dict[str, int] = {}
        for c in cities:
            if CODE.match(str(c.get("code") or "")) and english_name(c):
                counts[english_name(c)] = counts.get(english_name(c), 0) + 1
        self.shared = {n for n, k in counts.items() if k > 1}

    def province(self, city: dict) -> str | None:
        """Guangdong; None for a municipality or special administrative region (a state with the city's own name)."""
        st = self.states.get((city.get("states") or [None])[0])
        if not st or st.get("name") == city.get("name"):
            return None
        return st.get("name_en")

    def city(self, city: dict) -> str:
        """The heading name: Foshan, or Fuzhou (Fujian) where two cities share a name."""
        n = english_name(city)
        if not n:
            return city["name"]
        prov = self.province(city)
        return f"{n} ({prov})" if n in self.shared and prov else n

    def kind(self, city: dict) -> str:
        t = TYPE_EN.get(city.get("type") or "", "City")
        prov = self.province(city)
        return f"{t} in {prov}" if prov and t != "Municipality" else t

    def link(self, code: str) -> str:
        c = self.cities.get(code)
        if not c:
            return ""
        label = esc(self.city(c)) if english_name(c) else zh(c["name"])
        return f'<a href="{EN}/c/{esc(code)}/">{label}</a>' if CODE.match(code) else label


# ---------------------------------------------------------------- the facts of one city


def city_facts(city: dict, data: dict) -> dict:
    """{rows, census, note, scope}: rows are dicts {key, label, kind, pub, shown, year, prelim, source, urls} in the order of ECON_ROWS,
    with `pub` None where the file holds no value; for a city with no city_economy only the rows that have a value (a municipality's GDP)."""
    econ = data.get("city_economy") or {}
    prelim = set(econ.get("preliminary") or [])
    rows: list[dict] = []
    for key, label, kind in ECON_ROWS:
        v = econ.get(key)
        has = isinstance(v, (int, float)) and not isinstance(v, bool)
        pub = dec(v) if has else None
        rows.append({"key": key, "label": label, "kind": kind, "pub": pub, "shown": convert(pub, kind) if pub is not None else None,
                     "year": econ.get("year") if has else None, "prelim": key in prelim,
                     "source": econ.get("source_table") if has else None, "urls": urls_of(econ) if has else []})
    gdp = city.get("gdp")
    if (not econ and isinstance(gdp, (int, float)) and not isinstance(gdp, bool) and city.get("gdp_year") and not city.get("gdp_estimated")):
        src = municipal_source(city, data) or (None, [])
        pub = Decimal(gdp).scaleb(-8)  # yuan -> 100 million yuan: a move of the decimal point
        rows[0].update({"pub": pub, "shown": Decimal(gdp).scaleb(-9), "year": city["gdp_year"], "source": src[0], "urls": src[1]})
    pop = city.get("population")
    census = None
    if isinstance(pop, (int, float)) and not isinstance(pop, bool) and city.get("population_source") == "census2020":
        census = {"key": "population_census", "label": "Resident population, 2020 census", "kind": "persons", "pub": Decimal(int(pop)),
                  "shown": Decimal(int(pop)), "year": city.get("population_year") or 2020, "prelim": False,
                  "source": city.get("population_note"), "urls": []}
    if not econ:
        rows = [r for r in rows if r["pub"] is not None]
    return {"rows": rows, "census": census, "has_econ": bool(econ), "scope": econ.get("scope_label")}


def fact_sentence(city: dict, name: str, facts: dict) -> tuple[str, dict] | None:
    """(sentence, row): the first citable fact: GDP, else year-end population, else income, else the census count."""
    by = {r["key"]: r for r in facts["rows"] if r["pub"] is not None}
    order = [("gdp_yi", "GDP"), ("population_wan", "year-end resident population"), ("income_all_yuan", "per capita disposable income"),
             ("income_urban_yuan", "urban per capita disposable income"), ("income_rural_yuan", "rural per capita disposable income")]
    for key, what in order:
        r = by.get(key)
        if r and r["year"]:
            if r["kind"] == "yuan":
                val = f"{group(r['shown'])} yuan"
            else:
                val = f"{group(r['shown'])} {UNITS[r['kind']][1]} (published as {group(r['pub'])} × {UNITS[r['kind']][0]})"
            tail = "; a preliminary figure" if r["prelim"] else ""
            return f"In {r['year']}, {name}'s {what} was {val}{tail}.", r
    c = facts["census"]
    if c:
        return f"At the {c['year']} census, {name} had {group(c['pub'])} resident people.", c
    return None


# ---------------------------------------------------------------- page frame


def hreflang(en_path: str, zh_path: str, origin: str) -> str:
    return (f'  <link rel="alternate" hreflang="en" href="{esc(origin + en_path)}">\n'
            f'  <link rel="alternate" hreflang="zh-CN" href="{esc(origin + zh_path)}">\n'
            f'  <link rel="alternate" hreflang="x-default" href="{esc(origin + zh_path)}">\n')


def zh_hreflang(path: str, origin: str, out: Path | None = None) -> str | None:
    """The hreflang links a Chinese page needs for its English counterpart (None when it has none; with `out`, only when the English file exists)."""
    if path == "/":
        en = f"{EN}/"
    elif path == "/c/" or path == "/rank/" or re.fullmatch(r"/c/\d{6}/", path) or re.fullmatch(r"/rank/[a-z0-9-]+/", path):
        en = EN + path
    else:
        return None
    if out is not None and not (Path(out) / en.strip("/") / "index.html").is_file():
        return None
    return hreflang(en, path, origin).replace("  <link", "<link", 1).replace("\n  <link", "\n  <link")


LD_INERT, LD_LIVE = "application/x-en-ld+json", "application/ld+json"


def activate_ld(text: str, index: bool) -> str:
    """Export hook for /en/ pages. The source pages carry their JSON-LD inert (type x-en-ld+json: a noindex build must not
    carry structured data, like the Chinese source pages); the public export turns it on (index) or drops it."""
    if index:
        return text.replace(f'<script type="{LD_INERT}">', f'<script type="{LD_LIVE}">')
    return re.sub(rf'  <script type="{re.escape(LD_INERT)}">.*?</script>\n', "", text, flags=re.S)


def ld_tag(obj: dict) -> str:
    return f'  <script type="{LD_INERT}">\n' + json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/") + "\n  </script>\n"


def webpage_ld(title: str, path: str, origin: str, desc: str) -> dict:
    return {"@context": "https://schema.org", "@type": "WebPage", "name": title, "description": desc, "url": origin + path, "inLanguage": "en",
            "isPartOf": {"@type": "WebSite", "name": SITE, "url": origin + "/"}, "creator": dict(ORG), "publisher": dict(ORG)}


def dataset_ld(name: str, desc: str, path: str, origin: str, years: list, checked: str | None, place: dict | None = None,
               citation: str | None = None) -> dict:
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": name, "description": desc, "url": origin + path, "inLanguage": "en",
          "isAccessibleForFree": True, "includedInDataCatalog": {"@type": "DataCatalog", "name": SITE, "url": origin + "/"},
          "isBasedOn": origin + "/sources/", "license": LICENSE_URL, "creditText": ATTRIBUTION, "creator": dict(ORG), "publisher": dict(ORG)}
    ys = sorted({str(y) for y in years if y})
    if ys:
        ld["temporalCoverage"] = ys[0] if ys[0] == ys[-1] else f"{ys[0]}/{ys[-1]}"
    if checked:
        ld["dateModified"] = checked
    if place:
        ld["spatialCoverage"] = place
    if citation:
        ld["citation"] = citation
    return ld


def breadcrumb_ld(crumbs: list[tuple[str, str]], origin: str) -> dict:
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": origin + p} for i, (n, p) in enumerate(crumbs, start=1)]}


def page(title: str, desc: str, en_path: str, zh_path: str, origin: str, body: str, lds: list[dict], h1_class: str = "") -> str:
    full = f"{title} · {SITE}"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(full)}</title>
  <meta name="robots" content="noindex, nofollow">
  <meta name="description" content="{esc(desc)}">
  <link rel="canonical" href="{esc(origin + en_path)}">
{hreflang(en_path, zh_path, origin)}  <meta property="og:type" content="website">
  <meta property="og:url" content="{esc(origin + en_path)}">
  <meta property="og:site_name" content="{SITE}">
  <meta property="og:locale" content="en_US">
  <meta property="og:title" content="{esc(full)}">
  <meta property="og:description" content="{esc(desc)}">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="{esc(full)}">
  <meta name="twitter:description" content="{esc(desc)}">
  <link rel="icon" href="/favicon.ico" sizes="32x32">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <link rel="stylesheet" href="/css/citypage.css">
  <link rel="stylesheet" href="/css/en.css">
{"".join(ld_tag(o) for o in lds)}</head>
<body class="cp en">
  <div class="cp-wrap">
{body}
    <footer class="cp-foot2"><p>{LICENCE_LINE}</p><p>{CREDIT_LINE}</p></footer>
  </div>
</body>
</html>
"""


def site_nav() -> str:
    return (f'      <p class="cp-site"><a class="cp-brand" href="{EN}/">{SITE}</a><a class="cp-all" href="{EN}/c/">All cities</a>'
            f'<a class="cp-all" href="{EN}/rank/">Rankings</a></p>\n')


def crumb(items: list[tuple[str, str | None]]) -> str:
    parts = [f'<a href="{esc(p)}">{esc(n)}</a>' if p else f'<span aria-current="page">{esc(n)}</span>' for n, p in items]
    return f'      <nav class="cp-crumb" aria-label="Breadcrumb">{" <span aria-hidden=\"true\">›</span> ".join(parts)}</nav>\n'


def table(head: list[tuple[str, str]], rows: list[str], label: str, cls: str = "") -> str:
    """A table in a horizontally scrolling wrapper; head is [(text, class)]."""
    ths = "".join(f'<th scope="col"{f" class={chr(34)}{c}{chr(34)}" if c else ""}>{esc(t)}</th>' for t, c in head)
    return (f'<div class="cv-qx-scroll en-scroll" role="region" aria-label="{esc(label)}" tabindex="0"><table class="cv-qx-t en-t {cls}">'
            f'<thead><tr>{ths}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


# ---------------------------------------------------------------- one city


def fact_row(r: dict) -> str:
    if r["pub"] is None:
        return (f'<tr data-key="{r["key"]}"><th scope="row" class="cv-qx-first">{esc(r["label"])}</th>'
                f'<td class="en-v cv-qx-none">{NO_DATA}</td><td>–</td><td class="en-src">–</td></tr>')
    if r["kind"] == "persons":
        value = f'{group(r["shown"])} <small>persons</small>'
    elif r["kind"] == "yuan":
        value = f'{group(r["shown"])} <small>yuan</small>'
    else:
        a, b, _ = UNITS[r["kind"]]
        value = f'{group(r["shown"])} <small>{b}</small><small class="en-pub">published: {group(r["pub"])} × {a}</small>'
    year = f'{r["year"]}' + (" (preliminary)" if r["prelim"] else "")
    return (f'<tr data-key="{r["key"]}"><th scope="row" class="cv-qx-first">{esc(r["label"])}</th>'
            f'<td class="en-v" data-published="{plain(r["pub"])}">{value}</td><td>{year}</td>'
            f'<td class="en-src">{source_html(r["source"], r["urls"])}</td></tr>')


def census_block(data: dict) -> str:
    cp_ = data.get("census_people")
    if not cp_:
        return ""
    rows = []
    for key, label, unit in CENSUS_ROWS:
        v = cp_.get(key)
        cell = f'<td class="en-v" data-published="{esc(v)}">{esc(v)}{f" <small>{unit}</small>" if unit else ""}</td>' if v not in (None, "") else f'<td class="en-v cv-qx-none">{NO_DATA}</td>'
        rows.append(f'<tr data-key="census_{key}"><th scope="row" class="cv-qx-first">{esc(label)}</th>{cell}</tr>')
    src = source_html(cp_.get("source"), [u for u in cp_.get("source_urls") or [] if isinstance(u, str) and re.match(r"https?://", u)])
    return (f'    <section class="cp-sec" id="census"><h2>People: {cp_.get("year") or 2020} census profile</h2>\n'
            f'      {table([("Indicator", ""), ("Value", "en-v")], rows, "Census profile")}\n'
            f'      <p class="muted">Source: {src}</p></section>\n')


URBAN_ROWS_EN = {
    "build": [("road_km", "Urban road length", "km"), ("road_area_wan_m2", "Urban road area", "10,000 m²"),
              ("water_pct", "Water supply coverage", "%"), ("gas_pct", "Gas supply coverage", "%"),
              ("sewage_pct", "Sewage treatment rate", "%"), ("green_cover_pct", "Green coverage of built-up area", "%"),
              ("park_green_m2", "Park green space per person", "m²")],
    "metro": [("built_km", "Rail transit lines in operation", "km"), ("building_km", "Rail transit lines under construction", "km"),
              ("built_stations", "Rail transit stations in operation", ""), ("building_stations", "Rail transit stations under construction", "")],
}
HUB_ROWS_EN = {"airports": [("passengers", "passengers", "passengers"), ("cargo_t", "cargo and mail", "tonnes"), ("movements", "aircraft movements", "")],
               "ports": [("cargo_wan", "cargo throughput", "10,000 tonnes"), ("foreign_wan", "of which foreign trade", "10,000 tonnes"), ("teu_wan", "containers", "10,000 TEU")]}


def printed(v: str) -> str:
    """A figure with the digits the official table printed (100.80 stays 100.80): commas in the integer part only."""
    ip, dot, fp = v.partition(".")
    return f"{int(ip):,}{dot}{fp}" if re.fullmatch(r"\d+", ip) else v


def urban_block(data: dict) -> str:
    """Urban construction, rail transit, airports and ports as the official tables print them (a blank cell has no row, never 0)."""
    u = data.get("urban")
    if not u:
        return ""
    rows = []

    def add(key, label, unit, value, year, title, url):
        if value in (None, ""):
            return
        rows.append(f'<tr data-key="{esc(key)}"><th scope="row" class="cv-qx-first">{esc(label)}</th>'
                    f'<td class="en-v" data-published="{esc(value)}">{esc(printed(value))}'
                    f'{f" <small>{esc(unit)}</small>" if unit else ""}</td><td>{year}</td><td class="en-src">{source_html(title, [url])}</td></tr>')

    for blk in ("build", "metro"):
        b = u.get(blk)
        for key, label, unit in URBAN_ROWS_EN[blk] if b else []:
            add(f"urban_{key}", label, unit, (b["figures"] or {}).get(key), u["year"], b["source"], b["source_url"])
    for kind in ("airports", "ports"):
        for h in u.get(kind) or []:
            for key, label, unit in HUB_ROWS_EN[kind]:
                add(f"{kind}_{key}", f'{h["name"]} ({kind[:-1]}): {label}', unit, h.get(key), h["year"], h["source"], h["source_url"])
    if not rows:
        return ""
    return ('    <section class="cp-sec" id="urban"><h2>Urban construction and transport</h2>\n'
            f'      {table([("Indicator", ""), ("Value", "en-v"), ("Year", ""), ("Source", "en-src")], rows, "Urban construction and transport")}\n'
            '      <p class="muted">Figures as the official tables print them; a blank cell is left out, never shown as 0. '
            'An airport or port listed under several cities is shared and not split.</p></section>\n')


def rank_block(items: list[dict], names: Names) -> str:
    if not items:
        return ""
    lis = []
    for it in items:
        m = rk.BY_SLUG[it["slug"]]
        what = MEASURE_EN[it["slug"]]
        if it["slug"] == "shuangyiliu":
            line = f"{it['value']} universities ({it['year']}); {'tied at ' if it['value'] == 0 else 'rank '}{it['rank']} of {it['of']} cities with data"
        else:
            line = f"rank {it['rank']} of {it['of']} cities with data ({it['year']})"
        same = f"; same-year ({it['same']['year']}) rank {it['same']['rank']} of {it['same']['of']}" if it["same"] else ""
        lis.append(f'<li><a href="{EN}/rank/{it["slug"]}/">{esc(what)}</a>: {esc(line + same)}</li>')
    return (f'    <section class="cp-sec cp-rank"><h2>Ranking among Chinese cities</h2>\n      <ul class="rk-list">{"".join(lis)}</ul>\n'
            '      <p class="muted">Ranks count only cities that have the figure. Each city uses its own newest year, so years differ and the '
            f'ranks cannot be compared strictly. <a href="{EN}/rank/">All rankings</a></p></section>\n')


def city_page(city: dict, data: dict, names: Names, origin: str, ranks: list[dict]) -> str:
    code = city["code"]
    name = names.city(city)
    short = english_name(city) or city["name"]
    facts = city_facts(city, data)
    sent = fact_sentence(city, short, facts)
    checked = data.get("checked_on")
    prov = names.province(city)
    sid = (city.get("states") or [""])[0]
    anchor = "special" if not prov else sid
    crumbs = [("China", f"{EN}/"), ("All cities", f"{EN}/c/")]
    if prov:
        crumbs.append((prov, f"{EN}/c/#p-{sid}"))
    crumbs.append((name, None))
    present = [r for r in facts["rows"] if r["pub"] is not None]
    years = [r["year"] for r in present] + ([facts["census"]["year"]] if facts["census"] else [])
    if sent:
        s, r = sent
        src = source_html(r["source"], r["urls"]) if r["source"] else ""
        cite = f'    <p class="cp-cite">{esc(s)}{f" Source: {src}." if src else ""}</p>\n'
        desc = s + (f" Source: {r['source']}." if r["source"] else "")
    else:
        cite = f'    <p class="cp-cite">No checked official figures are available for {esc(short)} yet.</p>\n'
        desc = f"No checked official figures are available for {short} yet."
    kinds = [w for w, ok in (("GDP", any(r["key"] == "gdp_yi" for r in present)), ("population", bool(facts["census"]) or any(r["key"] == "population_wan" for r in present)),
                             ("income", any(r["key"].startswith("income") for r in present))) if ok]
    gy = next((r["year"] for r in present if r["key"] == "gdp_yi"), None)
    title = f"{name}: " + ", ".join(kinds[:-1]) + (" and " if len(kinds) > 1 else "") + (kinds[-1] if kinds else "") + (f" ({gy})" if gy else "") if kinds else name
    rows = [fact_row(r) for r in facts["rows"]] + ([fact_row(facts["census"])] if facts["census"] else [])
    if rows:
        tbl = table([("Indicator", ""), ("Value", "en-v"), ("Year", ""), ("Source", "en-src")], rows, f"Figures for {short}")
        notes = ""
        if not facts["has_econ"]:
            notes += '<p class="muted">No other city-level bulletin figures have been checked for this city yet.</p>'
        if facts["scope"]:
            notes += f'<p class="muted">{esc(SCOPE_EN.get(facts["scope"], "These figures cover part of the area only; see the source."))}</p>'
        figs = (f'    <section class="cp-sec cp-figs" id="figures"><h2>Key figures</h2>\n      {tbl}\n      {notes}\n'
                '      <p class="muted">Years differ between cities. Source titles are the publishers\' own, in Chinese; each links to the official page. '
                f'"{NO_DATA}" means the source holds no figure: nothing is estimated or filled in.</p></section>\n')
    else:
        figs = ""
    sibs = "".join(f'<li>{names.link(s["code"])}</li>' for s in data.get("siblings") or [] if s["code"] in names.cities)
    sib_html = (f'    <section class="cp-sec"><h2>Other cities in {esc(prov)}</h2><ul class="cp-sibs en-sibs">{sibs}</ul></section>\n' if sibs and prov else "")
    body = (f'    <header class="cp-head">\n{site_nav()}{crumb(crumbs)}      <h1>{esc(name)}</h1>\n'
            f'      <p class="cp-prov"><span lang="zh-CN">{esc(city["name_full"] if city.get("name_full") else city["name"])}</span> · {esc(names.kind(city))}</p>\n    </header>\n'
            f'{cite}{f"    <p class={chr(34)}cp-checked{chr(34)}>Last checked {esc(checked)}</p>{chr(10)}" if checked else ""}'
            f'    <p class="cp-links"><a class="cp-btn" href="/#city=cn{code}&amp;view=city">Open the map (Chinese)</a>'
            f'<a class="cp-btn cp-ghost" href="/c/{code}/" hreflang="zh-CN">Chinese page</a></p>\n'
            f'{figs}{census_block(data)}{urban_block(data)}{rank_block(ranks, names)}{sib_html}')
    place = {"@type": "Place", "name": short, "containedInPlace": ({"@type": "AdministrativeArea", "name": prov, "containedInPlace": {"@type": "Country", "name": "China"}}
                                                                   if prov else {"@type": "Country", "name": "China"})}
    path = f"{EN}/c/{code}/"
    lds = [dataset_ld(f"{short}: key statistics", desc, path, origin, years, checked, place),
           breadcrumb_ld([(n, p or path) for n, p in crumbs], origin)]
    return page(title, desc, path, f"/c/{code}/", origin, body, lds)


def cities_index(cities: list[dict], states_list: list[dict], names: Names, origin: str) -> str:
    by_state: dict[str, list[dict]] = {}
    for c in cities:
        by_state.setdefault((c.get("states") or [None])[0], []).append(c)
    pop = lambda c: -(c["population"] if isinstance(c.get("population"), (int, float)) else -1)  # noqa: E731  the Chinese index's order
    special: list[dict] = []
    groups: list[tuple[str, str, list[dict]]] = []
    for st in states_list:
        cs = by_state.get(st["abbr"], [])
        if not cs:
            continue
        if len(cs) == 1 and cs[0]["name"] == st.get("name"):
            special.append(cs[0])
        else:
            groups.append((st["abbr"], st.get("name_en") or st["name"], sorted(cs, key=pop)))
    if special:
        groups.insert(0, ("special", GROUP_SPECIAL, special))
    secs = []
    for gid, heading, cs in groups:
        items = "".join(f'<li><a href="{EN}/c/{esc(c["code"])}/">{label_en(c) if names.city(c) == c["name"] else esc(names.city(c))}'
                        f'<small lang="zh-CN">{esc(c["name"])}</small></a></li>' for c in cs)
        secs.append(f'    <section class="cp-sec" id="p-{esc(gid)}"><h2>{esc(heading)}</h2><ul class="cp-sibs en-sibs">{items}</ul></section>')
    n = len(cities)
    desc = f"Official statistics for {n} Chinese cities: GDP, population, income and more, each figure with its year and a link to the official source."
    body = (f'    <header class="cp-head">\n{site_nav()}{crumb([("China", f"{EN}/"), ("All cities", None)])}      <h1>All cities</h1>\n    </header>\n'
            f'    <p class="cp-desc">{esc(desc)}</p>\n'
            f'    <p class="cp-links"><a class="cp-btn cp-ghost" href="{EN}/rank/">Rankings</a><a class="cp-btn cp-ghost" href="/c/" hreflang="zh-CN">Chinese index</a></p>\n'
            + "\n".join(secs))
    path = f"{EN}/c/"
    return page("All cities", desc, path, "/c/", origin, body, [webpage_ld("All cities", path, origin, desc), breadcrumb_ld([("China", f"{EN}/"), ("All cities", path)], origin)])


# ---------------------------------------------------------------- rankings


def rank_value(m: dict, v: dict, city: dict) -> str:
    """The value of a ranking row in English units (exact)."""
    if m["kind"] == "syl":
        return str(v["value"])
    if m["kind"] in ("census", "urban"):
        return group(dec(v["value"]))
    if v.get("muni") and isinstance(city.get("gdp"), (int, float)):
        return group(Decimal(city["gdp"]).scaleb(-9))
    d = dec(v["value"])
    return group(d.scaleb(-1) if m["unit"] == "亿元" else d)


def counts_en(t: dict, total: int) -> str:
    s = f"{t['n_data']} cities have data and {len(t['nodata'])} have none (the map has {total} cities)."
    if t["zeros"]:
        s += (f" {len(t['rows'])} cities have at least one and are ranked; the other {len(t['zeros'])} cities have 0, "
              f"share rank {t['rank_zero']} and are not listed one by one.")
    return s


def years_en(t: dict) -> str:
    ys: dict[int, int] = {}
    for r in t["rows"]:
        ys[r["cell"]["year"]] = ys.get(r["cell"]["year"], 0) + 1
    return ", ".join(f"{y}: {n} cities" for y, n in sorted(ys.items(), reverse=True))


def rank_table_html(t: dict, m: dict, names: Names, heading: str, anchor: str, intro: str, total: int, none_why: str) -> str:
    rows, marks = [], set()
    unit = MEASURE_UNIT_EN[m["unit"]]
    for r in t["rows"]:
        c, v = r["city"], r["cell"]
        mk = (MARK_PRELIM if v["prelim"] else "") + (MARK_SCOPE if v["scope"] else "") + (MARK_MUNI if v["muni"] else "")
        marks.update(x for x, on in ((MARK_PRELIM, v["prelim"]), (MARK_SCOPE, v["scope"]), (MARK_MUNI, v["muni"])) if on)
        prov = names.province(c) or ""
        link = names.link(c["code"]) if CODE.match(str(c.get("code") or "")) else label_en(c)
        rows.append(f'<tr><td class="rk-n">{r["rank"]}</td><th scope="row" class="rk-city">{link}<small>{esc(prov)}</small></th>'
                    f'<td class="rk-v en-v">{esc(rank_value(m, v, c))}{mk} <small>{unit}</small></td><td class="rk-y">{v["year"]}</td></tr>')
    foot = "".join(f'<p class="muted">{note}</p>' for mark, note in ((MARK_PRELIM, NOTE_PRELIM), (MARK_SCOPE, NOTE_SCOPE), (MARK_MUNI, NOTE_MUNI)) if mark in marks)
    tbl = (table([("Rank", "rk-n"), ("City", ""), ("Value", "en-v"), ("Year", "")], rows, heading, "rk-t") if rows else '<p class="cp-note">No city can be ranked.</p>')
    zero = (f'<p class="rk-zero">The other {len(t["zeros"])} cities have 0 (the list covers all of China; a city with no listed university is a true 0) '
            f'and share rank {t["rank_zero"]}.</p>') if t["zeros"] else ""
    nodata = ""
    if t["nodata"]:
        lst = ", ".join(names.link(c["code"]) if CODE.match(str(c.get("code") or "")) else label_en(c) for c in t["nodata"])
        nodata = f'<details class="rk-none"><summary>{len(t["nodata"])} cities with no data</summary><p class="muted">{esc(none_why)}</p><p>{lst}</p></details>'
    return (f'    <section class="cp-sec" id="{anchor}"><h2>{esc(heading)}</h2>\n      <p class="rk-count">{esc(counts_en(t, total))}</p>\n'
            f'      <p class="muted">{esc(intro)}</p>\n      {tbl}\n      {foot}{zero}\n      {nodata}</section>\n')


def none_why_en(m: dict, view: str) -> str:
    if m["kind"] == "econ":
        return ("Cities without this figure are not ranked and are never counted as 0." if view == rk.VIEW_LATEST else
                f"These cities have no {BASE_YEAR} figure for this measure (not ranked, never counted as 0); municipalities only have the National Bureau of Statistics provincial figure, with its own year.")
    if m["kind"] == "census":
        return "These cities have no 2020 census count by city (only an estimate, or nothing): estimates are not used, so they are not ranked."
    if m["kind"] == "urban":
        return "These cities have no official figure for this measure (not in the table, or the cell is blank): not ranked, never counted as 0."
    return "Cities outside the mainland list (Hong Kong, Macau, Taiwan) have no value here; this is not 0."


def measure_page(slug: str, tables: dict, cities: list[dict], names: Names, origin: str, codes_checked: dict[str, str]) -> str:
    total = len(cities)
    t, m = tables[slug], tables[slug]["measure"]
    latest, same = t[rk.VIEW_LATEST], t[rk.VIEW_SAME]
    what = MEASURE_EN[slug]
    title = f"Chinese cities ranked by {what}"
    desc = f"{what}: {counts_en(latest, total)} Every row shows its data year; years differ between cities, so ranks cannot be compared strictly."
    if m["kind"] == "econ":
        note = (f"Years differ between cities ({years_en(latest)}), so the figures cannot be compared strictly: each row shows its own year. "
                "Each city uses the newest year in which the figure is printed; where the newest bulletin does not print it, the latest earlier year that does. "
                f"For a strict same-year comparison, see the {BASE_YEAR} table below ({BASE_YEAR} is the year with the widest coverage).")
        jump = (f'<p class="cp-links rk-jump"><a class="cp-btn cp-ghost" href="#latest">Newest figures</a>'
                f'<a class="cp-btn cp-ghost" href="#y{BASE_YEAR}">{BASE_YEAR} same-year table</a></p>')
    elif m["kind"] == "census":
        note = "All figures are from the same year, the 2020 census, so they can be compared directly. Cities with no census count by city are not ranked (estimates are not used)."
        jump = ""
    elif m["kind"] == "urban":
        note = f"All figures are from one official 2025 table, so they can be compared directly. {URBAN_NOTE_EN[slug]}"
        jump = ""
    else:
        note = f"One list from {syl.YEAR}, so the figures can be compared directly. The list covers mainland universities only; Hong Kong, Macau and Taiwan have no value here, which is not 0."
        jump = ""
    body = rank_table_html(latest, m, names, "Newest figures" if m["kind"] == "econ" else f"Ranked by {what}", "latest",
                           "Each city uses its own newest year; the year is on each row." if m["kind"] == "econ" else "Largest first; equal values share a rank.",
                           total, none_why_en(m, rk.VIEW_LATEST))
    if same:
        body += rank_table_html(same, m, names, f"{BASE_YEAR} same-year table", f"y{BASE_YEAR}",
                                f"Every city uses its {BASE_YEAR} record, so the figures can be compared directly; cities with no {BASE_YEAR} record are not in the table.",
                                total, none_why_en(m, rk.VIEW_SAME))
    if m["kind"] == "urban":
        src = esc(URBAN_SOURCE_EN[slug])
        link = (rk.urban.hub_sources().get(m["hub"]) or ("", ""))[1] if m.get("hub") else rk.urban.MOHURD_LINK
        src += f' (<a href="{esc(link)}" target="_blank" rel="noopener noreferrer">original table</a>)'
    else:
        src = SYL_SOURCE if m["kind"] == "syl" else esc(CENSUS_SOURCE if m["kind"] == "census" else ECON_SOURCE + (MUNI_SOURCE if m.get("muni_gdp") else ""))
    date = city_checked.oldest([r["city"]["code"] for r in latest["rows"]], codes_checked) if m["kind"] == "econ" else None
    checked = f'    <p class="cp-checked">Last checked {date} (the oldest check among the cities in this ranking)</p>\n' if date else ""
    go = f"/#lens={m['lens']}" if m["lens"] else "/"
    path = f"{EN}/rank/{slug}/"
    top = (f'    <header class="cp-head">\n{site_nav()}{crumb([("China", f"{EN}/"), ("Rankings", f"{EN}/rank/"), (what, None)])}      <h1>{esc(title)}</h1>\n    </header>\n'
           f'    <p class="cp-desc">{esc(counts_en(latest, total))}</p>\n{checked}    <p class="cp-note rk-years">{esc(note)}</p>\n'
           f'    <p class="cp-links"><a class="cp-btn" href="{esc(go)}">Open the map (Chinese)</a>'
           f'<a class="cp-btn cp-ghost" href="/rank/{slug}/" hreflang="zh-CN">Chinese page</a></p>\n    {jump}\n    <main id="rank">\n{body}    </main>\n'
           f'    <p class="cp-foot">Source: {src}.</p>')
    years = [r["cell"]["year"] for r in latest["rows"]] + ([syl.YEAR] if latest["zeros"] else [])
    lds = [dataset_ld(title, desc, path, origin, years, date, citation=re.sub(r"<[^>]+>", "", src)),
           breadcrumb_ld([("China", f"{EN}/"), ("Rankings", f"{EN}/rank/"), (what, path)], origin)]
    return page(title, desc, path, f"/rank/{slug}/", origin, top, lds)


def rank_index(tables: dict, total: int, origin: str) -> str:
    desc = f"{len(rk.MEASURES)} rankings of Chinese cities: every figure shows its year and an official source; cities without a figure are not ranked."
    lis = []
    for m in rk.MEASURES:
        t = tables[m["slug"]][rk.VIEW_LATEST]
        yrs = sorted({r["cell"]["year"] for r in t["rows"]} | ({syl.YEAR} if t["zeros"] else set()))
        years = (f"{yrs[0]}–{yrs[-1]}, each city's newest year" if len(yrs) > 1 else f"{yrs[0]}, one year for all") if yrs else ""
        same = f"; also a {BASE_YEAR} same-year table" if tables[m["slug"]][rk.VIEW_SAME] else ""
        lis.append(f'<li><a class="rk-card" href="{EN}/rank/{m["slug"]}/"><b>{esc(MEASURE_EN[m["slug"]])}</b>'
                   f'<span>{t["n_data"]} cities with data</span><span>{esc(years + same)}</span></a></li>')
    body = (f'    <header class="cp-head">\n{site_nav()}{crumb([("China", f"{EN}/"), ("Rankings", None)])}      <h1>City rankings</h1>\n    </header>\n'
            f'    <p class="cp-desc">{esc(desc)}</p>\n'
            f'    <p class="cp-note rk-years">Cities report different years (2023, 2024, 2025), so ranks cannot be compared strictly: each row shows its year, and the economic measures also have a {BASE_YEAR} same-year table. Cities with no figure are not ranked and never counted as 0.</p>\n'
            f'    <p class="cp-links"><a class="cp-btn" href="/">Open the map (Chinese)</a><a class="cp-btn cp-ghost" href="{EN}/c/">All cities</a></p>\n'
            f'    <main id="ranks"><ul class="rk-index">{"".join(lis)}</ul></main>')
    path = f"{EN}/rank/"
    return page("City rankings", desc, path, "/rank/", origin, body, [webpage_ld("City rankings", path, origin, desc), breadcrumb_ld([("China", f"{EN}/"), ("Rankings", path)], origin)])


# ---------------------------------------------------------------- landing


def landing(n_cities: int, n_econ: int, origin: str) -> str:
    desc = (f"ChinaCiv draws China as a strategy-game style map from official statistics. This English section has {n_cities} city pages and "
            f"{len(rk.MEASURES)} rankings, each figure with its year and a link to the official source.")
    body = (f'    <header class="cp-head">\n{site_nav()}      <h1>Official statistics for Chinese cities</h1>\n    </header>\n'
            f'    <p class="cp-desc"><strong>ChinaCiv is a strategy-game style map of China drawn from official statistics.</strong> This English section '
            f'holds the same checked figures as the Chinese site: a page for each of {n_cities} cities ({n_econ} of them with economic figures) and '
            f'{len(rk.MEASURES)} city rankings.</p>\n'
            '    <p class="cp-desc">Every figure shows its year and links to the official publication it was copied from. A blank means no data; '
            'nothing is estimated or filled in. Years differ between cities, so compare with care. The map and the rest of the site are in Chinese, '
            'and the map is a schematic drawing, not a surveyed map.</p>\n'
            f'    <p class="cp-links"><a class="cp-btn" href="/">Open the map (Chinese)</a><a class="cp-btn cp-ghost" href="{EN}/c/">All cities</a>'
            f'<a class="cp-btn cp-ghost" href="{EN}/rank/">City rankings</a></p>\n'
            f'    <p class="cp-foot">{LICENCE_LINE}</p>')
    path = f"{EN}/"
    return page("Official statistics for Chinese cities", desc, path, "/", origin, body, [webpage_ld("Official statistics for Chinese cities", path, origin, desc)])


# ---------------------------------------------------------------- build and check


def _load(web_data: Path):
    cities = json.loads((web_data / "cities.json").read_text(encoding="utf-8"))
    states_list = json.loads((web_data / "states.json").read_text(encoding="utf-8"))
    return cities, states_list, {s["abbr"]: s for s in states_list}


def build(web_data: Path = WEB_DATA, web: Path | None = None, origin: str | None = None, out: Path | None = None) -> int:
    """Write web/en/ (or `out`): landing, city index, a page per city that has a data file, ranking index and pages."""
    web = web or web_data.parent
    origin = origin or site_origin(web / "index.html")
    out = out or web / "en"
    cities, states_list, states = _load(web_data)
    names = Names(cities, states)
    with_page = [c for c in cities if CODE.match(str(c.get("code") or "")) and (web_data / "c" / f"{c['code']}.json").is_file()]
    tables = rk.build_tables(cities)
    ranks = rk.city_ranks(tables)
    checked = city_checked.effective()
    out.mkdir(parents=True, exist_ok=True)
    keep = set()
    n_econ = 0
    for c in with_page:
        data = json.loads((web_data / "c" / f"{c['code']}.json").read_text(encoding="utf-8"))
        n_econ += any(r["pub"] is not None for r in city_facts(c, data)["rows"])  # counts a municipality's GDP too, as /data/ does
        d = out / "c" / c["code"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(city_page(c, data, names, origin, ranks.get(c["code"], [])), encoding="utf-8")
        keep.add(c["code"])
    (out / "c").mkdir(parents=True, exist_ok=True)
    (out / "c" / "index.html").write_text(cities_index(with_page, states_list, names, origin), encoding="utf-8")
    (out / "index.html").write_text(landing(len(with_page), n_econ, origin), encoding="utf-8")
    (out / "rank").mkdir(parents=True, exist_ok=True)
    (out / "rank" / "index.html").write_text(rank_index(tables, len(cities), origin), encoding="utf-8")
    for m in rk.MEASURES:
        (out / "rank" / m["slug"]).mkdir(parents=True, exist_ok=True)
        (out / "rank" / m["slug"] / "index.html").write_text(measure_page(m["slug"], tables, cities, names, origin, checked), encoding="utf-8")
    for old in sorted((out / "c").iterdir()):  # a city that is gone leaves no stale page
        if old.is_dir() and CODE.match(old.name) and old.name not in keep:
            for f in old.iterdir():
                f.unlink()
            old.rmdir()
    print(f"    English pages in web/en/: a landing page, an index and {len(keep)} city pages, a ranking index and {len(rk.MEASURES)} rankings")
    return len(keep)


def problems(text: str) -> list[str]:
    out = []
    if '<html lang="en">' not in text:
        out.append("lang is not en")
    for want in ('rel="canonical"', 'hreflang="en"', 'hreflang="zh-CN"', 'hreflang="x-default"', "x-en-ld+json", "CC BY 4.0"):
        if want not in text:
            out.append(f"no {want}")
    low = text.lower()
    out += [f"carries {f!r}" for f in FORBIDDEN if f.lower() in low]
    for name in [s.strip() for s in os.environ.get("CHINACIV_PRIVATE_DENYLIST", "").split(",") if s.strip()]:
        if name in text:
            out.append(f"carries {name!r}")
    if re.search(r"undefined|NaN|\bnull\b|\bNone\b", re.sub(r'href="[^"]*"', "", text)):
        out.append("undefined/NaN/null/None in the page")
    return out


def check(web_dir: Path) -> list[tuple[str, str]]:
    web = web_dir.parent
    en = web / "en"
    if not (web_dir / "cities.json").exists():
        return [("NOTE", "cities.json missing: no English pages to check")]
    if not en.is_dir():
        return [("NOTE", "web/en/ not built yet (pipeline build en_pages): no English pages to check")]
    cities, _, _ = _load(web_dir)
    codes = [c["code"] for c in cities if CODE.match(str(c.get("code") or "")) and (web_dir / "c" / f"{c['code']}.json").is_file()]
    bad: list[str] = []
    files = [en / "index.html", en / "c" / "index.html", en / "rank" / "index.html"] + [en / "c" / k / "index.html" for k in codes] + \
            [en / "rank" / m["slug"] / "index.html" for m in rk.MEASURES]
    for f in files:
        if not f.is_file():
            bad.append(f"{f.relative_to(web)}: missing")
            continue
        for p in problems(f.read_text(encoding="utf-8")):
            bad.append(f"{f.relative_to(web)}: {p}")
    if bad:
        return [("FAIL", f"{len(bad)} problem(s): " + "; ".join(bad[:6]) + (" ..." if len(bad) > 6 else ""))]
    return [("PASS", f"English pages: landing, index, {len(codes)} city pages, ranking index and {len(rk.MEASURES)} rankings; lang, canonical, hreflang, JSON-LD (inert until export), licence, no forbidden name")]
