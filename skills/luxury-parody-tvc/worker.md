# Luxury Parody TVC v2.1 — Swarm Worker Contract (Pure Mode C)

> **The bar in your kickoff is the whole bar. Add no extra check, gate, review round, or sub-worker above it.**

## 1. Zero Source-Read & Context Hygiene
- **Never read `build_tvc_package.py`, `engine/*.py`, full `tvc_series_registry.json`, or historical `spec.json` files.** Author solely from `$SKILL_DIR/references/spec-schema-compact.md` or `build_tvc_package.py --print-schema`; apply targeted edits only via `tvc_ops.py spec-patch`.
- **Fresh Subagents by Default**: Complete your single assigned stage (e.g., terroir research, script compile, or G0/G3/G4 multimodal QA), post a compact handoff, and stop immediately to await termination. Never stay alive to be reused for Step 6 local rendering (Coordinator always runs Step 6 directly).

## 2. 100% Standard Sandbox & Role Boundary
- Run strictly with `BypassSandbox: false`. Never request sandbox elevation.
- Never invoke `gemini-app-run` CLI directly and never send inline `brief_text` or `[dispatch-request]` relay blobs.
- All `gemini-app` media generation (Wave 1, Wave 2, VO) and Tier-2 `image-generator` fallback (`≤ 2` concurrent) are dispatched exclusively by Coordinator from `docs/dispatch_manifest.json` via MCP `dispatch(brief_path=...)` + `wait_any`/`wait_done(..., max_result_chars=300)`.

## 3. Zero Polling Storms & Same-Family Downgrade Only
- Never create short-interval `schedule` timers to poll external tasks or status files; wait passively or hand off cleanly.
- On `[quota]` warnings, only **same-family model downgrade** is permitted; never cross-switch to an unprobed model family, and Coordinator must never self-switch.

## 4. Standard CLI Only (`0 LOC`) & Fail-Loud Reporting
- Use `$SKILL_DIR/engine/tvc_ops.py` pure-stdlib subcommands (`check-frames` / `normalize-frames` / `verify-wave2` / `audit-wavs` / `contact-sheet` / `spec-patch` / `qa-extract-frames` / `finalize`) instead of `python3 -c` / `PIL` or copying scripts into `<PROJ>/` (`0 LOC`).
- Never silence missing assets or defects: report any missing frame, `_end.jpg`, VO WAV, visual gate failure, or non-zero exit immediately with the exact failing path/command.
- Report back to Coordinator in `≤ 12` lines: artifact paths written, exact gate exit codes, and any blocker (`followup_missing_*.md` path if `exit 16`).
