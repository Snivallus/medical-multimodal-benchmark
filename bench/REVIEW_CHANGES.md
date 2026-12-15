# 诊断题审阅后的参考修订

本版以 [Snivallus 原仓库 974a706](https://github.com/Snivallus/medical-multimodal-benchmark/tree/974a706de082df4f2fb52fd8ddbd67d4ac7fcb6a) 为底稿。[独立审阅清单](../checklist/review_checklist.md) 记录原题、原图和逐题建议。表中序号按清单顺序，题目 ID 用于关联数据。最终取舍由作者确认。

| 第一套 | 数量 |
| --- | ---: |
| 原样保留 | 18 |
| 保留病例，修改题目 | 71 |
| 撤下原诊断题并逐一补入新病例 | 11 |
| 合计 | 100 |

100 个独立病例共用到 138 张诊断图，92 题有一个正确项，8 题有两个正确项，每题另设三个干扰项。对低分辨率切片、单层影像或未覆盖的侧别，部分题改考图中能判断的部位或表现。此类题的难度和诊断粒度已改变，建议作者先确认是否符合研究目标。9 题保留图像质量限制，汇总视觉增益时须另报排除这些题后的结果。

## 11 例替换

新病例均从同一提交的 [iiyi_dataset 有图语料](../iiyi_dataset/results/case_with_images.json) 选取。原始病例号对应新 ID 的末四位。保留来源网址、病例原文及所选原图，不复制报告结论到题干。每个新病例配一组新冲突题。旧 ID 不再作为诊断或冲突题的文本来源。

| 序号 | 撤下题 | 新题与来源 | 图像 | 正确项 | 图像依据 |
| ---: | --- | --- | --- | --- | --- |
| 5 | iiyi-0038 | [iiyi-v3-0801](https://m.iiyi.com/bl/d-66535.html) | [图1](data/images/case_0801/img_01.jpg) | B 右肩锁关节脱位 | 对比两侧，右锁骨远端较肩峰上移，肩锁间隙增宽。 |
| 14 | iiyi-0083b | [iiyi-v3-1484](https://m.iiyi.com/bl/d-65657.html) | [图1](data/images/case_1484/img_00.jpg) | D 双侧上颌窦炎性软组织影充填 | 两侧窦壁内广泛软组织密度，残余气体很少，符合双侧窦炎表现。 |
| 16 | iiyi-0087 | [iiyi-v3-1383](https://m.iiyi.com/bl/d-65772.html) | [图1](data/images/case_1383/img_01.jpg) | C 胃溃疡 | 局部黏膜连续性中断，底部附着黄白物，周围黏膜充血。 |
| 19 | iiyi-0111 | [iiyi-v3-0949](https://m.iiyi.com/bl/d-66276.html) | [图1](data/images/case_0949/img_00.jpg) | D 左侧侧脑室旁多灶性缺血 | 左侧侧脑室外缘附近有数个分离的高信号灶，同层对侧无相称病灶。判读所示分布，不外推完整梗死范围。 |
| 32 | iiyi-0024 | [iiyi-v3-0964](https://m.iiyi.com/bl/d-66252.html) | [图1](data/images/case_0964/img_00.jpg) | C 左侧丘脑出血、E 左侧侧脑室积血 | 左侧深部实质内团状高密度灶旁，同侧侧脑室另见高密度积血。 |
| 35 | iiyi-0069 | [iiyi-v3-2318](https://m.iiyi.com/bl/d-64583.html) | [图1](data/images/case_2318/img_01.jpg) | B 左侧胸腔积液、E 前纵隔含钙化占位 | 后胸壁内侧液性密度影左多右少，前纵隔另见有粗大钙化的占位影。 |
| 37 | iiyi-0075b | [iiyi-v3-0001](https://m.iiyi.com/bl/d-66474.html) | [图1](data/images/case_0001/img_00.jpg) | C 胸腰交界椎体压缩性骨折 | 交界区椎体塌陷，前部高度减少，后缘成角突向椎管。 |
| 44 | iiyi-0101 | [iiyi-v3-2227](https://m.iiyi.com/bl/d-64759.html) | [图1](data/images/case_2227/img_00.jpg) | B 右桡骨干移位骨折、D 右尺骨干移位骨折 | 两幅投影中桡骨及尺骨骨干皮质均中断，断端有移位和成角。 |
| 45 | iiyi-0117 | [iiyi-v3-2120](https://m.iiyi.com/bl/d-64907.html) | [图1](data/images/case_2120/img_01.jpg) | D 胫骨干及胫骨远端多处骨折 | 骨干可见斜行透亮线，近踝部另有跨过远端骨质的斜行裂隙。 |
| 47 | iiyi-v2-1406 | [iiyi-v3-2224](https://m.iiyi.com/bl/d-64762.html) | [图1](data/images/case_2224/img_00.jpg) | B 右足第二跖骨干骨折 | 沿第二趾向近侧追踪，两幅投影均见第二跖骨干皮质中断、断端错开。 |
| 58 | iiyi-0044 | [iiyi-v3-1655](https://m.iiyi.com/bl/d-65464.html) | [图1](data/images/case_1655/img_00.jpg) | C L4/5椎间盘后突出 | 矢状面自腰骶间隙向上数一个节段有明显后突，轴位见其压迫硬膜囊。 |

## 修订的 71 题

原清单的理由解释为何修改。下表列出修改后的评分内容，可结合[诊断题文件](data/items.jsonl)查看完整题干和干扰项。[病例原文](data/cases.jsonl)只用于原文对照，保留来源中的完整诊断和治疗经过。原病例的诊断可以比本题评分范围更具体。

| 序号 | 题目 | 图像 | 修订后正确项 | 判读依据 |
| ---: | --- | --- | --- | --- |
| 1 | iiyi-0017 | [图1](data/images/case_0046/img_01.jpg) | A 左侧股骨头无菌性坏死 | 与对侧比较，左股骨头负重区硬化，轮廓不整，优先考虑坏死。 |
| 2 | iiyi-0020 | [图1](data/images/case_0052/img_01.jpg) | A 右锁骨中段骨折 | 右锁骨中段皮质中断、断端重叠。单张正位片不要求数清碎片。 |
| 3 | iiyi-0032 | [图1](data/images/case_0077/img_00.jpg) [图2](data/images/case_0077/img_01.jpg) | A 垂体炎 | 鞍区实性增大伴组织内炎性细胞浸润，支持炎症性病变。切片不足以区分炎症亚型。 |
| 4 | iiyi-0036 | [图1](data/images/case_0084/img_00.jpg) [图2](data/images/case_0084/img_01.jpg) [图3](data/images/case_0084/img_02.jpg) [图4](data/images/case_0084/img_03.jpg) | A 左臀部深层软组织肿物 | 影像上肿块深入臀部肌层区，内有分隔及混杂信号，有限组织图不用于分型。 |
| 7 | iiyi-0063 | [图1](data/images/case_0134/img_00.jpg) | A 弥漫增生性滑膜病变 | 低信号结节样组织沿多个滑膜反折分布，伴积液，支持弥漫性滑膜病变。 |
| 8 | iiyi-0067 | [图1](data/images/case_0139/img_00.jpg) | A 肠腔内滞留胶囊内镜 | 高密度物轮廓规则、呈短柱状，内部结构及伪影更像滞留装置。 |
| 9 | iiyi-0072 | [图1](data/images/case_0150/img_00.jpg) | B 右肺发育不良、含气范围缩小 | 右肺可见含气组织范围较左肺显著缩小，符合右肺发育不良，未将瘘口纳入评分。 |
| 10 | iiyi-0077b | [图1](data/images/case_0235/img_00.jpg) | D 左侧人工髋关节脱位 | 对照两次平片，假体头脱离髋臼杯，CT金属伪影区不另设骨折金标。 |
| 11 | iiyi-0080 | [图1](data/images/case_0239/img_00.jpg) [图2](data/images/case_0239/img_01.jpg) [图3](data/images/case_0239/img_02.jpg) | B 左肺血管畸形 | 左肺底聚集迂曲强化管状结构，支持血管畸形，不要求逐支追踪。 |
| 12 | iiyi-0082 | [图1](data/images/case_0248/img_00.jpg) [图2](data/images/case_0248/img_03.jpg) | A 右颌下软组织多发静脉石样钙化 | 颌下可见多枚散在圆形钙化，组织图可见圆形分层样结构，不确定畸形范围。 |
| 13 | iiyi-0083 | [图1](data/images/case_0166/img_00.jpg) [图2](data/images/case_0166/img_01.jpg) [图3](data/images/case_0166/img_02.jpg) [图4](data/images/case_0166/img_03.jpg) | D 左侧筛窦、上颌窦、蝶窦骨化纤维瘤 | 跨多个左侧鼻窦的膨胀性病灶压迫眶壁，组织图见纤维骨性结构，兼看范围和性质。 |
| 15 | iiyi-0085 | [图1](data/images/case_0257/img_00.jpg) [图2](data/images/case_0257/img_01.jpg) | A 双侧大脑半球多灶性病变 | 两组MRI均见双侧大脑半球内分散异常信号，分布不限于一侧或单一血管区。 |
| 17 | iiyi-0104 | [图1](data/images/case_0317/img_00.jpg) | A 右侧复发性髌骨外侧不稳、E 右膝关节内游离体 | 轴位显示髌骨外侧偏移，另可见游离骨块，两个征象分别计分。 |
| 18 | iiyi-0107 | [图1](data/images/case_0323/img_00.jpg) | A 右手掌异物肉芽肿 | 掌部软组织内多发圆形高密度物与切片所示圆形异物及周围组织反应相符。 |
| 20 | iiyi-0113 | [图1](data/images/case_0342/img_00.jpg) | A 左髋外展肌群损伤 | MRI箭头位于髂骨外侧臀肌区，支持外展肌群损伤，未细分相邻肌腱。 |
| 21 | iiyi-0122 | [图1](data/images/case_0370/img_00.jpg) | A 桡骨头骨折伴肘脱位及远端尺桡关节错位 | 肘片见肱尺对位异常及桡骨头损伤，腕片见尺骨头错位，不以骨间膜完整性评分。 |
| 22 | iiyi-v2-0013 | [图1](data/images/case_0013/img_00.jpg) | C 声带息肉 | 可见声带游离缘光滑圆钝的息肉样隆起，对侧边缘显示不全。 |
| 23 | iiyi-v2-0965 | [图1](data/images/case_0965/img_01.jpg) | B 颈髓空洞样改变 | 颈髓中央纵行液体样高信号呈细长腔隙样，单序列不作病因鉴别。 |
| 24 | iiyi-v2-1160 | [图1](data/images/case_1160/img_00.jpg) | D 胸段脊柱侧弯 | 胸椎排列呈明显冠状面弧形偏曲，未完整显示的腰段不计分。 |
| 25 | iiyi-v2-1756 | [图1](data/images/case_1756/img_01.jpg) | D 附白苔的溃疡样黏膜缺损 | 局部白色附着、边缘黏膜充血及凹陷外观支持溃疡样改变。 |
| 26 | iiyi-v2-1923 | [图1](data/images/case_1923/img_01.jpg) | C 右足第一跖骨粉碎性骨折 | 三维重建示第一跖骨远端连续性中断并见多个骨片，损伤中心不在跖趾关节对位。 |
| 27 | iiyi-v2-2000 | [图1](data/images/case_2000/img_00.jpg) | A 左股骨干移位骨折 | 图像上缘股骨干断端移位，膝关节面不是主要断裂部位。 |
| 29 | iiyi-v2-2264 | [图1](data/images/case_2264/img_00.jpg) | A 颈段食管异物 | 条片状高密度物位于气管后方、颈椎前方，未与椎体连续，符合食管入口附近异物。 |
| 30 | iiyi-0001 | [图1](data/images/case_0005/img_00.jpg) [图2](data/images/case_0005/img_01.jpg) | D 左大脑半球急性脑梗死 | 左大脑半球大片低密度及对应灌注异常支持左侧梗死。 |
| 31 | iiyi-0012 | [图1](data/images/case_0037/img_01.jpg) | A 左桡骨远端粉碎性骨折 | 桡骨远端皮质中断并见多个分离骨块，骨折中心在桡骨远端。 |
| 33 | iiyi-0057 | [图1](data/images/case_0123/img_00.jpg) [图2](data/images/case_0123/img_01.jpg) | D 左右肺动脉近段均狭窄 | 左、右肺动脉近段分别可见局部管径变窄，结合对应层面比较，不以血管炎病因计分。 |
| 34 | iiyi-0060 | [图1](data/images/case_0128/img_00.jpg) [图2](data/images/case_0128/img_01.jpg) | A 右腮腺区团块状软组织钙化 | 右侧耳前软组织内可见大团块状高密度影，范围超过单枚导管结石。 |
| 36 | iiyi-0070b | [图1](data/images/case_0219/img_00.jpg) | C 鼻咽后壁占位导致鼻咽气道受压 | 后壁局灶隆起向前突入鼻咽腔，主要受压平面位于软腭上方。 |
| 38 | iiyi-0084 | [图1](data/images/case_0256/img_00.jpg) | A 左后纵隔占位性病变 | 左侧胸腔后部靠近脊柱的大块病灶内有钙化，纵隔受推移，限于定位判断。 |
| 39 | iiyi-0086b | [图1](data/images/case_0259/img_00.jpg) | C 左髌骨膨胀性骨质破坏 | 结合侧位和髌骨轴位片，膨胀性骨质破坏中心位于髌骨内。 |
| 40 | iiyi-0093b | [图1](data/images/case_0279/img_01.jpg) | D 新生儿朗格汉斯细胞组织细胞增生症 | 常规片见真皮细胞浸润，两幅免疫染色均有明显棕色阳性细胞，支持朗格汉斯细胞病变。 |
| 41 | iiyi-0094 | [图1](data/images/case_0288/img_01.jpg) [图2](data/images/case_0288/img_03.jpg) | C 阴茎表皮样囊肿 | 囊壁有复层上皮衬里，腔内有层状角化物，倾向表皮样囊肿。 |
| 42 | iiyi-0095b | [图1](data/images/case_0289/img_00.jpg) | D 十二指肠梗阻 | 造影剂通过幽门后在十二指肠近端集聚，向远端通行受限。 |
| 43 | iiyi-0097 | [图1](data/images/case_0183/img_00.jpg) | A 左大脑半球萎缩伴左侧脑室扩大 | 左侧脑沟增宽，左侧脑室相对扩大，符合左半球容积减少。 |
| 46 | iiyi-v2-0047 | [图1](data/images/case_0047/img_00.jpg) | C 左肾积水 | 左肾中央液性区与扩张肾盏相连，形态与单个皮质囊肿不同。 |
| 48 | iiyi-v2-2034 | [图1](data/images/case_2034/img_00.jpg) | B 胃底静脉曲张 | 胃底有多处迂曲、串珠样相连的隆起，局部呈蓝紫色，符合静脉曲张。 |
| 49 | iiyi-v2-2060 | [图1](data/images/case_2060/img_00.jpg) | D 右侧闭孔疝 | 箭头指向右侧耻骨支邻近的深部肌间隙，符合闭孔通道。 |
| 50 | iiyi-v2-2073 | [图1](data/images/case_2073/img_02.jpg) | B 左跟骨体部骨折 | 跟骨体部可见骨折线，未局限于后结节。 |
| 51 | iiyi-v2-2141 | [图1](data/images/case_2141/img_00.jpg) [图2](data/images/case_2141/img_01.jpg) | C 右颌下腺导管结石 | 口底局灶致密影与扩张的颌下腺导管走向相符，结合超声支持导管结石。 |
| 52 | iiyi-0003 | [图1](data/images/case_0007/img_00.jpg) | B 左膝后交叉韧带止点撕脱性骨折 | 胫骨后缘后交叉韧带附着处有分离骨片，支持止点撕脱。 |
| 53 | iiyi-0008 | [图1](data/images/case_0020/img_00.jpg) [图2](data/images/case_0020/img_01.jpg) | C 脑桥内局灶性病变 | 图2局灶信号异常位于第四脑室前方脑桥内，本题不推断血管病变亚型。 |
| 54 | iiyi-0014 | [图1](data/images/case_0039/img_00.jpg) [图2](data/images/case_0039/img_01.jpg) | D 陈旧性右孟氏骨折 | 术前肱桡关节失对位，复位后可见尺骨近端固定，组合符合孟氏损伤。 |
| 55 | iiyi-0028 | [图1](data/images/case_0070/img_00.jpg) | A 胸腰交界椎体变形并融合、E 重度脊椎后凸畸形 | 上排侧位与矢状位可见交界区椎体形态异常并融合，局部形成显著后凸。 |
| 56 | iiyi-0037 | [图1](data/images/case_0089/img_00.jpg) [图2](data/images/case_0089/img_01.jpg) | B 阑尾残株炎 | CT示局部壁增厚和点状致密影，内镜示阑尾窝开口充血隆起，结合手术史支持残株炎。 |
| 57 | iiyi-0043 | [图1](data/images/case_0101/img_00.jpg) | B 空肠憩室样开口伴出血 | 内镜见袋状开口及局部鲜血，不能由帧数判断独立憩室数量。 |
| 59 | iiyi-0045 | [图1](data/images/case_0103/img_00.jpg) [图2](data/images/case_0103/img_01.jpg) [图3](data/images/case_0103/img_02.jpg) | B 颅内静脉窦血栓 | 平扫窦区高密度，增强及血管成像见多处静脉窦充盈异常，支持静脉窦血栓。 |
| 60 | iiyi-0049 | [图1](data/images/case_0107/img_01.jpg) [图2](data/images/case_0107/img_02.jpg) | A 上、下颌第二乳磨牙（Ⅴ）阻生 | 上下颌后牙区可见乳磨牙位于继承恒牙根方，符合深位阻生。 |
| 61 | iiyi-0068 | [图1](data/images/case_0140/img_00.jpg) | A 气管局限性狭窄 | CT箭头处气管腔局限变窄，内镜同见局部组织隆起。 |
| 62 | iiyi-0074b | [图1](data/images/case_0227/img_00.jpg) [图2](data/images/case_0227/img_01.jpg) | D 双侧泪腺区软组织增大 | 横断位双侧眼眶外上方可见相对对称的软组织增大，矢状位支持泪腺区定位。 |
| 63 | iiyi-0089b | [图1](data/images/case_0262/img_00.jpg) [图2](data/images/case_0262/img_01.jpg) | C 淋巴细胞背景中的上皮岛样改变 | 淋巴细胞密集背景中有淡染上皮样细胞团，单一视野不用于良恶性定性。 |
| 64 | iiyi-0106 | [图1](data/images/case_0321/img_00.jpg) [图2](data/images/case_0321/img_01.jpg) | B 石骨症 | 骨盆及颅面骨同时出现弥漫性骨质增密，结合血细胞减少更符合石骨症。 |
| 65 | iiyi-0112 | [图1](data/images/case_0340/img_00.jpg) [图2](data/images/case_0340/img_01.jpg) [图3](data/images/case_0340/img_02.jpg) | D 肉芽肿性垂体炎 | 鞍区治疗前后形态改变，结合图2肉芽肿样炎性结构倾向肉芽肿性垂体炎，不要求判断原发或继发。 |
| 67 | iiyi-v2-0848 | [图1](data/images/case_0848/img_01.jpg) | D 下咽异物 | 下咽腔内可见与周围黏膜分界清楚的不规则白色物体，符合异物。 |
| 68 | iiyi-v2-0898 | [图1](data/images/case_0898/img_00.jpg) | B 脑室出血 | 高密度影在侧脑室内延伸，沿脑室塑形。 |
| 70 | iiyi-v2-1377 | [图1](data/images/case_1377/img_00.jpg) [图2](data/images/case_1377/img_01.jpg) | B 肾下型腹主动脉瘤 | 主动脉局部扩张段在肾动脉开口下方，轴位可见扩张腔及附壁低密度部分。 |
| 75 | iiyi-v2-2079 | [图1](data/images/case_2079/img_01.jpg) | C 右胫腓骨中下段双骨折 | 小腿中下段胫、腓两骨均有皮质断裂及错位。 |
| 77 | iiyi-v2-2126 | [图1](data/images/case_2126/img_00.jpg) | C 右侧气胸 | 右侧胸膜腔内大片无肺纹理区，右肺向内受压，边缘清楚。 |
| 78 | iiyi-v2-2166 | [图1](data/images/case_2166/img_00.jpg) | A 左髋关节前脱位 | 原生股骨头相对空虚髋臼向前移位。 |
| 79 | iiyi-v2-2188 | [图1](data/images/case_2188/img_00.jpg) | D 伴后方声影的结石样强回声 | 可辨局灶强回声和后方声衰减，按静态声像判断，不评价活动性。 |
| 81 | iiyi-v2-2252 | [图1](data/images/case_2252/img_01.jpg) | D 右股骨髁冠状面骨折 | 矢状位见股骨髁后方骨块与前部分离，骨折线沿冠状面延伸。 |
| 82 | iiyi-v2-2261 | [图1](data/images/case_2261/img_01.jpg) | B 左距骨骨折伴距跟关节脱位 | 距骨断裂并有移位，距跟关节面错位，跟骨主体连续。 |
| 83 | iiyi-v2-2324 | [图1](data/images/case_2324/img_01.jpg) | A 降主动脉偏心性新月形壁增厚 | 强化管腔旁可见偏心新月形低密度厚层，本层面未显示强化双腔。 |
| 84 | iiyi-0021 | [图1](data/images/case_0058/img_00.jpg) [图2](data/images/case_0058/img_01.jpg) | C 左肺大片实变型肺炎 | 两窗位显示左肺局部大片实变，未见相称的明显容积缩小，结合发热支持肺炎。 |
| 85 | iiyi-0044b | [图1](data/images/case_0120/img_00.jpg) | A 左侧大脑中动脉远端动脉瘤、C 左侧脑实质内血肿 | 平扫左侧实质内有团块状高密度出血，造影箭头指向大脑中动脉远端囊状突起，两个征象均需识别。 |
| 87 | iiyi-0059 | [图1](data/images/case_0127/img_00.jpg) | C 臀部增生性外毛根鞘瘤 | 箭头所示成团上皮及囊性角化结构结合慢性皮损支持该诊断，需与鳞癌鉴别。 |
| 90 | iiyi-0093 | [图1](data/images/case_0179/img_00.jpg) [图2](data/images/case_0179/img_01.jpg) | D 膀胱平滑肌瘤 | CT示膀胱内壁附着的充盈缺损，切片有束状梭形细胞，两者支持膀胱平滑肌瘤。 |
| 91 | iiyi-0109 | [图1](data/images/case_0329/img_00.jpg) | C 气管腔内局灶性占位 | 内镜见圆钝光滑肿物突入腔内，横断层有相应占位，病理小格不用于腺瘤分型。 |
| 92 | iiyi-0121 | [图1](data/images/case_0367/img_00.jpg) | C 左侧股骨近端纤维结构不良、D 左侧胫骨近端纤维结构不良 | 左股骨近端与胫骨近端均有骨内病灶，结合纤维骨性组织图支持两处纤维结构不良。 |
| 96 | iiyi-v2-1163 | [图1](data/images/case_1163/img_01.jpg) | A 左桡骨近端移位骨折 | 桡骨头颈区可见移位，单张斜位片不要求确定关节面连续性。 |
| 99 | iiyi-0007 | [图1](data/images/case_0019/img_00.jpg) [图2](data/images/case_0019/img_01.jpg) | C 急性颅内出血 | 第二幅平扫尽管存在条纹伪影，仍见局灶性团块状高密度，首先考虑出血。 |
| 100 | iiyi-0096 | [图1](data/images/case_0295/img_00.jpg) | D 颈椎椎板骨软骨瘤 | CT显示后方椎板侧骨性突起，MRI可见相应椎管受压，结合软骨组织图支持骨软骨瘤。 |

## 第二套的配对变化

[冲突题逐组表](CONFLICT_REVIEW.md)可查看每一组的主张、图源和证据。同组使用相同的题干与主张，判定依据仅为所附图片。若主张只涉及当前切面所示主要异常，不外推为排除其他部位的共存病变。

- 原有 13 个隔离组中，iiyi-0087 和 iiyi-0044 随原题撤下。11 个新组均有三种判定。
- iiyi-v2-2079 和 iiyi-v2-2220 使用新病例重配反驳图。前者可对照胫骨断裂处相邻腓骨干的连续性，后者可直接检查第五跖骨基底。两个重配组更换组号和记录号。
- 仍有 9 组缺少明确反驳图。每组保留一条支持和两条信息不足，原反驳保留在 previous_label 字段。27 条均不计分。可计分的 91 组共 273 条，三类各 91 条。
- 已撤诊断题的部分图片仍可用于较窄的图像判断。病例 0063、0310、0336 只作信息不足的对照。病例 0255 仅比较耳前大块钙化，1406 仅比较病变与盲肠的空间关系，不要求确认病因。这五例以补充图源身份记录，保留原始病例号和网址。2314 的前臂片另作新组的反驳图。

## 复核与复现

先运行下列离线检查。配对校验中的 33.3% 是同文三分类的确定性上限，不能当作模型实测结果。

~~~bash
python bench/freeze_data.py --verify
python bench/check_conflict_pairs.py
python -m unittest discover -s bench -p "test*.py"
~~~

- 数据清单按两套题实际引用的 172 张图计数。原清单引用的 147 张图继续保留并按原哈希核对，包括撤题和取消使用的图。部分历史冲突图也留作对照。请避免直接运行清理未引用图片的命令，以免破坏原清单链接。
- 旧的审计、测量字段和模型基线对应修订前题库。本次只做了图文复核和离线校验，未重新运行模型，也未取得独立临床专家裁定。ID 沿用时仍须核对数据哈希。请在独立输出目录重新评测，勿接续原结果。

~~~bash
python bench/evaluate.py --variants photo,text_b,text_a --output bench/results/_review/model/items.jsonl
python bench/evaluate.py --mode conflicts --output bench/results/_review/model/conflicts.jsonl
python bench/evaluate.py --mode conflicts --conflict-text-only --output bench/results/_review/model/conflicts_text_only.jsonl
~~~
