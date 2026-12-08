"""Two local city files that the cities builder reads: the 70-city house price indices and the 168-city air ranking.

Nothing is downloaded. Both are copies of tables transcribed from official releases (see `build/city_living.py`, which
reads them); this module lists them on the sources page with their sha256.
"""

from __future__ import annotations

from ..core.source import SourceInfo
from .cn_city_figures import REUSE, _Local

HOUSE_REL = "data/manual/qwen_city_house70_v14.csv"
AIR_REL = "data/manual/qwen_city_air168_v14.csv"


class CityHouse70(_Local):
    REL = HOUSE_REL
    info = SourceInfo(
        id="cn_city_house70_2023_12",
        title="2023 年 12 月 70 个大中城市商品住宅销售价格指数",
        publisher="国家统计局",
        homepage="https://www.stats.gov.cn/sj/zxfb/202401/t20240117_1946600.html",
        license=REUSE,
        description="国家统计局《2023年12月份70个大中城市商品住宅销售价格变动情况》表1（新建商品住宅）和表2（二手住宅）："
        "每个城市的环比（上月=100）、同比（上年同月=100）和 1—12 月平均（上年同期=100）。这些是指数，不是价格；"
        "调查范围是各城市的市辖区，不包括县。原表为网页上的统计表格，由研究员转录，420 个数已对照原页逐格复核。"
        "大理一行没有采用：表中的大理只有市辖区，而地图上的 532900 是整个大理白族自治州。所以 69 个城市有这一栏。",
        used_for=["城市面板（住宅销售价格指数）"],
    )

    def process(self):
        from ..build.city_living import read_house70

        blocks, left = read_house70()
        return {"vintage": "2023 年 12 月（国家统计局，2024-01-17 发布）", "cities": len(blocks),
                "left_out": [x["name"] for x in left]}


class CityAir168(_Local):
    REL = AIR_REL
    info = SourceInfo(
        id="cn_city_air168_2023",
        title="2023 年 1—12 月 168 个重点城市空气质量排名前 20 位和后 20 位城市名单",
        publisher="生态环境部",
        homepage="https://www.mee.gov.cn/ywdt/xwfb/202401/t20240125_1064784.shtml",
        license=REUSE,
        description="生态环境部《2023年12月和1—12月全国环境空气质量状况》附表2，原表为图片，由研究员转录并对照原图逐行复核："
        "「2023年1—12月168个重点城市空气质量排名前20位和后20位城市名单」。表中并列的名次照原样标注并列；"
        "只有名单上的 43 个城市有这一栏，其余城市不在表中。原页没有说明排名依据什么指标，这里也不写。"
        "绵阳和长沙的备注是原表的脚注原文。",
        used_for=["城市面板（空气质量排名）"],
    )

    def process(self):
        from ..build.city_living import read_air168

        return {"vintage": "2023 年 1—12 月（生态环境部，2024-01-25 发布）", "cities": len(read_air168())}
