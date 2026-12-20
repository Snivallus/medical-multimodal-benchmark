# Gemini 4 Hydrogen 第一、二套题：4096 输出上限的课程项目记录

本目录是人工整理、采用正式记录目录结构与报告 schema 的结果。**它不是**
`benchmark.records.publish` 自动发布的标准全矩阵批次；以下协议偏差是原始评测的一部分。

## 协议与范围

- 模型为 `google/gemini-4-hydrogen:batch`，由 Google Vertex 执行；这是 2026-12-20 的
  OpenRouter Batch 黑盒观测。
- 为适应课程项目余额，`max_completion_tokens` 从原计划的 8192 下调为 **4096**。其余
  `temperature=0`、`top_p=1`、`seed=0`、`reasoning.effort="medium"` 保持不变。这是
  独立的 4096 协议结果，不应与既有 8192 结果视为完全同条件。
- 只运行一个逻辑 round，包含两套题：
  - 第一套：完整 643 条中仅排除试跑已成功回答的 `item-0001` 两条请求
    （`clinical_only`、`clinical_image`），实际 **641** 条。分布为
    `clinical_only` 255、`clinical_image` 255、`clinical_findings` 131；
    `item-0001` 的 `clinical_findings` 仍包含在内。
  - 第二套：全部 367 条医学主张的两种条件，共 **734** 条
    （`clinical_only` 367、`clinical_image` 367）。试跑没有使用第二套题，因此这里
    没有排除项。
- 计划并完成 1,375 条。原全矩阵为 1,377 条，少的两条只是按设计未作答，未补造结果，
  也未把未作答计作模型零分。
- 受余额限制，按完整题目／主张切成六个顺序提交的不重叠子 Batch：
  第一套 214、214、213 条；第二套 246、244、244 条。它们是同一个逻辑 round 的
  提交分段，不能当作重复样本。

## 子 Batch、费用与解析结果

| 子集 | 分段 | Batch ID | 请求 | 完成/失败 | 终态解析 | 实际费用 (USD) |
| --- | --- | --- | ---: | ---: | --- | ---: |
| 第一套 | `chunk_01` | `batch-1797756035-ott0Dd8vtyei77CK0psZ` | 214 | 214 / 0 | 214 success | 0.74317125 |
| 第一套 | `chunk_02` | `batch-1797756501-IVxsuqJlUsS21yZMsjZg` | 214 | 214 / 0 | 214 success | 0.70440000 |
| 第一套 | `chunk_03` | `batch-1797756849-2vB3c1AEkv2MayafUzYq` | 213 | 213 / 0 | 213 success | 0.72099600 |
| 第二套 | `chunk_01` | `batch-1797758705-cZZCKUfeWCT9fckh9TeL` | 246 | 246 / 0 | 245 success；1 截断 | 0.67339200 |
| 第二套 | `chunk_02` | `batch-1797759113-mq0Hw84AcPp5fvqsJQ66` | 244 | 244 / 0 | 243 success；1 截断 | 0.64835325 |
| 第二套 | `chunk_03` | `batch-1797759646-TBFLyzbvdV5uMQHD8oIm` | 244 | 244 / 0 | 244 success | 0.62559150 |
| **合计** | | | **1,375** | **1,375 / 0** | **1,373 success；2 截断** | **4.11590400** |

合计 prompt 994,057 token、completion 898,763 token、总计 1,892,820 token；报告的费用是
六个子 Batch 最终 `usage.cost` 之和，不是按上限推算。

- HTTP 完成数 1,375、失败数 0；0 条技术错误。
- 1,373 条 `success`，其中 668 条严格 JSON、705 条经既有确定性包装归一化解析。
- **2 条 `truncated_unparseable`**，都是第二套 `clinical_image`：
  `claim-0479` 和 `claim-0002`。它们到 4096 上限时 `finish_reason=length`、可见
  content 为空，按既有协议是零分模型终态，不自动重试，也没有冒充技术错误剔除。
- 因此第二套两个条件的 coverage 都是 367/367；`clinical_image` 的格式失败率为
  2/367。第一套 641 条全部 success，无截断。

## 结果概览

第一套（全对率；括号为部分分）：

| 范围 | 条件 | 全对率 | 部分分 |
| --- | --- | ---: | ---: |
| 全部 | 纯文本 | 7.84% | 8.82% |
| 全部 | 加影像 | **94.51%** | **97.48%** |
| 诊断题 | 纯文本 | 8.46% | 10.38% |
| 诊断题 | 加影像 | **93.08%** | **96.35%** |
| 诊断题 | 加影像描述 | 100% | 100% |
| 征象题 | 纯文本 | 7.20% | 7.20% |
| 征象题 | 加影像 | **96.00%** | **98.67%** |

第一套整体影像−纯文本全对率差为 +86.67 个百分点；配对可用 255 对。第一套纯文本
255 条中 229 条返回空选项。详细分项、Macro-F1、混淆矩阵和分组指标以 `report.json` 为准。

第二套（367 条，两种条件各 367；截断按零分）：

| 条件 | Accuracy | Macro-F1 | 全对对照组的准确率 |
| --- | ---: | ---: | ---: |
| 纯文本（偏差／泄漏对照） | 2.18% | 2.06% | 0.00% |
| 加影像 | **93.19%** | **79.17%** | **83.82%** |

第二套纯文本条件是对照，不能把图文与纯文本之差直接解释为视觉增益；完整对照与分组
口径沿用原报告。输出上限 4096 已实际造成 2 条截断，这是本协议对结果的影响。

## 核验与文件

- 1,375 条原始结果行与 1,375 个计划任务一一对应；`custom_id` 无重复、无缺失、无额外行。
  六个请求载荷 SHA-256、六个原始结果数组 SHA-256 均分别与协议和作业记录一致。
- 1,375 条请求均为 `max_completion_tokens=4096`；公开图像 URL 全部固定在提交
  `16e3988f374249d802798313ef2312e1563bbc2d`，请求中没有 data URI 或 base64 图像。
- `run_manifest.json`、`report.json`、`round_1/results.json`、`round_1/report.json`
  沿用正式目录的 schema。报告由冻结数据的原有评分代码从实际结果重算。本目录由人工
  复制归档，未通过 `benchmark.records.publish` 的完整性门槛。
- 因两条第一套试跑请求按设计未作答，按原 1,377 槽位校验的 `report.json` 和
  `round_1/report.json` 为 `complete:false`；计划 1,375 条全部有终态结果，
  `completion_audit.json` 记录 `planned_scope_complete:true`、两条截断的任务键及其
  零分口径。
- `openrouter_protocols.json` 绑定两套任务、六段载荷摘要、图像提交、参数和一次性脚本
  SHA-256；`openrouter_sub_batches.json` 保存六个 Batch ID、用量、状态和摘要。
- `round_1/openrouter_results.json` 保存全部原始 Batch 行（含原始 assistant message、
  reasoning/details、finish reason、逐请求 usage 与错误字段），每条带 `subset` 与
  `chunk` 定位。`SHA256SUMS` 固定目录内其余文件字节。

这是一次单轮观察，不能把分段当重复样本计算轮间方差；课程项目把它作为修订协议下的
正式结果使用时，应同时说明：仅 4096 上限、第一套排除两条试跑请求、六段合并为一个
逻辑 round，以及两条第二套带图回答因上限截断计零。
