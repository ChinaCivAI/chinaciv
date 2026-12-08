"""《2025年城市建设统计年鉴》(住房和城乡建设部) and the three 直辖市's 2024 and 2025 bulletin figures, as local files listed on the sources page.

Nothing is downloaded. The files are copies of verified transcriptions (see `build/city_urban.py`, which reads them and
decides what the city page, the lenses and the rankings show); this module lists them with their sha256, the publisher and
the official link.
"""

from __future__ import annotations

from ..build import city_urban as cu
from ..core.source import SourceInfo
from .cn_city_figures import REUSE, _Local

LINK = "https://www.mohurd.gov.cn/cms_files/filemanager/1150240553/attach/202610/c8f8b7790dff4fd7979eec33b11ba886.xls"
NOTE = ("电子版年鉴只有数据表，没有“编制说明”和“主要指标解释”页，所以这些指标的官方定义原文无法引用；表头和单位照原表印出。"
        "年鉴于 2026-10-10 在住建部官网发布，数据年份 2025。")


class MohurdBuild2025(_Local):
    REL = cu.BUILD_REL
    info = SourceInfo(
        id="cn_mohurd_build_2025",
        title="2025年城市建设统计年鉴：城市市政公用设施水平、城市道路和桥梁（按城市分列）",
        publisher="住房和城乡建设部",
        homepage=LINK,
        license=REUSE,
        description="表 1-1-1（市政公用设施水平）和表 8-1-1（城市道路和桥梁）中 296 个城市的道路长度、道路面积、供水普及率、燃气普及率、"
        "污水处理率、建成区绿化覆盖率、人均公园绿地面积，取表中的两位小数原数；道路长度和道路面积取表的合计，不取“建成区”子列；"
        f"污水处理率取表中的总比率。个别城市的数字在原表里就超过 100%，照印。{NOTE}",
        used_for=["地图图层：建成区绿化覆盖率、人均公园绿地面积", "城市页：城市建设", "城市排行：建成区绿化覆盖率、人均公园绿地面积"],
    )

    def process(self):
        return {"vintage": "2025 年（住建部《2025年城市建设统计年鉴》）", "rows": len(cu.read_build())}


class MohurdMetro2025(_Local):
    REL = cu.METRO_REL
    info = SourceInfo(
        id="cn_mohurd_metro_2025",
        title="2025年城市建设统计年鉴：城市轨道交通（建成、在建）",
        publisher="住房和城乡建设部",
        homepage=LINK,
        license=REUSE,
        description="表 7-1-1（建成）和表 7-2-1（在建）中 58 行的线路长度和车站数（取“合计”列）。表里没有的城市不是 0，只是没有这一块；"
        "沈抚改革创新示范区在原表里没有行政区划代码，句容市、都江堰市、蒙自市是县级代码，都不在地图的城市上，不放。"
        f"{NOTE}",
        used_for=["地图图层：轨道交通运营里程", "城市页：城市建设", "城市排行：轨道交通运营里程"],
    )

    def process(self):
        rows, no_code = cu.read_metro()
        return {"vintage": "2025 年（住建部《2025年城市建设统计年鉴》）", "rows": len(rows), "no_code": no_code}


class MunicipalBulletins2025(_Local):
    REL = cu.MUNI_REL
    info = SourceInfo(
        id="cn_municipal_bulletins_2025",
        title="天津、重庆、上海 2024 和 2025 年统计公报数字（人均地区生产总值、居民人均可支配收入、社会消费品零售总额、一般公共预算收入）",
        publisher="天津市统计局、重庆市统计局、上海市统计局",
        homepage="https://www.tj.gov.cn/sq/tjgb/202603/t20260327_7271193.html",
        license=REUSE,
        description="三个直辖市自己的公报和统计年鉴数字，每行注明年份、单位、来源和原文链接。公报没有印绝对数的格子（天津的社会消费品零售总额只印了增速，"
        "上海 2025 年的人均生产总值还没有印）留空，页面写“无数据”。公报数是初步核算数；上海 2024 年取自《上海统计年鉴2025》，是终核数。",
        used_for=["城市页：直辖市公报数字"],
    )

    def process(self):
        return {"vintage": "2024 和 2025 年公报", "rows": sum(len(v) for v in cu.read_municipal().values())}
