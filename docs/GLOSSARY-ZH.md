# 界面用语表（GLOSSARY-ZH）

The single list of Chinese words the browser map uses. Written for ZH-UI-1 (4 Dec 2026). When a string in `civ/web`
needs a word that is in this table, use the word here; when it needs a new one, add it here first.

Sources: the game-term table in `docs/research/civ-rules-4-turns-rivals-interface.md` (§ glossary), the header of
`provinces.csv`, `civ/web/data/nation.json` (labels the previous builder already shipped), and PLAYERS.md.

## 1. Three kinds of number (must never be confused)

| Kind | Label shown | Where | Rule |
|---|---|---|---|
| Real statistic | the table's own name + year, e.g. 地区生产总值（2023 年） | detail rows, tooltips, reports | Print the table's own digits: 4802.6 亿元, 49,327 元. Source and year beside it. |
| Derived value | 推算 / 由…计算 | shares, ratios, per-person | Say what it is computed from. |
| Game value | 游戏产出 | yield tiles (粮食, 生产力, 金币, 科技, 文化) | Always say what real figure it is made from: 粮食（游戏产出）· 取自第一产业就业 688 万人. |

Missing data: **无数据**, with the reason when known. Never 0.

## 2. Game words

| English | 中文 | Note |
|---|---|---|
| turn | 回合 | |
| city | 城市 | |
| population | 人口 | |
| food | 粮食 | game yield; made from 第一产业就业 |
| production | 生产力 | game yield; made from 第二产业就业 |
| gold | 金币 | game yield; made from 地区生产总值 |
| science | 科技 | game yield; made from 研发经费 (the previous build chose 科技 over 科研; kept) |
| culture | 文化 | game yield; made from 文化、体育和娱乐业法人单位从业人员数 (经济普查); null for cities other than the four 直辖市 |
| yield | 产出 | 游戏产出 when it must be told apart from a statistic |
| tech | 科技 | |
| policy | 政策 | |
| wonder | 奇观 | |
| lens | 视图 | the map colouring; "Terrain" lens = 地形 |
| almanac / encyclopedia | 资料手册 | the pedia |
| report | 报告 | 全国报告 for the national report |
| leaderboard | 排行榜 | |
| province (state) | 省份；省级行政区 | 省份 in short labels, 省级行政区 in definitions |
| national capital | 首都 | |
| provincial capital | 省会 | |
| minimap | 小地图 | |
| share | 分享 | |
| search | 搜索 | |
| help | 帮助 | |
| shortcut | 快捷键 | |

## 3. Statistic names (from `provinces.csv` and `nation.json`)

| Column | 中文 (as shown) | Unit | Year |
|---|---|---|---|
| 常住人口 | 常住人口 | 人 | 2020（七普） |
| 地区生产总值 | 地区生产总值 | 亿元 | 2023 |
| 第一/二/三产业增加值 | 第一产业增加值 … | 亿元 | 2023 |
| 年末就业人员 | 年末就业人员 | 万人 | 2023 |
| 第一/二/三产业就业 | 第一产业就业 … | 万人 | 2023 |
| 居民人均可支配收入 | 居民人均可支配收入 | 元 | 2023 |
| 粮食总产量 | 粮食总产量 | 万吨 | 2023 |
| R&D经费内部支出 | 研发经费 (R&D 经费内部支出) | 亿元 | 2023 |
| 发电量 | 发电量 | 亿千瓦时 | 2023 |
| 普通高等学校数 | 普通及职业高等学校 | 所 | 2023 |
| 城市人口 (Natural Earth POP_MAX) | 城市人口（估计） | 人 | 无单一年份 |

Industry names: 第一产业（农、林、牧、渔业）, 第二产业（工业和建筑业）, 第三产业（服务业）.

## 3a. City figures and names (V5)

| Term | Chinese | Note |
|---|---|---|
| 2020 census population of a city | 2020 年第七次全国人口普查 | the line printed with a census figure; no 约 |
| Estimate (Natural Earth) | 约 … · Natural Earth 估计，无单一年份 | a figure that is not a census count |
| Pinyin | 拼音 / 带声调拼音 | toned form shown under the city name |
| Pinyin initials | 拼音首字母 | search only |
| Official romanisation | 官方罗马字母拼写 | e.g. Hohhot; search only |
| Reading to be confirmed | 读音待确认 | searchable, toned pinyin not shown |

## 3b. Ports and airports (HUBS-1)

| English | 中文 | Note |
|---|---|---|
| Ports and airports (map switch) | 港口与机场 | the one switch in the Map menu |
| airport | 机场 | |
| port | 港口 | 沿海港口 / 内河港口 by the table's 沿海 / 内河 |
| coastal / inland | 沿海 / 内河 | |
| passenger throughput | 旅客吞吐量 | 万人次 in tooltips; the table's own digits are 人次 |
| cargo and mail throughput | 货邮吞吐量 | 吨 |
| aircraft movements | 起降架次 | 架次 |
| cargo throughput | 货物吞吐量 | 万吨 |
| foreign-trade cargo throughput | 外贸货物吞吐量 | 万吨 |
| container throughput | 集装箱吞吐量 | 万TEU (TEU is kept as printed in the Ministry's table) |
| above zero, below one unit ("…" in the table) | 不足 1 万吨 / 不足 1 万TEU | never 0 and never 无数据 |
| blank cell in the table | 无数据（原表为空） | never 0 |
| icon stands at the city | 位置按所在城市标注，不是机场（港口）本身的位置 | both tables list cities only, no coordinates |

## 4. Units and number style

| Thing | Write | Not |
|---|---|---|
| ten thousand / hundred million | 万 / 亿 / 万亿 | K, M, B |
| money | 元, 亿元 | $, ¥ |
| distance / area | 公里 / 平方公里 | km, mi |
| mass / energy | 吨, 万吨 / 千瓦时, 亿千瓦时 | |
| depth / height | 米 | m |
| missing | 无数据 | –, 0, N/A |
| ratio to the national share | 相当于全国占比的 0.4 倍 | ×0.4 alone |
| rank | 第 3 位（共 31 个） | 3rd of 31 |

Precision: keep the source table's digits in detail rows. Compact forms (3 significant figures, 万/亿) only in the
top bar, banners, search results and lists. Digit grouping uses a comma (49,327) as NBS tables do.

Colour: 红涨绿跌 (red is up, green is down), always with an arrow or a sign, never colour alone.

## 5. Interface verbs and labels

| English | 中文 |
|---|---|
| Close (Esc) | 关闭（Esc） |
| Open … | 打开… |
| Show all / Show fewer | 全部显示 / 收起 |
| Copy link | 复制链接 |
| Download image | 下载图片 |
| Link copied | 已复制链接 |
| Back | 返回 |
| Source | 来源 |
| Related | 相关 |
| Loading the map | 正在载入地图… |
| Could not load | 无法载入 |
| Beyond the borders (not mapped) | 境外（不在地图范围内） |
| Water / Land | 水域 / 陆地 |

## 6. Names kept in their original language (credits)

Andrej Karpathy, usaciv, MIT, Natural Earth, GeoNames, ETOPO1 (NOAA), MODIS (NASA). Chinese agencies by their Chinese names:
国家统计局, 科学技术部, 财政部.

## 7. Type

Sans (body): `"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif` (CSS `--font-zh`).
Serif (headings, map labels): `"Songti SC", "STSong", SimSun, "Noto Serif CJK SC", serif` (CSS `--font-zh-serif`).
No uppercase, no wide letter-spacing on Chinese. No font files, no web fonts.
