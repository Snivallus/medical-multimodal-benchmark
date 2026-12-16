# v4 五选项题库 CFFF 初测（1 次重复）

本目录是 v4 格式修订后的第一次 CFFF 实测。它不是旧 v3 三次重复基线的替代：
v4 改了 92 道题的选项集合并统一为 5 项，旧版分数和置信区间不能直接套到当前题面。

## 数据与文件

- 诊断题：[`../../benchmark/items.jsonl`](../../benchmark/items.jsonl)，100 题。
- 冲突题：[`../../benchmark/conflict_items.jsonl`](../../benchmark/conflict_items.jsonl)，
  默认 273 条可计分记录（另 27 条隔离）。
- 结果：`r1/<model>/{items.jsonl, conflicts.jsonl, conflicts_text_only.jsonl}`。
- 聚合表：[`summary.md`](summary.md)。

## 运行设置

- 模型：`glm-5.3-flash`、`qwen3.8-27b`、`deepseek-v4-flash`，CFFF 平台。
- 诊断题：`photo` / `text_b` / `text_a` 三个变体各 1 次，100 题全覆盖；贪心解码
  （temperature 0）。
- 冲突题：`photo` 与 `text_only` 两种条件各 1 次；默认过滤隔离组。
- 运行命令（根 `.env` 提供 `CFFF_*` 配置，真实密钥不入库）：

```bash
python src/cfff_eval/run_eval.py --model <model> --repeats 1 --workers 6 \
    --max-tokens 16384 --results-dir data/eval_results/cfff
python src/cfff_eval/pool_repeats.py --root data/eval_results/cfff
```

## 诊断题

| 模型 | `photo` | `text_b` | `text_a` | $\Delta\mathrm{acc}$ | 95% CI | 排除 9 道质量受限题后的 $\Delta$ |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| `glm-5.3-flash` | 0.810 | 0.615 | 0.865 | **+0.195** | [+0.085, +0.300] | +0.181（n=91） |
| `qwen3.8-27b` | 0.685 | 0.585 | 0.865 | **+0.100** | [-0.010, +0.200] | +0.088（n=91） |
| `deepseek-v4-flash` | 0.400 | 0.380 | 0.825 | **+0.020** | [+0.000, +0.050] | +0.022（n=91） |

- 逐题 `Δ>0 / =0 / <0`：GLM 28 / 64 / 8；Qwen 19 / 72 / 9；DeepSeek 2 / 98 / 0。
- 三个模型的平均 `photo` 都高于 `text_b`，但 Qwen 的区间跨 0，DeepSeek 只提升 2 题；
  本轮只能作为方向性证据，不能据此把图像必要性视为已经证明。
- GLM 的 6 条截断记录已用 32768 token 预算补跑，诊断文件三变体各 100 行、无截断；
  冲突文件仍有 1 条截断，按协议计 0 分。
- 9 道 `pilot_quality_limited` 题保留在 100 题描述性统计中，并在报告中单列排除后的结果。
- `text_a` 使用源病例原文，保留影像结论；`photo` 与 `text_a` 的差距不是纯图像效应。

## 冲突题

| 模型 | `photo` 准确率 | `text_only` 准确率 | n |
| --- | ---: | ---: | ---: |
| `glm-5.3-flash` | 0.733 | 0.337 | 273 / 273 |
| `qwen3.8-27b` | 0.692 | 0.333 | 273 / 273 |
| `deepseek-v4-flash` | 0.326 | 0.333 | 273 / 273 |

- 三类均衡时随机水平为 0.333。GLM 和 Qwen 的图像条件高于随机，文本条件接近随机；
  DeepSeek 两种条件都接近随机，图像轮低可信。
- GLM 冲突文件仍有 1 条回答被 token 截断，按协议计 0 分；Qwen、DeepSeek 无截断或排除。
- 273 条来自 91 个可计分组；9 个原反驳证据不足的组仍整组隔离，不计入准确率。

## 与旧基线的关系

旧版基线使用 3 次重复和每题 3 个干扰项的题面，已在重组时退出当前仓库（可从 git 历史
查看）。v4 是 1 次重复、92 题新增干扰项并统一 5 选项的题面，构造和题面都不同，不能把
分差直接解释为模型能力变化。要做稳定的前后比较，应在 v4 上再跑 2 次重复，并报告翻转率。

## 可追溯性与限制

- v4 的 92 个新增干扰项及逐项图片审核：见
  [`../../benchmark/FORMAT.md`](../../benchmark/FORMAT.md) 与
  [`../../benchmark/audits/v4_distractor_audit.jsonl`](../../benchmark/audits/v4_distractor_audit.jsonl)。
- 尚无独立临床专家复核；模型内部审核不等同于对整套题面的重新审计。
- 当前结果行内的 `dataset_version` 字段仍为历史标签 `v2`；本次整理没有改写逐题结果文件。
