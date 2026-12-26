# `spec.json` Compact Schema & Contract (L3 · v2.1)

## 1. Top-Level Keys & Valid Enums

```json
{
  "project_slug": "snake_case_unique_slug",
  "duration_bounds_sec": { "min": 120.0, "max": 180.0 },
  "humble_item": {
    "name": "物品标准名", "price_cny": "5元", "regional_nickname": "地域图腾别称",
    "physical_traits": ["核心尺寸/材质实证"], "cheap_pain_points": ["痛点/俗称"]
  },
  "titles": {
    "outer_title": "如何把X拍得买不起/吃不起/喝不起/穿不起的样子",
    "inner_title": "如何把地域图腾别称  拍得穿不起的样子"
  },
  "cover_config": {
    "headline_1": "如何把X", "headline_2_prefix": "拍成让人",
    "headline_2_highlight": "穿不起", "seal_text": "伪奢印章短词"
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
    "brand_name_cn": "中文伪奢牌名", "brand_name_en": "LATIN WORDMARK",
    "closing_slogan": "上句 / 下句", "endcard_has_baked_slogan": false,
    "logo_design": "落版构图说明", "typography_style": "字体风格说明",
    "logo_prompt_en": "Endcard clean background plate (left 2/3 negative space)"
  },
  "terroir_research": {
    "polyphone_pronunciations": [{ "term": "多音词", "pinyin": "zhèng yīn", "note": "避坑说明" }],
    "real_facts": ["联网核实的产地/国标/工艺事实"],
    "debunked_myths": ["网传谣言与科学辟谣"]
  },
  "cover_hero_prompt_en": "16:9 cover hero (left 45% negative space, clean bottom-right 22%x28% safe zone)",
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
    "secondary_anchors": [
      { "id": "ANCHOR_SUB_01", "name": "副锚/剖面", "parent_anchor_id": "ANCHOR_PROP_01", "prompt_en": "Consistent thickness & texture with parent..." }
    ]
  },
  "cold_open": { "act_title": "序幕", "bgm_cue": "零BGM纯干声", "shots": [] },
  "acts": [
    { "act_id": "ACT_1", "act_title": "第一幕", "bgm_cue": "配乐提示", "is_montage_act": false, "rhetoric_formulas": ["母式1", "母式2"], "shots": [] }
  ]
}
```
- `cover_config` is optional (Swift auto-derives `([\u4e00-\u9fff]不起)` from `titles.outer_title` when omitted, but set it explicitly for custom cover typography/seal). `secondary_anchors[*].parent_anchor_id` binds sub-anchors to `ANCHOR_PROP_01` for G0 lineage & cascade tracking.

## 2. Shot Object Schema (`cold_open.shots` & `acts[*].shots`)

- **Total shots**: `32–45` (`duration_bounds_sec`: `120–180s`, ASL `2.20–6.00s`).
- **Required keys (4)**:
  - `duration_sec` (`1.50–6.00`, 25fps exact), `visual_description`, `image_prompt_en`, `i2v_motion_prompt_en`.
- **Optional keys (defaults applied by compiler when omitted)**:
  - `shot_id` (`S01`..`S45`), `mode` (`"director"` | `"luxury"` | `"hybrid"`), `shot_scale`, `camera_motion`, `anchor_refs` (`["ANCHOR_PROP_01"]` or `[]`), `director_vo`, `luxury_vo`, `luxury_card`, `foley_sfx`, `match_cut_note`, `end_frame_prompt_en`.
  - `"end_anchor_refs": []` — **required array whenever `end_frame_prompt_en` is non-empty** (prevents landscape/aerial end frames from silently inheriting prop/character anchors).
  - `"prior_frame_ref": "S11"` — binds push-in/macro shots to both their anchor and the preceding shot frame for continuity.
  - `"allow_prop_metamorphosis": true` — exempts intentional metamorphosis/pure-scenery shots from `mandatory_geometry_tokens` coverage.
  - `"is_endcard": true` — final shot (`S_last`); outputs clean `assets/frames/S<N>_bg.jpg` when `endcard_has_baked_slogan` is `false`.
- **Track A / Track B Card Discipline**:
  - When `mode == "director"`, `luxury_card` **MUST be `""`** (non-empty triggers hard `--strict` `ERROR`).
  - For Track B (`luxury` / `hybrid`) shots with `luxury_card`, format explicit line breaks with `"\n"` or `" / "` and reserve clean center negative space in `image_prompt_en` so centered typography never collides with the subject.

## 3. Live Compiler Schema & Gate Thresholds (SSOT)
Query exact machine-readable schema & active `ERROR`/`WARN` gate thresholds directly without reading source code: `python3 "$SKILL_DIR/scripts/build_tvc_package.py" --print-schema`.
