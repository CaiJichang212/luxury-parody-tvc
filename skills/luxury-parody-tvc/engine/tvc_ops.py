#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.1 — Operations, Preflight, Registry Locks, Pure-Stdlib Asset Audits,
Three Contact Sheets (G0/G3/G4), Targeted spec-patch & Finalize QA CLI.
Pure Python 3 standard library only (calls ffmpeg/ffprobe/optional whisper-cli via subprocess).

Subcommands:
  preflight         Composite Step 0 check (verify-inputs + env-check + backends + registry, --reserve / --release-lock)
  release-lock      Release an in_flight reservation lock in tvc_series_registry.json
  registry-summary  Compact Mode A / Step 0 readout of recent entries + active in_flight locks
  env-check         Verify python3/numpy, ffmpeg/ffprobe, swiftc concurrently and write env_manifest.json
  probe-backends    Atomic flock-guarded circuit-breaker cache (requires exit 20/429 or verified reason for --mark-429)
  verify-inputs     Step 0 read-only path disambiguation + whitespace/stutter-typo hygiene
  seed-registry     Incrementally merge historical project folders into tvc_series_registry.json
  update-registry   Atomically upsert a completed project and clear its in_flight reservation
  check-frames      Pure-Stdlib JPEG/PNG/WebP header & resolution validator (zero PIL dependency)
  normalize-frames  Parallel (6-worker) normalization of non-1920x1080 or non-JPG frames via ffmpeg
  verify-wave2      Verify Wave 2 frames (total_ok==expected>0, unassigned group, anchor hash STALE_CHILD gate)
  audit-wavs        Pure-Stdlib PCM RMS/clipping/speech-rate VO audit (new_vo-first, rich followups, optional --asr)
  inspect-timeline  Compact summary of timeline_25fps.json
  contact-sheet     Stitch G0 anchors (--mode anchors), G3 frames (--mode frames, 640x360) or compare sheet
  qa-extract-frames Extract 8 real rendered frames from final MP4 into docs/qa_render_G4_sheet.jpg
  spec-patch        Targeted read/patch of spec.json by --shot / --field without loading full 88KB JSON
  verify-all        Real-threshold final QA (aligned [min_dur, max_dur+3.0s], EBU R128, SRT 0ms, covers, endcard)
  finalize          Composite Step 6 QA + auto G4 8-frame sheet + stray-script scan + packaging + registry commit
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR.parent))

from engine import (  # noqa: E402
    ARCHETYPE_PROFILES,
    FFMPEG_BIN,
    FFPROBE_BIN,
    TRANSITION_PALETTES,
    VALID_ARCHETYPES,
    VALID_NAMING_ALGORITHMS,
    VERSION,
    detect_is_caviar_topic,
    discover_python_candidates,
    discover_registry_path,
    find_spec_file,
    match_polyphones,
    resolve_duration_bounds,
    resolve_transition_style,
    sanitize_prompt,
    scan_positive_cliches,
)

try:
    from engine import canonical_output_stem  # type: ignore[attr-defined]  # noqa: E402
except ImportError:
    def canonical_output_stem(project_dir: "str | Path", outer_title: str) -> Tuple[str, str]:
        pdir = Path(project_dir)
        date_str = ""
        for name in (pdir.name, pdir.parent.name):
            m = re.search(r"(20\d{2}-\d{2}-\d{2})", name)
            if m:
                date_str = m.group(1)
                break
        if not date_str:
            date_str = dt.date.today().strftime("%Y-%m-%d")
        cleaned = re.sub(r'[?？!！《》"\'/\\:*<>|\r\n]+', "", (outer_title or "").strip())
        stem = re.sub(r"\s+", "_", cleaned) or "luxury_tvc"
        return (date_str, stem)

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


DEFAULT_HEALTH_FILE = "/tmp/tvc_backend_health.json"
KNOWN_BACKENDS = ("gemini_app_image", "gemini_app_tts", "image-generator", "ark")
RESERVATION_TTL_SEC = 4 * 3600  # 4h TTL for preflight --reserve
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aiff", ".aac", ".flac", ".ogg")
WARN_EXCESS_SEC = 3.0

# Common legitimate Chinese reduplicated words (excluded from folder-name stutter typo warnings)
_VALID_REDUPLICATIONS = frozenset({
    "天天", "年年", "处处", "点点", "丝丝", "粒粒", "层层", "片片", "颗颗", "条条",
    "块块", "根根", "朵朵", "口口", "人人", "家家", "事事", "时时", "步步", "渐渐",
    "微微", "轻轻", "慢慢", "静静", "深深", "细细", "久久", "老老", "小小", "大大",
    "高高", "长长", "常常", "刚刚", "好好", "满满", "白白", "红红", "绿绿", "蓝蓝",
    "黑黑", "黄黄", "金金", "暖暖", "甜甜", "香香", "脆脆", "嫩嫩", "软软", "糯糯",
    "鲜鲜", "浓浓", "淡淡", "清清", "纯纯", "真真", "实实", "稳稳", "准准", "整整",
    "宝宝", "妈妈", "爸爸", "爷爷", "奶奶", "哥哥", "姐姐", "弟弟", "妹妹", "娃娃",
    "哈哈", "呵呵", "嘻嘻", "看看", "听听", "说说", "想想", "试试", "尝尝", "品品",
    "拍拍", "慢慢", "悄悄", "滚滚", "腾腾", "袅袅", "飘飘", "闪闪", "幽幽", "苍苍",
    "茫茫", "浩浩", "凛凛", "皑皑", "粼粼", "潺潺", "咚咚", "咔咔", "滋滋", "啪啪",
    "咕咕", "沙沙", "哗哗", "饽饽", "馍馍", "串串", "烫烫", "果果", "豆豆", "糕糕",
    "圈圈", "泡泡", "团团", "圆圆", "辣辣", "麻麻", "酸酸", "咸咸", "苦苦",
})


def _now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _now_iso() -> str:
    return _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")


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
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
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
        return proc.returncode, proc.stdout.strip(), _truncate_stderr(proc.stderr, 300)
    except FileNotFoundError:
        return 127, "", f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout after {timeout}s"
    except Exception as exc:  # pragma: no cover
        return 1, "", str(exc)[:300]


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
        [
            py_bin,
            "-c",
            "import sys; print(sys.version.split()[0]);\n"
            "try:\n import numpy; print('OK:' + numpy.__version__)\n"
            "except Exception as e:\n print('NO:' + str(e)[:80])",
        ],
        timeout=5.0,
    )
    if rc == 0:
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        ver = lines[0] if len(lines) >= 1 else None
        np_line = lines[1] if len(lines) >= 2 else ""
        if np_line.startswith("OK:"):
            return {"path": py_bin, "exists": True, "version": ver, "numpy": True, "numpy_version": np_line[3:]}
        return {"path": py_bin, "exists": True, "version": ver, "numpy": False, "numpy_version": None, "note": np_line[3:]}
    return {"path": py_bin, "exists": True, "version": None, "numpy": False, "numpy_version": None, "note": err[:120]}


def _find_numpy_python_candidates() -> List[str]:
    return discover_python_candidates()


def _run_env_check_data(project_dir: Path, write_manifest: bool = True) -> Dict[str, Any]:
    ffmpeg_path = FFMPEG_BIN
    ffprobe_path = FFPROBE_BIN
    swiftc_path = shutil.which("swiftc") or "/usr/bin/swiftc"
    py_cands = _find_numpy_python_candidates()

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

    missing_tools: List[str] = []
    if rc_ff != 0:
        missing_tools.append("ffmpeg")
    if rc_fp != 0:
        missing_tools.append("ffprobe")
    if rc_sw != 0:
        missing_tools.append("swiftc")
    if preferred_numpy_py is None:
        missing_tools.append("numpy")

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
        "ffmpeg": {"path": ffmpeg_path, "available": rc_ff == 0, "version": ff_line},
        "ffprobe": {"path": ffprobe_path, "available": rc_fp == 0, "version": fp_line},
        "swiftc": {"path": swiftc_path, "available": rc_sw == 0, "version": sw_line},
        "missing_tools": missing_tools,
        "ready": len(missing_tools) == 0,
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
        miss = f" | missing={','.join(manifest['missing_tools'])}" if manifest["missing_tools"] else ""
        print(
            f"{'✅' if manifest['ready'] else '🔴'} env-check | ready={manifest['ready']} | "
            f"numpy={np_py} | ffmpeg={manifest['ffmpeg']['available']} | swiftc={manifest['swiftc']['available']}{miss}"
        )
    return 0 if manifest["ready"] else 2


# ---------------------------------------------------------------------------
# Subcommand 2: probe-backends (v2.1 Evidence-Required --mark-429 + Strict Backend Names)
# ---------------------------------------------------------------------------
def _default_health_doc() -> Dict[str, Any]:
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


def _normalize_backend_name(raw_name: str) -> Optional[str]:
    target = (raw_name or "").strip()
    if target == "gemini-app":
        return "gemini_app_image"
    if target in KNOWN_BACKENDS:
        return target
    return None


def _validate_mark_429(exit_code: Optional[int], reason: Optional[str]) -> Tuple[bool, str]:
    """
    v2.1 Circuit-Breaker Gate (MC-05):
      - REFUSES evidence-less tripping (MUST supply --exit-code 20|429 OR verified --reason).
      - Explicitly REJECTS exit 16 (incomplete -> followup) and exit 21 (queue congestion -> backoff).
    """
    r_low = (reason or "").strip().lower()
    if exit_code is None and not r_low:
        return False, (
            "REFUSED --mark-429 without evidence: must pass --exit-code 20 (or 429) or --reason with verified 429/quota evidence "
            "| fix_hint: probe-backends --mark-429 <backend> --exit-code 20 --reason 'QUOTA_EXHAUSTED'"
        )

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
            parts = [f"{b}={(health['backends'].get(b) or {}).get('status', 'unknown')}" for b in KNOWN_BACKENDS]
            print("backends: " + " | ".join(parts))
        return 0

    mark_target: Optional[str] = None
    if args.mark_429:
        mark_target = _normalize_backend_name(args.mark_429)
        if mark_target is None:
            print(
                f"🔴 probe-backends FAIL: unknown backend '{args.mark_429}' | valid={list(KNOWN_BACKENDS)} | "
                f"fix_hint: pass a valid backend name",
                file=sys.stderr,
            )
            return 2
        ok_429, msg_429 = _validate_mark_429(args.exit_code, args.reason)
        if not ok_429:
            print(f"🔴 {msg_429}", file=sys.stderr)
            return 2

    clear_target: Optional[str] = None
    if args.clear:
        clear_target = _normalize_backend_name(args.clear)
        if clear_target is None:
            print(
                f"🔴 probe-backends FAIL: unknown backend '{args.clear}' | valid={list(KNOWN_BACKENDS)}",
                file=sys.stderr,
            )
            return 2

    with _file_lock(health_path):
        health = _load_health(health_path)
        _expire_cooldowns_in_memory(health, now_ts)

        if mark_target:
            cd_min = max(1.0, float(args.cooldown_min))
            until_ts = now_ts + cd_min * 60.0
            until_iso = dt.datetime.fromtimestamp(until_ts, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            entry = health["backends"].setdefault(mark_target, {})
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
        elif clear_target:
            avail, detail = _probe_single_backend(clear_target)
            entry = health["backends"].setdefault(clear_target, {})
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
# Subcommand 3: verify-inputs (Leading/Trailing Whitespace & Stutter Typo Hygiene)
# ---------------------------------------------------------------------------
def _detect_path_hygiene_warnings(raw_path: str, resolved_path: Path) -> List[str]:
    warns: List[str] = []
    name = resolved_path.name
    raw_tail = os.path.basename(raw_path.rstrip("/\\")) if raw_path else name
    if name != name.strip() or raw_tail != raw_tail.strip():
        warns.append(
            f"Folder name has leading/trailing whitespace: {name!r} (fix_hint: strip spaces before creating project_dir)"
        )
    # Detect CJK stutter typos like '东东北', '如如何', '锅锅包肉'
    stutters: List[str] = []
    for m in re.finditer(r"([\u4e00-\u9fff])\1", name):
        pair = m.group(0)
        if pair not in _VALID_REDUPLICATIONS and pair not in stutters:
            stutters.append(pair)
    if stutters:
        warns.append(
            f"Possible stutter typo in folder name '{name}': {', '.join(stutters)} (verify spelling before generating assets)"
        )
    return warns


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


def _verify_inputs_data(
    project_dir: Path,
    ref_dir: Optional[Path],
    topic: str,
    raw_project_dir: str = "",
) -> Dict[str, Any]:
    proj_info = _inspect_dir(project_dir)
    ref_info = _inspect_dir(ref_dir) if ref_dir else None

    errors: List[str] = []
    warnings: List[str] = []

    warnings.extend(_detect_path_hygiene_warnings(raw_project_dir or str(project_dir), project_dir))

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

    # Compute canonical output stem preview if spec_topic / topic available
    canon_title = str(proj_info.get("spec_topic") or topic or project_dir.name)
    canon_date, canon_stem = canonical_output_stem(project_dir, canon_title)

    return {
        "status": "FAIL" if errors else ("WARN" if warnings else "PASS"),
        "topic": topic or None,
        "canonical_stem": f"{canon_date}-{canon_stem}",
        "project_dir": proj_info,
        "ref_dir": ref_info,
        "errors": errors,
        "warnings": warnings,
    }


def cmd_verify_inputs(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    ref_dir = Path(args.ref_dir).resolve() if args.ref_dir else None
    report = _verify_inputs_data(project_dir, ref_dir, (args.topic or "").strip(), raw_project_dir=str(args.project_dir))
    if getattr(args, "format", "compact") == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        icon = "🔴" if report["errors"] else ("⚠️" if report["warnings"] else "✅")
        print(
            f"{icon} verify-inputs: {report['status']} | "
            f"proj={project_dir.name!r} (files={report['project_dir']['file_count']}, frames={report['project_dir']['frames_count']})"
            + (f" | errors={'; '.join(report['errors'])}" if report["errors"] else "")
            + (f" | warnings={'; '.join(report['warnings'])}" if report["warnings"] else "")
        )
    return 2 if report["errors"] else 0


# ---------------------------------------------------------------------------
# Subcommand 4 & 5 & Preflight / Release-Lock / Registry Summary (MC-01 / MC-02)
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
        "schema_version": str(tl.get("schema_version") or spec.get("schema_version") or "2.0"),
        "cliche_tags_detected": _detect_cliches(spec),
    }


def _entry_sort_key(e: Dict[str, Any]) -> Tuple[float, str, str]:
    raw_ts = str(e.get("created_at") or e.get("reserved_at") or e.get("date") or "")
    parsed = _parse_iso(raw_ts)
    ts_epoch = parsed.timestamp() if parsed else 0.0
    return (ts_epoch, raw_ts, str(e.get("project_slug") or ""))


def _prune_active_in_flight(
    raw_in_flight: List[Dict[str, Any]],
    completed_slugs: Set[str],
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
    """
    Load registry JSON safely. If file exists and is corrupt/unparseable, back it up to
    `<stem>.corrupt.<ts>.json` and raise RuntimeError instead of silently wiping history!
    """
    if not registry_path.is_file():
        return {"schema_version": "2.0", "projects": [], "in_flight": []}
    try:
        raw_text = registry_path.read_text(encoding="utf-8")
        doc = json.loads(raw_text)
        if not isinstance(doc, dict):
            raise ValueError("registry root must be a JSON object")
        return doc
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as exc:
        ts = _now_utc().strftime("%Y%m%dT%H%M%SZ")
        bak_path = registry_path.with_name(f"{registry_path.stem}.corrupt.{ts}.json")
        try:
            shutil.copy2(registry_path, bak_path)
            bak_note = f"backed up to {bak_path}"
        except OSError as copy_exc:
            bak_note = f"backup failed ({copy_exc})"
        raise RuntimeError(
            f"Corrupt registry JSON at {registry_path} ({exc}); {bak_note} | "
            f"fix_hint: inspect {bak_path} or restore valid JSON before retrying"
        ) from exc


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
        "schema_version": "2.0",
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

    recent_completed = projects[-max(1, last_n):]
    # Include ALL active in_flight locks (never truncate active concurrent locks!) + recent completed
    recent_pool = sorted(recent_completed + in_flight, key=_entry_sort_key)
    avoid_arch = sorted({str(e.get("archetype") or "") for e in recent_pool if e.get("archetype")})
    avoid_naming = sorted({str(e.get("naming_algorithm") or "") for e in recent_pool if e.get("naming_algorithm")})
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
            for e in recent_pool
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


def _release_lock_impl(reg_path: Path, slug: str) -> Tuple[bool, int]:
    with _file_lock(reg_path):
        doc = _load_registry_raw(reg_path)
        projects = [e for e in (doc.get("projects") or []) if isinstance(e, dict)]
        completed_slugs = {str(e.get("project_slug") or "") for e in projects}
        in_flight = _prune_active_in_flight(doc.get("in_flight") or [], completed_slugs, _now_utc())
        before = len(in_flight)
        kept = [e for e in in_flight if str(e.get("project_slug") or "") != slug]
        removed = before - len(kept)
        if removed > 0 or len(in_flight) != len(doc.get("in_flight") or []):
            _write_registry_locked(reg_path, projects, in_flight=kept, banned_cliches=doc.get("banned_cliches"))
        return removed > 0, len(kept)


def cmd_release_lock(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve() if args.project_dir else Path.cwd()
    reg_path = discover_registry_path(project_dir, args.registry)
    slug = (args.slug or project_dir.name).strip()
    released, remaining = _release_lock_impl(reg_path, slug)
    if getattr(args, "format", "compact") == "json":
        print(json.dumps({"released": released, "slug": slug, "remaining_in_flight": remaining, "registry": str(reg_path)}, ensure_ascii=False, indent=2))
    else:
        print(
            f"{'✅' if released else 'ℹ️'} release-lock | slug={slug} | "
            f"released={released} | active_in_flight={remaining}"
        )
    return 0


def cmd_preflight(args: argparse.Namespace) -> int:
    """
    Step 0 Composite Preflight:
      - verify-inputs + concurrent env-check + read-only probe-backends + registry-summary --last 3
      - Optional `--reserve` validates enums, checks ALL active in_flight locks + last 3 completed, acquires 4h TTL lock
      - Optional `--release-lock` removes matching in_flight lock cleanly
    """
    project_dir = Path(args.project_dir).resolve()
    ref_dir = Path(args.ref_dir).resolve() if args.ref_dir else None
    reg_path = discover_registry_path(project_dir, args.registry)
    health_path = Path(args.health_file)

    if getattr(args, "release_lock", False):
        slug = (args.slug or project_dir.name).strip()
        released, remaining = _release_lock_impl(reg_path, slug)
        if getattr(args, "format", "compact") == "json":
            print(json.dumps({"ok": True, "released": released, "slug": slug, "active_in_flight": remaining}, ensure_ascii=False, indent=2))
        else:
            print(f"{'✅' if released else 'ℹ️'} preflight --release-lock | slug={slug} | released={released} | active_in_flight={remaining}")
        return 0

    vi = _verify_inputs_data(project_dir, ref_dir, (args.topic or "").strip(), raw_project_dir=str(args.project_dir))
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

        # Enum validation
        enum_errs: List[str] = []
        if arch and arch not in VALID_ARCHETYPES:
            enum_errs.append(f"invalid archetype `{arch}` (valid: {','.join(VALID_ARCHETYPES)})")
        if naming and naming not in VALID_NAMING_ALGORITHMS:
            enum_errs.append(f"invalid naming_algorithm `{naming}` (valid: {','.join(sorted(VALID_NAMING_ALGORITHMS))})")
        if trans and trans not in TRANSITION_PALETTES:
            enum_errs.append(f"invalid transition_preset `{trans}` (valid: {','.join(TRANSITION_PALETTES.keys())})")

        if enum_errs:
            reserve_err = "; ".join(enum_errs)
        else:
            now_u = _now_utc()
            exp_u = now_u + dt.timedelta(seconds=RESERVATION_TTL_SEC)
            with _file_lock(reg_path):
                doc = _load_registry_raw(reg_path)
                projects = [e for e in (doc.get("projects") or []) if isinstance(e, dict)]
                projects.sort(key=_entry_sort_key)
                completed_slugs = {str(e.get("project_slug") or "") for e in projects}
                in_flight = _prune_active_in_flight(doc.get("in_flight") or [], completed_slugs, now_u)

                # Full collision check: recent 3 completed + ALL active in_flight locks (NO [-3:] truncation!)
                recent_completed = [e for e in projects if str(e.get("project_slug") or "") != slug][-3:]
                other_in_flight = [e for e in in_flight if str(e.get("project_slug") or "") != slug]
                check_pool = recent_completed + other_in_flight

                conflicts: List[str] = []
                if arch:
                    c_a = [str(e.get("project_slug")) for e in check_pool if e.get("archetype") == arch]
                    if c_a:
                        used_a = {str(e.get("archetype") or "") for e in check_pool}
                        avail_a = [a for a in VALID_ARCHETYPES if a not in used_a]
                        conflicts.append(
                            f"archetype `{arch}` collides with {','.join(c_a)} (avail_arch={','.join(avail_a[:4]) or 'none'})"
                        )
                if naming:
                    c_n = [str(e.get("project_slug")) for e in check_pool if e.get("naming_algorithm") == naming]
                    if c_n:
                        used_n = {str(e.get("naming_algorithm") or "") for e in check_pool}
                        avail_n = sorted(n for n in VALID_NAMING_ALGORITHMS if n not in used_n)
                        conflicts.append(
                            f"naming `{naming}` collides with {','.join(c_n)} (avail_naming={','.join(avail_n) or 'none'})"
                        )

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
                    "missing_tools": env_m["missing_tools"],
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
        env_s = "OK" if env_m["ready"] else f"FAIL(missing:{','.join(env_m['missing_tools'])})"
        line1 = f"{'✅' if ok else '🔴'} preflight | env={env_s} | inputs={vi['status']} | {b_str}"
        line2 = (
            f"avoid_arch={','.join(reg_sum['avoid_archetypes']) or 'none'} | "
            f"avoid_naming={','.join(reg_sum['avoid_naming']) or 'none'}"
            + (f" | locked={reserve_result['project_slug']}(4h)" if reserve_result else "")
            + (f" | ERR:{reserve_err}" if reserve_err else "")
            + (f" | ERR:{';'.join(vi['errors'])}" if vi["errors"] else "")
            + (f" | WARN:{'; '.join(vi['warnings'])}" if vi["warnings"] else "")
            + (f" | gemini_root={gemini_parent_hint}" if gemini_parent_hint else "")
        )
        print(line1)
        print(line2)
    return 0 if ok else 2


def cmd_seed_registry(args: argparse.Namespace) -> int:
    scan_dir = Path(args.scan_dir).resolve()
    registry_path = discover_registry_path(scan_dir, args.registry)
    if not scan_dir.is_dir():
        print(f"🔴 seed-registry FAIL: scan-dir does not exist: {scan_dir} | fix_hint: pass valid --scan-dir", file=sys.stderr)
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

    scanned_entries: List[Dict[str, Any]] = []
    for sp in spec_paths:
        try:
            scanned_entries.append(_build_registry_entry(sp))
        except Exception as exc:
            print(f"⚠️ WARN: skipping {sp}: {exc}", file=sys.stderr)

    with _file_lock(registry_path):
        old_doc = _load_registry_raw(registry_path)
        if getattr(args, "replace", False):
            merged_entries = scanned_entries
        else:
            # Incremental merge: preserve historical entries from other scan dirs!
            by_slug: Dict[str, Dict[str, Any]] = {}
            for old_e in old_doc.get("projects") or []:
                if isinstance(old_e, dict) and old_e.get("project_slug"):
                    by_slug[str(old_e["project_slug"])] = old_e
            for new_e in scanned_entries:
                by_slug[str(new_e["project_slug"])] = new_e
            merged_entries = list(by_slug.values())

        payload = _write_registry_locked(
            registry_path,
            merged_entries,
            in_flight=old_doc.get("in_flight") or [],
            banned_cliches=old_doc.get("banned_cliches"),
        )
    cliche_cnt = sum(1 for p in payload["projects"] if p.get("cliche_tags_detected"))
    mode_lbl = "replaced" if getattr(args, "replace", False) else "merged"
    print(
        f"✅ Seeded series registry ({mode_lbl} {len(scanned_entries)} scanned -> {payload['total_projects']} total, "
        f"cliche_flagged={cliche_cnt}) -> {registry_path}\n"
        f"   Archetypes: {json.dumps(payload['archetype_counts'], ensure_ascii=False)}"
    )
    return 0


def cmd_update_registry(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    timeline_path = Path(args.timeline).resolve() if args.timeline else None
    registry_path = discover_registry_path(spec_path.parent, args.registry)

    if not spec_path.is_file():
        print(f"🔴 update-registry FAIL: spec not found: {spec_path} | fix_hint: pass valid --spec", file=sys.stderr)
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
# Pure-Stdlib Worker Inspection CLIs:
#   check-frames, normalize-frames (6x parallel), verify-wave2 (STALE_CHILD),
#   audit-wavs (PCM + optional --asr), inspect-timeline
# ---------------------------------------------------------------------------
def _expected_frames_from_spec(project_dir: Path, spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    expected: List[Dict[str, Any]] = []
    if spec.get("cover_hero_prompt_en"):
        rel = str(spec.get("cover_hero_rel") or "assets/frames/COVER_HERO.jpg")
        anc_obj = spec.get("anchors") or {}
        default_cover_refs = [
            str(anc_obj[k]["id"])
            for k in ("prop_anchor", "character_anchor")
            if isinstance(anc_obj.get(k), dict) and anc_obj[k].get("id")
        ]
        expected.append(
            {
                "task_id": "COVER_HERO",
                "shot_id": "COVER_HERO",
                "rel": rel,
                "abs": (project_dir / rel).resolve(),
                "prompt_en": str(spec["cover_hero_prompt_en"]),
                "visual_note": "封面英雄主视觉",
                "anchor_refs": list(spec.get("cover_anchor_refs") or default_cover_refs),
            }
        )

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
        # Aligned with tvc_visual_bundler.py: unbaked endcard strictly requires clean *_bg.jpg plate
        if is_endcard and not baked:
            rel = str(sh.get("bg_image_rel") or f"assets/frames/{sid}_bg.jpg").strip()
        else:
            rel = str(sh.get("image_rel") or f"assets/frames/{sid}.jpg").strip()
        expected.append(
            {
                "task_id": f"{sid}_bg" if rel.endswith("_bg.jpg") else sid,
                "shot_id": sid,
                "rel": rel,
                "abs": (project_dir / rel).resolve(),
                "prompt_en": str(sh.get("image_prompt_en") or ""),
                "visual_note": str(sh.get("visual_description") or ""),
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
                    "abs": (project_dir / erel).resolve(),
                    "prompt_en": str(sh.get("end_frame_prompt_en") or ""),
                    "visual_note": f"[Match Cut 尾帧] {sh.get('match_cut_note') or sh.get('visual_description') or ''}",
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
            ok, info = _audit_frame_file(item["abs"], min_width=min_w)
            if not ok:
                if not info["exists"]:
                    missing.append(item["task_id"])
                else:
                    invalid.append(f"{item['task_id']}({info['reason']})")
    else:
        frames_dir = project_dir / "assets" / "frames"
        if not frames_dir.is_dir():
            print(f"🔴 check-frames FAIL: missing {frames_dir} | fix_hint: generate Wave 2 frames first", file=sys.stderr)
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
        miss_tail = f" (+{len(missing) - 10} more)" if len(missing) > 10 else ""
        inv_tail = f" (+{len(invalid) - 10} more)" if len(invalid) > 10 else ""
        fix_s = ""
        if missing:
            fix_s = " | fix_hint: run tvc_ops.py verify-wave2 to emit followup"
        elif invalid:
            fix_s = " | fix_hint: run tvc_ops.py normalize-frames or re-generate bad frames"
        print(
            f"{'✅' if passed else '🔴'} check-frames | {checked - len(missing) - len(invalid)}/{checked} valid (>={min_w}px 16:9)"
            + (f" | missing={','.join(missing[:10])}{miss_tail}" if missing else "")
            + (f" | invalid={','.join(invalid[:10])}{inv_tail}" if invalid else "")
            + fix_s
        )
    return 0 if passed else 2


def _normalize_one_frame(p: Path, tw: int, th: int) -> Tuple[str, str]:
    w, h = read_image_dims_stdlib(p)
    dst = p.with_suffix(".jpg")
    if w == tw and h == th and p.suffix.lower() == ".jpg":
        return ("skipped", p.name)
    tmp = dst.with_name(f".{dst.stem}.{os.getpid()}.{threading.get_ident()}.norm_tmp.jpg")
    vf = f"scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th}"
    try:
        rc, _, err = _run_quick(
            [FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-i", str(p), "-vf", vf, "-frames:v", "1", "-q:v", "2", str(tmp)],
            timeout=25.0,
        )
        if rc != 0 or not tmp.is_file():
            return ("failed", f"{p.name}: {_truncate_stderr(err, 240)}")
        os.replace(tmp, dst)
        if p != dst:
            p.unlink(missing_ok=True)
        return ("converted", p.name)
    finally:
        tmp.unlink(missing_ok=True)


def cmd_normalize_frames(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    frames_dir = project_dir / "assets" / "frames"
    if not frames_dir.is_dir():
        print(f"🔴 normalize-frames FAIL: missing {frames_dir} | fix_hint: verify project_dir", file=sys.stderr)
        return 2

    m = re.fullmatch(r"(\d+)x(\d+)", str(args.target).strip().lower())
    if not m:
        print(f"🔴 normalize-frames FAIL: invalid --target '{args.target}' (expected WxH e.g. 1920x1080)", file=sys.stderr)
        return 2
    tw, th = int(m.group(1)), int(m.group(2))

    targets = [
        p for p in sorted(frames_dir.iterdir())
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith(".")
    ]
    converted = 0
    skipped = 0
    failures: List[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_normalize_one_frame, p, tw, th) for p in targets]
        for fut in futs:
            status, detail = fut.result()
            if status == "converted":
                converted += 1
            elif status == "skipped":
                skipped += 1
            else:
                failures.append(detail)

    if failures:
        print(
            f"🔴 normalize-frames FAIL ({len(failures)} error(s)): {'; '.join(failures[:3])} | "
            f"fix_hint: inspect corrupt frames and regenerate via verify-wave2",
            file=sys.stderr,
        )
        return 2

    print(f"✅ normalize-frames | target={tw}x{th} | converted={converted}, already_ok={skipped} (6-worker parallel)")
    return 0


def _collect_anchor_parent_map(spec: Dict[str, Any], anchor_hashes: Dict[str, Any]) -> Dict[str, Optional[str]]:
    parent_map: Dict[str, Optional[str]] = {}
    anchors_obj = spec.get("anchors") or {}
    primary_prop_id = "ANCHOR_PROP_01"
    if isinstance(anchors_obj.get("prop_anchor"), dict) and anchors_obj["prop_anchor"].get("id"):
        primary_prop_id = str(anchors_obj["prop_anchor"]["id"]).strip()
        parent_map[primary_prop_id] = None
    if isinstance(anchors_obj.get("character_anchor"), dict) and anchors_obj["character_anchor"].get("id"):
        parent_map[str(anchors_obj["character_anchor"]["id"]).strip()] = None
    for sa in anchors_obj.get("secondary_anchors") or []:
        if isinstance(sa, dict) and sa.get("id"):
            aid = str(sa["id"]).strip()
            raw_p = sa.get("parent_anchor_id")
            if raw_p is None:
                parent_map[aid] = primary_prop_id if aid != primary_prop_id else None
            else:
                parent_map[aid] = str(raw_p).strip() or None
    for aid, rec in (anchor_hashes or {}).items():
        if isinstance(rec, dict) and aid not in parent_map:
            parent_map[aid] = rec.get("parent_anchor_id")
    return parent_map


def _expand_anchor_ancestors(ref_ids: List[str], parent_map: Dict[str, Optional[str]]) -> List[str]:
    out: List[str] = []
    seen: Set[str] = set()
    stack = list(ref_ids)
    while stack:
        aid = stack.pop(0)
        if not aid or aid in seen:
            continue
        seen.add(aid)
        out.append(aid)
        p = parent_map.get(aid)
        if p and p not in seen:
            stack.append(p)
    return out


def cmd_verify_wave2(args: argparse.Namespace) -> int:
    """
    Pure-Stdlib Wave 2 verification gate (v2.1):
      - Strict pass gate: total_ok == len(expected) > 0 (ZERO false-green!)
      - Unmapped spec shots automatically placed into `unassigned` group
      - Removes `_bg.jpg -> .jpg` silent fallback
      - Compares `docs/anchor_hashes.json` & anchor mtime: flags `STALE_CHILD` if parent anchor redrawn newer than child!
    """
    project_dir = Path(args.project_dir).resolve()
    spec_path = Path(args.spec).resolve() if args.spec else find_spec_file(project_dir)
    if not spec_path or not spec_path.is_file():
        print(f"🔴 verify-wave2 FAIL: spec.json not found in {project_dir} | fix_hint: pass --spec", file=sys.stderr)
        return 2
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    min_w = int(args.min_width)
    docs_dir = project_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    # Load per-shard task_ids from manifest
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
    else:
        mapped_tids = {tid for tids in shard_map.values() for tid in tids}
        unassigned_tids = [it["task_id"] for it in expected if it["task_id"] not in mapped_tids]
        if unassigned_tids:
            shard_map["unassigned"] = unassigned_tids

    # Collect current anchor files & docs/anchor_hashes.json for STALE_CHILD detection
    anchors_dir = project_dir / "assets" / "anchors"
    anchor_files: Dict[str, Path] = {}
    if anchors_dir.is_dir():
        ext_prio = {".jpg": 0, ".jpeg": 1, ".png": 2, ".webp": 3}
        cands = [ap for ap in anchors_dir.iterdir() if ap.is_file() and ap.suffix.lower() in IMAGE_EXTS and not ap.name.startswith(".")]
        cands.sort(key=lambda ap: (ap.stem, ext_prio.get(ap.suffix.lower(), 99), ap.name))
        for ap in cands:
            if ap.stem not in anchor_files:
                anchor_files[ap.stem] = ap.resolve()

    hashes_path = docs_dir / "anchor_hashes.json"
    recorded_anchors: Dict[str, Any] = {}
    has_hash_snapshot = False
    if hashes_path.is_file():
        try:
            hd = json.loads(hashes_path.read_text(encoding="utf-8"))
            if isinstance(hd, dict) and isinstance(hd.get("anchors"), dict):
                recorded_anchors = hd["anchors"]
                has_hash_snapshot = True
        except Exception:
            pass

    parent_map = _collect_anchor_parent_map(spec, recorded_anchors)
    live_anchor_meta: Dict[str, Dict[str, Any]] = {}
    if has_hash_snapshot:
        all_known_aids = set(recorded_anchors.keys()) | set(anchor_files.keys())
        for aid in all_known_aids:
            ap = anchor_files.get(aid)
            rec = recorded_anchors.get(aid) or {}
            cur_sha = _sha256_file(ap) if (ap and ap.is_file()) else None
            cur_mtime_ns = int(ap.stat().st_mtime_ns) if (ap and ap.is_file()) else 0
            rec_sha = rec.get("sha256")
            rec_mtime_ns = int(rec.get("mtime_ns") or 0)
            live_anchor_meta[aid] = {
                "hash_changed": bool(cur_sha and rec_sha and cur_sha != rec_sha),
                "latest_mtime_ns": max(cur_mtime_ns, rec_mtime_ns),
            }

    bad_by_shard: Dict[str, List[Tuple[Dict[str, Any], str]]] = {}
    stale_children: List[str] = []
    seen_checked: Set[str] = set()
    total_ok = 0

    for shard_id, tids in shard_map.items():
        for tid in tids:
            if tid in seen_checked:
                continue
            item = by_tid.get(tid)
            if not item:
                continue
            seen_checked.add(tid)
            p = item["abs"]
            ok, info = _audit_frame_file(p, min_width=min_w)
            if not ok:
                bad_by_shard.setdefault(shard_id, []).append((item, info["reason"]))
                continue

            # STALE_CHILD check against docs/anchor_hashes.json & parent anchor mtime
            stale_reason: Optional[str] = None
            if has_hash_snapshot and item.get("anchor_refs"):
                frame_mtime_ns = int(p.stat().st_mtime_ns)
                chain = _expand_anchor_ancestors(list(item["anchor_refs"]), parent_map)
                for aid in chain:
                    am = live_anchor_meta.get(aid)
                    if not am:
                        continue
                    if am["hash_changed"] or (am["latest_mtime_ns"] > frame_mtime_ns):
                        stale_reason = f"STALE_CHILD(anchor={aid})"
                        break
            if stale_reason:
                stale_children.append(f"{tid}:{stale_reason}")
                bad_by_shard.setdefault(shard_id, []).append((item, stale_reason))
            else:
                total_ok += 1

    is_caviar = detect_is_caviar_topic(spec)
    followup_files: List[str] = []
    for shard_id in shard_map:
        fu_path = docs_dir / f"followup_missing_wave2_{shard_id}.md"
        bad_items = bad_by_shard.get(shard_id)
        if not bad_items:
            fu_path.unlink(missing_ok=True)
            continue
        lines = [
            f"# 补齐/返修分镜图（Wave 2 `{shard_id}`，共 {len(bad_items)} 张）",
            "",
            "请仅补齐或重绘以下缺失、分辨率不达标（需 `16:9` 目标 `1920x1080` 且 `>= 1280px` 宽）或因父锚更新失效（`STALE_CHILD`）的 JPG 帧，严禁改动已合格帧：",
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
            vnote = str(item.get("visual_note") or "").strip()
            lines.extend(
                [
                    f"## [{idx:02d}] `{item['task_id']}` (原因: `{reason}`)",
                    f"- 输出绝对路径：`{item['abs']}` | 锚点：{ref_str}",
                ]
            )
            if vnote:
                lines.append(f"- 意图：{vnote}")
            lines.extend([f"- 英文提示词：\n```text\n{clean_p}\n```", ""])
        lines.extend(["全部补齐落盘后，最后一行仅输出：", "", "DONE"])
        fu_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        followup_files.append(str(fu_path))

    # Clean up stale unassigned followup if no longer needed
    if "unassigned" not in bad_by_shard:
        (docs_dir / "followup_missing_wave2_unassigned.md").unlink(missing_ok=True)

    passed = (len(bad_by_shard) == 0) and (len(stale_children) == 0) and (total_ok == len(expected) > 0)
    if getattr(args, "format", "compact") == "json":
        print(
            json.dumps(
                {
                    "passed": passed,
                    "ok_count": total_ok,
                    "total_expected": len(expected),
                    "stale_children": stale_children,
                    "missing_by_shard": {k: [it["task_id"] for it, _ in v] for k, v in bad_by_shard.items()},
                    "followup_files": followup_files,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if passed:
            print(f"✅ verify-wave2 PASS | {total_ok}/{len(expected)} frames valid (>={min_w}px, 0 STALE_CHILD)")
        else:
            stale_note = f" | STALE_CHILD={','.join(stale_children[:6])}" if stale_children else ""
            print(
                f"🔴 verify-wave2 FAIL | {total_ok}/{len(expected)} valid{stale_note} | "
                f"followup_files={','.join(Path(f).name for f in followup_files)} | "
                f"fix_hint: dispatch followup_missing_wave2_*.md or tvc_visual_bundler.py repair-brief"
            )
    return 0 if passed else 2


# ---------------------------------------------------------------------------
# Pure-Stdlib PCM WAV Quality Inspector + Optional CPU whisper-cli --asr
# ---------------------------------------------------------------------------
def _analyze_wav_pcm_stdlib(wav_path: Path, spoken_text: str) -> Dict[str, Any]:
    """
    Pure-stdlib `wave` + `struct` PCM audit:
      - Silence / dead air (overall RMS < 0.0015 or peak < 0.005) -> hard fail
      - Trailing dead silence / mid-cut truncation -> hard fail on extreme, warn on mild
      - Peak clipping (>= 32760 samples) -> hard fail on severe (>=5% or >=100 consecutive), warn on mild (>=0.5% or >=12 run)
      - CJK speech rate bounds (<2.0 or >7.5 chars/sec -> WARN; <0.5 or >12.0 chars/sec -> hard fail)
    """
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        nf = wf.getnframes()
        comptype = wf.getcomptype()
        dur = nf / float(max(1, sr))
        if comptype != "NONE" or dur < 0.15 or sw < 2 or ch <= 0 or sr < 8000:
            return {
                "ok": False,
                "dur": dur,
                "reason": f"invalid_wav(dur={dur:.2f}s,sr={sr},sw={sw},ch={ch},comp={comptype})",
                "warnings": [],
            }
        raw = wf.readframes(nf)

    # Decode PCM samples into normalized mono/interleaved peak & 100ms window RMS
    if sw == 2:
        n_samples = len(raw) // 2
        if n_samples == 0:
            return {"ok": False, "dur": dur, "reason": "empty_pcm", "warnings": []}
        # Sample stride if huge file (>1M samples ~10s stereo 48kHz) to keep pure-Python loop <5ms
        samples = struct.unpack(f"<{n_samples}h", raw)
        scale = 32768.0
        clip_thresh = 32760
    elif sw == 4:
        n_samples = len(raw) // 4
        if n_samples == 0:
            return {"ok": False, "dur": dur, "reason": "empty_pcm", "warnings": []}
        samples = struct.unpack(f"<{n_samples}i", raw)
        scale = 2147483648.0
        clip_thresh = 2147000000
    else:
        # 24-bit PCM: unpack 3-byte signed little-endian per 4th frame for speed
        step = max(1, ch) * 3
        vals: List[int] = []
        for off in range(0, len(raw) - 2, step * 4):
            b0, b1, b2 = raw[off], raw[off + 1], raw[off + 2]
            v = b0 | (b1 << 8) | (b2 << 16)
            if v & 0x800000:
                v -= 0x1000000
            vals.append(v)
        samples = tuple(vals)
        n_samples = len(samples)
        scale = 8388608.0
        clip_thresh = 8386000
        if n_samples == 0:
            return {"ok": False, "dur": dur, "reason": "empty_pcm", "warnings": []}

    # Decimate stride for fast RMS/windowing while checking clipping on full/dense samples
    win_samples = max(1, int(0.10 * sr) * ch)
    stride = 1 if n_samples <= 300_000 else max(1, ch * 2)

    total_sq = 0.0
    total_cnt = 0
    peak_abs = 0
    clipped_cnt = 0
    cur_clip_run = 0
    max_clip_run = 0

    win_rms_list: List[float] = []
    win_sq = 0.0
    win_cnt = 0
    next_win_boundary = win_samples

    for idx in range(0, n_samples, stride):
        v = samples[idx]
        av = -v if v < 0 else v
        if av > peak_abs:
            peak_abs = av
        if av >= clip_thresh:
            clipped_cnt += 1
            cur_clip_run += 1
            if cur_clip_run > max_clip_run:
                max_clip_run = cur_clip_run
        else:
            cur_clip_run = 0
        nv = av / scale
        sq = nv * nv
        total_sq += sq
        total_cnt += 1
        win_sq += sq
        win_cnt += 1
        if idx + stride >= next_win_boundary:
            win_rms_list.append(math.sqrt(win_sq / max(1, win_cnt)))
            win_sq = 0.0
            win_cnt = 0
            next_win_boundary += win_samples

    if win_cnt > 0:
        win_rms_list.append(math.sqrt(win_sq / win_cnt))

    rms = math.sqrt(total_sq / max(1, total_cnt))
    peak_norm = peak_abs / scale
    clipped_ratio = clipped_cnt / float(max(1, total_cnt))

    # Active windows & trailing silence duration (100ms per window)
    sil_thresh = 0.002
    active_wins = sum(1 for r in win_rms_list if r >= sil_thresh)
    active_dur = active_wins * 0.10
    trail_sil_wins = 0
    for r in reversed(win_rms_list):
        if r < sil_thresh:
            trail_sil_wins += 1
        else:
            break
    trail_sil_sec = trail_sil_wins * 0.10

    warnings: List[str] = []
    # 1. Dead-air silence (blocking)
    if rms < 0.0015 or peak_norm < 0.005:
        return {
            "ok": False,
            "dur": dur,
            "rms": round(rms, 5),
            "peak": round(peak_norm, 4),
            "reason": f"silent_audio(rms={rms:.5f},peak={peak_norm:.4f})",
            "warnings": warnings,
        }

    # 2. Trailing dead silence / mid-cut truncation
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", spoken_text or ""))
    if dur >= 1.5 and trail_sil_sec >= max(1.0, 0.50 * dur) and active_dur < 0.50 * dur:
        return {
            "ok": False,
            "dur": dur,
            "rms": round(rms, 5),
            "peak": round(peak_norm, 4),
            "reason": f"truncated_tail_silence(active={active_dur:.1f}s,trail_sil={trail_sil_sec:.1f}s/{dur:.1f}s)",
            "warnings": warnings,
        }
    if cjk_chars >= 6 and active_dur < 0.35:
        return {
            "ok": False,
            "dur": dur,
            "rms": round(rms, 5),
            "peak": round(peak_norm, 4),
            "reason": f"truncated_short(active={active_dur:.2f}s for {cjk_chars} CJK chars)",
            "warnings": warnings,
        }
    if dur >= 1.5 and trail_sil_sec >= max(1.2, 0.45 * dur):
        warnings.append(f"trailing_silence({trail_sil_sec:.1f}s/{dur:.1f}s)")

    # 3. Peak clipping
    if clipped_ratio >= 0.05 or max_clip_run >= 100:
        return {
            "ok": False,
            "dur": dur,
            "rms": round(rms, 5),
            "peak": round(peak_norm, 4),
            "reason": f"severe_clipping(ratio={clipped_ratio*100:.1f}%,run={max_clip_run})",
            "warnings": warnings,
        }
    if clipped_ratio >= 0.005 or max_clip_run >= 12:
        warnings.append(f"clipping(ratio={clipped_ratio*100:.2f}%,run={max_clip_run})")

    # 4. CJK speech-rate boundary (<2.0 or >7.5 WARN; <0.5 or >12.0 FAIL)
    speech_rate = None
    if cjk_chars >= 4:
        eff_dur = max(0.05, active_dur if active_dur >= 0.2 else dur)
        speech_rate = cjk_chars / eff_dur
        if speech_rate > 12.0 or speech_rate < 0.5:
            return {
                "ok": False,
                "dur": dur,
                "rms": round(rms, 5),
                "peak": round(peak_norm, 4),
                "speech_rate": round(speech_rate, 2),
                "reason": f"extreme_speech_rate({speech_rate:.1f}字/s, {cjk_chars}字/{eff_dur:.2f}s)",
                "warnings": warnings,
            }
        if speech_rate < 2.0 or speech_rate > 7.5:
            warnings.append(f"speech_rate({speech_rate:.1f}字/s, {cjk_chars}字/{eff_dur:.2f}s)")

    return {
        "ok": True,
        "dur": dur,
        "rms": round(rms, 5),
        "peak": round(peak_norm, 4),
        "active_dur": round(active_dur, 2),
        "speech_rate": round(speech_rate, 2) if speech_rate is not None else None,
        "reason": "ok",
        "warnings": warnings,
    }


def _find_audio_file_for_cue(search_dirs: List[Path], cue_id: str) -> Optional[Path]:
    for sdir in search_dirs:
        if not sdir.is_dir():
            continue
        for ext in AUDIO_EXTS:
            cand = sdir / f"{cue_id}{ext}"
            if cand.is_file():
                return cand
    return None


def _discover_ggml_asr_model(project_dir: Path, explicit_model: Optional[str]) -> Tuple[Optional[str], Optional[Path]]:
    """Locate whisper-cli and a readable >10MB GGML .bin model without downloading or raising on sandbox EPERM."""
    whisper_bin = "/opt/homebrew/bin/whisper-cli" if Path("/opt/homebrew/bin/whisper-cli").is_file() else shutil.which("whisper-cli")
    if not whisper_bin:
        return None, None

    candidates: List[Path] = []
    for raw in (explicit_model, os.environ.get("TVC_WHISPER_MODEL"), os.environ.get("WHISPER_MODEL_PATH")):
        if raw and str(raw).strip():
            candidates.append(Path(str(raw).strip()).expanduser())
    for d in (
        project_dir / "models",
        Path.home() / ".cache" / "whisper",
        Path("/opt/homebrew/share/whisper-cpp"),
    ):
        try:
            if d.is_dir():
                for p in sorted(d.glob("*.bin")):
                    candidates.append(p)
        except OSError:
            continue

    for p in candidates:
        try:
            if p.is_file() and p.stat().st_size > 10_000_000 and os.access(p, os.R_OK):
                return whisper_bin, p.resolve()
        except OSError:
            continue
    return whisper_bin, None


def _run_whisper_asr_check(whisper_bin: str, model_path: Path, audio_path: Path, expected_text: str) -> Optional[str]:
    """Run CPU-only `whisper-cli -ng` check; return warning string if CJK overlap < 0.55."""
    exp_cjk = re.findall(r"[\u4e00-\u9fff]", expected_text or "")
    if len(exp_cjk) < 4:
        return None
    rc, out, err = _run_quick(
        [whisper_bin, "-ng", "-m", str(model_path), "-l", "zh", "-nt", "-np", "-f", str(audio_path)],
        timeout=30.0,
    )
    if rc != 0:
        return f"asr_err({err[:80]})"
    got_cjk = re.findall(r"[\u4e00-\u9fff]", out)
    if not got_cjk:
        return "asr_empty_transcript"
    exp_set = set(exp_cjk)
    overlap = len(exp_set & set(got_cjk)) / float(max(1, len(exp_set)))
    if overlap < 0.55:
        return f"asr_mismatch(overlap={overlap:.2f}, got='{''.join(got_cjk)[:18]}')"
    return None


def _detect_lang_fallback(text: str, explicit_lang: Optional[str] = None) -> str:
    if explicit_lang and str(explicit_lang).strip():
        return str(explicit_lang).strip()
    if re.search(r"[\u4e00-\u9fff]", text or ""):
        return "zh-CN"
    if re.search(r"[A-Za-zÀ-ÿ]{4,}", text or ""):
        return "en-US"
    return "zh-CN"


def _collect_batch_polyphones(spec: Dict[str, Any], texts: List[str]) -> List[Tuple[str, str]]:
    blob = "\n".join(texts)
    rows: List[Tuple[str, str]] = []
    seen: Set[str] = set()
    terroir = spec.get("terroir_research") or {}
    for item in terroir.get("polyphone_pronunciations") or []:
        if isinstance(item, dict):
            term = str(item.get("term") or item.get("word") or item.get("phrase") or item.get("char") or "").strip()
            reading = str(item.get("pinyin") or item.get("reading") or item.get("pronunciation") or item.get("note") or "").strip()
            if term and term in blob and term not in seen:
                seen.add(term)
                rows.append((term, reading or "见项目考据注释"))
        elif isinstance(item, str) and item.strip():
            s = item.strip()
            m = re.match(r"^([\u4e00-\u9fff]{2,6})", s)
            if (s in blob or (m and m.group(1) in blob)) and s[:24] not in seen:
                seen.add(s[:24])
                rows.append((s, "项目考据校准"))
    for term, desc in match_polyphones(texts):
        if term not in seen:
            seen.add(term)
            rows.append((term, desc))
    return rows


def cmd_audit_wavs(args: argparse.Namespace) -> int:
    """
    Pure-Stdlib PCM VO audit (v2.1):
      - Priority: redub_kit/new_vo/ BEFORE assets/vo_raw/ (matches sync-timeline!)
      - Supports all AUDIO_EXTS; unmapped spec cues assigned to `B_extra`
      - Always-on wave+struct PCM silence/truncation/clipping + CJK speech-rate check
      - Optional `--asr` with readable >10MB GGML model + CPU `whisper-cli -ng` (graceful WARN skip if absent)
      - Rich `followup_missing_vo_<batch>.md` preserving Charon/Orus casting, language_code, style_instruction & polyphones
    """
    project_dir = Path(args.project_dir).resolve()
    spec_path = Path(args.spec).resolve() if args.spec else find_spec_file(project_dir)
    if not spec_path or not spec_path.is_file():
        print(f"🔴 audit-wavs FAIL: spec.json not found in {project_dir} | fix_hint: pass --spec", file=sys.stderr)
        return 2
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    # Load rich cue metadata from redub_kit/cues_manifest.json if present
    cue_meta_by_id: Dict[str, Dict[str, Any]] = {}
    cues_mf_path = project_dir / "redub_kit" / "cues_manifest.json"
    if cues_mf_path.is_file():
        try:
            cmf = json.loads(cues_mf_path.read_text(encoding="utf-8"))
            for c in cmf.get("cues") or []:
                if isinstance(c, dict) and c.get("cue_id"):
                    cue_meta_by_id[str(c["cue_id"])] = c
        except Exception:
            pass

    sections: List[Dict[str, Any]] = []
    if isinstance(spec.get("cold_open"), dict):
        sections.append(spec["cold_open"])
    sections.extend(a for a in (spec.get("acts") or []) if isinstance(a, dict))
    all_shots = [sh for sec in sections for sh in (sec.get("shots") or []) if isinstance(sh, dict)]
    last_sid = str(all_shots[-1]["shot_id"]) if all_shots else ""

    expected_cues: List[Dict[str, Any]] = []
    for sh in all_shots:
        sid = str(sh["shot_id"])
        is_endcard = (sid == last_sid) or bool(sh.get("is_endcard", False))
        d_vo = str(sh.get("director_vo") or "").strip()
        l_vo = str(sh.get("luxury_vo") or "").strip()
        if d_vo:
            cid = f"{sid}_A"
            cm = cue_meta_by_id.get(cid) or {}
            default_style = (
                "黄金冷开场(净时长2.1~2.7s)：冷面松弛干声，平静笃定不嬉笑"
                if sid == "S01"
                else "王左冷面吐槽男中音(4.1~4.5字/秒)，反转前微顿0.15s"
            )
            expected_cues.append(
                {
                    "cue_id": cid,
                    "track": "A_DIRECTOR",
                    "voice": str(cm.get("recommended_gemini_voice") or "Charon"),
                    "alt_voice": str(cm.get("alternate_voice") or "Puck"),
                    "language_code": str(cm.get("language_code") or "zh-CN"),
                    "style_instruction": str(cm.get("style_instruction") or default_style),
                    "text": d_vo,
                }
            )
        if l_vo:
            cid = f"{sid}_B"
            cm = cue_meta_by_id.get(cid) or {}
            lang = str(cm.get("language_code") or _detect_lang_fallback(l_vo, sh.get("luxury_vo_lang")))
            default_style = (
                f"终极落版庄严男低音({lang})：极度低沉如钟鸣，缓慢庄严一字一顿干声"
                if is_endcard
                else f"顶奢史诗男低音({lang})：低沉浑厚慢25%，庄重不笑场干声"
            )
            expected_cues.append(
                {
                    "cue_id": cid,
                    "track": "B_LUXURY",
                    "voice": str(cm.get("recommended_gemini_voice") or "Orus"),
                    "alt_voice": str(cm.get("alternate_voice") or "Fenrir"),
                    "language_code": lang,
                    "style_instruction": str(cm.get("style_instruction") or default_style),
                    "text": l_vo,
                }
            )

    new_vo_dir = project_dir / "redub_kit" / "new_vo"
    vo_raw_dir = project_dir / "assets" / "vo_raw"
    # Aligned with sync-timeline: redub_kit/new_vo/ ALWAYS checked BEFORE assets/vo_raw/!
    search_dirs = [new_vo_dir, vo_raw_dir]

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
    else:
        mapped_cids = {cid for cids in batch_map.values() for cid in cids}
        extra_cids = [c["cue_id"] for c in expected_cues if c["cue_id"] not in mapped_cids]
        if extra_cids:
            batch_map["B_extra"] = extra_cids

    # Optional --asr probe (graceful WARN skip if no readable >10MB GGML model)
    use_asr = bool(getattr(args, "asr", False))
    asr_status = "disabled"
    whisper_bin: Optional[str] = None
    asr_model: Optional[Path] = None
    if use_asr:
        whisper_bin, asr_model = _discover_ggml_asr_model(project_dir, getattr(args, "asr_model", None))
        if whisper_bin and asr_model:
            asr_status = f"enabled({asr_model.name})"
        else:
            asr_status = "skipped_no_model"
            print(
                "⚠️ WARN [audit-wavs --asr]: 未找到沙盒可读的 >10MB GGML .bin 模型或 whisper-cli，已跳过离线 ASR 核验（不阻塞主流程）。",
                file=sys.stderr,
            )

    cue_by_id = {c["cue_id"]: c for c in expected_cues}
    bad_by_batch: Dict[str, List[Tuple[Dict[str, Any], str]]] = {}
    warnings_list: List[str] = []
    seen_cids: Set[str] = set()
    ok_count = 0
    total_dur = 0.0

    for bid, cids in batch_map.items():
        for cid in cids:
            if cid in seen_cids:
                continue
            cue = cue_by_id.get(cid)
            if not cue:
                continue
            seen_cids.add(cid)

            cand = _find_audio_file_for_cue(search_dirs, cid)
            if cand is None:
                bad_by_batch.setdefault(bid, []).append((cue, "missing"))
                continue

            if cand.suffix.lower() == ".wav":
                try:
                    qa = _analyze_wav_pcm_stdlib(cand, cue["text"])
                except (wave.Error, EOFError, OSError) as exc:
                    bad_by_batch.setdefault(bid, []).append((cue, f"corrupt({str(exc)[:40]})"))
                    continue
                if not qa["ok"]:
                    bad_by_batch.setdefault(bid, []).append((cue, qa["reason"]))
                    continue
                ok_count += 1
                total_dur += float(qa["dur"])
                for w_msg in qa.get("warnings") or []:
                    warnings_list.append(f"{cid}:{w_msg}")
            else:
                # Non-WAV audio (mp3/m4a/aiff/aac/flac/ogg) probed via ffprobe
                rc_fp, out_fp, err_fp = _run_quick(
                    [FFPROBE_BIN, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(cand)],
                    timeout=10.0,
                )
                try:
                    dur_val = float(out_fp.strip()) if rc_fp == 0 and out_fp.strip() else 0.0
                except ValueError:
                    dur_val = 0.0
                if rc_fp != 0 or dur_val < 0.15:
                    bad_by_batch.setdefault(bid, []).append((cue, f"invalid_audio({cand.suffix}, dur={dur_val:.2f}s, {err_fp[:40]})"))
                    continue
                cjk_n = len(re.findall(r"[\u4e00-\u9fff]", cue["text"]))
                if cjk_n >= 4:
                    rate = cjk_n / max(0.05, dur_val)
                    if rate > 12.0 or rate < 0.5:
                        bad_by_batch.setdefault(bid, []).append((cue, f"extreme_speech_rate({rate:.1f}字/s)"))
                        continue
                    if rate < 2.0 or rate > 7.5:
                        warnings_list.append(f"{cid}:speech_rate({rate:.1f}字/s)")
                ok_count += 1
                total_dur += dur_val

            if whisper_bin and asr_model:
                asr_warn = _run_whisper_asr_check(whisper_bin, asr_model, cand, cue["text"])
                if asr_warn:
                    warnings_list.append(f"{cid}:{asr_warn}")

    docs_dir = project_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    followup_files: List[str] = []
    for bid in batch_map:
        fu_path = docs_dir / f"followup_missing_vo_{bid}.md"
        bad_items = bad_by_batch.get(bid)
        if not bad_items:
            fu_path.unlink(missing_ok=True)
            continue
        batch_texts = [c["text"] for c, _ in bad_items]
        batch_prons = _collect_batch_polyphones(spec, batch_texts)
        batch_sandhi = detect_sandhi_candidates("\n".join(batch_texts))

        lines = [
            f"# 补录缺失/不合格配音 WAV（VO `{bid}`，共 {len(bad_items)} 句）",
            "",
            f"- 输出目录：`{new_vo_dir}`（纯净 24k/48kHz PCM WAV 干声，严禁 BGM/重混响/F0 频谱分析，严禁重录已合格文件）。",
            "- 选角锁定：A 轨 **`Charon`**（备 `Puck`）；B 轨 **`Orus`**（备 `Fenrir`）。",
        ]
        if batch_prons:
            lines.append("- 本批多音字强制校准：" + "；".join(f"`{t}`={r}" for t, r in batch_prons))
        if batch_sandhi:
            lines.append("- 本批连续三声变调提示：" + "、".join(f"`{s}`" for s in batch_sandhi))
        lines.extend(
            [
                "",
                "| 输出文件 | 轨道 / 音色 / 语种 | 原因 | 演绎要求 | 播读原文（一字不改） |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for cue, reason in bad_items:
            lines.append(
                f"| `{cue['cue_id']}.wav` | `{cue['track']}` / **{cue['voice']}** (`{cue['language_code']}`) | "
                f"`{reason}` | {cue['style_instruction']} | **{cue['text']}** |"
            )
        lines.extend(["", "全部补录 WAV 非空落盘后，最后一行仅输出：", "", "DONE"])
        fu_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        followup_files.append(str(fu_path))

    if "B_extra" not in bad_by_batch:
        (docs_dir / "followup_missing_vo_B_extra.md").unlink(missing_ok=True)

    passed = (len(bad_by_batch) == 0) and (ok_count == len(expected_cues) > 0)
    if getattr(args, "format", "compact") == "json":
        print(
            json.dumps(
                {
                    "passed": passed,
                    "ok_count": ok_count,
                    "expected_count": len(expected_cues),
                    "total_vo_sec": round(total_dur, 2),
                    "asr_status": asr_status,
                    "warnings": warnings_list,
                    "missing_by_batch": {k: [{c["cue_id"]: r} for c, r in v] for k, v in bad_by_batch.items()},
                    "followup_files": followup_files,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        warn_s = f" | WARN({len(warnings_list)})={','.join(warnings_list[:6])}" if warnings_list else ""
        if passed:
            print(f"{'⚠️' if warnings_list else '✅'} audit-wavs PASS | {ok_count}/{len(expected_cues)} valid (sum={total_dur:.2f}s){warn_s}")
        else:
            print(
                f"🔴 audit-wavs FAIL | {ok_count}/{len(expected_cues)} valid{warn_s} | "
                f"followup_files={','.join(Path(f).name for f in followup_files)} | "
                f"fix_hint: dispatch followup_missing_vo_*.md or fallback-repair resync-one-cue"
            )
    return 0 if passed else 2


def cmd_inspect_timeline(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    tl_path = project_dir / "timeline_25fps.json"
    if not tl_path.is_file():
        print(f"🔴 inspect-timeline FAIL: missing {tl_path} | fix_hint: run tvc_vo_timeline.py sync-timeline", file=sys.stderr)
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
# Subcommand 6: contact-sheet (G0 --mode anchors, G3 --mode frames 640x360 + .webp, --mode compare)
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


def _stitch_labeled_grid(
    images: List[Tuple[Path, str]],
    out_path: Path,
    cols: int,
    tile_w: int = 640,
    tile_h: int = 360,
    context_label: str = "contact-sheet",
) -> Tuple[bool, str]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cols = max(1, int(cols))
    rows = int(math.ceil(len(images) / cols))
    font_file = _find_system_font()
    fontsize = 24 if tile_w >= 600 else 18

    def _run_stitch(use_drawtext: bool) -> subprocess.CompletedProcess[str]:
        cmd: List[str] = [FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error"]
        for img, _ in images:
            cmd.extend(["-i", str(img)])
        filter_parts: List[str] = []
        concat_inputs: List[str] = []
        for idx, (_, raw_lbl) in enumerate(images):
            label = raw_lbl.replace("'", "").replace(":", "-").replace("\\", "")
            chain = (
                f"[{idx}:v]scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,"
                f"pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2:color=0x111111,setsar=1,format=yuv420p"
            )
            if use_drawtext and font_file:
                chain += (
                    f",drawtext=fontfile='{font_file}':text='{label}':x=10:y=10:"
                    f"fontsize={fontsize}:fontcolor=white:box=1:boxcolor=black@0.70:boxborderw=5"
                )
            chain += f"[v{idx}]"
            filter_parts.append(chain)
            concat_inputs.append(f"[v{idx}]")

        filter_parts.append(
            f"{''.join(concat_inputs)}concat=n={len(images)}:v=1:a=0,"
            f"tile={cols}x{rows}:padding=6:margin=10:color=0x0d0d0d[out]"
        )
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]", "-frames:v", "1", "-q:v", "2", "-update", "1", str(out_path)])
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    res = _run_stitch(use_drawtext=True)
    if res.returncode != 0:
        err1 = _truncate_stderr(res.stderr, 200)
        print(
            f"⚠️ WARN [{context_label}]: ffmpeg drawtext failed ({err1}); retrying WITHOUT text labels!",
            file=sys.stderr,
        )
        res = _run_stitch(use_drawtext=False)
    if res.returncode != 0 or not out_path.is_file():
        return False, _truncate_stderr(res.stderr, 300)
    return True, f"{cols}x{rows} ({tile_w}x{tile_h})"


def cmd_contact_sheet(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    mode = str(getattr(args, "mode", "frames") or "frames")
    labeled_images: List[Tuple[Path, str]] = []

    if mode == "anchors":
        anchors_dir = project_dir / "assets" / "anchors"
        if not anchors_dir.is_dir():
            print(f"🔴 contact-sheet FAIL: anchors directory not found: {anchors_dir} | fix_hint: run Wave 1 first", file=sys.stderr)
            return 2
        raw_anc = [
            p for p in anchors_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith(".")
        ]
        # Primary PROP / CHAR anchors first, then secondary anchors
        def _anc_sort(p: Path) -> Tuple[int, str]:
            u = p.stem.upper()
            if "PROP_01" in u:
                return (0, u)
            if "CHAR_01" in u:
                return (1, u)
            if "PROP" in u:
                return (2, u)
            return (3, u)
        raw_anc.sort(key=_anc_sort)
        labeled_images = [(p, p.stem) for p in raw_anc]
        if not labeled_images:
            print(f"🔴 contact-sheet FAIL: no anchor images found in {anchors_dir}", file=sys.stderr)
            return 2
        out_path = Path(args.out).resolve() if args.out else (project_dir / "docs" / "contact_sheet_G0.jpg")
        cols = int(args.cols) if args.cols is not None else min(2, len(labeled_images))
    elif mode == "compare":
        spec_path = find_spec_file(project_dir)
        anchors_dir = project_dir / "assets" / "anchors"
        frames_dir = project_dir / "assets" / "frames"
        if not spec_path or not anchors_dir.is_dir() or not frames_dir.is_dir():
            print(f"🔴 contact-sheet --mode compare FAIL: need spec.json, assets/anchors & assets/frames", file=sys.stderr)
            return 2
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        anc_files = {p.stem: p for p in anchors_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith(".")}
        for item in _expected_frames_from_spec(project_dir, spec):
            if not item["abs"].is_file() or not item.get("anchor_refs"):
                continue
            primary_ref = item["anchor_refs"][0]
            if primary_ref in anc_files:
                labeled_images.append((anc_files[primary_ref], f"ANC:{primary_ref}"))
                labeled_images.append((item["abs"], f"SHOT:{item['task_id']}"))
        if not labeled_images:
            print("🔴 contact-sheet --mode compare FAIL: no anchor/frame pairs found on disk", file=sys.stderr)
            return 2
        out_path = Path(args.out).resolve() if args.out else (project_dir / "docs" / "contact_sheet_compare.jpg")
        cols = int(args.cols) if args.cols is not None else 4
    else:
        frames_dir = project_dir / "assets" / "frames"
        if not frames_dir.is_dir():
            print(f"🔴 contact-sheet FAIL: frames directory not found: {frames_dir}", file=sys.stderr)
            return 2
        raw_images = sorted(
            [
                p for p in frames_dir.iterdir()
                if p.is_file()
                and re.match(r"^S\d+", p.name, flags=re.IGNORECASE)
                and p.suffix.lower() in IMAGE_EXTS
            ],
            key=_natural_shot_key,
        )
        # Deduplicate S<N>_bg when S<N> also exists
        stems_present = {p.stem.lower() for p in raw_images}
        for p in raw_images:
            low_stem = p.stem.lower()
            if low_stem.endswith("_bg") and low_stem[:-3] in stems_present:
                continue
            labeled_images.append((p, p.stem))
        if not labeled_images:
            print(f"🔴 contact-sheet FAIL: no S*.jpg/png/webp frames found in {frames_dir}", file=sys.stderr)
            return 2
        out_path = Path(args.out).resolve() if args.out else (project_dir / "docs" / "contact_sheet_G3.jpg")
        cols = int(args.cols) if args.cols is not None else 6

    ok, detail = _stitch_labeled_grid(labeled_images, out_path, cols=cols, tile_w=640, tile_h=360, context_label=f"contact-sheet:{mode}")
    if not ok:
        print(f"🔴 contact-sheet FAIL: ffmpeg failed ({detail}) | fix_hint: check source images with check-frames", file=sys.stderr)
        return 2

    print(f"✅ Contact sheet ({mode}) stitched ({len(labeled_images)} frames, {detail} grid) -> {out_path}")
    return 0


# ---------------------------------------------------------------------------
# NEW Subcommand: qa-extract-frames (8-Frame Real Rendered MP4 Sheet -> G4)
# ---------------------------------------------------------------------------
def _select_8_qa_timestamps(mp4_dur: float, timeline: Optional[Dict[str, Any]]) -> List[Tuple[float, str]]:
    """Select 8 meaningful real timestamps (S01, Track A, Track B, transition, macro/MC, true endcard midpoint)."""
    dur = max(0.2, float(mp4_dur))
    clamp = lambda t: round(max(0.04, min(dur - 0.08, float(t))), 3)

    slots: List[Tuple[float, str]] = []
    used_times: List[float] = []

    def _add_slot(t: float, label: str, min_gap: float = 0.25) -> None:
        tc = clamp(t)
        if any(abs(tc - u) < min_gap for u in used_times) and dur > 4.0:
            return
        used_times.append(tc)
        slots.append((tc, label))

    events = (timeline or {}).get("events") or []
    shots = [e for e in events if e.get("event_type") == "shot"]
    shutters = [e for e in events if e.get("event_type") == "shutter"]

    if shots:
        # 1. S01 cold open midpoint
        s01 = shots[0]
        _add_slot((float(s01.get("start_sec", 0.0)) + float(s01.get("end_sec", 2.0))) / 2.0, f"1.{s01.get('shot_id', 'S01')}_OPEN")

        # 2. Early Track A subtitle frame (non-S01)
        a_shots = [s for s in shots[1:-1] if s.get("director_subtitles") or s.get("director_vo")]
        if a_shots:
            sa = a_shots[0]
            subs = sa.get("director_subtitles") or []
            t_a = float(sa["start_sec"]) + (float(subs[0]["offset_start_sec"]) + float(subs[0]["offset_end_sec"])) / 2.0 if subs else (float(sa["start_sec"]) + float(sa["end_sec"])) / 2.0
            _add_slot(t_a, f"2.{sa['shot_id']}_TRK_A")

        # 3. Early Track B luxury card frame
        b_shots = [s for s in shots[:-1] if s.get("luxury_card_cue") or s.get("luxury_card")]
        if b_shots:
            sb = b_shots[0]
            lc = sb.get("luxury_card_cue") or {}
            t_b = float(sb["start_sec"]) + (float(lc.get("offset_start_sec", 0.3)) + float(lc.get("offset_end_sec", float(sb["duration_sec"]) - 0.1))) / 2.0
            _add_slot(t_b, f"3.{sb['shot_id']}_TRK_B")

        # 4. First optical transition / shutter frame
        if shutters:
            sh0 = shutters[0]
            _add_slot((float(sh0["start_sec"]) + float(sh0["end_sec"])) / 2.0, f"4.{sh0.get('shutter_id', 'T1')}_TRANS")

        # 5. Mid-film Track A subtitle frame
        if len(a_shots) >= 2:
            sa2 = a_shots[len(a_shots) // 2]
            subs = sa2.get("director_subtitles") or []
            t_a2 = float(sa2["start_sec"]) + (float(subs[0]["offset_start_sec"]) + float(subs[0]["offset_end_sec"])) / 2.0 if subs else (float(sa2["start_sec"]) + float(sa2["end_sec"])) / 2.0
            _add_slot(t_a2, f"5.{sa2['shot_id']}_MID_A")

        # 6. High-risk macro / close-up / match-cut frame
        risk_shots = [
            s for s in shots[1:-1]
            if s.get("end_image_rel") or re.search(r"macro|ecu|close|微距|特写", str(s.get("shot_scale") or ""), re.IGNORECASE)
        ]
        if risk_shots:
            sr = risk_shots[len(risk_shots) // 2]
            _add_slot((float(sr["start_sec"]) + float(sr["end_sec"])) / 2.0, f"6.{sr['shot_id']}_MACRO")

        # 7. Late Track B luxury card frame
        if len(b_shots) >= 2:
            sb2 = b_shots[-1]
            lc = sb2.get("luxury_card_cue") or {}
            t_b2 = float(sb2["start_sec"]) + (float(lc.get("offset_start_sec", 0.3)) + float(lc.get("offset_end_sec", float(sb2["duration_sec"]) - 0.1))) / 2.0
            _add_slot(t_b2, f"7.{sb2['shot_id']}_LATE_B")

        # 8. True endcard midpoint frame
        end_s = shots[-1]
        _add_slot((float(end_s["start_sec"]) + float(end_s["end_sec"])) / 2.0, f"8.{end_s.get('shot_id', 'END')}_ENDCARD", min_gap=0.05)

    # Pad to exactly 8 frames evenly across MP4 duration if timeline was missing or sparse
    if len(slots) < 8:
        needed = 8 - len(slots)
        for i in range(needed):
            frac = (i + 0.5) / float(needed)
            t = clamp(frac * dur)
            slots.append((t, f"F{len(slots)+1}_{t:.1f}s"))

    slots = slots[:8]
    slots.sort(key=lambda x: x[0])
    return slots


def _extract_qa_render_sheet(
    project_dir: Path,
    mp4_path: Path,
    timeline: Optional[Dict[str, Any]] = None,
    out_path: Optional[Path] = None,
) -> Tuple[bool, Path, List[Dict[str, Any]], str]:
    out_file = out_path or (project_dir / "docs" / "qa_render_G4_sheet.jpg")
    mp4_info = _probe_media(mp4_path)
    mp4_dur = float(mp4_info.get("duration_sec") or 0.0)
    if mp4_dur <= 0.05:
        return False, out_file, [], "invalid MP4 duration <= 0.05s"

    slots = _select_8_qa_timestamps(mp4_dur, timeline)
    extracted: List[Tuple[Path, str]] = []
    meta: List[Dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="tvc_qa_g4_") as td:
        tdir = Path(td)

        def _grab(idx_slot: Tuple[int, Tuple[float, str]]) -> Tuple[int, Optional[Path], str, float, str]:
            idx, (ts, lbl) = idx_slot
            jpg = tdir / f"f{idx:02d}.jpg"
            rc, _, err = _run_quick(
                [
                    FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", f"{ts:.3f}", "-i", str(mp4_path),
                    "-frames:v", "1", "-q:v", "2", "-update", "1", str(jpg),
                ],
                timeout=20.0,
            )
            if rc != 0 or not jpg.is_file() or jpg.stat().st_size < 1000:
                return (idx, None, lbl, ts, err or "empty_frame")
            return (idx, jpg, lbl, ts, "ok")

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            results = sorted(ex.map(_grab, enumerate(slots, start=1)), key=lambda r: r[0])

        for idx, jpg, lbl, ts, status in results:
            meta.append({"index": idx, "time_sec": ts, "label": lbl, "status": status})
            if jpg is not None:
                extracted.append((jpg, f"{lbl} @{ts:.2f}s"))

        if not extracted:
            return False, out_file, meta, "failed to extract any frames from MP4"

        ok, detail = _stitch_labeled_grid(extracted, out_file, cols=4, tile_w=640, tile_h=360, context_label="qa-extract-frames")
        if not ok:
            return False, out_file, meta, detail

    return True, out_file, meta, f"{len(extracted)}/8 frames stitched -> {out_file.name}"


def cmd_qa_extract_frames(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).resolve()
    mp4_path = _find_final_mp4(project_dir, args.mp4)
    if not mp4_path or not mp4_path.is_file():
        print(
            f"🔴 qa-extract-frames FAIL: no final MP4 found in {project_dir} | fix_hint: render video or pass --mp4",
            file=sys.stderr,
        )
        return 2
    tl_path = Path(args.timeline).resolve() if args.timeline else (project_dir / "timeline_25fps.json")
    timeline = json.loads(tl_path.read_text(encoding="utf-8")) if tl_path.is_file() else None
    out_path = Path(args.out).resolve() if args.out else (project_dir / "docs" / "qa_render_G4_sheet.jpg")

    ok, out_file, meta, msg = _extract_qa_render_sheet(project_dir, mp4_path, timeline, out_path)
    if getattr(args, "format", "compact") == "json":
        print(json.dumps({"ok": ok, "mp4": str(mp4_path), "sheet": str(out_file), "frames": meta, "detail": msg}, ensure_ascii=False, indent=2))
    else:
        print(f"{'✅' if ok else '🔴'} qa-extract-frames | {msg}")
    return 0 if ok else 2


# ---------------------------------------------------------------------------
# NEW Subcommand: spec-patch (Targeted Partial Read & Atomic Patch on spec.json)
# ---------------------------------------------------------------------------
def _parse_field_tokens(field_path: str) -> List[Any]:
    tokens: List[Any] = []
    for part in field_path.split("."):
        part = part.strip()
        if not part:
            continue
        for m in re.finditer(r"([^\[\]]+)|\[(\d+)\]", part):
            if m.group(1) is not None:
                tokens.append(m.group(1))
            else:
                tokens.append(int(m.group(2)))
    return tokens


def _get_by_path(obj: Any, tokens: List[Any]) -> Any:
    cur = obj
    for tok in tokens:
        if isinstance(tok, int):
            if not isinstance(cur, list) or tok >= len(cur):
                raise KeyError(f"list index [{tok}] out of range")
            cur = cur[tok]
        else:
            if not isinstance(cur, dict) or tok not in cur:
                raise KeyError(f"key '{tok}' not found")
            cur = cur[tok]
    return cur


def _set_by_path(obj: Any, tokens: List[Any], value: Any) -> Any:
    if not tokens:
        raise ValueError("empty field path")
    cur = obj
    for i, tok in enumerate(tokens[:-1]):
        nxt = tokens[i + 1]
        if isinstance(tok, int):
            if not isinstance(cur, list) or tok >= len(cur):
                raise KeyError(f"list index [{tok}] out of range")
            cur = cur[tok]
        else:
            if not isinstance(cur, dict):
                raise KeyError(f"cannot traverse key '{tok}' on {type(cur).__name__}")
            if tok not in cur or cur[tok] is None:
                cur[tok] = [] if isinstance(nxt, int) else {}
            cur = cur[tok]
    last = tokens[-1]
    old_val = None
    if isinstance(last, int):
        if not isinstance(cur, list) or last >= len(cur):
            raise KeyError(f"list index [{last}] out of range")
        old_val = cur[last]
        cur[last] = value
    else:
        if not isinstance(cur, dict):
            raise KeyError(f"cannot set key '{last}' on {type(cur).__name__}")
        old_val = cur.get(last)
        cur[last] = value
    return old_val


def _locate_shot_in_spec(spec: Dict[str, Any], shot_id: str) -> Optional[Dict[str, Any]]:
    sections: List[Dict[str, Any]] = []
    if isinstance(spec.get("cold_open"), dict):
        sections.append(spec["cold_open"])
    sections.extend(a for a in (spec.get("acts") or []) if isinstance(a, dict))
    for sec in sections:
        for sh in sec.get("shots") or []:
            if isinstance(sh, dict) and str(sh.get("shot_id") or "") == shot_id:
                return sh
    return None


def cmd_spec_patch(args: argparse.Namespace) -> int:
    if args.spec:
        spec_path = Path(args.spec).resolve()
    elif args.project_dir:
        found = find_spec_file(Path(args.project_dir).resolve())
        if not found:
            print(f"🔴 spec-patch FAIL: no *spec*.json in {args.project_dir}", file=sys.stderr)
            return 2
        spec_path = found.resolve()
    else:
        print("🔴 spec-patch FAIL: provide --spec or --project-dir", file=sys.stderr)
        return 2

    if not spec_path.is_file():
        print(f"🔴 spec-patch FAIL: spec file not found: {spec_path}", file=sys.stderr)
        return 2

    is_write = (args.set is not None) or (args.set_json is not None) or (args.patch is not None)

    def _run_op() -> Tuple[int, Dict[str, Any]]:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        root_target: Any = spec
        scope_lbl = "root"
        if args.shot:
            sh = _locate_shot_in_spec(spec, args.shot.strip())
            if sh is None:
                return 2, {"error": f"shot '{args.shot}' not found in {spec_path.name}"}
            root_target = sh
            scope_lbl = f"shot:{args.shot.strip()}"

        if not is_write:
            if args.field:
                tokens = _parse_field_tokens(args.field)
                val = _get_by_path(root_target, tokens)
                return 0, {"mode": "read", "scope": scope_lbl, "field": args.field, "value": val}
            return 0, {"mode": "read", "scope": scope_lbl, "value": root_target}

        changes: List[Dict[str, Any]] = []
        if args.patch is not None:
            patch_obj = json.loads(args.patch)
            if not isinstance(patch_obj, dict):
                return 2, {"error": "--patch must be a JSON object mapping field_path -> value"}
            for k, v in patch_obj.items():
                tokens = _parse_field_tokens(str(k))
                old = _set_by_path(root_target, tokens, v)
                changes.append({"field": str(k), "old": old, "new": v})
        else:
            if not args.field:
                return 2, {"error": "--field is required when using --set or --set-json"}
            new_val = json.loads(args.set_json) if args.set_json is not None else args.set
            tokens = _parse_field_tokens(args.field)
            old = _set_by_path(root_target, tokens, new_val)
            changes.append({"field": args.field, "old": old, "new": new_val})

        _atomic_write_json(spec_path, spec)
        return 0, {"mode": "write", "spec": str(spec_path), "scope": scope_lbl, "changes": changes}

    if is_write:
        with _file_lock(spec_path):
            rc, payload = _run_op()
    else:
        rc, payload = _run_op()

    if rc != 0:
        print(f"🔴 spec-patch FAIL: {payload.get('error')} | fix_hint: verify --shot / --field path", file=sys.stderr)
        return rc

    if getattr(args, "format", "compact") == "json" or not is_write:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        ch_s = ", ".join(c["field"] for c in payload["changes"])
        print(f"✅ spec-patch | {spec_path.name} ({payload['scope']}) updated: {ch_s}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 7 & 8: verify-all & finalize (Aligned +3.0s Gate, G4 8-Frame Sheet, Stray-Script Scan)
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


def _find_final_mp4(project_dir: Path, explicit_mp4: Optional[str], spec: Optional[Dict[str, Any]] = None) -> Optional[Path]:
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
    if spec:
        outer = str((spec.get("titles") or {}).get("outer_title") or "")
        if outer:
            c_date, c_stem = canonical_output_stem(project_dir, outer)
            exact = project_dir / f"{c_date}-{c_stem}.mp4"
            if exact.is_file():
                return exact
    dated = [p for p in mp4s if re.match(r"^20\d{2}-\d{2}-\d{2}-", p.name)]
    pool = dated if dated else mp4s
    return max(pool, key=lambda p: p.stat().st_mtime)


def _probe_media(mp4_path: Path) -> Dict[str, Any]:
    rc, out, err = _run_quick(
        [FFPROBE_BIN, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(mp4_path)],
        timeout=15.0,
    )
    if rc != 0:
        raise RuntimeError(f"ffprobe failed on {mp4_path.name}: {_truncate_stderr(err, 250)}")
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
    """Extract endcard QA frame (-update 1) & check it is not a solid black frame (mean luma >= 6)."""
    endcard_out.parent.mkdir(parents=True, exist_ok=True)
    rc_ex, _, err_ex = _run_quick(
        [
            FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{seek_t:.3f}", "-i", str(mp4_path),
            "-frames:v", "1", "-q:v", "2", "-update", "1", str(endcard_out),
        ],
        timeout=20.0,
    )
    if rc_ex != 0 or not endcard_out.is_file() or endcard_out.stat().st_size <= 5000:
        return False, f"FAILED: {_truncate_stderr(err_ex, 160)}", False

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
    """Check 16:9 and 4:3 Bilibili covers exist with valid aspect ratios & non-empty headers."""
    cands = [
        p for p in project_dir.iterdir()
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png") and not p.name.startswith(".")
    ]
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
    ok = (
        w16 >= 1280 and h16 >= 720 and abs((w16 / max(1, h16)) - 16 / 9) <= 0.08
        and w43 >= 960 and h43 >= 720 and abs((w43 / max(1, h43)) - 4 / 3) <= 0.08
    )
    return ok, f"16:9={w16}x{h16} ({c16.name}), 4:3={w43}x{h43} ({c43.name})"


def _scan_stray_scripts(project_dir: Path) -> List[str]:
    """Scan project_dir for leftover ad-hoc wild .py / .sh scripts (0 LOC stray-script gate)."""
    stray: List[str] = []
    if not project_dir.is_dir():
        return stray
    for p in sorted(project_dir.iterdir()):
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in (".py", ".sh"):
            stray.append(p.name)
    scripts_sub = project_dir / "scripts"
    if scripts_sub.is_dir():
        for p in sorted(scripts_sub.iterdir()):
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in (".py", ".sh"):
                stray.append(f"scripts/{p.name}")
    return stray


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
    final_mp4 = _find_final_mp4(project_dir, mp4_arg, spec=spec)
    endcard_out = Path(endcard_arg).resolve() if endcard_arg else (project_dir / "docs" / "qa_endcard_frame.jpg")

    checks: List[Dict[str, Any]] = []
    mp4_info: Optional[Dict[str, Any]] = None
    lufs = tp = lra = None
    ex_ok = False
    ex_msg = "Skipped (no valid MP4)"
    non_black = False

    if final_mp4 is None:
        checks.append({"name": "Final MP4 Exists", "pass": False, "measured": "MISSING", "threshold": "Top-level *.mp4 present", "fix_hint": "run tvc_compile_renderer.py render-all"})
        checks.append({"name": "Video Resolution & FPS", "pass": False, "measured": "N/A", "threshold": "1920x1080 @ 25fps", "fix_hint": "run tvc_compile_renderer.py render-all"})
        checks.append({"name": "Duration Gate", "pass": False, "measured": "N/A", "threshold": f"[{min_dur:.1f}s, {max_dur + WARN_EXCESS_SEC:.1f}s]", "fix_hint": "run tvc_vo_timeline.py sync-timeline"})
        checks.append({"name": "MP4 vs Timeline Delta", "pass": False, "measured": "N/A", "threshold": "<= 0.25s", "fix_hint": "re-render MP4 from latest timeline_25fps.json"})
    else:
        try:
            mp4_info = _probe_media(final_mp4)
            # Use true endcard midpoint from timeline when available; fall back to dur - 2.5s
            seek_t = max(0.0, mp4_info["duration_sec"] - 2.5)
            if timeline and isinstance(timeline.get("events"), list):
                shots_tl = [ev for ev in timeline["events"] if ev.get("event_type") == "shot"]
                if shots_tl:
                    last_sh = shots_tl[-1]
                    mid_end = (float(last_sh.get("start_sec") or 0.0) + float(last_sh.get("end_sec") or mp4_info["duration_sec"])) / 2.0
                    if 0.0 < mid_end < mp4_info["duration_sec"]:
                        seek_t = mid_end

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
                "fix_hint": "run tvc_compile_renderer.py render-all",
            })
            # Duration Gate unified with sync-timeline: [min_dur, max_dur + 3.0s] (WARN in (max_dur, max_dur + 3.0s])
            dur = mp4_info["duration_sec"]
            dur_ok = min_dur <= dur <= (max_dur + WARN_EXCESS_SEC)
            dur_warn = (max_dur < dur <= max_dur + WARN_EXCESS_SEC)
            dur_measured = f"{dur:.3f}s" + (f" [WARN +{dur - max_dur:.2f}s <= +{WARN_EXCESS_SEC:.1f}s]" if dur_warn else "")
            checks.append({
                "name": "Duration Gate",
                "pass": dur_ok,
                "warn": dur_warn,
                "measured": dur_measured,
                "threshold": f"[{min_dur:.1f}s, {max_dur:.1f}s (+{WARN_EXCESS_SEC:.1f}s WARN)]",
                "fix_hint": "trim VO scripts and re-run tvc_vo_timeline.py sync-timeline",
            })
            if timeline and timeline.get("total_duration_sec"):
                tl_dur = float(timeline["total_duration_sec"])
                delta = abs(dur - tl_dur)
                checks.append({
                    "name": "MP4 vs Timeline Delta",
                    "pass": delta <= 0.25,
                    "measured": f"Δ={delta:.3f}s (mp4={dur:.2f}s vs tl={tl_dur:.2f}s)",
                    "threshold": "<= 0.25s",
                    "fix_hint": "re-render MP4 via tvc_compile_renderer.py render-all",
                })
        except Exception as exc:
            checks.append({"name": "Final MP4 Probe", "pass": False, "measured": _truncate_stderr(str(exc), 200), "threshold": "Valid MP4", "fix_hint": "re-render MP4"})

    # ASL <= 6.0s
    if timeline and isinstance(timeline.get("events"), list):
        shots = [ev for ev in timeline["events"] if ev.get("event_type") == "shot"]
        if shots:
            asl = sum(float(s.get("duration_sec") or 0.0) for s in shots) / len(shots)
            checks.append({"name": "Average Shot Length (ASL)", "pass": asl <= 6.0, "measured": f"{asl:.2f}s ({len(shots)} shots)", "threshold": "<= 6.00s", "fix_hint": "shorten long shots in spec.json"})
        else:
            checks.append({"name": "Average Shot Length (ASL)", "pass": False, "measured": "0 shots", "threshold": "<= 6.00s", "fix_hint": "rebuild timeline_25fps.json"})
    else:
        checks.append({"name": "Average Shot Length (ASL)", "pass": False, "measured": "timeline_25fps.json missing", "threshold": "<= 6.00s", "fix_hint": "run tvc_vo_timeline.py sync-timeline"})

    # EBU R128
    if lufs is not None or tp is not None:
        checks.append({
            "name": "EBU R128 Integrated Loudness",
            "pass": lufs is not None and (-14.6 <= lufs <= -13.4),
            "measured": f"{lufs:.1f} LUFS (LRA={lra if lra is not None else 'N/A'} LU)" if lufs is not None else "PARSE_ERROR",
            "threshold": "-14.0 ± 0.6 LUFS",
            "fix_hint": "re-run tvc_audio_master.py",
        })
        checks.append({
            "name": "EBU R128 True Peak",
            "pass": tp is not None and (tp <= -1.0),
            "measured": f"{tp:.1f} dBTP" if tp is not None else "PARSE_ERROR",
            "threshold": "<= -1.0 dBTP",
            "fix_hint": "re-run tvc_audio_master.py",
        })
    else:
        checks.append({"name": "EBU R128 Integrated Loudness", "pass": False, "measured": "No audio stream", "threshold": "-14.0 ± 0.6 LUFS", "fix_hint": "run tvc_audio_master.py & mux"})
        checks.append({"name": "EBU R128 True Peak", "pass": False, "measured": "No audio stream", "threshold": "<= -1.0 dBTP", "fix_hint": "run tvc_audio_master.py & mux"})

    # Dual-Track SRT Non-Empty & 0ms Overlap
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
        checks.append({"name": "Dual-Track SRT Non-Empty & 0ms", "pass": srt_ok, "measured": msg, "threshold": "A>0, B>0 & 0ms overlap", "fix_hint": "re-run tvc_vo_timeline.py sync-timeline"})
    else:
        missing = [p.name for p in (srt_a, srt_b) if not p.is_file()]
        checks.append({"name": "Dual-Track SRT Non-Empty & 0ms", "pass": False, "measured": f"Missing: {', '.join(missing)}", "threshold": "Both SRTs non-empty & 0ms overlap", "fix_hint": "run tvc_vo_timeline.py sync-timeline"})

    # Endcard QA Frame Extract + Non-Black Check
    checks.append({
        "name": "Endcard Frame & Non-Black",
        "pass": ex_ok and non_black,
        "measured": ex_msg + ("" if non_black or not ex_ok else " [BLACK FRAME]"),
        "threshold": "Valid JPEG >5KiB & YAVG>=6",
        "fix_hint": "check endcard plate assets/frames/S*_bg.jpg and re-render",
    })

    # Dual Covers (16:9 + 4:3)
    cov_ok, cov_msg = _check_dual_covers(project_dir)
    checks.append({"name": "Dual Covers (16:9 & 4:3)", "pass": cov_ok, "measured": cov_msg, "threshold": "16:9 & 4:3 valid JPEGs", "fix_hint": "run tvc_compile_renderer.py render-covers"})

    if include_packaging:
        draft_ok = any(p.is_file() and p.stat().st_size > 100 for p in project_dir.glob("*剪映草稿*/draft_content.json")) or any(
            p.is_file() and p.stat().st_size > 100 for p in project_dir.glob("**/draft_content.json")
        )
        copy_ok = any(p.is_file() and p.stat().st_size > 200 for p in project_dir.glob("*B站发布文案*.md"))
        checks.append({"name": "JianYing Draft Export", "pass": draft_ok, "measured": "draft_content.json present" if draft_ok else "MISSING", "threshold": "draft_content.json exists", "fix_hint": "run tvc_jianying_exporter.py"})
        checks.append({"name": "Bilibili Release Copy", "pass": copy_ok, "measured": "*-B站发布文案.md present" if copy_ok else "MISSING", "threshold": "Non-empty release copy", "fix_hint": "run tvc_jianying_exporter.py"})

        stray = _scan_stray_scripts(project_dir)
        checks.append({
            "name": "Zero Wild Stray Scripts",
            "pass": len(stray) == 0,
            "measured": "0 stray scripts" if not stray else f"Found {len(stray)}: {', '.join(stray[:6])}",
            "threshold": "0 leftover .py/.sh in project_dir",
            "fix_hint": "remove temporary scripts from project_dir",
        })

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
    qa_sheet: Optional[Path] = None,
) -> None:
    report_path = project_dir / "docs" / "qa_verify_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_payload = {
        "schema_version": "2.1",
        "verified_at": _now_iso(),
        "project_dir": str(project_dir),
        "final_mp4": str(final_mp4) if final_mp4 else None,
        "endcard_qa_frame": str(endcard_out) if endcard_out.is_file() else None,
        "qa_render_G4_sheet": str(qa_sheet) if (qa_sheet and qa_sheet.is_file()) else None,
        "duration_bounds_sec": {"min": bounds[0], "max": bounds[1], "warn_excess_sec": WARN_EXCESS_SEC},
        "all_pass": all_pass,
        "checks": checks,
    }
    _atomic_write_json(report_path, report_payload)

    if fmt == "json":
        print(json.dumps(report_payload, ensure_ascii=False, indent=2))
        return
    if fmt == "compact":
        passed_n = sum(1 for c in checks if c["pass"])
        warns = [f"{c['name']}={c['measured']}" for c in checks if c.get("warn")]
        sheet_s = f" | g4_sheet={qa_sheet.name}" if (qa_sheet and qa_sheet.is_file()) else ""
        if all_pass:
            warn_s = f" | WARN: {'; '.join(warns)}" if warns else ""
            print(f"{'⚠️' if warns else '✅'} {title} PASS ({passed_n}/{len(checks)}) | mp4={final_mp4.name if final_mp4 else 'N/A'} | endcard={endcard_out.name}{sheet_s}{warn_s}")
        else:
            fails = [
                f"{c['name']}={c['measured']}" + (f" [fix:{c['fix_hint']}]" if c.get("fix_hint") else "")
                for c in checks if not c["pass"]
            ]
            print(f"🔴 {title} FAIL ({passed_n}/{len(checks)}) | " + " ; ".join(fails))
        return

    print(f"\n=== Luxury Parody TVC v{VERSION} {title} ===")
    print(f"Project: {project_dir}")
    for c in checks:
        badge = "⚠️ WARN" if (c["pass"] and c.get("warn")) else ("🟢 PASS" if c["pass"] else "🔴 FAIL")
        print(f"  {badge} | {c['name']:<30} | {c['measured']} (target: {c['threshold']})")
    if qa_sheet and qa_sheet.is_file():
        print(f"  G4 8-Frame QA Sheet: {qa_sheet}")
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

    # Auto-generate G4 8-frame rendered QA contact sheet whenever final MP4 exists
    qa_sheet_path: Optional[Path] = None
    if final_mp4 and final_mp4.is_file():
        tl_path = Path(args.timeline).resolve() if args.timeline else (project_dir / "timeline_25fps.json")
        timeline = json.loads(tl_path.read_text(encoding="utf-8")) if tl_path.is_file() else None
        g4_ok, g4_out, _, g4_msg = _extract_qa_render_sheet(project_dir, final_mp4, timeline)
        if g4_ok:
            qa_sheet_path = g4_out
        else:
            print(f"⚠️ WARN [finalize]: qa-extract-frames skipped ({g4_msg})", file=sys.stderr)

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
        else:
            print("⚠️ WARN [finalize]: --update-registry requested but spec.json not found!", file=sys.stderr)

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
        qa_sheet=qa_sheet_path,
    )
    return 0 if all_pass else 2


# ---------------------------------------------------------------------------
# Main CLI Entrypoint
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tvc_ops.py",
        description=f"Luxury Parody TVC Studio v{VERSION} — Ops, Preflight, Registry Locks, Pure-Stdlib Audits, 3 Contact Sheets & Finalize QA CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_pre = sub.add_parser("preflight", help="Step 0 composite preflight (inputs + env + backends + registry, --reserve / --release-lock).")
    p_pre.add_argument("--project-dir", required=True, help="Target project directory.")
    p_pre.add_argument("--ref-dir", default=None, help="Optional reference project directory.")
    p_pre.add_argument("--topic", default=None, help="Target topic keyword.")
    p_pre.add_argument("--registry", default=None, help="Optional registry path override.")
    p_pre.add_argument("--health-file", default=DEFAULT_HEALTH_FILE, help="Backend health file path.")
    p_pre.add_argument("--write-env", action="store_true", help="Also write env_manifest.json into project-dir.")
    p_pre.add_argument("--reserve", action="store_true", help="Atomically reserve 4h TTL in_flight lock in series registry.")
    p_pre.add_argument("--release-lock", action="store_true", help="Release an active in_flight lock for --slug / project_dir.")
    p_pre.add_argument("--slug", default=None, help="Project slug for --reserve / --release-lock.")
    p_pre.add_argument("--archetype", default=None, help="Archetype to reserve.")
    p_pre.add_argument("--naming-algorithm", default=None, help="Naming algorithm to reserve.")
    p_pre.add_argument("--transition-preset", default=None, help="Transition preset to reserve.")
    p_pre.add_argument("--force-reserve", action="store_true", help="Force reservation even if recent-3/in_flight collides.")
    p_pre.add_argument("--format", choices=("compact", "json"), default="compact")
    p_pre.set_defaults(func=cmd_preflight)

    p_rl = sub.add_parser("release-lock", help="Release an active in_flight reservation lock in tvc_series_registry.json.")
    p_rl.add_argument("--project-dir", default=None, help="Project directory (for slug & registry discovery).")
    p_rl.add_argument("--slug", default=None, help="Project slug to unlock.")
    p_rl.add_argument("--registry", default=None, help="Optional registry path override.")
    p_rl.add_argument("--format", choices=("compact", "json"), default="compact")
    p_rl.set_defaults(func=cmd_release_lock)

    p_rs = sub.add_parser("registry-summary", help="Compact recent-N registry summary (Mode A / Step 0).")
    p_rs.add_argument("--project-dir", default=None, help="Directory for upward registry discovery.")
    p_rs.add_argument("--registry", default=None, help="Optional registry path override.")
    p_rs.add_argument("--last", type=int, default=3, help="Number of recent completed entries (default: 3).")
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

    p_vi = sub.add_parser("verify-inputs", help="Step 0 read-only path disambiguation + whitespace/typo hygiene.")
    p_vi.add_argument("--project-dir", required=True)
    p_vi.add_argument("--ref-dir", default=None)
    p_vi.add_argument("--topic", default=None)
    p_vi.add_argument("--format", choices=("compact", "json"), default="compact")
    p_vi.set_defaults(func=cmd_verify_inputs)

    p_seed = sub.add_parser("seed-registry", help="Incrementally merge historical project folders into tvc_series_registry.json.")
    p_seed.add_argument("--scan-dir", required=True)
    p_seed.add_argument("--registry", default=None, help="Optional registry output path (auto-discovered if omitted).")
    p_seed.add_argument("--replace", action="store_true", help="Replace existing registry entries instead of incremental merge.")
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

    p_nf = sub.add_parser("normalize-frames", help="Parallel (6-worker) normalization of frames to WxH JPG.")
    p_nf.add_argument("--project-dir", required=True)
    p_nf.add_argument("--target", default="1920x1080")
    p_nf.set_defaults(func=cmd_normalize_frames)

    p_vw2 = sub.add_parser("verify-wave2", help="Verify Wave 2 frames (total_ok==expected, STALE_CHILD, unassigned followup).")
    p_vw2.add_argument("--project-dir", required=True)
    p_vw2.add_argument("--spec", default=None)
    p_vw2.add_argument("--min-width", type=int, default=1280)
    p_vw2.add_argument("--format", choices=("compact", "json"), default="compact")
    p_vw2.set_defaults(func=cmd_verify_wave2)

    p_aw = sub.add_parser("audit-wavs", help="Pure-Stdlib PCM RMS/clipping/speech-rate VO audit (+ optional --asr).")
    p_aw.add_argument("--project-dir", required=True)
    p_aw.add_argument("--spec", default=None)
    p_aw.add_argument("--asr", action="store_true", help="Enable optional CPU whisper-cli -ng check if readable >10MB GGML model exists.")
    p_aw.add_argument("--asr-model", default=None, help="Explicit path to >10MB GGML .bin model for --asr.")
    p_aw.add_argument("--format", choices=("compact", "json"), default="compact")
    p_aw.set_defaults(func=cmd_audit_wavs)

    p_it = sub.add_parser("inspect-timeline", help="Compact summary of timeline_25fps.json.")
    p_it.add_argument("--project-dir", required=True)
    p_it.add_argument("--format", choices=("compact", "json"), default="compact")
    p_it.set_defaults(func=cmd_inspect_timeline)

    p_cs = sub.add_parser("contact-sheet", help="Stitch G0 anchors (--mode anchors) or G3 frames (--mode frames, 640x360).")
    p_cs.add_argument("--project-dir", required=True)
    p_cs.add_argument("--mode", choices=("frames", "anchors", "compare"), default="frames")
    p_cs.add_argument("--out", default=None)
    p_cs.add_argument("--cols", type=int, default=None)
    p_cs.set_defaults(func=cmd_contact_sheet)

    p_qa8 = sub.add_parser("qa-extract-frames", help="Extract 8 real frames from final MP4 into docs/qa_render_G4_sheet.jpg.")
    p_qa8.add_argument("--project-dir", required=True)
    p_qa8.add_argument("--mp4", default=None)
    p_qa8.add_argument("--timeline", default=None)
    p_qa8.add_argument("--out", default=None)
    p_qa8.add_argument("--format", choices=("compact", "json"), default="compact")
    p_qa8.set_defaults(func=cmd_qa_extract_frames)

    p_sp = sub.add_parser("spec-patch", help="Targeted read/patch of spec.json by --shot and/or --field path.")
    p_sp.add_argument("--project-dir", default=None)
    p_sp.add_argument("--spec", default=None)
    p_sp.add_argument("--shot", default=None, help="Target shot_id (e.g. S12).")
    p_sp.add_argument("--field", default=None, help="Dot/bracket field path (e.g. director_vo or anchors.secondary_anchors[0].prompt_en).")
    p_sp.add_argument("--set", default=None, help="String value to assign to --field.")
    p_sp.add_argument("--set-json", default=None, help="JSON-encoded value to assign to --field (lists/bools/numbers/objects).")
    p_sp.add_argument("--patch", default=None, help="JSON object of {field_path: value} pairs to patch atomically.")
    p_sp.add_argument("--format", choices=("compact", "json"), default="compact")
    p_sp.set_defaults(func=cmd_spec_patch)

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

    p_fin = sub.add_parser("finalize", help="Composite Step 6 QA + G4 8-frame sheet + stray-script scan + packaging + registry commit.")
    p_fin.add_argument("--project-dir", required=True)
    p_fin.add_argument("--spec", default=None)
    p_fin.add_argument("--timeline", default=None)
    p_fin.add_argument("--mp4", default=None)
    p_fin.add_argument("--min-duration-sec", type=float, default=None)
    p_fin.add_argument("--max-duration-sec", type=float, default=None)
    p_fin.add_argument("--extract-endcard-frame", default=None)
    p_fin.add_argument("--skip-packaging", action="store_true", help="Skip JianYing draft, Bilibili copy & stray-script checks.")
    p_fin.add_argument("--update-registry", action="store_true", help="Auto-update series registry if ALL checks PASS.")
    p_fin.add_argument("--registry", default=None)
    p_fin.add_argument("--format", choices=("compact", "json", "verbose"), default="compact")
    p_fin.set_defaults(func=cmd_finalize)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        print(f"🔴 tvc_ops FAIL: {exc} | fix_hint: verify --project-dir / --spec / input paths", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"🔴 tvc_ops FAIL: invalid JSON ({exc}) | fix_hint: repair malformed JSON", file=sys.stderr)
        return 2
    except KeyError as exc:
        print(f"🔴 tvc_ops FAIL: missing key {exc} | fix_hint: verify field path", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"🔴 tvc_ops FAIL: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"🔴 tvc_ops FAIL: {type(exc).__name__}: {exc} | fix_hint: check command arguments and inputs", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
