#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.0.0 — Operations, Environment, Registry, Contact Sheet & Real-Threshold QA CLI.
Pure Python 3 standard library only (calls /opt/homebrew/bin/ffmpeg & /opt/homebrew/bin/ffprobe via subprocess).

Subcommands:
  env-check       Verify python3/numpy, ffmpeg/ffprobe, swiftc and write env_manifest.json
  probe-backends  Manage cross-session backend circuit-breaker cache (gemini-app, image-generator, ark)
  verify-inputs   Step 0 read-only path disambiguation (catches empty/swapped project vs ref dirs)
  seed-registry   Scan historical project folders to populate tvc_series_registry.json
  update-registry Upsert a single project into tvc_series_registry.json
  contact-sheet   Stitch assets/frames/S*.jpg into docs/contact_sheet_G3.jpg via ffmpeg
  verify-all      Real-threshold final QA (1080p25, duration gate, ASL, EBU R128, SRT 0ms overlap, endcard frame)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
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

from engine import (  # noqa: E402
    ARCHETYPE_METADATA,
    CAVIAR_CLICHE_PATTERNS,
    DEFAULT_REGISTRY_PATH,
    FFMPEG_BIN,
    FFPROBE_BIN,
    VERSION,
    detect_is_caviar_topic,
    find_spec_file,
    resolve_duration_bounds,
    resolve_transition_style,
)

DEFAULT_HEALTH_FILE = "/tmp/tvc_backend_health.json"
KNOWN_BACKENDS = ("gemini-app", "image-generator", "ark")


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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


# ---------------------------------------------------------------------------
# Subcommand 1: env-check
# ---------------------------------------------------------------------------
def cmd_env_check(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    project_dir.mkdir(parents=True, exist_ok=True)

    current_py = _check_python_numpy(sys.executable)
    homebrew_py = _check_python_numpy("/opt/homebrew/bin/python3")

    ffmpeg_path = FFMPEG_BIN
    rc_ff, out_ff, _ = _run_quick([ffmpeg_path, "-version"])
    ff_line = out_ff.splitlines()[0] if rc_ff == 0 and out_ff else None

    ffprobe_path = FFPROBE_BIN
    rc_fp, out_fp, _ = _run_quick([ffprobe_path, "-version"])
    fp_line = out_fp.splitlines()[0] if rc_fp == 0 and out_fp else None

    swiftc_path = shutil.which("swiftc") or "/usr/bin/swiftc"
    rc_sw, out_sw, _ = _run_quick([swiftc_path, "--version"])
    sw_line = out_sw.splitlines()[0] if rc_sw == 0 and out_sw else None

    preferred_numpy_py = (
        homebrew_py["path"]
        if homebrew_py["numpy"]
        else (current_py["path"] if current_py["numpy"] else None)
    )

    manifest = {
        "schema_version": "2.0",
        "engine_version": VERSION,
        "checked_at": _now_iso(),
        "project_dir": str(project_dir),
        "VIDEO_GEN_AVAILABLE": False,
        "python": {
            "current": current_py,
            "homebrew": homebrew_py,
            "preferred_numpy_python": preferred_numpy_py,
        },
        "ffmpeg": {
            "path": ffmpeg_path,
            "available": rc_ff == 0,
            "version": ff_line,
        },
        "ffprobe": {
            "path": ffprobe_path,
            "available": rc_fp == 0,
            "version": fp_line,
        },
        "swiftc": {
            "path": swiftc_path,
            "available": rc_sw == 0,
            "version": sw_line,
        },
        "ready": bool(rc_ff == 0 and rc_fp == 0 and rc_sw == 0),
    }

    out_path = project_dir / "env_manifest.json"
    out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0 if manifest["ready"] else 2


# ---------------------------------------------------------------------------
# Subcommand 2: probe-backends
# ---------------------------------------------------------------------------
def _load_health(health_path: Path) -> Dict[str, Any]:
    if health_path.is_file():
        try:
            data = json.loads(health_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("backends"), dict):
                return data
        except Exception:
            pass
    return {
        "schema_version": "2.0",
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


def _probe_single_backend(name: str) -> Tuple[bool, str]:
    """Fast non-interactive (< /dev/null) local availability probe. Never hangs."""
    if name == "gemini-app":
        app_exists = Path("/Applications/Gemini.app").exists() or Path.home().joinpath("Applications/Gemini.app").exists()
        skill_exists = Path("/Users/lzc/.agents/skills/gemini-app/SKILL.md").exists()
        if app_exists and skill_exists:
            return True, "Gemini.app and gemini-app skill detected"
        if skill_exists:
            return True, "gemini-app skill detected (app path not in /Applications)"
        return False, "Gemini.app / gemini-app skill not detected locally"

    if name == "image-generator":
        cli = shutil.which("image-generator") or shutil.which("imagen")
        has_key = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        if cli:
            return True, f"CLI found at {cli}"
        if has_key:
            return True, "GEMINI_API_KEY/GOOGLE_API_KEY configured in environment"
        return True, "Built-in tool availability managed by host agent runtime"

    if name == "ark":
        has_key = bool(os.environ.get("ARK_API_KEY") or os.environ.get("VOLC_ACCESSKEY"))
        cli = shutil.which("ark")
        if has_key:
            return True, "ARK_API_KEY configured in environment"
        if cli:
            return True, f"CLI found at {cli}"
        return False, "ARK_API_KEY not set in current shell environment"

    return False, f"Unknown backend {name}"


def cmd_probe_backends(args: argparse.Namespace) -> int:
    health_path = Path(args.health_file)
    health = _load_health(health_path)
    now_ts = time.time()

    # Auto-expire elapsed cooldowns
    for bname, info in health["backends"].items():
        cd_ts = float(info.get("cooldown_until_ts") or 0.0)
        if info.get("status") == "cooldown_429" and cd_ts > 0 and now_ts >= cd_ts:
            info["status"] = "recovered"
            info["cooldown_until_ts"] = 0.0
            info["cooldown_until_iso"] = None
            info["detail"] = "Previous 429 cooldown expired"

    if args.mark_429:
        target = args.mark_429.strip()
        cd_min = max(1.0, float(args.cooldown_min))
        until_ts = now_ts + cd_min * 60.0
        until_iso = dt.datetime.fromtimestamp(until_ts, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        entry = health["backends"].setdefault(target, {})
        entry.update(
            {
                "status": "cooldown_429",
                "available": False,
                "cooldown_until_ts": until_ts,
                "cooldown_until_iso": until_iso,
                "last_checked_at": _now_iso(),
                "detail": f"Marked HTTP 429 rate-limited for {cd_min:.0f} min",
            }
        )
    elif args.clear:
        target = args.clear.strip()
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
    elif not args.show:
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
    health_path.parent.mkdir(parents=True, exist_ok=True)
    health_path.write_text(json.dumps(health, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(health, ensure_ascii=False, indent=2))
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
            info["spec_topic"] = sp.get("humble_item", {}).get("name") or sp.get("titles", {}).get("outer_title")
        except Exception:
            pass
    info["has_timeline"] = (path / "timeline_25fps.json").is_file()
    frames_dir = path / "assets" / "frames"
    if frames_dir.is_dir():
        info["frames_count"] = len([p for p in frames_dir.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")])
    anchors_dir = path / "assets" / "anchors"
    if anchors_dir.is_dir():
        info["anchors_count"] = len([p for p in anchors_dir.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")])
    vo_dir = path / "assets" / "vo_raw"
    if vo_dir.is_dir():
        info["vo_raw_count"] = len(list(vo_dir.glob("*.wav")))
    info["mp4_files"] = sorted(p.name for p in path.glob("*.mp4") if p.is_file())
    return info


def cmd_verify_inputs(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    ref_dir = Path(args.ref_dir).resolve() if args.ref_dir else None
    topic = (args.topic or "").strip()

    proj_info = _inspect_dir(project_dir)
    ref_info = _inspect_dir(ref_dir) if ref_dir else None

    errors: List[str] = []
    warnings: List[str] = []

    if ref_dir and project_dir == ref_dir:
        errors.append("project_dir and ref_dir resolve to the EXACT same directory! Refusing to overwrite reference.")

    if not proj_info["exists"]:
        warnings.append("project_dir does not exist yet (will be treated as a brand-new project directory).")
    elif proj_info["file_count"] == 0 and ref_info and ref_info["file_count"] > 0:
        warnings.append(
            "project_dir is currently empty while ref_dir is populated — confirm you did not swap --project-dir and --ref-dir."
        )

    if topic:
        proj_match = (topic in project_dir.name) or (proj_info["spec_topic"] and topic in str(proj_info["spec_topic"]))
        ref_match = bool(
            ref_dir
            and ((topic in ref_dir.name) or (ref_info and ref_info["spec_topic"] and topic in str(ref_info["spec_topic"])))
        )
        if proj_info["spec_topic"] and not proj_match and ref_match:
            errors.append(
                f"SWAPPED PATHS DETECTED: topic '{topic}' matches ref_dir ({ref_dir}), "
                f"whereas project_dir already holds a different spec ('{proj_info['spec_topic']}')!"
            )
        elif proj_info["spec_topic"] and not proj_match:
            warnings.append(
                f"Topic '{topic}' does not appear in existing spec_topic ('{proj_info['spec_topic']}') inside project_dir."
            )

    if ref_dir and not ref_info["exists"]:
        errors.append(f"ref_dir does not exist: {ref_dir}")

    report = {
        "status": "FAIL" if errors else ("WARN" if warnings else "PASS"),
        "topic": topic or None,
        "project_dir": proj_info,
        "ref_dir": ref_info,
        "errors": errors,
        "warnings": warnings,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if errors else 0


# ---------------------------------------------------------------------------
# Subcommand 4 & 5: seed-registry & update-registry
# ---------------------------------------------------------------------------
def _extract_date(folder: Path, mp4_names: List[str]) -> str:
    for name in [folder.name, folder.parent.name, *mp4_names]:
        m = re.search(r"(20\d{2}-\d{2}-\d{2})", name)
        if m:
            return m.group(1)
    try:
        ts = folder.stat().st_mtime
        return dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    except Exception:
        return dt.date.today().strftime("%Y-%m-%d")


def _detect_cliches(spec: Dict[str, Any]) -> List[str]:
    if detect_is_caviar_topic(spec):
        return []
    blob = json.dumps(spec, ensure_ascii=False)
    hits = []
    for label, pattern in CAVIAR_CLICHE_PATTERNS:
        if re.search(pattern, blob, flags=re.IGNORECASE):
            hits.append(label)
    return hits


def _build_registry_entry(spec_path: Path, timeline_path: Optional[Path] = None) -> Dict[str, Any]:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    project_dir = spec_path.parent.resolve()
    tl: Dict[str, Any] = {}
    if timeline_path and timeline_path.is_file():
        tl = json.loads(timeline_path.read_text(encoding="utf-8"))
    elif (project_dir / "timeline_25fps.json").is_file():
        tl = json.loads((project_dir / "timeline_25fps.json").read_text(encoding="utf-8"))

    brand = spec.get("brand_vi", {})
    titles = spec.get("titles", {})
    humble = spec.get("humble_item", {})
    archetype = str(spec.get("archetype") or "unknown")
    arch_label = str(
        spec.get("archetype_label")
        or tl.get("archetype_label")
        or ARCHETYPE_METADATA.get(archetype, {}).get("label", archetype)
    )
    trans = resolve_transition_style(spec)

    # Count shots from timeline or spec
    shot_count = 0
    if tl.get("events"):
        shot_count = sum(1 for ev in tl["events"] if ev.get("event_type") == "shot")
    else:
        secs = ([spec["cold_open"]] if "cold_open" in spec else []) + list(spec.get("acts") or [])
        shot_count = sum(len(sec.get("shots") or []) for sec in secs)

    mp4_names = sorted(p.name for p in project_dir.glob("*.mp4") if p.is_file())
    date_str = _extract_date(project_dir, mp4_names)

    return {
        "project_slug": str(spec.get("project_slug") or project_dir.name),
        "date": date_str,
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
        "schema_version": str(tl.get("schema_version") or spec.get("schema_version") or "1.0"),
        "cliche_tags_detected": _detect_cliches(spec),
    }


def _write_registry(registry_path: Path, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    dedup: Dict[str, Dict[str, Any]] = {}
    for e in entries:
        dedup[e["project_slug"]] = e
    ordered = sorted(dedup.values(), key=lambda x: (x.get("date", ""), x.get("project_slug", "")))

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

    payload = {
        "schema_version": "2.0",
        "updated_at": _now_iso(),
        "total_projects": len(ordered),
        "archetype_counts": arch_counts,
        "naming_algorithm_counts": naming_counts,
        "transition_preset_counts": preset_counts,
        "projects": ordered,
    }
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = registry_path.with_suffix(".tmp.json")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(registry_path)
    return payload


def cmd_seed_registry(args: argparse.Namespace) -> int:
    scan_dir = Path(args.scan_dir).resolve()
    registry_path = Path(args.registry).resolve()
    if not scan_dir.is_dir():
        print(f"ERROR: scan-dir does not exist: {scan_dir}", file=sys.stderr)
        return 2

    spec_paths: List[Path] = []
    # Check direct subdirectories and 1 level deeper (e.g. scan-dir/2026-12-22/如何把*/)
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

    payload = _write_registry(registry_path, entries)
    print(
        f"✅ Seeded series registry ({payload['total_projects']} projects) -> {registry_path}\n"
        f"   Archetypes: {json.dumps(payload['archetype_counts'], ensure_ascii=False)}\n"
        f"   Naming algos: {json.dumps(payload['naming_algorithm_counts'], ensure_ascii=False)}"
    )
    return 0


def cmd_update_registry(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    timeline_path = Path(args.timeline).resolve() if args.timeline else None
    registry_path = Path(args.registry).resolve()

    if not spec_path.is_file():
        print(f"ERROR: spec not found: {spec_path}", file=sys.stderr)
        return 2

    existing: List[Dict[str, Any]] = []
    if registry_path.is_file():
        try:
            doc = json.loads(registry_path.read_text(encoding="utf-8"))
            if isinstance(doc.get("projects"), list):
                existing = list(doc["projects"])
        except Exception:
            existing = []

    new_entry = _build_registry_entry(spec_path, timeline_path)
    existing.append(new_entry)
    payload = _write_registry(registry_path, existing)
    print(
        f"✅ Updated series registry with '{new_entry['project_slug']}' "
        f"(total: {payload['total_projects']} projects) -> {registry_path}"
    )
    return 0


# ---------------------------------------------------------------------------
# Subcommand 6: contact-sheet
# ---------------------------------------------------------------------------
def _natural_shot_key(path: Path) -> Tuple[int, str, str]:
    stem = path.stem
    m = re.match(r"^S(\d+)(.*)$", stem, flags=re.IGNORECASE)
    if m:
        return (int(m.group(1)), m.group(2).lower(), stem.lower())
    return (999999, "", stem.lower())


def _find_system_font() -> Optional[str]:
    candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSMono.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
    ]
    for f in candidates:
        if Path(f).is_file():
            return f
    return None


def cmd_contact_sheet(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    frames_dir = project_dir / "assets" / "frames"
    if not frames_dir.is_dir():
        print(f"ERROR: frames directory not found: {frames_dir}", file=sys.stderr)
        return 2

    images = sorted(
        [
            p for p in frames_dir.iterdir()
            if p.is_file()
            and re.match(r"^S\d+", p.name, flags=re.IGNORECASE)
            and p.suffix.lower() in (".jpg", ".jpeg", ".png")
        ],
        key=_natural_shot_key,
    )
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
        script_text = ";".join(filter_parts)

        cmd.extend(["-filter_complex", script_text, "-map", "[out]", "-frames:v", "1", "-q:v", "2", str(out_path)])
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
# Subcommand 7: verify-all (Real-Threshold QA Gate)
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
        body = " / ".join(lines[ts_idx + 1 :])
        cues.append((start_ms, end_ms, body))
    return cues


def _count_srt_overlaps(cues_a: List[Tuple[int, int, str]], cues_b: List[Tuple[int, int, str]]) -> List[str]:
    overlaps: List[str] = []
    for ia, (sa, ea, ta) in enumerate(cues_a):
        for ib, (sb, eb, tb) in enumerate(cues_b):
            ov = min(ea, eb) - max(sa, sb)
            if ov > 0:
                overlaps.append(f"A#{ia+1}({sa}-{ea}ms) x B#{ib+1}({sb}-{eb}ms): {ov}ms overlap ('{ta[:12]}' vs '{tb[:12]}')")
    # Also check internal overlaps inside each track
    for track_name, cues in (("A", cues_a), ("B", cues_b)):
        ordered = sorted(cues, key=lambda x: x[0])
        for i in range(len(ordered) - 1):
            ov = ordered[i][1] - ordered[i + 1][0]
            if ov > 0:
                overlaps.append(f"{track_name} internal #{i+1}/#{i+2}: {ov}ms overlap")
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
    # Prefer dated final film, newest mtime
    dated = [p for p in mp4s if re.match(r"^20\d{2}-\d{2}-\d{2}-", p.name)]
    pool = dated if dated else mp4s
    return max(pool, key=lambda p: p.stat().st_mtime)


def _probe_media(mp4_path: Path) -> Dict[str, Any]:
    rc, out, err = _run_quick(
        [
            FFPROBE_BIN,
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(mp4_path),
        ],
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
            FFMPEG_BIN,
            "-hide_banner",
            "-nostats",
            "-i",
            str(mp4_path),
            "-vn",
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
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

    lufs = float(m_i.group(1)) if m_i else None
    lra = float(m_lra.group(1)) if m_lra else None
    tp = float(m_tp.group(1)) if m_tp else None
    return lufs, tp, lra


def cmd_verify_all(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    spec_path = Path(args.spec).resolve() if args.spec else find_spec_file(project_dir)
    spec = json.loads(spec_path.read_text(encoding="utf-8")) if (spec_path and spec_path.is_file()) else None

    timeline_path = Path(args.timeline).resolve() if args.timeline else (project_dir / "timeline_25fps.json")
    timeline = json.loads(timeline_path.read_text(encoding="utf-8")) if timeline_path.is_file() else None

    min_dur, max_dur = resolve_duration_bounds(spec, timeline, args.min_duration_sec, args.max_duration_sec)
    final_mp4 = _find_final_mp4(project_dir, args.mp4)

    checks: List[Dict[str, Any]] = []

    # (a) Final MP4 spec + duration gate
    mp4_info: Optional[Dict[str, Any]] = None
    if final_mp4 is None:
        checks.append({"name": "Final MP4 Exists", "pass": False, "measured": "MISSING", "threshold": "Top-level *.mp4 present"})
        checks.append({"name": "Video Resolution & FPS", "pass": False, "measured": "N/A", "threshold": "1920x1080 @ 25fps"})
        checks.append({"name": "Duration Gate", "pass": False, "measured": "N/A", "threshold": f"{min_dur:.1f}s ~ {max_dur:.1f}s"})
    else:
        try:
            mp4_info = _probe_media(final_mp4)
            checks.append(
                {
                    "name": "Final MP4 Exists",
                    "pass": True,
                    "measured": f"{final_mp4.name} ({mp4_info['size_bytes'] / (1024*1024):.1f} MiB)",
                    "threshold": "Exists & valid media",
                }
            )
            res_ok = (
                mp4_info["width"] == 1920
                and mp4_info["height"] == 1080
                and abs(mp4_info["fps"] - 25.0) <= 0.05
                and mp4_info["audio_codec"] is not None
            )
            checks.append(
                {
                    "name": "Video Resolution & FPS",
                    "pass": res_ok,
                    "measured": f"{mp4_info['width']}x{mp4_info['height']} @ {mp4_info['fps_raw']} ({mp4_info['fps']}fps, audio={mp4_info['audio_codec']})",
                    "threshold": "1920x1080 @ 25/1 fps + audio",
                }
            )
            dur = mp4_info["duration_sec"]
            dur_ok = (min_dur <= dur <= max_dur)
            checks.append(
                {
                    "name": "Duration Gate",
                    "pass": dur_ok,
                    "measured": f"{dur:.3f}s",
                    "threshold": f"[{min_dur:.1f}s, {max_dur:.1f}s]",
                }
            )
        except Exception as exc:
            checks.append({"name": "Final MP4 Probe", "pass": False, "measured": str(exc), "threshold": "Valid MP4"})

    # (b) ASL <= 6.0s
    if timeline and isinstance(timeline.get("events"), list):
        shots = [ev for ev in timeline["events"] if ev.get("event_type") == "shot"]
        if shots:
            asl = sum(float(s.get("duration_sec") or 0.0) for s in shots) / len(shots)
            checks.append(
                {
                    "name": "Average Shot Length (ASL)",
                    "pass": asl <= 6.0,
                    "measured": f"{asl:.2f}s ({len(shots)} shots)",
                    "threshold": "<= 6.00s",
                }
            )
        else:
            checks.append({"name": "Average Shot Length (ASL)", "pass": False, "measured": "0 shots", "threshold": "<= 6.00s"})
    else:
        checks.append({"name": "Average Shot Length (ASL)", "pass": False, "measured": "timeline_25fps.json missing", "threshold": "<= 6.00s"})

    # (c) EBU R128 Integrated Loudness & True Peak
    lufs: Optional[float] = None
    tp: Optional[float] = None
    lra: Optional[float] = None
    if final_mp4 is not None and mp4_info is not None and mp4_info.get("audio_codec"):
        lufs, tp, lra = _measure_ebur128(final_mp4)
        lufs_ok = lufs is not None and (-14.6 <= lufs <= -13.4)
        tp_ok = tp is not None and (tp <= -1.0)
        checks.append(
            {
                "name": "EBU R128 Integrated Loudness",
                "pass": lufs_ok,
                "measured": f"{lufs:.1f} LUFS (LRA={lra if lra is not None else 'N/A'} LU)" if lufs is not None else "PARSE_ERROR",
                "threshold": "-14.0 ± 0.6 LUFS ([-14.6, -13.4])",
            }
        )
        checks.append(
            {
                "name": "EBU R128 True Peak",
                "pass": tp_ok,
                "measured": f"{tp:.1f} dBTP" if tp is not None else "PARSE_ERROR",
                "threshold": "<= -1.0 dBTP",
            }
        )
    else:
        checks.append({"name": "EBU R128 Integrated Loudness", "pass": False, "measured": "No audio stream", "threshold": "-14.0 ± 0.6 LUFS"})
        checks.append({"name": "EBU R128 True Peak", "pass": False, "measured": "No audio stream", "threshold": "<= -1.0 dBTP"})

    # (d) Dual-Track SRT 0ms Overlap
    srt_a = project_dir / "03_director_narration.srt"
    srt_b = project_dir / "04_luxury_slogan_cards.srt"
    if srt_a.is_file() and srt_b.is_file():
        cues_a = _parse_srt(srt_a)
        cues_b = _parse_srt(srt_b)
        overlaps = _count_srt_overlaps(cues_a, cues_b)
        checks.append(
            {
                "name": "Dual-Track SRT Overlap",
                "pass": len(overlaps) == 0,
                "measured": f"{len(overlaps)} overlap(s) (A={len(cues_a)}, B={len(cues_b)})"
                + (f" — {overlaps[0]}" if overlaps else ""),
                "threshold": "0ms overlap",
            }
        )
    else:
        missing = [p.name for p in (srt_a, srt_b) if not p.is_file()]
        checks.append(
            {
                "name": "Dual-Track SRT Overlap",
                "pass": False,
                "measured": f"Missing: {', '.join(missing)}",
                "threshold": "Both SRTs present & 0ms overlap",
            }
        )

    # (e) Endcard QA Frame Extraction at t = duration - 2.5s
    endcard_out = (
        Path(args.extract_endcard_frame).resolve()
        if args.extract_endcard_frame
        else (project_dir / "docs" / "qa_endcard_frame.jpg")
    )
    if final_mp4 is not None and mp4_info is not None and mp4_info["duration_sec"] > 0:
        endcard_out.parent.mkdir(parents=True, exist_ok=True)
        seek_t = max(0.0, mp4_info["duration_sec"] - 2.5)
        rc_ex, _, err_ex = _run_quick(
            [
                FFMPEG_BIN,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{seek_t:.3f}",
                "-i",
                str(final_mp4),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(endcard_out),
            ],
            timeout=20.0,
        )
        ok_ex = rc_ex == 0 and endcard_out.is_file() and endcard_out.stat().st_size > 5000
        checks.append(
            {
                "name": "Endcard QA Frame Extract",
                "pass": ok_ex,
                "measured": f"t={seek_t:.2f}s -> {endcard_out.name} ({endcard_out.stat().st_size // 1024} KiB)" if ok_ex else f"FAILED: {err_ex[:120]}",
                "threshold": "Extracted valid JPEG (>5 KiB)",
            }
        )
    else:
        checks.append(
            {
                "name": "Endcard QA Frame Extract",
                "pass": False,
                "measured": "Skipped (no valid MP4)",
                "threshold": "Extracted at duration - 2.5s",
            }
        )

    all_pass = all(c["pass"] for c in checks)

    # Print crisp PASS/FAIL table
    print("\n=== Luxury Parody TVC v2.0 Final QA Report ===")
    print(f"Project: {project_dir}")
    print(f"| {'Check':<30} | {'Status':<10} | {'Measured':<44} | {'Threshold':<32} |")
    print(f"| {'-'*30} | {'-'*10} | {'-'*44} | {'-'*32} |")
    for c in checks:
        badge = "🟢 PASS" if c["pass"] else "🔴 FAIL"
        print(f"| {c['name']:<30} | {badge:<10} | {str(c['measured']):<44} | {str(c['threshold']):<32} |")
    print(f"\nOverall Verdict: {'🟢 ALL PASS (exit 0)' if all_pass else '🔴 QA FAILED (exit 2)'}\n")

    report_path = project_dir / "docs" / "qa_verify_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(
            {
                "schema_version": "2.0",
                "verified_at": _now_iso(),
                "project_dir": str(project_dir),
                "final_mp4": str(final_mp4) if final_mp4 else None,
                "endcard_qa_frame": str(endcard_out) if endcard_out.is_file() else None,
                "duration_bounds_sec": {"min": min_dur, "max": max_dur},
                "all_pass": all_pass,
                "checks": checks,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    return 0 if all_pass else 2


# ---------------------------------------------------------------------------
# Main CLI Entrypoint
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tvc_ops.py",
        description=f"Luxury Parody TVC Studio v{VERSION} — Ops, Registry, Contact Sheet & Real-Threshold QA CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_env = sub.add_parser("env-check", help="Check python3/numpy, ffmpeg/ffprobe, swiftc and write env_manifest.json.")
    p_env.add_argument("--project-dir", required=True, help="Project directory where env_manifest.json will be written.")
    p_env.set_defaults(func=cmd_env_check)

    p_probe = sub.add_parser("probe-backends", help="Read/update cross-session backend circuit-breaker health cache.")
    p_probe.add_argument("--health-file", default=DEFAULT_HEALTH_FILE, help=f"Health JSON cache path (default: {DEFAULT_HEALTH_FILE}).")
    p_probe.add_argument("--mark-429", default=None, help="Mark backend (gemini-app, image-generator, ark) as 429 rate-limited.")
    p_probe.add_argument("--cooldown-min", type=float, default=30.0, help="Cooldown duration in minutes for --mark-429 (default: 30).")
    p_probe.add_argument("--clear", default=None, help="Clear circuit-breaker cooldown for a backend.")
    p_probe.add_argument("--show", action="store_true", help="Display current health cache without re-probing.")
    p_probe.set_defaults(func=cmd_probe_backends)

    p_vi = sub.add_parser("verify-inputs", help="Step 0 read-only path disambiguation between project-dir and ref-dir.")
    p_vi.add_argument("--project-dir", required=True, help="Target project directory.")
    p_vi.add_argument("--ref-dir", default=None, help="Optional reference project directory.")
    p_vi.add_argument("--topic", default=None, help="Target humble item / topic keyword.")
    p_vi.set_defaults(func=cmd_verify_inputs)

    p_seed = sub.add_parser("seed-registry", help="Scan historical project folders to populate tvc_series_registry.json.")
    p_seed.add_argument("--scan-dir", required=True, help="Root folder containing TVC project subdirectories.")
    p_seed.add_argument("--registry", default=DEFAULT_REGISTRY_PATH, help=f"Registry output path (default: {DEFAULT_REGISTRY_PATH}).")
    p_seed.set_defaults(func=cmd_seed_registry)

    p_upd = sub.add_parser("update-registry", help="Upsert a completed project into tvc_series_registry.json.")
    p_upd.add_argument("--spec", required=True, help="Path to project *spec*.json.")
    p_upd.add_argument("--timeline", default=None, help="Optional path to timeline_25fps.json.")
    p_upd.add_argument("--registry", default=DEFAULT_REGISTRY_PATH, help=f"Registry output path (default: {DEFAULT_REGISTRY_PATH}).")
    p_upd.set_defaults(func=cmd_update_registry)

    p_cs = sub.add_parser("contact-sheet", help="Stitch assets/frames/S*.jpg into docs/contact_sheet_G3.jpg via ffmpeg.")
    p_cs.add_argument("--project-dir", required=True, help="Project directory.")
    p_cs.add_argument("--out", default=None, help="Output contact sheet JPG path (default: <project-dir>/docs/contact_sheet_G3.jpg).")
    p_cs.add_argument("--cols", type=int, default=6, help="Grid columns (default: 6).")
    p_cs.set_defaults(func=cmd_contact_sheet)

    p_qa = sub.add_parser("verify-all", help="Run real-threshold final QA checks; exits 0 only if ALL pass, 2 if ANY fails.")
    p_qa.add_argument("--project-dir", required=True, help="Project directory.")
    p_qa.add_argument("--spec", default=None, help="Optional explicit path to *spec*.json.")
    p_qa.add_argument("--timeline", default=None, help="Optional explicit path to timeline_25fps.json.")
    p_qa.add_argument("--mp4", default=None, help="Optional explicit path to final MP4.")
    p_qa.add_argument("--min-duration-sec", type=float, default=None, help="Override minimum duration threshold (seconds).")
    p_qa.add_argument("--max-duration-sec", type=float, default=None, help="Override maximum duration threshold (seconds).")
    p_qa.add_argument("--extract-endcard-frame", default=None, help="Override endcard QA frame path (default: docs/qa_endcard_frame.jpg).")
    p_qa.set_defaults(func=cmd_verify_all)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
