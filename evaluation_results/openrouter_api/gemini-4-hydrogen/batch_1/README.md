# Gemini 4 Hydrogen：第一套题、4096 输出上限的课程项目记录

本目录是人工整理、采用正式记录目录结构与报告 schema 的结果。它**不是**
`benchmark.records.publish` 自动发布的标准全矩阵批次；以下偏差是原始评测协议的一部分。

## 协议偏差

- 模型为 `google/gemini-4-hydrogen:batch`，固定 Google Vertex；仍是 2026-12-20 的 OpenRouter
  Batch 黑盒观测。
- 为适应当前余额，将 `max_completion_tokens` 从原计划的 8192 下调到 **4096**。其余
  `temperature=0`、`top_p=1`、`seed=0`、`reasoning.effort="medium"` 与既有协议一致。
  因此本批次是单独的 4096 协议结果，不能与既有 8192 结果视为完全同条件。
- 仅运行**第一套题**；第二套题未运行，相关指标为 N/A，不能据此给出完整双集合结论。
- 从第一套完整 643 个请求中排除试跑已经成功回答的两条：`item-0001` 的
  `clinical_only` 与 `clinical_image`。最终计划并完成 **641** 条；
  `clinical_only` 255、`clinical_image` 255、`clinical_findings` 131。
  `item-0001` 的 `clinical_findings` 仍包含在内。
- 只运行一个逻辑 round；但受余额约束，按完整病例切成三个不重叠、不遗漏的子 Batch：
  214、214、213 条。它们按顺序提交，只是同一个 round 的提交分段，不能当作三个重复样本。
- 因上述两条按设计未作答，原基准校验器按完整 643 槽位计算的 `report.json` 为
  `complete: false`：两个模式的 Overall 均为 expected 256、scored 255、unattempted 1。
  **计划的 641 条全部有终态回答并成功解析**，见 `completion_audit.json` 的
  `planned_scope_complete: true`；没有为排除项补造结果，也没有把未作答当作模型零分。

## 子 Batch 与实际费用

| 分段 | Batch ID | 请求 | 完成/失败 | Prompt token | Completion token | 费用 (USD) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `chunk_01` | `batch-1797756035-ott0Dd8vtyei77CK0psZ` | 214 | 214 / 0 | 144,090 | 169,361 | 0.74317125 |
| `chunk_02` | `batch-1797756501-IVxsuqJlUsS21yZMsjZg` | 214 | 214 / 0 | 146,680 | 158,504 | 0.70440000 |
| `chunk_03` | `batch-1797756849-2vB3c1AEkv2MayafUzYq` | 213 | 213 / 0 | 143,513 | 163,563 | 0.72099600 |
| **合计** | | **641** | **641 / 0** | **434,283** | **491,428** | **2.16856725** |

总计 925,711 token。费用来自各子 Batch 的最终 `usage.cost`，不是按上限推算。

## 核验结果与文件

- 641 条原始结果行与 641 个计划任务一一对应，`custom_id` 无重复、无缺失、无额外行；
  三个请求载荷的 SHA-256 均与协议记录一致，每个结果数组的 SHA-256 与对应作业一致。
- 641 条均为 `success`，`finish_reason` 全是 `stop`；0 条技术错误、拒答、格式失败或截断。
  其中 186 条为严格 JSON，455 条经既有确定性包装归一化解析。4096 上限在这 641 条中
  没有实际触发截断。
- 发送的 641 条均为 `max_completion_tokens=4096`；260 个图像部件全部指向固定提交
  `16e3988f374249d802798313ef2312e1563bbc2d` 的公开 GitHub URL，请求中没有 data URI
  或 base64 图像。
- `run_manifest.json`、`report.json`、`round_1/results.json`、`round_1/report.json`
  沿用既有运行、逐题与评分 schema。报告由冻结数据的原有评分代码从实际 641 行重算；
  本目录由人工复制归档，未通过 `benchmark.records.publish` 的完整性门槛。
- `openrouter_protocol.json` 绑定 641 条任务、三个载荷摘要、图像提交、模型参数和
  一次性整理脚本的 SHA-256。
- `openrouter_results.json` 保存全部原始 Batch 行（含原始 assistant message、
  reasoning/details、finish reason、逐请求 usage 与错误字段）；未成功的行若有也会
  原样保留，本批次没有此类行。
- `openrouter_sub_batches.json` 保存三个子 Batch 的 ID、状态、用量和摘要；
  `completion_audit.json` 区分原 643 槽位的正式校验状态与计划 641 条的执行完整状态。

本记录是一次单轮观察。课程项目可将其作为修订协议下的正式结果，但汇报时必须同时
注明：仅第一套题、4096 上限、排除两条试跑请求、一个逻辑轮由三个收费子 Batch 合并。
