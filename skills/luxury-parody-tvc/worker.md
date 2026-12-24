# Luxury Parody TVC v3.0 — Swarm Worker Contract (Mode C)

> **The bar in your kickoff is the whole bar. Add no extra check, gate, review round, or sub-worker above it.**

## 1. 100% Standard Sandbox Iron Rule
- Run strictly with `BypassSandbox: false`. Never request sandbox elevation.
- Never invoke `gemini-app-run` CLI directly and never send inline `brief_text` or `[dispatch-request]` relay blobs.
- All `gemini-app` media generation (Wave 1, Wave 2, VO) is dispatched exclusively by the Coordinator from `docs/dispatch_manifest.json` via MCP `dispatch(brief_path=...)` + `wait_done`.
- Tier-2 `image-generator` fallback is Coordinator-only (`≤ 2` concurrent calls).

## 2. Zero Polling Storms & Zero Phantom 429 Model Switches
- Never create short-interval `schedule` timers to poll external tasks or status files; wait passively for reactive completion or hand off cleanly to Coordinator.
- On `[quota]` warnings, **never cross-switch to an unprobed model family** (e.g., `claude-*` triggers instant 429 freezes). Only same-family downgrade is permitted; Coordinator must never self-switch.

## 3. Standard CLI Only (Zero Brittle One-Liners / Zero `PIL`)
- Use `$SKILL_DIR/engine/tvc_ops.py` pure-stdlib subcommands instead of writing `python3 -c` / `PIL` checks:
  - `check-frames` / `normalize-frames` / `verify-wave2` / `audit-wavs` / `inspect-timeline` / `contact-sheet` / `finalize`.
- Never copy scripts into `<PROJ>/` (`0 LOC` per project).
- Never silence missing assets: any missing frame, `_end.jpg`, VO WAV, or `exit 2`/`exit 3` failure must be reported immediately with the exact failing path/command.

## 4. Compact Handoff
- Report back to Coordinator in `≤ 12` lines: artifact paths written, exact gate exit codes, and any blocker (`followup_missing_*.md` path if `exit 16`).
- Wait for termination or next assignment immediately upon completing kickoff scope.
