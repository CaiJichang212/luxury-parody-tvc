---
name: luxury-parody-tvc
description: >-
  Use when turning everyday budget items, street snacks, or cheap household goods into
  Wang Zuo-style luxury parody TVCs ("把X拍成吃不起/买不起/喝不起/穿不起的样子", "王左导演风反差顶奢大片",
  dual-track script, 25fps strict spec, anchored AIGC, -14 LUFS, 1080p25 render, Jianying draft).
  Do NOT use when creating authentic commercial/luxury brand ads, drama/movie explainers
  (use muyu-deep-drama-explainer), standalone Bilibili or Douyin publishing
  (use bilibili-auto-publisher / douyin-upload), or generic subtitle/FFmpeg editing.
---

# Luxury Parody TVC Studio v2.1

Zero-copy 1080p25 Wang Zuo-style luxury parody TVC pipeline (`80%` deadpan Track A ↔ `20%` hall-reverb Track B). Resolve `$SKILL_DIR` to this skill directory; zero personal paths, `0 LOC` ad-hoc project scripts.

## 0. Mode Router (Decide Before Any Tool Call)

| Mode | Trigger | Topology & Context Hygiene |
| :--- | :--- | :--- |
| **Mode A** | Script / `spec.json` only | Single Agent: `preflight --reserve` → L3 `references/` → `search_web` → `spec.json` → `build_tvc_package.py --strict`. Stop on exit `0`. |
| **Mode B** *(default)* | Full video (no `/swarm`) | Single Coordinator runs Step 0–6 via MCP `dispatch(brief_path)` + `wait_any`/`wait_done(..., max_result_chars=300)` (**0 `BypassSandbox` popups**). Inspect ONLY 3 contact sheets (`G0`/`G3`/`G4`) + 2 covers at `MediaResolution="medium"`. Never read full `spec.json`; patch via `tvc_ops.py spec-patch`. |
| **Mode C** | Explicit `/swarm` | **Pure Mode C — NEVER combine with Plan Mode.** Pure-sandbox workers read `$SKILL_DIR/worker.md` first. `kill` research/script workers before Wave 1 dispatch; delegate G0/G3/G4 multimodal QA to fresh short-lived QA subagents. Coordinator owns all MCP `dispatch(brief_path)` calls and **ALWAYS runs Step 6 local render directly**. No `verifier`/`monitor`/`[dispatch-request]` relays. |

## 1. Irreducible Judgment Redlines

1. **Real Terroir Only**: Never invent heritage years, GI facts, or standards. Before drafting `spec.json`, run dual `search_web`: Route A (official GI/ICH, exact mm dimensions, packaging) + Route B (debunk viral myths). Lock authoritative orthography on-screen/VO; keep colloquial spellings in tags.
2. **Cross-Domain Casting & Dual-Layer Title**: Never default snacks into `michelin_caviar_terroir`. Set `outer_title` (nationwide CTR hook: 买不起/吃不起/喝不起/穿不起) ≠ `inner_title` (00:00 regional totem switch).
3. **Three Visual Gates & Zero Defect Sign-Off**: Scripts own deterministic checks (`--strict`, `verify-wave1/2`, `audit-wavs`, `finalize`). VLM inspects ONLY **G0** (`docs/contact_sheet_G0.jpg`), **G3** (`docs/contact_sheet_G3.jpg`, ≤4 zooms), and **G4** (`docs/qa_render_G4_sheet.jpg` + `16:9`/`4:3` covers). **Anti-split rule**: if inspection reveals any drift, text overlap, wrong word, or defect, **block and dispatch a fix immediately — never sign off with defects**.
4. **Zero Local Outsourcing & Zero Fake Assets**: Never dispatch Swift/FFmpeg/NumPy/Jianying jobs to `gemini-app`. If `>2` frames remain missing when all cloud quotas hit 429, halt and report — never fake footage or steal frames.

## 2. Step 0–6 Execution Pipeline

### Step 0 — Preflight & 4h Lock
```bash
python3 "$SKILL_DIR/engine/tvc_ops.py" preflight --project-dir "<PROJ>" [--ref-dir "<REF>"] [--topic "<TOPIC>"] --write-env
python3 "$SKILL_DIR/engine/tvc_ops.py" preflight --project-dir "<PROJ>" --reserve --slug "<SLUG>" --archetype "<ARCH>" --naming-algorithm "<ALGO>"
```

### Step 1–2 — Terroir Research, L3 References & Strict Compile
Load ONLY the 3 L3 references (`$SKILL_DIR/references/archetype-and-vi-matrix.md`, `rhetoric-and-aigc-playbook.md`, `spec-schema-compact.md`). **Never read `build_tvc_package.py`, `engine/*.py`, full `tvc_series_registry.json`, or historical `spec.json` files** (keeps peak context `≤65K–80K`). Write `<PROJ>/spec.json` and compile until exit `0` (use `--validate-only` when re-checking targeted `spec-patch` edits):
```bash
python3 "$SKILL_DIR/scripts/build_tvc_package.py" "<PROJ>/spec.json" --out-dir "<PROJ>" --strict
```

### Step 3 — Decoupled Wave 1→2 DAG & 3-Slot MCP Dispatch
```bash
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" plan-wave1 --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_vo_timeline.py" prepare-brief --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
```
Read `<PROJ>/docs/dispatch_manifest.json` (`wave1` + `vo`) and dispatch all **3 slots in parallel** via MCP `dispatch(dir, brief_path, title, model="Carbon", task_type="code", timeout_min)` (zero stagger sleep). Wait via `wait_any(task_ids, max_result_chars=300)` (fallback `wait_done(task_id, max_result_chars=300)`).
- **Decoupled DAG**: As soon as Wave 1 G0 finishes, immediately verify anchors, pass **G0** visual sign-off, plan Wave 2, and dispatch Wave 2 G1/G2/G3 (3 slots) — **never wait for VO-B1/B2**:
```bash
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" verify-wave1 --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>" --mode anchors
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" plan-wave2 --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --shard-size 14
```

### Step 4 — Exit-Code Routing & Targeted Repair
- **`exit 20` / `quota_alert: true` / HTTP `429`**: Trip breaker (`tvc_ops.py probe-backends --mark-429 gemini_app_image --exit-code 20 --cooldown-min 240`) → switch to Tier-2 (`image-generator` ≤2 concurrent, Coordinator-only; or verified `ark`). For `≤2` localized defects at zero quota, use `tvc_visual_bundler.py fallback-repair`.
- **`exit 16` (incomplete)**: Run `verify-wave1`/`verify-wave2`/`audit-wavs` → MCP `followup(dir, task_id, text_path=...)`.
- **`exit 21` (queue full)** / **`exit 23` (duplicate active)**: Back off on `global_slots` (`21`) or reuse active `task_id` via `wait_done(..., max_result_chars=300)` (`23`).
- **Anchor/shot repair**: Use `tvc_visual_bundler.py impact-list --anchor <ID>` + `repair-brief --shots ... --bind-prev`; edit `spec.json` only via `tvc_ops.py spec-patch`.

### Step 5 — Asset Audits & G3 Contact Sheet
```bash
python3 "$SKILL_DIR/engine/tvc_ops.py" verify-wave2 --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" audit-wavs --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>"
```
Inspect `<PROJ>/docs/contact_sheet_G3.jpg` at `MediaResolution="medium"` (G3 sign-off, ≤4 zooms).

### Step 6 — Local Sandbox Engine (Coordinator-Direct) → Finalize → G4 Sign-Off
Run 100% in Standard Sandbox (`BypassSandbox: false`):
```bash
python3 "$SKILL_DIR/engine/tvc_vo_timeline.py" sync-timeline --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_audio_master.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$SKILL_DIR/engine/tvc_compile_renderer.py" render-all --project-dir "<PROJ>" --workers 6
python3 "$SKILL_DIR/engine/tvc_jianying_exporter.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$SKILL_DIR/engine/tvc_ops.py" finalize --project-dir "<PROJ>" --spec "<PROJ>/spec.json" --update-registry
```
Inspect `<PROJ>/docs/qa_render_G4_sheet.jpg` and both `16:9` / `4:3` covers at `MediaResolution="medium"` (G4). Deliver summary with final MP4, dual covers, Jianying draft, and Bilibili copy paths.
