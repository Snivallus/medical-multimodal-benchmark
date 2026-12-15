# sources 来源说明

本目录是 `review_checklist.md` 的中转证据包，不是最终裁决。

## 文件

- `cfff_audit_raw.jsonl`：CFFF API 审查的原始结果，共 603 行。包含失败/重跑行；主清单按 `(model, round, item_id)` 取最后一条 `parsed` 非空的结果，共 600 个成功键。模型：DeepSeek-V4-Flash, GLM-5.3-Flash, Qwen3.8-27B。`prompt_version`：audit-v3-pilot。
- `assistant_pre_review.jsonl`：100 道题的助手预复核记录。`reviewed=true` 只覆盖 A 类 29 题，`status`/`note` 来自既有预复核；其余 71 题保留为空，表示未逐图预复核。
- `item_metrics.csv`：主清单“既有标签”和“测量”行所用的压缩字段。包括 v3 三次重复、图像置换、语义改写、质量受限和审计标签等。
- `image_manifest.csv`：100 道题实际使用的 147 张图片清单，含路径、SHA256、字节数和尺寸。图片本体不复制，仍在 `bench/data/images/`。

## 边界

- 只覆盖 100 道诊断题，不包含 100 组冲突题。
- CFFF 结果是模型判断，不是临床金标准；DeepSeek 的图像轮在既有复核中被判为低可信，只作记录。
- 助手预复核只覆盖 A 类 29 题，且不是本次 GPT/Codex 的审阅结论。
- 清单中的图片以 `../bench/data/images/...` 相对链接引用；交接时需保留仓库目录结构。
- 没有在本目录放生成脚本或旧报告；源文件保留在本目录，主清单由这些字段和 CFFF 结果汇总。
