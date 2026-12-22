#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.0.0 — Two-Wave Visual Asset Bundler & Fallback Repair CLI.
Pure Python 3 standard library only (calls /opt/homebrew/bin/ffmpeg & /opt/homebrew/bin/ffprobe via subprocess).

Subcommands:
  plan-wave1       Generate docs/visual_wave1_G0_anchors_brief.md (5-8 physical anchor sheets, model="Carbon")
  verify-wave1     Verify assets/anchors/*.jpg|png exist & >=1280px via ffprobe (physically gates Wave 2!)
  plan-wave2       Partition shots into balanced shards <=14 shots, attach physical anchors, sanitize prompts
  fallback-repair  Surgical repair helpers: reuse-match-frame, crop-edge, resync-one-cue
"""

from __future__ import annotations

import argparse
import json
import math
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
    FFPROBE_BIN,
    VERSION,
    detect_is_caviar_topic,
    find_spec_file,
    sanitize_prompt,
)

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def _resolve_spec_path(spec_arg: str, project_dir: Path) -> Path:
    p = Path(spec_arg)
    if p.is_file():
        return p.resolve()
    p2 = project_dir / spec_arg
    if p2.is_file():
        return p2.resolve()
    raise FileNotFoundError(f"Spec file not found: {spec_arg} (also checked {p2})")


def _probe_image_dims(img_path: Path) -> Tuple[int, int]:
    out = subprocess.check_output(
        [
            FFPROBE_BIN,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0:s=x",
            str(img_path),
        ],
        stdin=subprocess.DEVNULL,
        text=True,
    ).strip()
    if "x" not in out:
        return (0, 0)
    w_s, h_s = out.splitlines()[0].split("x", 1)
    return (int(w_s), int(h_s))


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
                    "visual_lock_rules": str(entry.get("visual_lock_rules") or ""),
                    "prompt_en": str(entry.get("prompt_en") or ""),
                    "backdrop": "pure studio white background (#FFFFFF)" if key == "prop_anchor" else "neutral matte mid-gray studio backdrop",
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
                    "visual_lock_rules": str(sec.get("visual_lock_rules") or ""),
                    "prompt_en": str(sec.get("prompt_en") or ""),
                    "backdrop": "neutral matte mid-gray studio backdrop" if is_char else "pure studio white / neutral matte gray backdrop",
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

    required_ids: List[str] = [a["id"] for a in _collect_spec_anchors(spec)] if spec else []
    missing_ids = [aid for aid in required_ids if aid not in found_map]

    checked: List[Dict[str, Any]] = []
    invalid: List[str] = []

    for stem, path in found_map.items():
        size_bytes = path.stat().st_size
        try:
            w, h = _probe_image_dims(path)
        except Exception:
            w, h = (0, 0)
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

    passed = (len(checked) > 0) and (len(missing_ids) == 0) and (len(invalid) == 0)
    report = {
        "gate": "Wave1_G0_Anchors",
        "passed": passed,
        "anchors_dir": str(anchors_dir),
        "min_width": min_width,
        "found_count": len(checked),
        "required_ids": required_ids,
        "missing_ids": missing_ids,
        "invalid_files": invalid,
        "files": checked,
    }
    return passed, report


# ---------------------------------------------------------------------------
# Subcommand 1: plan-wave1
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
    titles = spec.get("titles") or {}
    outer_title = str(titles.get("outer_title") or spec.get("project_slug") or project_dir.name)

    lines: List[str] = [
        f"# Wave 1 (G0) 物理资产锚点设定图任务书：《{outer_title}》",
        "",
        "## 0. 执行约束（物理锁死 Wave 2 视觉一致性）",
        '- **指定调用模型**：`model="Carbon"`（Gemini App Task 模式）。',
        f"- **唯一输出目录**：`{anchors_dir}`（全部文件必须以 `16:9` 高清 `>= 1280px` 宽、推荐 `1920x1080` JPG 落盘）。",
        "- **物理设定图红线**：产品类锚点统一纯白影棚背景（`#FFFFFF`）多角度三视图；人物类锚点统一中性哑光中灰背景（`#808080`）正侧特写定妆照，**严禁文字、严禁水印、严禁首饰手表跨镜闪烁**。",
        f"- **本批锚点数量**：**{len(anchors)} 张**（Wave 1 完成并经 `tvc_visual_bundler.py verify-wave1` 验收入库后，方可启动 Wave 2 分镜出图）。",
        "",
        "---",
        "",
        "## 1. 逐张物理锚点生成清单",
        "",
    ]

    for idx, anc in enumerate(anchors, start=1):
        out_file = anchors_dir / f"{anc['id']}.jpg"
        clean_prompt = sanitize_prompt(anc["prompt_en"], is_caviar_topic=is_caviar)
        lines.extend(
            [
                f"### [{idx:02d}] `{anc['id']}` — {anc['name']}",
                f"- **输出路径**：`{out_file}`",
                f"- **背景规范**：{anc['backdrop']}",
                f"- **核心锁定规则**：{anc['visual_lock_rules']}",
                "- **英文出图提示词（已净化）**：",
                "```text",
                clean_prompt,
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "---",
            "",
            "## 2. 完工回执契约",
            f"请确认全部 **{len(anchors)} 张** 锚点设定图已非空保存至 `{anchors_dir}` 且单图分辨率 `>= 1280px` 宽。简要列出输出清单后，回复的**最后一行必须严格且仅包含以下四个大写字母**：",
            "",
            "DONE",
        ]
    )

    brief_path = docs_dir / "visual_wave1_G0_anchors_brief.md"
    brief_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"✅ Planned Wave 1 G0 brief ({len(anchors)} anchors, model=Carbon) -> {brief_path}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 2: verify-wave1
# ---------------------------------------------------------------------------
def cmd_verify_wave1(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir) if args.spec else find_spec_file(project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8")) if (spec_path and spec_path.is_file()) else None

    passed, report = _verify_wave1_impl(project_dir, spec, min_width=int(args.min_width))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not passed:
        print(
            f"🔴 Wave 1 G0 Gate FAILED: missing={report['missing_ids']}, invalid={report['invalid_files']}. "
            "Complete Wave 1 anchors before running Wave 2!",
            file=sys.stderr,
        )
        return 2
    print(f"🟢 Wave 1 G0 Gate PASSED ({report['found_count']} valid anchor(s) >= {report['min_width']}px).")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 3: plan-wave2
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
            print(json.dumps(report, ensure_ascii=False, indent=2), file=sys.stderr)
            print(
                "🔴 REFUSING Wave 2 planning: Wave 1 G0 physical anchors failed verification! "
                "(Pass --skip-wave1-check only for dry-run planning.)",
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
    titles = spec.get("titles") or {}
    outer_title = str(titles.get("outer_title") or spec.get("project_slug") or project_dir.name)

    sections: List[Tuple[str, Dict[str, Any]]] = []
    if "cold_open" in spec and isinstance(spec["cold_open"], dict):
        sections.append(("COLD_OPEN", spec["cold_open"]))
    for idx, act in enumerate(spec.get("acts") or [], start=1):
        sections.append((str(act.get("act_id") or f"ACT_{idx}"), act))

    all_shot_ids = [s["shot_id"] for _, sec in sections for s in (sec.get("shots") or [])]
    last_shot_id = all_shot_ids[-1] if all_shot_ids else ""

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

    # Optional cover hero key visual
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
                "visual_note": "封面英雄主视觉（左侧预留文字负空间，避让右下角 22%x28% B站时长角标区）",
                "prompt_en": sanitize_prompt(str(spec["cover_hero_prompt_en"]), is_caviar_topic=is_caviar),
            }
        )

    # All shot start frames + optional match-cut end frames
    for sec_id, sec in sections:
        for shot in sec.get("shots") or []:
            sid = str(shot["shot_id"])
            is_endcard = (sid == last_shot_id) or bool(shot.get("is_endcard", False))
            start_refs = list(shot.get("anchor_refs") or [])
            start_rel = str(shot.get("image_rel") or (f"assets/frames/{sid}_bg.jpg" if is_endcard and not (spec.get("brand_vi") or {}).get("endcard_has_baked_slogan", False) else f"assets/frames/{sid}.jpg"))

            tasks.append(
                {
                    "task_id": f"{sid}_bg" if (is_endcard and start_rel.endswith("_bg.jpg")) else sid,
                    "section_id": sec_id,
                    "output_abs": str((project_dir / start_rel).resolve()),
                    "output_rel": start_rel,
                    "anchor_refs": _resolve_anchor_paths(start_refs),
                    "visual_note": str(shot.get("visual_description") or ""),
                    "prompt_en": sanitize_prompt(str(shot.get("image_prompt_en") or ""), is_caviar_topic=is_caviar),
                }
            )

            if shot.get("end_frame_prompt_en"):
                # CRITICAL: explicitly check `is not None` so an empty list `[]` is preserved (NOT replaced by anchor_refs)!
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
                        "visual_note": f"[匹配剪辑尾帧] {shot.get('match_cut_note') or shot.get('visual_description') or ''}",
                        "prompt_en": sanitize_prompt(str(shot["end_frame_prompt_en"]), is_caviar_topic=is_caviar),
                    }
                )

    shard_size = max(1, min(14, int(args.shard_size)))
    shards = _balanced_shards(tasks, shard_size)

    brief_paths: List[str] = []
    for s_idx, shard in enumerate(shards, start=1):
        lines: List[str] = [
            f"# Wave 2 (G{s_idx}) 分镜批量出图任务书：《{outer_title}》（分片 {s_idx}/{len(shards)}，共 {len(shard)} 张）",
            "",
            "## 0. 执行约束（严格遵守）",
            '- **指定调用模型**：`model="Carbon"`（Gemini App Task 模式）。',
            f"- **画幅与分辨率**：统一 `16:9`（`1920x1080` 或 `>=1280px` 宽），JPG 落盘至下列每镜指定绝对路径。",
            "- **物理参考图强绑定**：凡本镜列出 `参考锚点文件`，生成时必须加载对应物理图片以锁死主体几何与人物长相；若标明 `无锚点（空镜）`，严禁擅自塞入人物或主体。",
            "- **零文字红线**：所有提示词均已自动净化，严禁在画面中生成任何字母、汉字、数字、字幕或水印。",
            "",
            "---",
            "",
        ]
        for idx, t in enumerate(shard, start=1):
            ref_str = (
                ", ".join(f"`{r['path']}`" for r in t["anchor_refs"])
                if t["anchor_refs"]
                else "（无锚点，纯环境/空镜）"
            )
            lines.extend(
                [
                    f"### [{idx:02d}] `{t['task_id']}` ({t['section_id']})",
                    f"- **输出路径**：`{t['output_abs']}`",
                    f"- **物理参考锚点**：{ref_str}",
                    f"- **画面意图**：{t['visual_note']}",
                    "- **英文出图提示词（已净化）**：",
                    "```text",
                    t["prompt_en"],
                    "```",
                    "",
                ]
            )

        lines.extend(
            [
                "---",
                "",
                "## 完工回执契约",
                f"确认本分片全部 **{len(shard)} 张** 16:9 分镜图均已非空落盘后，回复的**最后一行必须严格且仅包含以下四个大写字母**：",
                "",
                "DONE",
            ]
        )
        bp = docs_dir / f"visual_wave2_G{s_idx}_brief.md"
        bp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        brief_paths.append(str(bp))

    manifest_path = docs_dir / "visual_wave2_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "2.0",
                "recommended_model": "Carbon",
                "total_tasks": len(tasks),
                "shard_size_limit": shard_size,
                "shard_count": len(shards),
                "shard_sizes": [len(s) for s in shards],
                "briefs": brief_paths,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"✅ Planned Wave 2 ({len(tasks)} frames -> {len(shards)} balanced shards of {[len(s) for s in shards]}, max {shard_size}/shard):\n"
        + "\n".join(f"   - {bp}" for bp in brief_paths)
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
    w, h = _probe_image_dims(src)
    if w <= 0 or h <= 0:
        print(f"ERROR: invalid source image (ffprobe returned {w}x{h}): {src}", file=sys.stderr)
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
    vf = (
        f"crop=iw*{keep:.6f}:ih*{keep:.6f}:iw*{pct:.6f}:ih*{pct:.6f},"
        f"scale=1920:1080:flags=lanczos"
    )
    try:
        subprocess.run(
            [
                FFMPEG_BIN,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src),
                "-vf",
                vf,
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(tmp_out),
            ],
            stdin=subprocess.DEVNULL,
            check=True,
        )
        tmp_out.replace(dst)
    finally:
        tmp_out.unlink(missing_ok=True)

    w, h = _probe_image_dims(dst)
    print(f"✅ Cropped {pct*100:.1f}% off each edge and scaled back to {w}x{h} -> {dst}")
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
        print(f"ℹ️  Single-cue surgical resync guide for `{cue_id}` (target: {dst_wav}):")
        print(f"   Step 0: Place replacement audio at {project_dir / 'redub_kit' / 'new_vo' / (cue_id + '.wav')} (or pass --audio <file>).")

    print("\nRun these exact 4 commands to re-sync & re-verify without regenerating other assets:")
    print(f"  1. python3 {ENGINE_DIR / 'tvc_vo_timeline.py'} sync-timeline --spec \"{spec_path}\" --project-dir \"{project_dir}\"")
    print(f"  2. python3 {ENGINE_DIR / 'tvc_audio_master.py'} --project-dir \"{project_dir}\" --spec \"{spec_path}\"")
    print(f"  3. python3 {ENGINE_DIR / 'tvc_compile_renderer.py'} render-all --project-dir \"{project_dir}\" --workers 8")
    print(f"  4. python3 {ENGINE_DIR / 'tvc_ops.py'} verify-all --project-dir \"{project_dir}\"")
    return 0


# ---------------------------------------------------------------------------
# Main CLI Entrypoint
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tvc_visual_bundler.py",
        description=f"Luxury Parody TVC Studio v{VERSION} — Two-Wave Visual Asset Bundler & Fallback Repair CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_w1 = sub.add_parser("plan-wave1", help="Generate docs/visual_wave1_G0_anchors_brief.md (model=Carbon).")
    p_w1.add_argument("--spec", required=True, help="Path to project *spec*.json.")
    p_w1.add_argument("--project-dir", required=True, help="Project directory.")
    p_w1.set_defaults(func=cmd_plan_wave1)

    p_v1 = sub.add_parser("verify-wave1", help="Verify assets/anchors/* exist & >=1280px (gates Wave 2).")
    p_v1.add_argument("--project-dir", required=True, help="Project directory.")
    p_v1.add_argument("--spec", default=None, help="Optional *spec*.json to verify all required anchor IDs.")
    p_v1.add_argument("--min-width", type=int, default=1280, help="Minimum anchor image width in pixels (default: 1280).")
    p_v1.set_defaults(func=cmd_verify_wave1)

    p_w2 = sub.add_parser("plan-wave2", help="Partition shots into balanced shards <=14 shots with physical anchors.")
    p_w2.add_argument("--spec", required=True, help="Path to project *spec*.json.")
    p_w2.add_argument("--project-dir", required=True, help="Project directory.")
    p_w2.add_argument("--shard-size", type=int, default=14, help="Max frames per shard (default: 14).")
    p_w2.add_argument("--skip-wave1-check", action="store_true", help="Bypass Wave 1 G0 physical anchor check (dry-run only).")
    p_w2.set_defaults(func=cmd_plan_wave2)

    p_fb = sub.add_parser("fallback-repair", help="Surgical fallback repair subcommands.")
    fb_sub = p_fb.add_subparsers(dest="repair_command", required=True)

    p_reuse = fb_sub.add_parser("reuse-match-frame", help="Safely copy a verified match frame to another shot slot.")
    p_reuse.add_argument("--src", required=True, help="Source verified image.")
    p_reuse.add_argument("--dst", required=True, help="Destination image path.")
    p_reuse.add_argument("--force", action="store_true", help="Overwrite destination if it already exists.")
    p_reuse.set_defaults(func=cmd_reuse_match_frame)

    p_crop = fb_sub.add_parser("crop-edge", help="Crop unwanted edge watermark/border via ffmpeg and rescale to 1920x1080.")
    p_crop.add_argument("--src", required=True, help="Source image.")
    p_crop.add_argument("--dst", required=True, help="Destination image (may equal --src for safe atomic in-place crop).")
    p_crop.add_argument("--crop-pct", type=float, default=0.06, help="Fraction to crop off each edge (default: 0.06 = 6 percent).")
    p_crop.set_defaults(func=cmd_crop_edge)

    p_resync = fb_sub.add_parser("resync-one-cue", help="Single-cue surgical audio replacement & resync command helper.")
    p_resync.add_argument("--spec", required=True, help="Path to project *spec*.json.")
    p_resync.add_argument("--project-dir", required=True, help="Project directory.")
    p_resync.add_argument("--cue", required=True, help="Cue ID to replace/resync (e.g. S01_A or S36_B).")
    p_resync.add_argument("--audio", default=None, help="Optional replacement audio file to install directly into assets/vo_raw/.")
    p_resync.set_defaults(func=cmd_resync_one_cue)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
