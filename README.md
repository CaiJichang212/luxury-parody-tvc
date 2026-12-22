<div align="center">
  <img src="assets/logo.svg" alt="Luxury Parody TVC Studio Logo" width="108" />
  <h1>Luxury Parody TVC Studio</h1>
  <p>
    <strong>王左导演风平民特产反差顶奢大片工业管线 · 将 2–20 元国民日用品端到端拍成千万级顶奢商业大片</strong>
  </p>
  <p>
    <em>End-to-end Antigravity plugin &amp; zero-copy Python/Swift engine that turns everyday budget goods into broadcast-grade 1080p25 luxury parody TVCs.</em>
  </p>

  <p>
    <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
  </p>

  <p>
    <a href="https://github.com/CaiJichang212/luxury-parody-tvc/releases/tag/v1.0"><img src="https://img.shields.io/badge/Release-v1.0_(Engine_v2.0.0)-blue?style=flat-square" alt="Release" /></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License" /></a>
    <a href="https://github.com/CaiJichang212/luxury-parody-tvc/stargazers"><img src="https://img.shields.io/github/stars/CaiJichang212/luxury-parody-tvc?style=flat-square&logo=github" alt="GitHub Stars" /></a>
    <a href="https://github.com/CaiJichang212/luxury-parody-tvc/network/members"><img src="https://img.shields.io/github/forks/CaiJichang212/luxury-parody-tvc?style=flat-square&logo=git" alt="GitHub Forks" /></a>
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Renderer-Swift_CoreGraphics_1080p25-F05138?style=flat-square&logo=swift&logoColor=white" alt="Swift CoreGraphics" />
  </p>

  <p>
    <a href="#features">核心特性</a> •
    <a href="#architecture">架构流程</a> •
    <a href="#benchmarks">效能对比</a> •
    <a href="#quick-start">快速开始</a> •
    <a href="#cli-reference">CLI 工具链</a> •
    <a href="#releases">版本演进</a> •
    <a href="#ecosystem">生态联动</a> •
    <a href="#license">开源协议</a>
  </p>
</div>

---

> **一句话定位**：输入一个 2–20 元平民单品（隆江猪脚饭、剑门豆腐干、老北京布鞋、不锈钢脸盆、塑料凳等）→ 经由 8 大顶奢美学母版解构、25fps 严审编译、两波次物理锁锚生图、双轨配音与 `-14 LUFS` 广播级母带、Swift 8 核渲染 → 一键交付 **1080p25 成片 + 16:9 / 4:3 B 站双封面 + 剪映 7 轨草稿 + 真阈值 QA 报告**。

<a id="features"></a>
## ✨ 核心特性

- **8 大跨领域顶奢美学母版 + 反同质化记忆**：覆盖瑞士独立制表（`haute_horology_engineering`）、西式先锋高定旷野（`western_haute_couture`）、意大利现代雕塑家居（`atelier_sculpture_design`）等 8 套美学体系与 4 种造牌算法，配合跨项目系列库自动拦截近 3 部撞车与 7 大高频套话词。
- **7 套无齿孔电影光学/物理程序转场**：彻底废除廉价胶片齿孔，原生实现 `noir_jcut`、`horology_iris`、`astrolabe_ink`、`liquid_refraction`、`brushed_blade`、`lacquer_seal`、`seamless_match_cut`，配专属 48kHz Foley 拟音并支持 `assets/clips/<SID>.mp4` 原生 I2V 视频帧序列热插槽。
- **TTS 实证字数预算 + 弹性时长门禁**：默认成片时长硬门禁 `[120.0s, 180.0s]`（黄金完播带 `145–175s`），支持通过 `spec.duration_bounds_sec` 或 CLI 参数动态调整；`build_tvc_package.py --strict` 以实证语速（A 轨 `4.10 字/s`、B 轨 `1.95 字/s`）提前拦截超时与重叠，不通过直接返回退出码 `3`。
- **两波次物理锁锚防漂移**：通过 `mandatory_geometry_tokens` 与 `allow_prop_metamorphosis` 约束确保 `≥90%` 道具镜头锁死物理外观；强制 **Wave 1 G0 物理锚点签收 → Wave 2 挂载参考图分片编包（`≤14` 镜/批）**，根绝“方瓶变圆瓶”，并提供 0 生图三维兜底修复。
- **零复制共享运行时 (`engine/`)**：单项目脚本从 `~8,750 LOC` 降至 **`0 LOC`**；Swift 渲染引擎自动注入 `TMPDIR=/tmp` 与 `-module-cache-path` 并按 SHA-256 缓存在 `/tmp/luxury_tvc_engine_v2/`，零沙箱编译报错。
- **真阈值广播级 QA（杜绝假绿 PASS）**：`tvc_ops.py verify-all` 实测校验分辨率/帧率、时长边界、ASL `≤6.0s`、EBU R128 `-14.0 ± 0.6 LUFS`、真峰值 `≤ -1.0 dBTP`、双轨 SRT `0ms` 重叠及末镜落版抽检，任一红线不达标即返回退出码 `2`。

---

<a id="architecture"></a>
## 📐 架构与工作流

```mermaid
flowchart LR
    S1["Step 0 环境与入参探针\ntvc_ops.py"] --> S2["Step 4 25fps 严审编译\nbuild_tvc_package.py"]
    S2 --> S3["Wave 1-2 物理锁锚生图\ntvc_visual_bundler.py"]
    S2 --> S4["双轨配音与 -14 LUFS 母带\ntvc_vo_timeline + audio_master"]
    S3 --> S5["Swift 8核 1080p25 渲染\ntvc_compile_renderer.py"]
    S4 --> S5
    S5 -->|"G4 真阈值 QA"| S6["成片 + 双封面 + 剪映7轨草稿\ntvc_jianying_exporter.py"]
```

---

<a id="benchmarks"></a>
## ⚡ 实战效能对比

| 维度 | 传统手工 / 一次性脚本方案 | Luxury Parody TVC Studio (`v2.0.0`) |
| :--- | :--- | :--- |
| **单项目胶水代码量** | `~8,750 LOC`（每部复制粘贴难维护） | **`0 LOC`**（纯数据驱动零复制共享 `engine/`） |
| **物理外观一致性** | 文生图跨镜头漂移（方瓶变圆瓶） | **两波次 G0 锁锚门禁**，`≥90%` 道具几何拓扑锁定 |
| **成片时长与节奏控制** | 靠体感估字数，常超 220s 或字幕打架 | **实证语速预算 + `[120s, 180s]` 硬门禁**，双轨 SRT `0ms` 重叠 |
| **音频响度与转场质感** | 音量忽大忽小，廉价胶片齿孔转场 | **8 母版 DSP 配乐 + 7 套无齿孔光学转场 + `-14.0 LUFS` 母带** |
| **质量验收可信度** | 人工抽看，易漏检黑帧/过曝/错字 | **6 项负向红线单测 + `verify-all` 真阈值拦截**（失败退出码 `2`） |

---

<a id="quick-start"></a>
## 🚀 快速开始

### 1. 环境准备
- **操作系统**：macOS（Swift CoreGraphics 8 核原生视频与矢量封面渲染）
- **运行时依赖**：`python3`（3.10+）、`numpy`、`ffmpeg` / `ffprobe`、`swiftc`（Xcode Command Line Tools）

### 2. 克隆仓库
```bash
git clone https://github.com/CaiJichang212/luxury-parody-tvc.git
cd luxury-parody-tvc
export PLUGIN_DIR="$PWD/skills/luxury-parody-tvc"
```

### 3. 一键环境体检与引擎自测
```bash
# 运行 25fps 严格编译器自检 + 6 项负向红线单测
python3 "$PLUGIN_DIR/scripts/build_tvc_package.py" --self-test --strict

# 预编译并缓存 CoreGraphics Swift 渲染引擎（SHA-256 命中秒级复用）
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" --compile-only
```

### 4. 在 Antigravity 中自然语言触发
将插件安装到 Antigravity 后，直接发送提示词即可启动全流程工坊：
> “把 2.5 元一块的剑门豆腐干用瑞士独立制表工坊美学（`haute_horology_engineering`）拍成吃不起的样子，全流程产出 1080p25 成片、双封面与剪映 7 轨草稿。”

---

<a id="cli-reference"></a>
## 🔧 CLI 工具链与目录结构

<details>
<summary><strong>点击展开：全链路 CLI 命令速查与项目目录树</strong></summary>

### 1. 环境、入参与后端探活（Step 0）
```bash
python3 "$PLUGIN_DIR/engine/tvc_ops.py" verify-inputs --project-dir "<PROJ>" [--ref-dir "<REF>"] [--topic "<选题>"]
python3 "$PLUGIN_DIR/engine/tvc_ops.py" env-check --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_ops.py" probe-backends --show
```

### 2. 剧本规格编译与红线门禁（Step 4）
```bash
python3 "$PLUGIN_DIR/scripts/build_tvc_package.py" "<PROJ>/spec.json" \
  --out-dir "<PROJ>" \
  --registry "<REGISTRY_JSON>" \
  --strict
# 弹性时长：--min-duration-sec 120 --max-duration-sec 180
# 兼容历史 v1.0 spec：--compat-v1
```

### 3. 两波次锁锚视觉编包（Step 5）
```bash
# Wave 1：生成 G0 物理锚点包（5–8 张白/灰底标准件）并物理签收
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" plan-wave1 --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" verify-wave1 --project-dir "<PROJ>"

# Wave 2：挂载锚点参考图，拆分为每批 ≤14 镜的并行分片包
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" plan-wave2 --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --shard-size 14

# 局部视觉瑕疵 0 生图兜底裁边修复
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" fallback-repair crop-edge --src "<IMG>" --dst "<IMG>" --crop-pct 0.06
```

### 4. 配音包、时间轴同步与母带混音（Step 5–6）
```bash
python3 "$PLUGIN_DIR/engine/tvc_vo_timeline.py" prepare-brief --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_vo_timeline.py" sync-timeline --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --auto-atempo 1.08
python3 "$PLUGIN_DIR/engine/tvc_audio_master.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
```

### 5. 联系表、Swift 1080p25 渲染、双封面与剪映草稿（Step 6）
```bash
python3 "$PLUGIN_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" render-all --project-dir "<PROJ>" --workers 8
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" transition-gallery --project-dir "<PROJ>" --out-dir "<PROJ>/transition_gallery"
python3 "$PLUGIN_DIR/engine/tvc_jianying_exporter.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
```

### 6. G4 真阈值广播级终审与系列登记（Step 6 收官）
```bash
python3 "$PLUGIN_DIR/engine/tvc_ops.py" verify-all --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$PLUGIN_DIR/engine/tvc_ops.py" update-registry --spec "<PROJ>/spec.json" --timeline "<PROJ>/timeline_25fps.json" --registry "<REGISTRY_JSON>"
```

### 目录结构
```text
luxury-parody-tvc/
├── plugin.json                              # 插件元数据（v2.0.0）
├── README.md                                # 中文主文档
├── README_EN.md                             # English Documentation
├── LICENSE                                  # MIT 开源协议
├── assets/
│   └── logo.svg                             # 品牌矢量图标
└── skills/luxury-parody-tvc/
    ├── SKILL.md                             # v2.0.0 全链路工业 SOP + /swarm 6工位蓝图 + 22条自愈表
    ├── references/
    │   ├── archetype-and-vi-matrix.md       # 8大美学母版 + 7套无齿孔转场矩阵 + 4种造牌算法
    │   └── rhetoric-and-aigc-playbook.md    # 8大修辞 + 几何锁死/清洗协议 + 双轨声学参数
    ├── scripts/
    │   └── build_tvc_package.py             # v2 严格编译器（产出 5 件套含 timeline_25fps.json）
    └── engine/                              # 零复制纯数据驱动共享运行时
        ├── __init__.py                      # 共享常量、45+ 多音字词典、prompt_sanitizer
        ├── tvc_ops.py                       # 环境/后端探针、入参消歧、系列库、联系表、真阈值 QA
        ├── tvc_vo_timeline.py               # 配音包生成（含多音字表）+ 真实 WAV 时间轴重算
        ├── tvc_visual_bundler.py            # 两波次 G0 锁锚分片编包 + 0 生图三维兜底
        ├── tvc_audio_master.py              # 8 母版 NumPy DSP 配乐 + 7 转场 Foley + -14 LUFS 母带
        ├── tvc_render_engine.swift          # CoreGraphics 8核 1080p25 视频/转场画廊/矢量落版/双封面
        ├── tvc_compile_renderer.py          # Swift SHA-256 沙箱编译缓存 + 剪辑帧提取 + 渲染总控
        └── tvc_jianying_exporter.py         # 剪映 7 轨草稿 + 真阈值分镜 QA + B 站发布文案
```

</details>

---

<a id="releases"></a>
## 📈 版本演进

| 标签 / 版本 | 核心里程碑 |
| :--- | :--- |
| **`v1.0` (`Engine v2.0.0`)** | 首个公开开源版本：交付 8 大顶奢美学母版、7 套无齿孔电影光学转场、25fps 严审编译器（含 6 项负向红线单测）、两波次 G0 锁锚视觉编包、DSP `-14 LUFS` 母带、Swift CoreGraphics 8 核渲染引擎与剪映 7 轨导出器 |

---

<a id="ecosystem"></a>
## 🔗 同系列 Antigravity 插件生态

| 项目 | 定位 |
| :--- | :--- |
| [bilibili-auto-publisher](https://github.com/CaiJichang212/bilibili-auto-publisher) | B 站创作中心全自动预检、双封面审片、定时投稿与回读验证插件（无缝衔接本工坊产出） |
| [film-tv-narration](https://github.com/CaiJichang212/film-tv-narration) | 端到端影视解说纯 FFmpeg 媒体管线插件 |
| [film-deep-explainer](https://github.com/CaiJichang212/film-deep-explainer) | 深度剧情/科普视频 Remotion 4.x 与 Audio-First TTS 工业工坊 |
| [GeminiAppPlugin](https://github.com/CaiJichang212/GeminiAppPlugin) | macOS 本机 Gemini 桌面版真后台多模态任务调度 MCP 插件 |
| [github-readme-writer](https://github.com/CaiJichang212/github-readme-writer) | 高转化双语 GitHub 文档、SPDX LICENSE 与线上锚点验证插件 |

---

## 🤝 参与贡献与支持

欢迎提交 Issue 或 Pull Request！提交前请先运行内置门禁自测：

```bash
python3 skills/luxury-parody-tvc/scripts/build_tvc_package.py --self-test --strict
python3 -m py_compile skills/luxury-parody-tvc/engine/*.py skills/luxury-parody-tvc/scripts/*.py
python3 skills/luxury-parody-tvc/engine/tvc_compile_renderer.py --compile-only
```

如果这个项目对你有帮助，欢迎点一颗 **Star ⭐** 支持持续迭代！

[![Star History Chart](https://api.star-history.com/svg?repos=CaiJichang212/luxury-parody-tvc&type=Date)](https://star-history.com/#CaiJichang212/luxury-parody-tvc&Date)

---

<a id="license"></a>
## 📄 开源协议

本项目基于 [MIT License](./LICENSE) 协议开源。
