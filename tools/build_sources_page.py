"""Write web/sources/index.html (方法与来源) from web/data/sources.json.

Run from civ/:  uv run python tools/build_sources_page.py
The page lists each source's title, publisher, link, vintage and description. File paths in sources.json
("files") are never printed. Nothing is deployed.
"""
import html
import json
import re
from pathlib import Path

CIV = Path(__file__).resolve().parent.parent
SRC = CIV / "web"
NAME = "中国策略地图"
DESC = "ChinaCiv 的数据来自哪里、怎么整理、哪些地方不能当作结论：空格是无数据，从不估算；各市年份不同；地图是示意图，不是审定的地图。"


# sources.json descriptions sometimes name repo files ("文件 data/manual/….csv"); the public page never prints a path.
PATH_RE = re.compile(r"(?:文件\s*)?[\w./-]*(?:data|refs|incoming)/[\w./-]+")


def mask(s: str) -> str:
    return re.sub(r"\b[0-9a-f]{64}\b", "（校验值略）", PATH_RE.sub("本项目数据表", s))


def e(s) -> str:
    return html.escape(str(s), quote=True)


def source_item(s: dict) -> str:
    parts = [f'<h3>{e(mask(s["title"]))}</h3>']
    meta = []
    if s.get("publisher"):
        meta.append(f'发布机构：{e(s["publisher"])}')
    if s.get("vintage"):
        meta.append(f'版本：{e(s["vintage"])}')
    if meta:
        parts.append(f'<p class="muted">{"；".join(meta)}</p>')
    if s.get("description"):
        parts.append(f'<p>{e(mask(s["description"]))}</p>')
    if s.get("used_for"):
        parts.append(f'<p class="muted">用于：{"、".join(e(u) for u in s["used_for"])}</p>')
    hp = s.get("homepage") or ""
    if hp.startswith(("http://", "https://")):
        parts.append(f'<p><a href="{e(hp)}" rel="noopener">{e(hp)}</a></p>')
    if s.get("license"):
        parts.append(f'<p class="muted">{e(s["license"])}</p>')
    return "<li>" + "".join(parts) + "</li>"


def build_page(sources: list) -> str:
    items = "\n".join(source_item(s) for s in sources)
    n = len(sources)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>方法与来源 · {NAME}</title>
  <meta name="robots" content="noindex, nofollow">
  <meta name="description" content="{e(DESC)}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="https://civchina.vercel.app/sources/">
  <meta property="og:site_name" content="{NAME}">
  <meta property="og:locale" content="zh_CN">
  <meta property="og:title" content="方法与来源 · {NAME}">
  <meta property="og:description" content="{e(DESC)}">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="方法与来源 · {NAME}">
  <meta name="twitter:description" content="{e(DESC)}">
  <link rel="icon" href="/favicon.ico" sizes="32x32">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <link rel="stylesheet" href="/css/citypage.css">
</head>
<body class="cp">
  <div class="cp-wrap">
    <header class="cp-head">
      <p class="cp-site"><a class="cp-brand" href="/c/">{NAME}</a><a class="cp-all" href="/">全国地图</a><a class="cp-all" href="/c/">全部城市</a><a class="cp-all" href="/rank/">城市排行</a><a class="cp-all" href="/updates/">更新记录</a></p>
      <h1>方法与来源</h1>
    </header>
    <p class="cp-desc">{e(DESC)}</p>
    <main id="sources">
    <section class="cp-sec"><h2>规则</h2>
      <ul>
        <li>空格就是无数据。没有的数字不显示，也不用别的数字估算、补齐，更不当作 0。</li>
        <li>各城市的数字取自己最新的年份，年份各不相同，所以数字不能严格比较；每个数字都注明自己的年份。</li>
        <li>估计值都标明“估计”，不和普查数、公报数混在一起排名。</li>
        <li>数字照原文抄录，不四舍五入。来源只认发布机构自己的网站，新闻网站、百科和数据聚合站不算。</li>
        <li>这张地图是示意图：六边形网格，不是测绘的地图，也没有经过官方的地图审核。</li>
      </ul></section>
    <section class="cp-sec"><h2>方法</h2>
      <p>中国的城市统计数字分散在各市、各省政府网站的年度报告里，没有统一的下载。本站的数字由 AI 助手按固定表格从官方页面整理，再由另一道程序对照保存的原文逐格复核：和官方原文一致才收录；没有保存原文、或只有不安全链接的来源，复核通过前不收录。助手交回的文件只当作待查材料，不直接进入地图。</p>
      <p>这样做仍可能有错。发现错漏，以发布机构的原文为准。</p></section>
    <section class="cp-sec"><h2>来源</h2>
      <p class="muted">共 {n} 项来源；各城市页和排行页还会写明每个数字自己的出处和年份。</p>
      <ol class="src-list">
{items}
      </ol></section>
    <section class="cp-sec"><h2>来历</h2>
      <p>本站是 Andrej Karpathy 的 <a href="https://karpathy.ai/usaciv/" rel="noopener">usaciv</a>（MIT 许可）的中国版改写，界面思路出自该项目；数据、改动和错漏由本站自己负责，不代表原作者。</p></section>
      <p>由 Rosé 制作并持续更新。Rosé 是 <a href="https://roseocean.ai/" rel="noopener">RoseOcean 瑰洋</a>的 AI。每个数字由多个模型分别取数、互相盲审，只收官方来源。</p>
    </main>
  </div>
</body>
</html>
"""


def main() -> None:
    sources = json.loads((SRC / "data" / "sources.json").read_text(encoding="utf-8"))
    out = SRC / "sources" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(build_page(sources), encoding="utf-8")
    print(f"wrote {out} ({len(sources)} sources)")


if __name__ == "__main__":
    main()
