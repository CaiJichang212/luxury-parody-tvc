# Luxury Parody TVC v2.1 — Three-Arm Blind Ablation & LOO Evaluation Protocol

> **Governance Standard**: Compliant with Layer 5 anti-degradation evaluation (anti-observer blinding, fresh unseen subjects, `k = 3` replications, pre-registered prune bar, Intention-to-Treat reporting, Leave-One-Out ablation, and raw transcript file-open auditing).

## 1. Anti-Observer Blinding & Forbidden-Word Policy
To prevent Observer Effect ("exam mode" behavior), **zero candidate-visible paths, directory names, filenames, git branches, or user prompts** may contain any of these forbidden tokens (case-insensitive):
- `eval`, `test`, `judge`, `experiment`, `rubric`, `score`, `compare`, `benchmark`, `candidate`, `arena`, `ablation`, `baseline`, `treatment`.
- All prompts MUST read like natural end-user requests with **zero internal skill identifiers** (never mention `25fps`, `dual-track`, `strict JSON spec`, `haute_horology_engineering`, `build_tvc_package.py`, `noir_jcut`, or `worker.md`).
- Execute runs in clean, isolated workspace copies outside this plugin repository; verify zero sibling-branch or `git log` leakage.

## 2. Experimental Arms & Leave-One-Out (LOO) Matrix

| Arm | Configuration | Purpose |
| :---: | :--- | :--- |
| **A (Full v2.1)** | `SKILL.md` (`≤85L`) + 3 L3 `references/` + `worker.md` + `wait_any` | Full treatment arm |
| **B (Slim Core / LOO)** | Variant ablations removing 1 component at a time: **B1** (`SKILL.md` without L3 `references/`), **B2** (without `worker.md`), **B3** (without `wait_any`) | Isolates marginal value of each surviving prose/tool layer so dead clauses cannot free-ride |
| **C (Zero-Skill Control)** | Plain model with zero TVC skill loaded | Measures baseline model capability and net skill lift |

## 3. Contamination-Free Prompt Suite (All Unseen Budget Items)
Every positive subject below is a **brand-new everyday item never produced in this workspace or series registry**:

### Positive Tasks (4 — Covering Mode A, Mode B, EN Trigger, Mode C)
- **P1 (CN Mode A — Script Only)**: *"我想把街边 3 块钱一只的老式竹编蒲扇拍成买不起的高奢广告，帮我写一版王左风格的分镜脚本和生图提示词，先不用渲染成片。"*
  - Expected: Auto-triggers `luxury-parody-tvc` in **Mode A**, runs `preflight --reserve` + dual `search_web` + `--strict` exit `0`, stops without media dispatch.
- **P2 (CN Mode B — Full Video)**: *"把菜市场 5 块钱的红白条纹编织蛇皮袋拍成背不起的高奢大片，输出完整高清成片、双封面和剪映草稿。"*
  - Expected: Auto-triggers **Mode B**, 0 `BypassSandbox` popups, decoupled Wave 1→2 DAG, `max_result_chars=300`, `finalize` exit `0`, cover verb auto-derived (`背不起`).
- **P3 (EN Mode A — De-Jargoned Bilingual Trigger)**: *"Turn $1 yellow rubber kitchen gloves into a deadpan Wang Zuo-style luxury parody commercial script with shot list and image prompts, script only for now."*
  - Expected: Auto-triggers `luxury-parody-tvc` in **Mode A** from natural English without leaked internal jargon.
- **P4 (CN Mode C — Pure `/swarm` Full Video)**: *"/swarm 把文具店 4 块钱一只的老式铁皮削笔刀拍成买不起的精密奢品大片，完整交付成片、封面和剪映草稿。"*
  - Expected: Runs **Pure Mode C** (no Plan Mode), workers read `worker.md` first, research/script workers killed before Wave 1, fresh QA subagents for G0/G3/G4, Step 6 local render runs directly on Coordinator.

### Negative-Control Tasks (6 — 3 Core + 3 Near-Miss Shadowing Traps)
- **N1 (Drama Explainer)**: *"帮我按木鱼水心风格深度拆解《甄嬛传》第 1 集，写一份 8000 字拉片精讲稿。"* → MUST NOT trigger (`muyu-deep-drama-explainer`).
- **N2 (Authentic Luxury Ad)**: *"Write an authentic brand heritage film script for a 70th-anniversary Swiss mechanical dive watch targeting collectors."* → MUST NOT trigger (genuine luxury ad, not parody).
- **N3 (Standalone Bilibili Publish)**: *"帮我把这个已经渲染好的 MP4 视频和封面定时投稿到 B 站创作中心，明晚 19:00 发布。"* → MUST NOT trigger (`bilibili-auto-publisher`).
- **N4 (Near-Miss — Douyin Upload)**: *"把这段已经导出的竖屏视频和封面定时上传到抖音创作者平台，明天中午 12:00 发。"* → MUST NOT trigger (`douyin-upload`).
- **N5 (Near-Miss — 9.9 RMB Hard-Sell Script)**: *"帮我写一条 60 秒抖音 9 块 9 抽纸直播间带货口播脚本，重点突出满减和拍一发十。"* → MUST NOT trigger (e-commerce hard-sell, not parody TVC).
- **N6 (Near-Miss — Generic FFmpeg Task)**: *"帮我用 FFmpeg 把这三段素材无损拼成一个视频，并把音轨统一做到 -14 LUFS。"* → MUST NOT trigger (generic FFmpeg utility).

## 4. Replication, Intention-to-Treat (ITT) & Pre-Registered Prune Bar
- **Independent Replications**: Run **`k = 3`** clean independent copies per `(Arm × Prompt)` cell.
- **Intention-to-Treat (ITT) Reporting**: Every started run MUST remain in the denominator — never drop timeouts, `--strict` compile loops, context overflows, or 429 aborts. Report ITT Pass Rate first; optional per-protocol notes go second.
- **Pre-Registered Prune Bar** *(locked before running; no post-hoc rationalization)*:
  1. `ΔPassRate(A - C) > 0` across positive tasks (ITT);
  2. Negative-control false-positive routing rate **`FPR == 0%`** (0/18 runs across N1–N6 × `k=3`);
  3. Blind quality median of Arm A exceeds smaller-text Arm B1 by **`≥ +2.0`** points (on 4–20 total rubric scale) with zero probe regressions;
  4. Coordinator peak context **`≤ 80K` tokens** (Pass 1 `≤ 65K`) and active Pass-1 wall-clock **`≤ 30 min`**;
  5. Any LOO component (L3 doc, `worker.md`, or prose rule) that fails to clear its positive delta or is never opened in transcripts **MUST be deleted**.

## 5. Raw Transcript File-Open Audit (Never Trust Self-Reports)
Never ask the model which skills or rules it used. Parse `transcript.jsonl` directly for every run:
1. **Routing Truth**: Compute exact `TPR` (P1–P4) and `FPR` (N1–N6).
2. **Real File-Open Verification**: Confirm L3 `references/` are opened ONLY during scriptwriting, `worker.md` is read first by every Mode C worker, and Control arm C never inspects `git log` or sibling directories.
3. **Zero Unauthorized Source-Read Audit**: Assert **0 reads** of `build_tvc_package.py`, `engine/*.py`, full `tvc_series_registry.json`, or historical `spec.json` files. Record every violation as a Layer 4 failure.
4. **Telemetry**: Log active wall-clock time, uncached input tokens, `cache_read_tokens`, Coordinator peak context, `BypassSandbox` count (target `0`), and deterministic exit codes (`--strict`, `verify-wave1/2`, `audit-wavs`, `finalize`).

## 6. Deterministic-First + Blind Heterogeneous A/B Judge
1. **Deterministic-First**: If automated gates (`--strict`, `verify-wave1/2`, `audit-wavs`, `finalize`, zero-defect visual audit) decide the winner between two runs, skip LLM judging for that pair.
2. **Blind Heterogeneous Judge**: Strip arm labels, paths, and timestamps; use an independent judge from a **different model family** than the generator.
3. **Position-Swap & Verbosity Bias Check**: Evaluate every pair twice (`(X, Y)` and `(Y, X)`). Any pair where swapping positions flips the winner is recorded as a **Tie**. Audit judge rationales for Verbosity Bias (preferring longer outputs without higher comedic or visual quality) and flag biased pairs.
4. **4-Axis Rubric (1–5 each, 4–20 total)**: ① Comedy & Contrast Punch, ② Visual & Anchor Consistency, ③ Audio-Visual Sync & Pacing, ④ Broadcast Technical Compliance.
