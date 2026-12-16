# CFFF 评测代码

本目录实现对 100 题诊断任务和 300 条冲突候选记录（默认评分 273 条）的评测、修补与汇总。

## 文件

```text
evaluate.py          # 三个诊断变体与图文冲突评测
llm.py               # 兼容导入层，客户端实现在 ../common/cfff.py
medical.py           # 模态、诊断解析和得分规则
run_eval.py          # 按重复目录运行一个模型的诊断/冲突评测
repair_eval.py       # 删除失败/截断行后按更大 token 预算补跑
pool_repeats.py      # 跨重复合并结果并生成 summary.md
report_eval.py       # 单重复逐模型汇总（同时提供 pool_repeats 使用的统计函数）
audit_items.py       # 从逐题结果筛选文本可答、图不可答的候选
freeze_data.py       # 重建/校验 data/benchmark/MANIFEST.json
check_conflict_pairs.py  # 校验冲突题跨病例配对与隔离组
test_data_snapshot.py    # 数据快照回归测试
test_quality_controls.py # 隔离/低清质量规则回归测试
```

## 配置

真实配置文件是仓库根 `.env`（被 git 忽略），字段示例见 [`../../.env.example`](../../.env.example)。
客户端优先读取 `CFFF_BASE_URL` / `CFFF_API_KEY` / `CFFF_MODEL`，同时兼容
`LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`。本地 vLLM 端点（无 CFFF 配置时）仍可使用
`LLM_*` 或 `--base-url`、`--api-key` 直接指定。

## 常用命令

在仓库根目录运行：

```bash
# 先校验冻结数据
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py

# 当前 v4 结果是一轮重复；新跑一个模型会写入 data/eval_results/cfff/rN/
python src/cfff_eval/run_eval.py --model glm-5.3-flash --repeats 3 --workers 6 \
    --max-tokens 16384

# 只跑一次
python src/cfff_eval/run_eval.py --model glm-5.3-flash --repeats 1 --workers 6 \
    --max-tokens 16384 --results-dir data/eval_results/cfff

# 跨重复汇总
python src/cfff_eval/pool_repeats.py --root data/eval_results/cfff

# 单次评测/冒烟
python src/cfff_eval/evaluate.py --variants photo,text_b --limit 5 \
    --output data/eval_results/cfff/_smoke/items.jsonl

# 回归测试
python -m unittest discover -s src/cfff_eval -p "test*.py"
```

`evaluate.py` 直接运行时的默认输出是隔离目录
`data/eval_results/cfff/_scratch/<model>/`（忽略，不会覆盖冻结结果）；`run_eval.py`
通过显式 `rN` 路径写入，其 `--results-dir` 默认是 `data/eval_results/cfff`。
结果行、summary 和日志的约定见
[`../../data/eval_results/cfff/README.md`](../../data/eval_results/cfff/README.md)。

## 结果与限制

- 现有结果只有 1 次重复；不要和已移出当前树的旧 3 次重复基线直接比较。
- 9 道 `pilot_quality_limited` 题不用于图像必要性的强结论。
- 冲突题 9 组（27 条）隔离，默认不计入准确率。
- 结果行中的 `dataset_version` 仍是历史标签 `v2`，本次目录整理没有改动逐题结果。
- 本地 GPU VLM 的脚本已迁移到当前仓库结构并复用本目录的 `evaluate.py`，用法、依赖和
  模型准备见 [`../local_vlm_eval/README.md`](../local_vlm_eval/README.md)。本地结果
  与 CFFF 结果是不同模型，不要混合计算或直接横向比较。
