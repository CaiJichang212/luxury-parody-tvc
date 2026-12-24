#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v3.0.0 — Operations, Preflight, Registry Locks, Pure-Stdlib Asset Audits & Finalize QA CLI.
Pure Python 3 standard library only (calls ffmpeg/ffprobe via subprocess where media decoding is required).

Subcommands:
  preflight        Composite Step 0 check (verify-inputs + concurrent env-check + read-only probe-backends + registry-summary, optional --reserve 4h TTL lock)
  registry-summary Compact Mode A / Step 0 readout of recent 3 entries + active in_flight locks (<300B)
  env-check        Verify python3/numpy, ffmpeg/ffprobe, swiftc concurrently and write env_manifest.json
  probe-backends   Atomic flock-guarded circuit-breaker cache (rejects exit 16/21 from --mark-429; --show is strictly read-only)
  verify-inputs    Step 0 read-only path disambiguation
  seed-registry    Scan historical project folders to populate tvc_series_registry.json (SSOT MC-02 clean)
  update-registry  Atomically upsert a completed project and clear its in_flight reservation
  check-frames     Pure-Stdlib JPEG/PNG/WebP header & resolution validator (zero PIL dependency)
  normalize-frames Normalize non-1920x1080 or non-JPG frames in assets/frames/ via ffmpeg
  verify-wave2     Verify Wave 2 frames & auto-emit docs/followup_missing_wave2_<shard>.md for v2.1 followup(dir, task_id, text_path)
  audit-wavs       Pure-Stdlib wave.open() VO audit & auto-emit docs/followup_missing_vo_<batch>.md
  inspect-timeline Compact summary of timeline_25fps.json (replaces brittle ad-hoc python -c scripts)
  contact-sheet    Stitch assets/frames/S*.jpg into docs/contact_sheet_G3.jpg (dedupes S<N>.jpg vs S<N>_bg.jpg)
  verify-all       Real-threshold final QA (1080p25, duration, MP4-timeline delta <=0.25s, ASL, EBU R128, non-empty SRT 0ms overlap, covers, endcard)
  finalize         Composite Step 6 QA (verify-all + JianYing draft + Bilibili copy + optional registry commit, <=2.0s concurrent)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import datetime as dt
import fcntl
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR.parent))

from engine import (  # noqa: E402
    ARCHETYPE_PROFILES,
    FFMPEG_BIN,
    FFPROBE_BIN,
    VERSION,
    detect_is_caviar_topic,
    discover_python_candidates,
    discover_registry_path,
    find_spec_file,
    resolve_duration_bounds,
    resolve_transition_style,
    sanitize_prompt,
    scan_positive_cliches,
)

DEFAULT_HEALTH_FILE = "/tmp/tvc_backend_health.json"
KNOWN_BACKENDS = ("gemini_app_image", "gemini_app_tts", "image-generator", "ark")
RESERVATION_TTL_SEC = 4 * 3600  # 4h TTL for preflight --reserve
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def _now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _now_iso() -> str:
    return _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(val: Optional[str]) -> Optional[dt.datetime]:
    if not val:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        d = dt.datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d
    except ValueError:
        return None


@contextlib.contextmanager
def _file_lock(target_path: Path) -> Iterator[None]:
    lock_path = target_path.with_name(f".{target_path.name}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


def _run_quick(cmd: List[str], timeout: float = 5.0) -> Tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout after {timeout}s"
    except Exception as exc:  # pragma: no cover
        return 1, "", str(exc)


# ---------------------------------------------------------------------------
# Pure-Stdlib Image Header Dimension Parser (Zero PIL, Zero Subprocess)
# ---------------------------------------------------------------------------
def read_image_dims_stdlib(img_path: Path) -> Tuple[int, int]:
    """Read (width, height) from PNG, JPEG, or WebP headers using pure Python stdlib."""
    try:
        with open(img_path, "rb") as f:
            head = f.read(32)
            if len(head) < 12:
                return (0, 0)
            # PNG
            if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                w, h = struct.unpack(">II", head[16:24])
                return (int(w), int(h))
            # WebP
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                chunk = head[12:16]
                if chunk == b"VP8X" and len(head) >= 30:
                    w = 1 + int.from_bytes(head[24:27], "little")
                    h = 1 + int.from_bytes(head[27:30], "little")
                    return (w, h)
                if chunk == b"VP8 " and len(head) >= 30:
                    w = struct.unpack("<H", head[26:28])[0] & 0x3FFF
                    h = struct.unpack("<H", head[28:30])[0] & 0x3FFF
                    return (int(w), int(h))
                if chunk == b"VP8L" and len(head) >= 25:
                    b0, b1, b2, b3 = head[21:25]
                    w = 1 + (((b1 & 0x3F) << 8) | b0)
                    h = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
                    return (int(w), int(h))
            # JPEG
            if head[:2] == b"\xff\xd8":
                f.seek(2)
                while True:
                    byte = f.read(1)
                    if not byte:
                        break
                    while byte == b"\xff":
                        byte = f.read(1)
                        if not byte:
                            return (0, 0)
                    marker = byte[0]
                    if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                        continue
                    seg_len_b = f.read(2)
                    if len(seg_len_b) < 2:
                        break
                    seg_len = struct.unpack(">H", seg_len_b)[0]
                    if seg_len < 2:
                        break
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                        sof = f.read(5)
                        if len(sof) < 5:
                            break
                        h, w = struct.unpack(">HH", sof[1:5])
                        return (int(w), int(h))
                    f.seek(seg_len - 2, os.SEEK_CUR)
    except OSError:
        return (0, 0)
    return (0, 0)


def _check_python_numpy(py_bin: str) -> Dict[str, Any]:
    path_obj = Path(py_bin)
    if not path_obj.exists():
        return {"path": py_bin, "exists": False, "version": None, "numpy": False, "numpy_version": None}
    rc, out, err = _run_quick(
        [py_bin, "-c", "import sys; print(sys.version.split()[0]); import numpy; print(numpy.__version__)"],
        timeout=5.0,
    )
    if rc == 0:
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        return {
            "path": py_bin,
            "exists": True,
            "version": lines[0] if len(lines) >= 1 else None,
            "numpy": True,
            "numpy_version": lines[1] if len(lines) >= 2 else None,
        }
    rc_v, out_v, _ = _run_quick([py_bin, "--version"], timeout=5.0)
    ver = out_v.replace("Python ", "").strip() if rc_v == 0 else None
    return {"path": py_bin, "exists": True, "version": ver, "numpy": False, "numpy_version": None, "note": err[:120]}


def _find_numpy_python_candidates() -> List[str]:
    return discover_python_candidates()


def _run_env_check_data(project_dir: Path, write_manifest: bool = True) -> Dict[str, Any]:
    ffmpeg_path = FFMPEG_BIN
    ffprobe_path = FFPROBE_BIN
    swiftc_path = shutil.which("swiftc") or "/usr/bin/swiftc"
    py_cands = _find_numpy_python_candidates()

    # Concurrent local runtime probe (python candidates + ffmpeg + ffprobe + swiftc)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(5, len(py_cands) + 3)) as ex:
        py_futs = [ex.submit(_check_python_numpy, c) for c in py_cands]
        f_ff = ex.submit(_run_quick, [ffmpeg_path, "-version"])
        f_fp = ex.submit(_run_quick, [ffprobe_path, "-version"])
        f_sw = ex.submit(_run_quick, [swiftc_path, "--version"])

        py_results = [f.result() for f in py_futs]
        rc_ff, out_ff, _ = f_ff.result()
        rc_fp, out_fp, _ = f_fp.result()
        rc_sw, out_sw, _ = f_sw.result()

    current_py = py_results[0] if py_results else _check_python_numpy(sys.executable)
    homebrew_py = next((r for r in py_results if r["path"].startswith("/opt/homebrew/") and r["numpy"]), None)
    if homebrew_py is None:
        homebrew_py = next((r for r in py_results if r["path"] == "/opt/homebrew/bin/python3"), current_py)

    preferred_numpy_py = next((r["path"] for r in py_results if r["numpy"]), None)

    ff_line = out_ff.splitlines()[0] if rc_ff == 0 and out_ff else None
    fp_line = out_fp.splitlines()[0] if rc_fp == 0 and out_fp else None
    sw_line = out_sw.splitlines()[0] if rc_sw == 0 and out_sw else None

    manifest = {
        "schema_version": "3.0",
        "engine_version": VERSION,
        "checked_at": _now_iso(),
        "project_dir": str(project_dir),
        "VIDEO_GEN_AVAILABLE": False,
        "python": {
            "current": current_py,
            "homebrew": homebrew_py,
            "preferred_numpy_python": preferred_numpy_py,
        },
        "ffmpeg": {"path": ffmpeg_path, "available": rc_ff == 0, "version": ff_line},
        "ffprobe": {"path": ffprobe_path, "available": rc_fp == 0, "version": fp_line},
        "swiftc": {"path": swiftc_path, "available": rc_sw == 0, "version": sw_line},
        "ready": bool(rc_ff == 0 and rc_fp == 0 and rc_sw == 0 and preferred_numpy_py is not None),
    }

    if write_manifest:
        project_dir.mkdir(parents=True, exist_ok=True)
        _atomic_write_json(project_dir / "env_manifest.json", manifest)
    return manifest


def cmd_env_check(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    manifest = _run_env_check_data(project_dir, write_manifest=True)
    if getattr(args, "format", "compact") == "json":
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    else:
        np_py = manifest["python"]["preferred_numpy_python"] or "MISSING"
        print(
            f"{'✅' if manifest['ready'] else '🔴'} env-check | ready={manifest['ready']} | "
            f"numpy={np_py} | ffmpeg={manifest['ffmpeg']['available']} | swiftc={manifest['swiftc']['available']}"
        )
    return 0 if manifest["ready"] else 2


# ---------------------------------------------------------------------------
# Subcommand 2: probe-backends (v3.0 flock + exit 16/21 rejection + read-only --show)
# ---------------------------------------------------------------------------
def _default_health_doc() -> Dict[str, Any]:
    return {
        "schema_version": "3.0",
        "updated_at": _now_iso(),
        "backends": {
            b: {
                "status": "unknown",
                "available": False,
                "cooldown_until_ts": 0.0,
                "cooldown_until_iso": None,
                "last_checked_at": None,
                "detail": "",
            }
            for b in KNOWN_BACKENDS
        },
    }


def _load_health(health_path: Path) -> Dict[str, Any]:
    doc = _default_health_doc()
    if health_path.is_file():
        try:
            raw = json.loads(health_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("backends"), dict):
                doc["updated_at"] = raw.get("updated_at") or doc["updated_at"]
                for k, v in raw["backends"].items():
                    if isinstance(v, dict):
                        doc["backends"][k] = dict(v)
        except Exception:
            pass
    return doc


def _expire_cooldowns_in_memory(health: Dict[str, Any], now_ts: float) -> None:
    for info in health.get("backends", {}).values():
        if not isinstance(info, dict):
            continue
        cd_ts = float(info.get("cooldown_until_ts") or 0.0)
        if info.get("status") == "cooldown_429" and cd_ts > 0 and now_ts >= cd_ts:
            info["status"] = "recovered"
            info["cooldown_until_ts"] = 0.0
            info["cooldown_until_iso"] = None
            info["detail"] = "Previous 429 cooldown expired"


def _probe_single_backend(name: str) -> Tuple[bool, str]:
    """Fast non-interactive (< /dev/null) local availability probe. Zero personal paths."""
    if name in ("gemini_app_image", "gemini_app_tts", "gemini-app"):
        app_exists = Path("/Applications/Gemini.app").exists() or (Path.home() / "Applications" / "Gemini.app").exists()
        skill_exists = (Path.home() / ".agents" / "skills" / "gemini-app" / "SKILL.md").exists()
        if app_exists and skill_exists:
            return True, "Gemini.app & ~/.agents/skills/gemini-app detected"
        if skill_exists:
            return True, "gemini-app skill detected"
        return False, "Gemini.app / gemini-app skill not detected locally"

    if name == "image-generator":
        cli = shutil.which("image-generator") or shutil.which("imagen")
        has_key = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        if cli:
            return True, f"CLI found at {cli}"
        if has_key:
            return True, "GEMINI_API_KEY/GOOGLE_API_KEY configured"
        return True, "Built-in host tool managed by runtime"

    if name == "ark":
        has_key = bool(os.environ.get("ARK_API_KEY") or os.environ.get("VOLC_ACCESSKEY"))
        ep = (
            os.environ.get("ARK_ENDPOINT_ID")
            or os.environ.get("ARK_IMAGE_ENDPOINT")
            or os.environ.get("ARK_MODEL")
            or ""
        ).strip()
        has_ep = bool(re.match(r"^ep-[A-Za-z0-9_-]+$", ep))
        if has_key and has_ep:
            return True, f"ARK_API_KEY + valid endpoint ({ep[:12]}...) configured"
        if has_key and not has_ep:
            return False, "ARK_API_KEY set but missing valid ep-... endpoint ID (ARK_ENDPOINT_ID/ARK_MODEL)"
        return False, "ARK_API_KEY & ep-... endpoint not set"

    return False, f"Unknown backend {name}"


def _validate_mark_429(exit_code: Optional[int], reason: Optional[str]) -> Tuple[bool, str]:
    """
    v2.1 Circuit-Breaker Gate (D2-B / MC-05):
      - Explicitly REJECTS exit 16 (incomplete -> followup) and exit 21 (queue congestion -> backoff).
      - Only accepts exit 20 (QUOTA_EXHAUSTED) or verified quota_alert / HTTP 429 reason.
    """
    if exit_code is not None:
        if exit_code in (16, 21):
            return False, (
                f"REFUSED --mark-429 for exit {exit_code}: "
                + ("exit 16 means incomplete output (use followup_missing_*.md, NOT 429 cooldown!)"
                   if exit_code == 16
                   else "exit 21 means queue congestion (check global_slots and backoff, NOT 429 cooldown!)")
            )
        if exit_code not in (20, 429):
            return False, f"REFUSED --mark-429 for exit {exit_code}: only exit 20 (quota exhausted) or HTTP 429 may trip 429 cooldown."

    r_low = (reason or "").strip().lower()
    if r_low:
        if any(bad in r_low for bad in ("exit 16", "exit_16", "incomplete", "exit 21", "exit_21", "queue_timeout", "queue timeout")):
            return False, f"REFUSED --mark-429: reason '{reason}' indicates exit 16/21, not true quota/429."
        if exit_code is None and not any(ok in r_low for ok in ("429", "quota", "out_of_quota", "rate_limit", "rate limit", "exit 20")):
            return False, f"REFUSED --mark-429: reason '{reason}' lacks verified 429/quota_alert/exit 20 evidence."
    return True, "ok"


def cmd_probe_backends(args: argparse.Namespace) -> int:
    health_path = Path(args.health_file)
    now_ts = time.time()

    # Strictly read-only path for --show (ZERO disk writes!)
    if args.show and not args.mark_429 and not args.clear:
        health = _load_health(health_path)
        _expire_cooldowns_in_memory(health, now_ts)
        if getattr(args, "format", "compact") == "json":
            print(json.dumps(health, ensure_ascii=False, indent=2))
        else:
            parts = []
            for b in KNOWN_BACKENDS:
                st = (health["backends"].get(b) or {}).get("status", "unknown")
                parts.append(f"{b}={st}")
            print("backends: " + " | ".join(parts))
        return 0

    if args.mark_429:
        ok_429, msg_429 = _validate_mark_429(args.exit_code, args.reason)
        if not ok_429:
            print(f"🔴 {msg_429}", file=sys.stderr)
            return 2

    with _file_lock(health_path):
        health = _load_health(health_path)
        _expire_cooldowns_in_memory(health, now_ts)

        if args.mark_429:
            target = args.mark_429.strip()
            if target == "gemini-app":
                target = "gemini_app_image"
            cd_min = max(1.0, float(args.cooldown_min))
            until_ts = now_ts + cd_min * 60.0
            until_iso = dt.datetime.fromtimestamp(until_ts, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            entry = health["backends"].setdefault(target, {})
            why = args.reason or (f"exit {args.exit_code}" if args.exit_code is not None else "HTTP 429 / quota_alert")
            entry.update(
                {
                    "status": "cooldown_429",
                    "available": False,
                    "cooldown_until_ts": until_ts,
                    "cooldown_until_iso": until_iso,
                    "last_checked_at": _now_iso(),
                    "detail": f"Marked 429 ({why}) for {cd_min:.0f} min",
                }
            )
        elif args.clear:
            target = args.clear.strip()
            if target == "gemini-app":
                target = "gemini_app_image"
            avail, detail = _probe_single_backend(target)
            entry = health["backends"].setdefault(target, {})
            entry.update(
                {
                    "status": "healthy" if avail else "unavailable",
                    "available": avail,
                    "cooldown_until_ts": 0.0,
                    "cooldown_until_iso": None,
                    "last_checked_at": _now_iso(),
                    "detail": f"Cleared cooldown; {detail}",
                }
            )
        else:
            for bname in KNOWN_BACKENDS:
                entry = health["backends"].setdefault(bname, {})
                cd_ts = float(entry.get("cooldown_until_ts") or 0.0)
                if entry.get("status") == "cooldown_429" and now_ts < cd_ts:
                    rem_min = round((cd_ts - now_ts) / 60.0, 1)
                    entry["available"] = False
                    entry["detail"] = f"Active 429 circuit-breaker ({rem_min} min remaining)"
                    entry["last_checked_at"] = _now_iso()
                else:
                    avail, detail = _probe_single_backend(bname)
                    entry.update(
                        {
                            "status": "healthy" if avail else "unavailable",
                            "available": avail,
                            "cooldown_until_ts": 0.0,
                            "cooldown_until_iso": None,
                            "last_checked_at": _now_iso(),
                            "detail": detail,
                        }
                    )

        health["updated_at"] = _now_iso()
        _atomic_write_json(health_path, health)

    if getattr(args, "format", "compact") == "json":
        print(json.dumps(health, ensure_ascii=False, indent=2))
    else:
        parts = [f"{b}={(health['backends'].get(b) or {}).get('status', 'unknown')}" for b in KNOWN_BACKENDS]
        print("✅ probe-backends: " + " | ".join(parts))
    return 0


# ---------------------------------------------------------------------------
# Subcommand 3: verify-inputs
# ---------------------------------------------------------------------------
def _inspect_dir(path: Path) -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "path": str(path),
        "exists": path.exists(),
        "is_dir": path.is_dir(),
        "file_count": 0,
        "spec_files": [],
        "spec_topic": None,
        "spec_slug": None,
        "has_timeline": False,
        "frames_count": 0,
        "anchors_count": 0,
        "vo_raw_count": 0,
        "mp4_files": [],
    }
    if not path.is_dir():
        return info
    entries = [p for p in path.iterdir() if not p.name.startswith(".")]
    info["file_count"] = len(entries)
    specs = sorted(p.name for p in path.glob("*spec*.json") if p.is_file())
    info["spec_files"] = specs
    if specs:
        try:
            sp = json.loads((path / specs[0]).read_text(encoding="utf-8"))
            info["spec_slug"] = sp.get("project_slug")
            info["spec_topic"] = (sp.get("humble_item") or {}).get("name") or (sp.get("titles") or {}).get("outer_title")
        except Exception:
            pass
    info["has_timeline"] = (path / "timeline_25fps.json").is_file()
    frames_dir = path / "assets" / "frames"
    if frames_dir.is_dir():
        info["frames_count"] = len([p for p in frames_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS])
    anchors_dir = path / "assets" / "anchors"
    if anchors_dir.is_dir():
        info["anchors_count"] = len([p for p in anchors_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS])
    vo_dir = path / "assets" / "vo_raw"
    if vo_dir.is_dir():
        info["vo_raw_count"] = len(list(vo_dir.glob("*.wav")))
    info["mp4_files"] = sorted(p.name for p in path.glob("*.mp4") if p.is_file())
    return info


def _verify_inputs_data(project_dir: Path, ref_dir: Optional[Path], topic: str) -> Dict[str, Any]:
    proj_info = _inspect_dir(project_dir)
    ref_info = _inspect_dir(ref_dir) if ref_dir else None

    errors: List[str] = []
    warnings: List[str] = []

    if ref_dir and project_dir == ref_dir:
        errors.append("project_dir and ref_dir resolve to the EXACT same directory!")
    if not proj_info["exists"]:
        warnings.append("project_dir does not exist yet (brand-new project).")
    elif proj_info["file_count"] == 0 and ref_info and ref_info["file_count"] > 0:
        warnings.append("project_dir is empty while ref_dir is populated — verify not swapped.")

    if topic:
        proj_match = (topic in project_dir.name) or (proj_info["spec_topic"] and topic in str(proj_info["spec_topic"]))
        ref_match = bool(
            ref_dir
            and ((topic in ref_dir.name) or (ref_info and ref_info["spec_topic"] and topic in str(ref_info["spec_topic"])))
        )
        if proj_info["spec_topic"] and not proj_match and ref_match:
            errors.append(
                f"SWAPPED PATHS: topic '{topic}' matches ref_dir ({ref_dir}), while project_dir has '{proj_info['spec_topic']}'!"
            )
        elif proj_info["spec_topic"] and not proj_match:
            warnings.append(f"Topic '{topic}' differs from existing spec_topic '{proj_info['spec_topic']}'.")

    if ref_dir and not ref_info["exists"]:
        errors.append(f"ref_dir does not exist: {ref_dir}")

    return {
        "status": "FAIL" if errors else ("WARN" if warnings else "PASS"),
        "topic": topic or None,
        "project_dir": proj_info,
        "ref_dir": ref_info,
        "errors": errors,
        "warnings": warnings,
    }


def cmd_verify_inputs(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    ref_dir = Path(args.ref_dir).resolve() if args.ref_dir else None
    report = _verify_inputs_data(project_dir, ref_dir, (args.topic or "").strip())
    if getattr(args, "format", "compact") == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"{'🔴' if report['errors'] else '✅'} verify-inputs: {report['status']} | "
            f"proj={project_dir.name} (files={report['project_dir']['file_count']}, frames={report['project_dir']['frames_count']})"
            + (f" | errors={'; '.join(report['errors'])}" if report["errors"] else "")
        )
    return 2 if report["errors"] else 0


# ---------------------------------------------------------------------------
# Subcommand 4 & 5 & Preflight / Registry Summary (D4 / MC-01 / MC-02)
# ---------------------------------------------------------------------------
def _extract_date(folder: Path, mp4_names: List[str]) -> str:
    for name in [folder.name, folder.parent.name, *mp4_names]:
        m = re.search(r"(20\d{2}-\d{2}-\d{2})", name)
        if m:
            return m.group(1)
    try:
        return dt.datetime.fromtimestamp(folder.stat().st_mtime).strftime("%Y-%m-%d")
    except Exception:
        return dt.date.today().strftime("%Y-%m-%d")


def _extract_created_at(spec: Dict[str, Any], spec_path: Path, date_str: str) -> str:
    if spec.get("created_at"):
        parsed = _parse_iso(str(spec["created_at"]))
        if parsed:
            return parsed.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        ts = spec_path.stat().st_mtime
        return dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except OSError:
        return f"{date_str}T00:00:00Z"


def _detect_cliches(spec: Dict[str, Any]) -> List[str]:
    """MC-02 unified SSOT positive cliche detector (excludes metadata, strips uppercase negative clauses)."""
    return [lbl for lbl, _ in scan_positive_cliches(spec)]


def _build_registry_entry(spec_path: Path, timeline_path: Optional[Path] = None) -> Dict[str, Any]:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    project_dir = spec_path.parent.resolve()
    tl: Dict[str, Any] = {}
    if timeline_path and timeline_path.is_file():
        tl = json.loads(timeline_path.read_text(encoding="utf-8"))
    elif (project_dir / "timeline_25fps.json").is_file():
        tl = json.loads((project_dir / "timeline_25fps.json").read_text(encoding="utf-8"))

    brand = spec.get("brand_vi") or {}
    titles = spec.get("titles") or {}
    humble = spec.get("humble_item") or {}
    archetype = str(spec.get("archetype") or "unknown")
    arch_label = str(
        spec.get("archetype_label")
        or tl.get("archetype_label")
        or ARCHETYPE_PROFILES.get(archetype, {}).get("label", archetype)
    )
    trans = resolve_transition_style(spec, timeline=tl)

    if tl.get("events"):
        shot_count = sum(1 for ev in tl["events"] if ev.get("event_type") == "shot")
    else:
        secs = ([spec["cold_open"]] if "cold_open" in spec else []) + list(spec.get("acts") or [])
        shot_count = sum(len(sec.get("shots") or []) for sec in secs)

    mp4_names = sorted(p.name for p in project_dir.glob("*.mp4") if p.is_file())
    date_str = _extract_date(project_dir, mp4_names)
    created_at = _extract_created_at(spec, spec_path, date_str)

    return {
        "project_slug": str(spec.get("project_slug") or project_dir.name),
        "date": date_str,
        "created_at": created_at,
        "folder_name": project_dir.name,
        "project_dir": str(project_dir),
        "spec_file": spec_path.name,
        "humble_item": str(humble.get("name") or ""),
        "outer_title": str(titles.get("outer_title") or ""),
        "inner_title": str(titles.get("inner_title") or ""),
        "archetype": archetype,
        "archetype_label": arch_label,
        "naming_algorithm": str(brand.get("naming_algorithm") or ""),
        "brand_name_en": str(brand.get("brand_name_en") or ""),
        "brand_name_cn": str(brand.get("brand_name_cn") or ""),
        "transition_preset": trans["preset"],
        "shot_count": shot_count,
        "total_duration_sec": round(float(tl.get("total_duration_sec") or 0.0), 3),
        "schema_version": str(tl.get("schema_version") or spec.get("schema_version") or "3.0"),
        "cliche_tags_detected": _detect_cliches(spec),
    }


def _entry_sort_key(e: Dict[str, Any]) -> Tuple[str, str]:
    ts = str(e.get("created_at") or e.get("reserved_at") or e.get("date") or "")
    return (ts, str(e.get("project_slug") or ""))


def _prune_active_in_flight(
    raw_in_flight: List[Dict[str, Any]],
    completed_slugs: set[str],
    now_utc: dt.datetime,
) -> List[Dict[str, Any]]:
    active: Dict[str, Dict[str, Any]] = {}
    for item in raw_in_flight:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("project_slug") or "").strip()
        if not slug or slug in completed_slugs:
            continue
        exp = _parse_iso(item.get("expires_at"))
        if exp is not None and exp <= now_utc:
            continue
        active[slug] = item
    return sorted(active.values(), key=_entry_sort_key)


def _load_registry_raw(registry_path: Path) -> Dict[str, Any]:
    if registry_path.is_file():
        try:
            doc = json.loads(registry_path.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                return doc
        except Exception:
            pass
    return {"schema_version": "3.0", "projects": [], "in_flight": []}


def _write_registry_locked(
    registry_path: Path,
    entries: List[Dict[str, Any]],
    in_flight: Optional[List[Dict[str, Any]]] = None,
    banned_cliches: Optional[List[str]] = None,
) -> Dict[str, Any]:
    dedup: Dict[str, Dict[str, Any]] = {}
    for e in entries:
        slug = str(e.get("project_slug") or "").strip()
        if slug:
            dedup[slug] = e
    ordered = sorted(dedup.values(), key=_entry_sort_key)
    completed_slugs = set(dedup.keys())
    active_in_flight = _prune_active_in_flight(in_flight or [], completed_slugs, _now_utc())

    arch_counts: Dict[str, int] = {}
    naming_counts: Dict[str, int] = {}
    preset_counts: Dict[str, int] = {}
    for e in ordered:
        a = e.get("archetype") or "unknown"
        n = e.get("naming_algorithm") or "unknown"
        p = e.get("transition_preset") or "unknown"
        arch_counts[a] = arch_counts.get(a, 0) + 1
        naming_counts[n] = naming_counts.get(n, 0) + 1
        preset_counts[p] = preset_counts.get(p, 0) + 1

    payload: Dict[str, Any] = {
        "schema_version": "3.0",
        "updated_at": _now_iso(),
        "total_projects": len(ordered),
        "active_in_flight_count": len(active_in_flight),
        "archetype_counts": arch_counts,
        "naming_algorithm_counts": naming_counts,
        "transition_preset_counts": preset_counts,
        "in_flight": active_in_flight,
        "projects": ordered,
    }
    if banned_cliches:
        payload["banned_cliches"] = banned_cliches
    _atomic_write_json(registry_path, payload)
    return payload


def _get_recent_registry_summary(registry_path: Path, last_n: int = 3) -> Dict[str, Any]:
    doc = _load_registry_raw(registry_path)
    projects = [e for e in (doc.get("projects") or []) if isinstance(e, dict)]
    projects.sort(key=_entry_sort_key)
    completed_slugs = {str(e.get("project_slug") or "") for e in projects}
    in_flight = _prune_active_in_flight(doc.get("in_flight") or [], completed_slugs, _now_utc())

    combined = sorted(projects + in_flight, key=_entry_sort_key)
    recent = combined[-max(1, last_n):]
    avoid_arch = sorted({str(e.get("archetype") or "") for e in recent if e.get("archetype")})
    avoid_naming = sorted({str(e.get("naming_algorithm") or "") for e in recent if e.get("naming_algorithm")})
    return {
        "registry_path": str(registry_path),
        "total_projects": len(projects),
        "active_in_flight": len(in_flight),
        "recent": [
            {
                "slug": e.get("project_slug"),
                "arch": e.get("archetype"),
                "naming": e.get("naming_algorithm"),
                "trans": e.get("transition_preset"),
                "status": e.get("status", "done"),
                "ts": e.get("created_at") or e.get("date"),
            }
            for e in recent
        ],
        "avoid_archetypes": avoid_arch,
        "avoid_naming": avoid_naming,
    }


def cmd_registry_summary(args: argparse.Namespace) -> int:
    start = Path(args.project_dir).resolve() if args.project_dir else Path.cwd()
    reg_path = discover_registry_path(start, args.registry)
    summary = _get_recent_registry_summary(reg_path, last_n=int(args.last))
    if getattr(args, "format", "compact") == "json":
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        items = ", ".join(
            f"{r['slug']}({r['arch']}/{r['naming']}{'*' if r['status'] == 'in_flight' else ''})"
            for r in summary["recent"]
        ) or "none"
        print(
            f"reg({summary['total_projects']}+{summary['active_in_flight']}lock) last{args.last}: {items}\n"
            f"avoid_arch={','.join(summary['avoid_archetypes']) or 'none'} | avoid_naming={','.join(summary['avoid_naming']) or 'none'}"
        )
    return 0


def cmd_preflight(args: argparse.Namespace) -> int:
    """
    Step 0 Composite Preflight (<400B compact output):
      - verify-inputs + concurrent 5-way env-check + read-only probe-backends + registry-summary --last 3
      - Optional `--reserve` acquires flock on registry and writes a 4h TTL `in_flight` lock.
    """
    project_dir = Path(args.project_dir).resolve()
    ref_dir = Path(args.ref_dir).resolve() if args.ref_dir else None
    reg_path = discover_registry_path(project_dir, args.registry)
    health_path = Path(args.health_file)

    vi = _verify_inputs_data(project_dir, ref_dir, (args.topic or "").strip())
    env_m = _run_env_check_data(project_dir, write_manifest=bool(args.write_env))
    health = _load_health(health_path)
    _expire_cooldowns_in_memory(health, time.time())
    reg_sum = _get_recent_registry_summary(reg_path, last_n=3)

    reserve_result: Optional[Dict[str, Any]] = None
    reserve_err: Optional[str] = None
    if args.reserve:
        slug = (args.slug or project_dir.name).strip()
        arch = (args.archetype or "").strip()
        naming = (args.naming_algorithm or "").strip()
        trans = (args.transition_preset or "").strip()
        now_u = _now_utc()
        exp_u = now_u + dt.timedelta(seconds=RESERVATION_TTL_SEC)
        with _file_lock(reg_path):
            doc = _load_registry_raw(reg_path)
            projects = [e for e in (doc.get("projects") or []) if isinstance(e, dict)]
            completed_slugs = {str(e.get("project_slug") or "") for e in projects}
            in_flight = _prune_active_in_flight(doc.get("in_flight") or [], completed_slugs, now_u)

            # Collision check against recent 3 completed + active in_flight (excluding self)
            others = sorted(
                [e for e in (projects + in_flight) if str(e.get("project_slug") or "") != slug],
                key=_entry_sort_key,
            )[-3:]
            conflicts: List[str] = []
            if arch:
                c_a = [str(e.get("project_slug")) for e in others if e.get("archetype") == arch]
                if c_a:
                    conflicts.append(f"archetype `{arch}` collides with {','.join(c_a)}")
            if naming:
                c_n = [str(e.get("project_slug")) for e in others if e.get("naming_algorithm") == naming]
                if c_n:
                    conflicts.append(f"naming `{naming}` collides with {','.join(c_n)}")

            if conflicts and not args.force_reserve:
                reserve_err = "; ".join(conflicts)
            else:
                lock_entry = {
                    "project_slug": slug,
                    "project_dir": str(project_dir),
                    "archetype": arch,
                    "naming_algorithm": naming,
                    "transition_preset": trans,
                    "status": "in_flight",
                    "reserved_at": now_u.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "created_at": now_u.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "expires_at": exp_u.strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                in_flight = [e for e in in_flight if str(e.get("project_slug") or "") != slug]
                in_flight.append(lock_entry)
                _write_registry_locked(reg_path, projects, in_flight=in_flight, banned_cliches=doc.get("banned_cliches"))
                reserve_result = lock_entry
                reg_sum = _get_recent_registry_summary(reg_path, last_n=3)

    ok = (not vi["errors"]) and env_m["ready"] and (reserve_err is None)
    gemini_parent_hint: Optional[str] = None
    if re.fullmatch(r"20\d{2}-\d{2}-\d{2}", project_dir.parent.name):
        gemini_parent_hint = str(project_dir.parent.parent)
    if getattr(args, "format", "compact") == "json":
        print(
            json.dumps(
                {
                    "ok": ok,
                    "verify_inputs": vi,
                    "env_ready": env_m["ready"],
                    "preferred_numpy_python": env_m["python"]["preferred_numpy_python"],
                    "backends": {b: (health["backends"].get(b) or {}).get("status", "unknown") for b in KNOWN_BACKENDS},
                    "registry": reg_sum,
                    "reservation": reserve_result,
                    "reserve_error": reserve_err,
                    "gemini_parent_hint": gemini_parent_hint,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        b_str = ",".join(f"{b}:{(health['backends'].get(b) or {}).get('status', '?')}" for b in KNOWN_BACKENDS)
        line1 = f"{'✅' if ok else '🔴'} preflight | env={'OK' if env_m['ready'] else 'FAIL'} | inputs={vi['status']} | {b_str}"
        line2 = (
            f"avoid_arch={','.join(reg_sum['avoid_archetypes']) or 'none'} | "
            f"avoid_naming={','.join(reg_sum['avoid_naming']) or 'none'}"
            + (f" | locked={reserve_result['project_slug']}(4h)" if reserve_result else "")
            + (f" | ERR:{reserve_err}" if reserve_err else "")
            + (f" | ERR:{';'.join(vi['errors'])}" if vi["errors"] else "")
            + (f" | gemini_root={gemini_parent_hint}" if gemini_parent_hint else "")
        )
        print(line1)
        print(line2)
    return 0 if ok else 2


def cmd_seed_registry(args: argparse.Namespace) -> int:
    scan_dir = Path(args.scan_dir).resolve()
    registry_path = discover_registry_path(scan_dir, args.registry)
    if not scan_dir.is_dir():
        print(f"ERROR: scan-dir does not exist: {scan_dir}", file=sys.stderr)
        return 2

    spec_paths: List[Path] = []
    for candidate_dir in [scan_dir, *sorted(p for p in scan_dir.iterdir() if p.is_dir() and not p.name.startswith("."))]:
        sp = find_spec_file(candidate_dir)
        if sp and sp not in spec_paths:
            spec_paths.append(sp)
        if candidate_dir != scan_dir:
            for sub in sorted(p for p in candidate_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
                sp2 = find_spec_file(sub)
                if sp2 and sp2 not in spec_paths:
                    spec_paths.append(sp2)

    entries: List[Dict[str, Any]] = []
    for sp in spec_paths:
        try:
            entries.append(_build_registry_entry(sp))
        except Exception as exc:
            print(f"WARN: skipping {sp}: {exc}", file=sys.stderr)

    with _file_lock(registry_path):
        old_doc = _load_registry_raw(registry_path)
        payload = _write_registry_locked(
            registry_path,
            entries,
            in_flight=old_doc.get("in_flight") or [],
            banned_cliches=old_doc.get("banned_cliches"),
        )
    cliche_cnt = sum(1 for p in payload["projects"] if p.get("cliche_tags_detected"))
    print(
        f"✅ Seeded series registry ({payload['total_projects']} projects, cliche_flagged={cliche_cnt}) -> {registry_path}\n"
        f"   Archetypes: {json.dumps(payload['archetype_counts'], ensure_ascii=False)}"
    )
    return 0


def cmd_update_registry(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    timeline_path = Path(args.timeline).resolve() if args.timeline else None
    registry_path = discover_registry_path(spec_path.parent, args.registry)

    if not spec_path.is_file():
        print(f"ERROR: spec not found: {spec_path}", file=sys.stderr)
        return 2

    new_entry = _build_registry_entry(spec_path, timeline_path)
    with _file_lock(registry_path):
        doc = _load_registry_raw(registry_path)
        existing = [e for e in (doc.get("projects") or []) if isinstance(e, dict)]
        existing.append(new_entry)
        payload = _write_registry_locked(
            registry_path,
            existing,
            in_flight=doc.get("in_flight") or [],
            banned_cliches=doc.get("banned_cliches"),
        )
    print(
        f"✅ Updated series registry with '{new_entry['project_slug']}' "
        f"(total: {payload['total_projects']} projects) -> {registry_path}"
    )
    return 0


# ---------------------------------------------------------------------------
# MC-09 Pure-Stdlib Worker Inspection CLIs:
#   check-frames, normalize-frames, verify-wave2, audit-wavs, inspect-timeline
# ---------------------------------------------------------------------------
def _expected_frames_from_spec(project_dir: Path, spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    expected: List[Dict[str, Any]] = []
    if spec.get("cover_hero_prompt_en"):
        rel = str(spec.get("cover_hero_rel") or "assets/frames/COVER_HERO.jpg")
        expected.append({"task_id": "COVER_HERO", "rel": rel, "abs": (project_dir / rel).resolve(), "prompt_en": str(spec["cover_hero_prompt_en"])})

    sections: List[Dict[str, Any]] = []
    if isinstance(spec.get("cold_open"), dict):
        sections.append(spec["cold_open"])
    sections.extend(a for a in (spec.get("acts") or []) if isinstance(a, dict))
    all_shots = [sh for sec in sections for sh in (sec.get("shots") or []) if isinstance(sh, dict)]
    last_sid = str(all_shots[-1]["shot_id"]) if all_shots else ""
    baked = bool((spec.get("brand_vi") or {}).get("endcard_has_baked_slogan", False))

    for sh in all_shots:
        sid = str(sh["shot_id"])
        is_endcard = (sid == last_sid) or bool(sh.get("is_endcard", False))
        # Aligned with tvc_visual_bundler.py: unbaked endcard expects clean *_bg.jpg plate
        if is_endcard and not baked:
            rel = str(sh.get("bg_image_rel") or f"assets/frames/{sid}_bg.jpg").strip()
        else:
            rel = str(sh.get("image_rel") or f"assets/frames/{sid}.jpg").strip()
        alt_rel = f"assets/frames/{sid}.jpg" if rel.endswith("_bg.jpg") else None
        expected.append(
            {
                "task_id": f"{sid}_bg" if rel.endswith("_bg.jpg") else sid,
                "shot_id": sid,
                "rel": rel,
                "alt_rel": alt_rel,
                "abs": (project_dir / rel).resolve(),
                "prompt_en": str(sh.get("image_prompt_en") or ""),
                "anchor_refs": list(sh.get("anchor_refs") or []),
            }
        )
        if sh.get("end_frame_prompt_en") or sh.get("end_image_rel"):
            erel = str(sh.get("end_image_rel") or f"assets/frames/{sid}_end.jpg")
            expected.append(
                {
                    "task_id": f"{sid}_end",
                    "shot_id": sid,
                    "rel": erel,
                    "alt_rel": None,
                    "abs": (project_dir / erel).resolve(),
                    "prompt_en": str(sh.get("end_frame_prompt_en") or ""),
                    "anchor_refs": list(sh["end_anchor_refs"]) if sh.get("end_anchor_refs") is not None else list(sh.get("anchor_refs") or []),
                }
            )
    return expected


def _audit_frame_file(path: Path, min_width: int = 1280) -> Tuple[bool, Dict[str, Any]]:
    if not path.is_file():
        return False, {"exists": False, "w": 0, "h": 0, "size_kb": 0.0, "reason": "missing"}
    sz = path.stat().st_size
    w, h = read_image_dims_stdlib(path)
    ratio = (w / h) if h > 0 else 0.0
    ok = (sz >= 8_000) and (w >= min_width) and (h >= 720) and (1.55 <= ratio <= 1.95)
    reason = "ok"
    if sz < 8_000:
        reason = f"too_small({sz}B)"
    elif w < min_width or h < 720:
        reason = f"low_res({w}x{h})"
    elif not (1.55 <= ratio <= 1.95):
        reason = f"bad_aspect({w}x{h})"
    return ok, {"exists": True, "w": w, "h": h, "size_kb": round(sz / 1024.0, 1), "reason": reason}


def cmd_check_frames(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = Path(args.spec).resolve() if args.spec else find_spec_file(project_dir)
    min_w = int(args.min_width)

    missing: List[str] = []
    invalid: List[str] = []
    checked = 0

    if spec_path and spec_path.is_file():
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        for item in _expected_frames_from_spec(project_dir, spec):
            checked += 1
            p = item["abs"]
            if not p.is_file() and item.get("alt_rel"):
                alt_p = (project_dir / item["alt_rel"]).resolve()
                if alt_p.is_file():
                    p = alt_p
            ok, info = _audit_frame_file(p, min_width=min_w)
            if not ok:
                if not info["exists"]:
                    missing.append(item["task_id"])
                else:
                    invalid.append(f"{item['task_id']}({info['reason']})")
    else:
        frames_dir = project_dir / "assets" / "frames"
        if not frames_dir.is_dir():
            print(f"🔴 check-frames: missing {frames_dir}", file=sys.stderr)
            return 2
        for p in sorted(frames_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith("."):
                checked += 1
                ok, info = _audit_frame_file(p, min_width=min_w)
                if not ok:
                    invalid.append(f"{p.name}({info['reason']})")

    passed = checked > 0 and not missing and not invalid
    if getattr(args, "format", "compact") == "json":
        print(json.dumps({"passed": passed, "checked": checked, "missing": missing, "invalid": invalid}, ensure_ascii=False, indent=2))
    else:
        print(
            f"{'✅' if passed else '🔴'} check-frames | {checked - len(missing) - len(invalid)}/{checked} valid (>={min_w}px 16:9)"
            + (f" | missing={','.join(missing[:10])}" if missing else "")
            + (f" | invalid={','.join(invalid[:10])}" if invalid else "")
        )
    return 0 if passed else 2


def cmd_normalize_frames(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    frames_dir = project_dir / "assets" / "frames"
    if not frames_dir.is_dir():
        print(f"🔴 normalize-frames: missing {frames_dir}", file=sys.stderr)
        return 2

    m = re.fullmatch(r"(\d+)x(\d+)", str(args.target).strip().lower())
    if not m:
        print(f"🔴 Invalid --target '{args.target}' (expected WxH e.g. 1920x1080)", file=sys.stderr)
        return 2
    tw, th = int(m.group(1)), int(m.group(2))

    converted = 0
    skipped = 0
    for p in sorted(frames_dir.iterdir()):
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS or p.name.startswith("."):
            continue
        w, h = read_image_dims_stdlib(p)
        dst = p.with_suffix(".jpg")
        if w == tw and h == th and p.suffix.lower() == ".jpg":
            skipped += 1
            continue
        tmp = dst.with_name(f".{dst.stem}.norm_tmp.jpg")
        vf = f"scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th}"
        rc, _, err = _run_quick(
            [FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-i", str(p), "-vf", vf, "-frames:v", "1", "-q:v", "2", str(tmp)],
            timeout=20.0,
        )
        if rc != 0 or not tmp.is_file():
            tmp.unlink(missing_ok=True)
            print(f"🔴 normalize-frames failed on {p.name}: {err}", file=sys.stderr)
            return 2
        os.replace(tmp, dst)
        if p != dst:
            p.unlink(missing_ok=True)
        converted += 1

    print(f"✅ normalize-frames | target={tw}x{th} | converted={converted}, already_ok={skipped}")
    return 0


def cmd_verify_wave2(args: argparse.Namespace) -> int:
    """
    Pure-Stdlib Wave 2 verification gate.
    On missing/invalid frames, auto-generates `<PROJ>/docs/followup_missing_wave2_<shard>.md`
    for direct zero-copy feed into GeminiAppPlugin v2.1 `followup(dir, task_id, text_path=...)`.
    """
    project_dir = Path(args.project_dir).resolve()
    spec_path = Path(args.spec).resolve() if args.spec else find_spec_file(project_dir)
    if not spec_path or not spec_path.is_file():
        print(f"🔴 verify-wave2: spec.json not found in {project_dir}", file=sys.stderr)
        return 2
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    min_w = int(args.min_width)
    docs_dir = project_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    # Check if manifest defines per-shard task_ids
    manifest_path = docs_dir / "visual_wave2_manifest.json"
    shard_map: Dict[str, List[str]] = {}
    if manifest_path.is_file():
        try:
            mf = json.loads(manifest_path.read_text(encoding="utf-8"))
            for entry in mf.get("dispatches") or []:
                sid_lbl = str(entry.get("shard_id") or "")
                tids = list(entry.get("task_ids") or [])
                if sid_lbl and tids:
                    shard_map[sid_lbl] = tids
        except Exception:
            pass

    expected = _expected_frames_from_spec(project_dir, spec)
    by_tid = {it["task_id"]: it for it in expected}
    if not shard_map:
        shard_map = {"all": [it["task_id"] for it in expected]}

    bad_by_shard: Dict[str, List[Tuple[Dict[str, Any], str]]] = {}
    total_ok = 0
    for shard_id, tids in shard_map.items():
        for tid in tids:
            item = by_tid.get(tid)
            if not item:
                continue
            p = item["abs"]
            if not p.is_file() and item.get("alt_rel"):
                alt_p = (project_dir / item["alt_rel"]).resolve()
                if alt_p.is_file():
                    p = alt_p
            ok, info = _audit_frame_file(p, min_width=min_w)
            if ok:
                total_ok += 1
            else:
                bad_by_shard.setdefault(shard_id, []).append((item, info["reason"]))

    is_caviar = detect_is_caviar_topic(spec)
    anchors_dir = project_dir / "assets" / "anchors"
    anchor_files: Dict[str, Path] = {}
    if anchors_dir.is_dir():
        for ap in sorted(anchors_dir.iterdir()):
            if ap.is_file() and ap.suffix.lower() in IMAGE_EXTS and not ap.name.startswith("."):
                anchor_files[ap.stem] = ap.resolve()

    followup_files: List[str] = []
    for shard_id in shard_map:
        fu_path = docs_dir / f"followup_missing_wave2_{shard_id}.md"
        bad_items = bad_by_shard.get(shard_id)
        if not bad_items:
            fu_path.unlink(missing_ok=True)
            continue
        lines = [
            f"# 补齐缺失/不合格分镜图（Wave 2 `{shard_id}`，共 {len(bad_items)} 张）",
            "",
            "请仅补齐以下缺失或分辨率不达标（需 `16:9` 且 `>= 1280px` 宽）的 JPG 帧，严禁重画已存在且合格的帧：",
            "",
        ]
        for idx, (item, reason) in enumerate(bad_items, start=1):
            refs = item.get("anchor_refs") or []
            ref_str = (
                ", ".join(f"`{anchor_files.get(aid, anchors_dir / f'{aid}.jpg')}`" for aid in refs)
                if refs
                else "无锚点（空镜）"
            )
            clean_p = sanitize_prompt(str(item.get("prompt_en") or ""), is_caviar_topic=is_caviar)
            lines.extend(
                [
                    f"## [{idx:02d}] `{item['task_id']}` (原因: `{reason}`)",
                    f"- 输出绝对路径：`{item['abs']}` | 锚点：{ref_str}",
                    f"- 英文提示词：\n```text\n{clean_p}\n```",
                    "",
                ]
            )
        lines.extend(["全部补齐落盘后，最后一行仅输出：", "", "DONE"])
        fu_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        followup_files.append(str(fu_path))

    passed = len(bad_by_shard) == 0 and total_ok > 0
    if getattr(args, "format", "compact") == "json":
        print(
            json.dumps(
                {
                    "passed": passed,
                    "ok_count": total_ok,
                    "total_expected": len(expected),
                    "missing_by_shard": {k: [it["task_id"] for it, _ in v] for k, v in bad_by_shard.items()},
                    "followup_files": followup_files,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if passed:
            print(f"✅ verify-wave2 PASS | {total_ok}/{len(expected)} frames valid (>={min_w}px)")
        else:
            print(
                f"🔴 verify-wave2 FAIL | {total_ok}/{len(expected)} valid | "
                f"followup_files={','.join(Path(f).name for f in followup_files)}"
            )
    return 0 if passed else 2


def cmd_audit_wavs(args: argparse.Namespace) -> int:
    """
    Pure-Stdlib `wave.open()` VO WAV audit (zero ffprobe subprocess loop).
    Auto-generates `<PROJ>/docs/followup_missing_vo_<batch>.md` on missing/corrupt cues.
    """
    project_dir = Path(args.project_dir).resolve()
    spec_path = Path(args.spec).resolve() if args.spec else find_spec_file(project_dir)
    if not spec_path or not spec_path.is_file():
        print(f"🔴 audit-wavs: spec.json not found in {project_dir}", file=sys.stderr)
        return 2
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    # Collect expected cues from spec
    sections: List[Dict[str, Any]] = []
    if isinstance(spec.get("cold_open"), dict):
        sections.append(spec["cold_open"])
    sections.extend(a for a in (spec.get("acts") or []) if isinstance(a, dict))
    expected_cues: List[Dict[str, str]] = []
    for sec in sections:
        for sh in sec.get("shots") or []:
            sid = str(sh["shot_id"])
            if str(sh.get("director_vo") or "").strip():
                expected_cues.append({"cue_id": f"{sid}_A", "track": "A", "text": str(sh["director_vo"]).strip()})
            if str(sh.get("luxury_vo") or "").strip():
                expected_cues.append({"cue_id": f"{sid}_B", "track": "B", "text": str(sh["luxury_vo"]).strip()})

    vo_raw_dir = project_dir / "assets" / "vo_raw"
    new_vo_dir = project_dir / "redub_kit" / "new_vo"

    # Load VO batch mapping if generated by tvc_vo_timeline.py
    batch_map: Dict[str, List[str]] = {}
    vo_mf_path = project_dir / "redub_kit" / "dispatch_manifest_vo.json"
    if vo_mf_path.is_file():
        try:
            vmf = json.loads(vo_mf_path.read_text(encoding="utf-8"))
            for d in vmf.get("dispatches") or []:
                bid = str(d.get("batch_id") or "")
                cids = list(d.get("cue_ids") or [])
                if bid and cids:
                    batch_map[bid] = cids
        except Exception:
            pass
    if not batch_map:
        batch_map = {"B1": [c["cue_id"] for c in expected_cues]}

    cue_by_id = {c["cue_id"]: c for c in expected_cues}
    bad_by_batch: Dict[str, List[Tuple[Dict[str, str], str]]] = {}
    ok_count = 0
    total_dur = 0.0

    for bid, cids in batch_map.items():
        for cid in cids:
            cue = cue_by_id.get(cid)
            if not cue:
                continue
            cand = vo_raw_dir / f"{cid}.wav"
            if not cand.is_file():
                cand = new_vo_dir / f"{cid}.wav"
            if not cand.is_file():
                bad_by_batch.setdefault(bid, []).append((cue, "missing"))
                continue
            try:
                with wave.open(str(cand), "rb") as wf:
                    sr = wf.getframerate()
                    nf = wf.getnframes()
                    sw = wf.getsampwidth()
                    comptype = wf.getcomptype()
                    dur = nf / float(max(1, sr))
                if comptype != "NONE" or dur < 0.15 or sw < 2:
                    bad_by_batch.setdefault(bid, []).append((cue, f"invalid_wav(dur={dur:.2f}s,sw={sw},comp={comptype})"))
                else:
                    ok_count += 1
                    total_dur += dur
            except (wave.Error, EOFError, OSError) as exc:
                bad_by_batch.setdefault(bid, []).append((cue, f"corrupt({str(exc)[:40]})"))

    docs_dir = project_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    followup_files: List[str] = []
    for bid in batch_map:
        fu_path = docs_dir / f"followup_missing_vo_{bid}.md"
        bad_items = bad_by_batch.get(bid)
        if not bad_items:
            fu_path.unlink(missing_ok=True)
            continue
        lines = [
            f"# 补录缺失/损坏配音 WAV（VO `{bid}`，共 {len(bad_items)} 句）",
            "",
            f"请仅补录以下缺失或损坏的 PCM WAV 文件并保存至 `{new_vo_dir}`，严禁重录已存在的合格文件、禁止做 F0 频谱分析：",
            "",
        ]
        for idx, (cue, reason) in enumerate(bad_items, start=1):
            lines.append(f"- `{cue['cue_id']}.wav` (轨 {cue['track']} · 原因 `{reason}`): 「{cue['text']}」")
        lines.extend(["", "全部 WAV 落盘后，最后一行仅输出：", "", "DONE"])
        fu_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        followup_files.append(str(fu_path))

    passed = len(bad_by_batch) == 0 and ok_count == len(expected_cues)
    if getattr(args, "format", "compact") == "json":
        print(
            json.dumps(
                {
                    "passed": passed,
                    "ok_count": ok_count,
                    "expected_count": len(expected_cues),
                    "total_vo_sec": round(total_dur, 2),
                    "missing_by_batch": {k: [c["cue_id"] for c, _ in v] for k, v in bad_by_batch.items()},
                    "followup_files": followup_files,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if passed:
            print(f"✅ audit-wavs PASS | {ok_count}/{len(expected_cues)} PCM WAVs valid (sum={total_dur:.2f}s)")
        else:
            print(
                f"🔴 audit-wavs FAIL | {ok_count}/{len(expected_cues)} valid | "
                f"followup_files={','.join(Path(f).name for f in followup_files)}"
            )
    return 0 if passed else 2


def cmd_inspect_timeline(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    tl_path = project_dir / "timeline_25fps.json"
    if not tl_path.is_file():
        print(f"🔴 inspect-timeline: missing {tl_path}", file=sys.stderr)
        return 2
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    events = tl.get("events") or []
    shots = [e for e in events if e.get("event_type") == "shot"]
    shutters = [e for e in events if e.get("event_type") == "shutter"]
    match_cuts = [str(e["shot_id"]) for e in shots if e.get("end_image_rel")]
    longest5 = sorted(shots, key=lambda e: float(e.get("duration_sec") or 0.0), reverse=True)[:5]
    endcard = shots[-1] if shots else {}

    summary = {
        "project_slug": tl.get("project_slug"),
        "schema_version": tl.get("schema_version"),
        "total_duration_sec": tl.get("total_duration_sec"),
        "total_frames": tl.get("total_frames"),
        "shots": len(shots),
        "shutters": len(shutters),
        "transition_preset": (tl.get("transition_style") or {}).get("preset"),
        "match_cuts": match_cuts,
        "endcard": {
            "shot_id": endcard.get("shot_id"),
            "image_rel": endcard.get("image_rel"),
            "bg_image_rel": endcard.get("bg_image_rel"),
            "baked_slogan": endcard.get("endcard_has_baked_slogan"),
        },
        "top5_longest_shots": [{"shot_id": s["shot_id"], "dur_sec": s["duration_sec"]} for s in longest5],
    }
    if getattr(args, "format", "compact") == "json":
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        top_s = ", ".join(f"{x['shot_id']}={x['dur_sec']}s" for x in summary["top5_longest_shots"])
        print(
            f"timeline({summary['project_slug']}): {summary['total_duration_sec']}s ({summary['total_frames']}f) | "
            f"{summary['shots']}shots+{summary['shutters']}×{summary['transition_preset']} | MC={','.join(match_cuts) or 'none'}"
        )
        print(f"top5={top_s} | endcard={endcard.get('shot_id')}({endcard.get('image_rel')})")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 6: contact-sheet (L601 fix: prevent S<N>.jpg + S<N>_bg.jpg double-stitch)
# ---------------------------------------------------------------------------
def _natural_shot_key(path: Path) -> Tuple[int, str, str]:
    stem = path.stem
    m = re.match(r"^S(\d+)(.*)$", stem, flags=re.IGNORECASE)
    if m:
        return (int(m.group(1)), m.group(2).lower(), stem.lower())
    return (999999, "", stem.lower())


def _find_system_font() -> Optional[str]:
    for f in (
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSMono.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
    ):
        if Path(f).is_file():
            return f
    return None


def cmd_contact_sheet(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    frames_dir = project_dir / "assets" / "frames"
    if not frames_dir.is_dir():
        print(f"ERROR: frames directory not found: {frames_dir}", file=sys.stderr)
        return 2

    raw_images = sorted(
        [
            p for p in frames_dir.iterdir()
            if p.is_file()
            and re.match(r"^S\d+", p.name, flags=re.IGNORECASE)
            and p.suffix.lower() in (".jpg", ".jpeg", ".png")
        ],
        key=_natural_shot_key,
    )
    # L601 fix: if both S<N>.jpg and S<N>_bg.jpg exist, skip S<N>_bg.jpg to prevent double-stitching!
    stems_present = {p.stem.lower() for p in raw_images}
    images: List[Path] = []
    for p in raw_images:
        low_stem = p.stem.lower()
        if low_stem.endswith("_bg") and low_stem[:-3] in stems_present:
            continue
        images.append(p)

    if not images:
        print(f"ERROR: no S*.jpg/png frames found in {frames_dir}", file=sys.stderr)
        return 2

    out_path = Path(args.out).resolve() if args.out else (project_dir / "docs" / "contact_sheet_G3.jpg")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cols = max(1, int(args.cols))
    rows = int(math.ceil(len(images) / cols))
    font_file = _find_system_font()

    def _run_stitch(use_drawtext: bool) -> subprocess.CompletedProcess[str]:
        cmd: List[str] = [FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error"]
        for img in images:
            cmd.extend(["-i", str(img)])
        filter_parts: List[str] = []
        concat_inputs: List[str] = []
        for idx, img in enumerate(images):
            label = img.stem.replace("'", "").replace(":", "-")
            chain = (
                f"[{idx}:v]scale=320:180:force_original_aspect_ratio=decrease,"
                f"pad=320:180:(ow-iw)/2:(oh-ih)/2:color=0x111111,setsar=1,format=yuv420p"
            )
            if use_drawtext and font_file:
                chain += (
                    f",drawtext=fontfile='{font_file}':text='{label}':x=8:y=8:"
                    f"fontsize=18:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=4"
                )
            chain += f"[v{idx}]"
            filter_parts.append(chain)
            concat_inputs.append(f"[v{idx}]")

        filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(images)}:v=1:a=0,tile={cols}x{rows}:padding=4:margin=8:color=0x0d0d0d[out]")
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]", "-frames:v", "1", "-q:v", "2", str(out_path)])
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    res = _run_stitch(use_drawtext=True)
    if res.returncode != 0:
        res = _run_stitch(use_drawtext=False)
    if res.returncode != 0 or not out_path.is_file():
        print(f"ERROR: ffmpeg contact-sheet failed: {res.stderr}", file=sys.stderr)
        return 2

    print(f"✅ Contact sheet stitched ({len(images)} frames, {cols}x{rows} grid) -> {out_path}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 7 & 8: verify-all & finalize (Concurrent <= 2.0s, Zero False-Green)
# ---------------------------------------------------------------------------
def _parse_srt_ms(ts: str) -> int:
    m = re.match(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})", ts.strip())
    if not m:
        return 0
    hh, mm, ss, ms = map(int, m.groups())
    return ((hh * 3600 + mm * 60 + ss) * 1000) + ms


def _parse_srt(path: Path) -> List[Tuple[int, int, str]]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\r?\n\s*\r?\n", text.strip())
    cues: List[Tuple[int, int, str]] = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        ts_line = next((ln for ln in lines if "-->" in ln), None)
        if not ts_line:
            continue
        parts = ts_line.split("-->")
        if len(parts) != 2:
            continue
        start_ms = _parse_srt_ms(parts[0])
        end_ms = _parse_srt_ms(parts[1])
        ts_idx = lines.index(ts_line)
        body = " / ".join(lines[ts_idx + 1:])
        cues.append((start_ms, end_ms, body))
    return cues


def _count_srt_overlaps(cues_a: List[Tuple[int, int, str]], cues_b: List[Tuple[int, int, str]]) -> List[str]:
    overlaps: List[str] = []
    for ia, (sa, ea, ta) in enumerate(cues_a):
        for ib, (sb, eb, tb) in enumerate(cues_b):
            ov = min(ea, eb) - max(sa, sb)
            if ov > 0:
                overlaps.append(f"A#{ia+1}({sa}-{ea}ms) x B#{ib+1}({sb}-{eb}ms): {ov}ms ('{ta[:12]}' vs '{tb[:12]}')")
    for track_name, cues in (("A", cues_a), ("B", cues_b)):
        ordered = sorted(cues, key=lambda x: x[0])
        for i in range(len(ordered) - 1):
            ov = ordered[i][1] - ordered[i + 1][0]
            if ov > 0:
                overlaps.append(f"{track_name} internal #{i+1}/#{i+2}: {ov}ms")
    return overlaps


def _find_final_mp4(project_dir: Path, explicit_mp4: Optional[str]) -> Optional[Path]:
    if explicit_mp4:
        p = Path(explicit_mp4).resolve()
        return p if p.is_file() else None
    mp4s = [
        p for p in project_dir.glob("*.mp4")
        if p.is_file()
        and not p.name.startswith(".")
        and "visual" not in p.name.lower()
        and "_v1_say" not in p.name.lower()
    ]
    if not mp4s:
        return None
    dated = [p for p in mp4s if re.match(r"^20\d{2}-\d{2}-\d{2}-", p.name)]
    pool = dated if dated else mp4s
    return max(pool, key=lambda p: p.stat().st_mtime)


def _probe_media(mp4_path: Path) -> Dict[str, Any]:
    rc, out, err = _run_quick(
        [FFPROBE_BIN, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(mp4_path)],
        timeout=15.0,
    )
    if rc != 0:
        raise RuntimeError(f"ffprobe failed on {mp4_path}: {err}")
    data = json.loads(out)
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})

    fps_str = (v_stream or {}).get("r_frame_rate") or (v_stream or {}).get("avg_frame_rate") or "0/1"
    try:
        num, den = fps_str.split("/")
        fps_val = float(num) / max(float(den), 1.0)
    except Exception:
        fps_val = 0.0

    return {
        "duration_sec": float(fmt.get("duration") or 0.0),
        "size_bytes": int(fmt.get("size") or mp4_path.stat().st_size),
        "width": int((v_stream or {}).get("width") or 0),
        "height": int((v_stream or {}).get("height") or 0),
        "fps_raw": fps_str,
        "fps": round(fps_val, 3),
        "video_codec": (v_stream or {}).get("codec_name"),
        "audio_codec": (a_stream or {}).get("codec_name"),
        "audio_sample_rate": int((a_stream or {}).get("sample_rate") or 0) if a_stream else 0,
    }


def _measure_ebur128(mp4_path: Path) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    proc = subprocess.run(
        [
            FFMPEG_BIN, "-hide_banner", "-nostats", "-i", str(mp4_path),
            "-vn", "-af", "ebur128=peak=true", "-f", "null", "-",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
    )
    log = proc.stderr
    summary_idx = log.rfind("Summary:")
    tail = log[summary_idx:] if summary_idx != -1 else log

    m_i = re.search(r"Integrated loudness:\s*I:\s*([-+]?\d+(?:\.\d+)?)\s*LUFS", tail, flags=re.DOTALL)
    m_lra = re.search(r"Loudness range:\s*LRA:\s*([-+]?\d+(?:\.\d+)?)\s*LU", tail, flags=re.DOTALL)
    m_tp = re.search(r"True peak:\s*Peak:\s*([-+]?\d+(?:\.\d+)?)\s*dBFS", tail, flags=re.DOTALL)

    return (
        float(m_i.group(1)) if m_i else None,
        float(m_tp.group(1)) if m_tp else None,
        float(m_lra.group(1)) if m_lra else None,
    )


def _extract_endcard_and_check_luma(mp4_path: Path, seek_t: float, endcard_out: Path) -> Tuple[bool, str, bool]:
    """Extract endcard QA frame & check it is not a solid black frame (mean luma > 6)."""
    endcard_out.parent.mkdir(parents=True, exist_ok=True)
    rc_ex, _, err_ex = _run_quick(
        [
            FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{seek_t:.3f}", "-i", str(mp4_path),
            "-frames:v", "1", "-q:v", "2", str(endcard_out),
        ],
        timeout=20.0,
    )
    if rc_ex != 0 or not endcard_out.is_file() or endcard_out.stat().st_size <= 5000:
        return False, f"FAILED: {err_ex[:120]}", False

    # Fast luma check on extracted endcard via 1-frame ffmpeg signalstats (metadata=print:file=- writes to STDOUT!)
    rc_l, out_l, err_l = _run_quick(
        [
            FFMPEG_BIN, "-hide_banner", "-i", str(endcard_out),
            "-vf", "scale=160:90,signalstats,metadata=print:file=-",
            "-f", "null", "-",
        ],
        timeout=10.0,
    )
    non_black = False
    yavg_str = ""
    if rc_l == 0:
        combined_l = f"{out_l}\n{err_l}"
        m_avg = re.search(r"lavfi\.signalstats\.YAVG=([0-9.]+)", combined_l)
        m_max = re.search(r"lavfi\.signalstats\.YMAX=([0-9.]+)", combined_l)
        if m_avg:
            yavg = float(m_avg.group(1))
            ymax = float(m_max.group(1)) if m_max else yavg
            yavg_str = f", YAVG={yavg:.1f}, YMAX={ymax:.0f}"
            non_black = (yavg >= 6.0) or (ymax >= 32.0)
        else:
            yavg_str = ", YAVG=PARSE_ERR"
    return True, f"t={seek_t:.2f}s -> {endcard_out.name} ({endcard_out.stat().st_size // 1024} KiB{yavg_str})", non_black


def _check_dual_covers(project_dir: Path) -> Tuple[bool, str]:
    """Check 16:9 and 4:3 Bilibili covers exist with valid aspect ratios & non-empty JPEG headers."""
    cands = [p for p in project_dir.glob("*.jpg") if p.is_file() and not p.name.startswith(".")]
    c16: Optional[Path] = None
    c43: Optional[Path] = None
    for p in sorted(cands, key=lambda x: x.stat().st_mtime, reverse=True):
        name = p.name.lower()
        if any(skip in name for skip in ("endcard", "concept", "contact_sheet", "qa_")):
            continue
        if "16x9" in name or "16_9" in name:
            c16 = c16 or p
        elif "4x3" in name or "4_3" in name:
            c43 = c43 or p
    if not c16 or not c43:
        # Fallback check ONLY cover-named files (never mistake 06_concept_brand_endcard.jpg for a 16:9 cover!)
        for p in sorted(cands, key=lambda x: x.stat().st_mtime, reverse=True):
            name = p.name.lower()
            if any(skip in name for skip in ("endcard", "concept", "contact_sheet", "qa_")):
                continue
            if "cover" not in name and "封面" not in p.name:
                continue
            w, h = read_image_dims_stdlib(p)
            if w >= 960 and h > 0:
                r = w / h
                if 1.7 <= r <= 1.85 and not c16:
                    c16 = p
                elif 1.25 <= r <= 1.40 and not c43:
                    c43 = p
    missing = []
    if not c16:
        missing.append("16:9 cover")
    if not c43:
        missing.append("4:3 cover")
    if missing:
        return False, f"Missing {', '.join(missing)}"
    w16, h16 = read_image_dims_stdlib(c16)
    w43, h43 = read_image_dims_stdlib(c43)
    ok = (w16 >= 1280 and h16 >= 720 and abs((w16 / max(1, h16)) - 16 / 9) <= 0.08
          and w43 >= 960 and h43 >= 720 and abs((w43 / max(1, h43)) - 4 / 3) <= 0.08)
    return ok, f"16:9={w16}x{h16} ({c16.name}), 4:3={w43}x{h43} ({c43.name})"


def _run_qa_checks(
    project_dir: Path,
    spec_arg: Optional[str],
    timeline_arg: Optional[str],
    mp4_arg: Optional[str],
    min_dur_arg: Optional[float],
    max_dur_arg: Optional[float],
    endcard_arg: Optional[str],
    include_packaging: bool = False,
) -> Tuple[bool, List[Dict[str, Any]], Optional[Path], Path, Tuple[float, float]]:
    spec_path = Path(spec_arg).resolve() if spec_arg else find_spec_file(project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8")) if (spec_path and spec_path.is_file()) else None

    timeline_path = Path(timeline_arg).resolve() if timeline_arg else (project_dir / "timeline_25fps.json")
    timeline = json.loads(timeline_path.read_text(encoding="utf-8")) if timeline_path.is_file() else None

    min_dur, max_dur = resolve_duration_bounds(spec, timeline, min_dur_arg, max_dur_arg)
    final_mp4 = _find_final_mp4(project_dir, mp4_arg)
    endcard_out = Path(endcard_arg).resolve() if endcard_arg else (project_dir / "docs" / "qa_endcard_frame.jpg")

    checks: List[Dict[str, Any]] = []
    mp4_info: Optional[Dict[str, Any]] = None
    lufs = tp = lra = None
    ex_ok = False
    ex_msg = "Skipped (no valid MP4)"
    non_black = False

    if final_mp4 is None:
        checks.append({"name": "Final MP4 Exists", "pass": False, "measured": "MISSING", "threshold": "Top-level *.mp4 present"})
        checks.append({"name": "Video Resolution & FPS", "pass": False, "measured": "N/A", "threshold": "1920x1080 @ 25fps"})
        checks.append({"name": "Duration Gate", "pass": False, "measured": "N/A", "threshold": f"[{min_dur:.1f}s, {max_dur:.1f}s]"})
        checks.append({"name": "MP4 vs Timeline Delta", "pass": False, "measured": "N/A", "threshold": "<= 0.25s"})
    else:
        try:
            mp4_info = _probe_media(final_mp4)
            seek_t = max(0.0, mp4_info["duration_sec"] - 2.5)
            # Run ebur128 & endcard extract concurrently to keep finalize <= 2.0s!
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
                f_ebur = ex.submit(_measure_ebur128, final_mp4) if mp4_info.get("audio_codec") else None
                f_end = ex.submit(_extract_endcard_and_check_luma, final_mp4, seek_t, endcard_out) if mp4_info["duration_sec"] > 0 else None
                if f_ebur is not None:
                    lufs, tp, lra = f_ebur.result()
                if f_end is not None:
                    ex_ok, ex_msg, non_black = f_end.result()

            checks.append({
                "name": "Final MP4 Exists",
                "pass": True,
                "measured": f"{final_mp4.name} ({mp4_info['size_bytes'] / (1024*1024):.1f} MiB)",
                "threshold": "Exists & valid media",
            })
            res_ok = (
                mp4_info["width"] == 1920
                and mp4_info["height"] == 1080
                and abs(mp4_info["fps"] - 25.0) <= 0.05
                and mp4_info["audio_codec"] is not None
            )
            checks.append({
                "name": "Video Resolution & FPS",
                "pass": res_ok,
                "measured": f"{mp4_info['width']}x{mp4_info['height']} @ {mp4_info['fps']}fps, audio={mp4_info['audio_codec']}",
                "threshold": "1920x1080 @ 25fps + audio",
            })
            dur = mp4_info["duration_sec"]
            checks.append({
                "name": "Duration Gate",
                "pass": min_dur <= dur <= max_dur,
                "measured": f"{dur:.3f}s",
                "threshold": f"[{min_dur:.1f}s, {max_dur:.1f}s]",
            })
            if timeline and timeline.get("total_duration_sec"):
                tl_dur = float(timeline["total_duration_sec"])
                delta = abs(dur - tl_dur)
                checks.append({
                    "name": "MP4 vs Timeline Delta",
                    "pass": delta <= 0.25,
                    "measured": f"Δ={delta:.3f}s (mp4={dur:.2f}s vs tl={tl_dur:.2f}s)",
                    "threshold": "<= 0.25s",
                })
        except Exception as exc:
            checks.append({"name": "Final MP4 Probe", "pass": False, "measured": str(exc), "threshold": "Valid MP4"})

    # ASL <= 6.0s
    if timeline and isinstance(timeline.get("events"), list):
        shots = [ev for ev in timeline["events"] if ev.get("event_type") == "shot"]
        if shots:
            asl = sum(float(s.get("duration_sec") or 0.0) for s in shots) / len(shots)
            checks.append({"name": "Average Shot Length (ASL)", "pass": asl <= 6.0, "measured": f"{asl:.2f}s ({len(shots)} shots)", "threshold": "<= 6.00s"})
        else:
            checks.append({"name": "Average Shot Length (ASL)", "pass": False, "measured": "0 shots", "threshold": "<= 6.00s"})
    else:
        checks.append({"name": "Average Shot Length (ASL)", "pass": False, "measured": "timeline_25fps.json missing", "threshold": "<= 6.00s"})

    # EBU R128
    if lufs is not None or tp is not None:
        checks.append({
            "name": "EBU R128 Integrated Loudness",
            "pass": lufs is not None and (-14.6 <= lufs <= -13.4),
            "measured": f"{lufs:.1f} LUFS (LRA={lra if lra is not None else 'N/A'} LU)" if lufs is not None else "PARSE_ERROR",
            "threshold": "-14.0 ± 0.6 LUFS",
        })
        checks.append({
            "name": "EBU R128 True Peak",
            "pass": tp is not None and (tp <= -1.0),
            "measured": f"{tp:.1f} dBTP" if tp is not None else "PARSE_ERROR",
            "threshold": "<= -1.0 dBTP",
        })
    else:
        checks.append({"name": "EBU R128 Integrated Loudness", "pass": False, "measured": "No audio stream", "threshold": "-14.0 ± 0.6 LUFS"})
        checks.append({"name": "EBU R128 True Peak", "pass": False, "measured": "No audio stream", "threshold": "<= -1.0 dBTP"})

    # Dual-Track SRT Non-Empty & 0ms Overlap (L906-929 fix: empty SRT MUST FAIL!)
    srt_a = project_dir / "03_director_narration.srt"
    srt_b = project_dir / "04_luxury_slogan_cards.srt"
    if srt_a.is_file() and srt_b.is_file():
        cues_a = _parse_srt(srt_a)
        cues_b = _parse_srt(srt_b)
        overlaps = _count_srt_overlaps(cues_a, cues_b)
        non_empty = len(cues_a) > 0 and len(cues_b) > 0
        srt_ok = non_empty and len(overlaps) == 0
        msg = (
            f"EMPTY SRT (A={len(cues_a)}, B={len(cues_b)})"
            if not non_empty
            else f"{len(overlaps)} overlap(s) (A={len(cues_a)}, B={len(cues_b)})" + (f" — {overlaps[0]}" if overlaps else "")
        )
        checks.append({"name": "Dual-Track SRT Non-Empty & 0ms", "pass": srt_ok, "measured": msg, "threshold": "A>0, B>0 & 0ms overlap"})
    else:
        missing = [p.name for p in (srt_a, srt_b) if not p.is_file()]
        checks.append({"name": "Dual-Track SRT Non-Empty & 0ms", "pass": False, "measured": f"Missing: {', '.join(missing)}", "threshold": "Both SRTs non-empty & 0ms overlap"})

    # Endcard QA Frame Extract + Non-Black Check
    checks.append({
        "name": "Endcard Frame & Non-Black",
        "pass": ex_ok and non_black,
        "measured": ex_msg + ("" if non_black or not ex_ok else " [BLACK FRAME]"),
        "threshold": "Valid JPEG >5KiB & YAVG>=6",
    })

    # Dual Covers (16:9 + 4:3)
    cov_ok, cov_msg = _check_dual_covers(project_dir)
    checks.append({"name": "Dual Covers (16:9 & 4:3)", "pass": cov_ok, "measured": cov_msg, "threshold": "16:9 & 4:3 valid JPEGs"})

    if include_packaging:
        draft_ok = any(p.is_file() for p in project_dir.glob("*剪映草稿*/draft_content.json")) or any(
            p.is_file() for p in project_dir.glob("**/draft_content.json")
        )
        copy_ok = any(p.is_file() and p.stat().st_size > 200 for p in project_dir.glob("*B站发布文案*.md"))
        checks.append({"name": "JianYing Draft Export", "pass": draft_ok, "measured": "draft_content.json present" if draft_ok else "MISSING", "threshold": "draft_content.json exists"})
        checks.append({"name": "Bilibili Release Copy", "pass": copy_ok, "measured": "*-B站发布文案.md present" if copy_ok else "MISSING", "threshold": "Non-empty release copy"})

    all_pass = all(c["pass"] for c in checks)
    return all_pass, checks, final_mp4, endcard_out, (min_dur, max_dur)


def _emit_qa_output(
    project_dir: Path,
    all_pass: bool,
    checks: List[Dict[str, Any]],
    final_mp4: Optional[Path],
    endcard_out: Path,
    bounds: Tuple[float, float],
    fmt: str,
    title: str,
) -> None:
    report_path = project_dir / "docs" / "qa_verify_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_payload = {
        "schema_version": "3.0",
        "verified_at": _now_iso(),
        "project_dir": str(project_dir),
        "final_mp4": str(final_mp4) if final_mp4 else None,
        "endcard_qa_frame": str(endcard_out) if endcard_out.is_file() else None,
        "duration_bounds_sec": {"min": bounds[0], "max": bounds[1]},
        "all_pass": all_pass,
        "checks": checks,
    }
    _atomic_write_json(report_path, report_payload)

    if fmt == "json":
        print(json.dumps(report_payload, ensure_ascii=False, indent=2))
        return
    if fmt == "compact":
        passed_n = sum(1 for c in checks if c["pass"])
        if all_pass:
            print(f"✅ {title} PASS ({passed_n}/{len(checks)}) | mp4={final_mp4.name if final_mp4 else 'N/A'} | endcard={endcard_out.name}")
        else:
            fails = [f"{c['name']}={c['measured']}" for c in checks if not c["pass"]]
            print(f"🔴 {title} FAIL ({passed_n}/{len(checks)}) | " + " ; ".join(fails))
        return

    print(f"\n=== Luxury Parody TVC v{VERSION} {title} ===")
    print(f"Project: {project_dir}")
    for c in checks:
        print(f"  {'🟢 PASS' if c['pass'] else '🔴 FAIL'} | {c['name']:<30} | {c['measured']} (target: {c['threshold']})")
    print(f"Overall: {'🟢 ALL PASS (exit 0)' if all_pass else '🔴 FAILED (exit 2)'}\n")


def cmd_verify_all(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    all_pass, checks, final_mp4, endcard_out, bounds = _run_qa_checks(
        project_dir,
        args.spec,
        args.timeline,
        args.mp4,
        args.min_duration_sec,
        args.max_duration_sec,
        args.extract_endcard_frame,
        include_packaging=False,
    )
    _emit_qa_output(project_dir, all_pass, checks, final_mp4, endcard_out, bounds, getattr(args, "format", "compact"), "verify-all")
    return 0 if all_pass else 2


def cmd_finalize(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    t0 = time.monotonic()
    all_pass, checks, final_mp4, endcard_out, bounds = _run_qa_checks(
        project_dir,
        args.spec,
        args.timeline,
        args.mp4,
        args.min_duration_sec,
        args.max_duration_sec,
        args.extract_endcard_frame,
        include_packaging=not args.skip_packaging,
    )

    if all_pass and args.update_registry:
        spec_path = Path(args.spec).resolve() if args.spec else find_spec_file(project_dir)
        if spec_path and spec_path.is_file():
            reg_path = discover_registry_path(project_dir, args.registry)
            tl_path = Path(args.timeline).resolve() if args.timeline else (project_dir / "timeline_25fps.json")
            new_entry = _build_registry_entry(spec_path, tl_path if tl_path.is_file() else None)
            with _file_lock(reg_path):
                doc = _load_registry_raw(reg_path)
                existing = [e for e in (doc.get("projects") or []) if isinstance(e, dict)]
                existing.append(new_entry)
                _write_registry_locked(
                    reg_path,
                    existing,
                    in_flight=doc.get("in_flight") or [],
                    banned_cliches=doc.get("banned_cliches"),
                )

    elapsed = time.monotonic() - t0
    _emit_qa_output(
        project_dir,
        all_pass,
        checks,
        final_mp4,
        endcard_out,
        bounds,
        getattr(args, "format", "compact"),
        f"finalize({elapsed:.2f}s)",
    )
    return 0 if all_pass else 2


# ---------------------------------------------------------------------------
# Main CLI Entrypoint
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tvc_ops.py",
        description=f"Luxury Parody TVC Studio v{VERSION} — Ops, Preflight, Registry Locks, Pure-Stdlib Audits & Finalize QA CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_pre = sub.add_parser("preflight", help="Step 0 composite preflight (inputs + concurrent env + backends + registry, optional --reserve 4h lock).")
    p_pre.add_argument("--project-dir", required=True, help="Target project directory.")
    p_pre.add_argument("--ref-dir", default=None, help="Optional reference project directory.")
    p_pre.add_argument("--topic", default=None, help="Target topic keyword.")
    p_pre.add_argument("--registry", default=None, help="Optional registry path override.")
    p_pre.add_argument("--health-file", default=DEFAULT_HEALTH_FILE, help="Backend health file path.")
    p_pre.add_argument("--write-env", action="store_true", help="Also write env_manifest.json into project-dir.")
    p_pre.add_argument("--reserve", action="store_true", help="Atomically reserve 4h TTL in_flight lock in series registry.")
    p_pre.add_argument("--slug", default=None, help="Project slug for --reserve.")
    p_pre.add_argument("--archetype", default=None, help="Archetype to reserve.")
    p_pre.add_argument("--naming-algorithm", default=None, help="Naming algorithm to reserve.")
    p_pre.add_argument("--transition-preset", default=None, help="Transition preset to reserve.")
    p_pre.add_argument("--force-reserve", action="store_true", help="Force reservation even if recent-3 collides.")
    p_pre.add_argument("--format", choices=("compact", "json"), default="compact")
    p_pre.set_defaults(func=cmd_preflight)

    p_rs = sub.add_parser("registry-summary", help="Compact recent-N registry summary (Mode A / Step 0, <300B).")
    p_rs.add_argument("--project-dir", default=None, help="Directory for upward registry discovery.")
    p_rs.add_argument("--registry", default=None, help="Optional registry path override.")
    p_rs.add_argument("--last", type=int, default=3, help="Number of recent entries (default: 3).")
    p_rs.add_argument("--format", choices=("compact", "json"), default="compact")
    p_rs.set_defaults(func=cmd_registry_summary)

    p_env = sub.add_parser("env-check", help="Check python3/numpy, ffmpeg/ffprobe, swiftc concurrently and write env_manifest.json.")
    p_env.add_argument("--project-dir", required=True, help="Project directory.")
    p_env.add_argument("--format", choices=("compact", "json"), default="compact")
    p_env.set_defaults(func=cmd_env_check)

    p_probe = sub.add_parser("probe-backends", help="Atomic flock-guarded backend circuit-breaker cache.")
    p_probe.add_argument("--health-file", default=DEFAULT_HEALTH_FILE)
    p_probe.add_argument("--mark-429", default=None, help="Mark backend (gemini_app_image, gemini_app_tts, image-generator, ark) 429.")
    p_probe.add_argument("--exit-code", type=int, default=None, help="Observed exit code (rejects 16/21; accepts 20/429).")
    p_probe.add_argument("--reason", default=None, help="Verified quota/429 evidence string.")
    p_probe.add_argument("--cooldown-min", type=float, default=30.0)
    p_probe.add_argument("--clear", default=None)
    p_probe.add_argument("--show", action="store_true", help="Strictly read-only display (zero writes).")
    p_probe.add_argument("--format", choices=("compact", "json"), default="compact")
    p_probe.set_defaults(func=cmd_probe_backends)

    p_vi = sub.add_parser("verify-inputs", help="Step 0 read-only path disambiguation.")
    p_vi.add_argument("--project-dir", required=True)
    p_vi.add_argument("--ref-dir", default=None)
    p_vi.add_argument("--topic", default=None)
    p_vi.add_argument("--format", choices=("compact", "json"), default="compact")
    p_vi.set_defaults(func=cmd_verify_inputs)

    p_seed = sub.add_parser("seed-registry", help="Scan historical project folders to populate tvc_series_registry.json.")
    p_seed.add_argument("--scan-dir", required=True)
    p_seed.add_argument("--registry", default=None, help="Optional registry output path (auto-discovered if omitted).")
    p_seed.set_defaults(func=cmd_seed_registry)

    p_upd = sub.add_parser("update-registry", help="Atomically upsert a completed project into tvc_series_registry.json.")
    p_upd.add_argument("--spec", required=True)
    p_upd.add_argument("--timeline", default=None)
    p_upd.add_argument("--registry", default=None)
    p_upd.set_defaults(func=cmd_update_registry)

    p_cf = sub.add_parser("check-frames", help="Pure-Stdlib frame existence & resolution check (zero PIL).")
    p_cf.add_argument("--project-dir", required=True)
    p_cf.add_argument("--spec", default=None)
    p_cf.add_argument("--min-width", type=int, default=1280)
    p_cf.add_argument("--format", choices=("compact", "json"), default="compact")
    p_cf.set_defaults(func=cmd_check_frames)

    p_nf = sub.add_parser("normalize-frames", help="Normalize non-1920x1080 or non-JPG frames in assets/frames/.")
    p_nf.add_argument("--project-dir", required=True)
    p_nf.add_argument("--target", default="1920x1080")
    p_nf.set_defaults(func=cmd_normalize_frames)

    p_vw2 = sub.add_parser("verify-wave2", help="Verify Wave 2 frames & auto-emit followup_missing_wave2_<shard>.md.")
    p_vw2.add_argument("--project-dir", required=True)
    p_vw2.add_argument("--spec", default=None)
    p_vw2.add_argument("--min-width", type=int, default=1280)
    p_vw2.add_argument("--format", choices=("compact", "json"), default="compact")
    p_vw2.set_defaults(func=cmd_verify_wave2)

    p_aw = sub.add_parser("audit-wavs", help="Pure-Stdlib wave.open() VO audit & auto-emit followup_missing_vo_<batch>.md.")
    p_aw.add_argument("--project-dir", required=True)
    p_aw.add_argument("--spec", default=None)
    p_aw.add_argument("--format", choices=("compact", "json"), default="compact")
    p_aw.set_defaults(func=cmd_audit_wavs)

    p_it = sub.add_parser("inspect-timeline", help="Compact summary of timeline_25fps.json.")
    p_it.add_argument("--project-dir", required=True)
    p_it.add_argument("--format", choices=("compact", "json"), default="compact")
    p_it.set_defaults(func=cmd_inspect_timeline)

    p_cs = sub.add_parser("contact-sheet", help="Stitch assets/frames/S*.jpg into docs/contact_sheet_G3.jpg.")
    p_cs.add_argument("--project-dir", required=True)
    p_cs.add_argument("--out", default=None)
    p_cs.add_argument("--cols", type=int, default=6)
    p_cs.set_defaults(func=cmd_contact_sheet)

    p_qa = sub.add_parser("verify-all", help="Real-threshold final QA; exits 0 only if ALL pass, 2 if ANY fails.")
    p_qa.add_argument("--project-dir", required=True)
    p_qa.add_argument("--spec", default=None)
    p_qa.add_argument("--timeline", default=None)
    p_qa.add_argument("--mp4", default=None)
    p_qa.add_argument("--min-duration-sec", type=float, default=None)
    p_qa.add_argument("--max-duration-sec", type=float, default=None)
    p_qa.add_argument("--extract-endcard-frame", default=None)
    p_qa.add_argument("--format", choices=("compact", "json", "verbose"), default="compact")
    p_qa.set_defaults(func=cmd_verify_all)

    p_fin = sub.add_parser("finalize", help="Composite Step 6 QA + packaging check + optional registry commit (<=2.0s).")
    p_fin.add_argument("--project-dir", required=True)
    p_fin.add_argument("--spec", default=None)
    p_fin.add_argument("--timeline", default=None)
    p_fin.add_argument("--mp4", default=None)
    p_fin.add_argument("--min-duration-sec", type=float, default=None)
    p_fin.add_argument("--max-duration-sec", type=float, default=None)
    p_fin.add_argument("--extract-endcard-frame", default=None)
    p_fin.add_argument("--skip-packaging", action="store_true", help="Skip JianYing draft & Bilibili copy checks.")
    p_fin.add_argument("--update-registry", action="store_true", help="Auto-update series registry if ALL checks PASS.")
    p_fin.add_argument("--registry", default=None)
    p_fin.add_argument("--format", choices=("compact", "json", "verbose"), default="compact")
    p_fin.set_defaults(func=cmd_finalize)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
