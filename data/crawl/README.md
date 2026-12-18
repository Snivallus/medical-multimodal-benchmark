# v6 已审核来源节选

`sources.jsonl` 为正式入选病例的去标识化审核节选，包含原始 URL、网页校验值、基础临床摘要、已清洗客观所见及证据摘要。`archive_kind=reviewed_deidentified_extract`，不是完整或逐字原网页。病例文本原始来源均为 `original`；客观所见的原文提取、报告 OCR 与 Agent 阅图补充分开记录在 `data/benchmark/audits/first_set.jsonl`。征象题不提供所见评测条件。

原始 HTML、未清洗报告/OCR、原图及全量上游数据仅在本地忽略目录。v5 的 100 例爬取材料不再作为 v6 入口，可由 `benchmark-v5` 取回。唯一题库和最终图片在 [data/benchmark](../benchmark/README.md)。来源 URL 可能关联原帖答案或身份信息，均不进入模型或盲审输入。G2 已自主验收；最终复核与返修记录见 [最终审计](../../handoff/v6/audits/final.md)，无正式评测分数。
