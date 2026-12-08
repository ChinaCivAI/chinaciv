"""Export steps for the province pages (/p/<6-digit code>/, see pipeline/build/province_pages.py), kept out of seo_export.py so that file
only carries the hooks: the Dataset block, the plain-Markdown twin, the llms.txt lines, and the link from each city page's breadcrumb
to its province page. Everything is read from out/data/p/<code>.json (the record the page was written from), so the Markdown and the
JSON-LD hold exactly what the page shows."""
import html
import json
import re
from pathlib import Path

try:
    from tools import open_data
except ImportError:  # run as a script from civ/
    import open_data

PROV_PATH = re.compile(r"/p/\d{6}/")
CRUMB_LINK = re.compile(r'(<nav class="cp-crumb"[^>]*>.*?)<a href="/c/#p-([A-Za-z]+)">', re.S)
TAG = re.compile(r"<[^>]+>")
YEARS = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")


def records(out: Path) -> list:
    d = out / "data" / "p"
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(d.glob("[0-9]*.json"))] if d.is_dir() else []


def is_province_path(path: str) -> bool:
    return bool(PROV_PATH.fullmatch(path))


def dataset_ld(text: str, path: str, host: str, site_name: str, disclaimer: str):
    """The Dataset of a province page: its figures and 历年数据 table. Years come from the page's own text; sources from its own links."""
    h1 = re.search(r"<h1>(.*?)</h1>", text, re.S)
    m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', text)
    if not h1 or not m:
        return None
    name = html.unescape(TAG.sub("", h1.group(1)))
    body = re.search(r"<main[^>]*>(.*?)</main>", text, re.S)
    ys = sorted(set(YEARS.findall(html.unescape(TAG.sub(" ", body.group(1) if body else "")))))
    based = [host + "/sources/"]
    for u in re.findall(r'href="(https?://[^"]+)"', body.group(1) if body else ""):
        u = html.unescape(u)
        host_of = u.split("/")[2]
        if not any(host_of == h or host_of.endswith("." + h) for h in ("chinaciv.ai", "roseocean.ai")) and u not in based:
            based.append(u)
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": f"{name}的主要统计数字", "description": f"{html.unescape(m.group(1))} {disclaimer}",
          "url": host + path, "inLanguage": "zh-CN", "isAccessibleForFree": True,
          "includedInDataCatalog": {"@type": "DataCatalog", "name": site_name, "url": host + "/"},
          "spatialCoverage": {"@type": "AdministrativeArea", "name": name, "containedInPlace": {"@type": "Country", "name": "中国"}},
          "isBasedOn": based if len(based) > 1 else based[0], "license": open_data.LICENSE_URL, "creditText": open_data.ATTRIBUTION,
          "distribution": [{"@type": "DataDownload", "encodingFormat": "text/markdown", "contentUrl": host + path + "index.md"},
                           {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{host}/data/p/{path.split('/')[2]}.json"}]}
    if ys:
        ld["temporalCoverage"] = ys[0] if ys[0] == ys[-1] else f"{ys[0]}/{ys[-1]}"
    return ld


def markdown(rec: dict, host: str) -> str:
    L = [f"# {rec['name_zh']}（{rec['kind']}）— ChinaCiv 中国文明地图", "",
         f"Page: {host}/p/{rec['code']}/ · Administrative code: {rec['code']} · All provinces: {host}/p/", open_data.LICENCE_EN, ""]
    if not rec["figures"]:
        L += ["## 数据 / Data", "", "- 无数据（国家统计局分省表不含香港、澳门特别行政区和台湾省）", ""]
    else:
        L += ["## 主要数字 / Figures", ""]
        for f in rec["figures"]:
            L.append(f"- {f['label']}：{f['text']} {f['unit']}（{f['year']} 年{'，' + f['note'] if f['note'] else ''}）。来源：{f['source_title']} <{f['source_url']}>")
    h = rec.get("history")
    if h and h.get("bulletin"):
        b = h["bulletin"]
        L += ["", f"## {b['year']} 年数（省统计公报）", ""]
        L += [f"- {f['label']}：{f['value']} {f['unit']}（{b['year']} 年）。来源：{b['title']} <{b['url']}>" for f in b["figures"]]
    if h and h.get("rows"):
        L += ["", "## 历年数据 / History", "", "Values as printed; ＊ = from the province's own bulletin, not the yearbook.", ""]
        cols = h["columns"]
        L += ["| 年份 | " + " | ".join(f"{c['label']}（{c['unit']}）" for c in cols) + " |", "|" + "---|" * (len(cols) + 1)]
        for r in h["rows"]:
            L.append(f"| {r['year']} | " + " | ".join("—" if c is None else c["value"] + ("＊" if c["bulletin"] else "") for c in r["cells"]) + " |")
        L += ["", "「—」= 无数据（不是 0）。Each value links to its source table on the page: " + f"{host}/p/{rec['code']}/"]
    if rec["cities"]:
        L += ["", f"## 城市（{len(rec['cities'])}）", ""]
        for c in rec["cities"]:
            if rec["municipality"] or c.get("gdp_yi") is None:
                L.append(f"- [{c['name']}]({host}/c/{c['code']}/)" + ("" if rec["municipality"] else "：地区生产总值 无数据"))
            else:
                src = f" <{c['source_url']}>" if c.get("source_url") else ""
                L.append(f"- [{c['name']}]({host}/c/{c['code']}/)：地区生产总值 {c['text']} 亿元（{c['year']} 年{'，初步核算数' if c['preliminary'] else ''}）{src}")
    L += ["", f"Method and all sources: {host}/sources/", ""]
    return "\n".join(L)


def write_md(out: Path, host: str) -> int:
    recs = records(out)
    for rec in recs:
        (out / "p" / rec["code"] / "index.md").write_text(markdown(rec, host), encoding="utf-8")
    return len(recs)


def llms_lines(host: str, n: int) -> list:
    if not n:
        return []
    return [f"- {host}/p/<6-digit administrative code>/ : one page per province-level unit, {n} in all (31 provinces, autonomous regions and municipalities with national-table figures; Hong Kong, Macao and Taiwan are listed with 无数据); {host}/p/ lists them",
            f"- {host}/p/<code>/index.md : the same province figures and 历年数据 table as plain Markdown, each figure with year and official source link"]


def link_city_crumbs(out: Path) -> int:
    """In each exported city page, the province crumb (/c/#p-GD) points to the province page (/p/440000/) when there is one."""
    states = out / "data" / "states.json"
    if not states.is_file() or not (out / "p").is_dir():
        return 0
    code = {s["abbr"]: f"{s['code']}0000" for s in json.loads(states.read_text(encoding="utf-8"))}
    n = 0
    for p in (out / "c").glob("[0-9]*/index.html"):
        t = p.read_text(encoding="utf-8")
        new = CRUMB_LINK.sub(lambda m: m.group(1) + (f'<a href="/p/{code[m.group(2)]}/">' if m.group(2) in code and (out / "p" / code[m.group(2)]).is_dir()
                                                      else f'<a href="/c/#p-{m.group(2)}">'), t, count=1)
        if new != t:
            p.write_text(new, encoding="utf-8")
            n += 1
    return n


def link_c_index(text: str) -> str:
    """The /c/ index offers the province pages beside the rankings."""
    old = '<a class="cp-btn cp-ghost" href="/rank/">城市排行</a></p>'
    return text.replace(old, '<a class="cp-btn cp-ghost" href="/rank/">城市排行</a><a class="cp-btn cp-ghost" href="/p/">省级页面</a></p>', 1)
