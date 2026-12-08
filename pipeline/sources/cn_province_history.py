"""The province history file, listed on the sources page.

Nothing is downloaded. `data/manual/web_province_history_v1.csv` is a copy of the verified transcription
`incoming/web-v5/province-history/province_history.csv` (10,323 rows, 3,317 cells re-read against the yearbook images,
0 disagreements); `build/province_history.py` reads it and decides what the province panel shows. `data/manual/web_province_bulletin_2025.csv`
is a copy of the verified `incoming/web-v7/province-latest/verify/verified.csv`: the 2025 figures of 18 provinces from their own
2025 statistical bulletins, shown as a marked 2025 row where no yearbook volume prints that year. The province panel's grain (2018-2025) and R&D (2014-2025)
columns come from `data/manual/web_province_grain_history_v1.csv`, `web_province_grain_2024.csv`, `province_rd_history_v23.csv` and
`web_province_rd_2015.csv` and `web_province_rd_2014.csv` (see the docstring of `build/province_history.py`).
"""

from __future__ import annotations

from ..core.source import SourceInfo
from .cn_city_figures import REUSE, _Local, _entry

REL = "data/manual/web_province_history_v1.csv"
BULLETIN_REL = "data/manual/web_province_bulletin_2025.csv"
EXTRA_RELS = ["data/manual/web_province_grain_history_v1.csv", "data/manual/web_province_grain_2024.csv",
              "data/manual/province_rd_history_v23.csv", "data/manual/web_province_rd_2015.csv", "data/manual/web_province_rd_2014.csv"]


class ProvinceHistory(_Local):
    REL = REL
    info = SourceInfo(
        id="cn_province_history",
        title="《中国统计年鉴》2014—2025 各卷：分省历年人口、城镇人口比重、地区生产总值、居民人均可支配收入",
        publisher="国家统计局",
        homepage="https://www.stats.gov.cn/sj/ndsj/",
        license=REUSE,
        description="分地区年末人口数（表 2-5/2-6，万人，2002—2024 年）、分地区年末城镇人口比重（表 2-6/2-7，%，2005—2024 年）、"
        "地区生产总值（表 3-9/3-14，亿元，2009—2024 年）和分地区居民人均可支配收入（表 6-17/6-18，元，2013—2024 年），"
        "共 31 个省、自治区、直辖市（不含香港、澳门特别行政区和台湾省）。原表为年鉴图片，由研究员转录，并对照原图逐格复核。"
        "各卷对同一年印的数字可能不同；每个年份只取刊载该年的最新一卷，不混用各卷，数字照原样显示，不做任何计算。"
        "另有 22 个省、直辖市、自治区的 2025 年一行（共 84 个数）不是年鉴数，取自各该省级统计部门发布的 2025 年国民经济和社会发展统计公报，"
        "页面上以 ＊ 标出并给出公报原文链接；年鉴刊载 2025 年后改用年鉴数。"
        "同一张表里的粮食总产量（万吨，2018—2025 年）取自国家统计局各年的粮食产量公告，研发经费（亿元，2014—2025 年）取自各年的《全国科技经费投入统计公报》，"
        "各年用各自的公告或公报，数字照原样显示；2014—2017 年的粮食数没有列出，因为 2018 年公告注明 2017 年数据已按第三次全国农业普查结果修正，修正后的分省数没有印出，各年公告的原数是修正前的口径。",
        used_for=["省级面板（历年数据）", "直辖市城市面板（历年数据）"],
    )

    def local_files(self) -> list[dict]:
        return [_entry(self.REL), _entry(BULLETIN_REL)] + [_entry(r) for r in EXTRA_RELS]

    def process(self):
        from ..build.province_history import read_rows

        rows = read_rows()
        return {"vintage": "《中国统计年鉴》2014—2025 各卷", "rows": len(rows)}
