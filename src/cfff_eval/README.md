# CFFF 评测代码

本目录实现对 $100$ 道诊断题和 $300$ 条冲突候选记录的评测、修补与汇总. 当前数据
版本为 v5: 诊断题全部保留, 冲突记录中 $285$ 条可计分, $15$ 条隔离.

## 文件

```text
evaluate.py          # 三个诊断变体与图文冲突评测
llm.py               # 兼容导入层, 客户端实现在 ../common/cfff.py
medical.py           # 模态、诊断解析和得分规则
run_eval.py          # 按重复目录运行一个模型的诊断和冲突评测
repair_eval.py       # 删除失败/截断行后按更大 token 预算补跑
pool_repeats.py      # 跨重复合并结果并生成 summary.md
report_eval.py       # 单次结果汇总(同时提供 pool_repeats 使用的统计函数)
audit_items.py       # 从逐题结果筛选文本可答、图不可答的候选
freeze_data.py       # 重建/校验 data/benchmark/MANIFEST.json
check_conflict_pairs.py  # 校验冲突题跨病例配对与隔离组
test_data_snapshot.py    # 数据快照回归测试
test_quality_controls.py # 隔离/低清质量规则回归测试
```

## 配置

真实配置文件是仓库根 `.env`(被 git 忽略), 字段示例见
[`../../.env.example`](../../.env.example). 客户端优先读取 `CFFF_BASE_URL`、
`CFFF_API_KEY`、`CFFF_MODEL`, 同时兼容 `LLM_BASE_URL`、`LLM_API_KEY`、
`LLM_MODEL`. 本地 vLLM 端点(无 CFFF 配置时)仍可使用 `LLM_*` 或 `--base-url`、
`--api-key` 直接指定.

## 常用命令

在仓库根目录运行:

```bash
# 先校验冻结数据
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py

# v5 CFFF 三轮; 默认就是 --repeats 3
python src/cfff_eval/run_eval.py --model glm-5.3-flash --repeats 3 --workers 6 \
    --max-tokens 16384

# 只跑一次
python src/cfff_eval/run_eval.py --model glm-5.3-flash --repeats 1 --workers 6 \
    --max-tokens 16384 --results-dir data/eval_results/cfff

# 三轮汇总(诊断与冲突都汇总)
python src/cfff_eval/pool_repeats.py --root data/eval_results/cfff

# 单次评测/冒烟
python src/cfff_eval/evaluate.py --variants photo,text_b --limit 5 \
    --output data/eval_results/cfff/_scratch/glm-5.3-flash/items.jsonl

# 隔离冲突题的只审计输出(不计准确率)
python src/cfff_eval/evaluate.py --mode conflicts \
    --conflict-eligibility quarantined --output .tmp/quarantined.jsonl

# 回归测试
python -m unittest discover -s src/cfff_eval -p "test*.py"
```

## 输出约定

每个模型的每轮结果位于 `data/eval_results/cfff/r<N>/<model>/`:

- `items.jsonl`: $100$ 题乘 $3$ 个变体, 共 $300$ 行.
- `conflicts.jsonl` 与 `conflicts_text_only.jsonl`: 各 $285$ 行可计分记录.
- `conflicts_quarantined.jsonl` 与 `conflicts_text_only_quarantined.jsonl`:
  各 $15$ 行隔离记录, 只作审计, 不进入准确率.
- 两组冲突文件合起来覆盖全部 $300$ 条候选记录. 审计行的 `audit_only` 为
  `true`, `dataset_version` 为 `v5`.

`evaluate.py` 直接运行时的默认输出是隔离目录
`data/eval_results/cfff/_scratch/<model>/`, 不会覆盖冻结结果. `run_eval.py`
通过显式 `rN` 路径写入, 其 `--results-dir` 默认是 `data/eval_results/cfff`.
结果行、summary 和日志的约定见
[`../../data/eval_results/cfff/README.md`](../../data/eval_results/cfff/README.md).

## 结果与限制

- v5 有 $7$ 道 `pilot_quality_limited` 诊断题和 $5$ 组隔离冲突题; 它们没有被
  称为临床金标.
- 现有质量审查与冲突审查均为 `assistant_visual_screen`,
  `expert_adjudicated: false`; 尚无独立临床专家复核.
- 运行后的结果文件约定见 [`../../data/eval_results/cfff/README.md`](../../data/eval_results/cfff/README.md).
- 本地 GPU 小型 VLM 的脚本为 `../local_vlm_eval/run_vlm_eval.py`; 用法、依赖和
  模型准备见 [`../local_vlm_eval/README.md`](../local_vlm_eval/README.md). 本地与
  CFFF 使用不同模型, 不要混合计算或直接横向比较.
