# 数据级审核证据索引

目录中保存 15 份数据级审核证据。它们是去标识化快照，不进入模型输入，不替代独立临床复核。整理主要更新公共标识符、字段名、图片路径和文件名称；审核结论、标签、计数和限制说明没有据此重写。历史阶段审核仍保留当时的 74 条等阶段性数字，不能误读为最终 543 条的全量统计。

公开字段存在一处历史格式限制：第一套 256 题中 45 题的 `blind_reviews` 没有任何 `reviewer` 字段（其中 31 题仅一轮），无法仅凭公开 JSON 复核这 45 题审阅者的独立性；相关计数口径以 `review_scope.json` 的 limitation 为准，不把缺失字段补写或推断为已证实。

复核时更正了两处索引/元数据表述：`second_set_completion_summary.json` 的 `new_numbering` 改为实际新增组序列 `group-0035` 至 `group-0207`；本索引关于 `second_set_initial_group_reviews.jsonl` 的说明改为实际的 64 批、207 组、543 条记录覆盖。两项均不改动审核结论或逐条记录。

为消除旧版本标识并避免不真实的字节断言，另有四处已披露的非机械文字更新：`first_set_reviews.jsonl` 的 `shuffle` 字段改为说明归档的历史种子结构，不再发布旧版本字面量，选项顺序未重排；心电图胸导联记号使用排版下标 `V₆`；`first_set_carryover.json` 重新生成为标识符规范化后的内容继承核对及当前哈希，不沿用旧的逐字节复制措辞；`second_set_initial_coverage.json` 删除本地构题清单哈希映射。旧字面量与旧摘要均保留在本地归档，原始审核结论不变。

## 第一套

- [first_set_reviews.jsonl](first_set_reviews.jsonl)：256 条逐题来源、选项、金标、图片及盲审/处置记录。历史哈希链绑定的是原审核输入；本次仅更新引用名称和路径。
- [first_set_carryover.json](first_set_carryover.json)：整理后的内容不变核对。题干、选项、金标和标签按声明的重命名逐字段核对；261 张图逐字节不变，文件列表给出整理后的 SHA-256。

## 第二套：最终状态与逐条证据

- [review_scope.json](review_scope.json)：最终 543 条的覆盖范围、标签与组统计、复用、审核口径及局限。
- [second_set_completion_summary.json](second_set_completion_summary.json)：74 条初始保留记录和 469 条新增记录的合计、标签、组大小、来源槽位、复用和审核口径。
- [second_set_completion_ledger.jsonl](second_set_completion_ledger.jsonl)：221 个补全槽位的处置、理由和自查状态；这是构题记录，不是独立盲审。
- [second_set_self_reviews.jsonl](second_set_self_reviews.jsonl)：469 条新增记录的同构题者单轮非盲自查，逐条明确 `independent_blind_review_performed=false`。
- [second_set_deleted_claims.jsonl](second_set_deleted_claims.jsonl)：构建中删除的 3 条候选记录及删除原因。被删除记录使用 `deleted-claim-*` 编号，不进入正式计分集。
- [second_set_initial_blind_reviews.jsonl](second_set_initial_blind_reviews.jsonl)：初始 74 条阶段的 80 次独立盲审调用记录，保留 superseded 标记。
- [second_set_initial_group_reviews.jsonl](second_set_initial_group_reviews.jsonl)：文件名沿用初始阶段，但内容实际包含 `batch_001` 至 `batch_032` 及 `completion_001` 至 `completion_032` 共 64 批，覆盖最终 207 个组及 45 条独立记录；它不是只覆盖初始 74 条的历史快照。

## 第二套：初始 74 条阶段快照

以下文件记录 74 条初始保留记录的构建与验收；它们不自动覆盖补全后的最终状态。

- [second_set_initial_coverage.json](second_set_initial_coverage.json)：初始批次覆盖、既有独立审核匹配、组聚合与阶段统计。旧本地构造清单的哈希仅保存在本地归档，不在此重复发布。
- [second_set_initial_interpretation.json](second_set_initial_interpretation.json)：初始 74 条阶段的范围解释、限制和是否通过该阶段审核。
- [second_set_initial_reuse_design.json](second_set_initial_reuse_design.json)：初始阶段的来源复用敏感性设计及结构计数。
- [second_set_initial_construction.jsonl](second_set_initial_construction.jsonl)：初始 32 个构题批次的材料与自审/复核记录。

## 来源处置与节选

- [source_dispositions.jsonl](source_dispositions.jsonl)：2395 条候选来源的处置台账。未审核储备、时间放弃和医学排除分开标记；未入选的隐私排除记录不留原帖编号，仅留不可逆内部编号、风险和依据。
- [source_excerpt_manifest.json](source_excerpt_manifest.json)：`sources/reviewed_excerpts.jsonl` 的记录数、类型与当前 SHA-256。

历史审核中的部分哈希和预览路径描述的是原始本地材料，字段和工作流名词不在本次改名范围内任意重写。当前包的身份与完整性只由根 `MANIFEST.json` 及其外部接受的 SHA-256 决定。
