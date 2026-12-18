> 当前 v6 的本地 GPU 启动入口已停用，执行 `run_vlm_eval.py` 会立即退出，不启动模型。下文仅为历史 v5 说明，命令和计数均不适用于 v6；历史实现可由 `benchmark-v5` 取回。v6 尚未正式评测，当前入口与状态见仓库 README。

# 本地 GPU VLM 评测

`run_vlm_eval.py` 用 vLLM 在本机 GPU 上启动一个或多个小型 VLM, 再对当前 v5
benchmark 调用 `src/cfff_eval/evaluate.py` 完成:

- 诊断任务: `photo`、`text_b`、`text_a` 三个变体, 每轮 $100$ 题共 $300$ 行;
- 图文冲突任务: `photo` 与 `--conflict-text-only` 两种条件; 每轮各 $285$ 条
  可计分记录和 $15$ 条仅审计的隔离记录;
- 默认三轮(`r1`、`r2`、`r3`), 每一轮都完整执行上述五个条件.

评测题面、图片、金标和评分规则都不改动; 脚本只负责本地服务、调用、清单和输出
校验.

## 环境与依赖

本目录的 [`requirements.txt`](requirements.txt) 记录已验证的依赖, 包括
`vllm`、`torch`、`torchvision`、`transformers`、`requests` 和 `Pillow`.
运行后请以生成的 `run_manifest.json` 核对实际版本.

在独立虚拟环境中安装, 例如:

```bash
python -m venv ~/venvs/medbench-vllm
source ~/venvs/medbench-vllm/bin/activate
pip install -r src/local_vlm_eval/requirements.txt
```

不要用 `--system-site-packages` 继承基础镜像里的 `torch`/`flash-attn`. vLLM
升级到 `torch==2.9.0` 后, 为基础镜像的 `torch==2.8.0` 编译的 `flash-attn` 会产生
ABI 不匹配, 使视觉路径崩溃. 如果该环境缺少 `requests` 或 `Pillow`, 按
`src/cfff_eval/requirements.txt` 补装.

脚本默认使用**运行它的解释器**及其 vLLM, 不再硬编码 `bench/.venv`. 也可以显式
指定旧机器上的虚拟环境:

```bash
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py --help
python src/local_vlm_eval/run_vlm_eval.py \
    --python /data/venvs/medbench-vllm/bin/python ...
```

## 模型准备

目标模型仍是 `MODELS` 中的三个, 不会自动替换:

| 名称 | 本地目录 | Hugging Face 仓库 |
| --- | --- | --- |
| `qwen3-vl-8b-instruct` | `models/medbench/qwen3-vl-8b-instruct` | `Qwen/Qwen3-VL-8B-Instruct` |
| `internvl3.5-8b` | `models/medbench/internvl3.5-8b` | `OpenGVLab/InternVL3_5-8B` |
| `glm-4.1v-9b-thinking` | `models/medbench/glm-4.1v-9b-thinking` | `zai-org/GLM-4.1V-9B-Thinking` |

固定 revision 和下载来源见 `run_manifest.json`. 默认模型根目录是
`models/medbench`, 可用 `--model-root` 或 `MEDBENCH_MODELS` 覆盖. 下载示例:

```bash
HF_ENDPOINT=https://hf-mirror.com hf download Qwen/Qwen3-VL-8B-Instruct \
    --revision 0c351dd01ed87e9c1b53cbc748cba10e6187ff3b \
    --local-dir models/medbench/qwen3-vl-8b-instruct
```

启动前会检查权重完整性: 有 `model.safetensors.index.json` 时逐个 shard 核对,
单文件 `model.safetensors` 布局会校验非空文件; 发现 `.part` 或缺失权重会直接报错.
模型目录若写入含 `revision` 的 `_download_manifest.json`, 该 revision 会进入
运行清单.

## 运行

冒烟测试(每种任务各 $5$ 条, 写到被忽略的 `_smoke/`):

```bash
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py \
    --models qwen3-vl-8b-instruct,internvl3.5-8b \
    --gpus 0,1,2,3 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --smoke --repeats 1 --max-tokens 16384
```

v5 正式三轮评测(建议分两批, 避免图像上限作用到 Qwen 和 InternVL):

```bash
# 第一批: Qwen3-VL 与 InternVL3.5
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py \
    --models qwen3-vl-8b-instruct,internvl3.5-8b \
    --gpus 0,1,2,3 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --repeats 3 --max-tokens 16384

# 第二批: GLM-4.1V, 单独使用图像上限
/data/venvs/medbench-vllm/bin/python src/local_vlm_eval/run_vlm_eval.py \
    --models glm-4.1v-9b-thinking \
    --gpus 4,6 --tensor-parallel-size 2 --max-num-seqs 4 --workers 4 \
    --repeats 3 --max-tokens 16384 --max-image-pixels 2500000
```

- GPU 编号只是示例, 按实际机器调整. `--gpus` 是逗号列表; 在
  `--tensor-parallel-size 2` 时, 每个模型占两张卡.
- `--repeats 3` 是默认值; 每轮均执行诊断三变体和冲突两条件. 可用
  `--first-repeat` 续跑指定的后续轮次.
- `--skip-conflicts` 可只跑诊断题; 正式三轮不要使用.
- $24$ GB 卡上 Qwen3-VL-8B 与 InternVL3.5-8B 的权重加 $40960$ 上下文通常需要
  两张卡; GLM-4.1V 也要参考实际显存和复数服务配置. 可调
  `--gpu-memory-utilization`、`--max-num-seqs`、`--max-model-len` 和
  `--enforce-eager`.
- 不要把 `--max-image-pixels` 当作省显存手段; 它会改变评测输入. 唯一已知例外是
  GLM-4.1V: vLLM 对超过约 $3800$ 个视觉 token 的图片可能卡死, 因此正式运行对
  GLM 使用 `--max-image-pixels 2500000`; Qwen3-VL 与 InternVL3.5 保持原生图像.
  该差异必须作为跨模型比较的 caveat.

## 强制本地端点

共享客户端优先读取 `CFFF_*`; 仅设置 `LLM_*` 时, 根 `.env` 或环境中的 `CFFF_*`
仍可能把请求发到托管平台. 因此脚本对每次 `evaluate.py` 调用都显式传入
`--base-url http://127.0.0.1:<port>/v1` 和 `--api-key dummy`, 并在子进程中同时
固定 `CFFF_*` 与 `LLM_*`. 启动后还会查询本地 `/v1/models`, 确认 served model
名称; 结果写完后会核对每行 `model` 字段.

## 输出

```text
data/eval_results/local_vlm/
├── r1/<model>/
│   ├── items.jsonl                           # 300 行
│   ├── conflicts.jsonl                       # 285 行
│   ├── conflicts_text_only.jsonl             # 285 行
│   ├── conflicts_quarantined.jsonl           # 15 行, 仅审计
│   └── conflicts_text_only_quarantined.jsonl # 15 行, 仅审计
├── r2/...
├── r3/...
├── run_manifest.json                         # 三次重复与全部模型
└── _logs/<model>/
data/eval_results/local_vlm/summary.md
```

`run_manifest.json` 记录每个模型的路径、revision、端口、GPU、并行设置、
`max_tokens`、`repeats`、`vLLM`/`torch`/`transformers` 版本, 以及仓库 git
commit 和 `git_dirty`. 分多次调用时会合并其他模型的条目, 不会覆盖已记录的模型.
`_logs/` 和 `_smoke/` 由 `.gitignore` 忽略.

## 验证与限制

- 每行结果自带 `dataset_sha256`; 应与当前 `data/benchmark/items.jsonl` 或
  `conflict_items.jsonl` 的 SHA-256 一致. 结果行的 `dataset_version` 为 `v5`.
- $100$ 道诊断题全部进入描述性统计, 其中 $7$ 道保留 `pilot_quality_limited`
  标记并另报敏感性分析; 冲突题 $285$ 条可计分, $15$ 条隔离, 隔离记录以
  `audit_only: true` 单列, 不进入准确率.
- 默认 `--max-tokens 16384`. 如果出现 `truncated` 或 `excluded`, 先看 `_logs`
  中的原因, 再提高 `--max-tokens` 补跑. 不要静默删除或手工改写 JSONL.
- 本地三个模型与 CFFF 平台评测的模型不是同一组, 不能混合计算或直接横向比较.
- 本地和 CFFF 的结果均为 assistant pilot 审核, 没有独立临床专家复核.
