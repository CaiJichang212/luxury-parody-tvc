---
name: luxury-parody-tvc
description: >-
  将平民特产、廉价日用品或街边小吃（如隆江猪脚饭、剑门豆腐干、阆中保宁醋、老北京布鞋、不锈钢脸盆、塑料凳、人字拖、折耳根、散装酒等）按“王左导演风格”创作为反差伪奢侈品TVC大片。当用户要求“把X拍成买不起/吃不起/喝不起的样子”、“王左导演风拉片复刻”、“平民特产奢华大片”、“反差伪奢牌广告脚本/分镜”、“去塑料感AIGC商业大片提示词与双轨SRT编译”时立即激活本技能。
---

# Luxury Parody TVC Studio v2.0.0（平民特产顶奢大片工业管线）

本技能沉淀自 13 个真实百万级风格实战会话的全链路复盘，将王左导演反差顶奢方法论升级为 **Step 0–6 零复制工业管线**。核心纪律：**「80% 导演冷面祛魅轨 ↔ 20% 顶奢重混响赋魅轨」**、**8 大跨领域美学母版 + 系列反同质化记忆**、**7 套无齿孔电影光学/物理程序转场**、**TTS 实证字数预算与默认 `[120.0s, 180.0s]` 可配置时长硬门禁**、**两波次物理锁锚防漂移**，以及全部下沉至 `engine/` 的纯数据驱动共享运行时（单项目自写脚本 **`0 LOC`**）。

> **共享路径约定**：
> - 插件根目录：`PLUGIN_DIR=/Users/lzc/TNTprojectZ/AprojectZ/plugins/luxury-parody-tvc/skills/luxury-parody-tvc`
> - 系列记忆库：`REGISTRY_PATH=/Users/lzc/Pictures/Gemini创造/.agents/tvc_series_registry.json`
> - 跨会话后端熔断缓存：`/tmp/tvc_backend_health.json`

---

## Step 0：只读入参消歧、环境能力探针与系列记忆检查

在写任何文件之前，**严格只读**完成 4 项前置防呆（根治路径填反、换题污染、错别字与盲撞 429）：

1. **入参消歧与正字门禁**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_ops.py" verify-inputs --project-dir "<PROJ>" [--ref-dir "<REF>"] [--topic "<选题>"]
   ```
   - 若发现项目保存路径为空而参考案例栏指向空目录（如 `#06` 误填），立即纠偏并输出一屏路径摘要。
   - 若用户口语写法与权威地标正字存在偏差（如“雪棉豆沙” vs “雪绵豆沙”），定案为 **“画面/封面/配音锁权威正字 + B 站 Tag 双词全收”**。
2. **本地运行时与能力探针**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_ops.py" env-check --project-dir "<PROJ>"
   ```
   自动校验 `python3` / `numpy`（`/opt/homebrew/bin/python3`）、`ffmpeg`/`ffprobe`、`swiftc`，并写入 `<PROJ>/env_manifest.json`（固化 `VIDEO_GEN_AVAILABLE: false`，零浪费跳过无效 Veo 试探）。
3. **跨会话生图/配音后端健康探测**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_ops.py" probe-backends --show
   ```
   读取 `/tmp/tvc_backend_health.json`（含 `gemini-app`、`image-generator`、`ark` 冷却截止时间与非交互 `< /dev/null` 探活状态）。处于 429 冷却期的后端**严禁并发试探**，直接切至健康通道。
4. **读取系列记忆库（反同质化先验）**：
   用 `read_file` 检查 `/Users/lzc/Pictures/Gemini创造/.agents/tvc_series_registry.json` 最近 3 期的 `archetype`、`naming_algorithm` 与 `transition_style.preset`，确保本期不与近 3 期连撞同一母版与同一造牌算法。

---

## Step 1：强制双路联网风土考据、伪史实证伪与多音字定标

**硬铁律**：严禁凭空编造“非遗年份/历史典故/地标参数”，每部作品动笔前必须执行联网考据（优先调用 `byted-web-search` 技能或 `search_web`）：

1. **双路权威检索**：
   - **路线 A（地理与国标工艺）**：核实精确行政区划（如是否撤县设区）、气候/日照/水质数据、国家地理标志年份、非遗准确级别（国家级 / 省级 / 市级）、传统物理尺寸与标准包装形态（用于锁定 `ANCHOR_PROP_01`）。
   - **路线 B（世俗槽点与伪科普证伪）**：主动排雷网络流传的伪史实/营销谣言，提炼 1–2 个“用真实冷知识反杀顶奢洋规矩”的降维笑点（如高盐国标反杀俄式少盐鱼子酱、1618 保宁醋早于 1628 佛罗伦萨七贼醋）。
2. **物理特征与痛点四维拆解**：
   - 精确几何尺寸与拓扑（长×宽×厚 mm、倒角、压纹、瓶肩/袋口结构）；
   - 世俗廉价痛点（用于逆向神圣化洗白）；
   - 地域图腾别称（`省X` / 江湖戏称）；
   - **内外双层偷换标题**：外标题全国泛流量低门槛（穿戴用“买不起”、美食用“吃不起”、饮品用“喝不起”）；片内 `00:00` 首帧大字与首句旁白瞬间偷换为地域图腾别称（`outer_title != inner_title`）。
3. **前置多音字与生僻字定标表**：
   列出本片全部食材/地名/古法工艺多音字（如 盛 `chéng`、拐磨 `guǎi mò` vs 磨浆 `mó jiāng`、阆 `láng`、郫 `pí`、涪 `fú`、酵 `jiào`），写入 `spec.json` 的 `terroir_research.polyphone_pronunciations` 与 `pronunciation_notes`，由 `tvc_vo_timeline.py` 自动合并 `POLYPHONE_DICT` 注入配音包，消灭返录。

---

## Step 2–4：8 大美学母版、7 套无齿孔转场、字数时长预算与严格编译

**必读参考**：执行前先用 `read_file` 读取 [archetype-and-vi-matrix.md](./references/archetype-and-vi-matrix.md) 与 [rhetoric-and-aigc-playbook.md](./references/rhetoric-and-aigc-playbook.md)。

### 1. 选定唯一跨领域寄生母版（8 选 1）
严禁把所有小吃/酱料无脑塞进米其林！按选品物理气质从 **8 大跨领域美学体系** 中破壁跨界借壳：
1. `western_haute_couture` —— 西式先锋高定 / 马术皮具旷野大片
2. `atelier_sculpture_design` —— 工坊溯源 / 现代雕塑家居与意大利鞍革大片
3. `michelin_caviar_terroir` —— 米其林三星 Fine Dining / 风土料理与沙龙香水大片
4. `chinese_imperial_liquor` —— 中式政商名酒 / 山河岁月国礼大片
5. `haute_horology_engineering` —— 瑞士独立制表 / 精密微机械计量工坊大片（极适配几何规整的小吃、五金、工业日用品）
6. `renaissance_apothecary_alchemy` —— 文艺复兴古药房 / 酿造炼金术与古法醋酒坊大片（极适配酱醋发酵、草本茶饮、膏方调料）
7. `sothebys_auction_archive` —— 顶级艺术拍卖行 / 博物馆古董鉴定档案大片（极适配珍稀/争议/历史老字号特产）
8. `oriental_scholar_ceremony` —— 东方文人器物 / 宋明茶道与金石篆刻礼器大片（极适配糕点、干果、茶饮、传统工艺器皿）

### 2. 选定无齿孔电影光学/物理转场预设（7 选 1，彻底废除旧版橙色胶片齿孔）
在 `spec.json` 的 `transition_style` 中填写以下 7 套之一（同时支持自定义 `primary_hex` / `secondary_hex` / `flash_hex`）：
- `noir_jcut` (`10f`)：暗黑光学淡入 + 暖象牙地平光脉冲（冷峻克制、高定/拍卖通用）
- `horology_iris` (`14f`)：12 叶片精密机械相机/制表光圈 + 蓝宝石中心耀斑
- `astrolabe_ink` (`14f`)：有机墨晕光漏 + 144 刻度旋转黄铜星盘
- `liquid_refraction` (`14f`)：同心焦散水波纹 + 琥珀/水色斜向折射光扫
- `brushed_blade` (`14f`)：45° 对角拉丝金属高光刃锐利切镜
- `lacquer_seal` (`14f`)：黑曜朱砂漆面光泽 + 几何印章画框
- `seamless_match_cut` (`0f`)：零幕间插帧，纯靠首尾帧光学匹配硬接

### 3. 黄金节奏、TTS 实证字数预算与可配置时长门禁
- **默认成片时长门禁**：`[120.0s, 180.0s]`（黄金完播带 **`145–175s`**），可按具体选题复杂度通过 `spec.duration_bounds_sec: {"min": ..., "max": ...}` 或 CLI `--min-duration-sec` / `--max-duration-sec` 灵活配置。
- **TTS 实证字数预算红线（根治 300s 膨胀）**：
  - 经验语速：A 轨中文 `4.10 字/s`（垫片 `+0.24s`）、B 轨中文 `1.95 字/s`（垫片 `+0.40s`）、外语 `2.10 words/s`、Hybrid `+0.48s`、落版 `+1.00s`；
  - **S01 冷开场**：严格 **`≤ 15` 汉字**、预估时长 **`≤ 4.20s`**，零 BGM 纯干声；
  - **全片总中文字数**：控制在 **`440–485` 汉字**（A 轨 `≤ 415` 字、B 轨 `≤ 70` 字，禁止在 B 轨塞入冗长停顿指令）；
  - 全片总镜数 **`32–45` 镜**，常规单镜 `[1.50s, 6.00s]`，全片 **ASL `≤ 6.0s`**（最佳 `3.8–4.8s`），B 轨时长占比 **`10%–35%`**（最佳 `18%–28%`）；
  - 第 3 或第 4 幕必埋 **1 处庄严骈文尾字/声画破功** + **1 处高奢×平民双符号同框**，全片必含 **`≥ 1` 处首尾帧接力 Match Cut**（使用 `end_frame_prompt_en` 与显式 `end_anchor_refs`）。
- **道具几何拓扑锁死与落版契约**：
  - `anchors.prop_anchor` 必含 `locked_dimensions`、`locked_silhouette`、`locked_packaging`、`mandatory_geometry_tokens: [...]`；
  - 引用 `ANCHOR_PROP_01` 的镜头（除非显式标记 `allow_prop_metamorphosis: true`）须保证 **`≥ 90%`** 命中核心几何词；空镜/航拍尾帧显式写 `"end_anchor_refs": []`（禁止隐式继承）；
  - `brand_vi.endcard_has_baked_slogan: false`（推荐默认 `false`，由渲染引擎在末镜底部安全区动态矢量叠印 `closing_slogan`，避免 AI 乱码或丢 Slogan）。

### 4. 调用 `build_tvc_package.py --strict` 编译校验
```bash
python3 "$PLUGIN_DIR/scripts/build_tvc_package.py" "<PROJ>/spec.json" \
  --out-dir "<PROJ>" \
  --registry "/Users/lzc/Pictures/Gemini创造/.agents/tvc_series_registry.json" \
  --strict
```
- 产出 5 件套：`01_director_storyboard.md`、`02_aigc_prompts_pack.md`（自动经 `prompt_sanitizer` 剥离 `ANCHOR_*` 占位符并注入防鱼子酱/竞品词负向兜底）、`03_director_narration.srt`、`04_luxury_slogan_cards.srt`、**`timeline_25fps.json`（v2 Schema）**。
- `--strict` 模式下任意核心红线不达标将返回**退出码 `3`**，必须修订 `spec.json` 至 **0 ERROR / 0 阻断告警** 才可进入 Step 5。

---

## Step 5：两波次物理锁锚视觉生产、Gemini App 防撞规则与 4 级配额兜底

### 1. 强制“两波次物理锁锚并行管线”（根治“方瓶变圆瓶”与单批长尾）
1. **Wave 1（G0 物理锚点先行）**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" plan-wave1 --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
   ```
   仅生成 5–8 张纯白/中性灰底标准锚点图（`ANCHOR_PROP_01`、`ANCHOR_CHAR_01`、`ANCHOR_SUB_*`），落盘至 `<PROJ>/assets/anchors/` 并目视验收。
2. **G0 物理签收硬锁**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" verify-wave1 --project-dir "<PROJ>"
   ```
   未检测到合法 `≥1280px` 物理锚点图时非零退出，**严禁跳过 G0 直接起跑 Wave 2**。
3. **Wave 2（G1–G3 分片挂载锚点并发）**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" plan-wave2 --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --shard-size 14
   ```
   每批严格 **`≤ 14` 镜**（消除单批 43 图 `30m` 长尾），每批自动挂载 `assets/anchors/*.jpg` 参考图路径与清洗后的英文 Prompt；同步通过 `tvc_vo_timeline.py prepare-brief` 生成配音包并并发配音。

### 2. Gemini App（`Carbon` 模型）防撞与调度铁律
1. **显式锁死 `model="Carbon"`**：每次派发显式指定 `Carbon` 模型，彻底拦截随机掉回 `Helium` 导致生图/配音质量滑坡。
2. **一任务一隔离会话**：严禁将不相关任务混塞进同一会话，严禁跨项目借用会话池或对不同类型任务盲目 `followup`。
3. **防 UI 锁死与侧边栏风暴**：单次 `prepare-pool --count <= 2`（仅此单条命令需要 `BypassSandbox: true`，严禁与其他脚本用 `&&` 链式拼接）；多批派发错峰 **`≥ 30s`**；严禁在任务 Brief 中写入 `/tmp` 路径；强制要求末行输出 `DONE` 契约。
4. **Fast-Fail 探活 + `schedule` 同回合纪律**：派发后在 **`T+20s` / `T+60s`** 快速核验任务确实进入 `running` 状态，拦截 UI 秒败（`exit 11/12/13/14/18`）避免白等 8 分钟；**任何声称等待的操作必须与 `schedule` 工具在同一个回合内发出**（杜绝口头等待死睡）。
5. **红线禁令 —— 严禁把本地确定性渲染派给 Gemini App**：Swift 1080p25 渲染、`ffmpeg` 混音封装、矢量落版、封面合成、剪映导出等 100% 确定性本地任务，**一律在本地标准沙箱调用 `engine/` 执行**，绝对禁止外包给 Gemini App。

### 3. 四级生图配额熔断与兜底矩阵
当某生图通道触发 `HTTP 429` 或 `PIVOT_REASON_AUREUS_IMAGE_GENERATION_OUT_OF_QUOTA` 时，立即写入熔断缓存（`tvc_ops.py probe-backends --mark-429 <backend> --cooldown-min 240`）并按以下 4 级顺序优雅降级：

| 级别 | 触发条件 | 合法兜底路径 | 红线禁令 |
| :---: | :--- | :--- | :--- |
| **Tier 1** | 主力 `Gemini App` 健康 | 两波次锁锚分片（`≤14` 镜/批，挂载 `assets/anchors/*`，`Carbon`） | 禁单批 `>20` 镜无锁锚盲出 |
| **Tier 2** | 单通道 `429` | 查 `probe-backends` 健康缓存，切至健康云通道（内置 `image-generator` 或已配 `ep-...` 的 Ark）并单张探活后再批跑 | 禁未探活盲写 300 行 API 脚本 |
| **Tier 3** | 仅 `1–2` 镜局部瑕疵且全网配额归零 | 启用 **0 生图三维兜底**（`tvc_visual_bundler.py fallback-repair`）：① `reuse-match-frame` 复用 Match Cut 尾帧+Ken Burns；② `crop-edge` `ffmpeg` 微裁边缘杂物；③ 改 1 字台词并单条重配 WAV 实现 100% 声画对齐 | 严禁无限重试撞熔断墙 |
| **Tier 4** | 缺帧 **`> 2` 镜** 且全网配额归零 | **立即停机汇报用户等待配额恢复或换号** | **绝对禁止用 Swift/Python 写 CPU 2D 拼贴糊弄，绝对禁止跨项目盗用其他作品底图！** |

---

## Step 6：G3 视觉签收 → 共享引擎零复制交付 → G4 真阈值终审 → 系列登记

**零自写脚本**：全程直接调用插件 `engine/` 命令行，严禁从旧项目拷贝 `.py`/`.swift` 脚本：

1. **G3 渲染前全量联系表视觉签收**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>"
   ```
   用 `read_file` 目视检查 `<PROJ>/docs/contact_sheet_G3.jpg`，确认无鱼子酱串味、无畸变穿帮、道具几何一致后再开渲染。
2. **VO 归一化、时间轴重算与 0ms 双轨 SRT 同步**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_vo_timeline.py" sync-timeline \
     --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --auto-atempo 1.08
   ```
   *（注：`end_image_rel` 严格按 `spec.json` 强绑定，彻底消灭 `V2=0` 时序竞态；若末镜 `endcard_has_baked_slogan: false`，保留动态叠印标记。）*
3. **8 大母版配乐 + 7 套转场 Foley + `-14.0 LUFS` 广播级母带**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_audio_master.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
   ```
4. **Swift 预编译渲染（可选矢量落版 + 8 核 1080p25 视频 + 无损封装 + 16:9 & 4:3 双封面）**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" render-all --project-dir "<PROJ>" --workers 8
   ```
   - 自动 `TMPDIR=/tmp` + `-module-cache-path /tmp/luxury_tvc_swift_cache` + SHA-256 缓存二进制（`0` 沙箱报错）；
   - 自动探测并提取 `assets/clips/<SID>.mp4`（若有真 I2V 片段）；
   - 双封面严格留空右下角 **`22% × 28%`** B 站时长角标安全区。
5. **剪映 7 轨草稿 + 真阈值分镜 QA + B 站发布文案**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_jianying_exporter.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
   ```
   *（默认不生成死 `remotion-studio/`；仅用户显式要求时传 `--with-remotion`。）*
6. **G4 真阈值广播级终审（杜绝假绿）**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_ops.py" verify-all --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
   ```
   - 核验 `1920x1080 @ 25fps`、时长落在 `[min, max]`（默认 `[120.0, 180.0]s`）、`ASL <= 6.0s`、`-14.0 ± 0.6 LUFS`、`TP <= -1.0 dBTP`、SRT `0ms` 重叠；
   - 自动截取末镜 `t = duration - 2.5s` 至 `<PROJ>/docs/qa_endcard_frame.jpg`，必须用 `read_file` 目视确认片尾双联 Slogan 与品牌字标完整清晰、以及 `16:9` / `4:3` 封面安全区无遮挡；
   - **退出码 `0` 才算通过；任一项不达标返回 `2` 并定位修复**。
7. **更新系列记忆库**：
   ```bash
   python3 "$PLUGIN_DIR/engine/tvc_ops.py" update-registry \
     --spec "<PROJ>/spec.json" \
     --timeline "<PROJ>/timeline_25fps.json" \
     --registry "/Users/lzc/Pictures/Gemini创造/.agents/tvc_series_registry.json"
   ```

---

## Appendix A：`/swarm` 6 工位并发编排蓝图与权限/模型治理

当用户启用 `/swarm` 执行深度定制全流程时，按 **6 角色 + 独立只读 QA 闸门（G1–G4）** 编排，阶段结束立即 `kill` 回收上下文与配额：

### 1. 6 工位职责与文件所有权矩阵

| 工位名 | 阶段 | 独占交付物 | 核心职责 | 完毕动作 |
| :--- | :---: | :--- | :--- | :--- |
| **`research-terroir`** | Stage 1 | `docs/00_terroir_research.md` | 双路联网考据、伪科普证伪、权威物理尺寸、多音字表、反同质化母版建议 | G1 通过即 `kill` |
| **`script-compiler`** | Stage 1–2 | `spec.json` + 5 件套编译产物 | 编剧、字数预算控时、几何词锁死、`build_tvc_package.py --strict` 至 0 告警 | G2 通过即 `kill` |
| **`visual-ops`** | Stage 2–3 | `assets/anchors/*`、`assets/frames/*` | Wave 1 G0 锚点包 → 签收 → Wave 2 分片（`≤14` 图/批）与瑕疵修复 | G3 通过即 `kill` |
| **`audio-vo`** | Stage 2–3 | `redub_kit/*`、`assets/vo_raw/*`、`assets/audio/*` | 配音包生成、Gemini App 配音调度、`tvc_vo_timeline.py`、`tvc_audio_master.py` | 音频母带落盘即 `kill` |
| **`render-packager`** | Stage 4 | 成片 `.mp4`、双封面、剪映草稿、发布文案 | 调用 `tvc_compile_renderer.py render-all`、`tvc_jianying_exporter.py`（0 自写脚本） | G4 通过即 `kill` |
| **`verifier`** *(只读)* | G1–G4 全程 | `docs/qa_gate_report.md` | 独立只读审查：G1 考据与反套路 → G2 Spec/锚点逻辑 → G3 `contact_sheet_G3.jpg` → G4 `verify-all` + `qa_endcard_frame.jpg` + 双封面目视 | 终审完结汇报 `@coordinator` |

### 2. 工具权限与沙箱边界矩阵

| 操作类型 | Standard Sandbox (`BypassSandbox: false`) | MCP / 内置工具 | `BypassSandbox: true` | 备注 |
| :--- | :---: | :---: | :---: | :--- |
| 插件 `scripts/` 与 `engine/` 全套执行（含 `swiftc`、`ffmpeg`、`numpy`） | **✅ 默认首选** | — | ❌ 禁止 | `tvc_compile_renderer.py` 已内置 `/tmp` 缓存 |
| 读取 `brain/` 历史日志或检查图像/联系表 | ❌ 禁 shell 读 `brain/` | **✅ `read_file`** | ❌ 禁止 | `read_file` 原生支持图片与日志 |
| Gemini App 池扩容 `prepare-pool --count <= 2` | ❌ 受限 | — | **✅ 仅此单条命令** | 严禁与普通命令用 `&&` 拼接 |
| Gemini App 任务派发 / 联网搜索 | — | **✅ Coordinator 或授权 Worker** | 按需 | 若 Worker 无 MCP 权限，采取“Worker 备包 + Coordinator 代派” |

### 3. 模型锁定与无损热切换纪律
- **显式声明模型**：`swarm{action:"add"}` 时按用户需求显式锁定模型，防止退出 Plan Mode 后继承低能力模型导致漂移。
- **阶段清理**：上游工位产出签收后立刻 `swarm{action:"kill", name}`，严禁保留僵尸工位白耗上下文。
- **配额告急无损热切**：遇 `[quota]` 预警或容量耗尽，**严禁 `kill` 后重开丢历史**，直接调用 `swarm{action:"model", name:"all", model:"<target>"}` 保留全部上下文无缝续跑。

---

## Appendix B：22 条实战异常自愈速查表（13 会话实证沉淀）

| 编号 | 类别 | 高频故障现象 | 第一响应与 v2.0 自动化防呆方案 |
| :-: | :---: | :--- | :--- |
| **E-A1** | Spec/编译 | 配音后成片时长核爆（`147s → 300s+`） | 编剧前置锁死 `440–485` 汉字（`S01 ≤ 15` 字）；强制 `build_tvc_package.py --strict` TTS 实证语速拦截（退出码 `3`） |
| **E-A2** | Spec/编译 | 负向词写入真实竞品名引发误伤/反绘 | 严禁在 `spec.json` 出现真实竞品品牌名，统一使用泛化 `NO commercial logos, NO brand text` |
| **E-A3** | Spec/编译 | `ANCHOR_*` 泄露进 Prompt / `end_anchor_refs: []` 假值回落 | 由 `prompt_sanitizer()` 自动剥离内部 ID；代码严格用 `if shot.get("end_anchor_refs") is not None:` 判空 |
| **E-A4** | Spec/编译 | 非米其林项目分镜表印出“鱼子酱/胶片烧灼”样板 | 编译器全量读取 `spec.archetype_label` 与 `transition_style`，零硬编码行业词 |
| **E-B1** | 环境/渲染 | Swift 沙箱 `ModuleCache` 权限拦截 (`13/13` 复发) | 一律走 `engine/tvc_compile_renderer.py`，自动 `TMPDIR=/tmp` + `-module-cache-path /tmp/luxury_tvc_swift_cache` + SHA-256 缓存 |
| **E-B2** | 环境/渲染 | 复制旧项目脚本导致 `🟢 PASS` 假绿与脏音频路径传染 | 单项目 **`0 LOC`** 脚本，全量调用插件 `engine/`；QA 改为真阈值断言，失败返回退出码 `2` |
| **E-B3** | 环境/渲染 | `--audio-only` 冲突或 `V2_match_cut_endframes: 0` 竞态 | 阶段命令彻底解耦；`end_image_rel` 严格按 `spec.json` 强绑定，绝不因当时磁盘缺图写 `null` |
| **E-B4** | 环境/渲染 | 末镜落版丢失片尾双联 Slogan | `brand_vi.endcard_has_baked_slogan: false` 驱动渲染引擎在末镜底部安全区矢量叠印，且 G4 必查 `qa_endcard_frame.jpg` |
| **E-B5** | 环境/渲染 | `python3 -c` f-string 报错、zsh 中文全角 `？` glob 失败、`ffprobe` 多参错 | 禁止手搓脆弱单行 shell，统一调用 `engine/tvc_ops.py` 标准化子命令 |
| **E-B6** | 环境/渲染 | `cp` 覆盖同 inode 软链报错 / CoreGraphics 径向渐变中心硬斑 | 拷贝前校验 `src.resolve() == dst.resolve()`；渲染引擎所有背景径向渐变强制 `startRadius >= 18` |
| **E-C1** | 视觉/配额 | 内置 `image-generator` 全账号 HTTP `429` 雪崩 | 先跑 `tvc_ops.py probe-backends`；首遇 429 立即 `--mark-429` 熔断并切备用通道；禁缺帧 `>2` 做 CPU 拼贴 |
| **E-C2** | 视觉/配额 | 火山 Ark / ModelScope 未经探活盲写 300 行脚本全挂 | 所有备用 API 必须先经 `probe-backends`（`< /dev/null` 非交互）验证凭证与 `ep-...` 后方可启用 |
| **E-C3** | 视觉/配额 | Gemini App 生图全局 `OUT_OF_QUOTA` 熔断 | `≤2` 帧局部瑕疵启用 `tvc_visual_bundler.py fallback-repair`（0 生图三维兜底）；`>2` 帧停机汇报 |
| **E-C4** | 视觉/配额 | 单批 43 图 `30m` 长尾 vs 无锚点并发跨批变形 | 物理强制 **Wave 1 G0（`verify-wave1` 门禁）→ Wave 2（`≤14` 镜/批挂载锚点）** |
| **E-C5** | 视觉/配额 | 渲染完才看图致全盘作废 / 非鱼子酱食材被画上黑鱼子 | 渲染前必跑 `tvc_ops.py contact-sheet` 签收 G3；`prompt_sanitizer` 对非鱼子酱题材自动追加 `NO caviar eggs, NO black fish roe` |
| **E-D1** | 配音/调度 | Gemini App `exit 11/12/13/14/18` 槽位争抢与模型掉回 `Helium` | 显式传 `model="Carbon"`、一任务一隔离会话、`prepare-pool --count <= 2`、派发错峰 `≥30s` |
| **E-D2** | 配音/调度 | 异步派发秒败却盲等 8m / 漏调 `schedule` 死睡 49m | 强制 `T+20s/60s` 快探确认 `running`；任何声明等待必须在同回合内发出 `schedule` 工具调用 |
| **E-D3** | 配音/调度 | 中文多音字误读、句尾吞字、B 轨戏剧停顿拖爆时长 | 内置 45+ 词 `POLYPHONE_DICT` + 项目多音字表；`tvc_vo_timeline.py sync-timeline` 护栏（保守 `atempo <= 1.08`） |
| **E-D4** | 配音/调度 | 无原生 Veo/I2V 反复试探 & 本地渲染误派给 Gemini App | `env-check` 固化 `VIDEO_GEN_AVAILABLE: false`；严禁将本地 Swift/FFmpeg 确定性渲染外包给 Gemini App |
| **E-E1** | 入参/Swarm | 路径填反 / 中途换题 / 菜品错别字 | Step 0 只读 `verify-inputs` 消歧 + 权威正字/B 站双词 Tag 策略，确认后再写盘 |
| **E-E2** | 入参/Swarm | 沙箱禁止访问 `~/.agents` / `brain/` 报 `Operation not permitted` | 读文件统一走 `read_file`；仅单条 `prepare-pool` 独立使用 `BypassSandbox: true`，绝不链式提权 |
| **E-E3** | 入参/Swarm | Swarm Worker 缺 MCP 权限 / 模型继承漂移 / 配额耗尽 | 按 Appendix A 权限矩阵分工、显式锁模型、阶段完毕即 `kill`、配额预警用 `swarm model` 无损热切 |
