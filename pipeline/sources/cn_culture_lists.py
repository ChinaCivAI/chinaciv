"""Three official culture lists (国家历史文化名城, 世界遗产, 国家 5A 级旅游景区) as local files, listed on the sources page.

Nothing is downloaded. The files are copies of the verified transcriptions in incoming/web-v3/culture-lists/ with two
corrections (see `build/culture_lists.py`, which reads them and decides what the city screen shows); this module lists
them with their sha256, the publisher and the official page.
"""

from __future__ import annotations

from ..build import culture_lists as cl
from ..core.source import SourceInfo
from .cn_city_figures import REUSE, _Local

CHECK = "各行已由另一人对照来源文件逐行复核（2026-12-05）。"
PREFECTURE = "地级归属按民政部 2023 年县以上行政区划代码；没有对应到单一地级行政区的行不放到任何城市上。"


class FamousCities(_Local):
    REL = cl.FAMOUS_REL
    info = SourceInfo(
        id="cn_famous_cities",
        title="国家历史文化名城名录（国家文物局名录及国务院批复）",
        publisher="国家文物局；国务院",
        homepage=cl.LINK_FAMOUS,
        license=REUSE,
        description="国家文物局《国家历史文化名城名录》（134 条，页面不印日期）加上名录未列的 13 份国务院批复，共 147 行，截至 2026 年 7 月"
        f"（最近一份为潍坊，国函〔2026〕80号）。第一至三批没有找到批复原件，只印批次；增补各行印国务院批复的成文日期和文号。{PREFECTURE}"
        "名城是县、县级市或区的（50 行），只在它所在的地级行政区里写“辖内国家历史文化名城”，不把该地级行政区本身写成名城。"
        f"寿县更正为淮南市（2023 年表中寿县 340422 属淮南）。不在名录里不等于否，地图上不写“否”。{CHECK}",
        used_for=["城市屏幕（文化名录：国家历史文化名城）"],
    )

    def process(self):
        rows = cl.read_famous()
        return {"vintage": "截至 2026 年 7 月（国务院批复）", "rows": len(rows),
                "county_level": sum(d["是否县级单位"] == "是" for d in rows)}


class WorldHeritage(_Local):
    REL = cl.HERITAGE_REL
    info = SourceInfo(
        id="cn_world_heritage",
        title="世界遗产名录（中国）",
        publisher="联合国教科文组织世界遗产中心；文化和旅游部数据服务；国家文物局",
        homepage=cl.LINK_HERITAGE,
        license=REUSE,
        description="中国的 61 项世界遗产（文化 42、自然 15、混合 4），截至 2026 年 7 月。中文名取自文化和旅游部数据服务（景德镇取自国家文物局 "
        f"2026-07-25 的通告）；列入年份照教科文组织页面。只有 34 项对应到单一地级行政区，才标注在城市上；长城、大运河等跨地的项目，"
        "以及没有找到所在地的项目不标注。15 项自然遗产在来源中只有英文名，不显示。"
        f"{PREFECTURE}{CHECK}",
        used_for=["城市屏幕（文化名录：世界遗产）", "地图图层：世界遗产"],
    )

    def process(self):
        rows = cl.read_heritage()
        return {"vintage": "截至 2026 年 7 月", "rows": len(rows), "placed": len(cl.placed_heritage(rows))}


class Scenic5A(_Local):
    REL = cl.SCENIC_REL
    info = SourceInfo(
        id="cn_scenic_5a",
        title="国家 5A 级旅游景区名录",
        publisher="文化和旅游部（数据服务）",
        homepage=cl.LINK_5A,
        license=REUSE,
        description="文化和旅游部数据服务《A级旅游景区》中的 5A 级景区，359 行（黄河壶口瀑布旅游区在陕西和山西各一行），2025 年 3 月载入，"
        "含 2024-12-26 公告（文旅资源发〔2024〕100号），按名录计数，截至 2024 年 12 月。页面不印截至日期；2025 年以后是否有新的确定公告、"
        f"是否摘牌，没有核对。348 行对应到单一地级行政区；11 行（跨地、省直辖县、兵团等）没有，不放到任何城市上。{PREFECTURE}"
        f"某地级行政区没有标注，不等于那里没有 5A 景区。兵团十师185团白沙湖景区来源归在兵团名下，没有放到阿勒泰。{CHECK}",
        used_for=["城市屏幕（文化名录：国家 5A 级旅游景区）"],
    )

    def process(self):
        rows = cl.read_scenic()
        return {"vintage": "截至 2024 年 12 月（2025 年 3 月载入）", "rows": len(rows), "placed": sum(bool(d["地级代码"]) for d in rows)}
