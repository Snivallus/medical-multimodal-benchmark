> 历史 v5 说明：下文命令与计数不适用于当前 v6。v6 尚未正式评测，入口与状态见仓库 README；本地 GPU 批跑入口已停用，历史实现由 benchmark-v5 取回。

# v5 本地 GPU 小型 VLM 结果(待补)

v5 数据与本地评测代码已迁移完成. 当前没有 v5 的 GPU 三轮结果; v4 的结果已从
当前树移除, 可由 Git tag `benchmark-v4` 取回.

## 产出约定

本地三个模型按 `r1`、`r2`、`r3` 各跑一轮, 每轮包含诊断三变体和冲突两条件:

- `r<N>/<model>/items.jsonl`: $300$ 行诊断结果;
- `conflicts.jsonl` 与 `conflicts_text_only.jsonl`: 各 $285$ 行可计分冲突结果;
- `conflicts_quarantined.jsonl` 与 `conflicts_text_only_quarantined.jsonl`:
  各 $15$ 行隔离记录, `audit_only` 为 `true`, 不进入准确率;
- 顶层 `summary.md`: 三轮汇总, 由 `pool_repeats.py` 生成;
- 顶层 `run_manifest.json`: 模型、revision、GPU、并行设置、重复次数和代码提交.

## 复现

在 GPU 机器上按 [`../../../src/local_vlm_eval/README.md`](../../../src/local_vlm_eval/README.md)
准备环境, 运行三轮后汇总:

```bash
python src/cfff_eval/pool_repeats.py --root data/eval_results/local_vlm
```

本地模型与 CFFF 的三个模型不是同一组, 不要混合计算或直接横向比较. 结果同样只做
assistant pilot 复核, 没有独立临床专家确认.
