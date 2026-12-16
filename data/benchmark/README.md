# Benchmark v5: 中文真实病例图文诊断评测集

`data/benchmark/` 是冻结的 v5 数据. 克隆仓库即可评测, 不依赖爬虫或上游全量语料.
v4 的数据和结果保留在 Git tag `benchmark-v4`; v5 是当前唯一 canonical 版本.

## 数据内容

- $100$ 道不定项选择题: $92$ 道一个正确项, $8$ 道两个正确项; 每题统一
  A–E 五个选项, 含 $3$–$4$ 个干扰项, 配 $1$–$4$ 张图.
- 这 $100$ 题中有 $7$ 道保留 `pilot_quality_limited` 标记; 另有 $93$ 道为
  `ready`.
- $300$ 条图文冲突候选记录: $95$ 组、$285$ 条可计分, 支持、反驳、信息不足各
  $95$ 条; 另有 $5$ 组、$15$ 条保留隔离标记, 不进入准确率分母.
- $100$ 个源病例的原文(`cases.jsonl`), 供 `text_a` 变体使用.
- $174$ 张被引用题图与 `MANIFEST.json` 中的计数、字节数和 `sha256`.

```text
data/benchmark/
├── items.jsonl            # 100 道诊断题
├── conflict_items.jsonl   # 300 条冲突候选记录
├── cases.jsonl            # 100 个源病例
├── images/<case>/         # 174 张被引用的图片
├── MANIFEST.json          # 文件计数与 sha256
├── format.md              # 五选项格式修订与 v5 修复说明
└── audits/v4_distractor_audit.jsonl
```

## v5 修复

v5 对 v4 的问题做了有限修复, 不引入新病例:

- 重新抓取 $9$ 个质量受限病例的来源图片. `iiyi-v2-0965` 补入同来源的轴位 T2 图,
  `iiyi-v2-2091` 补入两张裁去身份信息的冠状位骨窗图, 两题改为 `ready`.
- `iiyi-0032`、`iiyi-0036`、`iiyi-0072`、`iiyi-0082`、`iiyi-0080`、`iiyi-0113`、
  `iiyi-v2-0013` 的来源没有提供能解决原限制的新图, 或新图带有答案文字、术后或
  病理信息, 因此继续保留 `pilot_quality_limited`.
- 保留原冲突题的文本锚点, 重做四个隔离组: `pair-v2-0014`、`pair-v2-0016`、
  `pair-v2-0057`、`pair-v2-0072`; 其 $12$ 条记录恢复为 `pilot_screened`.
  其余五个组 `pair-v2-0002`、`pair-v2-0025`、`pair-v2-0059`、`pair-v2-0061`、
  `pair-v2-0071` 仍有 $15$ 条隔离记录.
- 修复后的审查仍是 `assistant_visual_screen`, `expert_adjudicated: false`;
  不宣称独立临床复核.
- 结果行中的 `dataset_version` 已改为 `v5`. v4 的一轮结果与 v5 不可混用.

## 格式修订

v4 在内容修订后统一为 A–E 五个选项, 并给 $92$ 道单正确题各补入一个干扰项,
消除了"选项数等于正确项数加 $3$"的格式线索. v5 不改变选项集, 只处理上述质量
问题和冲突题. 详细记录见 [`format.md`](format.md).

## 评测口径

三种诊断条件只替换证据:

| 变体 | 输入 |
| --- | --- |
| `photo` | 图片 + 去诊断化文本(主评测) |
| `text_b` | 只给去诊断化文本(遮图, 图像必要性主对照) |
| `text_a` | 病例原文(保留影像结论, 遮图, 严格对照) |

单题得分为部分给分加错选扣分; `photo - text_b` 的配对差值见结果说明. 冲突任务有
支持、反驳、信息不足三类标签. 每轮完整执行 $100$ 道诊断题和 $300$ 条冲突记录;
其中 $285$ 条可计分冲突记录进入主统计, $15$ 条隔离记录只作审计输出.

## 已知限制

- 尚无独立临床专家复核; 模型内部审核不能替代临床裁定.
- $7$ 道 `pilot_quality_limited` 题保留在描述性统计中, 报告另列排除后的敏感性
  分析.
- 冲突题 $5$ 组、$15$ 条隔离, 不进入准确率分母.
- v4 的干扰项审核由模型完成; v5 的质量与冲突修复仅为 assistant pilot 复核.
- 当前仓库不含原始网页 HTML; 爬取结果以 [`../crawl/`](../crawl/) 的 JSON 和图片
  为准.

## 验证与结果

```bash
python src/cfff_eval/freeze_data.py --verify
python src/cfff_eval/check_conflict_pairs.py
python -m unittest discover -s src/cfff_eval -p "test*.py"
```

v5 的 CFFF 与本地 GPU 三轮评测尚未完成; 产出约定见
[`../eval_results/cfff/README.md`](../eval_results/cfff/README.md) 和
[`../eval_results/local_vlm/README.md`](../eval_results/local_vlm/README.md).
v4 结果可由 Git tag `benchmark-v4` 取回.
