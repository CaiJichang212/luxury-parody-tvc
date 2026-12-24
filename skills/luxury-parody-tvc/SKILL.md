---
name: luxury-parody-tvc
description: >-
  Use when turning everyday budget items, street snacks, or cheap household goods into
  Wang Zuo-style luxury parody TVCs ("把X拍成吃不起/买不起/喝不起的样子", "王左导演风反差顶奢大片",
  dual-track script, 25fps strict spec, anchored AIGC, -14 LUFS, 1080p25 render, Jianying draft).
  Do NOT use when creating authentic commercial/luxury brand ads, drama/movie explainers
  (use muyu-deep-drama-explainer), standalone Bilibili publishing (use bilibili-auto-publisher),
  or generic subtitle/FFmpeg editing.
---

# Luxury Parody TVC Studio v3.0.0

Zero-copy industrial pipeline turning 2–20 RMB budget items into broadcast-grade 1080p25 Wang Zuo-style luxury parody TVCs (`80%` deadpan director Track A ↔ `20%` hall-reverb luxury Track B). Resolve `$SKILL_DIR` to this skill directory; **zero personal paths, zero ad-hoc project scripts (`0 LOC`)**.

## 0. Mode Router (Decide Before Any Tool Call)

| Mode | Trigger | Topology & Mandatory Commands |
| :--- | :--- | :--- |
| **Mode A** | Script / `spec.json` only (no render, no `/swarm`) | Single Agent: `tvc_ops.py registry-summary --last 3` → read L3 `references/` → terroir search → write `spec.json` → `build_tvc_package.py --strict`. Stop after 5 deliverables pass. |
| **Mode B** *(default)* | Full video without `/swarm` | Single Coordinator runs Step 0–6 end-to-end; dispatches all `gemini-app` jobs via MCP `dispatch(brief_path)` + `wait_done` (**0 `BypassSandbox` popups**). |
| **Mode C** | Explicit `/swarm` | Coordinator + **pure-sandbox Workers** (each reads `$SKILL_DIR/worker.md` first). Split only CPU/writing roles (`research-terroir` + `script-compiler`, or post-media render/export). **No `verifier`, `monitor`, `render-packager`, or `[dispatch-request]` relays.** Coordinator owns all MCP `dispatch(brief_path)` calls. |

## 1. Irreducible Judgment Redlines

1. **Real Terroir Only**: Never invent heritage years, GI facts, or standards. Before drafting `spec.json`, run dual search (`byted-web-search`/`search_web`): Route A (official GI/ICH level, exact mm dimensions, packaging) + Route B (debunk viral pseudo-science for comedy). Lock authoritative orthography on-screen/VO; keep colloquial spellings in Bilibili tags.
2. **Cross-Domain Casting & Dual-Layer Title**: Never default snacks into `michelin_caviar_terroir`. Pick 1 of 8 archetypes avoiding the last 3 entries in `tvc_series_registry.json`. Set `outer_title` (nationwide CTR hook: 买不起/吃不起/喝不起) ≠ `inner_title` (00:00 regional totem switch).
3. **Only Two VLM Visual Gates**: Scripts own 100% of deterministic checks (`--strict`, `verify-wave1`, `verify-wave2`, `audit-wavs`, `finalize`). Use `read_file` for VLM checks ONLY at **G3** (`docs/contact_sheet_G3.jpg`, ≤4 zooms) and **G4** (`docs/qa_endcard_frame.jpg` + `16:9` / `4:3` covers).
4. **Zero Local Outsourcing & Zero Fake Assets**: Never dispatch local Swift/FFmpeg/NumPy/Jianying jobs to `gemini-app`. If `>2` frames remain missing when all cloud quotas hit 429, halt and report — never fake footage with 2D collages or steal frames from other projects.

---

## 2. Compact Step 0–6 Execution Pipeline

### Step 0 — Preflight & 4h Concurrent Lock
```bash
python3 "$SKILL_DIR/engine/tvc_ops.py" preflight --project-dir "<PROJ>" [--ref-dir "<REF>"] [--topic "<TOPIC>"] --write-env
```
After selecting archetype + naming algorithm in Step 1, atomically reserve a 4h TTL slot before compiling:
```bash
python3 "$SKILL_DIR/engine/tvc_ops.py" preflight --project-dir "<PROJ>" --reserve --slug "<SLUG>" --archetype "<ARCH>" --naming-algorithm "<ALGO>"
```

### Step 1–2 — Terroir Research, L3 References & Strict 25fps Compile
Load ONLY the 3 L3 references on demand (`$SKILL_DIR/references/archetype-and-vi-matrix.md`, `rhetoric-and-aigc-playbook.md`, and `spec-schema-compact.md`). **Never read `build_tvc_package.py`, `engine/*.py`, full `tvc_series_registry.json`, or historical `spec.json` files** (keeps peak context `≤ 65K`). Write `<PROJ>/spec.json` (with `terroir_research.polyphone_pronunciations`, `mandatory_geometry_tokens`, `endcard_has_baked_slogan: false`, explicit `"end_anchor_refs": []` on landscape Match Cuts) and compile until exit `0`:
```bash
python3 "$SKILL_DIR/scripts/build_tvc_package.py" "<PROJ>/spec.json" --out-dir "<PROJ>" --strict
```
*(Auto-discovers `.agents/tvc_series_registry.json` upward; enforces TTS budget, `A≤415`/`B≤70` CJK, `S01≤15` CJK, competitor brand ban, positive-only cliché scan, prop lock `≥90%`, and `0ms` SRT mutual exclusion.)*

### Step 3 — Pure `GeminiAppPlugin v2.1` Manifest Planning & Zero-Stagger 3-Slot Dispatch
Generate Wave 1 G0 anchors + dual-batch VO (`--max-cues-per-batch 20`) v2.1 manifests:
```bash
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" plan-wave1 --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_vo_timeline.py" prepare-brief --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
```
Read `<PROJ>/docs/dispatch_manifest.json` (`wave1` + `vo`) and dispatch all **3 slots immediately in parallel** (Wave 1 G0 = 1 slot + VO B1/B2 = 2 slots; **zero manual stagger sleep**, external protocol strictly in `~/.agents/skills/gemini-app/SKILL.md`):
- Call MCP `dispatch(dir, brief_path, title, model="Carbon", task_type="code", timeout_min)` + `wait_done`.
- Once Wave 1 finishes, run `verify-wave1` and plan Wave 2 (`≤14` frames/shard → 3 shards), then dispatch **Wave 2 G1/G2/G3 (3 slots)** in parallel via MCP `dispatch(brief_path)`:
```bash
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" verify-wave1 --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_visual_bundler.py" plan-wave2 --spec "<PROJ>/spec.json" --project-dir "<PROJ>" --shard-size 14
```

### Step 4 — `v2.1` Exit-Code Routing & 4-Tier Fallback
- **`exit 20` / `quota_alert: true` / HTTP `429`**: Only these may trip circuit breaker: `tvc_ops.py probe-backends --mark-429 gemini_app_image --exit-code 20 --cooldown-min 240` → switch to Tier-2 (`image-generator` ≤2 concurrent, Coordinator-only; or `ark` with verified `ep-...`). For `≤2` localized defects when quotas are 0, use Tier-3 `tvc_visual_bundler.py fallback-repair` (`reuse-match-frame`/`crop-edge`/`resync-one-cue`).
- **`exit 16` (incomplete)**: Never mark 429! Run `verify-wave1`/`verify-wave2`/`audit-wavs` to auto-generate `<PROJ>/docs/followup_missing_<stage>.md`, then call MCP `followup(dir, task_id, text_path=...)`.
- **`exit 21` (queue congestion)**: Never mark 429! Check `global_slots`, back off until slots free.
- **`exit 23` (duplicate active)**: Reuse running task via `wait_done`.

### Step 5 — Pure-Stdlib Asset Audits & G3 Contact Sheet
```bash
python3 "$SKILL_DIR/engine/tvc_ops.py" verify-wave2 --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" audit-wavs --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_ops.py" contact-sheet --project-dir "<PROJ>"
```
Inspect `<PROJ>/docs/contact_sheet_G3.jpg` via `read_file` (G3 visual sign-off, ≤4 zoomed frame checks if needed).

### Step 6 — Local Sandbox Media Engine (`~31–38s`) → Finalize (`≤2s`) → G4 Visual Sign-Off
All local engine commands run 100% inside Standard Sandbox (`BypassSandbox: false`):
```bash
python3 "$SKILL_DIR/engine/tvc_vo_timeline.py" sync-timeline --spec "<PROJ>/spec.json" --project-dir "<PROJ>"
python3 "$SKILL_DIR/engine/tvc_audio_master.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$SKILL_DIR/engine/tvc_compile_renderer.py" render-all --project-dir "<PROJ>" --workers 6
python3 "$SKILL_DIR/engine/tvc_jianying_exporter.py" --project-dir "<PROJ>" --spec "<PROJ>/spec.json"
python3 "$SKILL_DIR/engine/tvc_ops.py" finalize --project-dir "<PROJ>" --spec "<PROJ>/spec.json" --update-registry
```
- `sync-timeline` enforces single-pass `atempo ≤ 1.08x`; excess `≤ +3.0s` logs WARN, `> +3.0s` exits `2` with Top-5 longest shots to trim.
- Visually inspect `<PROJ>/docs/qa_endcard_frame.jpg` and both `16:9` / `4:3` covers via `read_file` (G4). Deliver summary with final MP4, dual covers, Jianying draft, and Bilibili release copy paths.
