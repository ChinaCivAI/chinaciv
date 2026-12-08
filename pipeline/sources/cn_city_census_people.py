"""One local city file that the cities builder reads: the 2020 census 人口结构 (age shares, urban share, education, sex ratio).

Nothing is downloaded. The file is a copy of figures read from the provinces' own census bulletins (see
`build/city_census_people.py`, which reads it); this module lists it on the sources page with its sha256.
"""

from __future__ import annotations

from ..core.source import SourceInfo
from .cn_city_figures import REUSE, _Local

CENSUS_PEOPLE_REL = "data/manual/web_city_census_people_v1.csv"


class CityCensusPeople(_Local):
    REL = CENSUS_PEOPLE_REL
    info = SourceInfo(
        id="cn_city_census_people_2020",
        title="2020 年第七次全国人口普查：分市人口结构（年龄构成、城镇人口比重、受教育程度、性别比）",
        publisher="河北、辽宁、江苏、福建、山东、湖北、湖南、广东、广西、四川省（区）统计局和七普领导小组办公室（各省第七次全国人口普查公报）",
        homepage="",  # links are per row, in the file's 原表直链 column
        license=REUSE,
        description="各市的 0—14 岁、15—59 岁、60 岁及以上、65 岁及以上人口占比（%），城镇人口比重（%）和城镇、乡村人口（人），"
        "每 10 万人中大专及以上文化程度人数，以及性别比（女=100）。数字取自各省自己的第七次全国人口普查公报分市表，"
        "由本项目读取并逐格复核，照原样显示：不四舍五入，不补零，不用它们再算别的数。公报没有印的数字留空，面板上不显示，"
        "不当作 0（例如广西的公报只有受教育程度一栏，大多数省的公报没有分市城镇人口）。每一行的公报名称、原表链接和数据口径写在文件里，"
        "面板上原样显示。直辖市和台湾地区的城市不在表中。本文件有 146 个城市，覆盖 10 个省（区）。",
        used_for=["城市面板（人口结构）"],
    )

    def process(self):
        from ..build.city_census_people import read_census_people

        return {"vintage": "2020 年第七次全国人口普查（2020-11-01 零时）", "cities": len(read_census_people())}
