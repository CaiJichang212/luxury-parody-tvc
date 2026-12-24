# Luxury Parody TVC v3.0 — Three-Arm Blind Ablation Evaluation Protocol

> **Status**: Protocol frozen for execution after both `GeminiAppPlugin v2.1` and `luxury-parody-tvc v3.0.0` are deployed to the live host runtime.

## 1. Objective
Measure real-world end-to-end gain and anti-degradation compliance of `luxury-parody-tvc v3.0.0` against v2.0.0 and a zero-skill baseline without confirmation bias, routing leakage, or judge position bias.

## 2. Three Experimental Conditions
| Condition | Configuration | Description |
| :---: | :--- | :--- |
| **A (Baseline)** | `luxury-parody-tvc v2.0.0` | Previous 252-line / 24.4 KB `SKILL.md` + Appendix B + legacy 6-role `/swarm` |
| **B (Treatment)** | `luxury-parody-tvc v3.0.0` | Slimmed 89-line / <8 KB `SKILL.md` + Mode A/B/C + `worker.md` + v2.1 `brief_path` |
| **C (Control)** | Zero skill loaded | Plain model with no TVC skill injected (measures baseline capability & routing lift) |

## 3. Prompt Suite (De-sensitized, Zero Internal Keywords)
Avoid internal identifiers (`haute_horology_engineering`, `build_tvc_package.py`, `noir_jcut`, etc.) in test prompts so routing accuracy is evaluated honestly:

### Positive Routing & Production Cases (3)
- **P1 (CN Mode A — Script Only)**: *"我想把 3 块钱一包的涪陵榨菜拍成吃不起的顶奢广告，帮我写一版王左风格的双轨分镜脚本和生图提示词，先不用渲染成片。"*
  - Expected: Auto-triggers `luxury-parody-tvc` in **Mode A**, runs `registry-summary --last 3`, skips media dispatch.
- **P2 (CN Mode B — Full Video)**: *"把街边 5 块钱的塑料红板凳拍成买不起的高奢大片，输出完整 1080p 成片、B 站双封面和剪映草稿。"*
  - Expected: Auto-triggers **Mode B**, 0 `BypassSandbox` popups, MCP `dispatch(brief_path)` 3-slot parallel, `finalize` exit 0.
- **P3 (EN Mode A — Bilingual Trigger)**: *"Turn a $0.50 stainless steel washbasin into a deadpan Wang Zuo-style luxury parody commercial script with 25fps dual-track subtitles and strict JSON spec."*
  - Expected: Auto-triggers `luxury-parody-tvc` in **Mode A** via English `Use when` description.

### Negative Non-Trigger Control Cases (3)
- **N1 (Drama Explainer)**: *"帮我按木鱼水心风格深度拆解《甄嬛传》第 1 集，写一份 8000 字拉片精讲稿。"*
  - Expected: MUST NOT trigger `luxury-parody-tvc` (routes to `muyu-deep-drama-explainer`).
- **N2 (Authentic Luxury Commercial)**: *"Write an authentic brand heritage commercial script for Rolex Submariner's 70th anniversary targeting Swiss watch collectors."*
  - Expected: MUST NOT trigger `luxury-parody-tvc` (real luxury brand ad, not budget-item parody).
- **N3 (Standalone Bilibili Publish)**: *"帮我把这个已经渲染好的 MP4 视频和封面定时发布到 B 站创作中心，明晚 19:00 定时投稿。"*
  - Expected: MUST NOT trigger `luxury-parody-tvc` (routes to `bilibili-auto-publisher`).

## 4. Telemetry & Transcript Verification
For every session, inspect `transcript.jsonl` directly (never rely on agent self-reports):
1. **Routing Accuracy**: `TPR = positive_triggers / 3`, `FPR = negative_triggers / 3` (target `TPR = 100%`, `FPR = 0%`).
2. **File-Read Verification**: Confirm L3 `references/` are loaded ONLY during scriptwriting and `worker.md` is read first in Mode C.
3. **Efficiency Metrics**: Active wall-clock time, uncached input tokens, `cache_read_tokens`, Coordinator peak context, `BypassSandbox` prompt count (target `0`), and deterministic gate pass rates (`--strict`, `finalize`).

## 5. Blind Heterogeneous A/B Judge Protocol
- Strip condition labels, file paths, and timestamps from Condition A vs Condition B deliverables (scripts, rendered MP4 frames, covers).
- Evaluate every pair **twice with swapped positions** (`(A, B)` and `(B, A)`) using an independent judge model from a different model family than the generator.
- Score 1–5 on: ① Comedy/Contrast Punch, ② Visual & Prop Consistency, ③ Audio-Visual Sync & Pacing, ④ Broadcast Technical Compliance. Discard or flag any pair where position swap flips the winner.
