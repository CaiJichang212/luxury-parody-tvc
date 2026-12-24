#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v3.0.0 — Two-Wave Visual Asset Bundler (Pure GeminiAppPlugin v2.1 Dispatch Contract).
Pure Python 3 standard library only (calls ffmpeg only for crop-edge).

Subcommands:
  plan-wave1       Generate docs/visual_wave1_G0_anchors_brief.md + v2.1 dispatch_manifest.json
  verify-wave1     Pure-Stdlib anchor header & >=1280px gate; auto-emits docs/followup_missing_wave1.md on gap
  plan-wave2       Partition shots into <=14 balanced shards + v2.1 dispatch_manifest.json (zero deprecated keys)
  fallback-repair  Surgical repair helpers: reuse-match-frame, crop-edge, resync-one-cue
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR.parent))

from engine import (  # noqa: E402
    FFMPEG_BIN,
    VERSION,
    detect_is_caviar_topic,
    extract_short_topic,
    find_spec_file,
    sanitize_prompt,
    update_dispatch_manifest,
)
from engine.tvc_ops import read_image_dims_stdlib  # noqa: E402

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
_ANCHOR_RAW_RE = re.compile(r"\bANCHOR_[A-Z0-9_]+\b")


def _resolve_spec_path(spec_arg: str, project_dir: Path) -> Path:
    p = Path(spec_arg)
    if p.is_file():
        return p.resolve()
    p2 = project_dir / spec_arg
    if p2.is_file():
        return p2.resolve()
    raise FileNotFoundError(f"Spec file not found: {spec_arg} (also checked {p2})")


def _clean_cn_note(note: str) -> str:
    """Strip internal ANCHOR_* tokens and noisy sensitive-word triggers from Chinese visual notes."""
    txt = _ANCHOR_RAW_RE.sub("", note or "")
    txt = re.sub(r"[（(]\s*[）)]", "", txt)
    txt = re.sub(r"\s{2,}", " ", txt).strip()
    return txt


def _make_v21_title(spec: Dict[str, Any], suffix: str) -> str:
    """Build a crisp <=24-char title for GeminiAppPlugin v2.1 inline rename."""
    max_topic = max(4, 24 - len(suffix) - 1)
    topic = extract_short_topic(spec, max_chars=max_topic)
    return f"{topic}·{suffix}"[:24]


def _update_combined_dispatch_manifest(docs_dir: Path, section_key: str, dispatches: List[Dict[str, Any]]) -> Path:
    return update_dispatch_manifest(docs_dir, section_key, dispatches)


def _collect_spec_anchors(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    anchors_obj = spec.get("anchors") or {}
    items: List[Dict[str, Any]] = []
    for key in ("prop_anchor", "character_anchor"):
        entry = anchors_obj.get(key)
        if isinstance(entry, dict) and entry.get("id"):
            items.append(
                {
                    "id": str(entry["id"]),
                    "role": key,
                    "name": str(entry.get("name") or entry["id"]),
                    "visual_lock_rules": _clean_cn_note(str(entry.get("visual_lock_rules") or "")),
                    "prompt_en": str(entry.get("prompt_en") or ""),
                    "backdrop": "pure studio white (#FFFFFF)" if key == "prop_anchor" else "neutral matte mid-gray (#808080)",
                }
            )
    for sec in anchors_obj.get("secondary_anchors") or []:
        if isinstance(sec, dict) and sec.get("id"):
            aid = str(sec["id"])
            is_char = "CHAR" in aid.upper()
            items.append(
                {
                    "id": aid,
                    "role": "secondary_anchor",
                    "name": str(sec.get("name") or aid),
                    "visual_lock_rules": _clean_cn_note(str(sec.get("visual_lock_rules") or "")),
                    "prompt_en": str(sec.get("prompt_en") or ""),
                    "backdrop": "neutral matte mid-gray (#808080)" if is_char else "pure studio white / neutral gray",
                }
            )
    return items


def _find_anchor_files(anchors_dir: Path) -> Dict[str, Path]:
    found: Dict[str, Path] = {}
    if not anchors_dir.is_dir():
        return found
    for p in sorted(anchors_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith("."):
            found[p.stem] = p.resolve()
    return found


def _verify_wave1_impl(project_dir: Path, spec: Optional[Dict[str, Any]], min_width: int = 1280) -> Tuple[bool, Dict[str, Any]]:
    anchors_dir = project_dir / "assets" / "anchors"
    found_map = _find_anchor_files(anchors_dir)

    spec_anchors = _collect_spec_anchors(spec) if spec else []
    required_ids: List[str] = [a["id"] for a in spec_anchors]
    missing_ids = [aid for aid in required_ids if aid not in found_map]

    checked: List[Dict[str, Any]] = []
    invalid: List[str] = []
    invalid_ids: List[str] = []

    for stem, path in found_map.items():
        size_bytes = path.stat().st_size
        w, h = read_image_dims_stdlib(path)
        ok = (size_bytes >= 10_000) and (w >= min_width) and (h >= 720)
        checked.append(
            {
                "id": stem,
                "path": str(path),
                "width": w,
                "height": h,
                "size_kb": round(size_bytes / 1024.0, 1),
                "valid": ok,
            }
        )
        if not ok:
            invalid.append(f"{stem} ({w}x{h}, {size_bytes // 1024} KiB)")
            invalid_ids.append(stem)

    passed = (len(checked) > 0) and (len(missing_ids) == 0) and (len(invalid) == 0)
    followup_path: Optional[str] = None
    if passed:
        (project_dir / "docs" / "followup_missing_wave1.md").unlink(missing_ok=True)
    else:
        docs_dir = project_dir / "docs"
        docs_dir.mkdir(parents=True, exist_ok=True)
        is_caviar = detect_is_caviar_topic(spec) if spec else False
        anc_by_id = {a["id"]: a for a in spec_anchors}
        need_ids = list(dict.fromkeys([*missing_ids, *invalid_ids]))
        fu_lines = [
            f"# 补齐 Wave 1 (G0) 缺失/不合格物理锚点（共 {len(need_ids)} 张）",
            "",
            f"请仅补齐以下锚点图（16:9 JPG，`>= {min_width}px` 宽），严禁重画已合格文件：",
            "",
        ]
        for idx, aid in enumerate(need_ids, start=1):
            out_file = anchors_dir / f"{aid}.jpg"
            anc = anc_by_id.get(aid)
            fu_lines.append(f"## [{idx:02d}] `{aid}` -> `{out_file}`")
            if anc:
                clean_p = sanitize_prompt(anc["prompt_en"], is_caviar_topic=is_caviar)
                fu_lines.extend([f"- 背景：{anc['backdrop']}", "```text", clean_p, "```", ""])
            else:
                fu_lines.append("")
        fu_lines.extend(["全部落盘后，最后一行仅输出：", "", "DONE"])
        fu_file = docs_dir / "followup_missing_wave1.md"
        fu_file.write_text("\n".join(fu_lines) + "\n", encoding="utf-8")
        followup_path = str(fu_file)

    report = {
        "gate": "Wave1_G0_Anchors",
        "passed": passed,
        "anchors_dir": str(anchors_dir),
        "min_width": min_width,
        "found_count": len(checked),
        "required_ids": required_ids,
        "missing_ids": missing_ids,
        "invalid_files": invalid,
        "followup_file": followup_path,
        "files": checked,
    }
    return passed, report


# ---------------------------------------------------------------------------
# Subcommand 1: plan-wave1 (Pure v2.1 dispatch_manifest.json)
# ---------------------------------------------------------------------------
def cmd_plan_wave1(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    anchors_dir = project_dir / "assets" / "anchors"
    docs_dir = project_dir / "docs"
    anchors_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    is_caviar = detect_is_caviar_topic(spec)
    anchors = _collect_spec_anchors(spec)
    short_topic = extract_short_topic(spec, max_chars=12)

    # Concise brief (avoids duplicating geminidock v2.1 build_prompt header & anti-escalation contract)
    lines: List[str] = [
        f"# Wave 1 (G0) 物理锚点图（{short_topic} · 共 {len(anchors)} 张）",
        "",
        f"- 输出目录：`{anchors_dir}`（全部 16:9 JPG，`>= 1280px` 宽，推荐 `1920x1080`）。",
        "- 严禁文字、水印、LOGO；角色裸腕禁手表首饰。",
        "",
    ]

    for idx, anc in enumerate(anchors, start=1):
        out_file = anchors_dir / f"{anc['id']}.jpg"
        clean_prompt = sanitize_prompt(anc["prompt_en"], is_caviar_topic=is_caviar)
        lines.extend(
            [
                f"## [{idx:02d}] `{anc['id']}` — {anc['name']}",
                f"- 路径：`{out_file}` | 背景：{anc['backdrop']}",
                f"- 锁定：{anc['visual_lock_rules']}",
                "```text",
                clean_prompt,
                "```",
                "",
            ]
        )

    lines.extend(["全部落盘并核对非空后，最后一行仅输出：", "", "DONE"])

    brief_path = docs_dir / "visual_wave1_G0_anchors_brief.md"
    brief_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Pure GeminiAppPlugin v2.1 dispatch payload (NO deprecated `timeout` field!)
    dispatch_entry = {
        "stage": "wave1_G0",
        "dir": str(project_dir),
        "brief_path": str(brief_path),
        "title": _make_v21_title(spec, "G0锚点"),
        "model": "Carbon",
        "task_type": "code",
        "timeout_min": 25,
        "anchor_ids": [a["id"] for a in anchors],
    }
    _update_combined_dispatch_manifest(docs_dir, "wave1", [dispatch_entry])
    print(f"✅ plan-wave1 | {len(anchors)} anchors | title={dispatch_entry['title']} | brief={brief_path}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 2: verify-wave1
# ---------------------------------------------------------------------------
def cmd_verify_wave1(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir) if args.spec else find_spec_file(project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8")) if (spec_path and spec_path.is_file()) else None

    passed, report = _verify_wave1_impl(project_dir, spec, min_width=int(args.min_width))
    if getattr(args, "format", "compact") == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if passed:
            print(f"🟢 verify-wave1 PASS | {report['found_count']} anchors valid (>={report['min_width']}px)")
        else:
            print(
                f"🔴 verify-wave1 FAIL | missing={report['missing_ids']} | invalid={report['invalid_files']} | "
                f"followup={report['followup_file']}",
                file=sys.stderr,
            )
    return 0 if passed else 2


# ---------------------------------------------------------------------------
# Subcommand 3: plan-wave2 (Pure v2.1 dispatch_manifest.json)
# ---------------------------------------------------------------------------
def _balanced_shards(items: List[Dict[str, Any]], max_size: int) -> List[List[Dict[str, Any]]]:
    if not items:
        return []
    max_size = max(1, int(max_size))
    n_shards = int(math.ceil(len(items) / max_size))
    base, rem = divmod(len(items), n_shards)
    shards: List[List[Dict[str, Any]]] = []
    idx = 0
    for s in range(n_shards):
        sz = base + (1 if s < rem else 0)
        shards.append(items[idx : idx + sz])
        idx += sz
    return shards


def cmd_plan_wave2(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    if not args.skip_wave1_check:
        passed, report = _verify_wave1_impl(project_dir, spec, min_width=1280)
        if not passed:
            print(
                f"🔴 REFUSING Wave 2 planning: Wave 1 G0 failed (missing={report['missing_ids']}, "
                f"invalid={report['invalid_files']}, followup={report['followup_file']}).",
                file=sys.stderr,
            )
            return 2

    anchors_dir = project_dir / "assets" / "anchors"
    frames_dir = project_dir / "assets" / "frames"
    docs_dir = project_dir / "docs"
    frames_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    anchor_files = _find_anchor_files(anchors_dir)
    is_caviar = detect_is_caviar_topic(spec)
    short_topic = extract_short_topic(spec, max_chars=12)

    sections: List[Tuple[str, Dict[str, Any]]] = []
    if "cold_open" in spec and isinstance(spec["cold_open"], dict):
        sections.append(("COLD_OPEN", spec["cold_open"]))
    for idx, act in enumerate(spec.get("acts") or [], start=1):
        sections.append((str(act.get("act_id") or f"ACT_{idx}"), act))

    all_shot_ids = [s["shot_id"] for _, sec in sections for s in (sec.get("shots") or [])]
    last_shot_id = all_shot_ids[-1] if all_shot_ids else ""
    endcard_baked = bool((spec.get("brand_vi") or {}).get("endcard_has_baked_slogan", False))

    def _resolve_anchor_paths(ref_ids: List[str]) -> List[Dict[str, str]]:
        resolved: List[Dict[str, str]] = []
        for aid in ref_ids:
            p = anchor_files.get(aid)
            resolved.append(
                {
                    "id": aid,
                    "path": str(p) if p else str(anchors_dir / f"{aid}.jpg"),
                    "exists": "true" if p else "false",
                }
            )
        return resolved

    tasks: List[Dict[str, Any]] = []

    if spec.get("cover_hero_prompt_en"):
        cover_rel = str(spec.get("cover_hero_rel") or "assets/frames/COVER_HERO.jpg")
        cover_refs = list(spec.get("cover_anchor_refs") or [a["id"] for a in _collect_spec_anchors(spec)[:3]])
        tasks.append(
            {
                "task_id": "COVER_HERO",
                "section_id": "COVER",
                "output_abs": str((project_dir / cover_rel).resolve()),
                "output_rel": cover_rel,
                "anchor_refs": _resolve_anchor_paths(cover_refs),
                "visual_note": "封面英雄主视觉（左留文字负空间，避让右下角 22%x28% 时长角标区）",
                "prompt_en": sanitize_prompt(str(spec["cover_hero_prompt_en"]), is_caviar_topic=is_caviar),
            }
        )

    # L341 aligned with build_tvc_package.py endcard bg_image_rel contract
    for sec_id, sec in sections:
        for shot in sec.get("shots") or []:
            sid = str(shot["shot_id"])
            is_endcard = (sid == last_shot_id) or bool(shot.get("is_endcard", False))
            start_refs = list(shot.get("anchor_refs") or [])

            if is_endcard and not endcard_baked:
                start_rel = str(shot.get("bg_image_rel") or f"assets/frames/{sid}_bg.jpg")
            else:
                start_rel = str(shot.get("image_rel") or f"assets/frames/{sid}.jpg")

            tasks.append(
                {
                    "task_id": f"{sid}_bg" if start_rel.endswith("_bg.jpg") else sid,
                    "section_id": sec_id,
                    "output_abs": str((project_dir / start_rel).resolve()),
                    "output_rel": start_rel,
                    "anchor_refs": _resolve_anchor_paths(start_refs),
                    "visual_note": _clean_cn_note(str(shot.get("visual_description") or "")),
                    "prompt_en": sanitize_prompt(str(shot.get("image_prompt_en") or ""), is_caviar_topic=is_caviar),
                }
            )

            if shot.get("end_frame_prompt_en"):
                if shot.get("end_anchor_refs") is not None:
                    end_refs = list(shot["end_anchor_refs"])
                else:
                    end_refs = start_refs
                end_rel = str(shot.get("end_image_rel") or f"assets/frames/{sid}_end.jpg")
                tasks.append(
                    {
                        "task_id": f"{sid}_end",
                        "section_id": sec_id,
                        "output_abs": str((project_dir / end_rel).resolve()),
                        "output_rel": end_rel,
                        "anchor_refs": _resolve_anchor_paths(end_refs),
                        "visual_note": _clean_cn_note(f"[Match Cut 尾帧] {shot.get('match_cut_note') or shot.get('visual_description') or ''}"),
                        "prompt_en": sanitize_prompt(str(shot["end_frame_prompt_en"]), is_caviar_topic=is_caviar),
                    }
                )

    shard_size = max(1, min(14, int(args.shard_size)))
    shards = _balanced_shards(tasks, shard_size)

    brief_paths: List[str] = []
    dispatches: List[Dict[str, Any]] = []
    for s_idx, shard in enumerate(shards, start=1):
        shard_id = f"G{s_idx}"
        lines: List[str] = [
            f"# Wave 2 ({shard_id}) 分镜出图（{short_topic} · 分片 {s_idx}/{len(shards)} · {len(shard)} 张）",
            "",
            "- 全部 16:9 JPG（`>= 1280px` 宽），按下列路径落盘；先全量出图落盘再写汇总。",
            "- 标注参考锚点文件时必须加载锁死几何与人物；无锚点（空镜）严禁塞入人物主体；严禁文字水印。",
            "",
        ]
        for idx, t in enumerate(shard, start=1):
            ref_str = ", ".join(f"`{r['path']}`" for r in t["anchor_refs"]) if t["anchor_refs"] else "无锚点（空镜）"
            lines.extend(
                [
                    f"## [{idx:02d}] `{t['task_id']}` ({t['section_id']})",
                    f"- 路径：`{t['output_abs']}` | 锚点：{ref_str}",
                    f"- 意图：{t['visual_note']}",
                    "```text",
                    t["prompt_en"],
                    "```",
                    "",
                ]
            )

        lines.extend([f"确认本分片全部 {len(shard)} 张已非空落盘后，最后一行仅输出：", "", "DONE"])
        bp = docs_dir / f"visual_wave2_{shard_id}_brief.md"
        bp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        brief_paths.append(str(bp))

        # Pure GeminiAppPlugin v2.1 dispatch entry (NO deprecated `timeout` key!)
        dispatches.append(
            {
                "stage": f"wave2_{shard_id}",
                "shard_id": shard_id,
                "dir": str(project_dir),
                "brief_path": str(bp),
                "title": _make_v21_title(spec, f"W2-{shard_id}"),
                "model": "Carbon",
                "task_type": "code",
                "timeout_min": 30,
                "task_ids": [t["task_id"] for t in shard],
            }
        )

    manifest_path = docs_dir / "visual_wave2_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "2.1",
                "engine_version": VERSION,
                "recommended_model": "Carbon",
                "total_tasks": len(tasks),
                "shard_size_limit": shard_size,
                "shard_count": len(shards),
                "shard_sizes": [len(s) for s in shards],
                "briefs": brief_paths,
                "dispatches": dispatches,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    combined_path = _update_combined_dispatch_manifest(docs_dir, "wave2", dispatches)

    print(
        f"✅ plan-wave2 | {len(tasks)} frames -> {len(shards)} shards ({[len(s) for s in shards]}) | "
        f"manifest={combined_path}"
    )
    return 0


# ---------------------------------------------------------------------------
# Subcommand 4: fallback-repair (reuse-match-frame, crop-edge, resync-one-cue)
# ---------------------------------------------------------------------------
def cmd_reuse_match_frame(args: argparse.Namespace) -> int:
    src = Path(args.src).resolve()
    dst = Path(args.dst).resolve()
    if not src.is_file():
        print(f"ERROR: source image not found: {src}", file=sys.stderr)
        return 2
    if src == dst:
        print(f"ERROR: --src and --dst resolve to the same file: {src}", file=sys.stderr)
        return 2
    if dst.exists() and not args.force:
        print(f"ERROR: destination already exists (use --force to overwrite): {dst}", file=sys.stderr)
        return 2
    w, h = read_image_dims_stdlib(src)
    if w <= 0 or h <= 0:
        print(f"ERROR: invalid source image ({w}x{h}): {src}", file=sys.stderr)
        return 2
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    print(f"✅ Reused match frame ({w}x{h}): {src.name} -> {dst}")
    return 0


def cmd_crop_edge(args: argparse.Namespace) -> int:
    src = Path(args.src).resolve()
    dst = Path(args.dst).resolve()
    pct = float(args.crop_pct)
    if not src.is_file():
        print(f"ERROR: source image not found: {src}", file=sys.stderr)
        return 2
    if not (0.0 < pct <= 0.25):
        print(f"ERROR: --crop-pct must be in (0.0, 0.25], got {pct}", file=sys.stderr)
        return 2

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = dst.with_name(f".{dst.stem}.crop_tmp{dst.suffix or '.jpg'}")
    keep = 1.0 - 2.0 * pct
    vf = f"crop=iw*{keep:.6f}:ih*{keep:.6f}:iw*{pct:.6f}:ih*{pct:.6f},scale=1920:1080:flags=lanczos"
    try:
        subprocess.run(
            [FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vf", vf, "-frames:v", "1", "-q:v", "2", str(tmp_out)],
            stdin=subprocess.DEVNULL,
            check=True,
        )
        tmp_out.replace(dst)
    finally:
        tmp_out.unlink(missing_ok=True)

    w, h = read_image_dims_stdlib(dst)
    print(f"✅ Cropped {pct*100:.1f}% off each edge -> {w}x{h} ({dst})")
    return 0


def cmd_resync_one_cue(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir)
    cue_id = args.cue.strip()
    vo_raw_dir = project_dir / "assets" / "vo_raw"
    dst_wav = vo_raw_dir / f"{cue_id}.wav"

    if args.audio:
        src_audio = Path(args.audio).resolve()
        if not src_audio.is_file():
            print(f"ERROR: replacement audio file not found: {src_audio}", file=sys.stderr)
            return 2
        from engine.tvc_vo_timeline import normalize_and_trim_wav  # noqa: E402

        new_dur = normalize_and_trim_wav(src_audio, dst_wav)
        print(f"✅ Installed single replacement cue {cue_id} ({new_dur:.3f}s) -> {dst_wav}")
    else:
        print(f"ℹ️  Single-cue surgical resync for `{cue_id}` (target: {dst_wav}):")

    print(f"  1. python3 {ENGINE_DIR / 'tvc_vo_timeline.py'} sync-timeline --spec \"{spec_path}\" --project-dir \"{project_dir}\"")
    print(f"  2. python3 {ENGINE_DIR / 'tvc_audio_master.py'} --project-dir \"{project_dir}\" --spec \"{spec_path}\"")
    print(f"  3. python3 {ENGINE_DIR / 'tvc_compile_renderer.py'} render-all --project-dir \"{project_dir}\" --workers 6")
    print(f"  4. python3 {ENGINE_DIR / 'tvc_ops.py'} finalize --project-dir \"{project_dir}\"")
    return 0


# ---------------------------------------------------------------------------
# Main CLI Entrypoint
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tvc_visual_bundler.py",
        description=f"Luxury Parody TVC Studio v{VERSION} — Two-Wave Visual Asset Bundler (Pure v2.1 Dispatch Contract).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_w1 = sub.add_parser("plan-wave1", help="Generate Wave 1 G0 brief + v2.1 dispatch_manifest.json.")
    p_w1.add_argument("--spec", required=True)
    p_w1.add_argument("--project-dir", required=True)
    p_w1.set_defaults(func=cmd_plan_wave1)

    p_v1 = sub.add_parser("verify-wave1", help="Verify assets/anchors/* via pure-stdlib header check (auto-emits followup_missing_wave1.md).")
    p_v1.add_argument("--project-dir", required=True)
    p_v1.add_argument("--spec", default=None)
    p_v1.add_argument("--min-width", type=int, default=1280)
    p_v1.add_argument("--format", choices=("compact", "json"), default="compact")
    p_v1.set_defaults(func=cmd_verify_wave1)

    p_w2 = sub.add_parser("plan-wave2", help="Partition shots into <=14 balanced shards + v2.1 dispatch_manifest.json.")
    p_w2.add_argument("--spec", required=True)
    p_w2.add_argument("--project-dir", required=True)
    p_w2.add_argument("--shard-size", type=int, default=14)
    p_w2.add_argument("--skip-wave1-check", action="store_true")
    p_w2.set_defaults(func=cmd_plan_wave2)

    p_fb = sub.add_parser("fallback-repair", help="Surgical fallback repair subcommands.")
    fb_sub = p_fb.add_subparsers(dest="repair_command", required=True)

    p_reuse = fb_sub.add_parser("reuse-match-frame")
    p_reuse.add_argument("--src", required=True)
    p_reuse.add_argument("--dst", required=True)
    p_reuse.add_argument("--force", action="store_true")
    p_reuse.set_defaults(func=cmd_reuse_match_frame)

    p_crop = fb_sub.add_parser("crop-edge")
    p_crop.add_argument("--src", required=True)
    p_crop.add_argument("--dst", required=True)
    p_crop.add_argument("--crop-pct", type=float, default=0.06)
    p_crop.set_defaults(func=cmd_crop_edge)

    p_resync = fb_sub.add_parser("resync-one-cue")
    p_resync.add_argument("--spec", required=True)
    p_resync.add_argument("--project-dir", required=True)
    p_resync.add_argument("--cue", required=True)
    p_resync.add_argument("--audio", default=None)
    p_resync.set_defaults(func=cmd_resync_one_cue)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
