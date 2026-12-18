> 历史 v5 说明：下文命令与计数不适用于当前 v6。v6 尚未正式评测，入口与状态见仓库 README；本地 GPU 批跑入口已停用，历史实现由 benchmark-v5 取回。

# v5 CFFF 评测结果(待补)

v5 数据与 CFFF 评测代码已经冻结. CFFF 三轮评测当前暂停, 本目录尚无 v5 结果;
v4 的一轮结果已从当前树移除, 可由 Git tag `benchmark-v4` 取回.

## 产出约定

CFFF 三个模型按 `r1`、`r2`、`r3` 各跑一轮, 每轮都包含诊断三变体和冲突两条件:

- `r<N>/<model>/items.jsonl`: $300$ 行诊断结果;
- `r<N>/<model>/conflicts.jsonl` 与 `conflicts_text_only.jsonl`: 各 $285$ 行
  可计分冲突结果;
- `r<N>/<model>/conflicts_quarantined.jsonl` 与
  `conflicts_text_only_quarantined.jsonl`: 各 $15$ 行隔离记录, `audit_only`
  为 `true`, 不进入准确率;
- 顶层 `summary.md`: 三轮汇总, 由 `pool_repeats.py` 生成.

## 复现

```bash
python src/cfff_eval/run_eval.py --model glm-5.3-flash --repeats 3 --workers 6 \
    --max-tokens 16384
python src/cfff_eval/pool_repeats.py --root data/eval_results/cfff
```

结果行中的 `dataset_version` 应为 `v5`, 且 `dataset_sha256` 应与当前
`data/benchmark/items.jsonl` 或 `conflict_items.jsonl` 一致.

## 解释边界

诊断题全部 $100$ 道进入描述性统计, 其中 $7$ 道保留 `pilot_quality_limited`
标记并另报敏感性分析. 冲突题 $285$ 条可计分, $15$ 条隔离. 质量与冲突修复均由
`assistant_visual_screen` 复核, `expert_adjudicated: false`, 没有独立临床专家
确认.
