"""City economy figures (2023) from Qwen's `city_gdp` table (V11): GDP, three sectors, budget revenue, retail and incomes
for the prefecture-level cities of 浙江, 山东, 湖北, 广东, 辽宁 and 黑龙江 (92 rows in the file; the provinces are read from it,
see `economy_provinces`).

A blank cell is missing (null, shown as 无数据), never 0; a figure that is not a positive number is an error. Nothing is
computed from the figures (no per-person value, no shares): a column the source does not give stays null. Each row keeps
its own 来源表 (the table it was copied from), 数据口径 (the basis note, e.g. 快报数据 / 初步核算数) and the table's link.

The file as delivered has two quirks that are handled here and never hidden:
  * the 17 湖北 rows have 17 cells, one fewer than the header: the blank 全体居民人均可支配收入 cell was dropped, so 数据口径,
    来源表 and 原表直链 sit one place to the left. The row is realigned (a blank inserted in that place) and the
    result is checked: the row must then end in an http link.
  * four 湖北 rows (仙桃, 潜江, 天门, 神农架林区) are county-level units directly governed by the province, not cities on
    the map (V8 gave them no code, V10 and V11 give 429004, 429005, 429006, 429021): they match no city and are left out
    (reported by `read_city_economy`).

Project rule: no figure may be a rounded unit conversion. In the delivered V11 the 一般公共预算收入 cells of 辽宁, 黑龙江 and
山东 had been converted from 万元 to 亿元 and rounded by the researcher. `qwen_city_gdp_v11.csv` holds instead the printed
万元 figure with the decimal point moved four places, unrounded (read from the yearbook tables; see
incoming/v11-bundle/VERIFY-city_gdp.md), and says so in 数据口径. 山东's 来源表 names its three tables again and 广州's 数据口径
says the figure is from the bulletin. Nothing else in the file was changed.

A second file, `data/manual/web_city_gdp_v1.csv` (same 18 columns; figures the lead copied from provincial statistical
yearbooks: 四川, 福建, 湖南, 河南 and whatever rows are appended later), is read strictly: every row must have exactly 18
cells, none of the first file's quirks apply, and a row whose numeric cells are all blank is skipped (the city gets no
`city_economy`) and reported with the left-out rows. Its 原表直链 cell may hold several links (separated by spaces, " ; "
or "；"); the first file has one per row. Every city carries `source_url` (the first link, or null) and `source_urls`
(all of them, in order). A city code present in both files is a build error.

A third file, `data/manual/web_city_gdp_v3.csv` (same 18 columns, read as strictly as the second; 112 rows of 云南, 广西,
内蒙古, 河北, 江西, 吉林, 贵州, 山西, 陕西, 甘肃, 宁夏, 新疆, 海南, 西藏 and 青海, each cell re-read against the official source), differs in
three ways. Its 数据口径 is shown word for word (`verbatim`: no clause is dropped, nothing is rewritten; the notes carry
things the reader must see, e.g. 总人口 printed instead of 常住人口, 初步统计数, the scope of a figure); a row needs at
least one figure, not a GDP (some cities print only population and incomes); and a row whose 数据口径 starts with
"伊犁州直口径" gets `scope_label` "以下为伊犁州直数据，不是全州。", which the city panel prints above the figures. A code
that is also in an earlier file is a build error (none is). Nothing is computed from any of it.

A fourth file, `data/manual/web_city_gdp_v4.csv` (same 18 columns, read exactly as the third: strict and verbatim; 9 rows,
the nine 甘肃 cities not in the third file: 兰州, 白银, 武威, 张掖, 酒泉, 庆阳, 陇南, 临夏, 甘南, from 《甘肃统计年鉴2024》),
adds to the same record; a code that is also in an earlier file is a build error.

A fifth file, `data/manual/web_city_gdp_v5.csv` (same 18 columns, read exactly as the third and fourth: strict and verbatim;
9 rows, the nine 新疆 prefecture-level units not in the third file, from each prefecture's own 2023 统计公报), is read the
same way; a code that is also in an earlier file is a build error. Blank cells (人均地区生产总值, 年末常住人口, 财政总收入,
全体居民人均可支配收入 in some rows) stay null and are not shown.

A sixth file, `data/manual/web_city_gdp_v7.csv` (same 18 columns, read exactly as the third to fifth: strict and verbatim; 1 row,
运城 (140800), 2023, from 《运城市2023年国民经济和社会发展统计公报》), is read the same way; a code that is also in an earlier
file is a build error.

The 数据口径 text in the first two files carries the researcher's working notes (cross-checks, province totals, folder paths).
`short_basis` turns it into the short line a reader sees; the file itself is never edited.
"""

from __future__ import annotations

import re
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..core.paths import ROOT

PATH = ROOT / "data" / "manual" / "qwen_city_gdp_v11.csv"
PATH2 = ROOT / "data" / "manual" / "web_city_gdp_v1.csv"
PATH3 = ROOT / "data" / "manual" / "web_city_gdp_v3.csv"
PATH4 = ROOT / "data" / "manual" / "web_city_gdp_v4.csv"
PATH5 = ROOT / "data" / "manual" / "web_city_gdp_v5.csv"
PATH6 = ROOT / "data" / "manual" / "web_city_gdp_v7.csv"
SCOPE_PREFIX = "伊犁州直口径"  # a 数据口径 that starts like this: the figures are for part of the prefecture
SCOPE_LABEL = "以下为伊犁州直数据，不是全州。"
FORBIDDEN_IN_FILE = ("refs/", "/Users/", "incoming/", "qwen-agent")  # the researcher's working paths never reach the reader
BASE_YEAR = 2023  # the year of the six base files (all but the LATEST_FILES): the year every city with figures has. A city's `city_economy` is its NEWEST record ("latest year leads"); the older ones go to `city_economy_years`
YEAR_RANGE = (2020, 2026)
YEAR_COL, NOTE_COL, PRELIM_COL = "数据年份", "表注原文", "初步核算指标"  # optional columns, in this order, after the 18 of HEADER
# PRELIM_COL (newer-year files only): which figures the source calls 初步核算, as indicator names joined by "、", or 全部 (the
# source's note covers everything it prints). Blank = none. A name stands for these `city_economy` keys:
PRELIM_GROUPS = {"地区生产总值": ["gdp_yi"], "三次产业": ["primary_yi", "secondary_yi", "tertiary_yi"],
                 "人均地区生产总值": ["gdp_per_capita_yuan"], "年末常住人口": ["population_wan"],
                 "一般公共预算收入": ["budget_revenue_yi"], "财政总收入": ["fiscal_total_yi"], "社会消费品零售总额": ["retail_yi"],
                 "城镇居民人均可支配收入": ["income_urban_yuan"], "农村居民人均可支配收入": ["income_rural_yuan"],
                 "全体居民人均可支配收入": ["income_all_yuan"]}
PRELIM_ALL = "全部"
# the year of each file that has no 数据年份 column (the six 2023 files)
FILE_YEARS = {"qwen_city_gdp_v11.csv": 2023, "web_city_gdp_v1.csv": 2023, "web_city_gdp_v3.csv": 2023,
              "web_city_gdp_v4.csv": 2023, "web_city_gdp_v5.csv": 2023, "web_city_gdp_v7.csv": 2023}
# Extra files (under data/manual/) with newer-year figures: the 18 columns plus 数据年份 (required here) and optionally 表注原文;
# read strict and verbatim like the third to sixth file, and compared with the served figures by `check`. Their rows are the headline
# (`city_economy`) of the city they name, being the newest year ("latest year leads"); the older records go to `city_economy_years`
# and the 历年数据 table.
LATEST_FILES: list[Path] = [ROOT / "data" / "manual" / "web_city_latest_v7.csv",  # 福建 2025, 安徽 2025 (5 cities), 运城 2025, 河南 2024, 江苏 2024
                            ROOT / "data" / "manual" / "web_city_latest_gd_2024.csv",  # 广东 2024 (21 cities, 《广东统计年鉴2025》)
                            ROOT / "data" / "manual" / "web_city_latest_hb_2024.csv",  # 湖北 2024 (13 units on the map, 《湖北统计年鉴2025》)
                            ROOT / "data" / "manual" / "web_city_latest_ln_2024.csv",  # 辽宁 2024 (14 cities, 《辽宁统计年鉴2025》)
                            ROOT / "data" / "manual" / "web_city_latest_hlj_2024.csv",  # 黑龙江 2024 (13 units, 《黑龙江统计年鉴2025》)
                            ROOT / "data" / "manual" / "web_city_latest_jl_2024.csv",  # 吉林 2024 (9 市州, 《吉林统计年鉴2025》)
                            ROOT / "data" / "manual" / "web_city_latest_hb_2025.csv",  # 湖北 2025 (the 13 units on the map, each one's own 2025 公报)
                            ROOT / "data" / "manual" / "web_city_latest_v26c_2025.csv",  # 7 cities (郑州, 洛阳, 南阳, 安康, 攀枝花, 石家庄, 宝鸡), 2025 公报; the other 6 of V26C are in v7 with equal figures
                            ROOT / "data" / "manual" / "web_city_latest_v27_2025.csv",  # 济南, 临沂, 东莞 2025 公报 (V27; 聊城 held: no https link)
                            ROOT / "data" / "manual" / "web_city_latest_v28v29_2025.csv",  # 31 cities, 2025 公报 (Qwen V28 + V29, each cell re-read against the source)
                            ROOT / "data" / "manual" / "web_city_latest_v31_2025.csv",  # 4 cities, 2025 公报 (Qwen V31, each cell re-read against the source)
                            ROOT / "data" / "manual" / "web_city_latest_k1_2025.csv",  # 南充, 2025 公报 (Kimi candidate, each cell re-read against the official page)
                            ROOT / "data" / "manual" / "web_city_latest_v33_2025.csv",  # 8 cities, 2025 公报 (Qwen V33, each cell re-read against the source; 晋城 held: no https link)
                            ROOT / "data" / "manual" / "web_city_latest_k1a_2025.csv",  # 5 cities, 2025 公报 (Kimi K1A; cells re-read against Kimi's saved copies of the official pages and images)
                            ROOT / "data" / "manual" / "web_city_latest_v34_2025.csv",  # 10 cities, 2025 公报 (Qwen V34; each cell re-read against the saved official pages, PDFs and page images; 张家界 人均 corrected to the printed 45274; 乌海 held: no https link)
                            ROOT / "data" / "manual" / "web_city_base_k3_2023.csv",  # 8 places with no figures before, 2023 公报 (Kimi K3: 合肥, 阜阳, 亳州, 安庆, 海北, 海南州, 晋中, 忻州; each cell re-read against Kimi's saved copies of the official pages; 晋中 population printed in 人, left blank; held: 西宁, 黄南, 临汾, no https link)
                            ROOT / "data" / "manual" / "web_city_latest_k1k4_2025.csv",  # 77 cities, 2025 公报 (Kimi K1B to K4D; each cell re-read blind against Kimi's saved copies of the official pages and images; cells printed under another name left blank: six 吉林 地方级 budget figures, six 吉林 全口径财政收入 and 楚雄 地方财政总收入; 牡丹江 人均 and 农村 income blank, unit lost at a page break; 黑河 incomes read from the bulletin's chart, said so in 数据口径; held: 青岛, 滨州, 西宁, 临汾, 双鸭山, no https link; 黄南 and 长治, no 2023 record)
                            ROOT / "data" / "manual" / "web_city_base_k5_2023.csv",  # 9 places, 2023 公报 (Kimi final lanes; blind re-read; bases for their 2025 rows)
                            ROOT / "data" / "manual" / "web_city_latest_k5_2025.csv",  # 87 cities, 2025 公报 (Kimi final lanes; each cell re-read blind; held: 保定 and 伊犁, scope differs from their 2023 record, 汉中 2023 no GDP, 迪庆 GDP in 万元 only, 黄南 果洛 那曲 长治 铜川 汉中 no 2023 record; 19 rows with no https link not delivered as new)
                            ROOT / "data" / "manual" / "web_city_base_k7_2023.csv",  # 4 places, 2023 公报 (Kimi K7; blind re-read 7 Dec: 黄南, 铜川, 长治 and 果洛, whose GDP, sectors, retail and budget revenue are printed in 万元 and left blank; 铜川 budget revenue is the 地方 figure; bases for 长治's and 黄南's 2025 rows)
                            ROOT / "data" / "manual" / "web_city_latest_k7_2025.csv",  # 6 cities, 2025 公报 (Kimi K7; blind re-read 7 Dec; 河池 retail and both incomes blank, the saved official text is cut off; 双鸭山 population blank, only 户籍 printed; 青岛 and 滨州 人均 blank; held: 西宁 and 临汾, no 2023 base)
                            ROOT / "data" / "manual" / "web_city_base_k13_2023.csv",  # 2 places, 2023 公报 (太原 and 汉中; blind re-read 7 Dec; 汉中 prints no GDP, sectors or per-capita GDP, left blank; 太原 prints no population, left blank)
                            ROOT / "data" / "manual" / "web_city_latest_k13_2025.csv",  # 8 cities, 2025 公报 (抚顺, 哈尔滨, 大庆, 宜宾, 毕节, 昌都, 昌吉, 阿克苏; each cell re-read 7 Dec; 昌吉 and 阿克苏 GDP, sectors and per-capita GDP blank because their GDP scope includes 兵团 while the other indicators do not; 哈尔滨 城镇 and 农村 incomes blank, basis changed from 市本级 to 全市)
                            ROOT / "data" / "manual" / "web_city_latest_k15_2025.csv",  # 3 cities, 2025 公报 (Kimi K15; blind re-read 8 Dec: 海口, 儋州, 迪庆; 迪庆 GDP, sectors, budget revenue, total fiscal revenue and retail are printed in 万元 and left blank; 海口 and 儋州 population and 海口 人均 GDP not printed or left blank; each row has an official https link)
                            ROOT / "data" / "manual" / "web_city_latest_muni_2025.csv",  # 北京, 天津, 上海, 重庆 2025 公报 (only cells already audited in web_province_bulletin_2025.csv and web_municipal_bulletin_2024_2025.csv; budget revenue and retail of 北京 and 上海 blank: printed in the bulletins, not yet audited)
                            ROOT / "data" / "manual" / "web_city_latest_rescue_2025.csv"]  # 汉中, 2025 公报 (cells audited by eye 8 Dec against saved page images that are byte-identical to the official https page)
HEADER = ["行政区划代码", "城市", "所属省", "地区生产总值_亿元", "第一产业_亿元", "第二产业_亿元", "第三产业_亿元", "人均地区生产总值_元",
          "年末常住人口_万人", "一般公共预算收入_亿元", "财政总收入_亿元", "社会消费品零售总额_亿元", "城镇居民人均可支配收入_元",
          "农村居民人均可支配收入_元", "全体居民人均可支配收入_元", "数据口径", "来源表", "原表直链"]
# header column -> key in cities.json `city_economy`; the unit is in the key (yi = 亿元, wan = 万人, yuan = 元)
NUMERIC = {"地区生产总值_亿元": "gdp_yi", "第一产业_亿元": "primary_yi", "第二产业_亿元": "secondary_yi",
           "第三产业_亿元": "tertiary_yi", "人均地区生产总值_元": "gdp_per_capita_yuan", "年末常住人口_万人": "population_wan",
           "一般公共预算收入_亿元": "budget_revenue_yi", "财政总收入_亿元": "fiscal_total_yi",
           "社会消费品零售总额_亿元": "retail_yi", "城镇居民人均可支配收入_元": "income_urban_yuan",
           "农村居民人均可支配收入_元": "income_rural_yuan", "全体居民人均可支配收入_元": "income_all_yuan"}
DROPPED_AT = HEADER.index("全体居民人均可支配收入_元")  # where a 湖北 row lost its blank cell


# A clause (the text between "；") is dropped when it holds one of these: it is the researcher's audit note, not a fact the
# reader needs. Everything else is kept as written, after the rewrites below.
AUDIT_MARKERS = ("已双核", "合计", "原表如此不调整", "refs/", "/Users/")
_REWRITES = [
    (re.compile(r"，原值见refs/[^）)；]*"), ""),  # the researcher's working-folder path (湖北)
    (re.compile(r"，含工业增加值列"), ""),  # a note on a column this file does not carry
    (re.compile(r"（括号内为公安户籍数[^）]*）"), ""),  # which of two population figures the researcher picked
    (re.compile(r"一般公共预算收入取自表[\d-]+，原表单位万元，按1亿元=10000万元换算为亿元并保留两位（整理者计算）"),
     "一般公共预算收入原表单位万元，已换算为亿元"),
    (re.compile(r"社零"), "社会消费品零售总额"),
]


def short_basis(raw: str) -> str:
    """The reader's basis line from the file's 数据口径: audit clauses and working paths removed, facts kept (year, price
    basis, image transcription, unit conversion, which table a figure came from). Refuses a result that still shows a path."""
    for pat, repl in _REWRITES:
        raw = pat.sub(repl, raw)
    kept = [c.strip() for c in raw.split("；") if c.strip() and not any(m in c for m in AUDIT_MARKERS)]
    out = "；".join(kept)
    if not out or "refs/" in out or "/Users/" in out:
        raise ValueError(f"数据口径 cannot be shortened safely: {raw[:60]!r}")
    return out


def _number(code: str, col: str, cell: str):
    cell = cell.strip()
    if not cell:
        return None
    try:
        v = Decimal(cell)
    except InvalidOperation:
        raise ValueError(f"{code}: {col} {cell!r} is not a number") from None
    if v <= 0:
        raise ValueError(f"{code}: {col} {cell!r} must be positive (leave the cell blank for no figure)")
    return float(v)


_URL_SPLIT = re.compile(r"\s*[;；]\s*|\s+")


def split_urls(cell: str, where: str, several: bool = True) -> list[str]:
    """All links in a 原表直链 cell (separated by spaces, ";" or "；"), in order; each must start with http:// or https://.
    `several` False (the first file: one link per row, which may itself hold spaces): the whole cell is the one link."""
    cell = cell.strip()
    urls = [u for u in _URL_SPLIT.split(cell) if u] if several else ([cell] if cell else [])
    for u in urls:
        if not u.startswith(("http://", "https://")):
            raise ValueError(f"{where}: 原表直链 {u[:40]!r} is not an http(s) link; the row is misaligned")
    return urls


# The V11 file gives 辽宁's 朝阳市 the code 213200; the national code is 211300 (213200 is no prefecture). The file stays
# as delivered; the code is corrected here, for this one row, so that it lands on the right city on the map.
CODE_CORRECTIONS = {("朝阳市", "辽宁省", "213200"): "211300"}


def _year_cell(path: Path, d: dict) -> int:
    cell = d.get(YEAR_COL)
    if cell is None:
        return FILE_YEARS.get(path.name, BASE_YEAR)
    if not re.fullmatch(r"\d{4}", cell) or not YEAR_RANGE[0] <= int(cell) <= YEAR_RANGE[1]:
        raise ValueError(f"{path}: {d['行政区划代码']} {d['城市']}: {YEAR_COL} {cell!r} must be a year {YEAR_RANGE[0]}..{YEAR_RANGE[1]}")
    return int(cell)


def _prelim_keys(path: Path, d: dict, has_column: bool) -> list[str] | None:
    """The `city_economy` keys the row's source calls 初步核算, from PRELIM_COL; None when the file has no such column."""
    if not has_column:
        return None
    cell = d.get(PRELIM_COL, "")
    if cell == PRELIM_ALL:
        return sorted({k for keys in PRELIM_GROUPS.values() for k in keys})
    keys: list[str] = []
    for name in filter(None, cell.split("、")):
        if name not in PRELIM_GROUPS:
            raise ValueError(f"{path}: {d['行政区划代码']} {d['城市']}: {PRELIM_COL} names {name!r}, not one of {list(PRELIM_GROUPS)} or {PRELIM_ALL}")
        keys += PRELIM_GROUPS[name]
    return keys


def _dict_rows(path: Path, strict: bool, need_year: bool = False) -> list[dict]:
    """The file's rows as {header: cell} (cells stripped), the first file's 湖北 rows realigned; [] without a file. Each row
    also has `_year` (its 数据年份, else the file's year from FILE_YEARS) and `表注原文` ("" when the column is absent)."""
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    extras = [c for c in (YEAR_COL, NOTE_COL, PRELIM_COL) if rows and c in rows[0]]
    if not rows or rows[0] != HEADER + extras or (NOTE_COL in extras and YEAR_COL not in extras):
        raise ValueError(f"{path}: expected header {HEADER} (plus optional {YEAR_COL}, {NOTE_COL}, {PRELIM_COL}), got {rows[0] if rows else 'nothing'}")
    if need_year and YEAR_COL not in extras:
        raise ValueError(f"{path}: a file of newer figures needs a {YEAR_COL} column")
    names = HEADER + extras
    out = []
    for r in rows[1:]:
        if not strict and not extras and len(r) == len(HEADER) - 1:  # the 湖北 rows: one blank cell was dropped before 数据口径
            r = r[:DROPPED_AT] + [""] + r[DROPPED_AT:]
        if len(r) != len(names):
            raise ValueError(f"{path}: row {r[:3]} has {len(r)} cells, expected {len(names)}")
        d = dict(zip(names, (c.strip() for c in r)))
        d["行政区划代码"] = CODE_CORRECTIONS.get((d["城市"], d["所属省"], d["行政区划代码"]), d["行政区划代码"])
        d["_year"] = _year_cell(path, d)
        d.setdefault(NOTE_COL, "")
        d["_prelim"] = _prelim_keys(path, d, PRELIM_COL in extras)
        out.append(d)
    return out


def _on_map(d: dict, strict: bool) -> bool:
    """Whether a row becomes a city's `city_economy` (the rest is reported as left out)."""
    code = d["行政区划代码"]
    if strict:
        return bool(any(d[col] for col in NUMERIC))
    return bool(code) and code[2:4] != "90"  # no code (V8), or a 省直辖县级行政区 (xx90yy, V10): not a city on the map


def read_records(path: Path = PATH, strict: bool = False, verbatim: bool = False, need_year: bool = False) -> tuple[list[tuple[str, dict]], list[dict]]:
    """([(city code, record)] in file order, [rows left out, as {name, province}]). The same rules as `read_city_economy`
    (which keeps one record per code); a record carries its row's `year`, and `_raw` (the figure cells as printed, for
    the 历年数据 table) and `_prelim` (the keys the source calls 初步核算, or None; both removed by `attach_economy`). The same (code, year) twice in a file is an error."""
    out: list[tuple[str, dict]] = []
    seen: set[tuple[str, int]] = set()
    uncoded: list[dict] = []
    for d in _dict_rows(path, strict, need_year):
        urls = split_urls(d["原表直链"], f"{path}: {d['城市']}", several=strict)
        code = d["行政区划代码"]
        if strict and not code:
            raise ValueError(f"{path}: {d['城市']}: no 行政区划代码")
        if strict and not _on_map(d, strict):  # nothing was found for this city yet: no city_economy
            uncoded.append({"name": d["城市"], "province": d["所属省"]})
            continue
        if not d["数据口径"] or not d["来源表"]:
            raise ValueError(f"{path}: {d['城市']}: 数据口径 and 来源表 are required")
        if not strict and not _on_map(d, strict):
            uncoded.append({"name": d["城市"], "province": d["所属省"]})
            continue
        year = d["_year"]
        if (code, year) in seen:
            raise ValueError(f"{path}: duplicate code {code} for {year}")
        seen.add((code, year))
        rec = {"year": year, **{key: _number(code, col, d[col]) for col, key in NUMERIC.items()}}
        if rec["gdp_yi"] is None and not verbatim:
            raise ValueError(f"{path}: {code} {d['城市']} has no GDP")
        if verbatim:
            for col in ("数据口径", "来源表", "原表直链", NOTE_COL):
                if any(bad in d[col] for bad in FORBIDDEN_IN_FILE):
                    raise ValueError(f"{path}: {code} {d['城市']}: {col} shows a working path")
            basis = d["数据口径"]
        else:
            basis = short_basis(d["数据口径"])
        rec.update(basis=basis, source_table=d["来源表"], source_url=urls[0] if urls else None,
                   source_urls=urls, _name=d["城市"],
                   _raw={key: d[col] for col, key in NUMERIC.items() if d[col]}, _prelim=d["_prelim"])
        if d[NOTE_COL]:
            rec["table_note"] = d[NOTE_COL]
        if verbatim and basis.startswith(SCOPE_PREFIX):
            rec["scope_label"] = SCOPE_LABEL
        out.append((code, rec))
    return out, uncoded


def read_city_economy(path: Path = PATH, strict: bool = False, verbatim: bool = False) -> tuple[dict[str, dict], list[dict]]:
    """({city code: record}, [rows left out, as {name, province}]). No file means ({}, []).

    Left out: rows that are not prefecture-level cities (no code, or a xx90yy 省直辖县级行政区 code), first file only; and,
    with `strict` (the second file), rows whose numeric cells are all blank. `strict` also refuses the first file's 湖北
    realignment: every row must have exactly 18 cells. `verbatim` (the third file): the 数据口径 is kept word for word, a GDP
    is not required (a row needs at least one figure), and a partial-scope row gets `scope_label`. A code twice (even in two
    years) is an error here: use `read_records` for a file with several years of one city."""
    recs, uncoded = read_records(path, strict, verbatim)
    out: dict[str, dict] = {}
    for code, rec in recs:
        if code in out:
            raise ValueError(f"{path}: duplicate code {code}")
        out[code] = rec
    return out, uncoded


def read_all_records(path: Path = PATH, path2: Path = PATH2, path3: Path = PATH3, path4: Path = PATH4, path5: Path = PATH5, path6: Path = PATH6,
                     latest: list[Path] | None = None) -> tuple[dict[str, list[dict]], list[dict]]:
    """({city code: [records of every year, newest first]}, left-out rows): the six files and LATEST_FILES merged. The same
    (code, year) in two files is an error; the same city in different years is not."""
    latest = LATEST_FILES if latest is None else latest
    files = [(path, False, False, False), (path2, True, False, False), (path3, True, True, False),
             (path4, True, True, False), (path5, True, True, False), (path6, True, True, False)] + [(p, True, True, True) for p in latest]
    by: dict[str, dict[int, tuple[str, dict]]] = {}
    left: list[dict] = []
    for p, strict, verbatim, need_year in files:
        recs, l = read_records(p, strict, verbatim, need_year)
        left += l
        for code, rec in recs:
            prev = by.setdefault(code, {}).get(rec["year"])
            if prev is not None:
                raise ValueError(f"city economy: code(s) in both {prev[0]} and {p.name}: {code} ({rec['year']})")
            by[code][rec["year"]] = (p.name, rec)
    return {code: [by[code][y][1] for y in sorted(by[code], reverse=True)] for code in by}, left


def read_all_city_economy(path: Path = PATH, path2: Path = PATH2, path3: Path = PATH3, path4: Path = PATH4, path5: Path = PATH5, path6: Path = PATH6,
                          latest: list[Path] | None = None) -> tuple[dict[str, dict], list[dict]]:
    """The files merged (see the module docstring), the NEWEST record of each city. A code (and year) in two files is an
    error. The records of every year: `read_all_records`."""
    recs, left = read_all_records(path, path2, path3, path4, path5, path6, latest)
    return {code: rs[0] for code, rs in recs.items()}, left


_PROV_SUFFIX = re.compile(r"(省|市|壮族自治区|回族自治区|维吾尔自治区|自治区)$")


def economy_provinces(path: Path, strict: bool = False) -> list[tuple[str, int]]:
    """[(province short name, number of rows that become a city's figures)] in file order; [] without the file. The
    wording of the sources page takes its province names from here, so a province added to a file appears there."""
    out: dict[str, int] = {}
    for d in _dict_rows(path, strict):
        short = _PROV_SUFFIX.sub("", d["所属省"])
        if short and d["行政区划代码"] and _on_map(d, strict):
            out[short] = out.get(short, 0) + 1
    return list(out.items())


def web_provinces(path: Path = PATH2) -> list[str]:
    """The provinces (short names, file order) of the second file's rows that carry figures; [] without the file."""
    return [p for p, _ in economy_provinces(path, strict=True)]


def check(web_dir: Path) -> list[tuple[str, str]]:
    """Builder check, for the third to sixth file and LATEST_FILES: see `_check_file`."""
    return [x for p in [PATH3, PATH4, PATH5, PATH6, *LATEST_FILES] for x in _check_file(web_dir, p)]


def _check_file(web_dir: Path, path: Path) -> list[tuple[str, str]]:
    """Every served figure of the file's cities equals its CSV cell (same number, null where the cell is blank), and its
    basis, table and links are the cell's text word for word. The row is compared with the record of its year, which is the
    city's `city_economy` when that is its newest year, else one of `city_economy_years`."""
    import json

    if not path.exists():
        return [("NOTE", f"{path.name} is absent: nothing to compare")]
    rows = _dict_rows(path, True)
    cities = json.loads((web_dir / "cities.json").read_text(encoding="utf-8"))
    if not any("city_economy" in c for c in cities):
        return [("NOTE", "cities.json carries no city_economy field: nothing to compare")]
    served = {c.get("code"): c for c in cities}
    bad, n_cells, n_cities = [], 0, 0
    for d in rows:
        if not any(d[col] for col in NUMERIC):
            continue
        code = d["行政区划代码"]
        c = served.get(code) or {}
        e = next((x for x in [c.get("city_economy"), *(c.get("city_economy_years") or [])] if x and x.get("year") == d["_year"]), None)
        if not e:
            bad.append(f"{code} {d['城市']}: not served")
            continue
        n_cities += 1
        for col, key in NUMERIC.items():
            want = float(Decimal(d[col])) if d[col] else None
            n_cells += want is not None
            if e.get(key) != want:
                bad.append(f"{code} {d['城市']} {key}: served {e.get(key)!r}, file {d[col]!r}")
        urls = split_urls(d["原表直链"], code)
        if e.get("basis") != d["数据口径"] or e.get("source_table") != d["来源表"] or e.get("source_urls") != urls:
            bad.append(f"{code} {d['城市']}: basis, table or links differ from the file")
        if (e.get("scope_label") is not None) != d["数据口径"].startswith(SCOPE_PREFIX):
            bad.append(f"{code} {d['城市']}: scope_label does not follow the 数据口径")
    if bad:
        return [("FAIL", f"{len(bad)} served value(s) differ from {path.name}: " + "; ".join(bad[:5]))]
    return [("PASS", f"{n_cells} figures of {n_cities} cities served equal their cells in {path.name}")]


def attach_economy(cities: list[dict], econ: dict[str, dict | list[dict]]) -> list[str]:
    """Set `city_economy` (the newest record: "latest year leads") and, when older years exist, `city_economy_years` (those records,
    newest first) on each city whose code is in `econ`; returns the codes that matched no city (should be none: the build refuses
    them). `econ` maps a code to one record or to a list of records (`read_all_records`). The Chinese name in the file must
    agree with the city's full name."""
    by_code = {c.get("code"): c for c in cities}
    unmatched = []
    for code, recs in econ.items():
        c = by_code.get(code)
        if c is None:
            unmatched.append(code)
            continue
        out = []
        for rec in (recs if isinstance(recs, list) else [recs]):
            rec = dict(rec)
            name = rec.pop("_name")
            rec.pop("_raw", None)
            prelim = rec.pop("_prelim", None)
            if prelim:  # the figures the source calls 初步核算, in the order of the table: the panel marks each with ＊
                pre = [k for k in NUMERIC.values() if k in prelim and rec.get(k) is not None]
                if pre:
                    rec["preliminary"] = pre
            if name != c["name_full"]:
                raise RuntimeError(f"{code}: the economy file calls it {name}, the city list {c['name_full']}")
            out.append(rec)
        out.sort(key=lambda r: -r["year"])
        c["city_economy"] = out[0]
        if out[1:]:
            c["city_economy_years"] = out[1:]
    return unmatched
