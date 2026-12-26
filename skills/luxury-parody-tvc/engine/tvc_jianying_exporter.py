#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC v2.0 — Pure-Stdlib JianYing Pro 7-Track Draft, Dual SRT, Dynamic QA Storyboard & Bilibili Copy Exporter

Capabilities (100% Python 3 Standard Library; calls ffprobe only for optional .mp4 video clips):
  1. Re-syncs millisecond-accurate `03_director_narration.srt` (Track A) & `04_luxury_slogan_cards.srt` (Track B)
     with strict 0ms intra-track and cross-track overlap assertions.
  2. Refreshes `01_director_storyboard.md` with REAL dynamic threshold QA badges (`🟢 PASS` / `🔴 FAIL`)
     across all 8 broadcast redlines (NEVER hardcoded PASS!).
  3. Generates bespoke sprocket-free transition PNG into `<draft>/resources/transition_<preset>.png`
     for all 7 v2.0 transition presets.
  4. Exports standard JianYing Pro 7-track editable draft (`draft_content.json` + `draft_meta_info.json`):
     V1 main video/images + transitions, V2 match-cut end-frame dissolve, T1 director subtitles,
     T2 luxury slogan cards, A1/A2 VO WAVs, A3 muted `master_14lufs.wav` preview bus — with full readback QA.
  5. Generates timestamped Bilibili release copy `<YYYY-MM-DD>-<outer_title>-B站发布文案.md`
     with exact `MM:SS` chapter jump timestamps computed directly from `timeline_25fps.json`.
  6. `--with-remotion` defaults to `False` (ZERO dead `remotion-studio/` folder created by default).
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import uuid
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR.parent))

from engine import (  # noqa: E402
    ARCHETYPE_PROFILES,
    DEFAULT_MAX_DURATION_SEC,
    DEFAULT_MIN_DURATION_SEC,
    FFPROBE_BIN as FFPROBE,
    LEGACY_TRANSITION_MAP,
    TRANSITION_PALETTES as TRANSITION_PRESETS,
    VERSION,
    format_luxury_card_text as _ssot_format_luxury_card_text,
    resolve_duration_bounds as _ssot_resolve_duration_bounds,
    resolve_transition_style as _ssot_resolve_transition_style,
)

try:
    from engine import canonical_output_stem  # noqa: E402
except ImportError:
    def canonical_output_stem(project_dir: str | Path, outer_title: str) -> Tuple[str, str]:
        p = Path(project_dir).resolve()
        date_prefix = datetime.date.today().strftime("%Y-%m-%d")
        for part in reversed(p.parts):
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", part):
                date_prefix = part
                break
        cleaned = re.sub(r'[？?！!《》"\'\\/:*?<>|\r\n]+', "", str(outer_title or "").strip()).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        return date_prefix, (cleaned or "luxury_tvc")

MICROSECONDS_PER_SEC = 1_000_000
ARCHETYPE_LABELS: Dict[str, str] = {k: str(v["label"]) for k, v in ARCHETYPE_PROFILES.items()}
TRANS_PNG_CACHE_DIR = Path("/tmp/luxury_tvc_trans_cache")


# ==============================================================================
# Core Utilities & Safe File Helpers
# ==============================================================================

def gen_uid() -> str:
    return str(uuid.uuid4()).upper()


def sec_to_us(seconds: float) -> int:
    return int(round(float(seconds) * MICROSECONDS_PER_SEC))


def sec_to_ms(seconds: float) -> int:
    return int(round(float(seconds) * 1000.0))


def sanitize_filename(name: str) -> str:
    _, clean = canonical_output_stem(Path("."), str(name or ""))
    return clean or "luxury_tvc"


def safe_copy_file(src: Path, dst: Path) -> bool:
    """Copy src -> dst safely with inode / resolve identity guard so symlinks never crash."""
    if not src.is_file():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        try:
            if src.resolve() == dst.resolve() or os.path.samefile(src, dst):
                return True
        except OSError:
            pass
    shutil.copy2(src, dst)
    return True


def probe_media_duration_sec(path: Path) -> float:
    out = subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def ms_to_srt_ts(total_ms: int) -> str:
    if total_ms < 0:
        raise ValueError(f"Negative SRT timestamp: {total_ms}ms")
    hrs, rem = divmod(total_ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def frames_to_mmss(frames: int, fps: int = 25) -> str:
    total_sec = int(round(frames / float(fps)))
    mins, secs = divmod(max(0, total_sec), 60)
    return f"{mins:02d}:{secs:02d}"


def frames_to_mmss_cs(frames: int, fps: int = 25) -> str:
    total_cs = int(round((frames * 100) / max(1, fps)))
    mins, rem_cs = divmod(total_cs, 6000)
    secs, cs = divmod(rem_cs, 100)
    return f"{mins:02d}:{secs:02d}.{cs:02d}"


def frames_to_smpte(frames: int, fps: int = 25) -> str:
    total_sec, ff = divmod(max(0, frames), max(1, fps))
    hrs, rem = divmod(total_sec, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}:{ff:02d}"


def format_luxury_card_text(raw_text: str, archetype: str = "") -> str:
    """Delegate luxury slogan card formatting to SSOT `engine.format_luxury_card_text`."""
    return _ssot_format_luxury_card_text(raw_text, archetype=archetype)


def hex_to_rgb_ints(hex_color: str, fallback: Tuple[int, int, int] = (212, 136, 58)) -> Tuple[int, int, int]:
    h = (hex_color or "").lstrip("#")
    if len(h) != 6:
        return fallback
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return fallback


def hex_to_rgb_floats(hex_color: str) -> List[float]:
    r, g, b = hex_to_rgb_ints(hex_color, (255, 255, 255))
    return [round(r / 255.0, 4), round(g / 255.0, 4), round(b / 255.0, 4)]


def resolve_transition_style(timeline: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
    return _ssot_resolve_transition_style(spec=spec, timeline=timeline)


def resolve_duration_bounds(
    timeline: Dict[str, Any],
    spec: Dict[str, Any],
    cli_min: Optional[float],
    cli_max: Optional[float],
) -> Tuple[float, float]:
    return _ssot_resolve_duration_bounds(spec=spec, timeline=timeline, cli_min=cli_min, cli_max=cli_max)


def discover_spec_file(project_dir: Path, explicit_spec: Optional[str]) -> Tuple[Optional[Path], Dict[str, Any]]:
    if explicit_spec:
        p = Path(explicit_spec)
        p = p.resolve() if p.is_absolute() else (project_dir / p).resolve()
        if p.is_file():
            return p, json.loads(p.read_text(encoding="utf-8"))
        raise FileNotFoundError(f"Spec file not found: {p}")

    for pattern in ("*tvc_spec*.json", "*spec*.json"):
        matches = sorted(project_dir.glob(pattern))
        if matches:
            return matches[0].resolve(), json.loads(matches[0].read_text(encoding="utf-8"))
    return None, {}


# ==============================================================================
# Bespoke Sprocket-Free Transition PNG Generator (Pure Stdlib)
# ==============================================================================

def write_transition_png(
    out_path: Path,
    preset: str,
    primary_hex: str,
    secondary_hex: str,
    flash_hex: str,
    width: int = 480,
    height: int = 270,
) -> Path:
    """
    Generate a clean 480x270 sprocket-free optical transition PNG (`transition_<preset>.png`)
    using zlib(level=1) + /tmp cache (20x faster than uncached 1080p zlib(6)).
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cache_key = f"{preset}_{primary_hex.lstrip('#')}_{secondary_hex.lstrip('#')}_{flash_hex.lstrip('#')}_{width}x{height}.png"
    cache_file = TRANS_PNG_CACHE_DIR / cache_key
    if cache_file.is_file() and cache_file.stat().st_size > 200:
        shutil.copy2(cache_file, out_path)
        return out_path

    p_rgb = hex_to_rgb_ints(primary_hex, (212, 136, 58))
    s_rgb = hex_to_rgb_ints(secondary_hex, (42, 38, 34))
    f_rgb = hex_to_rgb_ints(flash_hex, (240, 240, 240))

    raw_rows: List[bytes] = []
    block_w = 8
    for y in range(height):
        yn = (y / max(1, height - 1)) * 2.0 - 1.0
        row = bytearray(1 + width * 3)
        row[0] = 0
        for x0 in range(0, width, block_w):
            xn = ((x0 + block_w * 0.5) / max(1, width)) * 2.0 - 1.0
            dist = math.sqrt((xn * 1.15) ** 2 + yn ** 2)

            if preset == "noir_jcut":
                glow = max(0.0, 1.0 - dist * 0.85) ** 1.8
                horizon = math.exp(-abs(yn) * 28.0) * max(0.0, 1.0 - abs(xn) * 0.7)
                w_p, w_s, w_f = glow * 0.45, 0.35 + (1.0 - glow) * 0.25, horizon * 0.78
            elif preset == "horology_iris":
                ring = math.exp(-((dist - 0.52) / 0.14) ** 2)
                core = max(0.0, 1.0 - dist * 2.4) ** 2.2
                w_p, w_s, w_f = ring * 0.88 + max(0.0, 0.4 - dist * 0.3), max(0.15, 0.6 - dist * 0.3), core * 0.82
            elif preset == "astrolabe_ink":
                bloom = max(0.0, 1.0 - dist * 0.92) ** 1.5
                rings = max(math.exp(-((dist - 0.38) / 0.03) ** 2), math.exp(-((dist - 0.68) / 0.03) ** 2))
                w_p, w_s, w_f = bloom * 0.55, 0.25 + rings * 0.65, rings * 0.55
            elif preset == "liquid_refraction":
                ripple = 0.5 + 0.5 * math.cos(dist * 18.0)
                diag = math.exp(-abs(xn * 0.65 - yn) * 3.5)
                w_p, w_s, w_f = 0.35 + 0.40 * ripple * max(0.0, 1.0 - dist * 0.6), diag * 0.55, diag * ripple * 0.68
            elif preset == "brushed_blade":
                band = math.exp(-abs(xn * 0.72 - yn) * 5.2)
                edge = math.exp(-abs(xn * 0.72 - yn) * 22.0)
                w_p, w_s, w_f = 0.28 + band * 0.42, band * 0.55, edge * 0.92
            elif preset == "lacquer_seal":
                vig = max(0.0, 1.0 - dist * 0.78) ** 1.4
                frame_border = 1.0 if (0.76 < max(abs(xn), abs(yn)) < 0.79) else 0.0
                w_p, w_s, w_f = vig * 0.78, 0.35, frame_border * 0.72
            else:
                soft = max(0.0, 1.0 - dist * 0.8) ** 1.6
                w_p, w_s, w_f = soft * 0.40, 0.30, soft * 0.22

            r = min(255, max(0, int(p_rgb[0] * w_p + s_rgb[0] * w_s + f_rgb[0] * w_f)))
            g = min(255, max(0, int(p_rgb[1] * w_p + s_rgb[1] * w_s + f_rgb[1] * w_f)))
            b = min(255, max(0, int(p_rgb[2] * w_p + s_rgb[2] * w_s + f_rgb[2] * w_f)))
            px = bytes((r, g, b))
            span = min(block_w, width - x0)
            st_i = 1 + x0 * 3
            row[st_i : st_i + span * 3] = px * span
        raw_rows.append(bytes(row))

    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    compressed = zlib.compress(b"".join(raw_rows), level=1)
    png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", compressed) + _chunk(b"IEND", b"")
    out_path.write_bytes(png_bytes)
    try:
        TRANS_PNG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(png_bytes)
    except OSError:
        pass
    return out_path


# ==============================================================================
# Part 1: Dual SRT Sync & Dynamic-Threshold QA Storyboard
# ==============================================================================

def extract_dual_srt_cues(timeline: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    a_cues: List[Dict[str, Any]] = []
    b_cues: List[Dict[str, Any]] = []
    archetype = str(timeline.get("archetype") or "")
    for ev in timeline.get("events", []):
        if ev.get("event_type") != "shot":
            continue
        sid = str(ev["shot_id"])
        shot_st, shot_en = float(ev["start_sec"]), float(ev["end_sec"])

        for sub in ev.get("director_subtitles") or []:
            s_ms = sec_to_ms(shot_st + float(sub["offset_start_sec"]))
            e_ms = sec_to_ms(min(shot_en, shot_st + float(sub["offset_end_sec"])))
            txt = str(sub.get("text", "")).strip()
            if txt and e_ms > s_ms:
                a_cues.append({"shot_id": sid, "start_ms": s_ms, "end_ms": e_ms, "start_us": s_ms * 1000, "duration_us": (e_ms - s_ms) * 1000, "text": txt})

        lux = ev.get("luxury_card_cue")
        if isinstance(lux, dict) and str(lux.get("text", "")).strip():
            s_ms = sec_to_ms(shot_st + float(lux["offset_start_sec"]))
            e_ms = sec_to_ms(min(shot_en, shot_st + float(lux["offset_end_sec"])))
            fmt = format_luxury_card_text(str(lux["text"]), archetype=archetype)
            if fmt and e_ms > s_ms:
                b_cues.append({
                    "shot_id": sid, "start_ms": s_ms, "end_ms": e_ms,
                    "start_us": s_ms * 1000, "duration_us": (e_ms - s_ms) * 1000,
                    "text": fmt, "suppress_visual_overlay": bool(lux.get("suppress_visual_overlay", False)),
                })
    return a_cues, b_cues


def validate_srt_mutual_exclusion(a_cues: List[Dict[str, Any]], b_cues: List[Dict[str, Any]]) -> Dict[str, Any]:
    for label, cues in (("A轨(03_director_narration.srt)", a_cues), ("B轨(04_luxury_slogan_cards.srt)", b_cues)):
        for idx, c in enumerate(cues):
            if c["end_ms"] <= c["start_ms"]:
                raise ValueError(f"{label} #{idx+1} 非正时长: {c}")
            if idx > 0 and cues[idx - 1]["end_ms"] > c["start_ms"]:
                raise ValueError(f"{label} 内部重叠: #{idx}({cues[idx-1]['end_ms']}ms) > #{idx+1}({c['start_ms']}ms)")

    min_gap = 10**9
    for ca in a_cues:
        for cb in b_cues:
            ov = min(ca["end_ms"], cb["end_ms"]) - max(ca["start_ms"], cb["start_ms"])
            if ov > 0:
                raise ValueError(f"A/B 双轨 SRT 冲突 {ov}ms: A[{ca['shot_id']}] <-> B[{cb['shot_id']}]")
            min_gap = min(min_gap, -ov)

    return {"a_count": len(a_cues), "b_count": len(b_cues), "overlap_ms": 0, "min_cross_gap_ms": min_gap if min_gap < 10**9 else 0}


def render_srt(cues: List[Dict[str, Any]]) -> str:
    blocks = [f"{i}\n{ms_to_srt_ts(c['start_ms'])} --> {ms_to_srt_ts(c['end_ms'])}\n{c['text']}" for i, c in enumerate(cues, 1)]
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def collect_sections_meta(timeline: Dict[str, Any], spec: Dict[str, Any]) -> Tuple[List[str], Dict[str, List[Dict[str, Any]]], Dict[str, Dict[str, Any]]]:
    fps = int(timeline.get("fps", 25))
    shots = [e for e in timeline.get("events", []) if e.get("event_type") == "shot"]
    order: List[str] = []
    by_sec: Dict[str, List[Dict[str, Any]]] = {}
    for s in shots:
        sid = str(s.get("section_id") or "ACT_1")
        if sid not in by_sec:
            by_sec[sid] = []
            order.append(sid)
        by_sec[sid].append(s)

    spec_sec_map: Dict[str, Dict[str, Any]] = {}
    if isinstance(spec.get("cold_open"), dict):
        spec_sec_map["COLD_OPEN"] = spec["cold_open"]
    for act in spec.get("acts") or []:
        spec_sec_map[str(act["act_id"])] = act

    meta: Dict[str, Dict[str, Any]] = {}
    for sec_id in order:
        sec_shots = by_sec[sec_id]
        sf = int(sec_shots[0]["start_frame"])
        s_obj = spec_sec_map.get(sec_id, {})
        default_title = "序幕：黄金冷开场破题" if sec_id == "COLD_OPEN" else sec_id
        title = str(sec_shots[0].get("section_title") or s_obj.get("act_title") or default_title)
        meta[sec_id] = {
            "title": title,
            "bgm_cue": str(sec_shots[0].get("bgm_cue") or s_obj.get("bgm_cue") or ""),
            "rhetoric": s_obj.get("rhetoric_formulas") or [],
            "bili_ts": frames_to_mmss(sf, fps),
            "start_frame": sf,
            "end_frame": int(sec_shots[-1]["end_frame"]),
        }
    return order, by_sec, meta


def badge(ok: bool) -> str:
    return "🟢 PASS" if ok else "🔴 FAIL"


def build_calibrated_storyboard_md(
    timeline: Dict[str, Any],
    spec: Dict[str, Any],
    srt_check: Dict[str, Any],
    min_dur: float,
    max_dur: float,
) -> Tuple[str, Dict[str, bool]]:
    """Build calibrated `01_director_storyboard.md` with REAL dynamic threshold QA badges."""
    fps = int(timeline.get("fps", 25))
    total_frames = int(timeline["total_frames"])
    total_sec = float(timeline["total_duration_sec"])
    mmss_total = frames_to_mmss_cs(total_frames, fps)
    t_style = resolve_transition_style(timeline, spec)

    events = timeline.get("events", [])
    shots = [e for e in events if e.get("event_type") == "shot"]
    shutters = {str(e.get("after_section")): e for e in events if e.get("event_type") == "shutter"}
    order, by_sec, sec_meta = collect_sections_meta(timeline, spec)

    spec_shots_map: Dict[str, Dict[str, Any]] = {}
    if isinstance(spec.get("cold_open"), dict):
        for s in spec["cold_open"].get("shots") or []:
            spec_shots_map[str(s["shot_id"])] = s
    for act in spec.get("acts") or []:
        for s in act.get("shots") or []:
            spec_shots_map[str(s["shot_id"])] = s

    dir_dur = lux_dur = sil_dur = 0.0
    match_cut_ids: List[str] = []
    for s in shots:
        if s.get("end_image_rel"):
            match_cut_ids.append(str(s["shot_id"]))
        dur = float(s["duration_sec"])
        mode = str(s.get("mode", "director"))
        if mode == "director":
            dir_dur += dur
        elif mode == "luxury":
            lux_dur += dur
        elif mode == "hybrid":
            b_off = float(s.get("b_start_offset_sec") or 0.0)
            dir_dur += b_off
            lux_dur += max(0.0, dur - b_off)
        else:
            sil_dur += dur

    overall_asl = sum(float(s["duration_sec"]) for s in shots) / max(1, len(shots))
    # L439 fix: exclude montage-act shots (`is_montage_act: true`) from the >=1.50s regular-shot gate
    regular_shots = [s for s in shots if not bool(s.get("is_montage_act", False))] or shots
    min_shot = min(regular_shots, key=lambda x: float(x["duration_sec"])) if regular_shots else {"duration_sec": 0.0, "shot_id": "-"}
    min_shot_dur, min_shot_id = float(min_shot["duration_sec"]), str(min_shot["shot_id"])
    dir_pct = (dir_dur / max(total_sec, 0.001)) * 100.0
    lux_pct = (lux_dur / max(total_sec, 0.001)) * 100.0

    s01 = by_sec["COLD_OPEN"][0] if by_sec.get("COLD_OPEN") else shots[0]
    s01_dur = float(s01["duration_sec"])
    s01_frames = int(s01["duration_frames"])
    s01_vo_a = float(s01.get("dur_a_sec") or 0.0)

    # REAL dynamic QA evaluation across all 8 redlines (ZERO hardcoded PASS!)
    qa_flags = {
        "cold_open": s01_dur <= 4.20,
        "total_duration": min_dur <= total_sec <= max_dur,
        "shot_count": 32 <= len(shots) <= 45,
        "asl": overall_asl <= 6.00,
        "min_shot": min_shot_dur >= 1.50,
        "b_ratio": 10.0 <= lux_pct <= 35.0,
        "match_cut": len(match_cut_ids) >= 1,
        "srt_overlap": int(srt_check.get("overlap_ms", 0)) == 0,
    }

    titles = timeline.get("titles") or spec.get("titles") or {}
    outer_title = str(titles.get("outer_title") or timeline.get("project_slug") or "Luxury Parody TVC")
    inner_title = str(titles.get("inner_title") or outer_title)
    humble = timeline.get("humble_item") or spec.get("humble_item") or {}
    brand_vi = timeline.get("brand_vi") or spec.get("brand_vi") or {}
    archetype = str(timeline.get("archetype") or spec.get("archetype") or "atelier_sculpture_design")
    arch_label = str(timeline.get("archetype_label") or ARCHETYPE_LABELS.get(archetype, archetype))
    mc_desc = f"{len(match_cut_ids)} 处 ({', '.join(match_cut_ids)})" if match_cut_ids else "0 处"
    srt_desc = f"{srt_check['overlap_ms']}ms 重叠 ({srt_check['a_count']}条A轨 vs {srt_check['b_count']}条B轨, 最小间距{srt_check['min_cross_gap_ms']}ms)"

    lines: List[str] = [
        f"# 导演施工分镜总表：《{outer_title}》",
        "",
        f"## 零、 实测配音校准版 `25fps` 精确时间码对照章节表（唯一主时间轴基准：`{mmss_total}` / `{total_frames} 帧`）",
        "",
        f"> **时间基准锁定声明**：全片共 **{len(shots)} 个正片分镜 + {len(shutters)} 处 `{t_style['preset']}` ({t_style['frames']}帧) 光学转场**，总时长 **`{mmss_total}`（`{total_sec:.2f}s` / `{total_frames} 帧` @ `{fps}fps`）**，A/B 双轨字幕 **`{srt_check['overlap_ms']}ms` 重叠**。",
        "",
        "| B站空降节点 | 章节 / 光学转场 | 精确时间码区间 (`MM:SS.cc`) | SMPTE 起止时间码 (`25fps`) | 帧区间 (`Frame`) | 净时长 (`秒 / 帧`) | 镜头范围 & 本幕 ASL | 核心声画换挡与配乐指令 |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]

    for sec_id in order:
        sec_shots = by_sec[sec_id]
        m = sec_meta[sec_id]
        sf, ef = m["start_frame"], m["end_frame"]
        df = ef - sf
        dsec = df / float(fps)
        asl_s = dsec / max(1, len(sec_shots))
        span = f"`{sec_shots[0]['shot_id']}` (1镜 · ASL `{asl_s:.2f}s`)" if len(sec_shots) == 1 else f"`{sec_shots[0]['shot_id']}–{sec_shots[-1]['shot_id']}` ({len(sec_shots)}镜 · ASL `{asl_s:.2f}s`)"
        lines.append(
            f"| **`{m['bili_ts']}`** | **{m['title']}** | `{frames_to_mmss_cs(sf, fps)} – {frames_to_mmss_cs(ef, fps)}` | "
            f"`{frames_to_smpte(sf, fps)} – {frames_to_smpte(ef, fps)}` | `F{sf}–F{ef}` | `{dsec:.2f}s` (`{df}f`) | {span} | {m['bgm_cue'][:68]} |"
        )
        sh = shutters.get(sec_id)
        if sh:
            sh_sf, sh_ef, sh_df = int(sh["start_frame"]), int(sh["end_frame"]), int(sh["duration_frames"])
            sh_preset = str(sh.get("preset") or t_style["preset"])
            lines.append(
                f"| *转场 `{sh['shutter_id']}`* | *{t_style['description']} (`{sh_preset}`)* | "
                f"`{frames_to_mmss_cs(sh_sf, fps)} – {frames_to_mmss_cs(sh_ef, fps)}` | "
                f"`{frames_to_smpte(sh_sf, fps)} – {frames_to_smpte(sh_ef, fps)}` | "
                f"`F{sh_sf}–F{sh_ef}` | `{sh_df / float(fps):.2f}s` (`{sh_df}f`) | `{sh_df}f` 光学转场 | 双轨字幕清屏 · 切入下一幕声场 |"
            )

    sh_total_sec = sum(int(sh["duration_frames"]) for sh in shutters.values()) / float(fps)
    lines.extend([
        f"| **总计** | **全片锁帧母带总长** | **`00:00.00 – {mmss_total}`** | **`00:00:00:00 – {frames_to_smpte(total_frames, fps)}`** | **`F0–F{total_frames}`** | **`{total_sec:.2f}s` (`{total_frames}f`)** | **`{len(shots)} 镜 + {len(shutters)} 转场` · ASL `{overall_asl:.2f}s`** | **A轨 `{dir_dur:.2f}s` (`{dir_pct:.1f}%`) / B轨 `{lux_dur:.2f}s` (`{lux_pct:.1f}%`) / 留白 `{sil_dur:.2f}s` / 转场 `{sh_total_sec:.2f}s`** |",
        "",
        "## 一、 项目总控档案与双轨声画参数",
        "",
        "| 维度 | 工业编译参数 |",
        "| :--- | :--- |",
        f"| **外部点击标题（公域漏斗）** | 《{outer_title}》 |",
        f"| **片内 `00:00` 偷换真命题** | **`{inner_title}`** |",
        f"| **平民选品与地域图腾** | {humble.get('name', '-')}（客单价 `{humble.get('price_cny', '-')}` · 地域别称：**{humble.get('regional_nickname', '-')}**） |",
        f"| **寄生顶奢广告母版** | `{archetype}` —— {arch_label} |",
        f"| **伪奢牌 VI 与终极落版** | **{brand_vi.get('brand_name_cn', '-')}** (`{brand_vi.get('brand_name_en', '-')}`) · 算法 `{brand_vi.get('naming_algorithm', '-')}` |",
        f"| **压轴收尾 Slogan** | `{brand_vi.get('closing_slogan', '')}` |",
        f"| **章节光学转场预设** | `{t_style['preset']}` ({t_style['frames']}f) · {t_style['description']} |",
        f"| **高奢字卡与版式规范** | {brand_vi.get('typography_style', '居中极细无衬线体 (PingFangSC-Light, Tracking +320, #FAF6EE)')} |",
        "",
        "## 二、 实测配音校准版动态阈值 QA 仪表盘",
        "",
        "| 校验维度 | 实测校准值 | 目标红线区间 | 状态 | 诊断说明 |",
        "| :--- | :--- | :--- | :---: | :--- |",
        f"| **黄金冷开场时长 (`S01`)** | `{s01_dur:.2f}s ({s01_frames}f)` | `<= 4.20s` | {badge(qa_flags['cold_open'])} | 实测 A 轨语音 `{s01_vo_a:.3f}s` |",
        f"| **全片实测精确总时长** | `{total_sec:.2f}s ({mmss_total} / {total_frames}f)` | `{min_dur:.1f}s – {max_dur:.1f}s` | {badge(qa_flags['total_duration'])} | 动态阈值校验 (`duration_bounds_sec`) |",
        f"| **正片总有效镜头数** | `{len(shots)} 镜 (+ {len(shutters)} 转场)` | `32 – 45 镜` | {badge(qa_flags['shot_count'])} | 叙事密度与景别换挡校验 |",
        f"| **全片平均镜头时长 (ASL)** | `{overall_asl:.2f}s/镜` | `<= 6.00s` | {badge(qa_flags['asl'])} | 电影级沉稳微距呼吸感 |",
        f"| **最短单镜时长** | `最短 {min_shot_dur:.2f}s ({min_shot_id})` | `>= 1.50s` | {badge(qa_flags['min_shot'])} | 严防廉价碎镜闪烁 |",
        f"| **成品大片态 (B轨) 占比** | `{lux_pct:.1f}% ({lux_dur:.2f}s)` | `10.0% – 35.0%` | {badge(qa_flags['b_ratio'])} | A/B 配比 `{dir_pct:.1f}% : {lux_pct:.1f}%` |",
        f"| **首尾帧接力 Match Cut** | `{mc_desc}` | `>= 1 处` | {badge(qa_flags['match_cut'])} | 动态绑定 V2 叠化轨 |",
        f"| **双轨 SRT 零时间重叠** | `{srt_desc}` | `0ms 重叠` | {badge(qa_flags['srt_overlap'])} | 100% 毫秒级互斥清屏 |",
        "",
        "## 三、 `25fps` 帧级逐镜导演施工详表",
        "",
    ])

    mode_map = {"director": "【A轨·拆解态】", "luxury": "【B轨·大片态】", "hybrid": "【A→B·递麦混合】", "silent": "【纯画面呼吸】"}
    for sec_id in order:
        sec_shots = by_sec[sec_id]
        m = sec_meta[sec_id]
        sf, ef = m["start_frame"], m["end_frame"]
        dsec = (ef - sf) / float(fps)
        lines.append(f"### {m['title']}（`{frames_to_mmss_cs(sf, fps)} – {frames_to_mmss_cs(ef, fps)}`｜`{dsec:.2f}s`｜`{len(sec_shots)} 镜`）")
        if m["bgm_cue"]:
            lines.append(f"- **BGM 配乐指令**：{m['bgm_cue']}")
        lines.extend([
            "",
            "| 镜号 | 时间码 (`MM:SS.cc` / `SMPTE`) | 时长 (帧 / VO) | 叙事轨 & 景别运镜 | 画面光影调度 | 双轨台词 & 高奢字卡 | Foley 拟音 |",
            "| :---: | :---: | :---: | :--- | :--- | :--- | :--- |",
        ])
        for s in sec_shots:
            sid = str(s["shot_id"])
            ssf, sef, sdf, sdur = int(s["start_frame"]), int(s["end_frame"]), int(s["duration_frames"]), float(s["duration_sec"])
            vo_parts = []
            if float(s.get("dur_a_sec") or 0.0) > 0:
                vo_parts.append(f"A:{float(s['dur_a_sec']):.2f}s")
            if float(s.get("dur_b_sec") or 0.0) > 0:
                vo_parts.append(f"B:{float(s['dur_b_sec']):.2f}s")
            vo_tag = f"<br>`VO {'+'.join(vo_parts)}`" if vo_parts else "<br>`留白`"
            vis = str(s.get("visual_description", "")).strip()
            mc_note = s.get("match_cut_note") or spec_shots_map.get(sid, {}).get("match_cut_note")
            if mc_note:
                vis += f"<br>**[Match Cut]** {mc_note}"
            vo_lines = []
            if str(s.get("director_vo", "")).strip():
                vo_lines.append(f"**[导演VO]** {s['director_vo']}")
            if str(s.get("luxury_vo", "")).strip():
                vo_lines.append(f"**[大片VO]** *{s['luxury_vo']}*")
            lux_cue = s.get("luxury_card_cue")
            if isinstance(lux_cue, dict) and str(lux_cue.get("text", "")).strip():
                vo_lines.append(f"**[高奢字卡]** `{format_luxury_card_text(str(lux_cue['text']), archetype=archetype).replace(chr(10), ' / ')}`")
            if not vo_lines:
                vo_lines.append("*（纯音乐与动作留白）*")
            lines.append(
                f"| **{sid}** | `{frames_to_mmss_cs(ssf, fps)}–{frames_to_mmss_cs(sef, fps)}`<br>(`{frames_to_smpte(ssf, fps)}` · `F{ssf}–F{sef}`) | "
                f"`{sdur:.2f}s`<br>(`{sdf}f`){vo_tag} | **{mode_map.get(str(s.get('mode', 'director')), '【A轨】')}**<br>{s.get('shot_scale', '')}<br>*{s.get('camera_motion', '')}* | "
                f"{vis} | {'<br>'.join(vo_lines)} | {s.get('foley_sfx', '')} |"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n", qa_flags


# ==============================================================================
# Part 2: Timestamped Bilibili Release Copy Generator
# ==============================================================================

def infer_date_prefix(project_dir: Path, explicit_date: Optional[str]) -> str:
    if explicit_date:
        return explicit_date.strip()
    date_prefix, _ = canonical_output_stem(project_dir, "tvc")
    return date_prefix


def build_bilibili_copy_md(timeline: Dict[str, Any], spec: Dict[str, Any]) -> str:
    fps = int(timeline.get("fps", 25))
    total_sec = float(timeline["total_duration_sec"])
    titles = timeline.get("titles") or spec.get("titles") or {}
    outer_title = str(titles.get("outer_title") or "平民特产高奢反差大片")
    inner_title = str(titles.get("inner_title") or outer_title)
    humble = timeline.get("humble_item") or spec.get("humble_item") or {}
    item_name = str(humble.get("name") or outer_title)
    item_price = str(humble.get("price_cny") or "平民价")
    item_nick = str(humble.get("regional_nickname") or item_name)
    brand_vi = timeline.get("brand_vi") or spec.get("brand_vi") or {}
    brand_en = str(brand_vi.get("brand_name_en") or brand_vi.get("brand_name_cn") or item_name)
    slogan = str(brand_vi.get("closing_slogan") or "").replace(" / ", "，")
    archetype = str(timeline.get("archetype") or spec.get("archetype") or "atelier_sculpture_design")
    arch_short = ARCHETYPE_LABELS.get(archetype, archetype).split("(")[0].strip()

    order, by_sec, sec_meta = collect_sections_meta(timeline, spec)
    chapter_lines = [f"{sec_meta[sec_id]['bili_ts']} {sec_meta[sec_id]['title']}" for sec_id in order]

    # Pick highlight timestamps dynamically for danmaku hook
    act3_ts = sec_meta["ACT_3"]["bili_ts"] if "ACT_3" in sec_meta else frames_to_mmss(int(timeline["total_frames"] * 0.65), fps)
    act4_ts = sec_meta["ACT_4"]["bili_ts"] if "ACT_4" in sec_meta else frames_to_mmss(int(timeline["total_frames"] * 0.85), fps)
    mins_i, secs_i = divmod(int(round(total_sec)), 60)

    tags = [item_name, item_nick.split("/")[0].strip(), "王左导演风", "创意广告", "高奢反差", "AIGC", "视觉美学", "搞笑", "短片", "脑洞"]
    dedup_tags: List[str] = []
    for t in tags:
        t_clean = t.strip()
        if t_clean and t_clean not in dedup_tags:
            dedup_tags.append(t_clean)
    dedup_tags = dedup_tags[:10]

    m_price = re.search(
        r"(?:\d+(?:\.\d+)?(?:\s*[-~～]\s*\d+(?:\.\d+)?)?\s*(?:元|块|块钱|CNY|RMB)(?:/[^\s（(/，,]+)?|[￥¥]\s*\d+(?:\.\d+)?)",
        item_price,
    )
    short_price = m_price.group(0).strip() if m_price else (re.split(r"[（(/，,]", item_price)[0].strip() or "平民价")
    short_nick = item_nick.split("/")[0].strip()[:12] or item_name
    arch_clean = re.sub(r"^[①-⑧]\s*", "", arch_short).replace("美学", "").split("/")[0].split("×")[0].strip()[:10] or "顶奢"

    main_title = f"{outer_title.rstrip('？?')}？用{arch_clean}美学把{short_price}{item_name}拍出顶奢大片质感"
    alt_a = f"把{short_price}的{short_nick}拍成买不起的顶奢大片！深扒{item_name}高奢反差全流程套路"
    alt_b = f"当{item_name}遇上{arch_clean}大片：{brand_en}双轨冷面拆解与高奢反差实拍复盘"

    lines = [
        f"# {outer_title} — B 站高点击发布文案",
        "",
        "### 一、高点击率标题组（适配 35–55 字语义融合规范）",
        f"- **融合主推（{len(main_title)} 字）**：{main_title}",
        f"- **融合备选 A（{len(alt_a)} 字）**：{alt_a}",
        f"- **融合备选 B（{len(alt_b)} 字）**：{alt_b}",
        f"- **直球短标题**：{outer_title}",
        f"- **片内偷换标题**：{inner_title}",
        "",
        "### 二、10 精准标签矩阵",
        " · ".join(f"`{t}`" for t in dedup_tags),
        "",
        "### 三、视频简介（含精确校准一键空降时间戳）",
        f"当日常里 {item_price} 的「{item_nick}」{item_name}，遇上 {arch_short} 级视听升维——本期 {mins_i} 分 {secs_i:02d} 秒采用「80% 导演冷面祛魅拆解 + 20% 高奢成品大片」双轨纯中文叙事，正式将其加冕为「{brand_en}」。",
        "",
        "章节空降目录：",
        *chapter_lines,
        "",
        f"{slogan + ' ' if slogan else ''}如果这支把 {item_name} 拍得高攀不起的反差大片让你彻底没绷住，欢迎点赞投币收藏一键三连！",
        "",
        f"> 投稿提示：成品规格 `1920×1080 / {fps}fps / {total_sec:.2f}s / -14.0 LUFS`，首次提交同步上传定稿 `16:9` 与 `4:3` 双封面（均已避让右下角 `22% × 28%` 时长角标安全区），并勾选「含AI生成内容」创作声明（`creation_statement: {{\"id\": 1}}`）。",
        "",
        "### 四、1+9 活动话题绑定建议（适配 bilibili-auto-publisher）",
        "- **首位官方活动话题槽（1 个 bound topic）**：在预览工作台优先检索绑定 `AI创意短片大赛`、`AIGC影像创作季` 或 `万物皆可拍大片`（优先 `mission_id > 0` 有奖活动）。",
        f"- **后 9 位自定义去重标签槽（`+9 custom tags`）**：**{'、'.join(dedup_tags[:9])}**。",
        "",
        "### 五、置顶评论互动钩子文案",
        f"- **主推置顶**：吃过/用过「{item_nick}」的尊贵藏家集合！评论区报出你的真实体验，顺便提名下期你最想看被拍成高攀不起顶奢大片的平民特产！",
        f"- **弹幕空降钩子**：看到 **{act3_ts}** 破功瞬间与 **{act4_ts}** 终极加冕彻底没绷住的，请在公屏把 **“{brand_en}”** 打出来！",
        "",
    ]
    return "\n".join(lines)


# ==============================================================================
# Part 3: JianYing Pro 7-Track Draft Builder & Readback Validator
# ==============================================================================

def build_speed_material(speed_val: float = 1.0) -> Dict[str, Any]:
    return {"curve_speed": None, "id": gen_uid(), "mode": 0, "speed": round(float(speed_val), 4), "type": "speed"}


def build_canvas_material(color: str = "#000000") -> Dict[str, Any]:
    return {
        "album_image": "", "blur": 0.0, "color": color, "id": gen_uid(),
        "image": "", "image_id": "", "image_name": "", "source_platform": 0, "team_id": "", "type": "canvas_color",
    }


def build_channel_mapping() -> Dict[str, Any]:
    return {"audio_channel_mapping": 0, "id": gen_uid(), "is_config_open": False, "type": "none"}


def build_photo_or_video_material(
    file_path: str, material_name: str, width: int, height: int, duration_us: int,
    media_type: str = "photo", has_audio: bool = False,
) -> Dict[str, Any]:
    mat_dur = max(duration_us, 10_800_000_000) if media_type == "photo" else max(duration_us, 100_000)
    return {
        "audio_fade": None, "cartoon_path": "", "category_id": "", "category_name": "local", "check_flag": 63487,
        "crop": {"lower_left_x": 0.0, "lower_left_y": 1.0, "lower_right_x": 1.0, "lower_right_y": 1.0,
                 "upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0, "upper_right_y": 0.0},
        "crop_ratio": "free", "crop_scale": 1.0, "duration": mat_dur, "extra_type_option": 0,
        "formula_id": "", "freeze": None, "has_audio": has_audio, "height": height, "id": gen_uid(),
        "intensifies_audio_path": "", "intensifies_path": "", "is_ai_generate_content": True,
        "is_unified_beauty_mode": False, "local_id": "", "local_material_id": "", "material_id": "",
        "material_name": material_name, "material_url": "",
        "matting": {"flag": 0, "has_use_quick_brush": False, "has_use_quick_eraser": False, "interactiveTime": [], "path": "", "strokes": []},
        "media_path": "", "object_locked": None, "origin_material_id": "", "path": file_path,
        "picture_from": "none", "picture_set_category_id": "", "picture_set_category_name": "",
        "request_id": "", "reverse_intensifies_path": "", "reverse_path": "", "smart_motion": None,
        "source": 0, "source_platform": 0, "stable": None, "team_id": "", "type": media_type,
        "video_algorithm": {"algorithms": [], "deflicker": None, "motion_blur_config": None,
                            "noise_reduction": None, "path": "", "quality_enhance": None, "time_range": None},
        "width": width,
    }


def build_audio_material(file_path: str, name: str, duration_us: int, category_name: str = "local") -> Dict[str, Any]:
    return {
        "app_id": 0, "category_id": "", "category_name": category_name, "check_flag": 1,
        "copyright_limit_type": "none", "duration": max(duration_us, 100_000), "effect_id": "",
        "formula_id": "", "id": gen_uid(), "intensifies_path": "", "is_ai_clone_tone": False,
        "is_text_edit_overdub": False, "is_ugc": False, "local_material_id": "", "music_id": "",
        "name": name, "path": file_path, "query": "", "request_id": "", "resource_id": "",
        "search_id": "", "source_from": "", "source_platform": 0, "team_id": "", "text_id": "",
        "tone_category_id": "", "tone_category_name": "", "tone_effect_id": "", "tone_effect_name": "",
        "tone_platform": "", "tone_second_category_id": "", "tone_second_category_name": "",
        "tone_speaker": "", "tone_type": "", "type": "extract_music", "video_id": "", "wave_points": [],
    }


def build_text_material(
    text: str, font_size: float, text_color: str = "#FFFFFF", font_title: str = "黑体-简",
    alignment: int = 1, letter_spacing: float = 0.04, line_spacing: float = 0.06,
    bold: bool = False, has_shadow: bool = True, shadow_alpha: float = 0.60, role_tag: str = "director_subtitle_A",
) -> Dict[str, Any]:
    rgb = hex_to_rgb_floats(text_color)
    rich = {
        "text": text,
        "styles": [{"fill": {"content": {"solid": {"alpha": 1.0, "color": rgb}}},
                    "font": {"id": "", "path": "", "title": font_title}, "range": [0, len(text)],
                    "size": font_size, "bold": bold, "strokes": []}],
    }
    return {
        "add_type": 0, "alignment": alignment, "background_alpha": 0.0, "background_color": "",
        "background_fill": "", "background_height": 0.14, "background_horizontal_offset": 0.0,
        "background_round_radius": 0.02, "background_style": 0, "background_vertical_offset": 0.0,
        "background_width": 0.14, "base_content": "", "bold_width": 0.008 if bold else 0.0,
        "border_alpha": 0.0, "border_color": "#000000", "border_width": 0.0,
        "caption_template_info": {"category_id": "", "category_name": "", "effect_id": "", "is_new": False,
                                  "path": "", "request_id": "", "resource_id": "", "resource_name": "", "source_platform": 0},
        "check_flag": 7, "combo_info": {"text_templates": []}, "content": json.dumps(rich, ensure_ascii=False),
        "fixed_height": -1.0, "fixed_width": -1.0, "font_category_id": "", "font_category_name": "",
        "font_id": "", "font_name": font_title, "font_path": "", "font_resource_id": "", "font_size": font_size,
        "font_source_platform": 0, "font_team_id": "", "font_third_resource_id": "", "font_title": font_title,
        "font_url": "", "fonts": [], "force_apply_line_max_width": False, "global_alpha": 1.0, "group_id": "",
        "has_shadow": has_shadow, "hud_type": role_tag, "id": gen_uid(), "initial_scale": 1.0,
        "inner_padding": -1.0, "is_rich_text": False, "italic_degree": 0, "ktv_color": "", "language": "",
        "layer_weight": 1, "letter_spacing": letter_spacing, "line_feed": 1, "line_max_width": 0.90,
        "line_spacing": line_spacing, "multi_language_current": "none",
        "name": text.splitlines()[0][:36] if text else role_tag, "original_size": [],
        "preset_category": "", "preset_category_id": "", "preset_has_set_alignment": False, "preset_id": "",
        "preset_index": 0, "preset_name": "", "recognize_task_id": "", "recognize_type": 0, "relevance_segment": [],
        "shadow_alpha": shadow_alpha if has_shadow else 0.0, "shadow_angle": -45.0, "shadow_color": "#000000",
        "shadow_distance": 3.5, "shadow_point": {"x": 0.5, "y": -0.5}, "shadow_smoothing": 0.40,
        "shape_clip_x": False, "shape_clip_y": False, "source_from": "", "style_name": "", "sub_type": 0,
        "subtitle_keywords": None, "subtitle_template_original_fontsize": 0.0, "text_alpha": 1.0,
        "text_color": text_color, "text_curve": None, "text_preset_resource_id": "",
        "text_size": int(round(font_size * 5)), "text_to_audio_ids": [], "tts_auto_update": False,
        "type": "text", "typesetting": 0, "underline": False, "underline_offset": 0.22,
        "underline_width": 0.05, "use_effect_default_color": False, "words": {"end_time": [], "start_time": [], "text": []},
    }


def build_keyframe_property(property_type: str, points: List[Tuple[int, float]]) -> Dict[str, Any]:
    return {
        "id": gen_uid(),
        "keyframe_list": [
            {"curveType": "Line", "graphID": "", "id": gen_uid(),
             "left_control": {"x": 0.0, "y": 0.0}, "right_control": {"x": 0.0, "y": 0.0},
             "time_offset": max(0, int(t_us)), "values": [round(float(val), 5)]}
            for t_us, val in points
        ],
        "material_id": "",
        "property_type": property_type,
    }


def build_shot_motion_keyframes(camera_motion: str, duration_us: int) -> Tuple[float, List[Dict[str, Any]]]:
    motion = camera_motion or ""
    if any(k in motion for k in ("拉镜", "拉远", "退镜")):
        return 1.07, [build_keyframe_property("KFTypeScaleX", [(0, 1.07), (duration_us, 1.00)]),
                      build_keyframe_property("KFTypeScaleY", [(0, 1.07), (duration_us, 1.00)])]
    if any(k in motion for k in ("横移", "滑轨", "环绕")):
        return 1.05, [build_keyframe_property("KFTypeScaleX", [(0, 1.05), (duration_us, 1.05)]),
                      build_keyframe_property("KFTypeScaleY", [(0, 1.05), (duration_us, 1.05)]),
                      build_keyframe_property("KFTypePositionX", [(0, -0.024), (duration_us, 0.024)])]
    s1 = 1.06 if any(k in motion for k in ("推镜", "俯推", "推进", "穿", "推近", "自转")) else 1.035
    return 1.00, [build_keyframe_property("KFTypeScaleX", [(0, 1.00), (duration_us, s1)]),
                  build_keyframe_property("KFTypeScaleY", [(0, 1.00), (duration_us, s1)])]


def build_transition_keyframes(duration_us: int) -> List[Dict[str, Any]]:
    peak_us = int(round(duration_us * 0.45))
    return [
        build_keyframe_property("KFTypeScaleX", [(0, 1.00), (duration_us, 1.06)]),
        build_keyframe_property("KFTypeScaleY", [(0, 1.00), (duration_us, 1.06)]),
        build_keyframe_property("KFTypeAlpha", [(0, 0.30), (peak_us, 1.00), (duration_us, 0.20)]),
    ]


def build_track_segment(
    material_id: str, target_start_us: int, target_duration_us: int,
    source_start_us: int = 0, source_duration_us: Optional[int] = None,
    volume: float = 1.0, speed: float = 1.0, transform_x: float = 0.0, transform_y: float = 0.0,
    scale_x: float = 1.0, scale_y: float = 1.0, alpha: float = 1.0, visible: bool = True,
    is_placeholder: bool = False, common_keyframes: Optional[List[Dict[str, Any]]] = None,
    extra_refs: Optional[List[str]] = None, render_index: int = 0, enable_adjust: bool = True,
    extra_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    src_dur = target_duration_us if source_duration_us is None else source_duration_us
    kfs = list(common_keyframes or [])
    seg: Dict[str, Any] = {
        "cartoon": False,
        "clip": {
            "alpha": round(float(alpha), 4), "flip": {"horizontal": False, "vertical": False}, "rotation": 0.0,
            "scale": {"x": round(float(scale_x), 4), "y": round(float(scale_y), 4)},
            "transform": {"x": round(float(transform_x), 4), "y": round(float(transform_y), 4)},
        },
        "common_keyframes": kfs, "enable_adjust": enable_adjust, "enable_color_correct_adjust": False,
        "enable_color_curves": True, "enable_color_match_adjust": False, "enable_color_wheels": True,
        "enable_lut": True, "enable_smart_color_adjust": False, "extra_material_refs": list(extra_refs or []),
        "group_id": "", "hdr_settings": {"intensity": 1.0, "mode": 1, "nits": 1000}, "id": gen_uid(),
        "intensifies_audio": False, "is_placeholder": is_placeholder, "is_tone_modify": False,
        "keyframe_refs": [kf["id"] for kf in kfs], "last_nonzero_volume": 1.0, "material_id": material_id,
        "render_index": render_index,
        "responsive_layout": {"enable": False, "horizontal_pos_layout": 0, "size_layout": 0, "target_follow": "", "vertical_pos_layout": 0},
        "reverse": False,
        "source_timerange": {"duration": int(src_dur), "start": int(source_start_us)},
        "speed": round(float(speed), 4),
        "target_timerange": {"duration": int(target_duration_us), "start": int(target_start_us)},
        "template_id": "", "template_scene": "default", "track_attribute": 0, "track_render_index": render_index,
        "uniform_scale": {"on": abs(scale_x - scale_y) < 1e-6, "value": round(float(scale_x), 4)},
        "visible": bool(visible), "volume": round(float(volume), 4),
    }
    if extra_meta:
        seg.update(extra_meta)
    return seg


def discover_master_mix_path(project_dir: Path) -> Tuple[Path, bool]:
    for c in (
        project_dir / "assets" / "audio" / "master_14lufs.wav",
        project_dir / "assets" / "master_mix_25fps.wav",
    ):
        if c.is_file():
            return c.resolve(), True
    return (project_dir / "assets" / "audio" / "master_14lufs.wav").resolve(), False


def validate_jianying_draft_files(
    content_path: Path, meta_path: Path, expected_duration_us: int, expected_shots: int, expected_shutters: int
) -> Dict[str, Any]:
    content = json.loads(content_path.read_text(encoding="utf-8"))
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if int(content["duration"]) != expected_duration_us:
        raise ValueError(f"draft_content duration mismatch: {content['duration']} != {expected_duration_us}")
    if int(meta["tm_duration"]) != expected_duration_us:
        raise ValueError(f"draft_meta_info tm_duration mismatch: {meta['tm_duration']} != {expected_duration_us}")

    track_stats: Dict[str, int] = {}
    track_map: Dict[str, List[Dict[str, Any]]] = {}
    for tr in content["tracks"]:
        tname, segs = str(tr["name"]), tr["segments"]
        track_stats[tname] = len(segs)
        track_map[tname] = segs
        prev_end = 0
        for idx, seg in enumerate(segs):
            st, dur = int(seg["target_timerange"]["start"]), int(seg["target_timerange"]["duration"])
            s_st, s_dur = int(seg["source_timerange"]["start"]), int(seg["source_timerange"]["duration"])
            if st < 0 or dur <= 0 or s_st < 0 or s_dur <= 0:
                raise ValueError(f"{tname} #{idx} 非正时长")
            if st < prev_end:
                raise ValueError(f"{tname} #{idx} 轨道内重叠: {st} < {prev_end}")
            if st + dur > expected_duration_us:
                raise ValueError(f"{tname} #{idx} 超出总时长: {st + dur} > {expected_duration_us}")
            prev_end = st + dur

    v1 = track_map["V1_video_main"]
    if len(v1) != expected_shots + expected_shutters:
        raise ValueError(f"V1_video_main 片段数异常: {len(v1)} != {expected_shots + expected_shutters}")
    cursor = 0
    for seg in v1:
        if seg["target_timerange"]["start"] != cursor:
            raise ValueError(f"V1_video_main 断帧: expected {cursor}, got {seg['target_timerange']['start']}")
        cursor += seg["target_timerange"]["duration"]
    if cursor != expected_duration_us:
        raise ValueError(f"V1_video_main 总长不匹配: {cursor} != {expected_duration_us}")

    for pair_label, k1, k2 in (("T1/T2", "T1_director_narration_A", "T2_luxury_slogan_cards_B"),
                               ("A1/A2", "A1_vo_director_A", "A2_vo_luxury_B")):
        for s1 in track_map[k1]:
            a0, a1 = s1["target_timerange"]["start"], s1["target_timerange"]["start"] + s1["target_timerange"]["duration"]
            for s2 in track_map[k2]:
                b0, b1 = s2["target_timerange"]["start"], s2["target_timerange"]["start"] + s2["target_timerange"]["duration"]
                if min(a1, b1) - max(a0, b0) > 0:
                    raise ValueError(f"{pair_label} 跨轨重叠: [{a0},{a1}) vs [{b0},{b1})")

    mat_v = {m["id"]: m for m in content["materials"]["videos"]}
    mat_a = {m["id"]: m for m in content["materials"]["audios"]}
    for tr in content["tracks"]:
        for seg in tr["segments"]:
            if seg.get("is_placeholder"):
                continue
            mid = seg["material_id"]
            if mid in mat_v and not Path(mat_v[mid]["path"]).is_file():
                raise FileNotFoundError(f"缺失视频/图片物料: {mat_v[mid]['path']}")
            if mid in mat_a and not Path(mat_a[mid]["path"]).is_file():
                raise FileNotFoundError(f"缺失音频物料: {mat_a[mid]['path']}")

    return {
        "json_valid": True,
        "duration_us": expected_duration_us,
        "track_count": len(content["tracks"]),
        "track_stats": track_stats,
        "zero_negative_duration": True,
        "zero_intra_track_overlap": True,
        "zero_cross_text_overlap": True,
        "zero_cross_vo_overlap": True,
    }


def export_jianying_draft(
    project_dir: Path,
    timeline: Dict[str, Any],
    spec: Dict[str, Any],
    draft_name: str,
    a_cues: List[Dict[str, Any]],
    b_cues: List[Dict[str, Any]],
    srt_check: Dict[str, Any],
) -> Tuple[Path, Dict[str, Any]]:
    width, height, fps = int(timeline.get("width", 1920)), int(timeline.get("height", 1080)), int(timeline.get("fps", 25))
    total_frames = int(timeline["total_frames"])
    total_dur_sec = float(timeline["total_duration_sec"])
    total_dur_us = sec_to_us(total_dur_sec)
    t_style = resolve_transition_style(timeline, spec)

    draft_dir = project_dir / draft_name
    resources_dir = draft_dir / "resources"
    draft_dir.mkdir(parents=True, exist_ok=True)
    resources_dir.mkdir(parents=True, exist_ok=True)

    # Safe inode copy for draft cover
    cover_src = project_dir / str(timeline.get("cover_hero_rel") or "assets/frames/COVER_HERO.jpg")
    if not cover_src.is_file():
        cover_src = project_dir / "assets" / "frames" / "S01.jpg"
    safe_copy_file(cover_src, draft_dir / "draft_cover.jpg")

    # Generate bespoke sprocket-free transition PNG into <draft>/resources/transition_<preset>.png
    transition_png = (resources_dir / f"transition_{t_style['preset']}.png").resolve()
    write_transition_png(
        transition_png, t_style["preset"],
        t_style["primary_hex"], t_style["secondary_hex"], t_style["flash_hex"],
        width=480, height=270,
    )

    videos_mat: List[Dict[str, Any]] = []
    audios_mat: List[Dict[str, Any]] = []
    texts_mat: List[Dict[str, Any]] = []
    speeds_mat: List[Dict[str, Any]] = []
    canvases_mat: List[Dict[str, Any]] = []
    channels_mat: List[Dict[str, Any]] = []

    v1_segs, v2_segs, t1_segs, t2_segs, a1_segs, a2_segs, a3_segs = [], [], [], [], [], [], []
    shot_count = shutter_count = 0
    clip_shots_used: List[str] = []

    for ev in timeline.get("events", []):
        ev_type = ev.get("event_type")
        start_us = sec_to_us(float(ev["start_sec"]))
        end_us = sec_to_us(float(ev["end_sec"]))
        dur_us = end_us - start_us

        if ev_type == "shot":
            shot_count += 1
            sid = str(ev["shot_id"])
            clip_rel = ev.get("clip_rel") or f"assets/clips/{sid}.mp4"
            clip_cand = (project_dir / str(clip_rel)).resolve()
            use_clip = clip_cand.is_file() and clip_cand.stat().st_size > 1024

            if use_clip:
                clip_dur_us = max(100_000, sec_to_us(probe_media_duration_sec(clip_cand)))
                clip_spd = round(clip_dur_us / float(dur_us), 4)
                clip_shots_used.append(sid)
                v_mat = build_photo_or_video_material(str(clip_cand), f"{sid}_{clip_cand.name}", width, height, clip_dur_us, "video", False)
                spd, cvs, chn = build_speed_material(clip_spd), build_canvas_material(), build_channel_mapping()
                videos_mat.append(v_mat); speeds_mat.append(spd); canvases_mat.append(cvs); channels_mat.append(chn)
                v1_segs.append(build_track_segment(
                    v_mat["id"], start_us, dur_us, 0, clip_dur_us, volume=0.0, speed=clip_spd,
                    extra_refs=[spd["id"], cvs["id"], chn["id"]], render_index=0,
                    extra_meta={"shot_id": sid, "section_id": ev.get("section_id", ""), "media_source": "video_clip_mp4"},
                ))
            else:
                img_path = (project_dir / str(ev.get("image_rel") or f"assets/frames/{sid}.jpg")).resolve()
                if not img_path.is_file():
                    raise FileNotFoundError(f"分镜底片缺失: {img_path}")
                v_mat = build_photo_or_video_material(str(img_path), f"{sid}_{img_path.name}", width, height, dur_us, "photo", False)
                spd, cvs, chn = build_speed_material(1.0), build_canvas_material(), build_channel_mapping()
                videos_mat.append(v_mat); speeds_mat.append(spd); canvases_mat.append(cvs); channels_mat.append(chn)
                init_s, kfs = build_shot_motion_keyframes(str(ev.get("camera_motion", "")), dur_us)
                v1_segs.append(build_track_segment(
                    v_mat["id"], start_us, dur_us, 0, dur_us, volume=0.0, speed=1.0, scale_x=init_s, scale_y=init_s,
                    common_keyframes=kfs, extra_refs=[spd["id"], cvs["id"], chn["id"]], render_index=0,
                    extra_meta={"shot_id": sid, "section_id": ev.get("section_id", ""), "media_source": "static_frame_jpg"},
                ))

            # V2 match-cut endframe dissolve (D6 zero silent drop: declared end_image_rel MUST exist!)
            if ev.get("end_image_rel") and not use_clip:
                end_img = (project_dir / str(ev["end_image_rel"])).resolve()
                if not end_img.is_file():
                    raise FileNotFoundError(f"Match Cut 尾帧底片缺失 (禁止静默丢轨): {end_img}")
                h_start = start_us + dur_us // 2
                h_dur = end_us - h_start
                e_mat = build_photo_or_video_material(str(end_img), f"{sid}_MatchCut_End_{end_img.name}", width, height, h_dur, "photo", False)
                e_spd, e_cvs, e_chn = build_speed_material(1.0), build_canvas_material(), build_channel_mapping()
                videos_mat.append(e_mat); speeds_mat.append(e_spd); canvases_mat.append(e_cvs); channels_mat.append(e_chn)
                fade_us = min(sec_to_us(1.20), h_dur)
                mc_s, mc_kfs = build_shot_motion_keyframes(str(ev.get("camera_motion", "")), h_dur)
                mc_kfs.append(build_keyframe_property("KFTypeAlpha", [(0, 0.0), (fade_us, 1.0), (h_dur, 1.0)]))
                v2_segs.append(build_track_segment(
                    e_mat["id"], h_start, h_dur, 0, h_dur, volume=0.0, scale_x=mc_s, scale_y=mc_s,
                    common_keyframes=mc_kfs, extra_refs=[e_spd["id"], e_cvs["id"], e_chn["id"]], render_index=100,
                    extra_meta={"shot_id": sid, "role": "match_cut_endframe"},
                ))

            # A1 Track A VO & A2 Track B VO (D6 zero silent drop: declared VO WAV MUST exist!)
            if ev.get("wav_a_rel") and ev.get("a_start_offset_sec") is not None:
                wa = (project_dir / str(ev["wav_a_rel"])).resolve()
                if not wa.is_file():
                    raise FileNotFoundError(f"A 轨配音 WAV 缺失 (禁止静默丢轨): {wa}")
                va_st = start_us + sec_to_us(float(ev["a_start_offset_sec"]))
                va_dur = min(end_us - va_st, sec_to_us(float(ev.get("dur_a_sec") or 0.0)))
                if va_dur > 0:
                    am = build_audio_material(str(wa), f"[A轨导演VO] {sid}", va_dur, "voiceover_director_A")
                    sp, ch = build_speed_material(1.0), build_channel_mapping()
                    audios_mat.append(am); speeds_mat.append(sp); channels_mat.append(ch)
                    a1_segs.append(build_track_segment(
                        am["id"], va_st, va_dur, 0, va_dur, extra_refs=[sp["id"], ch["id"]],
                        enable_adjust=False, extra_meta={"shot_id": sid, "vo_track": "A"},
                    ))

            if ev.get("wav_b_rel") and ev.get("b_start_offset_sec") is not None:
                wb = (project_dir / str(ev["wav_b_rel"])).resolve()
                if not wb.is_file():
                    raise FileNotFoundError(f"B 轨配音 WAV 缺失 (禁止静默丢轨): {wb}")
                vb_st = start_us + sec_to_us(float(ev["b_start_offset_sec"]))
                vb_dur = min(end_us - vb_st, sec_to_us(float(ev.get("dur_b_sec") or 0.0)))
                if vb_dur > 0:
                    bm = build_audio_material(str(wb), f"[B轨大片VO] {sid}", vb_dur, "voiceover_luxury_B")
                    sp, ch = build_speed_material(1.0), build_channel_mapping()
                    audios_mat.append(bm); speeds_mat.append(sp); channels_mat.append(ch)
                    a2_segs.append(build_track_segment(
                        bm["id"], vb_st, vb_dur, 0, vb_dur, extra_refs=[sp["id"], ch["id"]],
                        enable_adjust=False, extra_meta={"shot_id": sid, "vo_track": "B"},
                    ))

        elif ev_type == "shutter":
            if dur_us <= 0:
                continue
            shutter_count += 1
            sh_id = str(ev.get("shutter_id") or f"T{shutter_count}")
            sh_preset = str(ev.get("preset") or t_style["preset"])
            sh_png = (resources_dir / f"transition_{sh_preset}.png").resolve()
            if not sh_png.is_file():
                write_transition_png(
                    sh_png, sh_preset,
                    str(ev.get("primary_hex") or t_style["primary_hex"]),
                    str(ev.get("secondary_hex") or t_style["secondary_hex"]),
                    str(ev.get("flash_hex") or t_style["flash_hex"]),
                    width=480, height=270,
                )
            s_mat = build_photo_or_video_material(str(sh_png), f"{sh_id}_transition_{sh_preset}.png", width, height, dur_us, "photo", False)
            sp, cv, ch = build_speed_material(1.0), build_canvas_material(), build_channel_mapping()
            videos_mat.append(s_mat); speeds_mat.append(sp); canvases_mat.append(cv); channels_mat.append(ch)
            v1_segs.append(build_track_segment(
                s_mat["id"], start_us, dur_us, 0, dur_us, volume=0.0,
                common_keyframes=build_transition_keyframes(dur_us),
                extra_refs=[sp["id"], cv["id"], ch["id"]], render_index=0,
                extra_meta={"shutter_id": sh_id, "transition_preset": sh_preset},
            ))

    # T1 director subtitles & T2 luxury slogan cards
    for cue in a_cues:
        tm = build_text_material(cue["text"], 7.0, "#FFFFFF", "黑体-简", 1, 0.04, 0.05, False, True, 0.60, "T1_director_subtitle_A")
        texts_mat.append(tm)
        t1_segs.append(build_track_segment(
            tm["id"], cue["start_us"], cue["duration_us"], transform_y=-0.82,
            render_index=14000, enable_adjust=False, extra_meta={"shot_id": cue["shot_id"], "subtitle_track": "T1_A"},
        ))

    for cue in b_cues:
        sup = bool(cue.get("suppress_visual_overlay", False))
        tm = build_text_material(cue["text"], 7.4 if sup else 8.4, "#D8D0C2" if sup else "#FAF6EE", "苹方-简", 1, 0.32, 0.10, False, True, 0.52, "T2_luxury_slogan_card_B")
        texts_mat.append(tm)
        fi = min(sec_to_us(0.24), cue["duration_us"] // 3)
        fo = max(fi, cue["duration_us"] - fi)
        kfs = [build_keyframe_property("KFTypeAlpha", [(0, 0.0), (fi, 1.0), (fo, 1.0), (cue["duration_us"], 0.0)])]
        t2_segs.append(build_track_segment(
            tm["id"], cue["start_us"], cue["duration_us"], transform_y=-0.78 if sup else 0.0,
            visible=not sup, common_keyframes=kfs, render_index=15000, enable_adjust=False,
            extra_meta={"shot_id": cue["shot_id"], "subtitle_track": "T2_B", "suppress_visual_overlay": sup},
        ))

    # A3 muted master_14lufs.wav preview bus
    master_path, master_exists = discover_master_mix_path(project_dir)
    mm = build_audio_material(str(master_path), f"[总混音母带 Bus] {master_path.name}", total_dur_us, "master_mix_bus")
    ms, mc = build_speed_material(1.0), build_channel_mapping()
    audios_mat.append(mm); speeds_mat.append(ms); channels_mat.append(mc)
    a3_segs.append(build_track_segment(
        mm["id"], 0, total_dur_us, 0, total_dur_us, is_placeholder=not master_exists,
        extra_refs=[ms["id"], mc["id"]], enable_adjust=False,
        extra_meta={"role": "reserved_master_mix_bus", "file_present_at_export": master_exists},
    ))

    tracks = [
        {"attribute": 0, "flag": 0, "id": gen_uid(), "is_default_name": False, "name": "V1_video_main", "segments": v1_segs, "type": "video"},
        {"attribute": 0, "flag": 0, "id": gen_uid(), "is_default_name": False, "name": "V2_match_cut_endframes", "segments": v2_segs, "type": "video"},
        {"attribute": 0, "flag": 0, "id": gen_uid(), "is_default_name": False, "name": "T1_director_narration_A", "segments": t1_segs, "type": "text"},
        {"attribute": 0, "flag": 0, "id": gen_uid(), "is_default_name": False, "name": "T2_luxury_slogan_cards_B", "segments": t2_segs, "type": "text"},
        {"attribute": 0, "flag": 0, "id": gen_uid(), "is_default_name": False, "name": "A1_vo_director_A", "segments": a1_segs, "type": "audio"},
        {"attribute": 0, "flag": 0, "id": gen_uid(), "is_default_name": False, "name": "A2_vo_luxury_B", "segments": a2_segs, "type": "audio"},
        {"attribute": 1, "flag": 0, "id": gen_uid(), "is_default_name": False, "name": "A3_master_mix_reserved", "segments": a3_segs, "type": "audio"},
    ]

    now_sec = int(time.time())
    now_us = now_sec * MICROSECONDS_PER_SEC
    draft_uid = gen_uid()
    titles = timeline.get("titles") or spec.get("titles") or {}
    brand_vi = timeline.get("brand_vi") or spec.get("brand_vi") or {}

    draft_content: Dict[str, Any] = {
        "canvas_config": {"height": height, "ratio": "16:9", "width": width},
        "color_space": 0,
        "config": {
            "adjust_max_index": 1, "attachment_info": [], "combination_max_index": 1, "export_range": None,
            "extract_audio_last_index": 1, "lyrics_recognition_id": "", "lyrics_sync": True, "lyrics_taskinfo": [],
            "maintrack_adsorb": False, "material_save_mode": 0, "multi_language_current": "none",
            "multi_language_list": [], "multi_language_main": "none", "multi_language_mode": "none",
            "original_sound_last_index": 1, "record_audio_last_index": 1, "sticker_max_index": 1,
            "subtitle_keywords_config": None, "subtitle_recognition_id": "", "subtitle_sync": True,
            "subtitle_taskinfo": [], "system_font_list": [], "video_mute": False, "zoom_info_params": None,
        },
        "cover": None, "create_time": now_sec, "duration": total_dur_us,
        "extra_info": {
            "generator": "luxury-parody-tvc-v2-jianying-exporter",
            "project_slug": timeline.get("project_slug", ""),
            "archetype": timeline.get("archetype", ""),
            "transition_preset": t_style["preset"],
            "outer_title": titles.get("outer_title", ""),
            "inner_title": titles.get("inner_title", ""),
            "brand_name_cn": brand_vi.get("brand_name_cn", ""),
            "brand_name_en": brand_vi.get("brand_name_en", ""),
            "fps": fps, "total_frames": total_frames, "video_clip_shots": clip_shots_used,
        },
        "fps": float(fps), "free_render_index_mode_on": False, "group_container": None, "id": draft_uid,
        "keyframe_graph_list": [],
        "keyframes": {"adjusts": [], "audios": [], "effects": [], "filters": [], "handwrites": [], "stickers": [], "texts": [], "videos": []},
        "last_modified_platform": {"app_id": 3704, "app_source": "lv", "app_version": "5.9.0", "os": "mac"},
        "materials": {
            "ai_translates": [], "audio_balances": [], "audio_effects": [], "audio_fades": [], "audio_track_indexes": [],
            "audios": audios_mat, "beats": [], "canvases": canvases_mat, "chromas": [], "color_curves": [],
            "digital_humans": [], "drafts": [], "effects": [], "filters": [], "flowers": [], "green_screens": [],
            "handwrites": [], "hsl": [], "images": [], "log_color_wheels": [], "loudnesses": [],
            "manual_deformations": [], "masks": [], "material_animations": [], "material_colors": [],
            "multi_language_refs": [], "placeholders": [], "plugin_effects": [], "primary_color_wheels": [],
            "realtime_denoises": [], "shapes": [], "smart_crops": [], "smart_relights": [],
            "sound_channel_mappings": channels_mat, "speeds": speeds_mat, "stickers": [], "tail_leaders": [],
            "text_templates": [], "texts": texts_mat, "time_marks": [], "transitions": [], "video_effects": [],
            "video_trackings": [], "videos": videos_mat, "vocal_beautifys": [], "vocal_separations": [],
        },
        "mutable_config": None, "name": draft_name, "new_version": "110.0.0",
        "platform": {"app_id": 3704, "app_source": "lv", "app_version": "5.9.0", "os": "mac"},
        "relationships": [], "render_index_track_mode_on": True, "retouch_cover": None, "source": "default",
        "static_cover_image_path": str((draft_dir / "draft_cover.jpg").resolve()) if (draft_dir / "draft_cover.jpg").is_file() else "",
        "time_marks": None, "tracks": tracks, "update_time": now_sec, "version": 360000,
    }

    draft_meta_info: Dict[str, Any] = {
        "cloud_package_completed_time": "", "draft_cloud_capcut_purchase_info": "", "draft_cloud_last_action_download": False,
        "draft_cloud_materials": [], "draft_cloud_purchase_info": "", "draft_cloud_template_id": "",
        "draft_cloud_tutorial_info": "", "draft_cloud_videocut_purchase_info": "", "draft_cover": "draft_cover.jpg",
        "draft_deeplink_url": "",
        "draft_enterprise_info": {"draft_enterprise_extra": "", "draft_enterprise_id": "", "draft_enterprise_name": "", "enterprise_material": []},
        "draft_fold_path": str(draft_dir.resolve()), "draft_id": draft_uid,
        "draft_is_ai_packaging_used": False, "draft_is_ai_shorts": False, "draft_is_ai_translate": False,
        "draft_is_article_video_draft": False, "draft_is_from_deeplink": "false", "draft_is_invisible": False,
        "draft_materials": [
            {"type": 0, "value": [
                {"create_time": now_sec, "duration": vm["duration"], "extra_info": vm["material_name"],
                 "file_Path": vm["path"], "height": vm["height"], "id": vm["id"], "import_time": now_sec,
                 "import_time_ms": now_us, "item_source": 1, "md5": "", "metetype": "photo" if vm["type"] == "photo" else "video",
                 "roughcut_time_range": {"duration": vm["duration"], "start": 0},
                 "sub_time_range": {"duration": -1, "start": -1}, "type": 0, "width": vm["width"]}
                for vm in videos_mat
            ]},
            {"type": 1, "value": []},
            {"type": 2, "value": [
                {"create_time": now_sec, "duration": am["duration"], "extra_info": am["name"],
                 "file_Path": am["path"], "height": 0, "id": am["id"], "import_time": now_sec,
                 "import_time_ms": now_us, "item_source": 1, "md5": "", "metetype": "music",
                 "roughcut_time_range": {"duration": am["duration"], "start": 0},
                 "sub_time_range": {"duration": -1, "start": -1}, "type": 0, "width": 0}
                for am in audios_mat
            ]},
            {"type": 3, "value": []}, {"type": 6, "value": []}, {"type": 7, "value": []}, {"type": 8, "value": []},
        ],
        "draft_materials_copied_info": [], "draft_name": draft_name, "draft_new_version": "",
        "draft_removable_storage_device": "", "draft_root_path": str(project_dir.resolve()),
        "draft_segment_extra_info": [], "draft_timeline_materials_size_": 0, "draft_type": "",
        "tm_draft_cloud_completed": "", "tm_draft_cloud_modified": 0,
        "tm_draft_create": now_us, "tm_draft_modified": now_us, "tm_draft_removed": 0, "tm_duration": total_dur_us,
    }

    content_path = draft_dir / "draft_content.json"
    meta_path = draft_dir / "draft_meta_info.json"
    content_path.write_text(json.dumps(draft_content, ensure_ascii=False, indent=2), encoding="utf-8")
    meta_path.write_text(json.dumps(draft_meta_info, ensure_ascii=False, indent=2), encoding="utf-8")

    (draft_dir / "DRAFT_EDITING_MANIFEST.md").write_text(
        f"# 剪映专业版 7 轨草稿说明 · `{draft_name}`\n\n"
        f"- **规格**：`{width}x{height}` · `{fps}fps` · `{total_dur_sec:.2f}s` (`{total_frames}f`)\n"
        f"- **光学转场**：`transition_{t_style['preset']}.png` ({t_style['description']})\n"
        f"- **轨道**：V1({len(v1_segs)}) / V2({len(v2_segs)}) / T1({len(t1_segs)}) / T2({len(t2_segs)}) / A1({len(a1_segs)}) / A2({len(a2_segs)}) / A3({len(a3_segs)}, 默认静音)\n",
        encoding="utf-8",
    )

    summary = validate_jianying_draft_files(content_path, meta_path, total_dur_us, shot_count, shutter_count)
    summary["transition_png"] = str(transition_png)
    summary["video_clip_shots"] = clip_shots_used
    summary["srt_check"] = srt_check
    return draft_dir, summary


# ==============================================================================
# CLI Entrypoint
# ==============================================================================

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Luxury Parody TVC v2.0 — JianYing Pro 7-Track Draft, Dual SRT, Dynamic QA Storyboard & Bilibili Copy Exporter"
    )
    parser.add_argument("--project-dir", required=True, help="Project root directory")
    parser.add_argument("--spec", default=None, help="Optional path to *spec*.json")
    parser.add_argument("--timeline", default="timeline_25fps.json", help="Path to timeline_25fps.json (relative or abs)")
    parser.add_argument("--draft-name", default=None, help="Override JianYing draft folder name")
    parser.add_argument("--min-duration-sec", type=float, default=None, help="Override minimum duration QA bound (default 120.0s)")
    parser.add_argument("--max-duration-sec", type=float, default=None, help="Override maximum duration QA bound (default 180.0s)")
    parser.add_argument("--date", default=None, help="Override YYYY-MM-DD prefix for Bilibili release copy")
    parser.add_argument("--draft-only", action="store_true", help="Skip updating SRT, storyboard, and Bilibili copy")
    parser.add_argument("--overwrite-copy", action="store_true", default=False, help="Overwrite existing non-empty *-B站发布文案.md (default: preserve curated copy)")
    parser.add_argument("--overwrite-srt-b", action="store_true", default=False, help="Overwrite existing 04_luxury_slogan_cards.srt even if non-empty")
    parser.add_argument("--strict", action="store_true", default=False, help="Exit with code 2 when any storyboard QA check fails")
    parser.add_argument("--with-remotion", action="store_true", default=False, help="Opt-in optional Remotion metadata manifest (default: False; ZERO remotion-studio/ created)")
    args = parser.parse_args(argv)

    project_dir = Path(args.project_dir).resolve()
    tl_path = Path(args.timeline)
    tl_path = tl_path.resolve() if tl_path.is_absolute() else (project_dir / tl_path).resolve()
    if not tl_path.is_file():
        raise FileNotFoundError(f"timeline_25fps.json not found: {tl_path}")

    timeline = json.loads(tl_path.read_text(encoding="utf-8"))
    _, spec = discover_spec_file(project_dir, args.spec)
    min_dur, max_dur = resolve_duration_bounds(timeline, spec, args.min_duration_sec, args.max_duration_sec)

    a_cues, b_cues = extract_dual_srt_cues(timeline)
    srt_check = validate_srt_mutual_exclusion(a_cues, b_cues)

    titles = timeline.get("titles") or spec.get("titles") or {}
    raw_outer_title = str(titles.get("outer_title") or timeline.get("project_slug") or "luxury_tvc")
    inferred_date, clean_title = canonical_output_stem(project_dir, raw_outer_title)
    date_str = args.date.strip() if args.date else inferred_date
    draft_name = args.draft_name or f"剪映草稿_{clean_title}"

    failed_qa: List[str] = []
    if not args.draft_only:
        (project_dir / "03_director_narration.srt").write_text(render_srt(a_cues), encoding="utf-8")
        # Preserve existing non-empty 04_luxury_slogan_cards.srt unless absent/empty or --overwrite-srt-b
        srt_b_path = project_dir / "04_luxury_slogan_cards.srt"
        if args.overwrite_srt_b or (not srt_b_path.is_file()) or srt_b_path.stat().st_size == 0:
            srt_b_path.write_text(render_srt(b_cues), encoding="utf-8")
        sb_md, qa_flags = build_calibrated_storyboard_md(timeline, spec, srt_check, min_dur, max_dur)
        (project_dir / "01_director_storyboard.md").write_text(sb_md, encoding="utf-8")

        bili_path = project_dir / f"{date_str}-{clean_title}-B站发布文案.md"
        existing_copies = [
            p for p in sorted(project_dir.glob("*-B站发布文案.md"))
            if p.is_file() and p.stat().st_size > 0
        ]
        if args.overwrite_copy:
            bili_path.write_text(build_bilibili_copy_md(timeline, spec), encoding="utf-8")
            copy_note = f"Bilibili copy -> {bili_path.name}"
        elif bili_path.is_file() and bili_path.stat().st_size > 0:
            copy_note = f"Preserved existing Bilibili copy -> {bili_path.name}"
        elif existing_copies:
            copy_note = f"Preserved existing Bilibili copy -> {existing_copies[0].name} (avoided duplicate boilerplate)"
        else:
            bili_path.write_text(build_bilibili_copy_md(timeline, spec), encoding="utf-8")
            copy_note = f"Bilibili copy -> {bili_path.name}"

        failed_qa = [k for k, v in qa_flags.items() if not v]
        passed_n = len(qa_flags) - len(failed_qa)
        print(f"[OK] Dual SRT (0ms overlap), Storyboard ({passed_n}/{len(qa_flags)} QA PASS), & {copy_note}")
        if failed_qa:
            print(
                f"WARN [STORYBOARD_QA]: {len(failed_qa)}/{len(qa_flags)} QA check(s) failed: {', '.join(failed_qa)}",
                file=sys.stderr,
            )

    draft_dir, summary = export_jianying_draft(project_dir, timeline, spec, draft_name, a_cues, b_cues, srt_check)

    if args.with_remotion:
        remotion_dir = project_dir / "remotion-studio"
        remotion_dir.mkdir(parents=True, exist_ok=True)
        (remotion_dir / "timeline_manifest.json").write_text(
            json.dumps({"timeline": str(tl_path), "fps": timeline.get("fps", 25), "total_frames": timeline["total_frames"]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"[INFO] Optional remotion-studio manifest created (--with-remotion enabled): {remotion_dir}")

    print(f"[OK] JianYing Pro 7-track draft verified: {draft_dir}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if failed_qa and args.strict:
        print(
            f"ERROR [STORYBOARD_QA_STRICT]: Failing under --strict due to failed QA check(s): {', '.join(failed_qa)}",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
