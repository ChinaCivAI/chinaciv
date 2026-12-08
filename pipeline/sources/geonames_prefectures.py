"""The official list of China's cities (prefecture level and above), with GeoNames coordinates.

`data/manual/prefectures_geo.csv` (copied from `data-v5/prefectures-geo.csv`) has 340 rows: the 333 prefecture-level
units, the 4 municipalities, Hong Kong, Macau and Taipei. Names, six-digit codes and types are the list's own; the
latitude and longitude of each are GeoNames' (CC BY 4.0, https://www.geonames.org). Nothing is downloaded.

The CSV also carries GeoNames' population column. It is deliberately NOT read: GeoNames' figures are not a census, and
the map's city population comes from Natural Earth or, when it exists, `data/manual/prefectures_stats.csv`
(see build/cities.py).
"""

from __future__ import annotations

import csv
import hashlib

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo

CSV_PATH = ROOT / "data" / "manual" / "prefectures_geo.csv"
CSV_REL = "data/manual/prefectures_geo.csv"
HEADER = [
    "code", "name_full", "name_short", "type", "province", "province_code", "is_provincial_capital", "lat", "lon",
    "geonames_id", "feature_code", "geonames_population", "match_quality", "note",
]
N_ROWS = 340  # 333 prefecture-level units + 4 municipalities + Hong Kong + Macau + Taipei


def read_rows(path=CSV_PATH) -> list[dict]:
    """The CSV's rows as dicts of text (UTF-8 BOM dropped). Raises ValueError on an unexpected header."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if rows[0] != HEADER:
        raise ValueError(f"{path}: unexpected header {rows[0]}")
    return [dict(zip(HEADER, r)) for r in rows[1:] if r]


class GeoNamesPrefectures(Source):
    info = SourceInfo(
        id="geonames_prefectures",
        title="GeoNames 地名库（地级行政区的经纬度）与行政区划名单",
        publisher="GeoNames",
        homepage="https://www.geonames.org",
        license="CC BY 4.0（署名）",
        description="340 个地方的经纬度取自 GeoNames：333 个地级行政区、4 个直辖市、香港、澳门和台北。名称、六位行政区划代码"
        "和类型来自名单本身（该 CSV 的备注称依据民政部的行政区划代码表）。GeoNames 的人口一栏不使用。",
        used_for=["城市（名单、位置、中文名）"],
    )

    def fetch(self, force=False):
        if not CSV_PATH.exists():
            raise FileNotFoundError(f"{CSV_REL} is missing; it is a local list and cannot be downloaded")

    def local_files(self) -> list[dict]:
        data = CSV_PATH.read_bytes()
        return [{"file": CSV_REL, "url": CSV_REL, "retrieved": None, "sha256": hashlib.sha256(data).hexdigest(),
                 "bytes": len(data), "local": True}]

    def process(self):
        rows = read_rows()
        if len(rows) != N_ROWS:
            raise ValueError(f"{CSV_REL}: expected {N_ROWS} rows, got {len(rows)}")
        out = []
        for r in rows:
            for k in ("name_full", "name_short", "type", "province_code", "lat", "lon"):
                if not r[k].strip():
                    raise ValueError(f"{CSV_REL}: {r['name_short'] or r['name_full']!r} has a blank {k}")
            out.append({
                "code": r["code"].strip() or None,  # Taipei has none (the code list has no Taiwan prefectures)
                "name_full": r["name_full"].strip(), "name_short": r["name_short"].strip(), "type": r["type"].strip(),
                "province_code": r["province_code"].strip(), "provincial_capital": r["is_provincial_capital"].strip() == "yes",
                "lat": float(r["lat"]), "lon": float(r["lon"]),
            })
        return {"vintage": "GeoNames 坐标（CC BY 4.0）", "rows": out}
