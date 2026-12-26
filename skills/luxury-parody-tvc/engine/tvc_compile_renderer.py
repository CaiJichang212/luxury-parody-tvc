#!/usr/bin/env python3
"""Luxury Parody TVC Studio v2.0 — Sandbox-Safe Swift Compiler Cache & Render Orchestrator.

Zero external pip dependencies (Python 3 stdlib only).
- Always forces TMPDIR=/tmp and swiftc -module-cache-path /tmp/luxury_tvc_swift_cache
  so Standard Sandbox execution NEVER hits /var/folders permission errors.
- Caches compiled binary by SHA-256 of tvc_render_engine.swift in
  /tmp/luxury_tvc_engine_v2/tvc_render_<sha12> for instant 0s cross-project reuse.
- Default sandbox profile: 6 workers x libx264 -preset veryfast -crf 17 -threads 2
  (auto-probes h264_videotoolbox in 50ms when running outside sandbox).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR.parent))

try:
    from engine import canonical_output_stem  # noqa: E402
except ImportError:
    def canonical_output_stem(project_dir: str | Path, outer_title: str) -> Tuple[str, str]:
        p = Path(project_dir).resolve()
        date_prefix = dt.date.today().strftime("%Y-%m-%d")
        for part in reversed(p.parts):
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", part):
                date_prefix = part
                break
        cleaned = re.sub(r'[？?！!《》"\'\\/:*?<>|\r\n]+', "", str(outer_title or "").strip()).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        return date_prefix, (cleaned or "luxury_parody_tvc")

SWIFT_SRC = ENGINE_DIR / "tvc_render_engine.swift"
CACHE_DIR = Path("/tmp/luxury_tvc_engine_v2")
SWIFT_MODULE_CACHE = Path("/tmp/luxury_tvc_swift_cache")
VISUAL_STATE_REL = "assets/.video_visual_state.json"


def resolve_ffmpeg() -> str:
    for cand in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError("ffmpeg binary not found (expected /opt/homebrew/bin/ffmpeg)")


def resolve_ffprobe() -> str:
    for cand in ("/opt/homebrew/bin/ffprobe", "/usr/local/bin/ffprobe", "/usr/bin/ffprobe"):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    found = shutil.which("ffprobe")
    if found:
        return found
    raise FileNotFoundError("ffprobe binary not found (expected /opt/homebrew/bin/ffprobe)")


def sandbox_env() -> Dict[str, str]:
    env = os.environ.copy()
    env["TMPDIR"] = "/tmp"
    return env


def _swiftc_toolchain_sig() -> str:
    arch = platform.machine() or "unknown"
    try:
        proc = subprocess.run(
            ["swiftc", "--version"],
            env=sandbox_env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        ver = (proc.stdout or proc.stderr or "").strip().splitlines()
        ver_line = ver[0].strip() if ver else "unknown"
    except Exception:
        ver_line = "unknown"
    return f"{arch}|{ver_line}"


def ensure_compiled_binary(force_rebuild: bool = False) -> Path:
    if not SWIFT_SRC.is_file():
        raise FileNotFoundError(f"Missing Swift engine source: {SWIFT_SRC}")

    hasher = hashlib.sha256()
    hasher.update(SWIFT_SRC.read_bytes())
    hasher.update(b"\n#toolchain:")
    hasher.update(_swiftc_toolchain_sig().encode("utf-8"))
    sha12 = hasher.hexdigest()[:12]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    SWIFT_MODULE_CACHE.mkdir(parents=True, exist_ok=True)
    bin_path = CACHE_DIR / f"tvc_render_{sha12}"

    if bin_path.is_file() and os.access(bin_path, os.X_OK) and not force_rebuild:
        print(f"[tvc_compile_renderer] Reusing cached binary: {bin_path} (0.00s)")
        return bin_path

    tmp_bin = CACHE_DIR / f"tvc_render_{sha12}.{os.getpid()}.tmp"
    cmd = [
        "swiftc",
        "-O",
        "-module-cache-path",
        str(SWIFT_MODULE_CACHE),
        str(SWIFT_SRC),
        "-o",
        str(tmp_bin),
    ]
    t0 = time.monotonic()
    print(f"[tvc_compile_renderer] Compiling {SWIFT_SRC.name} -> {bin_path} ...")
    proc = subprocess.run(cmd, env=sandbox_env(), capture_output=True, text=True)
    elapsed = time.monotonic() - t0
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.stderr.strip():
        print(proc.stderr.strip(), file=sys.stderr)
    if proc.returncode != 0:
        if tmp_bin.exists():
            tmp_bin.unlink(missing_ok=True)
        raise RuntimeError(f"swiftc failed with exit code {proc.returncode}")

    os.chmod(tmp_bin, 0o755)
    os.replace(tmp_bin, bin_path)
    print(f"[tvc_compile_renderer] Compiled successfully in {elapsed:.2f}s -> {bin_path}")
    return bin_path


def resolve_timeline_path(project_dir: Path, timeline_arg: Optional[str]) -> Path:
    if timeline_arg:
        p = Path(timeline_arg)
        return p if p.is_absolute() else (project_dir / p)
    return project_dir / "timeline_25fps.json"


def discover_spec_path(project_dir: Path, spec_arg: Optional[str]) -> Optional[Path]:
    if spec_arg:
        p = Path(spec_arg)
        resolved = p if p.is_absolute() else (project_dir / p)
        if resolved.is_file():
            return resolved
    direct = project_dir / "spec.json"
    if direct.is_file():
        return direct
    for cand in sorted(project_dir.glob("*spec*.json")):
        if cand.is_file():
            return cand
    return None


def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def sanitize_title(raw: str) -> str:
    _, clean = canonical_output_stem(Path("."), str(raw or ""))
    return clean


def resolve_date_prefix(project_dir: Path) -> str:
    date_prefix, _ = canonical_output_stem(project_dir, "tvc")
    return date_prefix


def resolve_final_mp4_path(project_dir: Path, timeline_data: Dict[str, Any], spec_data: Optional[Dict[str, Any]]) -> Path:
    titles = timeline_data.get("titles") or (spec_data or {}).get("titles") or {}
    raw_title = (
        titles.get("outer_title")
        or timeline_data.get("project_slug")
        or (spec_data or {}).get("project_slug")
        or project_dir.name
    )
    date_prefix, clean = canonical_output_stem(project_dir, str(raw_title))
    return project_dir / f"{date_prefix}-{clean}.mp4"


def resolve_default_cover_prefix(project_dir: Path, timeline_data: Dict[str, Any], spec_data: Optional[Dict[str, Any]]) -> str:
    titles = timeline_data.get("titles") or (spec_data or {}).get("titles") or {}
    raw_title = (
        titles.get("outer_title")
        or timeline_data.get("project_slug")
        or (spec_data or {}).get("project_slug")
        or project_dir.name
    )
    date_prefix, clean = canonical_output_stem(project_dir, str(raw_title))
    return f"{date_prefix}-{clean}-B站封面"


def find_last_shot_id(timeline_data: Dict[str, Any]) -> str:
    last_sid = "S38"
    for ev in timeline_data.get("events", []):
        if ev.get("event_type") == "shot" and ev.get("shot_id"):
            last_sid = str(ev["shot_id"])
    return last_sid


def _asset_stat_sig(project_dir: Path, rel_or_abs: Optional[str]) -> Optional[Dict[str, Any]]:
    if not rel_or_abs:
        return None
    p = Path(str(rel_or_abs))
    full = p if p.is_absolute() else (project_dir / p)
    if not full.is_file():
        return {"path": str(rel_or_abs), "exists": False}
    st = full.stat()
    return {"path": str(rel_or_abs), "exists": True, "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def compute_timeline_visual_hash(project_dir: Path, timeline_data: Dict[str, Any]) -> str:
    """Compute a deterministic hash of all visual frames, frame boundaries, and burned-in subtitle/card text."""
    visual_events: List[Dict[str, Any]] = []
    for ev in timeline_data.get("events", []):
        sid = ev.get("shot_id")
        clip_default = f"assets/clips/{sid}.mp4" if sid else None
        ev_entry: Dict[str, Any] = {
            "event_type": ev.get("event_type"),
            "section_id": ev.get("section_id"),
            "shot_id": sid,
            "shutter_id": ev.get("shutter_id"),
            "is_endcard": ev.get("is_endcard"),
            "endcard_has_baked_slogan": ev.get("endcard_has_baked_slogan"),
            "mode": ev.get("mode"),
            "preset": ev.get("preset"),
            "primary_hex": ev.get("primary_hex"),
            "secondary_hex": ev.get("secondary_hex"),
            "flash_hex": ev.get("flash_hex"),
            "start_frame": ev.get("start_frame"),
            "duration_frames": ev.get("duration_frames"),
            "end_frame": ev.get("end_frame"),
            "camera_motion": ev.get("camera_motion"),
            "is_foreign_b": ev.get("is_foreign_b"),
            "is_italian_b": ev.get("is_italian_b"),
            "director_subtitles": ev.get("director_subtitles"),
            "luxury_card": ev.get("luxury_card"),
            "luxury_card_cue": ev.get("luxury_card_cue"),
            "image_sig": _asset_stat_sig(project_dir, ev.get("image_rel")),
            "end_image_sig": _asset_stat_sig(project_dir, ev.get("end_image_rel")),
            "clip_sig": _asset_stat_sig(project_dir, ev.get("clip_rel") or clip_default),
        }
        visual_events.append(ev_entry)

    payload = {
        "fps": timeline_data.get("fps", 25),
        "width": timeline_data.get("width", 1920),
        "height": timeline_data.get("height", 1080),
        "total_frames": timeline_data.get("total_frames"),
        "total_duration_sec": timeline_data.get("total_duration_sec"),
        "titles": timeline_data.get("titles"),
        "brand_vi": timeline_data.get("brand_vi"),
        "transition_style": timeline_data.get("transition_style") or timeline_data.get("shutter_style"),
        "events": visual_events,
    }
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def record_visual_render_state(project_dir: Path, timeline_data: Dict[str, Any]) -> Path:
    state_path = project_dir / VISUAL_STATE_REL
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state = {
        "timeline_visual_hash": compute_timeline_visual_hash(project_dir, timeline_data),
        "total_frames": timeline_data.get("total_frames"),
        "total_duration_sec": timeline_data.get("total_duration_sec"),
        "video_path": "assets/video_1080p25_visual.mp4",
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return state_path


def probe_media_duration(path: Path) -> float:
    ffprobe_bin = resolve_ffprobe()
    proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        env=sandbox_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"ffprobe failed for {path}: {proc.stderr.strip()}")
    return float(proc.stdout.strip())


def pre_extract_clips(project_dir: Path, timeline_path: Path) -> Tuple[int, Optional[Path]]:
    """Extract assets/clips/<SID>.mp4 into _tmp_clip_frames/<SID>/frame_%04d.jpg @ 25fps.

    Writes a per-clip `.source_sig` (`size + mtime_ns + fps`) so replaced clips always invalidate stale
    frames, and passes updated `clip_frames_dir_rel` via an independent `_tmp_render_timeline.json`
    without EVER mutating `timeline_25fps.json` in place.
    """
    clips_dir = project_dir / "assets" / "clips"
    if not clips_dir.is_dir() or not timeline_path.is_file():
        return 0, None

    timeline_data = load_json(timeline_path)
    fps = int(timeline_data.get("fps") or 25)
    ffmpeg_bin = resolve_ffmpeg()
    extracted = 0
    needs_manifest = False

    for ev in timeline_data.get("events", []):
        if ev.get("event_type") != "shot":
            continue
        sid = ev.get("shot_id")
        if not sid:
            continue
        clip_candidates: List[Path] = []
        if ev.get("clip_rel"):
            cp = Path(str(ev["clip_rel"]))
            clip_candidates.append(cp if cp.is_absolute() else (project_dir / cp))
        clip_candidates.append(clips_dir / f"{sid}.mp4")

        clip_file = next((p for p in clip_candidates if p.is_file()), None)
        if clip_file is None:
            continue

        rel_dir = f"_tmp_clip_frames/{sid}"
        out_dir = project_dir / rel_dir
        sig_file = out_dir / ".source_sig"
        st = clip_file.stat()
        expected_sig = f"{clip_file.resolve()}|{st.st_size}|{st.st_mtime_ns}|fps={fps}"

        existing = sorted(out_dir.glob("frame_*.jpg")) if out_dir.is_dir() else []
        cached_sig = sig_file.read_text(encoding="utf-8").strip() if sig_file.is_file() else ""
        if (not existing) or (cached_sig != expected_sig):
            if out_dir.is_dir():
                shutil.rmtree(out_dir, ignore_errors=True)
            out_dir.mkdir(parents=True, exist_ok=True)
            cmd = [
                ffmpeg_bin,
                "-nostdin",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(clip_file),
                "-vf",
                f"fps={fps},scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080",
                "-q:v",
                "2",
                str(out_dir / "frame_%04d.jpg"),
            ]
            proc = subprocess.run(cmd, env=sandbox_env(), capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"Failed extracting clip {clip_file}: {proc.stderr.strip()}")
            sig_file.write_text(expected_sig + "\n", encoding="utf-8")
            extracted += 1

        if ev.get("clip_frames_dir_rel") != rel_dir:
            ev["clip_frames_dir_rel"] = rel_dir
            needs_manifest = True

    if needs_manifest:
        tmp_manifest = project_dir / "_tmp_render_timeline.json"
        tmp_manifest.write_text(json.dumps(timeline_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"[tvc_compile_renderer] Prepared temporary render manifest {tmp_manifest.name} "
            f"({extracted} clip(s) extracted; {timeline_path.name} untouched)"
        )
        return extracted, tmp_manifest
    if extracted:
        print(f"[tvc_compile_renderer] Extracted {extracted} updated clip(s) into _tmp_clip_frames/")
    return extracted, None


def run_engine(
    bin_path: Path,
    project_dir: Path,
    extra_args: List[str],
    timeline_arg: Optional[str] = None,
    spec_arg: Optional[str] = None,
) -> None:
    cmd = [str(bin_path), "--project-dir", str(project_dir)]
    if timeline_arg:
        cmd.extend(["--timeline", timeline_arg])
    if spec_arg:
        cmd.extend(["--spec", spec_arg])
    cmd.extend(extra_args)

    proc = subprocess.run(cmd, env=sandbox_env())
    if proc.returncode != 0:
        raise RuntimeError(f"tvc_render_engine failed (exit {proc.returncode}): {' '.join(cmd)}")


def mux_final_mp4(project_dir: Path, timeline_path: Path, spec_path: Optional[Path]) -> Optional[Path]:
    visual_mp4 = project_dir / "assets" / "video_1080p25_visual.mp4"
    if not visual_mp4.is_file():
        raise FileNotFoundError(f"Visual video not found for muxing: {visual_mp4}")

    m4a_path = project_dir / "assets" / "audio" / "master_14lufs.m4a"
    wav_path = project_dir / "assets" / "audio" / "master_14lufs.wav"
    audio_path = m4a_path if m4a_path.is_file() else (wav_path if wav_path.is_file() else None)
    if audio_path is None:
        print("[tvc_compile_renderer] No master_14lufs.m4a/wav found -> skipping audio mux")
        return None

    timeline_data = load_json(timeline_path)
    spec_data = load_json(spec_path) if spec_path and spec_path.is_file() else None
    out_mp4 = resolve_final_mp4_path(project_dir, timeline_data, spec_data)
    ffmpeg_bin = resolve_ffmpeg()

    audio_codec = ["-c:a", "copy"] if audio_path.suffix.lower() == ".m4a" else ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
    cmd = [
        ffmpeg_bin,
        "-nostdin",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(visual_mp4),
        "-i",
        str(audio_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        *audio_codec,
        "-movflags",
        "+faststart",
        "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, env=sandbox_env(), capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg mux failed: {proc.stderr.strip()}")
    print(f"[tvc_compile_renderer] Lossless mux complete -> {out_mp4}")
    return out_mp4


def mux_only_guarded(project_dir: Path, timeline_path: Path, spec_path: Optional[Path]) -> int:
    """Strictly guarded mux-only mode (for pure audio/BGM/LUFS tuning only).

    Verifies:
      1. `assets/video_1080p25_visual.mp4` and master audio exist.
      2. `timeline_visual_hash` matches the last rendered visual state (frame boundaries + subtitles + visual mtime/size).
      3. `abs(video_dur - audio_dur) <= 0.12s`.
    Exits 2 on any mismatch, instructing caller to run `render-all`.
    """
    visual_mp4 = project_dir / "assets" / "video_1080p25_visual.mp4"
    if not visual_mp4.is_file():
        print(
            f"ERROR [MUX_ONLY_NO_VIDEO]: Missing {visual_mp4} -> run 'render-all' first.",
            file=sys.stderr,
        )
        return 2

    m4a_path = project_dir / "assets" / "audio" / "master_14lufs.m4a"
    wav_path = project_dir / "assets" / "audio" / "master_14lufs.wav"
    audio_path = m4a_path if m4a_path.is_file() else (wav_path if wav_path.is_file() else None)
    if audio_path is None:
        print(
            "ERROR [MUX_ONLY_NO_AUDIO]: Missing assets/audio/master_14lufs.m4a (or .wav) -> run tvc_audio_master.py first.",
            file=sys.stderr,
        )
        return 2

    if not timeline_path.is_file():
        print(f"ERROR [MUX_ONLY_NO_TIMELINE]: Missing {timeline_path} -> run 'render-all'.", file=sys.stderr)
        return 2

    timeline_data = load_json(timeline_path)
    state_path = project_dir / VISUAL_STATE_REL
    if not state_path.is_file():
        print(
            f"ERROR [MUX_ONLY_NO_HASH]: Missing {VISUAL_STATE_REL} visual hash stamp -> run 'render-all' instead of 'mux-only'.",
            file=sys.stderr,
        )
        return 2

    try:
        saved_state = load_json(state_path)
    except Exception as exc:
        print(
            f"ERROR [MUX_ONLY_BAD_HASH]: Corrupt {VISUAL_STATE_REL} ({exc}) -> run 'render-all' instead of 'mux-only'.",
            file=sys.stderr,
        )
        return 2

    current_hash = compute_timeline_visual_hash(project_dir, timeline_data)
    saved_hash = str(saved_state.get("timeline_visual_hash") or "")
    if not saved_hash or saved_hash != current_hash:
        print(
            "ERROR [MUX_ONLY_STALE]: timeline_visual_hash mismatch "
            "(frame boundaries, subtitles, or visual assets changed since last render) -> run 'render-all' instead of 'mux-only'.",
            file=sys.stderr,
        )
        return 2

    video_dur = probe_media_duration(visual_mp4)
    audio_dur = probe_media_duration(audio_path)
    delta = abs(video_dur - audio_dur)
    if delta > 0.12:
        print(
            f"ERROR [MUX_ONLY_DURATION_DRIFT]: video_dur={video_dur:.3f}s vs audio_dur={audio_dur:.3f}s "
            f"(delta={delta:.3f}s > 0.12s) -> run 'render-all' instead of 'mux-only'.",
            file=sys.stderr,
        )
        return 2

    mux_final_mp4(project_dir, timeline_path, spec_path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Luxury Parody TVC v2.0 — Sandbox-Safe Swift Render Compiler & Orchestrator"
    )
    parser.add_argument("--compile-only", action="store_true", help="Compile & cache Swift engine binary only")
    parser.add_argument("--force-rebuild", action="store_true", help="Force recompile ignoring SHA-256 cache")

    sub = parser.add_subparsers(dest="command")

    p_compile = sub.add_parser("compile-only", help="Compile & cache Swift engine binary only")
    p_compile.add_argument("--force-rebuild", action="store_true")

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--project-dir", required=True, help="Target TVC project directory")
        p.add_argument("--timeline", default=None, help="Optional timeline_25fps.json path (rel or abs)")
        p.add_argument("--spec", default=None, help="Optional spec.json path (rel or abs)")

    p_rv = sub.add_parser("render-video", help="Render 1080p25 visual MP4 (and optionally mux master audio)")
    add_common(p_rv)
    p_rv.add_argument("--workers", type=int, default=6)
    p_rv.add_argument("--encoder", choices=("auto", "hw", "sw"), default="auto")
    p_rv.add_argument("--mux", action="store_true", help="Mux with assets/audio/master_14lufs.m4a")

    p_ec = sub.add_parser("compose-endcard", help="Compose deterministic CoreGraphics vector brand endcard (requires *_bg.jpg)")
    add_common(p_ec)
    p_ec.add_argument("--allow-inplace-endcard", action="store_true", help="Allow composing onto existing S_last.jpg if *_bg.jpg is absent")

    p_cv = sub.add_parser("render-covers", help="Render 16:9 and 4:3 Bilibili covers (safe-zone verified)")
    add_common(p_cv)
    p_cv.add_argument("--cover-prefix", default=None, help="Optional output filename stem prefix")

    p_tg = sub.add_parser("transition-gallery", help="Render all 7 sprocket-free transitions + 4x2 contact sheet")
    add_common(p_tg)
    p_tg.add_argument("--out-dir", required=True, help="Output directory for transition peak frames & sheet")

    p_pf = sub.add_parser("preview-frame", help="Render a single 1920x1080 preview frame JPEG")
    add_common(p_pf)
    p_pf.add_argument("--frame", type=int, required=True)
    p_pf.add_argument("--out", required=True)

    p_all = sub.add_parser("render-all", help="Full pipeline: optional endcard -> 1080p25 video -> lossless mux -> dual covers")
    add_common(p_all)
    p_all.add_argument("--workers", type=int, default=6)
    p_all.add_argument("--encoder", choices=("auto", "hw", "sw"), default="auto")
    p_all.add_argument("--force-endcard", action="store_true", help="Compose endcard even if S_last_bg.jpg is absent")
    p_all.add_argument("--cover-prefix", default=None, help="Optional output filename stem prefix for covers")

    p_mux = sub.add_parser("mux-only", help="Guarded lossless re-mux for pure BGM/LUFS audio tuning (strict visual hash + duration check)")
    add_common(p_mux)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.compile_only or args.command == "compile-only":
        ensure_compiled_binary(force_rebuild=getattr(args, "force_rebuild", False))
        return 0

    if not args.command:
        parser.print_help()
        return 0

    project_dir = Path(args.project_dir).resolve()
    timeline_path = resolve_timeline_path(project_dir, args.timeline)
    spec_path = discover_spec_path(project_dir, args.spec)
    spec_arg = str(spec_path) if spec_path else args.spec

    if args.command == "mux-only":
        return mux_only_guarded(project_dir, timeline_path, spec_path)

    bin_path = ensure_compiled_binary(force_rebuild=args.force_rebuild)

    if args.command == "render-video":
        _, tmp_manifest = pre_extract_clips(project_dir, timeline_path)
        effective_tl = str(tmp_manifest) if tmp_manifest else args.timeline
        try:
            run_engine(bin_path, project_dir, ["--encoder", args.encoder, "--all", str(args.workers)], effective_tl, spec_arg)
        finally:
            if tmp_manifest and tmp_manifest.exists():
                tmp_manifest.unlink(missing_ok=True)
        if timeline_path.is_file():
            record_visual_render_state(project_dir, load_json(timeline_path))
        if args.mux:
            mux_final_mp4(project_dir, timeline_path, spec_path)
        return 0

    if args.command == "compose-endcard":
        extra = ["--compose-endcard"]
        if args.allow_inplace_endcard:
            extra.append("--allow-inplace-endcard")
        run_engine(bin_path, project_dir, extra, args.timeline, spec_arg)
        return 0

    if args.command == "render-covers":
        extra = ["--render-covers"]
        cover_prefix = args.cover_prefix
        if not cover_prefix and timeline_path.is_file():
            tl_data = load_json(timeline_path)
            sp_data = load_json(spec_path) if spec_path and spec_path.is_file() else None
            cover_prefix = resolve_default_cover_prefix(project_dir, tl_data, sp_data)
        if cover_prefix:
            extra.extend(["--cover-prefix", cover_prefix])
        run_engine(bin_path, project_dir, extra, args.timeline, spec_arg)
        return 0

    if args.command == "transition-gallery":
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        run_engine(bin_path, project_dir, ["--render-transition-gallery", str(out_dir)], args.timeline, spec_arg)
        return 0

    if args.command == "preview-frame":
        run_engine(bin_path, project_dir, ["--preview-frame", str(args.frame), str(args.out)], args.timeline, spec_arg)
        return 0

    if args.command == "render-all":
        timeline_data = load_json(timeline_path)
        spec_data = load_json(spec_path) if spec_path and spec_path.is_file() else None
        last_sid = find_last_shot_id(timeline_data)
        last_ev = next((ev for ev in reversed(timeline_data.get("events", [])) if ev.get("event_type") == "shot"), {})
        bg_rel = last_ev.get("bg_image_rel") or f"assets/frames/{last_sid}_bg.jpg"
        bg_plate = project_dir / str(bg_rel)
        if bg_plate.is_file():
            run_engine(bin_path, project_dir, ["--compose-endcard"], args.timeline, spec_arg)
        elif args.force_endcard:
            run_engine(bin_path, project_dir, ["--compose-endcard", "--allow-inplace-endcard"], args.timeline, spec_arg)
        else:
            print(f"[tvc_compile_renderer] {bg_plate.name} not present (and --force-endcard not set) -> preserving existing endcard frame")

        _, tmp_manifest = pre_extract_clips(project_dir, timeline_path)
        effective_tl = str(tmp_manifest) if tmp_manifest else args.timeline
        try:
            run_engine(bin_path, project_dir, ["--encoder", args.encoder, "--all", str(args.workers)], effective_tl, spec_arg)
        finally:
            if tmp_manifest and tmp_manifest.exists():
                tmp_manifest.unlink(missing_ok=True)
        record_visual_render_state(project_dir, load_json(timeline_path))
        mux_final_mp4(project_dir, timeline_path, spec_path)

        cover_args = ["--render-covers"]
        cover_prefix = args.cover_prefix or resolve_default_cover_prefix(project_dir, timeline_data, spec_data)
        if cover_prefix:
            cover_args.extend(["--cover-prefix", cover_prefix])
        run_engine(bin_path, project_dir, cover_args, args.timeline, spec_arg)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
