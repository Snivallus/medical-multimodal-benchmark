# `local_vlm_eval`: 本地 vLLM 顺序评测

独立的可选入口，为本机 GPU 上的一个或多个小型 VLM 逐个启动 vLLM 服务，再调用当前 `benchmark.evaluation.runner` 完成评测. 它只负责服务、参数和运行目录，评测题面、评分与报告均来自 `benchmark`，不恢复旧 v5 的 JSONL 格式.

## 环境

运行控制与评测客户端的环境需安装本项目及其基础依赖. vLLM 放在单独环境，旧基线为 Python 3.12、`vllm==0.11.2`、`torch==2.9.0`、`torchvision==0.24.0`、`transformers==4.57.6`，见 [requirements.txt](requirements.txt). 不要把该环境的 Torch 或 `flash-attn` 混入基础环境.

默认模型根目录是 `models/medbench`，每个模型使用同名的子目录:

- `qwen3-vl-8b-instruct`
- `internvl3.5-8b`
- `glm-4.1v-9b-thinking`

## 运行

在仓库根目录执行，`--vllm-python` 指向安装了上述依赖且能启动 `vllm serve` 的解释器:

```sh
python -m local_vlm_eval \
  --models qwen3-vl-8b-instruct,internvl3.5-8b,glm-4.1v-9b-thinking \
  --manifest-sha256 <已接受的数据包摘要> \
  --gpus 0,1 --tensor-parallel-size 2 \
  --vllm-python /path/to/vllm-env/bin/python \
  --model-root /path/to/models/medbench \
  --output .tmp/local_vlm_eval
```

`--gpus` 的数量必须等于 `--tensor-parallel-size`; 同一组 GPU 顺序复用给每个模型，一次只运行一个模型服务. `--models` 可用逗号分隔多个模型，也可只指定一个模型. 启动前检查权重，服务就绪后通过 `/v1/models` 核对模型名; 无论完成或失败都会停止本轮服务. 默认读取完整当前基准两套题，三轮、`temperature=0`、`top_p=1`、`seed=0`、`max_tokens=16384`，每请求超时 $600$ s、最多尝试 $3$ 次.

仅 `glm-4.1v-9b-thinking` 默认将图像缩至至多 $2500000$ 像素; 可用 `--max-pixels` 显式覆盖. `--max-model-len`、`--max-num-seqs`、`--gpu-memory-utilization`、`--enforce-eager`、`--vllm-python` 和模型根目录用于适配实际 GPU 机器. `--help` 列出完整选项.

后台工作状态在 `--output` 下，由 `.gitignore` 排除; 日志位于其 `_logs/` 目录. 同一命令可从中断或技术失败处续评. 三轮完成后，终端会打印本次运行身份目录; 再运行 `benchmark.records.publish`，指定 `--channel local_vlm --run <该目录>`，即可写入 [evaluation_results](../../evaluation_results/README.md). 发布要求运行身份记录的 Git 工作树干净且三轮完整，试跑或不完整结果不会自动入库.
