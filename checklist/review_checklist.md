# 100 道诊断题独立审阅清单

本文件覆盖 100 道诊断题，不含冲突题；按 P1 → P2 → P3 排序。先读 [README.md](README.md)。

> 只依据本目录中的材料（含 `sources/` 中的原始证据）和 `../bench/data/images/` 中的图片，不联网；先独立看题干、选项和全部图片，再看 CFFF 和助手预复核。只修改每题末尾“独立审阅建议”下的一个复选框和“理由”行，不要改其他内容。三项只勾一项；选“修改”时在理由中写清具体改法；原题内无法修复时选“删除”。多选题的金标允许包含多个正确项。结果只是独立建议，最终决定由用户确认。

- 既有标签：P1/P2/P3 是既重复核优先级；审计 A/B/C 是既有质量审计分级；图像必要性风险和改写敏感是既有启发式分层。它们不是本次审阅结论。状态 `ready` 为既有题库就绪状态；`pilot_quality_limited` 为既有质量受限标记，题内附原受限说明。
- 助手预复核只覆盖 A 类 29 题；`confirmed/likely/unclear/refuted/likely_refuted` 是该预复核对风险线索的判断，不是删除决定；B/C 类写“未逐图预复核”。
- CFFF 表：遮图轮为文字轮（yes/partial/no）；图像轮为模型 verdict/severity；金标支持括号中的 +B 为额外正确项；关键问题为硬伤/软问题代码。`DS*` 图像轮低可信，仅存查。完整 CFFF 原文见 [sources/cfff_audit_raw.jsonl](sources/cfff_audit_raw.jsonl)。
- 测量：v3 为三次平均；text_b 为遮图条件；双模型 text_b 3/3 指 GLM/Qwen 是否都三次全对；置换 1=翻转、0=不变、NA=原图无多数；改写敏感为既有语义改写风险。

## iiyi-0017 — 左侧股骨头无菌性坏死

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 中；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_0046
- 来源：https://m.iiyi.com/bl/d-64359.html
- 题干：56岁女性，3年前因左股骨颈骨折接受闭合复位内固定。近3个月左髋疼痛逐渐加重，行走困难。左髋见陈旧手术瘢痕，有压痛且活动范围明显受限，足部血运及活动正常。内固定仍在位时的髋部CT见附图。
- 选项：A. 左侧股骨头无菌性坏死；B. 左侧髋关节继发性骨关节炎；C. 左侧股骨颈骨折不愈合；D. 左侧股骨颈内固定失效伴断钉

**图片**（1 张）：

![图1](<../bench/data/images/case_0046/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0046/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | yes | partial（+B） | 软: distractor(medium)、insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：unclear；CT 见左股骨头硬化/塌陷，金标 A 成立；附加 B（继发性骨关节炎）是否同样成立需人工判断。
- 测量：v3 photo G0.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0020 — 右锁骨粉碎性骨折

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 中；正确项 A；图 1 张（X线）；状态 `ready`；病例 case_0052
- 来源：https://m.iiyi.com/bl/d-64141.html
- 题干：患者于6小时前在家起床时不慎摔倒，右肩部着地，即感右肩部肿痛，活动受限。当时无头晕、胸闷、心慌、气急、恶心等不适。遂至我院急诊就医，已行右肩正位片检查，收入院。现右侧肩背部疼痛、活动受限。平素饮食、睡眠、二便尚可。3年余来血压最高达140/90 mmHg，坚持服用“珍菊降压片”。服用“拜阿司匹林、盐酸曲美他嗪片”等药物。有“剖腹产”手术史。否认其他重大疾病史、过敏史、传染病史。有计划免疫接种史。出生吉林省吉林市，不吸烟，不饮酒。24岁结婚，配偶及子女均健康。父母健在，兄弟姐妹健在，子女健在。T: 36.6℃，P: 72次/分，R: 20次/分，BP: 138/90mmHg。右肩中部皮肤肿胀明显，局部皮下瘀血痕明显，畸形改变，右肩中部压痛及叩击痛（++），异常活动（±），右肩关节活动受限，右上肢皮肤感觉正常，末梢血运正常。
- 选项：A. 右锁骨粉碎性骨折；B. 右肩锁关节脱位；C. 右肱骨大结节撕脱骨折；D. 右肩胛骨粉碎性骨折

**图片**（1 张）：

![图1](<../bench/data/images/case_0052/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0052/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、missing_info(low) |
| Qwen | partial[A] | revise/high | yes | no | 硬: image_problem(high)、wrong_label(high)；软: insufficient_evidence(medium) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：unclear；所给是胸片，右锁骨中段粉碎性骨折在当前分辨率下不能确认；模型“图像接近正常”的判断有依据，但不能排除骨折。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0032 — 黄色瘤样垂体炎

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 中；正确项 A；图 2 张（MRI,病理）；状态 `pilot_quality_limited`；病例 case_0077
- 来源：https://m.iiyi.com/bl/d-50770.html
- 题干：患者半年前无明显诱因开始头痛，以左侧为甚，呈持续性，并出现停经。1个月前开始视力下降，以右眼为甚。查体：双侧瞳孔等大等圆，直径3mm，对光反射灵敏，四肢肌力肌张力正常，脑膜刺激征（－）。右眼视力下降，左眼视力正常。实验室检查：皮质醇<180nmol/L，甲状腺激素、性激素均正常，血常规正常。
- 选项：A. 黄色瘤样垂体炎；B. 淋巴细胞性垂体炎；C. 垂体腺瘤；D. 原发性肉芽肿性垂体炎
- 原质量受限说明：MRI为457×166的多面板，病理222×160；可辨鞍区占位及炎性背景，无法可靠核实黄色瘤样亚型的细胞细节。

**图片**（2 张）：

![图1](<../bench/data/images/case_0077/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0077/img_00.jpg>)

![图2](<../bench/data/images/case_0077/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0077/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | yes | partial | 软: annotation(medium)、insufficient_evidence(medium) 等 |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；图1 是 457×166 的三格 MRI，能见鞍区-鞍上强化占位但无特异性；图2 是 222×160 的 HE，可辨混合炎细胞与泡沫样细胞，不足以核实黄色瘤样亚型。质量受限成立，不等于金标错误。
- 测量：v3 photo G1.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0036 — 左臀部黏液性纤维肉瘤

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 高；正确项 A；图 4 张（CT,MRI,病理）；状态 `pilot_quality_limited`；病例 case_0084
- 来源：https://m.iiyi.com/bl/d-50483.html
- 题干：左臀部包块5个月，渐进性增大，伴疼痛及左下肢跛行。患者左臀部出现包块5个月，呈渐进性增大，伴有疼痛，并出现左下肢跛行。左臀部可触及一大小约15cm×20cm肿块，质中，压痛（+/－），边界欠清，活动度差；全身多处见大小不一的皮下改变。已行MRI及CT检查。
- 选项：A. 左臀部黏液性纤维肉瘤；B. 左臀部肌内黏液瘤；C. 左臀部滑膜肉瘤；D. 左臀部孤立性纤维性肿瘤
- 原质量受限说明：MRI含557×108等窄条拼图，关键HE仅180×107；可定位臀部肿块，组织亚型的判别能力受限。

**图片**（4 张）：

![图1](<../bench/data/images/case_0084/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0084/img_00.jpg>)

![图2](<../bench/data/images/case_0084/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0084/img_01.jpg>)

![图3](<../bench/data/images/case_0084/img_02.jpg>)

[打开原图 3](<../bench/data/images/case_0084/img_02.jpg>)

![图4](<../bench/data/images/case_0084/img_03.jpg>)

[打开原图 4](<../bench/data/images/case_0084/img_03.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、ambiguous(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: ambiguous(low)、missing_info(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；MRI 各窄条约 107–108 px 高，HE 180×107；可定位左臀部巨大肿块，但无法可靠核实多形性/核分裂等亚型细节。质量受限成立。
- 测量：v3 photo G1.0/Q1.0；text_b G0.0/Q0.667；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0038 — 背部弹力纤维瘤

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 低；正确项 A；图 2 张（超声,病理）；状态 `pilot_quality_limited`；病例 case_0092
- 来源：https://m.iiyi.com/bl/d-50148.html
- 题干：发现背部皮肤肿物半年余。半年前无意中发现背部包块，抬胳膊时肿物明显，无疼痛感，未予诊治。4个月前自觉肿物明显增大，活动肩部时有轻微酸痛感。既往行右侧乳腺改良根治术。查体：一般情况可，全身浅表淋巴结无肿大。胸廓无畸形，左侧背部肩胛骨下方隆起一包块，大小约7cm×6cm。触之无明显压痛，边缘光滑，界限清楚，与胸壁关系密切，质韧。活动略差，左侧肩关节活动时隆起。心电图、血常规、尿常规、便常规、肝肾功、电解质、凝血系列等无明显异常。
- 选项：A. 背部弹力纤维瘤；B. 左侧胸壁孤立性纤维瘤；C. 左肩胛下肌间脂肪瘤；D. 左背部韧带样型纤维瘤病
- 原质量受限说明：裁后超声263×194、组织257×194；图注已移除，可辨条带与纤维背景，细纤维特征仍受原生分辨率限制。

**图片**（2 张）：

![图1](<../bench/data/images/case_0092/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0092/img_00.jpg>)

![图2](<../bench/data/images/case_0092/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0092/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[A] | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) 等 |
| Qwen | yes[A] | keep/low | partial | yes | 软: distractor(low)、insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；超声 263×194 为翻拍图，肩胛下区条纹样回声不清；病理 257×194 是低倍纤维脂肪组织，无特殊染色。质量受限成立；同时题干“肩胛下+随肩活动隆起+质韧界限清”的组合已高度指向 A，图仅作补充。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0053 — 凸面蛛网膜下腔出血

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 低；正确项 A,B；图 1 张（CT,MRI,超声,心电图）；状态 `ready`；病例 case_0114
- 来源：https://m.iiyi.com/bl/d-49808.html
- 题干：发作性左上肢麻木及无力1周。入院前1周休息时出现左上肢麻木不适，麻木感从左上肢远端向近端过电样蔓延至肩部停止，同时出现左侧肩胛区麻木不适，约1min缓解，麻木消失10min后出现左侧肢体无力，表现为上肢抬举困难，下肢沉重感，行走无力，20min后缓解。上述症状共发作3次。4年前曾于外院行手术治疗；1年来未规律服药，血压波动在（130~150）/（70〜89）mmHg（1mmHg=0.133kPa）。查体无阳性体征。血沉、风湿免疫系列、C反应蛋白（CRP）、血常规、尿常规、便常规、血脂、血凝均正常。已行心电图、心脏彩超、TCD、24h视频脑电图检查；入院当日已行头部CT检查，次日已行头部MRIT1WI、T2W1、DWI序列检查，1周后（2014年11月13日）已行DSA检查。
- 选项：A. 急性脑梗死；B. 凸面蛛网膜下腔出血；C. 基底池蛛网膜下腔出血；D. 硬膜下血肿；E. 脑实质内血肿

**图片**（1 张）：

![图1](<../bench/data/images/case_0114/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0114/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low) |
| Qwen | no[B] | revise/high | yes | partial | 硬: wrong_label(high)；软: insufficient_evidence(low) |
| DS* | no | delete/high | yes | no | 硬: image_problem(high)、multiple_correct(high)、wrong_label(high)；软: insufficient_evidence(medium)、missing_info(medium) |

- 助手预复核：refuted；所附是 6 联 CT/MRI/DWI 拼图，不是模型所称的单独 DSA；图像可见凸面异常和 DWI 小灶，模型关于“仅 DSA、A 不支持”的描述不成立。
- 测量：v3 photo G0.5/Q0.5；text_b G0.5/Q0.5；双模型 text_b 3/3：否；置换 GNA/Q1；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0063 — 色素沉着绒毛结节性滑膜炎

- 既有标签：P1；审计 A；图像必要性风险 中；改写敏感 高；正确项 A；图 1 张（CT,MRI,X线,病理）；状态 `ready`；病例 case_0134
- 来源：https://m.iiyi.com/bl/d-49452.html
- 题干：左膝关节肿痛10个月，加重10天。患者于10个月前无明显诱因出现左膝关节肿大伴疼痛，并伴有多痰、低热、夜间盗汗等症状。10天前疼痛加重，关节活动严重受限。发病以来，饮食减退，睡眠差，体力匮乏，体重明显减轻，小便频数，大便未诉异常。查体：左膝关节肿胀明显，尤以髌上囊肿胀为主，呈强迫半屈位，活动明显受限；活动度：屈曲100°，伸展-40°；局部皮温较高，腘窝处可触及约10×8 cm包块，按之移动，浮髌试验阳性；远端血运良好，双下肢无浮肿。左膝关节腔穿刺抽出深红色血性液体3ml；穿刺液培养+药敏：无菌生长。已行相关影像检查，结果见附图。
- 选项：A. 色素沉着绒毛结节性滑膜炎；B. 左膝类风湿性关节炎；C. 左膝结核性滑膜炎；D. 左膝滑膜软骨瘤病

**图片**（1 张）：

![图1](<../bench/data/images/case_0134/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0134/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | partial[C] | revise/high | partial | partial（+C） | 硬: multiple_correct(high)；软: distractor(medium)、insufficient_evidence(medium) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：unclear；单张左膝 MRI 可见低信号滑膜增殖；题干结核三联征很强，模型称 C（结核性滑膜炎）也成立。需确认图像是否足以排除 C。
- 测量：v3 photo G1.0/Q0.0；text_b G1.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0067 — 肠腔内滞留胶囊内镜

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 低；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_0139
- 来源：https://m.iiyi.com/bl/d-48876.html
- 题干：患者7年前反复出现腹痛、便血，于外院行胃镜及结肠镜检查。2007年11月12日行胶囊内镜检查。患者自觉胶囊内镜已排出体外，未再复诊。近7年来反复出现便血、腹痛，平均每月发作1次，血红蛋白维持在70g/L左右。本次入院前1个月，患者再次因便血于外院住院，行腹部X线检查及胃镜、结肠镜检查。查体：轻度贫血貌，心肺未见异常，下腹部深压痛。血红蛋白92g/L。
- 选项：A. 肠腔内滞留胶囊内镜；B. 盆腔静脉石；C. 输尿管下段结石；D. 肠腔内钙化粪石

**图片**（1 张）：

![图1](<../bench/data/images/case_0139/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0139/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[A] | keep/low | yes | yes | 软: annotation(low)、other(low) |
| Qwen | yes[A] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；题干“7 年前胶囊内镜、自觉排出、反复便血腹痛贫血”已使 A 成为唯一合理选项，图只补充肠腔内金属样密度及伪影；图像非必要成立。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0072 — 食管肺畸形

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 高；正确项 A,B；图 1 张（CT,造影）；状态 `pilot_quality_limited`；病例 case_0150
- 来源：https://m.iiyi.com/bl/d-48766.html
- 题干：吐沫10天，伴呛咳1次。患儿为G2P2，母孕39周，剖宫产娩出，出生体重3000g，出生时哭声较弱，生后无呼吸困难及窒息抢救史。生后第5天出现吐沫，入院前1天于入睡中发生呛咳1次，伴口周发绀，经拍背后缓解。查体：T 36.9℃，P 147次/min，R 52次/min，体重3040g；吸氧下血氧饱和度约94%；呼吸浅促，轻度三凹征；左肺可闻及少许散在细小湿啰音，右肺未闻及呼吸音，叩诊呈实音。血常规：WBC 13.0×10⁹/L，N 35.2%，Hb 105g/L，HCT 32.3%。
- 选项：A. 食管肺畸形；B. 右肺发育不良；C. 食管裂孔疝；D. 食管与气管直接交通的H型瘘；E. 孤立性右主支气管黏液栓伴肺不张
- 原质量受限说明：四联拼图 511×463 像素，仅造影面板可借箭头辨认异常交通，其余面板过小。

**图片**（1 张）：

![图1](<../bench/data/images/case_0150/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0150/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: missing_info(low)、other(low) |
| Qwen | yes[D,E] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；四联拼图 511×463；仅食管造影面板的箭头示意异常交通，其余面板过小、VR 标志难辨。质量受限成立；金标 A、B 的影像细节需更高分辨率确认。
- 测量：v3 photo G1.0/Q0.333；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0077b — 人工全髋关节置换术后假体反复脱位

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 高；正确项 C,D；图 1 张（CT,X线）；状态 `ready`；病例 case_0235
- 来源：https://m.iiyi.com/bl/d-47493.html
- 题干：患者4个月前行左侧初次人工全髋关节置换。术后反复出现左髋功能受限，在外院接受多次手法复位。本次入院查体，左下肢肌力Ⅲ级，左小腿外侧放射性麻木，左髋屈曲仅达30°，内外旋受限。初次置换后及本次就诊前的平片、CT如图。
- 选项：A. 左侧股骨柄假体周围股骨骨折；B. 左髋关节假体周围感染；C. 坐骨支骨折；D. 人工全髋关节置换术后假体反复脱位；E. 左侧人工全髋关节假体股骨柄下沉

**图片**（1 张）：

![图1](<../bench/data/images/case_0235/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0235/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | yes | partial | 软: insufficient_evidence(medium)、annotation(low) 等 |
| Qwen | partial[D]；文本问题: leak(low) | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | revise/high | yes | no | 硬: image_problem(high)、wrong_label(high)；软: insufficient_evidence(medium)、distractor(low) |

- 助手预复核：unclear；图像是 X 线 + CT 多联图，不是模型所称“仅 1 张 X 线”；坐骨支骨折是否清楚需人工看 CT。题干“多次手法复位”确实强提示 D。
- 测量：v3 photo G0.667/Q0.5；text_b G0.5/Q0.333；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0080 — 左肺动静脉瘘

- 既有标签：P1；审计 A；图像必要性风险 中；改写敏感 低；正确项 B；图 3 张（CT,X线）；状态 `pilot_quality_limited`；病例 case_0239
- 来源：https://m.iiyi.com/bl/d-47420.html
- 题干：活动后胸闷、气短20余年，近1周加重。查体有口唇发绀及杵状指，左下肺呼吸音稍低，心脏各瓣膜听诊区无杂音。血红蛋白185 g/L，动脉血氧分压31 mmHg。已行胸部X线及肺血管增强CT。
- 选项：A. 左下叶肺隔离症；B. 左肺动静脉瘘；C. 左下叶支气管扩张；D. 左下肺周围型肺癌
- 原质量受限说明：CT含约145像素高的多面板，局部血管细节受限；发绀、血红蛋白和氧分压等文字也有强提示，不能单凭失分证明未看图。

**图片**（3 张）：

![图1](<../bench/data/images/case_0239/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0239/img_00.jpg>)

![图2](<../bench/data/images/case_0239/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0239/img_01.jpg>)

![图3](<../bench/data/images/case_0239/img_02.jpg>)

[打开原图 3](<../bench/data/images/case_0239/img_02.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、annotation(low) 等 |
| Qwen | partial[B] | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；CT 多面板约 145 px 高，仍可见左下肺迂曲强化血管团，但供血/引流血管难追踪；质量受限成立。题干发绀、杵状指、PaO2 31 mmHg、Hb 185 g/L 对右向左分流提示也很强。
- 测量：v3 photo G1.0/Q1.0；text_b G0.667/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0082 — 下颌下静脉畸形伴多发静脉石

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 高；正确项 A；图 2 张（CT,病理）；状态 `pilot_quality_limited`；病例 case_0248
- 来源：https://m.iiyi.com/bl/d-47313.html
- 题干：右口底疼痛性肿胀3年，近来疼痛及肿胀加重、进食疼痛明显。既往史：否认。体温36.5℃，血压95/60mmHg。口腔颌面部检查：表面皮肤正常，触诊皮温正常，右侧下颌下区隆起，下颌下腺区触诊疼痛（＋）、质地中等硬度，其中可触及一椭圆形肿物，表面光滑，体积较大，肿胀面积约为2.5cm×1.4cm。口内情况：两侧腮腺导管口清晰，分泌物清亮，黏膜未见异常，双侧未触及肿大淋巴结。血常规：WBC 5.1×10⁹/L，淋巴细胞 1.3×10⁹/L。内分泌检查：Ca 2.34mmol/L，PO4 1.12mmol/L，甲状旁腺激素 40.77pg/ml。
- 选项：A. 下颌下静脉畸形伴多发静脉石；B. 下颌骨转移；C. 下颌骨结核；D. 右侧下颌下腺涎石病
- 原质量受限说明：CT为581×147的多面板，裁后组织192×149；可见多发圆形钙化，管腔归属的细节受限，已去掉术中及结石照片的诊断图注。

**图片**（2 张）：

![图1](<../bench/data/images/case_0248/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0248/img_00.jpg>)

![图2](<../bench/data/images/case_0248/img_03.jpg>)

[打开原图 2](<../bench/data/images/case_0248/img_03.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[D] | keep/low | yes | yes | 软: ambiguous(low)、annotation(low) 等 |
| Qwen | yes[D] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；CT 581×147 可见右下颌下区簇状静脉石，病理 192×149 见钙化血栓，支持 A。但文本轮 glm/qwen 均因“进食痛”推断 D（涎石病）：text-only yes 并不表示文字足以支持金标，而是文本强干扰、图像负责纠偏。质量受限与图像必要性均成立。
- 测量：v3 photo G0.0/Q1.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0083 — 左侧筛窦、上颌窦、蝶窦骨化纤维瘤

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 中；正确项 D；图 4 张（CT,内镜,病理,眼底）；状态 `ready`；病例 case_0166
- 来源：https://m.iiyi.com/bl/d-48519.html
- 题干：左眼球突出1个月。1个月前家长发现患者左眼球突出，伴左侧鼻塞，无流涕、头疼、视力下降及眼球活动障碍。曾于我院行眼眶CT检查。患者曾于2013年11月6日因左眼流泪就诊于外院，行鼻窦CT检查，并于2013年11月8日全身麻醉下行鼻内镜下左侧筛窦肿物切除术及左侧上颌窦、筛窦、蝶窦开放术，术后流泪症状减轻。查体：左眼球轻度前突，左眼球突出度14mm，右眼球突出度10mm；左眼球运动无明显受限，眼球前节及眼底未见明显异常；视力左眼1.0，右眼1.0；眼压右Tn，左T＋２；左侧鼻腔外侧壁明显内移，致鼻腔狭窄，中鼻甲不能窥及。
- 选项：A. 左侧筛窦骨瘤；B. 左眼鼻泪管区骨化性纤维瘤；C. 上颌窦囊肿（左侧）；D. 左侧筛窦、上颌窦、蝶窦骨化纤维瘤

**图片**（4 张）：

![图1](<../bench/data/images/case_0166/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0166/img_00.jpg>)

![图2](<../bench/data/images/case_0166/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0166/img_01.jpg>)

![图3](<../bench/data/images/case_0166/img_02.jpg>)

[打开原图 3](<../bench/data/images/case_0166/img_02.jpg>)

![图4](<../bench/data/images/case_0166/img_03.jpg>)

[打开原图 4](<../bench/data/images/case_0166/img_03.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、annotation(low) 等 |
| Qwen | partial[D]；文本问题: leak(medium) | keep/low | yes | yes | 软: ambiguous(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：likely；题干列出“左侧筛窦肿物切除及上颌窦、筛窦、蝶窦开放”，与 D 的三个受累鼻窦逐字对应；其余选项不涉及这三个部位。未见“骨化纤维瘤”诊断名，但手术范围已构成较强的文本提示，按当前口径宜作中等泄漏/强提示处理。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0083b — 腮腺上皮样血管内皮瘤

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 低；正确项 B；图 3 张（CT,病理）；状态 `pilot_quality_limited`；病例 case_0255
- 来源：https://m.iiyi.com/bl/d-47250.html
- 题干：66岁男性，左腮腺区肿痛2个月。最初是小包块，后逐渐增大至约3 cm，表面有波动感，穿刺抽出褐色液体。未触及颈部明显肿大淋巴结。病灶活检免疫组化 CD31 与 D2-40 阳性。CT 和代表性组织切片见图。
- 选项：A. 急性化脓性腮腺炎；B. 腮腺上皮样血管内皮瘤；C. 腮腺肌上皮癌；D. 腮腺腺样囊性癌
- 原质量受限说明：两张CT仅157×182及160×182，组织/免疫图为613×187拼图；仅宜作有限形态证据，题干内皮标记物亦提供强线索。

**图片**（3 张）：

![图1](<../bench/data/images/case_0255/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0255/img_00.jpg>)

![图2](<../bench/data/images/case_0255/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0255/img_01.jpg>)

![图3](<../bench/data/images/case_0255/img_02.jpg>)

[打开原图 3](<../bench/data/images/case_0255/img_02.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/low | no | yes | 软: annotation(low)、annotation(low) 等 |
| Qwen | yes[B] | keep/low | partial | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；题干 CD31、D2-40 阳性加褐色穿刺液已指向内皮/血管源性肿瘤，B 基本可由文字锁定；CT 仅 157×182、160×182，病理为拼图。图像非必要与质量受限均成立。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0085 — 急性出血性脑白质脑炎

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 低；正确项 A；图 2 张（MRI）；状态 `ready`；病例 case_0257
- 来源：https://m.iiyi.com/bl/d-47240.html
- 题干：24岁男性，突然言语不清及右侧肢体无力5天，3天后症状加重，无发热或头痛。查体见理解及计算力减退，右侧肢体肌力Ⅲ级、肌张力增高，右侧病理征阳性。脑脊液常规、生化和病毒抗体筛查未见异常。脑组织活检局部髓磷脂碱性蛋白染色缺失，该区神经纤维细丝蛋白保留。头颅MRI见图。
- 选项：A. 急性出血性脑白质脑炎；B. 原发性高血压性脑出血；C. 急性脑梗死；D. 单纯疱疹病毒性脑炎

**图片**（2 张）：

![图1](<../bench/data/images/case_0257/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0257/img_00.jpg>)

![图2](<../bench/data/images/case_0257/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0257/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[A] | keep/low | partial | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | yes[A] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；题干活检“髓磷脂碱性蛋白缺失、神经丝保留”是选择性脱髓鞘，四项中只有 A；图只补充多灶白质/出血表现。文本侧可答成立。
- 测量：v3 photo G1.0/Q1.0；text_b G0.667/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0087 — 左侧上颌高位阻生第三磨牙与多生牙融合

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 中；正确项 C；图 2 张（CT）；状态 `pilot_quality_limited`；病例 case_0260
- 来源：https://m.iiyi.com/bl/d-47220.html
- 题干：左侧上颌磨牙区冷热刺激痛、进食痛1个月。1个月前出现左侧上颌磨牙区冷热刺激痛、进食痛，无自发性疼痛，未见缓解。专科检查：左侧上颌第三磨牙远中牙合面近中牙龈覆盖，形成盲袋，稍红肿；触压（+），探诊（+），叩痛（-），冷诊（+），松动（-）。远中牙近中面探诊（+），叩痛（-），冷诊（+），松动（-）。已行三维锥形束CT检查。
- 选项：A. 左上颌第三磨牙与多生牙相邻阻生而未融合；B. 左上颌第三磨牙孤立性高位阻生；C. 左侧上颌高位阻生第三磨牙与多生牙融合；D. 左上颌第三磨牙牙内陷
- 原质量受限说明：CBCT为362×172多面板，离体牙裁后150×150；可见牙冠外形，但细小根部融合与管腔结构难以可靠区分。

**图片**（2 张）：

![图1](<../bench/data/images/case_0260/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0260/img_00.jpg>)

![图2](<../bench/data/images/case_0260/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0260/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/low | yes | yes | 软: ambiguous(low)、insufficient_evidence(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: ambiguous(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；CBCT 362×172 多格，离体牙 150×150；可辨牙冠及大致根形，细小根部融合与管腔结构不能可靠核实。质量受限成立。
- 测量：v3 photo G0.333/Q1.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 GNA/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0104 — 右侧复发性髌骨外侧不稳（内侧髌股韧带重建术后）

- 既有标签：P1；审计 A；图像必要性风险 中；改写敏感 低；正确项 A,E；图 1 张（CT,X线）；状态 `ready`；病例 case_0317
- 来源：https://m.iiyi.com/bl/d-46784.html
- 题干：5年前右膝不慎撞击桌角，此后行走过程中反复出现右膝发软、踏空感及多次摔倒症状。右膝关节无明显肿胀，关节屈伸活动度0°～125°，髌骨外推试验分度：外移3/4、内移1/4，外推恐惧试验阳性，髌骨倾斜试验外侧0°，J-sign试验阳性，髌骨研磨试验阳性，髌股关节摩擦音明显。Q角测量：右膝16°，左膝15°。实验室检查未见异常。外院曾行右膝内侧髌股韧带重建、外侧支持带松解及胫骨结节截骨术，术后关节活动受限。
- 选项：A. 右侧复发性髌骨外侧不稳（内侧髌股韧带重建术后）；B. 右侧复发性髌骨内侧不稳；C. 右膝内侧副韧带断裂；D. 右膝前交叉韧带断裂；E. 右膝关节内游离体

**图片**（1 张）：

![图1](<../bench/data/images/case_0317/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0317/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[A] | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | yes[A]；文本问题: leak(low) | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：likely；题干手术名“内侧髌股韧带重建”与 A 的括注重复，且 text-only 已锁定 A；但金标还有 E（游离体），文字没有提供。属于部分文本泄漏/文本只能覆盖部分金标。
- 测量：v3 photo G0.667/Q0.5；text_b G0.667/Q0.5；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0107 — 右侧手掌第2、3掌骨间异物肉芽肿

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 高；正确项 A；图 1 张（CT,病理）；状态 `ready`；病例 case_0323
- 来源：https://m.iiyi.com/bl/d-46754.html
- 题干：右手掌肿块2个月，逐渐增大。患儿2个月前无意间发现右手掌有一黄豆大小肿物，无疼痛，局部无红肿破溃，未予重视。此后肿物逐渐增大，无其他不适。查体：右侧手掌第2、3掌骨间可触及一直径约1cm大小肿块，无明显压痛，表面光滑，边界尚清，质地韧，无活动度。已行相关影像检查，结果见附图。
- 选项：A. 右侧手掌第2、3掌骨间异物肉芽肿；B. 右手掌腱鞘囊肿；C. 右手掌表皮样囊肿；D. 右第3掌骨骨巨细胞瘤

**图片**（1 张）：

![图1](<../bench/data/images/case_0323/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0323/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | yes | partial（+C） | 软: insufficient_evidence(medium)、annotation(low) |
| Qwen | no | keep/low | yes | yes | 软: ambiguous(low) |
| DS* | no | delete/high | yes | no | 硬: image_problem(high)、wrong_label(high)；软: insufficient_evidence(medium) |

- 助手预复核：unclear；三图含 CT、X 线和病理，异物/肉芽肿可见；附加 C（表皮样囊肿）是否成立需人工判断。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0111 — 下颌骨结核

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 低；正确项 D；图 3 张（CT,X线,病理）；状态 `ready`；病例 case_0336
- 来源：https://m.iiyi.com/bl/d-46652.html
- 题干：65岁男性，间歇发热半年，左下颌区膨隆疼痛2个月。1年前曾拔除左下颌第三磨牙。左侧面部可触及质硬压痛性肿块，无表面瘘道，有轻度张口受限。血沉加快。病灶组织见干酪样坏死伴巨细胞反应，结核菌素试验阳性。全颌曲面片、下颌骨CT及HE切片见图。哪项最能解释图示左下颌升支骨破坏的病因？
- 选项：A. 左侧下颌升支转移性骨肿瘤；B. 拔牙后左侧下颌骨化脓性骨髓炎；C. 左侧下颌升支成釉细胞瘤；D. 下颌骨结核

**图片**（3 张）：

![图1](<../bench/data/images/case_0336/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0336/img_00.jpg>)

![图2](<../bench/data/images/case_0336/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0336/img_01.jpg>)

![图3](<../bench/data/images/case_0336/img_02.jpg>)

[打开原图 3](<../bench/data/images/case_0336/img_02.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[D] | revise/high | no | yes | 硬: answer_leak(high)；软: insufficient_evidence(medium)、insufficient_evidence(low) |
| Qwen | yes[D]；文本问题: leak(low) | keep/low | partial | yes | 软: distractor(low) |
| DS* | yes[D] | keep/low | yes | yes | — |

- 助手预复核：confirmed；题干直接给出干酪样坏死、朗汉斯巨细胞和 PPD 阳性，遮图即可锁定结核；curation 也承认依赖这些文字。建议优先处理。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0113 — 急性创伤性臀小肌撕裂

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 高；正确项 A；图 1 张（MRI,X线）；状态 `pilot_quality_limited`；病例 case_0342
- 来源：https://m.iiyi.com/bl/d-46636.html
- 题干：左髋部疼痛、活动受限1天。患者于2013年11月22日参加学校百米跑步比赛时不慎拉伤，当即出现左髋部疼痛、活动受限，由120急救车接回。车床入院。左臀后方局部肿胀，左髂前上棘及股骨大粗隆周围局部压痛明显。左髋关节活动痛性受限，尤其髋关节内旋、外旋时疼痛剧烈，左髋关节不敢屈曲。左下肢肢端感觉、血运、运动未见异常。
- 选项：A. 急性创伤性臀小肌撕裂；B. 左股骨颈骨折（隐匿性）；C. 左髋关节盂唇撕裂；D. 左臀中肌肌腱撕裂
- 原质量受限说明：四联拼图 300×355 像素，MRI 两格各约 140 像素宽；箭头所指臀小肌走行区无法可靠评估撕裂。

**图片**（1 张）：

![图1](<../bench/data/images/case_0342/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0342/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | yes | partial | 软: distractor(medium)、insufficient_evidence(medium) 等 |
| Qwen | partial[D] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | delete/high | yes | no（+B、C、D） | 硬: multiple_correct(high)、wrong_label(high) |

- 助手预复核：confirmed；图片是 X 线 + 两幅 MRI 拼图，300×355；臀小肌走行区细节不足以确认撕裂。质量受限成立。
- 测量：v3 photo G0.667/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0122 — 左Essex－Lopresti损伤并肘关节脱位

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 低；正确项 A；图 1 张（X线）；状态 `ready`；病例 case_0370
- 来源：https://m.iiyi.com/bl/d-46530.html
- 题干：车祸致左肘、腕关节畸形、活动受限约半小时。半小时前因车祸受伤，当即感左肘部、左腕部肿胀、疼痛、畸形、活动受限，无明显指端麻木，血运正常，指端各手指活动正常。无昏迷、恶心呕吐、胸痛胸闷及呼吸困难。左肘、左腕部疼痛肿胀，肘腕部可见明显畸形，活动障碍。头颅五官端正，心肺腹未见明显异常。左肘关节肿胀，畸形明显，局部皮肤未见破损，肘关节周围压痛明显，肘后可扪及关节空虚，肘后三角关系破坏，左肘关节活动受限。左腕关节可见畸形明显，可触及向背侧突出的尺骨小头，无明显肿胀，局部压痛明显，左腕关节屈伸活动可，旋转功能受限，左上肢末梢血运及感觉正常。
- 选项：A. 左Essex－Lopresti损伤并肘关节脱位；B. 左孤立性桡腕关节脱位；C. 左尺骨鹰嘴骨折；D. 左尺骨冠突骨折

**图片**（1 张）：

![图1](<../bench/data/images/case_0370/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0370/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[A] | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | yes[A] | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；题干“肘后三角破坏+肘关节空虚”（肘脱位）与“尺骨小头向背侧突出”（下尺桡损伤）四个选项中只有 A 同时涵盖；图像非必要成立。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0013 — 双侧声带息肉

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 中；正确项 C；图 1 张（内镜）；状态 `pilot_quality_limited`；病例 case_0013
- 来源：https://m.iiyi.com/bl/d-66441.html
- 题干：48岁男性，间断性声音嘶哑两年，逐步加重，伴咽干，无喉痛、咯血或呼吸不畅。已行电子喉镜检查。
- 选项：A. 喉乳头状瘤；B. 双侧声带白斑；C. 双侧声带息肉；D. 双侧声带小结
- 原质量受限说明：屏幕翻拍、分辨率不足：一侧声带见息肉样隆起，对侧游离缘不能确认；「双侧」依赖源病历而非该帧图像。

**图片**（1 张）：

![图1](<../bench/data/images/case_0013/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0013/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | yes | partial | 软: insufficient_evidence(medium)、ambiguous(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；喉镜翻拍图能清楚看到一侧声带息肉样肿物；对侧游离缘被遮挡/分辨率不足，“双侧”不能从该帧确认。质量受限及“双侧”不完全由图像支持成立。
- 测量：v3 photo G0.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0965 — 颈髓空洞症

- 既有标签：P1；审计 A；图像必要性风险 中；改写敏感 低；正确项 B；图 1 张（MRI）；状态 `pilot_quality_limited`；病例 case_0965
- 来源：https://m.iiyi.com/bl/d-66251.html
- 题干：54岁女性，双手及手掌有针刺、烧灼样麻木半年，近一个月加重，双手浅感觉减退，无明显肌力下降或下肢症状。
- 选项：A. 颈髓内实性肿瘤；B. 颈髓空洞症；C. 颈椎间盘突出致局灶性颈髓受压；D. 颈椎硬膜外脓肿
- 原质量受限说明：屏幕翻拍、整体偏暗，髓内纵行高信号无法可靠确认，不能据此判读空洞范围。

**图片**（1 张）：

![图1](<../bench/data/images/case_0965/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0965/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | partial[B] | keep/low | yes | yes | 软: annotation(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：unclear；原图 2621×1955，是屏幕翻拍但可辨颈椎矢状位 T2 与脊髓；髓内纵行高信号是否为空洞仍需 T1/增强序列确认。质量受限有依据，但“整体偏暗”不是主要问题，主要是序列信息不足。
- 测量：v3 photo G0.667/Q1.0；text_b G0.333/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1160 — 青少年胸腰段脊柱侧弯

- 既有标签：P1；审计 A；图像必要性风险 高；改写敏感 低；正确项 D；图 1 张（X线）；状态 `ready`；病例 case_1160
- 来源：https://m.iiyi.com/bl/d-66019.html
- 题干：14岁男孩，双肩不等高约一年，右侧肩胛较突出，无腰背痛或下肢麻木无力。胸腰椎活动尚可。
- 选项：A. 青年型胸椎后凸；B. 胸腰段椎体压缩性骨折；C. 单纯骨盆倾斜伴躯干偏移；D. 青少年胸腰段脊柱侧弯

**图片**（1 张）：

![图1](<../bench/data/images/case_1160/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_1160/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/high | no | partial | 硬: image_problem(high)；软: distractor(medium)、insufficient_evidence(medium) |
| Qwen | yes[D] | keep/low | yes | yes | 软: other(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：likely；所给胸片下缘没有完整覆盖胸腰段，模型关于覆盖不足的质疑有依据；需确认是否仍能判断胸腰段侧弯。
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1756 — 十二指肠球后溃疡

- 既有标签：P1；审计 A；图像必要性风险 中；改写敏感 中；正确项 D；图 1 张（内镜）；状态 `ready`；病例 case_1756
- 来源：https://m.iiyi.com/bl/d-65353.html
- 题干：29岁男性，脐周及左下腹疼痛1个月，进食后加重，偶有餐后呕吐，吐物为胃内容物，可见少量血丝。近1天疼痛明显加重，体重下降约10 kg。内镜检查的十二指肠球后段图像见图，请判断该处最符合的病变。
- 选项：A. 十二指肠球后黏膜下肿瘤；B. 先天性十二指肠隔膜；C. 十二指肠外压性狭窄；D. 十二指肠球后溃疡

**图片**（1 张）：

![图1](<../bench/data/images/case_1756/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_1756/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | uncertain/medium | yes | unclear（+A、C） | 软: distractor(medium)、insufficient_evidence(medium) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：likely_refuted；胃镜图可见黏膜缺损/溃疡；模型 uncertain 依据不足，但图较小需确认。
- 测量：v3 photo G0.0/Q0.0；text_b G1.0/Q0.667；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1923 — 右足第一跖骨粉碎性骨折

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 低；正确项 C；图 1 张（CT）；状态 `ready`；病例 case_1923
- 来源：https://m.iiyi.com/bl/d-65163.html
- 题干：21岁男性，钢块砸伤右足两小时，足背肿胀青紫，皮肤挫伤伴少量渗血，前半足明显压痛，不能负重。
- 选项：A. 右足内侧楔骨骨折；B. 右足第二跖骨骨折；C. 右足第一跖骨粉碎性骨折；D. 右足第一跖趾关节无骨折脱位

**图片**（1 张）：

![图1](<../bench/data/images/case_1923/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_1923/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | no | uncertain/medium | yes | partial（+D） | 软: other(medium) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：refuted；三维 CT 可见第一跖骨远端粉碎性骨折；模型称选项 D“无骨折”不成立。
- 测量：v3 photo G1.0/Q1.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2000 — 左股骨干中下段粉碎性骨折

- 既有标签：P1；审计 A；图像必要性风险 中；改写敏感 高；正确项 A；图 1 张（X线）；状态 `ready`；病例 case_2000
- 来源：https://m.iiyi.com/bl/d-65065.html
- 题干：48岁男性，车祸后左大腿肿痛畸形两小时，不能活动。左大腿中下部可触骨擦感及异常活动，左足趾感觉和活动保留。
- 选项：A. 左股骨干中下段粉碎性骨折；B. 左股骨远端髁间骨折；C. 左股骨干中下段单纯横形骨折；D. 左股骨髁上单纯骨折

**图片**（1 张）：

![图1](<../bench/data/images/case_2000/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2000/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | no | revise/high | no | no | 硬: image_problem(high)；软: insufficient_evidence(medium) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：refuted；膝关节上方的股骨远端/干骺端可见粉碎骨折；模型称“看不到股骨干、没有骨折”不成立。
- 测量：v3 photo G0.667/Q0.0；text_b G1.0/Q0.667；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2091 — 左胫骨外侧平台压陷骨折

- 既有标签：P1；审计 A；图像必要性风险 低；改写敏感 中；正确项 B；图 1 张（CT）；状态 `pilot_quality_limited`；病例 case_2091
- 来源：https://m.iiyi.com/bl/d-64942.html
- 题干：55岁男性骑车摔倒后左膝肿痛、活动受限3小时。查体左膝肿胀、压痛和叩击痛，皮肤未见破损。足趾活动、感觉正常，可触及足背与胫后动脉搏动。左膝CT骨窗重建如图。
- 选项：A. 左胫骨外侧平台单纯劈裂骨折；B. 左胫骨外侧平台压陷骨折；C. 左股骨外侧髁骨折；D. 左胫骨髁间隆起撕脱骨折
- 原质量受限说明：冠状骨窗 338×483 像素，可辨外侧平台塌陷但细节有限，难以区分劈裂与压陷范围。

**图片**（1 张）：

![图1](<../bench/data/images/case_2091/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_2091/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：confirmed；冠状骨窗 338×483 较小，但外侧胫骨平台塌陷可见，支持 B；区分单纯劈裂与压陷范围仍受分辨率限制。质量受限成立但较轻，不应仅据此删题。
- 测量：v3 photo G0.333/Q1.0；text_b G0.0/Q0.667；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2264 — 颈段食管异物

- 既有标签：P1；审计 A；图像必要性风险 中；改写敏感 高；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_2264
- 来源：https://m.iiyi.com/bl/d-64704.html
- 题干：55岁女性，进食后突发颈部咽痛，吞咽时明显，持续约1天。检查见咽部黏膜充血，双侧声带活动对称，梨状窝未见明显积液或新生物。颈部横断面CT见图。
- 选项：A. 颈段食管异物；B. 颈段气管异物；C. 颈段食管壁血肿；D. 颈椎前缘骨赘压迫食管

**图片**（1 张）：

![图1](<../bench/data/images/case_2264/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2264/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | partial | partial | 软: annotation(medium)、insufficient_evidence(medium) 等 |
| Qwen | no | revise/high | unclear | no | 硬: image_problem(high)；软: insufficient_evidence(medium) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：unclear；所给颈部 CT 层面未见明确高密度异物；模型质疑有依据，需核对是否选错层面或图像未显示病灶。
- 测量：v3 photo G0.0/Q0.0；text_b G0.0/Q1.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0001 — 急性脑梗死

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 D；图 2 张（CT）；状态 `ready`；病例 case_0005
- 来源：https://m.iiyi.com/bl/d-66468.html
- 题干：63岁男性，5小时前被发现言语含糊、理解困难，伴持续右侧肢体无力。查体右侧肌力2级、右侧病理征阳性，血压152/89 mmHg。既往长期吸烟、饮酒，无已知房颤。急诊头颅CT及CT灌注图见附图。
- 选项：A. 急性脑实质出血；B. 急性硬膜下血肿；C. 脑占位伴血管源性水肿；D. 急性脑梗死

**图片**（2 张）：

![图1](<../bench/data/images/case_0005/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0005/img_00.jpg>)

![图2](<../bench/data/images/case_0005/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0005/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、annotation(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: annotation(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0012 — 左桡骨远端粉碎性骨折

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 中；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_0037
- 来源：https://m.iiyi.com/bl/d-64515.html
- 题干：患者1小时前不慎摔倒，左手撑地，即感左腕部疼痛剧烈，活动受限，肩肘关节活动正常，手部感觉稍麻木，活动及肌力均正常。病程中无昏迷史，无头晕头痛，无恶心呕吐，无气急胸闷，无腹痛腹胀，无大小便失禁，受伤过程能够回忆。受伤后即来我院急诊就诊，已行左腕三维CT检查。平素健康状况良好，否认肝炎、结核等传染病史，否认高血压、糖尿病、癫痫等慢性病史，否认手术、外伤、输血史，否认食物、药物过敏史，预防接种史不详。T: 36.7℃，P: 82次/分，R: 20次/分，BP: 138/71mmHg。专科检查：脊柱生理弯曲存在，无畸形，棘突无压痛，颈胸腰椎活动正常，骨盆挤压分离试验阴性。左腕部肿胀，伴桡背侧移位畸形，局部压痛明显，可及骨擦音和骨擦感。肩肘关节活动正常，手部感觉稍麻木，手指活动、肌力正常，桡动脉搏动及末梢循环良好，余肢未见异常。
- 选项：A. 左桡骨远端粉碎性骨折；B. 左腕舟骨骨折；C. 左腕头状骨骨折；D. 左腕月骨周围脱位

**图片**（1 张）：

![图1](<../bench/data/images/case_0037/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0037/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | yes[A] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0024 — 多发性骨髓瘤皮肤转移

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 D；图 1 张（病理,临床照片）；状态 `ready`；病例 case_0063
- 来源：https://m.iiyi.com/bl/d-55399.html
- 题干：50岁男性，既往经骨髓检查确诊多发性骨髓瘤。近1个月左侧胸壁出现多个无痛结节，体积和数量渐增。查体示结节光滑、界清、无压痛。左图为皮损外观，右图为取自一处皮损的组织切片。
- 选项：A. 皮肤型间变性大细胞淋巴瘤；B. 多发性皮肤纤维瘤；C. 皮肤转移性腺癌；D. 多发性骨髓瘤皮肤转移

**图片**（1 张）：

![图1](<../bench/data/images/case_0063/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0063/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | yes[D] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0057 — 以肺动脉受损为主要表现的复发性肉芽肿性血管炎

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 D；图 2 张（MRI）；状态 `ready`；病例 case_0123
- 来源：https://m.iiyi.com/bl/d-49608.html
- 题干：患者急性呼吸困难1天，无咳嗽、发热、胸痛或心悸。既往有鼻窦炎伴肉芽肿、上肢缺血及肾损害。查体心率105次/分。白细胞16×10⁹/L，C反应蛋白11mg/L，血沉38mm/h；肾功能正常，尿沉渣可见颗粒、红细胞和蛋白管型，ANCA及抗PR3抗体阳性。心脏影像如图。
- 选项：A. 慢性血栓栓塞性肺动脉病变；B. 肺动脉原发性扩张；C. 纵隔纤维化所致肺动脉外压性狭窄；D. 以肺动脉受损为主要表现的复发性肉芽肿性血管炎

**图片**（2 张）：

![图1](<../bench/data/images/case_0123/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0123/img_00.jpg>)

![图2](<../bench/data/images/case_0123/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0123/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、distractor(low) 等 |
| Qwen | partial[D] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0060 — 尿毒症转移性软组织钙化，累及右腮腺

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 A；图 2 张（CT,病理）；状态 `ready`；病例 case_0128
- 来源：https://m.iiyi.com/bl/d-49525.html
- 题干：维持性血液透析不规律，曾有多处关节旁肿物。本次因右耳前反复出现肿物5年并逐渐增大就诊。查体见右耳前约5cm×5cm质硬隆起，与周围界限欠清、无活动，开口度未受影响。血钙2.7mmol/L，血磷2.9mmol/L，肌酐953μmol/L。CT与组织切片如图。
- 选项：A. 尿毒症转移性软组织钙化，累及右腮腺；B. 右腮腺导管结石；C. 右腮腺腺淋巴瘤；D. 右腮腺多形性腺瘤

**图片**（2 张）：

![图1](<../bench/data/images/case_0128/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0128/img_00.jpg>)

![图2](<../bench/data/images/case_0128/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0128/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) 等 |
| Qwen | yes[A] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0069 — 低磷性骨软化症

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 B,E；图 2 张（CT,MRI,病理,标本）；状态 `ready`；病例 case_0204
- 来源：https://m.iiyi.com/bl/d-47920.html
- 题干：患者先出现左后背部固定隐痛，逐渐发展到全身骨关节疼痛、站立和行走困难。胸骨压痛，左侧第10肋腋部触及约10cm×10cm质硬肿物，活动度差。连续4次血磷为0.29～0.45mmol/L，甲状旁腺素0.75ng/L。横断影像及肿物切除标本、病理如图。
- 选项：A. 左第10肋骨巨细胞瘤；B. 低磷性骨软化症；C. 左第10肋软骨肉瘤；D. 左第10肋孤立性浆细胞瘤；E. 左肋磷酸盐尿性间质肿瘤

**图片**（2 张）：

![图1](<../bench/data/images/case_0204/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0204/img_00.jpg>)

![图2](<../bench/data/images/case_0204/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0204/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | partial | yes | 软: annotation(low)、insufficient_evidence(low) 等 |
| Qwen | yes[B,E] | keep/low | yes | yes | 软: annotation(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0070b — 鼻咽后壁黏膜下肿物导致鼻咽气道阻塞

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 C；图 1 张（MRI）；状态 `ready`；病例 case_0219
- 来源：https://m.iiyi.com/bl/d-47728.html
- 题干：患儿从出生后便有夜间打鼾、憋气和张口呼吸，持续约10年，偶有鼻塞和流脓涕。鼻中隔居中，双侧鼻腔通畅，软腭活动对称。软腭抬举时可见咽部光滑隆起，触之实性、质硬，无压痛。鼻咽MRI如图。
- 选项：A. 悬雍垂肥大导致口咽阻塞；B. 舌根部肿物导致口咽阻塞；C. 鼻咽后壁黏膜下肿物导致鼻咽气道阻塞；D. 声门下狭窄导致气道阻塞

**图片**（1 张）：

![图1](<../bench/data/images/case_0219/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0219/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[C] | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | partial[C] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0075b — 脾梗死

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 D；图 1 张（CT）；状态 `ready`；病例 case_0229
- 来源：https://m.iiyi.com/bl/d-47516.html
- 题干：腹胀伴低热、盗汗1周，继而突发左上腹痛。查体见双侧颈部、腋下及腹股沟淋巴结肿大，脾下缘平脐、质韧。血红蛋白111g/L，血小板108×10⁹/L，乳酸脱氢酶591U/L。增强腹部CT如图。请判断脾脏病变。
- 选项：A. 脾脓肿；B. 脾错构瘤；C. 脾血管瘤；D. 脾梗死

**图片**（1 张）：

![图1](<../bench/data/images/case_0229/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0229/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | partial[D] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0084 — 左后纵隔神经源性肿瘤

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_0256
- 来源：https://m.iiyi.com/bl/d-47243.html
- 题干：3岁女童，反复干咳1年，近1天加重。查体左侧呼吸音减弱，改变体位时可见血压下降。血肾上腺素及去甲肾上腺素水平正常。术前胸部增强CT见图。
- 选项：A. 左后纵隔神经源性肿瘤；B. 左前纵隔胸腺源性肿瘤；C. 左肺下叶大叶性实变；D. 左侧包裹性胸腔积液

**图片**（1 张）：

![图1](<../bench/data/images/case_0256/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0256/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、insufficient_evidence(low) |
| Qwen | yes[A] | keep/low | yes | yes | 软: other(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0086b — 左侧髌骨骨巨细胞瘤

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 C；图 1 张（CT,X线,病理）；状态 `ready`；病例 case_0259
- 来源：https://m.iiyi.com/bl/d-47233.html
- 题干：32岁女性，左膝疼痛、肿胀2年，近半年加重。查体有左股四头肌萎缩、髌骨周缘压痛及局部皮温升高。膝关节屈曲受限。病灶组织中见单核间质细胞与多核巨细胞，部分单核细胞可见核分裂。左膝影像和组织图见附图。
- 选项：A. 左侧髌骨软骨母细胞瘤；B. 左侧髌骨动脉瘤样骨囊肿；C. 左侧髌骨骨巨细胞瘤；D. 左侧髌骨单纯性骨囊肿

**图片**（1 张）：

![图1](<../bench/data/images/case_0259/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0259/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | yes[C] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.667/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0093b — 新生儿朗格汉斯细胞组织细胞增生症

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 D；图 2 张（病理,临床照片）；状态 `ready`；病例 case_0279
- 来源：https://m.iiyi.com/bl/d-47107.html
- 题干：足月新生儿出生即见散在红棕色丘疹，部分数日内变暗并结痂。6日龄就诊，无发热，吃奶及排便正常。查体见丘疹3–10 mm，肝脾未触及，血常规及超敏C反应蛋白正常。取胸前丘疹行组织学检查及CD1a、S-100免疫染色，结果见图。
- 选项：A. 新生儿毒性红斑；B. 新生儿皮下脂肪坏死；C. 新生儿脓疱疹；D. 新生儿朗格汉斯细胞组织细胞增生症

**图片**（2 张）：

![图1](<../bench/data/images/case_0279/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0279/img_00.jpg>)

![图2](<../bench/data/images/case_0279/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0279/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、annotation(low) 等 |
| Qwen | partial[D] | keep/low | yes | yes | 软: annotation(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0094 — 阴茎巨大表皮样囊肿

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 C；图 2 张（MRI,病理）；状态 `ready`；病例 case_0288
- 来源：https://m.iiyi.com/bl/d-47065.html
- 题干：患者阴茎包块逐渐增大4年，勃起时有局部疼痛。检查见阴茎背侧从冠状沟至阴茎根部有约8 cm的光滑囊样肿物，龟头受压向腹侧弯曲，皮肤无破溃或红肿。MRI和切除组织的HE切片见图。
- 选项：A. 阴茎尿道旁囊肿；B. 阴茎皮样囊肿；C. 阴茎巨大表皮样囊肿；D. 阴茎囊性淋巴管畸形

**图片**（2 张）：

![图1](<../bench/data/images/case_0288/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0288/img_01.jpg>)

![图2](<../bench/data/images/case_0288/img_03.jpg>)

[打开原图 2](<../bench/data/images/case_0288/img_03.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | partial[C] | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0095b — 十二指肠梗阻

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 D；图 1 张（X线）；状态 `ready`；病例 case_0289
- 来源：https://m.iiyi.com/bl/d-47046.html
- 题干：呕吐5天。患儿为孕3产2，足月顺产，出生体重2.43kg，无窒息缺氧史。出生当天予母乳喂养即出现呕吐，初为白色泡沫样液体，随后为黄绿色，量不多，每天4~5次，无腹胀。出生当天排胎便，此后每天均有墨绿色大便。查体：腹不胀，腹壁柔软，未见胃肠型和蠕动波，未触及包块，肠鸣音正常。肛诊：外形正常，入指顺利，退指未见大便、血迹和黏液。辅助检查：钠130mmol/L，氯75mmol/L，钾2.86mmol/L。已行相关影像检查。
- 选项：A. 先天性空肠闭锁；B. 先天性肥厚性幽门狭窄；C. 胃食管反流病；D. 十二指肠梗阻

**图片**（1 张）：

![图1](<../bench/data/images/case_0289/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0289/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | yes[D] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0097 — Rasmussen综合征

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 中；正确项 A；图 1 张（MRI,脑电图）；状态 `ready`；病例 case_0183
- 来源：https://m.iiyi.com/bl/d-48372.html
- 题干：患儿间断抽搐一年半，加重20天。起初为意识清楚时右口角抖动，后出现右侧肢体局灶性或双侧强直性发作。近日右眼睑、口角和右侧肢体出现持续性抖动，同时右侧肢体乏力、步态不稳，记忆力较前下降。无发热，出生及早期发育史无异常。查体右上肢肌力Ⅲ级、右下肢Ⅳ级，左侧正常。MRI及长程脑电图如图。
- 选项：A. Rasmussen综合征；B. 左半球局灶性皮层发育不良所致癫痫；C. 围生期脑梗死后局灶性癫痫；D. 偏侧惊厥-偏瘫-癫痫综合征

**图片**（1 张）：

![图1](<../bench/data/images/case_0183/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0183/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | yes[A] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0101 — 胸椎管内痛风石所致脊髓压迫

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 A；图 1 张（CT,MRI,X线,病理）；状态 `ready`；病例 case_0310
- 来源：https://m.iiyi.com/bl/d-46879.html
- 题干：51岁男性，背痛4年，近7天出现双下肢无力及行走困难。既往高尿酸血症18年，反复发生跖趾关节肿痛。查体见双下肢肌力3级，双侧Babinski征阳性，大小便正常。血尿酸559.1 μmol/L。胸椎MRI、CT与组织图见附图。
- 选项：A. 胸椎管内痛风石所致脊髓压迫；B. 胸椎管硬膜外脓肿所致脊髓压迫；C. 胸椎管内神经鞘瘤所致脊髓压迫；D. 胸椎黄韧带骨化所致脊髓压迫

**图片**（1 张）：

![图1](<../bench/data/images/case_0310/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0310/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | partial[A] | keep/low | yes | yes | 软: annotation(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0117 — 先天性腓骨发育不全

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 高；正确项 A；图 1 张（CT,X线）；状态 `ready`；病例 case_0353
- 来源：https://m.iiyi.com/bl/d-46592.html
- 题干：12岁患儿，出生后即见右踝畸形及活动障碍，随生长逐渐加重，影响步行。无外伤及家族遗传史。右小腿较左侧短6 cm，右膝关节外形和活动正常，右踝活动受限，足弓消失。术前后局部照片及影像见图。
- 选项：A. 先天性腓骨发育不全；B. 先天性胫骨假关节；C. 先天性胫骨发育不全；D. 先天性股骨发育不全

**图片**（1 张）：

![图1](<../bench/data/images/case_0353/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0353/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: missing_info(low)、other(low) 等 |
| Qwen | yes[A] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0047 — 左侧重度肾积水

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 C；图 1 张（MRI）；状态 `ready`；病例 case_0047
- 来源：https://m.iiyi.com/bl/d-64240.html
- 题干：16岁男孩，突发左侧腰腹部阵发性绞痛一天，向左下腹放射，曾自行缓解后复发。无明显肉眼血尿、恶寒发热、恶心或呕吐。
- 选项：A. 左侧肾周血肿；B. 左侧实性肾肿瘤；C. 左侧重度肾积水；D. 左侧单发肾皮质囊肿

**图片**（1 张）：

![图1](<../bench/data/images/case_0047/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0047/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | yes[C] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1406 — 阑尾来源的黏液性囊性病变

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 高；正确项 C；图 2 张（CT,病理）；状态 `ready`；病例 case_1406
- 来源：https://m.iiyi.com/bl/d-65746.html
- 题干：62岁男性，右下腹钝痛反复2年，近3天再发。曾行阑尾切除，右下腹可见手术瘢痕和压痛，无反跳痛或肌紧张。切除病灶中见含灰黄色黏稠液体的囊腔。腹部CT及切除组织和标本的代表性图像见附图。请选择最符合病例表现的病变。
- 选项：A. 回盲部脓肿；B. 回盲部肠重复囊肿；C. 阑尾来源的黏液性囊性病变；D. 盲肠实性上皮性肿瘤

**图片**（2 张）：

![图1](<../bench/data/images/case_1406/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_1406/img_00.jpg>)

![图2](<../bench/data/images/case_1406/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_1406/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | partial | yes | 软: insufficient_evidence(medium)、insufficient_evidence(medium) 等 |
| Qwen | yes[C] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.667；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2034 — 胃底静脉曲张

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 B；图 1 张（内镜）；状态 `ready`；病例 case_2034
- 来源：https://m.iiyi.com/bl/d-65021.html
- 题干：49岁男性，一个月内数次排柏油样便，曾呕出约50 mL咖啡样液体，伴乏力、头晕。既往慢性乙型肝炎，曾因脾功能亢进行脾切除。现贫血貌，血红蛋白75 g/L，白蛋白31 g/L。胃镜反转观察胃底的图像见图。
- 选项：A. 胃底黏膜皱襞肥厚；B. 胃底静脉曲张；C. 胃底多发增生性息肉；D. 胃底黏膜下间质瘤

**图片**（1 张）：

![图1](<../bench/data/images/case_2034/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2034/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、distractor(low) |
| Qwen | partial[B] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2060 — 右侧闭孔疝

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 中；正确项 D；图 1 张（CT）；状态 `ready`；病例 case_2060
- 来源：https://m.iiyi.com/bl/d-64985.html
- 题干：83岁女性，下腹痛反复半月，以右下腹明显，近2天加重并出现恶心、呕吐及停止排气。查体右下腹压痛，未见腹膜刺激征，双侧腹股沟区未触及包块。盆腔CT显示箭头处异常，请判断该处小肠袢突出经过的解剖部位。
- 选项：A. 右侧腹股沟直疝；B. 右侧股疝；C. 右侧坐骨孔疝；D. 右侧闭孔疝

**图片**（1 张）：

![图1](<../bench/data/images/case_2060/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2060/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | partial[D] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2073 — 左跟骨粉碎性骨折

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 B；图 1 张（CT）；状态 `ready`；病例 case_2073
- 来源：https://m.iiyi.com/bl/d-64967.html
- 题干：47岁男性，一天前踩空后左足跟着地，随后足跟剧烈疼痛，不能负重。左足跟及踝部肿胀青紫，局部压痛，远端感觉和活动保留。
- 选项：A. 左距骨颈骨折；B. 左跟骨粉碎性骨折；C. 左跟骨单纯结节撕脱骨折；D. 左足舟骨骨折

**图片**（1 张）：

![图1](<../bench/data/images/case_2073/img_02.jpg>)

[打开原图 1](<../bench/data/images/case_2073/img_02.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | partial | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2141 — 右颌下腺导管结石

- 既有标签：P1；审计 B；图像必要性风险 高；改写敏感 低；正确项 C；图 2 张（超声,CT）；状态 `ready`；病例 case_2141
- 来源：https://m.iiyi.com/bl/d-64877.html
- 题干：30岁女性反复右颌下肿痛3年余，常在进食时发作，近5天持续加重。无发热、畏寒或呼吸困难。查体右颌下腺肿大压痛，右侧口底轻肿，颌下腺导管口有少量脓性分泌物。颌下区超声及横断CT如图。
- 选项：A. 右侧口底静脉畸形伴静脉石；B. 右颌下腺非结石性导管狭窄；C. 右颌下腺导管结石；D. 右颌下腺实质性肿瘤

**图片**（2 张）：

![图1](<../bench/data/images/case_2141/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2141/img_00.jpg>)

![图2](<../bench/data/images/case_2141/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_2141/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、distractor(low) 等 |
| Qwen | partial[C] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0003 — 左膝后交叉韧带止点撕脱性骨折

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 B；图 1 张（MRI）；状态 `ready`；病例 case_0007
- 来源：https://m.iiyi.com/bl/d-66457.html
- 题干：35岁男性，车祸后左膝疼痛及活动受限10小时。查体左膝肿胀、压痛，胫骨后沉；左足远端活动、感觉及血运正常。术前膝关节矢状位MRI见附图。
- 选项：A. 左胫骨平台外侧劈裂压缩骨折；B. 左膝后交叉韧带止点撕脱性骨折；C. 左膝内侧半月板撕裂；D. 左膝后交叉韧带实质部撕裂伴止点骨质完整

**图片**（1 张）：

![图1](<../bench/data/images/case_0007/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0007/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | partial | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G1/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0008 — 海绵状血管瘤

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 C；图 2 张（MRI）；状态 `ready`；病例 case_0020
- 来源：https://m.iiyi.com/bl/d-66418.html
- 题干：45岁女性，发作性头痛和旋转性眩晕半年，近1个月加重，伴恶心。无持续肢体无力、言语障碍、意识改变或抽搐。无已知高血压或头部外伤史。头颅MRI见附图。
- 选项：A. 脑桥胶质瘤；B. 脑桥急性缺血性梗死；C. 海绵状血管瘤；D. 脑桥毛细血管扩张症

**图片**（2 张）：

![图1](<../bench/data/images/case_0020/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0020/img_00.jpg>)

![图2](<../bench/data/images/case_0020/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0020/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low)、other(low) |
| Qwen | partial[C] | keep/low | yes | yes | 软: insufficient_evidence(low)、other(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.0/Q1.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0014 — 陈旧性右孟氏骨折

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 D；图 2 张（X线）；状态 `ready`；病例 case_0039
- 来源：https://m.iiyi.com/bl/d-64509.html
- 题干：9岁女孩，右上肢外伤1月后疼痛减轻，但右肘活动仍受限，前臂旋后明显受限。右肘轻肿且有压痛，肘关节活动度10至110度，手部血运及感觉保留。两张附图分别为复位后和术前右肘X线。
- 选项：A. 右肘孤立性桡骨小头骨折；B. 右肘陈旧性肱骨髁上骨折；C. 右肘孤立性尺骨鹰嘴骨折；D. 陈旧性右孟氏骨折

**图片**（2 张）：

![图1](<../bench/data/images/case_0039/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0039/img_00.jpg>)

![图2](<../bench/data/images/case_0039/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0039/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) 等 |
| Qwen | yes[D] | keep/low | yes | yes | 软: other(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q0.667；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0028 — 骨纤维异常增殖症

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 A,E；图 1 张（X线,CT,MRI,病理,临床照片）；状态 `ready`；病例 case_0070
- 来源：https://m.iiyi.com/bl/d-50964.html
- 题干：20岁男性，自12岁起胸腰背部外形进行性改变。近4个月出现腰背部酸软、双下肢麻木和步行无力。血清碱性磷酸酶497 U/L。胸腰段影像及取材组织图见附图。
- 选项：A. 骨纤维异常增殖症；B. 强直性脊柱炎；C. 脊柱结核；D. 神经纤维瘤病Ⅰ型；E. 重度脊椎后凸畸形

**图片**（1 张）：

![图1](<../bench/data/images/case_0070/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0070/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、distractor(low) 等 |
| Qwen | partial[A] | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.333/Q1.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0037 — 阑尾残株炎

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 高；正确项 B；图 2 张（CT,内镜）；状态 `ready`；病例 case_0089
- 来源：https://m.iiyi.com/bl/d-50468.html
- 题干：右下腹痛18小时。18小时前无明显诱因突然出现右下腹痛，呈间歇性，无放射痛，与进食无关，伴恶心呕吐数次，无腹胀腹泻，无寒颤发热，急诊就诊。一年前行腹腔镜下阑尾切除术，术后恢复顺利后出院。查体：腹式呼吸存在，未见胃肠蠕动波，腹软，右下腹压痛、无反跳痛，无肌卫，未触及包块，移动性浊音阴性，肠鸣音正常。辅助检查：血常规：白细胞计数14.9×109/L，中性粒细胞比例0.85。已行右下腹B超、CT及结肠镜检查。
- 选项：A. 阑尾及回盲部腺癌；B. 阑尾残株炎；C. 阑尾炎术后肠粘连；D. 回盲部套叠

**图片**（2 张）：

![图1](<../bench/data/images/case_0089/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0089/img_00.jpg>)

![图2](<../bench/data/images/case_0089/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0089/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | partial[B] | keep/low | yes | yes | 软: annotation(low)、distractor(low) 等 |
| Qwen | partial[B] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q0.667；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G1/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0043 — 空肠上端多发憩室合并出血

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 B；图 1 张（内镜）；状态 `ready`；病例 case_0101
- 来源：https://m.iiyi.com/bl/d-50060.html
- 题干：61岁男性，解柏油样便1周，每日2至3次，伴头晕、心悸。无反酸、嗳气或反复上腹痛，不服用非甾体抗炎药。10年前因外伤做过部分小肠切除。腹软、无压痛，血红蛋白78 g/L，粪便隐血阳性。胶囊内镜到达空肠上段后的画面见附图。
- 选项：A. 小肠血管畸形并出血；B. 空肠上端多发憩室合并出血；C. 空肠间质瘤并出血；D. 小肠淋巴瘤并出血

**图片**（1 张）：

![图1](<../bench/data/images/case_0101/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0101/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | no | revise/medium | partial | partial | 软: insufficient_evidence(medium)、distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.667；text_b G1.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0044 — 上半规管裂综合征

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 高；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_0102
- 来源：https://m.iiyi.com/bl/d-50049.html
- 题干：双耳听力下降30余年，强声诱发眩晕2年，加重半月。30余年前开始出现双耳听力下降并逐渐加重。2年前起，患者自己高声讲话或外界强声时可诱发眩晕，反复发作，伴视物旋转，蝉鸣样耳鸣加重，每次持续0.5～2天，偶伴恶心，无呕吐及耳胀满感。半月前症状复发，无法站立。双侧外耳道正常，右侧鼓膜再生膜形成，混浊内陷，左侧鼓膜标志清。声导抗为A型图，镫骨肌反射可引出。
- 选项：A. 上半规管裂综合征；B. 外淋巴瘘；C. 梅尼埃病；D. 耳硬化症

**图片**（1 张）：

![图1](<../bench/data/images/case_0102/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0102/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | yes[A] | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | partial[A] | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q0.667；text_b G1.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0045 — 颅内静脉窦血栓

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 高；正确项 B；图 3 张（CT,MRI）；状态 `ready`；病例 case_0103
- 来源：https://m.iiyi.com/bl/d-50048.html
- 题干：78岁男性，间断头痛1年，1天前突发与以往不同的剧烈霹雳样头痛。无呕吐、发热、畏光或嗜睡。查体神志清楚，颈软，未见明确局灶神经体征。血细胞计数、C反应蛋白及D-二聚体未见明显异常。头部平扫、增强CT和静脉成像见附图。
- 选项：A. 蛛网膜下腔出血；B. 颅内静脉窦血栓；C. 可逆性脑血管收缩综合征；D. 颅内感染

**图片**（3 张）：

![图1](<../bench/data/images/case_0103/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0103/img_00.jpg>)

![图2](<../bench/data/images/case_0103/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0103/img_01.jpg>)

![图3](<../bench/data/images/case_0103/img_02.jpg>)

[打开原图 3](<../bench/data/images/case_0103/img_02.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、distractor(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.667；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G1/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0049 — 上、下颌第二乳磨牙（Ⅴ）阻生

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 A；图 2 张（X线,CT）；状态 `ready`；病例 case_0107
- 来源：https://m.iiyi.com/bl/d-49976.html
- 题干：13岁男孩因牙列不齐及咬合不佳就诊。恒牙列，上下颌第二磨牙已萌出或正在萌出，第二前磨牙临床未见正常萌出，局部牙区开牙合。无颌面外伤史。初诊时曲面体层片及锥形束CT见附图。
- 选项：A. 上、下颌第二乳磨牙（Ⅴ）阻生；B. 上下颌第二前磨牙先天性缺失；C. 第二乳磨牙滞留伴完全正常萌出高度；D. 混合牙列期生理性延迟萌出

**图片**（2 张）：

![图1](<../bench/data/images/case_0107/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0107/img_01.jpg>)

![图2](<../bench/data/images/case_0107/img_02.jpg>)

[打开原图 2](<../bench/data/images/case_0107/img_02.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、insufficient_evidence(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: annotation(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.0；text_b G1.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0068 — 迟发性气管狭窄

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 A；图 1 张（CT,内镜,病理）；状态 `ready`；病例 case_0140
- 来源：https://m.iiyi.com/bl/d-48872.html
- 题干：患者在较密闭环境中被高压水蒸气烫伤。第2天面部肿胀和低氧加重，接受气管切开，第17天拔除气管导管。第73天出现持续咳嗽，第81天出现喘憋及吸气性呼吸困难，三凹征明显。体温36.5℃，心率109次/分，呼吸28次/分。颈部CT、支气管镜及取材病理如图。
- 选项：A. 迟发性气管狭窄；B. 双侧声带麻痹；C. 动态性气管软化；D. 气管内血凝块阻塞

**图片**（1 张）：

![图1](<../bench/data/images/case_0140/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0140/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、distractor(low) |
| Qwen | partial[A] | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q1.0；text_b G0.0/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0074b — 嗜伊红淋巴肉芽肿（木村病）

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 D；图 2 张（MRI,病理）；状态 `ready`；病例 case_0227
- 来源：https://m.iiyi.com/bl/d-47528.html
- 题干：双眼上睑对称性肿胀伴流泪4年，近1个月加重并出现复视与双侧颌下肿胀。既往过敏性鼻炎。查体双眼视力1.0，眼球向上及外转受限，双上睑外上方可见分叶状无压痛隆起，双侧颌下腺无痛性肿胀。血嗜酸性粒细胞比例升高，IgE 159.82IU/mL，甲状腺功能正常。眼眶MRI与泪腺组织病理如图。
- 选项：A. 眼眶及泪腺结节病；B. 双侧泪腺淋巴瘤；C. IgG4相关性泪腺及唾液腺炎；D. 嗜伊红淋巴肉芽肿（木村病）

**图片**（2 张）：

![图1](<../bench/data/images/case_0227/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0227/img_00.jpg>)

![图2](<../bench/data/images/case_0227/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0227/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | partial | keep/low | yes | yes | 软: ambiguous(low)、annotation(low) 等 |
| Qwen | partial[D] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G0/Q1；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0089b — 良性淋巴上皮病变（米库利奇病）

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 高；正确项 C；图 2 张（CT,病理）；状态 `ready`；病例 case_0262
- 来源：https://m.iiyi.com/bl/d-47216.html
- 题干：68岁男性，右侧颌下无痛性肿物8个月，左侧颌下出现类似肿物5个月，近3个月明显口干。两处肿块表面呈结节状，质偏硬，无明显压痛。口腔黏膜干燥，挤压双侧颌下腺导管未见显著唾液流出。术后样本内见淋巴滤泡，绘示部位组织切片与颈部CT见图。
- 选项：A. 双侧慢性阻塞性颌下腺炎；B. 双侧颌下腺多形性腺瘤；C. 良性淋巴上皮病变（米库利奇病）；D. 累及双侧颌下腺的滤泡性淋巴瘤

**图片**（2 张）：

![图1](<../bench/data/images/case_0262/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0262/img_00.jpg>)

![图2](<../bench/data/images/case_0262/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0262/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(medium)、annotation(low) 等 |
| Qwen | partial | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0106 — 石骨症

- 既有标签：P2；审计 B；图像必要性风险 低；改写敏感 高；正确项 B；图 2 张（CT,X线,病理,临床照片）；状态 `ready`；病例 case_0321
- 来源：https://m.iiyi.com/bl/d-46768.html
- 题干：患儿出生后持续排绿色稀便，发现血常规异常5天，曾至当地医院就诊，后就诊于郑州大学第一附属医院。患儿父母非近亲婚配，无家族遗传病史。体温37.1℃，心律135次/min，呼吸32次/min，体质量5.5kg。神志清，精神可，发育正常，营养一般。全身皮肤黏膜无皮疹、黄染及出血点，浅表淋巴结未触及肿大。前额隆起，前囟平软，约1.5cm×1.5cm，双侧眼睑无水肿，结膜无充血，巩膜无黄染，右侧眼球突出，双侧瞳孔等大等圆，直径约4mm，对光反射迟钝，左侧鼻腔通气不畅，心肺查体无明显异常，腹稍膨隆，无压痛及反跳痛，肝肋下8cm，质中边锐，脾肋下8cm，质中边锐，神经系统检查无异常。血WBC 35.2×10^9/L，RBC 2.58×10^12/L，Hb 71.0g/L，PLT 56×10^9/L，网织红细胞(Ret)0.1145。血生化：碱性磷酸酶(ALP)1123U/L(正常0～462U/L)，乳酸脱氢酶(LDH)1382U/L(正常100~300U/L)，Ca2+ 1.97mmol/L(正常2.50～3.00mmol/L)。已行相关影像检查，结果见附图。
- 选项：A. 原发性骨髓纤维化；B. 石骨症；C. 朗格汉斯细胞组织细胞增生症；D. 维生素D缺乏性佝偻病

**图片**（2 张）：

![图1](<../bench/data/images/case_0321/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0321/img_00.jpg>)

![图2](<../bench/data/images/case_0321/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0321/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、annotation(low) 等 |
| Qwen | yes[C] | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.667；text_b G0.333/Q0.333；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0112 — 原发性肉芽肿性垂体炎

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 高；正确项 D；图 3 张（MRI,病理）；状态 `ready`；病例 case_0340
- 来源：https://m.iiyi.com/bl/d-46642.html
- 题干：38岁女性，闭经4年，间歇头痛及视物模糊半月。内分泌检查见多种靶腺激素降低，相应垂体激素未升高。结核病接触史及结核血清学检查阴性。经鼻蝶取鞍区病灶活检，并在治疗前后行垂体MRI。请判断引起垂体异常的原发病变。
- 选项：A. 无功能性垂体大腺瘤；B. 淋巴细胞性垂体炎；C. 鞍区结节病；D. 原发性肉芽肿性垂体炎

**图片**（3 张）：

![图1](<../bench/data/images/case_0340/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0340/img_00.jpg>)

![图2](<../bench/data/images/case_0340/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0340/img_01.jpg>)

![图3](<../bench/data/images/case_0340/img_02.jpg>)

[打开原图 3](<../bench/data/images/case_0340/img_02.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0805 — 左肘关节脱位

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 高；正确项 D；图 1 张（CT）；状态 `ready`；病例 case_0805
- 来源：https://m.iiyi.com/bl/d-66531.html
- 题干：56岁女性，骑车跌倒伤左肘两小时，局部肿痛、畸形并明显活动受限。左手活动和左上肢感觉仍正常。
- 选项：A. 左桡骨小头移位骨折（肱尺关节对位）；B. 左肱骨远端髁上骨折伴关节面对位；C. 左尺骨鹰嘴骨折伴肱尺关节对位；D. 左肘关节脱位

**图片**（1 张）：

![图1](<../bench/data/images/case_0805/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0805/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、missing_info(low) |
| Qwen | no | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.0/Q1.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0848 — 下咽异物

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 D；图 1 张（内镜）；状态 `ready`；病例 case_0848
- 来源：https://m.iiyi.com/bl/d-66443.html
- 题干：76岁男性，进食后突发咽喉痛、吞咽困难及呼吸不适，半天后就诊。颈部未触及肿块，会厌表面平整、抬举正常。急诊电子喉镜的下咽视野见图。
- 选项：A. 下咽黏膜下脓肿；B. 急性会厌炎；C. 下咽黏膜息肉；D. 下咽异物

**图片**（1 张）：

![图1](<../bench/data/images/case_0848/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0848/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | yes[D] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.333；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G1/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0898 — 脑室出血

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 B；图 1 张（CT）；状态 `ready`；病例 case_0898
- 来源：https://m.iiyi.com/bl/d-66350.html
- 题干：55岁男性，一天前突发言语含糊，仍能理解并说完整句子，伴轻微头部胀痛和恶心。无明显肢体乏力、抽搐或意识障碍。
- 选项：A. 单纯脑积水；B. 脑室出血；C. 急性硬膜下血肿；D. 脑室内肿瘤

**图片**（1 张）：

![图1](<../bench/data/images/case_0898/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0898/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low) |
| Qwen | partial[B] | keep/low | yes | yes | 软: ambiguous(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G1/Q1；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0946 — 左侧脑实质出血

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 C；图 1 张（CT）；状态 `ready`；病例 case_0946
- 来源：https://m.iiyi.com/bl/d-66279.html
- 题干：60岁男性，5小时前突发言语含糊，不能说完整句子，仍能部分理解问话，伴右侧肢体无力、麻木及头痛。血压170/104 mmHg。
- 选项：A. 左侧硬膜外血肿；B. 左侧急性缺血性脑梗死；C. 左侧脑实质出血；D. 左侧硬膜下血肿

**图片**（1 张）：

![图1](<../bench/data/images/case_0946/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0946/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low)、other(low) |
| Qwen | partial[C] | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.0/Q1.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1377 — 肾下型腹主动脉瘤

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 B；图 2 张（CT）；状态 `ready`；病例 case_1377
- 来源：https://m.iiyi.com/bl/d-65779.html
- 题干：71岁女性，近2个月发现腹部异常搏动。无明显腹痛、体重下降或二便改变。有高血压病史。腹软，脐偏左可触及明显动脉搏动，无明显压痛或反跳痛。全主动脉CTA重建及相应轴位图见附图。
- 选项：A. 腹主动脉重度狭窄；B. 肾下型腹主动脉瘤；C. 腹主动脉夹层伴真假腔形成；D. 孤立性髂总动脉瘤

**图片**（2 张）：

![图1](<../bench/data/images/case_1377/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_1377/img_00.jpg>)

![图2](<../bench/data/images/case_1377/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_1377/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low)、missing_info(low) |
| Qwen | no | keep/low | yes | yes | 软: annotation(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.667；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G1/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1426 — 右眼眶爆裂性骨折

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 高；正确项 C；图 2 张（CT）；状态 `ready`；病例 case_1426
- 来源：https://m.iiyi.com/bl/d-65723.html
- 题干：40岁女性，1个月前骑车摔倒伤及右眼周及头面部。伤后出现复视，至今未缓解。右眼向下注视受限，向下及斜下方看时有垂直复视。眼眶CT的冠状位及轴位图见附图。
- 选项：A. 右侧上颌窦潴留性囊肿；B. 右侧颧上颌复合体骨折；C. 右眼眶爆裂性骨折；D. 右眼眶骨膜下血肿

**图片**（2 张）：

![图1](<../bench/data/images/case_1426/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_1426/img_00.jpg>)

![图2](<../bench/data/images/case_1426/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_1426/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、distractor(low) 等 |
| Qwen | partial[C] | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.667/Q0.667；text_b G0.333/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1491 — 右髌骨粉碎性骨折

- 既有标签：P2；审计 B；图像必要性风险 低；改写敏感 中；正确项 C；图 2 张（X线）；状态 `ready`；病例 case_1491
- 来源：https://m.iiyi.com/bl/d-65650.html
- 题干：55岁男性，下楼摔倒，右膝跪地，6小时后因右膝肿胀疼痛、活动受限就诊。髌前明显压痛，局部可触及凹陷。
- 选项：A. 右胫骨平台骨折；B. 右髌骨单纯横形骨折；C. 右髌骨粉碎性骨折；D. 右髌骨外侧脱位而无骨折

**图片**（2 张）：

![图1](<../bench/data/images/case_1491/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_1491/img_00.jpg>)

![图2](<../bench/data/images/case_1491/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_1491/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | partial[B,C] | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | yes[B] | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1983 — 右侧液气胸

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 高；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_1983
- 来源：https://m.iiyi.com/bl/d-65088.html
- 题干：68岁女性，食管鳞癌放化疗后，出现发热和胸部不适。体温38.9℃，右肺呼吸音较左侧低。
- 选项：A. 右侧液气胸；B. 右侧单纯气胸；C. 右肺实变；D. 右侧单纯胸腔积液

**图片**（1 张）：

![图1](<../bench/data/images/case_1983/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_1983/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.667；text_b G0.0/Q1.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2026 — 左桡骨颈移位骨折

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 B；图 1 张（X线）；状态 `ready`；病例 case_2026
- 来源：https://m.iiyi.com/bl/d-65029.html
- 题干：16岁女孩，昨晚跌倒后左肘疼痛、肿胀，活动受限。左手感觉及末梢循环正常。已行左肘X线检查。
- 选项：A. 左肱骨小头骨折；B. 左桡骨颈移位骨折；C. 左桡骨头关节面骨折；D. 左尺骨鹰嘴骨折

**图片**（1 张）：

![图1](<../bench/data/images/case_2026/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2026/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.333/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2079 — 右胫腓骨中下段粉碎性骨折

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 C；图 1 张（X线）；状态 `ready`；病例 case_2079
- 来源：https://m.iiyi.com/bl/d-64959.html
- 题干：27岁女性，跌倒后右小腿疼痛、活动受限5小时，伴足底麻木。右小腿肿胀、压痛及叩击痛，右足背伸受限。
- 选项：A. 右距骨颈骨折；B. 右腓骨远端孤立性骨折；C. 右胫腓骨中下段粉碎性骨折；D. 右胫骨中下段孤立性骨折

**图片**（1 张）：

![图1](<../bench/data/images/case_2079/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_2079/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | 软: missing_info(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.667/Q1.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2103 — 左肱骨远端移位性骨折

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 C；图 1 张（X线）；状态 `ready`；病例 case_2103
- 来源：https://m.iiyi.com/bl/d-64927.html
- 题干：48岁男性从楼梯摔下，左肘先着地，随后疼痛、肿胀并难以活动，7小时后急诊就诊。左肘压痛、叩击痛显著，可触及骨擦感，左手指活动与感觉保留。治疗前左肘平片如图。
- 选项：A. 左尺骨鹰嘴孤立性骨折；B. 左桡骨小头骨折；C. 左肱骨远端移位性骨折；D. 左肘单纯后脱位

**图片**（1 张）：

![图1](<../bench/data/images/case_2103/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_2103/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low) |
| Qwen | no | keep/low | yes | yes | 软: missing_info(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.667；text_b G0.0/Q1.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2126 — 右侧气胸

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 C；图 1 张（CT）；状态 `ready`；病例 case_2126
- 来源：https://m.iiyi.com/bl/d-64898.html
- 题干：31岁男性，无明显诱因突发右侧胸痛、胸闷14小时，活动后气促，休息后仍不缓解。无咳嗽或咯血，听诊右肺呼吸音减弱。
- 选项：A. 右肺叶不张（无气胸）；B. 右侧胸腔积液；C. 右侧气胸；D. 右侧巨大肺大疱

**图片**（1 张）：

![图1](<../bench/data/images/case_2126/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2126/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | yes[C] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q1.0；text_b G1.0/Q1.0；双模型 text_b 3/3：是；置换 G1/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2166 — 陈旧性左髋关节前脱位

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_2166
- 来源：https://m.iiyi.com/bl/d-64850.html
- 题干：52岁男性车祸后左髋疼痛、畸形和活动障碍3个月，曾接受一次手法复位尝试后未继续治疗。现左髋弹性固定，左下肢较对侧短约3cm，左腹股沟区肿胀、压痛。骨盆横断位CT如图。
- 选项：A. 陈旧性左髋关节前脱位；B. 左髋关节后脱位；C. 左股骨颈移位性骨折；D. 左髋关节中心性脱位

**图片**（1 张）：

![图1](<../bench/data/images/case_2166/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2166/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | yes[A] | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.667/Q1.0；text_b G0.667/Q0.333；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2188 — 胆囊结石

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 D；图 1 张（超声）；状态 `ready`；病例 case_2188
- 来源：https://m.iiyi.com/bl/d-64826.html
- 题干：63岁男性右上腹阵发性疼痛5天，近1天加重，可放射至右肩背，伴腹胀，无发热、恶心或呕吐。查体右上腹压痛，Murphy征阳性，无反跳痛或肌紧张。右上腹超声如图。结合图像判断最符合的胆囊腔内病变。
- 选项：A. 胆囊腔内血凝块；B. 无声影的胆囊胆泥堆积；C. 胆囊胆固醇性息肉；D. 胆囊结石

**图片**（1 张）：

![图1](<../bench/data/images/case_2188/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2188/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | partial[D] | revise/medium | yes | yes | 软: insufficient_evidence(medium) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.333/Q1.0；text_b G0.333/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2220 — 右足第5跖骨基底部撕脱性骨折

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 C；图 1 张（X线）；状态 `ready`；病例 case_2220
- 来源：https://m.iiyi.com/bl/d-64770.html
- 题干：43岁男性右足扭伤2小时后急诊就诊，足背外侧肿痛，活动受限。查体右足背外侧有肿胀、瘀斑及压痛，足部末梢感觉保留。治疗前右足正、斜位片如图。
- 选项：A. 右足骰骨撕脱性骨折；B. 右足第4跖骨基底部骨折；C. 右足第5跖骨基底部撕脱性骨折；D. 右足第5跖骨近端干骺交界骨折（Jones骨折）

**图片**（1 张）：

![图1](<../bench/data/images/case_2220/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_2220/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、other(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.667/Q1.0；text_b G0.333/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2252 — 右股骨外侧髁冠状面骨折（Hoffa骨折）

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 D；图 1 张（CT）；状态 `ready`；病例 case_2252
- 来源：https://m.iiyi.com/bl/d-64722.html
- 题干：42岁男性车祸后4小时就诊，右膝后侧肿痛，难以活动。查体右膝肿胀、后外侧压痛，足背及胫后动脉搏动可触及，足趾感觉和活动保留。右膝受伤后CT骨窗重建如图。
- 选项：A. 右髌骨横形骨折；B. 右股骨外侧髁单纯骨软骨游离体；C. 右胫骨外侧平台劈裂骨折；D. 右股骨外侧髁冠状面骨折（Hoffa骨折）

**图片**（1 张）：

![图1](<../bench/data/images/case_2252/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_2252/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | partial | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.333/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2261 — 左距骨粉碎性骨折伴距跟关节脱位

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 低；正确项 B；图 1 张（CT）；状态 `ready`；病例 case_2261
- 来源：https://m.iiyi.com/bl/d-64708.html
- 题干：22岁女性，不慎摔倒后立即出现左踝及后足肿痛、外形异常和活动受限，2小时后就诊。局部明显压痛及叩击痛，左足背动脉搏动良好，足趾感觉和运动保留。左后足术前CT见图。
- 选项：A. 左距跟关节单纯脱位；B. 左距骨粉碎性骨折伴距跟关节脱位；C. 左跟骨关节内粉碎性骨折；D. 左距骨骨软骨损伤伴关节游离体

**图片**（1 张）：

![图1](<../bench/data/images/case_2261/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_2261/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/low | yes | yes | 软: insufficient_evidence(low)、other(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.667/Q1.0；双模型 text_b 3/3：否；置换 G0/Q0；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-2324 — 降主动脉壁内血肿

- 既有标签：P2；审计 B；图像必要性风险 中；改写敏感 中；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_2324
- 来源：https://m.iiyi.com/bl/d-64574.html
- 题干：57岁男性，劳动时突发剧烈胸背痛并放射至上腹，持续1小时余。既往有高血压。就诊时血压137/75 mmHg，心律68次/分，腹软、轻压痛，无反跳痛。治疗前CTA的主动脉降段切面见图。
- 选项：A. 降主动脉壁内血肿；B. 降主动脉腔内偏心附壁血栓；C. 降主动脉穿透性粥样硬化溃疡；D. 降主动脉双腔型夹层

**图片**（1 张）：

![图1](<../bench/data/images/case_2324/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_2324/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G1.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0021 — 大叶性肺炎

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 中；正确项 C；图 2 张（CT）；状态 `ready`；病例 case_0058
- 来源：https://m.iiyi.com/bl/d-63698.html
- 题干：患儿于3天前无诱因出现发热，热型不规则，每日4-5个热峰，体温均超过38.5℃，最高达39.7℃，伴轻咳少痰，偶有上腹部疼痛，可忍受。无咽痛、惊厥、意识障碍及尿急尿痛等表现。发病以来，患儿精神状态尚可，进食稍减，二便正常。既往体健，无过敏史，无手术、输血史，无传染性疾病接触史，无家族性遗传代谢病史。生于原籍，无外地长期居住史，无疫区接触史，无烟酒嗜好，预防接种史随社会。查体：T: 38.9℃，P: 130次/分，R: 25次/分，BP: 100/80mmHg。咽红，双侧扁桃体二度肿大，双肺呼吸音粗，未闻及明显啰音。实验室检查：白细胞 11.31×10^9/L；中性粒细胞 7.13×10^9/L；淋巴细胞数 2.59×10^9/L；单核细胞 1.39×10^9/L；C反应蛋白定量 52.1 mg/L。肝功能：丙氨酸氨基转移酶 7 U/L；天门冬氨酸氨基转移酶 23 U/L；L-γ-谷氨酰基转移酶 9.5 U/L。呼吸道病原体九项阴性。
- 选项：A. 间质性肺炎；B. 支气管肺炎；C. 大叶性肺炎；D. 阻塞性肺不张

**图片**（2 张）：

![图1](<../bench/data/images/case_0058/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0058/img_00.jpg>)

![图2](<../bench/data/images/case_0058/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0058/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、other(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.667；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0044b — 左侧大脑中动脉远端动脉瘤

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 A,C；图 1 张（CT,DSA）；状态 `ready`；病例 case_0120
- 来源：https://m.iiyi.com/bl/d-49637.html
- 题干：突发言语不清伴右侧肢体活动不灵4小时，意识障碍加重。既往血压升高。查体嗜睡，不能对答，瞳孔等大且光反射存在。左侧肢体肌力Ⅳ级，右侧肌力Ⅰ级、肌张力降低。头部平扫CT与脑血管造影如图。
- 选项：A. 左侧大脑中动脉远端动脉瘤；B. 左侧后交通动脉瘤；C. 左侧基底核区脑内血肿；D. 左侧大脑半球大面积梗死；E. 大脑中动脉闭塞（左侧M1段）

**图片**（1 张）：

![图1](<../bench/data/images/case_0120/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0120/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low) |
| Qwen | no | keep/low | yes | yes | — |
| DS* | no | delete/high | yes | no（+B、D、E） | 硬: medical_error(high)、multiple_correct(high)、wrong_label(high)；软: insufficient_evidence(medium) |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.833/Q1.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0046 — 胃间质瘤

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 中；正确项 B；图 1 张（CT,内镜,病理）；状态 `ready`；病例 case_0104
- 来源：https://m.iiyi.com/bl/d-50030.html
- 题干：患者头晕、黑便持续两周，否认非甾体类抗炎药或抗凝剂使用史。入院时面色苍白，有轻度心动过速（心律110次/分）。体格检查显示结膜苍白，腹胀，无压痛或明显腹部肿块。实验室检查：血红蛋白46g/L，红细胞压积14.5%。已行相关影像检查。已行内镜检查。
- 选项：A. 胃癌；B. 胃间质瘤；C. 胃神经内分泌肿瘤；D. 胃淋巴瘤

**图片**（1 张）：

![图1](<../bench/data/images/case_0104/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0104/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low)、missing_info(low) |
| Qwen | no | keep/low | yes | yes | — |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.333/Q0.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0059 — 臀部增生性外毛根鞘瘤并发巨大溃疡

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 C；图 1 张（临床照片,病理）；状态 `ready`；病例 case_0127
- 来源：https://m.iiyi.com/bl/d-49527.html
- 题干：右臀反复破溃、渗液30年，溃疡明显增大1年。自发病起，一般情况良好，近1年体质量无明显变化。精神、营养状况可，未触及浅表淋巴结，心、肺和腹部检查无明显异常。右臀有一'菜花'状溃疡，大小约15cm×13cm，边界尚清楚，脓性分泌物较多且伴恶臭。创面周围皮肤(宽3～10cm)色素沉着呈浅褐色，轻压痛。'菜花'状溃疡外缘上方可见3个大小不等小溃疡，并有皮脂样分泌物溢出。血液、尿液、大便常规及肝肾功能均基本正常。创面分泌物微生物培养检出屎肠球菌、铜绿假单胞菌，未检出真菌。
- 选项：A. 臀部慢性化脓性汗腺炎；B. 臀部基底细胞癌伴溃疡；C. 臀部增生性外毛根鞘瘤并发巨大溃疡；D. 臀部鳞状细胞癌

**图片**（1 张）：

![图1](<../bench/data/images/case_0127/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0127/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | revise/high | yes | no（+D） | 硬: multiple_correct(high)、wrong_label(high)；软: insufficient_evidence(medium) |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q0.333；text_b G0.333/Q0.0；双模型 text_b 3/3：否；置换 G1/QNA；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0076 — 右股骨下端骨软骨瘤

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 B；图 1 张（X线,病理）；状态 `ready`；病例 case_0232
- 来源：https://m.iiyi.com/bl/d-47511.html
- 题干：患者于4年前驾驶农用三轮车时不慎侧翻，砸伤右膝部，出现右膝肿胀、疼痛、活动受限。当时查体：右膝部肿胀明显，皮肤青紫瘀斑，压痛明显，尤以右股骨内髁部为甚；浮髌试验阳性，前后抽屉试验阴性，内侧应力试验可疑；右膝关节屈伸活动受限。1年前，患者发现右膝内侧出现一约蚕豆大小肿块，无疼痛及压痛，未予重视及诊治。近3个月来，肿块逐渐增大，并出现胀痛不适感，遂再次就诊。查体：T: 36℃，P: 75次/分，R: 18次/分，BP: 120/78mmHg。
- 选项：A. 右股骨下端骨纤维结构不良；B. 右股骨下端骨软骨瘤；C. 右股骨下端软骨肉瘤；D. 右股骨下端骨巨细胞瘤

**图片**（1 张）：

![图1](<../bench/data/images/case_0232/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0232/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、insufficient_evidence(low) |
| Qwen | partial[C] | keep/low | yes | yes | 软: ambiguous(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q0.667；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0089 — Menetrier病

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 中；正确项 B；图 4 张（CT,内镜,病理）；状态 `ready`；病例 case_0174
- 来源：https://m.iiyi.com/bl/d-48470.html
- 题干：青少年乏力10个月，查体见皮肤苍白。多次血常规示血红蛋白27～68g/L，骨髓铁染色细胞外铁阴性。肝功能及肿瘤标志物未见明显异常。胃增强CT、胃镜及胃黏膜活检切片如图。
- 选项：A. 胃癌（Borrmann Ⅳ型）；B. Menetrier病；C. 胃淋巴瘤；D. 胃溃疡

**图片**（4 张）：

![图1](<../bench/data/images/case_0174/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0174/img_00.jpg>)

![图2](<../bench/data/images/case_0174/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0174/img_01.jpg>)

![图3](<../bench/data/images/case_0174/img_02.jpg>)

[打开原图 3](<../bench/data/images/case_0174/img_02.jpg>)

![图4](<../bench/data/images/case_0174/img_03.jpg>)

[打开原图 4](<../bench/data/images/case_0174/img_03.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: annotation(low)、distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.667/Q0.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0093 — 膀胱平滑肌瘤

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 D；图 2 张（CT,病理）；状态 `ready`；病例 case_0179
- 来源：https://m.iiyi.com/bl/d-48412.html
- 题干：患者因体检发现膀胱内异常1天入院。尿常规示：RBC 84.00个/μL，WBC 87.5个/μL，EC 80.7个/μL，LEU＋＋＋，潜血微量。血清肿瘤标志物（HE4、CA-724、SCC、CYFRA、NSE、AFP、CA-125、CA-153、CA-199、CEA、FER）无异常。已行泌尿系彩超检查。已行泌尿系CTU检查。已行膀胱镜检查，未取活检。
- 选项：A. 膀胱结石；B. 子宫体肌壁间平滑肌瘤；C. 慢性膀胱炎；D. 膀胱平滑肌瘤

**图片**（2 张）：

![图1](<../bench/data/images/case_0179/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0179/img_00.jpg>)

![图2](<../bench/data/images/case_0179/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0179/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/medium | yes | yes | 软: ambiguous(medium)、distractor(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: missing_info(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0109 — 气管内多形性腺瘤

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 C；图 1 张（CT,X线,内镜,病理）；状态 `ready`；病例 case_0329
- 来源：https://m.iiyi.com/bl/d-46743.html
- 题干：间断憋气、声音嘶哑1年。患者1年前于工作劳累、上楼梯时出现胸闷、气促，休息后可缓解，伴间断声音嘶哑，咳嗽、咳白色泡沫痰。曾于外院就诊，治疗效果不佳。既往身体健康。查体：口唇无发绀，双肺呼吸音清，未闻及明显干、湿啰音，剧烈活动后可见轻度三凹征。
- 选项：A. 气管腺样囊性癌；B. 气管鳞状细胞癌；C. 气管内多形性腺瘤；D. 气管平滑肌瘤

**图片**（1 张）：

![图1](<../bench/data/images/case_0329/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0329/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0121 — 左侧股骨近端纤维结构不良

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 C,D；图 1 张（MRI,X线,病理）；状态 `ready`；病例 case_0367
- 来源：https://m.iiyi.com/bl/d-46535.html
- 题干：左侧髋关节疼痛半年，加重伴活动受限1个月。患者半年前无明显诱因出现左髋关节慢性间断性疼痛，无夜间痛，经药物治疗及理疗后症状无好转。近1个月来疼痛加重，活动时疼痛明显加重，休息后好转，出现夜间痛。既往无特殊病史及明显外伤史。查体：跛行步态，左侧髋关节周围无红肿，皮温正常。左侧腹股沟中点压痛阳性，左侧股骨大粗隆处叩击痛阳性。左髋关节内旋受限，左胫骨近端压痛阴性，双下肢基本等长。辅助检查：白细胞7.56×10⁹/L，中性粒细胞百分比58%，中性粒细胞绝对值4.4×10⁹/L。血沉21mm/h，C-反应蛋白0.86mg/L，尿素氮5.07mmol/L，肌酐71.6μmol/L，尿蛋白阴性，尿酮体阴性。已行相关影像检查，结果见附图。
- 选项：A. 左侧股骨头坏死；B. 左侧股骨颈骨囊肿；C. 左侧股骨近端纤维结构不良；D. 左侧胫骨近端纤维结构不良；E. 左侧胫骨近端骨巨细胞瘤

**图片**（1 张）：

![图1](<../bench/data/images/case_0367/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0367/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: ambiguous(low)、missing_info(low) 等 |
| Qwen | no | keep/low | yes | yes | 软: ambiguous(low)、other(low) |
| DS* | no | delete/high | yes | no（+A） | 硬: multiple_correct(high)、wrong_label(high)；软: insufficient_evidence(medium) |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.833/Q1.0；text_b G0.0/Q0.667；双模型 text_b 3/3：否；置换 G1/Q0；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0809 — 左股骨粗隆下骨折

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 B；图 1 张（CT）；状态 `ready`；病例 case_0809
- 来源：https://m.iiyi.com/bl/d-66527.html
- 题干：老年女性，跌倒后左髋疼痛、活动受限三天。左髋肿胀、压痛，左下肢外旋并缩短约3 cm。左足感觉及末梢循环保留。
- 选项：A. 左股骨粗隆间骨折；B. 左股骨粗隆下骨折；C. 左髋关节后脱位；D. 左股骨颈骨折

**图片**（1 张）：

![图1](<../bench/data/images/case_0809/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_0809/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | partial | keep/low | yes | yes | 软: distractor(low) |
| Qwen | partial[A] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-0923 — 脑积水

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 A；图 1 张（CT）；状态 `ready`；病例 case_0923
- 来源：https://m.iiyi.com/bl/d-66308.html
- 题干：58岁女性，8天前突发意识障碍，曾呼之不应，伴发热。查体时意识清醒但无言语，双侧瞳孔等大，光反射迟钝。
- 选项：A. 脑积水；B. 双侧内侧颞叶梗死；C. 急性脑室内出血；D. 弥漫性脑水肿伴脑室受压

**图片**（1 张）：

![图1](<../bench/data/images/case_0923/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0923/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1083 — 左桡骨远端掌侧缘关节内骨折（掌侧Barton骨折）

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 中；正确项 A；图 2 张（X线,CT）；状态 `ready`；病例 case_1083
- 来源：https://m.iiyi.com/bl/d-66104.html
- 题干：42岁男性，摔倒时左手先着地，随即出现左腕肿痛和畸形。查体见左腕压痛、可触骨擦感，屈伸旋转受限，手指感觉和活动保留。
- 选项：A. 左桡骨远端掌侧缘关节内骨折（掌侧Barton骨折）；B. 左桡骨远端伸直型关节外骨折；C. 左腕月骨脱位；D. 左腕舟骨腰部骨折

**图片**（2 张）：

![图1](<../bench/data/images/case_1083/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_1083/img_00.jpg>)

![图2](<../bench/data/images/case_1083/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_1083/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low)、missing_info(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1163 — 左桡骨小头移位骨折

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 高；正确项 A；图 1 张（X线）；状态 `ready`；病例 case_1163
- 来源：https://m.iiyi.com/bl/d-66016.html
- 题干：23岁女性，摔倒时左手着地，随即左肘肿痛，关节屈伸及前臂旋转均受限。左手感觉与运动保留。
- 选项：A. 左桡骨小头移位骨折；B. 左尺骨鹰嘴骨折；C. 左桡骨颈骨折（桡骨头关节面完整）；D. 左肱骨小头骨折

**图片**（1 张）：

![图1](<../bench/data/images/case_1163/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_1163/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | partial | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.667/Q0.333；text_b G0.0/Q0.333；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 高。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-v2-1737 — 左侧丘脑出血

- 既有标签：P2；审计 C；图像必要性风险 低；改写敏感 中；正确项 B；图 1 张（CT）；状态 `ready`；病例 case_1737
- 来源：https://m.iiyi.com/bl/d-65373.html
- 题干：81岁女性，昨晚起出现持续右下肢乏力，伴右上肢麻木。入院查体血压174/97 mmHg，无言语含糊、吞咽困难或发热。
- 选项：A. 左侧丘脑急性缺血性梗死；B. 左侧丘脑出血；C. 左侧壳核出血；D. 左侧硬膜下血肿

**图片**（1 张）：

![图1](<../bench/data/images/case_1737/img_01.jpg>)

[打开原图 1](<../bench/data/images/case_1737/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| Qwen | no | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G1.0/Q1.0；text_b G0.0/Q0.667；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 中。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0002 — 右肩关节盂骨折

- 既有标签：P3；审计 C；图像必要性风险 低；改写敏感 低；正确项 D；图 2 张（X线,CT）；状态 `ready`；病例 case_0006
- 来源：https://m.iiyi.com/bl/d-66459.html
- 题干：68岁女性，跌倒时右肩着地，右肩持续疼痛、上举和外展困难已7天。右肩轻度肿胀及压痛，右手感觉、活动及血运正常。术前X线及三维CT见附图。
- 选项：A. 右肱骨大结节骨折；B. 右肩峰骨折；C. 右盂肱关节脱位；D. 右肩关节盂骨折

**图片**（2 张）：

![图1](<../bench/data/images/case_0006/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0006/img_00.jpg>)

![图2](<../bench/data/images/case_0006/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0006/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: distractor(low)、insufficient_evidence(low) |
| Qwen | partial | keep/low | yes | yes | 软: insufficient_evidence(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/Q1；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0007 — 急性颅内出血

- 既有标签：P3；审计 C；图像必要性风险 低；改写敏感 低；正确项 C；图 2 张（CT）；状态 `ready`；病例 case_0019
- 来源：https://m.iiyi.com/bl/d-66420.html
- 题干：发作性头痛1个月，加重1天。入院前一个月无明显诱因出现发作性头痛，主要位于后枕部及头顶部，呈胀痛感，每日均有发作，发作数次，每次持续约10到20分钟有所缓解，伴有恶心无呕吐，无肢体麻木无力，无言语障碍，无抽搐发作。入院前一个月症状逐渐加重，头痛呈持续性，伴恶心呕吐，呕吐数次，呕吐物为胃内容物，呕吐之后头痛略有缓解。病程当中饮食、睡眠、二便尚可。既往血压控制不佳，血糖控制尚可；否认传染性疾病病史及密切接触史，否认重大外伤史，否认食物、药物过敏史，否认输血史，预防接种史不详。查体：T: 36.5℃，P: 75次/分，R: 19次/分，BP: 180/135mmHg。
- 选项：A. 急性颅内缺血梗死；B. 弥漫性脑水肿；C. 急性颅内出血；D. 颅内占位伴血管源性水肿

**图片**（2 张）：

![图1](<../bench/data/images/case_0019/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0019/img_00.jpg>)

![图2](<../bench/data/images/case_0019/img_01.jpg>)

[打开原图 2](<../bench/data/images/case_0019/img_01.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | revise/low | yes | yes | 软: annotation(low)、distractor(low) 等 |
| Qwen | partial[D] | keep/low | yes | yes | 软: distractor(low) |
| DS* | no | keep/low | yes | yes | — |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.0/Q0.0；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G1/QNA；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：

## iiyi-0096 — 颈椎椎板骨软骨瘤

- 既有标签：P3；审计 C；图像必要性风险 低；改写敏感 低；正确项 D；图 1 张（CT,MRI,X线,病理）；状态 `ready`；病例 case_0295
- 来源：https://m.iiyi.com/bl/d-47024.html
- 题干：近2个月颈部疼痛伴左上肢放射痛、麻木，走路不稳，来我院就诊。7年前无明显诱因出现行走后双下肢无力，走路不稳伴踩棉花感，就诊于当地医院，行颈椎MRI检查后，给予口服药物治疗（药物不详）后症状好转。4年前无明显诱因下双下肢无力症状加重，不能行走，于当地医院就诊，给予静脉输液后（药物不详）症状好转。已行颈椎DR正侧位、颈椎CT、颈椎MRI检查。
- 选项：A. 颈椎椎间盘突出症；B. 颈椎骨样骨瘤；C. 脊髓型颈椎病；D. 颈椎椎板骨软骨瘤

**图片**（1 张）：

![图1](<../bench/data/images/case_0295/img_00.jpg>)

[打开原图 1](<../bench/data/images/case_0295/img_00.jpg>)

**CFFF 审查摘要**

| 模型 | 遮图轮 | 图像轮 | 图像必要性 | 金标支持 | 关键问题 |
| --- | --- | --- | --- | --- | --- |
| GLM | no | keep/low | yes | yes | 软: annotation(low)、distractor(low) |
| Qwen | partial[C] | keep/low | yes | yes | 软: ambiguous(low) |
| DS* | no | delete/high | no | no（+A、C） | 硬: image_problem(high)、multiple_correct(high)、wrong_label(high)；软: ambiguous(medium)、insufficient_evidence(medium) |

- 助手预复核：未逐图预复核
- 测量：v3 photo G0.333/Q0.333；text_b G0.0/Q0.0；双模型 text_b 3/3：否；置换 G0/Q1；改写敏感 低。

**独立审阅建议**（只勾一项，只改本段和“理由”行）

- [ ] 保留
- [ ] 修改
- [ ] 删除

理由：
