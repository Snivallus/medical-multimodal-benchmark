# 来源索引与已审核节选

本目录保留两类互补证据，均不进入模型安全输入。

- [index.jsonl](index.jsonl)：第一套 256 个来源病例的原始 URL（`source_url`）、检索落地 URL（`retrieved_url`）、抓取时间（`fetched_at`）、当时页面字节的 `html_sha256` 和文本来源类型。抓取器优先访问 `retrieved_url`，失败时回退到 `source_url`。
- [reviewed_excerpts.jsonl](reviewed_excerpts.jsonl)：第一套 256 个病例的已审核去标识化节选，含 URL、网页校验值、基础临床文本、客观所见及证据摘要。`archive_kind=reviewed_deidentified_extract`，不是完整或逐字原网页。

`index.jsonl` 用于重抓原始网页证据；`reviewed_excerpts.jsonl` 是当前题目的审核证据，不是重抓目标。第一套审核记录中的临床文本、所见和证据与本目录逐条对应，图片哈希只对应成品图。原始 HTML、未清洗报告、原始图片和逐条原始运行材料均不入库。

来源 URL 可能关联原帖答案或身份信息，不能发送给待测模型或盲审输入。网页会变化；重抓时比较记录的 `html_sha256`，变化应记录为 `changed` 及新旧哈希，不能覆盖原清单或伪称字节一致。抓取器只写调用者显式指定的独立输出目录。

[source_excerpt_manifest.json](../audits/source_excerpt_manifest.json) 绑定当前节选文件；其哈希随清单冻结。来源统计、未使用来源及复用限制见 [数据说明](../README.md) 和 [审核范围](../audits/review_scope.json)。
