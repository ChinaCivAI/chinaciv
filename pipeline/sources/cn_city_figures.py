"""Two local city files that the cities builder reads: the 2020 census figures and the pinyin names.

Nothing is downloaded. Both are copied by hand into `data/manual/`; this module only lists them in the Almanac (the 来源
page) with their sha256, so a reader can see what they are and who published the figures. The cities builder
(`build/cities.py`) reads the files itself and decides what the map shows.
"""

from __future__ import annotations

import csv
import hashlib

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo

STATS_REL = "data/manual/prefectures_stats.csv"
PINYIN_REL = "data/manual/pinyin_v5.csv"
ECONOMY_REL = "data/manual/qwen_city_gdp_v11.csv"
ECONOMY2_REL = "data/manual/web_city_gdp_v1.csv"
ECONOMY3_REL = "data/manual/web_city_gdp_v3.csv"
ECONOMY4_REL = "data/manual/web_city_gdp_v4.csv"
ECONOMY5_REL = "data/manual/web_city_gdp_v5.csv"
ECONOMY6_REL = "data/manual/web_city_gdp_v7.csv"
LATEST_RELS = ["data/manual/web_city_latest_v7.csv", "data/manual/web_city_latest_gd_2024.csv"]  # newer-year figures (数据年份 column): the newest year leads
REUSE = "版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。"


def _entry(rel: str) -> dict:
    data = (ROOT / rel).read_bytes()
    return {"file": rel, "url": rel, "retrieved": None, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "local": True}


class _Local(Source):
    REL = ""

    def fetch(self, force=False):
        if not (ROOT / self.REL).exists():
            raise FileNotFoundError(f"{self.REL} is missing; it is a local file and cannot be downloaded")

    def local_files(self) -> list[dict]:
        return [_entry(self.REL)]


class CityCensus2020(_Local):
    REL = STATS_REL
    info = SourceInfo(
        id="cn_city_census2020",
        title="2020 年第七次全国人口普查：地级行政区常住人口",
        publisher="国家统计局；各省、自治区统计局和七普领导小组办公室（分市表）",
        homepage="https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1901083.html",
        license=REUSE,
        description="地级行政区的 2020 年常住人口（人）。北京、天津、重庆取自国家统计局第七次全国人口普查公报（分省），其余取自各省"
        "自己的七普公报分市表；每一行的出处写在文件的最后一列。已核对：15 个省的各市合计与该省普查总数完全相等。"
        "没有数字的城市留空，地图上显示为无数据（有 Natural Earth 估计的城市沿用估计，并标明是估计）。",
        used_for=["城市人口（2020 年普查）"],
    )

    def process(self):
        with open(ROOT / self.REL, newline="", encoding="utf-8-sig") as f:
            rows = [r for r in csv.reader(f) if r]
        have = [r for r in rows[1:] if len(r) > 1 and r[1].strip()]
        return {"vintage": "2020 年第七次全国人口普查（2020-11-01 零时）", "rows_total": len(rows) - 1, "rows_with_figure": len(have)}


class CityPinyin(_Local):
    REL = PINYIN_REL
    info = SourceInfo(
        id="cn_city_pinyin",
        title="城市名称的拼音（搜索用）",
        publisher="本项目整理",
        homepage="",  # a local file: no web page
        license="本项目自行整理。",
        description="每个城市的带声调拼音、不带声调拼音、首字母缩写和官方罗马字母拼写（如 Hohhot、Ürümqi）。只用于搜索，"
        "以及在城市面板上显示带声调拼音；标为“读音待确认”的名称可以被搜到，但不显示带声调的拼音。",
        used_for=["城市搜索（拼音）", "城市面板（拼音）"],
    )

    def process(self):
        with open(ROOT / self.REL, newline="", encoding="utf-8-sig") as f:
            rows = [r for r in csv.reader(f) if r]
        return {"vintage": "2026 年 12 月整理", "rows": len(rows) - 1}


def _web_line() -> str:
    """The second file's provinces, derived from the file (never typed here)."""
    from ..build.city_economy import web_provinces

    provs = web_provinces(ROOT / ECONOMY2_REL)
    return f"各省统计年鉴 2024 分市表或各市 2023 年统计公报（{'、'.join(provs)}…），由本项目直接从各省、市统计局网站取得并逐格复核；其中取自各市公报的省份只有部分城市" if provs else ""


def _economy_info() -> SourceInfo:
    """Province names and counts come from the two files (never typed here): a province added to a file is listed."""
    from ..build.city_economy import economy_provinces, web_provinces

    first = economy_provinces(ROOT / ECONOMY_REL)
    provs = web_provinces(ROOT / ECONOMY2_REL)
    provs3 = web_provinces(ROOT / ECONOMY3_REL)
    provs4 = web_provinces(ROOT / ECONOMY4_REL)
    provs5 = web_provinces(ROOT / ECONOMY5_REL)
    provs6 = web_provinces(ROOT / ECONOMY6_REL)
    seen = provs + [p for p in provs3 if p not in provs]
    seen += [p for p in provs4 if p not in seen]
    seen += [p for p in provs5 if p not in seen]
    web = "、".join(seen + [p for p in provs6 if p not in seen])
    title = "2023 年城市主要经济指标：" + "、".join(f"{p} {n} 个地级行政区" for p, n in first) + (f"，以及{web}的城市" if web else "")
    publisher = "、".join(p for p, _ in first) + "省（区）统计局（各省统计年鉴 2024）；广州市统计局（《2023 年广州市国民经济和社会发展统计公报》）" + (
        f"；{web}省统计局（各省统计年鉴 2024）或其各市统计局（2023 年统计公报），以每个城市面板上写的来源为准" if web else "")
    desc = ("地区生产总值、三次产业增加值、人均地区生产总值、年末常住人口、一般公共预算收入、财政总收入、社会消费品零售总额和"
            "居民人均可支配收入，2023 年。每个城市的表名、数据口径（快报数据、初步核算数等）和原表链接写在文件里，面板上原样显示。"
            "表里为空的数字显示为无数据，不当作 0；本项目不用它们再算别的数；原表单位为万元的财政收入照原数移位为亿元，不四舍五入。不在地图城市名单上的 4 个省直辖县级单位（仙桃、潜江、天门、"
            "神农架林区）没有收录。")
    if web:
        desc += f"另有{_web_line()}（文件 {ECONOMY2_REL}）；没有数字的行不收录。"
    if provs3:
        desc += (f"再有{'、'.join(provs3)}的城市（文件 {ECONOMY3_REL}），同样由本项目从各省、市统计局网站取得并逐格复核，取自各省统计年鉴 2024 分市表或各市 2023 年统计公报；"
                 "其中有的城市只印了部分数字，表里没有的显示为无数据；每个城市的数据口径原文照录，面板上原样显示。")
    if provs4:
        n4 = sum(n for _, n in economy_provinces(ROOT / ECONOMY4_REL, strict=True))
        desc += (f"最后，{'、'.join(provs4)}的另外 {n4} 个城市（文件 {ECONOMY4_REL}，《甘肃统计年鉴2024》，甘肃省统计局），取得和复核的方式相同，数据口径同样原文照录。")
    if provs5:
        n5 = sum(n for _, n in economy_provinces(ROOT / ECONOMY5_REL, strict=True))
        desc += (f"此外，{'、'.join(provs5)}的另外 {n5} 个地州市（文件 {ECONOMY5_REL}），取自各地州市自己的 2023 年统计公报，由 Rosé 读取，人工复核，"
                 "并经另一次独立复核；数据口径同样原文照录，表里为空的数字显示为无数据。")
    if provs6:
        n6 = sum(n for _, n in economy_provinces(ROOT / ECONOMY6_REL, strict=True))
        desc += (f"另有{'、'.join(provs6)}的 {n6} 个城市（文件 {ECONOMY6_REL}，《运城市2023年国民经济和社会发展统计公报》），取得和复核的方式相同，数据口径同样原文照录。")
    ly = _latest_years()
    if ly:
        desc += ("各城市面板显示该城市最新一年的数字，年份写在面板标题上，较早的年份见历年数据；较新的数字在" + "、".join(f"{rel}（{'、'.join(f'{p} {y} 年' for p, y in items)}）" for rel, items in ly)
                 + "，取自各省、市统计局的年鉴或公报，数据口径原文照录；标 ＊ 的数字，来源称为初步核算数。")
    desc += "尚未经第二人复核。"
    return SourceInfo(id="cn_city_economy2023", title=title, publisher=publisher,
                      homepage="",  # links are per row, in the files' last column
                      license=REUSE, description=desc, used_for=["城市面板（经济）"])


def _latest_years() -> list[tuple[str, list[tuple[str, int]]]]:
    """[(file, [(province short name, year)])] of the newer-year files, read from their 所属省 and 数据年份 columns (never typed)."""
    out = []
    for rel in LATEST_RELS:
        if not (ROOT / rel).exists():
            continue
        with open(ROOT / rel, newline="", encoding="utf-8-sig") as f:
            seen: dict[tuple[str, int], None] = {}
            for r in csv.DictReader(f):
                seen[(r["所属省"].removesuffix("省"), int(r["数据年份"]))] = None
        out.append((rel, list(seen)))
    return out


class CityEconomy2023(_Local):
    REL = ECONOMY_REL

    @property
    def info(self) -> SourceInfo:
        return _economy_info()

    def local_files(self) -> list[dict]:
        files = [_entry(self.REL)]
        for rel in (ECONOMY2_REL, ECONOMY3_REL, ECONOMY4_REL, ECONOMY5_REL, ECONOMY6_REL, *LATEST_RELS):
            if (ROOT / rel).exists():
                files.append(_entry(rel))
        return files

    def process(self):
        from ..build.city_economy import read_all_city_economy

        econ, left_out = read_all_city_economy()
        return {"vintage": "2023 年（各省统计年鉴 2024；广州为 2023 年统计公报），较新的城市为 2024 或 2025 年", "cities": len(econ),
                "left_out": [f"{x['province']}{x['name']}" for x in left_out]}
