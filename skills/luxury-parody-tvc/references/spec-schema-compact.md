# `spec.json` Compact Schema & Strict Compiler Contract (L3 · v3.0)

> **Zero Source-Read Rule**: Use this cheatsheet directly to author `<PROJ>/spec.json`. **NEVER** read `build_tvc_package.py`, `engine/*.py`, full `tvc_series_registry.json`, or historical `spec.json` files just to check schema keys.

## 1. Required Top-Level Keys & Valid Enums

```json
{
  "project_slug": "snake_case_unique_slug",
  "duration_bounds_sec": { "min": 120.0, "max": 180.0 },
  "humble_item": {
    "name": "物品标准名",
    "price_cny": "5元",
    "regional_nickname": "地域图腾别称",
    "physical_traits": ["核心尺寸/材质实证"],
    "cheap_pain_points": ["痛点/俗称"]
  },
  "titles": {
    "outer_title": "如何把X拍得买不起/吃不起/喝不起的样子",
    "inner_title": "如何把地域图腾别称  拍得买不起的样子"
  },
  "archetype": "western_haute_couture | atelier_sculpture_design | michelin_caviar_terroir | chinese_imperial_liquor | haute_horology_engineering | renaissance_apothecary_alchemy | sothebys_auction_archive | oriental_scholar_ceremony",
  "archetype_label": "中文美学母版名",
  "audio_design": { "voice_a": "A轨导演干声说明", "voice_b": "B轨顶奢男低音说明" },
  "transition_style": {
    "preset": "noir_jcut | horology_iris | astrolabe_ink | liquid_refraction | brushed_blade | lacquer_seal | seamless_match_cut",
    "primary_hex": "#C89B54", "secondary_hex": "#2B1D12", "flash_hex": "#E6F0F5",
    "description": "转场视觉描述"
  },
  "brand_vi": {
    "naming_algorithm": "one_letter_hijack | pinyin_monogram | phonetic_vessel_hijack | nickname_negative_space",
    "brand_name_cn": "中文伪奢牌名",
    "brand_name_en": "LATIN WORDMARK",
    "closing_slogan": "上句 / 下句",
    "endcard_has_baked_slogan": false,
    "logo_design": "落版构图说明",
    "logo_prompt_en": "Endcard clean background plate prompt (left 2/3 negative space, Strictly NO text, NO watermark)",
    "typography_style": "字体风格说明"
  },
  "terroir_research": {
    "polyphone_pronunciations": [
      { "term": "多音词", "pinyin": "zhèng yīn", "note": "避坑说明" }
    ],
    "real_facts": ["联网核实的产地/国标/工艺事实"],
    "debunked_myths": ["网传谣言与科学辟谣"]
  },
  "cover_hero_prompt_en": "16:9 cover hero prompt (left 45% clean negative space, clean bottom-right 22%x28% safe zone, Strictly NO text, NO logos)",
  "anchors": {
    "prop_anchor": {
      "id": "ANCHOR_PROP_01", "name": "核心道具锚点",
      "locked_dimensions": "精确毫米尺寸", "locked_silhouette": "锁死几何轮廓",
      "locked_packaging": "包装/材质特征",
      "mandatory_geometry_tokens": ["4-6 short English geometry/material tokens reused in >=90% prop shots"],
      "visual_lock_rules": "中文视觉锁定规则",
      "prompt_en": "Pure white studio (#FFFFFF) 3-view turnaround sheet prompt..."
    },
    "character_anchor": {
      "id": "ANCHOR_CHAR_01", "name": "角色锚点",
      "visual_lock_rules": "裸腕无表无首饰，严禁微笑",
      "prompt_en": "Neutral mid-gray (#808080) turnaround sheet, bare wrists, NO watch, NO jewelry, NO rings, strictly NO smile..."
    },
    "secondary_anchors": []
  },
  "cold_open": { "act_title": "序幕", "bgm_cue": "零BGM纯干声", "shots": [ /* S01 only */ ] },
  "acts": [
    {
      "act_id": "ACT_1", "act_title": "第一幕", "bgm_cue": "配乐提示",
      "is_montage_act": false, "rhetoric_formulas": ["修辞母式1", "修辞母式2"],
      "shots": [ /* S02..S_last */ ]
    }
  ]
}
```

## 2. Shot Object Schema (`cold_open.shots` & `acts[*].shots`)

- Required keys per shot: `shot_id` (`S01`..`S36`), `duration_sec` (`2.2–6.0`), `mode` (`"director"` | `"luxury"` | `"hybrid"`), `shot_scale`, `camera_motion`, `visual_description`, `anchor_refs` (e.g. `["ANCHOR_PROP_01"]` or `[]` for empty landscape), `director_vo`, `luxury_vo`, `luxury_card`, `foley_sfx`, `match_cut_note`, `end_frame_prompt_en` (non-empty on Match Cut shots), `image_prompt_en`, `i2v_motion_prompt_en`.
- Optional shot keys:
  - `"end_anchor_refs": []` — **mandatory** on landscape/aerial Match Cut end frames so they do not inherit prop/character anchors.
  - `"is_endcard": true` — set on the final shot (`S_last`); when `endcard_has_baked_slogan: false`, Wave 2 outputs `assets/frames/S<N>_bg.jpg` (clean background without text).
  - `"prop_absent": true` — mark pure scenery/empty shots excluded from `mandatory_geometry_tokens` coverage check.

## 3. Hard Compiler Gates (`build_tvc_package.py --strict`)

| Gate | Threshold |
| :--- | :--- |
| Total duration & shot count | `120–180s` (`25fps` exact frames), `30–40` shots, ASL `2.20–6.00s` |
| Cold open `S01` | `S01` `director_vo ≤ 15` CJK chars, `≤ 4.20s`, zero BGM |
| CJK & Dual-Track Mix | Track A `≤ 415` CJK, Track B `≤ 70` CJK; Track B share `10%–35%` |
| Consistency & Hygiene | `mandatory_geometry_tokens` coverage `≥ 90%` across prop shots; `≥ 1` Match Cut (`end_frame_prompt_en`); `0` competitor brand names in English prompts; `0` positive cliché hits; `0ms` SRT overlap |
