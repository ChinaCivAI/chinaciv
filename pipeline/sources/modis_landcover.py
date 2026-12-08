"""MODIS land cover (MCD12Q1 v6.1, IGBP classes), as rendered by NASA GIBS's public WMS (no login, no key).

GIBS serves the yearly IGBP layer as a paletted PNG whose colours map one-to-one to the 17 IGBP classes (its
published colormap, below). Nearest-neighbour rendering keeps the classes intact: a GIBS image holds only those
colours, plus transparent (no data). The PNG is decoded here with the standard library (zlib) only.
"""

import struct
import zlib

from ..core.source import Source, SourceInfo

YEAR = 2024
LAT, LON = (12, 58), (64, 141)  # same window as etopo.py
WIDTH, HEIGHT = 2567, 1534  # ~0.03° pixels (~3 km)
URL = (
    "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0"
    "&LAYERS=MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual&STYLES=&CRS=EPSG:4326"
    f"&BBOX={LAT[0]},{LON[0]},{LAT[1]},{LON[1]}&WIDTH={WIDTH}&HEIGHT={HEIGHT}&FORMAT=image/png&TIME={YEAR}-01-01"
)
FILE = f"modis_igbp_{YEAR}_lat{LAT[0]}_{LAT[1]}_lon{LON[0]}_{LON[1]}_{WIDTH}x{HEIGHT}.png"

# GIBS colormap MODIS_IGBP_Land_Cover_Type (colormaps/v1.3) → IGBP class. 0 = water, 255 = unclassified.
COLORS = {
    (134, 202, 227): 0, (33, 138, 33): 1, (49, 204, 49): 2, (152, 204, 49): 3, (150, 250, 150): 4,
    (141, 186, 141): 5, (186, 141, 141): 6, (245, 222, 179): 7, (218, 235, 157): 8, (255, 213, 0): 9,
    (240, 185, 103): 10, (71, 131, 181): 11, (250, 239, 115): 12, (255, 0, 0): 13, (153, 147, 86): 14,
    (255, 255, 255): 15, (191, 191, 189): 16, (100, 100, 100): 255,
}
CLASSES = {
    0: "Water", 1: "Evergreen needleleaf forest", 2: "Evergreen broadleaf forest", 3: "Deciduous needleleaf forest",
    4: "Deciduous broadleaf forest", 5: "Mixed forest", 6: "Closed shrubland", 7: "Open shrubland",
    8: "Woody savanna", 9: "Savanna", 10: "Grassland", 11: "Permanent wetland", 12: "Cropland",
    13: "Urban and built-up", 14: "Cropland/natural vegetation mosaic", 15: "Permanent snow and ice", 16: "Barren",
    255: "Unclassified",
}
# One character per class for compact interim rows; "." = no data (transparent).
CHARS = "0123456789abcdefg"
LEGEND = {**{CHARS[k]: k for k in range(17)}, "u": 255, ".": None}


def decode_png(data: bytes) -> tuple[int, int, int, list[bytes]]:
    """(width, height, bytes per pixel, rows) of an 8-bit RGB/RGBA non-interlaced PNG."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, hdr = 8, [], None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            hdr = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat.append(chunk)
    w, h, depth, ctype, _, _, interlace = hdr
    if depth != 8 or ctype not in (2, 6) or interlace:
        raise ValueError(f"unsupported PNG (depth {depth}, colour type {ctype}, interlace {interlace})")
    bpp = 4 if ctype == 6 else 3
    raw = zlib.decompress(b"".join(idat))
    stride = w * bpp
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        if f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b, c = prev[x], (prev[x - bpp] if x >= bpp else 0)
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif f != 0:
            raise ValueError(f"bad PNG filter {f}")
        rows.append(bytes(line))
        prev = line
    return w, h, bpp, rows


class ModisLandCover(Source):
    info = SourceInfo(
        id="modis_landcover",
        title=f"MODIS 土地覆盖类型 {YEAR}（MCD12Q1 v6.1，IGBP 分类）",
        publisher="美国国家航空航天局（NASA）/ 美国地质调查局 LP DAAC（MCD12Q1），由 NASA GIBS 渲染",
        homepage="https://lpdaac.usgs.gov/products/mcd12q1v061/",
        license="NASA 开放数据，无使用限制。引用：Friedl, M., Sulla-Menashe, D., 2022，doi:10.5067/MODIS/MCD12Q1.061",
        description=f"MCD12Q1 的 {YEAR} 年 IGBP 土地覆盖图层（500 米），从 NASA GIBS 公开 WMS 服务以一张约 0.03° 像元"
        f"（{WIDTH}×{HEIGHT}）的图片取得，覆盖整个地图范围，再按 GIBS 公布的配色表还原为 17 个 IGBP 类别。每个格子的"
        "地表覆盖及各类占比来自格内约 200 个取样像元。",
        used_for=["格子的地表覆盖（生物群系）", "森林、农田、建设用地占比"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        w, h, bpp, rows = decode_png((self.raw_dir / FILE).read_bytes())
        if (w, h) != (WIDTH, HEIGHT):
            raise ValueError(f"unexpected image size {w}×{h}")
        out, unknown = [], {}
        for r in rows:
            chars = []
            for x in range(0, len(r), bpp):
                if bpp == 4 and r[x + 3] == 0:
                    chars.append(".")
                    continue
                rgb = (r[x], r[x + 1], r[x + 2])
                k = COLORS.get(rgb)
                if k is None:
                    unknown[rgb] = unknown.get(rgb, 0) + 1
                    chars.append(".")
                else:
                    chars.append("u" if k == 255 else CHARS[k])
            out.append("".join(chars))
        if unknown:
            raise ValueError(f"colours outside the GIBS IGBP colormap: {sorted(unknown.items(), key=lambda t: -t[1])[:5]}")
        return {
            "vintage": f"MODIS MCD12Q1 v6.1 IGBP 分类，{YEAR} 年，经 NASA GIBS 取得，约 0.03°",
            "_files": [FILE],
            "crs": "EPSG:4326",
            # Pixel CENTRE of column 0 / row 0 and pixel size in degrees (rows go south).
            "lon0": LON[0] + (LON[1] - LON[0]) / WIDTH / 2, "dlon": (LON[1] - LON[0]) / WIDTH,
            "lat0": LAT[1] - (LAT[1] - LAT[0]) / HEIGHT / 2, "dlat": -(LAT[1] - LAT[0]) / HEIGHT,
            "cols": WIDTH, "rows_n": HEIGHT,
            "legend": LEGEND,
            "classes": {str(k): v for k, v in CLASSES.items()},
            "rows": out,
        }
