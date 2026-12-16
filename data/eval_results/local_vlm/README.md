# 本地 GPU 小型 VLM v4 初测（1 次重复）

本目录是在本地 GPU 上用 vLLM 跑的 v4 benchmark 基线：三个目标模型各 1 次重复
（`r1`），诊断任务 `photo` / `text_b` / `text_a` 各 100 题，图文冲突任务
`photo` 与 `text_only` 各 273 条可计分记录。它与
[`../cfff/`](../cfff/) 是不同模型、不同运行方式的结果，不能混合计算或直接横向比较。

## 数据与文件

- 诊断题：[`../../benchmark/items.jsonl`](../../benchmark/items.jsonl)，100 题（300 行）。
- 冲突题：[`../../benchmark/conflict_items.jsonl`](../../benchmark/conflict_items.jsonl)，
  默认 273 条可计分记录（27 条隔离记录在评测前过滤，不计入准确率分母）。
- 结果：`r1/<model>/{items.jsonl, conflicts.jsonl, conflicts_text_only.jsonl}`。
- 汇总：[`summary.md`](summary.md)，由
  `python src/cfff_eval/pool_repeats.py --root data/eval_results/local_vlm` 生成。
- 运行元数据：[`r1/run_manifest.json`](r1/run_manifest.json)。
- 运行日志和尝试记录在 `r1/_logs/`（被 `.gitignore` 忽略，不进入提交）。

每个模型的三个结果文件均已核对：

| 文件 | 行数 | 唯一键 | excluded | truncated（最终） |
| --- | ---: | ---: | ---: | ---: |
| `items.jsonl` | 300 | 300 个 `(item_id, variant)`，三个变体各 100 | 0 | 0 |
| `conflicts.jsonl` | 273 | 273 个 `conflict_id` | 0 | 0 |
| `conflicts_text_only.jsonl` | 273 | 273 个 `conflict_id` | 0 | 0 |

- `dataset_sha256` 已与当前数据核对：`items.jsonl` 为
  `a2aa65a48c78a0933b52f30b538cab1df0547630df8a51df7554f040718c1800`，
  `conflict_items.jsonl` 为
  `cdd3de4623d4b9c68008a65f6e1d845b4292ea80782d9ede89248babe9309f82`。
- 结果行中的 `dataset_version` 按现有设计保持历史标签 `v2`；当前数据是 v4，
  没有修改 `DATASET_VERSION`，也没有改写数据标签。
- 273 条冲突结果来自 91 个可计分组；9 组（27 条）整组隔离，不进入准确率分母。

## 运行设置

通用设置：

- 模型：`qwen3-vl-8b-instruct`、`internvl3.5-8b`、`glm-4.1v-9b-thinking`。
- 运行时：vLLM 0.11.2、torch 2.9.0、transformers 4.57.6、requests 2.34.2、
  Pillow 13.0.0，Python 3.12，干净的机械盘虚拟环境
  （`/data/venvs/medbench-vllm`，仓库根 `.venv` 为软链接）。
- GPU：全部使用 2 张 RTX 3090（24GB）做 tensor parallel（`--tensor-parallel-size 2`），
  `--gpu-memory-utilization 0.9`、`--max-num-seqs 4`、`--workers 4`，
  `max-model-len 40960`、`max-tokens 16384`、`bfloat16`、greedy（temperature 0）。
- 图像：Qwen3-VL 与 InternVL3.5 使用各自原生预处理；GLM-4.1V 使用
  `--max-image-pixels 2500000`，原因见下。
- GPU 分配：Qwen3-VL 用 GPU 0/1，InternVL3.5 用 GPU 2/3，GLM-4.1V 用 GPU 4/6。
  GPU 5 被管理员标记为显存有问题；GLM 最初在 GPU 4/5 上运行时视觉编码卡住，
  之后改用 GPU 6 并续跑。`run_manifest.json` 里 GLM 的 `gpu` 记录为 `"4,6"`。

实际正式运行是分阶段完成的（日志在 `r1/_logs/`）：

```bash
# 冒烟（每任务 5 条，写到被忽略的 local_vlm/_smoke/）
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py \
    --models qwen3-vl-8b-instruct,internvl3.5-8b,glm-4.1v-9b-thinking \
    --gpus 0,1,2,3,4,5 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --smoke --max-tokens 16384

# 正式第一批：Qwen3-VL 与 InternVL3.5 完成；GLM 在 GPU5 上卡住后中断
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py \
    --models qwen3-vl-8b-instruct,internvl3.5-8b,glm-4.1v-9b-thinking \
    --gpus 0,1,2,3,4,5 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --max-tokens 16384

# GLM 改用 GPU 4/6，按既有约定加 2.5MP 图像上限，并在已有 204 行基础上续跑
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py \
    --models glm-4.1v-9b-thinking \
    --gpus 4,6 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --max-tokens 16384 --max-image-pixels 2500000

# 汇总
python src/cfff_eval/pool_repeats.py --root data/eval_results/local_vlm
```

`run_manifest.json` 在多次调用间合并，三个模型都保留了路径、固定 revision、
端口、GPU、TP 大小和运行参数。`git_commit` 为代码迁移提交
`ff8bfa8831443fa4ac378da3b5aaba40ec0915a7`（首次推送后曾重写提交作者信息以修正
GitHub 归属；代码树与结果内容未变）；最终清单的 `git_dirty` 为 `true`
（生成结果时结果和文档尚未提交，这是如实记录；早期 Qwen/InternVL 条目当时为
`false`）。`git_dirty` 没有为了变为 `false` 而伪造或移动结果。清单顶层的
`timestamp`、`git_dirty`、`max_tokens`、`max_image_pixels` 等共享字段来自最后一次
写入清单的调用，不代表所有模型的实际参数；每个模型的真实设置以 `models.<模型名>`
中的条目为准（例如 Qwen/InternVL 的 `max_image_pixels` 为 `null`，GLM 为
`2500000`）。

### GLM 图像上限

vLLM 0.11 的 GLM-4.1V 视觉路径在图片超过约 3800 个视觉 token 时会卡死
（仓库历史提交 `5c014bb` 记录了 `2250x1638` 必现、`2000x1456` 正常）。按仓库
既有约定，GLM 使用 `--max-image-pixels 2500000`（约 3189 视觉 token/图）；
Qwen 与 InternVL 没有这个上限。Qwen/InternVL 的原生预处理和 GLM 的缩放处理不同，
因此三者之间的分数比较要保留这个 caveat。GLM 前 204 行在加上限前完成；其中所有
`photo` 行涉及的图片都小于 2.5MP（最大约 1.87MP），其余 6 行是 `text_b` / `text_a`，
不发送图片，因此上限不会改变这 204 行的输入。这不是为了省显存而改图像。

### 截断与补跑

- 16384 token 预算下，Qwen3-VL 与 InternVL3.5 的三个文件均为 0 truncated / 0 excluded。
- GLM 的 `items.jsonl` 与 `conflicts.jsonl` 为 0 truncated；`conflicts_text_only.jsonl`
  有 1 条截断：`conf-v2-paired-0033`（`finish_reason=length`，`max_tokens=16384`）。
- 按“先增大预算补跑”的要求，曾把 GLM 全量重跑到 32768：该次重跑把 0033 跑完，
  但同一模型在 `iiyi-0077b text_b` 出现退化复读并在 32768 截断，另有一条冲突
  `conf-v2-paired-0180` 截断，整体不优于 16384 版本；这次运行已归档在
  `r1/_logs/glm-4.1v-9b-thinking/attempt-32768/`（忽略目录），没有作为最终结果。
- 最终采用 16384 的全量结果，并把 0033 这一条用同模型、同图像条件、32768 token
  下完整完成（`finish_reason=stop`）的补跑行替换；原始 16384 文件和处理说明归档在
  `r1/_logs/glm-4.1v-9b-thinking/repair/`。因此最终所有文件为 0 truncated / 0 excluded，
  但 `conflicts_text_only.jsonl` 中这一行的 `max_tokens` 为 32768，其余行为 16384；
  `run_manifest.json` 记录的是基础预算 16384。没有静默删除或手工改写模型回答。

## 结果摘要

诊断任务（1 次重复；均值，n=100；$\Delta\mathrm{acc}$ 为 `photo - text_b`）：

| 模型 | `photo` | `text_b` | `text_a` | $\Delta\mathrm{acc}$ | 95% CI | 符号检验 `p`（+ / −） |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| `qwen3-vl-8b-instruct` | 0.425 | 0.315 | 0.780 | **+0.110** | [+0.030, +0.190] | 0.013（+14 / −3） |
| `internvl3.5-8b` | 0.350 | 0.295 | 0.830 | **+0.055** | [+0.005, +0.110] | 0.109（+8 / −2） |
| `glm-4.1v-9b-thinking` | 0.265 | 0.260 | 0.875 | **+0.005** | [-0.060, +0.065] | 1.000（+6 / −5） |

冲突任务（n=273；三类均衡随机水平 0.333）：

| 模型 | `photo` | `text_only` |
| --- | ---: | ---: |
| `qwen3-vl-8b-instruct` | 0.480 | 0.333 |
| `internvl3.5-8b` | 0.480 | 0.330 |
| `glm-4.1v-9b-thinking` | 0.491 | 0.348 |

- 三个模型的 `text_a` 都明显高于 `photo`：原始病历保留了影像结论，`text_a` 是文本
  上界，不是图像证据的增益。
- `photo - text_b` 的方向为正，但 GLM 的差异接近 0，InternVL 的区间下界贴近 0；
  只有 Qwen 的 95% CI 不跨 0，但仍是单次描述性结果，符号检验显著也不等于稳定结论。
- 冲突任务里三次图像条件都高于文本条件，也高于随机水平；这些数字只能作为本轮
  模型在这套题面上的描述性基线，不能外推到其他模型或重复。
- 没有做独立临床专家复核；9 道 `pilot_quality_limited` 题仍保留在 100 题描述性统计中，
  未额外剔除；冲突题 9 组隔离记录未进入分母。

## 局限与可追溯性

- 本地模型与 CFFF 平台评测的三个模型不是同一组，且运行环境、并发和图像处理条件
  不同；不要与原 `data/eval_results/cfff/` 的结果混合计算或直接横向比较，也没有
  重跑或覆盖任何 CFFF 结果。
- 只有 r1 一次重复，`summary.md` 中的“极差”为 `n/a`，没有跨重复稳定性信息。正式
  基线是 greedy、temperature 0，但 vLLM 批处理下仍观察到严格复现需要谨慎（例如
  GLM 不同 token 预算的重跑出现不同复读）。
- GLM 使用 2.5MP 图像上限，Qwen/InternVL 使用原生图像；这一差异是模型/vLLM 兼容性
  限制，不是统一评测条件。
- 本地模型的固定 revision、下载来源（ModelScope 权重，SHA-256 与 Hugging Face
  固定 revision 的 LFS 对象一致）和运行环境见 `run_manifest.json` 与
  [`../../../src/local_vlm_eval/README.md`](../../../src/local_vlm_eval/README.md)。
- 运行日志、冒烟结果和试跑归档都在被忽略的 `_logs/` / `_smoke/` 中，没有提交。
