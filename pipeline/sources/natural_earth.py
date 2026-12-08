from ..core.geo import bbox_intersects, geojson_lines, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

# Pinned to a release tag so the content (and sha256) cannot change under the same URL.
TAG = "v5.1.2"
BASE = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson"
# lon/lat window around China and the map margin (see world.py). The south edge is -1° so the neighbours' land in the
# rows added for the southern South China Sea (world.FRAME_SOUTH_POINT; the frame's bottom corners reach about 0°N)
# is not drawn as sea. ETOPO1 and MODIS still stop at 12°N, so that land and sea have no elevation or cover samples.
BBOX = (64.0, -1.0, 141.0, 58.0)
SIMPLIFY_DEG = 0.01  # drop outline vertices closer than this to the last kept one (~1 km)

# The national outline: these features of the China point-of-view countries file (which includes Taiwan in CHN).
NATIONAL_A3 = {"CHN", "HKG", "MAC"}
# Admin-1 records that make up the provinces: every China record, plus Taiwan, Hong Kong and Macau, whose
# Natural Earth admin-1 records (counties, districts) are merged into one region each.
ADMIN1_A3 = {"CHN", "TWN", "HKG", "MAC"}
MERGE_INTO = {"CN-X01~": "46"}  # the Paracel Islands record joins Hainan

# GB/T 2260 code, ISO 3166-2:CN suffix, one-character abbreviation, short map label, full Chinese name (GB/T 2260),
# English name, and the Natural Earth key that selects its admin-1 features (iso_3166_2, or adm0_a3 for the three
# regions merged from smaller units). Statistics for 71, 81 and 82 are always null (see build/states.py).
PROVINCES = [
    ("11", "BJ", "京", "北京", "北京市", "Beijing", "CN-BJ"),
    ("12", "TJ", "津", "天津", "天津市", "Tianjin", "CN-TJ"),
    ("13", "HE", "冀", "河北", "河北省", "Hebei", "CN-HE"),
    ("14", "SX", "晋", "山西", "山西省", "Shanxi", "CN-SX"),
    ("15", "NM", "蒙", "内蒙古", "内蒙古自治区", "Inner Mongolia", "CN-NM"),
    ("21", "LN", "辽", "辽宁", "辽宁省", "Liaoning", "CN-LN"),
    ("22", "JL", "吉", "吉林", "吉林省", "Jilin", "CN-JL"),
    ("23", "HL", "黑", "黑龙江", "黑龙江省", "Heilongjiang", "CN-HL"),
    ("31", "SH", "沪", "上海", "上海市", "Shanghai", "CN-SH"),
    ("32", "JS", "苏", "江苏", "江苏省", "Jiangsu", "CN-JS"),
    ("33", "ZJ", "浙", "浙江", "浙江省", "Zhejiang", "CN-ZJ"),
    ("34", "AH", "皖", "安徽", "安徽省", "Anhui", "CN-AH"),
    ("35", "FJ", "闽", "福建", "福建省", "Fujian", "CN-FJ"),
    ("36", "JX", "赣", "江西", "江西省", "Jiangxi", "CN-JX"),
    ("37", "SD", "鲁", "山东", "山东省", "Shandong", "CN-SD"),
    ("41", "HA", "豫", "河南", "河南省", "Henan", "CN-HA"),
    ("42", "HB", "鄂", "湖北", "湖北省", "Hubei", "CN-HB"),
    ("43", "HN", "湘", "湖南", "湖南省", "Hunan", "CN-HN"),
    ("44", "GD", "粤", "广东", "广东省", "Guangdong", "CN-GD"),
    ("45", "GX", "桂", "广西", "广西壮族自治区", "Guangxi", "CN-GX"),
    ("46", "HI", "琼", "海南", "海南省", "Hainan", "CN-HI"),
    ("50", "CQ", "渝", "重庆", "重庆市", "Chongqing", "CN-CQ"),
    ("51", "SC", "川", "四川", "四川省", "Sichuan", "CN-SC"),
    ("52", "GZ", "贵", "贵州", "贵州省", "Guizhou", "CN-GZ"),
    ("53", "YN", "云", "云南", "云南省", "Yunnan", "CN-YN"),
    ("54", "XZ", "藏", "西藏", "西藏自治区", "Xizang", "CN-XZ"),
    ("61", "SN", "陕", "陕西", "陕西省", "Shaanxi", "CN-SN"),
    ("62", "GS", "甘", "甘肃", "甘肃省", "Gansu", "CN-GS"),
    ("63", "QH", "青", "青海", "青海省", "Qinghai", "CN-QH"),
    ("64", "NX", "宁", "宁夏", "宁夏回族自治区", "Ningxia", "CN-NX"),
    ("65", "XJ", "新", "新疆", "新疆维吾尔自治区", "Xinjiang", "CN-XJ"),
    ("71", "TW", "台", "台湾", "台湾省", "Taiwan", "TWN"),
    ("81", "HK", "港", "香港", "香港特别行政区", "Hong Kong", "HKG"),
    ("82", "MO", "澳", "澳门", "澳门特别行政区", "Macau", "MAC"),
]
NULL_STATS = {"71", "81", "82"}


def simplify_ring(ring, tol=SIMPLIFY_DEG):
    out = [ring[0]]
    for p in ring[1:-1]:
        if abs(p[0] - out[-1][0]) >= tol or abs(p[1] - out[-1][1]) >= tol:
            out.append(p)
    out.append(ring[-1])
    return out if len(out) >= 4 else []


def window_rings(geom):
    rings = [simplify_ring(r) for r in geojson_rings(geom) if bbox_intersects(r, BBOX)]
    return [r for r in rings if r]


def num(v):
    """A Natural Earth number, or None when missing, non-numeric, zero or negative (NE uses 0 and -99 for none)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return round(v) if v > 0 else None


class NaturalEarth(Source):
    info = SourceInfo(
        id="natural_earth",
        title="Natural Earth 1:10m（国家、省级区划、湖泊、河流、居民点）",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="公有领域",
        description="国界（取自中国视角国家文件中的中国、香港、澳门要素，该文件中的中国含台湾）、同一文件中的邻国"
        "（以雾化显示）、一级行政区文件中的省界、大型湖泊、主要河流，以及带 Natural Earth 人口估计的居民点。轮廓简化到"
        f"约 1 公里。文件固定为 natural-earth-vector {TAG} 版。",
        used_for=["国界", "省界和省名", "境外陆地（雾化）", "湖泊", "河流", "城市（位置、名称、人口估计）"],
    )

    FILES = [
        "ne_10m_admin_0_countries_chn",
        "ne_10m_admin_1_states_provinces",
        "ne_10m_lakes",
        "ne_10m_rivers_lake_centerlines",
        "ne_10m_populated_places",
    ]

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in self.FILES:
            self.download(f"{BASE}/{name}.geojson", self._path(name), force=force)

    def _features(self, name):
        return load_geojson(self.raw_dir / self._path(name))

    def process(self):
        national, countries = [], []
        for f in self._features("ne_10m_admin_0_countries_chn"):
            p = f["properties"]
            rings = window_rings(f["geometry"])
            if not rings:
                continue
            if p.get("ADM0_A3") in NATIONAL_A3:
                national.extend(rings)
            else:
                countries.append({"name": p["ADMIN"], "rings": rings})

        key_of = {row[6]: row[0] for row in PROVINCES}
        rings_of: dict[str, list] = {row[0]: [] for row in PROVINCES}
        ne_zh: dict[str, str] = {}
        for f in self._features("ne_10m_admin_1_states_provinces"):
            p = f["properties"]
            a3 = p.get("adm0_a3")
            if a3 not in ADMIN1_A3:
                continue
            iso = p.get("iso_3166_2")
            code = MERGE_INTO.get(iso) or key_of.get(iso) or (key_of.get(a3) if a3 != "CHN" else None)
            if code is None:
                raise ValueError(f"unmapped China admin-1 record {iso!r} ({p.get('name')})")
            rings_of[code].extend(window_rings(f["geometry"]))
            if a3 == "CHN" and iso in key_of:
                ne_zh[code] = p.get("name_zh")
        # The full Chinese names above are the GB/T 2260 names; Natural Earth's must agree for the 31 mainland
        # records (the three merged regions are named here, not by Natural Earth).
        mismatch = {r[0]: (ne_zh.get(r[0]), r[4]) for r in PROVINCES if r[0] not in NULL_STATS and ne_zh.get(r[0]) != r[4]}
        if mismatch:
            raise ValueError(f"Natural Earth Chinese province names differ from GB/T 2260: {mismatch}")
        provinces = []
        for code, abbr, abbr_zh, name, name_zh, name_en, _ in PROVINCES:
            if not rings_of[code]:
                raise ValueError(f"no outline for province {code} {name_en}")
            provinces.append({
                "code": code, "abbr": abbr, "abbr_zh": abbr_zh, "name": name, "name_zh": name_zh,
                "name_en": name_en, "null_stats": code in NULL_STATS, "rings": rings_of[code],
            })

        lakes = []
        for f in self._features("ne_10m_lakes"):
            p = f["properties"]
            if (p.get("scalerank") or 99) > 8:
                continue
            rings = window_rings(f["geometry"])
            if rings:
                lakes.append({"name": p.get("name"), "name_zh": p.get("name_zh"), "rings": rings})
        rivers = []
        for f in self._features("ne_10m_rivers_lake_centerlines"):
            p = f["properties"]
            for line in geojson_lines(f["geometry"]):
                if bbox_intersects(line, BBOX):
                    rivers.append(
                        {"name": p.get("name"), "rank": 10 if p.get("scalerank") is None else int(p["scalerank"]),
                         "featurecla": p.get("featurecla"), "line": line}
                    )

        places = []
        for f in self._features("ne_10m_populated_places"):
            p = f["properties"]
            if p.get("ADM0_A3") not in ADMIN1_A3:
                continue
            places.append({
                "ne_id": p.get("NE_ID"),
                "name_en": p.get("NAME_EN") or p.get("NAME"),
                "name_zh": p.get("NAME_ZH") or None,
                "adm0_a3": p.get("ADM0_A3"),
                "adm1name": p.get("ADM1NAME"),
                "featurecla": p.get("FEATURECLA"),
                "lon": round(float(p["LONGITUDE"]), 5),
                "lat": round(float(p["LATITUDE"]), 5),
                "pop_max": num(p.get("POP_MAX")),
            })
        print(f"    {len(national)} national rings, {len(countries)} foreign countries, {len(provinces)} provinces, "
              f"{len(lakes)} lakes, {len(rivers)} river lines, {len(places)} populated places")
        return {
            "vintage": f"Natural Earth {TAG} (1:10m)",
            "_files": [self._path(n) for n in self.FILES],
            "national": national,
            "countries": countries,
            "provinces": provinces,
            "lakes": lakes,
            "rivers": rivers,
            "places": places,
        }
