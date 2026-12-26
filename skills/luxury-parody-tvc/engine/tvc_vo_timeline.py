#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.1 — Voiceover Brief Generator & Frame-Accurate 25fps Timeline Sync CLI.
Pure Python 3 standard library only (calls /opt/homebrew/bin/ffmpeg & /opt/homebrew/bin/ffprobe via subprocess).

Subcommands:
  prepare-brief  Generate slim balanced VO briefs (-50% tokens, per-batch polyphones + sandhi hints) & v2.1 manifest
  sync-timeline  Pre-write gated VO normalization & 25fps timeline_25fps.json + 0ms-overlap dual-track SRTs (--preserve-srt-b)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import re
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR.parent))

from engine import (  # noqa: E402
    ARCHETYPE_PROFILES as ARCHETYPE_METADATA,
    FFMPEG_BIN,
    FFPROBE_BIN,
    FPS,
    TRANSITION_PALETTES,
    VERSION,
    extract_short_topic,
    format_luxury_card_text,
    match_polyphones,
    resolve_duration_bounds,
    resolve_transition_style,
    strip_trailing_punct,
    update_dispatch_manifest,
)

try:
    from engine import detect_sandhi_candidates  # type: ignore[attr-defined]  # noqa: E402
except ImportError:
    _FALLBACK_SANDHI_TERMS: Tuple[str, ...] = (
        "懂老", "老省", "好省", "省里", "省长", "好手", "手感", "老手", "手打", "手洗",
        "小酒", "老酒", "好酒", "酒碗", "小碗", "两碗", "老古", "古董", "古老", "买马",
        "老马", "好马", "水洗", "冷水", "水煮", "水井", "老井", "小米", "米粉", "老粉",
        "好粉", "粉饼", "小饼", "小炒", "老母", "老板", "打扫", "把柄", "五两", "九两",
        "草稿", "小满", "好使", "好懂", "打拐", "老拐",
    )

    def detect_sandhi_candidates(text: str) -> List[str]:
        if not text:
            return []
        found: List[str] = []
        seen: set[str] = set()
        for term in _FALLBACK_SANDHI_TERMS:
            if term in text and term not in seen:
                seen.add(term)
                found.append(term)
        return found


AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aiff", ".aac", ".flac", ".ogg")
MAX_TOTAL_ATEMPO = 1.08
WARN_EXCESS_SEC = 3.0
HYBRID_SOFT_CAP_SEC = 6.0
HYBRID_HARD_CAP_SEC = 6.5


def _truncate_stderr(err: str, max_chars: int = 300) -> str:
    lines = [ln.strip() for ln in (err or "").splitlines() if ln.strip()]
    joined = " | ".join(lines[-3:]) if lines else ""
    if len(joined) > max_chars:
        return "..." + joined[-(max_chars - 3):]
    return joined


def _run_checked_ffmpeg(cmd: List[str], context: str) -> None:
    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        err_s = _truncate_stderr(proc.stderr)
        raise RuntimeError(f"{context} failed (exit {proc.returncode}): {err_s}")


def _resolve_spec_path(spec_arg: str, project_dir: Path) -> Path:
    p = Path(spec_arg)
    if p.is_file():
        return p.resolve()
    p2 = project_dir / spec_arg
    if p2.is_file():
        return p2.resolve()
    raise FileNotFoundError(f"Spec file not found: {spec_arg} (also checked {p2})")


def detect_luxury_lang(text: str, explicit_lang: Optional[str] = None) -> str:
    if explicit_lang and str(explicit_lang).strip():
        return str(explicit_lang).strip()
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh-CN"
    if re.search(r"[A-Za-zÀ-ÿ]{4,}", text):
        return "en-US"
    return "zh-CN"


def probe_audio_info(path: Path) -> Dict[str, Any]:
    """Fast-path pure-stdlib wave.open() (~0.2ms/file vs ~50ms/file ffprobe); falls back to ffprobe for non-WAV."""
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as wf:
                sr = wf.getframerate()
                ch = wf.getnchannels()
                sw = wf.getsampwidth()
                nf = wf.getnframes()
                comptype = wf.getcomptype()
                dur = nf / float(max(1, sr))
                codec = f"pcm_s{sw * 8}le" if comptype == "NONE" else comptype.lower()
                return {"duration": dur, "codec_name": codec, "sample_rate": sr, "channels": ch}
        except (wave.Error, EOFError, OSError):
            pass

    proc = subprocess.run(
        [FFPROBE_BIN, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {path.name}: {_truncate_stderr(proc.stderr)}")
    data = json.loads(proc.stdout)
    astream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    fmt = data.get("format", {})
    dur = float(fmt.get("duration") or astream.get("duration") or 0.0)
    return {
        "duration": dur,
        "codec_name": str(astream.get("codec_name") or ""),
        "sample_rate": int(astream.get("sample_rate") or 0),
        "channels": int(astream.get("channels") or 0),
    }


def probe_duration(path: Path) -> float:
    return float(probe_audio_info(path).get("duration") or 0.0)


def normalize_and_trim_wav(src_audio: Path, dst_wav: Path) -> float:
    """
    Trim leading/trailing silence safely (-55dB reverse threshold + 0.12s apad tail cushion
    to prevent final-syllable clipping) and convert to 48kHz 2ch pcm_s16le atomically.
    """
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_wav = dst_wav.with_name(f".{dst_wav.stem}.{os.getpid()}.norm_tmp.wav")
    try:
        _run_checked_ffmpeg(
            [
                FFMPEG_BIN,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src_audio),
                "-af",
                "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-45dB,"
                "areverse,"
                "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-55dB,"
                "areverse,"
                "apad=pad_dur=0.12",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(tmp_wav),
            ],
            f"normalize_and_trim({src_audio.name})",
        )
        dur = probe_duration(tmp_wav)
        if dur < 0.25:
            _run_checked_ffmpeg(
                [
                    FFMPEG_BIN,
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(src_audio),
                    "-af",
                    "apad=pad_dur=0.12",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-c:a",
                    "pcm_s16le",
                    str(tmp_wav),
                ],
                f"normalize_fallback({src_audio.name})",
            )
            dur = probe_duration(tmp_wav)
        tmp_wav.replace(dst_wav)
        return dur
    finally:
        tmp_wav.unlink(missing_ok=True)


def apply_atempo_inplace(wav_path: Path, factor: float) -> float:
    """Apply conservative single-pass FFmpeg atempo (hard-capped at [0.95, 1.08]) atomically."""
    f = max(0.95, min(MAX_TOTAL_ATEMPO, float(factor)))
    tmp_wav = wav_path.with_name(f".{wav_path.stem}.{os.getpid()}.atempo_tmp.wav")
    try:
        _run_checked_ffmpeg(
            [
                FFMPEG_BIN,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(wav_path),
                "-af",
                f"atempo={f:.5f}",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(tmp_wav),
            ],
            f"apply_atempo({wav_path.name}, {f:.4f})",
        )
        dur = probe_duration(tmp_wav)
        tmp_wav.replace(wav_path)
        return dur
    finally:
        tmp_wav.unlink(missing_ok=True)


def find_candidate_audio(search_dir: Path, cue_id: str) -> Optional[Path]:
    if not search_dir.is_dir():
        return None
    for ext in AUDIO_EXTS:
        p = search_dir / f"{cue_id}{ext}"
        if p.is_file() and p.stat().st_size > 200:
            return p
    return None


def split_director_phrases(text: str, max_chars: int = 16) -> List[str]:
    if not text:
        return []
    cleaned = re.sub(r"^[\[【][^\]】]{1,12}[\]】]\s*", "", text.strip())
    cleaned = cleaned.replace("——", "，").replace("：", "，").replace("；", "，")
    raw_parts = [strip_trailing_punct(p) for p in re.split(r"[，。！？、…\n]+", cleaned) if strip_trailing_punct(p)]
    phrases: List[str] = []
    for p in raw_parts:
        p = re.sub(r"[「」『』“”\"'()（）]", "", p).strip()
        if not p:
            continue
        if len(p) <= max_chars:
            phrases.append(p)
        else:
            # Recursively bisect so long unpunctuated clauses never overflow max_chars
            stack = [p]
            while stack:
                seg = stack.pop(0)
                if len(seg) <= max_chars:
                    phrases.append(seg)
                else:
                    mid = len(seg) // 2
                    stack.insert(0, seg[mid:].strip())
                    stack.insert(0, seg[:mid].strip())
    return [p for p in phrases if p]


def ms_to_srt_ts(ms: int) -> str:
    ms = max(0, int(ms))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def _all_sections(spec: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    secs: List[Tuple[str, Dict[str, Any]]] = []
    if "cold_open" in spec and isinstance(spec["cold_open"], dict):
        secs.append(("COLD_OPEN", spec["cold_open"]))
    for idx, act in enumerate(spec.get("acts") or [], start=1):
        secs.append((str(act.get("act_id") or f"ACT_{idx}"), act))
    return secs


def _balanced_batches(items: List[Dict[str, Any]], max_size: int) -> List[List[Dict[str, Any]]]:
    """Split cues evenly across ceil(N/max_size) batches (e.g. 22 cues -> [11, 11] instead of [20, 2])."""
    if not items:
        return [[]]
    max_size = max(1, int(max_size))
    n_batches = int(math.ceil(len(items) / max_size))
    base, rem = divmod(len(items), n_batches)
    batches: List[List[Dict[str, Any]]] = []
    idx = 0
    for b in range(n_batches):
        sz = base + (1 if b < rem else 0)
        batches.append(items[idx : idx + sz])
        idx += sz
    return batches


# ---------------------------------------------------------------------------
# Subcommand 1: prepare-brief (Slim -50% + Per-Batch Polyphones & Sandhi + Balanced Batches)
# ---------------------------------------------------------------------------
def _collect_pronunciation_entries(spec: Dict[str, Any], spoken_texts: List[str]) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    seen_keys: set[str] = set()

    # 1. Spec-declared terroir_research.polyphone_pronunciations
    terroir = spec.get("terroir_research") or {}
    for item in terroir.get("polyphone_pronunciations") or []:
        if isinstance(item, dict):
            term = str(item.get("term") or item.get("word") or item.get("phrase") or item.get("char") or "").strip()
            reading = str(item.get("pinyin") or item.get("reading") or item.get("pronunciation") or item.get("note") or "").strip()
            if term and term not in seen_keys:
                seen_keys.add(term)
                rows.append({"term": term, "reading": reading or "见项目考据注释", "source": "spec"})
        elif isinstance(item, str) and item.strip():
            key = item.strip()[:24]
            if key not in seen_keys:
                seen_keys.add(key)
                rows.append({"term": item.strip(), "reading": "考据校准", "source": "spec"})

    # 2. Legacy spec.pronunciation_notes
    for note in spec.get("pronunciation_notes") or []:
        s = str(note).strip()
        if s and s[:24] not in seen_keys:
            seen_keys.add(s[:24])
            rows.append({"term": s, "reading": "spec注释", "source": "spec"})

    # 3. Auto-matched POLYPHONE_DICT
    for term, desc in match_polyphones(spoken_texts):
        if term not in seen_keys:
            seen_keys.add(term)
            rows.append({"term": term, "reading": desc, "source": "dict"})

    return rows


def _filter_batch_pronunciations(all_rows: List[Dict[str, str]], batch_cues: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Keep ONLY pronunciation entries actually appearing in this batch's spoken texts."""
    blob = "\n".join(str(c.get("spoken_text") or "") for c in batch_cues)
    if not blob:
        return []
    hits: List[Dict[str, str]] = []
    for r in all_rows:
        term = str(r.get("term") or "").strip()
        if not term:
            continue
        if term in blob:
            hits.append(r)
        else:
            # Handle legacy free-text notes like "熨帖读 yù tiē" by checking leading CJK token
            m = re.match(r"^([\u4e00-\u9fff]{2,6})", term)
            if m and m.group(1) in blob:
                hits.append(r)
    return hits


def cmd_prepare_brief(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    timeline_path = project_dir / "timeline_25fps.json"
    timeline = json.loads(timeline_path.read_text(encoding="utf-8")) if timeline_path.is_file() else None
    tl_shots = (
        {ev["shot_id"]: ev for ev in timeline.get("events", []) if ev.get("event_type") == "shot"}
        if timeline
        else {}
    )

    redub_dir = project_dir / "redub_kit"
    new_vo_dir = redub_dir / "new_vo"
    new_vo_dir.mkdir(parents=True, exist_ok=True)

    sections = _all_sections(spec)
    all_shot_ids = [s["shot_id"] for _, sec in sections for s in sec.get("shots") or []]
    last_shot_id = all_shot_ids[-1] if all_shot_ids else ""

    archetype = str(spec.get("archetype") or "atelier_sculpture_design")
    arch_meta = ARCHETYPE_METADATA.get(archetype, {})
    brand = spec.get("brand_vi") or {}
    titles = spec.get("titles") or {}
    outer_title = str(titles.get("outer_title") or spec.get("project_slug") or project_dir.name)

    cues: List[Dict[str, Any]] = []
    spoken_texts: List[str] = []

    for sec_id, sec in sections:
        sec_title = str(sec.get("act_title") or sec_id)
        for shot in sec.get("shots") or []:
            sid = str(shot["shot_id"])
            is_endcard = (sid == last_shot_id) or bool(shot.get("is_endcard", False))
            tl_ev = tl_shots.get(sid, {})
            d_vo = str(shot.get("director_vo") or "").strip()
            l_vo = str(shot.get("luxury_vo") or "").strip()

            if d_vo:
                spoken_texts.append(d_vo)
                if sid == "S01":
                    style_code = "A-S01"
                    style_a = "黄金冷开场(净时长2.1~2.7s)：冷面松弛干声，平静笃定不嬉笑"
                elif shot.get("mode") == "hybrid" or d_vo.endswith(("：", "——")):
                    style_code = "A-递"
                    style_a = "冷静拆解男中音，句尾自然悬停递麦给B轨"
                else:
                    style_code = "A-主"
                    style_a = "王左冷面吐槽男中音(4.1~4.5字/秒)，反转前微顿0.15s"

                cues.append(
                    {
                        "cue_index": len(cues) + 1,
                        "cue_id": f"{sid}_A",
                        "shot_id": sid,
                        "section_id": sec_id,
                        "section_title": sec_title,
                        "track": "A_DIRECTOR",
                        "is_endcard": False,
                        "language_code": "zh-CN",
                        "recommended_gemini_voice": "Charon",
                        "alternate_voice": "Puck",
                        "style_code": style_code,
                        "style_instruction": style_a,
                        "spoken_text": d_vo,
                        "visual_context": str(shot.get("visual_description") or ""),
                        "target_wav_abs": str(new_vo_dir / f"{sid}_A.wav"),
                        "target_wav_rel": f"redub_kit/new_vo/{sid}_A.wav",
                        "ref_duration_sec": float(tl_ev.get("dur_a_sec") or 0.0),
                    }
                )

            if l_vo:
                spoken_texts.append(l_vo)
                b_lang = str(tl_ev.get("b_lang") or detect_luxury_lang(l_vo, shot.get("luxury_vo_lang")))
                track_code = "B_LUXURY_CN" if b_lang == "zh-CN" else f"B_LUXURY_{b_lang.split('-')[0].upper()}"
                if is_endcard:
                    style_code = "B-落"
                    style_b = f"终极落版男低音({b_lang})：极度低沉如钟鸣，缓慢庄严一字一顿干声"
                else:
                    style_code = "B-奢"
                    style_b = f"顶奢史诗男低音({b_lang})：低沉浑厚慢25%，庄重不笑场干声"
                cues.append(
                    {
                        "cue_index": len(cues) + 1,
                        "cue_id": f"{sid}_B",
                        "shot_id": sid,
                        "section_id": sec_id,
                        "section_title": sec_title,
                        "track": track_code,
                        "is_endcard": is_endcard,
                        "language_code": b_lang,
                        "recommended_gemini_voice": "Orus",
                        "alternate_voice": "Fenrir",
                        "style_code": style_code,
                        "style_instruction": style_b,
                        "spoken_text": l_vo,
                        "visual_context": str(shot.get("visual_description") or ""),
                        "target_wav_abs": str(new_vo_dir / f"{sid}_B.wav"),
                        "target_wav_rel": f"redub_kit/new_vo/{sid}_B.wav",
                        "ref_duration_sec": float(tl_ev.get("dur_b_sec") or 0.0),
                    }
                )

    pron_rows = _collect_pronunciation_entries(spec, spoken_texts)
    sandhi_all = detect_sandhi_candidates("\n".join(spoken_texts))
    max_per_batch = max(1, int(args.max_cues_per_batch))
    batches = _balanced_batches(cues, max_per_batch)

    track_counts: Dict[str, int] = {}
    for c in cues:
        track_counts[c["track"]] = track_counts.get(c["track"], 0) + 1

    manifest = {
        "schema_version": "2.1",
        "engine_version": VERSION,
        "recommended_model": "Carbon",
        "project_slug": str(spec.get("project_slug") or project_dir.name),
        "project_title": f"{outer_title} ({brand.get('brand_name_en', '')} · {brand.get('brand_name_cn', '')})",
        "project_dir": str(project_dir),
        "output_vo_dir": str(new_vo_dir),
        "total_cues": len(cues),
        "max_cues_per_batch": max_per_batch,
        "batch_count": len(batches),
        "batch_sizes": [len(b) for b in batches],
        "track_counts": track_counts,
        "voice_casting": {
            "A_DIRECTOR": {"primary": "Charon", "alternate": "Puck", "note": arch_meta.get("voice_a", "导演干声")},
            "B_LUXURY": {"primary": "Orus", "alternate": "Fenrir", "note": arch_meta.get("voice_b", "顶奢男低音干声")},
        },
        "polyphone_table": pron_rows,
        "sandhi_candidates": sandhi_all,
        "cues": cues,
    }
    manifest_path = redub_dir / "cues_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _render_slim_brief_md(batch_cues: List[Dict[str, Any]], batch_idx: int, total_batches: int) -> str:
        batch_label = f"B{batch_idx}/{total_batches} · {len(batch_cues)}条" if total_batches > 1 else f"全量 {len(batch_cues)}条"
        batch_prons = _filter_batch_pronunciations(pron_rows, batch_cues)
        batch_blob = "\n".join(str(c.get("spoken_text") or "") for c in batch_cues)
        batch_sandhi = detect_sandhi_candidates(batch_blob)

        lines: List[str] = [
            f"# VO 配音任务（{extract_short_topic(spec, 12)} · {batch_label}）",
            "",
            f"- 输出：`{new_vo_dir}/<cue_id>.wav`（24k/48kHz 纯净人声干声 PCM WAV，零 BGM/零重混响）。",
            "- 纪律：先全量落盘本批 WAV，严禁做 F0/频谱分析；`S01_A` 净时长 `2.1~2.7s`；末行仅输出 `DONE`。",
            f"- 选角：A轨 **`Charon`**(备 `Puck`) · B轨 **`Orus`**(备 `Fenrir`)；代码：`A-S01`=冷开场2.1~2.7s | `A-主`=冷面吐槽4.3字/s | `A-递`=悬停递麦 | `B-奢`=慢25%史诗低音 | `B-落`=终极落版慢顿。",
        ]
        if batch_prons:
            pron_s = "；".join(f"`{r['term']}`={r['reading']}" for r in batch_prons)
            lines.append(f"- 本批多音字强制校准：{pron_s}")
        if batch_sandhi:
            lines.append(f"- 本批连续三声变调提示：{'、'.join(f'`{s}`' for s in batch_sandhi)}（前字自然上扬变阳平，勿生硬拆读）")

        lines.extend(
            [
                "",
                "| # | 文件 | 音色/语种/态 | 播读原文（一字不改） |",
                "| :---: | :--- | :--- | :--- |",
            ]
        )
        for c in batch_cues:
            ec = "★" if c.get("is_endcard") else ""
            txt = c["spoken_text"]
            inline_hits = [r["term"] for r in batch_prons if r["term"] in txt]
            hint = f" *(校准:{','.join(inline_hits)})*" if inline_hits else ""
            lines.append(
                f"| {c['cue_index']:02d} | `{c['cue_id']}.wav` | **{c['recommended_gemini_voice']}** `{c['language_code']}` `{c['style_code']}`{ec} | {txt}{hint} |"
            )

        lines.extend(["", f"全部 {len(batch_cues)} 个 WAV 非空落盘后，末行仅输出：", "", "DONE"])
        return "\n".join(lines) + "\n"

    # Prune stale batch brief files from earlier runs
    for stale_bp in redub_dir.glob("00_GEMINI_APP_VO_BRIEF_batch*.md"):
        stale_bp.unlink(missing_ok=True)

    main_brief_path = redub_dir / "00_GEMINI_APP_VO_BRIEF.md"
    main_brief_path.write_text(_render_slim_brief_md(batches[0], 1, len(batches)), encoding="utf-8")
    short_topic = extract_short_topic(spec, max_chars=12)
    vo_dispatches: List[Dict[str, Any]] = []

    if len(batches) > 1:
        for b_idx, b_cues in enumerate(batches, start=1):
            bp = redub_dir / f"00_GEMINI_APP_VO_BRIEF_batch{b_idx}.md"
            bp.write_text(_render_slim_brief_md(b_cues, b_idx, len(batches)), encoding="utf-8")
            suffix = f"VO-B{b_idx}"
            title = f"{extract_short_topic(spec, max_chars=max(4, 24 - len(suffix) - 1))}·{suffix}"[:24]
            vo_dispatches.append(
                {
                    "stage": f"vo_B{b_idx}",
                    "batch_id": f"B{b_idx}",
                    "dir": str(project_dir),
                    "brief_path": str(bp),
                    "title": title,
                    "model": "Carbon",
                    "task_type": "code",
                    "timeout_min": 25,
                    "cue_ids": [c["cue_id"] for c in b_cues],
                }
            )
    else:
        suffix = "VO-B1"
        title = f"{extract_short_topic(spec, max_chars=max(4, 24 - len(suffix) - 1))}·{suffix}"[:24]
        vo_dispatches.append(
            {
                "stage": "vo_B1",
                "batch_id": "B1",
                "dir": str(project_dir),
                "brief_path": str(main_brief_path),
                "title": title,
                "model": "Carbon",
                "task_type": "code",
                "timeout_min": 25,
                "cue_ids": [c["cue_id"] for c in batches[0]],
            }
        )

    # Pure GeminiAppPlugin v2.1 VO dispatch manifest (NO deprecated `timeout` key!)
    vo_manifest_path = redub_dir / "dispatch_manifest_vo.json"
    vo_manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "2.1",
                "engine_version": VERSION,
                "topic": short_topic,
                "total_cues": len(cues),
                "batch_count": len(batches),
                "batch_sizes": [len(b) for b in batches],
                "dispatches": vo_dispatches,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    update_dispatch_manifest(project_dir / "docs", "vo", vo_dispatches)

    print(
        f"✅ prepare-brief | {len(cues)} cues -> {len(batches)} balanced batch(es) ({[len(b) for b in batches]}) | "
        f"vo_manifest={vo_manifest_path}"
    )
    return 0


# ---------------------------------------------------------------------------
# Subcommand 2: sync-timeline (Pre-Write Validation + Hybrid >6.0s + --preserve-srt-b)
# ---------------------------------------------------------------------------
def _load_norm_cache(vo_raw_dir: Path) -> Dict[str, Any]:
    cp = vo_raw_dir / ".vo_norm_cache.json"
    if cp.is_file():
        try:
            data = json.loads(cp.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _save_norm_cache(vo_raw_dir: Path, cache: Dict[str, Any]) -> None:
    cp = vo_raw_dir / ".vo_norm_cache.json"
    tmp = vo_raw_dir / f".vo_norm_cache.{os.getpid()}.tmp.json"
    tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(cp)


def _stage_prepare_vo_wav(
    cue_id: str,
    vo_raw_dir: Path,
    search_dirs: List[Path],
    norm_cache: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Prepare a cue WAV non-destructively (staging into hidden `.stage_<pid>.wav` whenever conversion is needed)
    so pre-write duration gates can abort cleanly with ZERO mutation to `assets/vo_raw/*.wav`!
    """
    dst_wav = vo_raw_dir / f"{cue_id}.wav"
    stage_wav = vo_raw_dir / f".{cue_id}.{os.getpid()}.stage_tmp.wav"
    cache_rec = (norm_cache or {}).get(cue_id)

    for sdir in search_dirs:
        if sdir.resolve() == vo_raw_dir.resolve():
            continue
        cand = find_candidate_audio(sdir, cue_id)
        if cand is not None:
            st = cand.stat()
            prev_atempo = float(cache_rec.get("atempo", 1.0)) if isinstance(cache_rec, dict) else 1.0
            sig: Dict[str, Any] = {
                "src": str(cand.resolve()),
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "atempo": 1.0,
            }
            if (
                isinstance(cache_rec, dict)
                and cache_rec.get("src") == sig["src"]
                and cache_rec.get("size") == sig["size"]
                and cache_rec.get("mtime_ns") == sig["mtime_ns"]
                and prev_atempo <= 1.0001
                and dst_wav.is_file()
                and dst_wav.stat().st_size > 200
            ):
                info = probe_audio_info(dst_wav)
                if info["codec_name"] == "pcm_s16le" and info["sample_rate"] == 48000 and info["channels"] == 2 and info["duration"] > 0.1:
                    dst_st = dst_wav.stat()
                    sig["dst_size"] = dst_st.st_size
                    sig["dst_mtime_ns"] = dst_st.st_mtime_ns
                    return {
                        "cue_id": cue_id,
                        "dst": dst_wav,
                        "staged": None,
                        "duration": info["duration"],
                        "converted": False,
                        "cache_entry": sig,
                        "prior_atempo": 1.0,
                    }
            # Stage normalization cleanly without mutating existing dst_wav yet
            dur = normalize_and_trim_wav(cand, stage_wav)
            return {
                "cue_id": cue_id,
                "dst": dst_wav,
                "staged": stage_wav,
                "duration": dur,
                "converted": True,
                "cache_entry": sig,
                "prior_atempo": 1.0,
            }

    if dst_wav.is_file() and dst_wav.stat().st_size > 200:
        info = probe_audio_info(dst_wav)
        if info["codec_name"] == "pcm_s16le" and info["sample_rate"] == 48000 and info["channels"] == 2 and info["duration"] > 0.1:
            dst_st = dst_wav.stat()
            prior_at = 1.0
            if (
                isinstance(cache_rec, dict)
                and cache_rec.get("dst_size") == dst_st.st_size
                and cache_rec.get("dst_mtime_ns") == dst_st.st_mtime_ns
            ):
                prior_at = max(1.0, float(cache_rec.get("atempo", 1.0)))
            rec = dict(cache_rec) if isinstance(cache_rec, dict) else {}
            rec.update({"dst_size": dst_st.st_size, "dst_mtime_ns": dst_st.st_mtime_ns, "atempo": prior_at})
            return {
                "cue_id": cue_id,
                "dst": dst_wav,
                "staged": None,
                "duration": info["duration"],
                "converted": False,
                "cache_entry": rec,
                "prior_atempo": prior_at,
            }
        dur = normalize_and_trim_wav(dst_wav, stage_wav)
        return {
            "cue_id": cue_id,
            "dst": dst_wav,
            "staged": stage_wav,
            "duration": dur,
            "converted": True,
            "cache_entry": {"atempo": 1.0},
            "prior_atempo": 1.0,
        }

    alt = find_candidate_audio(vo_raw_dir, cue_id)
    if alt is not None:
        dur = normalize_and_trim_wav(alt, stage_wav)
        return {
            "cue_id": cue_id,
            "dst": dst_wav,
            "staged": stage_wav,
            "duration": dur,
            "converted": True,
            "cache_entry": {"atempo": 1.0},
            "prior_atempo": 1.0,
        }

    raise FileNotFoundError(f"Missing voiceover audio for cue '{cue_id}'")


def _compute_shot_layout(
    shot: Dict[str, Any],
    is_last_shot: bool,
    dur_a: float,
    dur_b: float,
    tighten_visual_slack: bool = False,
) -> Tuple[int, float, Optional[float], Optional[float]]:
    """
    Compute compact v2 shot timing:
      - Pure A: +0.24s (lead 0.08 + tail 0.16; S01: lead 0.10 + tail 0.14)
      - Pure B: +0.40s (lead 0.14 + tail 0.26)
      - Hybrid: +0.48s (lead 0.08 + gap 0.20 + tail 0.20)
      - Endcard: +1.00s (Pure B: lead 0.35 + tail 0.65; Hybrid: lead 0.08 + gap 0.22 + tail 0.70)
    """
    sid = str(shot["shot_id"])
    d_vo = str(shot.get("director_vo") or "").strip()
    l_vo = str(shot.get("luxury_vo") or "").strip()
    spec_dur = float(shot.get("duration_sec") or 3.0)

    if d_vo and l_vo:
        if is_last_shot:
            lead_a, gap_ab, tail_b = 0.08, 0.22, 0.70
        else:
            lead_a, gap_ab, tail_b = 0.08, 0.20, 0.20
        min_audio_dur = lead_a + dur_a + gap_ab + dur_b + tail_b
        base_dur = max(1.60, min_audio_dur) if tighten_visual_slack else max(spec_dur, min_audio_dur)
        frames = int(math.ceil(base_dur * FPS))
        final_dur = frames / FPS
        a_off = lead_a
        b_off = round((lead_a + dur_a + gap_ab) * FPS) / FPS
        return frames, final_dur, a_off, b_off

    if d_vo:
        if sid == "S01":
            lead_a, tail_a = 0.10, 0.14
            min_audio_dur = lead_a + dur_a + tail_a
            s01_floor = min(max(3.80, spec_dur), 4.20)
            base_dur = max(s01_floor, min_audio_dur)
        else:
            lead_a, tail_a = 0.08, 0.16
            min_audio_dur = lead_a + dur_a + tail_a
            base_dur = max(1.60, min_audio_dur) if tighten_visual_slack else max(spec_dur, min_audio_dur)
        frames = int(math.ceil(base_dur * FPS))
        final_dur = frames / FPS
        return frames, final_dur, lead_a, None

    if l_vo:
        if is_last_shot:
            lead_b, tail_b = 0.35, 0.65
        else:
            lead_b, tail_b = 0.14, 0.26
        min_audio_dur = lead_b + dur_b + tail_b
        base_dur = max(1.60, min_audio_dur) if tighten_visual_slack else max(spec_dur, min_audio_dur)
        frames = int(math.ceil(base_dur * FPS))
        final_dur = frames / FPS
        return frames, final_dur, None, lead_b

    # Silent visual breathing shot
    base_dur = max(1.50, min(spec_dur, 3.0)) if tighten_visual_slack else spec_dur
    frames = max(1, int(round(base_dur * FPS)))
    return frames, frames / FPS, None, None


def _build_timeline_and_srts(
    project_dir: Path,
    spec: Dict[str, Any],
    cue_durations: Dict[str, float],
    min_dur: float,
    max_dur: float,
    tighten_visual_slack: bool = False,
) -> Tuple[Dict[str, Any], List[Tuple[int, int, str]], List[Tuple[int, int, str]]]:
    sections = _all_sections(spec)
    all_shot_ids = [s["shot_id"] for _, sec in sections for s in sec.get("shots") or []]
    last_shot_id = all_shot_ids[-1] if all_shot_ids else ""

    archetype = str(spec.get("archetype") or "atelier_sculpture_design")
    archetype_label = str(
        spec.get("archetype_label") or ARCHETYPE_METADATA.get(archetype, {}).get("label", archetype)
    )
    trans = resolve_transition_style(spec)
    shutter_frames = int(trans["frames"])

    brand_vi = dict(spec.get("brand_vi") or {})
    endcard_baked = bool(brand_vi.get("endcard_has_baked_slogan", False))
    brand_vi["endcard_has_baked_slogan"] = endcard_baked

    clips_dir = project_dir / "assets" / "clips"
    events: List[Dict[str, Any]] = []
    srt_a_cues: List[Tuple[int, int, str]] = []
    srt_b_cues: List[Tuple[int, int, str]] = []

    cur_frame = 0
    shutter_idx = 0

    for sec_idx, (sec_id, sec) in enumerate(sections):
        sec_title = str(sec.get("act_title") or sec_id)
        bgm_cue = str(sec.get("bgm_cue") or "")
        is_montage = bool(sec.get("is_montage_act", False))

        for shot in sec.get("shots") or []:
            sid = str(shot["shot_id"])
            is_last_shot = (sid == last_shot_id) or bool(shot.get("is_endcard", False))
            d_vo = str(shot.get("director_vo") or "").strip()
            l_vo = str(shot.get("luxury_vo") or "").strip()
            l_card = str(shot.get("luxury_card") or "").strip()

            dur_a = cue_durations.get(f"{sid}_A", 0.0) if d_vo else 0.0
            wav_a_rel = f"assets/vo_raw/{sid}_A.wav" if d_vo else None

            dur_b = cue_durations.get(f"{sid}_B", 0.0) if l_vo else 0.0
            wav_b_rel = f"assets/vo_raw/{sid}_B.wav" if l_vo else None
            b_lang = detect_luxury_lang(l_vo, shot.get("luxury_vo_lang")) if l_vo else "zh-CN"
            is_foreign_b = bool(l_vo and b_lang != "zh-CN")

            shot_frames, final_dur, a_off, b_off = _compute_shot_layout(
                shot, is_last_shot, dur_a, dur_b, tighten_visual_slack=tighten_visual_slack
            )
            shot_start_sec = cur_frame / FPS

            # Build luxury_card_cue first so director_subtitles can strictly avoid ANY overlap
            luxury_card_cue: Optional[Dict[str, Any]] = None
            if l_card:
                if b_off is not None:
                    card_start = max(0.0, b_off - 0.04)
                elif a_off is not None:
                    card_start = min(final_dur - 0.40, a_off + dur_a + 0.10)
                else:
                    card_start = 0.12
                card_end = max(card_start + 0.25, final_dur - 0.06)
                card_end = min(card_end, final_dur - 0.04)
                luxury_card_cue = {
                    "text": l_card,
                    "offset_start_sec": round(card_start, 3),
                    "offset_end_sec": round(card_end, 3),
                    "suppress_visual_overlay": bool(is_last_shot and endcard_baked),
                }

            # Build director_subtitles (strictly before luxury_card_cue.offset_start_sec - 0.05)
            phrases_a = split_director_phrases(d_vo)
            sub_cues_a: List[Dict[str, Any]] = []
            if phrases_a and a_off is not None:
                hard_cap = final_dur - 0.04
                if luxury_card_cue is not None:
                    hard_cap = min(hard_cap, luxury_card_cue["offset_start_sec"] - 0.05)
                elif b_off is not None:
                    hard_cap = min(hard_cap, b_off - 0.05)
                avail_span = max(0.20, hard_cap - a_off)
                span_a = min(max(dur_a, 0.35), avail_span)

                total_chars = sum(len(p) for p in phrases_a) or 1
                t_cursor = a_off
                for idx_p, ph in enumerate(phrases_a):
                    ph_dur = span_a * (len(ph) / total_chars)
                    if idx_p == len(phrases_a) - 1:
                        t_end = min(a_off + span_a + 0.06, hard_cap)
                    else:
                        t_end = min(t_cursor + ph_dur, hard_cap)
                    if t_end <= t_cursor + 0.04:
                        t_end = min(t_cursor + 0.04, hard_cap)
                    if t_end > t_cursor:
                        sub_cues_a.append(
                            {
                                "text": ph,
                                "offset_start_sec": round(t_cursor, 3),
                                "offset_end_sec": round(t_end, 3),
                            }
                        )
                    t_cursor = t_end

            # Append to global SRT tracks with strict integer ms non-overlap
            for sc in sub_cues_a:
                s_ms = int(round((shot_start_sec + sc["offset_start_sec"]) * 1000))
                e_ms = int(round((shot_start_sec + sc["offset_end_sec"]) * 1000))
                if srt_a_cues and s_ms < srt_a_cues[-1][1]:
                    s_ms = srt_a_cues[-1][1]
                if e_ms > s_ms:
                    srt_a_cues.append((s_ms, e_ms, sc["text"]))

            if luxury_card_cue is not None:
                s_ms = int(round((shot_start_sec + luxury_card_cue["offset_start_sec"]) * 1000))
                e_ms = int(round((shot_start_sec + luxury_card_cue["offset_end_sec"]) * 1000))
                if srt_a_cues and s_ms < srt_a_cues[-1][1]:
                    s_ms = srt_a_cues[-1][1]
                if srt_b_cues and s_ms < srt_b_cues[-1][1]:
                    s_ms = srt_b_cues[-1][1]
                if e_ms > s_ms:
                    srt_b_cues.append((s_ms, e_ms, format_luxury_card_text(luxury_card_cue["text"], archetype)))

            # STATIC end_image_rel binding from spec.json (NEVER nulled out by .exists()!)
            if shot.get("end_image_rel"):
                end_image_rel: Optional[str] = str(shot["end_image_rel"])
            elif shot.get("end_frame_prompt_en"):
                end_image_rel = f"assets/frames/{sid}_end.jpg"
            elif (project_dir / "assets" / "frames" / f"{sid}_end.jpg").is_file():
                end_image_rel = f"assets/frames/{sid}_end.jpg"
            else:
                end_image_rel = None

            clip_file = clips_dir / f"{sid}.mp4"
            has_clip = clip_file.is_file() and clip_file.stat().st_size > 1024

            explicit_image_rel = str(shot.get("image_rel") or "").strip()
            if is_last_shot and not endcard_baked:
                if not explicit_image_rel:
                    img_rel = f"assets/frames/{sid}.jpg"
                    bg_img_rel: Optional[str] = f"assets/frames/{sid}_bg.jpg"
                elif explicit_image_rel.endswith("_bg.jpg"):
                    img_rel = f"assets/frames/{sid}.jpg"
                    bg_img_rel = explicit_image_rel
                else:
                    img_rel = explicit_image_rel
                    bg_img_rel = str(shot.get("bg_image_rel") or f"assets/frames/{sid}_bg.jpg").strip()
            else:
                img_rel = explicit_image_rel or f"assets/frames/{sid}.jpg"
                bg_img_rel = str(shot.get("bg_image_rel") or "").strip() or None

            events.append(
                {
                    "event_type": "shot",
                    "section_id": sec_id,
                    "section_title": sec_title,
                    "bgm_cue": bgm_cue,
                    "is_montage_act": is_montage,
                    "shot_id": sid,
                    "is_endcard": is_last_shot,
                    "endcard_has_baked_slogan": endcard_baked,
                    "mode": str(shot.get("mode") or ("hybrid" if (d_vo and l_vo) else ("director" if d_vo else ("luxury" if l_vo else "silent")))),
                    "start_frame": cur_frame,
                    "duration_frames": shot_frames,
                    "end_frame": cur_frame + shot_frames,
                    "start_sec": round(cur_frame / FPS, 3),
                    "duration_sec": round(final_dur, 3),
                    "end_sec": round((cur_frame + shot_frames) / FPS, 3),
                    "image_rel": img_rel,
                    "bg_image_rel": bg_img_rel,
                    "end_image_rel": end_image_rel,
                    "clip_rel": f"assets/clips/{sid}.mp4" if has_clip else None,
                    "clip_frames_dir_rel": f"assets/clip_frames/{sid}" if has_clip else None,
                    "shot_scale": str(shot.get("shot_scale") or ""),
                    "camera_motion": str(shot.get("camera_motion") or ""),
                    "visual_description": str(shot.get("visual_description") or ""),
                    "foley_sfx": str(shot.get("foley_sfx") or ""),
                    "match_cut_note": str(shot.get("match_cut_note") or ""),
                    "director_vo": d_vo,
                    "luxury_vo": l_vo,
                    "luxury_card": l_card,
                    "b_lang": b_lang,
                    "is_foreign_b": is_foreign_b,
                    "wav_a_rel": wav_a_rel,
                    "dur_a_sec": round(dur_a, 3),
                    "a_start_offset_sec": a_off,
                    "wav_b_rel": wav_b_rel,
                    "dur_b_sec": round(dur_b, 3),
                    "b_start_offset_sec": b_off,
                    "director_subtitles": sub_cues_a,
                    "luxury_card_cue": luxury_card_cue,
                }
            )
            cur_frame += shot_frames

        if sec_idx < len(sections) - 1 and sec.get("shutter_after", True) and shutter_frames > 0:
            shutter_idx += 1
            events.append(
                {
                    "event_type": "shutter",
                    "shutter_id": f"T{shutter_idx}",
                    "preset": trans["preset"],
                    "after_section": sec_id,
                    "next_section": sections[sec_idx + 1][0],
                    "start_frame": cur_frame,
                    "duration_frames": shutter_frames,
                    "end_frame": cur_frame + shutter_frames,
                    "start_sec": round(cur_frame / FPS, 3),
                    "duration_sec": round(shutter_frames / FPS, 3),
                    "end_sec": round((cur_frame + shutter_frames) / FPS, 3),
                    "primary_hex": trans["primary_hex"],
                    "secondary_hex": trans["secondary_hex"],
                    "flash_hex": trans["flash_hex"],
                    "description": trans["description"],
                    "foley_sfx": trans["foley_sfx"],
                }
            )
            cur_frame += shutter_frames

    style_block = {
        "preset": trans["preset"],
        "frames": shutter_frames,
        "primary_hex": trans["primary_hex"],
        "secondary_hex": trans["secondary_hex"],
        "flash_hex": trans["flash_hex"],
        "description": trans["description"],
    }

    timeline = {
        "schema_version": "2.0",
        "project_slug": str(spec.get("project_slug") or project_dir.name),
        "archetype": archetype,
        "archetype_label": archetype_label,
        "duration_bounds_sec": {"min": min_dur, "max": max_dur},
        "titles": spec.get("titles") or {},
        "humble_item": spec.get("humble_item") or {},
        "brand_vi": brand_vi,
        "transition_style": style_block,
        "shutter_style": dict(style_block),
        "transition_palettes": {
            k: {
                "preset": v["preset"],
                "frames": int(v["frames"]),
                "primary_hex": v["primary_hex"],
                "secondary_hex": v["secondary_hex"],
                "flash_hex": v["flash_hex"],
            }
            for k, v in TRANSITION_PALETTES.items()
        },
        "fps": FPS,
        "width": 1920,
        "height": 1080,
        "total_frames": cur_frame,
        "total_duration_sec": round(cur_frame / FPS, 3),
        "cover_hero_rel": str(spec.get("cover_hero_rel") or "assets/frames/COVER_HERO.jpg"),
        "events": events,
    }
    return timeline, srt_a_cues, srt_b_cues


def _assert_zero_srt_overlap(cues_a: List[Tuple[int, int, str]], cues_b: List[Tuple[int, int, str]]) -> None:
    for ia, (sa, ea, ta) in enumerate(cues_a):
        for ib, (sb, eb, tb) in enumerate(cues_b):
            if min(ea, eb) > max(sa, sb):
                raise RuntimeError(
                    f"SRT overlap detected: A#{ia+1}({sa}-{ea}ms '{ta}') vs B#{ib+1}({sb}-{eb}ms '{tb}')"
                )
    for track_name, cues in (("A", cues_a), ("B", cues_b)):
        for i in range(len(cues) - 1):
            if cues[i][1] > cues[i + 1][0]:
                raise RuntimeError(f"SRT internal overlap on Track {track_name} between #{i+1} and #{i+2}")


def _write_srt_atomic(path: Path, cues: List[Tuple[int, int, str]]) -> None:
    blocks: List[str] = []
    for idx, (s_ms, e_ms, text) in enumerate(cues, start=1):
        blocks.append(f"{idx}\n{ms_to_srt_ts(s_ms)} --> {ms_to_srt_ts(e_ms)}\n{text}")
    content = ("\n\n".join(blocks) + "\n") if blocks else ""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def _print_top5_longest(shots_ev: List[Dict[str, Any]], excess_sec: float) -> None:
    top5 = sorted(shots_ev, key=lambda e: float(e.get("duration_sec") or 0.0), reverse=True)[:5]
    need_trim_cjk = max(4, int(math.ceil(max(0.5, excess_sec) * 4.0)))
    print(f"   Top-5 最长镜头（建议删减约 {need_trim_cjk} 汉字后重录）：", file=sys.stderr)
    top5_sum = max(1.0, sum(float(x.get("duration_sec") or 0.0) for x in top5))
    for s in top5:
        vo_txt = (s.get("director_vo") or "") + (s.get("luxury_vo") or "")
        cjk_n = len(re.findall(r"[\u4e00-\u9fff]", vo_txt))
        trim_s = max(2, int(round((float(s["duration_sec"]) / top5_sum) * need_trim_cjk)))
        print(
            f"   - {s['shot_id']} [{s.get('mode', '?')}]: {s['duration_sec']:.2f}s "
            f"({cjk_n}字, 建议删约 {trim_s} 字) | {vo_txt[:36]}",
            file=sys.stderr,
        )


def cmd_sync_timeline(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = _resolve_spec_path(args.spec, project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    min_dur, max_dur = resolve_duration_bounds(spec, None, args.min_duration_sec, args.max_duration_sec)
    # D6: Hard-lock maximum single-pass total speedup <= 1.08x (zero stacked double-atempo!)
    max_atempo = max(1.0, min(MAX_TOTAL_ATEMPO, float(args.auto_atempo)))

    vo_raw_dir = project_dir / "assets" / "vo_raw"
    vo_raw_dir.mkdir(parents=True, exist_ok=True)
    search_dirs: List[Path] = []
    if args.vo_src:
        search_dirs.append(Path(args.vo_src).resolve())
    redub_new_vo = project_dir / "redub_kit" / "new_vo"
    if redub_new_vo.is_dir():
        search_dirs.append(redub_new_vo)

    sections = _all_sections(spec)
    all_shots = [shot for _, sec in sections for shot in (sec.get("shots") or [])]
    last_shot_id = all_shots[-1]["shot_id"] if all_shots else ""

    expected_cids: List[str] = []
    for shot in all_shots:
        sid = str(shot["shot_id"])
        if str(shot.get("director_vo") or "").strip():
            expected_cids.append(f"{sid}_A")
        if str(shot.get("luxury_vo") or "").strip():
            expected_cids.append(f"{sid}_B")

    norm_cache = _load_norm_cache(vo_raw_dir)
    staged_records: Dict[str, Dict[str, Any]] = {}
    missing_cues: List[str] = []
    other_errors: List[str] = []

    try:
        # 8-thread concurrent non-destructive staged prep (aggregates ALL missing cues)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            fut_map = {
                ex.submit(_stage_prepare_vo_wav, cid, vo_raw_dir, search_dirs, norm_cache): cid
                for cid in expected_cids
            }
            for fut, cid in fut_map.items():
                try:
                    staged_records[cid] = fut.result()
                except FileNotFoundError:
                    missing_cues.append(cid)
                except Exception as exc:
                    other_errors.append(f"{cid}: {exc}")

        if missing_cues or other_errors:
            if missing_cues:
                miss_preview = ",".join(sorted(missing_cues)[:12])
                more = f" (+{len(missing_cues) - 12} more)" if len(missing_cues) > 12 else ""
                print(
                    f"🔴 sync-timeline FAIL: missing {len(missing_cues)} VO cue(s): {miss_preview}{more} | "
                    f"fix_hint: run `python3 {ENGINE_DIR / 'tvc_ops.py'} audit-wavs --project-dir \"{project_dir}\"`",
                    file=sys.stderr,
                )
            if other_errors:
                print(
                    f"🔴 sync-timeline FAIL: audio prep error(s): {'; '.join(other_errors[:4])} | "
                    f"fix_hint: inspect corrupt WAVs with tvc_ops.py audit-wavs",
                    file=sys.stderr,
                )
            return 2

        cue_durations: Dict[str, float] = {cid: float(r["duration"]) for cid, r in staged_records.items()}
        prior_atempo: Dict[str, float] = {cid: float(r["prior_atempo"]) for cid, r in staged_records.items()}
        converted_count = sum(1 for r in staged_records.values() if r["converted"])

        # Plan SINGLE-PASS per-cue atempo factors (cumulative speedup STRICTLY <= max_atempo = 1.08x!)
        max_cue_atempo: Dict[str, float] = {
            cid: max(1.0, max_atempo / max(1.0, prior_atempo.get(cid, 1.0))) for cid in cue_durations
        }
        planned_atempo: Dict[str, float] = {cid: 1.0 for cid in cue_durations}
        projected_durs = dict(cue_durations)

        # 1. S01 cold-open guard (<= 4.20s)
        if "S01_A" in projected_durs:
            s01_total = 0.10 + projected_durs["S01_A"] + 0.14
            if s01_total > 4.20:
                needed = projected_durs["S01_A"] / max(0.5, 4.20 - 0.24)
                s01_cap = max_cue_atempo.get("S01_A", 1.0)
                if s01_cap > 1.0:
                    chosen = min(s01_cap, needed)
                    planned_atempo["S01_A"] = max(planned_atempo["S01_A"], chosen)
                    projected_durs["S01_A"] = cue_durations["S01_A"] / planned_atempo["S01_A"]
                if 0.24 + projected_durs["S01_A"] > 4.20:
                    print(
                        f"  ⚠️ WARN [S01 guard]: S01_A total ({0.24 + projected_durs['S01_A']:.2f}s) > 4.20s "
                        f"(needs {needed:.2f}x > {s01_cap:.2f}x cap).",
                        file=sys.stderr,
                    )

        # 2. Single-shot & Hybrid-shot >6.0s overflow guard
        if max_atempo > 1.0:
            for shot in all_shots:
                sid = str(shot["shot_id"])
                is_last = (sid == last_shot_id) or bool(shot.get("is_endcard", False))
                if is_last or sid == "S01":
                    continue
                d_vo = str(shot.get("director_vo") or "").strip()
                l_vo = str(shot.get("luxury_vo") or "").strip()
                if d_vo and l_vo:
                    cid_a, cid_b = f"{sid}_A", f"{sid}_B"
                    d_a = projected_durs.get(cid_a, 0.0)
                    d_b = projected_durs.get(cid_b, 0.0)
                    if 0.48 + d_a + d_b > HYBRID_SOFT_CAP_SEC:
                        needed = (cue_durations[cid_a] + cue_durations[cid_b]) / (HYBRID_SOFT_CAP_SEC - 0.48)
                        for cid in (cid_a, cid_b):
                            cap = max_cue_atempo.get(cid, 1.0)
                            if cap > 1.0:
                                planned_atempo[cid] = max(planned_atempo[cid], min(cap, needed))
                                projected_durs[cid] = cue_durations[cid] / planned_atempo[cid]
                elif d_vo and not l_vo:
                    cid = f"{sid}_A"
                    d_a = projected_durs.get(cid, 0.0)
                    if d_a + 0.24 > HYBRID_SOFT_CAP_SEC:
                        needed = cue_durations[cid] / (HYBRID_SOFT_CAP_SEC - 0.24)
                        cap = max_cue_atempo.get(cid, 1.0)
                        if cap > 1.0:
                            planned_atempo[cid] = max(planned_atempo[cid], min(cap, needed))
                            projected_durs[cid] = cue_durations[cid] / planned_atempo[cid]
                elif l_vo and not d_vo:
                    cid = f"{sid}_B"
                    d_b = projected_durs.get(cid, 0.0)
                    if d_b + 0.40 > HYBRID_SOFT_CAP_SEC:
                        needed = cue_durations[cid] / (HYBRID_SOFT_CAP_SEC - 0.40)
                        cap = max_cue_atempo.get(cid, 1.0)
                        if cap > 1.0:
                            planned_atempo[cid] = max(planned_atempo[cid], min(cap, needed))
                            projected_durs[cid] = cue_durations[cid] / planned_atempo[cid]

        # 3. Check total duration against max_dur (tighten visual slack first, then cap single-pass atempo <= 1.08x)
        tighten_slack = False
        tl_preview, _, _ = _build_timeline_and_srts(project_dir, spec, projected_durs, min_dur, max_dur, False)
        if tl_preview["total_duration_sec"] > max_dur:
            tighten_slack = True
            tl_tight, _, _ = _build_timeline_and_srts(project_dir, spec, projected_durs, min_dur, max_dur, True)
            if tl_tight["total_duration_sec"] > max_dur and max_atempo > 1.0:
                excess = tl_tight["total_duration_sec"] - max_dur + 0.35
                total_vo = sum(projected_durs.values())
                if total_vo > 1.0:
                    uniform_factor = min(max_atempo, max(1.01, total_vo / max(1.0, total_vo - excess)))
                    for cid in planned_atempo:
                        planned_atempo[cid] = min(max_cue_atempo[cid], max(planned_atempo[cid], uniform_factor))

        # 4. PRE-WRITE VALIDATION GATE (before mutating assets/vo_raw, timeline_25fps.json or SRTs!)
        projected_final_durs = {
            cid: cue_durations[cid] / max(1.0, planned_atempo[cid]) for cid in cue_durations
        }
        tl_check, _, _ = _build_timeline_and_srts(
            project_dir, spec, projected_final_durs, min_dur, max_dur, tighten_slack
        )
        shots_check = [e for e in tl_check["events"] if e["event_type"] == "shot"]
        proj_total = float(tl_check["total_duration_sec"])
        proj_excess = proj_total - max_dur
        max_applied = (
            max(prior_atempo.get(cid, 1.0) * f for cid, f in planned_atempo.items()) if planned_atempo else 1.0
        )

        # 4a. Check total duration > max_dur + 3.0s BEFORE writing anything to disk
        if proj_excess > WARN_EXCESS_SEC:
            print(
                f"🔴 FAIL (exit 2, pre-write guard — ZERO files modified): Projected duration {proj_total:.2f}s exceeds "
                f"max_duration_sec ({max_dur:.1f}s) by +{proj_excess:.2f}s (> +{WARN_EXCESS_SEC:.1f}s hard cap; "
                f"atempo locked <= {max_atempo:.2f}x, planned={max_applied:.3f}x).",
                file=sys.stderr,
            )
            _print_top5_longest(shots_check, proj_excess)
            return 2

        # 4b. Check total duration < min_dur BEFORE writing anything to disk
        if proj_total < min_dur:
            deficit = min_dur - proj_total
            print(
                f"🔴 FAIL (exit 2, pre-write guard — ZERO files modified): Projected duration {proj_total:.2f}s is below "
                f"min_duration_sec ({min_dur:.1f}s) by -{deficit:.2f}s | "
                f"fix_hint: expand VO scripts/shots (~+{int(math.ceil(deficit * 4.0))} CJK chars) or pass --min-duration-sec",
                file=sys.stderr,
            )
            short5 = sorted(shots_check, key=lambda e: float(e.get("duration_sec") or 0.0))[:5]
            print("   Top-5 最短镜头（可适当补充台词或扩充空镜呼吸感）：", file=sys.stderr)
            for s in short5:
                vo_txt = (s.get("director_vo") or "") + (s.get("luxury_vo") or "")
                print(f"   - {s['shot_id']} [{s.get('mode', '?')}]: {s['duration_sec']:.2f}s | {vo_txt[:36]}", file=sys.stderr)
            return 2

        # 4c. Check hybrid shot >6.0s boundary (soft warn <=6.5s, hard pre-write block >6.5s)
        hard_hybrid_blowups: List[Dict[str, Any]] = []
        soft_hybrid_warns: List[str] = []
        for s in shots_check:
            if s.get("is_endcard") or s.get("shot_id") == "S01":
                continue
            if s.get("director_vo") and s.get("luxury_vo"):
                sdur = float(s.get("duration_sec") or 0.0)
                if sdur > HYBRID_HARD_CAP_SEC:
                    hard_hybrid_blowups.append(s)
                elif sdur > HYBRID_SOFT_CAP_SEC:
                    soft_hybrid_warns.append(f"{s['shot_id']}={sdur:.2f}s")

        if hard_hybrid_blowups:
            bad_s = ", ".join(f"{s['shot_id']}={s['duration_sec']:.2f}s" for s in hard_hybrid_blowups)
            print(
                f"🔴 FAIL (exit 2, pre-write guard — ZERO files modified): Hybrid shot(s) exceed 6.0s cap ({bad_s}) | "
                f"fix_hint: split or trim hybrid shot VO lines then re-record",
                file=sys.stderr,
            )
            _print_top5_longest(shots_check, max(float(s["duration_sec"]) - HYBRID_SOFT_CAP_SEC for s in hard_hybrid_blowups))
            return 2

        for hw in soft_hybrid_warns:
            print(f"⚠️ WARN [hybrid>6.0s]: {hw} slightly exceeds 6.0s (within 6.5s tolerance after <=1.08x atempo).", file=sys.stderr)

        # 5. Pre-write validation passed -> commit staged WAVs atomically & execute at most ONE atempo pass per cue
        cue_paths: Dict[str, Path] = {}
        for cid, rec in staged_records.items():
            dst = rec["dst"]
            staged = rec["staged"]
            if staged is not None and staged.is_file():
                os.replace(staged, dst)
                rec["staged"] = None
            cue_paths[cid] = dst
            dst_st = dst.stat()
            c_ent = dict(rec["cache_entry"])
            c_ent.update({"dst_size": dst_st.st_size, "dst_mtime_ns": dst_st.st_mtime_ns})
            norm_cache[cid] = c_ent

        to_speedup = [(cid, f) for cid, f in planned_atempo.items() if f > 1.001]
        if to_speedup:
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                futs = {ex.submit(apply_atempo_inplace, cue_paths[cid], f): (cid, f) for cid, f in to_speedup}
                for fut, (cid, f) in futs.items():
                    cue_durations[cid] = fut.result()
                    dst_st = cue_paths[cid].stat()
                    rec = dict(norm_cache.get(cid) or {})
                    rec.update(
                        {
                            "atempo": round(prior_atempo.get(cid, 1.0) * f, 5),
                            "dst_size": dst_st.st_size,
                            "dst_mtime_ns": dst_st.st_mtime_ns,
                        }
                    )
                    norm_cache[cid] = rec

        if converted_count > 0 or to_speedup or not (vo_raw_dir / ".vo_norm_cache.json").is_file():
            _save_norm_cache(vo_raw_dir, norm_cache)

        # Final timeline & 0ms SRT build from exact post-atempo WAVs
        timeline, srt_a, srt_b = _build_timeline_and_srts(project_dir, spec, cue_durations, min_dur, max_dur, tighten_slack)
        _assert_zero_srt_overlap(srt_a, srt_b)

        shots_ev = [e for e in timeline["events"] if e["event_type"] == "shot"]
        shutters_ev = [e for e in timeline["events"] if e["event_type"] == "shutter"]
        total_sec = float(timeline["total_duration_sec"])
        excess_sec = total_sec - max_dur

        # Post-atempo exact re-check before overwriting timeline & SRTs
        if excess_sec > WARN_EXCESS_SEC:
            print(
                f"🔴 FAIL (exit 2): Post-atempo duration {total_sec:.2f}s exceeds max_duration_sec ({max_dur:.1f}s) "
                f"by +{excess_sec:.2f}s (> +{WARN_EXCESS_SEC:.1f}s hard cap; applied={max_applied:.3f}x).",
                file=sys.stderr,
            )
            _print_top5_longest(shots_ev, excess_sec)
            return 2
        if total_sec < min_dur:
            print(
                f"🔴 FAIL (exit 2): Post-atempo duration {total_sec:.2f}s < min_duration_sec ({min_dur:.1f}s).",
                file=sys.stderr,
            )
            _print_top5_longest(shots_ev, min_dur - total_sec)
            return 2

        timeline_path = project_dir / "timeline_25fps.json"
        srt_a_path = project_dir / "03_director_narration.srt"
        srt_b_path = project_dir / "04_luxury_slogan_cards.srt"

        tmp_tl = timeline_path.with_name(f".{timeline_path.name}.{os.getpid()}.tmp")
        tmp_tl.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp_tl, timeline_path)
        _write_srt_atomic(srt_a_path, srt_a)

        preserve_srt_b = bool(getattr(args, "preserve_srt_b", False))
        if preserve_srt_b and srt_b_path.is_file() and srt_b_path.stat().st_size > 10:
            srt_b_status = "preserved"
        else:
            _write_srt_atomic(srt_b_path, srt_b)
            srt_b_status = str(len(srt_b))

        if excess_sec > 0.0:
            print(
                f"⚠️ WARN: Total duration {total_sec:.2f}s slightly exceeds {max_dur:.1f}s by +{excess_sec:.2f}s "
                f"(<= +{WARN_EXCESS_SEC:.1f}s tolerance, passing with atempo<={max_applied:.3f}x).",
                file=sys.stderr,
            )

        print(
            f"{'✅' if excess_sec <= 0 else '⚠️'} sync-timeline (v2.1): {len(shots_ev)} shots + {len(shutters_ev)}×{timeline['transition_style']['preset']} | "
            f"{timeline['total_frames']}f = {total_sec:.2f}s [{min_dur:.0f}~{max_dur:.0f}s] | max_atempo={max_applied:.3f}x | "
            f"conv={converted_count}/{len(cue_paths)} | SRT A={len(srt_a)}/B={srt_b_status} (0ms)"
        )
        return 0
    finally:
        # Always clean up any uncommitted staged temp WAV files
        for rec in staged_records.values():
            st_p = rec.get("staged")
            if isinstance(st_p, Path):
                st_p.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Main CLI Entrypoint
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tvc_vo_timeline.py",
        description=f"Luxury Parody TVC Studio v{VERSION} — Slim VO Brief (Balanced) & Pre-Write Gated 25fps Timeline Sync CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prepare-brief", help="Create cues_manifest.json, slim balanced VO briefs & v2.1 manifest.")
    p_prep.add_argument("--spec", required=True, help="Path to project *spec*.json.")
    p_prep.add_argument("--project-dir", required=True, help="Project directory.")
    p_prep.add_argument("--max-cues-per-batch", type=int, default=20, help="Max cues per balanced Gemini App batch (default: 20).")
    p_prep.set_defaults(func=cmd_prepare_brief)

    p_sync = sub.add_parser("sync-timeline", help="Pre-write validated VO sync -> timeline_25fps.json + 0ms-overlap SRTs.")
    p_sync.add_argument("--spec", required=True, help="Path to project *spec*.json.")
    p_sync.add_argument("--project-dir", required=True, help="Project directory.")
    p_sync.add_argument("--vo-src", default=None, help="Optional directory containing newly recorded Sxx_A/B audio files.")
    p_sync.add_argument("--min-duration-sec", type=float, default=None, help="Override minimum duration bound (seconds).")
    p_sync.add_argument("--max-duration-sec", type=float, default=None, help="Override maximum duration bound (seconds).")
    p_sync.add_argument(
        "--auto-atempo",
        type=float,
        default=1.08,
        help="Maximum single-pass FFmpeg atempo speedup (hard-capped <= 1.08; set 1.0 to disable).",
    )
    p_sync.add_argument(
        "--preserve-srt-b",
        action="store_true",
        help="Preserve existing non-empty 04_luxury_slogan_cards.srt instead of overwriting manual tweaks.",
    )
    p_sync.set_defaults(func=cmd_sync_timeline)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        print(f"🔴 tvc_vo_timeline FAIL: {exc} | fix_hint: verify --spec / --project-dir / VO audio paths", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"🔴 tvc_vo_timeline FAIL: invalid JSON ({exc}) | fix_hint: validate spec.json syntax", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as exc:
        err_s = _truncate_stderr(getattr(exc, "stderr", "") or str(exc))
        print(f"🔴 tvc_vo_timeline FAIL: ffmpeg/ffprobe exit {exc.returncode} ({err_s}) | fix_hint: run tvc_ops.py audit-wavs", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"🔴 tvc_vo_timeline FAIL: {type(exc).__name__}: {exc} | fix_hint: check VO WAVs and spec.json", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
