"""Two official school lists as local files, listed on the sources page: the 第二轮“双一流”建设高校名单 and the 教育部
《全国普通高等学校名单》. Nothing is downloaded; `build/shuangyiliu.py` reads the files and joins them for the city lens."""

from __future__ import annotations

from ..build import shuangyiliu as sy
from ..core.source import SourceInfo
from .cn_city_figures import REUSE, _Local


class ShuangYiLiu2022(_Local):
    REL = sy.SYL_REL
    info = SourceInfo(
        id="cn_shuangyiliu_2022",
        title="第二轮“双一流”建设高校及建设学科名单（教研函〔2022〕1号 附件1）",
        publisher="教育部、财政部、国家发展改革委",
        homepage=sy.LINK_SYL,
        license=REUSE,
        description="第二轮“双一流”建设高校 147 所（2022 年），学校名称、建设学科和原文备注照原表印出。来源页是教育部网站的 http 地址"
        "（该站的 https 地址会跳转回 http）。",
        used_for=["地图图层：“双一流”建设高校"],
    )

    def process(self):
        return {"vintage": "2022 年（教研函〔2022〕1号）", "rows": len(sy.read_syl())}


class GaoxiaoMingdan2026(_Local):
    REL = sy.GXMD_REL
    info = SourceInfo(
        id="cn_gaoxiao_mingdan_2026",
        title="全国普通高等学校名单（截至 2026 年 6 月 17 日）",
        publisher="教育部",
        homepage=sy.LINK_GXMD,
        license=REUSE,
        description="教育部 2026-06-18 公布的《全国普通高等学校名单》，2,952 所（本科 1,412、专科 1,540）；只取学校名称、学校标识码、主管部门、"
        f"所在地、办学层次。本项目只用它给每所“双一流”建设高校找所在地；附件 xls 的 sha256 是 {sy.GXMD_XLS_SHA256}。"
        "来源页是教育部网站的 http 地址（该站的 https 地址会跳转回 http）。",
        used_for=["地图图层：“双一流”建设高校（学校所在地）"],
    )

    def local_files(self) -> list[dict]:
        return [*super().local_files(), {"file": "W020260618416094865984.xls", "url": sy.LINK_GXMD_XLS, "retrieved": None,
                                        "sha256": sy.GXMD_XLS_SHA256, "bytes": sy.GXMD_XLS_BYTES, "local": False}]

    def process(self):
        return {"vintage": "截至 2026 年 6 月 17 日", "rows": len(sy.read_gxmd())}
