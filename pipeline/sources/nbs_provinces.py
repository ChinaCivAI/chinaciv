"""Province statistics from the National Bureau of Statistics (NBS), read from a local transcription.

The values were copied by hand from NBS tables into one CSV, `data/manual/nbs_provinces_2024.csv`. The repo keeps
that CSV; nothing here downloads. Its research notes are CHINACIV-DATA-V3.md (section 1.1 maps each column to its
table, section 1.2 has the caveats). There is one Source per publisher table, so the Almanac cites each table by its
real title and URL, and each Source reads only its own columns. Not every field has the same year: each Source also
returns `years` ({field: data year}, read from its column names), which the builder carries to the UI.

Units stay as the CSV has them. The builder (build/states.py) converts 亿元 to yuan (×1e8) and 万人 to persons (×1e4).
It keeps grain in 万吨 (10,000 t) and electricity in 亿千瓦时 (100 million kWh), the publisher's units. A blank
cell is None, never 0. The 港澳台 row is blank by design: none of these tables covers Taiwan, Hong Kong or Macau.
"""

from __future__ import annotations

import csv
import hashlib
import re
from decimal import Decimal

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo

CSV_PATH = ROOT / "data" / "manual" / "nbs_provinces_2024.csv"
CSV_REL = "data/manual/nbs_provinces_2024.csv"
BLANK_ROW = "港澳台"
HEADER = [
    "地区", "常住人口_2020七普_人", "地区生产总值_2024_亿元", "第一产业增加值_2024_亿元", "第二产业增加值_2024_亿元",
    "第三产业增加值_2024_亿元", "年末就业人员_2024_万人", "第一产业就业_2024_万人", "第二产业就业_2024_万人",
    "第三产业就业_2024_万人", "居民人均可支配收入_2024_元", "粮食总产量_2025_万吨", "R&D经费_2025_亿元", "R&D经费_2024_亿元",
    "发电量_2024_亿千瓦时", "普通高等学校数_2024_所", "接待国内游客_2023_人次",
]
# Each column name carries its own data year (`_2024_`; the census column `_2020七普_`; tourism, which has no 2024
# source and no printed values, stays 2023). The year of every field is read from here, never typed again.
YEAR_IN_COLUMN = re.compile(r"_(\d{4})")
# The reuse status of every NBS table here (CHINACIV-DATA-V3.md 4.2): NBS's terms ask for attribution and limit
# reposting; whether a game may carry the figures is not yet confirmed.
REUSE = "版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。"
# How each table was read (shown in the Almanac, so in Chinese): the five image tables were transcribed by one reader
# and matched by an independent second reading on 2026-12-04; the census and the 2024 R&D table come from HTML tables
# (the description says no second person re-read them); the 2025 grain and R&D tables have HTML_CHECK_2025 below.
IMAGE_CHECK = "由一人从图片转录，并经 2026-12-04 另一人独立复读核对一致。"
HTML_CHECK = "从网页表格抄录，尚未经第二人复核。"

YB = "https://www.stats.gov.cn/sj/ndsj/2025/html/"
# The 2025-volume image tables: transcribed by one reader, then matched cell by cell (341 of 341) by an independent blind re-read on 2026-12-05.
IMAGE_CHECK_2025 = "由一人从图片转录，并经 2026-12-05 另一人独立复读核对一致。"


def read_csv(path=CSV_PATH) -> tuple[list[str], list[list[str]]]:
    """(header, rows) of the transcription; the UTF-8 BOM is dropped. Rows keep their cells as text."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    return rows[0], rows[1:]


def num(cell: str) -> Decimal | None:
    """A cell as an exact Decimal; blank is None (missing), never 0."""
    cell = cell.strip()
    return Decimal(cell) if cell else None


def local_file_entry() -> dict:
    """The Almanac's file entry for the transcription (it was not downloaded, so it has no URL or retrieval time)."""
    data = CSV_PATH.read_bytes()
    return {"file": CSV_REL, "url": CSV_REL, "retrieved": None, "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data), "local": True}


class _NbsTable(Source):
    """One NBS table: the CSV columns it supplies → field names used by build/states.py."""

    COLUMNS: dict[str, str] = {}
    VINTAGE = ""

    def fetch(self, force=False):
        if not CSV_PATH.exists():
            raise FileNotFoundError(f"{CSV_REL} is missing; it is a local transcription and cannot be downloaded")

    def local_files(self) -> list[dict]:
        return [local_file_entry()]

    def process(self):
        header, rows = read_csv()
        if header != HEADER:
            raise ValueError(f"{CSV_REL}: unexpected header {header}")
        idx = {col: header.index(col) for col in self.COLUMNS}
        out = {}
        for row in rows:
            name = row[0].strip()
            vals = {field: num(row[idx[col]]) for col, field in self.COLUMNS.items()}
            if name == BLANK_ROW:
                if any(v is not None for v in vals.values()):
                    raise ValueError(f"{CSV_REL}: the {BLANK_ROW} row should be blank")
                continue
            if any(v is None for v in vals.values()):
                raise ValueError(f"{CSV_REL}: {name} has a blank cell in {list(self.COLUMNS)}")
            out[name] = {k: str(v) for k, v in vals.items()}  # exact decimal text; the builder converts units
        if len(out) != 31:
            raise ValueError(f"{CSV_REL}: expected 31 province rows, got {len(out)}")
        years = {field: int(YEAR_IN_COLUMN.search(col).group(1)) for col, field in self.COLUMNS.items()}
        return {"vintage": self.VINTAGE, "rows": out, "years": years}


class Census2020(_NbsTable):
    COLUMNS = {"常住人口_2020七普_人": "population"}
    VINTAGE = "2020 年第七次全国人口普查（2020-11-01 零时）"
    info = SourceInfo(
        id="nbs_census2020",
        title="第七次全国人口普查公报（第三号）表3-1「各地区人口」",
        publisher="国家统计局 / 国务院第七次全国人口普查领导小组办公室",
        homepage="https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1901083.html",
        license=REUSE,
        description="各省常住人口，2020-11-01，单位人（2020 年一栏）。"
        f"{HTML_CHECK}普查不含台湾、香港、澳门，这三地为空。",
        used_for=["各省人口（2020 年）", "人口合计"],
    )


class Gdp2024(_NbsTable):
    COLUMNS = {"地区生产总值_2024_亿元": "gdp", "第一产业增加值_2024_亿元": "gdp_primary",
               "第二产业增加值_2024_亿元": "gdp_secondary", "第三产业增加值_2024_亿元": "gdp_tertiary"}
    VINTAGE = "2024 年初步核算数（《中国统计年鉴2025》）"
    info = SourceInfo(
        id="nbs_yearbook2025_t3_9",
        title="中国统计年鉴2025 表3-9「地区生产总值(2024年)」",
        publisher="国家统计局",
        homepage=f"{YB}C03-09.jpg",
        license=REUSE,
        description="地区生产总值及第一、二、三产业增加值，单位亿元。原表注：「注：表中数据为初步核算数。」"
        "「本表绝对数按当年价格计算，指数按不变价格计算。」"
        f"年鉴只以图片发布此表。{IMAGE_CHECK_2025}",
        used_for=["金币（地区生产总值）", "分产业增加值"],
    )


class Employment2024(_NbsTable):
    COLUMNS = {"年末就业人员_2024_万人": "employed", "第一产业就业_2024_万人": "jobs_primary",
               "第二产业就业_2024_万人": "jobs_secondary", "第三产业就业_2024_万人": "jobs_tertiary"}
    VINTAGE = "2024 年末（《中国统计年鉴2025》）"
    info = SourceInfo(
        id="nbs_yearbook2025_t4_3",
        title="中国统计年鉴2025 表4-3「分地区就业人员构成(2024年底数)」",
        publisher="国家统计局",
        homepage=f"{YB}C04-03.jpg",
        license=REUSE,
        description=f"就业人员合计及三次产业就业人员，单位万人。只以图片发布。{IMAGE_CHECK_2025}",
        used_for=["粮食（第一产业就业）", "生产力（第二产业就业）", "就业人员"],
    )


class Income2024(_NbsTable):
    COLUMNS = {"居民人均可支配收入_2024_元": "disposable_income"}
    VINTAGE = "2024 年（《中国统计年鉴2025》）"
    info = SourceInfo(
        id="nbs_yearbook2025_t6_18",
        title="中国统计年鉴2025 表6-18「分地区居民人均可支配收入」",
        publisher="国家统计局",
        homepage=f"{YB}C06-18.jpg",
        license=REUSE,
        description=f"全体居民人均可支配收入，单位元，2024 年一栏（原表印 2018 至 2024 七栏）。只以图片发布。{IMAGE_CHECK_2025}",
        used_for=["居民人均可支配收入"],
    )


class Electricity2024(_NbsTable):
    COLUMNS = {"发电量_2024_亿千瓦时": "electricity"}
    VINTAGE = "2024 年（《中国统计年鉴2025》）"
    info = SourceInfo(
        id="nbs_yearbook2025_t9_19",
        title="中国统计年鉴2025 表9-19「分地区主要能源产品产量」",
        publisher="国家统计局",
        homepage=f"{YB}C09-19.jpg",
        license=REUSE,
        description=f"发电量（全部电源，取「发电量」一栏，不是其下的水电），单位亿千瓦时，2024 年。只以图片发布。{IMAGE_CHECK_2025}",
        used_for=["发电量"],
    )


class Colleges2024(_NbsTable):
    COLUMNS = {"普通高等学校数_2024_所": "colleges"}
    VINTAGE = "2024 年（《中国统计年鉴2025》）"
    info = SourceInfo(
        id="nbs_yearbook2025_t21_15",
        title="中国统计年鉴2025 表21-15「分地区普通、职业高等学校情况(2024年)」",
        publisher="国家统计局",
        homepage=f"{YB}C21-15.jpg",
        license=REUSE,
        description="高等学校学校数，取「学校数」一栏，所以地图上标作「普通及职业高等学校」"
        f"（CSV 列名为「普通高等学校数」）。只以图片发布。{IMAGE_CHECK_2025}",
        used_for=["普通及职业高等学校"],
    )


# The 2025 grain and R&D tables: copied from the HTML tables, then matched (62 of 62) by an independent second
# reading on 2026-12-05 (incoming/web-v7/grain-rd-2024/verify).
HTML_CHECK_2025 = "从网页表格抄录，并经 2026-12-05 另一次独立读取核对一致。"


class Grain2025(_NbsTable):
    COLUMNS = {"粮食总产量_2025_万吨": "grain_output"}
    VINTAGE = "2025 年"
    info = SourceInfo(
        id="nbs_grain2025",
        title="国家统计局关于2025年粮食产量数据的公告（2025-12-12）表2「2025年全国及各省（区、市）粮食产量」",
        publisher="国家统计局",
        homepage="https://www.stats.gov.cn/sj/zxfb/202512/t20251212_1962049.html",
        license=REUSE,
        description="总产量（万吨），沿用原表单位。原表注：「注：此表中部分数据因四舍五入，分省合计数与全国数略有差异。」"
        f"{HTML_CHECK_2025}",
        used_for=["粮食总产量"],
    )


class Rd2025(_NbsTable):
    COLUMNS = {"R&D经费_2025_亿元": "rd_spending"}
    VINTAGE = "2025 年"
    info = SourceInfo(
        id="nbs_rd2025",
        title="2025年全国科技经费投入统计公报（2026-10-16）附表2「2025年各地区研究与试验发展（R&D）经费情况」",
        publisher="国家统计局 / 科学技术部 / 财政部",
        homepage="https://www.stats.gov.cn/sj/zxfb/202610/t20261016_1965512.html",
        license=REUSE,
        description="取「R&D经费（亿元）」一栏，单位亿元。公报注：「2025年地区生产总值为初步核算数据。」"
        f"这条注说的是投入强度一栏用的地区生产总值，本页没有取投入强度一栏。{HTML_CHECK_2025}",
        used_for=["科技（研发经费）"],
    )


class Rd2024(_NbsTable):
    # Kept for one use only: the 研发强度 lens divides R&D by gross regional product of the same year (2024), so it
    # reads this column, not the 2025 one that the panels show.
    COLUMNS = {"R&D经费_2024_亿元": "rd_spending_gdp_year"}
    VINTAGE = "2024 年"
    info = SourceInfo(
        id="nbs_rd2024",
        title="2024年全国科技经费投入统计公报（2025-09-29）附表2「2024年及2023年各地区研究与试验发展（R&D）经费情况」",
        publisher="国家统计局 / 科学技术部 / 财政部",
        homepage="https://www.stats.gov.cn/sj/zxfb/202509/t20250929_1961429.html",
        license=REUSE,
        description="取「2024年R&D经费（亿元）」一栏，单位亿元。只用于「研发强度」图层（与同一年的地区生产总值相除）；"
        "面板上的研发经费用 2025 年公报。公报注：「2024年地区生产总值为初步核算数据」，"
        f"据核对，这只涉及投入强度一栏，不涉及经费数。{HTML_CHECK}",
        used_for=["研发强度（推算）"],
    )
