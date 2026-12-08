"""The 文化 yield and two province fields (state museums, public libraries), read from local transcriptions.

Three CSVs in `data/manual/`, copied from the verified files in the web-v3 folder (every cell re-read independently,
2026-12-05); the repo keeps them and nothing here downloads. Each has the printed 全国 row first (blank code), the
museum table also a printed 中央 row, then the 31 provinces by their six-digit code (first two digits + 0000).

* `web_culture_ec5_1-8.csv`: 第五次全国经济普查 表1-8, 文化、体育和娱乐业 (门类 R) 法人单位从业人员数, 人, 2023-12-31. → 文化.
* `web_museum_yb2024_23-28.csv`: 《中国统计年鉴2024》表23-28 国有博物馆: 机构 (个) and 参观人次 (万人次).
* `web_library_yb2024_23-25.csv`: 表23-25 公共图书馆: 公共图书馆 (个) and 总藏量 (万册件).

The printed 全国 and 中央 rows are read for checking only: they are never added to a province and never summed. A blank
cell is None, never 0; a printed 0 stays 0. Values stay in the publisher's units.
"""

from __future__ import annotations

import csv
import hashlib
from decimal import Decimal

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo
from .nbs_provinces import REUSE, YB

DIR = ROOT / "data" / "manual"
CULTURE_REL = "data/manual/web_culture_ec5_1-8.csv"
MUSEUM_REL = "data/manual/web_museum_yb2024_23-28.csv"
LIBRARY_REL = "data/manual/web_library_yb2024_23-25.csv"
CULTURE_PATH, MUSEUM_PATH, LIBRARY_PATH = (ROOT / r for r in (CULTURE_REL, MUSEUM_REL, LIBRARY_REL))

# 省级代码 (first two digits) → the short name the map and nbs_provinces_2023.csv use.
SHORT = {
    "11": "北京", "12": "天津", "13": "河北", "14": "山西", "15": "内蒙古", "21": "辽宁", "22": "吉林", "23": "黑龙江",
    "31": "上海", "32": "江苏", "33": "浙江", "34": "安徽", "35": "福建", "36": "江西", "37": "山东", "41": "河南",
    "42": "湖北", "43": "湖南", "44": "广东", "45": "广西", "46": "海南", "50": "重庆", "51": "四川", "52": "贵州",
    "53": "云南", "54": "西藏", "61": "陕西", "62": "甘肃", "63": "青海", "64": "宁夏", "65": "新疆",
}
NATION_ROW, CENTRAL_ROW = "全国", "中央"

CULTURE_COL = "文化、体育和娱乐业(R)_从业人员数(人)"
MUSEUM_COLS = {"机构(个)": "museum_count", "参观人次(万人次)": "museum_visits"}
LIBRARY_COLS = {"公共图书馆(个)": "library_count", "总藏量(万册件)": "library_holdings"}

# 数据口径 sentences the app shows (quoted from the 编者说明 of the 综合卷, 2025年3月).
SCOPE_ECON = ("从业人员数不包含兼营第二、三产业活动的农、林、牧、渔业法人单位，"
              "不包含中国人民银行、金融监管总局、中国证监会、铁路运输部门负责普查的单位")
SCOPE_GROUP = "综合卷中综合篇和企业篇汇总表，均不包含少量无分组标识的单位数据。"

CHECK_ECON = ("由 XLS 抄录，并经 2026-12-05 另一人独立复核：XLS 与印刷图片逐格对照一致，31 省之和等于原表全国行。")
CHECK_IMG = "只以图片发布；由一人从图片读取两遍，并经 2026-12-05 另一人独立复读核对一致。"


def read_table(path, columns: dict[str, str]) -> dict:
    """{"rows": {short name: {field: Decimal text | None}}, "nation": {field: text}, "central": {...} | None}.
    The 31 province rows are matched to their short name by code, and the printed name must start with it."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        table = list(csv.reader(f))
    header, body = table[0], table[1:]
    idx = {c: header.index(c) for c in columns}
    rows, nation, central = {}, None, None
    for row in body:
        code, name = row[0].strip(), row[1].strip()
        vals = {field: (row[idx[c]].strip() or None) for c, field in columns.items()}
        if not code:
            if name == NATION_ROW:
                nation = vals
            elif name == CENTRAL_ROW:
                central = vals
            else:
                raise ValueError(f"{path.name}: unexpected row without a code: {name!r}")
            continue
        short = SHORT.get(code[:2])
        if short is None or not code.endswith("0000") or not name.startswith(short):
            raise ValueError(f"{path.name}: row {code} {name!r} does not match a province")
        if short in rows:
            raise ValueError(f"{path.name}: {short} twice")
        rows[short] = vals
    if len(rows) != 31 or nation is None:
        raise ValueError(f"{path.name}: expected 31 province rows and a 全国 row, got {len(rows)}")
    return {"rows": rows, "nation": nation, "central": central}


def file_entry(path, rel) -> dict:
    data = path.read_bytes()
    return {"file": rel, "url": rel, "retrieved": None, "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data), "local": True}


def number(text: str | None) -> int | float | None:
    """A printed cell as a number: None for blank, an int when it is whole, else a float. Never rounded."""
    if text is None:
        return None
    d = Decimal(text)
    return int(d) if d == d.to_integral_value() else float(d)


class _CultureTable(Source):
    PATH = CULTURE_PATH
    REL = CULTURE_REL
    COLUMNS: dict[str, str] = {}
    VINTAGE = ""
    YEAR = 0  # the data year of every field of this table (standard time point or table title)

    def fetch(self, force=False):
        if not self.PATH.exists():
            raise FileNotFoundError(f"{self.REL} is missing; it is a local transcription and cannot be downloaded")

    def local_files(self) -> list[dict]:
        return [file_entry(self.PATH, self.REL)]

    def process(self):
        t = read_table(self.PATH, self.COLUMNS)
        return {"vintage": self.VINTAGE, "rows": {n: dict(v) for n, v in t["rows"].items()},
                "printed_nation": t["nation"], "printed_central": t["central"],
                "years": {field: self.YEAR for field in self.COLUMNS.values()}}


class CultureEmployees(_CultureTable):
    PATH, REL = CULTURE_PATH, CULTURE_REL
    COLUMNS = {CULTURE_COL: "culture_workers"}
    YEAR = 2023
    VINTAGE = "第五次全国经济普查，标准时点 2023 年 12 月 31 日"
    info = SourceInfo(
        id="nbs_ec5_t1_8",
        title="中国经济普查年鉴2023 综合卷 第一篇综合篇 表1-8「按行业(大类)、地区分组的法人单位从业人员数」",
        publisher="国务院第五次全国经济普查领导小组办公室 / 国家统计局",
        homepage="https://www.stats.gov.cn/sj/pcsj/jjpc/5jp/zk/html/A1-08.jpg",
        license=REUSE,
        description="文化、体育和娱乐业（门类 R）法人单位从业人员数，单位人，标准时点 2023 年 12 月 31 日。只统计法人单位。"
        f"{SCOPE_GROUP}{SCOPE_ECON}。另有表格文件：https://www.stats.gov.cn/sj/pcsj/jjpc/5jp/zk/html/A1-08.xls 。{CHECK_ECON}",
        used_for=["文化（文化、体育和娱乐业从业人员）"],
    )


class StateMuseums(_CultureTable):
    PATH, REL = MUSEUM_PATH, MUSEUM_REL
    COLUMNS = MUSEUM_COLS
    YEAR = 2023
    VINTAGE = "2023 年（《中国统计年鉴2024》）"
    info = SourceInfo(
        id="nbs_yearbook2024_t23_28",
        title="中国统计年鉴2024 表23-28「分地区国有博物馆基本情况(2023年)」",
        publisher="国家统计局",
        homepage="https://www.stats.gov.cn/sj/ndsj/2024/html/C23-28.jpg",
        license=REUSE,
        description="国有博物馆机构数（个）和参观人次（万人次）。原表另印一行「中央」，没有加到任何一个省里。"
        f"西藏的参观人次原表印为 0，照原样保留。{CHECK_IMG}",
        used_for=["国有博物馆机构数", "国有博物馆参观人次"],
    )


class PublicLibraries(_CultureTable):
    PATH, REL = LIBRARY_PATH, LIBRARY_REL
    COLUMNS = LIBRARY_COLS
    YEAR = 2023
    VINTAGE = "2023 年（《中国统计年鉴2024》）"
    info = SourceInfo(
        id="nbs_yearbook2024_t23_25",
        title="中国统计年鉴2024 表23-25「分地区公共图书馆基本情况(2023年)」",
        publisher="国家统计局",
        homepage="https://www.stats.gov.cn/sj/ndsj/2024/html/C23-25.jpg",
        license=REUSE,
        description="公共图书馆机构数（个）和总藏量（万册件）。原表共 18 列，此处取 2 列。31 个省的合计与原表印的全国行不相等"
        f"（公共图书馆 3245 对 3246；总藏量 139186 对 143609），原表没有印出说明。{CHECK_IMG}",
        used_for=["公共图书馆机构数", "公共图书馆总藏量"],
    )
