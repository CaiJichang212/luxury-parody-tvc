<div align="center">
  <img src="assets/logo.svg" alt="Luxury Parody TVC Studio Logo" width="108" />
  <h1>Luxury Parody TVC Studio</h1>
  <p>
    <strong>王左导演风平民特产反差顶奢大片工业管线 v3.0 · 将 2–20 元国民日用品端到端拍成千万级顶奢商业大片</strong>
  </p>
  <p>
    <em>End-to-end Antigravity plugin &amp; zero-copy Python/Swift engine (v3.0.0) that turns everyday budget goods into broadcast-grade 1080p25 luxury parody TVCs.</em>
  </p>

  <p>
    <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
  </p>

  <p>
    <a href="https://github.com/CaiJichang212/luxury-parody-tvc/releases"><img src="https://img.shields.io/badge/Version-v3.0.0-blue?style=flat-square" alt="Version" /></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License" /></a>
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Renderer-Swift_CoreGraphics_1080p25-F05138?style=flat-square&logo=swift&logoColor=white" alt="Swift CoreGraphics" />
    <img src="https://img.shields.io/badge/GeminiApp-v2.1_brief__path_0_Popup-8E75B2?style=flat-square" alt="GeminiApp v2.1" />
  </p>

  <p>
    <a href="#features">核心特性</a> •
    <a href="#modes">Mode A/B/C</a> •
    <a href="#rule-enforcement">规则–强制手段</a> •
    <a href="#benchmarks">效能对比</a> •
    <a href="#quick-start">快速开始</a> •
    <a href="#cli-reference">CLI 工具链</a> •
    <a href="#releases">版本演进</a> •
    <a href="#license">开源协议</a>
  </p>
</div>

---

> **一句话定位**：输入一个 2–20 元平民单品 → 经由 5 路统一 SSOT 严审编译、两波次物理锁锚 + `GeminiAppPlugin v2.1` `brief_path` 零弹窗 3 槽并发、Apple M4 本地媒体引擎（`~31–38s` 沙箱 / `~15–22s` 硬件）→ 一键交付 **1080p25 成片 + 16:9 / 4:3 B 站双封面 + 剪映 7 轨草稿 + `finalize` 广播级终验报告**。

<a id="features"></a>
## ✨ v3.0.0 核心特性

- **防 AI 退化瘦身（首屏税 `-89.4%`）**：`SKILL.md` 瘦身至 **`≤90 行 / <8 KB`**，补齐中英双语 `Use when` / `Do NOT use when` 路由边界，清零 22 条过拟合事故散文与个人路径，L3 美学词典按需加载，新增精简 `worker.md` 反加码契约。
- **纯净 `GeminiAppPlugin v2.1` 零弹窗协同**：`tvc_visual_bundler.py` 与 `tvc_vo_timeline.py` 自动产出符合 v2.1 Schema 的 `dispatch_manifest.json`（`brief_path` + `≤24` 字短 `title` + `task_type="code"` + `timeout_min`），主控直走 MCP `dispatch(brief_path)` + `wait_done` 零错峰 3 槽并发（**0 次 `BypassSandbox` 弹窗**），并精准分流 `exit 20 / 16 / 21 / 23`（`exit 16` 自动产出 `followup_missing_*.md`）。
- **5 路 SSOT 收敛与零静默降级**：4 份 Python 模块与 Swift 渲染引擎统一消费 `engine/__init__.py` 与 `timeline_25fps.json` 透传色板；修复 MC-02 套话三重假阳性；缺分镜图、缺 `_end.jpg`、缺 VO WAV、空 SRT 或 `prop_shots_total==0` 100% 非零报错退出。
- **Apple M4 媒体与渲染引擎 `3.4×` 提速**：
  - `tvc_vo_timeline.py`：默认 20 句双批并发、`-55dB + apad=0.12` 防切尾字、单次总 `atempo ≤ 1.08x`、纯 Stdlib `wave.open()` 8 线程增量缓存（`≤2.0s`）；
  - `tvc_audio_master.py`：`1× ebur128 + NumPy float32 线性增益/alimiter + Apple aac_at + ebur128` 终验（`32.3s → ~5.5s`）；
  - `tvc_render_engine.swift`：50ms 探测非沙箱 `h264_videotoolbox`，标准沙箱默认 **`6w libx264 -preset veryfast -crf 17 -threads 2`** + 4 帧预烘焙循环颗粒/暗角与字幕 `CGImage` 缓存（`58–74s → ≤30s`）。

---

<a id="modes"></a>
## 🧭 Mode A / B / C 三档按需编排

| 模式 | 适用场景 | 拓扑与调度纪律 |
| :--- | :--- | :--- |
| **Mode A** | 仅写剧本 / 分镜 / `spec.json` | 单 Agent：`tvc_ops.py registry-summary --last 3` → 按需读 L3 `references/` → 风土考据 → `build_tvc_package.py --strict` 交付 5 件套即止。 |
| **Mode B** *(默认)* | 全链路成片交付（无 `/swarm`） | 单主控贯穿 Step 0–6：`preflight --reserve` → 考据编译 → 读取 `dispatch_manifest.json` 零错峰 MCP 3 槽并发（`Wave1+VO×2` → `Wave2×3`）→ 纯沙箱本地引擎 → `finalize` + G3/G4 目视签收。 |
| **Mode C** | 用户显式启用 `/swarm` | 主控 + **100% 标准沙箱精简 Worker**（首行必读 `worker.md`，废除常驻 `verifier`/`monitor`/`[dispatch-request]` 中继）；全部 `gemini-app` 派发仍由主控经 MCP `dispatch(brief_path)` 零弹窗执行。 |

---

<a id="rule-enforcement"></a>
## 🛡️ 规则–强制手段对照表（Rule–Enforcement Matrix）

| 缺陷 / 规则 | 强制承载层 | v3.0.0 确定性实现 |
| :--- | :--- | :--- |
| **MC-01 注册表并发撞车** | 代码 + `flock` 锁 | 向上自动寻址 `.agents/tvc_series_registry.json` + ISO-8601 排序 + `preflight --reserve` `4h TTL` 原子预占锁 |
| **MC-02 套话三重假阳性** | 单一函数 SSOT | `engine.scan_positive_cliches` 排除元字段 + 大小写精确剥离 `NO`/`NEVER` + `\bcavern\b` |
| **MC-03 5 路 SSOT 与假绿** | SSOT + 非零阻断 | `timeline_25fps.json` 透传色板与 `bg_image_rel`；缺图/缺 `_end.jpg`/缺 WAV/空 SRT/0 道具镜必退非零 |
| **MC-04/05 误熔断与派发膨胀** | v2.1 清单 + 校验 | `dispatch_manifest.json` 仅用 `brief_path`；`--mark-429` 拒 `exit 16/21` 仅收 `exit 20`/真 429；`exit 16` 自动生成 `followup_missing_*.md` |
| **MC-06 VO 拖尾与截断** | 默认值 + 有界门禁 | 默认 20 句双批、`-55dB + apad=0.12`、单次总 `atempo ≤ 1.08x`、超 `180s` `≤+3s` WARN / `>+3s` `exit 2` |
| **MC-09/11 零散脚本与手写检查** | 纯 Stdlib 复合 CLI | `preflight` / `finalize` / `check-frames` / `normalize-frames` / `verify-wave2` / `audit-wavs` / `inspect-timeline` |
| **MC-12 剧本与多音字规则** | `--strict` Lint | 竞品品牌词禁令、`A≤415`/`B≤70` 汉字、B 轨停顿词拦截、词组优先 `POLYPHONE_DICT`、可选 35–55 字标题校验 |

---

<a id="benchmarks"></a>
## ⚡ Apple M4 沙箱效能对比（v2.0 → v3.0）

| 维度 | v2.0.0 基线 | v3.0.0 目标 / 实测档 |
| :--- | :--- | :--- |
| **首屏上下文税** | `77.1 KB` | **`~8.2 KB` (`-89.4%`)** |
| **`SKILL.md` 体积** | `252 行 / 24.4 KB` | **`89 行 / <8 KB` (`-68%`)** |
| **VO 时间轴同步 (`sync-timeline`)** | `4–12s` | **`≤ 2.0s`**（`wave.open` + 8 线程缓存） |
| **音频广播母带 (`tvc_audio_master`)** | `32.3s` | **`≤ 6.5s`**（`ebur128` + `aac_at`） |
| **1080p25 渲染 (`render-all` 沙箱)** | `58–74s` | **`≤ 30s`**（`6w veryfast crf17 t=2` + CG 缓存） |
| **终验 (`finalize`)** | `~5–8s` | **`≤ 2.0s`**（并发 `ebur128` + 末镜抽检） |
| **`BypassSandbox` 提权弹窗** | 高频触发 | **`0` 次**（MCP `brief_path` + 100% 沙箱 Worker） |

---

<a id="quick-start"></a>
## 🚀 快速开始

```bash
git clone https://github.com/CaiJichang212/luxury-parody-tvc.git
cd luxury-parody-tvc
export SKILL_DIR="$PWD/skills/luxury-parody-tvc"

# 1. 全量自动化回归单测（含 v2.1 契约与 /no-prose 红线）
python3 -m unittest discover -s tests -p "test_*.py" -v

# 2. 编译器自测与 Swift 渲染器沙箱预编译
python3 "$SKILL_DIR/scripts/build_tvc_package.py" --self-test --strict
python3 "$SKILL_DIR/engine/tvc_compile_renderer.py" compile-only
```

---

<a id="cli-reference"></a>
## 🔧 CLI 速查与目录结构

<details>
<summary><strong>点击展开：v3.0.0 核心 CLI 与目录树</strong></summary>

```bash
# Step 0: Preflight & 4h 原子预占锁
python3 "$SKILL_DIR/engine/tvc_ops.py" preflight --project-dir "<PROJ>" --write-env
python3 "$SKILL_DIR/engine/tvc_ops.py" preflight --project-dir "<PROJ>" --reserve --slug "<SLUG>" --archetype "<ARCH>" --naming-algorithm "<ALGO>"

# Step 2: 严审编译（自动向上寻址系列库）
python3 "$SKILL_DIR/scripts/build_tvc_package.py" "<PROJ>/spec.json" --out-dir "<PROJ>" --strict

# Step 3-5: v2.1 清单生成、纯 Stdlib 质检与联系表
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" plan-wave1 --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_vo_timeline.py" prepare-brief --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" verify-wave1 --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" plan-wave2 --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --shard-size 14
python3 "$SKILL_DIR/engine/tvc_ops.py" verify-wave2 --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" audit-wavs --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>"

# Step 6: M4 沙箱媒体引擎 + Finalize 终验
python3 "$SKILL_DIR/engine/tvc_vo_timeline.py" sync-timeline --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_audio_master.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$SKILL_DIR/engine/tvc_compile_renderer.py" render-all --project-dir "<PROJ>" --workers 6
python3 "$SKILL_DIR/engine/tvc_jianying_exporter.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$SKILL_DIR/engine/tvc_ops.py" finalize --project-dir "<PROJ>" --spec "<PROJ>/spec.json" --update-registry
```

```text
luxury-parody-tvc/
├── plugin.json                              # 插件元数据（v3.0.0）
├── README.md / README_EN.md                 # 中英双语文档
├── tests/test_v3_regression.py              # v3.0 自动化回归单测 + /no-prose 预算红线
├── eval/blind_ablation_protocol.md          # 三臂盲测消融协议
└── skills/luxury-parody-tvc/
    ├── SKILL.md                             # <=90 行 / <8 KB 防退化核心契约
    ├── worker.md                            # Mode C 纯沙箱子代理反加码契约
    ├── references/                          # L3 按需美学与修辞词典
    ├── scripts/build_tvc_package.py         # 严格编译器（SSOT + MC-12 Lint）
    └── engine/                              # 共享纯 Stdlib + Swift CoreGraphics 运行时
```

</details>

---

<a id="releases"></a>
## 📈 版本演进

| 版本 | 核心里程碑 |
| :--- | :--- |
| **`v3.0.0`** | 5 路 SSOT 收敛、防退化瘦身（`-89.4%` 首屏税）、Mode A/B/C + `worker.md`、纯净 `GeminiAppPlugin v2.1` `brief_path` 零弹窗 3 槽并发、`4h TTL` 原子预占锁、零静默降级、M4 沙箱媒体引擎 `3.4×` 提速与完整回归测试门禁 |
| **`v2.0.0`** | 8 大顶奢美学母版、7 套无齿孔光学转场、25fps 严审编译器、两波次 G0 锁锚编包、DSP `-14 LUFS` 母带、Swift CoreGraphics 渲染与剪映 7 轨草稿导出 |

---

<a id="license"></a>
## 📄 开源协议

本项目基于 [MIT License](./LICENSE) 协议开源。
