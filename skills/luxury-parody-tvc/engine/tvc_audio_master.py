#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC v2.0 — 8-Archetype Cinema Audio Mastering & Foley DSP Engine

Generates frame-accurate 48kHz stereo broadcast deliverables in `<project_dir>/assets/audio/`:
  1. vo_full_48k.wav     (Dual-persona VO: near-field clarity Track A + warm chest/2.4s hall Track B)
  2. bgm_foley_48k.wav   (Archetype-tailored multi-act score + 7 preset-matched transition Foley synths)
  3. master_14lufs.wav   (Smooth RMS sidechain ducking + 2-pass linear EBU R128 -14.0 LUFS / <= -1.2 dBTP)
  4. master_14lufs.m4a   (256kbps AAC +faststart matching exact timeline duration)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

# Auto-reexec under Homebrew Python when system Python lacks NumPy
try:
    import numpy as np
except ImportError:
    _HB_PY = "/opt/homebrew/bin/python3"
    if os.path.exists(_HB_PY) and os.path.realpath(sys.executable) != os.path.realpath(_HB_PY):
        os.execv(_HB_PY, [_HB_PY, *sys.argv])
    raise

SR = 48000
CHANNELS = 2
VACUUM_MIN_SEC = 0.46
SNAP_DUR_SEC = 0.16

FFMPEG = "/opt/homebrew/bin/ffmpeg" if os.path.exists("/opt/homebrew/bin/ffmpeg") else (shutil.which("ffmpeg") or "ffmpeg")
FFPROBE = "/opt/homebrew/bin/ffprobe" if os.path.exists("/opt/homebrew/bin/ffprobe") else (shutil.which("ffprobe") or "ffprobe")

VALID_TRANSITION_PRESETS = (
    "noir_jcut",
    "horology_iris",
    "astrolabe_ink",
    "liquid_refraction",
    "brushed_blade",
    "lacquer_seal",
    "seamless_match_cut",
)

LEGACY_TRANSITION_MAP = {
    "amber_bronze_sapphire": "horology_iris",
    "brass_astrolabe": "astrolabe_ink",
    "ink_bloom": "astrolabe_ink",
    "water_caustic": "liquid_refraction",
    "blade_wipe": "brushed_blade",
    "vermilion_seal": "lacquer_seal",
    "match_cut": "seamless_match_cut",
}

# 8 Archetype Musical Profiles: distinct timbres, progressions, BPM, and acoustic hall character
ARCHETYPE_PROFILES: dict[str, dict[str, Any]] = {
    "western_haute_couture": {
        "label": "巴黎高定沙龙 · 巴洛克极简弦乐与羽管键琴",
        "bpm": 108.0,
        "chords": [(48, [60, 63, 67, 72]), (44, [56, 60, 63, 70]), (41, [53, 56, 60, 67]), (43, [55, 59, 62, 67])],
        "melody_offsets": [0, 3, 7, 10, 12, 7, 3, 2],
        "lead": "harpsichord",
        "pulse": "soft_tick",
        "pad_bright": 0.92,
        "reverb_rt60": 2.40,
        "gong_hz": 523.25,
        "default_transition": "noir_jcut",
    },
    "atelier_sculpture_design": {
        "label": "瑞士制表 × 雕塑工坊 · 钢片琴擒纵与巴洛克大提琴",
        "bpm": 116.0,
        "chords": [(38, [50, 57, 62, 65]), (46, [53, 58, 62, 65]), (48, [55, 60, 64, 67]), (45, [52, 57, 61, 64])],
        "melody_offsets": [0, 2, 5, 7, 9, 12, 9, 5],
        "lead": "celesta",
        "pulse": "escapement",
        "pad_bright": 0.88,
        "reverb_rt60": 2.40,
        "gong_hz": 587.33,
        "default_transition": "horology_iris",
    },
    "michelin_caviar_terroir": {
        "label": "米其林风土殿堂 · 玻璃竖琴泛音与拨弦大提琴",
        "bpm": 96.0,
        "chords": [(40, [52, 59, 64, 67]), (48, [55, 60, 64, 71]), (45, [52, 57, 60, 67]), (47, [54, 59, 63, 66])],
        "melody_offsets": [0, 4, 7, 11, 14, 11, 7, 4],
        "lead": "glass_harp",
        "pulse": "pizzicato",
        "pad_bright": 1.05,
        "reverb_rt60": 2.50,
        "gong_hz": 659.25,
        "default_transition": "liquid_refraction",
    },
    "chinese_imperial_liquor": {
        "label": "东方窖藏大典 · 古琴散音编钟与战鼓弦底",
        "bpm": 88.0,
        "chords": [(38, [50, 57, 62, 69]), (45, [52, 57, 64, 69]), (43, [50, 55, 62, 67]), (38, [50, 57, 62, 64])],
        "melody_offsets": [0, 2, 5, 7, 9, 12, 7, 2],
        "lead": "guqin",
        "pulse": "frame_drum",
        "pad_bright": 0.80,
        "reverb_rt60": 2.60,
        "gong_hz": 440.00,
        "default_transition": "lacquer_seal",
    },
    "haute_horology_engineering": {
        "label": "高级制表工程 · 28800vph 擒纵机芯与钢音颤音琴",
        "bpm": 120.0,
        "chords": [(45, [57, 60, 64, 69]), (41, [53, 57, 60, 64]), (38, [50, 57, 60, 65]), (40, [52, 56, 59, 64])],
        "melody_offsets": [0, 3, 7, 12, 10, 7, 5, 3],
        "lead": "celesta",
        "pulse": "escapement",
        "pad_bright": 0.96,
        "reverb_rt60": 2.35,
        "gong_hz": 587.33,
        "default_transition": "horology_iris",
    },
    "renaissance_apothecary_alchemy": {
        "label": "文艺复兴炼金药房 · 玻璃琴鲁特拨弦与暗调中提琴",
        "bpm": 92.0,
        "chords": [(43, [55, 58, 62, 67]), (39, [51, 55, 58, 65]), (48, [55, 60, 63, 67]), (38, [50, 54, 57, 62])],
        "melody_offsets": [0, 2, 3, 7, 10, 7, 3, 2],
        "lead": "lute",
        "pulse": "pizzicato",
        "pad_bright": 0.85,
        "reverb_rt60": 2.55,
        "gong_hz": 493.88,
        "default_transition": "astrolabe_ink",
    },
    "sothebys_auction_archive": {
        "label": "苏富比拍卖档案 · 极简画廊钢片琴与克制低音弦",
        "bpm": 98.0,
        "chords": [(41, [53, 56, 60, 65]), (37, [49, 53, 56, 63]), (46, [53, 58, 61, 65]), (48, [55, 60, 64, 67])],
        "melody_offsets": [0, 3, 5, 7, 12, 8, 7, 3],
        "lead": "harpsichord",
        "pulse": "soft_tick",
        "pad_bright": 0.82,
        "reverb_rt60": 2.45,
        "gong_hz": 554.37,
        "default_transition": "brushed_blade",
    },
    "oriental_scholar_ceremony": {
        "label": "东方文人雅集 · 古琴泛音颂钵与清风丝竹",
        "bpm": 82.0,
        "chords": [(40, [52, 59, 64, 71]), (47, [54, 59, 66, 71]), (45, [52, 57, 64, 69]), (40, [52, 59, 64, 67])],
        "melody_offsets": [0, 3, 5, 7, 10, 12, 7, 5],
        "lead": "guqin",
        "pulse": "singing_bowl",
        "pad_bright": 0.78,
        "reverb_rt60": 2.55,
        "gong_hz": 493.88,
        "default_transition": "astrolabe_ink",
    },
}


# ==============================================================================
# Core Audio I/O & Fast Vectorized NumPy DSP Primitives
# ==============================================================================

def midi_to_hz(midi_note: float) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def read_wav_48k_stereo(path: Path, tmp_dir: Path | None = None) -> np.ndarray:
    """Read WAV into float64 stereo (N, 2) @ 48kHz; auto-resamples via ffmpeg if needed."""
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        n = wf.getnframes()
        raw = wf.readframes(n) if sr == SR and sw in (2, 4) else b""

    if sr != SR or sw not in (2, 4):
        dst = (tmp_dir / f"resamp_{path.stem}.wav") if tmp_dir else path.with_suffix(".48k.tmp.wav")
        subprocess.run(
            [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(path),
             "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(dst)],
            check=True,
        )
        return read_wav_48k_stereo(dst)

    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    else:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float64) / 2147483648.0
    arr = arr.reshape(-1, ch)
    if ch == 1:
        arr = np.repeat(arr, 2, axis=1)
    elif ch > 2:
        arr = arr[:, :2]
    return arr


def write_wav_s16(path: Path, data: np.ndarray, zero_windows: list[tuple[float, float]] | None = None) -> None:
    """Write float64 stereo array (N, 2) to 48kHz 16-bit PCM WAV with auto-black TPDF dither."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261222)
    dither = (rng.random(data.shape) - rng.random(data.shape)) / 65536.0
    dither[np.abs(data) < 1e-12] = 0.0
    out = data + dither
    if zero_windows:
        n_total = len(out)
        for t0, t1 in zero_windows:
            i0 = max(0, int(math.ceil(t0 * SR)))
            i1 = min(n_total, int(math.floor(t1 * SR)))
            if i1 > i0:
                out[i0:i1] = 0.0
    pcm = np.round(np.clip(out, -0.999969, 0.999969) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def write_wav_f32_via_ffmpeg(path: Path, data: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm_f32 = np.ascontiguousarray(data, dtype=np.float32)
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
         "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "pipe:0",
         "-c:a", "pcm_f32le", str(path)],
        input=pcm_f32.tobytes(),
        check=True,
    )


def mix_into(buf: np.ndarray, clip: np.ndarray, start_sec: float, gain: float = 1.0) -> None:
    if len(clip) == 0:
        return
    if clip.ndim == 1:
        clip = np.column_stack([clip, clip])
    idx0 = int(round(start_sec * SR))
    if idx0 < 0:
        clip = clip[-idx0:]
        idx0 = 0
    if idx0 >= len(buf) or len(clip) == 0:
        return
    n = min(len(clip), len(buf) - idx0)
    buf[idx0 : idx0 + n] += clip[:n] * gain


def pan_mono(sig: np.ndarray, pan: float = 0.0) -> np.ndarray:
    angle = (float(np.clip(pan, -1.0, 1.0)) + 1.0) * (math.pi / 4.0)
    return np.column_stack([sig * math.cos(angle), sig * math.sin(angle)])


def apply_edge_taper(sig: np.ndarray, fade_in_ms: float = 4.0, fade_out_ms: float = 6.0) -> np.ndarray:
    out = sig.copy()
    if len(out) < 4:
        return out
    fi = min(int(fade_in_ms * 1e-3 * SR), len(out) // 2)
    fo = min(int(fade_out_ms * 1e-3 * SR), len(out) // 2)
    if fi > 1:
        w = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, fi)))
        out[:fi] *= w[:, None] if out.ndim == 2 else w
    if fo > 1:
        w = 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, fo)))
        out[-fo:] *= w[:, None] if out.ndim == 2 else w
    return out


def fft_filter(sig: np.ndarray, h_fn) -> np.ndarray:
    n = len(sig)
    if n < 2:
        return sig.copy()
    n_fft = 1 << (n - 1).bit_length()
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / SR)
    h = h_fn(freqs)
    if sig.ndim == 1:
        return np.fft.irfft(np.fft.rfft(sig, n=n_fft) * h, n=n_fft)[:n]
    return np.column_stack([
        np.fft.irfft(np.fft.rfft(sig[:, 0], n=n_fft) * h, n=n_fft)[:n],
        np.fft.irfft(np.fft.rfft(sig[:, 1], n=n_fft) * h, n=n_fft)[:n],
    ])


def fft_lowpass(sig: np.ndarray, cutoff_hz: float, order: int = 3) -> np.ndarray:
    c = max(cutoff_hz, 1.0)
    return fft_filter(sig, lambda f: 1.0 / np.sqrt(1.0 + (f / c) ** (2 * order)))


def fft_highpass(sig: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    c = max(cutoff_hz, 1.0)

    def _h(f: np.ndarray) -> np.ndarray:
        h = 1.0 / np.sqrt(1.0 + (c / np.maximum(f, 1e-3)) ** (2 * order))
        h[0] = 0.0
        return h

    return fft_filter(sig, _h)


def fft_bandpass(sig: np.ndarray, low_hz: float, high_hz: float, order: int = 2) -> np.ndarray:
    lo, hi = max(low_hz, 1.0), max(high_hz, 2.0)

    def _h(f: np.ndarray) -> np.ndarray:
        lp = 1.0 / np.sqrt(1.0 + (f / hi) ** (2 * order))
        hp = 1.0 / np.sqrt(1.0 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
        hp[0] = 0.0
        return lp * hp

    return fft_filter(sig, _h)


def fft_gaussian_smooth(sig: np.ndarray, sigma_sec: float, sample_rate: float = SR) -> np.ndarray:
    n = len(sig)
    if n < 4 or sigma_sec <= 0.0:
        return sig.copy()
    n_fft = 1 << (n - 1).bit_length()
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)
    h = np.exp(-2.0 * (math.pi * freqs * sigma_sec) ** 2)
    return np.fft.irfft(np.fft.rfft(sig, n=n_fft) * h, n=n_fft)[:n]


def build_hall_ir(rt60_sec: float = 2.40, predelay_ms: float = 20.0, brightness: float = 0.90, seed: int = 2026) -> np.ndarray:
    """True-stereo architectural hall impulse response (~2.4s RT60, 20ms predelay)."""
    n = int(SR * (rt60_sec * 1.15))
    rng = np.random.default_rng(seed)
    ir_l = np.zeros(n, dtype=np.float64)
    ir_r = np.zeros(n, dtype=np.float64)

    for ms, amp in ((0.0, 0.42), (14.0, -0.31), (30.5, 0.25), (51.0, -0.18), (76.0, 0.12)):
        idx = int((predelay_ms + ms) * 1e-3 * SR)
        if idx < n:
            ir_l[idx] += amp
    for ms, amp in ((3.5, 0.40), (19.0, -0.29), (36.0, 0.24), (58.0, -0.17), (84.0, 0.11)):
        idx = int((predelay_ms + ms) * 1e-3 * SR)
        if idx < n:
            ir_r[idx] += amp

    pre_idx = int(predelay_ms * 1e-3 * SR)
    tail_len = max(1, n - pre_idx)
    t_tail = np.arange(tail_len, dtype=np.float64) / SR
    bloom = 1.0 - np.exp(-t_tail / 0.042)
    low_env = bloom * np.exp(-6.91 * t_tail / (rt60_sec * 1.04))
    mid_env = bloom * np.exp(-6.91 * t_tail / (rt60_sec * 0.80))
    hi_env = bloom * np.exp(-6.91 * t_tail / (rt60_sec * 0.40 * brightness))

    for ir_ch in (ir_l, ir_r):
        nz = rng.standard_normal(tail_len)
        ir_ch[pre_idx:] += (
            fft_lowpass(nz, 560.0, 2) * low_env * 0.48
            + fft_bandpass(nz, 560.0, 2600.0, 2) * mid_env * 0.36
            + fft_bandpass(nz, 2600.0, 6800.0, 2) * hi_env * (0.16 * brightness)
        )

    ir = np.column_stack([ir_l, ir_r])
    return ir / (np.sqrt(np.sum(ir ** 2) / 2.0) + 1e-12)


def convolve_stereo_reverb(sig: np.ndarray, ir: np.ndarray, wet: float = 0.34, dry: float = 1.0) -> np.ndarray:
    n_sig = len(sig)
    if n_sig == 0:
        return sig
    n_fft = 1 << (n_sig + len(ir) - 1).bit_length()
    s_l = np.fft.rfft(sig[:, 0], n=n_fft)
    s_r = np.fft.rfft(sig[:, 1], n=n_fft)
    h_l = np.fft.rfft(ir[:, 0], n=n_fft)
    h_r = np.fft.rfft(ir[:, 1], n=n_fft)
    wet_l = np.fft.irfft((0.82 * s_l + 0.18 * s_r) * h_l, n=n_fft)[:n_sig]
    wet_r = np.fft.irfft((0.82 * s_r + 0.18 * s_l) * h_r, n=n_fft)[:n_sig]
    return sig * dry + np.column_stack([wet_l, wet_r]) * wet


# ==============================================================================
# Stage 1: Dual-Persona Voiceover Stem (Track A Clarity EQ + Track B Hall Reverb)
# ==============================================================================

def eq_track_a_clarity(sig: np.ndarray) -> np.ndarray:
    """Near-field director clarity: 85Hz HPF, +2.5dB @ 3.2kHz presence bell, smooth soft compression."""
    def _h(f: np.ndarray) -> np.ndarray:
        hp = 1.0 / np.sqrt(1.0 + (85.0 / np.maximum(f, 1e-3)) ** 4)
        hp[0] = 0.0
        # Presence peaking bell +2.5dB centered at 3200Hz
        bell = 1.0 + (db_to_lin(2.5) - 1.0) * np.exp(-0.5 * ((np.log2(np.maximum(f, 1.0) / 3200.0)) / 0.55) ** 2)
        return hp * bell

    eqd = fft_filter(sig, _h)
    # Gentle RMS soft compressor (threshold -22dBFS, ratio 2.2:1)
    env = np.sqrt(np.maximum(1e-12, fft_gaussian_smooth(np.mean(eqd ** 2, axis=1), sigma_sec=0.025)))
    thresh = db_to_lin(-22.0)
    over = np.maximum(env / thresh, 1.0)
    gr = over ** (1.0 / 2.2 - 1.0)
    return eqd * gr[:, None]


def eq_track_b_warmth(sig: np.ndarray) -> np.ndarray:
    """Luxury chest resonance: 42Hz HPF, +4.2dB low-shelf @ 110Hz, +0.9dB air @ 5.8kHz."""
    def _h(f: np.ndarray) -> np.ndarray:
        hp = 1.0 / np.sqrt(1.0 + (42.0 / np.maximum(f, 1e-3)) ** 4)
        hp[0] = 0.0
        low_shelf = 1.0 + (db_to_lin(4.2) - 1.0) / (1.0 + (f / 145.0) ** 3)
        air_bell = 1.0 + (db_to_lin(0.9) - 1.0) * np.exp(-0.5 * ((np.log2(np.maximum(f, 1.0) / 5800.0)) / 0.65) ** 2)
        return hp * low_shelf * air_bell

    return fft_filter(sig, _h)


def resolve_milestones(timeline: dict[str, Any]) -> dict[str, Any]:
    events = timeline.get("events", [])
    shots = [ev for ev in events if ev.get("event_type") == "shot"]
    shutters = [ev for ev in events if ev.get("event_type") == "shutter"]
    by_section: dict[str, list[dict[str, Any]]] = {}
    section_order: list[str] = []
    for ev in shots:
        sec_id = str(ev.get("section_id") or "ACT_1")
        if sec_id not in by_section:
            by_section[sec_id] = []
            section_order.append(sec_id)
        by_section[sec_id].append(ev)

    endcard_shot = next((ev for ev in reversed(shots) if ev.get("is_endcard")), shots[-1] if shots else None)

    # Optional comedic punchline dead-air vacuum detection in ACT_3
    punchline_info: dict[str, Any] | None = None
    act3_shots = by_section.get("ACT_3", [])
    p_shot = next(
        (ev for ev in act3_shots if any(k in f"{ev.get('luxury_vo', '')} {ev.get('foley_sfx', '')}" for k in ("破功", "腮酸", "死寂", "真空", "戛然而止"))),
        None,
    )
    if p_shot is not None:
        ps_start, ps_end = float(p_shot["start_sec"]), float(p_shot["end_sec"])
        b_off = p_shot.get("b_start_offset_sec")
        b_dur = float(p_shot.get("dur_b_sec") or 0.0)
        t_b = ps_start + float(b_off) if b_off is not None else ps_start + 0.25
        t_snap = max(ps_start + 0.04, t_b - SNAP_DUR_SEC)
        t_v0 = t_snap + SNAP_DUR_SEC
        t_v1 = min(ps_end, max(t_v0 + VACUUM_MIN_SEC, t_b + max(0.5, b_dur) + 0.40))
        if t_v1 - t_v0 >= 0.35:
            punchline_info = {
                "shot_id": p_shot["shot_id"],
                "snap_start": t_snap,
                "vac_start": t_v0,
                "vac_end": t_v1,
            }

    return {
        "shots": shots,
        "shutters": shutters,
        "by_section": by_section,
        "section_order": section_order,
        "endcard_shot": endcard_shot,
        "punchline_info": punchline_info,
        "end_sec": float(timeline["total_duration_sec"]),
    }


def build_vo_stem(
    timeline: dict[str, Any],
    total_samples: int,
    project_dir: Path,
    audio_out_dir: Path,
    tmp_dir: Path,
    milestones: dict[str, Any],
    hall_ir: np.ndarray,
) -> tuple[Path, np.ndarray, np.ndarray]:
    """Assemble dual-persona VO stem (vo_full_48k.wav) and return (path, vo_a_buf, vo_b_buf)."""
    vo_a_buf = np.zeros((total_samples, 2), dtype=np.float64)
    vo_b_buf = np.zeros((total_samples, 2), dtype=np.float64)
    p_info = milestones.get("punchline_info")
    p_sid = p_info["shot_id"] if p_info else None
    a_cnt = b_cnt = 0

    for ev in milestones["shots"]:
        sid = str(ev["shot_id"])
        shot_start = float(ev["start_sec"])

        if ev.get("wav_a_rel") and ev.get("a_start_offset_sec") is not None:
            src_a = project_dir / str(ev["wav_a_rel"])
            if src_a.is_file():
                clip_a = eq_track_a_clarity(read_wav_48k_stereo(src_a, tmp_dir))
                clip_a = apply_edge_taper(clip_a, fade_in_ms=5.0, fade_out_ms=10.0)
                rms_a = math.sqrt(float(np.mean(clip_a ** 2)) + 1e-12)
                gain_a = float(np.clip(db_to_lin(-17.2) / rms_a, 0.55, 3.4))
                pk = float(np.max(np.abs(clip_a))) * gain_a
                if pk > 0.86:
                    gain_a *= 0.86 / pk
                mix_into(vo_a_buf, clip_a, shot_start + float(ev["a_start_offset_sec"]), gain=gain_a)
                a_cnt += 1

        if ev.get("wav_b_rel") and ev.get("b_start_offset_sec") is not None:
            src_b = project_dir / str(ev["wav_b_rel"])
            if src_b.is_file():
                raw_b = eq_track_b_warmth(read_wav_48k_stereo(src_b, tmp_dir))
                is_end = bool(ev.get("is_endcard"))
                pad_n = int((2.30 if is_end else 2.00) * SR)
                clip_b_dry = np.vstack([raw_b, np.zeros((pad_n, 2), dtype=np.float64)])
                clip_b_wet = convolve_stereo_reverb(clip_b_dry, hall_ir, wet=0.34, dry=0.0)
                place_b = shot_start + float(ev["b_start_offset_sec"])

                # Strip hall reverb cleanly on punchline snap for deadpan comedy contrast
                if sid == p_sid and p_info is not None:
                    i_cut = int(round((p_info["snap_start"] - place_b) * SR))
                    if 0 <= i_cut < len(clip_b_wet):
                        f0 = max(0, i_cut - int(0.015 * SR))
                        if i_cut > f0:
                            clip_b_wet[f0:i_cut] *= np.linspace(1.0, 0.0, i_cut - f0)[:, None]
                        clip_b_wet[i_cut:] = 0.0
                    elif i_cut < 0:
                        clip_b_wet[:] = 0.0

                clip_b = apply_edge_taper(clip_b_dry + clip_b_wet, fade_in_ms=7.0, fade_out_ms=280.0)
                core_n = max(int(SR * 0.35), len(raw_b))
                rms_b = math.sqrt(float(np.mean(clip_b[:core_n] ** 2)) + 1e-12)
                gain_b = float(np.clip(db_to_lin(-16.2 if not is_end else -16.5) / rms_b, 0.55, 3.6))
                pk = float(np.max(np.abs(clip_b))) * gain_b
                if pk > 0.88:
                    gain_b *= 0.88 / pk
                mix_into(vo_b_buf, clip_b, place_b, gain=gain_b)
                b_cnt += 1

    # Cleanly fade Track B reverb tail before exact timeline end
    vo_b_buf = apply_edge_taper(vo_b_buf, fade_in_ms=6.0, fade_out_ms=320.0)
    vo_buf = apply_edge_taper(vo_a_buf + vo_b_buf, fade_in_ms=6.0, fade_out_ms=160.0)
    pk = float(np.max(np.abs(vo_buf)))
    if pk > 0.891:
        s = 0.891 / pk
        vo_buf *= s
        vo_a_buf *= s
        vo_b_buf *= s

    out_vo = audio_out_dir / "vo_full_48k.wav"
    write_wav_s16(out_vo, vo_buf)
    print(f"[1/3] Saved {out_vo.name} ({len(vo_buf)/SR:.3f}s | Track A={a_cnt}, Track B={b_cnt})")
    return out_vo, vo_a_buf, vo_b_buf


# ==============================================================================
# Stage 2: 8-Archetype Vectorized Instruments & 7 Transition Foley Synths
# ==============================================================================

def synth_warm_pad_chord(midi_notes: list[int], dur_sec: float, amp: float = 0.16, bright: float = 0.90, seed: int = 1) -> np.ndarray:
    """Vectorized warm orchestral string / bass-clarinet pad chord."""
    rng = np.random.default_rng(seed)
    n = max(64, int(round(dur_sec * SR)))
    t = np.arange(n, dtype=np.float64) / SR
    att_n = min(n // 3, int(0.32 * SR))
    rel_n = min(n // 3, int(0.38 * SR))
    env = np.ones(n, dtype=np.float64)
    if att_n > 1:
        env[:att_n] = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, att_n)))
    if rel_n > 1:
        env[-rel_n:] = 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, rel_n)))

    out = np.zeros((n, 2), dtype=np.float64)
    pans = np.linspace(-0.55, 0.55, max(1, len(midi_notes)))
    for m, pan in zip(midi_notes, pans):
        f0 = midi_to_hz(m)
        vib = 1.0 + 0.0022 * np.sin(2.0 * math.pi * (4.6 + rng.uniform(-0.3, 0.3)) * t + rng.uniform(0, 6.28))
        ph = 2.0 * math.pi * np.cumsum(f0 * vib) / SR
        voice = (
            1.00 * np.sin(ph)
            + 0.34 * np.sin(2.0 * ph + 0.4)
            + 0.18 * bright * np.sin(3.0 * ph + 1.1)
            + 0.07 * bright * np.sin(4.0 * ph + 2.0)
        ) * env
        out += pan_mono(voice * (amp / max(1, len(midi_notes))), pan=float(pan))
    return out


def synth_lead_note(kind: str, midi_note: float, dur_sec: float, vel: float = 0.65, pan: float = 0.0, seed: int = 11) -> np.ndarray:
    """Fast vectorized physical-inspired timbre generator for all 8 archetypes."""
    rng = np.random.default_rng(seed + int(midi_note * 37))
    n = max(64, int(round(dur_sec * SR)))
    t = np.arange(n, dtype=np.float64) / SR
    f0 = midi_to_hz(midi_note)

    if kind == "celesta":
        att = 1.0 - np.exp(-t / 0.003)
        tau = 1.15
        sig = (
            1.00 * np.sin(2 * math.pi * f0 * t) * np.exp(-t / tau)
            + 0.24 * np.sin(2 * math.pi * f0 * 2.756 * t + 0.5) * np.exp(-t / (tau * 0.28))
            + 0.20 * np.sin(2 * math.pi * f0 * 3.992 * t + 1.1) * np.exp(-t / (tau * 0.22))
        ) * att * 0.24
    elif kind == "glass_harp":
        att = 1.0 - np.exp(-t / 0.045)
        shimmer = 1.0 + 0.08 * np.sin(2 * math.pi * 5.2 * t)
        sig = (
            1.00 * np.sin(2 * math.pi * f0 * t) * np.exp(-t / 1.55)
            + 0.22 * np.sin(2 * math.pi * f0 * 2.0 * t) * np.exp(-t / 0.85)
            + 0.12 * np.sin(2 * math.pi * f0 * 3.01 * t) * np.exp(-t / 0.45)
        ) * att * shimmer * 0.22
    elif kind == "guqin":
        att = 1.0 - np.exp(-t / 0.006)
        glide = f0 * (1.0 - 0.018 * np.exp(-t / 0.065))
        ph = 2.0 * math.pi * np.cumsum(glide) / SR
        sig = (
            1.00 * np.sin(ph) * np.exp(-t / 1.65)
            + 0.42 * np.sin(2.0 * ph + 0.3) * np.exp(-t / 0.82)
            + 0.22 * np.sin(3.0 * ph + 0.8) * np.exp(-t / 0.42)
            + 0.10 * np.sin(5.0 * ph) * np.exp(-t / 0.18)
        ) * att * 0.25
    elif kind == "harpsichord":
        att = 1.0 - np.exp(-t / 0.002)
        sig = (
            0.85 * np.sin(2 * math.pi * f0 * t) * np.exp(-t / 0.90)
            + 0.55 * np.sin(2 * math.pi * f0 * 2.0 * t + 0.2) * np.exp(-t / 0.58)
            + 0.34 * np.sin(2 * math.pi * f0 * 3.0 * t + 0.7) * np.exp(-t / 0.35)
            + 0.18 * np.sin(2 * math.pi * f0 * 4.0 * t) * np.exp(-t / 0.20)
        ) * att * 0.21
    else:  # lute / plucked chamber
        att = 1.0 - np.exp(-t / 0.004)
        sig = (
            1.00 * np.sin(2 * math.pi * f0 * t) * np.exp(-t / 1.05)
            + 0.46 * np.sin(2 * math.pi * f0 * 2.0 * t + 0.4) * np.exp(-t / 0.55)
            + 0.20 * np.sin(2 * math.pi * f0 * 3.0 * t + 0.9) * np.exp(-t / 0.26)
        ) * att * 0.23

    # Subtle pluck/mallet attack noise
    m_n = min(n, int(0.016 * SR))
    sig[:m_n] += fft_bandpass(rng.standard_normal(m_n), 600.0, 3200.0, 2) * np.exp(-t[:m_n] / 0.0035) * 0.035
    return pan_mono(apply_edge_taper(sig * vel, 1.5, 25.0), pan=pan)


def synth_pulse_hit(kind: str, is_accent: bool = False, level: float = 0.12, pan: float = 0.0, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if kind == "escapement":
        n = int(0.028 * SR)
        t = np.arange(n, dtype=np.float64) / SR
        f1 = 4420.0 if is_accent else 4120.0
        sig = (
            fft_bandpass(rng.standard_normal(n), 2800.0, 10800.0, 2) * np.exp(-t / 0.0012) * 0.6
            + 0.5 * np.sin(2 * math.pi * f1 * t) * np.exp(-t / 0.0035)
        ) * level
    elif kind == "frame_drum":
        n = int(0.24 * SR)
        t = np.arange(n, dtype=np.float64) / SR
        f0 = 74.0 if is_accent else 108.0
        f_sw = f0 * (1.0 + 0.35 * np.exp(-t / 0.020))
        sig = np.sin(2 * math.pi * np.cumsum(f_sw) / SR) * np.exp(-t / (0.095 if is_accent else 0.055)) * level * 1.4
    elif kind == "singing_bowl":
        n = int(0.45 * SR)
        t = np.arange(n, dtype=np.float64) / SR
        f0 = 396.0 if is_accent else 528.0
        sig = (0.8 * np.sin(2 * math.pi * f0 * t) + 0.3 * np.sin(2 * math.pi * f0 * 2.76 * t)) * np.exp(-t / 0.22) * level * 0.65
    elif kind == "pizzicato":
        n = int(0.18 * SR)
        t = np.arange(n, dtype=np.float64) / SR
        f0 = 146.8 if is_accent else 220.0
        sig = (np.sin(2 * math.pi * f0 * t) + 0.35 * np.sin(4 * math.pi * f0 * t)) * np.exp(-t / 0.055) * level * 1.1
    else:  # soft_tick
        n = int(0.035 * SR)
        t = np.arange(n, dtype=np.float64) / SR
        sig = fft_bandpass(rng.standard_normal(n), 1400.0, 4800.0, 2) * np.exp(-t / 0.003) * level * 0.75
    return pan_mono(apply_edge_taper(sig, 0.5, 5.0), pan=pan)


def synth_transition_foley(preset: str, dur_sec: float, seed: int = 700) -> np.ndarray:
    """Synthesize one of the 7 sprocket-free optical/mechanical transition Foley cues."""
    n = max(int(0.16 * SR), int(round(max(dur_sec, 0.16) * SR)))
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(seed)
    p = preset if preset in VALID_TRANSITION_PRESETS else LEGACY_TRANSITION_MAP.get(preset, "noir_jcut")

    if p == "noir_jcut":
        # Soft sub-breath + sleek dark air veil
        env = np.sin(math.pi * np.clip(t / max(dur_sec, 0.1), 0.0, 1.0)) ** 1.6
        sub = 0.24 * np.sin(2 * math.pi * (58.0 - 16.0 * (t / max(dur_sec, 0.1))) * t) * env
        air = fft_bandpass(rng.standard_normal(n), 180.0, 1400.0, 2) * env * 0.14
        sig = np.column_stack([sub + air, sub + fft_bandpass(rng.standard_normal(n), 200.0, 1300.0, 2) * env * 0.14])

    elif p == "horology_iris":
        # 12-blade mechanical leaf-shutter click + warm brass resonant hum + sub punch
        sig_m = np.zeros(n, dtype=np.float64)
        for t_hit, amp_h, f_h in ((0.03, 0.65, 3600.0), (dur_sec * 0.42, 0.48, 2900.0), (dur_sec * 0.76, 0.32, 4100.0)):
            idx = min(n - 1, int(t_hit * SR))
            rem = min(n - idx, int(0.05 * SR))
            tl = np.arange(rem, dtype=np.float64) / SR
            click = (
                fft_bandpass(rng.standard_normal(rem), 1800.0, 9200.0, 2) * np.exp(-tl / 0.0025) * 0.7
                + np.sin(2 * math.pi * f_h * tl) * np.exp(-tl / 0.006) * 0.4
            )
            sig_m[idx : idx + rem] += click * amp_h
        sub = 0.34 * np.sin(2 * math.pi * np.cumsum(92.0 * np.exp(-t / 0.09) + 46.0) / SR) * np.exp(-t / 0.18)
        hum = 0.10 * np.sin(2 * math.pi * 240.0 * t) * np.sin(math.pi * t / max(dur_sec, 0.1))
        sig = np.column_stack([sig_m + sub + hum, sig_m * 0.94 + sub + hum])

    elif p == "astrolabe_ink":
        # Brass astrolabe harmonic chime + dark ink-bloom sub swell
        env = np.sin(math.pi * t / max(dur_sec, 0.1)) ** 1.3
        swell = 0.28 * np.sin(2 * math.pi * 62.0 * t) * env
        chime_t = np.maximum(0.0, t - dur_sec * 0.18)
        chime_on = (t >= dur_sec * 0.18).astype(np.float64)
        chime = chime_on * (
            0.22 * np.sin(2 * math.pi * 880.0 * chime_t) * np.exp(-chime_t / 0.24)
            + 0.15 * np.sin(2 * math.pi * 880.0 * 2.756 * chime_t) * np.exp(-chime_t / 0.14)
        )
        sig = np.column_stack([swell + chime, swell + chime * 0.92])

    elif p == "liquid_refraction":
        # Crystalline droplet pitch-chirp + luminous high harmonic shimmer
        td = np.maximum(0.0, t - 0.05)
        f_drop = 620.0 + 1380.0 * (1.0 - np.exp(-td / 0.035))
        drop = (t >= 0.05) * np.sin(2 * math.pi * np.cumsum(f_drop) / SR) * np.exp(-td / 0.045) * 0.36
        shimmer = (
            0.16 * np.sin(2 * math.pi * 1760.0 * t) + 0.12 * np.sin(2 * math.pi * 2637.0 * t)
        ) * np.sin(math.pi * t / max(dur_sec, 0.1)) * np.exp(-t / 0.35)
        water = fft_bandpass(rng.standard_normal(n), 1200.0, 5200.0, 2) * np.sin(math.pi * t / max(dur_sec, 0.1)) * 0.10
        sig = np.column_stack([drop + shimmer + water, drop * 0.92 + shimmer + water * 0.9])

    elif p == "brushed_blade":
        # 45-degree diagonal metallic specular swoosh + crisp steel ping
        prog = t / max(dur_sec, 0.1)
        nz = rng.standard_normal(n)
        lo_band = fft_bandpass(nz, 600.0, 2200.0, 2) * np.sin(math.pi * prog) ** 2
        hi_band = fft_bandpass(nz, 2400.0, 7400.0, 2) * np.exp(-((prog - 0.48) / 0.18) ** 2)
        ping = 0.22 * np.sin(2 * math.pi * 3480.0 * np.maximum(0.0, t - dur_sec * 0.35)) * np.exp(-np.maximum(0.0, t - dur_sec * 0.35) / 0.09) * (t >= dur_sec * 0.35)
        pan_l = np.sqrt(np.clip(1.0 - prog, 0.0, 1.0))
        pan_r = np.sqrt(np.clip(prog, 0.0, 1.0))
        core = lo_band * 0.24 + hi_band * 0.34 + ping
        sig = np.column_stack([core * (0.4 + 0.6 * pan_l), core * (0.4 + 0.6 * pan_r)])

    elif p == "lacquer_seal":
        # Deep damped vermilion-lacquer seal thump + wooden box resonance
        f_thump = 52.0 + 78.0 * np.exp(-t / 0.025)
        thump = 0.46 * np.sin(2 * math.pi * np.cumsum(f_thump) / SR) * np.exp(-t / 0.14)
        wood = 0.18 * np.sin(2 * math.pi * 195.0 * t) * np.exp(-t / 0.065)
        tap = fft_bandpass(rng.standard_normal(n), 400.0, 2600.0, 2) * np.exp(-t / 0.008) * 0.24
        sig = np.column_stack([thump + wood + tap, thump + wood * 0.95 + tap * 0.9])

    else:  # seamless_match_cut
        env = np.sin(math.pi * t / max(dur_sec, 0.1)) ** 2.0
        air_l = fft_bandpass(rng.standard_normal(n), 320.0, 2200.0, 2) * env * 0.12
        air_r = fft_bandpass(rng.standard_normal(n), 340.0, 2100.0, 2) * env * 0.12
        sig = np.column_stack([air_l, air_r])

    return apply_edge_taper(sig, fade_in_ms=4.0, fade_out_ms=16.0)


def synth_endcard_gong(dur_sec: float, f0_hz: float = 587.33) -> np.ndarray:
    """Solitary cathedral minute-repeater gong + bronze sub-sweep decaying cleanly to silence."""
    n = max(int(1.2 * SR), int(round(dur_sec * SR)))
    t = np.arange(n, dtype=np.float64) / SR
    att = 1.0 - np.exp(-t / 0.004)
    gong = (
        0.52 * np.sin(2 * math.pi * f0_hz * t) * np.exp(-t / 1.85)
        + 0.26 * np.sin(2 * math.pi * (f0_hz * 2.003) * t + 0.5) * np.exp(-t / 1.05)
        + 0.14 * np.sin(2 * math.pi * (f0_hz * 2.756) * t + 1.1) * np.exp(-t / 0.55)
        + 0.08 * np.sin(2 * math.pi * (f0_hz * 4.08) * t) * np.exp(-t / 0.24)
    ) * att * 0.34
    sub = 0.16 * np.sin(2 * math.pi * (55.0 - 12.0 * (t / max(dur_sec, 1.0))) * t) * np.exp(-t / 1.40) * (1.0 - np.exp(-t / 0.08))
    return apply_edge_taper(np.column_stack([gong + sub, gong * 0.96 + sub]), fade_in_ms=4.0, fade_out_ms=260.0)


def build_bgm_and_foley(
    timeline: dict[str, Any],
    total_samples: int,
    audio_out_dir: Path,
    milestones: dict[str, Any],
    profile: dict[str, Any],
    hall_ir: np.ndarray,
    transition_preset: str,
) -> tuple[Path, list[tuple[float, float]]]:
    """Synthesize multi-act archetype score (ZERO BGM in COLD_OPEN) + 7-preset transition Foley."""
    master_bgm = np.zeros((total_samples, 2), dtype=np.float64)
    rng = np.random.default_rng(2026)

    # 1. COLD_OPEN: ZERO melodic BGM — ultra-faint -46 dBFS architectural room tone only
    co_shots = milestones["by_section"].get("COLD_OPEN", [])
    if co_shots:
        co_st = float(co_shots[0]["start_sec"])
        co_en = float(co_shots[-1]["end_sec"])
        co_n = max(64, int(round((co_en - co_st) * SR)))
        room = fft_bandpass(rng.standard_normal((co_n, 2)), 70.0, 520.0, 2)
        room = room / (np.sqrt(np.mean(room ** 2)) + 1e-12) * db_to_lin(-46.0)
        mix_into(master_bgm, apply_edge_taper(room, 30.0, 30.0), co_st, gain=1.0)

    # 2. Multi-Act Score (ACT_1 .. ACT_N)
    bpm = float(profile["bpm"])
    chords = profile["chords"]
    mel_offs = profile["melody_offsets"]
    lead_kind = str(profile["lead"])
    pulse_kind = str(profile["pulse"])
    pad_bright = float(profile["pad_bright"])
    endcard_shot = milestones.get("endcard_shot")
    ec_start = float(endcard_shot["start_sec"]) if endcard_shot is not None else milestones["end_sec"]

    non_co_sections = [s for s in milestones["section_order"] if s != "COLD_OPEN"]
    for act_idx, sec_id in enumerate(non_co_sections):
        sec_shots = milestones["by_section"][sec_id]
        st = float(sec_shots[0]["start_sec"])
        en = float(sec_shots[-1]["end_sec"])
        is_final_act = (act_idx == len(non_co_sections) - 1)
        score_end = min(en, ec_start) if is_final_act else en
        act_dur = max(0.2, score_end - st)
        act_n = max(64, int(round(act_dur * SR)))
        act_buf = np.zeros((act_n, 2), dtype=np.float64)

        # Act energy & tempo variation across dramatic arc
        tempo_scale = [1.0, 0.92, 1.06, 0.85][act_idx % 4]
        beat = 60.0 / (bpm * tempo_scale)
        bar = beat * 4.0
        num_bars = max(1, int(math.ceil(act_dur / bar)))

        for b_i in range(num_bars):
            t_bar = b_i * bar
            if t_bar >= act_dur - 0.08:
                break
            prog = t_bar / max(1.0, act_dur)
            dyn = (0.78 + 0.34 * prog) if is_final_act else (0.72 + 0.18 * (act_idx % 3))
            bass_m, chord_notes = chords[(b_i + act_idx) % len(chords)]
            seg_dur = min(bar * 1.04, act_dur - t_bar)

            # Warm harmonic pad + bass anchor
            mix_into(
                act_buf,
                synth_warm_pad_chord([bass_m] + chord_notes, seg_dur, amp=0.17 * dyn, bright=pad_bright, seed=1000 + act_idx * 97 + b_i),
                t_bar,
            )

            # Rhythmic arpeggio / melodic motif (4 to 8 notes per bar)
            steps = 4 if act_idx in (1, 3) else 6
            step_dt = bar / steps
            for s_i in range(steps):
                ts = t_bar + s_i * step_dt
                if ts >= act_dur - 0.06:
                    break
                note_m = chord_notes[0] + mel_offs[(b_i * 2 + s_i) % len(mel_offs)]
                pan_val = -0.35 + 0.70 * ((s_i % 4) / 3.0)
                mix_into(
                    act_buf,
                    synth_lead_note(lead_kind, float(note_m), min(step_dt * 1.65, act_dur - ts), vel=0.55 * dyn, pan=pan_val, seed=2000 + act_idx * 50 + b_i * 8 + s_i),
                    ts,
                )

            # Subtle archetype pulse (escapement / pizzicato / frame drum / singing bowl)
            pulse_steps = 4 if pulse_kind in ("escapement", "soft_tick", "pizzicato") else 2
            for p_i in range(pulse_steps):
                tp = t_bar + p_i * (bar / pulse_steps)
                if tp >= act_dur - 0.05:
                    break
                mix_into(
                    act_buf,
                    synth_pulse_hit(pulse_kind, is_accent=(p_i == 0), level=0.11 * dyn, pan=0.12 if p_i % 2 else -0.12, seed=3000 + b_i * 10 + p_i),
                    tp,
                )

        # Glue act lightly with hall reverb & taper edges
        act_buf = convolve_stereo_reverb(act_buf, hall_ir, wet=0.22, dry=0.92)
        act_buf = apply_edge_taper(act_buf, fade_in_ms=20.0, fade_out_ms=140.0 if is_final_act else 30.0)
        mix_into(master_bgm, act_buf, st, gain=0.88)

    # 3. Endcard Solitary Cathedral Gong / Chime decaying cleanly to silence
    if endcard_shot is not None:
        ec_st = float(endcard_shot["start_sec"])
        ec_dur = max(1.2, milestones["end_sec"] - ec_st)
        idx_ec = max(0, min(total_samples, int(round(ec_st * SR))))
        fade_ec = min(idx_ec, int(0.16 * SR))
        if fade_ec > 1:
            master_bgm[idx_ec - fade_ec : idx_ec] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, fade_ec))))[:, None]
        master_bgm[idx_ec:] = 0.0
        gong = synth_endcard_gong(min(ec_dur, 4.5), f0_hz=float(profile["gong_hz"]))
        mix_into(master_bgm, gong, ec_st + 0.05, gain=0.92)

    # 4. Optional Act 3 Punchline Dead-Air Vacuum Drop
    zero_windows: list[tuple[float, float]] = []
    p_info = milestones.get("punchline_info")
    if p_info is not None:
        i_snap = max(0, int(round(p_info["snap_start"] * SR)))
        i_v0 = max(0, int(round(p_info["vac_start"] * SR)))
        i_v1 = min(total_samples, int(round(p_info["vac_end"] * SR)))
        if i_snap > 400:
            master_bgm[i_snap - 400 : i_snap] *= np.linspace(1.0, 0.0, 400)[:, None]
        if i_v1 > i_snap:
            master_bgm[i_snap:i_v1] = 0.0
        # Crisp metallic tension-break snap right before vacuum
        t_s = np.arange(int(SNAP_DUR_SEC * SR), dtype=np.float64) / SR
        snap_sig = (
            fft_bandpass(rng.standard_normal(len(t_s)), 2200.0, 9800.0, 2) * np.exp(-t_s / 0.004) * 0.65
            + 0.40 * np.sin(2 * math.pi * 2400.0 * t_s) * np.exp(-t_s / 0.018)
        )
        mix_into(master_bgm, pan_mono(apply_edge_taper(snap_sig, 0.5, 10.0), 0.0), p_info["snap_start"], gain=0.80)
        if i_v1 > i_v0:
            master_bgm[i_v0:i_v1] = 0.0
            zero_windows.append((p_info["vac_start"], p_info["vac_end"]))

    # 5. Preset-Matched Transition Foley at every `event_type == "shutter"`
    for idx_s, sh in enumerate(milestones["shutters"]):
        sh_st = float(sh["start_sec"])
        sh_en = float(sh["end_sec"])
        sh_dur = max(0.08, sh_en - sh_st)
        sh_preset = str(sh.get("preset") or transition_preset)
        i0, i1 = max(0, int(round(sh_st * SR))), min(total_samples, int(round(sh_en * SR)))
        tp = int(0.012 * SR)
        if i0 > tp:
            master_bgm[i0 - tp : i0] *= np.linspace(1.0, 0.0, tp)[:, None]
        if i1 > i0:
            master_bgm[i0:i1] = 0.0
        if i1 + tp < total_samples:
            master_bgm[i1 : i1 + tp] *= np.linspace(0.0, 1.0, tp)[:, None]
        mix_into(master_bgm, synth_transition_foley(sh_preset, sh_dur, seed=7100 + idx_s * 19), sh_st, gain=0.86)

    # Headroom protection & clean end fade
    master_bgm = apply_edge_taper(master_bgm, fade_in_ms=10.0, fade_out_ms=180.0)
    pk = float(np.max(np.abs(master_bgm)))
    if pk > 0.84:
        over = np.abs(master_bgm) > 0.72
        master_bgm[over] = np.sign(master_bgm[over]) * (0.72 + 0.12 * np.tanh((np.abs(master_bgm[over]) - 0.72) / 0.15))

    out_bgm = audio_out_dir / "bgm_foley_48k.wav"
    write_wav_s16(out_bgm, master_bgm, zero_windows=zero_windows)
    print(f"[2/3] Saved {out_bgm.name} ({len(master_bgm)/SR:.3f}s | shutters={len(milestones['shutters'])}, preset={transition_preset})")
    return out_bgm, zero_windows


# ==============================================================================
# Stage 3: Smooth RMS Sidechain Ducking (-7.5 dB A / +2.5 dB B Swell) & 2-Pass R128
# ==============================================================================

def build_sidechain_gain_curve(
    total_samples: int,
    milestones: dict[str, Any],
    vo_a_buf: np.ndarray | None,
    vo_b_buf: np.ndarray | None,
    vo_full_buf: np.ndarray,
    duck_a_db: float = -7.5,
    swell_b_db: float = 2.5,
) -> np.ndarray:
    """Compute clickless RMS-envelope sidechain curve: -7.5dB under Track A, +2.5dB swell under Track B."""
    if vo_a_buf is None or vo_b_buf is None:
        vo_a_buf = np.zeros_like(vo_full_buf)
        vo_b_buf = np.zeros_like(vo_full_buf)
        for ev in milestones["shots"]:
            st, en = float(ev["start_sec"]), float(ev["end_sec"])
            if ev.get("a_start_offset_sec") is not None:
                a0 = st + float(ev["a_start_offset_sec"])
                a1 = min(en, a0 + float(ev.get("dur_a_sec") or (en - a0)) + 0.08)
                vo_a_buf[max(0, int(a0 * SR)) : min(total_samples, int(a1 * SR))] = vo_full_buf[max(0, int(a0 * SR)) : min(total_samples, int(a1 * SR))]
            if ev.get("b_start_offset_sec") is not None:
                b0 = st + float(ev["b_start_offset_sec"])
                b1 = min(en, b0 + float(ev.get("dur_b_sec") or (en - b0)) + 0.12)
                vo_b_buf[max(0, int(b0 * SR)) : min(total_samples, int(b1 * SR))] = vo_full_buf[max(0, int(b0 * SR)) : min(total_samples, int(b1 * SR))]

    # Downsample RMS energy to 400Hz (2.5ms frames) for 50x faster zero-phase Gaussian smoothing
    hop = 120
    env_sr = SR / float(hop)
    n_frames = max(4, (total_samples + hop - 1) // hop)
    pad_n = n_frames * hop - total_samples

    def _frame_pow(buf: np.ndarray) -> np.ndarray:
        p = np.mean(buf ** 2, axis=1)
        if pad_n:
            p = np.pad(p, (0, pad_n))
        return np.mean(p.reshape(n_frames, hop), axis=1)

    env_a = np.sqrt(np.maximum(0.0, fft_gaussian_smooth(_frame_pow(vo_a_buf), sigma_sec=0.055, sample_rate=env_sr)))
    env_b = np.sqrt(np.maximum(0.0, fft_gaussian_smooth(_frame_pow(vo_b_buf), sigma_sec=0.075, sample_rate=env_sr)))
    gate_a = np.clip(fft_gaussian_smooth(np.clip((env_a - 0.008) / 0.032, 0.0, 1.0), sigma_sec=0.070, sample_rate=env_sr), 0.0, 1.0)
    gate_b = np.clip(fft_gaussian_smooth(np.clip((env_b - 0.010) / 0.038, 0.0, 1.0), sigma_sec=0.095, sample_rate=env_sr), 0.0, 1.0)

    # Track B orchestral swell zones (luxury breath/pause intervals, excluding COLD_OPEN, endcard, shutters)
    swell_zone = np.zeros(n_frames, dtype=np.float64)
    p_sid = milestones["punchline_info"]["shot_id"] if milestones.get("punchline_info") else None
    for ev in milestones["shots"]:
        if ev.get("section_id") == "COLD_OPEN" or ev.get("is_endcard") or ev["shot_id"] == p_sid:
            continue
        if ev.get("b_start_offset_sec") is not None or ev.get("mode") in ("luxury", "silent"):
            iz0 = max(0, int(float(ev["start_sec"]) * env_sr))
            iz1 = min(n_frames, int(float(ev["end_sec"]) * env_sr))
            if iz1 > iz0:
                swell_zone[iz0:iz1] = 1.0
    for sh in milestones["shutters"]:
        swell_zone[max(0, int(float(sh["start_sec"]) * env_sr)) : min(n_frames, int(float(sh["end_sec"]) * env_sr))] = 0.0

    b_swell_mask = np.clip(fft_gaussian_smooth(swell_zone * (1.0 - gate_a), sigma_sec=0.14, sample_rate=env_sr), 0.0, 1.0)
    gain_db_ds = duck_a_db * gate_a + (-2.2 * gate_b * (1.0 - gate_a)) + swell_b_db * b_swell_mask * (1.0 - 0.45 * gate_b)
    gain_db_ds = fft_gaussian_smooth(gain_db_ds, sigma_sec=0.040, sample_rate=env_sr)
    gain_lin_ds = 10.0 ** (gain_db_ds / 20.0)
    x_ds = np.arange(n_frames, dtype=np.float64) * hop
    return np.interp(np.arange(total_samples, dtype=np.float64), x_ds, gain_lin_ds)


def measure_loudnorm_json(audio_path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [FFMPEG, "-hide_banner", "-nostats", "-i", str(audio_path),
         "-af", "loudnorm=I=-14.0:TP=-1.2:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    j0, j1 = proc.stderr.rfind("{"), proc.stderr.rfind("}")
    if j0 == -1 or j1 == -1:
        raise RuntimeError(f"Failed to parse ffmpeg loudnorm JSON:\n{proc.stderr}")
    return json.loads(proc.stderr[j0 : j1 + 1])


def verify_audio_file(path: Path) -> dict[str, Any]:
    probe = json.loads(
        subprocess.check_output(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=sample_rate,channels,codec_name,duration",
             "-of", "json", str(path)],
            text=True,
        )
    )
    st = probe["streams"][0]
    ln = measure_loudnorm_json(path)
    return {
        "name": path.name,
        "codec": st["codec_name"],
        "sr": int(st["sample_rate"]),
        "ch": int(st["channels"]),
        "dur": float(st.get("duration") or probe["format"]["duration"]),
        "lufs": float(ln["input_i"]),
        "tp": float(ln["input_tp"]),
        "lra": float(ln["input_lra"]),
    }


def build_broadcast_master(
    vo_wav: Path,
    bgm_wav: Path,
    total_dur_sec: float,
    total_samples: int,
    tmp_dir: Path,
    audio_out_dir: Path,
    milestones: dict[str, Any],
    vo_a_buf: np.ndarray | None,
    vo_b_buf: np.ndarray | None,
    duck_a_db: float = -7.5,
    swell_b_db: float = 2.5,
    bgm_mix_gain: float = 0.72,
) -> tuple[Path, Path]:
    def fit_len(arr: np.ndarray) -> np.ndarray:
        if len(arr) < total_samples:
            return np.vstack([arr, np.zeros((total_samples - len(arr), 2), dtype=np.float64)])
        return arr[:total_samples]

    vo_arr = fit_len(read_wav_48k_stereo(vo_wav, tmp_dir))
    bgm_arr = fit_len(read_wav_48k_stereo(bgm_wav, tmp_dir))

    gain_curve = build_sidechain_gain_curve(
        total_samples, milestones, vo_a_buf, vo_b_buf, vo_arr,
        duck_a_db=duck_a_db, swell_b_db=swell_b_db,
    )
    premix = vo_arr + bgm_arr * (gain_curve[:, None] * bgm_mix_gain)
    premix_wav = tmp_dir / "premix_48k_f32.wav"
    write_wav_f32_via_ffmpeg(premix_wav, premix)

    # Pass 1 & Pass 2 linear EBU R128 loudnorm (-14.0 LUFS / TP <= -1.2 dBTP / LRA 11)
    # Target TP=-1.55dBTP on WAV so 256kbps AAC inter-sample overshoot stays strictly <= -1.2 dBTP
    stats = measure_loudnorm_json(premix_wav)
    ln_pass2 = (
        "loudnorm=I=-14.0:TP=-1.55:LRA=11:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true,aresample={SR}"
    )

    master_wav = audio_out_dir / "master_14lufs.wav"
    master_m4a = audio_out_dir / "master_14lufs.m4a"
    pass2_wav = tmp_dir / "master_pass2.wav"
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(premix_wav),
         "-af", ln_pass2, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(pass2_wav)],
        check=True,
    )

    m_arr = fit_len(read_wav_48k_stereo(pass2_wav, tmp_dir))
    write_wav_s16(master_wav, m_arr)

    # Precision micro-trim if integrated loudness drifts > 0.25 LU while honoring TP <= -1.50 dBTP
    post = measure_loudnorm_json(master_wav)
    i_m, tp_m = float(post["input_i"]), float(post["input_tp"])
    if math.isfinite(i_m) and abs(i_m - (-14.0)) > 0.25:
        delta = min(-14.0 - i_m, (-1.50) - tp_m)
        if abs(delta) >= 0.08:
            m_arr = m_arr * db_to_lin(delta)
            pk = float(np.max(np.abs(m_arr)))
            ceil_lin = db_to_lin(-1.55)
            if pk > ceil_lin:
                m_arr *= ceil_lin / pk
            write_wav_s16(master_wav, m_arr)

    # Encode 256kbps AAC +faststart matching exact timeline duration
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(master_wav),
         "-c:a", "aac", "-b:a", "256k", "-ar", str(SR), "-ac", "2",
         "-t", f"{total_dur_sec:.6f}", "-movflags", "+faststart", str(master_m4a)],
        check=True,
    )
    print(f"[3/3] Saved {master_wav.name} & {master_m4a.name} (exact {total_dur_sec:.3f}s)")
    return master_wav, master_m4a


# ==============================================================================
# CLI Entrypoint
# ==============================================================================

def resolve_path(project_dir: Path, raw: str | None) -> Path | None:
    if not raw:
        return None
    p = Path(raw)
    return p.resolve() if p.is_absolute() else (project_dir / p).resolve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Luxury Parody TVC v2.0 — 8-Archetype Stereo Audio Mastering & 7-Preset Transition Foley Engine"
    )
    parser.add_argument("--project-dir", required=True, help="Project root directory containing timeline_25fps.json")
    parser.add_argument("--timeline", default="timeline_25fps.json", help="Path to timeline_25fps.json (relative or abs)")
    parser.add_argument("--spec", default=None, help="Optional path to *spec*.json")
    parser.add_argument("--theme", default=None, help="Optional path to audio_theme.json override")
    parser.add_argument("--master-only", action="store_true", help="Re-run sidechain + 2-pass R128 mastering only")
    args = parser.parse_args(argv)

    project_dir = Path(args.project_dir).resolve()
    timeline_path = resolve_path(project_dir, args.timeline)
    if not timeline_path or not timeline_path.is_file():
        raise FileNotFoundError(f"timeline_25fps.json not found: {timeline_path}")

    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    spec: dict[str, Any] = {}
    spec_path = resolve_path(project_dir, args.spec)
    if spec_path and spec_path.is_file():
        spec = json.loads(spec_path.read_text(encoding="utf-8"))

    archetype = str(timeline.get("archetype") or spec.get("archetype") or "atelier_sculpture_design")
    profile = dict(ARCHETYPE_PROFILES.get(archetype, ARCHETYPE_PROFILES["atelier_sculpture_design"]))

    # Optional audio_theme.json override
    theme_path = resolve_path(project_dir, args.theme) or (project_dir / "audio_theme.json")
    theme_cfg: dict[str, Any] = {}
    if theme_path.is_file():
        theme_cfg = json.loads(theme_path.read_text(encoding="utf-8"))
        for k in ("bpm", "lead", "pulse", "pad_bright", "reverb_rt60", "gong_hz"):
            if k in theme_cfg:
                profile[k] = theme_cfg[k]

    t_style = timeline.get("transition_style") or timeline.get("shutter_style") or spec.get("transition_style") or spec.get("shutter_style") or {}
    raw_preset = str(theme_cfg.get("transition_preset") or t_style.get("preset") or profile["default_transition"])
    transition_preset = raw_preset if raw_preset in VALID_TRANSITION_PRESETS else LEGACY_TRANSITION_MAP.get(raw_preset, profile["default_transition"])

    total_dur_sec = float(timeline["total_duration_sec"])
    total_samples = int(round(total_dur_sec * SR))
    milestones = resolve_milestones(timeline)

    audio_out_dir = project_dir / "assets" / "audio"
    audio_out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = audio_out_dir / ".tmp_tvc_audio_master"
    shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    print(f"=== TVC Audio Master v2.0 | archetype={archetype} | transition={transition_preset} | dur={total_dur_sec:.2f}s ===")
    try:
        vo_wav = audio_out_dir / "vo_full_48k.wav"
        bgm_wav = audio_out_dir / "bgm_foley_48k.wav"
        vo_a_buf: np.ndarray | None = None
        vo_b_buf: np.ndarray | None = None

        if not (args.master_only and vo_wav.is_file() and bgm_wav.is_file()):
            hall_ir = build_hall_ir(rt60_sec=float(profile["reverb_rt60"]), predelay_ms=20.0, brightness=float(profile["pad_bright"]))
            vo_wav, vo_a_buf, vo_b_buf = build_vo_stem(timeline, total_samples, project_dir, audio_out_dir, tmp_dir, milestones, hall_ir)
            bgm_wav, _ = build_bgm_and_foley(timeline, total_samples, audio_out_dir, milestones, profile, hall_ir, transition_preset)

        master_wav, master_m4a = build_broadcast_master(
            vo_wav=vo_wav,
            bgm_wav=bgm_wav,
            total_dur_sec=total_dur_sec,
            total_samples=total_samples,
            tmp_dir=tmp_dir,
            audio_out_dir=audio_out_dir,
            milestones=milestones,
            vo_a_buf=vo_a_buf,
            vo_b_buf=vo_b_buf,
            duck_a_db=float(theme_cfg.get("duck_a_db", -7.5)),
            swell_b_db=float(theme_cfg.get("swell_b_db", 2.5)),
            bgm_mix_gain=float(theme_cfg.get("bgm_mix_gain", 0.72)),
        )

        print("\n=== Broadcast Audio QC Verification ===")
        for p in (master_wav, master_m4a):
            info = verify_audio_file(p)
            print(
                f"  {info['name']:<20} | dur={info['dur']:.3f}s | {info['sr']}Hz {info['ch']}ch ({info['codec']}) | "
                f"I={info['lufs']:.2f} LUFS | TP={info['tp']:.2f} dBTP | LRA={info['lra']:.2f} LU"
            )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
