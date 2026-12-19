# 中文医学多模态基准

本目录是唯一的正式数据入口。数据包的身份以 `MANIFEST.json` 的 SHA-256 为准；清单覆盖除自身外的全部文件，包括本说明、格式说明、来源说明、逐条数据、来源节选、审核证据和图片。清单不表达医学、隐私或独立复核认证，也不是固定不变的版本号。

## 目录

| 路径 | 内容 |
| --- | --- |
| `first_set/items.jsonl` | 第一套 256 条选择题 |
| `second_set/items.jsonl` | 第二套 543 条主张判定记录 |
| `sources/index.jsonl` | 第一套 256 个来源病例的原始链接、检索链接、抓取时间与原网页哈希 |
| `sources/reviewed_excerpts.jsonl` | 256 个病例的已审核去标识化节选，不是完整网页 |
| `images/` | 两套共享的 261 张成品 PNG |
| `audits/` | 数据级审核证据及历史阶段快照 |
| `MANIFEST.json` | 相对路径到文件字节 SHA-256 的映射 |
| `README.md`、`format.md`、`sources/README.md`、`audits/README.md` | 数据包说明 |

## 第一套

第一套含 256 个不同源病例、256 道题：诊断 131、征象 125，共 261 张成品图（其中 5 张只由第一套引用）。每例一题，五个选项、1–3 个正确项；实际 186 题单正确、70 题双正确。题干要求选出所有成立项，至少一项、可多选，不透露正确项数量。

第一套的题干、选项、金标、标签与图片像素在本次整理中保持不变，只机械更新公共标识符、字段名和路径。逐条审核与“内容不变、图片字节不变”的核对见 [first_set_reviews.jsonl](audits/first_set_reviews.jsonl) 和 [first_set_carryover.json](audits/first_set_carryover.json)。

## 第二套

第二套共 543 条记录：支持 298、反驳 219、信息不足 26。207 个对照组（204 个双标签、3 个三标签）和 45 条独立记录。组大小分布为 2 条 123 组、3 条 84 组；所有保留记录都计分，没有隔离计分区。第二套引用 256 张图，全部来自共享图库。

第二套使用 `claim` 表示单条主张记录，使用 `group` 表示对照组；每条记录的字段是 `claim_id` 和可空的 `group_id`。`conflict/反驳` 只作为表示反驳关系的普通语义词，不是记录、字段或标识符名称。组内各记录保持完全相同的病例文本和主张，组内图片证据互不相同，并覆盖至少两种标签。

74 条初始保留记录由负责人原样接受，保留原有单次独立盲审证据；新增 469 条只由同一构题者完成一轮非盲自查，**没有新增独立盲审**，也不是独立临床专家复核，`expert_adjudicated=false`。逐条自查见 [second_set_self_reviews.jsonl](audits/second_set_self_reviews.jsonl)，补全处置与摘要见 [second_set_completion_ledger.jsonl](audits/second_set_completion_ledger.jsonl) 和 [second_set_completion_summary.json](audits/second_set_completion_summary.json)。初始 74 条阶段的覆盖、解释、复用设计和分组审核保留在 `audits/second_set_initial_*.json[l]`，它们是历史阶段快照，不代表最终 543 条的全部审核数字。

## 来源、复用与限制

素材限于第一套的 256 个来源病例。时间与候选池限制产生选择偏差，不能据此计算全量上游合格率。第二套图文来源并集覆盖 255/256；文本来源 252 个、最大复用 3 次，图像来源 255 个、最大复用 8 次。跨组复用来源不能证明上游患者、医院或采集风格独立。

标签不均衡，采集风格、视野、层面、标记和尺寸可能与标签相关；尚未建立统计捷径鲁棒性。第一套 108 题有历史第二遍标记，148 题没有第二遍；256 题均有历史盲审/复核调用记录，但早期输入存档格式不统一，其中 45 题的公开 JSON 没有任何 `reviewer` 字段（31 题仅一轮），不能单凭公开文件复核这 45 题审阅者的独立性；病例 52 缺独立题包文件。1090 保留临床先验设计异议；不宣称审阅者一致，也不宣称已测得图像增益。

来源 URL 与原网页哈希用于核对，可能关联原帖答案或身份信息；URL、来源标识、标签、金标和审核材料都不进入模型安全输入。公开审核只含去标识化证据，原始网页、未清洗报告、原始图片、逐条原始评测服务和日志不进入本目录。`sources/reviewed_excerpts.jsonl` 是审核后的节选，不是原文副本。

## 校验与使用

格式和指标契约见 [format.md](format.md)，来源角色见 [sources/README.md](sources/README.md)，审核文件索引见 [audits/README.md](audits/README.md)。评测必须由调用者显式提供独立接受的清单 SHA-256；读取器会核对清单本身、完整文件集合以及每个实际字节。自行重算清单只能证明本地一致，不能替代外部验收。

`python -m benchmark.data --data data/benchmark --manifest-sha256 <哈希>` 可离线校验本目录。重新生成清单只应由维护者显式执行，见仓库根说明。
