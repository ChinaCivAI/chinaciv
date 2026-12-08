"""Search and answer-engine switches for tools/export_public.py (all off by default).

apply(out, canonical, index, brand) rewrites an export directory in place:
  canonical  every page's canonical link and og:url point at that host (path kept)
  index      robots meta "index, follow" on the public pages, allow-all robots.txt, sitemap.xml, llms.txt,
             JSON-LD, the no-script text block on the map page, and no X-Robots-Tag header
  brand      "ChinaCiv" (中国文明地图) in title, brand line, og:site_name and a web manifest
Nothing here is deployed or sent anywhere.
"""
import html
import json
import re
from pathlib import Path

try:
    from tools import open_data
except ImportError:  # run as a script from civ/
    import open_data

try:
    from tools import dataset_ld as dsld
except ImportError:
    import dataset_ld as dsld

try:
    from tools import province_export
except ImportError:
    import province_export

try:
    from pipeline.build import en_pages
except ImportError:  # run as a script from civ/tools
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from pipeline.build import en_pages

OLD_NAME = "中国策略地图"
NEW_NAME = "ChinaCiv"
ZH_LINE = "中国文明地图"
OLD_HOSTS = ("https://civchina.vercel.app", "https://civ.roseocean.ai")
NOINDEX_RE = re.compile(r'<meta\s+name=["\']robots["\'][^>]*>', re.I)
TAG_RE = re.compile(r"<[^>]+>")


def pages(out: Path):
    """Every HTML page except 404.html, as (file, url path)."""
    for p in sorted(out.rglob("*.html")):
        rel = p.relative_to(out).as_posix()
        if rel == "404.html":
            continue
        path = "/" + rel[: -len("index.html")] if rel.endswith("index.html") else "/" + rel
        yield p, path


def head_insert(text: str, snippet: str) -> str:
    m = re.search(r"</head>", text, re.I)
    return text[: m.start()] + "  " + snippet + "\n" + text[m.start():]


def set_meta(text: str, attr: str, key: str, value: str) -> str:
    """Set <meta {attr}="{key}" content="..."> (insert before </head> when missing)."""
    tag = f'<meta {attr}="{key}" content="{html.escape(value, quote=True)}">'
    pat = re.compile(rf'<meta\s+{attr}=["\']{re.escape(key)}["\'][^>]*>', re.I)
    if pat.search(text):
        return pat.sub(lambda m: tag, text, count=1)
    return head_insert(text, tag)


def visible_text(text: str) -> str:
    text = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", text, flags=re.S | re.I)
    return html.unescape(TAG_RE.sub(" ", text))


def meta_content(text: str, attr: str, key: str) -> str:
    m = re.search(rf'<meta\s+{attr}=["\']{re.escape(key)}["\']\s+content=["\']([^"\']*)["\']', text, re.I)
    return html.unescape(m.group(1)) if m else ""


def city_year(desc: str):
    m = re.search(r"地区生产总值[^；。（]*（(\d{4}) 年", desc)
    return m.group(1) if m else None


NO_ECONOMY_TEXT = "暂无经济数据"


def n_gdp_cities(out: Path) -> int:
    """City pages that show any economy figure (GDP, or for a city without GDP the bulletin figures it does have)."""
    return sum(1 for p in (out / "c").glob("[0-9]*/index.html")
               if NO_ECONOMY_TEXT not in meta_content(p.read_text(encoding="utf-8"), "name", "description")
               and "暂无已核实的官方数字" not in meta_content(p.read_text(encoding="utf-8"), "name", "description"))


WORDMARK_CSS = """<style>
  /* ChinaCiv wordmark (brand export only): beside the star on wide screens, first line of the 更多 menu on phones */
  .brand-text { font-size: 12px; letter-spacing: 0; }
  .tb-title { display: none; }
  @media (max-width: 1000px), (pointer: coarse) {
    #tb-menu .tb-title { display: block; padding: 6px 12px 8px; margin-bottom: 2px; border-bottom: 1px solid var(--line); font: bold 14px var(--serif); letter-spacing: .02em; color: var(--gold-bright); }
  }
</style>"""


def add_wordmark(text: str) -> str:
    """The map screen names the site: ChinaCiv replaces the bare 中国 beside the star (wide screens; the top bar has no room
    for it on phones), and heads the 更多 menu on phones. Only the --brand export gets it."""
    text = text.replace('<div class="brand" title="中国"><span class="brand-emblem" aria-hidden="true">★</span><span class="brand-text">中国</span></div>',
                        f'<div class="brand" title="{NEW_NAME} {ZH_LINE}"><span class="brand-emblem" aria-hidden="true">★</span><span class="brand-text">{NEW_NAME}</span></div>', 1)
    text = text.replace('<span class="ld-name">中国</span>', f'<span class="ld-name">{NEW_NAME}</span>', 1)  # the loading screen's wordmark
    text = text.replace('<div id="tb-menu" class="tb-buttons">', f'<div id="tb-menu" class="tb-buttons">\n      <div class="tb-title" aria-hidden="true">{NEW_NAME}</div>', 1)
    return head_insert(text, WORDMARK_CSS)



def brand_page(text: str, path: str, n_pages: int, n_econ: int, rec: dict | None = None) -> str:
    title_m = re.search(r"<title>(.*?)</title>", text, re.S)
    old_title = html.unescape(title_m.group(1)) if title_m else ""
    if path == "/":
        title = f"{NEW_NAME} {ZH_LINE}：{n_pages} 个城市页，{n_econ} 个城市有经济数据"
    elif re.fullmatch(r"/c/\d{6}/", path):
        name = html.unescape(re.search(r"<h1>(.*?)</h1>", text, re.S).group(1))
        # built only from the figures the page has: GDP (and its year) needs an economy record, 人口 a census count, 收入 an income figure
        e = (rec or {}).get("city_economy") or {}
        parts = [w for w, ok in (("GDP", e.get("gdp_yi") is not None), ("人口", (rec or {}).get("population_source") == "census2020"),
                                 ("收入", any(e.get(k) is not None for k in ("income_urban_yuan", "income_rural_yuan", "income_all_yuan"))
                                          or bool((((rec or {}).get("history") or {}).get("provinces") or {}).get((rec or {}).get("code"), {}).get("series", {}).get("income")))) if ok]
        year = e.get("year") if e.get("gdp_yi") is not None else None
        title = f"{name} " + "、".join(parts) + (f"（{year}）· " if year else " · ") + NEW_NAME if parts else f"{name} · {NEW_NAME}"
    elif old_title.endswith(OLD_NAME):
        title = old_title[: -len(OLD_NAME)] + NEW_NAME
    else:
        title = old_title
    esc = html.escape(title, quote=False)
    if title_m:
        text = text[: title_m.start()] + f"<title>{esc}</title>" + text[title_m.end():]
    for attr, key in (("property", "og:title"), ("name", "twitter:title")):
        if re.search(rf'<meta\s+{attr}=["\']{key}["\']', text, re.I) or key == "og:title":
            text = set_meta(text, attr, key, title)
    text = set_meta(text, "property", "og:site_name", NEW_NAME)
    text = text.replace(f'class="cp-brand" href="/c/">{OLD_NAME}</a>', f'class="cp-brand" href="/c/">{NEW_NAME} {ZH_LINE}</a>')
    if path == "/":
        text = re.sub(r"(<body[^>]*>)", rf'\1\n  <h1 class="sr-only">{NEW_NAME} {ZH_LINE}</h1>', text, count=1)
        text = add_wordmark(text)
    text = text.replace(OLD_NAME, f"{NEW_NAME} {ZH_LINE}")
    return head_insert(text, '<link rel="manifest" href="/manifest.webmanifest">')


DISCLAIMER = "示意图，非测绘地图，未经审图。"
CREDIT = "由 {who} 制作并持续更新 · Rosé 是瑰洋 RoseOcean 的 AI · 数字来自官方统计，逐项附原文链接 · 示意图，非测绘地图"
CREDIT_LINK = "https://roseocean.ai/rose?utm_source=chinaciv&utm_medium=footer"
ORG = {"@type": "Organization", "name": "RoseOcean", "url": "https://roseocean.ai/"}
BANNED_WORDS = re.compile(r"qwen|kimi|claude|opus|sonnet|haiku|codex|/Users|incoming/|scratchpad", re.I)


def credit_html(credit_link: str) -> str:
    who = f'<a href="{html.escape(credit_link or CREDIT_LINK, quote=True)}">Rosé</a>'
    return CREDIT.format(who=who)


def add_en_link(text: str, path: str, snip: str | None) -> str:
    """One quiet 'English' link from a Chinese page to its /en/ counterpart (only when that file exists, i.e. when zh_hreflang gave a snippet)."""
    if not snip or path == "/" or '<footer class="cp-foot2">' not in text:
        return text
    m = re.search(r'<link rel="alternate" hreflang="en" href="[^"]*?(/en/[^"]*)">', snip)
    if not m:
        return text
    link = f'<p class="cp-en"><a href="{m.group(1)}" hreflang="en" lang="en">English</a></p>\n    '
    return text.replace('<footer class="cp-foot2">', link + '<footer class="cp-foot2">', 1)


def add_credit(text: str, path: str, credit_link: str) -> str:
    """The credit line in the page's footer; a page with no footer gets it in its own quiet paragraph (hidden on the map page)."""
    line = credit_html(credit_link)
    if '<footer class="cp-foot2">' in text:
        return text.replace("</footer>", f"<p>{line}</p></footer>", 1)
    cls = 'class="sr-only"' if path == "/" else 'class="foot"' if 'class="foot"' in text else 'class="muted"'
    return re.sub(r"</body>", lambda m: f"<p {cls}>{line}</p>\n</body>", text, count=1, flags=re.I)


def scrub_public(out: Path) -> None:
    """Public pages and data name no model, working path or file of the working tree: the working files' names lose their
    qwen_/kimi_ prefix and a 「由 Claude 读取」 note says 「由 Rosé 读取，人工复核」."""
    for rel in ("data/sources.json", "sources/index.html"):
        f = out / rel
        if not f.exists():
            continue
        t = f.read_text(encoding="utf-8")
        t = re.sub(r"(?<![A-Za-z])(?:qwen|kimi)_", "src_", t, flags=re.I)
        t = t.replace("由 Claude 读取", "由 Rosé 读取，人工复核").replace("\\u7531 Claude \\u8bfb\\u53d6", "由 Rosé 读取，人工复核")
        f.write_text(t, encoding="utf-8")
    sj = out / "data" / "sources.json"
    if sj.exists():  # keep the file's own escaping style: re-dump it parsed
        raw = sj.read_text(encoding="utf-8")
        sj.write_text(json.dumps(json.loads(raw), ensure_ascii="\\u" in raw, separators=(",", ":") if ", " not in raw[:300] else (", ", ": ")), encoding="utf-8")
    for p in sorted(out.rglob("*")):
        # robots.txt must name the crawlers (ClaudeBot is one): that is the only file allowed a model's name
        if p.is_file() and p.name != "robots.txt" and p.suffix in (".html", ".json", ".txt", ".xml", ".csv", ".md", ".webmanifest", ".js", ".css", ""):
            t = p.read_text(encoding="utf-8", errors="ignore")
            for m in BANNED_WORDS.finditer(t):
                raise SystemExit(f"seo_export: {p.relative_to(out)} names {m.group(0)!r}")


def jsonld_tag(obj) -> str:
    body = json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{body}\n</script>'


def with_creator(ld: dict) -> dict:
    return {**ld, "creator": dict(ORG), "publisher": dict(ORG)}


def page_ld(text: str, path: str, host: str, site_name: str):
    """Pages with no Dataset of their own (index, ranking list, updates): a WebPage that names its maker."""
    h1 = re.search(r"<h1>(.*?)</h1>", text, re.S)
    if not h1:
        return None
    return {"@context": "https://schema.org", "@type": "WebPage", "name": html.unescape(TAG_RE.sub("", h1.group(1))),
            "url": host + path, "inLanguage": "en" if path == "/about/" else "zh-CN", "isPartOf": {"@type": "WebSite", "name": site_name, "url": host + "/"}}


def years_in(text: str):
    return sorted(set(re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", text)))


def dataset_ld(text: str, path: str, host: str, site_name: str):
    h1 = re.search(r"<h1>(.*?)</h1>", text, re.S)
    desc = meta_content(text, "name", "description")
    if not h1 or not desc:
        return None
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": html.unescape(TAG_RE.sub("", h1.group(1))),
          "description": f"{desc} {DISCLAIMER}", "url": host + path, "inLanguage": "zh-CN", "isAccessibleForFree": True,
          "includedInDataCatalog": {"@type": "DataCatalog", "name": site_name, "url": host + "/"},
          "isBasedOn": host + "/sources/", "license": open_data.LICENSE_URL, "creditText": open_data.ATTRIBUTION}
    if re.fullmatch(r"/c/\d{6}/", path):
        ld["name"] = f"{ld['name']}的主要统计数字"
        ys = years_in(desc)
        place = place_ld(text, host)
        if place:
            ld["spatialCoverage"] = place
    else:
        # the year, with or without the 来源 link after it (every row has one since the 直辖市 got a bulletin row)
        ys = sorted({y for y in re.findall(r'<td class="rk-y">(\d{4})(?!\d)', text)})
        foot = re.search(r'cp-foot2"><p>(数据来源[^<]*)</p>', text)
        if foot:
            ld["citation"] = html.unescape(foot.group(1))
    if ys:
        ld["temporalCoverage"] = ys[0] if ys[0] == ys[-1] else f"{ys[0]}/{ys[-1]}"
    if checked_date(text):
        ld["dateModified"] = checked_date(text)
    return ld


CHECKED_RE = re.compile(r'<p class="cp-checked">(?:最近核对|Last checked) (\d{4}-\d{2}-\d{2})')


def checked_date(text: str):
    """The 最近核对 date a page shows (written by the build from data/manual/city_checked.csv), or None."""
    m = CHECKED_RE.search(text)
    return m.group(1) if m else None


def city_extra_ld(text: str, path: str, host: str) -> list:
    """FAQPage and BreadcrumbList of a city page, parsed from the HTML the build wrote (the 问 Rosé block and the breadcrumb),
    so they hold exactly what the page shows. Neither carries a creator: they describe the page, not a dataset."""
    out = []
    qa = re.search(r'<section class="cp-sec cp-qa" id="ask-rose">.*?<dl>(.*?)</dl>', text, re.S)
    if qa:
        pairs = re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", qa.group(1), re.S)
        if pairs:
            out.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": html.unescape(TAG_RE.sub("", q)),
                 "acceptedAnswer": {"@type": "Answer", "text": html.unescape(TAG_RE.sub("", a))}} for q, a in pairs]})
    nav = re.search(r'<nav class="cp-crumb"[^>]*>(.*?)</nav>', text, re.S)
    if nav:
        items = []
        for pos, (href, label) in enumerate(re.findall(r'<a href="([^"]+)">(.*?)</a>', nav.group(1), re.S), start=1):
            items.append({"@type": "ListItem", "position": pos, "name": html.unescape(TAG_RE.sub("", label)), "item": host + html.unescape(href)})
        cur = re.search(r'<span aria-current="page">(.*?)</span>', nav.group(1), re.S)
        if cur and items:
            items.append({"@type": "ListItem", "position": len(items) + 1, "name": html.unescape(TAG_RE.sub("", cur.group(1))), "item": host + path})
            out.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items})
    return out


def place_ld(text: str, host: str):
    """The Place a city page is about, inside the province it sits in (the page's own breadcrumb); no geo: the files hold map positions only."""
    nav = re.search(r'<nav class="cp-crumb"[^>]*>(.*?)</nav>', text, re.S)
    cur = re.search(r'<span aria-current="page">(.*?)</span>', nav.group(1), re.S) if nav else None
    if not cur:
        return None
    links = re.findall(r'<a href="(?:/c/#p-[^"]+|/p/\d{6}/)">(.*?)</a>', nav.group(1), re.S)
    parent = ({"@type": "AdministrativeArea", "name": html.unescape(TAG_RE.sub("", links[0])), "containedInPlace": {"@type": "Country", "name": "中国"}}
              if links else {"@type": "Country", "name": "中国"})
    return {"@type": "Place", "name": html.unescape(TAG_RE.sub("", cur.group(1))), "containedInPlace": parent}


NOSCRIPT = """<noscript>
    <div style="max-width:42rem;margin:0 auto;padding:16px;font:16px/1.6 system-ui,sans-serif;color:#e8dcc0;background:#131e2a;position:relative;z-index:10">
      <p>{name}是用官方统计数据画成的中国六边形策略地图：点城市，看人口、经济和产出，每个数字都注明出处和年份，没有的数字不显示。地图需要打开脚本才能显示，下面的页面不需要。</p>
      <p><a href="/c/">全部城市页（{n} 个）</a>　<a href="/rank/">城市排行</a>　<a href="/sources/">方法与来源</a>　<a href="/about/">About (English)</a></p>
    </div>
  </noscript>"""


def llms_txt(host: str, name: str, n_city: int, ranks: list, n_econ: int = 0, n_prov: int = 0) -> str:
    lines = [f"# {name}", "",
             f"> {name} is a Chinese-language strategy-game style hex map of China drawn from official statistics. "
             "It is an explorer of published figures, not a game and not a surveyed map.",
             f"> {name}：用官方统计数据画成的中国六边形策略地图，每个数字注明年份和出处；是数据浏览器，不是游戏，也不是测绘地图。", "",
             "## Pages",
             f"- {host}/ : the map (needs JavaScript)",
             f"- {host}/c/<6-digit administrative code>/ : one page per city, {n_city} city pages in all ({n_econ} of those cities have economy figures); {host}/c/ lists them",
             *province_export.llms_lines(host, n_prov),
             f"- {host}/rank/<measure>/ : rankings; measures: " + ", ".join(ranks),
             f"- {host}/c/<code>/index.md : the same city figures as plain Markdown (no JavaScript), each with year and official source link",
             f"- {host}/data/ : open data page (licence, downloads, how to read)",
             f"- {host}/data/cities.csv : open data, one row per city with its source link (licence and canonical note in {host}/data/cities-README.txt)",
             f"- {host}/data/{open_data.JSON_NAME} : the same figures as JSON, each with value, unit, year and source (economy and census-profile figures also carry a source link)",
             f"- {host}/api/v1/index.json : static JSON API (CORS open): {host}/api/v1/cities.json, {host}/api/v1/c/<6-digit code>.json, {host}/api/v1/rank/<measure>.json; description: {host}/api/v1/openapi.json (OpenAPI 3.1)",
             f"- {host}/llms-full.txt : every city's headline figures, year, source link and page URL in one plain-text file",
             f"- {host}/sources/ : method and every source (Chinese)",
             f"- {host}/updates/ : update log (Chinese), with an Atom feed at {host}/updates/feed.xml",
             f"- {host}/about/ : the story of the project (English)", "",
             "## English",
             f"- {host}/en/ : English home of the data pages (the map itself is Chinese)",
             f"- {host}/en/c/ : English index of all cities; {host}/en/c/<6-digit administrative code>/ : one English page per city, same figures, year and official source link as the Chinese page",
             f"- {host}/en/rank/ : English rankings; {host}/en/rank/<measure>/ : one measure",
             "- Each English page and its Chinese twin link to each other with hreflang.", "",
             "## Sourcing rule",
             "- City figures are copied from official publications (statistical bulletins, yearbooks, the census) and each carries its own year. Years differ between cities.",
             "- A blank is 无数据 (no data): a missing figure is never filled in. Some map lenses are derived from published figures and are labelled 推算.",
             "- The map is a schematic hex grid, not a surveyed or officially reviewed map.", "",
             "## Licence",
             f"- {open_data.LICENCE_EN}",
             f"- {open_data.LICENCE_ZH}", "",
             "## How to cite",
             f"- Cite the city or ranking page and the original publisher named on it, e.g. \"{name}, {host}/c/110000/\" plus the official source and year shown there.",
             "- Made and kept up to date by Rosé, RoseOcean's AI (https://roseocean.ai/). Several models fetch and blind-check each figure against official sources.",
             "- Origin: a China version of Andrej Karpathy's usaciv (MIT). The data, changes and errors here are this site's own.", ""]
    return "\n".join(lines)

AI_BOTS = ("GPTBot", "ChatGPT-User", "OAI-SearchBot", "ClaudeBot", "Claude-User", "Claude-SearchBot", "PerplexityBot",
           "Google-Extended", "Bytespider", "Baiduspider", "YisouSpider", "Sogou web spider", "360Spider", "Applebot",
           "Applebot-Extended", "Amazonbot")
CONTENT_SIGNAL = "Content-Signal: search=yes, ai-input=yes, ai-train=yes"
ECON = (("gdp_yi", "地区生产总值", "亿元"), ("primary_yi", "第一产业增加值", "亿元"), ("secondary_yi", "第二产业增加值", "亿元"),
        ("tertiary_yi", "第三产业增加值", "亿元"), ("gdp_per_capita_yuan", "人均地区生产总值", "元"),
        ("population_wan", "常住人口（公报）", "万人"), ("budget_revenue_yi", "一般公共预算收入", "亿元"),
        ("retail_yi", "社会消费品零售总额", "亿元"), ("income_urban_yuan", "城镇居民人均可支配收入", "元"),
        ("income_rural_yuan", "农村居民人均可支配收入", "元"), ("income_all_yuan", "居民人均可支配收入", "元"))
CENSUS = (("age_0_14", "0-14岁占比", "%"), ("age_15_59", "15-59岁占比", "%"), ("age_60_plus", "60岁及以上占比", "%"),
          ("age_65_plus", "65岁及以上占比", "%"), ("urban_share", "城镇人口比重", "%"), ("college_per_100k", "大专及以上人口", "人/10万人"),
          ("sex_ratio", "性别比（女=100）", ""))
URBAN_BUILD = (("road_km", "城市道路长度", "公里"), ("road_area_wan_m2", "城市道路面积", "万平方米"), ("water_pct", "用水普及率", "%"),
               ("gas_pct", "燃气普及率", "%"), ("sewage_pct", "污水处理率", "%"), ("green_cover_pct", "建成区绿化覆盖率", "%"),
               ("park_green_m2", "人均公园绿地面积", "平方米"))
URBAN_METRO = (("built_km", "轨道交通建成线路", "公里"), ("building_km", "轨道交通在建线路", "公里"),
               ("built_stations", "轨道交通建成车站", "个"), ("building_stations", "轨道交通在建车站", "个"))
CSV_COLS = ["code", "name", "type", "page_url", "population_census", "population_year", "population_note", "economy_year"] + \
           [k for k, _, _ in ECON] + ["preliminary_fields", "economy_source", "economy_source_url", "checked_on"] + \
           ["urban_year"] + [k for k, _, _ in URBAN_BUILD] + [f"metro_{k}" for k, _, _ in URBAN_METRO] + ["urban_source_url"]


def robots_txt(host: str) -> str:
    blocks = "".join(f"User-agent: {b}\nAllow: /\n\n" for b in AI_BOTS)
    return f"User-agent: *\nAllow: /\n{CONTENT_SIGNAL}\n\n{blocks}Sitemap: {host}/sitemap.xml\n"


def municipal_economy(d: dict, city: dict | None):
    """What a 直辖市's page shows as its 地区生产总值: cities.json's `gdp` / `gdp_year` (a change of unit, yuan to 亿元), taken
    from the province record (`figures_from == "province"`). Its year, value and source are the 《中国统计年鉴》 volume that prints
    that year in the page's own 历年数据 table. Nothing is computed; None when the page shows no such figure."""
    if not city or city.get("figures_from") != "province" or city.get("gdp_estimated"):
        return None
    year, gdp = city.get("gdp_year"), city.get("gdp")
    if not year or not isinstance(gdp, (int, float)) or isinstance(gdp, bool):
        return None
    h = d.get("history") or {}
    cell = next((p for p in ((h.get("provinces") or {}).get(d["code"]) or {}).get("series", {}).get("gdp", []) if p.get("year") == year), None)
    vol = ((h.get("volumes") or {}).get("gdp") or {}).get(str(cell.get("volume"))) if cell and not cell.get("bulletin") else None
    if not cell or not vol:
        return None
    try:
        val = float(cell["value"])
    except (TypeError, ValueError):
        return None
    if abs(val - gdp / 1e8) > 0.005:  # the page prints the history cell; they must be the same figure
        return None
    return {"year": year, "gdp_yi": val, "preliminary": ["gdp_yi"] if "初步核算数" in (vol.get("note") or "") else [],
            "source_table": f"国家统计局《中国统计年鉴》{cell['volume']} 卷 表 {vol.get('table')} {vol.get('title')}", "source_url": vol.get("url") or ""}


def city_records(out: Path):
    """Each city's data file, with `city_economy` filled for a 直辖市 from what its page shows (municipal_economy)."""
    cj = out / "data" / "cities.json"
    cities = {c["code"]: c for c in json.loads(cj.read_text(encoding="utf-8"))} if cj.exists() else {}
    for f in sorted((out / "data" / "c").glob("[0-9]*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if not d.get("city_economy"):
            d["city_economy"] = municipal_economy(d, cities.get(d["code"]))
        yield d


def city_markdown(d: dict, host: str) -> str:
    e, c = d.get("city_economy"), d.get("census_people")
    L = [f"# {d['name']}（{d.get('type') or ''}）— ChinaCiv 中国文明地图", "",
         f"Page: {host}/c/{d['code']}/ · Administrative code: {d['code']} · All city data (CSV): {host}/data/cities.csv"
         + (f" · 最近核对 {d['checked_on']}" if d.get("checked_on") else ""), open_data.LICENCE_EN, ""]
    pop = d.get("population") if d.get("population_source") == "census2020" else None  # an estimate is written apart, labelled
    L += ["## 人口 / Population", ""]
    if pop:
        L.append(f"- 常住人口：{pop:,} 人（{d.get('population_year') or 2020} 年第七次全国人口普查；{d.get('population_note') or '来源见 ' + host + '/sources/'}）")
    elif d.get("population"):  # as the page shows it: an estimate, labelled, never a census count
        L.append(f"- 人口（估计）：约 {round(d['population'] / 1e4):,} 万人（估计，来源 Natural Earth，无单一年份，非普查数）")
    else:
        L.append("- 无数据")
    L += ["", "## 经济 / Economy", ""]
    if e:
        pre = set(e.get("preliminary") or [])
        L.append(f"Year: {e['year']}. Source: {e.get('source_table') or ''} <{e.get('source_url') or ''}>")
        L.append("")
        for k, label, unit in ECON:
            if e.get(k) is not None:
                L.append(f"- {label}：{e[k]:,} {unit}（{e['year']} 年{'，快报/初步数' if k in pre else ''}）")
    else:
        L.append("- 无数据（官方来源未找到或未录入）")
    if c:
        L += ["", f"## 人口结构（{c['year']} 年普查）", "", f"Source: {c.get('source') or ''} <{c.get('source_url') or ''}>", ""]
        L += [f"- {label}：{c[k]}{unit if unit == '%' else ' ' + unit}".rstrip() for k, label, unit in CENSUS if c.get(k) is not None]
    L += ["", f"Method and all sources: {host}/sources/ · Rankings: {host}/rank/", ""]
    return "\n".join(L)


def cities_csv(out: Path, host: str) -> str:
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLS)
    for d in city_records(out):
        e = d.get("city_economy") or {}
        row = [d["code"], d["name"], d.get("type") or "", f"{host}/c/{d['code']}/",
               d.get("population") if d.get("population_source") == "census2020" else "", d.get("population_year") or (2020 if d.get("population_source") == "census2020" else ""),
               d.get("population_note") or (f"估计：约 {round(d['population'] / 1e4):,} 万人（Natural Earth，非普查数）" if d.get("population") and d.get("population_source") != "census2020" else ""), e.get("year", "")] + [e.get(k, "") if e.get(k) is not None else "" for k, _, _ in ECON]
        row += [";".join(e.get("preliminary") or []), e.get("source_table", ""), e.get("source_url", ""), d.get("checked_on") or ""]
        u = d.get("urban") or {}
        ub, um = u.get("build") or {}, u.get("metro") or {}
        cell = lambda blk, k: (blk.get("figures") or {}).get(k) or ""  # noqa: E731  a blank stays blank, never 0
        row += [u.get("year", "") if (ub or um) else ""] + [cell(ub, k) for k, _, _ in URBAN_BUILD] + [cell(um, k) for k, _, _ in URBAN_METRO]
        row += [(ub or um).get("source_url", "")]
        w.writerow(row)
    return buf.getvalue()


def write_ai_files(out: Path, host: str) -> None:
    """Plain-text twins for agents that do not run JavaScript: c/<code>/index.md and data/cities.csv."""
    for d in city_records(out):
        (out / "c" / d["code"] / "index.md").write_text(city_markdown(d, host), encoding="utf-8")
    (out / "data" / "cities.csv").write_text(cities_csv(out, host), encoding="utf-8")
    province_export.write_md(out, host)
    src = out / "sources" / "index.html"
    t = src.read_text(encoding="utf-8")
    link = (f'<p class="muted">开放数据：<a href="/data/">下载页</a>，<a href="/data/cities.csv">全部城市数字（CSV，每行注明来源链接）</a>；'
            f'每个城市页另有纯文本版 /c/&lt;代码&gt;/index.md；<a href="/llms.txt">llms.txt</a>。</p>\n      '
            f'<p class="muted">{html.escape(open_data.LICENCE_ZH)}</p>\n    ')
    if "/data/cities.csv" not in t and '<h2>来源</h2>' in t:
        src.write_text(t.replace('<h2>来源</h2>', '<h2>来源</h2>\n      ' + link.strip(), 1), encoding="utf-8")


def apply(out: Path, canonical: str | None, index: bool, brand: bool, cf_token: str = "", credit_link: str = "") -> None:
    host = canonical.rstrip("/") if canonical else None
    name = f"{NEW_NAME} {ZH_LINE}" if brand else OLD_NAME
    n_econ = n_gdp_cities(out)
    recs = {d["code"]: d for d in city_records(out)} if (out / "data" / "c").is_dir() else {}
    n_pages = len(list((out / "c").glob("[0-9]*/index.html")))
    urls = []
    province_export.link_city_crumbs(out)  # each city page's province crumb points to its /p/ page
    if index:  # the /data/ page must exist before the page loop gives it its canonical link, robots meta and JSON-LD
        open_data.write(out, host, list(recs.values()))
    for p, path in pages(out):
        text = p.read_text(encoding="utf-8")
        if host:
            for old in OLD_HOSTS:
                text = text.replace(old, host)
            if host != "https://chinaciv.ai":  # /about/ names the live host in meta content and JSON-LD "url" only; body text keeps it
                text = text.replace('content="https://chinaciv.ai', f'content="{host}')
            text = re.sub(r'\s*<link\s+rel=["\']canonical["\'][^>]*>', "", text, flags=re.I)
            text = head_insert(text, f'<link rel="canonical" href="{host + path}">')
            if 'rel="apple-touch-icon"' not in text:  # pages whose own head has no icon links (city pages)
                text = head_insert(text, '<link rel="icon" href="/favicon.ico" sizes="32x32">\n  <link rel="apple-touch-icon" href="/apple-touch-icon.png">')
            text = set_meta(text, "property", "og:url", host + path)
            if not re.search(r'<meta\s+property=["\']og:image["\']', text, re.I):  # list and info pages: the map's share card
                img = host + "/img/share.jpg"
                text = set_meta(text, "property", "og:image", img)
                text = set_meta(text, "property", "og:image:width", "1200")
                text = set_meta(text, "property", "og:image:height", "630")
                text = set_meta(text, "name", "twitter:image", img)
                text = set_meta(text, "name", "twitter:card", "summary_large_image")  # share.jpg is 1200 x 630
        if brand:
            text = brand_page(text, path, n_pages, n_econ, recs.get(path[3:9]) if re.fullmatch(r"/c/\d{6}/", path) else None)
        is_en = path.startswith("/en/")
        if is_en:
            text = en_pages.activate_ld(text, index)
        if index:
            robots = '<meta name="robots" content="index, follow">'
            text = NOINDEX_RE.sub(lambda m: robots, text, count=1) if NOINDEX_RE.search(text) else head_insert(text, robots)
            ld = []
            if path == "/":
                site = {"@context": "https://schema.org", "@type": "WebSite", "name": NEW_NAME if brand else OLD_NAME,
                        "url": host + "/", "inLanguage": "zh-CN", "description": f"用官方统计数据画成的中国六边形地图。{DISCLAIMER}"}
                if brand:
                    site["alternateName"] = ZH_LINE
                ld.append(site)
                text = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + "\n  " + NOSCRIPT.format(name=name, n=n_pages), text, count=1)
            elif province_export.is_province_path(path):
                d = province_export.dataset_ld(text, path, host, NEW_NAME if brand else OLD_NAME, DISCLAIMER)
                if d:
                    ld.append(d)
            elif re.fullmatch(r"/c/\d{6}/", path) or re.fullmatch(r"/rank/[a-z0-9-]+/", path) or re.fullmatch(r"/compare/[a-z0-9-]+/", path) or path == "/data/":
                d = dataset_ld(text, path, host, NEW_NAME if brand else OLD_NAME)
                if d and path != "/data/":
                    d = dsld.extend(d, text, path, host)
                if d:
                    ld.append(open_data.extend_dataset_ld(d, list(recs.values()), host) if path == "/data/" else d)
            elif path in ("/c/", "/rank/", "/updates/", "/about/"):
                d = page_ld(text, path, host, NEW_NAME if brand else OLD_NAME)
                if d:
                    ld.append(d)
                r = dsld.rank_index(text, path, host, NEW_NAME if brand else OLD_NAME) if path == "/rank/" else None
                if r:
                    ld[-1:] = [r]  # the ranking index is a Dataset, not a WebPage: still one block
            if not is_en:
                snip = en_pages.zh_hreflang(path, host, out)
                if snip:
                    text = head_insert(text, snip)
                    text = add_en_link(text, path, snip)
            ld = [with_creator(o) for o in ld]
            if re.fullmatch(r"/c/\d{6}/", path) or province_export.is_province_path(path):
                text = head_insert(text, f'<link rel="alternate" type="text/markdown" href="{host + path}index.md">')
                ld += city_extra_ld(text, path, host)
            for obj in ld:
                text = head_insert(text, jsonld_tag(obj))
            urls.append((host + path, checked_date(text)))
        if (index or brand) and not is_en:
            text = add_credit(text, path, credit_link)
            if path == "/c/" and (out / "p").is_dir():
                text = province_export.link_c_index(text)
            if index and path == "/c/":  # one count, named for what it measures
                text = text.replace(f"{n_pages} 个城市的官方统计数字，每个数字", f"{n_pages} 个城市页，其中 {n_econ} 个城市有经济数据；每个数字")
        p.write_text(text, encoding="utf-8")

    feed = out / "updates" / "feed.xml"
    if feed.exists():  # the Atom feed is not a page: it follows the host and the brand name like one
        t = feed.read_text(encoding="utf-8")
        if host:
            for old in OLD_HOSTS:
                t = t.replace(old, host)
        if brand:
            t = t.replace(OLD_NAME, f"{NEW_NAME} {ZH_LINE}")
        feed.write_text(t, encoding="utf-8")
    if host:
        # the visit counter names its host and carries the old account's token: point it at the new host, and drop the
        # token unless a new one is given (no token means no counter)
        bare = host.split("//", 1)[1]
        aj = out / "js" / "analytics.js"
        if aj.exists():
            t = aj.read_text(encoding="utf-8")
            for old in OLD_HOSTS:
                t = t.replace(old.split("//", 1)[1], bare)
            t, n = re.subn(r'\{"token": "[0-9a-f]*"\}', '{"token": "%s"}' % cf_token, t)
            if n != 1:
                raise SystemExit("seo_export: analytics token line not found")
            aj.write_text(t, encoding="utf-8")
        for p in out.rglob("*"):
            if p.is_file() and p.suffix in (".html", ".js", ".mjs", ".json", ".css", ".txt", ".xml", ".webmanifest", ""):
                s = p.read_text(encoding="utf-8", errors="ignore")
                for old in OLD_HOSTS:
                    if old.split("//")[-1] in s:
                        raise SystemExit(f"seo_export: {p.relative_to(out)} still names {old.split('//')[-1]}")

    nf = out / "404.html"
    if (index or brand) and nf.exists():
        t = nf.read_text(encoding="utf-8")
        nf.write_text(t.replace("</main>", f'<p style="font-size:13px;opacity:.7">{credit_html(credit_link)}</p></main>', 1), encoding="utf-8")
    if brand and nf.exists():
        nf.write_text(nf.read_text(encoding="utf-8").replace(OLD_NAME, NEW_NAME), encoding="utf-8")
    if brand:
        manifest = {"name": NEW_NAME, "short_name": NEW_NAME, "description": f"{ZH_LINE}：用官方统计数据画成的中国六边形地图",
                    "lang": "zh-CN", "start_url": "/", "display": "browser",
                    "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                              {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"}]}
        (out / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if index:
        (out / "robots.txt").write_text(robots_txt(host))
        write_ai_files(out, host)
        body = "".join(f"  <url><loc>{html.escape(u)}</loc>{f'<lastmod>{day}</lastmod>' if day else ''}</url>\n" for u, day in urls)
        (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                         '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n")
        ranks = sorted(d.name for d in (out / "rank").iterdir() if d.is_dir())
        (out / "llms.txt").write_text(llms_txt(host, name, n_pages, ranks, n_econ, len(province_export.records(out))), encoding="utf-8")
        # the no-index response headers would cancel the robots meta, so they go
        vj = out / "vercel.json"
        vj.write_text(re.sub(r'\s*\{ "key": "X-Robots-Tag"[^}]*\},', "", vj.read_text()))
        hd = out / "_headers"
        hd.write_text("".join(l + "\n" for l in hd.read_text().splitlines() if "X-Robots-Tag" not in l))
    if index or brand:
        scrub_public(out)
