#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.0.0 — Shared Engine Constants, Contracts & Helpers.
Pure Python 3 standard library only (zero pip dependencies).
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VERSION = "2.0.0"
FPS = 25
DEFAULT_MIN_DURATION_SEC = 120.0
DEFAULT_MAX_DURATION_SEC = 180.0
DEFAULT_REGISTRY_PATH = "/Users/lzc/Pictures/Gemini创造/.agents/tvc_series_registry.json"

FFMPEG_BIN = "/opt/homebrew/bin/ffmpeg" if Path("/opt/homebrew/bin/ffmpeg").exists() else (shutil.which("ffmpeg") or "ffmpeg")
FFPROBE_BIN = "/opt/homebrew/bin/ffprobe" if Path("/opt/homebrew/bin/ffprobe").exists() else (shutil.which("ffprobe") or "ffprobe")

VALID_ARCHETYPES: Tuple[str, ...] = (
    "western_haute_couture",
    "atelier_sculpture_design",
    "michelin_caviar_terroir",
    "chinese_imperial_liquor",
    "haute_horology_engineering",
    "renaissance_apothecary_alchemy",
    "sothebys_auction_archive",
    "oriental_scholar_ceremony",
)

ARCHETYPE_METADATA: Dict[str, Dict[str, str]] = {
    "western_haute_couture": {
        "label": "① 西式先锋高定 / 马术皮具旷野大片 (Hermès / CHANEL / Balenciaga 母版)",
        "default_transition_preset": "noir_jcut",
        "voice_a": "王左式冷面吐槽男中音（Charon / Puck，1.0x 近场干声）",
        "voice_b": "顶奢预告片沧桑颗粒感男低音（Orus / Fenrir，低沉宽厚厅堂混响）",
    },
    "atelier_sculpture_design": {
        "label": "② 工坊溯源 / 现代雕塑家居存在主义大片 (Cartier / Cassina / Gucci 柱廊母版)",
        "default_transition_preset": "brushed_blade",
        "voice_a": "王左式冷面导演监视器拆解男声（Charon / Puck，1.0x 清晰干声）",
        "voice_b": "瑞士制表/珠宝工坊磁性男低音炮（Orus / Fenrir，庄严克制厅堂混响）",
    },
    "michelin_caviar_terroir": {
        "label": "③ 米其林三星 Fine Dining / 风土礼仪与沙龙香氛大片 (Chef's Table / Petrossian 母版)",
        "default_transition_preset": "liquid_refraction",
        "voice_a": "纪录片级醇厚冷静男中低音（Charon / Puck，1.0x 近场干声）",
        "voice_b": "史诗预告片大混响男低音（Orus / Fenrir，慢速庄严诵读）",
    },
    "chinese_imperial_liquor": {
        "label": "④ 中式政商高端名酒 / 山河岁月国礼大片 (央视茅台 / 洋河政商 TVC 母版)",
        "default_transition_preset": "lacquer_seal",
        "voice_a": "自然松弛带冷幽默吐槽感的导演干声旁白（Charon / Puck，1.0x）",
        "voice_b": "三十年窖藏级央视名酒浑厚男低音（Orus / Fenrir，极慢强胸腔共鸣）",
    },
    "haute_horology_engineering": {
        "label": "⑤ 瑞士高级制表 / 精密机械微距工程大片 (Patek Philippe / Audemars Piguet 母版)",
        "default_transition_preset": "horology_iris",
        "voice_a": "精密工坊冷面极客拆解男中音（Charon / Puck，1.0x 干声）",
        "voice_b": "日内瓦百年表厂报时级庄严男低音（Orus / Fenrir，缓慢金属质感混响）",
    },
    "renaissance_apothecary_alchemy": {
        "label": "⑥ 文艺复兴炼金药房 / 植物标本古法蒸馏大片 (Santa Maria Novella / Aesop 母版)",
        "default_transition_preset": "astrolabe_ink",
        "voice_a": "冷峻博物学者解说男中音（Charon / Puck，1.0x 干声）",
        "voice_b": "古典拉丁草本典籍深沉男低音（Orus / Fenrir，石穹回响）",
    },
    "sothebys_auction_archive": {
        "label": "⑦ 苏富比顶级拍卖行 / 馆藏孤品鉴赏档案大片 (Sotheby's / Christie's 母版)",
        "default_transition_preset": "noir_jcut",
        "voice_a": "拍卖行资深冷幽默鉴宝解说男声（Charon / Puck，1.0x 干声）",
        "voice_b": "伦敦拍卖厅庄重低沉男低音（Orus / Fenrir，丝绒展厅混响）",
    },
    "oriental_scholar_ceremony": {
        "label": "⑧ 东方文人雅集 / 宋代美学器物礼仪大片 (故宫文创 / 禅意茶道高奢母版)",
        "default_transition_preset": "lacquer_seal",
        "voice_a": "清雅克制带反差毒舌的导演干声（Charon / Puck，1.0x 干声）",
        "voice_b": "古琴书院沉静宽厚男低音（Orus / Fenrir，空灵木廊混响）",
    },
}

TRANSITION_PRESETS: Dict[str, Dict[str, Any]] = {
    "noir_jcut": {
        "preset": "noir_jcut",
        "frames": 10,
        "primary_hex": "#C8A96E",
        "secondary_hex": "#181614",
        "flash_hex": "#F4EFE6",
        "description": "黑曜石光学渐隐 + 暖象牙微光地平线呼吸切幕 (10f)",
        "foley_sfx": "极轻低频空气吐息与暗场静默切入",
    },
    "horology_iris": {
        "preset": "horology_iris",
        "frames": 14,
        "primary_hex": "#D4883A",
        "secondary_hex": "#5A3312",
        "flash_hex": "#E6F0F5",
        "description": "十二瓣拉丝黄铜镜间光圈机械开合 + 蓝宝石中心微芒 (14f)",
        "foley_sfx": "精密机械镜间叶片快门轻咔与摆轮回弹",
    },
    "astrolabe_ink": {
        "preset": "astrolabe_ink",
        "frames": 14,
        "primary_hex": "#C99B3B",
        "secondary_hex": "#1F160E",
        "flash_hex": "#F2E4C6",
        "description": "深棕墨晕径向扩散 + 144刻度黄铜星盘同心旋转切幕 (14f)",
        "foley_sfx": "黄铜星盘微鸣与深沉暗场共鸣铺底",
    },
    "liquid_refraction": {
        "preset": "liquid_refraction",
        "frames": 14,
        "primary_hex": "#4EA8A0",
        "secondary_hex": "#0D2624",
        "flash_hex": "#E8F6F5",
        "description": "同心焦散水波纹折射 + 琥珀水晶斜向流光掠影 (14f)",
        "foley_sfx": "晶莹液滴微响与清透谐波折射余韵",
    },
    "brushed_blade": {
        "preset": "brushed_blade",
        "frames": 14,
        "primary_hex": "#C0B8A8",
        "secondary_hex": "#22201E",
        "flash_hex": "#FFFFFF",
        "description": "45°斜向拉丝金属高光刃扫掠切幕 (14f)",
        "foley_sfx": "45°拉丝冷金属高光刃轻掠气音",
    },
    "lacquer_seal": {
        "preset": "lacquer_seal",
        "frames": 14,
        "primary_hex": "#B5382A",
        "secondary_hex": "#1B0E0D",
        "flash_hex": "#E8C680",
        "description": "黑漆朱砂微光流转 + 古典几何印框干脆落幕 (14f)",
        "foley_sfx": "深沉沉木朱砂落印低频闷响",
    },
    "seamless_match_cut": {
        "preset": "seamless_match_cut",
        "frames": 0,
        "primary_hex": "#D0C8BC",
        "secondary_hex": "#141414",
        "flash_hex": "#FAF8F5",
        "description": "零黑帧光学几何匹配叠化直切 (0f)",
        "foley_sfx": "极细空气过渡轻扫",
    },
}

# 50+ Chinese culinary, craft & geographical polyphone / rare-char pronunciation dictionary
POLYPHONE_DICT: Dict[str, str] = {
    "盛": "chéng（作动词「盛放/盛装」读 chéng，勿误读 shèng）",
    "腌": "yān（腌制/腌渍读 yān，勿误读 ā）",
    "酵": "jiào（发酵/酵母读 jiào，勿误读 xiào）",
    "麴": "qū（酒麴/麦麴读 qū，同「曲」）",
    "馕": "náng（新疆馕/馕坑读 náng，阳平）",
    "涪": "fú（涪陵读 fú líng，勿误读 péi）",
    "郫": "pí（郫县/郫都读 pí，阳平，勿误读 bì）",
    "阆": "láng（阆中读 láng zhōng，阳平，勿误读 làng）",
    "焯": "chāo（焯水读 chāo，阴平，勿误读 zhuō）",
    "卤": "lǔ（老卤/卤制/卤色读 lǔ，上声）",
    "焖": "mèn（焖烧/微焖读 mèn，去声，勿误读 mēn）",
    "蘸": "zhàn（蘸料/轻蘸读 zhàn，去声）",
    "膻": "shān（羊膻/去膻读 shān，阴平）",
    "酥": "sū（酥脆/酥松读 sū，阴平）",
    "嚼": "jiáo（口语咀嚼/耐嚼读 jiáo；书面「咀嚼」读 jué）",
    "熨": "yùn（熨帖/熨烫读 yùn，去声，勿误读 wèi）",
    "镂": "lòu（镂空/精镂读 lòu，去声）",
    "镌": "juān（镌刻读 juān，阴平，勿误读 juàn）",
    "砥": "dǐ（砥砺/磨刀石读 dǐ，上声）",
    "砺": "lì（砥砺/磨砺读 lì，去声）",
    "釉": "yòu（釉面/窑变釉色读 yòu，去声）",
    "窑": "yáo（古窑/窑烤读 yáo，阳平）",
    "窖": "jiào（老窖/地窖/窖藏读 jiào，去声，勿误读 gào）",
    "瓮": "wèng（陶瓮/古瓮读 wèng，去声）",
    "坛": "tán（老坛/封坛读 tán，阳平）",
    "醇": "chún（醇厚/香醇读 chún，阳平）",
    "冽": "liè（清冽/甘冽读 liè，去声）",
    "馥": "fù（馥郁读 fù，去声）",
    "郁": "yù（馥郁/浓郁读 yù，去声）",
    "焙": "bèi（烘焙/炭焙读 bèi，去声，勿误读 péi）",
    "炙": "zhì（炙烤/碳炙读 zhì，去声）",
    "汆": "cuān（汆烫/水汆读 cuān，阴平）",
    "煸": "biān（干煸/慢煸读 biān，阴平）",
    "涮": "shuàn（轻涮/铜锅涮读 shuàn，去声）",
    "烩": "huì（浓烩/烩菜读 huì，去声）",
    "熬": "áo（慢熬/熬煮读 áo，阳平）",
    "炖": "dùn（文火慢炖读 dùn，去声）",
    "榨": "zhà（榨菜/压榨读 zhà，去声）",
    "碾": "niǎn（石碾/碾压读 niǎn，上声）",
    "磨": "mò（名词「石磨/拐磨」读 mò；动词「研磨/磨浆」读 mó）",
    "坊": "fāng（作坊/工坊读 fāng，阴平，勿误读 fǎng）",
    "肆": "sì（食肆/市肆读 sì，去声）",
    "帛": "bó（丝帛/锦帛读 bó，阳平）",
    "缎": "duàn（绸缎/缎面光泽读 duàn，去声）",
    "鞘": "qiào（刀鞘/剑鞘读 qiào，去声，勿误读 shāo）",
    "砾": "lì（砾岩/砂砾读 lì，去声，勿误读 shuò）",
    "阁": "gé（剑阁/楼阁读 gé，阳平，勿误读 gě）",
    "腮": "sāi（腮酸/两腮读 sāi，阴平）",
    "景耀": "jǐng yào（蜀汉景耀年号读 jǐng yào，勿误读 jǐng rào）",
    "倒角": "dǎo jiǎo（机械微倒角读 dǎo jiǎo，上声）",
}

CAVIAR_CLICHE_PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("黑板岩/黑曜石盘", r"黑板岩|黑曜石盘|obsidian\s+slate|black\s+slate"),
    ("料理镊", r"料理镊|plating\s+tweezers|culinary\s+tweezers"),
    ("虎口/37°C", r"虎口|37\s*[°℃]C|37度|anatomical\s+snuffbox"),
    ("粗野主义/洞穴", r"粗野主义|brutalist\s+concrete|cavern|洞穴混凝土"),
    ("鱼子酱/caviar", r"鱼子酱|\bcaviar\b"),
    ("Maison", r"\bMaison\b"),
    ("银发法国老主厨", r"银发法国老主厨|silver-haired\s+French\s+chef"),
)

_ANCHOR_ID_RE = re.compile(r"\bANCHOR_[A-Z0-9_]+\b")


def detect_is_caviar_topic(spec: Dict[str, Any]) -> bool:
    """Return True only if the project's actual subject is caviar / fish roe."""
    humble = spec.get("humble_item", {})
    titles = spec.get("titles", {})
    blob = " ".join(
        str(x or "")
        for x in (
            spec.get("project_slug"),
            humble.get("name"),
            humble.get("regional_nickname"),
            titles.get("outer_title"),
            titles.get("inner_title"),
        )
    ).lower()
    return any(tok in blob for tok in ("caviar", "鱼子酱", "鱼籽", "fish roe", "sturgeon"))


def sanitize_prompt(prompt: str, is_caviar_topic: bool = False) -> str:
    """
    Clean an AIGC visual prompt before handing it to image generators:
      1. Strip internal `ANCHOR_*` reference token IDs and resulting empty parens/punctuation.
      2. If `not is_caviar_topic`, enforce negative anti-caviar / anti-logo guard.
      3. Ensure clean `Strictly NO text, NO subtitles, NO watermark.` suffix.
    """
    if not prompt:
        return ""
    cleaned = _ANCHOR_ID_RE.sub("", prompt)
    # Remove empty parentheses/brackets left behind after stripping ANCHOR_* tokens
    cleaned = re.sub(r"[（(]\s*[,，、;；·\s]*[）)]", "", cleaned)
    cleaned = re.sub(r"\[\s*[,，、;；·\s]*\]", "", cleaned)
    # Collapse duplicate punctuation & whitespace
    cleaned = re.sub(r"\s*,\s*,+", ", ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    cleaned = re.sub(r"^[,;:\s]+", "", cleaned).strip()

    lower = cleaned.lower()
    if not is_caviar_topic:
        if "no caviar" not in lower and "no black fish roe" not in lower:
            sep = " " if cleaned.endswith((".", "!", "?")) else ". "
            cleaned = f"{cleaned}{sep}NO caviar eggs, NO black fish roe, NO commercial logos."
            lower = cleaned.lower()

    if "strictly no text" not in lower and "no watermark" not in lower:
        sep = " " if cleaned.endswith((".", "!", "?")) else ". "
        cleaned = f"{cleaned}{sep}Strictly NO text, NO subtitles, NO watermark."

    return cleaned.strip()


def resolve_transition_style(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize `spec.transition_style` or legacy `spec.shutter_style` into a valid
    v2.0 sprocket-free transition preset dictionary.
    """
    raw = spec.get("transition_style") or spec.get("shutter_style") or {}
    if isinstance(raw, str):
        raw = {"preset": raw}
    if not isinstance(raw, dict):
        raw = {}

    raw_preset = str(raw.get("preset") or spec.get("transition_preset") or "").strip()
    archetype = str(spec.get("archetype") or "atelier_sculpture_design").strip()
    arch_default = ARCHETYPE_METADATA.get(archetype, {}).get("default_transition_preset", "noir_jcut")

    if raw_preset in TRANSITION_PRESETS:
        preset_name = raw_preset
    elif not raw_preset:
        preset_name = arch_default
    else:
        low = raw_preset.lower()
        if any(k in low for k in ("iris", "horology", "sapphire", "leaf", "watch")):
            preset_name = "horology_iris"
        elif any(k in low for k in ("astrolabe", "ink", "brass", "vinegar")):
            preset_name = "astrolabe_ink"
        elif any(k in low for k in ("liquid", "water", "refract", "droplet", "caviar")):
            preset_name = "liquid_refraction"
        elif any(k in low for k in ("blade", "brushed", "metal", "knife")):
            preset_name = "brushed_blade"
        elif any(k in low for k in ("lacquer", "seal", "imperial", "cinnabar", "vermilion")):
            preset_name = "lacquer_seal"
        elif any(k in low for k in ("seamless", "match_cut", "none", "zero")):
            preset_name = "seamless_match_cut"
        else:
            preset_name = "noir_jcut"

    base = dict(TRANSITION_PRESETS[preset_name])
    # Preserve custom palette overrides from spec if valid hex strings
    for key in ("primary_hex", "secondary_hex", "flash_hex"):
        val = raw.get(key)
        if isinstance(val, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", val.strip()):
            base[key] = val.strip()
    if raw.get("description") and preset_name == raw_preset:
        base["description"] = str(raw["description"])
    if raw.get("foley_sfx"):
        base["foley_sfx"] = str(raw["foley_sfx"])
    if "frames" in raw and isinstance(raw["frames"], int) and 0 <= raw["frames"] <= 25:
        if preset_name == "seamless_match_cut":
            base["frames"] = 0
        elif preset_name == raw_preset:
            base["frames"] = int(raw["frames"])
    return base


def resolve_duration_bounds(
    spec: Optional[Dict[str, Any]] = None,
    timeline: Optional[Dict[str, Any]] = None,
    cli_min: Optional[float] = None,
    cli_max: Optional[float] = None,
) -> Tuple[float, float]:
    """
    Resolve duration bounds with precedence:
      CLI overrides > timeline.duration_bounds_sec > spec.duration_bounds_sec > default (120.0, 180.0).
    """
    min_dur = DEFAULT_MIN_DURATION_SEC
    max_dur = DEFAULT_MAX_DURATION_SEC

    for src in (spec, timeline):
        if isinstance(src, dict):
            bounds = src.get("duration_bounds_sec")
            if isinstance(bounds, dict):
                if bounds.get("min") is not None:
                    min_dur = float(bounds["min"])
                if bounds.get("max") is not None:
                    max_dur = float(bounds["max"])

    if cli_min is not None:
        min_dur = float(cli_min)
    if cli_max is not None:
        max_dur = float(cli_max)
    return (min_dur, max_dur)


def find_spec_file(project_dir: Path) -> Optional[Path]:
    """Locate the primary `*spec*.json` file in `project_dir`."""
    if not project_dir.is_dir():
        return None
    candidates = sorted(
        p for p in project_dir.glob("*spec*.json")
        if p.is_file() and not p.name.startswith(".")
    )
    if not candidates:
        return None
    for p in candidates:
        if p.name.endswith("_tvc_spec.json") or p.name == "spec.json":
            return p
    return candidates[0]


def match_polyphones(texts: List[str]) -> List[Tuple[str, str]]:
    """Scan texts against `POLYPHONE_DICT` and return ordered unique matches."""
    joined = "\n".join(t for t in texts if t)
    hits: List[Tuple[str, str]] = []
    for term, note in POLYPHONE_DICT.items():
        if term in joined:
            hits.append((term, note))
    return hits


__all__ = [
    "VERSION",
    "FPS",
    "DEFAULT_MIN_DURATION_SEC",
    "DEFAULT_MAX_DURATION_SEC",
    "DEFAULT_REGISTRY_PATH",
    "FFMPEG_BIN",
    "FFPROBE_BIN",
    "VALID_ARCHETYPES",
    "ARCHETYPE_METADATA",
    "TRANSITION_PRESETS",
    "POLYPHONE_DICT",
    "CAVIAR_CLICHE_PATTERNS",
    "detect_is_caviar_topic",
    "sanitize_prompt",
    "resolve_transition_style",
    "resolve_duration_bounds",
    "find_spec_file",
    "match_polyphones",
]
