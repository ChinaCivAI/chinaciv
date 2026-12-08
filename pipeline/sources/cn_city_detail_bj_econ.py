"""Beijing's district economy, read from the regional yearbook: `data/manual/web_bj_district_yearbook_v3.csv`.

A byte-for-byte copy of `bj_district_yearbook.csv` (16 districts, 135 filled cells, every one re-read against the table
images with 0 mismatches; `incoming/web-v3/beijing-yearbook/VERIFY.md`). The figures come from 《北京区域统计年鉴2024》
(北京市统计局、国家统计局北京调查总队) tables 3-10 (地区生产总值 and the three sectors, 万元), 3-11 (一般公共预算收入,
万元), 3-33 (社会消费品零售总额, 亿元), 3-40, 3-41 and 3-42 (人均可支配收入: all residents, urban, rural; 元). Nothing here
downloads.

Rules kept here:
* A blank cell is None, never 0: 第一产业 of 东城, 西城 and 石景山 is blank in table 3-10, and 农村居民 income is blank for
  the six central districts because table 3-42 does not list them.
* The three 万元 columns are kept as printed (`*_wan`); moving the decimal point four places to 亿元 (no rounding, every digit
  kept) is the builder's job and is done on the decimal text, never on a float.
* Nothing is computed: no shares of the city total, no per-person value, no sum. The yearbook's own notes say the
  districts do not add up to the city (扣除了划归市一级核算部分; 区级口径), and the file's totals are not checked against it.
* Per district, 第一 + 第二 + 第三产业 = 地区生产总值 exactly wherever all three are printed (13 of 16); a district where
  they differ makes reading fail (a digit slip).
"""

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo
from .cn_city_detail import _local_file

REL = "data/manual/web_bj_district_yearbook_v3.csv"
PATH = ROOT / REL
N_DISTRICTS = 16
BOOK = "《北京区域统计年鉴2024》"
INDEX_URL = "https://nj.tjj.beijing.gov.cn/nj/qxnj/2024/zk/indexch.htm"

# key -> (value column, 来源表 column, 原表直链 column, table number, unit printed in the book)
COLUMNS = {
    "gdp": ("地区生产总值_万元", "来源表_地区生产总值", "原表直链_地区生产总值", "表3-10", "万元"),
    "primary": ("地区生产总值按产业分_第一产业_万元", "来源表_地区生产总值", "原表直链_地区生产总值", "表3-10", "万元"),
    "secondary": ("地区生产总值按产业分_第二产业_万元", "来源表_地区生产总值", "原表直链_地区生产总值", "表3-10", "万元"),
    "tertiary": ("地区生产总值按产业分_第三产业_万元", "来源表_地区生产总值", "原表直链_地区生产总值", "表3-10", "万元"),
    "revenue": ("一般公共预算收入_万元", "来源表_一般公共预算收入", "原表直链_一般公共预算收入", "表3-11", "万元"),
    "retail": ("社会消费品零售总额_亿元", "来源表_社会消费品零售总额", "原表直链_社会消费品零售总额", "表3-33", "亿元"),
    "income": ("居民收支情况_人均可支配收入_元", "来源表_居民人均可支配收入", "原表直链_居民人均可支配收入", "表3-40", "元"),
    "income_urban": ("城镇居民收支情况_人均可支配收入_元", "来源表_城镇居民人均可支配收入", "原表直链_城镇居民人均可支配收入",
                  "表3-41", "元"),
    "income_rural": ("农村居民收支情况_人均可支配收入_元", "来源表_农村居民人均可支配收入", "原表直链_农村居民人均可支配收入",
                  "表3-42", "元"),
}
# the cells that may be blank (everything else must hold a figure in all 16 districts)
MAY_BE_BLANK = {"primary", "income_rural"}
CODE_COL, NAME_COL, NOTE_COL = "行政区划代码", "区名", "备注"


def _table_cells(r: dict) -> dict[str, tuple[str, str]]:
    """{table number: (来源表 text, link)} of one row; the three cells of a table must agree across its columns."""
    out: dict[str, tuple[str, str]] = {}
    for key, (_v, tcol, ucol, no, _u) in COLUMNS.items():
        text, url = r[tcol].strip(), r[ucol].strip()
        if not text.startswith(f"{BOOK}{no} ") or not url.startswith("https://nj.tjj.beijing.gov.cn/nj/qxnj/2024/"):
            raise ValueError(f"{REL}: {r[NAME_COL]}: {key}: 来源表/原表直链 do not name {BOOK}{no}")
        if out.setdefault(no, (text, url)) != (text, url):
            raise ValueError(f"{REL}: {r[NAME_COL]}: table {no} is cited differently in two columns")
    return out


def read_economy() -> dict:
    """{"districts": [{code, name, <key>: Decimal text | None ...}], "tables": {no: (来源表, link)}}.

    Figures are kept as the cell's text (digits exactly as printed), not as numbers; see the builder."""
    with open(PATH, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        want = [CODE_COL, NAME_COL, NOTE_COL, *[c for v in COLUMNS.values() for c in v[:3]]]
        missing = [c for c in want if c not in (rd.fieldnames or [])]
        if missing:
            raise ValueError(f"{REL}: columns missing: {missing}")
        rows = list(rd)
    if len(rows) != N_DISTRICTS:
        raise ValueError(f"{REL}: expected {N_DISTRICTS} rows, got {len(rows)}")
    districts, tables = [], {}
    for r in rows:
        d = {"code": r[CODE_COL].strip(), "name": r[NAME_COL].strip()}
        for key, (col, *_rest) in COLUMNS.items():
            cell = r[col].strip()
            if not cell:
                if key not in MAY_BE_BLANK:
                    raise ValueError(f"{REL}: {d['name']}: {key} is blank")
                d[key] = None
                continue
            try:
                v = Decimal(cell)
            except InvalidOperation:
                raise ValueError(f"{REL}: {d['name']}: {key} {cell!r} is not a number") from None
            if v <= 0:
                raise ValueError(f"{REL}: {d['name']}: {key} {cell!r} must be positive (leave the cell blank for no figure)")
            d[key] = cell
        got = _table_cells(r)
        if tables and tables != got:
            raise ValueError(f"{REL}: {d['name']}: the source tables differ from the first row's")
        tables = got
        if all(d[k] is not None for k in ("primary", "secondary", "tertiary")) and \
                Decimal(d["primary"]) + Decimal(d["secondary"]) + Decimal(d["tertiary"]) != Decimal(d["gdp"]):
            raise ValueError(f"{REL}: {d['name']}: the three sectors do not add to the GDP")
        districts.append(d)
    if len({d["code"] for d in districts}) != N_DISTRICTS:
        raise ValueError(f"{REL}: duplicate district codes")
    return {"districts": districts, "tables": tables}


class BeijingDistrictYearbook2024(Source):
    info = SourceInfo(
        id="bj_district_yearbook_2024",
        title="北京市各区地区生产总值、三次产业、一般公共预算收入、社会消费品零售总额、居民人均可支配收入",
        publisher="北京市统计局、国家统计局北京调查总队",
        homepage=INDEX_URL,
        license="版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。",
        description="《北京区域统计年鉴2024》表3-10（地区生产总值及三次产业，万元）、表3-11（一般公共预算收入，万元）、"
        "表3-33（社会消费品零售总额，亿元）、表3-40、3-41、3-42（居民、城镇居民、农村居民人均可支配收入，元），2023 年，16 个区。"
        "原表为图片，由本项目逐格转录，135 个数已对照原图第二次独立复核，无不符。原表单位为万元的数，显示时照原数移位为亿元，"
        "未四舍五入。原表空白的格显示为无数据，不当作 0；表3-42 没有列出东城、西城、朝阳、丰台、石景山、海淀。"
        "各区地区生产总值之和不等于全市（各区数据扣除了划归市一级核算部分），各区一般公共预算收入为区级口径，"
        "分区数据之和也不等于全市；2023 年地区生产总值是初步核算数。",
        used_for=["城市详情（北京分区·2023 年经济）"],
    )

    def fetch(self, force=False):
        if not PATH.exists():
            raise FileNotFoundError(f"{REL} is missing; it is a local transcription and cannot be downloaded")

    def local_files(self) -> list[dict]:
        return [_local_file(PATH, REL)]

    def process(self):
        got = read_economy()
        return {"vintage": "北京区域统计年鉴 2024（2023 年数）", "districts": got["districts"],
                "tables": {no: list(v) for no, v in got["tables"].items()}}
