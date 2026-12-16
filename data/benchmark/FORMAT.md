# 第 4 个干扰项与五选项格式修订（v4）

本文件记录 9e5ce6 内容修订之后的格式修订。原始逐题审阅清单不再随当前仓库分发（可在 git 历史中查看）；当前题面以 `items.jsonl` 的 `correct_ids` 和选项文本为准。

## 改了什么

- 92 道单正确题各补入 1 个干扰项；8 道双正确题没有增补。
- 100 道题现在统一为 A–E 五个选项，其中 1–2 个正确项、3–4 个干扰项。
- 为消除“新干扰项总是 E”的位置线索，92 道单正确题的选项按固定随机种子 2584 重排；8 道双正确题保持原顺序。
- 首位正确项分布：{'A': 22, 'B': 19, 'C': 22, 'D': 18, 'E': 19}；全部正确项（含双正确题的第二项）位置分布：{'A': 22, 'B': 20, 'C': 23, 'D': 20, 'E': 23}。
- 新增干扰项最终位置：{'A': 18, 'B': 19, 'C': 19, 'D': 18, 'E': 18}。
- 正确项数量分布：{1: 92, 2: 8}。

## 为什么改

旧版每题恰好 3 个干扰项，因此选项数恒等于“正确项数 + 3”：4 项必定只有 1 个正确项，5 项必定有 2 个正确项。模型即使不看图，也可以从选项数量推出该选几个。这是格式层面的确定性线索，不是临床问题。统一为 5 项后，选项数不再决定正确项数量；这不改变 92 题仍为单正确的构成，只是去掉了选项数量这一捷径。

## 新增干扰项的审核

92 个候选均由本助手按“同部位、同系统、图像/题干可排除”的原则拟定；拟定时同时检查了病例原文、既有干扰项和与金标的重叠。先用 CFFF 的 glm-5.3-flash 对全部 92 项逐项看题干、全部图像和候选新增项，检查它是否也可能是正确诊断、是否与金标重叠、是否属于合理的鉴别诊断；再用 qwen3.8-27b 复核 16 项（8 项因 GLM 审核而改写、6 项 GLM 未解析、2 项被标为部分存疑）。其余 76 项只有 GLM 单模型审核。这一步只审核新增项，不等同于对整个 v4 题面重新做完整审计，也没有临床专家裁定。逐项精简记录见 [`audits/v4_distractor_audit.jsonl`](audits/v4_distractor_audit.jsonl)。

- `glm-5.3-flash`：已完成 92/92；verdict={'accept': 92}；also_correct={'no': 89, 'partial': 3}；overlap={'no': 92}；plausible={'yes': 92}。
- `qwen3.8-27b`：已完成 16/92；verdict={'accept': 16}；also_correct={'no': 16}；overlap={'no': 16}；plausible={'yes': 16}。

- 非完全通过标记：glm-5.3-flash/iiyi-0021（verdict=accept, also=partial, overlap=no, plausible=yes）；glm-5.3-flash/iiyi-0112（verdict=accept, also=partial, overlap=no, plausible=yes）；glm-5.3-flash/iiyi-v2-0013（verdict=accept, also=partial, overlap=no, plausible=yes）。

## 92 个新增项

| 题目 | 新增干扰项 | 新干扰项位置 | 当前正确项 | 新增理由 | GLM | Qwen |
| --- | --- | :---: | --- | --- | --- | --- |
| `iiyi-0001` | 左侧大脑半球急性硬膜下血肿 | C | D. 左大脑半球急性脑梗死 | CT为左半球实质低密度及灌注异常，未见硬膜下新月形高密度影。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0002` | 右肩胛骨体部骨折 | D | C. 右肩关节盂骨折 | 骨折位于肩胛盂缘，肩胛骨体部连续。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0003` | 左膝前交叉韧带止点撕脱骨折 | A | D. 左膝后交叉韧带止点撕脱性骨折 | MRI示后交叉韧带胫骨止点撕脱，前交叉韧带止点未见对应骨片。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0007` | 急性蛛网膜下腔出血 | B | A. 急性颅内出血 | CT高密度局限于脑实质内，脑池及脑沟未见积血。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0008` | 脑桥小脑角区占位 | A | D. 脑桥内局灶性病变 | 异常信号位于脑桥实质内，脑桥小脑角区未见占位。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0012` | 左腕三角骨骨折 | C | A. 左桡骨远端粉碎性骨折 | CT骨窗显示桡骨远端粉碎性骨折，三角骨完整。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0014` | 陈旧性右肱骨外髁骨折 | B | E. 陈旧性右孟氏骨折 | 肘部平片主要显示尺骨近端和桡骨头关系异常，肱骨外髁无骨折。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0017` | 左化脓性髋关节炎 | B | E. 左侧股骨头无菌性坏死 | CT以股骨头负重区硬化和轮廓不整为主，未见感染性骨质破坏。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0020` | 右胸锁关节脱位 | C | D. 右锁骨中段骨折 | 右锁骨中段骨折，胸锁关节对位保持。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0021` | 左肺结核 | D | A. 左肺大片实变型肺炎 | 胸部CT为左肺大片实变，未见结核空洞或播散病灶。 | accept（also=partial, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-0032` | 垂体转移瘤 | C | B. 垂体炎 | 鞍区病变并有炎性病理表现，不符合转移瘤。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0036` | 左臀部皮下脂肪瘤 | E | C. 左臀部深层软组织肿物 | 病变位于臀部深层并呈实性肿块，不是皮下脂肪性病变。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-0037` | 回盲部克罗恩病 | C | A. 阑尾残株炎 | CT与内镜表现为阑尾残株局部炎症，未见克罗恩病肠壁改变。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0043` | 空肠静脉曲张 | D | E. 空肠憩室样开口伴出血 | 胶囊内镜主要见袋状憩室样开口伴出血，未见串珠样静脉曲张。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0045` | 颅内动脉瘤破裂 | C | E. 颅内静脉窦血栓 | 影像支持静脉窦血栓，未见动脉瘤或蛛网膜下腔积血。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0046` | 胃脂肪瘤 | C | B. 胃间质瘤 | 内镜和CT显示胃壁实性软组织肿块，不是脂肪密度病变。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-0049` | 上、下颌第二前磨牙异位萌出 | E | B. 上、下颌第二乳磨牙（Ⅴ）阻生 | 影像主要显示第二乳磨牙阻生，第二前磨牙未异位萌出。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0057` | 单纯左肺动脉近段狭窄 | B | D. 左右肺动脉近段均狭窄 | MRI示左右肺动脉近段均狭窄，不是仅左侧受累。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0059` | 臀部表皮样囊肿 | D | E. 臀部增生性外毛根鞘瘤 | 病变为实性增殖性上皮肿瘤伴角化，不是单纯表皮样囊肿。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0060` | 右腮腺黏液表皮样癌 | B | C. 右腮腺区团块状软组织钙化 | CT为右腮腺区团块状钙化，未见恶性肿瘤征象。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0063` | 髌骨软骨软化症 | A | D. 弥漫增生性滑膜病变 | MRI主要见弥漫性滑膜增生，未见相应软骨缺损。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0067` | 阑尾粪石 | E | C. 肠腔内滞留胶囊内镜 | 盆腔高密度灶呈规则的短柱状，符合滞留胶囊而非粪石。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0068` | 气管外压性狭窄 | B | E. 气管局限性狭窄 | CT和内镜显示气管壁局灶性病变，未见外压性改变。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0070b` | 会厌囊肿导致喉咽阻塞 | C | A. 鼻咽后壁占位导致鼻咽气道受压 | MRI显示阻塞位于鼻咽后壁，不是喉咽部会厌囊肿所致。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-0072` | 右侧先天性肺气道畸形 | E | C. 右肺发育不良、含气范围缩小 | 右侧肺含气范围缩小符合肺发育不良，未见囊性气道畸形。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0074b` | 双侧视神经增粗 | B | E. 双侧泪腺区软组织增大 | MRI主要见双侧泪腺区软组织增大，视神经无明显增粗。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0076` | 右股骨下端骨样骨瘤 | E | C. 右股骨下端骨软骨瘤 | 病变与骨干相连并呈骨软骨瘤表现，未见骨样骨瘤瘤巢。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0077b` | 左髋关节假体周围感染 | A | C. 左侧人工髋关节脱位 | 影像主要显示人工关节脱位，无感染性松动或骨破坏表现。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0080` | 左下叶肺囊肿 | A | B. 左肺血管畸形 | 增强CT显示左肺迂曲血管团，未见囊性肺病灶。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-0082` | 右颌下腺多形性腺瘤 | E | A. 右颌下软组织多发静脉石样钙化 | 影像与组织图支持多发静脉石样钙化，不是涎腺肿瘤。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0083` | 左侧鼻窦骨纤维异常增殖症 | B | E. 左侧筛窦、上颌窦、蝶窦骨化纤维瘤 | 多窦腔膨胀性病变并有骨化纤维瘤样组织，不是骨纤维异常增殖症。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0084` | 左侧椎旁脓肿 | B | D. 左后纵隔占位性病变 | 左后纵隔占位伴钙化，未见脓肿的液性中心和环形强化。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0085` | 双侧小脑半球多灶性病变 | E | D. 双侧大脑半球多灶性病变 | MRI病灶位于双侧大脑半球，小脑半球未见相应多发病灶。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0086b` | 左髌骨骨软骨瘤 | A | B. 左髌骨膨胀性骨质破坏 | 髌骨病变为膨胀性溶骨性破坏，不是骨软骨瘤。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-0089` | 胃神经内分泌肿瘤 | D | E. Menetrier病 | 胃黏膜增生符合Menetrier病，未见神经内分泌肿瘤表现。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0089b` | 肉芽肿性涎腺炎 | A | C. 淋巴细胞背景中的上皮岛样改变 | 组织学为淋巴细胞背景伴上皮岛，未见肉芽肿。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0093` | 膀胱尿路上皮癌 | C | A. 膀胱平滑肌瘤 | 病变呈平滑肌束，未见尿路上皮肿瘤。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0093b` | 新生儿先天性梅毒 | B | C. 新生儿朗格汉斯细胞组织细胞增生症 | 皮损活检和免疫染色符合朗格汉斯细胞组织细胞增生症，未见梅毒改变。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0094` | 阴茎鳞状细胞癌 | C | A. 阴茎表皮样囊肿 | 病变为有复层上皮衬里和层状角化物的囊性病变，不是鳞癌。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0095b` | 胃扭转 | E | A. 十二指肠梗阻 | 造影显示十二指肠近段梗阻，胃的位置和形态未见扭转。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-0096` | 颈椎转移瘤 | C | A. 颈椎椎板骨软骨瘤 | 病变为椎板骨性突起并有软骨帽，未见转移瘤的溶骨破坏。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0097` | 左侧半侧巨脑症 | D | A. 左大脑半球萎缩伴左侧脑室扩大 | MRI为左半球萎缩伴脑室扩大，不是半侧巨脑性增生。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-0106` | 成骨不全 | A | B. 石骨症 | 骨盆和颅面骨普遍增密，成骨不全表现为骨密度减低。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0107` | 右手掌腱鞘纤维瘤 | C | E. 右手掌异物肉芽肿 | CT见圆形高密度异物，组织学为异物肉芽肿，不是纤维瘤。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0109` | 气管内异物 | D | B. 气管腔内局灶性占位 | CT和内镜为气管腔内软组织占位，未见异物影。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0112` | 垂体脓肿 | D | C. 肉芽肿性垂体炎 | MRI和活检支持肉芽肿性垂体炎，不是脓肿。 | accept（also=partial, overlap=no） | 未复核 |
| `iiyi-0113` | 左侧股骨大转子滑囊炎 | E | B. 左髋外展肌群损伤 | MRI异常位于髋外侧外展肌群，未见大转子滑囊积液。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-0122` | 盖氏骨折 | A | B. 桡骨头骨折伴肘脱位及远端尺桡关节错位 | 损伤以肘关节脱位和桡骨头骨折为主，不是桡骨干合并远端尺桡关节脱位的盖氏骨折。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-0013` | 声带囊肿 | A | B. 声带息肉 | 喉镜主要见表面光滑的息肉样隆起，未见囊性肿物。 | accept（also=partial, overlap=no） | 未复核 |
| `iiyi-v2-0047` | 左侧肾盂旁囊肿 | B | A. 左肾积水 | MRI显示左肾中央集合系统扩张，不是肾盂旁孤立的囊性病灶。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-0805` | 左肱骨内上髁骨折 | C | B. 左肘关节脱位 | 肘CT显示肱尺关节脱位，内上髁骨质连续。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-0809` | 左髋臼骨折 | B | E. 左股骨粗隆下骨折 | CT异常位于股骨粗隆下，髋臼骨质连续。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-v2-0848` | 下咽癌 | D | A. 下咽异物 | 喉镜显示腔内独立浅色异物，不是黏膜肿瘤。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-v2-0898` | 蛛网膜下腔出血 | B | C. 脑室出血 | 高密度影沿侧脑室分布，脑池及脑沟未见积血。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-0923` | 双侧硬膜下积液 | A | B. 脑积水 | CT主要显示脑室扩大，双侧硬膜下未见积液。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-0946` | 左侧蛛网膜下腔出血 | C | E. 左侧脑实质出血 | 高密度血肿位于左颞叶脑实质，不是蛛网膜下腔。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-0965` | 脊髓前动脉梗死 | D | C. 颈髓空洞样改变 | MRI为颈髓中央空洞样改变，不是动脉供血区梗死。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1083` | 左桡骨远端屈曲型关节外骨折（Smith骨折） | D | C. 左桡骨远端掌侧缘关节内骨折（掌侧Barton骨折） | CT显示关节面掌侧缘骨块移位，属于关节内Barton骨折。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1160` | 胸椎后凸畸形 | A | B. 胸段脊柱侧弯 | 正位片显示胸椎冠状面侧弯，未见矢状面后凸。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1163` | 左肱骨髁上骨折 | E | A. 左桡骨近端移位骨折 | 平片骨折位于桡骨近端，肱骨髁上区完整。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1377` | 腹主动脉穿透性溃疡 | A | E. 肾下型腹主动脉瘤 | CTA显示肾下型腹主动脉瘤，未见局灶龛影样穿透性溃疡。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1426` | 右眼眶内侧壁骨折 | C | D. 右眼眶爆裂性骨折 | CT显示右眶底壁缺损及眶内容物突入上颌窦，内侧壁完整。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1491` | 右髌骨纵形骨折 | D | C. 右髌骨粉碎性骨折 | 髌骨呈粉碎性骨折，不是单一纵形骨折线。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1737` | 左侧尾状核头出血 | E | B. 左侧丘脑出血 | 高密度血肿位于左侧丘脑，尾状核头未见出血。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1756` | 十二指肠腺瘤 | E | C. 附白苔的溃疡样黏膜缺损 | 内镜显示局灶黏膜缺损覆白苔，不是黏膜隆起性腺瘤。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-v2-1923` | 右足第一趾近节趾骨骨折 | D | C. 右足第一跖骨粉碎性骨折 | CT显示第一跖骨粉碎性骨折，第一趾趾骨完整。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-1983` | 右肺脓肿 | E | C. 右侧液气胸 | 胸部CT为右侧液气胸，肺实质内未见脓肿腔。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-v2-2000` | 左股骨粗隆间骨折 | E | D. 左股骨干移位骨折 | 骨折位于左股骨干，粗隆间区完整。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2026` | 左尺骨冠突骨折 | B | A. 左桡骨颈移位骨折 | 平片主要异常位于桡骨颈，尺骨冠突完整。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-v2-2034` | 胃底血管瘤 | D | A. 胃底静脉曲张 | 胃镜反转见成团迂曲静脉曲张，不是孤立血管瘤。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2060` | 右侧腹股沟斜疝 | C | D. 右侧闭孔疝 | CT箭头所指通道位于闭孔肌附近，不是腹股沟管。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2073` | 左距下关节脱位 | D | C. 左跟骨体部骨折 | CT显示跟骨体部骨折，距下关节未见脱位。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2079` | 右踝关节骨折 | B | D. 右胫腓骨中下段双骨折 | 平片显示胫腓骨中下段骨干双骨折，踝关节未见骨折。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2091` | 左胫骨内侧平台骨折 | E | D. 左胫骨外侧平台压陷骨折 | CT显示外侧平台压陷，内侧平台完整。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2103` | 左尺骨冠突骨折 | E | D. 左肱骨远端移位性骨折 | 平片主要异常位于肱骨远端，尺骨冠突未见骨折。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2126` | 右侧胸膜肥厚 | E | D. 右侧气胸 | CT显示右侧气胸，未见明显胸膜增厚。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2141` | 右颌下腺囊肿 | D | E. 右颌下腺导管结石 | 超声和CT支持颌下腺导管结石，未见囊性肿块。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2166` | 左髋臼骨折 | B | C. 左髋关节前脱位 | CT显示左股骨头向前脱位，髋臼骨质连续。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2188` | 胆囊腺肌症 | B | E. 伴后方声影的结石样强回声 | 超声主要表现为结石样强回声伴声影，未见胆囊壁增厚和罗-阿窦。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2220` | 右足第五跖骨远端骨折 | A | E. 右足第5跖骨基底部撕脱性骨折 | 骨折位于第五跖骨基底部，远端骨质完整。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2252` | 右胫骨髁间隆起撕脱骨折 | D | B. 右股骨髁冠状面骨折 | CT显示股骨髁冠状面骨折，胫骨髁间隆起完整。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-v2-2261` | 左踝三踝骨折 | C | B. 左距骨骨折伴距跟关节脱位 | CT主要显示距骨骨折伴距跟关节脱位，外踝、内踝和后踝未见相应骨折。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2264` | 颈段食管憩室 | E | C. 颈段食管异物 | CT显示颈段食管条片状高密度异物，未见憩室囊袋。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v2-2324` | 降主动脉周围脓肿 | A | E. 降主动脉偏心性新月形壁增厚 | CTA显示主动脉壁偏心性新月形增厚，周围未见脓肿性积液。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |
| `iiyi-v3-0001` | 胸腰交界椎体血管瘤 | C | D. 胸腰交界椎体压缩性骨折 | 椎体为压缩性骨折，未见血管瘤的栅栏样改变。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v3-0801` | 右侧肩峰骨折 | A | B. 右肩锁关节脱位 | 右侧肩锁关节脱位，肩峰骨质连续。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v3-0949` | 左侧丘脑急性梗死 | B | A. 左侧侧脑室旁多灶性缺血 | DWI高信号灶位于左侧侧脑室旁，丘脑未见急性梗死。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v3-1383` | 胃异位胰腺 | A | D. 胃溃疡 | 胃镜为局灶黏膜缺损伴白苔，不是黏膜下异位胰腺。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v3-1484` | 双侧上颌窦黏液囊肿 | D | E. 双侧上颌窦炎性软组织影充填 | CT为双侧上颌窦弥漫性软组织充填，未见圆形囊袋状病变。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v3-1655` | L4/5椎体I度前滑脱 | A | E. L4/5椎间盘后突出 | MRI示L4/5椎间盘后突，椎体序列未见滑脱。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v3-2120` | 右胫骨平台骨折 | B | D. 胫骨干及胫骨远端多处骨折 | 平片显示胫骨干及远端骨折，平台关节面完整。 | accept（also=no, overlap=no） | 未复核 |
| `iiyi-v3-2224` | 右足第二跖骨基底部骨折 | C | A. 右足第二跖骨干骨折 | 骨折线位于第二跖骨干，基底部皮质连续。 | accept（also=no, overlap=no） | accept（also=no, overlap=no） |

## 复现与检查

~~~bash
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py
python -m unittest discover -s src/cfff_eval -p "test*.py"
~~~

- 校验器现在要求每题 5 个选项、1–2 个正确项、3–4 个干扰项，且选项文本不重复。
- `data/benchmark/items.jsonl` 的 `correct_ids` 是当前唯一事实来源；旧文档中的选项字母只属于旧顺序。
- v4 改动了 92 道题的选项集合和选项位置，旧版 CFFF 审核和 v3 基线只能作为历史参照，不能直接用于当前题面。
- 当前仍没有独立临床专家复核；92 个新增干扰项和重排后的题面应在正式使用前接受人工抽查。
- v4 的 1 次重复初测结果见 [`data/eval_results/cfff/README.md`](../eval_results/cfff/README.md)。
