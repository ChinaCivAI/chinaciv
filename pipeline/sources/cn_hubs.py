"""China's airports (CAAC, 2025) and ports (Ministry of Transport, 2025), read from local CSV transcriptions.

`data/manual/airports_2025.csv` (268 rows) and `data/manual/ports_2025.csv` (65 rows) are transcriptions of the CAAC
2025 airport ranking table and the Ministry's 2025 port table, checked cell by cell against the publishers' files. The
2023 files (`airports_2023.csv`, `ports_2023.csv`) stay in the folder but are no longer read. Province, prefecture and
code come from the 2023 rows (and, for the airports the 2023 table lacks, from the project's city list). The 2025
port table has no foreign-trade column, so that column is blank. Nothing here downloads.

Numbers stay exact: values are carried as decimal text (no float rounding) and a blank cell is None (never 0). A "…"
in the Ministry's table is "not published": blank in the CSV and None here. UNDER_ONE ("<1") is kept for a table that
marks cells "above zero, below the unit"; UNDER_ONE_CELLS (port, column pairs) lists them and is empty for 2025.
"""

from __future__ import annotations

import csv
import hashlib
from decimal import Decimal

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo

UNDER_ONE = "<1"

AIRPORTS_REL = "data/manual/airports_2025.csv"
PORTS_REL = "data/manual/ports_2025.csv"
AIRPORTS_PATH = ROOT / AIRPORTS_REL
PORTS_PATH = ROOT / PORTS_REL

AIRPORT_HEADER = ["名称", "所在省", "所在地级市", "行政区划代码", "旅客吞吐量", "单位", "货邮吞吐量_吨", "起降架次_架次",
                  "统计年份", "旅客吞吐量名次", "来源表", "原表直链"]
PORT_HEADER = ["名称", "所在省", "所在地级市", "行政区划代码", "货物吞吐量_万吨", "外贸货物吞吐量_万吨", "集装箱吞吐量_万TEU",
               "沿海内河", "统计年份", "来源表", "原表直链"]
N_AIRPORTS = 268
N_PORTS = 65
# (port, column) pairs the source marks "above zero, below the unit". The 2025 table's "…" means not published, so none.
UNDER_ONE_CELLS: set[tuple[str, str]] = set()


def _read(path, header):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if r]
    if rows[0] != header:
        raise ValueError(f"{path.name}: unexpected header {rows[0]}")
    return rows[1:]


def _dec(cell: str) -> str | None:
    """The cell as exact decimal text; blank is None."""
    cell = cell.strip()
    if not cell:
        return None
    Decimal(cell)  # raises on anything that is not a number
    return cell


def _local_file(path, rel) -> dict:
    data = path.read_bytes()
    return {"file": rel, "url": rel, "retrieved": None, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "local": True}


class CaacAirports2025(Source):
    info = SourceInfo(
        id="caac_airports_2025",
        title="2025 年全国民用运输机场生产统计公报（附件：2025 年全国民用运输机场吞吐量排名）",
        publisher="中国民用航空局",
        homepage="https://www.caac.gov.cn/XXGK/XXGK/TJSJ/202602/P020260226360830390937.xlsx",
        license="版权归发布机构所有；本页引用其公开发布的统计数字并注明出处。",
        description="268 个运输机场 2025 年的旅客吞吐量（人次）、货邮吞吐量（吨）、起降架次（架次）和旅客吞吐量名次，"
        "来自公报附件《2025 年全国民用运输机场吞吐量排名》，已逐格对照原表。24 个机场的货邮吞吐量在原表中为空，"
        "这里记为无数据，不当作 0。原表只列所在城市，不列坐标：地图上的图标按所在城市标注，不是机场本身的位置。",
        used_for=["港口与机场（机场）"],
    )

    def fetch(self, force=False):
        if not AIRPORTS_PATH.exists():
            raise FileNotFoundError(f"{AIRPORTS_REL} is missing; it is a local transcription and cannot be downloaded")

    def local_files(self) -> list[dict]:
        return [_local_file(AIRPORTS_PATH, AIRPORTS_REL)]

    def process(self):
        rows = _read(AIRPORTS_PATH, AIRPORT_HEADER)
        if len(rows) != N_AIRPORTS:
            raise ValueError(f"{AIRPORTS_REL}: expected {N_AIRPORTS} rows, got {len(rows)}")
        out = []
        for r in rows:
            name, prov, city, code, pax, unit, cargo, moves, year, rank, _src, _url = (c.strip() for c in r)
            if unit != "人次" or year != "2025":
                raise ValueError(f"{AIRPORTS_REL}: {name}: unit {unit!r}, year {year!r}")
            # passengers and movements are blank for 连城/冠豸山 (and passengers for 黔东南/黎平) in the 2025 table: no data, kept None
            if not (name and prov and city and code and rank):
                raise ValueError(f"{AIRPORTS_REL}: {name or r}: a required cell is blank")
            out.append({"name": name, "province": prov, "city": city, "codes": code.split(";"),
                        "passengers": _dec(pax), "cargo_t": _dec(cargo), "movements": _dec(moves),
                        "rank": int(rank), "year": int(year)})
        return {"vintage": "2025 年（民航局《2025 年全国民用运输机场生产统计公报》）", "rows": out}


class MotPorts2025(Source):
    info = SourceInfo(
        id="mot_ports_2025",
        title="2025 年港口货物、集装箱吞吐量（规模以上港口）",
        publisher="中华人民共和国交通运输部",
        homepage="https://xxgk.mot.gov.cn/2020/jigou/zhghs/202601/P020260130498887936897.pdf",
        license="版权归交通运输部所有；本页引用其公开数字并注明出处。",
        description="65 个港口 2025 年的货物吞吐量（万吨）、集装箱吞吐量（万 TEU）和沿海或内河，来自交通运输部 2025 年表，"
        "已逐格对照原表；只收港口行，不收全国、沿海、内河和各省的合计行。2025 年的表没有外贸货物吞吐量，这一列为空。"
        "原表印作「…」的格子表示未公布，与其余空格一样记为无数据，不当作 0。原表只列所在城市，不列坐标：地图上的图标按所在城市标注，不是港口本身的位置。",
        used_for=["港口与机场（港口）"],
    )

    def fetch(self, force=False):
        if not PORTS_PATH.exists():
            raise FileNotFoundError(f"{PORTS_REL} is missing; it is a local transcription and cannot be downloaded")

    def local_files(self) -> list[dict]:
        return [_local_file(PORTS_PATH, PORTS_REL)]

    def process(self):
        rows = _read(PORTS_PATH, PORT_HEADER)
        if len(rows) != N_PORTS:
            raise ValueError(f"{PORTS_REL}: expected {N_PORTS} rows, got {len(rows)}")
        out, marked = [], set()
        for r in rows:
            name, prov, city, code, cargo, foreign, teu, kind, year, _src, _url = (c.strip() for c in r)
            if kind not in ("沿海", "内河") or year != "2025" or not (name and prov and city and code and cargo):
                raise ValueError(f"{PORTS_REL}: {name or r}: bad row")
            vals = {"foreign_wan": _dec(foreign), "teu_wan": _dec(teu)}
            for field, col in (("foreign_wan", "外贸货物吞吐量_万吨"), ("teu_wan", "集装箱吞吐量_万TEU")):
                if (name, col) in UNDER_ONE_CELLS:
                    if vals[field] is not None:
                        raise ValueError(f"{PORTS_REL}: {name} {col} should be blank (the source prints …)")
                    vals[field] = UNDER_ONE
                    marked.add((name, col))
            out.append({"name": name, "province": prov, "city": city, "codes": code.split(";"), "cargo_wan": _dec(cargo),
                        "coastal": kind == "沿海", **vals, "year": int(year)})
        if marked != UNDER_ONE_CELLS:
            raise ValueError(f"{PORTS_REL}: the '…' cells found {sorted(marked)} differ from {sorted(UNDER_ONE_CELLS)}")
        return {"vintage": "2025 年（交通运输部《2025 年港口货物、集装箱吞吐量》）", "rows": out}
