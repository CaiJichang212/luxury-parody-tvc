# Luxury Parody TVC Studio (`luxury-parody-tvc`) v2.0.0

将 2~20 元国民级平民日用品、地方小吃或散装特产（如隆江猪脚饭、剑门豆腐干、阆中保宁醋、老北京布鞋、不锈钢脸盆、塑料板凳、散装米酒等），按 **王左导演风格** 端到端解构、考据、编剧、锁锚生图、配音混音并渲染交付为千万级顶奢商业大片（Luxury Parody TVC）的完整工业级 Antigravity 插件与共享引擎。

## v2.0.0 核心升级亮点

1. **8 大跨领域寄生美学母版 + 系列反同质化记忆**：彻底打破“所有美食全进米其林黑板岩”的单极同质化，扩充至 8 大跨领域美学体系，配合 `/Users/lzc/Pictures/Gemini创造/.agents/tvc_series_registry.json` 自动检测近 3 部母版/算法撞车与 7 大高频套话词。
2. **7 套无齿孔电影光学/物理程序转场**：彻底废除低级橙色胶片齿孔，原生实现 `noir_jcut`、`horology_iris`、`astrolabe_ink`、`liquid_refraction`、`brushed_blade`、`lacquer_seal`、`seamless_match_cut`，配专属 48kHz Foley 拟音并支持 `assets/clips/<SID>.mp4` 原生 I2V 视频帧序列热插槽。
3. **TTS 实证字数预算 + 灵活时长硬门禁**：默认成片时长硬门禁 `[120.0s, 180.0s]`（黄金完播带 `145–175s`），支持按内容通过 `spec.duration_bounds_sec` 或 CLI `--min-duration-sec` / `--max-duration-sec` 灵活调整；`build_tvc_package.py --strict` 直接用实证语速（A 轨 `4.10 字/s`、B 轨 `1.95 字/s`）拦截时长核爆，不通过返回退出码 `3`。
4. **物理锁锚 + 几何拓扑复现门禁**：结构化 `mandatory_geometry_tokens` 与 `allow_prop_metamorphosis` 机制确保 `≥90%` 道具镜头锁死物理外观；`tvc_visual_bundler.py` 强制执行 **Wave 1 G0 物理锚点签收 → Wave 2 挂载参考图（`≤14` 镜/批）**，根绝“方瓶变圆瓶”。
5. **零复制共享运行时 `engine/`**：单项目脚本从 `~8,750 LOC` 降至 **`0 LOC`**。Swift 渲染引擎由 `tvc_compile_renderer.py` 自动注入 `TMPDIR=/tmp` 与 `-module-cache-path /tmp/luxury_tvc_swift_cache` 并按 SHA-256 缓存在 `/tmp/luxury_tvc_engine_v2/`，100% 根治标准沙箱 `ModuleCache` 报错；默认不生成死 `remotion-studio/`。
6. **真阈值广播级 QA（杜绝假绿 `🟢 PASS`）**：`tvc_ops.py verify-all` 实时校验分辨率/帧率、时长边界、ASL `≤6.0s`、EBU R128 `-14.0 ± 0.6 LUFS`、真峰值 `≤ -1.0 dBTP`、双轨 SRT `0ms` 重叠并抽检末镜 `qa_endcard_frame.jpg`，任一红线不达标即返回退出码 `2`。

---

## 目录结构

```text
plugins/luxury-parody-tvc/
├── plugin.json                              # v2.0.0 元数据
├── README.md
├── assets/
│   └── logo.svg
└── skills/
    └── luxury-parody-tvc/
        ├── SKILL.md                         # v2.0.0 全链路工业 SOP + /swarm 6工位蓝图 + 22条异常自愈表
        ├── references/
        │   ├── archetype-and-vi-matrix.md   # 8大美学母版 + 7套无齿孔转场矩阵 + 4种造牌算法
        │   └── rhetoric-and-aigc-playbook.md# 8大修辞 + 几何锁死/清洗协议 + 双轨声学参数
        ├── scripts/
        │   └── build_tvc_package.py         # v2 严格编译器（产出 5 件套含 timeline_25fps.json）
        └── engine/                          # 零复制纯数据驱动共享运行时
            ├── __init__.py                  # 共享常量、45+ 多音字词典、prompt_sanitizer
            ├── tvc_ops.py                   # 环境/后端探针、入参消歧、系列库、联系表、真阈值 QA
            ├── tvc_vo_timeline.py           # 配音包生成（含多音字表）+ 真实 WAV 时间轴重算
            ├── tvc_visual_bundler.py        # 两波次 G0 锁锚分片编包 + 0 生图三维兜底
            ├── tvc_audio_master.py          # 8 母版 NumPy DSP 配乐 + 7 转场 Foley + -14 LUFS 母带
            ├── tvc_render_engine.swift      # CoreGraphics 8核 1080p25 视频/转场画廊/矢量落版/双封面
            ├── tvc_compile_renderer.py      # Swift SHA-256 沙箱编译缓存 + 剪辑帧提取 + 渲染总控
            └── tvc_jianying_exporter.py     # 剪映 7 轨草稿 + 真阈值分镜 QA + B 站发布文案
```

---

## 全链路 CLI 速查手册

设 `PLUGIN_DIR=/Users/lzc/TNTprojectZ/AprojectZ/plugins/luxury-parody-tvc/skills/luxury-parody-tvc`：

### 1. 环境、入参与后端探活（Step 0）
```bash
python3 "$PLUGIN_DIR/engine/tvc_ops.py" verify-inputs --project-dir "<PROJ>" [--ref-dir "<REF>"] [--topic "<选题>"]
python3 "$PLUGIN_DIR/engine/tvc_ops.py" env-check --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_ops.py" probe-backends --show
```

### 2. 剧本规格编译与严格红线体检（Step 4）
```bash
# 运行 v2 内置自检 + 6 项负向红线单测
python3 "$PLUGIN_DIR/scripts/build_tvc_package.py" --self-test --strict

# 编译项目 spec.json（输出 01_storyboard / 02_prompts / 03_narration.srt / 04_cards.srt / timeline_25fps.json）
python3 "$PLUGIN_DIR/scripts/build_tvc_package.py" "<PROJ>/spec.json" \
  --out-dir "<PROJ>" \
  --registry "/Users/lzc/Pictures/Gemini创造/.agents/tvc_series_registry.json" \
  --strict
# 如内容需弹性时长，可追加 --min-duration-sec 120 --max-duration-sec 180（或由 spec.duration_bounds_sec 声明）
# 历史 v1.0 spec 兼容回放可追加 --compat-v1
```

### 3. 两波次锁锚视觉编包（Step 5）
```bash
# Wave 1：生成 G0 物理锚点包（5~8 张白/灰底标准件）
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" plan-wave1 --spec "<PROJ>/spec.json" --project-dir "<PROJ>"

# 物理签收 G0 锚点图（未齐则非零退出，硬阻断 Wave 2）
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" verify-wave1 --project-dir "<PROJ>"

# Wave 2：挂载锚点参考图，拆分为每批 ≤14 镜的并行分片包
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" plan-wave2 --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --shard-size 14

# 局部视觉瑕疵 0 生图三维兜底
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" fallback-repair crop-edge --src "<IMG>" --dst "<IMG>" --crop-pct 0.06
```

### 4. 配音包、时间轴重算与母带混音（Step 5–6）
```bash
# 生成含自动匹配多音字表的 Gemini App 配音包
python3 "$PLUGIN_DIR/engine/tvc_vo_timeline.py" prepare-brief --spec "<PROJ>/spec.json" --project-dir "<PROJ>"

# 按实录 WAV 精准重算 25fps 时间轴与 0ms 重叠双轨 SRT
python3 "$PLUGIN_DIR/engine/tvc_vo_timeline.py" sync-timeline --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --auto-atempo 1.08

# 合成 8 大母版多幕配乐 + 7 转场 Foley + 双遍 EBU R128 -14.0 LUFS 母带
python3 "$PLUGIN_DIR/engine/tvc_audio_master.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
```

### 5. G3 联系表、Swift 1080p25 渲染、双封面与剪映草稿（Step 6）
```bash
# G3 渲染前全量分镜联系表
python3 "$PLUGIN_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>"

# 预编译校验 Swift 引擎（零 ModuleCache 报错，SHA-256 缓存复用）
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" --compile-only

# 一键完成：可选矢量落版 -> 8核 1080p25 渲染 -> 无损封封装 -> 16:9 & 4:3 B站双封面
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" render-all --project-dir "<PROJ>" --workers 8

# 渲染全部 7 套无齿孔转场峰值帧与 4x2 审片联系表
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" transition-gallery --project-dir "<PROJ>" --out-dir "<PROJ>/transition_gallery"

# 导出剪映 7 轨草稿 + 真阈值分镜 QA + B站时间轴发布文案（默认不生成死 remotion-studio/）
python3 "$PLUGIN_DIR/engine/tvc_jianying_exporter.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
```

### 6. G4 真阈值广播级终审与系列登记（Step 6 收官）
```bash
# 任意红线不达标即输出 🔴 FAIL 并返回退出码 2
python3 "$PLUGIN_DIR/engine/tvc_ops.py" verify-all --project-dir "<PROJ>" --spec "<PROJ>/spec.json"

# 终审通过后写入跨项目系列反同质化记忆库
python3 "$PLUGIN_DIR/engine/tvc_ops.py" update-registry \
  --spec "<PROJ>/spec.json" \
  --timeline "<PROJ>/timeline_25fps.json" \
  --registry "/Users/lzc/Pictures/Gemini创造/.agents/tvc_series_registry.json"
```
