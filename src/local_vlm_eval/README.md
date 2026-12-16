# 本地 GPU VLM 评测

`run_vlm_eval.py` 用 vLLM 在本机 GPU 上启动一个或多个小型 VLM，然后对当前
v4 benchmark 调用 `src/cfff_eval/evaluate.py` 完成：

- 诊断任务：`photo`、`text_b`、`text_a` 三个变体，100 题共 300 行；
- 图文冲突任务：`conflicts`（photo）与 `--conflict-text-only`，各 273 条可计分记录；
  27 条隔离记录在评测前过滤，不进入准确率分母。

评测题面、图片、金标和评分规则都不改动；脚本只负责本地服务、调用、合并清单和
校验输出。

## 环境与依赖

本目录的 [`requirements.txt`](requirements.txt) 记录本次验证的依赖（Python 3.12；
前四项固定精确版本，`requests`/`Pillow` 给出最低版本，本次实测为 2.34.2 和 13.0.0）：

```text
vllm==0.11.2
torch==2.9.0
torchvision==0.24.0
transformers==4.57.6
requests>=2.31
Pillow>=9.0
```

在机械硬盘上建一个**干净**虚拟环境安装，例如：

```bash
python -m venv ~/venvs/medbench-vllm
source ~/venvs/medbench-vllm/bin/activate
pip install -r src/local_vlm_eval/requirements.txt
```

不要用 `--system-site-packages` 继承基础镜像里的 `torch`/`flash-attn`：vLLM
0.11.2 会升级到 `torch==2.9.0`，而基础镜像的 `flash-attn` 是为 `torch==2.8.0`
编译的，vLLM 的视觉路径会无条件 import 它并因 ABI 不匹配崩溃。如果该环境缺少
`requests` 或 `Pillow`，同样按 `src/cfff_eval/requirements.txt` 补装（本文件的
依赖已包含）。

本仓库工作区用软链接指向机械硬盘上的运行时（软链接本身被 `.gitignore` 忽略）：

```text
.venv   -> /data/venvs/medbench-vllm
models  -> /data/models
```

`run_vlm_eval.py` 默认使用**运行它的解释器**（`sys.executable`）及其 vLLM，不再
硬编码 `bench/.venv`。要复用旧机器上的 vLLM 环境，直接用它来运行脚本，或通过
`--python` / `MEDBENCH_PYTHON` 指定解释器：

```bash
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py --help
# 或
python src/local_vlm_eval/run_vlm_eval.py --python /data/venvs/medbench-vllm/bin/python ...
```

## 模型准备

脚本目标模型仍是 `MODELS` 中的三个（不会悄悄替换）：

| 名称 | 本地目录 | Hugging Face 仓库 | 固定 revision |
| --- | --- | --- | --- |
| `qwen3-vl-8b-instruct` | `models/medbench/qwen3-vl-8b-instruct` | `Qwen/Qwen3-VL-8B-Instruct` | `0c351dd01ed87e9c1b53cbc748cba10e6187ff3b` |
| `internvl3.5-8b` | `models/medbench/internvl3.5-8b` | `OpenGVLab/InternVL3_5-8B` | `9bb6a56ad9cc69db95e2d4eeb15a52bbcac4ef79` |
| `glm-4.1v-9b-thinking` | `models/medbench/glm-4.1v-9b-thinking` | `zai-org/GLM-4.1V-9B-Thinking` | `3c1471e51dc811b589d4d12b1c1c7c1c941267c2` |

默认模型根目录是 `models/medbench`（即仓库根的 `models` 软链接），可用
`--model-root` 或 `MEDBENCH_MODELS` 覆盖。下载示例（按网络情况选择 Hugging Face
或其镜像；需要 `huggingface_hub[cli]`）：

```bash
HF_ENDPOINT=https://hf-mirror.com hf download Qwen/Qwen3-VL-8B-Instruct \
    --revision 0c351dd01ed87e9c1b53cbc748cba10e6187ff3b \
    --local-dir models/medbench/qwen3-vl-8b-instruct
```

脚本启动前会检查权重完整性：有 `model.safetensors.index.json` 时逐 shard 核对，
单文件 `model.safetensors` 布局也会校验非空文件；发现 `.part` 或缺失权重会直接
报出清晰错误。若在模型目录写入 `_download_manifest.json`（含 `revision`），脚本
会把该 revision 记录进 `run_manifest.json`。

## 运行

冒烟（每种任务各 5 条，写到被忽略的 `local_vlm/_smoke/`）：

```bash
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py \
    --models qwen3-vl-8b-instruct,internvl3.5-8b,glm-4.1v-9b-thinking \
    --gpus 0,1,2,3,4,5 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --smoke --max-tokens 16384
```

正式 r1（只跑一次重复）：

```bash
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py \
    --models qwen3-vl-8b-instruct,internvl3.5-8b,glm-4.1v-9b-thinking \
    --gpus 0,1,2,3,4,5 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --max-tokens 16384
```

- 每个模型默认独占一张 GPU；`--gpus` 的逗号列表在
  `--tensor-parallel-size 1` 时是“每个模型一张卡”，在 `--tensor-parallel-size 2`
  时是“每个模型两张卡”。`--gpus 0,1,2,3,4,5 --tensor-parallel-size 2` 会把
  0/1、2/3、4/5 分别给三个模型。
- 24GB 的 RTX 3090 上，Qwen3-VL-8B 与 InternVL3.5-8B 的 bf16 权重加 40960
  上下文约需 28GB，单卡放不下；正式运行用 `--tensor-parallel-size 2`。GLM-4.1V
  的 KV cache 很小，单卡也能跑，但共用同一命令时也用 TP=2。
- 其他显存/吞吐旋钮：`--gpu-memory-utilization`（默认 0.90）、`--max-num-seqs`、
  `--enforce-eager`、`--max-model-len`。
- 不要把 `--max-image-pixels` 当作省显存手段；它会改变评测输入。唯一需要的例外是
  GLM-4.1V：vLLM 0.11 的视觉路径对超过约 3800 个视觉 token 的图片会卡死（仓库
  历史提交 `5c014bb` 有记录），因此正式运行对 GLM 使用
  `--max-image-pixels 2500000`，Qwen3-VL 与 InternVL3.5 保持原生图像预处理。
  该上限会记录进 `run_manifest.json` 的 `max_image_pixels`，并且是跨模型比较的
  caveat；同一命令对多模型运行时上限会施加到所有模型，通常应只为 GLM 单独传。

### 强制本地端点

共享客户端优先读取 `CFFF_*`；仅设置 `LLM_*` 时，仓库根 `.env` 或环境里的
`CFFF_*` 仍可能把请求发到托管平台。因此脚本对每次 `evaluate.py` 调用都显式传入：

```text
--base-url http://127.0.0.1:<port>/v1 --api-key dummy
```

并在子进程环境中同时固定 `CFFF_BASE_URL/CFFF_API_KEY/CFFF_MODEL` 与
`LLM_BASE_URL/LLM_API_KEY/LLM_MODEL`。启动后还会查询本地 `/v1/models`，确认
served model 名称就是目标模型；结果写完后核对每行 `model` 字段，发现不是本地
模型名会直接失败。

## 输出

```text
data/eval_results/local_vlm/r1/
├── <model>/items.jsonl                 # 300 行：(item_id, variant) 唯一
├── <model>/conflicts.jsonl             # 273 行：conflict_id 唯一
├── <model>/conflicts_text_only.jsonl   # 273 行
├── run_manifest.json                   # 合并所有已跑模型的元数据
└── _logs/<model>/{server,items,conflicts,conflicts_text_only}.log
data/eval_results/local_vlm/summary.md  # pool_repeats.py 生成
```

`run_manifest.json` 记录每个模型的路径、revision、端口、GPU、TP 大小、
max_tokens、workers、vLLM/torch/transformers 版本，以及仓库 git commit 和
`git_dirty`。分多次调用脚本时，新清单会保留先前已记录的其他模型条目，不会覆盖。
清单顶层的共享字段描述最后一次写入清单的调用，模型各自的实际参数以
`models.<模型名>` 为准。
`_logs/` 和 `_smoke/` 由 `.gitignore` 忽略；正式结果只保留 `r1/`。

## 验证与限制

- 每行结果自带 `dataset_sha256`；应与当前 `data/benchmark/items.jsonl` 或
  `conflict_items.jsonl` 的 SHA-256 一致。结果行的 `dataset_version` 按现有设计
  保持历史标签 `v2`，即使当前数据是 v4。
- 默认 `--max-tokens 16384`。若结果出现 `truncated` 或 `excluded`，先看
  `_logs` 中的原因，再提高 `--max-tokens` 补跑（可参考 `src/cfff_eval/repair_eval.py`
  的只重跑坏行思路，但本地端点仍须显式传 `--base-url/--api-key`）。不要静默删除
  或手工改 JSONL。
- 本地三个模型与 CFFF 平台评测的模型不是同一组，不能混合计算或直接横向比较；
  本地结果也只有 r1 一次重复，没有跨重复稳定性信息。
- 结果是一次 greedy（temperature 0）基线，不含临床专家复核，也没有对图像质量
  受限题做额外剔除；解释图像效应时应同时看 `photo - text_b` 的逐题差异和题面限制。
