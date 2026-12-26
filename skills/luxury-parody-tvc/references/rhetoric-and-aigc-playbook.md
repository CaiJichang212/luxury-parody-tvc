# 王左式八大修辞母式与去塑料感 AIGC 词典（L3 按需参考 · v2.0）

> 仅在编剧与 Prompt 撰写阶段按需加载。字数/时长/多音字/竞品词/几何覆盖率均由 `build_tvc_package.py --strict` 自动拦截。

## 一、 八大王左式爆款修辞母式（每正片幕 ≥ 2 种）
1. **行业套路手术刀吐槽（A 轨主力）**：指出顶奢广告装腔套路 + 大白话戳破虚荣本质。
   - *例*：“千万不要着急拍全貌，先拍一条腿，再拍一个面。越是认识的东西，越不能让大家认出来。” / “姿势正常是生活照，姿势越不正常就越时尚。”
2. **廉价特征跨界硬赋魅**：将平民材质/尺寸/色泽翻译为制表公差、古法药典、拍卖图录或汉玉骈文。
   - *例*：“取汉玉凝脂之色，塑大方持重之形” / “60×60×7 毫米瑞士表壳公差、巴伦尼亚马鞍革回弹” / “卡地亚红、蒂芙尼蓝——一旦有了专属名字，连颜色都有故事。”
3. **物理短板逆向神圣化（去功能主义洗白）**：把费牙/没靠背/重咸/争议写成门槛与风骨，或用真实国标反杀洋规矩。
   - *例*：“真正从容的人，从不急着依靠。” / “高级餐饮不是让所有人都觉得好吃，而是让吃不惯的人怀疑自己味蕾的偏狭。”
4. **大师翻译腔反驳体与废话反问**：`真正的 A，从不 B` / `不是 A，而是 B` / `谁说不 A，就不是一种 B？`
5. **谐音夺舍与拆字祛魅**：`君拎天下，一桶江山` / `拖鞋，不是妥协；舒服，也是不服`。
6. **庄严骈文“尾字/声画破功”（★ 第 3 或第 4 幕必埋）**：前句极致庄重，尾字猛抛方言痛点（如 *“余韵——微癫！”* / 极庄严停顿后吐出 *“连嚼三块，腮酸。”*）。
7. **双符号荒诞并置同框（★ 第 3 或第 4 幕必埋名场面）**：顶奢真图腾与平民道具物理同框（如双槽表匣左放陀飞轮、右放 2.5 元真空豆腐干；陆家嘴晚宴真皮公文包旁摆 2L 塑料桶）。
8. **云端存在主义 → 器物本体软着陆双联 Slogan（落版专用）**：上半句讲命运/时代，下半句双关落回物理本体，以 `" / "` 分隔（保留 `24/7` 等比率不被误拆）。
   - *例*：“命运几番折叠，前路总有雄关 / 千钧压不垮的，方寸自有回弹”。

## 二、 道具几何锁死与 Match Cut 书写范式
- **`anchors.prop_anchor`**：必须给出精确 `locked_dimensions`、`locked_silhouette`、`locked_packaging` 及 `mandatory_geometry_tokens`（4–6 个高辨识度英文几何/材质词），复现到所有非变形道具镜的 `image_prompt_en`。
- **`anchors.character_anchor`**：写明 `bare wrists, NO watch, NO jewelry, NO rings, natural realistic skin pores, strictly NO smile`。
- **首尾帧接力 Match Cut（全片 ≥ 1 处）**：
  - 水下气泡破水 → 产地大江峡谷航拍；微距孔洞/格纹穿镜 → 云海/拱廊远景；器口几何俯拍 → 古窖陶坛/建筑矩阵俯拍。
  - 空镜/航拍尾帧显式写 `"end_anchor_refs": []`（禁止隐式继承首帧锚点）。
- **严禁竞品词**：英文 Prompt 中绝不出现任何真实商业/顶奢零售品牌名（连负向词里也只写 `NO commercial logos, NO brand text`）。

## 三、 去塑料感 / 去 AI 油腻感光学与材质词典
| 维度 | 核心英文控制词 |
| :--- | :--- |
| **胶片底色** | `Shot on ARRI Alexa 65, Panavision Primo 70mm anamorphic lens, Kodak Vision3 500T 35mm film stock, fine organic silver-halide film grain, subtle highlight halation, desaturated luxury commercial LUT` |
| **玉石/鞍革光** | `Low-key chiaroscuro studio lighting, razor-sharp 45-degree warm raking rim light, subtle subsurface scattering (SSS) giving humble material translucent jade or semi-matte saddle-leather sheen` |
| **微距微瑕** | `Laowa 100mm f/2.8 2x ultra-macro probe lens, razor-thin shallow depth of field, authentic micro-scratches, tiny static dust specks and natural surface pores` |
| **工坊体积光** | `Dramatic volumetric Tyndall god rays piercing through antique wooden lattice window, illuminated floating dust motes, backlit billowing steam, warm amber chiaroscuro` |
| **先锋直闪** | `Vogue Italia avant-garde editorial photography, 14mm ultra-wide low-angle foreshortening, crisp strobe flash shadow, deadpan aloof gaze, strictly NO smile` |
| **安全负向后缀** | `Strictly NO text, NO subtitles, NO watermark, NO commercial logos. Avoid CGI plastic sheen, waxy skin, extra fingers, deformed geometry, stock-photo smile.` |
