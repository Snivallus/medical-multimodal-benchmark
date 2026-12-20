# `local_vlm_eval`: 本地 vLLM 多模型评测

独立的可选入口，为本机 GPU 上的八个正式 VLM 启动 vLLM 服务，再调用当前 `benchmark.evaluation.runner` 完成评测. 它只负责服务、参数和运行目录，评测题面、评分与报告均来自 `benchmark`，不恢复旧第 $5$ 版的 JSONL 格式. 同一模型的请求可在有界并发下进入 vLLM 的连续批处理路径. 单个 `local_vlm_eval` 进程一次只托管一个模型; 多个使用互不重叠 GPU 组的独立进程可以并行跑不同模型.

## 环境

控制端与模型服务端分离，二者都使用 Python $3.12$:

- 控制端示例: `/data/venvs/medbench-control`，只安装项目及 `requests==2.34.2`、`beautifulsoup4==4.15.0`、`Pillow==12.3.0`，不安装 Torch 或 vLLM. 该环境以 `-e . --no-deps --ignore-requires-python` 安装本项目，以兼容本机已验证的 Python $3.12$; 项目元数据中的 Python $3.13$ 限制未改动.
- 模型服务端示例: `/data/venvs/medbench-vllm-0.35`，使用当前八模型验证过的 `vllm==0.35.0`、`torch==2.14.0`、`torchvision==0.29.2`、`transformers==5.25.1` 组合，其余精确版本见 [requirements.txt](requirements.txt). 旧的 `/data/venvs/medbench-vllm` (vLLM $0.11.2$ / Torch $2.9$) 原样保留，不能用于 Gemma $4$ 等新模型.
- 不要把模型服务端的 Torch 或 `flash-attn` 混入控制端环境.

本机正式运行记录的环境为 NVIDIA driver `580.178.04`、CUDA $13.0$、Python $3.12.16$、`vllm==0.35.0`、`torch==2.14.0+cu130`、`torchvision==0.29.2+cu132`、`transformers==5.25.1`、`torchaudio==2.11.1`、`flashinfer-python==0.7.6.post1`、`triton==3.8.0`. GPU $5$ 不参与正式运行; 其余 GPU 每次启动前重新检查.

运行命令要分别指向两个解释器: 控制端执行 `python -m local_vlm_eval`，`--vllm-python` 指向模型服务端解释器. 启动后会在 `/v1/models` 核对模型名; 服务始终以 `--model` / `--served-model-name` / 客户端 `--model-version` 同一个 slug 对外提供，避免响应模型校验失败.

## 模型与本地权重

注册表只包含以下八个正式 slug，顺序即正式执行优先级:

| slug | 官方 Hugging Face repo | revision | 架构 |
| --- | --- | --- | --- |
| `gemma-4-e4b` | `google/gemma-4-E4B-it` | `4ecc2ba63bcac23ba4a767fc87025b1450f84c9c` | Dense，$4.5$ B effective / $8$ B total |
| `qwen3-vl-8b` | `Qwen/Qwen3-VL-8B-Instruct` | `0c351dd01ed87e9c1b53cbc748cba10e6187ff3b` | Dense，$8$ B |
| `internvl3.5-8b` | `OpenGVLab/InternVL3_5-8B-Instruct` | `27506812aa9914804018996329e895977ee2d0c8` | Dense，约 $8.5$ B |
| `glm-4.1v-9b-thinking` | `zai-org/GLM-4.1V-9B-Thinking` | `3c1471e51dc811b589d4d12b1c1c7c1c941267c2` | Dense，$9$ B |
| `glm-4.6v-flash` | `zai-org/GLM-4.6V-Flash` | `411bb4d77144a3f03accbf4b780f5acb8b7cde4e` | Dense，$9$ B |
| `internvl3.5-20b-a4b` | `OpenGVLab/InternVL3_5-GPT-OSS-20B-A4B-Preview-HF` | `49b11e8d5e9d4c822de52dee190f95c988009559` | MoE，$21.2$ B total，`A4B` |
| `gemma-4-26b-a4b` | `google/gemma-4-26B-A4B-it` | `4d7ae4984b7db7de8f8457170b3f1a419ee76d52` | MoE，$26$ B total，`A4B` |
| `qwen3-vl-30b-a3b` | `Qwen/Qwen3-VL-30B-A3B-Instruct` | `9c4b90e1e4ba969fd3b5378b57d966d725f1b86c` | MoE，$30.8$ B total，`A3B` |

repo 与 revision 单独保存在 [model_sources.py](model_sources.py)，不混入 served-model-name. 默认模型根目录是 `models`，项目内 `models` 指向真实权重根 `/data/models/medbench`，实际路径为 `/data/models/medbench/<slug>/`. `qwen3-vl-8b` 通过目录软链接 `qwen3-vl-8b -> qwen3-vl-8b-instruct` 复用按固定 revision 从 HF mirror 重新拉取并核验的权重快照; 正式注册 slug 仍是 `qwen3-vl-8b`. 旧 `InternVL3_5-8B` 权重已从本地移除，不注册为正式模型; 正式 `internvl3.5-8b` 使用 `-Instruct` revision.

`--endpoint-id` 记录固定 revision 的前 $12$ 位:

```text
local-vllm-<slug>-<revision[:12]>
```

这样模型 revision 变化会使运行身份失效，而报告中的模型名仍是 slug. 完整 repo、revision、本地路径、权重文件校验值和服务环境记录在运行文档、媒体目录中的下载清单及运行期 sidecar 中; 正式运行的 sidecar 写在运行身份目录下的 `local_vllm_service.json`，并保留在 `.tmp` 工作输出中.

## 运行

在仓库根目录执行:

```sh
python -m local_vlm_eval \
  --models gemma-4-e4b \
  --manifest-sha256 2501c30536dc6972047f3e347d7ec20b987082b2cabfee8ebae6e210f45eec15 \
  --gpus 0 --tensor-parallel-size 1 \
  --workers 16 --max-num-seqs 32 --timeout-s 1800 \
  --vllm-python /data/venvs/medbench-vllm-0.35/bin/python \
  --model-root models \
  --output .tmp/local_vlm_eval
```

`--gpus` 的数量必须等于 `--tensor-parallel-size`; 单个进程内同一组 GPU 顺序复用给每个模型，一次只运行一个模型服务. 多个独立进程可以并行运行，但必须使用互不重叠的 GPU 组、不同的 `--models` 槽位和同一份数据摘要; 每个模型的端口由注册表固定且唯一. 每个模型仍有独立的运行身份、锁和输出目录. 并行启动前检查 `nvidia-smi`、GPU 显存和容器内存，且小型 Dense 全部完成后才启动 MoE. `--models` 可用逗号分隔多个模型，也可只指定一个模型. 服务就绪后通过 `/v1/models` 核对模型名; 无论完成或失败都会停止本轮服务. 默认读取完整当前基准两套题，三轮、`temperature=0`、`top_p=1`、`seed=0`、`max_tokens=16384`，每请求超时默认 $600$ s、最多尝试 $3$ 次.

### 并发

- 生产 `benchmark.evaluation.runner` 的 `--workers` 默认仍为 `1`，保持原有严格串行路径.
- `--workers > 1` 时使用有界线程池并发请求，让 vLLM 真正进行连续批处理. 工作线程只调用 transport; 调用线程是 `RunStore` 的唯一写者，负责解析、重试调度和检查点写入.
- 拒答、格式失败、截断和已成功答案仍是终态，不重抽; 可重试技术故障按原语义记录并续评; 停止时不再派发新请求，但已发出的请求完成并入库.
- `local_vlm_eval` 把 `--workers` 传给客户端. `--max-num-seqs` 是 vLLM 的服务端上限; 显式设置时必须不小于 `--workers`.
- 并发路径有独立测试，覆盖并发上限、主线程单写者、终态不可重抽、技术失败续评与停止行为.

### 模型条件

- `max_model_len` 默认 $40960$; `glm-4.1v-9b-thinking` 和 `glm-4.6v-flash` 默认 `max_pixels=2500000`，其他模型为 `None`. 基准中 `case-1117-01.png` 为 $4032 \times 2374$ ($9.57$ MP); GLM-$4.6$ 在无上限时该图请求超过 $12$ 分钟未返回，同一预处理上限下约 $1.2$ 秒返回，因此对 GLM-$4.6$ 也启用该上限并记录为正式输入条件.
- vLLM $0.35.0$ 对 `internvl3.5-20b-a4b` 的默认编码器缓存/编码计算预算是 $2048$ tokens; 基准中部分图像为 $2560$ 个图像 embedding token，默认配置会以 HTTP $400$ 拒绝请求，单改缓存容量后又会因编码计算预算不足而无法调度. 三个 MoE 的正式重跑显式传入 `--encoder-cache-size 16384 --max-num-batched-tokens 16384`，只扩大视觉编码器缓存与单步调度预算，不改变图像输入、token 化或采样条件; 这两个值记录在运行 sidecar 中.
- 只有两个 GLM 模型默认启用 vLLM `glm45` reasoning parser，把 `<think>` 内容分离到 `reasoning_content`; 题面与图像不变. 解析器对常见输出包装做确定性容错: Markdown 围栏、`<answer>`/`<think>` 包装、唯一 JSON 对象抽取、无歧义裸答案、常见中文判断短语、数字选项和别名回答键; 有效的回答值域仍严格校验. `first_set` 的空 `selected` 作为有效答错计零，而不是解析失败. 每个逐任务结果同时保存模型原始输出 `raw_output` 与解析方式 `parse_mode`.
- Gemma $4$ 的 `--limit-mm-per-prompt` 显式关闭 video 与 audio，只保留图像输入的能力.
- `internvl3.5-8b` 的 GitHub 格式权重需要 `--trust-remote-code`; `internvl3.5-20b-a4b` 的 HF 格式不需要. `internvl3.5-20b-a4b` 使用 MoE 权重，不因 `A4B` 激活参数而排在小 Dense 之前.
- 新模型使用 `bfloat16`，不做量化. GPU $5$ 不作为正式 GPU; 每次启动前重新检查 `nvidia-smi`.

## 正式运行与发布

正式运行前必须先提交所有会进入运行身份的代码并确认工作树干净. 建议先用 `--validate-only` 或最小服务探测，再启动正式三轮. 正式运行使用 `--workers 16 --max-num-seqs 32 --timeout-s 1800 --retries 3`，并在客户端启用 `--continue-on-service-error`，使协议/服务错误保留为待续的技术失败而不中断其余槽位; 不完整运行不发布. 每个模型完整三轮后，终端会打印运行身份目录; 再执行:

```sh
python -m benchmark.records.publish \
  --dataset benchmark \
  --manifest-sha256 2501c30536dc6972047f3e347d7ec20b987082b2cabfee8ebae6e210f45eec15 \
  --run <运行身份目录> --channel local_vlm
```

发布工具只接受完整三轮、非合成、`git.dirty=false` 的运行，并自动追加 `batch_n`; 已有批次不会覆盖. 不完整运行或决定保留为历史的未发布运行留在 `.tmp/`，不占用批次号. 不要手工改 `results.json` 或 `report.json`.
