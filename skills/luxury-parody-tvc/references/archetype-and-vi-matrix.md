# 八大跨领域美学母版、七套无齿孔转场与造牌矩阵（L3 按需参考 · v2.0）

> 仅在编剧构思阶段按需加载。全部数值门禁已下沉至 `build_tvc_package.py --strict` 与 `engine/__init__.py`，本表仅保留不可编码的美学意象、场域选型与造牌法。

## 一、 内外双层偷换标题钩子
- **外标题（`outer_title`）**：全国零门槛泛流量悬念，精准锁定感官动词（穿戴“买不起” / 美食“吃不起” / 饮品“喝不起”）。
- **内标题（`inner_title`）**：`00:00` 首帧大字与首句旁白瞬间切换为地域图腾别称（如 `四川省干` / `四川省醋` / `广西公文包`），触发本地 IP 认领与弹幕互动。

## 二、 八大跨领域寄生美学母版（8 Valid `archetype`）
> **反同质化铁律**：小吃/调味品严禁默认进 `michelin_caviar_terroir`！优先跨界借壳独立制表、现代雕塑工坊、古药房、拍卖行或东方雅集，且避开 `tvc_ops.py registry-summary --last 3` 的近期母版。

1. **`western_haute_couture`（西式先锋高定 / 马术旷野）**：Hermès / CHANEL / Balenciaga / Loro Piana 静奢。《Vogue Italia》直闪硬照、高纬度裸岩荒野、全身顺色或反人体工学乱穿、纯白骏马或旷野老裁缝。默认转场 `noir_jcut`。
2. **`atelier_sculpture_design`（工坊溯源 / 现代雕塑家居与鞍革）**：Cartier / Cassina / 意大利鞍革工坊。焦糖胡桃木无影棚 100mm 微距藏拙 + 水彩几何三视图 → 古典石拱廊斜阳孤置；模特死守“贵族厌倦感（Ennui）”。默认转场 `horology_iris` 或 `brushed_blade`。
3. **`michelin_caviar_terroir`（米其林风土 / 沙龙香水通感）**：《Chef's Table》野奢风土 + 沙龙香三调幻境。仅限强调风土微距与感官层次的争议食材，严禁复用黑板岩/料理镊/虎口37°C/洞穴/Maison/法国老主厨套话。默认转场 `liquid_refraction`。
4. **`chinese_imperial_liquor`（中式政商名酒 / 山河国礼）**：央视政商名酒大片。墨绿丝绒镜面水池 → 喀斯特云海悬崖 → 大河晨雾峡谷 → 丁达尔古窖陶坛 → 顶层落地窗宴会厅。默认转场 `lacquer_seal`。
5. **`haute_horology_engineering`（瑞士独立制表 / 精密微机械）**：Patek Philippe / A. Lange & Söhne 日内瓦工坊。深胡桃木制表台 + 无标拉丝黄铜千分尺 + 蓝宝石目镜 + 双槽腕表收藏匣（陀飞轮与平民原品并置）。极适配几何规整的小吃、五金与日用品。默认转场 `horology_iris`。
6. **`renaissance_apothecary_alchemy`（文艺复兴古药房 / 酿造炼金）**：Santa Maria Novella / 摩德纳香醋阁楼 / Aesop。石灰华大理石药剂台 + 手吹琥珀滴瓶 + 黄铜浑天仪 + 古木阁楼体积光 + 铜版植物手绘卷。极适配发酵酱醋、草本茶饮与老坛调料。默认转场 `astrolabe_ink`。
7. **`sothebys_auction_archive`（顶级拍卖行 / 博物馆孤品档案）**：Sotheby's 夜场图录 + 恒温文物档案。冷灰鉴定室 + 白手套放大镜/紫光灯 + 恒温展柜 + 拍卖锤与电话席 + `LOT` 档案编号。极适配怀旧/争议/老字号特产。默认转场 `brushed_blade` 或 `noir_jcut`。
8. **`oriental_scholar_ceremony`（东方文人雅集 / 宋明茶道大漆）**：京都茶室 + 宋瓷器物纪录片。枯山水青石雨幕 + 宣纸屏风斜影 + 宋代青瓷建盏 + 沉香细烟 + 金石拓片。极适配糕点、干果、茶饮、传统器皿。默认转场 `lacquer_seal`。

## 三、 七套无齿孔电影光学/物理转场（`transition_style.preset`）
- `noir_jcut`：黑曜光学淡入 + 暖象牙地平光脉冲（冷峻通用）
- `horology_iris`：12 叶片机械光圈闭合再启 + 拉丝黄铜倒角与蓝宝石耀斑
- `astrolabe_ink`：深琥珀墨晕扩散 + 144 刻度对向旋转黄铜星盘
- `liquid_refraction`：同心焦散水波折射 + 斜向晶透液体流光
- `brushed_blade`：45° 对角拉丝冷金属高光刃锐利切镜
- `lacquer_seal`：黑曜朱砂大漆流光 + 古典几何印框
- `seamless_match_cut`：零幕间插帧，纯靠首尾帧光学形态匹配直切

## 四、 四种伪奢牌造牌算法（`brand_vi.naming_algorithm`）
- **`one_letter_hijack`**：奢牌首字母/词根谐音偷换（`HERMÈS → TERMES 拖马仕`、`CHANEL → SHENEL 省耐儿`）
- **`pinyin_monogram`**：地域俗称拼音首字母罗马衬线大写 + 三分法负空间双层字标（`G D S D 广东省凳`、`J M D G 剑门豆腐干`）
- **`phonetic_vessel_hijack`**：方言吞音欧陆姓氏化 + 跨界容器夺舍（`ZHERGEN 折耳根`、`PIXIANOV 郫县豆瓣`）
- **`nickname_negative_space`**：民间戏称扶正 + 黑金山水负空间徽标（`广西公文包`、`河南省汤`）
