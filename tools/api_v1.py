"""Static JSON API of the indexable export: /api/v1/cities.json, /api/v1/c/<code>.json, /api/v1/rank/<measure>.json,
/api/v1/index.json and /api/v1/openapi.json (docs/spec/AI-NATIVE-1.md rows 3 and 6).

Built from the same checked city records as data/cities-open.json (open_data.city_json) and the same ranking tables as
/rank/ (pipeline/build/rankings.py), so no value exists here that is not in the published open data (some, such as the
industry breakdown, are in data/cities-open.json but not printed on the city page). A missing value is null, never 0.
"""
import json
import re
import time
from pathlib import Path

try:
    from tools import open_data
except ImportError:  # run as a script from civ/
    import open_data

PRELIM = re.compile(r"初步|快报|＊|\*")
CACHE = "public, max-age=3600"
HEADERS = f"/api/*\n  Access-Control-Allow-Origin: *\n  Content-Type: application/json; charset=utf-8\n  Cache-Control: {CACHE}\n"


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"


def number(v):
    """A history cell is printed as text ('5809.9'); the number it spells, or the text itself when it is not one."""
    if isinstance(v, str):
        try:
            f = float(v.replace(",", ""))
        except ValueError:
            return v
        return int(f) if f.is_integer() and "." not in v else f
    return v


def with_prelim(city: dict) -> dict:
    """Every figure object carries `preliminary` (census and population figures are never preliminary)."""
    for blk in ("economy", "census_people", "urban"):
        for fig in ((city.get(blk) or {}).get("figures") or {}).values():
            fig.setdefault("preliminary", False)
    for kind in ("airports", "ports"):
        for hub in (city.get("urban") or {}).get(kind) or []:
            for fig in hub["figures"].values():
                fig.setdefault("preliminary", False)
    if city.get("population"):
        city["population"].setdefault("preliminary", False)
    return city


def history(d: dict) -> list | None:
    """The 历年数据 table of the city page as [{key, label, unit, series: [{year, value, unit, source, source_url, preliminary}]}]."""
    h = d.get("history")
    if not h:
        return None
    out = []
    if isinstance(h.get("indicators"), list):  # 地级市: one source text per indicator, links per year
        for it in h["indicators"]:
            links = {str(l.get("years")): l.get("url") for l in it.get("source_links") or []}
            out.append({"key": it["key"], "label": it["label"], "unit": it["unit"], "series": [
                {"year": s["year"], "value": number(s["value"]), "unit": it["unit"], "source": it.get("source") or None,
                 "source_url": links.get(str(s["year"])), "preliminary": bool(PRELIM.search(s.get("note") or ""))} for s in it["series"]]})
        return out or None
    prov = (h.get("provinces") or {}).get(d["code"])  # 直辖市: figures from 分省 tables, bulletins and notices
    if not prov:
        return None
    for key, pts in (prov.get("series") or {}).items():
        meta = (h.get("indicators") or {}).get(key) or (h.get("extra") or {}).get(key) or {}
        series = []
        for s in pts:
            src = url = None
            pre = False
            if s.get("bulletin"):
                b = (h.get("bulletins") or {}).get(d["code"]) or {}
                src, url, pre = b.get("title"), b.get("url"), bool(PRELIM.search(b.get("basis") or ""))
            elif s.get("volume") is not None:
                v = ((h.get("volumes") or {}).get(key) or {}).get(str(s["volume"])) or {}
                src, url = f"国家统计局《中国统计年鉴{s['volume']}》表 {v.get('table')} {v.get('title')}" if v else None, v.get("url")
            else:
                v = (meta.get("sources") or {}).get(str(s["year"])) or {}
                src, url = v.get("title"), v.get("url")
            series.append({"year": s["year"], "value": number(s["value"]), "unit": meta.get("unit"), "source": src,
                           "source_url": url, "preliminary": pre})
        out.append({"key": key, "label": meta.get("label") or key, "unit": meta.get("unit"), "series": series})
    return out or None


def rank_files(out: Path, host: str, recs: dict, generated: str) -> dict:
    """{slug: document}: the ranking tables /rank/ is built from (rankings.build_tables over data/cities.json)."""
    rk = open_data._rankings()
    cities = json.loads((out / "data" / "cities.json").read_text(encoding="utf-8"))
    tables = rk.build_tables(cities)
    docs = {}
    for m in rk.MEASURES:
        t = tables[m["slug"]][rk.VIEW_LATEST]
        rows = []
        for r in t["rows"]:
            c, v = r["city"], r["cell"]
            url = None
            if m["kind"] == "econ":
                rec = (recs.get(c["code"]) or {}).get("city_economy") if v["muni"] else \
                    next((x for x in rk.lenses_cn._records(c) if x.get("year") == v["year"] and x.get(m["field"]) is not None), None)
                url = (rec or {}).get("source_url") or None
            elif m["kind"] == "syl":
                url = rk.syl.LINK_SYL
            elif m["kind"] == "urban":
                url = rk.urban.hub_sources()[m["hub"]][1] if m.get("hub") else rk.urban.MOHURD_LINK
            rows.append({"rank": r["rank"], "code": c["code"], "name": c["name"], "value": v["value"], "unit": m["unit"], "year": v["year"],
                         "preliminary": v["prelim"], "source_url": url})
        docs[m["slug"]] = {"version": "v1", "licence": open_data.LICENSE_URL, "attribution": open_data.ATTRIBUTION, "generated": generated,
                           "measure": m["slug"], "name": m["name"], "unit": m["unit"], "page": f"{host}/rank/{m['slug']}/",
                           "count": len(rows), "no_data_count": len(t["nodata"]), "rows": rows}
    return docs


def openapi(host: str, slugs: list) -> dict:
    ref = lambda n: {"$ref": f"#/components/schemas/{n}"}  # noqa: E731
    ok = lambda n, d: {"200": {"description": d, "content": {"application/json": {"schema": ref(n)}}}}  # noqa: E731
    return {
        "openapi": "3.1.0",
        "info": {"title": "ChinaCiv open data API", "version": "v1",
                 "description": "Static, read-only JSON of official Chinese city statistics. Every figure carries value, unit, year, source and, when known, "
                                "source_url; preliminary is true for figures their source marks as preliminary. A missing value is null, never 0. "
                                f"Licence: {open_data.LICENSE_NAME}; attribution \"{open_data.ATTRIBUTION}\". The official figures remain their publishers'.",
                 "license": {"name": open_data.LICENSE_NAME, "url": open_data.LICENSE_URL}},
        "servers": [{"url": host}],
        "paths": {
            "/api/v1/index.json": {"get": {"operationId": "listEndpoints", "summary": "List the endpoints", "responses": ok("Index", "Endpoint list")}},
            "/api/v1/cities.json": {"get": {"operationId": "listCities", "summary": "Every city with its latest checked figures", "responses": ok("Cities", "All cities")}},
            "/api/v1/c/{code}.json": {"get": {"operationId": "getCity", "summary": "One city: latest figures and year-by-year history",
                                              "parameters": [{"name": "code", "in": "path", "required": True, "description": "6-digit administrative code",
                                                              "schema": {"type": "string", "pattern": "^[0-9]{6}$"}}],
                                              "responses": {**ok("City", "One city"), "404": {"description": "No such city"}}}},
            "/api/v1/rank/{measure}.json": {"get": {"operationId": "getRanking", "summary": "One ranking, best first, ties share a rank",
                                                    "parameters": [{"name": "measure", "in": "path", "required": True, "description": "Measure slug",
                                                                    "schema": {"type": "string", "enum": slugs}}],
                                                    "responses": {**ok("Ranking", "One ranking"), "404": {"description": "No such measure"}}}},
            "/api/v1/openapi.json": {"get": {"operationId": "getOpenApi", "summary": "This description", "responses": {"200": {"description": "OpenAPI 3.1 document"}}}},
        },
        "components": {"schemas": {
            "Figure": {"type": "object", "required": ["value", "unit", "year", "source", "source_url", "preliminary"], "properties": {
                "label": {"type": "string"}, "value": {"type": ["number", "string", "null"]}, "unit": {"type": ["string", "null"]},
                "year": {"type": ["integer", "string", "null"]}, "source": {"type": ["string", "null"]}, "source_url": {"type": ["string", "null"], "format": "uri"},
                "preliminary": {"type": "boolean"}}},
            "City": {"type": "object", "required": ["code", "name", "page_url"], "properties": {
                "code": {"type": "string"}, "name": {"type": "string"}, "name_full": {"type": ["string", "null"]}, "type": {"type": ["string", "null"]},
                "page": {"type": "string", "format": "uri"}, "en_page": {"type": ["string", "null"], "format": "uri"}, "checked_on": {"type": ["string", "null"]},
                "population": {"oneOf": [ref("Figure"), {"type": "null"}]},
                "economy": {"type": ["object", "null"], "properties": {"year": {"type": ["integer", "null"]}, "source": {"type": ["string", "null"]},
                                                                      "source_url": {"type": ["string", "null"]},
                                                                      "figures": {"type": "object", "additionalProperties": ref("Figure")}}},
                "census_people": {"type": ["object", "null"], "properties": {"figures": {"type": "object", "additionalProperties": ref("Figure")}}},
                "urban": {"type": ["object", "null"], "properties": {"year": {"type": "integer"}, "figures": {"type": "object", "additionalProperties": ref("Figure")},
                                                                    "airports": {"type": "array", "items": {"type": "object"}}, "ports": {"type": "array", "items": {"type": "object"}}}},
                "municipal_figures": {"type": ["array", "null"], "items": {"type": "object"}},
                "history": {"type": ["array", "null"], "items": {"type": "object", "properties": {
                    "key": {"type": "string"}, "label": {"type": "string"}, "unit": {"type": ["string", "null"]},
                    "series": {"type": "array", "items": ref("Figure")}}}}}},
            "Envelope": {"type": "object", "required": ["version", "licence", "attribution", "generated"], "properties": {
                "version": {"const": "v1"}, "licence": {"type": "string", "format": "uri"}, "attribution": {"type": "string"}, "generated": {"type": "string"}}},
            "Cities": {"allOf": [ref("Envelope"), {"type": "object", "properties": {"count": {"type": "integer"}, "cities": {"type": "array", "items": ref("City")}}}]},
            "Ranking": {"allOf": [ref("Envelope"), {"type": "object", "properties": {
                "measure": {"type": "string"}, "name": {"type": "string"}, "unit": {"type": "string"}, "page": {"type": "string", "format": "uri"}, "count": {"type": "integer"},
                "rows": {"type": "array", "items": {"type": "object", "properties": {
                    "rank": {"type": "integer"}, "code": {"type": "string"}, "name": {"type": "string"}, "value": {"type": "number"}, "unit": {"type": "string"},
                    "year": {"type": "integer"}, "preliminary": {"type": "boolean"}, "source_url": {"type": ["string", "null"]}}}}}}]},
            "Index": {"allOf": [ref("Envelope"), {"type": "object", "properties": {"endpoints": {"type": "array", "items": {"type": "object"}}}}]},
        }},
    }


def name_index() -> dict:
    """{code: {name_en, pinyin}} from the map's city file, so agents can find a city by English name or pinyin."""
    try:
        from pipeline.build import en_pages
    except ImportError:  # run as a script from tools/
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from pipeline.build import en_pages
    path = Path(__file__).resolve().parent.parent / "web" / "data" / "cities.json"
    out = {}
    for m in json.loads(path.read_text(encoding="utf-8")):
        code = str(m.get("code") or "")
        if len(code) == 6:
            out[code] = {"name_en": en_pages.english_name(m), "pinyin": m.get("pinyin_plain") or None}
    return out


def write(out: Path, host: str, recs: list) -> None:
    api = out / "api" / "v1"
    (api / "c").mkdir(parents=True, exist_ok=True)
    (api / "rank").mkdir(parents=True, exist_ok=True)
    generated = open_data.newest_checked(recs) or time.strftime("%Y-%m-%d")
    env = {"version": "v1", "licence": open_data.LICENSE_URL, "attribution": open_data.ATTRIBUTION, "generated": generated}
    en = lambda code: f"{host}/en/c/{code}/" if (out / "en" / "c" / code / "index.html").is_file() else None  # noqa: E731
    cities = []
    names = name_index()
    for d in recs:
        c = {**with_prelim(open_data.city_json(d, host)), **names.get(d["code"], {})}
        cities.append(c)
        one = {**c, "page": c["page_url"], "en_page": en(d["code"]), "history": history(d)}
        (api / "c" / f"{d['code']}.json").write_text(dumps({**env, "city": one}), encoding="utf-8")
    (api / "cities.json").write_text(dumps({**env, "count": len(cities), "cities": cities}), encoding="utf-8")
    ranks = rank_files(out, host, {d["code"]: d for d in recs}, generated)
    for slug, doc in ranks.items():
        (api / "rank" / f"{slug}.json").write_text(dumps(doc), encoding="utf-8")
    (api / "openapi.json").write_text(json.dumps(openapi(host, list(ranks)), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    endpoints = [{"path": "/api/v1/index.json", "url": f"{host}/api/v1/index.json", "description": "This list"},
                 {"path": "/api/v1/cities.json", "url": f"{host}/api/v1/cities.json", "description": "Every city with its latest checked figures"},
                 {"path": "/api/v1/c/{code}.json", "url": f"{host}/api/v1/c/<6-digit code>.json", "description": "One city with year-by-year history"}] + \
                [{"path": f"/api/v1/rank/{s}.json", "url": f"{host}/api/v1/rank/{s}.json", "description": f"{doc['name']} ranking ({doc['unit']})"} for s, doc in ranks.items()] + \
                [{"path": "/api/v1/openapi.json", "url": f"{host}/api/v1/openapi.json", "description": "OpenAPI 3.1 description"}]
    (api / "index.json").write_text(dumps({**env, "endpoints": endpoints}), encoding="utf-8")
