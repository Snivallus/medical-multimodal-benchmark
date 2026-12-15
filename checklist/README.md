# 100 道诊断题独立审阅清单

本目录用于让 GPT/Codex 对 100 道诊断题逐题给出独立审阅建议。课程原规则限制闭源大模型；本次仅为核查，已获教师明确允许使用 GPT/Codex。最终删除、修改或保留仍由用户确认，不由本目录自动执行。

## 目录

- [review_checklist.md](review_checklist.md)：唯一的 checklist，包含 100 题；审阅者直接修改这里。
- [sources/README.md](sources/README.md)：CFFF 原文、助手预复核、测量字段和图片哈希的来源说明。
- [CFFF 原始结果](sources/cfff_audit_raw.jsonl)：CFFF 三模型原始输出。
- [助手预复核](sources/assistant_pre_review.jsonl)：助手预复核记录。
- [测量字段](sources/item_metrics.csv)：压缩后的测量字段。
- [图片哈希清单](sources/image_manifest.csv)：147 张诊断图的哈希清单。

图片没有复制，统一用 `../bench/data/images/...` 引用；交接时需保留仓库结构。

## 审阅操作

1. 先读 `review_checklist.md` 顶部说明。
2. 逐题先独立看题干、选项和全部图片，再看 CFFF 摘要与助手预复核。
3. 只改每题末尾“独立审阅建议”中的一个复选框和“理由”行；不要改题干、选项、图片、表格、标签或其他字段。
4. “保留、修改、删除”只勾一项。选“修改”时在理由中写清具体改法；原题内无法修复时选“删除”。
5. 仅依据本目录中的材料和图片，不联网；不引入外部病例。多选题的金标允许包含多个正确项。
6. 理由写具体依据（题干、选项、图号或 CFFF 条目）；证据不足时直接写明，不要编造。
7. 结果只是独立建议，不是最终决定；最终确认另做汇总。

## 决定含义

- **保留**：题目已达到“图像必要、图像质量足够、金标与选项无明显问题”的要求，无需改动。
- **修改**：可在原题内通过换图/裁图、改题干、改选项或改金标等局部操作修复；必须写清改什么。整体换病例不属于这里的“修改”。
- **删除**：无法在原题内通过局部修改达到要求，或题目不应继续作为图像必要的诊断题。

## 证据标签

### CFFF 摘要

- **遮图轮**：CFFF 只看题干和选项、不看图片时的 `text_only_answerable` 结果；`yes` 表示文字已足够，`partial` 表示部分可推断，`no` 表示不足以作答；方括号内是模型推断的选项。若该格出现“文本问题”，是同一轮的 `leak` 等文本问题。
- **图像轮**：模型的 `verdict`/`severity`。
- **图像必要性**：模型的 `image_necessary`。
- **金标支持**：模型的 `gold_supported`；括号中的 `+B` 等是模型认为也成立的额外正确项。
- **关键问题**：`硬:` 为 hard issues，`软:` 为 soft issues，括号内是 severity。摘要表只列硬伤和最多两条软问题，完整理由和证据见 `sources/cfff_audit_raw.jsonl`。
- `DS*`：DeepSeek 的图像轮低可信，仅存查；其文本轮仍保留在表中。

CFFF 原始模型为 GLM-5.3-Flash、Qwen3.8-27B、DeepSeek-V4-Flash；`prompt_version=audit-v3-pilot`。完整原文按 `item_id` 检索。

### 助手预复核

助手预复核只覆盖 A 类 29 题，不是本次 GPT/Codex 的结论，也不等于删除决定：

- `confirmed`：风险线索成立。
- `likely`：倾向成立，但关键部分未完全核实。
- `unclear`：现有信息不足。
- `refuted`：模型提出的具体图像缺陷不成立。
- `likely_refuted`：倾向不成立，但证据有限。

B/C 类 71 题在该字段明确写“未逐图预复核”。

### 既有标签

- `P1/P2/P3`：此前综合复核优先级。P1=A 类或图像必要性高风险；P2=B 类或图像必要性中风险或改写敏感中/高；P3=其余。
- `审计 A/B/C`：此前质量审计分级。A 合并硬伤、金标或图像必要性 `no`、文本泄漏、两个可图模型都判 text-only yes、额外正确项、质量受限等；B 为非 A 但有 text-only yes、gold partial/unclear、image_necessary partial/unclear 或至少一个可图模型三次 text_b 全对；C 为其余。
- `状态`：`ready` 为既有题库的就绪状态；`pilot_quality_limited` 为既有质量受限标记，题内附原受限说明。
- `图像必要性风险`、`改写敏感`：此前的启发式分层，只作线索。
- **助手预复核**：另见上节，仅 A 类。

### 测量

- `v3 photo`/`text_b`：GLM/Qwen 各三次的平均分；`text_b` 是遮图条件。
- `双模型 text_b 3/3`：GLM、Qwen 是否都在三次遮图下全对。
- `置换 G0/Q1`：换图后答案是否翻转；`1`=翻转，`0`=不变，`NA`=原图无多数。
- `改写敏感`：语义改写评测的风险分层；`photo`/`text_b` 的细分见 `sources/item_metrics.csv`。

## 边界

- 本清单只覆盖 100 道诊断题，不含冲突题。
- CFFF 和助手判断都只是既有证据，不是最终结论；它们可能存在噪声或错误。
- 图片是题库 `bench/data/images/` 的引用，不在本目录内复制；哈希见 `sources/image_manifest.csv`。
- 如审阅后要重建清单，请先备份 Codex 的勾选和理由，避免覆盖结果。
