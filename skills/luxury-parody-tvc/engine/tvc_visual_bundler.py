#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.1 — Two-Wave Visual Asset Bundler (Anchor DAG, Cascade Repair & v2.1 Dispatch Contract).
Pure Python 3 standard library only (calls ffmpeg only for crop-edge).

Subcommands:
  plan-wave1       Generate docs/visual_wave1_G0_anchors_brief.md (parent->sub-anchor constraints) + dispatch_manifest.json
  verify-wave1     Pure-Stdlib anchor header, 16:9 ratio & >=1280px gate; records docs/anchor_hashes.json
  plan-wave2       Partition shots into <=14 balanced shards (1920x1080, prior_frame_ref & _end start-frame binding)
  impact-list      Trace anchor DAG & docs/anchor_hashes.json into Wave 1 (parallel) / Wave 2 (serial) impacted frames
  repair-brief     Generate slim targeted repair brief for specified shots (auto-injects main/parent anchors + prior frame)
  fallback-repair  Surgical repair helpers: reuse-match-frame, crop-edge, resync-one-cue (--apply)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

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
_EXT_PRIORITY = {".jpg": 0, ".jpeg": 1, ".png": 2, ".webp": 3}
_ANCHOR_RAW_RE = re.compile(r"\bANCHOR_[A-Z0-9_]+\b")
_PUSH_MACRO_RE = re.compile(
    r"(?:macro|extreme\s*close|ecu|close[\s-]?up|push[\s-]?in|dolly[\s-]?in|微距|极特写|特写|推近|慢推)",
    re.IGNORECASE,
)


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _truncate_stderr(err: str, max_chars: int = 300) -> str:
    lines = [ln.strip() for ln in (err or "").splitlines() if ln.strip()]
    joined = " | ".join(lines[-3:]) if lines else ""
    if len(joined) > max_chars:
        return "..." + joined[-(max_chars - 3):]
    return joined


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


def _resolve_spec_path(spec_arg: Optional[str], project_dir: Path) -> Path:
    if spec_arg:
        p = Path(spec_arg)
        if p.is_file():
            return p.resolve()
        p2 = project_dir / spec_arg
        if p2.is_file():
            return p2.resolve()
        raise FileNotFoundError(f"Spec file not found: {spec_arg} (also checked {p2})")
    found = find_spec_file(project_dir)
    if found and found.is_file():
        return found.resolve()
    raise FileNotFoundError(f"No *spec*.json found in {project_dir}")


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
    primary_prop_id = "ANCHOR_PROP_01"
    prop_entry = anchors_obj.get("prop_anchor")
    if isinstance(prop_entry, dict) and prop_entry.get("id"):
        primary_prop_id = str(prop_entry["id"]).strip()

    for key in ("prop_anchor", "character_anchor"):
        entry = anchors_obj.get(key)
        if isinstance(entry, dict) and entry.get("id"):
            items.append(
                {
                    "id": str(entry["id"]).strip(),
                    "role": key,
                    "parent_anchor_id": None,
                    "name": str(entry.get("name") or entry["id"]),
                    "visual_lock_rules": _clean_cn_note(str(entry.get("visual_lock_rules") or "")),
                    "prompt_en": str(entry.get("prompt_en") or ""),
                    "backdrop": "pure studio white (#FFFFFF)" if key == "prop_anchor" else "neutral matte mid-gray (#808080)",
                }
            )

    for sec in anchors_obj.get("secondary_anchors") or []:
        if isinstance(sec, dict) and sec.get("id"):
            aid = str(sec["id"]).strip()
            is_char = "CHAR" in aid.upper()
            raw_parent = sec.get("parent_anchor_id")
            if raw_parent is None:
                parent_id: Optional[str] = primary_prop_id if aid != primary_prop_id else None
            else:
                parent_id = str(raw_parent).strip() or None
            items.append(
                {
                    "id": aid,
                    "role": "secondary_anchor",
                    "parent_anchor_id": parent_id,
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
    candidates = [
        p for p in anchors_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith(".")
    ]
    # Prefer .jpg/.jpeg over .png/.webp when the same anchor stem has multiple files
    candidates.sort(key=lambda p: (p.stem, _EXT_PRIORITY.get(p.suffix.lower(), 99), p.name))
    for p in candidates:
        if p.stem not in found:
            found[p.stem] = p.resolve()
    return found


def _collect_sections(spec: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    sections: List[Tuple[str, Dict[str, Any]]] = []
    if "cold_open" in spec and isinstance(spec["cold_open"], dict):
        sections.append(("COLD_OPEN", spec["cold_open"]))
    for idx, act in enumerate(spec.get("acts") or [], start=1):
        if isinstance(act, dict):
            sections.append((str(act.get("act_id") or f"ACT_{idx}"), act))
    return sections


def _resolve_prior_frame(
    shot: Dict[str, Any],
    prev_task: Optional[Dict[str, Any]],
    project_dir: Path,
    task_by_shot_id: Dict[str, Dict[str, Any]],
) -> Optional[Dict[str, str]]:
    """
    Resolve `prior_frame_ref` for push-in / macro dual-binding (main anchor + prior rendered frame).
    - Explicit `prior_frame_ref: ""` or `False` disables binding.
    - Explicit `prior_frame_ref: "S07"` or `"assets/frames/S07.jpg"` binds that exact frame.
    - When omitted (`None`), auto-binds the immediately preceding shot in the same section if this shot
      is a macro/push-in/close-up sharing at least one anchor_ref with the previous shot.
    """
    raw = shot.get("prior_frame_ref")
    if raw is False or raw == "":
        return None

    if isinstance(raw, str) and raw.strip():
        ref = raw.strip()
        if ref in task_by_shot_id:
            t = task_by_shot_id[ref]
            return {"id": t["task_id"], "path": t["output_abs"], "mode": "explicit"}
        if "/" in ref or any(ref.lower().endswith(ext) for ext in IMAGE_EXTS):
            p = (project_dir / ref).resolve()
            return {"id": p.stem, "path": str(p), "mode": "explicit"}
        p = (project_dir / "assets" / "frames" / f"{ref}.jpg").resolve()
        return {"id": ref, "path": str(p), "mode": "explicit"}

    # Auto dual-bind for push-in / macro shots sharing anchors with the preceding shot
    if prev_task is not None:
        cur_refs = set(shot.get("anchor_refs") or [])
        prev_refs = set(prev_task.get("anchor_ref_ids") or [])
        if cur_refs and prev_refs and (cur_refs & prev_refs):
            blob = " ".join(
                str(shot.get(k) or "")
                for k in ("shot_scale", "camera_motion", "visual_description", "match_cut_note")
            )
            if _PUSH_MACRO_RE.search(blob):
                return {"id": prev_task["task_id"], "path": prev_task["output_abs"], "mode": "auto_push_macro"}
    return None


def _build_wave2_tasks(
    project_dir: Path,
    spec: Dict[str, Any],
    anchor_files: Dict[str, Path],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Build normalized Wave 2 task list and collect any undefined anchor_ref errors."""
    anchors_dir = project_dir / "assets" / "anchors"
    spec_anchors = _collect_spec_anchors(spec)
    defined_anchor_ids = {a["id"] for a in spec_anchors}
    is_caviar = detect_is_caviar_topic(spec)
    sections = _collect_sections(spec)

    all_shot_ids = [str(s["shot_id"]) for _, sec in sections for s in (sec.get("shots") or []) if isinstance(s, dict)]
    last_shot_id = all_shot_ids[-1] if all_shot_ids else ""
    endcard_baked = bool((spec.get("brand_vi") or {}).get("endcard_has_baked_slogan", False))

    undefined_errors: List[str] = []

    def _resolve_anchor_paths(owner_id: str, ref_ids: List[str]) -> List[Dict[str, str]]:
        resolved: List[Dict[str, str]] = []
        for aid in ref_ids:
            aid_s = str(aid).strip()
            if not aid_s:
                continue
            if defined_anchor_ids and aid_s not in defined_anchor_ids:
                undefined_errors.append(f"{owner_id}->`{aid_s}`")
            p = anchor_files.get(aid_s)
            resolved.append(
                {
                    "id": aid_s,
                    "path": str(p) if p else str((anchors_dir / f"{aid_s}.jpg").resolve()),
                    "exists": "true" if p else "false",
                }
            )
        return resolved

    tasks: List[Dict[str, Any]] = []
    task_by_shot_id: Dict[str, Dict[str, Any]] = {}

    if spec.get("cover_hero_prompt_en"):
        cover_rel = str(spec.get("cover_hero_rel") or "assets/frames/COVER_HERO.jpg")
        cover_refs = list(spec.get("cover_anchor_refs") or [a["id"] for a in spec_anchors[:3]])
        tasks.append(
            {
                "task_id": "COVER_HERO",
                "shot_id": "COVER_HERO",
                "section_id": "COVER",
                "output_abs": str((project_dir / cover_rel).resolve()),
                "output_rel": cover_rel,
                "anchor_ref_ids": list(cover_refs),
                "anchor_refs": _resolve_anchor_paths("COVER_HERO", cover_refs),
                "prior_frame_ref": None,
                "start_frame_ref": None,
                "visual_note": "封面英雄主视觉（左留文字负空间，避让右下角 22%x28% 时长角标区）",
                "prompt_en": sanitize_prompt(str(spec["cover_hero_prompt_en"]), is_caviar_topic=is_caviar),
            }
        )

    for sec_id, sec in sections:
        prev_task_in_sec: Optional[Dict[str, Any]] = None
        for shot in sec.get("shots") or []:
            if not isinstance(shot, dict):
                continue
            sid = str(shot["shot_id"])
            is_endcard = (sid == last_shot_id) or bool(shot.get("is_endcard", False))
            start_refs = list(shot.get("anchor_refs") or [])

            if is_endcard and not endcard_baked:
                start_rel = str(shot.get("bg_image_rel") or f"assets/frames/{sid}_bg.jpg")
            else:
                start_rel = str(shot.get("image_rel") or f"assets/frames/{sid}.jpg")

            start_tid = f"{sid}_bg" if start_rel.endswith("_bg.jpg") else sid
            start_abs = str((project_dir / start_rel).resolve())
            prior_ref = _resolve_prior_frame(shot, prev_task_in_sec, project_dir, task_by_shot_id)

            start_task: Dict[str, Any] = {
                "task_id": start_tid,
                "shot_id": sid,
                "section_id": sec_id,
                "output_abs": start_abs,
                "output_rel": start_rel,
                "anchor_ref_ids": list(start_refs),
                "anchor_refs": _resolve_anchor_paths(start_tid, start_refs),
                "prior_frame_ref": prior_ref,
                "start_frame_ref": None,
                "visual_note": _clean_cn_note(str(shot.get("visual_description") or "")),
                "prompt_en": sanitize_prompt(str(shot.get("image_prompt_en") or ""), is_caviar_topic=is_caviar),
            }
            tasks.append(start_task)
            task_by_shot_id[sid] = start_task
            task_by_shot_id[start_tid] = start_task
            prev_task_in_sec = start_task

            if shot.get("end_frame_prompt_en"):
                if shot.get("end_anchor_refs") is not None:
                    end_refs = list(shot["end_anchor_refs"])
                else:
                    end_refs = start_refs
                end_rel = str(shot.get("end_image_rel") or f"assets/frames/{sid}_end.jpg")
                end_tid = f"{sid}_end"
                end_task: Dict[str, Any] = {
                    "task_id": end_tid,
                    "shot_id": sid,
                    "section_id": sec_id,
                    "output_abs": str((project_dir / end_rel).resolve()),
                    "output_rel": end_rel,
                    "anchor_ref_ids": list(end_refs),
                    "anchor_refs": _resolve_anchor_paths(end_tid, end_refs),
                    "prior_frame_ref": None,
                    "start_frame_ref": {"id": start_tid, "path": start_abs},
                    "visual_note": _clean_cn_note(
                        f"[Match Cut 尾帧] {shot.get('match_cut_note') or shot.get('visual_description') or ''}"
                    ),
                    "prompt_en": sanitize_prompt(str(shot["end_frame_prompt_en"]), is_caviar_topic=is_caviar),
                }
                tasks.append(end_task)
                task_by_shot_id[end_tid] = end_task

    return tasks, undefined_errors


def _verify_wave1_impl(project_dir: Path, spec: Optional[Dict[str, Any]], min_width: int = 1280) -> Tuple[bool, Dict[str, Any]]:
    anchors_dir = project_dir / "assets" / "anchors"
    found_map = _find_anchor_files(anchors_dir)

    spec_anchors = _collect_spec_anchors(spec) if spec else []
    anc_by_id = {a["id"]: a for a in spec_anchors}
    required_ids: List[str] = [a["id"] for a in spec_anchors]
    missing_ids = [aid for aid in required_ids if aid not in found_map]

    # When spec defines required_ids, validate only required_ids (ignore stray/backup files);
    # otherwise validate all anchor files found on disk.
    ids_to_check = [aid for aid in required_ids if aid in found_map] if required_ids else list(found_map.keys())

    checked: List[Dict[str, Any]] = []
    invalid: List[str] = []
    invalid_ids: List[str] = []
    hash_snapshot: Dict[str, Dict[str, Any]] = {}

    for stem in ids_to_check:
        path = found_map[stem]
        st = path.stat()
        size_bytes = st.st_size
        w, h = read_image_dims_stdlib(path)
        ratio = (w / h) if h > 0 else 0.0
        ratio_ok = 1.55 <= ratio <= 1.95
        ok = (size_bytes >= 10_000) and (w >= min_width) and (h >= 720) and ratio_ok
        reason = "ok"
        if size_bytes < 10_000:
            reason = f"too_small({size_bytes}B)"
        elif w < min_width or h < 720:
            reason = f"low_res({w}x{h})"
        elif not ratio_ok:
            reason = f"bad_aspect({w}x{h}, ratio={ratio:.2f})"

        parent_id = (anc_by_id.get(stem) or {}).get("parent_anchor_id")
        entry = {
            "id": stem,
            "path": str(path),
            "width": w,
            "height": h,
            "aspect_ratio": round(ratio, 3),
            "size_kb": round(size_bytes / 1024.0, 1),
            "valid": ok,
            "reason": reason,
            "parent_anchor_id": parent_id,
        }
        checked.append(entry)
        if not ok:
            invalid.append(f"{stem} ({w}x{h}, {size_bytes // 1024} KiB, {reason})")
            invalid_ids.append(stem)
        else:
            hash_snapshot[stem] = {
                "id": stem,
                "path": str(path),
                "sha256": _sha256_file(path),
                "mtime": round(st.st_mtime, 6),
                "mtime_ns": int(st.st_mtime_ns),
                "size_bytes": int(size_bytes),
                "width": w,
                "height": h,
                "parent_anchor_id": parent_id,
            }

    passed = (len(checked) > 0) and (len(missing_ids) == 0) and (len(invalid) == 0)
    docs_dir = project_dir / "docs"
    hashes_path = docs_dir / "anchor_hashes.json"
    hashes_written: Optional[str] = None
    if hash_snapshot:
        _atomic_write_json(
            hashes_path,
            {
                "schema_version": "2.1",
                "engine_version": VERSION,
                "updated_at": _now_iso(),
                "anchors_dir": str(anchors_dir),
                "anchors": hash_snapshot,
            },
        )
        hashes_written = str(hashes_path)

    followup_path: Optional[str] = None
    if passed:
        (docs_dir / "followup_missing_wave1.md").unlink(missing_ok=True)
    else:
        docs_dir.mkdir(parents=True, exist_ok=True)
        is_caviar = detect_is_caviar_topic(spec) if spec else False
        need_ids = list(dict.fromkeys([*missing_ids, *invalid_ids]))
        fu_lines = [
            f"# 补齐 Wave 1 (G0) 缺失/不合格物理锚点（共 {len(need_ids)} 张）",
            "",
            f"请仅补齐以下锚点图（16:9 JPG，目标 `1920x1080`，最低 `>= {min_width}px` 宽），严禁重画已合格文件：",
            "",
        ]
        for idx, aid in enumerate(need_ids, start=1):
            out_file = anchors_dir / f"{aid}.jpg"
            anc = anc_by_id.get(aid)
            fu_lines.append(f"## [{idx:02d}] `{aid}` -> `{out_file}`")
            if anc:
                clean_p = sanitize_prompt(anc["prompt_en"], is_caviar_topic=is_caviar)
                fu_lines.append(f"- 背景：{anc['backdrop']}")
                if anc.get("visual_lock_rules"):
                    fu_lines.append(f"- 锁定：{anc['visual_lock_rules']}")
                if anc.get("parent_anchor_id"):
                    p_aid = anc["parent_anchor_id"]
                    p_file = found_map.get(p_aid, anchors_dir / f"{p_aid}.jpg")
                    fu_lines.append(
                        f"- 父锚一致约束：必须读取 `{p_file}`（`{p_aid}`），主副锚物理厚度/比例/肌理/色相 100% 严格一致，严禁压扁变形。"
                    )
                fu_lines.extend(["```text", clean_p, "```", ""])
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
        "anchor_hashes_file": hashes_written,
        "followup_file": followup_path,
        "files": checked,
    }
    return passed, report


# ---------------------------------------------------------------------------
# Subcommand 1: plan-wave1 (Anchor DAG + Pure v2.1 dispatch_manifest.json)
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

    lines: List[str] = [
        f"# Wave 1 (G0) 物理锚点图（{short_topic} · 共 {len(anchors)} 张）",
        "",
        f"- 输出目录：`{anchors_dir}`（全部 16:9 JPG，目标分辨率 `1920x1080`，最低 `>= 1280px` 宽）。",
        "- **生成顺序与父子血缘约束**：先生成主锚，再基于主锚成品图生成副锚；主副锚的**物理厚度、长宽比例、外壳/织物肌理与色相必须 100% 一致**，严禁压扁变形或偷换材质。",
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
            ]
        )
        if anc.get("parent_anchor_id"):
            p_aid = anc["parent_anchor_id"]
            p_file = anchors_dir / f"{p_aid}.jpg"
            lines.append(
                f"- **父锚依赖 (`{p_aid}`)**: 必须先生成并读取 `{p_file}`，严格锁定主副锚物理厚度/比例/肌理/色相一致，严禁压扁变形。"
            )
        lines.extend(
            [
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
    sub_cnt = sum(1 for a in anchors if a.get("parent_anchor_id"))
    print(f"✅ plan-wave1 | {len(anchors)} anchors ({sub_cnt} derived sub-anchors) | title={dispatch_entry['title']} | brief={brief_path}")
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
            print(
                f"🟢 verify-wave1 PASS | {report['found_count']} anchors valid (16:9, >={report['min_width']}px) | "
                f"hashes={Path(report['anchor_hashes_file']).name if report.get('anchor_hashes_file') else 'N/A'}"
            )
        else:
            print(
                f"🔴 verify-wave1 FAIL | missing={report['missing_ids']} | invalid={report['invalid_files']} | "
                f"followup={report['followup_file']} | fix_hint: dispatch followup_missing_wave1.md",
                file=sys.stderr,
            )
    return 0 if passed else 2


# ---------------------------------------------------------------------------
# Subcommand 3: plan-wave2 (1920x1080 + Strict Anchor Check + Dual-Bind)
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
                f"invalid={report['invalid_files']}, followup={report['followup_file']}) | "
                f"fix_hint: complete Wave 1 anchors then re-run verify-wave1",
                file=sys.stderr,
            )
            return 2

    anchors_dir = project_dir / "assets" / "anchors"
    frames_dir = project_dir / "assets" / "frames"
    docs_dir = project_dir / "docs"
    frames_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    anchor_files = _find_anchor_files(anchors_dir)
    short_topic = extract_short_topic(spec, max_chars=12)
    target_res = str(getattr(args, "resolution", None) or "1920x1080").strip()

    tasks, undefined_errors = _build_wave2_tasks(project_dir, spec, anchor_files)
    if undefined_errors:
        print(
            f"🔴 plan-wave2 FAIL: undefined anchor_refs in spec.json: {', '.join(undefined_errors[:12])} | "
            f"fix_hint: declare missing anchor IDs in spec.anchors or fix shot.anchor_refs via tvc_ops.py spec-patch",
            file=sys.stderr,
        )
        return 2

    if not args.skip_wave1_check:
        missing_anchor_refs: List[str] = []
        for t in tasks:
            for r in t["anchor_refs"]:
                if r.get("exists") == "false":
                    missing_anchor_refs.append(f"{t['task_id']}->{r['id']}")
        if missing_anchor_refs:
            print(
                f"🔴 plan-wave2 FAIL: referenced anchor files missing on disk ({len(missing_anchor_refs)} refs, e.g. "
                f"{', '.join(missing_anchor_refs[:8])}) | fix_hint: run verify-wave1 and generate missing anchors",
                file=sys.stderr,
            )
            return 2

    raw_shard_size = int(args.shard_size)
    if raw_shard_size > 14:
        print(f"⚠️ WARN [plan-wave2]: --shard-size {raw_shard_size} clamped to 14 to avoid cloud timeout.", file=sys.stderr)
    shard_size = max(1, min(14, raw_shard_size))
    shards = _balanced_shards(tasks, shard_size)

    brief_paths: List[str] = []
    dispatches: List[Dict[str, Any]] = []
    for s_idx, shard in enumerate(shards, start=1):
        shard_id = f"G{s_idx}"
        lines: List[str] = [
            f"# Wave 2 ({shard_id}) 分镜出图（{short_topic} · 分片 {s_idx}/{len(shards)} · {len(shard)} 张）",
            "",
            f"- 全部 16:9 JPG，**目标分辨率 `{target_res}`**（最低 `>= 1280px` 宽），按下列路径落盘；先全量出图落盘再写汇总。",
            "- 标注参考锚点文件时必须加载锁死几何与人物；无锚点（空镜）严禁塞入人物主体；严禁文字水印。",
            "- 标注「前序连续参考帧」或「首帧绑定」时，**必须同时读取主锚 + 该参考帧**以严格延续材质厚度与构图。",
            "",
        ]
        for idx, t in enumerate(shard, start=1):
            ref_str = ", ".join(f"`{r['path']}`" for r in t["anchor_refs"]) if t["anchor_refs"] else "无锚点（空镜）"
            lines.extend(
                [
                    f"## [{idx:02d}] `{t['task_id']}` ({t['section_id']})",
                    f"- 路径：`{t['output_abs']}` | 目标：`{target_res}` | 锚点：{ref_str}",
                ]
            )
            if t.get("prior_frame_ref"):
                pr = t["prior_frame_ref"]
                lines.append(
                    f"- **前序连续参考帧（双绑主锚+前序帧）**：`{pr['path']}`（延续 `{pr['id']}` 纹理、厚度与光影）"
                )
            if t.get("start_frame_ref"):
                sf = t["start_frame_ref"]
                lines.append(
                    f"- **首帧绑定（Match Cut 尾帧必读）**：`{sf['path']}`（必须读取本镜首帧 `{sf['id']}` 保持几何与材质一致）"
                )
            lines.extend(
                [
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
    _atomic_write_json(
        manifest_path,
        {
            "schema_version": "2.1",
            "engine_version": VERSION,
            "recommended_model": "Carbon",
            "target_resolution": target_res,
            "total_tasks": len(tasks),
            "shard_size_limit": shard_size,
            "shard_count": len(shards),
            "shard_sizes": [len(s) for s in shards],
            "briefs": brief_paths,
            "dispatches": dispatches,
            "task_deps": {
                t["task_id"]: {
                    "anchor_refs": t["anchor_ref_ids"],
                    "prior_frame_ref": t["prior_frame_ref"]["id"] if t.get("prior_frame_ref") else None,
                    "start_frame_ref": t["start_frame_ref"]["id"] if t.get("start_frame_ref") else None,
                    "output_rel": t["output_rel"],
                }
                for t in tasks
            },
        },
    )
    combined_path = _update_combined_dispatch_manifest(docs_dir, "wave2", dispatches)

    dual_cnt = sum(1 for t in tasks if t.get("prior_frame_ref") or t.get("start_frame_ref"))
    print(
        f"✅ plan-wave2 | {len(tasks)} frames ({target_res}, {dual_cnt} dual-bound) -> "
        f"{len(shards)} shards ({[len(s) for s in shards]}) | manifest={combined_path}"
    )
    return 0


# ---------------------------------------------------------------------------
# Subcommand 4: impact-list (Anchor DAG Cascade Impact Analyzer)
# ---------------------------------------------------------------------------
def cmd_impact_list(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    target_anchor = args.anchor.strip()

    spec_anchors = _collect_spec_anchors(spec)
    anc_by_id = {a["id"]: a for a in spec_anchors}
    if target_anchor not in anc_by_id:
        valid = ", ".join(sorted(anc_by_id.keys())) or "NONE"
        print(
            f"🔴 impact-list FAIL: unknown anchor `{target_anchor}` | valid=[{valid}] | "
            f"fix_hint: pass an anchor ID defined in spec.anchors",
            file=sys.stderr,
        )
        return 2

    # 1. Trace descendant sub-anchors via parent_anchor_id
    affected_sub_anchors: List[str] = []
    affected_anchor_set: Set[str] = {target_anchor}
    changed = True
    while changed:
        changed = False
        for a in spec_anchors:
            aid = a["id"]
            if aid not in affected_anchor_set and a.get("parent_anchor_id") in affected_anchor_set:
                affected_anchor_set.add(aid)
                affected_sub_anchors.append(aid)
                changed = True

    # 2. Load docs/anchor_hashes.json and compare live anchor hash/mtime
    anchors_dir = project_dir / "assets" / "anchors"
    anchor_files = _find_anchor_files(anchors_dir)
    hashes_path = project_dir / "docs" / "anchor_hashes.json"
    recorded_anchors: Dict[str, Any] = {}
    if hashes_path.is_file():
        try:
            recorded_anchors = (json.loads(hashes_path.read_text(encoding="utf-8")) or {}).get("anchors") or {}
        except Exception:
            recorded_anchors = {}

    anchor_state: Dict[str, Dict[str, Any]] = {}
    for aid in [target_anchor, *affected_sub_anchors]:
        p = anchor_files.get(aid)
        rec = recorded_anchors.get(aid) or {}
        cur_sha = _sha256_file(p) if (p and p.is_file()) else None
        cur_mtime_ns = int(p.stat().st_mtime_ns) if (p and p.is_file()) else 0
        rec_sha = rec.get("sha256")
        rec_mtime_ns = int(rec.get("mtime_ns") or 0)
        hash_changed = bool(cur_sha and rec_sha and cur_sha != rec_sha)
        anchor_state[aid] = {
            "exists": bool(p and p.is_file()),
            "hash_changed": hash_changed,
            "current_mtime_ns": cur_mtime_ns,
            "recorded_mtime_ns": rec_mtime_ns,
        }

    # 3. Build downstream task graph & compute impacted closure
    tasks, _ = _build_wave2_tasks(project_dir, spec, anchor_files)
    direct_root_tasks: Set[str] = set()
    direct_sub_tasks: Set[str] = set()
    for t in tasks:
        refs = set(t["anchor_ref_ids"])
        if refs & set(affected_sub_anchors):
            direct_sub_tasks.add(t["task_id"])
        elif target_anchor in refs:
            direct_root_tasks.add(t["task_id"])

    impacted_ids: Set[str] = set(direct_root_tasks | direct_sub_tasks)
    # Propagate through prior_frame_ref & start_frame_ref (_end)
    propagated = True
    dep_on_impacted_frame: Set[str] = set()
    while propagated:
        propagated = False
        for t in tasks:
            tid = t["task_id"]
            pr = t.get("prior_frame_ref")
            sf = t.get("start_frame_ref")
            dep_hit = (pr and pr["id"] in impacted_ids) or (sf and sf["id"] in impacted_ids)
            if dep_hit:
                dep_on_impacted_frame.add(tid)
                if tid not in impacted_ids:
                    impacted_ids.add(tid)
                    propagated = True

    # Layer into Wave 1 (independent parallel) vs Wave 2 (serial dependent on sub-anchor or impacted prior/start frame)
    wave1_parallel: List[str] = []
    wave2_serial: List[str] = []
    stale_on_disk: List[str] = []

    for t in tasks:
        tid = t["task_id"]
        if tid not in impacted_ids:
            continue
        if (tid in direct_sub_tasks) or (tid in dep_on_impacted_frame):
            wave2_serial.append(tid)
        else:
            wave1_parallel.append(tid)

        out_p = Path(t["output_abs"])
        if out_p.is_file():
            frame_mtime_ns = int(out_p.stat().st_mtime_ns)
            for aid in set(t["anchor_ref_ids"]) & affected_anchor_set:
                st = anchor_state.get(aid) or {}
                if st.get("hash_changed") or (st.get("current_mtime_ns", 0) > frame_mtime_ns):
                    stale_on_disk.append(tid)
                    break

    all_impacted_ordered = [*wave1_parallel, *wave2_serial]
    report = {
        "anchor_id": target_anchor,
        "hash_changed": bool((anchor_state.get(target_anchor) or {}).get("hash_changed", False)),
        "anchor_hashes_present": hashes_path.is_file(),
        "affected_sub_anchors": affected_sub_anchors,
        "wave1_parallel": wave1_parallel,
        "wave2_serial": wave2_serial,
        "stale_on_disk": stale_on_disk,
        "total_impacted": len(all_impacted_ordered),
        "anchor_state": anchor_state,
    }

    if getattr(args, "format", "compact") == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        sub_s = ",".join(affected_sub_anchors) or "none"
        w1_s = ",".join(wave1_parallel) or "none"
        w2_s = ",".join(wave2_serial) or "none"
        stale_s = ",".join(stale_on_disk) or "none"
        print(
            f"impact-list({target_anchor}) | total={len(all_impacted_ordered)} | "
            f"sub_anchors={sub_s} | hash_changed={report['hash_changed']}"
        )
        print(f"  Wave 1 (无依赖并行, {len(wave1_parallel)}): {w1_s}")
        print(f"  Wave 2 (依赖新锚/前序帧串行, {len(wave2_serial)}): {w2_s}")
        if stale_on_disk:
            print(f"  STALE_ON_DISK ({len(stale_on_disk)}): {stale_s}")
        if all_impacted_ordered:
            print(
                f"  next: python3 {ENGINE_DIR / 'tvc_visual_bundler.py'} repair-brief "
                f"--project-dir \"{project_dir}\" --spec \"{spec_path}\" --shots {','.join(all_impacted_ordered)} --bind-prev"
            )
    return 0


# ---------------------------------------------------------------------------
# Subcommand 5: repair-brief (Slim Targeted Repair Brief Generator)
# ---------------------------------------------------------------------------
def cmd_repair_brief(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    raw_tokens = [tok.strip() for tok in re.split(r"[,;\s]+", str(args.shots or "")) if tok.strip()]
    if not raw_tokens:
        print("🔴 repair-brief FAIL: --shots is empty | fix_hint: pass e.g. --shots S12,S22", file=sys.stderr)
        return 2

    anchors_dir = project_dir / "assets" / "anchors"
    anchor_files = _find_anchor_files(anchors_dir)
    spec_anchors = _collect_spec_anchors(spec)
    anc_by_id = {a["id"]: a for a in spec_anchors}
    primary_prop_id = next((a["id"] for a in spec_anchors if a["role"] == "prop_anchor"), "ANCHOR_PROP_01")

    tasks, _ = _build_wave2_tasks(project_dir, spec, anchor_files)
    by_tid: Dict[str, Dict[str, Any]] = {}
    by_sid: Dict[str, Dict[str, Any]] = {}
    for idx_t, t in enumerate(tasks):
        t["_idx"] = idx_t
        by_tid[t["task_id"]] = t
        if t["shot_id"] not in by_sid:
            by_sid[t["shot_id"]] = t

    selected: List[Dict[str, Any]] = []
    missing_shots: List[str] = []
    seen_tids: Set[str] = set()
    for tok in raw_tokens:
        t = by_tid.get(tok) or by_sid.get(tok)
        if not t:
            missing_shots.append(tok)
            continue
        if t["task_id"] not in seen_tids:
            seen_tids.add(t["task_id"])
            selected.append(t)

    if missing_shots:
        print(
            f"🔴 repair-brief FAIL: unknown shot(s) in spec.json: {', '.join(missing_shots)} | "
            f"fix_hint: verify shot IDs via tvc_ops.py inspect-timeline",
            file=sys.stderr,
        )
        return 2

    target_res = str(getattr(args, "resolution", None) or "1920x1080").strip()
    bind_prev = bool(args.bind_prev)
    short_topic = extract_short_topic(spec, max_chars=12)

    docs_dir = project_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    tag = "_".join(t["task_id"] for t in selected[:4])
    if len(selected) > 4:
        tag += f"_plus{len(selected) - 4}"
    out_path = Path(args.out).resolve() if args.out else (docs_dir / f"repair_brief_{tag}.md")

    lines: List[str] = [
        f"# 定向返修 Brief（{short_topic} · 共 {len(selected)} 张 · {target_res}）",
        "",
        f"- 仅重绘以下 **{len(selected)} 张** 分镜（16:9 JPG，目标 `{target_res}`），严禁改动其他已合格文件。",
        "- 强制同时读取所列**主锚 + 新父锚/副锚 + 前序帧**，严格对齐物理厚度/肌理/光影；严禁文字水印。",
        "",
    ]

    for idx, t in enumerate(selected, start=1):
        # Collect main anchor + referenced anchors + any parent anchors in DAG
        ordered_aids: List[str] = []
        for aid in t["anchor_ref_ids"]:
            p_aid = (anc_by_id.get(aid) or {}).get("parent_anchor_id")
            if p_aid and p_aid not in ordered_aids:
                ordered_aids.append(p_aid)
            if aid not in ordered_aids:
                ordered_aids.append(aid)
        if not ordered_aids and primary_prop_id in anc_by_id and not t["task_id"].startswith("COVER"):
            pass  # Truly anchorless empty shot: keep empty
        elif ordered_aids and primary_prop_id in anc_by_id and primary_prop_id not in ordered_aids:
            # Inject main prop anchor alongside derived sub-anchors if any non-char anchor is present
            if any("CHAR" not in a.upper() for a in ordered_aids):
                ordered_aids.insert(0, primary_prop_id)

        ref_paths = [
            f"`{anchor_files.get(aid, (anchors_dir / f'{aid}.jpg').resolve())}`"
            for aid in ordered_aids
        ]
        ref_str = ", ".join(ref_paths) if ref_paths else "无锚点（空镜）"

        # Determine prior frame if --bind-prev or explicit/auto prior_frame_ref
        prev_binding = t.get("prior_frame_ref")
        if bind_prev and not prev_binding and not t.get("start_frame_ref"):
            cur_idx = int(t["_idx"])
            for j in range(cur_idx - 1, -1, -1):
                cand = tasks[j]
                if cand["section_id"] != "COVER" and not cand["task_id"].endswith("_end"):
                    prev_binding = {"id": cand["task_id"], "path": cand["output_abs"], "mode": "bind_prev"}
                    break

        lines.extend(
            [
                f"## [{idx:02d}] `{t['task_id']}` ({t['section_id']})",
                f"- 路径：`{t['output_abs']}` | 目标：`{target_res}`",
                f"- 主/父锚点：{ref_str}",
            ]
        )
        if prev_binding:
            lines.append(
                f"- 前序参考帧：`{prev_binding['path']}`（对齐 `{prev_binding['id']}` 纹理厚度与空间光影）"
            )
        if t.get("start_frame_ref"):
            sf = t["start_frame_ref"]
            lines.append(f"- 首帧绑定：`{sf['path']}`（Match Cut 尾帧必读 `{sf['id']}`）")
        lines.extend(
            [
                f"- 意图：{t['visual_note']}",
                "```text",
                t["prompt_en"],
                "```",
                "",
            ]
        )

    lines.extend([f"确认上述全部 {len(selected)} 张返修图已非空覆盖落盘后，最后一行仅输出：", "", "DONE"])
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    dispatch_entry = {
        "stage": "repair",
        "dir": str(project_dir),
        "brief_path": str(out_path),
        "title": _make_v21_title(spec, "定向返修"),
        "model": "Carbon",
        "task_type": "code",
        "timeout_min": 20,
        "task_ids": [t["task_id"] for t in selected],
    }
    _update_combined_dispatch_manifest(docs_dir, "repair", [dispatch_entry])

    result = {
        "brief_path": str(out_path),
        "shots": [t["task_id"] for t in selected],
        "bind_prev": bind_prev,
        "target_resolution": target_res,
        "dispatch": dispatch_entry,
    }
    if getattr(args, "format", "compact") == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"✅ repair-brief | {len(selected)} shots ({','.join(result['shots'])}) | "
            f"bind_prev={bind_prev} | brief={out_path}"
        )
    return 0


# ---------------------------------------------------------------------------
# Subcommand 6: fallback-repair (reuse-match-frame, crop-edge, resync-one-cue)
# ---------------------------------------------------------------------------
def cmd_reuse_match_frame(args: argparse.Namespace) -> int:
    src = Path(args.src).resolve()
    dst = Path(args.dst).resolve()
    if not src.is_file():
        print(f"🔴 reuse-match-frame FAIL: source image not found: {src} | fix_hint: check --src path", file=sys.stderr)
        return 2
    if src == dst:
        print(f"🔴 reuse-match-frame FAIL: --src and --dst resolve to the same file: {src}", file=sys.stderr)
        return 2
    if dst.exists() and not args.force:
        print(f"🔴 reuse-match-frame FAIL: destination already exists (use --force to overwrite): {dst}", file=sys.stderr)
        return 2
    w, h = read_image_dims_stdlib(src)
    if w <= 0 or h <= 0:
        print(f"🔴 reuse-match-frame FAIL: invalid source image ({w}x{h}): {src}", file=sys.stderr)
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
        print(f"🔴 crop-edge FAIL: source image not found: {src} | fix_hint: check --src path", file=sys.stderr)
        return 2
    if not (0.0 < pct <= 0.25):
        print(f"🔴 crop-edge FAIL: --crop-pct must be in (0.0, 0.25], got {pct}", file=sys.stderr)
        return 2

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = dst.with_name(f".{dst.stem}.crop_tmp{dst.suffix or '.jpg'}")
    keep = 1.0 - 2.0 * pct
    vf = f"crop=iw*{keep:.6f}:ih*{keep:.6f}:iw*{pct:.6f}:ih*{pct:.6f},scale=1920:1080:flags=lanczos"
    try:
        proc = subprocess.run(
            [FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vf", vf, "-frames:v", "1", "-q:v", "2", str(tmp_out)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if proc.returncode != 0 or not tmp_out.is_file():
            err_s = _truncate_stderr(proc.stderr)
            print(
                f"🔴 crop-edge FAIL: ffmpeg exit {proc.returncode} ({err_s}) | fix_hint: verify image integrity with tvc_ops.py check-frames",
                file=sys.stderr,
            )
            return 2
        tmp_out.replace(dst)
    finally:
        tmp_out.unlink(missing_ok=True)

    w, h = read_image_dims_stdlib(dst)
    print(f"✅ Cropped {pct*100:.1f}% off each edge -> {w}x{h} ({dst})")
    return 0


def _clear_vo_norm_cache_entry(vo_raw_dir: Path, cue_id: str) -> bool:
    cache_path = vo_raw_dir / ".vo_norm_cache.json"
    if not cache_path.is_file():
        return False
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and cue_id in data:
            del data[cue_id]
            _atomic_write_json(cache_path, data)
            return True
    except Exception:
        pass
    return False


def cmd_resync_one_cue(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir)
    cue_id = args.cue.strip()
    new_vo_dir = project_dir / "redub_kit" / "new_vo"
    vo_raw_dir = project_dir / "assets" / "vo_raw"
    new_vo_wav = new_vo_dir / f"{cue_id}.wav"
    raw_vo_wav = vo_raw_dir / f"{cue_id}.wav"

    if args.audio:
        src_audio = Path(args.audio).resolve()
        if not src_audio.is_file():
            print(
                f"🔴 resync-one-cue FAIL: replacement audio file not found: {src_audio} | fix_hint: check --audio path",
                file=sys.stderr,
            )
            return 2
        from engine.tvc_vo_timeline import normalize_and_trim_wav  # noqa: E402

        new_vo_dir.mkdir(parents=True, exist_ok=True)
        vo_raw_dir.mkdir(parents=True, exist_ok=True)
        # Primary write to redub_kit/new_vo/{cue_id}.wav so sync-timeline & audit-wavs NEVER revert to old WAV!
        new_dur = normalize_and_trim_wav(src_audio, new_vo_wav)
        if new_vo_wav.resolve() != raw_vo_wav.resolve():
            shutil.copy2(new_vo_wav, raw_vo_wav)
        cleared = _clear_vo_norm_cache_entry(vo_raw_dir, cue_id)
        print(
            f"✅ Installed single replacement cue {cue_id} ({new_dur:.3f}s) -> {new_vo_wav} "
            f"(synced to {raw_vo_wav.name}, cache_cleared={cleared})"
        )
    else:
        cleared = _clear_vo_norm_cache_entry(vo_raw_dir, cue_id)
        print(f"ℹ️  Single-cue surgical resync for `{cue_id}` (primary: {new_vo_wav}, cache_cleared={cleared}):")

    if getattr(args, "apply", False):
        from engine import tvc_vo_timeline  # noqa: E402

        rc = tvc_vo_timeline.main(["sync-timeline", "--spec", str(spec_path), "--project-dir", str(project_dir)])
        if rc != 0:
            print(
                f"🔴 resync-one-cue --apply FAIL: sync-timeline exited {rc} | "
                f"fix_hint: inspect cue duration/bounds before re-running audio master",
                file=sys.stderr,
            )
            return rc
        print(f"✅ resync-one-cue --apply complete for `{cue_id}` (timeline & SRT re-aligned).")
        print(f"  Next: python3 {ENGINE_DIR / 'tvc_audio_master.py'} --project-dir \"{project_dir}\" --spec \"{spec_path}\"")
        return 0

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
        description=f"Luxury Parody TVC Studio v{VERSION} — Two-Wave Visual Asset Bundler (Anchor DAG & Cascade Repair).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_w1 = sub.add_parser("plan-wave1", help="Generate Wave 1 G0 brief (parent->sub-anchor rules) + v2.1 dispatch_manifest.json.")
    p_w1.add_argument("--spec", required=True)
    p_w1.add_argument("--project-dir", required=True)
    p_w1.set_defaults(func=cmd_plan_wave1)

    p_v1 = sub.add_parser("verify-wave1", help="Verify assets/anchors/* (16:9, >=1280px) & write docs/anchor_hashes.json.")
    p_v1.add_argument("--project-dir", required=True)
    p_v1.add_argument("--spec", default=None)
    p_v1.add_argument("--min-width", type=int, default=1280)
    p_v1.add_argument("--format", choices=("compact", "json"), default="compact")
    p_v1.set_defaults(func=cmd_verify_wave1)

    p_w2 = sub.add_parser("plan-wave2", help="Partition shots into <=14 balanced shards (1920x1080, dual-binding).")
    p_w2.add_argument("--spec", required=True)
    p_w2.add_argument("--project-dir", required=True)
    p_w2.add_argument("--shard-size", type=int, default=14)
    p_w2.add_argument("--resolution", default="1920x1080", help="Target frame resolution declared in Wave 2 briefs.")
    p_w2.add_argument("--skip-wave1-check", action="store_true")
    p_w2.set_defaults(func=cmd_plan_wave2)

    p_imp = sub.add_parser("impact-list", help="List Wave 1 (parallel) & Wave 2 (serial) frames impacted by an anchor change.")
    p_imp.add_argument("--anchor", required=True, help="Anchor ID to trace (e.g. ANCHOR_PROP_01).")
    p_imp.add_argument("--project-dir", required=True)
    p_imp.add_argument("--spec", default=None)
    p_imp.add_argument("--format", choices=("compact", "json"), default="compact")
    p_imp.set_defaults(func=cmd_impact_list)

    p_rep = sub.add_parser("repair-brief", help="Generate slim targeted repair brief for specified shots.")
    p_rep.add_argument("--project-dir", required=True)
    p_rep.add_argument("--spec", default=None)
    p_rep.add_argument("--shots", required=True, help="Comma-separated shot/task IDs (e.g. S12,S22).")
    p_rep.add_argument("--bind-prev", action="store_true", help="Bind previous shot's rendered frame for continuity.")
    p_rep.add_argument("--out", default=None, help="Optional output markdown path.")
    p_rep.add_argument("--resolution", default="1920x1080")
    p_rep.add_argument("--format", choices=("compact", "json"), default="compact")
    p_rep.set_defaults(func=cmd_repair_brief)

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
    p_resync.add_argument("--apply", action="store_true", help="Immediately re-align timeline via sync-timeline after installing WAV.")
    p_resync.set_defaults(func=cmd_resync_one_cue)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        print(f"🔴 tvc_visual_bundler FAIL: {exc} | fix_hint: verify --project-dir / --spec paths", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"🔴 tvc_visual_bundler FAIL: invalid JSON ({exc}) | fix_hint: fix malformed spec/manifest JSON", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as exc:
        err_s = _truncate_stderr(getattr(exc, "stderr", "") or str(exc))
        print(f"🔴 tvc_visual_bundler FAIL: subprocess exit {exc.returncode} ({err_s}) | fix_hint: check ffmpeg/media file", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"🔴 tvc_visual_bundler FAIL: {type(exc).__name__}: {exc} | fix_hint: re-run with valid inputs", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
