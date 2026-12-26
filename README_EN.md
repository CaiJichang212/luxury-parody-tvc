<div align="center">
  <img src="assets/logo.svg" alt="Luxury Parody TVC Studio Logo" width="108" />
  <h1>Luxury Parody TVC Studio</h1>
  <p>
    <strong>End-to-End Antigravity Plugin &amp; Zero-Copy Engine (v2.1) for Wang Zuo-Style Luxury Parody TVCs</strong>
  </p>
  <p>
    <em>Turn everyday 2–20 RMB budget items into broadcast-grade 1080p25 haute-luxury parody commercials.</em>
  </p>

  <p>
    <a href="./README.md">简体中文</a> | <strong>English</strong>
  </p>

  <p>
    <a href="https://github.com/CaiJichang212/luxury-parody-tvc/releases"><img src="https://img.shields.io/badge/Version-v2.1-blue?style=flat-square" alt="Version" /></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License" /></a>
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Renderer-Swift_CoreGraphics_1080p25-F05138?style=flat-square&logo=swift&logoColor=white" alt="Swift CoreGraphics" />
    <img src="https://img.shields.io/badge/GeminiApp-v2.1_brief__path_0_Popup-8E75B2?style=flat-square" alt="GeminiApp v2.1" />
  </p>

  <p>
    <a href="#features">Features</a> •
    <a href="#modes">Mode A/B/C</a> •
    <a href="#rule-enforcement">Rule–Enforcement</a> •
    <a href="#benchmarks">Benchmarks</a> •
    <a href="#quick-start">Quick Start</a> •
    <a href="#cli-reference">CLI Reference</a> •
    <a href="#releases">Releases</a> •
    <a href="#license">License</a>
  </p>
</div>

---

> **In one sentence**: Feed any everyday budget item → compile via unified 5-way SSOT strict linting, dispatch zero-popup 3-slot anchored visuals & dual-batch VO via `GeminiAppPlugin v2.1` `brief_path`, and run the `3.4×` faster Apple M4 local media engine → deliver a **1080p25 master MP4 + 16:9 & 4:3 Bilibili covers + 7-track Jianying draft + `finalize` broadcast QA report**.

<a id="features"></a>
## ✨ Key Features in v2.1

- **5-Layer Anti-Degradation Governance (`SKILL.md` 81 lines / `<7.8 KB`)**: Added repository [AGENTS.md](./AGENTS.md) (`MC-01..MC-15` rule–enforcement matrix) and GitHub Actions CI; scrubbed 11+ real luxury brand names & `razor-thin` from L3 references; enforces `wait_done(..., max_result_chars=300)` / `wait_any` and targeted `spec-patch` edits to prevent >300K context blowups.
- **3-Tier Strict Compiler & Zero-Write Failure Guard**: `build_tvc_package.py --strict` splits `ERROR`/`WARN`/`INFO` with zero disk writes on `exit 3`, adds `--validate-only` and `--print-schema`, covers `cover_hero_prompt_en`, forbids `luxury_card` on `director` shots, enforces `S01≤18` core-word consistency, fixes `POLYPHONE_DICT` (`熨帖 yù tiē`, `省服 shěng`), and warns on consecutive third-tone sandhi.
- **Anchor Lineage DAG, 3 Contact-Sheet Gates & Stdlib PCM Audit**: Adds `parent_anchor_id`, `prior_frame_ref`, `docs/anchor_hashes.json` stale-child blocking (`STALE_CHILD`), `impact-list` / `repair-brief`, G0 anchor sheet (`contact-sheet --mode anchors`), and `qa-extract-frames` (auto 8-frame `.mp4` `qa_render_G4_sheet.jpg` in `finalize`); `resync-one-cue` writes `redub_kit/new_vo/` and evicts cache; `audit-wavs` runs pure-stdlib PCM silence/clipping/CJK speech-rate checks (+ optional `--asr` CPU `-ng`).
- **Swift Visual Fixes, Hard LUFS Gate & Crash-Free Jianying Export**: Dynamic cover verb extraction (`[\u4e00-\u9fff]不起`) with `22%×28%` safe-zone guard; endcard brand-leak removal + universal `maxWidth` text scaling; Track B center-ROI luminance-adaptive vignette (`0.20..0.62`) + dynamic `1..N`-line centered stack; all 9 `fatalError()` calls replaced by single-line `exit(2)`; `.source_sig` clip cache invalidation + visual-hash-guarded `mux-only`; gated speech RMS + hard LUFS/TP `exit 2` assertion; 0-frame `seamless_match_cut` Jianying skip.

---

<a id="modes"></a>
## 🧭 On-Demand Mode A / B / C Topology

| Mode | Scope | Orchestration |
| :--- | :--- | :--- |
| **Mode A** | Script / `spec.json` only | Single Agent: `tvc_ops.py registry-summary --last 3` → L3 `references/` → terroir research → `build_tvc_package.py --strict`. |
| **Mode B** *(default)* | Full video (no `/swarm`) | Single Coordinator runs Step 0–6 end-to-end with direct MCP `dispatch(brief_path)` 3-slot parallelism + G3/G4 visual sign-offs. |
| **Mode C** | Explicit `/swarm` | Coordinator + **100% Standard Sandbox Workers** (reading `worker.md` first; no permanent `verifier`/`monitor`/`[dispatch-request]` relays). Coordinator owns all MCP `dispatch(brief_path)` calls. |

---

<a id="rule-enforcement"></a>
## 🛡️ Rule–Enforcement Matrix

| Failure Mode / Rule | Enforcement Layer | v2.0 Implementation |
| :--- | :--- | :--- |
| **MC-01 Registry Collisions** | Code + `flock` | Upward `.agents/tvc_series_registry.json` discovery + ISO-8601 sort + `preflight --reserve` `4h TTL` atomic lock |
| **MC-02 Cliché False Positives** | Single SSOT Function | `engine.scan_positive_cliches` excludes metadata, strips uppercase `NO`/`NEVER` clauses, uses `\bcavern\b` |
| **MC-03 5-Way SSOT & False Greens** | SSOT + Hard Exit | Palette & `bg_image_rel` passed in `timeline_25fps.json`; missing frames/`_end.jpg`/WAVs/empty SRT hard-fail |
| **MC-04/05 False 429 & Prompt Bloat** | v2.1 Manifest + Guard | `dispatch_manifest.json` uses `brief_path`; `--mark-429` rejects `exit 16/21`; `exit 16` emits `followup_missing_*.md` |
| **MC-06 VO Drift & Tail Clip** | Defaults + Gate | 20-cue batches, `-55dB + apad=0.12`, single-pass `atempo ≤ 1.08x`, `≤+3s` WARN / `>+3s` `exit 2` |
| **MC-09/11 Ad-Hoc Scripts & Output Bloat** | Pure-Stdlib CLI | `preflight`, `finalize`, `check-frames`, `normalize-frames`, `verify-wave2`, `audit-wavs`, `inspect-timeline` |
| **MC-12 Script & Polyphone Rules** | `--strict` Lint | Competitor brand ban, `A≤415`/`B≤70` CJK caps, B-track pause directive ban, phrase-first `POLYPHONE_DICT` |

---

<a id="benchmarks"></a>
## ⚡ Apple M4 Sandbox Performance (v1.0 → v2.0)

| Metric | v1.0 Baseline | v2.0 Target |
| :--- | :--- | :--- |
| **Initial Context Tax** | `77.1 KB` | **`~8.2 KB` (`-89.4%`)** |
| **`SKILL.md` Size** | `252 lines / 24.4 KB` | **`89 lines / <8 KB` (`-68%`)** |
| **VO Sync (`sync-timeline`)** | `4–12s` | **`≤ 2.0s`** |
| **Audio Master (`tvc_audio_master`)** | `32.3s` | **`≤ 6.5s`** (`-14.0 ± 0.5 LUFS`, `TP ≤ -1.0 dBTP`) |
| **1080p25 Render (`render-all` sandbox)** | `58–74s` | **`≤ 30s`** (`6w veryfast crf17 t=2`) |
| **Final QA (`finalize`)** | `~5–8s` | **`≤ 2.0s`** |
| **`BypassSandbox` Popups** | Frequent | **`0`** |

---

<a id="quick-start"></a>
## 🚀 Quick Start

```bash
git clone https://github.com/CaiJichang212/luxury-parody-tvc.git
cd luxury-parody-tvc
export SKILL_DIR="$PWD/skills/luxury-parody-tvc"

# 1. Full regression test suite (including v2.1 contract & /no-prose redlines)
python3 -m unittest discover -s tests -p "test_*.py" -v

# 2. Strict compiler self-test & sandbox Swift precompile
python3 "$SKILL_DIR/scripts/build_tvc_package.py" --self-test --strict
python3 "$SKILL_DIR/engine/tvc_compile_renderer.py" compile-only
```

---

<a id="cli-reference"></a>
## 🔧 CLI Reference & Directory Layout

<details>
<summary><strong>Expand: Core v2.0 CLI Commands & Tree</strong></summary>

```bash
python3 "$SKILL_DIR/engine/tvc_ops.py" preflight --project-dir "<PROJ>" --write-env
python3 "$SKILL_DIR/engine/tvc_ops.py" preflight --project-dir "<PROJ>" --reserve --slug "<SLUG>" --archetype "<ARCH>" --naming-algorithm "<ALGO>"
python3 "$SKILL_DIR/scripts/build_tvc_package.py" "<PROJ>/spec.json" --out-dir "<PROJ>" --strict
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" plan-wave1 --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_vo_timeline.py" prepare-brief --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" verify-wave1 --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" plan-wave2 --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --shard-size 14
python3 "$SKILL_DIR/engine/tvc_ops.py" verify-wave2 --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" audit-wavs --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_vo_timeline.py" sync-timeline --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_audio_master.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$SKILL_DIR/engine/tvc_compile_renderer.py" render-all --project-dir "<PROJ>" --workers 6
python3 "$SKILL_DIR/engine/tvc_jianying_exporter.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$SKILL_DIR/engine/tvc_ops.py" finalize --project-dir "<PROJ>" --spec "<PROJ>/spec.json" --update-registry
```

</details>

---

<a id="releases"></a>
## 📈 Releases

| Version | Highlights |
| :--- | :--- |
| **`v2.1`** | 5-layer anti-degradation governance (`AGENTS.md`, CI, de-poisoned L3, `SKILL≤85L`), 3-tier strict compiler with zero-write failure guard, anchor DAG (`parent_anchor_id`/`anchor_hashes.json`/`STALE_CHILD`/`impact-list`/`repair-brief`), G0/G3/G4 contact sheets & `qa-extract-frames`, `spec-patch`, `resync-one-cue` `new_vo` fix + pure-stdlib PCM/speech-rate VO audit, Swift dynamic cover verb + Track B ROI adaptive vignette `1..N`-line render, hard LUFS/TP assertion, 0-frame Jianying fix, and 33 historical-defect regression tests |
| **`v2.0`** | 5-way SSOT convergence, `-89.4%` anti-degradation doc slimming, Mode A/B/C + `worker.md`, pure `GeminiAppPlugin v2.1` `brief_path` zero-popup 3-slot synergy, `4h TTL` atomic registry lock, zero silent fallbacks, `3.4×` Apple M4 media acceleration, and full regression test suite |
| **`v1.0`** | 8 luxury archetypes, 7 sprocket-free optical transitions, strict 25fps compiler, two-wave G0 anchor bundling, DSP `-14 LUFS` mastering, Swift CoreGraphics rendering, and 7-track Jianying exporter |

---

<a id="license"></a>
## 📄 License

Licensed under the [MIT License](./LICENSE).
