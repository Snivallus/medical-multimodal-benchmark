# 数据级审核证据索引

本目录连同本索引共 12 个文件，其中 **11 份是纳入 `MANIFEST.json` 的审核证据**：3 份仍需随包校验的基线证据，以及 8 份当前 367 条后继版本的复审与处置证据。审核快照不进入模型输入，不替代独立临床复核；全部为 AI Agent 或构题者执行，`expert_adjudicated=false`。

原 543 条构建阶段的自查台账、覆盖报告、来源筛选台账、构造日志等不再用于当前版本的校验，已移出数据包并保存在本地 `.tmp/archive/2026-12-20-audit-handoff/`；Git 历史保留旧版本。本目录只在 `second_set_pre_review_items.jsonl` 中保留初审前的完整第二套记录，避免把历史阶段数字误读为当前统计。

## 当前后继版本证据

| 文件 | 内容 |
| --- | --- |
| [second_set_pre_review_items.jsonl](second_set_pre_review_items.jsonl) | 初审前的 543 条原始记录，作为逐条处置的不可变 `before` 基线 |
| [second_set_review_inputs.jsonl](second_set_review_inputs.jsonl) | 469 条首审输入和 39 个已准备修订输入；只含盲化文本、主张、图像引用与说明，不含原标签 |
| [second_set_independent_reviews.jsonl](second_set_independent_reviews.jsonl) | 469 条首审输出及 20 条最终修订版追加盲审输出，按原封存字节拼接；前 469 条仍受首审核验和原始换行字节约束 |
| [second_set_review_seal.json](second_set_review_seal.json) | 首审全部 469 条完成后的 40 批封存记录；初审输出未全部封存前不与原标签比较 |
| [second_set_review_access.jsonl](second_set_review_access.jsonl) | 45 个审阅上下文的实际读取/显示声明，含大图无损纯裁剪块的像素覆盖与显示证明 |
| [second_set_review_dispositions.jsonl](second_set_review_dispositions.jsonl) | 469 条初审前待审记录逐条终态：保留 285、修订 8、删除 176；含修改前后、逐字段差异、理由、审阅引用和删除 tombstone |
| [second_set_review_groups.jsonl](second_set_review_groups.jsonl) | 原 207 个对照组逐组终态：120 个原样保留、16 个筛除组员后仍满足结构要求而调整（3 组含修订版）、71 个整组撤回；每个原组恰好一项终态 |
| [second_set_review_summary.json](second_set_review_summary.json) | 当前 367 条、136 组、49 条独立记录的数量、标签、组结构、来源复用、审阅调用和严格 `clear` 发布规则 |

最终版本只纳入适用独立审阅为 `quality=clear` 且标签一致的修订版；`ambiguous`、标签不一致、无复审候选和被取代版本均不计分。整组撤回后剩余的通过个体筛选记录也不降格为独立记录。删除和撤回是审核发布策略的处置，不是“模型可能答错”或临床主张为假的证明。逐条原值、旧标签、首审/追加审阅理由和删除依据均可从上述处置及原始结果追溯。

首审及追加任务另有未纳入最终版的修订提议、非盲建议、调用委派和停止快照，原工作流脚本和全部原始底稿都在本地 `.tmp/archive/2026-12-20-audit-handoff/`，不在 `benchmark/MANIFEST.json` 覆盖范围内；Git 历史可追溯其移出前版本。

## 随包保留的基线证据

| 文件 | 内容 |
| --- | --- |
| [first_set_reviews.jsonl](first_set_reviews.jsonl) | 第一套 256 条逐题来源、选项、金标、图片及盲审/处置记录；历史哈希链绑定原审核输入，计数口径是该题历史记录而非当前第二套统计 |
| [first_set_carryover.json](first_set_carryover.json) | 第一套内容不变核对：题干、选项、金标和标签按声明的重命名逐字段核对，261 张图逐字节不变 |
| [second_set_initial_blind_reviews.jsonl](second_set_initial_blind_reviews.jsonl) | 初始 74 条阶段的 80 次独立盲审调用记录，保留 superseded 标记；当前仍无改动地支持原有 74 条 |

第一套 256 题中有 45 题的 `blind_reviews` 没有任何 `reviewer` 字段（31 题仅一轮），不能仅凭公开 JSON 复核这 45 题审阅者的独立性；这一历史限制保留，未补写字段或推断为已证实。历史文件中的部分哈希和预览路径描述原始本地材料，不在本次精简中改写；当前包的身份与完整性只由根 `MANIFEST.json` 及其外部接受的 SHA-256 决定。
