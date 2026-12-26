#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.1.0 — Automated Regression Gate & /no-prose Hygiene Test Suite.

Run all 33 standalone unit tests:
  python3 -m unittest discover -s tests -p "test_*.py" -v

Run 8 historical real spec.json regression verification (non-destructive, outputs to /tmp):
  TVC_REAL_SPECS_DIR="/path/to/2026-12-22" python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import concurrent.futures
import copy
import datetime as dt
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import zlib
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_ROOT = REPO_ROOT / "skills" / "luxury-parody-tvc"
ENGINE_DIR = SKILL_ROOT / "engine"
SCRIPTS_DIR = SKILL_ROOT / "scripts"

if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import engine  # noqa: E402
import build_tvc_package as compiler  # noqa: E402
from engine import tvc_ops, tvc_visual_bundler, tvc_vo_timeline, tvc_compile_renderer, tvc_jianying_exporter  # noqa: E402


def _make_dummy_png(path: Path, width: int = 1920, height: int = 1080, rgb: bytes = b"\x20\x1c\x18") -> Path:
    """Create a valid minimal RGB PNG with exact (width, height) in pure stdlib (~2ms)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    row = b"\x00" + (rgb * width)
    raw = row * height

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, level=1)) + _chunk(b"IEND", b"")
    path.write_bytes(png)
    return path


def _make_dummy_wav(path: Path, dur_sec: float = 2.0, sr: int = 48000, ch: int = 2) -> Path:
    """Create a valid 48kHz 16-bit PCM WAV with low-level sine tone."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = max(1, int(round(dur_sec * sr)))
    # Simple repeating non-silent PCM sample pattern (~1kHz square/triangle)
    sample_val = 1200
    block = struct.pack("<hh", sample_val, sample_val) * 24 + struct.pack("<hh", -sample_val, -sample_val) * 24
    reps = (n_frames // 48) + 1
    pcm = (block * reps)[: n_frames * ch * 2]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)
    return path


class TestV2Regression(unittest.TestCase):
    def setUp(self) -> None:
        self.base_spec = compiler.build_self_test_spec()

    # ------------------------------------------------------------------
    # 1. MC-02: Triple Cliche False-Positive & True-Positive Tests
    # ------------------------------------------------------------------
    def test_01_mc02_negative_clause_and_cavernous_and_metadata_zero_false_positive(self) -> None:
        spec = copy.deepcopy(self.base_spec)
        spec["terroir_research"] = {
            "anti_cliche_blacklist": ["黑板岩", "料理镊", "虎口37°C", "粗野主义", "caviar", "Maison", "银发法国老主厨"]
        }
        spec["pronunciation_notes"] = ["非鱼子酱题材，严禁黑板岩与Maison"]
        spec["acts"][0]["shots"][0]["image_prompt_en"] += (
            " Inside a cavernous dim hall with vaulted arches. "
            "Strictly NO caviar eggs, NO black fish roe, NO black slate, NEVER Maison logos."
        )
        hits = engine.scan_positive_cliches(spec)
        self.assertEqual(hits, [], f"Expected 0 false-positive cliche hits, got: {hits}")

    def test_02_mc02_positive_cliche_and_lowercase_no_do_not_blind_scanner(self) -> None:
        spec = copy.deepcopy(self.base_spec)
        # Lowercase 'no' in English prose must NOT strip subsequent positive 'black caviar'!
        spec["acts"][0]["shots"][0]["image_prompt_en"] += " With no doubt, glossy black caviar pearls rest on an obsidian slate."
        hits = engine.scan_positive_cliches(spec)
        labels = {lbl for lbl, _ in hits}
        self.assertIn("鱼子酱/caviar", labels)
        self.assertIn("黑板岩/黑曜石盘", labels)

        # Positive standalone 'cavern' must still trigger while 'cavernous' did not
        spec2 = copy.deepcopy(self.base_spec)
        spec2["acts"][0]["shots"][0]["image_prompt_en"] += " Deep underground stone cavern dining table."
        hits2 = engine.scan_positive_cliches(spec2)
        self.assertIn("粗野主义/洞穴", {lbl for lbl, _ in hits2})

    # ------------------------------------------------------------------
    # 2. MC-01: Registry Auto-Discovery, ISO-8601 Sort & 4h TTL flock Lock
    # ------------------------------------------------------------------
    def test_03_mc01_registry_discovery_iso_sort_and_4h_ttl_in_flight_lock(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_reg_") as td:
            root = Path(td)
            reg_path = root / ".agents" / "tvc_series_registry.json"
            proj_a = root / "2026-12-23" / "proj_a"
            proj_a.mkdir(parents=True)

            # Upward discovery without personal paths
            reg_path.parent.mkdir(parents=True, exist_ok=True)
            now_utc = dt.datetime.now(dt.timezone.utc)
            expired_iso = (now_utc - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            reg_path.write_text(
                json.dumps(
                    {
                        "schema_version": "2.0",
                        "projects": [
                            {
                                "project_slug": "z_older",
                                "date": "2026-12-22",
                                "created_at": "2026-12-22T01:00:00Z",
                                "archetype": "western_haute_couture",
                                "naming_algorithm": "one_letter_hijack",
                            },
                            {
                                "project_slug": "a_newer",
                                "date": "2026-12-22",
                                "created_at": "2026-12-22T12:00:00Z",
                                "archetype": "chinese_imperial_liquor",
                                "naming_algorithm": "nickname_negative_space",
                            },
                        ],
                        "in_flight": [
                            {
                                "project_slug": "stale_expired",
                                "archetype": "haute_horology_engineering",
                                "naming_algorithm": "pinyin_monogram",
                                "status": "in_flight",
                                "created_at": "2026-12-22T20:00:00Z",
                                "expires_at": expired_iso,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            discovered = engine.discover_registry_path(proj_a)
            self.assertEqual(discovered, reg_path.resolve())

            # ISO sort: a_newer (12:00) comes AFTER z_older (01:00) even though 'a' < 'z'
            entries, _ = compiler.load_registry_entries(reg_path)
            self.assertEqual([e["project_slug"] for e in entries], ["z_older", "a_newer"])

            # preflight --reserve writes active 4h TTL lock & blocks second concurrent project
            rc1 = tvc_ops.main([
                "preflight", "--project-dir", str(proj_a), "--registry", str(reg_path),
                "--reserve", "--slug", "concurrent_1",
                "--archetype", "haute_horology_engineering",
                "--naming-algorithm", "pinyin_monogram",
            ])
            self.assertEqual(rc1, 0)

            proj_b = root / "2026-12-23" / "proj_b"
            proj_b.mkdir(parents=True)
            rc2 = tvc_ops.main([
                "preflight", "--project-dir", str(proj_b), "--registry", str(reg_path),
                "--reserve", "--slug", "concurrent_2",
                "--archetype", "haute_horology_engineering",
                "--naming-algorithm", "phonetic_vessel_hijack",
            ])
            self.assertEqual(rc2, 2, "Second concurrent preflight --reserve must fail on in_flight archetype collision!")

            # Compiler --strict also detects active in_flight lock collision
            norm, _ = compiler.validate_and_normalize_spec(copy.deepcopy(self.base_spec))
            tl = compiler.compile_timeline(norm, registry_path=reg_path)
            rc4 = next(c for c in tl["checks"] if "RC-4" in c["metric"])
            self.assertEqual(rc4["status"], "FAIL")
            self.assertIn("concurrent_1[in_flight]", rc4["actual"])

    # ------------------------------------------------------------------
    # 3. MC-03: 5-Way SSOT Consistency, Endcard Contract & Contact Sheet Dedupe
    # ------------------------------------------------------------------
    def test_04_mc03_5way_ssot_palettes_and_endcard_contract(self) -> None:
        # 1. Verify Python modules share identical SSOT dicts
        self.assertIs(compiler.ARCHETYPE_PRESETS, engine.ARCHETYPE_PROFILES)
        self.assertIs(compiler.TRANSITION_PRESETS, engine.TRANSITION_PALETTES)
        self.assertIs(tvc_jianying_exporter.TRANSITION_PRESETS, engine.TRANSITION_PALETTES)

        # 2. Verify Swift fallback hex codes match engine.TRANSITION_PALETTES 100%
        swift_src = (ENGINE_DIR / "tvc_render_engine.swift").read_text(encoding="utf-8")
        for preset, pal in engine.TRANSITION_PALETTES.items():
            if preset == "seamless_match_cut":
                continue
            expected_triplet = f'("{pal["primary_hex"]}", "{pal["secondary_hex"]}", "{pal["flash_hex"]}")'
            self.assertIn(expected_triplet, swift_src, f"Swift SSOT mismatch for {preset}: expected {expected_triplet}")

        # 3. Verify compiled timeline_25fps.json passes full transition_palettes & endcard bg_image_rel
        norm, _ = compiler.validate_and_normalize_spec(copy.deepcopy(self.base_spec))
        tl = compiler.compile_timeline(norm)
        tl_json = tl["timeline_25fps"]
        self.assertEqual(tl_json["schema_version"], "2.0")
        self.assertEqual(set(tl_json["transition_palettes"].keys()), set(engine.TRANSITION_PALETTES.keys()))
        last_shot = [e for e in tl_json["events"] if e["event_type"] == "shot"][-1]
        self.assertEqual(last_shot["image_rel"], "assets/frames/S35.jpg")
        self.assertEqual(last_shot["bg_image_rel"], "assets/frames/S35_bg.jpg")

    def test_05_mc03_contact_sheet_dedupes_endcard_bg_and_composed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_cs_") as td:
            proj = Path(td)
            fdir = proj / "assets" / "frames"
            _make_dummy_png(fdir / "S01.png", 640, 360)
            _make_dummy_png(fdir / "S35.png", 640, 360)
            _make_dummy_png(fdir / "S35_bg.png", 640, 360)
            out_cs = proj / "docs" / "contact_sheet_G3.jpg"
            proc = subprocess.run(
                [sys.executable, str(ENGINE_DIR / "tvc_ops.py"), "contact-sheet", "--project-dir", str(proj), "--out", str(out_cs)],
                capture_output=True, text=True, check=True,
            )
            # Only 2 frames stitched (S01 + S35), NOT 3 (S35_bg deduplicated)
            self.assertIn("2 frames", proc.stdout)
            self.assertTrue(out_cs.is_file())

    # ------------------------------------------------------------------
    # 4. GeminiAppPlugin v2.1 Contract Tests (Manifest, Exit 16/20/21, Followup)
    # ------------------------------------------------------------------
    def test_06_v21_dispatch_manifests_schema_and_zero_deprecated_timeout(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_v21_") as td:
            proj = Path(td)
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(self.base_spec, ensure_ascii=False), encoding="utf-8")

            rc_w1 = tvc_visual_bundler.main(["plan-wave1", "--spec", str(spec_p), "--project-dir", str(proj)])
            self.assertEqual(rc_w1, 0)
            rc_w2 = tvc_visual_bundler.main(["plan-wave2", "--spec", str(spec_p), "--project-dir", str(proj), "--skip-wave1-check"])
            self.assertEqual(rc_w2, 0)
            rc_vo = tvc_vo_timeline.main(["prepare-brief", "--spec", str(spec_p), "--project-dir", str(proj)])
            self.assertEqual(rc_vo, 0)

            combined = json.loads((proj / "docs" / "dispatch_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(combined["schema_version"], "2.1")
            for key in ("wave1", "wave2", "vo"):
                self.assertIn(key, combined)
                self.assertGreater(len(combined[key]), 0)
                for item in combined[key]:
                    self.assertIn("brief_path", item)
                    self.assertTrue(Path(item["brief_path"]).is_file())
                    self.assertIn("timeout_min", item)
                    self.assertNotIn("timeout", item, "Deprecated v2.0 `timeout` key must NEVER appear in v2.1 manifest!")
                    self.assertEqual(item["task_type"], "code")
                    self.assertEqual(item["model"], "Carbon")
                    self.assertLessEqual(len(item["title"]), 24, f"Title exceeds 24 chars: {item['title']}")

            # Verify default --max-cues-per-batch is 20 -> >=2 VO batches for 35-shot spec
            vo_mf = json.loads((proj / "redub_kit" / "dispatch_manifest_vo.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(vo_mf["batch_count"], 2)

    def test_07_v21_probe_backends_rejects_exit_16_21_and_readonly_show(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_health_") as td:
            hfile = Path(td) / "health.json"
            # --show on nonexistent file must NOT create it (strictly read-only)
            rc_show = tvc_ops.main(["probe-backends", "--health-file", str(hfile), "--show"])
            self.assertEqual(rc_show, 0)
            self.assertFalse(hfile.exists(), "--show must be strictly read-only!")

            # Reject exit 16
            rc16 = tvc_ops.main(["probe-backends", "--health-file", str(hfile), "--mark-429", "gemini_app_image", "--exit-code", "16"])
            self.assertEqual(rc16, 2)
            self.assertFalse(hfile.exists())

            # Reject exit 21
            rc21 = tvc_ops.main(["probe-backends", "--health-file", str(hfile), "--mark-429", "gemini_app_image", "--exit-code", "21"])
            self.assertEqual(rc21, 2)
            self.assertFalse(hfile.exists())

            # Accept exit 20
            rc20 = tvc_ops.main(["probe-backends", "--health-file", str(hfile), "--mark-429", "gemini_app_image", "--exit-code", "20", "--cooldown-min", "60"])
            self.assertEqual(rc20, 0)
            data = json.loads(hfile.read_text(encoding="utf-8"))
            self.assertEqual(data["backends"]["gemini_app_image"]["status"], "cooldown_429")
            # Separate TTS key stays unaffected
            self.assertNotEqual(data["backends"]["gemini_app_tts"]["status"], "cooldown_429")

    def test_08_v21_auto_followup_missing_files_on_wave1_wave2_and_vo(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_fu_") as td:
            proj = Path(td)
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(self.base_spec, ensure_ascii=False), encoding="utf-8")

            # Wave 1 missing -> auto-emits followup_missing_wave1.md
            rc_v1 = tvc_visual_bundler.main(["verify-wave1", "--project-dir", str(proj), "--spec", str(spec_p)])
            self.assertEqual(rc_v1, 2)
            self.assertTrue((proj / "docs" / "followup_missing_wave1.md").is_file())

            # Wave 2 missing -> auto-emits followup_missing_wave2_<shard>.md
            tvc_visual_bundler.main(["plan-wave2", "--spec", str(spec_p), "--project-dir", str(proj), "--skip-wave1-check"])
            rc_v2 = tvc_ops.main(["verify-wave2", "--project-dir", str(proj), "--spec", str(spec_p)])
            self.assertEqual(rc_v2, 2)
            fu_w2 = list((proj / "docs").glob("followup_missing_wave2_*.md"))
            self.assertGreaterEqual(len(fu_w2), 1)

            # VO missing -> auto-emits followup_missing_vo_<batch>.md
            tvc_vo_timeline.main(["prepare-brief", "--spec", str(spec_p), "--project-dir", str(proj)])
            rc_aw = tvc_ops.main(["audit-wavs", "--project-dir", str(proj), "--spec", str(spec_p)])
            self.assertEqual(rc_aw, 2)
            fu_vo = list((proj / "docs").glob("followup_missing_vo_*.md"))
            self.assertGreaterEqual(len(fu_vo), 1)

    # ------------------------------------------------------------------
    # 5. D6 Zero Silent Fallbacks & VO Bounded Duration Gate
    # ------------------------------------------------------------------
    def test_09_d6_prop_shots_total_zero_fails_strict(self) -> None:
        spec = copy.deepcopy(self.base_spec)
        for sec in [spec["cold_open"], *spec["acts"]]:
            for sh in sec["shots"]:
                sh["anchor_refs"] = []
        norm, _ = compiler.validate_and_normalize_spec(spec)
        tl = compiler.compile_timeline(norm)
        rc5 = next(c for c in tl["checks"] if "RC-5" in c["metric"])
        self.assertEqual(rc5["status"], "FAIL")

    def test_10_d6_empty_srt_fails_verify_all(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_srt_") as td:
            proj = Path(td)
            (proj / "03_director_narration.srt").write_text("", encoding="utf-8")
            (proj / "04_luxury_slogan_cards.srt").write_text("", encoding="utf-8")
            all_pass, checks, *_ = tvc_ops._run_qa_checks(proj, None, None, None, None, None, None)
            self.assertFalse(all_pass)
            srt_chk = next(c for c in checks if "SRT" in c["name"])
            self.assertFalse(srt_chk["pass"])
            self.assertIn("EMPTY SRT", srt_chk["measured"])

    def test_11_d6_jianying_exporter_fails_on_missing_end_jpg_or_vo_wav(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_jy_") as td:
            proj = Path(td)
            res = compiler.compile_package(copy.deepcopy(self.base_spec), proj)
            tl = res["timeline"]["timeline_25fps"]
            # Provide start frames + all VO WAVs, OMIT S08_end.jpg -> MUST raise FileNotFoundError on S08_end.jpg!
            for ev in tl["events"]:
                if ev["event_type"] == "shot":
                    _make_dummy_png(proj / ev["image_rel"], 320, 180)
                    if ev.get("wav_a_rel"):
                        _make_dummy_wav(proj / ev["wav_a_rel"], dur_sec=1.5)
                    if ev.get("wav_b_rel"):
                        _make_dummy_wav(proj / ev["wav_b_rel"], dur_sec=1.5)
            a_cues, b_cues = tvc_jianying_exporter.extract_dual_srt_cues(tl)
            srt_chk = tvc_jianying_exporter.validate_srt_mutual_exclusion(a_cues, b_cues)
            with self.assertRaises(FileNotFoundError) as ctx:
                tvc_jianying_exporter.export_jianying_draft(proj, tl, self.base_spec, "test_draft", a_cues, b_cues, srt_chk)
            self.assertIn("S08_end.jpg", str(ctx.exception))

            # Now provide S08_end.jpg, delete S01_A.wav -> MUST raise FileNotFoundError on missing WAV!
            _make_dummy_png(proj / "assets" / "frames" / "S08_end.jpg", 320, 180)
            (proj / "assets" / "vo_raw" / "S01_A.wav").unlink()
            with self.assertRaises(FileNotFoundError) as ctx2:
                tvc_jianying_exporter.export_jianying_draft(proj, tl, self.base_spec, "test_draft", a_cues, b_cues, srt_chk)
            self.assertIn("S01_A.wav", str(ctx2.exception))

    def test_12_d6_audio_master_fails_on_missing_vo_wav(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_am_") as td:
            proj = Path(td)
            compiler.compile_package(copy.deepcopy(self.base_spec), proj)
            proc = subprocess.run(
                [sys.executable, str(ENGINE_DIR / "tvc_audio_master.py"), "--project-dir", str(proj)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(proc.returncode, 0, "tvc_audio_master.py must exit non-zero when VO WAVs are missing!")

    def test_13_d6_swift_renderer_fails_on_missing_frame_and_end_jpg(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_sw_") as td:
            proj = Path(td)
            res = compiler.compile_package(copy.deepcopy(self.base_spec), proj)
            tl = res["timeline"]["timeline_25fps"]
            # Preview frame 0 with missing S01.jpg -> MUST exit non-zero!
            proc = subprocess.run(
                [
                    sys.executable, str(ENGINE_DIR / "tvc_compile_renderer.py"),
                    "preview-frame", "--project-dir", str(proj),
                    "--frame", "0", "--out", str(proj / "p0.jpg"),
                ],
                capture_output=True, text=True,
            )
            self.assertNotEqual(proc.returncode, 0, "Swift renderer must fail non-zero on missing shot image!")

            # Provide S08.jpg ONLY, omit S08_end.jpg, render a frame inside S08 -> MUST exit non-zero!
            s08 = next(e for e in tl["events"] if e.get("shot_id") == "S08")
            _make_dummy_png(proj / s08["image_rel"], 640, 360)
            proc2 = subprocess.run(
                [
                    sys.executable, str(ENGINE_DIR / "tvc_compile_renderer.py"),
                    "preview-frame", "--project-dir", str(proj),
                    "--frame", str(s08["start_frame"] + 10), "--out", str(proj / "p_s08.jpg"),
                ],
                capture_output=True, text=True,
            )
            self.assertNotEqual(proc2.returncode, 0, "Swift renderer must fail non-zero on missing _end.jpg!")

    def test_14_d6_vo_sync_atempo_cap_and_plus3s_warn_vs_exit2(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_vo_") as td:
            proj = Path(td)
            spec = copy.deepcopy(self.base_spec)
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            # Generate exact PCM WAVs so total duration lands ~141.6s
            vo_dir = proj / "assets" / "vo_raw"
            for sec in [spec["cold_open"], *spec["acts"]]:
                for sh in sec["shots"]:
                    sid = sh["shot_id"]
                    if sh.get("director_vo"):
                        _make_dummy_wav(vo_dir / f"{sid}_A.wav", dur_sec=2.0)
                    if sh.get("luxury_vo"):
                        _make_dummy_wav(vo_dir / f"{sid}_B.wav", dur_sec=2.5)

            # Case A: max_duration_sec set 2.0s below actual tightened duration (with auto-atempo=1.0) -> WARN & exit 0
            # First run with generous bound to measure exact tightened duration
            rc0 = tvc_vo_timeline.main([
                "sync-timeline", "--spec", str(spec_p), "--project-dir", str(proj),
                "--auto-atempo", "1.0", "--max-duration-sec", "200.0",
            ])
            self.assertEqual(rc0, 0)
            tl_base = json.loads((proj / "timeline_25fps.json").read_text(encoding="utf-8"))
            # Compute tightened duration by running once with max_duration just below base
            # Actually let's set max_dur so tightened duration is ~+2.0s over max_dur with atempo=1.0!
            # Measure tightened duration directly:
            cue_durs = {}
            for p in vo_dir.glob("*.wav"):
                cue_durs[p.stem] = tvc_vo_timeline.probe_duration(p)
            tl_t, _, _ = tvc_vo_timeline._build_timeline_and_srts(proj, spec, cue_durs, 80.0, 200.0, True)
            tight_dur = tl_t["total_duration_sec"]

            # +2.2s excess (<= +3.0s) -> WARN, exit 0
            rc_warn = tvc_vo_timeline.main([
                "sync-timeline", "--spec", str(spec_p), "--project-dir", str(proj),
                "--auto-atempo", "1.0", "--min-duration-sec", "60.0", "--max-duration-sec", f"{tight_dur - 2.2:.2f}",
            ])
            self.assertEqual(rc_warn, 0, "+2.2s excess should WARN and exit 0")

            # +4.5s excess (> +3.0s) -> FAIL, exit 2
            rc_fail = tvc_vo_timeline.main([
                "sync-timeline", "--spec", str(spec_p), "--project-dir", str(proj),
                "--auto-atempo", "1.0", "--min-duration-sec", "60.0", "--max-duration-sec", f"{tight_dur - 4.5:.2f}",
            ])
            self.assertEqual(rc_fail, 2, "+4.5s excess (> +3.0s) MUST return exit 2!")

    # ------------------------------------------------------------------
    # 6. MC-12 Lints: Competitor Brand, A/B CJK Caps, B-Pause, Polyphone Order
    # ------------------------------------------------------------------
    def test_15_mc12_competitor_brand_b_pause_and_polyphone_phrase_first(self) -> None:
        # Competitor brand in prompt fails --strict
        spec_b = copy.deepcopy(self.base_spec)
        spec_b["acts"][0]["shots"][0]["image_prompt_en"] += " Inspired by Rolex bezel craftsmanship."
        norm_b, _ = compiler.validate_and_normalize_spec(spec_b)
        tl_b = compiler.compile_timeline(norm_b)
        chk_b = next(c for c in tl_b["checks"] if "竞品品牌" in c["metric"])
        self.assertEqual(chk_b["status"], "FAIL")

        # B-track pause directive fails --strict
        spec_p = copy.deepcopy(self.base_spec)
        spec_p["acts"][0]["shots"][4]["luxury_vo"] = "（停顿2秒）不惧水火。"
        norm_p, _ = compiler.validate_and_normalize_spec(spec_p)
        tl_p = compiler.compile_timeline(norm_p)
        chk_p = next(c for c in tl_p["checks"] if "停顿" in c["metric"])
        self.assertEqual(chk_p["status"], "FAIL")

        # Bilibili title out of 35-55 chars fails --strict
        spec_t = copy.deepcopy(self.base_spec)
        spec_t["titles"]["bilibili_title"] = "太短标题"
        norm_t, _ = compiler.validate_and_normalize_spec(spec_t)
        tl_t = compiler.compile_timeline(norm_t)
        chk_t = next(c for c in tl_t["checks"] if "B 站发布融合标题" in c["metric"])
        self.assertEqual(chk_t["status"], "FAIL")

        # Longest-phrase-first POLYPHONE_DICT matching: '拐磨' matched instead of bare '磨'
        hits = engine.match_polyphones(["古法拐磨豆浆，咀嚼回甘"])
        terms = [t for t, _ in hits]
        self.assertIn("拐磨", terms)
        self.assertIn("咀嚼", terms)
        self.assertNotIn("磨", terms)
        self.assertNotIn("嚼", terms)

    # ------------------------------------------------------------------
    # 7. /no-prose Budget & Hygiene Redlines
    # ------------------------------------------------------------------
    def test_16_no_prose_budget_and_hygiene_redlines(self) -> None:
        skill_md = SKILL_ROOT / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        lines = text.splitlines()
        n_bytes = len(text.encode("utf-8"))

        self.assertLessEqual(len(lines), 85, f"SKILL.md line budget exceeded: {len(lines)} > 85")
        self.assertLess(n_bytes, 7800, f"SKILL.md byte budget exceeded: {n_bytes} >= 7800")
        self.assertIn("Use when", text)
        self.assertIn("Do NOT use when", text)
        self.assertNotIn("prepare-pool", text)
        self.assertNotIn("≥30s", text)
        self.assertNotIn(">=30s", text)
        self.assertNotIn("≥ 30s", text)
        self.assertNotIn("Appendix B", text)

        # Worker contract exists & has anti-escalation oath
        worker_md = SKILL_ROOT / "worker.md"
        self.assertTrue(worker_md.is_file())
        w_text = worker_md.read_text(encoding="utf-8")
        self.assertIn("The bar in your kickoff is the whole bar", w_text)

        # ZERO hardcoded personal home paths anywhere in skills/, tests/, eval/, AGENTS.md, CI, plugin.json, README*.md
        personal_re = re.compile(r"/Users/[A-Za-z0-9._-]+/")
        scan_files = [
            REPO_ROOT / "plugin.json",
            REPO_ROOT / "README.md",
            REPO_ROOT / "README_EN.md",
            REPO_ROOT / "AGENTS.md",
            *SKILL_ROOT.rglob("*.md"),
            *SKILL_ROOT.rglob("*.py"),
            *SKILL_ROOT.rglob("*.swift"),
            *(REPO_ROOT / "tests").rglob("*.py"),
            *(REPO_ROOT / "eval").rglob("*.md"),
            *(REPO_ROOT / ".github").rglob("*.yml"),
        ]
        leaks: List[str] = []
        for f in scan_files:
            if f.is_file() and "__pycache__" not in str(f):
                if personal_re.search(f.read_text(encoding="utf-8", errors="ignore")):
                    leaks.append(str(f.relative_to(REPO_ROOT)))
        self.assertEqual(leaks, [], f"Found hardcoded personal paths in: {leaks}")

    # ------------------------------------------------------------------
    # 8. Deep Audit Regression Tests (Bugs 1-7 Fixed in Review Pass)
    # ------------------------------------------------------------------
    def test_17_black_frame_endcard_fails_and_fake_cover_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_blk_") as td:
            proj = Path(td)
            blk_mp4 = proj / "black.mp4"
            subprocess.run(
                [
                    engine.FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=black:s=1920x1080:d=3:r=25",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(blk_mp4),
                ],
                stdin=subprocess.DEVNULL,
                check=True,
            )
            ok_ex, msg_ex, non_black = tvc_ops._extract_endcard_and_check_luma(blk_mp4, 1.0, proj / "end.jpg")
            self.assertTrue(ok_ex)
            self.assertFalse(non_black, f"Pure black endcard MUST fail luma check! Got msg={msg_ex}")
            self.assertIn("YAVG=0.0", msg_ex)

            # 06_concept_brand_endcard.jpg (1920x1080) must NOT falsely satisfy 16:9 Bilibili cover check
            cdir = proj / "cov"
            _make_dummy_png(cdir / "06_concept_brand_endcard.jpg", 1920, 1080)
            _make_dummy_png(cdir / "2026-12-23-demo-4x3.jpg", 1440, 1080)
            cov_ok, cov_msg = tvc_ops._check_dual_covers(cdir)
            self.assertFalse(cov_ok, f"Endcard concept JPG must not falsely pass as 16:9 cover: {cov_msg}")
            self.assertIn("16:9 cover", cov_msg)

    def test_18_verify_wave2_endcard_alignment_prompt_sanitization_and_stale_cleanup(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_w2align_") as td:
            proj = Path(td)
            spec = copy.deepcopy(self.base_spec)
            spec["acts"][-1]["shots"][-1]["image_rel"] = "assets/frames/S35.jpg"
            spec["acts"][0]["shots"][0]["image_prompt_en"] = "(ANCHOR_PROP_01) macro shot of steel rim"
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            tvc_visual_bundler.main(["plan-wave2", "--spec", str(spec_p), "--project-dir", str(proj), "--skip-wave1-check"])
            expected_tids = [x["task_id"] for x in tvc_ops._expected_frames_from_spec(proj, spec)]
            self.assertIn("S35_bg", expected_tids, "verify-wave2 must align with plan-wave2 on S35_bg task_id!")

            # Missing frames -> followup must sanitize ANCHOR_PROP_01 and include anchor path
            rc_fail = tvc_ops.main(["verify-wave2", "--project-dir", str(proj), "--spec", str(spec_p)])
            self.assertEqual(rc_fail, 2)
            fu1 = (proj / "docs" / "followup_missing_wave2_G1.md").read_text(encoding="utf-8")
            self.assertNotIn("(ANCHOR_PROP_01)", fu1)
            self.assertIn("assets/anchors/ANCHOR_PROP_01.jpg", fu1)

            # Now create all valid 1920x1080 frames -> verify-wave2 passes and removes stale followup files
            for it in tvc_ops._expected_frames_from_spec(proj, spec):
                _make_dummy_png(it["abs"], 1920, 1080)
            rc_ok = tvc_ops.main(["verify-wave2", "--project-dir", str(proj), "--spec", str(spec_p)])
            self.assertEqual(rc_ok, 0)
            self.assertEqual(list((proj / "docs").glob("followup_missing_wave2_*.md")), [])

    def test_19_vo_sync_rerun_idempotency_never_stacks_atempo_over_108(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_idem_") as td:
            proj = Path(td)
            spec = copy.deepcopy(self.base_spec)
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            for sec in [spec["cold_open"], *spec["acts"]]:
                for sh in sec["shots"]:
                    sid = sh["shot_id"]
                    if sh.get("director_vo"):
                        _make_dummy_wav(proj / "redub_kit" / "new_vo" / f"{sid}_A.wav", dur_sec=3.0)
                    if sh.get("luxury_vo"):
                        _make_dummy_wav(proj / "redub_kit" / "new_vo" / f"{sid}_B.wav", dur_sec=3.0)

            # Run 1 applies up to 1.08x speedup
            tvc_vo_timeline.main([
                "sync-timeline", "--spec", str(spec_p), "--project-dir", str(proj),
                "--min-duration-sec", "80.0", "--max-duration-sec", "115.0",
            ])
            d1 = tvc_vo_timeline.probe_duration(proj / "assets" / "vo_raw" / "S02_A.wav")

            # Run 2 with tighter max_dur MUST re-normalize from pristine new_vo and NEVER stack >1.08x -> returns exit 2
            rc2 = tvc_vo_timeline.main([
                "sync-timeline", "--spec", str(spec_p), "--project-dir", str(proj),
                "--min-duration-sec", "80.0", "--max-duration-sec", "105.0",
            ])
            d2 = tvc_vo_timeline.probe_duration(proj / "assets" / "vo_raw" / "S02_A.wav")
            self.assertEqual(rc2, 2, "Run 2 exceeding +3s after 1.08x cap MUST exit 2 instead of double-stacking atempo!")
            self.assertAlmostEqual(d1, d2, delta=0.05, msg=f"Rerun stacked atempo! d1={d1:.3f}s vs d2={d2:.3f}s")

            # Even if new_vo is deleted (in-place vo_raw only), Run 3 STILL cannot stack beyond cumulative 1.08x
            for p_wav in (proj / "redub_kit" / "new_vo").glob("*.wav"):
                p_wav.unlink()
            rc3 = tvc_vo_timeline.main([
                "sync-timeline", "--spec", str(spec_p), "--project-dir", str(proj),
                "--min-duration-sec", "80.0", "--max-duration-sec", "105.0",
            ])
            d3 = tvc_vo_timeline.probe_duration(proj / "assets" / "vo_raw" / "S02_A.wav")
            self.assertEqual(rc3, 2)
            self.assertAlmostEqual(d2, d3, delta=0.05, msg=f"In-place rerun stacked atempo! d2={d2:.3f}s vs d3={d3:.3f}s")

    def test_20_concurrent_dispatch_manifest_and_jianying_card_ssot_and_normalize_frames(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_misc_") as td:
            proj = Path(td)
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(self.base_spec, ensure_ascii=False), encoding="utf-8")

            # Concurrent updates to docs/dispatch_manifest.json must preserve both keys atomically
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
                f1 = ex.submit(tvc_visual_bundler.main, ["plan-wave1", "--spec", str(spec_p), "--project-dir", str(proj)])
                f2 = ex.submit(tvc_vo_timeline.main, ["prepare-brief", "--spec", str(spec_p), "--project-dir", str(proj)])
                self.assertEqual(f1.result(), 0)
                self.assertEqual(f2.result(), 0)
            mf = json.loads((proj / "docs" / "dispatch_manifest.json").read_text(encoding="utf-8"))
            self.assertIn("wave1", mf)
            self.assertIn("vo", mf)

            # JianYing exporter passes archetype to SSOT format_luxury_card_text
            tl_cn = {
                "archetype": "chinese_imperial_liquor",
                "events": [
                    {
                        "event_type": "shot",
                        "shot_id": "S01",
                        "start_sec": 0.0,
                        "end_sec": 3.0,
                        "luxury_card_cue": {"text": "浮世浮华 / 时间熬甘", "offset_start_sec": 0.2, "offset_end_sec": 2.8},
                    }
                ],
            }
            _, b_cues = tvc_jianying_exporter.extract_dual_srt_cues(tl_cn)
            self.assertEqual(b_cues[0]["text"], "浮世浮华\n时间熬甘")

            # normalize-frames converts 1280x720 PNG -> 1920x1080 JPG and removes PNG
            png_p = proj / "assets" / "frames" / "S01.png"
            _make_dummy_png(png_p, 1280, 720)
            rc_nf = tvc_ops.main(["normalize-frames", "--project-dir", str(proj), "--target", "1920x1080"])
            self.assertEqual(rc_nf, 0)
            self.assertFalse(png_p.exists())
            self.assertEqual(tvc_ops.read_image_dims_stdlib(proj / "assets" / "frames" / "S01.jpg"), (1920, 1080))

    def test_21_swift_all_fail_fast_and_chunk_cleanup(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v2_swfail_") as td:
            proj = Path(td)
            res = compiler.compile_package(copy.deepcopy(self.base_spec), proj)
            tl = res["timeline"]["timeline_25fps"]
            # Provide ALL shot frames EXCEPT the shot at the start of Worker 3's chunk (~75% mark)
            # so Worker 3 fails on its first frame while Workers 0-2 are actively rendering!
            shots = [e for e in tl["events"] if e["event_type"] == "shot"]
            w3_start_frame = (tl["total_frames"] * 3) // 4
            omit_sid = next(
                (e["shot_id"] for e in shots if e["start_frame"] <= w3_start_frame < e["end_frame"]),
                shots[-1]["shot_id"],
            )
            for ev in shots:
                if ev["shot_id"] == omit_sid:
                    continue
                _make_dummy_png(proj / ev["image_rel"], 320, 180)
                if ev.get("end_image_rel"):
                    _make_dummy_png(proj / ev["end_image_rel"], 320, 180)

            proc = subprocess.run(
                [
                    sys.executable, str(ENGINE_DIR / "tvc_compile_renderer.py"),
                    "render-video", "--project-dir", str(proj), "--workers", "4",
                ],
                capture_output=True, text=True,
            )
            self.assertNotEqual(proc.returncode, 0, "render-video --all must fail non-zero when last shot frame is missing!")
            leftover = list(proj.glob("_tmp_render_chunks_*"))
            self.assertEqual(leftover, [], f"Leftover temp chunk dirs after worker failure: {leftover}")

    def test_22_v21_followup_dir_contract_and_preflight_date_parent_hint(self) -> None:
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("followup(dir, task_id, text_path=...)", skill_md)
        with tempfile.TemporaryDirectory(prefix="tvc_v2_pfhint_") as td:
            root = Path(td)
            (root / ".agents").mkdir(parents=True, exist_ok=True)
            (root / ".agents" / "tvc_series_registry.json").write_text(
                json.dumps({"schema_version": "2.0", "projects": [], "in_flight": []}),
                encoding="utf-8",
            )
            proj = root / "2026-12-24" / "smoke_proj"
            proj.mkdir(parents=True, exist_ok=True)
            health_f = root / "health.json"
            proc = subprocess.run(
                [
                    sys.executable, str(ENGINE_DIR / "tvc_ops.py"),
                    "preflight", "--project-dir", str(proj),
                    "--health-file", str(health_f), "--format", "json",
                ],
                capture_output=True, text=True, check=True,
            )
            data = json.loads(proc.stdout)
            self.assertEqual(data["gemini_parent_hint"], str(root.resolve()))

    def test_23_spec_schema_compact_and_jianying_preserve_curated_copy(self) -> None:
        schema_doc = SKILL_ROOT / "references" / "spec-schema-compact.md"
        self.assertTrue(schema_doc.is_file())
        self.assertLessEqual(len(schema_doc.read_text(encoding="utf-8").splitlines()), 95)
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("spec-schema-compact.md", skill_md)
        self.assertIn("Never read `build_tvc_package.py`", skill_md)

        with tempfile.TemporaryDirectory(prefix="tvc_v2_copy_") as td:
            proj = Path(td)
            spec = copy.deepcopy(self.base_spec)
            res = compiler.compile_package(spec, proj, registry_path=None)
            (proj / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
            tl = res["timeline"]["timeline_25fps"]
            for ev in tl["events"]:
                if ev.get("event_type") == "shot":
                    _make_dummy_png(proj / ev["image_rel"], 64, 36)
                    if ev.get("end_image_rel"):
                        _make_dummy_png(proj / ev["end_image_rel"], 64, 36)
                    if str(ev.get("director_vo") or "").strip():
                        _make_dummy_wav(proj / "assets" / "vo_raw" / f"{ev['shot_id']}_A.wav", dur_sec=0.5)
                    if str(ev.get("luxury_vo") or "").strip():
                        _make_dummy_wav(proj / "assets" / "vo_raw" / f"{ev['shot_id']}_B.wav", dur_sec=0.5)
            _make_dummy_wav(proj / "assets" / "audio" / "master_14lufs.wav", dur_sec=1.0)
            clean_title = tvc_jianying_exporter.sanitize_filename(spec["titles"]["outer_title"])
            bili_path = proj / f"2026-12-24-{clean_title}-B站发布文案.md"
            curated = "# 精修定制版 B 站发布文案\n保留校验标记 CURATED_KEEP_ME\n"
            bili_path.write_text(curated, encoding="utf-8")

            rc1 = tvc_jianying_exporter.main(["--project-dir", str(proj), "--date", "2026-12-24"])
            self.assertEqual(rc1, 0)
            self.assertEqual(bili_path.read_text(encoding="utf-8"), curated)

            rc2 = tvc_jianying_exporter.main(["--project-dir", str(proj), "--date", "2026-12-24", "--overwrite-copy"])
            self.assertEqual(rc2, 0)
            self.assertNotIn("CURATED_KEEP_ME", bili_path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------
    # 9. v2.1.0 Historical-Defect Red-Green Regression Suite (test_24 .. test_33)
    # ------------------------------------------------------------------
    def test_24_cover_hero_brand_lint_and_director_forbids_luxury_card(self) -> None:
        # 1. Competitor brand inside cover_hero_prompt_en MUST be caught
        spec_cov = copy.deepcopy(self.base_spec)
        spec_cov["cover_hero_prompt_en"] = "Editorial studio hero shot styled like a Cartier boutique showcase."
        hits = engine.scan_competitor_brands(spec_cov)
        self.assertTrue(any("cover_hero_prompt_en" in loc for _, loc in hits), f"Expected cover_hero_prompt_en hit, got: {hits}")
        norm_cov, _ = compiler.validate_and_normalize_spec(spec_cov)
        tl_cov = compiler.compile_timeline(norm_cov)
        chk_brand = next(c for c in tl_cov["checks"] if "竞品品牌" in c["metric"])
        self.assertEqual(chk_brand["status"], "FAIL")

        # 2. mode == 'director' with non-empty luxury_card MUST fail Hard ERROR
        spec_dir = copy.deepcopy(self.base_spec)
        director_shot = next(sh for sec in spec_dir["acts"] for sh in sec["shots"] if sh.get("mode") == "director")
        director_shot["luxury_card"] = "非法叠字 / 严禁出现"
        norm_dir, _ = compiler.validate_and_normalize_spec(spec_dir)
        tl_dir = compiler.compile_timeline(norm_dir)
        chk_dir = next(c for c in tl_dir["checks"] if "A轨导演镜禁填高奢字卡" in c["metric"])
        self.assertEqual(chk_dir["status"], "FAIL")

    def test_25_s01_core_word_consistency_error_vs_leading_ruhe_warn(self) -> None:
        # 1. Missing mid-sentence core word ('让人' dropped from inner_title) -> Hard ERROR
        spec_err = copy.deepcopy(self.base_spec)
        spec_err["titles"]["inner_title"] = "如何把东北大花袄拍得让人穿不起"
        spec_err["cold_open"]["shots"][0]["director_vo"] = "如何把东北大花袄拍得穿不起"
        norm_err, _ = compiler.validate_and_normalize_spec(spec_err)
        tl_err = compiler.compile_timeline(norm_err)
        chk_err = next(c for c in tl_err["checks"] if "S01 声画核心词一致性" in c["metric"])
        self.assertEqual(chk_err["status"], "FAIL")

        # 2. Leading '如何' omitted only (legacy 蜀南竹虫 / 雅江臭猪肉 compat) -> WARN, NOT Hard ERROR
        spec_warn = copy.deepcopy(self.base_spec)
        spec_warn["titles"]["inner_title"] = "如何把蜀南竹虫拍成吃不起的样子"
        spec_warn["cold_open"]["shots"][0]["director_vo"] = "把蜀南竹虫拍成吃不起的样子"
        norm_warn, _ = compiler.validate_and_normalize_spec(spec_warn)
        tl_warn = compiler.compile_timeline(norm_warn)
        chk_warn = next(c for c in tl_warn["checks"] if "S01 声画核心词一致性" in c["metric"])
        self.assertEqual(chk_warn["status"], "WARN")
        self.assertFalse(any("S01 声画核心词一致性" in c["metric"] for c in tl_warn["hard_failures"]))

        # 3. 18-char S01 matching inner_title passes under relaxed <=18 cap
        spec_18 = copy.deepcopy(self.base_spec)
        spec_18["titles"]["inner_title"] = "如何把老式东北大花袄拍得让人真穿不起"  # 18 CJK chars
        spec_18["cold_open"]["shots"][0]["director_vo"] = "如何把老式东北大花袄拍得让人真穿不起"
        norm_18, _ = compiler.validate_and_normalize_spec(spec_18)
        tl_18 = compiler.compile_timeline(norm_18)
        chk_cap = next(c for c in tl_18["checks"] if "黄金冷开场时长与字数" in c["metric"])
        self.assertEqual(chk_cap["status"], "PASS")

    def test_26_strict_zero_disk_write_on_exit3_and_validate_only_preserves_timeline(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v31_zerowrite_") as td:
            proj = Path(td)
            tl_path = proj / "timeline_25fps.json"
            sentinel = '{"sentinel": "DO_NOT_OVERWRITE_ME"}\n'
            tl_path.write_text(sentinel, encoding="utf-8")

            # 1. Invalid spec with --strict -> exit 3 AND ZERO disk writes
            bad_spec = copy.deepcopy(self.base_spec)
            bad_shot = next(sh for sec in bad_spec["acts"] for sh in sec["shots"] if sh.get("mode") == "director")
            bad_shot["luxury_card"] = "非法字卡"
            bad_p = proj / "bad_spec.json"
            bad_p.write_text(json.dumps(bad_spec, ensure_ascii=False), encoding="utf-8")
            proc_bad = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_tvc_package.py"), str(bad_p), "--out-dir", str(proj), "--strict", "--no-registry"],
                capture_output=True, text=True,
            )
            self.assertEqual(proc_bad.returncode, 3)
            self.assertEqual(tl_path.read_text(encoding="utf-8"), sentinel)
            self.assertFalse((proj / "01_director_storyboard.md").exists())

            # 2. Valid spec with --validate-only --strict -> exit 0 AND timeline_25fps.json untouched
            ok_p = proj / "ok_spec.json"
            ok_p.write_text(json.dumps(self.base_spec, ensure_ascii=False), encoding="utf-8")
            proc_val = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_tvc_package.py"), str(ok_p), "--out-dir", str(proj), "--validate-only", "--strict", "--no-registry"],
                capture_output=True, text=True,
            )
            self.assertEqual(proc_val.returncode, 0, f"validate-only failed: {proc_val.stdout}\n{proc_val.stderr}")
            self.assertEqual(tl_path.read_text(encoding="utf-8"), sentinel)
            self.assertFalse((proj / "01_director_storyboard.md").exists())

            # 3. --print-schema returns 0 and includes cover_config + allow_prop_metamorphosis
            proc_sc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_tvc_package.py"), "--print-schema"],
                capture_output=True, text=True,
            )
            self.assertEqual(proc_sc.returncode, 0)
            self.assertIn("cover_config", proc_sc.stdout)
            self.assertIn("allow_prop_metamorphosis", proc_sc.stdout)

    def test_27_resync_one_cue_writes_new_vo_and_audit_wavs_priority_and_followup_persona(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v31_vo_prio_") as td:
            proj = Path(td)
            spec = copy.deepcopy(self.base_spec)
            spec["cold_open"]["shots"][0]["director_vo"] = "如何把东北省服熨帖拍成买不起的样子"
            spec["titles"]["inner_title"] = "如何把东北省服熨帖拍成买不起的样子"
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            tvc_vo_timeline.main(["prepare-brief", "--spec", str(spec_p), "--project-dir", str(proj)])
            # Pre-seed vo_norm_cache & an older broken/silent WAV in assets/vo_raw
            cache_p = proj / "assets" / "vo_raw" / ".vo_norm_cache.json"
            cache_p.parent.mkdir(parents=True, exist_ok=True)
            cache_p.write_text(json.dumps({"S01_A": {"src_mtime": 1, "atempo": 1.0}}), encoding="utf-8")
            # Silent 2.0s WAV in assets/vo_raw/S01_A.wav
            with wave.open(str(proj / "assets" / "vo_raw" / "S01_A.wav"), "wb") as wf:
                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000)
                wf.writeframes(b"\x00\x00" * 48000)

            fresh_src = proj / "fresh_s01.wav"
            _make_dummy_wav(fresh_src, dur_sec=3.0)
            rc_rs = tvc_visual_bundler.main([
                "fallback-repair", "resync-one-cue",
                "--spec", str(spec_p), "--project-dir", str(proj),
                "--cue", "S01_A", "--audio", str(fresh_src),
            ])
            self.assertEqual(rc_rs, 0)
            self.assertTrue((proj / "redub_kit" / "new_vo" / "S01_A.wav").is_file())
            updated_cache = json.loads(cache_p.read_text(encoding="utf-8"))
            self.assertNotIn("S01_A", updated_cache, "resync-one-cue must evict stale cue from .vo_norm_cache.json")

            # audit-wavs MUST prioritize redub_kit/new_vo/S01_A.wav over silent assets/vo_raw/S01_A.wav
            proc_aw = subprocess.run(
                [sys.executable, str(ENGINE_DIR / "tvc_ops.py"), "audit-wavs", "--project-dir", str(proj), "--spec", str(spec_p), "--format", "json"],
                capture_output=True, text=True,
            )
            self.assertEqual(proc_aw.returncode, 2)  # other cues still missing
            audit = json.loads(proc_aw.stdout)
            self.assertGreaterEqual(audit["ok_count"], 1, f"S01_A from new_vo should pass PCM audit: {audit}")
            self.assertNotIn("S01_A", [m.get("cue_id") for m in audit.get("missing", [])])
            self.assertNotIn("S01_A", [b.get("cue_id") for b in audit.get("bad", [])])

            # followup_missing_vo_*.md MUST preserve voice persona, language_code, style_instruction & polyphone guide
            fu_files = sorted((proj / "docs").glob("followup_missing_vo_*.md"))
            self.assertGreaterEqual(len(fu_files), 1)
            fu_text = "\n".join(p.read_text(encoding="utf-8") for p in fu_files)
            self.assertIn("zh-CN", fu_text)
            self.assertTrue(("Charon" in fu_text) or ("Orus" in fu_text))
            self.assertTrue(("style_instruction" in fu_text) or ("音色" in fu_text) or ("演绎要求" in fu_text))

    def test_28_verify_wave2_strict_count_stale_child_mark429_and_corrupt_json_backup(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v31_w2gate_") as td:
            proj = Path(td)
            spec = copy.deepcopy(self.base_spec)
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            # Prepare valid Wave 1 anchors & record docs/anchor_hashes.json
            tvc_visual_bundler.main(["plan-wave1", "--spec", str(spec_p), "--project-dir", str(proj)])
            _make_dummy_png(proj / "assets" / "anchors" / "ANCHOR_PROP_01.jpg", 1920, 1080)
            _make_dummy_png(proj / "assets" / "anchors" / "ANCHOR_CHAR_01.jpg", 1920, 1080)
            self.assertEqual(tvc_visual_bundler.main(["verify-wave1", "--spec", str(spec_p), "--project-dir", str(proj)]), 0)
            self.assertTrue((proj / "docs" / "anchor_hashes.json").is_file())

            # Plan Wave 2, create ONLY 1 of 37 frames -> MUST fail (not false green on total_ok > 0)
            self.assertEqual(tvc_visual_bundler.main(["plan-wave2", "--spec", str(spec_p), "--project-dir", str(proj)]), 0)
            expected = tvc_ops._expected_frames_from_spec(proj, spec)
            _make_dummy_png(expected[0]["abs"], 1920, 1080)
            self.assertEqual(tvc_ops.main(["verify-wave2", "--project-dir", str(proj), "--spec", str(spec_p)]), 2)

            # Populate all expected frames -> PASS
            for it in expected:
                _make_dummy_png(it["abs"], 1920, 1080)
            self.assertEqual(tvc_ops.main(["verify-wave2", "--project-dir", str(proj), "--spec", str(spec_p)]), 0)

            # Mutate ANCHOR_PROP_01.jpg bytes & advance mtime -> verify-wave2 MUST fail with STALE_CHILD
            anchor_p = proj / "assets" / "anchors" / "ANCHOR_PROP_01.jpg"
            _make_dummy_png(anchor_p, 1920, 1080, rgb=b"\x99\x55\x11")
            future_ts = anchor_p.stat().st_mtime + 10.0
            os.utime(anchor_p, (future_ts, future_ts))
            proc_stale = subprocess.run(
                [sys.executable, str(ENGINE_DIR / "tvc_ops.py"), "verify-wave2", "--project-dir", str(proj), "--spec", str(spec_p)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc_stale.returncode, 2)
            self.assertIn("STALE_CHILD", proc_stale.stdout + proc_stale.stderr)

            # --mark-429 without exit-code/reason evidence MUST be refused
            hfile = proj / "health.json"
            self.assertEqual(tvc_ops.main(["probe-backends", "--health-file", str(hfile), "--mark-429", "gemini_app_image"]), 2)
            self.assertEqual(tvc_ops.main(["probe-backends", "--health-file", str(hfile), "--mark-429", "invalid_backend", "--exit-code", "20"]), 2)

            # Corrupt JSON backup protection on dispatch_manifest & registry
            mf_p = proj / "docs" / "dispatch_manifest.json"
            mf_p.write_text("{corrupt_json", encoding="utf-8")
            with self.assertRaises(ValueError):
                engine.update_dispatch_manifest(proj / "docs", "wave1", [])
            self.assertGreaterEqual(len(list((proj / "docs").glob("dispatch_manifest.corrupt.*.json"))), 1)

            reg_p = proj / "corrupt_registry.json"
            reg_p.write_text("{broken_reg", encoding="utf-8")
            with self.assertRaises((ValueError, RuntimeError, SystemExit)):
                tvc_ops._load_registry_raw(reg_p)
            self.assertGreaterEqual(len(list(proj.glob("corrupt_registry.corrupt.*.json"))), 1)

    def test_29_polyphone_dict_fixes_and_sandhi_candidates(self) -> None:
        self.assertNotIn("熨", engine.POLYPHONE_DICT)
        self.assertIn("熨帖", engine.POLYPHONE_DICT)
        self.assertIn("yù tiē", engine.POLYPHONE_DICT["熨帖"])
        self.assertIn("熨烫", engine.POLYPHONE_DICT)
        self.assertIn("yùn tàng", engine.POLYPHONE_DICT["熨烫"])

        for bare in ("盛", "磨", "坊"):
            self.assertNotIn(bare, engine.POLYPHONE_DICT, f"Over-broad bare key '{bare}' must be removed")

        self.assertIn("shěng", engine.POLYPHONE_DICT["省服"])
        self.assertIn("ké", engine.POLYPHONE_DICT["脆壳"])
        self.assertIn("báo", engine.POLYPHONE_DICT["薄脆"])

        sandhi = engine.detect_sandhi_candidates("老省服，懂老手艺，小碗盛满")
        self.assertGreaterEqual(len(sandhi), 1, f"Expected sandhi candidates, got: {sandhi}")

    def test_30_format_luxury_card_universal_newline_and_swift_3line_and_cover_verbs(self) -> None:
        # 1. All 8 archetypes unify ' / ' -> '\n'
        for arch in engine.ARCHETYPE_PROFILES:
            out = engine.format_luxury_card_text("干邑棕 / 雪茄叶 / 焦糖麂皮", arch)
            self.assertEqual(out, "干邑棕\n雪茄叶\n焦糖麂皮", f"Archetype {arch} failed universal newline formatting")

        # 2. Swift end-to-end render: 3-line Track B on bright white background + dynamic cover verb '穿不起' without cover_config
        swift_src = (ENGINE_DIR / "tvc_render_engine.swift").read_text(encoding="utf-8")
        self.assertIn("deriveCoverHighlight", swift_src)
        self.assertNotIn("fatalError(", swift_src, "Swift engine must have ZERO fatalError() calls")

        with tempfile.TemporaryDirectory(prefix="tvc_v31_swift_") as td:
            proj = Path(td)
            spec = copy.deepcopy(self.base_spec)
            spec.pop("cover_config", None)
            spec["titles"]["outer_title"] = "如何把东北大花袄拍得让人穿不起？"
            spec["titles"]["inner_title"] = "如何把东北大花袄拍得让人穿不起"
            spec["acts"][0]["shots"][4]["luxury_card"] = "干邑棕 / 雪茄叶 / 焦糖麂皮"
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            res = compiler.compile_package(spec, proj, registry_path=None)
            tl = res["timeline"]["timeline_25fps"]
            # Render preview frame of the 3-line Track B shot on pure bright white PNG (#F5F5F5)
            card_shot = next(e for e in tl["events"] if e.get("event_type") == "shot" and "焦糖麂皮" in str((e.get("luxury_card_cue") or {}).get("text", "")))
            self.assertEqual(card_shot["luxury_card_cue"]["text"].count("\n"), 2)
            _make_dummy_png(proj / card_shot["image_rel"], 1920, 1080, rgb=b"\xf5\xf5\xf5")
            # Cover hero image
            _make_dummy_png(proj / "assets" / "anchors" / "ANCHOR_PROP_01.jpg", 1920, 1080, rgb=b"\x30\x24\x20")

            mid_frame = (card_shot["start_frame"] + card_shot["end_frame"]) // 2
            out_preview = proj / "preview_3line.jpg"
            proc_p = subprocess.run(
                [sys.executable, str(ENGINE_DIR / "tvc_compile_renderer.py"), "preview-frame", "--project-dir", str(proj), "--frame", str(mid_frame), "--out", str(out_preview)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc_p.returncode, 0, f"Swift 3-line preview-frame failed: {proc_p.stdout}\n{proc_p.stderr}")
            self.assertTrue(out_preview.is_file())
            self.assertEqual(tvc_ops.read_image_dims_stdlib(out_preview), (1920, 1080))

            # Render dual covers with NO cover_config (auto-derives '穿不起' from outer_title)
            proc_c = subprocess.run(
                [sys.executable, str(ENGINE_DIR / "tvc_compile_renderer.py"), "render-covers", "--project-dir", str(proj), "--spec", str(spec_p)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc_c.returncode, 0, f"Swift render-covers failed: {proc_c.stdout}\n{proc_c.stderr}")
            covers_16x9 = list(proj.glob("*-16x9.jpg"))
            covers_4x3 = list(proj.glob("*-4x3.jpg"))
            self.assertEqual(len(covers_16x9), 1)
            self.assertEqual(len(covers_4x3), 1)
            self.assertEqual(tvc_ops.read_image_dims_stdlib(covers_16x9[0]), (1920, 1080))
            self.assertEqual(tvc_ops.read_image_dims_stdlib(covers_4x3[0]), (1440, 1080))

    def test_31_jianying_zero_frame_transition_clip_cache_sig_and_mux_only_guard(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v31_eng_") as td:
            proj = Path(td)
            spec = copy.deepcopy(self.base_spec)
            spec["transition_style"] = "seamless_match_cut"
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            res = compiler.compile_package(spec, proj, registry_path=None)
            tl = res["timeline"]["timeline_25fps"]

            # 1. Jianying export skips 0-frame seamless_match_cut without crash
            for ev in tl["events"]:
                if ev["event_type"] == "shot":
                    _make_dummy_png(proj / ev["image_rel"], 64, 36)
                    if ev.get("end_image_rel"):
                        _make_dummy_png(proj / ev["end_image_rel"], 64, 36)
                    if ev.get("wav_a_rel"):
                        _make_dummy_wav(proj / ev["wav_a_rel"], dur_sec=0.5)
                    if ev.get("wav_b_rel"):
                        _make_dummy_wav(proj / ev["wav_b_rel"], dur_sec=0.5)
            a_cues, b_cues = tvc_jianying_exporter.extract_dual_srt_cues(tl)
            srt_chk = tvc_jianying_exporter.validate_srt_mutual_exclusion(a_cues, b_cues)
            _, rep = tvc_jianying_exporter.export_jianying_draft(proj, tl, spec, "zero_frame_draft", a_cues, b_cues, srt_chk)
            self.assertTrue(rep["zero_negative_duration"])

            # 2. _tmp_clip_frames .source_sig invalidation & timeline_25fps.json NEVER mutated in-place
            clip_p = proj / "assets" / "clips" / "S01.mp4"
            clip_p.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [engine.FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=320x180:d=0.4:r=25", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip_p)],
                stdin=subprocess.DEVNULL, check=True,
            )
            tl["events"][0]["video_clip_rel"] = "assets/clips/S01.mp4"
            tl_p = proj / "timeline_25fps.json"
            orig_tl_text = json.dumps(tl, ensure_ascii=False, indent=2)
            tl_p.write_text(orig_tl_text, encoding="utf-8")

            n_clips, temp_tl = tvc_compile_renderer.pre_extract_clips(proj, tl_p)
            self.assertEqual(n_clips, 1)
            self.assertIsNotNone(temp_tl)
            self.assertEqual(tl_p.read_text(encoding="utf-8"), orig_tl_text, "pre_extract_clips must NOT mutate timeline_25fps.json in-place!")
            sig_p = proj / "_tmp_clip_frames" / "S01" / ".source_sig"
            self.assertTrue(sig_p.is_file())
            sig1 = sig_p.read_text(encoding="utf-8")

            # Overwrite clip with different duration/size -> .source_sig MUST refresh
            subprocess.run(
                [engine.FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=blue:s=320x180:d=0.8:r=25", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip_p)],
                stdin=subprocess.DEVNULL, check=True,
            )
            tvc_compile_renderer.pre_extract_clips(proj, tl_p)
            sig2 = sig_p.read_text(encoding="utf-8")
            self.assertNotEqual(sig1, sig2, ".source_sig must update when source clip changes")

            # 3. mux-only refuses when visual hash mismatches AND when duration drift > 0.12s
            visual_mp4 = proj / "assets" / "video_1080p25_visual.mp4"
            subprocess.run(
                [engine.FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=320x180:d=2.0:r=25", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(visual_mp4)],
                stdin=subprocess.DEVNULL, check=True,
            )
            _make_dummy_wav(proj / "assets" / "audio" / "master_14lufs.wav", dur_sec=2.0)
            state_p = proj / tvc_compile_renderer.VISUAL_STATE_REL
            state_p.parent.mkdir(parents=True, exist_ok=True)
            state_p.write_text(json.dumps({"timeline_visual_hash": "deadbeef_stale"}), encoding="utf-8")
            self.assertEqual(tvc_compile_renderer.mux_only_guarded(proj, tl_p, spec_p), 2, "mux-only must refuse stale visual hash!")

            # Matching visual hash but audio duration drifted by 0.5s (> 0.12s) -> STILL refuse exit 2
            cur_hash = tvc_compile_renderer.compute_timeline_visual_hash(proj, json.loads(tl_p.read_text(encoding="utf-8")))
            state_p.write_text(json.dumps({"timeline_visual_hash": cur_hash}), encoding="utf-8")
            _make_dummy_wav(proj / "assets" / "audio" / "master_14lufs.wav", dur_sec=2.5)
            self.assertEqual(tvc_compile_renderer.mux_only_guarded(proj, tl_p, spec_p), 2, "mux-only must refuse >0.12s duration drift!")

    def test_32_schema_compact_sync_and_l3_zero_poisoning(self) -> None:
        schema_md = SKILL_ROOT / "references" / "spec-schema-compact.md"
        sc_text = schema_md.read_text(encoding="utf-8")
        self.assertLessEqual(len(sc_text.splitlines()), 95)
        self.assertNotIn("prop_absent", sc_text)
        for required_tok in ("allow_prop_metamorphosis", "cover_config", "parent_anchor_id", "prior_frame_ref", "--print-schema"):
            self.assertIn(required_tok, sc_text)

        banned_poison = re.compile(
            r"(?<![a-z_])(Herm[eè]s|CHANEL|Balenciaga|Loro\s+Piana|Cartier|Cassina|"
            r"Patek\s+Philippe|A\.\s*Lange|Santa\s+Maria\s+Novella|Aesop|"
            r"Sotheby's|Vogue\s+Italia|razor-thin)(?![a-z_])",
            re.IGNORECASE,
        )
        for md in sorted((SKILL_ROOT / "references").glob("*.md")):
            hits = [m.group(0) for m in banned_poison.finditer(md.read_text(encoding="utf-8"))]
            self.assertEqual(hits, [], f"L3 reference {md.name} contains poisoned tokens: {hits}")

        self.assertTrue((REPO_ROOT / "AGENTS.md").is_file())
        self.assertTrue((REPO_ROOT / ".github" / "workflows" / "ci.yml").is_file())

    def test_33_audit_wavs_stdlib_pcm_gate_and_qa_extract_frames_8_sheet(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tvc_v31_pcm_qa_") as td:
            proj = Path(td)
            # 1. Pure-stdlib PCM silence detection
            silent_wav = proj / "silent.wav"
            with wave.open(str(silent_wav), "wb") as wf:
                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000)
                wf.writeframes(b"\x00\x00" * 48000)
            rep_sil = tvc_ops._analyze_wav_pcm_stdlib(silent_wav, "这是一句正常旁白")
            self.assertFalse(rep_sil["ok"], f"Silent WAV must fail PCM gate: {rep_sil}")

            # 2. Pure-stdlib PCM peak clipping detection
            clip_wav = proj / "clipped.wav"
            with wave.open(str(clip_wav), "wb") as wf:
                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000)
                wf.writeframes(struct.pack("<h", 32767) * 24000 + struct.pack("<h", -32768) * 24000)
            rep_clip = tvc_ops._analyze_wav_pcm_stdlib(clip_wav, "这是一句正常旁白")
            self.assertFalse(rep_clip["ok"], f"Clipped WAV must fail PCM gate: {rep_clip}")
            self.assertIn("clip", str(rep_clip.get("reason", "")).lower())

            # 3. CJK speech-rate boundary detection (>7.5 chars/sec -> WARN)
            fast_wav = _make_dummy_wav(proj / "fast.wav", dur_sec=1.0)
            rep_fast = tvc_ops._analyze_wav_pcm_stdlib(fast_wav, "如何把东北大花袄拍得让人真穿不起的极致反差大片")
            self.assertTrue(len(rep_fast.get("warnings", [])) > 0 or not rep_fast["ok"], f"Speech rate >7.5 chars/s must flag warning: {rep_fast}")

            # 4. --asr with nonexistent model degrades gracefully with WARN (no crash, no download)
            spec = copy.deepcopy(self.base_spec)
            spec_p = proj / "spec.json"
            spec_p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            for sec in [spec["cold_open"], *spec["acts"]]:
                for sh in sec["shots"]:
                    sid = sh["shot_id"]
                    if sh.get("director_vo"):
                        _make_dummy_wav(proj / "redub_kit" / "new_vo" / f"{sid}_A.wav", dur_sec=max(1.2, len(sh["director_vo"]) / 4.5))
                    if sh.get("luxury_vo"):
                        _make_dummy_wav(proj / "redub_kit" / "new_vo" / f"{sid}_B.wav", dur_sec=max(1.2, len(sh["luxury_vo"]) / 4.0))
            proc_asr = subprocess.run(
                [sys.executable, str(ENGINE_DIR / "tvc_ops.py"), "audit-wavs", "--project-dir", str(proj), "--spec", str(spec_p), "--asr", "--asr-model", str(proj / "missing_ggml.bin")],
                capture_output=True, text=True,
            )
            self.assertEqual(proc_asr.returncode, 0, f"--asr missing model must gracefully WARN & pass: {proc_asr.stdout}\n{proc_asr.stderr}")
            self.assertIn("WARN", proc_asr.stdout + proc_asr.stderr)

            # 5. qa-extract-frames extracts 8 frames from an MP4 into docs/qa_render_G4_sheet.jpg
            mp4_p = proj / "demo.mp4"
            subprocess.run(
                [engine.FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mp4_p)],
                stdin=subprocess.DEVNULL, check=True,
            )
            rc_qa = tvc_ops.main(["qa-extract-frames", "--project-dir", str(proj), "--mp4", str(mp4_p)])
            self.assertEqual(rc_qa, 0)
            qa_sheet = proj / "docs" / "qa_render_G4_sheet.jpg"
            self.assertTrue(qa_sheet.is_file())
            w, h = tvc_ops.read_image_dims_stdlib(qa_sheet)
            self.assertGreater(w, 640)
            self.assertGreater(h, 360)

    @unittest.skipUnless(os.environ.get("TVC_REAL_SPECS_DIR"), "Set TVC_REAL_SPECS_DIR to verify historical real specs")
    def test_34_historical_real_specs_zero_regression(self) -> None:
        self.assertEqual(verify_real_specs(), 0)


def verify_real_specs() -> int:
    """Non-destructive regression verification across historical real spec.json files (writes only to /tmp)."""
    env_dir = os.environ.get("TVC_REAL_SPECS_DIR", "").strip()
    if not env_dir:
        print("SKIP: TVC_REAL_SPECS_DIR is not set.", file=sys.stderr)
        return 0
    base_dir = Path(env_dir)
    if not base_dir.is_dir():
        print(f"ERROR: real specs base dir not found: {base_dir}", file=sys.stderr)
        return 2
    specs = sorted(base_dir.glob("*/spec.json"))
    if len(specs) == 0:
        print(f"ERROR: no */spec.json found under {base_dir}", file=sys.stderr)
        return 2

    failures = 0
    with tempfile.TemporaryDirectory(prefix="tvc_v31_realspecs_") as td:
        for idx, sp in enumerate(specs, start=1):
            spec_data = json.loads(sp.read_text(encoding="utf-8"))
            cliches = engine.scan_positive_cliches(spec_data)
            comps = engine.scan_competitor_brands(spec_data)
            out_dir = Path(td) / f"ep_{idx:02d}"
            result = compiler.compile_package(spec_data, out_dir, registry_path=None)
            tl = result["timeline"]
            rc4 = next(c for c in tl["checks"] if "RC-4" in c["metric"])
            hard_fails = [c["metric"] for c in tl["hard_failures"]]
            ok = (len(cliches) == 0) and (len(comps) == 0) and (rc4["status"] == "PASS") and (len(hard_fails) == 0)
            if not ok:
                failures += 1
            print(
                f"{'🟢' if ok else '🔴'} [{idx}/{len(specs)}] {sp.parent.name} | cliches={len(cliches)} | comp_brands={len(comps)} | "
                f"A={tl['track_a_cjk_chars']}/B={tl['track_b_cjk_chars']} | dur={tl['total_duration_sec']:.1f}s | "
                f"hard_fails={hard_fails or 'NONE'}"
            )
    print(f"\nReal-Spec Regression Summary: {len(specs) - failures}/{len(specs)} ZERO false-positive PASS")
    return 0 if failures == 0 else 2


if __name__ == "__main__":
    if "--verify-real-specs" in sys.argv:
        raise SystemExit(verify_real_specs())
    unittest.main()
