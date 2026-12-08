"""Open-data layer of the indexable export (tools/seo_export.py): licence, the /data/ page, the JSON download and llms-full.txt.

Everything here is written from the city files the city pages are built from (web/data/c/<code>.json, read through
seo_export.city_records), so no value exists here that is not on a city page. A blank stays blank. Nothing is deployed.

Licence (ruling 37, D-A): our compiled table is CC BY 4.0, attribution "ChinaCiv, chinaciv.ai"; the official figures stay
their publishers'.
"""
import html
import json
import sys
from pathlib import Path

CIV = Path(__file__).resolve().parent.parent

LICENSE_NAME = "CC BY 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
ATTRIBUTION = "ChinaCiv, chinaciv.ai"
LICENCE_ZH = (f"本站整理的数据表（选取与编排）采用 {LICENSE_NAME} 许可（{LICENSE_URL}），转载请署名“{ATTRIBUTION}”；"
              "表中的官方数字，著作权和使用条件仍归其发布机构。")
LICENCE_EN = (f"Licence: our compiled table is {LICENSE_NAME} ({LICENSE_URL}); attribute \"{ATTRIBUTION}\". "
              "The official figures remain their publishers'.")
BLANK_ZH = "空格就是无数据，从不估算或补齐。"
BLANK_EN = "Blank means no data; nothing is estimated or filled in."

JSON_NAME = "cities-open.json"  # not cities.json: that name is the map's own data file
PAGE_TITLE = "开放数据下载"
PAGE_DESC = ("下载{n}个城市的官方统计数字（CSV、JSON、纯文本），其中{e}个城市有经济数据，每个数字带年份和来源，经济数字附原文链接；"
             f"{LICENSE_NAME} 许可，署名“{ATTRIBUTION}”。")


def _seo():
    """tools/seo_export, imported when needed (it imports this module at the top)."""
    try:
        from tools import seo_export
    except ImportError:  # run as a script from civ/
        import seo_export
    return seo_export


def _rankings():
    try:
        import pipeline.build.rankings as rk
    except ImportError:
        sys.path.insert(0, str(CIV))
        import pipeline.build.rankings as rk
    return rk


def readme_text(host: str) -> str:
    """data/cities-README.txt: the canonical link, licence and blank rule that used to be comment lines in cities.csv."""
    return "\n".join([f"{_seo().NEW_NAME} {_seo().ZH_LINE} 城市数据 (cities.csv)", f"canonical: {host}/data/cities.csv",
                      f"page: {host}/data/", "", LICENCE_ZH, LICENCE_EN, f"{BLANK_ZH}{BLANK_EN}",
                      "cities.csv has no comment lines: its first line is the header row (pandas: pd.read_csv(\"cities.csv\")).", ""])


def n_economy(recs) -> int:
    """Cities that carry at least one economy figure (computed from the city files, never hardcoded)."""
    return sum(1 for d in recs if any((d.get("city_economy") or {}).get(k) is not None for k, _, _ in _seo().ECON))


def census_population(d: dict):
    """(value, year) of the census count a city page shows, else None (an estimate is never a count)."""
    if d.get("population_source") == "census2020" and d.get("population"):
        return d["population"], d.get("population_year") or 2020
    return None


def population_estimate_note(d: dict) -> str:
    if d.get("population") and d.get("population_source") != "census2020":
        return f"估计：约 {round(d['population'] / 1e4):,} 万人（Natural Earth，非普查数）"
    return ""


def newest_checked(recs) -> str | None:
    days = [d["checked_on"] for d in recs if d.get("checked_on")]
    return max(days) if days else None


def years_covered(recs) -> tuple[int, int] | None:
    ys = set()
    for d in recs:
        e = d.get("city_economy") or {}
        if e.get("year") and any(e.get(k) is not None for k, _, _ in _seo().ECON):
            ys.add(int(e["year"]))
        if census_population(d):
            ys.add(int(census_population(d)[1]))
        if d.get("census_people"):
            ys.add(int(d["census_people"]["year"]))
    return (min(ys), max(ys)) if ys else None


# ---------------------------------------------------------------- JSON download

def city_json(d: dict, host: str) -> dict:
    seo = _seo()
    e, c = d.get("city_economy"), d.get("census_people")
    pop = census_population(d)
    out = {"code": d["code"], "name": d["name"], "name_full": d.get("name_full"), "type": d.get("type") or None,
           "page_url": f"{host}/c/{d['code']}/", "markdown_url": f"{host}/c/{d['code']}/index.md", "checked_on": d.get("checked_on") or None,
           "population": ({"value": pop[0], "unit": "人", "year": pop[1], "source": d.get("population_note") or f"{host}/sources/", "source_url": None}
                          if pop else None),
           "population_estimate_note": population_estimate_note(d) or None, "economy": None, "census_people": None,
           "urban": None, "municipal_figures": None}
    if e:
        pre = set(e.get("preliminary") or [])
        out["economy"] = {"year": e.get("year"), "source": e.get("source_table") or None, "source_url": e.get("source_url") or None,
                          "figures": {k: {"label": label, "value": e[k], "unit": unit, "year": e.get("year"), "preliminary": k in pre,
                                          "source": e.get("source_table") or None, "source_url": e.get("source_url") or None}
                                      for k, label, unit in seo.ECON if e.get(k) is not None}}
    if c:
        out["census_people"] = {"year": c.get("year"), "source": c.get("source") or None, "source_url": c.get("source_url") or None,
                                "figures": {k: {"label": label, "value": c[k], "unit": unit, "year": c.get("year"),
                                                "source": c.get("source") or None, "source_url": c.get("source_url") or None}
                                            for k, label, unit in seo.CENSUS if c.get(k) is not None}}
    u = d.get("urban")
    if u:
        figs = {}

        def put(key, label, unit, value, year, source, url):
            if value not in (None, ""):  # a blank cell is left out, never 0
                figs[key] = {"label": label, "value": _num(value), "unit": unit, "year": year, "source": source, "source_url": url}

        for blk, rows, prefix in (("build", seo.URBAN_BUILD, ""), ("metro", seo.URBAN_METRO, "metro_")):
            b = u.get(blk)
            for k, label, unit in rows if b else ():
                put(prefix + k, label, unit, (b.get("figures") or {}).get(k), u["year"], f"{b['source']}，表 {b['table']}", b["source_url"])
        hubs = {}
        for kind, rows in (("airports", AIRPORT_FIGS), ("ports", PORT_FIGS)):
            hubs[kind] = [{"name": h["name"], "year": h["year"], "shared_with": h.get("with"), "source": h["source"], "source_url": h["source_url"],
                           "figures": {k: {"label": label, "value": _num(h[k]), "unit": unit, "year": h["year"], "source": h["source"], "source_url": h["source_url"]}
                                       for k, label, unit in rows if h.get(k) not in (None, "")}} for h in u.get(kind) or []]
        if figs or hubs["airports"] or hubs["ports"]:
            out["urban"] = {"year": u["year"], "figures": figs, **hubs}
    m = d.get("municipal_figures")
    if m:
        out["municipal_figures"] = [{"label": r["label"], "year": r["year"], "value": _num(r["value"]) if r.get("value") not in (None, "") else None,
                                     "unit": r.get("unit"), "preliminary": r.get("preliminary"), "source": r["source"], "source_url": r["source_url"]} for r in m]
    return out


AIRPORT_FIGS = (("passengers", "旅客吞吐量", "人次"), ("cargo_t", "货邮吞吐量", "吨"), ("movements", "起降架次", "架次"))
PORT_FIGS = (("cargo_wan", "货物吞吐量", "万吨"), ("foreign_wan", "其中外贸", "万吨"), ("teu_wan", "集装箱", "万标箱"))


def _num(v):
    """A figure printed as text ('787.53') as the number it spells; text that is not a number stays text."""
    try:
        f = float(str(v).replace(",", ""))
    except ValueError:
        return v
    return int(f) if "." not in str(v) else f


def json_text(recs: list, host: str) -> str:
    cover = years_covered(recs)
    doc = {"meta": {"name": f"{seo_name()} 城市数据", "canonical": f"{host}/data/{JSON_NAME}", "page": f"{host}/data/",
                    "license": LICENSE_NAME, "license_url": LICENSE_URL, "attribution": ATTRIBUTION,
                    "notice": f"{LICENCE_ZH} {LICENCE_EN}", "blank_rule": f"{BLANK_ZH}{BLANK_EN} null = no data.",
                    "city_count": len(recs), "economy_city_count": n_economy(recs), "years": list(cover) if cover else None, "newest_checked_on": newest_checked(recs)},
           "cities": [city_json(d, host) for d in recs]}
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n"


def seo_name() -> str:
    return f"{_seo().NEW_NAME} {_seo().ZH_LINE}"


# ---------------------------------------------------------------- llms-full.txt

def city_block(d: dict, host: str) -> str:
    seo = _seo()
    e, c = d.get("city_economy"), d.get("census_people")
    L = [f"## {d['name']}（{d['code']}）", f"Page: {host}/c/{d['code']}/ · Markdown: {host}/c/{d['code']}/index.md"
         + (f" · 最近核对 {d['checked_on']}" if d.get("checked_on") else "")]
    pop = census_population(d)
    if pop:
        L.append(f"- 常住人口：{pop[0]:,} 人（{pop[1]} 年第七次全国人口普查；{d.get('population_note') or '来源见 ' + host + '/sources/'}）")
    elif population_estimate_note(d):
        L.append(f"- 人口（{population_estimate_note(d)}）")
    else:
        L.append("- 常住人口：无数据")
    if e and any(e.get(k) is not None for k, _, _ in seo.ECON):
        pre = set(e.get("preliminary") or [])
        for k, label, unit in seo.ECON:
            if e.get(k) is not None:
                L.append(f"- {label}：{e[k]:,} {unit}（{e['year']} 年{'，快报/初步数' if k in pre else ''}）")
        L.append(f"- 来源：{e.get('source_table') or ''} <{e.get('source_url') or ''}>")
    else:
        L.append("- 经济数字：无数据（官方来源未找到或未录入）")
    if c:
        L.append(f"- 人口结构（{c['year']} 年普查）：" + "；".join(f"{label} {c[k]}{unit if unit == '%' else ' ' + unit}".rstrip()
                                                    for k, label, unit in seo.CENSUS if c.get(k) is not None)
                 + f"；来源 {c.get('source') or ''} <{c.get('source_url') or ''}>")
    return "\n".join(L)


def llms_full(recs: list, host: str) -> str:
    head = [f"# {seo_name()}: all city figures", "",
            f"> {len(recs)} Chinese cities, one block each: headline figures with year and official source link, and the page URL. "
            f"{n_economy(recs)} of them have economy figures; the rest (for example Hong Kong and Macao) have none here. "
            "Years differ between cities. Full tables: " + f"{host}/data/cities.csv, {host}/data/{JSON_NAME}. Licence, canonical link and blank rule: {host}/data/cities-README.txt. Short guide: {host}/llms.txt", "",
            f"- {LICENCE_EN}", f"- {LICENCE_ZH}", f"- {BLANK_EN} {BLANK_ZH}", ""]
    return "\n".join(head) + "\n" + "\n\n".join(city_block(d, host) for d in recs) + "\n"


# ---------------------------------------------------------------- /data/ page

COLUMNS = [("code", "6 位行政区划代码，和城市页地址 /c/<代码>/ 相同"), ("name / type / page_url", "城市名、类型（地级市、直辖市等）、城市页地址"),
           ("population_census / population_year / population_note", "第七次全国人口普查常住人口（人）、年份、来源说明；估计数不放在 population_census 里，只在 note 里标明“估计”"),
           ("economy_year", "下列经济数字所属的年份（每个城市取自己最新的一年，年份不同）"),
           ("gdp_yi … income_all_yuan", "地区生产总值、三次产业增加值、人均地区生产总值、常住人口（公报）、一般公共预算收入、社会消费品零售总额、居民人均可支配收入；单位见 JSON 里每个数字的 unit"),
           ("preliminary_fields", "来源标明是快报或初步核算的数字，列名用分号隔开"),
           ("economy_source / economy_source_url", "这些经济数字的出处名称和原文链接"),
           ("checked_on", "这个城市最近一次对照原件核对并写入的日期；没有日期的城市留空"),
           ("urban_year / road_km … park_green_m2 / metro_built_km … metro_building_stations / urban_source_url",
            "住建部《2025年城市建设统计年鉴》的城市道路、市政公用设施水平和城市轨道交通数字（年份、单位见 JSON）；表里没有这个城市或这一格是空的，就留空，不是 0。机场、港口和直辖市公报数字只在 JSON 里")]


def data_page(recs: list, host: str) -> str:
    """The Chinese /data/ page: licence, downloads, how to read them. noindex here; the export switches that on like every page."""
    rk = _rankings()
    from pipeline.build.city_pages import FOOT_LINE, PRIVACY_LINE, SITE_NAME
    esc = html.escape
    n, day, cover = len(recs), newest_checked(recs), years_covered(recs)
    n_econ = n_economy(recs)
    head = rk._head(PAGE_TITLE, PAGE_DESC.format(n=n, e=n_econ), host, "/data/")
    years = f"{cover[0]}–{cover[1]}" if cover else ""
    cols = "".join(f"<tr><th scope=\"row\"><code>{esc(c)}</code></th><td>{esc(t)}</td></tr>" for c, t in COLUMNS)
    return head + f"""<body class="cp rk">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{SITE_NAME}</a><a class="cp-all" href="/c/">全部城市</a><a class="cp-all" href="/rank/">城市排行</a><a class="cp-all" href="/sources/">方法与来源</a><a class="cp-all" href="/updates/">更新记录</a></p>
      <h1>{PAGE_TITLE}</h1>
    </header>
    <p class="cp-desc">{esc(PAGE_DESC.format(n=n, e=n_econ))}</p>
{f'    <p class="cp-checked">最近核对 {day}</p>' + chr(10) if day else ''}    <p class="muted">各城市的核对日期不同，这里是其中最新的一天；每个城市自己的日期在文件的 checked_on 一列。</p>
    <main id="data">
    <section class="cp-sec" id="licence"><h2>许可</h2>
      <p>{esc(LICENCE_ZH).replace(esc(LICENSE_URL), f'<a href="{esc(LICENSE_URL)}" rel="license noopener">{esc(LICENSE_URL)}</a>')}</p>
      <p class="muted">{esc(LICENCE_EN)}</p></section>
    <section class="cp-sec" id="downloads"><h2>下载</h2>
      <ul class="rk-list">
        <li><a href="/data/cities.csv">cities.csv</a>：{n} 个城市，每城一行（CSV，UTF-8），第一行就是列名，可直接读取（pandas：<code>pd.read_csv("cities.csv")</code>）。其中 {n_econ} 个城市有经济数据，其余城市（例如港澳）的经济列留空，不是 0。许可、规范地址和空格规则见 <a href="/data/cities-README.txt">cities-README.txt</a>。</li>
        <li><a href="/data/{JSON_NAME}">{JSON_NAME}</a>：同样的数字（JSON），每个数字单独带数值、单位、年份、来源名称；经济和人口结构数字另带来源链接。</li>
        <li><a href="/llms-full.txt">llms-full.txt</a>：每个城市一段纯文本，主要数字、年份、来源链接和页面地址。</li>
        <li>JSON 接口：<a href="/api/v1/index.json">/api/v1/</a>（说明见 <a href="/api/v1/openapi.json">openapi.json</a>）：全部城市、单个城市（含历年数据）、各项排行；数字和上面的下载完全一致。</li>
        <li>每个城市页另有纯文本版 <code>/c/&lt;代码&gt;/index.md</code>。</li>
      </ul></section>
    <section class="cp-sec" id="how"><h2>怎样读</h2>
      <p>数字覆盖的年份：{years}。每个城市取自己最新的一年，所以年份不同，不能严格比较。{esc(BLANK_ZH)}</p>
      <div class="cv-qx-scroll rk-scroll"><table class="cv-qx-t rk-t"><thead><tr><th scope="col">列</th><th scope="col">含义</th></tr></thead><tbody>{cols}</tbody></table></div></section>
    <section class="cp-sec" id="cite"><h2>引用</h2>
      <p>{esc(ATTRIBUTION)}，{esc(host)}/data/；官方数字请同时注明各自的发布机构和年份（来源链接在文件里）。方法与来源见 <a href="/sources/">方法与来源</a>。</p></section>
    </main>
    <footer class="cp-foot2"><p>{esc(FOOT_LINE)}</p><p>{esc(PRIVACY_LINE)}</p></footer>
  </div>
</body>
</html>
"""


def extend_dataset_ld(ld: dict, recs: list, host: str) -> dict:
    """The Dataset block of /data/: licence, creditText, years, the two downloads, and the official publishers it is based on."""
    cover = years_covered(recs)
    ld["name"] = f"{PAGE_TITLE}：中国城市官方统计数字"
    ld["description"] = PAGE_DESC.format(n=len(recs), e=n_economy(recs))
    ld["license"] = LICENSE_URL
    ld["creditText"] = ATTRIBUTION
    if cover:
        ld["temporalCoverage"] = f"{cover[0]}/{cover[1]}"
    ld["isBasedOn"] = [f"{host}/sources/", "https://www.stats.gov.cn/"]
    ld["distribution"] = [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{host}/data/cities.csv"},
                          {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{host}/data/{JSON_NAME}"}]
    return ld


def write(out: Path, host: str, recs: list) -> None:
    """The page, the JSON download and llms-full.txt. cities.csv and the index.md files are written by seo_export.write_ai_files."""
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "data" / "index.html").write_text(data_page(recs, host), encoding="utf-8")
    (out / "data" / JSON_NAME).write_text(json_text(recs, host), encoding="utf-8")
    (out / "data" / "cities-README.txt").write_text(readme_text(host), encoding="utf-8")
    (out / "llms-full.txt").write_text(llms_full(recs, host), encoding="utf-8")
    try:
        from tools import api_v1
    except ImportError:  # run as a script from civ/
        import api_v1
    api_v1.write(out, host, recs)
