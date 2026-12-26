# Repository Governance — Rule–Enforcement Matrix (`luxury-parody-tvc`)

> **Core Iron Rule**: Never patch the same mistake class twice with prose. When any failure occurs `≥ 2` times and is mechanically checkable, promote it to code / lint / deterministic CLI / red-green test (Layer 1 `/correct`), prove it fails on the historical defect, and delete any duplicated prose rule. Once a failure is structurally impossible, remove its prose rule immediately.

## Rule–Enforcement Table (`MC-01` .. `MC-15`)

| ID | Mistake Class / Invariant | Enforcement Layer | Code / CLI / Test Enforcement Point |
| :--- | :--- | :---: | :--- |
| **MC-01** | Series registry collision & concurrent archetype clash | **P0/P1** | `engine/__init__.py` upward registry discovery + ISO-8601 sort; `tvc_ops.py preflight --reserve` `flock` 4h TTL lock + full `in_flight` scan + `--release-lock` (`test_03`) |
| **MC-02** | Cliché scanner false positives & Track A joke blocking | **P0** | `engine.scan_positive_cliches()` meta-field exclusion, uppercase-only negation stripping (`_UPPER_NEG_CLAUSE_RE`), `\bcavern\b`, Track A comedic exemption (`test_01`, `test_02`) |
| **MC-03** | 5-way SSOT drift & silent fallback false greens | **P0/P1** | `timeline_25fps.json` palette/`bg_image_rel` SSOT; non-zero exit on missing frames, `_end.jpg`, WAV, empty SRT, or `prop_shots_total == 0` (`test_06`, `test_17`, `test_18`, `test_21`) |
| **MC-04** | Phantom 429 breaker trips & inline dispatch bloat | **P1/P2** | `dispatch_manifest.json` (`brief_path` only); `tvc_ops.py probe-backends --mark-429` requires `exit 20`/429 evidence (rejects `16`/`21`); `exit 16` emits `followup_missing_*.md` (`test_04`, `test_05`, `test_22`, `test_28`) |
| **MC-05** | Source-read context explosion & full-`spec.json` rereads | **P2/P3** | `build_tvc_package.py --print-schema`; `tvc_ops.py spec-patch`; `wait_any`/`wait_done(..., max_result_chars=300)`; `SKILL.md` & `worker.md` Zero Source-Read contract (`test_16`, `test_23`) |
| **MC-06** | VO trailing cuts, atempo stacking & duration gate mismatch | **P0/P1** | `tvc_vo_timeline.py` balanced batch split, `-55dB + apad=0.12`, idempotent `atempo ≤ 1.08x`, pre-write bounds check; unified `[min_dur, max_dur+3.0s]` gate in `sync-timeline` & `finalize` (`test_14`, `test_19`) |
| **MC-07** | Hardcoded cover verb (`吃不起`) & endcard brand leakage | **P0** | `tvc_render_engine.swift` `deriveCoverHighlight` (`[\u4e00-\u9fff]不起`), `subEn` fallback `"HAUTE COLLECTION"`, cover `22%×28%` safe-zone guard & `maxWidth` text scaling (`test_30`) |
| **MC-08** | Track B legibility collision, 3-line drop & newline split | **P0** | `engine.format_luxury_card_text()` universal `" / "`→`"\n"` across all 8 archetypes; Swift center-ROI adaptive vignette (`0.20..0.62`) + dynamic `1..N`-line centered stack (`test_20`, `test_30`) |
| **MC-09** | Ad-hoc project scripts & brittle shell/FFmpeg commands | **P2** | `tvc_ops.py` pure-stdlib CLI (`preflight`/`finalize`/`check-frames`/`normalize-frames`/`qa-extract-frames`); `finalize` `0 LOC` stray-script check; stderr truncated `≤300` chars (`test_16`, `test_33`) |
| **MC-10** | Anchor lineage drift & cascading child frame pollution | **P0/P2** | `tvc_visual_bundler.py` `parent_anchor_id` + `prior_frame_ref` + `docs/anchor_hashes.json` SHA-256; `verify-wave2` `total_ok == len(expected) > 0` & `STALE_CHILD` block; `impact-list`, `repair-brief --bind-prev`, `contact-sheet --mode anchors` (`test_28`) |
| **MC-11** | VO redub silent rollback, persona loss & unverified audio | **P0/P2** | `resync-one-cue` writes `redub_kit/new_vo/` + cache clear; `audit-wavs` enforces `new_vo > vo_raw`, preserves voice/style/polyphones in `followup_missing_vo_*.md`, runs stdlib PCM silence/clipping/CJK-rate gate + optional `--asr` (`test_27`, `test_33`) |
| **MC-12** | Script contract, brand/polyphone & `S01` audio-visual drift | **P1** | `build_tvc_package.py --strict` tiered `ERROR`/`WARN`, zero-write on `exit 3`, `--validate-only`, `cover_hero_prompt_en` lint, `director` forbids `luxury_card`, `S01≤18` core-word check, phrase-first `POLYPHONE_DICT` (`熨帖 yù tiē`, `省 shěng`) + sandhi hint (`test_15`, `test_24`, `test_25`, `test_26`, `test_29`) |
| **MC-13** | Silent engine corruption (0-frame Jianying, stale cache, bad `mux-only`) | **P0/P1** | `tvc_jianying_exporter.py` skips `dur_us <= 0` (`seamless_match_cut`); `tvc_compile_renderer.py` `.source_sig` clip cache check + `timeline_visual_hash` guard on `mux-only`; Swift `fatalError()` replaced by single-line `exit(2)` (`test_31`) |
| **MC-14** | Audio master loudness drift & unasserted LUFS/True Peak | **P1** | `tvc_audio_master.py` gated speech RMS leveling (pre-reverb Track B), preserved `zero_windows`, hard `-14.0±1.5 LUFS` & `≤-1.0 dBTP` `exit 2` assertion |
| **MC-15** | Doc–code drift, L3 self-poisoning & personal path leaks | **P1/CI** | `SKILL.md ≤85L/<7800B`, `spec-schema-compact.md ≤95L`, zero real luxury brands or anti-physics flattening adjectives in `references/`, zero personal paths across repo — enforced by `tests/` & `.github/workflows/ci.yml` (`test_16`, `test_23`, `test_32`) |

## Change Intake Policy
1. **Single-occurrence quirk**: Log in session notes only; do **not** add to `SKILL.md` or `worker.md`.
2. **Repeated failure (`≥ 2` times)**: Encode in P0–P2 first, add a red-green test in `tests/`, update this table, and delete obsolete prose.
3. **Irreducible judgment (`6+` month validity)**: Add via standalone PR, keep `SKILL.md ≤ 85L / < 7800B`, and verify via `eval/blind_ablation_protocol.md`.
