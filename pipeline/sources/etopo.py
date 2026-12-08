import csv

from ..core.source import Source, SourceInfo

# ETOPO1 (1 arc-minute) via NOAA ERDDAP, sampled every 5th point (~9 km). Served from upwell.pfeg.noaa.gov, the
# mirror of the coastwatch ERDDAP (same dataset id); coastwatch did not answer on 2026-12-04. The window covers the
# whole map rectangle (China plus the margin into its neighbours and the seas; see world.py).
STRIDE = 5
LAT, LON = (12, 58), (64, 141)
URL = (
    "https://upwell.pfeg.noaa.gov/erddap/griddap/etopo180.csv"
    f"?altitude%5B({LAT[0]}):{STRIDE}:({LAT[1]})%5D%5B({LON[0]}):{STRIDE}:({LON[1]})%5D"
)
FILE = f"etopo_lat{LAT[0]}_{LAT[1]}_lon{LON[0]}_{LON[1]}_stride{STRIDE}.csv"


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title="ETOPO1 全球地形模型",
        publisher="美国国家海洋和大气管理局（NOAA）国家环境信息中心，经 ERDDAP 下载",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="公有领域（美国政府作品）",
        description="陆地高程和海洋水深，约每 9 公里一个样本。每个格子的地势（平地、丘陵、山地、高山）由格内陆地样本的"
        "平均值和起伏（标准差）决定。",
        used_for=["地势（丘陵、山地）", "山体晕渲", "海洋水深"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        lat, lon, alt = [], [], []
        with open(self.raw_dir / FILE, newline="") as f:
            rows = csv.reader(f)
            next(rows), next(rows)  # header + units
            for la, lo, al in rows:
                if al == "NaN":
                    continue
                lat.append(round(float(la), 4))
                lon.append(round(float(lo), 4))
                alt.append(int(float(al)))
        return {
            "vintage": "ETOPO1, 1 arc-minute, sampled every ~9 km",
            "_files": [FILE],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
