"""Write web/compare/foshan-dongguan-2025/index.html from the checked city files (web/data/c/<code>.json).

Every figure on the page is read from those files at build time, so the page cannot drift from the city pages.
Run from civ/:  uv run python tools/build_compare.py
"""
import html
import json
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
A, B = "440600", "441900"  # 佛山, 东莞
SLUG = "foshan-dongguan-2025"

ROWS = [  # (key, label, unit)
    ("gdp_yi", "地区生产总值", "亿元"),
    ("secondary_yi", "第二产业增加值", "亿元"),
    ("tertiary_yi", "第三产业增加值", "亿元"),
    ("primary_yi", "第一产业增加值", "亿元"),
    ("population_wan", "年末常住人口", "万人"),
    ("budget_revenue_yi", "一般公共预算收入", "亿元"),
    ("retail_yi", "社会消费品零售总额", "亿元"),
    ("income_all_yuan", "全体居民人均可支配收入", "元"),
]


def load(code):
    return json.loads((WEB / "data" / "c" / f"{code}.json").read_text(encoding="utf-8"))


def num(v):
    if v is None:
        return "无数据"
    return f"{v:,.2f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v):,}"


def main():
    a, b = load(A), load(B)
    ea, eb = a["city_economy"], b["city_economy"]
    assert ea["year"] == eb["year"] == 2025, "both cities must lead with 2025 figures"
    for k, _, _ in ROWS:
        assert ea.get(k) is not None and eb.get(k) is not None, k
    g = lambda e, k: e[k]
    assert ea["gdp_yi"] > eb["gdp_yi"] and ea["tertiary_yi"] > eb["tertiary_yi"] and ea["primary_yi"] > eb["primary_yi"]
    for k in ("secondary_yi", "population_wan", "budget_revenue_yi", "retail_yi"):
        assert eb[k] > ea[k], k  # the page text says 东莞 is larger on these
    rows = "".join(
        f'<tr><th scope="row">{lab}（{unit}）</th><td>{num(g(ea, k))}</td><td>{num(g(eb, k))}</td>'
        f'<td>{"佛山" if g(ea, k) > g(eb, k) else "东莞"}</td></tr>'
        for k, lab, unit in ROWS)
    src = lambda c, e: (f'<li><a href="/c/{c["code"]}/">{c["name"]}</a>：{html.escape(e["source_table"])}，'
                        f'<a href="{html.escape(e["source_url"])}" rel="nofollow">官方原文</a>。{html.escape(e["table_note"].split("。")[0].removeprefix("公报注：") + "。")}</li>')
    dates = [a.get("checked_on"), b.get("checked_on")]
    checked = f'    <p class="cp-checked">最近核对 {min(dates)}（两市中较早的一次核对）</p>\n' if all(dates) else ""
    desc = (f"2025 年佛山地区生产总值 {num(ea['gdp_yi'])} 亿元，高于东莞的 {num(eb['gdp_yi'])} 亿元；"
            f"但东莞的第二产业增加值、常住人口、一般公共预算收入和社会消费品零售总额都比佛山高。每个数字都链接到两市的官方统计公报。")
    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>佛山和东莞，谁更大？2025 年统计公报对比 · 中国策略地图</title>
  <meta name="robots" content="noindex, nofollow">
  <meta name="description" content="{html.escape(desc)}">
  <meta property="og:type" content="article">
  <meta property="og:locale" content="zh_CN">
  <meta property="og:title" content="佛山和东莞，谁更大？2025 年统计公报对比">
  <meta property="og:description" content="{html.escape(desc)}">
  <link rel="stylesheet" href="/css/citypage.css">
</head>
<body class="cp rk">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">中国策略地图</a><a class="cp-all" href="/rank/">全部排行</a><a class="cp-all" href="/c/">全部城市</a></p>
      <h1>佛山和东莞，谁更大？</h1>
    </header>
    <p class="cp-desc">按生产总值算，佛山大；按第二产业增加值、常住人口、一般公共预算收入和社会消费品零售总额算，东莞大。下表全部取自两市各自的《2025年国民经济和社会发展统计公报》，数字按公报原样照录，2025 年数为初步统计数。</p>
{checked}    <main>
    <section class="cp-sec"><h2>2025 年，同一年份对比</h2>
      <div class="cv-qx-scroll rk-scroll"><table class="cv-qx-t rk-t"><thead><tr><th scope="col">指标</th><th scope="col"><a href="/c/{A}/">佛山</a></th><th scope="col"><a href="/c/{B}/">东莞</a></th><th scope="col">较大</th></tr></thead>
      <tbody>{rows}</tbody></table></div>
    </section>
    <section class="cp-sec"><h2>差在哪里</h2>
      <p>东莞的第二产业增加值比佛山多 {num(round(eb['secondary_yi'] - ea['secondary_yi'], 2))} 亿元，常住人口多 {num(round(eb['population_wan'] - ea['population_wan'], 2))} 万人。佛山的总量反超，靠的是第三产业（多 {num(round(ea['tertiary_yi'] - eb['tertiary_yi'], 2))} 亿元）和第一产业（多 {num(round(ea['primary_yi'] - eb['primary_yi'], 2))} 亿元）。两市的居民人均可支配收入只差 {num(round(ea['income_all_yuan'] - eb['income_all_yuan'], 2))} 元。</p>
      <p class="muted">差值是本页用公报数字相减算出的，不是公报印出的数。两市公报都写明，地区生产总值按广东省统一核算。</p>
    </section>
    <section class="cp-sec"><h2>来源</h2>
      <ul>{src(a, ea)}{src(b, eb)}</ul>
      <p class="cp-links"><a class="cp-btn" href="/#lens=city_gdp">打开地图，看全国各市生产总值</a><a class="cp-btn cp-ghost" href="/rank/gdp/">生产总值排行</a></p>
    </section>
    </main>
  </div>
</body>
</html>
"""
    out = WEB / "compare" / SLUG / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
