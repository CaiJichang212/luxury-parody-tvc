#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.0.0 — Pure-Stdlib 25fps Production Asset Compiler
Compiles a validated `spec.json` into 5 industrial deliverables:
  1. 01_director_storyboard.md
  2. 02_aigc_prompts_pack.md
  3. 03_director_narration.srt
  4. 04_luxury_slogan_cards.srt
  5. timeline_25fps.json (v2.0 unified schema)

Zero third-party pip dependencies (Python 3 standard library only).
"""

import argparse
import copy
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

VERSION = "2.0.0"
FPS = 25
WIDTH = 1920
HEIGHT = 1080

# Flexible Duration Gate (v2.0 golden target: 145–175s, default gate: 120–180s)
DEFAULT_MIN_DURATION_SEC = 120.0
DEFAULT_MAX_DURATION_SEC = 180.0

# Empirical TTS Duration Budgeter constants (RC-2)
EST_RATE_A_CJK = 4.10       # Track A director VO: ~4.10 CJK chars/sec
EST_RATE_B_CJK = 1.95       # Track B luxury VO: ~1.95 CJK chars/sec
EST_RATE_EN_WORDS = 2.10    # Foreign/English words/sec
PAD_A_SEC = 0.24
PAD_B_SEC = 0.40
PAD_HYBRID_SEC = 0.48
PAD_ENDCARD_SEC = 1.10

# 8 Valid Aesthetic Archetypes (v2.0 Shared Data Contract)
ARCHETYPE_PRESETS: Dict[str, Dict[str, str]] = {
    "western_haute_couture": {
        "label": "① 西式先锋高定 / 马术皮具旷野大片 (Hermès / CHANEL / Balenciaga 母版)",
        "voice_a": "王左式松弛冷面吐槽男中音（1.0x 近场干声，笑点词前微顿 0.3s，BGM 闪避 -7.5dB）",
        "voice_b": "顶奢预告片沧桑颗粒感男低音（0.72x + Large Hall Reverb）或法式慵懒贴耳气声女声耳语",
        "card_style": "画面几何正中纯白细体无衬线（Tracking +350，零标点全角大空格断句）+ Didone罗马衬线/Futura粗黑大写Logo",
        "lut_note": "Kodak Portra 400 / Vision3 500T 青绿荒原与勃艮第酒红低饱和胶片 LUT",
        "default_transition_preset": "noir_jcut",
    },
    "atelier_sculpture_design": {
        "label": "② 工坊溯源 / 现代雕塑家居存在主义大片 (Cartier / Cassina / Gucci 柱廊母版)",
        "voice_a": "王左式冷面导演监视器拆解男声（1.0x 干声清晰靠前，偶带戏谑反差语气）",
        "voice_b": "卡地亚/劳力士御用磁性中文男低音炮（0.70x 重混响，纯中文翻译腔反驳体，片尾庄严顿读中文土名）",
        "card_style": "画面正中纯白雅致细黑体（Tracking +320，无标点）+ 片尾2/3冷灰留白区叠印 Didot 罗马大写拼音缩写双层字标",
        "lut_note": "上半场爱马仕焦糖暖橙暗角影棚影调 + 下半场古典石柱骑楼暖金斜阳胶片 LUT",
        "default_transition_preset": "horology_iris",
    },
    "michelin_caviar_terroir": {
        "label": "③ 米其林三星 Fine Dining / 风土料理与沙龙美学大片 (Chef's Table / Petrossian 母版)",
        "voice_a": "纪录片级醇厚冷静男中低音（1.0x 近场干声，一本正经念出荒诞美食吐槽）",
        "voice_b": "低半个八度史诗预告片大混响男低音 + 片尾落版切换纯正欧陆/外语男低音念白",
        "card_style": "画面几何正中纤细高奢纯白无衬线体（Tracking +400，全角空格断句）+ 纯黑虚空香槟金容器 45° 扫光落版",
        "lut_note": "Chiaroscuro 顶侧硬光纯暗微距影调 + 清水混凝土冷灰与高山草甸翠绿高反差电影 LUT",
        "default_transition_preset": "liquid_refraction",
    },
    "chinese_imperial_liquor": {
        "label": "④ 中式政商高端名酒 / 山河岁月国礼大片 (央视茅台 / 洋河政商 TVC 母版)",
        "voice_a": "自然松弛带冷幽默吐槽感的导演干声旁白（1.0x 中频饱满，一针见血拆解酒局套路）",
        "voice_b": "三十年窖藏级央视白酒配音腔（0.70x 极慢浑厚男低音，强胸腔共鸣与大厅混响，“吐字有挂杯感”）",
        "card_style": "黄金分割位/正中烫金渐变思源宋体双行对联（#F7E29E→#C99B3B）+ 中式古典回纹线 + 阳文篆刻朱砂红印 + 黑金山水负空间Logo",
        "lut_note": "暗墨绿丝绒汉玉柔光 + 喀斯特暖金云海 + 古窖丁达尔琥珀体积光电影 LUT",
        "default_transition_preset": "lacquer_seal",
    },
    "haute_horology_engineering": {
        "label": "⑤ 瑞士高级制表 / 精密机械微距工程大片 (Patek Philippe / Audemars Piguet / Leica 母版)",
        "voice_a": "冷静克制的日内瓦制表工坊主理人拆解男声（1.0x 近场精准吐字，带一丝黑色幽默反讽）",
        "voice_b": "百年瑞士制表纪录片深沉大提琴感男低音（0.70x 精密厅堂混响，字字如擒纵落榫）",
        "card_style": "画面正中象牙白极细无衬线体（Tracking +340，零标点全角空格断句）+ 拉丝黄铜细线与 Didot 罗马大写落版",
        "lut_note": "日内瓦北窗冷银蓝宝石反光 + 深胡桃木与拉丝黄铜 3500K 暖金掠射胶片 LUT",
        "default_transition_preset": "horology_iris",
    },
    "renaissance_apothecary_alchemy": {
        "label": "⑥ 文艺复兴炼金药房 / 植物蒸馏与星盘手稿大片 (Aesop / Santa Maria Novella / Officine Universelle Buly 母版)",
        "voice_a": "博学毒舌的欧洲博物学策展人旁白（1.0x 温和带讽刺，把街边工艺翻译成炼金术手稿）",
        "voice_b": "哥特修道院图书馆低沉沙哑男低音（0.68x 教堂穹顶长混响，慢速顿读草本与年份铭文）",
        "card_style": "羊皮纸暖象牙白古典衬线体（Tracking +360，无标点）+ 铜版星盘细线框与拉丁年份徽记落版",
        "lut_note": "伦勃朗琥珀药瓶明暗法 + 深橄榄墨绿与铜锈暖棕低饱和电影胶片 LUT",
        "default_transition_preset": "astrolabe_ink",
    },
    "sothebys_auction_archive": {
        "label": "⑦ 苏富比顶拍档案 / 博物馆孤品鉴藏大片 (Sotheby's / Christie's / Louvre Archive 母版)",
        "voice_a": "冷峻克制的拍卖行资深图录专家旁白（1.0x 冷静报价口吻，把廉价日用品讲成拍场孤品）",
        "voice_b": "美术馆策展纪录片深沉庄重男低音（0.70x 展厅混响，落锤般克制念出藏品编号与真名）",
        "card_style": "极简冷白博物馆图录无衬线体（Tracking +380，全角空格断句）+ 拍卖图录极细分割线与编号落版",
        "lut_note": "美术馆聚光灯高反差冷炭灰 + 金属高光锐利反差 Kodak Double-X / Vision3 500T LUT",
        "default_transition_preset": "brushed_blade",
    },
    "oriental_scholar_ceremony": {
        "label": "⑧ 东方文人雅集 / 宋明器物与茶道大漆大片 (故宫文创 / 京都百年老铺 / 宋瓷漆器美学母版)",
        "voice_a": "温润而带冷面幽默的当代文人导演干声（1.0x 咬字清朗，一本正经解构中式仪式感）",
        "voice_b": "清雅沉厚古琴伴奏级中文男低音（0.72x 厅堂余韵，古雅停顿收束至器物俗名）",
        "card_style": "月白/淡金细宋体双行留白字卡（Tracking +320，无标点）+ 极简大漆朱砂方印与书法风留白落版",
        "lut_note": "天青汝窑柔光 + 黑曜大漆温润高光与宣纸暖灰低饱和东方电影 LUT",
        "default_transition_preset": "lacquer_seal",
    },
}

# 7 Valid Sprocket-Free Transition Presets (v2.0 Shared Data Contract)
TRANSITION_PRESETS: Dict[str, Dict[str, Any]] = {
    "noir_jcut": {
        "preset": "noir_jcut",
        "frames": 10,
        "primary_hex": "#18181A",
        "secondary_hex": "#0B0B0D",
        "flash_hex": "#F2EDE4",
        "description": "10帧(0.40s)暗黑光学淡入黑曜石 + 暖象牙白极细地平线光脉无缝揭幕",
        "foley_sfx": "极低频空气呼吸衰落与柔和 J-cut 空间过渡声",
    },
    "horology_iris": {
        "preset": "horology_iris",
        "frames": 14,
        "primary_hex": "#C89B54",
        "secondary_hex": "#2B1D12",
        "flash_hex": "#E6F0F5",
        "description": "14帧(0.56s)12叶片瑞士精密机械光圈闭合再启 + 拉丝黄铜倒角刃光与蓝宝石中心星芒",
        "foley_sfx": "瑞士精密机械光圈叶片咔嗒闭合与蓝宝石微鸣",
    },
    "astrolabe_ink": {
        "preset": "astrolabe_ink",
        "frames": 14,
        "primary_hex": "#B8651B",
        "secondary_hex": "#2E1608",
        "flash_hex": "#E8C98A",
        "description": "14帧(0.56s)深琥珀墨晕径向扩散 + 144刻度同心黄铜星盘精密旋切",
        "foley_sfx": "黄铜星盘齿轮清越微振与深沉墨潮低频涌动",
    },
    "liquid_refraction": {
        "preset": "liquid_refraction",
        "frames": 14,
        "primary_hex": "#4A90A4",
        "secondary_hex": "#0E222A",
        "flash_hex": "#E4F4F8",
        "description": "14帧(0.56s)同心焦散水波折射环 + 斜向晶透液体流光扫镜切换",
        "foley_sfx": "晶透液滴清越泛音与高周波折射掠过声",
    },
    "brushed_blade": {
        "preset": "brushed_blade",
        "frames": 14,
        "primary_hex": "#A8B2BC",
        "secondary_hex": "#1A1E24",
        "flash_hex": "#F4F7FA",
        "description": "14帧(0.56s)45°斜向拉丝金属高光刃横扫揭幕切换",
        "foley_sfx": "45度拉丝冷钢高光刃凌厉掠风扫切声",
    },
    "lacquer_seal": {
        "preset": "lacquer_seal",
        "frames": 14,
        "primary_hex": "#9E2A2B",
        "secondary_hex": "#14090A",
        "flash_hex": "#E8C98A",
        "description": "14帧(0.56s)黑曜大漆温润流光 + 朱砂几何印框利落显隐收束",
        "foley_sfx": "沉厚阻尼朱砂大漆印章落印低鸣",
    },
    "seamless_match_cut": {
        "preset": "seamless_match_cut",
        "frames": 0,
        "primary_hex": "#111111",
        "secondary_hex": "#000000",
        "flash_hex": "#FFFFFF",
        "description": "0帧无插页硬切/无缝匹配转场（不插入幕间过渡事件）",
        "foley_sfx": "极轻空气流无缝穿镜呼啸",
    },
}

VALID_NAMING_ALGORITHMS: Set[str] = {
    "one_letter_hijack",
    "pinyin_monogram",
    "phonetic_vessel_hijack",
    "nickname_negative_space",
}

# 7 Overused Caviar / French Cliches (RC-4 Anti-Cliche Gate)
CAVIAR_CLICHE_RULES: List[Tuple[str, re.Pattern]] = [
    ("黑板岩/黑曜石盘", re.compile(r"黑板岩|黑曜石盘|black\s+slate|obsidian\s+plate", re.IGNORECASE)),
    ("料理镊", re.compile(r"料理镊|主厨镊|culinary\s+tweezers|plating\s+tweezers", re.IGNORECASE)),
    ("虎口/37°C", re.compile(r"虎口|37\s*°\s*C|37度|37\s*degrees", re.IGNORECASE)),
    ("粗野主义/洞穴", re.compile(r"粗野主义|洞穴|brutalist\s+cave|concrete\s+cave", re.IGNORECASE)),
    ("鱼子酱/caviar", re.compile(r"鱼子酱|\bcaviar\b", re.IGNORECASE)),
    ("Maison", re.compile(r"\bMaison\b")),
    ("银发法国老主厨", re.compile(r"银发法国|法国老主厨|silver-haired\s+French\s+chef", re.IGNORECASE)),
]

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


def strip_trailing_punct(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"[。！？；，、,.!?;:：—…~～]+$", "", cleaned)
    return cleaned.strip()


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


def is_caviar_related_spec(spec: Dict[str, Any]) -> bool:
    parts = [
        str(spec.get("project_slug", "")),
        str((spec.get("humble_item") or {}).get("name", "")),
        str((spec.get("titles") or {}).get("outer_title", "")),
    ]
    blob = " ".join(parts).lower()
    return ("鱼子酱" in blob) or ("caviar" in blob)


def is_french_caviar_spec(spec: Dict[str, Any]) -> bool:
    parts = [
        str(spec.get("project_slug", "")),
        str((spec.get("humble_item") or {}).get("name", "")),
        str((spec.get("titles") or {}).get("outer_title", "")),
    ]
    blob = " ".join(parts).lower()
    return any(k in blob for k in ("鱼子酱", "caviar", "法餐", "法式", "french", "鹅肝", "松露"))


def prompt_sanitizer(
    prompt: str,
    is_caviar_topic: bool = False,
    append_negatives: bool = True,
) -> str:
    """
    Strips raw ANCHOR_* placeholder IDs from rendered prompts and appends
    anti-caviar / generic anti-logo negative guards for non-caviar subjects.
    """
    cleaned = RE_ANCHOR_TOKEN.sub("", prompt or "")
    # Clean up artifacts left by removing inline anchor IDs (e.g. " ,", "  ", empty parens)
    cleaned = re.sub(r"\(\s*\)|\[\s*\]|（\s*）|【\s*】", "", cleaned)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r",\s*,+", ", ", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()

    if append_negatives and not is_caviar_topic:
        guard = "NO caviar eggs, NO black fish roe, NO commercial logos"
        lower = cleaned.lower()
        if "no caviar eggs" not in lower or "no black fish roe" not in lower or "no commercial logos" not in lower:
            missing_parts = []
            for tok in ("NO caviar eggs", "NO black fish roe", "NO commercial logos"):
                if tok.lower() not in lower:
                    missing_parts.append(tok)
            if missing_parts:
                suffix = ", ".join(missing_parts)
                sep = " " if cleaned.endswith(".") else ". "
                cleaned = f"{cleaned}{sep}{suffix}." if cleaned else f"{guard}."
    return cleaned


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


def format_luxury_card_text(raw_card: str, archetype: str) -> str:
    """
    Formats luxury card text cleanly for 04_luxury_slogan_cards.srt.
    Splits ONLY on newline or ' / ' (spaces around slash), preserving '24/7', '1/100', etc.
    """
    text = (raw_card or "").strip()
    if not text:
        return ""
    if "\n" in text:
        lines = [strip_trailing_punct(line) for line in text.splitlines() if line.strip()]
        return "\n".join(lines)
    if re.search(r"\s+/\s+", text):
        lines = [strip_trailing_punct(part) for part in re.split(r"\s+/\s+", text) if part.strip()]
        if archetype in {"chinese_imperial_liquor", "oriental_scholar_ceremony"}:
            return "\n".join(lines)
        return "    ".join(lines)
    return strip_trailing_punct(text)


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
                f"无效的转场预设 `{raw_preset}`（v2.0 已废弃旧版胶片齿孔转场），必须为 7 套无齿孔预设之一: {valid}。"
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

    # 2. Archetype (8 valid v2.0 archetypes)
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


def load_registry_entries(registry_path: Optional[Path]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Loads recent entries and optional dynamic banned_cliches from tvc_series_registry.json."""
    if registry_path is None or not registry_path.is_file():
        return [], []
    try:
        data = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [], []

    entries: List[Dict[str, Any]] = []
    dynamic_banned: List[str] = []
    if isinstance(data, list):
        entries = [e for e in data if isinstance(e, dict)]
    elif isinstance(data, dict):
        for key in ("projects", "episodes", "entries", "items"):
            val = data.get(key)
            if isinstance(val, list):
                entries = [e for e in val if isinstance(e, dict)]
                break
        for bkey in ("banned_cliches", "dynamic_banned_cliches", "cliche_blacklist"):
            bval = data.get(bkey)
            if isinstance(bval, list):
                dynamic_banned.extend(str(x).strip() for x in bval if str(x).strip())
    return entries, dynamic_banned


def _strip_negative_clauses(text: str) -> str:
    """Removes negative prompt clauses ('NO caviar eggs, ...') before scanning for cliches."""
    return re.sub(r"\b(?:strictly\s+)?NO\s+[^.;\n]+", "", text or "", flags=re.IGNORECASE)


def scan_cliches_and_registry(
    spec: Dict[str, Any],
    compiled_sections: List[Dict[str, Any]],
    registry_path: Optional[Path] = None,
) -> Tuple[List[str], List[str]]:
    """
    RC-4 Anti-Cliche & Series Registry Gate:
      1. Flags the 7 overused caviar cliches when subject is not caviar/French-specific.
      2. Checks recent 3 entries in --registry for repeated archetype or naming_algorithm
         and optional dynamic banned_cliches.
    """
    cliche_hits: List[str] = []
    registry_hits: List[str] = []

    is_fr_caviar = is_french_caviar_spec(spec)
    brand_vi = spec.get("brand_vi") or {}
    anchors = spec.get("anchors") or {}

    corpus_parts: List[str] = [
        str(brand_vi.get("brand_name_cn", "")),
        str(brand_vi.get("brand_name_en", "")),
        str(brand_vi.get("closing_slogan", "")),
        str(brand_vi.get("logo_design", "")),
        _strip_negative_clauses(str(brand_vi.get("logo_prompt_en", ""))),
    ]
    for k in ("prop_anchor", "character_anchor"):
        anc = anchors.get(k) or {}
        corpus_parts.append(str(anc.get("name", "")))
        corpus_parts.append(str(anc.get("visual_lock_rules", "")))
        corpus_parts.append(_strip_negative_clauses(str(anc.get("prompt_en", ""))))
    for sa in anchors.get("secondary_anchors") or []:
        if isinstance(sa, dict):
            corpus_parts.append(str(sa.get("name", "")))
            corpus_parts.append(_strip_negative_clauses(str(sa.get("prompt_en", ""))))

    for sec in compiled_sections:
        for ev in sec["events"]:
            corpus_parts.append(ev.get("visual_description", ""))
            corpus_parts.append(ev.get("director_vo", ""))
            corpus_parts.append(ev.get("luxury_vo", ""))
            corpus_parts.append(ev.get("luxury_card", ""))
            corpus_parts.append(_strip_negative_clauses(ev.get("image_prompt_en", "")))
            corpus_parts.append(_strip_negative_clauses(ev.get("end_frame_prompt_en", "")))

    full_corpus = "\n".join(corpus_parts)

    if not is_fr_caviar:
        for label, pat in CAVIAR_CLICHE_RULES:
            matches = pat.findall(full_corpus)
            if matches:
                cliche_hits.append(f"{label}×{len(matches)}")

    entries, dynamic_banned = load_registry_entries(registry_path)
    if entries:
        cur_slug = str(spec.get("project_slug", "")).strip()
        filtered = [e for e in entries if str(e.get("project_slug", "")).strip() != cur_slug]
        recent3 = filtered[-3:]
        cur_arch = str(spec.get("archetype", "")).strip()
        cur_naming = str(brand_vi.get("naming_algorithm", "")).strip()

        rep_arch = [str(e.get("project_slug") or e.get("title") or "?") for e in recent3 if e.get("archetype") == cur_arch]
        rep_naming = [
            str(e.get("project_slug") or e.get("title") or "?")
            for e in recent3
            if (e.get("naming_algorithm") or (e.get("brand_vi") or {}).get("naming_algorithm")) == cur_naming
        ]
        if rep_arch:
            registry_hits.append(f"近3期重复母版 `{cur_arch}` (冲突项目: {', '.join(rep_arch)})")
        if rep_naming:
            registry_hits.append(f"近3期重复造牌算法 `{cur_naming}` (冲突项目: {', '.join(rep_naming)})")

    if dynamic_banned and not is_fr_caviar:
        for term in dynamic_banned:
            if term and re.search(re.escape(term), full_corpus, re.IGNORECASE):
                registry_hits.append(f"命中系列动态黑名单词 `{term}`")

    return cliche_hits, registry_hits


def compile_timeline(
    spec: Dict[str, Any],
    registry_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Computes exact 25fps frame-accurate timeline, inserting sprocket-free v2 transitions
    (or 0 frames for `seamless_match_cut`), running RC-2/RC-4/RC-5/RC-11 gates,
    and building the unified `timeline_25fps.json` v2.0 payload.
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
    s01_cjk_chars = 0
    s01_est_sec = 0.0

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
            total_cjk_chars += count_cjk_chars(d_vo) + count_cjk_chars(l_vo)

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

            if global_shot_index == 1:
                s01_cjk_chars = count_cjk_chars(d_vo or l_vo)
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
            if shot.get("end_anchor_refs") is not None:
                end_anchor_refs: Optional[List[str]] = list(shot["end_anchor_refs"])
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
            if mc_note or end_prompt or shot.get("is_match_cut") is True:
                match_cut_shots.append(sid)

            # Static end_image_rel binding (NEVER nulled out by disk `.exists()`)
            explicit_end_img = shot.get("end_image_rel")
            if explicit_end_img:
                end_image_rel: Optional[str] = str(explicit_end_img).strip()
            elif end_prompt:
                end_image_rel = f"assets/frames/{sid}_end.jpg"
            else:
                end_image_rel = None

            image_rel = str(shot.get("image_rel") or f"assets/frames/{sid}.jpg").strip()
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
                "end_image_rel": end_image_rel,
                "clip_rel": clip_rel,
                "clip_frames_dir_rel": clip_frames_dir_rel,
                "shot_scale": str(shot.get("shot_scale", "近景 (CU)")).strip(),
                "camera_motion": str(shot.get("camera_motion", "极慢推镜")).strip(),
                "visual_description": str(shot["visual_description"]).strip(),
                "anchor_refs": anchor_refs,
                "end_anchor_refs": end_anchor_refs,
                "allow_prop_metamorphosis": bool(shot.get("allow_prop_metamorphosis", False)),
                "director_vo": d_vo,
                "luxury_vo": l_vo,
                "luxury_card": format_luxury_card_text(l_card_raw, archetype),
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

            # Push v2 timeline_25fps.json shot event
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

    warnings: List[str] = list(compat_notes)
    checks: List[Dict[str, str]] = []

    def record_check(
        metric: str,
        actual: str,
        target: str,
        ok: bool,
        advice: str,
        fail_severity: str = "FAIL",
    ) -> None:
        status = "PASS" if ok else fail_severity
        checks.append(
            {
                "metric": metric,
                "actual": actual,
                "target": target,
                "status": status,
                "advice": "✅ 符合 v2.0 工业红线" if ok else advice,
            }
        )
        if not ok:
            warnings.append(f"[{status}:{metric}] 实测 {actual} 偏离目标 {target} —— {advice}")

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

    s01_ok = (2.80 <= cold_open_sec <= 4.20) and (s01_cjk_chars <= 15) and (s01_est_sec <= 4.20)
    record_check(
        "黄金冷开场时长与字数 (S01)",
        f"{cold_open_sec:.2f}s / {s01_cjk_chars}字 (TTS预估 {s01_est_sec:.2f}s)",
        "2.80–4.20s 且 <=15字 (TTS<=4.20s)",
        s01_ok,
        "S01 必须严控 <=15 个汉字且预估与名义时长均 <=4.20s，零BGM一镜破题。",
    )

    record_check(
        f"全片精确总时长 (含{trans_frames}f转场)",
        f"{total_duration_sec:.2f}s ({frames_to_mmss_cs(total_frames)} / {total_frames}f)",
        f"{min_dur:.2f}s – {max_dur:.2f}s (黄金 145–175s)",
        min_dur <= total_duration_sec <= max_dur,
        f"名义总时长超出 [{min_dur:.1f}s, {max_dur:.1f}s] 门禁，请调整分幕时长或配置 duration_bounds_sec。",
    )

    record_check(
        "TTS 实证语速预算时长 (RC-2)",
        f"预估 {tts_projected_sec:.2f}s ({total_cjk_chars} 汉字)",
        f"{min_dur:.2f}s – {max_dur:.2f}s (A@4.10/B@1.95字/s)",
        min_dur <= tts_projected_sec <= max_dur,
        f"按真实配音语速估算总时长 {tts_projected_sec:.2f}s 越界 [{min_dur:.1f}s, {max_dur:.1f}s]，请精简台词字数至 ~440–485 字！",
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
        "全部合规" if not out_of_bound_shots else f"越界: {', '.join(out_of_bound_shots[:6])}",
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

    record_check(
        "分幕修辞公式密度",
        "每幕 >=2 条" if not low_rhetoric_acts else f"不足: {', '.join(low_rhetoric_acts)}",
        "每正片幕 rhetoric_formulas >= 2",
        len(low_rhetoric_acts) == 0,
        "每个正片分幕必须显式声明至少 2 条王左修辞公式。",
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
        "0 悬空引用" if not bad_anchor_refs else f"未定义: {', '.join(bad_anchor_refs[:6])}",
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
    record_check(
        "角色锚点防塑料与禁配饰锁",
        "已显式锁死" if char_lock_ok else "; ".join(char_missing),
        "含 bare wrists/NO watch 与真实皮肤胶片词",
        char_lock_ok,
        "请在 `character_anchor` 中写明 `bare wrists, NO watch, NO jewelry` 及真实皮肤毛孔/35mm胶片质感词。",
    )

    # Prop Geometry Lock gate (RC-5)
    if compat_v1 and not mandatory_tokens:
        record_check(
            "道具几何锁死词覆盖率 (RC-5)",
            "v1兼容跳过 (未配置 mandatory_geometry_tokens)",
            ">=90% 道具镜命中 >=2 个几何锁词",
            True,
            "",
        )
    else:
        cov_pct = (prop_shots_passed / max(1, prop_shots_total)) * 100.0 if prop_shots_total > 0 else 100.0
        prop_ok = bool(mandatory_tokens) and (prop_shots_total == 0 or cov_pct >= 90.0)
        actual_prop = (
            "未配置 mandatory_geometry_tokens"
            if not mandatory_tokens
            else f"{prop_shots_passed}/{prop_shots_total} ({cov_pct:.1f}%)"
        )
        advice_prop = (
            "请在 `anchors.prop_anchor.mandatory_geometry_tokens` 中定义核心几何约束词并复现到 >=90% 的道具镜头！"
            if not mandatory_tokens
            else f"以下道具镜缺少几何锁死词: {', '.join(prop_shots_failed_ids[:6])}（或对变形镜显式标 allow_prop_metamorphosis: true）。"
        )
        record_check(
            "道具几何锁死词覆盖率 (RC-5)",
            actual_prop,
            ">=90% 道具镜命中 >=2 词 (或>=50%)",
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

    record_check(
        "双轨 SRT 零时间重叠",
        "0 冲突 (100% 互斥清屏)" if not srt_overlaps else f"{len(srt_overlaps)} 处冲突",
        "0ms 重叠",
        len(srt_overlaps) == 0,
        "大片字卡出现时底部解说字幕必须彻底清屏。",
    )

    # Build unified v2.0 `timeline_25fps.json` payload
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
        "fps": FPS,
        "width": WIDTH,
        "height": HEIGHT,
        "total_frames": total_frames,
        "total_duration_sec": total_duration_sec,
        "cover_hero_rel": cover_hero_rel,
        "events": flat_timeline_events,
    }

    hard_failures = [c for c in checks if c["status"] != "PASS"]

    return {
        "sections": compiled_sections,
        "total_frames": total_frames,
        "total_duration_sec": total_duration_sec,
        "tts_projected_sec": tts_projected_sec,
        "total_cjk_chars": total_cjk_chars,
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
    lines.append("## 二、 节奏体检与 v2.0 爆款红线仪表盘")
    lines.append("")
    lines.append("| 校验维度 | 实测编译值 | 目标红线区间 | 状态 | 诊断与调优说明 |")
    lines.append("| :--- | :--- | :--- | :---: | :--- |")
    for chk in timeline["checks"]:
        if chk["status"] == "PASS":
            badge = "🟢 PASS"
        elif chk["status"] == "FAIL":
            badge = "🔴 FAIL"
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
    out_dir: Path,
    compat_v1: bool = False,
    min_duration_sec: Optional[float] = None,
    max_duration_sec: Optional[float] = None,
    registry_path: Optional[Path] = None,
) -> Dict[str, Any]:
    normalized, _ = validate_and_normalize_spec(
        spec_data,
        compat_v1=compat_v1,
        min_duration_sec=min_duration_sec,
        max_duration_sec=max_duration_sec,
    )
    timeline = compile_timeline(normalized, registry_path=registry_path)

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

    return {
        "out_dir": str(out_dir.resolve()),
        "files": [str(p_story), str(p_aigc), str(p_dir_srt), str(p_lux_srt), str(p_tl_json)],
        "timeline": timeline,
    }


def build_self_test_spec() -> Dict[str, Any]:
    """
    Builds a canonical v2.0 35-shot TVC spec (`haute_horology_engineering` + `horology_iris`),
    compact CJK <= 440 chars (TTS projected ~148s <= 180s), full geometry tokens,
    endcard_has_baked_slogan: false, and explicit empty `end_anchor_refs: []` match-cut shot.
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
                    mk_shot("S05", 4.6, "hybrid", "微距仰拍 (CU)", "暗场慢旋", "银盆在暖金焦外虚空缓转", d_vo="这叫——", l_vo="冷锻月光银。", l_card="冷锻月光银    24/7 恒温光泽", sfx="金属低频共鸣"),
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
                    mk_shot("S15", 4.4, "luxury", "特写 (CU)", "慢速推近", "盆内镜面倒映男模侧颜与廊柱流光", l_vo="映照灵魂。", l_card="不 是 盛 放 清 水    而 是 映 照 灵 魂", refs=["ANCHOR_PROP_01", "ANCHOR_CHAR_01"]),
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
                    mk_shot("S30", 4.6, "luxury", "微距俯拍 (CU)", "极慢拉镜", "盆面平静如镜倒映金色晚霞飞鸟", l_vo="从容是端平汪洋。", l_card="真 正 的 从 容    是 端 平 自 己 的 汪 洋", refs=["ANCHOR_PROP_01"]),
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

    # Verify timeline_25fps.json v2 schema
    tl_json = json.loads(files[4].read_text(encoding="utf-8"))
    assert tl_json["schema_version"] == "2.0"
    assert tl_json["transition_style"]["preset"] == "horology_iris"
    assert tl_json["shutter_style"]["preset"] == "horology_iris"
    assert tl_json["duration_bounds_sec"] == {"min": 120.0, "max": 180.0}
    shot_events = [e for e in tl_json["events"] if e["event_type"] == "shot"]
    shutter_events = [e for e in tl_json["events"] if e["event_type"] == "shutter"]
    assert len(shot_events) == 35
    assert len(shutter_events) == 4
    assert shot_events[-1]["is_endcard"] is True
    assert shot_events[-1]["endcard_has_baked_slogan"] is False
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
    """Runs the 6 mandatory v2.0 negative & regression unit assertions."""
    # Test 1: >650 CJK chars triggers TTS budget failure
    spec1 = copy.deepcopy(base_spec)
    for act in spec1["acts"]:
        for sh in act["shots"]:
            if sh.get("director_vo"):
                sh["director_vo"] = sh["director_vo"] + "这里强行塞入一大段冗长啰嗦的解释旁白以触发实证语速预算红线"
    norm1, _ = validate_and_normalize_spec(spec1)
    tl1 = compile_timeline(norm1)
    assert tl1["total_cjk_chars"] > 650, f"Test 1 setup expected >650 CJK chars, got {tl1['total_cjk_chars']}"
    tts_chk = next(c for c in tl1["checks"] if "TTS" in c["metric"])
    assert tts_chk["status"] != "PASS", f"Test 1 FAILED: >650 CJK chars did not fail TTS budget check! ({tl1['tts_projected_sec']}s)"

    # Test 2: S01 > 15 chars fails cold-open check
    spec2 = copy.deepcopy(base_spec)
    spec2["cold_open"]["shots"][0]["director_vo"] = "如何把咱们宿舍天天用来洗脚的九块九不锈钢大脸盆拍成彻底买不起的样子"
    norm2, _ = validate_and_normalize_spec(spec2)
    tl2 = compile_timeline(norm2)
    co_chk = next(c for c in tl2["checks"] if "S01" in c["metric"])
    assert co_chk["status"] != "PASS", "Test 2 FAILED: S01 > 15 chars did not fail cold-open check!"

    # Test 3: invalid naming_algorithm fails validation
    spec3 = copy.deepcopy(base_spec)
    spec3["brand_vi"]["naming_algorithm"] = "invalid_fake_algorithm"
    raised = False
    try:
        validate_and_normalize_spec(spec3)
    except SpecValidationError as exc:
        raised = "naming_algorithm" in str(exc)
    assert raised, "Test 3 FAILED: invalid naming_algorithm did not raise SpecValidationError!"

    # Test 4: "24/7" luxury card stays intact (does NOT split on bare '/')
    card_247 = format_luxury_card_text("24/7 恒温守护 / 1/100 精度", "haute_horology_engineering")
    assert card_247 == "24/7 恒温守护    1/100 精度", f"Test 4 FAILED: '24/7' corrupted -> {card_247!r}"
    card_cn = format_luxury_card_text("24/7 匠心 / 千年一器", "chinese_imperial_liquor")
    assert card_cn == "24/7 匠心\n千年一器", f"Test 4 FAILED: CN card corrupted -> {card_cn!r}"

    # Test 5: missing mandatory_geometry_tokens fails strict check & ANCHOR_PROP_01 is sanitized
    spec5 = copy.deepcopy(base_spec)
    spec5["anchors"]["prop_anchor"]["mandatory_geometry_tokens"] = []
    norm5, _ = validate_and_normalize_spec(spec5)
    tl5 = compile_timeline(norm5)
    geom_chk = next(c for c in tl5["checks"] if "RC-5" in c["metric"])
    assert geom_chk["status"] != "PASS", "Test 5 FAILED: missing mandatory_geometry_tokens did not fail strict check!"
    sanitized = prompt_sanitizer("Macro of ANCHOR_PROP_01 (ANCHOR_CHAR_01) on dark walnut table.", is_caviar_topic=False)
    assert "ANCHOR_PROP_01" not in sanitized and "ANCHOR_CHAR_01" not in sanitized, f"Test 5 FAILED: anchor leaked -> {sanitized!r}"
    assert "NO caviar eggs, NO black fish roe, NO commercial logos" in sanitized, f"Test 5 FAILED: missing anti-caviar guard -> {sanitized!r}"

    # Test 6: end_anchor_refs: [] preserved as [] + dynamic registry cliche check triggers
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
        norm6b, _ = validate_and_normalize_spec(spec6)
        tl6b = compile_timeline(norm6b, registry_path=reg_file)
        rc4_chk = next(c for c in tl6b["checks"] if "RC-4" in c["metric"])
        assert rc4_chk["status"] != "PASS", "Test 6 FAILED: dynamic registry & cliche check did not trigger!"
        assert "黑板岩" in rc4_chk["actual"] and "料理镊" in rc4_chk["actual"] and "近3期重复母版" in rc4_chk["actual"], (
            f"Test 6 FAILED: expected cliche + registry collision details, got: {rc4_chk['actual']}"
        )


def run_self_test(custom_out_dir: Optional[str] = None) -> int:
    print(f"▶ Running Luxury Parody TVC Compiler v{VERSION} Self-Test (25fps + 6 Negative Unit Tests)...")
    spec = build_self_test_spec()

    if custom_out_dir:
        out_path = Path(custom_out_dir)
        result = compile_package(spec, out_path)
        _verify_self_test_outputs(result)
    else:
        with tempfile.TemporaryDirectory(prefix="luxury_tvc_selftest_") as tmpdir:
            out_path = Path(tmpdir)
            result = compile_package(spec, out_path)
            _verify_self_test_outputs(result)

    _run_negative_unit_tests(spec)

    tl = result["timeline"]
    ts = tl["transition_style"]
    print(
        f"✅ SELF-TEST PASSED (0 errors, {len(tl['warnings'])} warnings, 6/6 negative unit tests PASS)\n"
        f"   • Total Duration : {tl['total_duration_sec']:.2f}s ({tl['total_frames']} frames @ {FPS}fps) | TTS Projected: {tl['tts_projected_sec']:.2f}s ({tl['total_cjk_chars']} CJK chars)\n"
        f"   • Shots & Trans  : {tl['total_shots']} shots + {tl['shutter_count']} × {ts['frames']}f `{ts['preset']}`\n"
        f"   • Overall ASL    : {tl['overall_asl']:.2f}s/shot (Target: [2.20s, 6.00s])\n"
        f"   • Dual-Track Mix : Director {tl['director_ratio_pct']:.1f}% vs Luxury {tl['luxury_ratio_pct']:.1f}% (Target: [10%, 35%])\n"
        f"   • Deliverables   : 5 files (including timeline_25fps.json v2.0)\n"
        f"   • SRT Cues       : {len(tl['director_srt_cues'])} director cues / {len(tl['luxury_srt_cues'])} luxury card cues (0ms overlap)"
    )
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=f"Compile a Wang Zuo style Luxury Parody TVC JSON spec (v{VERSION}) into 5 production deliverables."
    )
    parser.add_argument("spec_json", nargs="?", help="Path to input spec.json")
    parser.add_argument("--out-dir", help="Output directory for the 5 compiled deliverables")
    parser.add_argument("--self-test", action="store_true", help="Run built-in v2.0 25fps schema, compilation & 6 negative unit tests")
    parser.add_argument("--strict", dest="strict", action="store_true", default=True, help="Exit with code 3 on any redline FAIL/WARN (default: enabled)")
    parser.add_argument("--no-strict", dest="strict", action="store_false", help="Do not fail exit code on redline warnings")
    parser.add_argument("--compat-v1", action="store_true", help="Enable v1.0 legacy spec compatibility (maps legacy shutter presets to noir_jcut and relaxes v2-only strict gates)")
    parser.add_argument("--min-duration-sec", type=float, default=None, help="Override minimum total duration gate in seconds (default 120.0)")
    parser.add_argument("--max-duration-sec", type=float, default=None, help="Override maximum total duration gate in seconds (default 180.0)")
    parser.add_argument("--registry", type=str, default=None, help="Optional path to tvc_series_registry.json for RC-4 anti-cliche & recent-3 repetition check")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test(args.out_dir)

    if not args.spec_json or not args.out_dir:
        parser.error("必须提供 `<spec.json>` 与 `--out-dir <output_dir>`，或使用 `--self-test` 运行自检。")

    spec_path = Path(args.spec_json)
    if not spec_path.is_file():
        print(f"❌ 找不到输入规格文件: {spec_path}", file=sys.stderr)
        return 1

    try:
        spec_data = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"❌ JSON 语法解析失败 ({spec_path}): {exc}", file=sys.stderr)
        return 1

    reg_path = Path(args.registry) if args.registry else None

    try:
        result = compile_package(
            spec_data,
            Path(args.out_dir),
            compat_v1=args.compat_v1,
            min_duration_sec=args.min_duration_sec,
            max_duration_sec=args.max_duration_sec,
            registry_path=reg_path,
        )
    except SpecValidationError as exc:
        print(f"❌ spec.json 结构完整性校验未通过:\n{exc}", file=sys.stderr)
        return 2

    tl = result["timeline"]
    ts = tl["transition_style"]
    print(f"✅ 编译完成 (v{VERSION})！输出目录: {result['out_dir']}")
    for fpath in result["files"]:
        print(f"   • {os.path.basename(fpath)}")
    print(
        f"📊 时间轴摘要: 总时长 {tl['total_duration_sec']:.2f}s ({tl['total_frames']}f @ 25fps) | "
        f"TTS预估 {tl['tts_projected_sec']:.2f}s ({tl['total_cjk_chars']}字) | "
        f"{tl['total_shots']} 镜 + {tl['shutter_count']} 次 `{ts['preset']}` ({ts['frames']}f) | "
        f"ASL {tl['overall_asl']:.2f}s | 大片态占比 {tl['luxury_ratio_pct']:.1f}%"
    )
    if tl["warnings"]:
        print("⚠️ 发现以下红线/兼容告警:")
        for w in tl["warnings"]:
            print(f"   - {w}")
        if args.strict and not args.compat_v1 and tl["hard_failures"]:
            print(
                f"❌ --strict 门禁阻断：存在 {len(tl['hard_failures'])} 项未通过核心红线（退出码 3）。",
                file=sys.stderr,
            )
            return 3
    else:
        print(f"🟢 全部 {len(tl['checks'])} 项 v2.0 节拍、语速、几何锁、反套话与双轨互斥指标均 PASS！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
