# Benchmark v4：中文真实病例图文诊断评测集

`data/benchmark/` 是冻结的 v4 数据，clone 后即可评测，不依赖爬虫或上游全量语料。

## 数据内容

- **100 道不定项选择题**：92 道一个正确项，8 道两个正确项；每题统一 A–E 五个选项，
  含 3–4 个干扰项，配 1–4 张图。
- **300 条图文冲突候选记录**：默认评分 273 条（支持、反驳、信息不足各 91 条）；
  9 组（27 条）因原反驳证据不足整组隔离。
- **100 个源病例的原文**（`cases.jsonl`），供 `text_a` 变体使用。
- **172 张题图**与 `MANIFEST.json` 中的计数、字节数和 sha256。

```text
data/benchmark/
├── items.jsonl            # 100 道诊断题
├── conflict_items.jsonl   # 300 条候选冲突记录
├── cases.jsonl            # 100 个源病例
├── images/<case>/         # 172 张被引用的图片
├── MANIFEST.json          # 文件计数与 sha256
├── FORMAT.md              # 五选项格式修订记录
└── audits/v4_distractor_audit.jsonl  # 新增干扰项的模型审核精简记录
```

## 格式修订

v4 在 9e5ce6 内容修订基础上完成：

- 92 道单正确题各补 1 个干扰项，8 道双正确题不增补；
- 统一为 A–E 五个选项，正确答案数为 1–2；
- 92 道单正确题按固定种子 2584 重排选项，8 道双正确题保持原顺序；
- 首位正确项分布 A22/B19/C22/D18/E19；全部正确项分布
  A22/B20/C23/D20/E23；新增干扰项位置分布 A18/B19/C19/D18/E18。

旧版每题固定 3 个干扰项，选项数会直接泄露正确项数量；统一为 5 项后不再有这条捷径。
详细修改记录和 92 个新增干扰项的逐条理由见 [`FORMAT.md`](FORMAT.md)。

新增干扰项由模型审核：glm-5.3-flash 覆盖全部 92 项，qwen3.8-27b 定向复核 16 项；
3 项被 GLM 标为 `also_correct=partial`，未被标为与金标重叠，最终均接受。逐项记录见
[`audits/v4_distractor_audit.jsonl`](audits/v4_distractor_audit.jsonl)。

## 评测口径

三种诊断条件只替换证据：

| 变体 | 输入 |
| --- | --- |
| `photo` | 图片 + 去诊断化文本（主评测） |
| `text_b` | 只给去诊断化文本（遮图，图像必要性主对照） |
| `text_a` | 病例原文（保留影像结论，遮图，严格对照） |

单题得分为部分给分加错选扣分；`photo - text_b` 的配对差值见结果说明。冲突任务有三类
标签（支持、反驳、信息不足），默认排除隔离组。

## 已知限制

- 尚无独立临床专家复核；模型内部审核不能替代临床裁定。
- 新增干扰项只有 glm-5.3-flash 全量审核，qwen3.8-27b 仅复核 16 项。
- 9 道 `pilot_quality_limited` 题保留在描述性统计中，报告另列排除后的敏感性分析。
- 冲突题 9 组（27 条）隔离，不进入准确率分母。
- v4 的 CFFF 结果只有 1 次重复，不能把小于历史噪声水平的差异当作模型能力差异。
- 当前仓库不含原始网页 HTML；爬取结果以 [`../crawl/`](../crawl/) 的 JSON 和图片为准。

## 验证与结果

```bash
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py
python -m unittest discover -s src/cfff_eval -p "test*.py"
```

CFFF 1 次重复初测见 [`../eval_results/cfff/README.md`](../eval_results/cfff/README.md)，
逐题结果在 [`../eval_results/cfff/r1/`](../eval_results/cfff/r1/)。
