"""Build the K9/K10 city history files (docs/spec/HISTORY-K9K10.md). Run by hand from civ/:

    uv run python tools/build_history_k9k10.py

Reads the six Kimi files (incoming/kimi-k9, incoming/kimi-k10) and the six blind re-reads (audit/2026-12-07/<lane>_blind.csv,
same row order), and writes one canonical file per province, data/manual/city_history_<abbr>_<k9|k10>.csv, plus the wiring
report audit/2026-12-07/history_k9k10_wiring.md. Deterministic: the same inputs give the same bytes.

Every 数值 written is the printed string of a verified row: the blind value where it differs from Kimi's, else Kimi's. Nothing
is converted, rounded or filled. Rows the spec holds, rows that map to no canonical indicator, and rows whose city cannot be
named exactly are dropped and counted by rule.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

CIV = Path(__file__).resolve().parent.parent
ROOT = CIV.parent
INCOMING = ROOT / "incoming"
AUDIT = ROOT / "audit" / "2026-12-07"
OUT_DIR = CIV / "data" / "manual"
REPORT = AUDIT / "history_k9k10_wiring.md"
CITIES = CIV / "web" / "data" / "cities.json"

LANES = [("k9a", "kimi-k9"), ("k9b", "kimi-k9"), ("k9c", "kimi-k9"),
         ("k10a", "kimi-k10"), ("k10b", "kimi-k10"), ("k10c", "kimi-k10")]

# Kimi's 省 -> (states.json abbreviation, file suffix, the yearbook series this province's volumes belong to)
PROVINCES = {
    "江苏": ("JS", "k9", ("江苏统计年鉴",)),
    "浙江": ("ZJ", "k9", ("浙江统计年鉴",)),
    "山东": ("SD", "k9", ("山东统计年鉴",)),
    "四川": ("SC", "k9", ("四川统计年鉴",)),
    "福建": ("FJ", "k9", ("福建统计年鉴",)),
    "湖南": ("HN", "k9", ("湖南统计年鉴",)),
    "河北": ("HE", "k9", ("河北经济年鉴", "河北统计年鉴")),  # one series
    "江西": ("JX", "k10", ("江西统计年鉴",)),
    "广西": ("GX", "k10", ("广西统计年鉴",)),
    "海南": ("HI", "k10", ("海南统计年鉴",)),
    "云南省": ("YN", "k10", ("云南统计年鉴",)),
    "甘肃省": ("GS", "k10", ("甘肃发展年鉴", "甘肃统计年鉴")),  # one series
}
# held: no saved original (k9k10_result.md)
HELD_PROVINCES = {"安徽", "宁夏回族自治区", "青海", "新疆"}
HELD_VOLUMES = {("江苏", 2015), ("江苏", 2018), ("江苏", 2020)}

KEYS = ["地区生产总值", "年末常住人口", "城镇居民人均可支配收入", "农村居民人均可支配收入"]
UNITS = {"地区生产总值": "亿元", "年末常住人口": "万人", "城镇居民人均可支配收入": "元", "农村居民人均可支配收入": "元"}
GDP_NAMES = {"地区生产总值", "生产总值"}
POP_NAMES = {"年末常住人口", "年末常住人口数", "常住人口"}
NAME_SIDE = {"城镇": "城镇居民人均可支配收入", "城镇居民": "城镇居民人均可支配收入",
             "农村": "农村居民人均可支配收入", "农村居民": "农村居民人均可支配收入"}
BARE_INCOME = {"可支配收入", "人均可支配收入", "城镇", "农村", "城镇居民", "农村居民"}
POP_FIRST_YEAR, POP_FIRST_VOLUME = 2020, 2021
# 江苏 3-6 按地区分常住人口 prints 总人口 by year with no 年末; the site already leaves 江苏's 2024 population empty for that reason
# (web_city_latest_v7.csv, tests/test_city_latest_v7.py), so no 江苏 population is wired here either
POP_NOT_YEAR_END = {"江苏"}
# GDP before 2019 only from volumes of 2020 or later, which print the series revised after the 第四次全国经济普查
GDP_FIRST_REVISED_YEAR, GDP_FIRST_REVISED_VOLUME = 2019, 2020

# 州/地区 short names as printed -> the site's full name (explicit; no fuzzy matching)
ALIASES = {
    "大理州": "大理白族自治州", "德宏州": "德宏傣族景颇族自治州", "怒江州": "怒江傈僳族自治州",
    "文山州": "文山壮族苗族自治州", "楚雄州": "楚雄彝族自治州", "红河州": "红河哈尼族彝族自治州",
    "西双版纳州": "西双版纳傣族自治州", "迪庆州": "迪庆藏族自治州",
    "湘西州": "湘西土家族苗族自治州", "湘西自治州": "湘西土家族苗族自治州",
    "临夏州": "临夏回族自治州", "甘南州": "甘南藏族自治州",
}
COUNTY_LEVEL = {"定州市", "辛集市", "儋州地区"}  # 县级 or not a 地级 unit
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
VARIANT = re.compile(rf"[{CIRCLED}]|（(不)?含[^）]*）|\((不)?含[^)]*\)")

# 表注原文 carried to the site only where the note was read in the saved original of that volume and table (see the wiring
# report for which file); keyed by (canonical volume, 表号) -> the note as printed, with its leading "注：" label removed.
# Only the Chinese text is carried; a Kimi note that is this text followed by the printed English translation (ASCII only)
# also matches. Read in the saved originals on 7 Dec 2026 (images by eye; xls/htm by text search).
# Not carried, on purpose: 四川 9-7 and 9-11 (the 2023 income note is quoted once in the province note instead);
# 河北 2021-2025 3-8 (the semicolon's width cannot be told from the images); 浙江 2016-2018 17-2 (about 人均生产总值 only,
# which the table does not show).
_SD_ABS_SPEED = "本表绝对额按当年价格计算,速度按可比价格计算。"
_SD_ABS_INDEX = "本表绝对额按当年价格计算,指数按可比价格计算。"
_SD_REVISED = "1、本表绝对额按当年价格计算,速度按可比价格计算。 2、根据第三次农业普查结果，对2007-2017年农林牧渔业增加值数据进行了修订。"
_GX_2022_ON = "本表户籍人口为公安户籍统计年报数，常住人口根据人口抽样调查数据推算。"
CONFIRMED_NOTES: dict[tuple[str, str], str] = {
    ("《四川统计年鉴2025》", "2-7"): "本表按当年价格计算。",
    ("《山东统计年鉴2016》", "2-8"): _SD_ABS_SPEED,
    ("《山东统计年鉴2018》", "2-9"): _SD_REVISED,
    ("《山东统计年鉴2019》", "2-9"): _SD_REVISED,
    ("《山东统计年鉴2020》", "2-6"): _SD_ABS_SPEED,
    ("《山东统计年鉴2021》", "2-6"): _SD_ABS_SPEED,
    ("《山东统计年鉴2023》", "2-6"): _SD_ABS_INDEX,
    ("《山东统计年鉴2024》", "2-6"): _SD_ABS_INDEX,
    ("《山东统计年鉴2025》", "2-6"): _SD_ABS_INDEX,
    ("《广西统计年鉴2021》", "2-6"): "本表数据为户籍统计年报数，常住人口为根据2020年人口普查结果推算的年末数。",
    ("《广西统计年鉴2022》", "2-6"): _GX_2022_ON,
    ("《广西统计年鉴2023》", "2-6"): _GX_2022_ON,
    ("《广西统计年鉴2024》", "2-6"): _GX_2022_ON,
    ("《广西统计年鉴2025》", "2-6"): _GX_2022_ON,
    ("《河北统计年鉴2020》", "3-8"): "1.本表绝对数按当年价格计算，指数按不变价格计算。2.保定市包含雄安新区。",
    ("《浙江统计年鉴2019》", "17-2"): "生产总值为初步核算数，人均生产总值按常住人口计算。",
    ("《浙江统计年鉴2024》", "17-2"): "第17章各表涉及的GDP核算、工业、投资、贸易相关指标均为2023年快报数据。",
    ("《福建统计年鉴2021》", "21-1"): "本表为2020年快报数。",
    ("《福建统计年鉴2022》", "22-1"): "1.本表按当年价格计算。2.本表为2021年初步核算数。",
    ("《福建统计年鉴2022》", "22-5"): "1.2011-2019年数据根据第七次全国人口普查修订；2.三元区数据包含原梅列区数据。",
    ("《福建统计年鉴2023》", "21-1"): "1.本表按当年价格计算。2.本表为2022年初步核算数。",
    ("《福建统计年鉴2024》", "21-1"): "1.本表按当年价格计算。2.本表为2023年初步核算数。",
    ("《福建统计年鉴2025》", "21-1"): "1.本表按当年价格计算。2.本表为2024年初步核算数。",
}


def confirmed_note(vol: str, tab: str, note: str) -> str:
    """The confirmed Chinese note when Kimi's note is it (optionally followed by the ASCII English translation), else ''."""
    conf = CONFIRMED_NOTES.get((vol, tab))
    if conf and (note == conf or (note.startswith(conf) and note[len(conf):].isascii())):
        return conf
    return ""


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def same_number(a: str, b: str) -> bool:
    try:
        return Decimal(a) == Decimal(b)
    except InvalidOperation:
        return False


DOT_ZERO = Counter()  # rows whose Kimi string was the blind string plus ".0", per province (before any other rule)


def verified_rows() -> list[dict]:
    """Every Kimi row with its verified value (blind value where the two differ as numbers; Kimi's string otherwise)."""
    out = []
    for lane, folder in LANES:
        kimi = read(INCOMING / folder / f"city_history_{lane}.csv")
        blind = read(AUDIT / f"{lane}_blind.csv")
        if len(kimi) != len(blind):
            sys.exit(f"{lane}: {len(kimi)} Kimi rows, {len(blind)} blind rows")
        for i, (k, b) in enumerate(zip(kimi, blind), start=1):
            if b["行号"] != str(i) or any(k[c] != b[c] for c in ("省", "地区名（照原文）", "指标名（照原文）", "年份", "年鉴卷名", "表号和表名全名")):
                sys.exit(f"{lane} row {i}: blind file is not aligned with the Kimi file")
            kv, bv = k["数值（照原文）"].strip(), b["数值（照原文）"].strip()
            value, corrected = kv, False
            if kv == bv + ".0":  # an xls float artefact in Kimi's string: the blind re-read has the printed form
                value = bv
                DOT_ZERO[k.get("省", "")] += 1
            elif kv != bv and not same_number(kv, bv):
                value, corrected = bv, True
            out.append({**k, "_lane": lane, "_row": i, "_value": value, "_corrected": corrected, "_kimi": kv})
    return out


def volume(prov: str, raw: str) -> tuple[str, int]:
    """('《浙江统计年鉴2024》', 2024) from a Kimi spelling such as '2024年 浙江统计年鉴' or '山东统计年鉴—2019'."""
    years = re.findall(r"20\d{2}", raw)
    if len(years) != 1:
        sys.exit(f"volume year not readable: {raw!r}")
    rest = re.sub(r"20\d{2}|年(?!鉴)|[\s\-—－]", "", raw).replace("年鉴年鉴", "年鉴")
    if rest not in PROVINCES[prov][2]:
        sys.exit(f"volume name not in {prov}'s series: {raw!r} -> {rest!r}")
    return f"《{rest}{years[0]}》", int(years[0])


def split_table(text: str) -> tuple[str, str]:
    t = text.replace("\xa0", " ").strip()
    m = re.match(r"^(\d+-\d+)\s*(.*)$", t)
    if not m:
        sys.exit(f"table number not readable: {text!r}")
    return m.group(1), m.group(2).strip()


def map_indicator(name: str, title: str) -> str | None:
    """A canonical key, or a drop reason prefixed with '!'."""
    n = name.strip()
    if "人均" in n and ("生产总值" in n or "gdp" in n.lower()):
        return "!人均地区生产总值"
    if n in GDP_NAMES:
        return "地区生产总值"
    if n in POP_NAMES:
        return "年末常住人口"
    if "可支配收入" in n or n in BARE_INCOME:
        bare = n in BARE_INCOME or re.sub(r"[（(]元[）)]$", "", n) in BARE_INCOME
        if not bare:
            if "城镇" in n and not ("农村" in n or "农民" in n):
                return "城镇居民人均可支配收入"
            if ("农村" in n or "农民" in n) and "城镇" not in n:
                return "农村居民人均可支配收入"
            return "!收入名称不明"
        urban, rural = "城镇" in title, "农村" in title
        if "城乡" in title or "全体居民" in title or urban == rural:
            # the column label itself says which (lead, 7 Dec): 城镇 / 城镇居民 / 农村 / 农村居民 under a 城乡 title
            label = re.sub(r"[（(]元[）)]$", "", n)
            if label in NAME_SIDE and "全体" not in title:
                return NAME_SIDE[label] + "+"
            return "!收入表题不分城乡"
        return "城镇居民人均可支配收入" if urban else "农村居民人均可支配收入"
    return "!其他指标"


def load_cities() -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = defaultdict(list)
    for c in json.loads(CITIES.read_text(encoding="utf-8")):
        if re.fullmatch(r"\d{6}", c.get("code") or "") and c.get("type") in ("地级市", "自治州", "地区", "盟"):
            by[(c.get("states") or [None])[0]].append(c)
    return by


def match_city(name: str, cities: list[dict]) -> tuple[dict | None, str]:
    """(city, '') or (None, reason). `name` as printed."""
    if VARIANT.search(name):
        return None, "名称变体（①、含/不含）"
    n = re.sub(r"[\s\xa0　#]", "", name)
    n = re.sub(r"[*＊a-z]+$", "", n)
    if n in COUNTY_LEVEL or re.search(r"(县|区)$", n) and n not in ALIASES:
        return None, "县级或非地级"
    if n in ("全省", "全区", "合计", "总计") or n.endswith("省"):
        return None, "全省合计"
    full = ALIASES.get(n, n)
    hits = [c for c in cities if full in (c["full"], c["name"]) or (not full.endswith("市") and full + "市" == c["full"])]
    if len(hits) != 1:
        return None, "未匹配"
    return hits[0], ""


def main() -> None:
    rows = verified_rows()
    cities_by = load_cities()
    existing = set()
    for p in sorted(OUT_DIR.glob("city_history_*.csv")):
        if re.search(r"_k(9|10)\.csv$", p.name):
            continue
        for r in read(p):
            if r.get("地级代码"):
                existing.add(r["地级代码"])

    drops: dict[str, Counter] = defaultdict(Counter)
    rows_in: Counter = Counter()
    unmatched: dict[str, Counter] = defaultdict(Counter)
    mapping: Counter = Counter()
    candidates: dict[tuple, list[dict]] = defaultdict(list)  # (prov, code, key, year) -> rows
    corrected_seen: list[dict] = []

    for r in rows:
        prov = r["省"]
        rows_in[prov] += 1
        if prov in HELD_PROVINCES:
            drops[prov]["省整体暂不接入（无原件）"] += 1
            continue
        if prov not in PROVINCES:
            sys.exit(f"unknown province {prov!r}")
        vol, vyear = volume(prov, r["年鉴卷名"])
        tab, title = split_table(r["表号和表名全名"])
        key = map_indicator(r["指标名（照原文）"], title)
        by_label = key.endswith("+")
        key = key.rstrip("+")
        shown = ("DROP " + key[1:]) if key.startswith("!") else key + ("（按列名；表题为城乡）" if by_label else "")
        mapping[(prov, r["指标名（照原文）"].strip(), r["表号和表名全名"].replace("\xa0", " ").strip(), shown)] += 1
        if (prov, vyear) in HELD_VOLUMES:
            drops[prov]["卷暂不接入（无原件）"] += 1
            continue
        if key.startswith("!"):
            drops[prov][key[1:]] += 1
            continue
        unit = r["单位（照原文）"].strip()
        unit = "元" if unit == "元/人" else unit
        if key == "地区生产总值" and prov == "海南":
            drops[prov]["海南生产总值（万元口径）"] += 1
            continue
        if key == "地区生产总值" and unit == "万元":
            drops[prov]["生产总值单位万元"] += 1
            continue
        if unit != UNITS[key]:
            drops[prov][f"单位不符（{unit}）"] += 1
            continue
        year = int(r["年份"])
        if key == "年末常住人口" and (year < POP_FIRST_YEAR or vyear < POP_FIRST_VOLUME):
            drops[prov]["人口：2020年前或2021卷前"] += 1
            continue
        if key == "地区生产总值" and year < GDP_FIRST_REVISED_YEAR and vyear < GDP_FIRST_REVISED_VOLUME:
            drops[prov]["生产总值：2019年前且2020卷前（四经普修订前）"] += 1
            continue
        if key == "年末常住人口" and prov in POP_NOT_YEAR_END:
            drops[prov]["人口：原表未印年末"] += 1
            continue
        city, why = match_city(r["地区名（照原文）"], cities_by[PROVINCES[prov][0]])
        if not city:
            drops[prov][why] += 1
            unmatched[prov][f"{r['地区名（照原文）']}（{why}）"] += 1
            continue
        if city["code"] in existing:
            sys.exit(f"{city['code']} {city['full']} is already in another city history file")
        value = r["_value"]
        if not re.fullmatch(r"\d+(\.\d+)?", value):
            drops[prov]["数值不是数字"] += 1
            continue
        note = (r["表注原文（有才抄）"] or "").strip()
        candidates[(prov, city["code"], key, year)].append({
            "city": city, "key": key, "year": year, "value": value, "unit": UNITS[key], "vol": vol, "vyear": vyear,
            "tab": tab, "title": title, "note": note, "src": r, "by_label": by_label})

    out_rows: dict[str, list[dict]] = defaultdict(list)
    conflicts: list[str] = []
    notes_used: Counter = Counter()
    notes_dropped: Counter = Counter()
    for (prov, code, key, year), cands in sorted(candidates.items()):
        newest = max(c["vyear"] for c in cands)
        top = [c for c in cands if c["vyear"] == newest]
        drops[prov]["较早卷（被最新卷取代）"] += len(cands) - len(top)
        if len({c["value"] for c in top}) > 1:
            drops[prov]["同卷两表数值不同"] += len(top)
            conflicts.append(f"{prov} {top[0]['city']['full']} {key} {year} {top[0]['vol']}: "
                             + "、".join(f"表 {c['tab']} {c['value']}" for c in top))
            continue
        top.sort(key=lambda c: (c["src"]["_lane"], c["src"]["_row"]))
        pick = top[0]
        drops[prov]["同卷重复（同数，留一行）"] += len(top) - 1
        note = re.sub(r"^注[：:]\s*", "", pick["note"])
        if note:
            conf = confirmed_note(pick["vol"], pick["tab"], note)
            if conf:
                notes_used[(prov, pick["vol"], pick["tab"])] += 1
            else:
                notes_dropped[(prov, pick["vol"], pick["tab"], note)] += 1
            note = conf
        if pick["src"]["_corrected"]:
            corrected_seen.append(pick)
        out_rows[prov].append({**pick, "note": note})

    header = ["地级代码", "城市", "指标", "年份", "数值", "单位", "年鉴卷", "表号", "表题", "表注原文"]
    written = {}
    for prov, rs in out_rows.items():
        rs.sort(key=lambda c: (c["city"]["code"], KEYS.index(c["key"]), c["year"]))
        abbr, suffix, _ = PROVINCES[prov]
        path = OUT_DIR / f"city_history_{abbr.lower()}_{suffix}.csv"
        buf = io.StringIO(newline="")
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header)
        for c in rs:
            w.writerow([c["city"]["code"], c["city"]["full"], c["key"], c["year"], c["value"], c["unit"], c["vol"], c["tab"],
                        c["title"], c["note"]])
        path.write_text(buf.getvalue(), encoding="utf-8")
        written[prov] = (path, len(rs))

    # the report
    L = ["# K9/K10 city history: wiring report", "",
         "Written by `civ/tools/build_history_k9k10.py` (spec `docs/spec/HISTORY-K9K10.md`). Regenerate by running the script; do not edit by hand.", ""]
    L += ["## Per province", "", "| 省 | rows in | rows written | file |", "|---|---:|---:|---|"]
    for prov in sorted(rows_in, key=lambda p: (p not in PROVINCES, p)):
        path, n = written.get(prov, (None, 0))
        L.append(f"| {prov} | {rows_in[prov]} | {n} | {path.name if path else '—'} |")
    L += ["", "## Rows dropped, per province and rule", ""]
    for prov in sorted(drops, key=lambda p: (p not in PROVINCES, p)):
        L.append(f"- **{prov}**: " + "；".join(f"{k} {v}" for k, v in sorted(drops[prov].items(), key=lambda kv: -kv[1])))
    L += ["", "Rule order (a row is counted under the first rule that drops it): held province, held volume, indicator mapping, "
          "海南 GDP, GDP in 万元, unit, population year/volume, GDP before 2019 from a volume before 2020, 江苏 population, city name, newest volume, same-volume duplicates.", ""]
    L += ["## Names not matched or dropped by name", ""]
    for prov in sorted(unmatched):
        L.append(f"- {prov}: " + "、".join(f"{k} ×{v}" for k, v in sorted(unmatched[prov].items())))
    L += ["", "## Same volume, two tables, different values (dropped)", ""] + ([f"- {c}" for c in conflicts] or ["- none"])
    L += ["", "## Income rows admitted by their column label under a 城乡 title (lead, 7 Dec)", "",
          "Pairs (省, 指标名, 表) mapped by the column label 城镇/城镇居民/农村/农村居民; rows read → rows written after every other rule.", ""]
    admitted_in = {k: n for k, n in mapping.items() if "按列名" in k[3]}
    admitted_out = Counter((c["src"]["省"], c["src"]["指标名（照原文）"].strip(), c["src"]["表号和表名全名"].replace("\xa0", " ").strip())
                           for rs in out_rows.values() for c in rs if c["by_label"])
    for (prov, name, table, shown), n in sorted(admitted_in.items()):
        L.append(f"- {prov} | {name} | {table} → {shown.split('（')[0]}: {n} read, {admitted_out[(prov, name, table)]} written")
    if not admitted_in:
        L.append("- none")
    L.append(f"\nTotal written by this rule: {sum(admitted_out.values())}")
    L += ["", "## Remaining year-on-year GDP changes above +20% or below −10%", ""]
    steps = []
    for prov, rs in out_rows.items():
        g = defaultdict(dict)
        for c in rs:
            if c["key"] == "地区生产总值":
                g[c["city"]["full"]][c["year"]] = c
        for city, ys in sorted(g.items()):
            for a, b in zip(sorted(ys), sorted(ys)[1:]):
                ch = Decimal(ys[b]["value"]) / Decimal(ys[a]["value"]) - 1
                if ch > Decimal("0.2") or ch < Decimal("-0.1"):
                    steps.append(f"- {prov} {city} {a} {ys[a]['value']}（{ys[a]['vol']}）→ {b} {ys[b]['value']}（{ys[b]['vol']}）: {ch * 100:+.1f}%")
    L += steps or ["- none"]
    L += ["", "## Trailing \".0\" (lead, 7 Dec)", "",
          "Where Kimi's string is the blind string plus \".0\" (an xls float artefact), the blind string is used. Rows read with this, "
          "per province, before any other rule: " + ("；".join(f"{k} {v}" for k, v in sorted(DOT_ZERO.items())) or "none") + ". "
          "Strings that end in \".0\" in both reads are printed decimals and are kept.",
          "", "## 表注 rendering and already-published pages", "",
          "The per-row note line in city_pages.load_city_history now reads 《卷》表 N 注 (was 表 N 注). Checked 7 Dec by building "
          "web/data/c/ with the old and the new line and comparing the 70 JSON files for 广东, 湖北, 辽宁, 吉林 and 黑龙江 cities "
          "(codes 44, 42, 21, 22, 23): all byte-identical. The reason: none of those provinces' history files has a non-empty 表注原文; "
          "广东's table notes come through its own table_notes path, which was not changed."]
    L += ["", "## Review fixes (7 Dec, notes only; no figure changed)", "",
          "- 河北: 《河北统计年鉴2021》至《河北统计年鉴2025》表 3-8 表注 all say 石家庄市含辛集市、保定市含定州市和雄安新区 (read in each "
          "saved image); the semicolon's width is not certain, so the note is not quoted: a plain 河北 note line states the scope for 2020—2024. "
          "2019 (《河北统计年鉴2020》) keeps its own 表注原文 (保定市包含雄安新区; 辛集市 and 定州市 are printed as # sub-rows there).",
          "- The GDP start lines name only the volumes the series is taken from; the earlier claim that pre-2019 years appear only in "
          "pre-revision volumes is withdrawn (false for 江苏, unchecked elsewhere).",
          "- 甘肃: the 2021 volume's population table is not among the saved originals (its incomes were read).",
          "- 浙江, 福建, 湖南, 河北, 广西, 云南, 江西: GDP one volume per year, stated as such; 山东 (2021 from the 2023 volume, 2023—2024 from "
          "the 2025 volume), 四川 and 江苏 keep the newest-volume line.",
          "- 济南: 《山东统计年鉴2016》至《山东统计年鉴2019》 tables 10-18/10-19 list 莱芜市 separately (read in the saved extracts): a note on "
          "济南 only says its 2015—2018 incomes exclude 莱芜."]
    L += ["", "## Corrected cells written (blind value, Kimi was wrong)", ""]
    for c in sorted(corrected_seen, key=lambda c: (c["city"]["code"], c["key"], c["year"])):
        L.append(f"- {c['city']['full']} {c['key']} {c['year']}: {c['value']} (Kimi {c['src']['_kimi']}; {c['src']['_lane']} row {c['src']['_row']})")
    L += ["", "## 表注原文", "", "Carried (confirmed against the saved original):"]
    L += [f"- {p} {v} 表 {t}: {n} rows" for (p, v, t), n in sorted(notes_used.items())] or ["- none"]
    L += ["", "Not carried: 四川 9-7/9-11 (quoted once in the province note instead), 河北 2021-2025 3-8 (the semicolon's width cannot be read from the images), 浙江 2016-2018 17-2 (about 人均生产总值 only, not shown):"]
    L += [f"- {p} {v} 表 {t}: {n} rows: {note[:80]}" for (p, v, t, note), n in sorted(notes_dropped.items())] or ["- none"]
    L += ["", "## Indicator mapping (省, 指标名, 表号和表名全名 → key or DROP, rows)", "", "| 省 | 指标名 | 表 | → | rows |", "|---|---|---|---|---:|"]
    for (prov, name, table, key), n in sorted(mapping.items()):
        L.append(f"| {prov} | {name} | {table} | {key} | {n} |")
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    for prov, (path, n) in sorted(written.items()):
        print(f"{prov}: {n} rows -> {path.relative_to(ROOT)}")
    print(f"report -> {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
