"""Update log: web/updates/index.html (更新记录), written from data/manual/changelog.csv.

One CSV row per published version: date (ISO), version (may be empty), summary_zh (one plain sentence of what a visitor
gained). Newest first, grouped by date. A row without a date, without a summary, or whose text names a model, vendor or
internal word (BANNED) stops the build: the page is public. The page is noindex like the rankings pages (the export
tooling switches that off when asked), loads only css/citypage.css and carries the privacy line.
"""

from __future__ import annotations

import csv
import html
import json
import re
from pathlib import Path

from ..core.paths import DATA, WEB
from . import city_checked
from .city_pages import FOOT_LINE, PRIVACY_LINE, SITE_NAME, _enc_url, page_problems, qa_items, site_origin
from .rankings import _head

REQUIRES: list[str] = []
PRODUCES: list[str] = []  # writes web/updates/, not a named file: it is always rebuilt

CHANGELOG = DATA / "manual" / "changelog.csv"
TITLE = "更新记录"
LEAD = "本页列出已发布的每一次数据更新。"
DESC = "中国策略地图已发布的每一次数据更新：日期、版本和新增内容。"
FEED_PATH = "/updates/feed.xml"
FEED_TAG_HOST = "chinaciv.ai"  # the feed ids are tag: URIs of the project's own name, so they never change with the host the files are served from
CITY_NOTE = ("每个城市最近一次对照原件重读并写入的日期，和核对后页面上现在写的数字与来源。早先的数字没有逐条记录，所以这里没有“旧数字”一栏，"
             "只列现在的数字。没有日期的城市（直辖市和尚未重读核对的城市）不在这里。")
# never in the public log (case-insensitive): models, vendors, internal words, paths
BANNED = ("qwen", "kimi", "claude", "vercel", "cloudflare", "千问", "月之暗面", "gpt", "openai", "anthropic", "gemini",
          "prompt", "复核通道", "deployment", "/users/", "incoming", "refs/", ".csv")


def _esc(s) -> str:
    return html.escape(str(s), quote=True)


def read_rows(path: Path = CHANGELOG) -> list[dict]:
    """The log's rows, validated: every row has an ISO date and a summary and no banned word. Raises ValueError."""
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        for n, r in enumerate(csv.DictReader(f), start=2):
            date = (r.get("date") or "").strip()
            version = (r.get("version") or "").strip()
            summary = (r.get("summary_zh") or "").strip()
            if not date:
                raise ValueError(f"changelog line {n}: no date")
            if len(date) != 10 or date[4] != "-" or date[7] != "-" or not (date[:4] + date[5:7] + date[8:]).isdigit():
                raise ValueError(f"changelog line {n}: date {date!r} is not YYYY-MM-DD")
            if not summary:
                raise ValueError(f"changelog line {n}: no summary")
            low = (version + " " + summary).lower()
            for w in BANNED:
                if w in low:
                    raise ValueError(f"changelog line {n}: carries {w!r}")
            rows.append({"date": date, "version": version, "summary": summary, "order": n})
    return rows


COUNT_RE = re.compile(r"有经济数据的城市增至 \d+ 个")


def grouped(rows: list[dict]) -> list[tuple[str, list[dict]]]:
    """[(date, rows)] newest date first; within a date the later CSV line (the later version) comes first."""
    by: dict[str, list[dict]] = {}
    last: dict[str, int] = {}  # the file runs newest first: a date's smallest order is its last publish
    for r in rows:
        if COUNT_RE.search(r["summary"]):
            last[r["date"]] = min(last.get(r["date"], r["order"]), r["order"])
    for r in sorted(rows, key=lambda r: -r["order"]):
        if COUNT_RE.search(r["summary"]) and r["order"] != last[r["date"]]:
            continue  # a count from an earlier publish that day, replaced by the later one
        by.setdefault(r["date"], []).append(r)
    return sorted(by.items(), key=lambda kv: kv[0], reverse=True)


def city_lines(cities: list[dict], checked: dict[str, str]) -> list[dict]:
    """[{date, code, name, text, source, url}] for every city with a current 最近核对 date, newest date first, then in code order.
    The figure is the city's first prepared fact (city_pages.qa_items): its newest 地区生产总值, else 常住人口, else 收入, with its
    year and source link. No old value: none is recorded."""
    by = {c["code"]: c for c in cities}
    out = []
    for code, date in checked.items():
        c = by.get(code)
        items = qa_items(c) if c else []
        if not items:
            continue
        it, name = items[0], c.get("name_full") or c["name"]
        out.append({"date": date, "code": code, "name": c["name"], "text": it["fact"].removeprefix(name + " ") + ("（初步核算数）" if it["prelim"] else ""),
                    "source": it["source"], "url": it["urls"][0]})
    return sorted(out, key=lambda r: (-int(r["date"].replace("-", "")), r["code"]))


def city_section(lines: list[dict]) -> str:
    if not lines:
        return ""
    by: dict[str, list[dict]] = {}
    for r in lines:
        by.setdefault(r["date"], []).append(r)
    parts = []
    for date in sorted(by, reverse=True):
        rows = "".join(f'<tr><th scope="row"><a href="/c/{r["code"]}/">{_esc(r["name"])}</a></th><td>{_esc(r["text"])}</td>'
                       f'<td><a href="{_esc(_enc_url(r["url"]))}" target="_blank" rel="noopener noreferrer">{_esc(r["source"])}</a></td></tr>' for r in by[date])
        parts.append(f'      <h3 id="c-{date}">{_esc(date)} 核对了 {len(by[date])} 个城市</h3>\n'
                     '      <div class="cv-qx-scroll rk-scroll"><table class="cv-qx-t rk-t"><thead><tr><th scope="col">城市</th><th scope="col">现在的数字</th>'
                     f'<th scope="col">来源</th></tr></thead><tbody>{rows}</tbody></table></div>\n')
    return (f'    <section class="cp-sec" id="city-checks"><h2>各市数字核对记录</h2>\n      <p class="muted">{_esc(CITY_NOTE)}</p>\n'
            + "".join(parts) + "    </section>\n")


def feed(rows: list[dict], lines: list[dict], origin: str) -> str:
    """An Atom feed of the log: one entry per date (the day's summaries, and how many cities were re-checked that day)."""
    host = FEED_TAG_HOST
    n_by: dict[str, int] = {}
    for r in lines:
        n_by[r["date"]] = n_by.get(r["date"], 0) + 1
    entries = []
    groups = grouped(rows)
    for date, items in groups:
        text = "\n".join(((r["version"] + " ") if r["version"] else "") + r["summary"] for r in items)
        if n_by.get(date):
            text += f"\n本日核对了 {n_by[date]} 个城市的数字，逐城列表见更新记录页。"
        entries.append(f"  <entry>\n    <title>{_esc(date)} 更新</title>\n    <id>tag:{host},{date}:updates</id>\n"
                       f'    <link rel="alternate" href="{_esc(origin)}/updates/#d-{date}"/>\n'
                       f"    <updated>{date}T00:00:00Z</updated>\n    <content type=\"text\">{_esc(text)}</content>\n  </entry>\n")
    newest = groups[0][0] if groups else "1970-01-01"
    return ('<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="zh-CN">\n'
            f"  <title>{_esc(SITE_NAME)} · {TITLE}</title>\n  <id>tag:{host},updates</id>\n"
            f'  <link rel="self" href="{_esc(origin)}{FEED_PATH}"/>\n  <link rel="alternate" href="{_esc(origin)}/updates/"/>\n'
            f"  <updated>{newest}T00:00:00Z</updated>\n" + "".join(entries) + "</feed>\n")


def page(rows: list[dict], origin: str, lines: list[dict] | None = None) -> str:
    secs = []
    for date, items in grouped(rows):
        lis = "".join(f'<li>{(_esc(r["version"]) + "　") if r["version"] else ""}{_esc(r["summary"])}</li>' for r in items)
        secs.append(f'    <section class="cp-sec" id="d-{date}"><h2>{_esc(date)}</h2>\n      <ul class="rk-list">{lis}</ul></section>\n')
    secs.append(city_section(lines or []))
    head = _head(TITLE, DESC, origin, "/updates/").replace(
        "</head>", f'  <link rel="alternate" type="application/atom+xml" title="{_esc(SITE_NAME)} · {TITLE}" href="{FEED_PATH}">\n</head>', 1)
    return (head + f"""<body class="cp rk">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{SITE_NAME}</a><a class="cp-all" href="/c/">全部城市</a><a class="cp-all" href="/rank/">城市排行</a><a class="cp-all" href="/sources/">方法与来源</a></p>
      <h1>{TITLE}</h1>
    </header>
    <p class="cp-desc">{LEAD}</p>
    <p class="cp-links"><a class="cp-btn" href="/">打开地图</a><a class="cp-btn cp-ghost" href="{FEED_PATH}">订阅（Atom）</a></p>
    <main id="updates">
{"".join(secs)}    </main>
    <footer class="cp-foot2"><p>{_esc(FOOT_LINE)}</p><p>{_esc(PRIVACY_LINE)}</p></footer>
  </div>
</body>
</html>
""")


def build(csv_path: Path = CHANGELOG, web: Path = WEB, origin: str | None = None) -> int:
    rows = read_rows(csv_path)
    origin = origin or site_origin(web / "index.html")
    cj = web / "data" / "cities.json"
    cities = json.loads(cj.read_text(encoding="utf-8")) if cj.is_file() else []
    lines = city_lines(cities, city_checked.effective())
    text = page(rows, origin, lines)
    problems = page_problems(text)
    if problems:
        raise ValueError("updates page: " + "; ".join(problems))
    out = web / "updates" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    (out.parent / "feed.xml").write_text(feed(rows, lines, origin), encoding="utf-8")
    print(f"    {len(rows)} updates and {len(lines)} city lines in web/updates/index.html, feed.xml")
    return len(rows)


def check(web_dir: Path) -> list[tuple[str, str]]:
    """web/updates/index.html lists every row of the CSV (newest first), is noindex, carries the privacy line and no
    banned word; a missing page is a NOTE."""
    page_path = web_dir.parent / "updates" / "index.html"
    if not CHANGELOG.is_file():
        return [("NOTE", "data/manual/changelog.csv missing: no update log to check")]
    if not page_path.is_file():
        return [("NOTE", "web/updates/ not built yet (pipeline build updates_page): no update log to check")]
    text = page_path.read_text(encoding="utf-8")
    try:
        rows = read_rows()
    except ValueError as exc:
        return [("FAIL", str(exc))]
    bad = list(page_problems(text))
    body = text[text.find("<body"):].lower()  # the head's og:url is the site's own address, which may hold a host name
    bad += [f"carries {w!r}" for w in BANNED if w in body]
    shown = sum(len(g) for _, g in grouped(rows))  # rows whose count a later publish that day replaced are not listed
    if text.count("<li>") != shown:
        bad.append(f"{text.count('<li>')} entries on the page, {shown} rows to show")
    if rows and f"<h2>{grouped(rows)[0][0]}</h2>" not in text:
        bad.append("the newest date is not on the page")
    feed_path = page_path.with_name("feed.xml")
    if not feed_path.is_file():
        bad.append("no updates/feed.xml")
    else:
        ftext = feed_path.read_text(encoding="utf-8")
        if ftext.count("<entry>") != len(grouped(rows)):
            bad.append(f"{ftext.count('<entry>')} feed entries, {len(grouped(rows))} dates in the CSV")
        if FEED_PATH not in text:
            bad.append("the page does not link its feed")
    n_city = len(re.findall(r'<a href="/c/\d{6}/">', text))
    if n_city != len(city_lines(json.loads((web_dir / "cities.json").read_text(encoding="utf-8")), city_checked.effective())):
        bad.append("the per-city lines are not the cities with a current 最近核对 date")
    if bad:
        return [("FAIL", "update log: " + "; ".join(bad))]
    return [("PASS", f"update log: {len(rows)} updates, {n_city} city lines, feed, newest {grouped(rows)[0][0]}, noindex, privacy line, no banned word")]
