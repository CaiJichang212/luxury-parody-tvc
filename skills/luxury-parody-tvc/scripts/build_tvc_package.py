#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.1 — Pure-Stdlib 25fps Production Asset Compiler
Compiles a validated `spec.json` into 5 industrial deliverables:
  1. 01_director_storyboard.md
  2. 02_aigc_prompts_pack.md
  3. 03_director_narration.srt
  4. 04_luxury_slogan_cards.srt
  5. timeline_25fps.json (unified SSOT schema)

Zero third-party pip dependencies (Python 3 standard library only).
"""

import argparse
import copy
import datetime as dt
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))

from engine import (  # noqa: E402
    ARCHETYPE_PROFILES as ARCHETYPE_PRESETS,
    B_TRACK_PAUSE_DIRECTIVE_RE,
    CAVIAR_CLICHE_PATTERNS,
    DEFAULT_MAX_DURATION_SEC,
    DEFAULT_MIN_DURATION_SEC,
    FPS,
    HEIGHT,
    TRANSITION_PALETTES as TRANSITION_PRESETS,
    VALID_ARCHETYPES,
    VALID_NAMING_ALGORITHMS,
    VERSION,
    WIDTH,
    detect_is_caviar_topic as is_caviar_related_spec,
    detect_is_french_caviar_topic as is_french_caviar_spec,
    detect_sandhi_candidates,
    discover_registry_path,
    format_luxury_card_text,
    match_polyphones,
    sanitize_prompt as prompt_sanitizer,
    scan_competitor_brands,
    scan_positive_cliches,
    strip_negative_clauses as _strip_negative_clauses,
    strip_trailing_punct,
)

# Empirical TTS Duration Budgeter constants (RC-2)
EST_RATE_A_CJK = 4.10       # Track A director VO: ~4.10 CJK chars/sec
EST_RATE_B_CJK = 1.95       # Track B luxury VO: ~1.95 CJK chars/sec
EST_RATE_EN_WORDS = 2.10    # Foreign/English words/sec
PAD_A_SEC = 0.24
PAD_B_SEC = 0.40
PAD_HYBRID_SEC = 0.48
PAD_ENDCARD_SEC = 1.10

# MC-12 A/B track hard CJK budgets & S01 cold-open thresholds
MAX_TRACK_A_CJK = 415
MAX_TRACK_B_CJK = 70
S01_MIN_SEC = 2.80
S01_MAX_SEC = 4.20
S01_MAX_CJK = 18
TRACK_B_SINGLE_LINE_WARN_MAX = 12

RE_CJK = re.compile(r"[\u4e00-\u9fff]")
RE_EN_WORD = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?")
RE_ANCHOR_TOKEN = re.compile(r"(?:[\(（\[【]\s*ANCHOR_[A-Z0-9_]+\s*[\)）\]】]|\bANCHOR_[A-Z0-9_]+\b)")
RE_CHAR_NO_JEWELRY = re.compile(
    r"bare\s*wrists?|no\s*watch|no\s*jewelry|no\s*rings?|无手表|无表|无首饰|无戒指|裸腕|禁配饰",
    re.IGNORECASE,
)
RE_CHAR_ANTI_PLASTIC = re.compile(
    r"skin\s*pores?|realistic\s*skin|natural\s*skin|film\s*grain|kodak|portra|vision3|no\s*plastic|zero\s*cgi|去塑料|真实皮肤|毛孔|胶片",
    re.IGNORECASE,
)
RE_WINTER_OR_GLOVE_CHAR = re.compile(
    r"gloves?|mittens?|winter\s+coat|padded\s+(?:cotton\s+)?coat|down\s+jacket|fur\s+cuff|long\s+winter\s+sleeves|手套|冬装|棉袄|大花袄|羽绒服|护腕|袖口遮腕",
    re.IGNORECASE,
)
RE_THIN_PAPER_BLADE_TOPIC = re.compile(
    r"宣纸|纸张|草纸|餐巾纸|卷纸|刀片|剃须刀|金箔|银箔|锡箔|海苔|紫菜|豆腐皮|千张|春卷皮|饺子皮|\b(?:paper|blade|razor|foil|wafer|parchment|nori)\b",
    re.IGNORECASE,
)
RE_ANTI_PHYSICS_FLAT_NEG = re.compile(
    r"\b(?:never|no|not|avoid|without)\s+(?:a\s+|an\s+)?(?:razor|paper)[-\s]?thin\b",
    re.IGNORECASE,
)
RE_PAPER_THIN_CURED_SLICE = re.compile(
    r"\d+(?:\.\d+)?\s*mm\s+paper[-\s]?thin\s+[^.,;]*\bslices?\b",
    re.IGNORECASE,
)
RE_RAZOR_THIN = re.compile(r"\brazor[-\s]?thin\b", re.IGNORECASE)
RE_PAPER_THIN = re.compile(r"\bpaper[-\s]?thin\b", re.IGNORECASE)
RE_ZH_CORE_STRIP = re.compile(r"[\s，,。\.！？!?;；：:、'\"“”‘’《》【】\[\]()（）—\-·…~～]+")


def _normalize_zh_core(text: str) -> str:
    return RE_ZH_CORE_STRIP.sub("", (text or "").strip())


def _is_ultra_thin_paper_or_blade_topic(spec: Dict[str, Any]) -> bool:
    humble = spec.get("humble_item") or {}
    titles = spec.get("titles") or {}
    blob = " ".join(
        str(x or "")
        for x in (
            spec.get("topic"),
            spec.get("product_name"),
            spec.get("project_slug"),
            humble.get("name"),
            humble.get("regional_nickname"),
            titles.get("outer_title"),
            titles.get("inner_title"),
        )
    )
    return bool(RE_THIN_PAPER_BLADE_TOPIC.search(blob))


def _scan_anti_physics_flattening_anchors(spec: Dict[str, Any]) -> List[str]:
    """
    Scan primary & secondary anchor `prompt_en` fields for anti-physics flattening words
    (`razor-thin` / `paper-thin`) that collapse food crusts or thick garments in diffusion models.
    Exempts explicit negative clauses (`NEVER paper-thin`, `never paper-thin`), ultra-thin
    paper/blade subjects, and explicitly dimensioned translucent cured-meat slices (`2mm paper-thin ... slices`).
    """
    if _is_ultra_thin_paper_or_blade_topic(spec):
        return []

    anchors = spec.get("anchors") or {}
    anchor_prompts: List[Tuple[str, str]] = []
    for key in ("prop_anchor", "character_anchor"):
        anc = anchors.get(key)
        if isinstance(anc, dict) and str(anc.get("prompt_en") or "").strip():
            aid = str(anc.get("id") or key).strip()
            anchor_prompts.append((aid, str(anc["prompt_en"])))
    for idx, sa in enumerate(anchors.get("secondary_anchors") or []):
        if isinstance(sa, dict) and str(sa.get("prompt_en") or "").strip():
            aid = str(sa.get("id") or f"secondary[{idx}]").strip()
            anchor_prompts.append((aid, str(sa["prompt_en"])))

    hits: List[str] = []
    for aid, raw_prompt in anchor_prompts:
        cleaned = _strip_negative_clauses(raw_prompt)
        cleaned = RE_ANTI_PHYSICS_FLAT_NEG.sub("", cleaned)
        for m in RE_RAZOR_THIN.finditer(cleaned):
            hits.append(f"{aid}:{m.group(0)}")
        cleaned_no_cured_slice = RE_PAPER_THIN_CURED_SLICE.sub("", cleaned)
        for m in RE_PAPER_THIN.finditer(cleaned_no_cured_slice):
            hits.append(f"{aid}:{m.group(0)}")
    return hits


def build_schema_summary() -> Dict[str, Any]:
    """Return compact authoritative JSON skeleton and compiler thresholds for `--print-schema`."""
    return {
        "compiler_version": VERSION,
        "timeline_schema_version": "2.0",
        "thresholds": {
            "fps": FPS,
            "resolution": f"{WIDTH}x{HEIGHT}",
            "duration_bounds_sec": {"min": DEFAULT_MIN_DURATION_SEC, "max": DEFAULT_MAX_DURATION_SEC},
            "s01_duration_sec": {"min": S01_MIN_SEC, "max": S01_MAX_SEC},
            "s01_max_cjk": S01_MAX_CJK,
            "shot_count": {"min": 32, "max": 45},
            "asl_sec": {"min": 2.20, "max": 6.00},
            "regular_shot_sec": {"min": 1.50, "max": 6.00},
            "act_duration_sec": {"min": 15.0, "max": 55.0},
            "luxury_ratio_pct": {"min": 10.0, "max": 35.0},
            "max_track_a_cjk": MAX_TRACK_A_CJK,
            "max_track_b_cjk": MAX_TRACK_B_CJK,
            "est_rate_a_cjk_per_sec": EST_RATE_A_CJK,
            "est_rate_b_cjk_per_sec": EST_RATE_B_CJK,
            "bilibili_title_chars": {"min": 35, "max": 55},
            "track_b_single_line_warn_max_chars": TRACK_B_SINGLE_LINE_WARN_MAX,
            "valid_archetypes": list(VALID_ARCHETYPES),
            "valid_transition_presets": list(TRANSITION_PRESETS.keys()),
            "valid_naming_algorithms": sorted(VALID_NAMING_ALGORITHMS),
        },
        "gate_tiers": {
            "ERROR": "Hard gate (exit 3, zero disk writes under --strict): structural schema, S01<=18字 & core-word match, mode=director forbids luxury_card, end_frame_prompt_en requires explicit end_anchor_refs list, anti-physics razor-thin/paper-thin in anchors, duration/TTS RC-2, shot/act/ASL/B-ratio, RC-4 cliches & registry, RC-5 geometry lock, MC-12 competitor brands/CJK caps/B-pause, 0ms SRT overlap.",
            "WARN": "Soft gate (exit 0, structured output): rhetoric_formulas<2, S01 omits leading '如何', winter/gloved char missing bare wrists, empty terroir_research.real_facts, single-line Track B luxury_card >12 chars, consecutive tone-3 sandhi candidates.",
            "INFO": "Informational only (exit 0): auto-detected polyphone dictionary hits & compatibility notes.",
        },
        "skeleton": {
            "project_slug": "snake_case_slug",
            "duration_bounds_sec": {"min": DEFAULT_MIN_DURATION_SEC, "max": DEFAULT_MAX_DURATION_SEC},
            "humble_item": {
                "name": "物品真名",
                "price_cny": "9.9元",
                "regional_nickname": "地域俗称",
                "physical_traits": ["物理特征1"],
                "cheap_pain_points": ["平价痛点1"],
            },
            "titles": {
                "outer_title": "如何把X拍得吃不起/穿不起/买不起的样子？",
                "inner_title": "如何把地域俗称  拍得吃不起/穿不起/买不起的样子",
                "bilibili_title": "(optional 35-55 chars)",
            },
            "cover_config": {
                "headline_1": "把X",
                "headline_2_prefix": "拍成",
                "headline_2_highlight": "穿不起",
                "seal_text": "地域俗称",
            },
            "cover_hero_prompt_en": "16:9 hero cover prompt with left 45% & bottom-right 22%x28% clean dark safe zones...",
            "archetype": "one of valid_archetypes",
            "transition_style": {"preset": "one of valid_transition_presets"},
            "brand_vi": {
                "naming_algorithm": "one of valid_naming_algorithms",
                "brand_name_cn": "伪奢牌中文名",
                "brand_name_en": "PSEUDO LUXURY · ORIGIN",
                "closing_slogan": "第一句 / 第二句",
                "endcard_has_baked_slogan": False,
                "logo_design": "落版视觉设计说明",
                "logo_prompt_en": "Left 2/3 negative space endcard prompt...",
            },
            "terroir_research": {
                "real_facts": ["核验过的真实风土/工艺事实1"],
                "polyphone_pronunciations": [{"term": "词条", "pinyin": "pīn yīn", "note": "说明"}],
            },
            "anchors": {
                "prop_anchor": {
                    "id": "ANCHOR_PROP_01",
                    "name": "主道具名称",
                    "mandatory_geometry_tokens": ["token1", "token2"],
                    "visual_lock_rules": "几何/材质锁定规则",
                    "prompt_en": "White-background turnaround prompt...",
                },
                "character_anchor": {
                    "id": "ANCHOR_CHAR_01",
                    "name": "主角色名称",
                    "visual_lock_rules": "bare wrists, NO watch, NO jewelry, realistic skin pores...",
                    "prompt_en": "Neutral-gray character turnaround prompt...",
                },
                "secondary_anchors": [
                    {
                        "id": "ANCHOR_SUB_01",
                        "name": "副锚名称",
                        "parent_anchor_id": "ANCHOR_PROP_01",
                        "visual_lock_rules": "与主锚一致的厚度/肌理锁",
                        "prompt_en": "Secondary anchor prompt...",
                    }
                ],
            },
            "cold_open": {
                "act_title": "序幕：黄金冷开场",
                "bgm_cue": "零BGM纯干声",
                "shots": [
                    {
                        "shot_id": "S01",
                        "duration_sec": 3.8,
                        "mode": "director",
                        "shot_scale": "全景 (WS)",
                        "camera_motion": "固定微呼吸",
                        "visual_description": "画面描述",
                        "anchor_refs": ["ANCHOR_PROP_01"],
                        "director_vo": "与 titles.inner_title 声画核心词一致 (<=18字)",
                        "luxury_vo": "",
                        "luxury_card": "",
                        "image_prompt_en": "16:9 cinema frame prompt...",
                        "i2v_motion_prompt_en": "Single controlled camera motion...",
                    }
                ],
            },
            "acts": [
                {
                    "act_id": "ACT_1",
                    "act_title": "第一幕",
                    "bgm_cue": "配乐指令",
                    "is_montage_act": False,
                    "rhetoric_formulas": ["修辞公式1", "修辞公式2"],
                    "shots": [
                        {
                            "shot_id": "S02",
                            "duration_sec": 4.0,
                            "mode": "director | luxury | hybrid | silent",
                            "shot_scale": "近景 (CU)",
                            "camera_motion": "缓慢推镜",
                            "visual_description": "画面描述",
                            "anchor_refs": ["ANCHOR_PROP_01"],
                            "prior_frame_ref": "(optional previous shot_id)",
                            "end_anchor_refs": "(required list when end_frame_prompt_en is set, e.g. [] or ['ANCHOR_PROP_01'])",
                            "allow_prop_metamorphosis": False,
                            "director_vo": "",
                            "luxury_vo": "",
                            "luxury_card": "仅 luxury/hybrid 可填，双行用 ' / ' 或 '\\n'",
                            "image_prompt_en": "First-frame prompt...",
                            "end_frame_prompt_en": "(optional match-cut end frame prompt)",
                            "i2v_motion_prompt_en": "Motion prompt...",
                        }
                    ],
                }
            ],
        },
    }


class SpecValidationError(Exception):
    """Raised when spec.json violates structural integrity constraints."""


def frames_to_mmss_cs(frames: int) -> str:
    total_cs = round((frames * 100) / FPS)
    mins, rem_cs = divmod(total_cs, 6000)
    secs, cs = divmod(rem_cs, 100)
    return f"{mins:02d}:{secs:02d}.{cs:02d}"


def frames_to_smpte(frames: int) -> str:
    total_sec, ff = divmod(frames, FPS)
    hrs, rem = divmod(total_sec, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}:{ff:02d}"


def frames_to_srt_ts(frames: int) -> str:
    total_ms = round((frames * 1000) / FPS)
    hrs, rem_ms = divmod(total_ms, 3_600_000)
    mins, rem_ms = divmod(rem_ms, 60_000)
    secs, ms = divmod(rem_ms, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def count_cjk_chars(text: str) -> int:
    return len(RE_CJK.findall(text or ""))


def count_en_words(text: str) -> int:
    return len(RE_EN_WORD.findall(text or ""))


def is_foreign_text(text: str, explicit_lang: str = "") -> bool:
    lang = (explicit_lang or "").strip().lower()
    if lang:
        return not lang.startswith("zh")
    cjk = count_cjk_chars(text)
    en = count_en_words(text)
    return en > 0 and cjk == 0


def estimate_vo_duration_sec(text: str, track: str = "A") -> float:
    """Empirical TTS spoken-duration estimator (RC-2)."""
    clean = (text or "").strip()
    if not clean:
        return 0.0
    cjk = count_cjk_chars(clean)
    en = count_en_words(clean)
    rate_cjk = EST_RATE_A_CJK if track.upper() == "A" else EST_RATE_B_CJK
    est = (cjk / rate_cjk) + (en / EST_RATE_EN_WORDS)
    return round(est, 3)


def split_director_vo_cues(
    text: str, start_frame: int, end_frame: int, max_chars: int = 17
) -> List[Tuple[int, int, str]]:
    """
    Splits long director narration lines into CapCut-friendly clean single-line cues
    without trailing punctuation, allocating frame spans proportionally by character length.
    """
    raw = text.strip()
    if not raw:
        return []
    total_frames = max(1, end_frame - start_frame)

    # Remove speaker stage tags like [导演VO] if accidentally included
    raw = re.sub(r"^[\[【][^\]】]{1,12}[\]】]\s*", "", raw)

    if len(strip_trailing_punct(raw)) <= max_chars or total_frames < int(1.4 * FPS):
        cleaned = strip_trailing_punct(raw)
        return [(start_frame, end_frame, cleaned)] if cleaned else []

    parts = [
        strip_trailing_punct(p)
        for p in re.split(r"[。！？；，、：:\n]+", raw)
        if strip_trailing_punct(p)
    ]
    if len(parts) <= 1:
        cleaned = strip_trailing_punct(raw)
        return [(start_frame, end_frame, cleaned)] if cleaned else []

    # Merge ultra-short interjections (<=3 chars like "对" / "记住") into neighbor
    merged: List[str] = []
    carry = ""
    for p in parts:
        candidate = f"{carry}  {p}".strip() if carry else p
        if len(candidate) <= 3:
            carry = candidate
        else:
            merged.append(candidate)
            carry = ""
    if carry:
        if merged:
            merged[-1] = f"{merged[-1]}  {carry}"
        else:
            merged.append(carry)

    # Further merge if frame allocation would make any cue shorter than 15 frames (0.60s)
    min_cue_frames = 15
    while len(merged) > 1 and total_frames // len(merged) < min_cue_frames:
        pair_idx = min(
            range(len(merged) - 1),
            key=lambda i: len(merged[i]) + len(merged[i + 1]),
        )
        merged[pair_idx] = f"{merged[pair_idx]} {merged[pair_idx + 1]}"
        del merged[pair_idx + 1]

    total_chars = sum(max(1, len(seg)) for seg in merged)
    cues: List[Tuple[int, int, str]] = []
    cursor = start_frame
    for idx, seg in enumerate(merged):
        if idx == len(merged) - 1:
            seg_end = end_frame
        else:
            ratio = max(1, len(seg)) / total_chars
            alloc = max(min_cue_frames, round(total_frames * ratio))
            remaining_min = (len(merged) - 1 - idx) * min_cue_frames
            seg_end = min(end_frame - remaining_min, cursor + alloc)
        if seg_end <= cursor:
            seg_end = min(end_frame, cursor + 1)
        cues.append((cursor, seg_end, seg))
        cursor = seg_end
    return cues


def resolve_duration_bounds(
    spec: Dict[str, Any],
    cli_min: Optional[float] = None,
    cli_max: Optional[float] = None,
) -> Dict[str, float]:
    min_dur = DEFAULT_MIN_DURATION_SEC
    max_dur = DEFAULT_MAX_DURATION_SEC
    bounds = spec.get("duration_bounds_sec")
    if isinstance(bounds, dict):
        if isinstance(bounds.get("min"), (int, float)):
            min_dur = float(bounds["min"])
        if isinstance(bounds.get("max"), (int, float)):
            max_dur = float(bounds["max"])
    if cli_min is not None:
        min_dur = float(cli_min)
    if cli_max is not None:
        max_dur = float(cli_max)
    if min_dur <= 0 or max_dur <= min_dur:
        raise SpecValidationError(
            f"无效的时长上下限 `duration_bounds_sec`: min={min_dur}, max={max_dur}（需满足 0 < min < max）。"
        )
    return {"min": round(min_dur, 2), "max": round(max_dur, 2)}


def resolve_transition_style(
    spec: Dict[str, Any],
    archetype: str,
    compat_v1: bool = False,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Resolves transition preset from `transition_style`, `transition_preset`, or alias `shutter_style`.
    Zero 35mm_FILM_BURN_SHUTTER default; maps legacy/unknown presets to `noir_jcut` under `--compat-v1`.
    """
    compat_notes: List[str] = []
    raw_cfg: Any = spec.get("transition_style")
    if raw_cfg is None:
        raw_cfg = spec.get("transition_preset")
    if raw_cfg is None:
        raw_cfg = spec.get("shutter_style")

    default_preset = ARCHETYPE_PRESETS[archetype]["default_transition_preset"]

    raw_preset = ""
    overrides: Dict[str, Any] = {}
    if isinstance(raw_cfg, dict):
        raw_preset = str(raw_cfg.get("preset") or raw_cfg.get("name") or "").strip()
        overrides = raw_cfg
    elif isinstance(raw_cfg, str):
        raw_preset = raw_cfg.strip()

    if not raw_preset:
        preset_key = default_preset
    elif raw_preset in TRANSITION_PRESETS:
        preset_key = raw_preset
    else:
        if compat_v1:
            preset_key = "noir_jcut"
            compat_notes.append(
                f"兼容映射(--compat-v1)：旧版/未注册转场预设 `{raw_preset}` 已安全映射为无齿孔预设 `noir_jcut` (10f)。"
            )
        else:
            valid = ", ".join(TRANSITION_PRESETS.keys())
            raise SpecValidationError(
                f"无效的转场预设 `{raw_preset}`（已废弃旧版胶片齿孔转场），必须为 7 套无齿孔预设之一: {valid}。"
            )

    base = dict(TRANSITION_PRESETS[preset_key])
    resolved = {
        "preset": base["preset"],
        "frames": int(base["frames"]),
        "primary_hex": str(overrides.get("primary_hex") or base["primary_hex"]).strip(),
        "secondary_hex": str(overrides.get("secondary_hex") or base["secondary_hex"]).strip(),
        "flash_hex": str(overrides.get("flash_hex") or base["flash_hex"]).strip(),
        "description": str(overrides.get("description") or base["description"]).strip(),
        "foley_sfx": str(overrides.get("foley_sfx") or base["foley_sfx"]).strip(),
    }
    return resolved, compat_notes


def collect_defined_anchor_ids(anchors: Dict[str, Any]) -> Set[str]:
    ids: Set[str] = set()
    if isinstance(anchors.get("prop_anchor"), dict):
        ids.add(str(anchors["prop_anchor"].get("id") or "ANCHOR_PROP_01").strip())
    if isinstance(anchors.get("character_anchor"), dict):
        ids.add(str(anchors["character_anchor"].get("id") or "ANCHOR_CHAR_01").strip())
    for idx, sa in enumerate(anchors.get("secondary_anchors") or [], start=1):
        if isinstance(sa, dict):
            sid = str(sa.get("id") or f"ANCHOR_SUB_{idx:02d}").strip()
            if sid:
                ids.add(sid)
    return ids


def validate_and_normalize_spec(
    spec: Dict[str, Any],
    compat_v1: bool = False,
    min_duration_sec: Optional[float] = None,
    max_duration_sec: Optional[float] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """Validates required structural fields in spec.json and normalizes cold_open + acts."""
    errors: List[str] = []

    if not isinstance(spec, dict):
        raise SpecValidationError("根节点必须是 JSON Object。")

    # 1. Titles
    titles = spec.get("titles")
    if not isinstance(titles, dict):
        errors.append("缺少 `titles` 对象（需包含 `outer_title` 与 `inner_title`）。")
    else:
        if not str(titles.get("outer_title", "")).strip():
            errors.append("`titles.outer_title`（外部点击标题）不能为空。")
        if not str(titles.get("inner_title", "")).strip():
            errors.append("`titles.inner_title`（片内0秒偷换标题）不能为空。")

    # 2. Archetype (8 valid studio archetypes)
    archetype = str(spec.get("archetype", "")).strip()
    if archetype not in ARCHETYPE_PRESETS:
        valid_keys = ", ".join(sorted(ARCHETYPE_PRESETS.keys()))
        errors.append(f"`archetype` 无效（当前值: '{archetype}'），必须是以下 8 大美学母版之一: {valid_keys}。")

    # 3. Dual Anchors
    anchors = spec.get("anchors")
    if not isinstance(anchors, dict):
        errors.append("缺少 `anchors` 双锚点对象（需包含 `prop_anchor` 与 `character_anchor`）。")
    else:
        for key, label in [("prop_anchor", "道具锚点"), ("character_anchor", "角色锚点")]:
            anc = anchors.get(key)
            if not isinstance(anc, dict):
                errors.append(f"缺少 `anchors.{key}`（{label}）。")
            else:
                if not str(anc.get("name", "")).strip():
                    errors.append(f"`anchors.{key}.name` 不能为空。")
                if not str(anc.get("prompt_en", "")).strip():
                    errors.append(f"`anchors.{key}.prompt_en`（英文锚点生图提示词）不能为空。")

    # 4. Brand VI + naming_algorithm validation (RC-11 fix #1)
    brand_vi = spec.get("brand_vi")
    if not isinstance(brand_vi, dict):
        errors.append("缺少 `brand_vi` 伪奢牌视觉锤落版对象。")
    else:
        for req_k in ("brand_name_cn", "brand_name_en", "closing_slogan", "logo_design", "logo_prompt_en"):
            if not str(brand_vi.get(req_k, "")).strip():
                errors.append(f"`brand_vi.{req_k}` 不能为空。")
        naming_alg = str(brand_vi.get("naming_algorithm", "")).strip()
        if naming_alg not in VALID_NAMING_ALGORITHMS:
            valid_algs = ", ".join(sorted(VALID_NAMING_ALGORITHMS))
            errors.append(
                f"`brand_vi.naming_algorithm` 无效（当前值: '{naming_alg}'），必须是以下 4 种造牌算法之一: {valid_algs}。"
            )

    # 5. Cold Open & Acts normalization
    raw_cold_open = spec.get("cold_open")
    raw_acts = spec.get("acts")
    if not isinstance(raw_acts, list) or len(raw_acts) == 0:
        errors.append("`acts` 必须是非空分幕数组。")
        if errors:
            raise SpecValidationError("\n".join(f"  - {e}" for e in errors))

    acts_list = list(raw_acts)
    if raw_cold_open is None:
        first_act = acts_list[0]
        if isinstance(first_act, dict) and (
            first_act.get("is_cold_open") is True
            or str(first_act.get("act_id", "")).upper() in {"PROLOGUE", "COLD_OPEN", "ACT_0"}
        ):
            raw_cold_open = acts_list.pop(0)
        else:
            errors.append("缺少 `cold_open` 冷开场定义（请在顶层提供 `cold_open` 或将 `acts[0]` 标记 `is_cold_open: true`）。")

    if isinstance(raw_cold_open, dict):
        co_shots = raw_cold_open.get("shots")
        if not isinstance(co_shots, list) or len(co_shots) == 0:
            errors.append("`cold_open.shots` 必须包含至少 1 个破题镜头。")

    if len(acts_list) < 3 or len(acts_list) > 6:
        errors.append(f"正片分幕数量异常（当前 {len(acts_list)} 幕），王左式结构要求 4~5 幕（容差 3~6 幕）。")

    all_sections: List[Tuple[str, Dict[str, Any]]] = []
    if isinstance(raw_cold_open, dict):
        all_sections.append(("cold_open", raw_cold_open))
    for i, act in enumerate(acts_list, start=1):
        if not isinstance(act, dict):
            errors.append(f"`acts[{i - 1}]` 必须是对象。")
            continue
        all_sections.append((f"ACT_{i}", act))

    seen_shot_ids: Set[str] = set()
    for sec_tag, sec_obj in all_sections:
        shots = sec_obj.get("shots")
        if not isinstance(shots, list) or len(shots) == 0:
            errors.append(f"章节 `{sec_tag}` 的 `shots` 镜头列表不能为空。")
            continue
        for s_idx, shot in enumerate(shots, start=1):
            if not isinstance(shot, dict):
                errors.append(f"`{sec_tag}.shots[{s_idx - 1}]` 必须是对象。")
                continue
            sid = str(shot.get("shot_id", f"{sec_tag}_S{s_idx:02d}")).strip()
            if sid in seen_shot_ids:
                errors.append(f"存在重复的 `shot_id`: `{sid}`。")
            seen_shot_ids.add(sid)

            dur = shot.get("duration_sec")
            if not isinstance(dur, (int, float)) or dur <= 0:
                errors.append(f"镜头 `{sid}` 的 `duration_sec` 必须是大于 0 的数字。")
            if not str(shot.get("visual_description", "")).strip():
                errors.append(f"镜头 `{sid}` 缺少 `visual_description` 画面描述。")
            if not str(shot.get("image_prompt_en", "")).strip():
                errors.append(f"镜头 `{sid}` 缺少 `image_prompt_en` 首帧生图提示词。")
            if not str(shot.get("i2v_motion_prompt_en", "")).strip():
                errors.append(f"镜头 `{sid}` 缺少 `i2v_motion_prompt_en` 图生视频运镜提示词。")

    if errors:
        raise SpecValidationError("\n".join(f"  - {e}" for e in errors))

    duration_bounds = resolve_duration_bounds(spec, cli_min=min_duration_sec, cli_max=max_duration_sec)
    transition_style, compat_notes = resolve_transition_style(spec, archetype, compat_v1=compat_v1)

    normalized = dict(spec)
    normalized["_cold_open"] = raw_cold_open
    normalized["_acts"] = acts_list
    normalized["_duration_bounds_sec"] = duration_bounds
    normalized["_transition_style"] = transition_style
    normalized["_compat_v1"] = compat_v1
    normalized["_compat_notes"] = compat_notes
    return normalized, compat_notes


def _parse_iso_ts(val: Optional[str]) -> Optional[dt.datetime]:
    if not val:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    except ValueError:
        return None


def _registry_sort_key(entry: Dict[str, Any]) -> Tuple[str, str]:
    ts = str(entry.get("created_at") or entry.get("reserved_at") or entry.get("updated_at") or entry.get("date") or "")
    slug = str(entry.get("project_slug") or entry.get("title") or "")
    return (ts, slug)


def load_registry_entries(registry_path: Optional[Path]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Loads entries (including active non-expired `in_flight` reservations) and dynamic
    `banned_cliches` from `tvc_series_registry.json`, sorted by ISO-8601 timestamp.
    """
    if registry_path is None or not registry_path.is_file():
        return [], []
    try:
        data = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [], []

    entries: List[Dict[str, Any]] = []
    dynamic_banned: List[str] = []
    now_utc = dt.datetime.now(dt.timezone.utc)

    if isinstance(data, list):
        entries = [e for e in data if isinstance(e, dict)]
    elif isinstance(data, dict):
        for key in ("projects", "episodes", "entries", "items"):
            val = data.get(key)
            if isinstance(val, list):
                entries.extend(e for e in val if isinstance(e, dict))
                break
        # Include active (non-expired) in_flight reservations from `preflight --reserve`
        for res in data.get("in_flight") or []:
            if not isinstance(res, dict):
                continue
            exp = _parse_iso_ts(res.get("expires_at"))
            if exp is not None and exp <= now_utc:
                continue
            entries.append(dict(res))
        for bkey in ("banned_cliches", "dynamic_banned_cliches", "cliche_blacklist"):
            bval = data.get(bkey)
            if isinstance(bval, list):
                dynamic_banned.extend(str(x).strip() for x in bval if str(x).strip())

    # Filter out expired entries if marked in_flight inside projects list
    active_entries: List[Dict[str, Any]] = []
    for e in entries:
        if e.get("status") == "in_flight":
            exp = _parse_iso_ts(e.get("expires_at"))
            if exp is not None and exp <= now_utc:
                continue
        active_entries.append(e)

    active_entries.sort(key=_registry_sort_key)
    return active_entries, dynamic_banned


def scan_cliches_and_registry(
    spec: Dict[str, Any],
    compiled_sections: List[Dict[str, Any]],
    registry_path: Optional[Path] = None,
) -> Tuple[List[str], List[str]]:
    """
    RC-4 Anti-Cliche & Series Registry Gate (SSOT):
      1. Calls unified `engine.scan_positive_cliches(spec, compiled_sections)` (excludes metadata,
         strips uppercase negative clauses only, uses word-bounded `\\bcavern\\b`).
      2. Checks latest 3 ISO-8601 entries (including active `in_flight` locks) in registry for
         repeated archetype or naming_algorithm, plus dynamic `banned_cliches`.
    """
    cliche_hits: List[str] = [
        f"{lbl}({detail})" for lbl, detail in scan_positive_cliches(spec, compiled_sections=compiled_sections)
    ]
    registry_hits: List[str] = []

    is_fr_caviar = is_french_caviar_spec(spec)
    brand_vi = spec.get("brand_vi") or {}

    entries, dynamic_banned = load_registry_entries(registry_path)
    if entries:
        cur_slug = str(spec.get("project_slug", "")).strip()
        filtered = [e for e in entries if str(e.get("project_slug", "")).strip() != cur_slug]
        recent3 = filtered[-3:]
        cur_arch = str(spec.get("archetype", "")).strip()
        cur_naming = str(brand_vi.get("naming_algorithm", "")).strip()

        rep_arch = [
            f"{e.get('project_slug') or e.get('title') or '?'}{'[in_flight]' if e.get('status') == 'in_flight' else ''}"
            for e in recent3
            if cur_arch and e.get("archetype") == cur_arch
        ]
        rep_naming = [
            f"{e.get('project_slug') or e.get('title') or '?'}{'[in_flight]' if e.get('status') == 'in_flight' else ''}"
            for e in recent3
            if cur_naming
            and (e.get("naming_algorithm") or (e.get("brand_vi") or {}).get("naming_algorithm")) == cur_naming
        ]
        if rep_arch:
            registry_hits.append(f"近3期重复母版 `{cur_arch}` (冲突项目: {', '.join(rep_arch)})")
        if rep_naming:
            registry_hits.append(f"近3期重复造牌算法 `{cur_naming}` (冲突项目: {', '.join(rep_naming)})")

    if dynamic_banned and not is_fr_caviar:
        corpus_parts: List[str] = [
            str(brand_vi.get("brand_name_cn", "")),
            str(brand_vi.get("brand_name_en", "")),
            str(brand_vi.get("closing_slogan", "")),
            str(brand_vi.get("logo_design", "")),
            _strip_negative_clauses(str(brand_vi.get("logo_prompt_en", ""))),
        ]
        for sec in compiled_sections:
            for ev in sec["events"]:
                corpus_parts.extend([
                    ev.get("visual_description", ""),
                    ev.get("director_vo", ""),
                    ev.get("luxury_vo", ""),
                    ev.get("luxury_card", ""),
                    _strip_negative_clauses(ev.get("image_prompt_en", "")),
                    _strip_negative_clauses(ev.get("end_frame_prompt_en", "")),
                ])
        full_corpus = "\n".join(corpus_parts)
        for term in dynamic_banned:
            if term and re.search(re.escape(term), full_corpus, re.IGNORECASE):
                registry_hits.append(f"命中系列动态黑名单词 `{term}`")

    return cliche_hits, registry_hits


def compile_timeline(
    spec: Dict[str, Any],
    registry_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Computes exact 25fps frame-accurate timeline, inserting sprocket-free transitions
    (or 0 frames for `seamless_match_cut`), running 3-tier ERROR/WARN/INFO gates,
    and building the unified `timeline_25fps.json` payload.
    """
    archetype = spec["archetype"]
    preset = ARCHETYPE_PRESETS[archetype]
    archetype_label = str(spec.get("archetype_label") or "").strip() or preset["label"]
    transition_style = spec["_transition_style"]
    duration_bounds = spec["_duration_bounds_sec"]
    compat_v1 = bool(spec.get("_compat_v1", False))
    compat_notes: List[str] = list(spec.get("_compat_notes") or [])

    min_dur = duration_bounds["min"]
    max_dur = duration_bounds["max"]
    trans_frames = int(transition_style["frames"])
    trans_sec = round(trans_frames / FPS, 3)

    cold_open = spec["_cold_open"]
    acts = spec["_acts"]
    brand_vi = dict(spec["brand_vi"])
    endcard_has_baked_slogan = bool(brand_vi.get("endcard_has_baked_slogan", False))
    brand_vi["endcard_has_baked_slogan"] = endcard_has_baked_slogan

    sections_input: List[Dict[str, Any]] = [
        {
            "section_key": "COLD_OPEN",
            "section_title": cold_open.get("act_title", "序幕：黄金冷开场破题"),
            "bgm_cue": cold_open.get("bgm_cue", "零BGM纯干声（仅环境底噪）"),
            "is_cold_open": True,
            "is_montage_act": False,
            "rhetoric_formulas": cold_open.get("rhetoric_formulas", ["内外双层偷换标题钩子"]),
            "shutter_after": cold_open.get("shutter_after", True),
            "shots": cold_open["shots"],
        }
    ]

    for idx, act in enumerate(acts, start=1):
        is_last = idx == len(acts)
        sections_input.append(
            {
                "section_key": act.get("act_id", f"ACT_{idx}"),
                "section_title": act.get("act_title", f"第 {idx} 幕"),
                "bgm_cue": act.get("bgm_cue", "按母版流派换挡推进"),
                "is_cold_open": False,
                "is_montage_act": bool(act.get("is_montage_act", False)),
                "rhetoric_formulas": act.get("rhetoric_formulas", []),
                "shutter_after": bool(act.get("shutter_after", not is_last)),
                "shots": act["shots"],
            }
        )

    total_shot_count_expected = sum(len(s["shots"]) for s in sections_input)
    global_shot_index = 0

    cursor_frame = 0
    compiled_sections: List[Dict[str, Any]] = []
    flat_timeline_events: List[Dict[str, Any]] = []
    director_srt_cues: List[Tuple[int, int, str]] = []
    luxury_srt_cues: List[Tuple[int, int, str]] = []

    total_shots = 0
    total_shot_frames = 0
    luxury_frames = 0
    director_frames = 0
    shutter_count = 0
    match_cut_shots: List[str] = []
    out_of_bound_shots: List[str] = []
    out_of_bound_acts: List[str] = []
    low_rhetoric_acts: List[str] = []
    bad_anchor_refs: List[str] = []
    director_with_card_shots: List[str] = []
    missing_end_anchor_refs: List[str] = []
    long_single_line_cards: List[str] = []
    shot_tts_records: List[Dict[str, Any]] = []

    defined_anchor_ids = collect_defined_anchor_ids(spec.get("anchors") or {})
    prop_anchor = (spec.get("anchors") or {}).get("prop_anchor") or {}
    prop_id = str(prop_anchor.get("id") or "ANCHOR_PROP_01").strip()
    mandatory_tokens: List[str] = [
        str(t).strip()
        for t in (prop_anchor.get("mandatory_geometry_tokens") or [])
        if str(t).strip()
    ]
    prop_shots_total = 0
    prop_shots_passed = 0
    prop_shots_failed_ids: List[str] = []

    tts_projected_sec = 0.0
    total_cjk_chars = 0
    track_a_cjk_chars = 0
    track_b_cjk_chars = 0
    b_pause_hits: List[str] = []
    all_vo_texts: List[str] = []
    s01_cjk_chars = 0
    s01_est_sec = 0.0
    s01_vo_text = ""

    for sec_idx, sec in enumerate(sections_input):
        sec_start_frame = cursor_frame
        sec_shot_frames = 0
        compiled_events: List[Dict[str, Any]] = []

        if not sec["is_cold_open"]:
            clean_rhetoric = [str(r).strip() for r in (sec.get("rhetoric_formulas") or []) if str(r).strip()]
            if len(clean_rhetoric) < 2:
                low_rhetoric_acts.append(f"{sec['section_key']} ({len(clean_rhetoric)}条)")

        for shot in sec["shots"]:
            global_shot_index += 1
            is_endcard = (global_shot_index == total_shot_count_expected)

            sid = str(shot["shot_id"]).strip()
            raw_dur = float(shot["duration_sec"])
            s_frames = max(1, round(raw_dur * FPS))
            s_start = cursor_frame
            s_end = cursor_frame + s_frames
            cursor_frame = s_end

            total_shots += 1
            total_shot_frames += s_frames
            sec_shot_frames += s_frames

            exact_sec = round(s_frames / FPS, 3)
            if not sec["is_cold_open"]:
                if not sec["is_montage_act"] and (exact_sec < 1.50 or exact_sec > 6.00):
                    out_of_bound_shots.append(f"{sid} ({exact_sec:.2f}s)")
                elif sec["is_montage_act"] and exact_sec > 6.00:
                    out_of_bound_shots.append(f"{sid} ({exact_sec:.2f}s)")

            d_vo = str(shot.get("director_vo", "")).strip()
            l_vo = str(shot.get("luxury_vo", "")).strip()
            l_card_raw = str(shot.get("luxury_card", "")).strip()

            explicit_mode = str(shot.get("mode", "")).strip().lower()
            if explicit_mode == "director" and l_card_raw:
                director_with_card_shots.append(sid)

            has_d = bool(d_vo)
            has_l = bool(l_vo or l_card_raw)

            if has_d and has_l:
                mode = "hybrid"
            elif explicit_mode in {"luxury", "director", "silent", "hybrid"}:
                mode = explicit_mode
                if mode == "hybrid" and not (has_d and has_l):
                    mode = "luxury" if has_l else ("director" if has_d else "silent")
            else:
                mode = "luxury" if has_l else ("director" if has_d else "silent")

            est_a = estimate_vo_duration_sec(d_vo, track="A")
            est_b = estimate_vo_duration_sec(l_vo, track="B")
            cjk_a_shot = count_cjk_chars(d_vo)
            cjk_b_shot = count_cjk_chars(l_vo)
            track_a_cjk_chars += cjk_a_shot
            track_b_cjk_chars += cjk_b_shot
            total_cjk_chars += cjk_a_shot + cjk_b_shot
            if d_vo:
                all_vo_texts.append(d_vo)
            if l_vo:
                all_vo_texts.append(l_vo)
                if B_TRACK_PAUSE_DIRECTIVE_RE.search(l_vo):
                    b_pause_hits.append(sid)

            # Project TTS duration per shot (RC-2)
            if mode == "director":
                pad = PAD_ENDCARD_SEC if is_endcard else PAD_A_SEC
                shot_tts_proj = max(exact_sec, est_a + pad) if d_vo else exact_sec
            elif mode == "luxury":
                pad = PAD_ENDCARD_SEC if is_endcard else PAD_B_SEC
                shot_tts_proj = max(exact_sec, est_b + pad) if l_vo else exact_sec
            elif mode == "hybrid":
                pad = PAD_ENDCARD_SEC if is_endcard else PAD_HYBRID_SEC
                shot_tts_proj = max(exact_sec, est_a + est_b + pad)
            else:
                shot_tts_proj = exact_sec
            tts_projected_sec += shot_tts_proj
            shot_tts_records.append(
                {
                    "shot_id": sid,
                    "mode": mode,
                    "tts_sec": round(shot_tts_proj, 2),
                    "nominal_sec": exact_sec,
                    "cjk_a": cjk_a_shot,
                    "cjk_b": cjk_b_shot,
                }
            )

            if global_shot_index == 1:
                s01_vo_text = d_vo or l_vo
                s01_cjk_chars = count_cjk_chars(s01_vo_text)
                s01_est_sec = round((est_a if d_vo else est_b) + PAD_A_SEC, 3)

            shot_dir_cues_raw: List[Tuple[int, int, str]] = []
            shot_lux_cue_obj: Optional[Dict[str, Any]] = None
            a_start_offset_sec: Optional[float] = None
            b_start_offset_sec: Optional[float] = None

            if mode == "hybrid":
                if shot.get("hybrid_split_ratio") is not None:
                    split_ratio = float(shot["hybrid_split_ratio"])
                else:
                    est_b_eff = est_b if est_b > 0 else estimate_vo_duration_sec(l_card_raw, track="B")
                    denom = max(0.1, est_a + est_b_eff)
                    split_ratio = est_a / denom
                split_ratio = min(0.80, max(0.15, split_ratio))

                # Safe short-shot guard so luxury_frames > 0 and director_frames > 0 (RC-11 fix #4)
                if s_frames <= 2:
                    d_part_frames = max(1, s_frames // 2)
                elif s_frames < 20:
                    d_part_frames = max(1, min(s_frames - 2, round(s_frames * split_ratio)))
                else:
                    d_part_frames = max(8, min(s_frames - 10, round(s_frames * split_ratio)))
                split_frame = s_start + d_part_frames
                director_frames += d_part_frames
                luxury_frames += max(1, s_frames - d_part_frames)

                if d_vo:
                    a_start_offset_sec = 0.12
                    shot_dir_cues_raw = split_director_vo_cues(d_vo, s_start, split_frame)
                    director_srt_cues.extend(shot_dir_cues_raw)
                card_payload = format_luxury_card_text(l_card_raw or l_vo, archetype)
                lux_start = split_frame + 1 if (split_frame + 1 < s_end) else split_frame
                if l_vo:
                    b_start_offset_sec = round((lux_start - s_start) / FPS, 3)
                if card_payload:
                    luxury_srt_cues.append((lux_start, s_end, card_payload))
                    shot_lux_cue_obj = {
                        "text": card_payload,
                        "offset_start_sec": round((lux_start - s_start) / FPS, 3),
                        "offset_end_sec": round((s_end - s_start) / FPS, 3),
                        "suppress_visual_overlay": bool(is_endcard and endcard_has_baked_slogan),
                    }
            elif mode == "luxury":
                luxury_frames += s_frames
                if l_vo:
                    b_start_offset_sec = 0.16
                card_payload = format_luxury_card_text(l_card_raw or l_vo, archetype)
                if card_payload:
                    luxury_srt_cues.append((s_start, s_end, card_payload))
                    shot_lux_cue_obj = {
                        "text": card_payload,
                        "offset_start_sec": 0.0,
                        "offset_end_sec": round((s_end - s_start) / FPS, 3),
                        "suppress_visual_overlay": bool(is_endcard and endcard_has_baked_slogan),
                    }
            elif mode == "director":
                director_frames += s_frames
                if d_vo:
                    a_start_offset_sec = 0.16 if global_shot_index == 1 else 0.12
                    shot_dir_cues_raw = split_director_vo_cues(d_vo, s_start, s_end)
                    director_srt_cues.extend(shot_dir_cues_raw)

            # Explicit anchor_refs & end_anchor_refs handling (NEVER `or anchor_refs`!)
            anchor_refs: List[str] = list(shot.get("anchor_refs") or [])
            raw_end_anchor_refs = shot.get("end_anchor_refs")
            if isinstance(raw_end_anchor_refs, list):
                end_anchor_refs: Optional[List[str]] = list(raw_end_anchor_refs)
            else:
                end_anchor_refs = None

            # Validate anchor references against defined anchor IDs
            for ref in anchor_refs:
                if ref not in defined_anchor_ids:
                    bad_anchor_refs.append(f"{sid}.anchor_refs->{ref}")
            if end_anchor_refs is not None:
                for ref in end_anchor_refs:
                    if ref not in defined_anchor_ids:
                        bad_anchor_refs.append(f"{sid}.end_anchor_refs->{ref}")

            # Prop Geometry Lock coverage check (RC-5)
            img_prompt_en = str(shot["image_prompt_en"]).strip()
            if prop_id in anchor_refs and not bool(shot.get("allow_prop_metamorphosis", False)):
                prop_shots_total += 1
                if mandatory_tokens:
                    low_p = img_prompt_en.lower()
                    matched_toks = sum(1 for tok in mandatory_tokens if tok.lower() in low_p)
                    min_needed = 2 if len(mandatory_tokens) >= 4 else max(1, (len(mandatory_tokens) + 1) // 2)
                    if matched_toks >= min_needed:
                        prop_shots_passed += 1
                    else:
                        prop_shots_failed_ids.append(f"{sid} ({matched_toks}/{len(mandatory_tokens)})")
                else:
                    prop_shots_failed_ids.append(f"{sid} (0/0)")

            mc_note = str(shot.get("match_cut_note", "")).strip()
            end_prompt = str(shot.get("end_frame_prompt_en", "")).strip()
            if end_prompt and not isinstance(raw_end_anchor_refs, list):
                missing_end_anchor_refs.append(sid)
            if mc_note or end_prompt or shot.get("is_match_cut") is True:
                match_cut_shots.append(sid)

            formatted_luxury_card = format_luxury_card_text(l_card_raw, archetype)
            if formatted_luxury_card and "\n" not in formatted_luxury_card:
                compact_card_len = len(re.sub(r"\s+", "", formatted_luxury_card))
                if compact_card_len > TRACK_B_SINGLE_LINE_WARN_MAX:
                    long_single_line_cards.append(f"{sid}({compact_card_len}字)")

            # Static end_image_rel binding (NEVER nulled out by disk `.exists()`)
            explicit_end_img = shot.get("end_image_rel")
            if explicit_end_img:
                end_image_rel: Optional[str] = str(explicit_end_img).strip()
            elif end_prompt:
                end_image_rel = f"assets/frames/{sid}_end.jpg"
            else:
                end_image_rel = None

            explicit_image_rel = str(shot.get("image_rel") or "").strip()
            if is_endcard and not endcard_has_baked_slogan:
                if not explicit_image_rel:
                    image_rel = f"assets/frames/{sid}.jpg"
                    bg_image_rel: Optional[str] = f"assets/frames/{sid}_bg.jpg"
                elif explicit_image_rel.endswith("_bg.jpg"):
                    image_rel = f"assets/frames/{sid}.jpg"
                    bg_image_rel = explicit_image_rel
                else:
                    image_rel = explicit_image_rel
                    bg_image_rel = str(shot.get("bg_image_rel") or f"assets/frames/{sid}_bg.jpg").strip()
            else:
                image_rel = explicit_image_rel or f"assets/frames/{sid}.jpg"
                bg_image_rel = str(shot.get("bg_image_rel") or "").strip() or None
            clip_rel = shot.get("clip_rel") or None
            clip_frames_dir_rel = shot.get("clip_frames_dir_rel") or None

            explicit_b_lang = str(shot.get("b_lang", "")).strip()
            foreign_b = is_foreign_text(l_vo, explicit_b_lang)
            b_lang = explicit_b_lang or ("en-US" if foreign_b else "zh-CN")

            director_subtitles = [
                {
                    "text": txt,
                    "offset_start_sec": round((c_s - s_start) / FPS, 3),
                    "offset_end_sec": round((c_e - s_start) / FPS, 3),
                }
                for c_s, c_e, txt in shot_dir_cues_raw
            ]

            ev_compiled = {
                "event_type": "shot",
                "section_id": sec["section_key"],
                "section_title": sec["section_title"],
                "bgm_cue": sec["bgm_cue"],
                "is_montage_act": sec["is_montage_act"],
                "shot_id": sid,
                "is_endcard": is_endcard,
                "endcard_has_baked_slogan": bool(endcard_has_baked_slogan) if is_endcard else False,
                "mode": mode,
                "start_frame": s_start,
                "duration_frames": s_frames,
                "end_frame": s_end,
                "frames": s_frames,
                "start_sec": round(s_start / FPS, 3),
                "duration_sec": exact_sec,
                "end_sec": round(s_end / FPS, 3),
                "image_rel": image_rel,
                "bg_image_rel": bg_image_rel,
                "end_image_rel": end_image_rel,
                "clip_rel": clip_rel,
                "clip_frames_dir_rel": clip_frames_dir_rel,
                "shot_scale": str(shot.get("shot_scale", "近景 (CU)")).strip(),
                "camera_motion": str(shot.get("camera_motion", "极慢推镜")).strip(),
                "visual_description": str(shot["visual_description"]).strip(),
                "anchor_refs": anchor_refs,
                "end_anchor_refs": end_anchor_refs,
                "allow_prop_metamorphosis": bool(shot.get("allow_prop_metamorphosis", False)),
                "allow_ironic_cliche": bool(shot.get("allow_ironic_cliche", False)),
                "ironic_roast_exempt": bool(shot.get("ironic_roast_exempt", False)),
                "director_vo": d_vo,
                "luxury_vo": l_vo,
                "luxury_card": formatted_luxury_card,
                "b_lang": b_lang,
                "is_foreign_b": foreign_b,
                "wav_a_rel": f"assets/vo_raw/{sid}_A.wav" if d_vo else None,
                "dur_a_sec": est_a,
                "a_start_offset_sec": a_start_offset_sec,
                "wav_b_rel": f"assets/vo_raw/{sid}_B.wav" if l_vo else None,
                "dur_b_sec": est_b,
                "b_start_offset_sec": b_start_offset_sec,
                "director_subtitles": director_subtitles,
                "luxury_card_cue": shot_lux_cue_obj,
                "foley_sfx": str(shot.get("foley_sfx", "")).strip(),
                "match_cut_note": mc_note,
                "image_prompt_en": img_prompt_en,
                "end_frame_prompt_en": end_prompt,
                "i2v_motion_prompt_en": str(shot["i2v_motion_prompt_en"]).strip(),
            }
            compiled_events.append(ev_compiled)

            # Push timeline_25fps.json shot event
            flat_timeline_events.append(
                {
                    "event_type": "shot",
                    "section_id": ev_compiled["section_id"],
                    "section_title": ev_compiled["section_title"],
                    "bgm_cue": ev_compiled["bgm_cue"],
                    "is_montage_act": ev_compiled["is_montage_act"],
                    "shot_id": ev_compiled["shot_id"],
                    "is_endcard": ev_compiled["is_endcard"],
                    "endcard_has_baked_slogan": ev_compiled["endcard_has_baked_slogan"],
                    "mode": ev_compiled["mode"],
                    "start_frame": ev_compiled["start_frame"],
                    "duration_frames": ev_compiled["duration_frames"],
                    "end_frame": ev_compiled["end_frame"],
                    "start_sec": ev_compiled["start_sec"],
                    "duration_sec": ev_compiled["duration_sec"],
                    "end_sec": ev_compiled["end_sec"],
                    "image_rel": ev_compiled["image_rel"],
                    "bg_image_rel": ev_compiled["bg_image_rel"],
                    "end_image_rel": ev_compiled["end_image_rel"],
                    "clip_rel": ev_compiled["clip_rel"],
                    "clip_frames_dir_rel": ev_compiled["clip_frames_dir_rel"],
                    "shot_scale": ev_compiled["shot_scale"],
                    "camera_motion": ev_compiled["camera_motion"],
                    "visual_description": ev_compiled["visual_description"],
                    "foley_sfx": ev_compiled["foley_sfx"],
                    "match_cut_note": ev_compiled["match_cut_note"],
                    "director_vo": ev_compiled["director_vo"],
                    "luxury_vo": ev_compiled["luxury_vo"],
                    "luxury_card": ev_compiled["luxury_card"],
                    "b_lang": ev_compiled["b_lang"],
                    "is_foreign_b": ev_compiled["is_foreign_b"],
                    "wav_a_rel": ev_compiled["wav_a_rel"],
                    "dur_a_sec": ev_compiled["dur_a_sec"],
                    "a_start_offset_sec": ev_compiled["a_start_offset_sec"],
                    "wav_b_rel": ev_compiled["wav_b_rel"],
                    "dur_b_sec": ev_compiled["dur_b_sec"],
                    "b_start_offset_sec": ev_compiled["b_start_offset_sec"],
                    "director_subtitles": ev_compiled["director_subtitles"],
                    "luxury_card_cue": ev_compiled["luxury_card_cue"],
                }
            )

        sec_content_end_frame = cursor_frame
        sec_content_dur = sec_shot_frames / FPS
        if not sec["is_cold_open"] and not (15.0 <= sec_content_dur <= 55.0):
            out_of_bound_acts.append(f"{sec['section_key']} ({sec_content_dur:.2f}s)")

        shutter_event: Optional[Dict[str, Any]] = None
        if sec["shutter_after"] and sec_idx < len(sections_input) - 1 and trans_frames > 0:
            shutter_count += 1
            t_start = cursor_frame
            t_end = cursor_frame + trans_frames
            cursor_frame = t_end
            tts_projected_sec += trans_sec
            next_sec_key = sections_input[sec_idx + 1]["section_key"]
            shutter_event = {
                "event_type": "shutter",
                "shutter_id": f"T{shutter_count}",
                "preset": transition_style["preset"],
                "after_section": sec["section_key"],
                "next_section": next_sec_key,
                "start_frame": t_start,
                "duration_frames": trans_frames,
                "end_frame": t_end,
                "frames": trans_frames,
                "start_sec": round(t_start / FPS, 3),
                "duration_sec": trans_sec,
                "end_sec": round(t_end / FPS, 3),
                "primary_hex": transition_style["primary_hex"],
                "secondary_hex": transition_style["secondary_hex"],
                "flash_hex": transition_style["flash_hex"],
                "description": transition_style["description"],
                "foley_sfx": transition_style["foley_sfx"],
            }
            flat_timeline_events.append(
                {
                    "event_type": "shutter",
                    "shutter_id": shutter_event["shutter_id"],
                    "preset": shutter_event["preset"],
                    "after_section": shutter_event["after_section"],
                    "next_section": shutter_event["next_section"],
                    "start_frame": shutter_event["start_frame"],
                    "duration_frames": shutter_event["duration_frames"],
                    "end_frame": shutter_event["end_frame"],
                    "start_sec": shutter_event["start_sec"],
                    "duration_sec": shutter_event["duration_sec"],
                    "end_sec": shutter_event["end_sec"],
                    "primary_hex": shutter_event["primary_hex"],
                    "secondary_hex": shutter_event["secondary_hex"],
                    "flash_hex": shutter_event["flash_hex"],
                    "description": shutter_event["description"],
                    "foley_sfx": shutter_event["foley_sfx"],
                }
            )

        sec_shot_count = len(sec["shots"])
        sec_asl = sec_content_dur / max(1, sec_shot_count)
        compiled_sections.append(
            {
                "section_key": sec["section_key"],
                "section_title": sec["section_title"],
                "bgm_cue": sec["bgm_cue"],
                "is_cold_open": sec["is_cold_open"],
                "is_montage_act": sec["is_montage_act"],
                "rhetoric_formulas": sec["rhetoric_formulas"],
                "start_frame": sec_start_frame,
                "content_end_frame": sec_content_end_frame,
                "end_frame": shutter_event["end_frame"] if shutter_event else sec_content_end_frame,
                "shot_count": sec_shot_count,
                "content_duration_sec": sec_content_dur,
                "asl_sec": sec_asl,
                "events": compiled_events,
                "shutter_event": shutter_event,
            }
        )

    total_frames = cursor_frame
    total_duration_sec = round(total_frames / FPS, 3)
    tts_projected_sec = round(tts_projected_sec, 2)
    overall_asl = (total_shot_frames / FPS) / max(1, total_shots)
    luxury_ratio_pct = (luxury_frames / max(1, total_shot_frames)) * 100.0
    director_ratio_pct = (director_frames / max(1, total_shot_frames)) * 100.0
    cold_open_sec = compiled_sections[0]["content_duration_sec"]

    # Check zero SRT overlap invariant
    srt_overlaps: List[str] = []
    for d_s, d_e, _ in director_srt_cues:
        for l_s, l_e, _ in luxury_srt_cues:
            if max(d_s, l_s) < min(d_e, l_e):
                srt_overlaps.append(
                    f"导演轨({frames_to_mmss_cs(d_s)}-{frames_to_mmss_cs(d_e)}) 与 大片轨({frames_to_mmss_cs(l_s)}-{frames_to_mmss_cs(l_e)}) 重叠"
                )

    # Anti-cliche & Series Registry checks (RC-4)
    cliche_hits, registry_hits = scan_cliches_and_registry(spec, compiled_sections, registry_path=registry_path)

    # Character anchor anti-plastic / no-jewelry check (RC-11)
    char_anc = (spec.get("anchors") or {}).get("character_anchor") or {}
    char_blob = f"{char_anc.get('visual_lock_rules', '')}\n{char_anc.get('prompt_en', '')}"
    char_has_no_jewelry = bool(RE_CHAR_NO_JEWELRY.search(char_blob))
    char_has_anti_plastic = bool(RE_CHAR_ANTI_PLASTIC.search(char_blob))
    char_is_winter_or_gloved = bool(RE_WINTER_OR_GLOVE_CHAR.search(char_blob))

    # Anti-physics flattening check on primary/secondary anchor prompts
    flat_anchor_hits = _scan_anti_physics_flattening_anchors(spec)

    # Terroir real_facts & consecutive tone-3 sandhi reminders (Soft WARN)
    terroir = spec.get("terroir_research") if isinstance(spec.get("terroir_research"), dict) else {}
    real_facts = [str(f).strip() for f in (terroir.get("real_facts") or []) if str(f).strip()]
    sandhi_hits = detect_sandhi_candidates("\n".join(all_vo_texts))

    warnings: List[str] = list(compat_notes)
    checks: List[Dict[str, str]] = []
    info_notices: List[str] = list(compat_notes)

    def record_check(
        metric: str,
        actual: str,
        target: str,
        ok: bool,
        advice: str,
        fail_severity: str = "FAIL",
    ) -> None:
        status = "PASS" if ok else fail_severity
        sev_map = {"PASS": "PASS", "FAIL": "ERROR", "WARN": "WARN", "INFO": "INFO"}
        severity = sev_map.get(status, "ERROR")
        checks.append(
            {
                "metric": metric,
                "actual": actual,
                "target": target,
                "status": status,
                "severity": severity,
                "advice": f"✅ 符合 v{VERSION} 工业红线" if ok else advice,
            }
        )
        if not ok:
            if status == "INFO":
                info_notices.append(f"[INFO:{metric}] {actual} —— {advice}")
            else:
                warnings.append(f"[{severity}:{metric}] 实测 {actual} 偏离目标 {target} —— {advice}")

    titles = spec["titles"]
    outer_t = str(titles.get("outer_title", "")).strip()
    inner_t = str(titles.get("inner_title", "")).strip()
    record_check(
        "内外双层偷换标题差异",
        "已实现偷换反差" if outer_t != inner_t else "内外标题雷同",
        "outer_title != inner_title",
        outer_t != inner_t,
        "片内 00:00 标题必须与外部点击标题形成俗名/地域别称偷换反差。",
    )

    s01_ok = (
        (S01_MIN_SEC <= cold_open_sec <= S01_MAX_SEC)
        and (s01_cjk_chars <= S01_MAX_CJK)
        and (s01_cjk_chars > 0 or s01_est_sec <= S01_MAX_SEC)
    )
    record_check(
        "黄金冷开场时长与字数 (S01)",
        f"{cold_open_sec:.2f}s / {s01_cjk_chars}字 (TTS预估 {s01_est_sec:.2f}s)",
        f"{S01_MIN_SEC:.2f}–{S01_MAX_SEC:.2f}s 且 <={S01_MAX_CJK}字",
        s01_ok,
        f"S01 必须严控 <={S01_MAX_CJK} 个汉字且时长在 [{S01_MIN_SEC:.2f}s, {S01_MAX_SEC:.2f}s] 内，零BGM一镜破题。",
    )

    # S01 director_vo vs titles.inner_title core-word consistency
    norm_inner = _normalize_zh_core(inner_t)
    norm_s01 = _normalize_zh_core(s01_vo_text)
    if norm_inner and norm_s01 == norm_inner:
        record_check(
            "S01 声画核心词一致性",
            "100% 一致",
            "S01.director_vo 与 titles.inner_title 归一化一致",
            True,
            "",
        )
    elif norm_inner.startswith("如何") and norm_s01 == norm_inner[2:]:
        record_check(
            "S01 声画核心词一致性",
            f"仅省略句首「如何」({norm_s01})",
            "建议与 titles.inner_title 完全一致",
            False,
            f"S01 旁白仅省略句首「如何」（兼容历史规格降级 WARN）；建议补回「如何」保持声画完全一致（inner={inner_t!r}）。",
            fail_severity="WARN",
        )
    else:
        missing_chars = "".join(ch for ch in norm_inner if ch not in norm_s01)
        diff_hint = f"（疑似漏字: 「{missing_chars}」）" if missing_chars else ""
        record_check(
            "S01 声画核心词一致性",
            f"不一致: VO='{norm_s01}' vs inner='{norm_inner}'{diff_hint}",
            "归一化去标点后核心字一致（仅允许省略句首「如何」降级WARN）",
            False,
            f"S01 旁白与片内标题 `titles.inner_title` 声画核心词不一致{diff_hint}，请补齐漏字以防开场声画错位！",
            fail_severity="FAIL",
        )

    # Hard ERROR: mode == "director" forbids non-empty luxury_card
    record_check(
        "A轨导演镜禁填高奢字卡",
        "0 违规" if not director_with_card_shots else f"违规镜号: {', '.join(director_with_card_shots)}",
        "mode == 'director' 时 luxury_card 必须为空",
        len(director_with_card_shots) == 0,
        "检测到 mode='director' 镜头填写了非空 luxury_card（会导致隐式升格混轨）；请清空 luxury_card 或明确改为 mode='hybrid'/'luxury'。",
    )

    # Hard ERROR: end_frame_prompt_en requires explicit end_anchor_refs list
    record_check(
        "尾帧锚点引用显式声明",
        "全部显式声明" if not missing_end_anchor_refs else f"缺 end_anchor_refs: {', '.join(missing_end_anchor_refs)}",
        "存在 end_frame_prompt_en 时必须显式提供 end_anchor_refs 列表",
        len(missing_end_anchor_refs) == 0,
        "存在 `end_frame_prompt_en` 的镜头必须显式声明 `end_anchor_refs`（如 `['ANCHOR_PROP_01']` 或空列表 `[]`）。",
    )

    # Hard ERROR: anti-physics flattening words in anchor prompts
    record_check(
        "锚点反物理压扁词禁令",
        "0 命中" if not flat_anchor_hits else f"命中: {', '.join(flat_anchor_hits)}",
        "主副锚点 prompt_en 禁用 razor-thin / paper-thin",
        len(flat_anchor_hits) == 0,
        "主/副锚点 prompt_en 禁用 `razor-thin`/`paper-thin` 反物理压扁词（防脆壳/厚织物被生图压扁），请改用精确物理厚度或 `ultra-shallow focal plane`。",
    )

    record_check(
        f"全片精确总时长 (含{trans_frames}f转场)",
        f"{total_duration_sec:.2f}s ({frames_to_mmss_cs(total_frames)} / {total_frames}f)",
        f"{min_dur:.2f}s – {max_dur:.2f}s (黄金 145–175s)",
        min_dur <= total_duration_sec <= max_dur,
        f"名义总时长超出 [{min_dur:.1f}s, {max_dur:.1f}s] 门禁，请调整分幕时长或配置 duration_bounds_sec。",
    )

    # RC-2 TTS budget with mandatory Top-5 longest shots + trim advice on overflow
    tts_top5_longest: List[Dict[str, Any]] = []
    if tts_projected_sec > max_dur:
        excess_sec = round(tts_projected_sec - max_dur, 2)
        ranked = sorted(
            shot_tts_records,
            key=lambda r: (r["tts_sec"], r["cjk_a"] + r["cjk_b"]),
            reverse=True,
        )[:5]
        per_shot_sec_target = excess_sec / max(1, len(ranked))
        top5_parts: List[str] = []
        for rec in ranked:
            rate = EST_RATE_B_CJK if (rec["cjk_b"] > 0 and rec["cjk_a"] == 0) else EST_RATE_A_CJK
            rec_total_cjk = rec["cjk_a"] + rec["cjk_b"]
            suggested_trim = max(2, math.ceil(per_shot_sec_target * rate)) if rec_total_cjk > 0 else 0
            if rec_total_cjk > 0:
                suggested_trim = min(suggested_trim, max(1, rec_total_cjk - 2))
            tts_top5_longest.append(
                {
                    "shot_id": rec["shot_id"],
                    "tts_sec": rec["tts_sec"],
                    "cjk_a": rec["cjk_a"],
                    "cjk_b": rec["cjk_b"],
                    "suggested_trim_cjk": suggested_trim,
                }
            )
            top5_parts.append(
                f"{rec['shot_id']}({rec['tts_sec']:.2f}s, A={rec['cjk_a']}/B={rec['cjk_b']}字, 建议裁~{suggested_trim}字)"
            )
        tts_advice = (
            f"按真实配音语速估算总时长 {tts_projected_sec:.2f}s 超出上限 {max_dur:.1f}s (+{excess_sec:.2f}s)！"
            f"Top-5 最长镜: {'; '.join(top5_parts)}"
        )
    else:
        tts_advice = f"按真实配音语速估算总时长 {tts_projected_sec:.2f}s 低于下限 {min_dur:.1f}s，请适当充实分幕旁白或镜头呼吸时长。"

    record_check(
        "TTS 实证语速预算时长 (RC-2)",
        f"预估 {tts_projected_sec:.2f}s ({total_cjk_chars} 汉字)",
        f"{min_dur:.2f}s – {max_dur:.2f}s (A@4.10/B@1.95字/s)",
        min_dur <= tts_projected_sec <= max_dur,
        tts_advice,
    )

    record_check(
        "正片总有效镜头数",
        f"{total_shots} 镜 (+ {shutter_count} 次 {transition_style['preset']} 转场)",
        "32 – 45 镜",
        32 <= total_shots <= 45,
        "王左标准工业密度为 32~45 镜。",
    )

    record_check(
        "全片平均镜头时长 (ASL)",
        f"{overall_asl:.2f}s/镜",
        "2.20s – 6.00s (最佳 3.2–4.5s)",
        2.20 <= overall_asl <= 6.00,
        "全片 ASL 超出 [2.2s, 6.0s] 红线。",
    )

    record_check(
        "常规幕单镜时长红线",
        "全部合规" if not out_of_bound_shots else f"越界: {', '.join(out_of_bound_shots)}",
        "常规幕单镜 [1.50s, 6.00s]",
        len(out_of_bound_shots) == 0,
        "非蒙太奇常规幕单镜严禁 <1.50s 或 >6.00s（碎剪幕请设 is_montage_act: true）。",
    )

    record_check(
        "单幕净时长区间",
        "全部合规" if not out_of_bound_acts else f"越界: {', '.join(out_of_bound_acts)}",
        "正片每幕净时长 [15.0s, 55.0s]",
        len(out_of_bound_acts) == 0,
        "单个正片分幕过短或过长，易破坏四幕递进节奏。",
    )

    # Soft WARN: rhetoric_formulas < 2
    record_check(
        "分幕修辞公式密度",
        "每幕 >=2 条" if not low_rhetoric_acts else f"不足: {', '.join(low_rhetoric_acts)}",
        "每正片幕 rhetoric_formulas >= 2",
        len(low_rhetoric_acts) == 0,
        "建议每个正片分幕显式声明至少 2 条王左修辞公式。",
        fail_severity="WARN",
    )

    record_check(
        "成品大片态 (B轨) 时长占比",
        f"{luxury_ratio_pct:.1f}% ({luxury_frames / FPS:.2f}s)",
        "10.0% – 35.0% (黄金 15%–25%)",
        10.0 <= luxury_ratio_pct <= 35.0,
        "大片态占比偏离 [10%, 35%]！低于10%缺乏赋魅高潮，高于35%沦为枯燥纯伪广告。",
    )

    record_check(
        "首尾帧接力 Match Cut 数量",
        f"{len(match_cut_shots)} 处 ({', '.join(match_cut_shots) if match_cut_shots else '无'})",
        ">= 1 处神级匹配转场",
        len(match_cut_shots) >= 1,
        "建议至少设计 1 处跨时空首尾帧 Match Cut。",
    )

    record_check(
        "锚点引用完整性",
        "0 悬空引用" if not bad_anchor_refs else f"未定义: {', '.join(bad_anchor_refs)}",
        "所有 anchor_refs / end_anchor_refs 已定义",
        len(bad_anchor_refs) == 0,
        "镜头引用了未在 `anchors` 中声明的锚点 ID，请补齐定义或修正引用。",
    )

    char_lock_ok = char_has_no_jewelry and char_has_anti_plastic
    char_missing = []
    if not char_has_no_jewelry:
        char_missing.append("缺禁手表/禁配饰锁(bare wrists/NO watch/NO jewelry)")
    if not char_has_anti_plastic:
        char_missing.append("缺去塑料感/真实毛孔胶片词")
    char_fail_sev = "WARN" if (char_has_anti_plastic and not char_has_no_jewelry and char_is_winter_or_gloved) else "FAIL"
    char_advice = (
        "冬装/手套角色未显式写明 `bare wrists`，已降级为软告警；若袖口露出手腕建议补入 `NO watch, NO jewelry`。"
        if char_fail_sev == "WARN"
        else "请在 `character_anchor` 中写明 `bare wrists, NO watch, NO jewelry` 及真实皮肤毛孔/35mm胶片质感词。"
    )
    record_check(
        "角色锚点防塑料与禁配饰锁",
        "已显式锁死" if char_lock_ok else "; ".join(char_missing),
        "含 bare wrists/NO watch 与真实皮肤胶片词",
        char_lock_ok,
        char_advice,
        fail_severity=char_fail_sev,
    )

    # Prop Geometry Lock gate (RC-5) — prop_shots_total == 0 MUST FAIL when prop_anchor exists!
    if compat_v1 and not mandatory_tokens:
        record_check(
            "道具几何锁死词覆盖率 (RC-5)",
            "v1兼容跳过 (未配置 mandatory_geometry_tokens)",
            ">=90% 道具镜命中 >=2 个几何锁词",
            True,
            "",
        )
    else:
        cov_pct = (prop_shots_passed / max(1, prop_shots_total)) * 100.0 if prop_shots_total > 0 else 0.0
        prop_ok = bool(mandatory_tokens) and (prop_shots_total > 0) and (cov_pct >= 90.0)
        if not mandatory_tokens:
            actual_prop = "未配置 mandatory_geometry_tokens"
            advice_prop = "请在 `anchors.prop_anchor.mandatory_geometry_tokens` 中定义核心几何约束词并复现到 >=90% 的道具镜头！"
        elif prop_shots_total == 0:
            actual_prop = f"0 个镜头引用 {prop_id}"
            advice_prop = f"已声明主道具锚点 `{prop_id}` 但正片无任何镜头引用它（或全部被标记变体），请至少在核心道具镜 `anchor_refs` 中绑定 `{prop_id}`！"
        else:
            actual_prop = f"{prop_shots_passed}/{prop_shots_total} ({cov_pct:.1f}%)"
            advice_prop = f"以下道具镜缺少几何锁死词: {', '.join(prop_shots_failed_ids)}（或对变形镜显式标 allow_prop_metamorphosis: true）。"
        record_check(
            "道具几何锁死词覆盖率 (RC-5)",
            actual_prop,
            ">=90% 道具镜命中 >=2 词且引用数 >0",
            prop_ok,
            advice_prop,
        )

    # Anti-Cliche & Series Registry gate (RC-4)
    all_rc4_issues = cliche_hits + registry_hits
    rc4_ok = len(all_rc4_issues) == 0 or compat_v1
    record_check(
        "反鱼子酱套话与系列防撞 (RC-4)",
        "0 命中" if not all_rc4_issues else f"命中: {', '.join(all_rc4_issues)}",
        "0 套话且近3期不撞母版/造牌算法",
        rc4_ok,
        "非鱼子酱题材禁止复用黑板岩/料理镊/虎口37°C/粗野主义洞穴/Maison等套话，且避免近3期连撞母版与造牌算法。",
        fail_severity="WARN" if compat_v1 else "FAIL",
    )

    # MC-12: Competitor retail/luxury brand lint in AIGC prompts (E-A2, full untruncated hit list)
    comp_hits = scan_competitor_brands(spec, compiled_sections=compiled_sections)
    record_check(
        "提示词竞品品牌词禁令 (MC-12)",
        "0 命中" if not comp_hits else f"命中: {', '.join(f'{b}@{f}' for b, f in comp_hits)}",
        "0 真实商业/顶奢竞品品牌词",
        len(comp_hits) == 0 or compat_v1,
        "AIGC 提示词严禁出现真实商业/顶奢品牌名（含负向词），统一改用泛化 `NO commercial logos, NO brand text`。",
        fail_severity="WARN" if compat_v1 else "FAIL",
    )

    # MC-12: Track A <= 415 / Track B <= 70 CJK budget & B-track pause directive ban
    ab_budget_ok = (track_a_cjk_chars <= MAX_TRACK_A_CJK) and (track_b_cjk_chars <= MAX_TRACK_B_CJK)
    record_check(
        "A/B 双轨汉字字数上限 (MC-12)",
        f"A={track_a_cjk_chars}字 / B={track_b_cjk_chars}字",
        f"A<={MAX_TRACK_A_CJK}字 且 B<={MAX_TRACK_B_CJK}字",
        ab_budget_ok or compat_v1,
        f"请精简超限轨台词（A 轨 <= {MAX_TRACK_A_CJK} 汉字、B 轨 <= {MAX_TRACK_B_CJK} 汉字），防 TTS 拖爆 180s 红线。",
        fail_severity="WARN" if compat_v1 else "FAIL",
    )

    record_check(
        "B 轨禁塞停顿舞台指令 (MC-12)",
        "0 违规" if not b_pause_hits else f"命中停顿词: {', '.join(b_pause_hits)}",
        "B 轨 luxury_vo 0 停顿舞台指令",
        len(b_pause_hits) == 0 or compat_v1,
        "禁止在 B 轨 `luxury_vo` 中写入 `(停顿2秒)`/`[沉默]` 等指令词导致配音时长膨胀。",
        fail_severity="WARN" if compat_v1 else "FAIL",
    )

    # MC-12: Optional Bilibili release title length (35-55 chars when explicitly provided in spec.titles)
    bili_title = str(titles.get("bilibili_title") or titles.get("release_title") or "").strip()
    if bili_title:
        bili_len = len(bili_title)
        record_check(
            "B 站发布融合标题字数 (MC-12)",
            f"{bili_len} 字",
            "35 – 55 字",
            35 <= bili_len <= 55,
            "titles.bilibili_title 长度须控制在 35–55 字语义融合规范区间。",
        )

    # MC-12: Phrase-first POLYPHONE_DICT auto-detection
    detected_polyphones = [{"term": t, "note": n} for t, n in match_polyphones(all_vo_texts)]

    record_check(
        "双轨 SRT 零时间重叠",
        "0 冲突 (100% 互斥清屏)" if not srt_overlaps else f"{len(srt_overlaps)} 处冲突",
        "0ms 重叠",
        len(srt_overlaps) == 0,
        "大片字卡出现时底部解说字幕必须彻底清屏。",
    )

    # Soft WARN gates (never block --strict exit code)
    record_check(
        "风土实证考据事实 (terroir_research.real_facts)",
        f"已收录 {len(real_facts)} 条" if real_facts else "为空",
        "terroir_research.real_facts >= 1 条核验事实",
        len(real_facts) > 0,
        "建议在 `terroir_research.real_facts` 中补录至少 1 条核验过的真实风土/工艺事实，防文案空心化。",
        fail_severity="WARN",
    )

    record_check(
        "Track B 字卡双行换行建议",
        "全部合规" if not long_single_line_cards else f"超12字无换行: {', '.join(long_single_line_cards)}",
        f"超 {TRACK_B_SINGLE_LINE_WARN_MAX} 字字卡建议使用 ' / ' 或 '\\n' 分行",
        len(long_single_line_cards) == 0,
        "Track B 单行超过 12 字易压迫画面主体，建议用 `' / '` 或 `'\\n'` 显式拆为双行。",
        fail_severity="WARN",
    )

    record_check(
        "连续三声变调高危词提醒",
        "0 命中" if not sandhi_hits else f"命中 {len(sandhi_hits)} 项: {'; '.join(sandhi_hits)}",
        "配音前核对连续上声变调词",
        len(sandhi_hits) == 0,
        "检测到高频连续上声（三声）易变调词组，建议在 VO Brief 或 `terroir_research.polyphone_pronunciations` 中标清读音。",
        fail_severity="WARN",
    )

    if detected_polyphones:
        poly_terms = ", ".join(p["term"] for p in detected_polyphones)
        record_check(
            "多音字词典自动命中 (INFO)",
            f"命中 {len(detected_polyphones)} 词: {poly_terms}",
            "将自动注入 VO Brief 多音字表",
            False,
            "已自动匹配多音字发音注记，VO 分批派发时将按批精准注入。",
            fail_severity="INFO",
        )

    # Build unified `timeline_25fps.json` payload (includes full SSOT transition palettes for Swift!)
    transition_pub = {
        "preset": transition_style["preset"],
        "frames": transition_style["frames"],
        "primary_hex": transition_style["primary_hex"],
        "secondary_hex": transition_style["secondary_hex"],
        "flash_hex": transition_style["flash_hex"],
        "description": transition_style["description"],
    }
    cover_hero_rel = str(spec.get("cover_hero_rel") or "assets/frames/COVER_HERO.jpg").strip()

    timeline_25fps = {
        "schema_version": "2.0",
        "project_slug": str(spec.get("project_slug") or "luxury_parody_tvc").strip(),
        "archetype": archetype,
        "archetype_label": archetype_label,
        "duration_bounds_sec": duration_bounds,
        "titles": spec["titles"],
        "humble_item": spec.get("humble_item", {}),
        "brand_vi": brand_vi,
        "transition_style": dict(transition_pub),
        "shutter_style": dict(transition_pub),
        "transition_palettes": {
            k: {
                "preset": v["preset"],
                "frames": int(v["frames"]),
                "primary_hex": v["primary_hex"],
                "secondary_hex": v["secondary_hex"],
                "flash_hex": v["flash_hex"],
            }
            for k, v in TRANSITION_PRESETS.items()
        },
        "detected_polyphones": detected_polyphones,
        "fps": FPS,
        "width": WIDTH,
        "height": HEIGHT,
        "total_frames": total_frames,
        "total_duration_sec": total_duration_sec,
        "cover_hero_rel": cover_hero_rel,
        "events": flat_timeline_events,
    }

    hard_failures = [c for c in checks if c["status"] == "FAIL"]
    soft_warnings = [c for c in checks if c["status"] == "WARN"]
    info_checks = [c for c in checks if c["status"] == "INFO"]

    return {
        "sections": compiled_sections,
        "total_frames": total_frames,
        "total_duration_sec": total_duration_sec,
        "tts_projected_sec": tts_projected_sec,
        "tts_top5_longest_shots": tts_top5_longest,
        "total_cjk_chars": total_cjk_chars,
        "track_a_cjk_chars": track_a_cjk_chars,
        "track_b_cjk_chars": track_b_cjk_chars,
        "detected_polyphones": detected_polyphones,
        "sandhi_candidates": sandhi_hits,
        "s01_cjk_chars": s01_cjk_chars,
        "s01_est_sec": s01_est_sec,
        "total_shots": total_shots,
        "shutter_count": shutter_count,
        "overall_asl": overall_asl,
        "luxury_ratio_pct": luxury_ratio_pct,
        "director_ratio_pct": director_ratio_pct,
        "luxury_sec": luxury_frames / FPS,
        "director_sec": director_frames / FPS,
        "match_cut_shots": match_cut_shots,
        "director_srt_cues": director_srt_cues,
        "luxury_srt_cues": luxury_srt_cues,
        "transition_style": transition_style,
        "duration_bounds_sec": duration_bounds,
        "checks": checks,
        "warnings": warnings,
        "hard_failures": hard_failures,
        "soft_warnings": soft_warnings,
        "info_checks": info_checks,
        "info_notices": info_notices,
        "timeline_25fps": timeline_25fps,
    }


def _resolve_storyboard_overrides(spec: Dict[str, Any]) -> Dict[str, str]:
    """Honors spec.archetype_label, spec.audio_design, and LUT overrides over fixed preset strings."""
    archetype = spec["archetype"]
    preset = ARCHETYPE_PRESETS[archetype]
    audio_design = spec.get("audio_design") if isinstance(spec.get("audio_design"), dict) else {}
    color_grading = spec.get("color_grading") if isinstance(spec.get("color_grading"), dict) else {}

    archetype_label = str(spec.get("archetype_label") or "").strip() or preset["label"]
    voice_a = str(
        audio_design.get("voice_a") or audio_design.get("track_a") or audio_design.get("director_voice") or ""
    ).strip() or preset["voice_a"]
    voice_b = str(
        audio_design.get("voice_b") or audio_design.get("track_b") or audio_design.get("luxury_voice") or ""
    ).strip() or preset["voice_b"]
    lut_note = str(
        spec.get("lut_note") or color_grading.get("lut_note") or color_grading.get("lut") or ""
    ).strip() or preset["lut_note"]
    card_style = str(
        (spec.get("brand_vi") or {}).get("typography_style") or ""
    ).strip() or preset["card_style"]

    return {
        "archetype_label": archetype_label,
        "voice_a": voice_a,
        "voice_b": voice_b,
        "lut_note": lut_note,
        "card_style": card_style,
    }


def render_storyboard_md(spec: Dict[str, Any], timeline: Dict[str, Any]) -> str:
    titles = spec["titles"]
    item = spec.get("humble_item", {})
    brand = spec["brand_vi"]
    archetype = spec["archetype"]
    ov = _resolve_storyboard_overrides(spec)
    ts = timeline["transition_style"]
    bounds = timeline["duration_bounds_sec"]
    trans_frames = int(ts["frames"])
    trans_sec = trans_frames / FPS

    lines: List[str] = []
    lines.append(f"# 导演施工分镜总表：《{titles['outer_title']}》")
    lines.append("")
    lines.append("## 一、 项目总控档案与双轨声画参数")
    lines.append("")
    lines.append("| 维度 | 工业编译参数 |")
    lines.append("| :--- | :--- |")
    lines.append(f"| **外部点击标题（公域漏斗）** | 《{titles['outer_title']}》 |")
    lines.append(f"| **片内 `00:00` 偷换真命题** | **`{titles['inner_title']}`** |")
    if item:
        lines.append(
            f"| **平民选品与地域图腾** | {item.get('name', '-')}（客单价 `{item.get('price_cny', '-')}` · 地域别称：**{item.get('regional_nickname', '-')}**） |"
        )
    lines.append(f"| **寄生顶奢广告母版** | `{archetype}` —— {ov['archetype_label']} |")
    lines.append(
        f"| **伪奢牌 VI 与终极落版** | **{brand['brand_name_cn']}** (`{brand['brand_name_en']}`) · 造牌算法 `{brand.get('naming_algorithm', '-')}` · `endcard_has_baked_slogan={bool(brand.get('endcard_has_baked_slogan', False))}` |"
    )
    lines.append(f"| **压轴收尾 Slogan** | `{brand['closing_slogan']}` |")
    lines.append(
        f"| **25fps 帧级总时长规格** | **`{frames_to_mmss_cs(timeline['total_frames'])}`（`{timeline['total_duration_sec']:.2f}s` / `{timeline['total_frames']} 帧` @ `25fps`｜门禁 `{bounds['min']:.0f}–{bounds['max']:.0f}s`｜TTS 预估 `{timeline['tts_projected_sec']:.2f}s` / `{timeline['total_cjk_chars']}` 字）** · 有效正片 **{timeline['total_shots']} 镜** + **{timeline['shutter_count']} 次** `{ts['preset']}` (`{trans_frames}f`/`{trans_sec:.2f}s`) 转场 |"
    )
    lines.append(
        f"| **全片 ASL 与双轨配比** | **ASL = `{timeline['overall_asl']:.2f}s/镜`** · 导演拆解轨 `{timeline['director_ratio_pct']:.1f}%` (`{timeline['director_sec']:.2f}s`) vs 成品大片轨 **`{timeline['luxury_ratio_pct']:.1f}%`** (`{timeline['luxury_sec']:.2f}s`) |"
    )
    lines.append(
        f"| **幕间光学/物理转场预设** | `{ts['preset']}` (`{trans_frames}f` · `{ts['primary_hex']}` / `{ts['secondary_hex']}` / `{ts['flash_hex']}`) —— {ts['description']} |"
    )
    lines.append(f"| **A 轨（导演拆解旁白）声学** | {ov['voice_a']} |")
    lines.append(f"| **B 轨（成品顶奢大片）声学** | {ov['voice_b']} |")
    lines.append(f"| **高奢字卡与版式规范** | {ov['card_style']} |")
    lines.append(f"| **全局色彩科学 (LUT)** | {ov['lut_note']} |")
    lines.append("")

    # Section 2: Rhythm QA Dashboard
    lines.append(f"## 二、 节奏体检与 v{VERSION} 爆款红线仪表盘")
    lines.append("")
    lines.append("| 校验维度 | 实测编译值 | 目标红线区间 | 状态 | 诊断与调优说明 |")
    lines.append("| :--- | :--- | :--- | :---: | :--- |")
    for chk in timeline["checks"]:
        if chk["status"] == "PASS":
            badge = "🟢 PASS"
        elif chk["status"] == "FAIL":
            badge = "🔴 ERROR"
        elif chk["status"] == "INFO":
            badge = "🔵 INFO"
        else:
            badge = "🟠 WARN"
        lines.append(f"| **{chk['metric']}** | `{chk['actual']}` | `{chk['target']}` | {badge} | {chk['advice']} |")
    lines.append("")

    # Mermaid Timeline Beat Graph
    lines.append("### 宏观幕间节拍流图")
    lines.append("")
    lines.append("```mermaid")
    lines.append("flowchart LR")
    node_ids: List[str] = []
    for idx, sec in enumerate(timeline["sections"]):
        nid = f"S{idx}"
        sec_label = f"{sec['section_title']} ({sec['content_duration_sec']:.1f}s / {sec['shot_count']}镜 / ASL {sec['asl_sec']:.2f}s)"
        sec_label_safe = sec_label.replace('"', "'")
        lines.append(f'    {nid}["{sec_label_safe}"]')
        node_ids.append(nid)
        if sec["shutter_event"]:
            sh = sec["shutter_event"]
            tid = sh["shutter_id"]
            lines.append(f'    {tid}["{sh["preset"]} {tid} ({sh["duration_frames"]}f / {sh["duration_sec"]:.2f}s)"]')
            node_ids.append(tid)
    if len(node_ids) > 1:
        lines.append("    " + " --> ".join(node_ids))
    lines.append("```")
    lines.append("")

    # Section 3: Shot-by-Shot Breakdown
    lines.append("## 三、 25fps 帧级逐镜导演施工详表")
    lines.append("")
    mode_badges = {
        "director": "【A轨·拆解态】",
        "luxury": "【B轨·大片态】",
        "hybrid": "【A→B·递麦混合】",
        "silent": "【纯画面呼吸】",
    }

    for sec in timeline["sections"]:
        t_range = f"{frames_to_mmss_cs(sec['start_frame'])} – {frames_to_mmss_cs(sec['content_end_frame'])}"
        rhetoric_str = "、".join(sec["rhetoric_formulas"]) if sec["rhetoric_formulas"] else "叙事推进"
        montage_tag = " · ⚡蒙太奇快切幕" if sec["is_montage_act"] else ""
        lines.append(
            f"### {sec['section_title']}（`{t_range}`｜净时长 `{sec['content_duration_sec']:.2f}s`｜`{sec['shot_count']} 镜`｜本幕 ASL `{sec['asl_sec']:.2f}s`{montage_tag}）"
        )
        lines.append(f"- **BGM 配乐指令**：{sec['bgm_cue']}")
        lines.append(f"- **命中王左修辞**：{rhetoric_str}")
        lines.append("")
        lines.append("| 镜号 | 时间码 (`MM:SS.cc` / `SMPTE`) | 时长 (帧) | 叙事轨 & 景别运镜 | 画面光影与锚点调度 | 双轨台词 & 屏幕高奢字卡 | Foley 超拟音 |")
        lines.append("| :---: | :---: | :---: | :--- | :--- | :--- | :--- |")

        for ev in sec["events"]:
            tc_str = (
                f"`{frames_to_mmss_cs(ev['start_frame'])}–{frames_to_mmss_cs(ev['end_frame'])}`<br>"
                f"(`{frames_to_smpte(ev['start_frame'])}` · `F{ev['start_frame']}–F{ev['end_frame']}`)"
            )
            dur_str = f"`{ev['duration_sec']:.2f}s`<br>(`{ev['frames']}f`)"
            end_tag = " 🏁落版" if ev["is_endcard"] else ""
            scale_str = f"**{mode_badges.get(ev['mode'], ev['mode'])}{end_tag}**<br>{ev['shot_scale']}<br>*{ev['camera_motion']}*"

            anchors_tag = f" `[锚点: {', '.join(ev['anchor_refs'])}]`" if ev["anchor_refs"] else ""
            mc_tag = f"<br>🔥 **【Match Cut】** {ev['match_cut_note']}" if ev["match_cut_note"] else ""
            vis_str = f"{ev['visual_description']}{anchors_tag}{mc_tag}"

            vo_parts: List[str] = []
            if ev["director_vo"]:
                vo_parts.append(f"**[导演VO]** {ev['director_vo']}")
            if ev["luxury_vo"]:
                vo_parts.append(f"**[大片VO]** *{ev['luxury_vo']}*")
            if ev["luxury_card"]:
                card_inline = ev["luxury_card"].replace("\n", " / ")
                vo_parts.append(f"**[高奢字卡]** `{card_inline}`")
            vo_str = "<br>".join(vo_parts) if vo_parts else "*（纯音乐与动作留白）*"
            sfx_str = ev["foley_sfx"] or "环境底噪延续"

            lines.append(
                f"| **{ev['shot_id']}** | {tc_str} | {dur_str} | {scale_str} | {vis_str} | {vo_str} | {sfx_str} |"
            )

        if sec["shutter_event"]:
            sh = sec["shutter_event"]
            tc_sh = (
                f"`{frames_to_mmss_cs(sh['start_frame'])}–{frames_to_mmss_cs(sh['end_frame'])}`<br>"
                f"(`F{sh['start_frame']}–F{sh['end_frame']}`)"
            )
            lines.append(
                f"| **{sh['shutter_id']}** | {tc_sh} | `{sh['duration_sec']:.2f}s`<br>(`{sh['duration_frames']}f`) | **【幕间光学转场】**<br>`{sh['preset']}` | {sh['description']} | *（底部字幕与字卡全清屏）* | **{sh['foley_sfx']}** |"
            )
        lines.append("")

    return "\n".join(lines)


def render_aigc_prompts_md(spec: Dict[str, Any], timeline: Dict[str, Any]) -> str:
    titles = spec["titles"]
    anchors = spec["anchors"]
    brand = spec["brand_vi"]
    ov = _resolve_storyboard_overrides(spec)
    is_caviar = is_caviar_related_spec(spec)

    lines: List[str] = []
    lines.append(f"# 100% AIGC 双锚点去塑料感提示词资产包：《{titles['outer_title']}》")
    lines.append("")
    lines.append("## 一、 全局生图与 I2V 一致性铁律")
    lines.append("")
    lines.append("- **画幅与帧率**：统一 `16:9` 横屏宽画幅（建议首帧 `1920×1080` 或 `2K`），时间轴基准 `25fps`。严格执行 **Wave 1 (G0 物理锚点) → Wave 2 (挂载参考图分片生图)**。")
    lines.append(f"- **色彩与胶片底色**：{ov['lut_note']}。")
    neg_line = "plastic CGI sheen, waxy airbrushed skin, stock photo smile, neon oversaturation, deformed hands, extra fingers, morphing geometry, garbled watermark, fast chaotic camera shake"
    if not is_caviar:
        neg_line += ", NO caviar eggs, NO black fish roe, NO commercial logos"
    lines.append(f"- **全局负向排斥词（Negative Prompt）**：`{neg_line}`。")
    lines.append("")

    # Section 2: Dual Anchors
    lines.append("## 二、 核心视觉双锚点锁定资产（Dual-Anchor Lock Assets）")
    lines.append("")
    prop = anchors["prop_anchor"]
    char = anchors["character_anchor"]

    lines.append(f"### 1. 核心道具锚点 `{prop.get('id', 'ANCHOR_PROP_01')}` —— {prop['name']}")
    if prop.get("locked_dimensions"):
        lines.append(f"- **锁死尺寸 (`locked_dimensions`)**：{prop['locked_dimensions']}")
    if prop.get("locked_silhouette"):
        lines.append(f"- **锁死轮廓 (`locked_silhouette`)**：{prop['locked_silhouette']}")
    if prop.get("locked_packaging"):
        lines.append(f"- **锁死包装 (`locked_packaging`)**：{prop['locked_packaging']}")
    if prop.get("mandatory_geometry_tokens"):
        toks = ", ".join(f"`{t}`" for t in prop["mandatory_geometry_tokens"])
        lines.append(f"- **强制几何锁死词 (`mandatory_geometry_tokens`)**：{toks}")
    if prop.get("visual_lock_rules"):
        lines.append(f"- **几何拓扑与材质锁死规则**：{prop['visual_lock_rules']}")
    lines.append("```text")
    lines.append(prompt_sanitizer(prop["prompt_en"], is_caviar_topic=is_caviar))
    lines.append("```")
    lines.append("")

    lines.append(f"### 2. 核心角色/超模锚点 `{char.get('id', 'ANCHOR_CHAR_01')}` —— {char['name']}")
    if char.get("visual_lock_rules"):
        lines.append(f"- **骨相、服饰与禁配饰锁死规则**：{char['visual_lock_rules']}")
    lines.append("```text")
    lines.append(prompt_sanitizer(char["prompt_en"], is_caviar_topic=is_caviar))
    lines.append("```")
    lines.append("")

    sec_anchors = anchors.get("secondary_anchors") or []
    for idx, sa in enumerate(sec_anchors, start=3):
        if isinstance(sa, dict) and sa.get("prompt_en"):
            lines.append(f"### {idx}. 次级辅助锚点 `{sa.get('id', f'ANCHOR_SUB_{idx:02d}')}` —— {sa.get('name', '辅助角色/图腾')}")
            if sa.get("visual_lock_rules"):
                lines.append(f"- **锁定规则**：{sa['visual_lock_rules']}")
            lines.append("```text")
            lines.append(prompt_sanitizer(str(sa["prompt_en"]), is_caviar_topic=is_caviar))
            lines.append("```")
            lines.append("")

    # Section 3: Brand VI Logo Hammer
    lines.append("## 三、 伪奢牌终极视觉锤与落版 Logo 生图提示词")
    lines.append("")
    lines.append(f"- **伪奢牌全称**：**{brand['brand_name_cn']}** (`{brand['brand_name_en']}`)｜造牌算法：`{brand.get('naming_algorithm', '-')}`")
    lines.append(f"- **视觉锤图形方案**：{brand['logo_design']}")
    lines.append(f"- **压轴 Slogan 字卡**：`{brand['closing_slogan']}`（`endcard_has_baked_slogan={bool(brand.get('endcard_has_baked_slogan', False))}`）")
    lines.append("```text")
    lines.append(prompt_sanitizer(brand["logo_prompt_en"], is_caviar_topic=is_caviar))
    lines.append("```")
    lines.append("")

    # Section 4: Shot-by-Shot Prompts
    lines.append("## 四、 全片逐镜首帧生图（First-Frame）& 图生视频（Kling / Seedance / Veo I2V）提示词")
    lines.append("")

    for sec in timeline["sections"]:
        lines.append(f"### {sec['section_title']}（`{frames_to_mmss_cs(sec['start_frame'])} – {frames_to_mmss_cs(sec['content_end_frame'])}`）")
        lines.append("")
        for ev in sec["events"]:
            refs = ", ".join(ev["anchor_refs"]) if ev["anchor_refs"] else "纯环境/空镜无锚点"
            mc_badge = " 🔥 **[首尾帧接力 Match Cut]**" if (ev["match_cut_note"] or ev["end_frame_prompt_en"]) else ""
            lines.append(
                f"#### `{ev['shot_id']}`｜`{frames_to_mmss_cs(ev['start_frame'])}–{frames_to_mmss_cs(ev['end_frame'])}`（裁切时长 `{ev['duration_sec']:.2f}s` / `{ev['frames']}帧`）｜{ev['shot_scale']} · {ev['camera_motion']}{mc_badge}"
            )
            lines.append(f"- **首帧挂载参考锚点**：`{refs}`")
            if ev["end_frame_prompt_en"]:
                if ev["end_anchor_refs"] is not None:
                    end_refs_str = ", ".join(ev["end_anchor_refs"]) if ev["end_anchor_refs"] else "纯环境/空镜无锚点 (显式置空 [])"
                else:
                    end_refs_str = refs
                lines.append(f"- **尾帧挂载参考锚点**：`{end_refs_str}`")
            lines.append(f"- **导演画面意图**：{ev['visual_description']}")
            if ev["match_cut_note"]:
                lines.append(f"- **匹配转场变形设计**：{ev['match_cut_note']}")
            lines.append("- **First-Frame Image Prompt（首帧生图 · 已净化 ANCHOR 占位符）**：")
            lines.append("```text")
            lines.append(prompt_sanitizer(ev["image_prompt_en"], is_caviar_topic=is_caviar))
            lines.append("```")
            if ev["end_frame_prompt_en"]:
                lines.append("- **End-Frame Image Prompt（匹配转场尾帧生图 · 已净化）**：")
                lines.append("```text")
                lines.append(prompt_sanitizer(ev["end_frame_prompt_en"], is_caviar_topic=is_caviar))
                lines.append("```")
            lines.append("- **I2V Motion Prompt（图生视频克制运镜）**：")
            lines.append("```text")
            lines.append(prompt_sanitizer(ev["i2v_motion_prompt_en"], is_caviar_topic=is_caviar, append_negatives=False))
            lines.append("```")
            lines.append("")

    return "\n".join(lines)


def render_srt(cues: List[Tuple[int, int, str]]) -> str:
    blocks: List[str] = []
    for idx, (s_frame, e_frame, text) in enumerate(cues, start=1):
        if e_frame <= s_frame:
            e_frame = s_frame + 1
        blocks.append(f"{idx}\n{frames_to_srt_ts(s_frame)} --> {frames_to_srt_ts(e_frame)}\n{text}\n")
    return "\n".join(blocks)


def compile_package(
    spec_data: Dict[str, Any],
    out_dir: Optional[Path],
    compat_v1: bool = False,
    min_duration_sec: Optional[float] = None,
    max_duration_sec: Optional[float] = None,
    registry_path: Optional[Path] = None,
    strict: bool = False,
    write_outputs: bool = True,
) -> Dict[str, Any]:
    normalized, _ = validate_and_normalize_spec(
        spec_data,
        compat_v1=compat_v1,
        min_duration_sec=min_duration_sec,
        max_duration_sec=max_duration_sec,
    )
    timeline = compile_timeline(normalized, registry_path=registry_path)

    failed_strict = bool(strict and not compat_v1 and timeline["hard_failures"])
    written_files: List[str] = []

    # Pre-write strict gate: ZERO disk writes when --strict fails or --validate-only is active
    if write_outputs and not failed_strict:
        if out_dir is None:
            raise ValueError("out_dir is required when write_outputs=True")
        out_dir.mkdir(parents=True, exist_ok=True)
        p_story = out_dir / "01_director_storyboard.md"
        p_aigc = out_dir / "02_aigc_prompts_pack.md"
        p_dir_srt = out_dir / "03_director_narration.srt"
        p_lux_srt = out_dir / "04_luxury_slogan_cards.srt"
        p_tl_json = out_dir / "timeline_25fps.json"

        p_story.write_text(render_storyboard_md(normalized, timeline), encoding="utf-8")
        p_aigc.write_text(render_aigc_prompts_md(normalized, timeline), encoding="utf-8")
        p_dir_srt.write_text(render_srt(timeline["director_srt_cues"]), encoding="utf-8")
        p_lux_srt.write_text(render_srt(timeline["luxury_srt_cues"]), encoding="utf-8")
        p_tl_json.write_text(
            json.dumps(timeline["timeline_25fps"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        written_files = [str(p_story), str(p_aigc), str(p_dir_srt), str(p_lux_srt), str(p_tl_json)]

    return {
        "out_dir": str(out_dir.resolve()) if out_dir is not None else "",
        "files": written_files,
        "wrote_files": bool(written_files),
        "failed_strict": failed_strict,
        "timeline": timeline,
    }


def build_self_test_spec() -> Dict[str, Any]:
    """
    Builds a canonical 35-shot TVC spec (`haute_horology_engineering` + `horology_iris`),
    compact CJK <= 440 chars (TTS projected ~148s <= 180s), full geometry tokens,
    cover_hero_prompt_en, terroir_research.real_facts, endcard_has_baked_slogan: false,
    and explicit empty `end_anchor_refs: []` match-cut shot.
    """

    def mk_shot(
        sid: str,
        dur: float,
        mode: str,
        scale: str,
        motion: str,
        vis: str,
        d_vo: str = "",
        l_vo: str = "",
        l_card: str = "",
        refs: Optional[List[str]] = None,
        end_refs: Optional[List[str]] = None,
        sfx: str = "",
        mc_note: str = "",
        end_prompt: str = "",
        extra_prompt_prefix: str = "",
    ) -> Dict[str, Any]:
        actual_refs = refs if refs is not None else ["ANCHOR_PROP_01"]
        geom_clause = (
            "36cm brushed stainless steel washbasin with rolled rim and mirror interior floral etching, "
            if "ANCHOR_PROP_01" in actual_refs
            else ""
        )
        shot_obj: Dict[str, Any] = {
            "shot_id": sid,
            "duration_sec": dur,
            "mode": mode,
            "shot_scale": scale,
            "camera_motion": motion,
            "visual_description": vis,
            "anchor_refs": actual_refs,
            "director_vo": d_vo,
            "luxury_vo": l_vo,
            "luxury_card": l_card,
            "foley_sfx": sfx,
            "match_cut_note": mc_note,
            "end_frame_prompt_en": end_prompt,
            "image_prompt_en": (
                f"{extra_prompt_prefix}Swiss horology atelier cinema frame ({sid}): {geom_clause}{vis}. "
                "Shot on ARRI Alexa 65, Panavision Primo 70mm, Kodak Vision3 500T 35mm film grain, "
                "realistic skin pores and natural micro-imperfections, zero CGI plastic sheen."
            ),
            "i2v_motion_prompt_en": f"Single controlled camera motion ({motion}), locked cinema rig stability, natural subtle micro-dynamics.",
        }
        if end_refs is not None:
            shot_obj["end_anchor_refs"] = end_refs
        return shot_obj

    return {
        "project_slug": "self_test_horology_steel_basin_v2",
        "duration_bounds_sec": {"min": 120.0, "max": 180.0},
        "humble_item": {
            "name": "不锈钢大脸盆",
            "price_cny": "9.9元",
            "regional_nickname": "宿舍省盆",
            "physical_traits": ["36cm冲压卷边圆弧口", "盆底激光印花暗纹", "外拉丝内镜面304钢"],
            "cheap_pain_points": ["宿舍洗脚洗衣服混用", "掉地上咣当巨响吵醒整栋楼"],
        },
        "titles": {
            "outer_title": "如何把不锈钢脸盆拍成买不起的样子",
            "inner_title": "如何把宿舍省盆  拍成买不起的样子",
        },
        "archetype": "haute_horology_engineering",
        "archetype_label": "⑤ 瑞士高级制表 / 精密金属微距工坊（自检定制版）",
        "audio_design": {
            "voice_a": "日内瓦制表主理人冷面拆解男中音（1.0x 近场干声，BGM -7.5dB）",
            "voice_b": "瑞士高级制表纪录片深沉大提琴感男低音（0.70x 精密厅堂混响）",
        },
        "transition_style": {
            "preset": "horology_iris",
            "primary_hex": "#C89B54",
            "secondary_hex": "#2B1D12",
            "flash_hex": "#E6F0F5",
            "description": "14帧(0.56s)12叶片拉丝黄铜制表光圈闭合再启",
        },
        "brand_vi": {
            "naming_algorithm": "pinyin_monogram",
            "brand_name_cn": "国民脸盆",
            "brand_name_en": "G M L P · GENEVE",
            "closing_slogan": "世界总在制造风浪 / 从容是端平自己的汪洋",
            "endcard_has_baked_slogan": False,
            "logo_design": "左侧2/3深胡桃木炭灰留白区叠印 Didot 古典罗马大写字标 G M L P，下方超宽距细黑体「国  民  脸  盆」",
            "logo_prompt_en": "Minimalist Swiss watchmaking atelier endcard plate: right 1/3 edge of a 36cm brushed stainless steel washbasin with rolled rim on dark walnut table, left 2/3 clean charcoal-walnut negative space reserved for vector typography, Kodak Vision3 500T 35mm film grain. Strictly NO text, NO watermark.",
            "typography_style": "画面正中象牙白极细无衬线体（Tracking +340，零标点全角大空格断句）+ 双层 Didot 罗马衬线落版",
        },
        "terroir_research": {
            "real_facts": [
                "国标 304 奥氏体不锈钢含铬约 18%、镍约 8%，冷冲压一次成型卷边工艺可显著提升盆口抗变形刚度。",
                "常见 36cm 宿舍圆盆采用外侧拉丝防刮、内壁抛光镜面双工艺，单价普遍在 9.9 至 19.9 元区间。",
            ],
        },
        "cover_hero_prompt_en": (
            "16:9 Swiss haute horology editorial hero cover photograph. Left 45% clean dark charcoal-walnut "
            "negative space reserved for headline typography; bottom-right 22% by 28% area kept dark and uncluttered "
            "as a duration safe zone. Positioned at the right golden third on a dark walnut watchmaker bench sits a "
            "single sculptural 36cm brushed stainless steel washbasin with rolled rim and mirror interior floral etching, "
            "raked by crisp 45-degree warm amber rim light and cool sapphire north-window fill. Shot on ARRI Alexa 65, "
            "Panavision Primo 70mm, Kodak Vision3 500T 35mm film grain. Strictly NO text, NO subtitles, NO watermark, NO commercial logos."
        ),
        "anchors": {
            "prop_anchor": {
                "id": "ANCHOR_PROP_01",
                "name": "36cm老式冲压卷边不锈钢大脸盆",
                "locked_dimensions": "直径 360mm × 高度 105mm × 8mm 卷边唇口",
                "locked_silhouette": "标准正圆宽卷边无手柄浅圆盆，严禁加耳柄或改方形",
                "locked_packaging": "无印刷无标签裸器呈现",
                "mandatory_geometry_tokens": [
                    "36cm",
                    "brushed stainless steel",
                    "rolled rim",
                    "mirror interior",
                ],
                "visual_lock_rules": "锁定36cm标准正圆宽卷边不锈钢盆拓扑，外侧拉丝哑光、内壁镜面反光带极浅暗纹，无手柄无塑料包边",
                "prompt_en": "Product turnaround reference sheet on pure white studio background (#FFFFFF), three views of a 36cm brushed stainless steel washbasin with rolled rim and mirror interior floral etching, sharp 8k industrial photography, Kodak Vision3 500T.",
            },
            "character_anchor": {
                "id": "ANCHOR_CHAR_01",
                "name": "清冷厌世日内瓦藏家男模",
                "visual_lock_rules": "28岁高颧骨清冷男模，炭灰羊绒廓形大衣内搭黑高领衫，裸腕无手表无首饰无戒指，严禁微笑",
                "prompt_en": "Character turnaround sheet on neutral gray backdrop, 28-year-old high-cheekbone male model with aloof deadpan expression, charcoal cashmere overcoat over black turtleneck, bare wrists, NO watch, NO jewelry, NO rings, natural realistic skin pores, Kodak Vision3 500T 35mm film grain.",
            },
        },
        "cold_open": {
            "act_title": "序幕：黄金3.8秒零BGM冷开场破题",
            "bgm_cue": "零BGM纯干声 + 极轻微瑞士擒纵环境底噪",
            "shots": [
                mk_shot(
                    "S01",
                    3.8,
                    "director",
                    "全景对称 (WS)",
                    "固定机位微呼吸",
                    "深胡桃木制表厅中央，冷漠男模将36cm不锈钢盆举于身侧冷视镜头",
                    d_vo="如何把宿舍省盆，拍成买不起的样子",
                    refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"],
                    sfx="纯干声无配乐",
                )
            ],
        },
        "acts": [
            {
                "act_id": "ACT_1",
                "act_title": "第一幕：微距藏拙与日内瓦机芯图谱赋魅",
                "bgm_cue": "120 BPM 瑞士擒纵微脉冲 + 钢片琴冷冽单音",
                "is_montage_act": False,
                "rhetoric_formulas": ["微距藏拙祛魅", "精密制表术语硬赋魅"],
                "shots": [
                    mk_shot("S02", 4.0, "director", "100mm极微距 (ECU)", "极慢横移", "硬斜光切过卷边圆弧，宛如铂金表圈", d_vo="先拍卷边圆弧，绝不露全貌。"),
                    mk_shot("S03", 3.8, "director", "100mm极微距 (ECU)", "缓慢推镜", "拉丝金属壁面细微水珠与微尘", d_vo="九块九的东西，越藏越贵。"),
                    mk_shot("S04", 4.0, "director", "俯拍特写 (CU)", "贴桌面斜移", "胡桃木台面铺手工铜版几何三视图", d_vo="手绘三视图，改叫冷锻表壳。"),
                    mk_shot("S05", 4.6, "hybrid", "微距仰拍 (CU)", "暗场慢旋", "银盆在暖金焦外虚空缓转", d_vo="这叫——", l_vo="冷锻月光银。", l_card="冷锻月光银 / 24/7 恒温光泽", sfx="金属低频共鸣"),
                    mk_shot("S06", 4.2, "luxury", "极微距特写 (ECU)", "固定浅景深", "一滴清水坠入盆底镜面泛起银色涟漪", l_vo="不惧水火。", l_card="真 正 的 奢 华 / 从 不 惧 怕 水 火", sfx="120fps清脆水滴声"),
                    mk_shot("S07", 3.8, "director", "近景 (MCU)", "缓慢拉镜", "银盆静置胡桃木制表台，蓝宝石冷光流淌", d_vo="名字听不懂，身价立刻翻倍。"),
                    mk_shot(
                        "S08",
                        4.8,
                        "director",
                        "微距下潜→破水匹配转场",
                        "首尾帧接力上浮破水 Match Cut",
                        "镜头潜入盆内清水气泡上浮，无缝破水接出古典石柱雨后倒影长廊",
                        d_vo="带着这盆水，直接切去欧洲长廊。",
                        refs=["ANCHOR_PROP_01"],
                        end_refs=[],
                        sfx="水下气泡与破水声",
                        mc_note="盆内水下银色反光气泡破水，无缝接出雨后古典石柱拱廊积水倒影",
                        end_prompt="Rain-wet antique limestone colonnade courtyard at golden hour seen emerging from a puddle reflection, dramatic shadows, ARRI Alexa 65, 35mm film grain.",
                        extra_prompt_prefix="(ANCHOR_PROP_01) ",
                    ),
                ],
            },
            {
                "act_id": "ACT_2",
                "act_title": "第二幕：贵族厌倦模特与遮半张脸铁律",
                "bgm_cue": "室内乐拨弦 Pizzicato + 低音单簧管暖雾长音",
                "is_montage_act": False,
                "rhetoric_formulas": ["贵族厌倦感吐槽", "反人体工学造型法则"],
                "shots": [
                    mk_shot("S09", 3.6, "director", "中近景 (MCU)", "正面慢速跟拍", "古典拱廊下冷漠男模缓步走来", d_vo="请出模特，表情千万别开心。", refs=["ANCHOR_CHAR_01"]),
                    mk_shot("S10", 3.6, "director", "面部特写 (CU)", "微荷兰角固定", "男模斜睨镜头呈现空洞厌倦感", d_vo="不能笑，更别像刚洗完脸。", refs=["ANCHOR_CHAR_01"]),
                    mk_shot("S11", 4.0, "director", "全景 (LS)", "固定大纵深", "空旷石柱光束中央孤立银盆，男模绕盆审视", d_vo="让他绕盆一圈，当成坠落月亮。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                    mk_shot("S12", 3.8, "director", "近景仰拍 (MCU)", "缓慢微旋", "男模双手捧盆迎向斜阳低头凝视", d_vo="眼神越悲悯，单价越离谱。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                    mk_shot("S13", 4.2, "director", "近景正面 (CU)", "固定对称", "男模竖举银盆遮住左半张脸冷视镜头", d_vo="只要遮住半张脸，自带五万溢价。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                    mk_shot("S14", 3.8, "director", "中全景 (MLS)", "背影慢镜跟拍", "男模将银盆如圆盾般夹在腋下走向尽头", d_vo="高端大片，从不讨论怎么洗脸。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                    mk_shot("S15", 4.4, "luxury", "特写 (CU)", "慢速推近", "盆内镜面倒映男模侧颜与廊柱流光", l_vo="映照灵魂。", l_card="不 是 盛 放 清 水 / 而 是 映 照 灵 魂", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                    mk_shot("S16", 3.6, "director", "近景 (MCU)", "前景廊柱横移", "男模指尖轻敲盆沿，镜头滑过石柱遮黑", d_vo="用好不是而是，九块九变九千九。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"], sfx="指尖轻叩金属清音"),
                ],
            },
            {
                "act_id": "ACT_3",
                "act_title": "第三幕：缺陷神圣化、尾字破功与双符号同框",
                "bgm_cue": "巴洛克独奏大提琴与弦乐四重奏",
                "is_montage_act": False,
                "rhetoric_formulas": ["物理短板逆向神圣化", "尾字破功", "双符号荒诞同框"],
                "shots": [
                    mk_shot("S17", 4.0, "director", "中景 (MS)", "缓慢横移", "音乐厅追光打在天鹅绒谱架旁银盆上", d_vo="它最大痛点，是落地动静太大。"),
                    mk_shot("S18", 4.0, "director", "手部特写 (CU)", "120fps慢镜", "调音师用包绒木槌轻敲银盆边沿", d_vo="在奢牌词典里，那叫声学共鸣。", sfx="悠长颂钵泛音"),
                    mk_shot("S19", 4.8, "director", "中全景同框 (MLS)", "滑轨缓慢揭示", "音乐厅舞台上三角钢琴旁架着不锈钢盆", d_vo="跟三角钢琴同台，一个古典，一个乱弹。", sfx="钢琴和弦接盆响"),
                    mk_shot("S20", 4.2, "luxury", "近景侧逆光 (MCU)", "极慢推镜", "金色尘埃中银盆微微震颤泛起声波纹", l_vo="余音绕梁。", l_card="百 年 锻 造    余 音 绕 梁"),
                    mk_shot("S21", 4.8, "luxury", "特写慢镜 (CU)", "120fps升格下坠", "银盆慢动作落向大理石激起金色光尘", l_vo="一盆落地，全楼皆惊。", l_card="一 盆 落 地    全 楼 皆 惊", sfx="定音鼓混叠铁盆咣当尾音"),
                    mk_shot("S22", 3.8, "director", "特写 (CU)", "固定微动", "台下礼服观众闭目陶醉微微颔首", d_vo="只要观众不敢捂耳，尴尬的就是你。", refs=[]),
                    mk_shot("S23", 4.0, "director", "极特写 (ECU)", "微距滑移", "盆底钢丝球细密划痕在逆光下如星轨", d_vo="盆底钢丝球划痕，那不叫磨损，叫星轨。"),
                    mk_shot("S24", 3.6, "director", "中景 (MS)", "缓慢拉远", "男模独坐第一排怀抱银盆凝望舞台", d_vo="铺垫到位，就能聊人生哲学了。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                ],
            },
            {
                "act_id": "ACT_4",
                "act_title": "第四幕：存在主义终极升维与 G M L P 视觉锤落版",
                "bgm_cue": "交响弦乐层层推高 → 落版仅留单音钢琴余韵",
                "is_montage_act": False,
                "rhetoric_formulas": ["存在主义废话升维", "云端哲学落回器物本体"],
                "shots": [
                    mk_shot("S25", 3.8, "director", "大远景 (ELS)", "90%留白固定", "海边悬崖阴云下男模端盆面朝大海", d_vo="最后带去海边，拍个留白大远景。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"], sfx="海浪与旷野风声"),
                    mk_shot("S26", 3.6, "director", "近景背影 (MCU)", "缓速环绕", "海风吹起大衣领口，银盆映出乌云", d_vo="开始聊风浪、边界与自我。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                    mk_shot("S27", 3.8, "director", "手部特写 (CU)", "固定微呼吸", "男模双手稳稳端平清水，水面微颤不洒", d_vo="总之，绝口不提它能洗脸。", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                    mk_shot("S28", 3.6, "director", "面部大特写 (ECU)", "极慢推近", "男模深邃眼眸倒映海天转头直视", d_vo="沉下嗓子，给出终极答案。", refs=["ANCHOR_CHAR_01"]),
                    mk_shot("S29", 4.2, "luxury", "远景对称 (LS)", "固定长凝视", "悬崖孤影端盆独立，天地留白", l_vo="世界总在起浪。", l_card="世 界    总 在 制 造 风 浪", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
                    mk_shot("S30", 4.6, "luxury", "微距俯拍 (CU)", "极慢拉镜", "盆面平静如镜倒映金色晚霞飞鸟", l_vo="从容是端平汪洋。", l_card="真 正 的 从 容 / 是 端 平 自 己 的 汪 洋", refs=["ANCHOR_PROP_01"]),
                    mk_shot("S31", 3.6, "director", "中近景 (MCU)", "慢动作转身", "男模将清水泼向空中化作金色水幕", d_vo="这时候，谁还敢往里泡脚？", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"], sfx="120fps水幕散落声"),
                    mk_shot("S32", 3.4, "director", "近景 (CU)", "缓慢俯摇", "石柱长廊青石地面，银盆静卧光影交界", d_vo="最后，打上四个大写字母收尾："),
                    mk_shot("S33", 2.8, "silent", "极特写 (ECU)", "45度流光微移", "夕阳沿着不锈钢卷边滑过凌厉高光", sfx="Sub-bass 低频蓄力"),
                    mk_shot("S34", 4.0, "luxury", "三分法贴地近景 (CU)", "极简固定留白", "右侧1/3露银盆边缘，左侧2/3深灰留白", l_vo="G M L P", l_card="G  M  L  P"),
                    mk_shot("S35", 4.8, "luxury", "三分法落版定格 (CU)", "固定微呼吸淡出纯黑", "落版底镜下方淡入宽距细黑体中文真名", l_vo="国民脸盆。", l_card="G  M  L  P\n国  民  脸  盆", sfx="单音钢琴余韵消散"),
                ],
            },
        ],
    }


def parse_srt_timestamps(srt_content: str) -> List[Tuple[int, int]]:
    pattern = re.compile(
        r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})"
    )
    spans: List[Tuple[int, int]] = []
    for m in pattern.finditer(srt_content):
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(x) for x in m.groups())
        t1 = ((h1 * 3600 + m1 * 60 + s1) * 1000) + ms1
        t2 = ((h2 * 3600 + m2 * 60 + s2) * 1000) + ms2
        assert t2 > t1, f"Invalid SRT span: {t1} -> {t2}"
        spans.append((t1, t2))
    return spans


def _verify_self_test_outputs(result: Dict[str, Any]) -> None:
    tl = result["timeline"]
    assert len(tl["hard_failures"]) == 0, f"Self-test triggered unexpected failures: {tl['hard_failures']}"
    assert len(tl["warnings"]) == 0, f"Self-test triggered unexpected warnings: {tl['warnings']}"
    assert tl["shutter_count"] == 4, f"Expected 4 horology_iris transitions, got {tl['shutter_count']}"
    assert 120.0 <= tl["total_duration_sec"] <= 180.0, f"Duration out of range: {tl['total_duration_sec']}"
    assert tl["tts_projected_sec"] <= 180.0, f"TTS projected duration exceeded 180s: {tl['tts_projected_sec']}"
    assert tl["total_cjk_chars"] <= 440, f"Self-test CJK chars should be <=440, got {tl['total_cjk_chars']}"

    files = [Path(f) for f in result["files"]]
    assert len(files) == 5, f"Expected 5 deliverables including timeline_25fps.json, got {len(files)}"
    for fp in files:
        assert fp.exists() and fp.stat().st_size > 200, f"Deliverable missing or empty: {fp}"

    # Verify timeline_25fps.json schema
    tl_json = json.loads(files[4].read_text(encoding="utf-8"))
    assert tl_json["schema_version"] == "2.0"
    assert tl_json["transition_style"]["preset"] == "horology_iris"
    assert tl_json["shutter_style"]["preset"] == "horology_iris"
    assert "horology_iris" in tl_json["transition_palettes"]
    assert tl_json["duration_bounds_sec"] == {"min": 120.0, "max": 180.0}
    shot_events = [e for e in tl_json["events"] if e["event_type"] == "shot"]
    shutter_events = [e for e in tl_json["events"] if e["event_type"] == "shutter"]
    assert len(shot_events) == 35
    assert len(shutter_events) == 4
    assert shot_events[-1]["is_endcard"] is True
    assert shot_events[-1]["endcard_has_baked_slogan"] is False
    assert shot_events[-1]["image_rel"] == "assets/frames/S35.jpg"
    assert shot_events[-1]["bg_image_rel"] == "assets/frames/S35_bg.jpg"
    assert shot_events[-1]["luxury_card_cue"]["suppress_visual_overlay"] is False
    s08 = next(e for e in shot_events if e["shot_id"] == "S08")
    assert s08["end_image_rel"] == "assets/frames/S08_end.jpg"

    # Verify prompt sanitization in 02_aigc_prompts_pack.md
    aigc_md = files[1].read_text(encoding="utf-8")
    assert "(ANCHOR_PROP_01)" not in aigc_md, "Raw ANCHOR_PROP_01 leaked into 02_aigc_prompts_pack.md!"
    assert "NO caviar eggs, NO black fish roe, NO commercial logos" in aigc_md

    # Verify SRT 0ms overlap
    dir_spans = parse_srt_timestamps(files[2].read_text(encoding="utf-8"))
    lux_spans = parse_srt_timestamps(files[3].read_text(encoding="utf-8"))
    assert len(dir_spans) >= 20, "Too few director SRT cues compiled"
    assert len(lux_spans) >= 6, "Too few luxury slogan SRT cues compiled"
    for ds, de in dir_spans:
        for ls, le in lux_spans:
            assert max(ds, ls) >= min(de, le), f"Overlap detected between SRT tracks: ({ds},{de}) vs ({ls},{le})"


def _run_negative_unit_tests(base_spec: Dict[str, Any]) -> None:
    """Runs mandatory negative & regression unit assertions for 3-tier strict compiler."""
    # Test 1: >650 CJK chars triggers TTS budget failure & outputs Top-5 longest shots
    spec1 = copy.deepcopy(base_spec)
    for act in spec1["acts"]:
        for sh in act["shots"]:
            if sh.get("director_vo"):
                sh["director_vo"] = sh["director_vo"] + "这里强行塞入一大段冗长啰嗦的解释旁白以触发实证语速预算红线"
    norm1, _ = validate_and_normalize_spec(spec1)
    tl1 = compile_timeline(norm1)
    assert tl1["total_cjk_chars"] > 650, f"Test 1 setup expected >650 CJK chars, got {tl1['total_cjk_chars']}"
    tts_chk = next(c for c in tl1["checks"] if "TTS" in c["metric"])
    assert tts_chk["status"] == "FAIL", f"Test 1 FAILED: >650 CJK chars did not fail TTS budget check! ({tl1['tts_projected_sec']}s)"
    assert "Top-5" in tts_chk["advice"] and len(tl1["tts_top5_longest_shots"]) == 5

    # Test 2: S01 > 18 chars fails cold-open check; S01 missing middle core word fails ERROR; omitting leading '如何' is WARN
    spec2 = copy.deepcopy(base_spec)
    spec2["cold_open"]["shots"][0]["director_vo"] = "如何把咱们宿舍天天用来洗脚的九块九不锈钢大脸盆拍成彻底买不起的样子"
    norm2, _ = validate_and_normalize_spec(spec2)
    tl2 = compile_timeline(norm2)
    co_chk = next(c for c in tl2["checks"] if "S01" in c["metric"] and "字数" in c["metric"])
    assert co_chk["status"] == "FAIL", "Test 2 FAILED: S01 > 18 chars did not fail cold-open check!"

    spec2b = copy.deepcopy(base_spec)
    spec2b["titles"]["inner_title"] = "如何把东北省服  拍得让人穿不起"
    spec2b["cold_open"]["shots"][0]["director_vo"] = "如何把东北省服，拍得穿不起"
    tl2b = compile_timeline(validate_and_normalize_spec(spec2b)[0])
    s01_sync_b = next(c for c in tl2b["checks"] if "声画核心词" in c["metric"])
    assert s01_sync_b["status"] == "FAIL", "Test 2b FAILED: missing middle core chars must be Hard ERROR!"

    spec2c = copy.deepcopy(base_spec)
    spec2c["cold_open"]["shots"][0]["director_vo"] = "把宿舍省盆，拍成买不起的样子"
    tl2c = compile_timeline(validate_and_normalize_spec(spec2c)[0])
    s01_sync_c = next(c for c in tl2c["checks"] if "声画核心词" in c["metric"])
    assert s01_sync_c["status"] == "WARN", "Test 2c FAILED: omitting leading '如何' must downgrade to Soft WARN!"
    assert not tl2c["hard_failures"], f"Test 2c FAILED: WARN must not enter hard_failures: {tl2c['hard_failures']}"

    # Test 3: invalid naming_algorithm fails validation
    spec3 = copy.deepcopy(base_spec)
    spec3["brand_vi"]["naming_algorithm"] = "invalid_fake_algorithm"
    raised = False
    try:
        validate_and_normalize_spec(spec3)
    except SpecValidationError as exc:
        raised = "naming_algorithm" in str(exc)
    assert raised, "Test 3 FAILED: invalid naming_algorithm did not raise SpecValidationError!"

    # Test 4: "24/7" luxury card stays intact (does NOT split on bare '/') and ALL 8 archetypes split ' / ' -> '\n'
    card_247 = format_luxury_card_text("24/7 恒温守护 / 1/100 精度", "haute_horology_engineering")
    assert card_247 == "24/7 恒温守护\n1/100 精度", f"Test 4 FAILED: unified newline card corrupted -> {card_247!r}"
    card_cn = format_luxury_card_text("24/7 匠心 / 千年一器", "chinese_imperial_liquor")
    assert card_cn == "24/7 匠心\n千年一器", f"Test 4 FAILED: CN card corrupted -> {card_cn!r}"

    # Test 5: missing mandatory_geometry_tokens fails strict check & ANCHOR_PROP_01 is sanitized
    spec5 = copy.deepcopy(base_spec)
    spec5["anchors"]["prop_anchor"]["mandatory_geometry_tokens"] = []
    norm5, _ = validate_and_normalize_spec(spec5)
    tl5 = compile_timeline(norm5)
    geom_chk = next(c for c in tl5["checks"] if "RC-5" in c["metric"])
    assert geom_chk["status"] == "FAIL", "Test 5 FAILED: missing mandatory_geometry_tokens did not fail strict check!"
    sanitized = prompt_sanitizer("Macro of ANCHOR_PROP_01 (ANCHOR_CHAR_01) on dark walnut table.", is_caviar_topic=False)
    assert "ANCHOR_PROP_01" not in sanitized and "ANCHOR_CHAR_01" not in sanitized, f"Test 5 FAILED: anchor leaked -> {sanitized!r}"
    assert "NO caviar eggs, NO black fish roe, NO commercial logos" in sanitized, f"Test 5 FAILED: missing anti-caviar guard -> {sanitized!r}"

    # Test 6: end_anchor_refs: [] preserved as [] + dynamic registry cliche check triggers + zero disk write on strict fail
    norm6, _ = validate_and_normalize_spec(copy.deepcopy(base_spec))
    tl6 = compile_timeline(norm6)
    s08_ev = next(ev for sec in tl6["sections"] for ev in sec["events"] if ev["shot_id"] == "S08")
    assert s08_ev["end_anchor_refs"] == [], f"Test 6 FAILED: end_anchor_refs [] was not preserved! Got {s08_ev['end_anchor_refs']!r}"

    spec6 = copy.deepcopy(base_spec)
    spec6["acts"][0]["shots"][0]["visual_description"] += "，置于黑板岩盘上并用料理镊夹起，灵感源自 Maison 工艺。"
    with tempfile.TemporaryDirectory(prefix="luxury_tvc_regtest_") as rtmp:
        reg_file = Path(rtmp) / "tvc_series_registry.json"
        reg_file.write_text(
            json.dumps(
                {
                    "projects": [
                        {
                            "project_slug": "prev_ep_01",
                            "archetype": "haute_horology_engineering",
                            "naming_algorithm": "pinyin_monogram",
                        }
                    ],
                    "banned_cliches": ["手工铜版"],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        strict_out = Path(rtmp) / "must_not_be_created"
        res6b = compile_package(spec6, strict_out, registry_path=reg_file, strict=True)
        assert res6b["failed_strict"] is True and not strict_out.exists(), (
            "Test 6 FAILED: --strict failure wrote files to disk!"
        )
        tl6b = res6b["timeline"]
        rc4_chk = next(c for c in tl6b["checks"] if "RC-4" in c["metric"])
        assert rc4_chk["status"] == "FAIL", "Test 6 FAILED: dynamic registry & cliche check did not trigger!"
        assert "黑板岩" in rc4_chk["actual"] and "料理镊" in rc4_chk["actual"] and "近3期重复母版" in rc4_chk["actual"], (
            f"Test 6 FAILED: expected cliche + registry collision details, got: {rc4_chk['actual']}"
        )

    # Test 7: director mode + luxury_card & razor-thin anchor prompt both trigger Hard ERROR
    spec7 = copy.deepcopy(base_spec)
    spec7["acts"][0]["shots"][0]["luxury_card"] = "非法字卡"
    spec7["anchors"]["prop_anchor"]["prompt_en"] += " Features a razor-thin metallic edge."
    tl7 = compile_timeline(validate_and_normalize_spec(spec7)[0])
    dir_chk = next(c for c in tl7["checks"] if "禁填高奢字卡" in c["metric"])
    flat_chk = next(c for c in tl7["checks"] if "反物理压扁词" in c["metric"])
    assert dir_chk["status"] == "FAIL", "Test 7 FAILED: director + luxury_card did not trigger Hard ERROR!"
    assert flat_chk["status"] == "FAIL", "Test 7 FAILED: razor-thin in anchor prompt did not trigger Hard ERROR!"


def run_self_test(custom_out_dir: Optional[str] = None) -> int:
    print(f"▶ Running Luxury Parody TVC Compiler v{VERSION} Self-Test (25fps + 7 Negative Unit Tests)...")
    spec = build_self_test_spec()

    if custom_out_dir:
        out_path = Path(custom_out_dir)
        result = compile_package(spec, out_path, strict=True)
        _verify_self_test_outputs(result)
    else:
        with tempfile.TemporaryDirectory(prefix="luxury_tvc_selftest_") as tmpdir:
            out_path = Path(tmpdir)
            result = compile_package(spec, out_path, strict=True)
            _verify_self_test_outputs(result)

    _run_negative_unit_tests(spec)

    tl = result["timeline"]
    ts = tl["transition_style"]
    print(
        f"✅ SELF-TEST PASSED (0 errors, {len(tl['soft_warnings'])} warnings, 7/7 negative unit tests PASS)\n"
        f"   • Total Duration : {tl['total_duration_sec']:.2f}s ({tl['total_frames']} frames @ {FPS}fps) | TTS Projected: {tl['tts_projected_sec']:.2f}s ({tl['total_cjk_chars']} CJK chars)\n"
        f"   • Shots & Trans  : {tl['total_shots']} shots + {tl['shutter_count']} × {ts['frames']}f `{ts['preset']}`\n"
        f"   • Overall ASL    : {tl['overall_asl']:.2f}s/shot (Target: [2.20s, 6.00s])\n"
        f"   • Dual-Track Mix : Director {tl['director_ratio_pct']:.1f}% vs Luxury {tl['luxury_ratio_pct']:.1f}% (Target: [10%, 35%])\n"
        f"   • Deliverables   : 5 files (including timeline_25fps.json schema 2.0)\n"
        f"   • SRT Cues       : {len(tl['director_srt_cues'])} director cues / {len(tl['luxury_srt_cues'])} luxury card cues (0ms overlap)"
    )
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=f"Compile a Wang Zuo style Luxury Parody TVC JSON spec (v{VERSION}) into 5 production deliverables."
    )
    parser.add_argument("spec_json", nargs="?", help="Path to input spec.json")
    parser.add_argument("--out-dir", help="Output directory for the 5 compiled deliverables")
    parser.add_argument("--self-test", action="store_true", help=f"Run built-in v{VERSION} 25fps schema, compilation & negative unit tests")
    parser.add_argument("--validate-only", action="store_true", help="Run full validation & 3-tier gate checks without writing any files to disk (exit 0 on pass/warn, exit 3 on ERROR)")
    parser.add_argument("--print-schema", action="store_true", help="Print compact authoritative JSON skeleton & current compiler thresholds and exit 0")
    parser.add_argument("--strict", dest="strict", action="store_true", default=True, help="Exit with code 3 on any Hard ERROR with zero disk writes (default: enabled)")
    parser.add_argument("--no-strict", dest="strict", action="store_false", help="Do not fail exit code on Hard ERROR gates")
    parser.add_argument("--compat-v1", action="store_true", help="Enable v1.0 legacy spec compatibility (maps legacy shutter presets to noir_jcut and relaxes strict gates)")
    parser.add_argument("--min-duration-sec", type=float, default=None, help="Override minimum total duration gate in seconds (default 120.0)")
    parser.add_argument("--max-duration-sec", type=float, default=None, help="Override maximum total duration gate in seconds (default 180.0)")
    parser.add_argument("--registry", type=str, default=None, help="Optional path to tvc_series_registry.json (auto-discovered via discover_registry_path if omitted)")
    parser.add_argument("--no-registry", action="store_true", help="Disable automatic series registry lookup")
    parser.add_argument("--format", choices=("compact", "json", "verbose"), default="compact", help="Output format (default: compact)")
    args = parser.parse_args(argv)

    if args.print_schema:
        print(json.dumps(build_schema_summary(), ensure_ascii=False, indent=2))
        return 0

    if args.self_test:
        return run_self_test(args.out_dir)

    if not args.spec_json:
        parser.error("必须提供 `<spec.json>`（配合 `--out-dir <dir>` 或 `--validate-only`），或使用 `--self-test` / `--print-schema`。")
    if not args.validate_only and not args.out_dir:
        parser.error("编译落盘模式必须提供 `--out-dir <output_dir>`；若仅校验不写盘请传 `--validate-only`。")

    spec_path = Path(args.spec_json)
    if not spec_path.is_file():
        print(f"❌ 找不到输入规格文件: {spec_path}", file=sys.stderr)
        return 1

    try:
        spec_data = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"❌ JSON 语法解析失败 ({spec_path}): {exc}", file=sys.stderr)
        return 1

    out_dir_path = Path(args.out_dir) if args.out_dir else None
    reg_probe_dir = out_dir_path if out_dir_path is not None else spec_path.parent
    if args.no_registry:
        reg_path: Optional[Path] = None
    elif args.registry:
        reg_path = Path(args.registry)
    else:
        cand = discover_registry_path(reg_probe_dir)
        reg_path = cand if cand.is_file() else None

    try:
        result = compile_package(
            spec_data,
            out_dir_path,
            compat_v1=args.compat_v1,
            min_duration_sec=args.min_duration_sec,
            max_duration_sec=args.max_duration_sec,
            registry_path=reg_path,
            strict=args.strict,
            write_outputs=not args.validate_only,
        )
    except SpecValidationError as exc:
        print(f"❌ spec.json 结构完整性校验未通过:\n{exc}", file=sys.stderr)
        return 2

    tl = result["timeline"]
    ts = tl["transition_style"]
    failed_strict = bool(result["failed_strict"])
    soft_warnings = tl["soft_warnings"]
    info_checks = tl["info_checks"]

    if args.format == "json":
        print(
            json.dumps(
                {
                    "version": VERSION,
                    "mode": "validate-only" if args.validate_only else "compile",
                    "status": "ERROR" if failed_strict else ("WARN" if soft_warnings else "PASS"),
                    "wrote_files": result["wrote_files"],
                    "out_dir": result["out_dir"],
                    "files": [os.path.basename(f) for f in result["files"]],
                    "total_duration_sec": tl["total_duration_sec"],
                    "tts_projected_sec": tl["tts_projected_sec"],
                    "tts_top5_longest_shots": tl["tts_top5_longest_shots"],
                    "total_shots": tl["total_shots"],
                    "track_a_cjk": tl["track_a_cjk_chars"],
                    "track_b_cjk": tl["track_b_cjk_chars"],
                    "detected_polyphones_count": len(tl["detected_polyphones"]),
                    "sandhi_candidates": tl["sandhi_candidates"],
                    "hard_failures": tl["hard_failures"],
                    "soft_warnings": soft_warnings,
                    "info_checks": info_checks,
                    "warnings": tl["warnings"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 3 if failed_strict else 0

    if args.format == "compact":
        slug = spec_data.get("project_slug") or (out_dir_path.name if out_dir_path else spec_path.parent.name)
        mode_tag = "VALIDATE-ONLY " if args.validate_only else ""
        for chk in tl["hard_failures"]:
            print(f"[ERROR] {chk['metric']} ({chk['actual']} vs {chk['target']}) -> Fix: {chk['advice']}", file=sys.stderr)
        for chk in soft_warnings:
            print(f"[WARN] {chk['metric']} ({chk['actual']}) -> {chk['advice']}")
        for chk in info_checks:
            print(f"[INFO] {chk['metric']}: {chk['actual']}")
        if failed_strict:
            print(
                f"❌ --strict 门禁阻断 ({mode_tag}零写盘): {len(tl['hard_failures'])} 项 ERROR / {len(soft_warnings)} 项 WARN (exit 3)",
                file=sys.stderr,
            )
            return 3
        badge = "⚠️ PASS-WITH-WARN" if soft_warnings else "✅ PASS"
        print(
            f"{badge} {mode_tag}v{VERSION} | {slug} | {tl['total_duration_sec']:.2f}s ({tl['total_shots']}镜+{tl['shutter_count']}×{ts['preset']}) | "
            f"TTS {tl['tts_projected_sec']:.1f}s (A={tl['track_a_cjk_chars']}/B={tl['track_b_cjk_chars']}) | "
            f"ERROR=0 WARN={len(soft_warnings)} INFO={len(info_checks)}"
        )
        if result["wrote_files"]:
            print(f"   out={result['out_dir']} | files={','.join(os.path.basename(f) for f in result['files'])}")
        return 0

    mode_hdr = "校验完成 (validate-only，零写盘)" if args.validate_only else "编译完成"
    if not failed_strict:
        print(f"✅ {mode_hdr} (v{VERSION})！{('输出目录: ' + result['out_dir']) if result['wrote_files'] else ''}")
        for fpath in result["files"]:
            print(f"   • {os.path.basename(fpath)}")
    print(
        f"📊 时间轴摘要: 总时长 {tl['total_duration_sec']:.2f}s ({tl['total_frames']}f @ 25fps) | "
        f"TTS预估 {tl['tts_projected_sec']:.2f}s (A={tl['track_a_cjk_chars']}/B={tl['track_b_cjk_chars']}字) | "
        f"{tl['total_shots']} 镜 + {tl['shutter_count']} 次 `{ts['preset']}` ({ts['frames']}f) | "
        f"ASL {tl['overall_asl']:.2f}s | 大片态占比 {tl['luxury_ratio_pct']:.1f}%"
    )
    if tl["hard_failures"]:
        print("🔴 Hard ERROR 门禁阻断:")
        for chk in tl["hard_failures"]:
            print(f"   - [ERROR:{chk['metric']}] {chk['actual']} (目标 {chk['target']}) -> {chk['advice']}", file=sys.stderr)
    if soft_warnings:
        print("🟠 Soft WARN 建议项 (不阻塞退出):")
        for chk in soft_warnings:
            print(f"   - [WARN:{chk['metric']}] {chk['actual']} -> {chk['advice']}")
    if info_checks:
        print("🔵 INFO 信息摘要:")
        for chk in info_checks:
            print(f"   - [INFO:{chk['metric']}] {chk['actual']}")
    if failed_strict:
        print(
            f"❌ --strict 门禁阻断（零写盘）：存在 {len(tl['hard_failures'])} 项未通过核心 ERROR 红线（退出码 3）。",
            file=sys.stderr,
        )
        return 3
    if not tl["hard_failures"] and not soft_warnings:
        print(f"🟢 全部 {len(tl['checks'])} 项 v{VERSION} 节拍、语速、几何锁、反套话与双轨互斥指标均 PASS！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
