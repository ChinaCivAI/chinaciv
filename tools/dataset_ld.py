"""Fill out the Dataset JSON-LD that seo_export writes for city pages (/c/<code>/) and ranking pages (/rank/<measure>/):
the two downloads of the same figures, the official pages the figures come from, and the licence and credit.
Everything is read from the page's own HTML; a field the page does not show is left out, never guessed."""
import html
import re

try:
    from tools import open_data
except ImportError:  # run as a script from civ/
    import open_data

CITY_RE = re.compile(r"/c/(\d{6})/")
RANK_RE = re.compile(r"/rank/([a-z0-9-]+)/")
LINK_RE = re.compile(r'href="(https?://[^"]+)"')
OWN_HOSTS = ("chinaciv.ai", "roseocean.ai")


def official_links(text: str) -> list:
    """The outside links the page shows (the 来源 links of its figures), without the site's own and the maker's, in page order."""
    seen = []
    for u in LINK_RE.findall(text):
        u = html.unescape(u)
        host = u.split("/")[2] if u.count("/") >= 2 else ""
        if any(host == h or host.endswith("." + h) for h in OWN_HOSTS) or u in seen:
            continue
        seen.append(u)
    return seen


def extend(ld: dict, text: str, path: str, host: str, city_name: str | None = None) -> dict:
    """Add the distributions, the page's official sources and the licence fields to a page's Dataset block (changes and returns it)."""
    city = CITY_RE.fullmatch(path)
    rank = RANK_RE.fullmatch(path)
    if not (city or rank):
        return ld
    if city:
        code = city.group(1)
        name = city_name or str(ld.get("spatialCoverage", {}).get("name", "")).rstrip("市")
        if name:
            ld["name"] = f"{name} 主要经济与人口数据"
        api = f"{host}/api/v1/c/{code}.json"
    else:
        ld["spatialCoverage"] = {"@type": "Place", "name": "中国"}
        api = f"{host}/api/v1/rank/{rank.group(1)}.json"
    ld["license"] = open_data.LICENSE_URL
    ld["creditText"] = open_data.ATTRIBUTION
    ld["isAccessibleForFree"] = True
    ld["inLanguage"] = "zh-CN"
    based = [ld["isBasedOn"]] if isinstance(ld.get("isBasedOn"), str) else list(ld.get("isBasedOn") or [])
    for u in official_links(text):
        if u not in based:
            based.append(u)
    if based:
        ld["isBasedOn"] = based if len(based) > 1 else based[0]
    ld["distribution"] = [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{host}/data/cities.csv"},
                          {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": api}]
    return ld


RANK_TAIL = "每一行注明年份并链接各市官方统计公报或统计年鉴原文；没有数字的城市不排名，也不记为 0。"  # Google wants a Dataset description of 50+ characters


def rank_index(text: str, path: str, host: str, site_name: str):
    """The /rank/ list page: a Dataset of all the ranking tables (the figures behind them are the cities.csv download)."""
    h1 = re.search(r"<h1>(.*?)</h1>", text, re.S)
    m = re.search(r'<meta\s+name=["\']description["\']\s+content="([^"]*)"', text)
    if not h1 or not m:
        return None
    years = sorted(set(re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", html.unescape(m.group(1)))))
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))),
          "description": (lambda t: t if len(t) >= 50 else t + RANK_TAIL)(html.unescape(m.group(1))),
          "url": host + path, "inLanguage": "zh-CN", "isAccessibleForFree": True,
          "includedInDataCatalog": {"@type": "DataCatalog", "name": site_name, "url": host + "/"},
          "isBasedOn": f"{host}/sources/", "license": open_data.LICENSE_URL, "creditText": open_data.ATTRIBUTION,
          "spatialCoverage": {"@type": "Place", "name": "中国"},
          "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{host}/data/cities.csv"}]}
    if years:
        ld["temporalCoverage"] = years[0] if years[0] == years[-1] else f"{years[0]}/{years[-1]}"
    return ld
