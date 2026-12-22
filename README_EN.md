<div align="center">
  <img src="assets/logo.svg" alt="Luxury Parody TVC Studio Logo" width="108" />
  <h1>Luxury Parody TVC Studio</h1>
  <p>
    <strong>End-to-End Antigravity Plugin &amp; Zero-Copy Engine for Wang Zuo-Style Luxury Parody TVCs</strong>
  </p>
  <p>
    <em>Turn everyday budget staples (street snacks, cloth shoes, stainless basins) into broadcast-grade 1080p25 haute-luxury commercial films.</em>
  </p>

  <p>
    <a href="./README.md">简体中文</a> | <strong>English</strong>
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
    <a href="#features">Features</a> •
    <a href="#architecture">Architecture</a> •
    <a href="#benchmarks">Benchmarks</a> •
    <a href="#quick-start">Quick Start</a> •
    <a href="#cli-reference">CLI Reference</a> •
    <a href="#releases">Releases</a> •
    <a href="#ecosystem">Ecosystem</a> •
    <a href="#license">License</a>
  </p>
</div>

---

> **In one sentence**: Feed any everyday budget item → deconstruct with 8 cross-domain luxury archetypes, compile through a strict 25fps gate, lock physical geometry in two waves, master dual-track VO &amp; `-14 LUFS` audio, and render on 8-core Swift CoreGraphics → deliver a **1080p25 master MP4 + 16:9 &amp; 4:3 Bilibili covers + 7-track Jianying draft + real-threshold QA report**.

<a id="features"></a>
## ✨ Key Features

- **8 Cross-Domain Luxury Archetypes + Anti-Homogenization Memory**: Breaks single-style fatigue with 8 aesthetic matrices (including `haute_horology_engineering`, `western_haute_couture`, `atelier_sculpture_design`) and 4 brand-naming algorithms, backed by a cross-project registry that catches repeat archetypes and overused clichés across the last 3 films.
- **7 Sprocket-Free Optical & Physical Transitions**: Eliminates cheap film-sprocket overlays in favor of procedural `noir_jcut`, `horology_iris`, `astrolabe_ink`, `liquid_refraction`, `brushed_blade`, `lacquer_seal`, and `seamless_match_cut` transitions with custom 48kHz Foley and native `assets/clips/<SID>.mp4` I2V hot-swap slots.
- **Empirical TTS Budget & Flexible Duration Gate**: Enforces `[120.0s, 180.0s]` by default (golden completion band `145–175s`), configurable via `spec.duration_bounds_sec` or CLI flags; `build_tvc_package.py --strict` projects runtime from empirical speech rates (`4.10 CJK/s` Track A, `1.95 CJK/s` Track B) and halts violations with exit code `3`.
- **Two-Wave Physical Anchor Lock**: `mandatory_geometry_tokens` and `allow_prop_metamorphosis` keep `≥90%` of hero-prop shots geometrically faithful; `tvc_visual_bundler.py` enforces **Wave 1 G0 anchor sign-off → Wave 2 reference-attached sharding (`≤14` shots/batch)** plus zero-regeneration fallback repairs.
- **Zero-Copy Shared Runtime (`engine/`)**: Cuts per-project boilerplate from `~8,750 LOC` to **`0 LOC`**. The Swift renderer auto-configures `TMPDIR=/tmp` and `-module-cache-path` with SHA-256 binary caching in `/tmp/luxury_tvc_engine_v2/` for zero sandbox cache errors.
- **Real-Threshold Broadcast QA**: `tvc_ops.py verify-all` validates resolution/FPS, duration bounds, ASL `≤6.0s`, EBU R128 `-14.0 ± 0.6 LUFS`, true peak `≤ -1.0 dBTP`, `0ms` dual-track SRT overlap, and endcard frame capture—exiting with code `2` on any failure.

---

<a id="architecture"></a>
## 📐 Architecture & Pipeline

```mermaid
flowchart LR
    S1["Step 0 Env & Input Probe\ntvc_ops.py"] --> S2["Step 4 Strict 25fps Compiler\nbuild_tvc_package.py"]
    S2 --> S3["Wave 1-2 Anchor Visuals\ntvc_visual_bundler.py"]
    S2 --> S4["Dual-Track VO & -14 LUFS\ntvc_vo_timeline + audio_master"]
    S3 --> S5["Swift 8-Core 1080p25 Render\ntvc_compile_renderer.py"]
    S4 --> S5
    S5 -->|"G4 Real-Threshold QA"| S6["MP4 + Dual Covers + 7-Track Draft\ntvc_jianying_exporter.py"]
```

---

<a id="benchmarks"></a>
## ⚡ Production Benchmarks

| Dimension | Ad-Hoc / Per-Project Scripts | Luxury Parody TVC Studio (`v2.0.0`) |
| :--- | :--- | :--- |
| **Per-Project Glue Code** | `~8,750 LOC` duplicated per film | **`0 LOC`** (pure data-driven shared `engine/`) |
| **Prop Geometry Consistency** | Cross-shot visual drift | **Two-wave G0 anchor gate**, `≥90%` physical lock |
| **Runtime & Pacing Control** | Guesswork scripts, overlapping subs | **Empirical TTS gate `[120s, 180s]`**, `0ms` SRT overlap |
| **Audio & Transition Craft** | Uneven loudness, generic wipes | **8-archetype DSP score + 7 optical transitions + `-14.0 LUFS`** |
| **QA Reliability** | Manual spot checks | **6 negative unit tests + `verify-all` hard gate** (exit `2`) |

---

<a id="quick-start"></a>
## 🚀 Quick Start

### 1. Prerequisites
- **OS**: macOS (for native 8-core Swift CoreGraphics video & vector cover rendering)
- **Tools**: `python3` (3.10+), `numpy`, `ffmpeg` / `ffprobe`, `swiftc` (Xcode Command Line Tools)

### 2. Clone the Repository
```bash
git clone https://github.com/CaiJichang212/luxury-parody-tvc.git
cd luxury-parody-tvc
export PLUGIN_DIR="$PWD/skills/luxury-parody-tvc"
```

### 3. Verify Compiler & Swift Render Engine
```bash
# Run 25fps strict compiler self-test + 6 negative redline unit tests
python3 "$PLUGIN_DIR/scripts/build_tvc_package.py" --self-test --strict

# Pre-compile and cache the CoreGraphics Swift render engine (SHA-256 cached)
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" --compile-only
```

### 4. Trigger in Antigravity
Once installed as an Antigravity plugin, prompt naturally:
> "Turn a $0.35 Jianmen dried tofu block into a Swiss independent horology (`haute_horology_engineering`) luxury parody TVC, delivering a 1080p25 master, dual Bilibili covers, and a 7-track Jianying draft."

---

<a id="cli-reference"></a>
## 🔧 CLI Reference & Directory Layout

<details>
<summary><strong>Expand: Full CLI Cheat Sheet & Repository Tree</strong></summary>

### 1. Environment, Input Disambiguation & Backend Probe (Step 0)
```bash
python3 "$PLUGIN_DIR/engine/tvc_ops.py" verify-inputs --project-dir "<PROJ>" [--ref-dir "<REF>"] [--topic "<TOPIC>"]
python3 "$PLUGIN_DIR/engine/tvc_ops.py" env-check --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_ops.py" probe-backends --show
```

### 2. Strict 25fps Spec Compilation (Step 4)
```bash
python3 "$PLUGIN_DIR/scripts/build_tvc_package.py" "<PROJ>/spec.json" \
  --out-dir "<PROJ>" \
  --registry "<REGISTRY_JSON>" \
  --strict
# Custom duration bounds: --min-duration-sec 120 --max-duration-sec 180
# Legacy v1.0 spec replay: --compat-v1
```

### 3. Two-Wave Anchored Visual Bundling (Step 5)
```bash
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" plan-wave1 --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" verify-wave1 --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" plan-wave2 --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --shard-size 14
python3 "$PLUGIN_DIR/engine/tvc_visual_bundler.py" fallback-repair crop-edge --src "<IMG>" --dst "<IMG>" --crop-pct 0.06
```

### 4. VO Brief, Timeline Sync & Broadcast Audio Master (Step 5–6)
```bash
python3 "$PLUGIN_DIR/engine/tvc_vo_timeline.py" prepare-brief --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_vo_timeline.py" sync-timeline --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --auto-atempo 1.08
python3 "$PLUGIN_DIR/engine/tvc_audio_master.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
```

### 5. Contact Sheet, Swift 1080p25 Render, Dual Covers & Jianying Export (Step 6)
```bash
python3 "$PLUGIN_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>"
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" render-all --project-dir "<PROJ>" --workers 8
python3 "$PLUGIN_DIR/engine/tvc_compile_renderer.py" transition-gallery --project-dir "<PROJ>" --out-dir "<PROJ>/transition_gallery"
python3 "$PLUGIN_DIR/engine/tvc_jianying_exporter.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
```

### 6. G4 Real-Threshold QA & Series Registry Update (Step 6 Final)
```bash
python3 "$PLUGIN_DIR/engine/tvc_ops.py" verify-all --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$PLUGIN_DIR/engine/tvc_ops.py" update-registry --spec "<PROJ>/spec.json" --timeline "<PROJ>/timeline_25fps.json" --registry "<REGISTRY_JSON>"
```

### Directory Structure
```text
luxury-parody-tvc/
├── plugin.json                              # Plugin manifest (v2.0.0)
├── README.md                                # Chinese Documentation
├── README_EN.md                             # English Documentation
├── LICENSE                                  # MIT License
├── assets/
│   └── logo.svg                             # Vector brand icon
└── skills/luxury-parody-tvc/
    ├── SKILL.md                             # v2.0.0 Industrial SOP + /swarm blueprint + 22 recovery rules
    ├── references/
    │   ├── archetype-and-vi-matrix.md       # 8 luxury archetypes + 7 transitions + 4 naming algorithms
    │   └── rhetoric-and-aigc-playbook.md    # 8 rhetoric devices + geometry lock + dual-track acoustics
    ├── scripts/
    │   └── build_tvc_package.py             # Strict 25fps compiler (outputs 5 deliverables + timeline_25fps.json)
    └── engine/                              # Zero-copy data-driven shared runtime
        ├── __init__.py                      # Shared constants, 45+ polyphone lexicon, prompt_sanitizer
        ├── tvc_ops.py                       # Env/backend probes, input disambiguation, registry, G3/G4 QA
        ├── tvc_vo_timeline.py               # VO brief generator + real WAV 25fps timeline resync
        ├── tvc_visual_bundler.py            # Two-wave G0 anchor sharding + zero-regen fallback repair
        ├── tvc_audio_master.py              # 8-archetype NumPy DSP score + 7 Foley + -14 LUFS master
        ├── tvc_render_engine.swift          # CoreGraphics 8-core 1080p25 video, gallery, endcard & covers
        ├── tvc_compile_renderer.py          # Swift SHA-256 sandbox build cache & render orchestrator
        └── tvc_jianying_exporter.py         # 7-track Jianying draft + storyboard QA + Bilibili copy
```

</details>

---

<a id="releases"></a>
## 📈 Releases

| Tag / Version | Highlights |
| :--- | :--- |
| **`v1.0` (`Engine v2.0.0`)** | Initial open-source release: 8 luxury archetypes, 7 sprocket-free optical transitions, strict 25fps compiler with 6 negative unit tests, two-wave G0 anchor visual bundler, DSP `-14 LUFS` mastering, 8-core Swift CoreGraphics renderer, and 7-track Jianying exporter |

---

<a id="ecosystem"></a>
## 🔗 Antigravity Plugin Ecosystem

| Repository | Focus |
| :--- | :--- |
| [bilibili-auto-publisher](https://github.com/CaiJichang212/bilibili-auto-publisher) | Automated Bilibili Creator Studio preflight, dual-cover review, scheduling, and readback verification |
| [film-tv-narration](https://github.com/CaiJichang212/film-tv-narration) | End-to-end Film & TV narration pipeline powered by pure FFmpeg |
| [film-deep-explainer](https://github.com/CaiJichang212/film-deep-explainer) | Deep-plot & explainer studio with Remotion 4.x and Audio-First TTS timelines |
| [GeminiAppPlugin](https://github.com/CaiJichang212/GeminiAppPlugin) | True-background macOS Gemini.app multimodal task automation MCP plugin |
| [github-readme-writer](https://github.com/CaiJichang212/github-readme-writer) | High-converting bilingual GitHub README, SPDX LICENSE, and live anchor verification plugin |

---

## 🤝 Contributing & Support

Run the built-in self-checks before opening a Pull Request:

```bash
python3 skills/luxury-parody-tvc/scripts/build_tvc_package.py --self-test --strict
python3 -m py_compile skills/luxury-parody-tvc/engine/*.py skills/luxury-parody-tvc/scripts/*.py
python3 skills/luxury-parody-tvc/engine/tvc_compile_renderer.py --compile-only
```

If this project helps your workflow, please consider giving it a **Star ⭐**!

[![Star History Chart](https://api.star-history.com/svg?repos=CaiJichang212/luxury-parody-tvc&type=Date)](https://star-history.com/#CaiJichang212/luxury-parody-tvc&Date)

---

<a id="license"></a>
## 📄 License

Licensed under the [MIT License](./LICENSE).
