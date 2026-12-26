#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Luxury Parody TVC Studio v2.1 — Single Source of Truth (SSOT) Constants, Contracts & Helpers.
Pure Python 3 standard library only (zero pip dependencies).
"""

from __future__ import annotations

import datetime as dt
import fcntl
import glob
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

VERSION = "2.1.0"
FPS = 25
WIDTH = 1920
HEIGHT = 1080
DEFAULT_MIN_DURATION_SEC = 120.0
DEFAULT_MAX_DURATION_SEC = 180.0
DEFAULT_REGISTRY_REL = ".agents/tvc_series_registry.json"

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

# Unified 8-Archetype SSOT (visual, narration, typography, default transition, and audio score profiles)
ARCHETYPE_PROFILES: Dict[str, Dict[str, Any]] = {
    "western_haute_couture": {
        "label": "① 西式先锋高定 / 马术皮具旷野大片 (Hermès / CHANEL / Balenciaga 母版)",
        "voice_a": "王左式松弛冷面吐槽男中音（1.0x 近场干声，笑点词前微顿 0.3s，BGM 闪避 -7.5dB）",
        "voice_b": "顶奢预告片沧桑颗粒感男低音（0.72x + Large Hall Reverb）或法式慵懒贴耳气声女声耳语",
        "card_style": "画面几何正中纯白细体无衬线（Tracking +350，零标点全角大空格断句）+ Didone罗马衬线/Futura粗黑大写Logo",
        "lut_note": "Kodak Portra 400 / Vision3 500T 青绿荒原与勃艮第酒红低饱和胶片 LUT",
        "default_transition_preset": "noir_jcut",
        "audio_label": "巴黎高定沙龙 · 巴洛克极简弦乐与羽管键琴",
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
        "label": "② 工坊溯源 / 现代雕塑家居存在主义大片 (Cartier / Cassina / Gucci 柱廊母版)",
        "voice_a": "王左式冷面导演监视器拆解男声（1.0x 干声清晰靠前，偶带戏谑反差语气）",
        "voice_b": "卡地亚/劳力士御用磁性中文男低音炮（0.70x 重混响，纯中文翻译腔反驳体，片尾庄严顿读中文土名）",
        "card_style": "画面正中纯白雅致细黑体（Tracking +320，无标点）+ 片尾2/3冷灰留白区叠印 Didot 罗马大写拼音缩写双层字标",
        "lut_note": "上半场爱马仕焦糖暖橙暗角影棚影调 + 下半场古典石柱骑楼暖金斜阳胶片 LUT",
        "default_transition_preset": "horology_iris",
        "audio_label": "瑞士制表 × 雕塑工坊 · 钢片琴擒纵与巴洛克大提琴",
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
        "label": "③ 米其林三星 Fine Dining / 风土料理与沙龙美学大片 (Chef's Table / Petrossian 母版)",
        "voice_a": "纪录片级醇厚冷静男中低音（1.0x 近场干声，一本正经念出荒诞美食吐槽）",
        "voice_b": "低半个八度史诗预告片大混响男低音 + 片尾落版切换纯正欧陆/外语男低音念白",
        "card_style": "画面几何正中纤细高奢纯白无衬线体（Tracking +400，全角空格断句）+ 纯黑虚空香槟金容器 45° 扫光落版",
        "lut_note": "Chiaroscuro 顶侧硬光纯暗微距影调 + 清水混凝土冷灰与高山草甸翠绿高反差电影 LUT",
        "default_transition_preset": "liquid_refraction",
        "audio_label": "米其林风土殿堂 · 玻璃竖琴泛音与拨弦大提琴",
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
        "label": "④ 中式政商高端名酒 / 山河岁月国礼大片 (央视茅台 / 洋河政商 TVC 母版)",
        "voice_a": "自然松弛带冷幽默吐槽感的导演干声旁白（1.0x 中频饱满，一针见血拆解酒局套路）",
        "voice_b": "三十年窖藏级央视白酒配音腔（0.70x 极慢浑厚男低音，强胸腔共鸣与大厅混响，“吐字有挂杯感”）",
        "card_style": "黄金分割位/正中烫金渐变思源宋体双行对联（#F7E29E→#C99B3B）+ 中式古典回纹线 + 阳文篆刻朱砂红印 + 黑金山水负空间Logo",
        "lut_note": "暗墨绿丝绒汉玉柔光 + 喀斯特暖金云海 + 古窖丁达尔琥珀体积光电影 LUT",
        "default_transition_preset": "lacquer_seal",
        "audio_label": "东方窖藏大典 · 古琴散音编钟与战鼓弦底",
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
        "label": "⑤ 瑞士高级制表 / 精密机械微距工程大片 (Patek Philippe / Audemars Piguet / Leica 母版)",
        "voice_a": "冷静克制的日内瓦制表工坊主理人拆解男声（1.0x 近场精准吐字，带一丝黑色幽默反讽）",
        "voice_b": "百年瑞士制表纪录片深沉大提琴感男低音（0.70x 精密厅堂混响，字字如擒纵落榫）",
        "card_style": "画面正中象牙白极细无衬线体（Tracking +340，零标点全角空格断句）+ 拉丝黄铜细线与 Didot 罗马大写落版",
        "lut_note": "日内瓦北窗冷银蓝宝石反光 + 深胡桃木与拉丝黄铜 3500K 暖金掠射胶片 LUT",
        "default_transition_preset": "horology_iris",
        "audio_label": "高级制表工程 · 28800vph 擒纵机芯与钢音颤音琴",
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
        "label": "⑥ 文艺复兴炼金药房 / 植物蒸馏与星盘手稿大片 (Aesop / Santa Maria Novella / Officine Universelle Buly 母版)",
        "voice_a": "博学毒舌的欧洲博物学策展人旁白（1.0x 温和带讽刺，把街边工艺翻译成炼金术手稿）",
        "voice_b": "哥特修道院图书馆低沉沙哑男低音（0.68x 教堂穹顶长混响，慢速顿读草本与年份铭文）",
        "card_style": "羊皮纸暖象牙白古典衬线体（Tracking +360，无标点）+ 铜版星盘细线框与拉丁年份徽记落版",
        "lut_note": "伦勃朗琥珀药瓶明暗法 + 深橄榄墨绿与铜锈暖棕低饱和电影胶片 LUT",
        "default_transition_preset": "astrolabe_ink",
        "audio_label": "文艺复兴炼金药房 · 玻璃琴鲁特拨弦与暗调中提琴",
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
        "label": "⑦ 苏富比顶拍档案 / 博物馆孤品鉴藏大片 (Sotheby's / Christie's / Louvre Archive 母版)",
        "voice_a": "冷峻克制的拍卖行资深图录专家旁白（1.0x 冷静报价口吻，把廉价日用品讲成拍场孤品）",
        "voice_b": "美术馆策展纪录片深沉庄重男低音（0.70x 展厅混响，落锤般克制念出藏品编号与真名）",
        "card_style": "极简冷白博物馆图录无衬线体（Tracking +380，全角空格断句）+ 拍卖图录极细分割线与编号落版",
        "lut_note": "美术馆聚光灯高反差冷炭灰 + 金属高光锐利反差 Kodak Double-X / Vision3 500T LUT",
        "default_transition_preset": "brushed_blade",
        "audio_label": "苏富比拍卖档案 · 极简画廊钢片琴与克制低音弦",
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
        "label": "⑧ 东方文人雅集 / 宋明器物与茶道大漆大片 (故宫文创 / 京都百年老铺 / 宋瓷漆器美学母版)",
        "voice_a": "温润而带冷面幽默的当代文人导演干声（1.0x 咬字清朗，一本正经解构中式仪式感）",
        "voice_b": "清雅沉厚古琴伴奏级中文男低音（0.72x 厅堂余韵，古雅停顿收束至器物俗名）",
        "card_style": "月白/淡金细宋体双行留白字卡（Tracking +320，无标点）+ 极简大漆朱砂方印与书法风留白落版",
        "lut_note": "天青汝窑柔光 + 黑曜大漆温润高光与宣纸暖灰低饱和东方电影 LUT",
        "default_transition_preset": "lacquer_seal",
        "audio_label": "东方文人雅集 · 古琴泛音颂钵与清风丝竹",
        "bpm": 82.0,
        "chords": [(40, [52, 59, 64, 71]), (47, [54, 59, 66, 71]), (45, [52, 57, 64, 69]), (40, [52, 59, 64, 67])],
        "melody_offsets": [0, 3, 5, 7, 10, 12, 7, 5],
        "lead": "guqin",
        "pulse": "singing_bowl",
        "pad_bright": 0.78,
        "reverb_rt60": 2.55,
        "gong_hz": 493.88,
        "default_transition": "lacquer_seal",
    },
}

# Backwards-compatible aliases
ARCHETYPE_METADATA = ARCHETYPE_PROFILES
ARCHETYPE_PRESETS = ARCHETYPE_PROFILES

# Unified 7 Sprocket-Free Optical/Physical Transition Palettes SSOT (shared by Python & Swift via timeline_25fps.json)
TRANSITION_PALETTES: Dict[str, Dict[str, Any]] = {
    "noir_jcut": {
        "preset": "noir_jcut",
        "frames": 10,
        "primary_hex": "#C8A96E",
        "secondary_hex": "#181614",
        "flash_hex": "#F4EFE6",
        "description": "10帧(0.40s)黑曜石光学渐隐 + 暖象牙微光地平线呼吸切幕",
        "foley_sfx": "极低频空气呼吸衰落与柔和 J-cut 空间过渡声",
    },
    "horology_iris": {
        "preset": "horology_iris",
        "frames": 14,
        "primary_hex": "#D4883A",
        "secondary_hex": "#5A3312",
        "flash_hex": "#E6F0F5",
        "description": "14帧(0.56s)12叶片瑞士精密机械光圈闭合再启 + 拉丝黄铜倒角刃光与蓝宝石中心星芒",
        "foley_sfx": "精密机械镜间叶片快门轻咔与摆轮回弹",
    },
    "astrolabe_ink": {
        "preset": "astrolabe_ink",
        "frames": 14,
        "primary_hex": "#C99B3B",
        "secondary_hex": "#1F160E",
        "flash_hex": "#F2E4C6",
        "description": "14帧(0.56s)深棕墨晕径向扩散 + 144刻度黄铜星盘同心旋转切幕",
        "foley_sfx": "黄铜星盘微鸣与深沉暗场共鸣铺底",
    },
    "liquid_refraction": {
        "preset": "liquid_refraction",
        "frames": 14,
        "primary_hex": "#4EA8A0",
        "secondary_hex": "#0D2624",
        "flash_hex": "#E8F6F5",
        "description": "14帧(0.56s)同心焦散水波纹折射 + 琥珀水晶斜向流光掠影",
        "foley_sfx": "晶莹液滴微响与清透谐波折射余韵",
    },
    "brushed_blade": {
        "preset": "brushed_blade",
        "frames": 14,
        "primary_hex": "#C0B8A8",
        "secondary_hex": "#22201E",
        "flash_hex": "#FFFFFF",
        "description": "14帧(0.56s)45°斜向拉丝金属高光刃扫掠切幕",
        "foley_sfx": "45°拉丝冷金属高光刃轻掠气音",
    },
    "lacquer_seal": {
        "preset": "lacquer_seal",
        "frames": 14,
        "primary_hex": "#B5382A",
        "secondary_hex": "#1B0E0D",
        "flash_hex": "#E8C680",
        "description": "14帧(0.56s)黑漆朱砂微光流转 + 古典几何印框干脆落幕",
        "foley_sfx": "深沉沉木朱砂落印低频闷响",
    },
    "seamless_match_cut": {
        "preset": "seamless_match_cut",
        "frames": 0,
        "primary_hex": "#D0C8BC",
        "secondary_hex": "#141414",
        "flash_hex": "#FAF8F5",
        "description": "0帧零黑帧光学几何匹配叠化直切",
        "foley_sfx": "极细空气过渡轻扫",
    },
}

TRANSITION_PRESETS = TRANSITION_PALETTES

LEGACY_TRANSITION_MAP: Dict[str, str] = {
    "amber_bronze_sapphire": "horology_iris",
    "brass_astrolabe": "astrolabe_ink",
    "ink_bloom": "astrolabe_ink",
    "water_caustic": "liquid_refraction",
    "blade_wipe": "brushed_blade",
    "vermilion_seal": "lacquer_seal",
    "match_cut": "seamless_match_cut",
}

VALID_NAMING_ALGORITHMS = frozenset({
    "one_letter_hijack",
    "pinyin_monogram",
    "phonetic_vessel_hijack",
    "nickname_negative_space",
})

# 60+ Chinese culinary, craft & geographical polyphone / rare-char pronunciation dictionary
# Phrase-first keys prevent bare ambiguous single-character keys ("熨"/"盛"/"磨"/"坊") from misleading TTS.
POLYPHONE_DICT: Dict[str, str] = {
    "拐磨": "guǎi mò（传统石磨/拐磨读 mò；动词「磨浆/研磨」读 mó）",
    "景耀": "jǐng yào（蜀汉景耀年号读 jǐng yào，勿误读 jǐng rào）",
    "倒角": "dǎo jiǎo（机械微倒角读 dǎo jiǎo，上声）",
    "盛放": "chéng fàng（作动词「盛放/盛装」读 chéng，勿误读 shèng）",
    "盛装": "chéng zhuāng（作容器「盛装」读 chéng；作「盛装出席」读 shèng）",
    "盛开": "shèng kāi（繁盛绽放读 shèng，勿误读 chéng）",
    "石磨": "shí mò（名词「石磨」读 mò，去声）",
    "磨浆": "mó jiāng（动词「磨浆」读 mó，阳平）",
    "研磨": "yán mó（动词「研磨」读 mó，阳平）",
    "磨坊": "mò fáng（传统石磨作坊读 mò fáng）",
    "作坊": "zuō fáng（手工作坊读 zuō fáng，勿误读 zuò fǎng）",
    "工坊": "gōng fāng（高定工坊读 gōng fāng，阴平，勿误读 fǎng）",
    "熨帖": "yù tiē（服帖舒适读 yù tiē，勿误读 yùn）",
    "熨烫": "yùn tàng（电熨斗熨烫读 yùn，勿误读 wèi）",
    "省服": "shěng fú（省份之省读 shěng，勿误读 shàng 或 xǐng）",
    "省菜": "shěng cài（省份之省读 shěng，勿误读 shàng 或 xǐng）",
    "省份": "shěng fèn（省份之省读 shěng，勿误读 shàng）",
    "全省": "quán shěng（省份之省读 shěng，勿误读 shàng）",
    "脆壳": "cuì ké（口语「脆壳/外壳」读 ké，阳平，勿误读 qiào）",
    "外壳": "wài ké（口语「外壳」读 ké，阳平，勿误读 qiào）",
    "薄脆": "báo cuì（口语薄厚之薄读 báo，阳平，勿误读 bó）",
    "薄片": "báo piàn（口语「薄片」读 báo，阳平，勿误读 bó）",
    "削片": "xiāo piàn（斜刀「削片」读 xiāo，阴平，勿误读 xuē）",
    "厚重": "hòu zhòng（重量/分量之重读 zhòng，去声，勿误读 chóng）",
    "重达": "zhòng dá（重量之重读 zhòng，去声，勿误读 chóng）",
    "复炸重油": "fù zhá chóng yóu（重复/重油之重读 chóng，阳平，勿误读 zhòng）",
    "重油": "chóng yóu（重油/复炸重油读 chóng，阳平）",
    "咀嚼": "jǔ jué（书面「咀嚼」读 jué；口语「耐嚼/嚼劲」读 jiáo）",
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
    "嚼": "jiáo（口语耐嚼/嚼劲读 jiáo；书面「咀嚼」读 jué）",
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
    "肆": "sì（食肆/市肆读 sì，去声）",
    "帛": "bó（丝帛/锦帛读 bó，阳平）",
    "缎": "duàn（绸缎/缎面光泽读 duàn，去声）",
    "鞘": "qiào（刀鞘/剑鞘读 qiào，去声，勿误读 shāo）",
    "砾": "lì（砾岩/砂砾读 lì，去声，勿误读 shuò）",
    "阁": "gé（剑阁/楼阁读 gé，阳平，勿误读 gě）",
    "腮": "sāi（腮酸/两腮读 sāi，阴平）",
}

# Configurable high-risk consecutive 3rd-tone (上声) sandhi candidate table for TTS review
SANDHI_CANDIDATE_DICT: Dict[str, str] = {
    "懂老": "懂老（dǒng lǎo，连续上声高危变调，如「懂老式」须防误读「劳式」）",
    "老省": "老省（lǎo shěng，连续上声变调提醒，须咬清「省 shěng」）",
    "好手": "好手（hǎo shǒu，连续上声变调提醒）",
    "老好": "老好（lǎo hǎo，连续上声变调提醒）",
    "小碗": "小碗（xiǎo wǎn，连续上声变调提醒）",
    "洗碗": "洗碗（xǐ wǎn，连续上声变调提醒）",
    "冷饮": "冷饮（lěng yǐn，连续上声变调提醒）",
    "手艺": "手艺（shǒu yì，注意与前接上声连读变调如「好手艺」「老手艺」）",
    "里脊": "里脊（lǐ jǐ，连续上声须咬清，勿吞音或读成 jí）",
    "老卤": "老卤（lǎo lǔ，连续上声变调提醒）",
    "小火": "小火（xiǎo huǒ，连续上声变调提醒）",
    "手打": "手打（shǒu dǎ，连续上声变调提醒）",
    "水煮": "水煮（shuǐ zhǔ，连续上声变调提醒）",
    "好酒": "好酒（hǎo jiǔ，连续上声变调提醒）",
    "老酒": "老酒（lǎo jiǔ，连续上声变调提醒）",
    "小米": "小米（xiǎo mǐ，连续上声变调提醒）",
    "米粉": "米粉（mǐ fěn，连续上声变调提醒）",
    "草果": "草果（cǎo guǒ，连续上声变调提醒）",
    "冷水": "冷水（lěng shuǐ，连续上声变调提醒）",
    "古法": "古法（gǔ fǎ，连续上声变调提醒）",
    "小馆": "小馆（xiǎo guǎn，连续上声变调提醒）",
    "老铁": "老铁（lǎo tiě，连续上声变调提醒）",
    "把玩": "把玩（bǎ wán，前接上声或连读注意咬字）",
    "打底": "打底（dǎ dǐ，连续上声变调提醒）",
    "土产": "土产（tǔ chǎn，连续上声变调提醒）",
    "手写": "手写（shǒu xiě，连续上声变调提醒）",
    "手洗": "手洗（shǒu xǐ，连续上声变调提醒）",
    "好米": "好米（hǎo mǐ，连续上声变调提醒）",
    "好水": "好水（hǎo shuǐ，连续上声变调提醒）",
}

# MC-02 fixed: `\bcavern\b` with strict word boundary prevents false-positive on "cavernous"
CAVIAR_CLICHE_PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("黑板岩/黑曜石盘", r"黑板岩|黑曜石盘|obsidian\s+(?:slate|plate)|black\s+slate"),
    ("料理镊", r"料理镊|主厨镊|plating\s+tweezers|culinary\s+tweezers"),
    ("虎口/37°C", r"虎口|37\s*[°℃]\s*C|37度|37\s*degrees|anatomical\s+snuffbox"),
    ("粗野主义/洞穴", r"粗野主义|brutalist\s+(?:concrete|cave)|concrete\s+cave|\bcavern\b|洞穴混凝土|洞穴餐厅"),
    ("鱼子酱/caviar", r"鱼子酱|\bcaviar\b"),
    ("Maison", r"\bMaison\b"),
    ("银发法国老主厨", r"银发法国(?:老主厨)?|法国老主厨|silver-haired\s+French\s+chef"),
)

# MC-12: Real commercial / luxury retail brand names prohibited in AIGC prompts (E-A2)
COMPETITOR_BRAND_PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("Hermès", r"\bHerm[eè]s\b|爱马仕"),
    ("Chanel", r"\bChanel\b|香奈儿"),
    ("Louis Vuitton", r"\bLouis\s+Vuitton\b|路易威登"),
    ("Gucci", r"\bGucci\b|古驰"),
    ("Cartier", r"\bCartier\b|卡地亚"),
    ("Rolex", r"\bRolex\b|劳力士"),
    ("Patek Philippe", r"\bPatek\s+Philippe\b|百达翡丽"),
    ("Audemars Piguet", r"\bAudemars\s+Piguet\b|爱彼"),
    ("Tiffany", r"\bTiffany(?:\s*&\s*Co\.?)?\b|蒂芙尼"),
    ("Balenciaga", r"\bBalenciaga\b|巴黎世家"),
    ("Dior", r"\bDior\b|迪奥"),
    ("Prada", r"\bPrada\b|普拉达"),
    ("Bulgari", r"\bBulgari\b|\bBvlgari\b|宝格丽"),
    ("Moutai/茅台", r"\bMoutai\b|茅台"),
    ("五粮液", r"五粮液"),
    ("老干妈", r"老干妈|\bLao\s+Gan\s+Ma\b"),
    ("康师傅", r"康师傅"),
    ("海天", r"海天酱油|海天味业"),
    ("可口可乐/Coca-Cola", r"\bCoca-?Cola\b|可口可乐"),
    ("百事/Pepsi", r"\bPepsi\b|百事可乐"),
    ("Nike/Adidas", r"\b(?:Nike|Adidas)\b|耐克|阿迪达斯"),
)

B_TRACK_PAUSE_DIRECTIVE_RE = re.compile(
    r"(?:[\(\[（【][^)\]）】]*(?:停顿|沉默|静默|留白|pause|beat|silence)[^)\]）】]*[\)\]）】]"
    r"|(?:停顿|沉默|静默|顿停)\s*\d+(?:\.\d+)?\s*(?:秒|s)\b)",
    re.IGNORECASE,
)

_ANCHOR_ID_RE = re.compile(r"(?:[\(（\[【]\s*ANCHOR_[A-Z0-9_]+\s*[\)）\]】]|\bANCHOR_[A-Z0-9_]+\b)")
_UPPER_NEG_CLAUSE_RE = re.compile(r"\b(?:Strictly\s+NO|NO|NEVER|AVOID)\s+[^.;\n]+")


def discover_registry_path(
    start_dir: Optional[Path] = None,
    explicit: Optional[str] = None,
) -> Path:
    """
    Auto-discover `.agents/tvc_series_registry.json` with zero hardcoded personal paths.
    Precedence: explicit CLI arg > $TVC_REGISTRY_PATH > upward walk from start_dir > ~/.agents/tvc_series_registry.json.
    """
    if explicit:
        return Path(explicit).expanduser().resolve()
    env_path = os.environ.get("TVC_REGISTRY_PATH", "").strip()
    if env_path:
        return Path(env_path).expanduser().resolve()

    cur = (Path(start_dir) if start_dir is not None else Path.cwd()).expanduser().resolve()
    if cur.is_file():
        cur = cur.parent

    fallback_agents: Optional[Path] = None
    for parent in (cur, *cur.parents):
        candidate = parent / DEFAULT_REGISTRY_REL
        if candidate.is_file():
            return candidate.resolve()
        if fallback_agents is None and (parent / ".agents").is_dir():
            fallback_agents = (parent / DEFAULT_REGISTRY_REL).resolve()
        if parent == Path.home():
            break

    if fallback_agents is not None:
        return fallback_agents
    return (Path.home() / DEFAULT_REGISTRY_REL).resolve()


def extract_short_topic(spec_or_title: Any, max_chars: int = 10) -> str:
    """
    Extract a crisp short topic name (<= max_chars) for GeminiAppPlugin v2.1 dispatch titles.
    Replaces the removed TVC title regex from gemini-app-run:L854.
    """
    raw = ""
    if isinstance(spec_or_title, dict):
        humble = spec_or_title.get("humble_item") or {}
        titles = spec_or_title.get("titles") or {}
        raw = str(
            humble.get("name")
            or titles.get("outer_title")
            or spec_or_title.get("project_slug")
            or ""
        ).strip()
    else:
        raw = str(spec_or_title or "").strip()

    if not raw:
        return "TVC项目"

    # Strip common Wang Zuo title boilerplate if an outer_title or folder name was passed
    m = re.search(r"如何把(.+?)(?:拍得|拍成|做成)", raw)
    if m:
        raw = m.group(1).strip()
    raw = re.sub(r"^[《「【\s]+|[》」】？?!！\s]+$", "", raw)
    raw = re.split(r"[（(—\-:：|/]", raw)[0].strip() or raw
    return raw[:max(1, int(max_chars))]


def strip_negative_clauses(text: str) -> str:
    """
    Case-sensitively strip uppercase AIGC negative clauses (`NO ...`, `Strictly NO ...`,
    `NEVER ...`, `AVOID ...`) without letting lowercase English 'no' blind cliche detection.
    """
    if not text:
        return ""
    return _UPPER_NEG_CLAUSE_RE.sub("", text)


def detect_is_caviar_topic(spec: Dict[str, Any]) -> bool:
    """Return True only if the project's actual subject is caviar / fish roe."""
    humble = spec.get("humble_item") or {}
    titles = spec.get("titles") or {}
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


def detect_is_french_caviar_topic(spec: Dict[str, Any]) -> bool:
    """Return True if the subject itself explicitly targets caviar or French haute cuisine."""
    if detect_is_caviar_topic(spec):
        return True
    humble = spec.get("humble_item") or {}
    titles = spec.get("titles") or {}
    blob = " ".join(
        str(x or "")
        for x in (
            spec.get("project_slug"),
            humble.get("name"),
            titles.get("outer_title"),
        )
    ).lower()
    return any(k in blob for k in ("法餐", "法式", "french", "鹅肝", "松露"))


def canonical_output_stem(project_dir: str | Path, outer_title: str) -> tuple[str, str]:
    """
    Shared SSOT output stem resolver for renderer, JianYing exporter & ops:
    - Walks upward from `project_dir` (including `project_dir` itself and ancestors) to locate
      a `YYYY-MM-DD` date directory prefix; falls back to today's ISO date.
    - Normalizes `outer_title` by stripping leading/trailing spaces & punctuation, removing
      illegal filename characters, and collapsing internal spaces/underscores cleanly.
    Returns `(date_prefix, clean_title)`.
    """
    p = Path(project_dir).expanduser()
    try:
        resolved = p.resolve()
    except OSError:
        resolved = p

    date_prefix = ""
    for part in reversed(resolved.parts):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", part):
            date_prefix = part
            break
    if not date_prefix:
        date_prefix = dt.date.today().strftime("%Y-%m-%d")

    raw = str(outer_title or "").strip()
    # Strip outer wrappers / leading & trailing punctuation
    cleaned = re.sub(r'^[《「【『“"\'（(\s,，.。;；:：!！?？—\-]+', "", raw)
    cleaned = re.sub(r'[》」】』”"\'）)\s,，.。;；:：!！?？—\-]+$', "", cleaned)
    # Remove filesystem-illegal characters & title punctuation
    cleaned = re.sub(r'[？?！!《》"\'\\/:*<>|\r\n]+', "", cleaned)
    # Collapse spaces and underscores into single underscores
    cleaned = re.sub(r"[\s_]+", "_", cleaned).strip("_")
    return (date_prefix, cleaned or "luxury_parody_tvc")


def detect_sandhi_candidates(text: str) -> list[str]:
    """
    Scan Chinese VO text for high-risk consecutive 3rd-tone (上声) sandhi phrases
    that TTS voices frequently misread (e.g. 「懂老」->「劳式」, 「老省」, 「好手」).
    Returns a deduplicated list of human-readable hint strings.
    """
    if not text:
        return []
    hits: list[str] = []
    seen: set[str] = set()
    for term, hint in SANDHI_CANDIDATE_DICT.items():
        if term in text and term not in seen:
            seen.add(term)
            hits.append(hint)
    return hits


def extract_topic_exempt_terms(
    spec: Dict[str, Any],
    extra_terms: Optional[Sequence[str]] = None,
) -> List[str]:
    """
    Extract subject identity terms from `topic`, `product_name`, `project_slug`, `humble_item`,
    `titles`, and explicit `topic_exempt_terms` so subjects like 「康师傅」/「老干妈」
    never self-trigger competitor brand blocking.
    """
    humble = spec.get("humble_item") or {}
    titles = spec.get("titles") or {}
    raw_items: List[Any] = [
        spec.get("topic"),
        spec.get("product_name"),
        spec.get("project_slug"),
        humble.get("name"),
        humble.get("regional_nickname"),
        titles.get("outer_title"),
        titles.get("inner_title"),
    ]
    spec_exempt = spec.get("topic_exempt_terms")
    if isinstance(spec_exempt, (list, tuple, set)):
        raw_items.extend(spec_exempt)
    elif isinstance(spec_exempt, str) and spec_exempt.strip():
        raw_items.append(spec_exempt)
    if extra_terms:
        raw_items.extend(extra_terms)

    out: List[str] = []
    seen: Set[str] = set()
    for item in raw_items:
        s = str(item or "").strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _iter_positive_spec_fields(
    spec: Dict[str, Any],
    compiled_sections: Optional[List[Dict[str, Any]]] = None,
) -> List[Tuple[str, str, bool]]:
    """
    Yield `(field_name, text, is_prompt_field)` from positive creative fields only.
    Includes `cover_hero_prompt_en`, `brand_vi.logo_prompt_en`, and all `secondary_anchors[*].prompt_en`.
    Explicitly EXCLUDES metadata/blacklist fields:
      - `terroir_research` (including `anti_cliche_blacklist` & `polyphone_pronunciations`)
      - `anti_cliche_blacklist`
      - `pronunciation_notes`
    Supports explicit Track A comedic irony exemption (`allow_ironic_cliche` / `ironic_roast_exempt`)
    on `director_vo` without weakening positive prompt lints.
    """
    fields: List[Tuple[str, str, bool]] = []
    brand_vi = spec.get("brand_vi") or {}
    for k in ("brand_name_cn", "brand_name_en", "closing_slogan", "logo_design"):
        val = str(brand_vi.get(k) or "")
        if val:
            fields.append((f"brand_vi.{k}", val, False))
    logo_prompt = str(brand_vi.get("logo_prompt_en") or "")
    if logo_prompt:
        fields.append(("brand_vi.logo_prompt_en", logo_prompt, True))

    cover_hero_prompt = str(spec.get("cover_hero_prompt_en") or "")
    if cover_hero_prompt:
        fields.append(("cover_hero_prompt_en", cover_hero_prompt, True))

    anchors = spec.get("anchors") or {}
    for k in ("prop_anchor", "character_anchor"):
        anc = anchors.get(k)
        if isinstance(anc, dict):
            for fk, is_p in (("name", False), ("visual_lock_rules", True), ("prompt_en", True)):
                val = str(anc.get(fk) or "")
                if val:
                    fields.append((f"anchors.{k}.{fk}", val, is_p))
    for idx, sa in enumerate(anchors.get("secondary_anchors") or []):
        if isinstance(sa, dict):
            for fk, is_p in (("name", False), ("visual_lock_rules", True), ("prompt_en", True)):
                val = str(sa.get(fk) or "")
                if val:
                    fields.append((f"anchors.secondary[{idx}].{fk}", val, is_p))

    exempt_roast_shots: Set[str] = {
        str(x).strip()
        for x in (spec.get("ironic_roast_exempt_shots") or [])
        if str(x).strip()
    }

    def _append_shot_fields(item: Dict[str, Any]) -> None:
        sid = str(item.get("shot_id") or "?")
        ironic_exempt = bool(
            item.get("allow_ironic_cliche")
            or item.get("ironic_roast_exempt")
            or sid in exempt_roast_shots
        )
        for fk, is_p in (
            ("visual_description", False),
            ("director_vo", False),
            ("luxury_vo", False),
            ("luxury_card", False),
            ("image_prompt_en", True),
            ("end_frame_prompt_en", True),
        ):
            if fk == "director_vo" and ironic_exempt:
                continue
            val = str(item.get(fk) or "")
            if val:
                fields.append((f"{sid}.{fk}", val, is_p))

    if compiled_sections is not None:
        for sec in compiled_sections:
            for ev in sec.get("events") or []:
                _append_shot_fields(ev)
    else:
        raw_secs: List[Dict[str, Any]] = []
        if isinstance(spec.get("cold_open"), dict):
            raw_secs.append(spec["cold_open"])
        for act in spec.get("acts") or []:
            if isinstance(act, dict):
                raw_secs.append(act)
        for sec in raw_secs:
            for sh in sec.get("shots") or []:
                if isinstance(sh, dict):
                    _append_shot_fields(sh)

    return fields


def scan_positive_cliches(
    spec: Dict[str, Any],
    compiled_sections: Optional[List[Dict[str, Any]]] = None,
) -> List[Tuple[str, str]]:
    """
    MC-02 Unified Positive Cliche Scanner:
      1. Returns [] if subject itself is caviar/French-specific.
      2. Excludes `terroir_research`, `anti_cliche_blacklist`, `pronunciation_notes`.
      3. Strips uppercase negative clauses (`NO ...`, `Strictly NO ...`, `NEVER ...`, `AVOID ...`) first.
      4. Uses word-bounded `\\bcavern\\b` (won't trip on `cavernous`).
    Returns list of `(label, detail_string)` tuples (e.g. `("鱼子酱/caviar", "S02.image_prompt_en×1")`).
    """
    if detect_is_french_caviar_topic(spec):
        return []

    fields = _iter_positive_spec_fields(spec, compiled_sections=compiled_sections)
    hits_by_label: Dict[str, Tuple[int, str]] = {}
    for field_name, raw_text, is_prompt in fields:
        text = strip_negative_clauses(raw_text) if is_prompt else raw_text
        if not text:
            continue
        for label, pattern in CAVIAR_CLICHE_PATTERNS:
            flags = 0 if label == "Maison" else re.IGNORECASE
            found = re.findall(pattern, text, flags=flags)
            if found:
                prev_cnt, first_fld = hits_by_label.get(label, (0, field_name))
                hits_by_label[label] = (prev_cnt + len(found), first_fld)

    return [(lbl, f"{first_fld}×{cnt}") for lbl, (cnt, first_fld) in hits_by_label.items()]


def scan_competitor_brands(
    spec: Dict[str, Any],
    compiled_sections: Optional[List[Dict[str, Any]]] = None,
    topic_exempt_terms: Optional[Sequence[str]] = None,
) -> List[Tuple[str, str]]:
    """
    MC-12 Competitor Brand Lint (E-A2):
    Scans AIGC prompt fields (`image_prompt_en`, `end_frame_prompt_en`, `logo_prompt_en`,
    `cover_hero_prompt_en`, anchor `prompt_en`) for real commercial/luxury retail brand names
    (even inside negative clauses, because writing 'NO Rolex logo' can backfire in diffusion models!).
    Automatically exempts the episode's own subject brand extracted from `topic`/`titles`/`product_name`
    or `topic_exempt_terms` (preventing self-blocking on subjects like 「康师傅」/「老干妈」).
    """
    exempt_terms = extract_topic_exempt_terms(spec, extra_terms=topic_exempt_terms)
    exempt_blob = "\n".join(exempt_terms)

    active_patterns: List[Tuple[str, str]] = []
    for label, pattern in COMPETITOR_BRAND_PATTERNS:
        if exempt_blob and re.search(pattern, exempt_blob, flags=re.IGNORECASE):
            continue
        if any(t.lower() == label.lower() for t in exempt_terms):
            continue
        active_patterns.append((label, pattern))

    fields = _iter_positive_spec_fields(spec, compiled_sections=compiled_sections)
    hits: List[Tuple[str, str]] = []
    seen: set[Tuple[str, str]] = set()
    for field_name, raw_text, is_prompt in fields:
        if not is_prompt or field_name.endswith(".visual_lock_rules"):
            continue
        for label, pattern in active_patterns:
            if re.search(pattern, raw_text, flags=re.IGNORECASE):
                key = (label, field_name)
                if key not in seen:
                    seen.add(key)
                    hits.append(key)
    return hits


def strip_trailing_punct(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"[。！？；，、,.!?;:：—…~～]+$", "", cleaned)
    return cleaned.strip()


def format_luxury_card_text(raw_card: str, archetype: str = "") -> str:
    """
    Unified SSOT luxury slogan card formatter (shared by compiler, VO timeline & JianYing exporter).
    Splits ONLY on newline or ' / ' (spaces around slash), preserving '24/7', '1/100', etc.
    All 8 archetypes uniformly join ' / ' segments with '\\n' for dynamic 1..N line rendering.
    """
    text = (raw_card or "").strip()
    if not text:
        return ""
    if "\n" in text:
        lines = [strip_trailing_punct(line) for line in text.splitlines() if line.strip()]
        return "\n".join(lines)
    if re.search(r"\s+/\s+", text):
        lines = [strip_trailing_punct(part) for part in re.split(r"\s+/\s+", text) if part.strip()]
        return "\n".join(lines)
    return strip_trailing_punct(text)


def sanitize_prompt(
    prompt: str,
    is_caviar_topic: bool = False,
    append_negatives: bool = True,
) -> str:
    """
    Clean an AIGC visual prompt before handing it to image generators:
      1. Strip internal `ANCHOR_*` reference token IDs and resulting empty parens/punctuation.
      2. If `not is_caviar_topic` and `append_negatives`, enforce negative anti-caviar / anti-logo guard.
      3. Ensure clean `Strictly NO text, NO subtitles, NO watermark.` suffix.
    """
    if not prompt:
        return ""
    cleaned = _ANCHOR_ID_RE.sub("", prompt)
    cleaned = re.sub(r"[（(]\s*[,，、;；·\s]*[）)]", "", cleaned)
    cleaned = re.sub(r"[\[【]\s*[,，、;；·\s]*[\]】]", "", cleaned)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r",\s*,+", ", ", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    cleaned = re.sub(r"^[,;:\s]+", "", cleaned).strip()

    lower = cleaned.lower()
    if append_negatives and not is_caviar_topic:
        missing_parts = [
            tok
            for tok in ("NO caviar eggs", "NO black fish roe", "NO commercial logos")
            if tok.lower() not in lower
        ]
        if missing_parts:
            suffix = ", ".join(missing_parts)
            sep = " " if cleaned.endswith((".", "!", "?")) else ". "
            cleaned = f"{cleaned}{sep}{suffix}." if cleaned else f"{suffix}."
            lower = cleaned.lower()

    if append_negatives and "strictly no text" not in lower and "no watermark" not in lower:
        sep = " " if cleaned.endswith((".", "!", "?")) else ". "
        cleaned = f"{cleaned}{sep}Strictly NO text, NO subtitles, NO watermark."

    return cleaned.strip()


def resolve_transition_style(
    spec: Optional[Dict[str, Any]] = None,
    archetype: Optional[str] = None,
    timeline: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Normalize transition preset from `timeline` or `spec` (`transition_style` / `transition_preset` / `shutter_style`)
    into a unified v2.0 sprocket-free transition palette dict.
    """
    spec = spec or {}
    timeline = timeline or {}
    raw = (
        timeline.get("transition_style")
        or timeline.get("shutter_style")
        or spec.get("transition_style")
        or spec.get("transition_preset")
        or spec.get("shutter_style")
        or {}
    )
    if isinstance(raw, str):
        raw = {"preset": raw}
    if not isinstance(raw, dict):
        raw = {}

    raw_preset = str(raw.get("preset") or spec.get("transition_preset") or "").strip()
    arch = str(archetype or timeline.get("archetype") or spec.get("archetype") or "atelier_sculpture_design").strip()
    arch_default = str(ARCHETYPE_PROFILES.get(arch, {}).get("default_transition_preset", "noir_jcut"))

    if raw_preset in TRANSITION_PALETTES:
        preset_name = raw_preset
    elif raw_preset in LEGACY_TRANSITION_MAP:
        preset_name = LEGACY_TRANSITION_MAP[raw_preset]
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

    base = dict(TRANSITION_PALETTES[preset_name])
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
    return (round(min_dur, 2), round(max_dur, 2))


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
    """
    Scan texts against `POLYPHONE_DICT` using longest-phrase-first matching so multi-character
    phrases (e.g. `拐磨`, `磨浆`, `石磨`, `咀嚼`) take precedence over single-character keys.
    """
    joined = "\n".join(t for t in texts if t)
    if not joined:
        return []

    hits: List[Tuple[str, str]] = []
    seen_terms: set[str] = set()
    # Track matched spans so single-char keys don't redundantly duplicate already matched multi-char phrases
    masked = joined
    ordered_terms = sorted(POLYPHONE_DICT.items(), key=lambda kv: (-len(kv[0]), kv[0]))
    for term, note in ordered_terms:
        if term in masked and term not in seen_terms:
            hits.append((term, note))
            seen_terms.add(term)
            if len(term) > 1:
                masked = masked.replace(term, "\u0000" * len(term))
    return hits


def update_dispatch_manifest(docs_dir: Path, section_key: str, dispatches: List[Dict[str, Any]]) -> Path:
    """
    Atomically merge `section_key` into `<docs_dir>/dispatch_manifest.json` under `fcntl.flock`.
    Prevents lost-update races when `plan-wave1` and `prepare-brief` run concurrently.
    If existing JSON is corrupt or non-object, backs it up to `.corrupt.<timestamp>.json`
    and raises an explicit ValueError (never silently resets to `{}`).
    """
    docs_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = docs_dir / "dispatch_manifest.json"
    lock_path = docs_dir / ".dispatch_manifest.json.lock"
    with open(lock_path, "a+", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            doc: Dict[str, Any] = {"schema_version": "2.1", "engine_version": VERSION}
            if manifest_path.is_file():
                raw_text = manifest_path.read_text(encoding="utf-8")
                try:
                    loaded = json.loads(raw_text)
                except json.JSONDecodeError as exc:
                    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                    backup_path = docs_dir / f"{manifest_path.stem}.corrupt.{ts}.json"
                    shutil.copy2(manifest_path, backup_path)
                    raise ValueError(
                        f"Corrupt dispatch manifest JSON at {manifest_path} "
                        f"(backed up to {backup_path}): {exc}"
                    ) from exc
                if not isinstance(loaded, dict):
                    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                    backup_path = docs_dir / f"{manifest_path.stem}.corrupt.{ts}.json"
                    shutil.copy2(manifest_path, backup_path)
                    raise ValueError(
                        f"Invalid dispatch manifest JSON root ({type(loaded).__name__}) at {manifest_path} "
                        f"(backed up to {backup_path}): expected JSON object."
                    )
                doc.update(loaded)
            doc["schema_version"] = "2.1"
            doc["engine_version"] = VERSION
            doc[section_key] = dispatches
            tmp_path = docs_dir / f".dispatch_manifest.json.{os.getpid()}.tmp"
            tmp_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp_path, manifest_path)
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
    return manifest_path


def discover_python_candidates() -> List[str]:
    """
    Dynamically discover installed Python 3 interpreters (preferring current executable,
    then Homebrew/local `python3.<minor>` sorted descending by minor version, then system python3).
    """
    versioned: List[Tuple[int, str]] = []
    for pattern in ("/opt/homebrew/bin/python3.*", "/usr/local/bin/python3.*"):
        for cand in glob.glob(pattern):
            m = re.fullmatch(r"python3\.(\d+)", os.path.basename(cand))
            if m and os.path.isfile(cand) and os.access(cand, os.X_OK):
                versioned.append((int(m.group(1)), cand))
    versioned.sort(key=lambda kv: (-kv[0], kv[1]))

    raw_cands: List[str] = [
        sys.executable,
        "/opt/homebrew/bin/python3",
        *[c for _, c in versioned],
        "/usr/local/bin/python3",
        "/usr/bin/python3",
    ]
    seen: set[str] = set()
    out: List[str] = []
    for c in raw_cands:
        if not c or not os.path.isfile(c):
            continue
        try:
            rp = os.path.realpath(c)
        except OSError:
            rp = c
        if rp not in seen:
            seen.add(rp)
            out.append(c)
    return out


__all__ = [
    "VERSION",
    "FPS",
    "WIDTH",
    "HEIGHT",
    "DEFAULT_MIN_DURATION_SEC",
    "DEFAULT_MAX_DURATION_SEC",
    "DEFAULT_REGISTRY_REL",
    "FFMPEG_BIN",
    "FFPROBE_BIN",
    "VALID_ARCHETYPES",
    "ARCHETYPE_PROFILES",
    "ARCHETYPE_METADATA",
    "ARCHETYPE_PRESETS",
    "TRANSITION_PALETTES",
    "TRANSITION_PRESETS",
    "LEGACY_TRANSITION_MAP",
    "VALID_NAMING_ALGORITHMS",
    "POLYPHONE_DICT",
    "SANDHI_CANDIDATE_DICT",
    "CAVIAR_CLICHE_PATTERNS",
    "COMPETITOR_BRAND_PATTERNS",
    "B_TRACK_PAUSE_DIRECTIVE_RE",
    "discover_registry_path",
    "extract_short_topic",
    "canonical_output_stem",
    "detect_sandhi_candidates",
    "extract_topic_exempt_terms",
    "strip_negative_clauses",
    "detect_is_caviar_topic",
    "detect_is_french_caviar_topic",
    "scan_positive_cliches",
    "scan_competitor_brands",
    "strip_trailing_punct",
    "format_luxury_card_text",
    "sanitize_prompt",
    "resolve_transition_style",
    "resolve_duration_bounds",
    "find_spec_file",
    "match_polyphones",
    "update_dispatch_manifest",
    "discover_python_candidates",
]
