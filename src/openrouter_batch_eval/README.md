# `openrouter_batch_eval`: OpenRouter 单轮 Batch 通道

本包把冻结基准投影为标准 OpenRouter Chat Completions Batch 请求. 它保留
`google/gemini-4-hydrogen:batch` 的第一轮协议，并在 `terra.py` 中增加
`openai/gpt-6.1-terra:batch` 的固定协议. 代码不读取 dotenv; 只有显式执行
`submit` 或 `smoke` 才访问凭据和 OpenRouter.

## Gemini $4$ Hydrogen 固定协议

- 端点: `POST https://openrouter.ai/api/v1/batches`.
- 模型: `google/gemini-4-hydrogen:batch`; 发布目录名是 `gemini-4-hydrogen`.
- 路由: `endpoint=/v1/chat/completions`，固定 `provider.only=["google-vertex"]` 且禁用回退.
- 推理: 沿用既有基准参数 `temperature=0`、`top_p=1`、`seed=0`、输出上限 `8192`，
  并显式设置 `reasoning.effort="medium"`. 上限写入 `max_completion_tokens`;
  `8192` 是本基准的统一协议上限，不是 Google 或 OpenRouter 的默认值或推荐值.
- 图像: 移除准备阶段的 data URI，改为指向当前提交
  `16e3988f374249d802798313ef2312e1563bbc2d` 的公开 GitHub raw URL; 不向 Batch
  发送 `base64`. 数据包仍按原有哈希和像素预处理完整绑定.
- 第一套和第二套共五个适用条件全部运行; 每个条件使用原有安全提示词.

## 状态与不重提规则

正式提交、采集以及两请求烟雾流程各自在全过程持有操作系统文件锁，避免两个进程
同时通过检查后重复 POST 或互相覆盖结果. `submit` 在 POST 前原子持久化提交意向，
成功后保存 Batch ID 和请求摘要. 重复执行
只读取已有作业，永不因超时、响应丢失、`failed`、`expired`、`cancelled` 或缺行
自动提交收费的替代 Batch. 提交结果不确定时停在意图记录并要求人工核查.

轮询和收集只发只读 GET，可从已有结果继续. 完整的原始结果行先原子落盘，再按
`custom_id` 精确绑定任务并写入既有 `RunStore`; 顺序不参与对应. HTTP 或服务商错误
属于 `technical_error`，缺失槽位保持未完成; 拒答、格式错误及截断属于模型终态并
按零分计. 技术失败不会自动重抽. 按现有发布门槛，只要仍有一个技术失败，批次就
保持不完整且不能写入正式记录; 补跑必须另行确认.

## 使用

先只做本地校验; 该命令不读取 API key，也不联网:

```sh
python -m openrouter_batch_eval submit --dataset benchmark --manifest-sha256 <摘要> \
  --output .tmp/openrouter_batch_eval --experiment-id gemini-4-hydrogen-batch-1 --validate-only
```

经代码审查后，先提交一个单独的两请求烟雾 Batch，不应把它的结果计入正式评测:

```sh
python -m openrouter_batch_eval smoke --dataset benchmark --manifest-sha256 <摘要> \
  --output .tmp/openrouter_smoke --wait-seconds 3600
```

检查烟雾结果后，提交唯一正式 Batch; `sync` 可反复执行:

```sh
python -m openrouter_batch_eval submit --dataset benchmark --manifest-sha256 <摘要> \
  --output .tmp/openrouter_batch_eval --experiment-id gemini-4-hydrogen-batch-1
python -m openrouter_batch_eval sync --dataset benchmark --manifest-sha256 <摘要> \
  --output .tmp/openrouter_batch_eval --experiment-id gemini-4-hydrogen-batch-1 \
  --wait-seconds 3600
```

两个命令都通过 `--api-key-env` 指定凭据环境变量，默认 `OPENROUTER_API_KEY`; 密钥
不进入请求文件或日志. `--wait-seconds 0` 只检查一次，随后返回 `waiting`; 正整数
表示本次最多等待的秒数. `sync` 可读取已落盘结果并幂等重建报告.

完整结束后发布:

```sh
python -m benchmark.records.publish --dataset benchmark --manifest-sha256 <摘要> \
  --run .tmp/openrouter_batch_eval/gemini-4-hydrogen-batch-1/<运行身份SHA> \
  --channel openrouter_api --batch batch_1
```

`openrouter_api` 的正式协议是一轮; 其他两个渠道仍要求三轮. 图像提交在代码中固定，
没有可误传其他 SHA 的 CLI 参数. 发布目录还保留
`openrouter_job.json` (请求身份、固定适配器配置、Batch 元数据、结果已收集标记和
结果摘要; 它不会用本地采集动作覆盖服务端报告的状态) 和
`round_1/openrouter_results.json` (全部原始结果行，包括错误、usage 和 reasoning
字段). 原有 `raw_output` 与 `parse_mode` 继续逐题保存在 `results.json`.
发布前会重新加载冻结数据、重建公开 URL 请求摘要，并核对固定适配器与三个实现文件
的哈希，避免代码或请求已变化却沿用旧证据.

单轮只提供该批次下的一次观察，不能把轮间标准差当作 $N=3$; 也不替代同一批题上的
配对分析或显著性检验.

## GPT-$6.1$ Terra 固定协议

`terra.py` 单独固定标准模型 `openai/gpt-6.1-terra:batch`、提供方 `openai`、端点
`/v1/chat/completions`，以及 `reasoning.effort="medium"`、`max_tokens=16384`、
`seed=0`. OpenRouter 的该 Batch 端点未声明 `max_completion_tokens`、`temperature`
或 `top_p`，因此 Terra 请求不发送这些字段; `max_tokens` 同时覆盖内部思考与可见回答.
模型支持 `max/xhigh/high/medium/low/none` 档，但没有 `reasoning.max_tokens`，所以本协议
通过思考强度而非单独思考预算控制推理.

图像仍采用与 Gemini 相同的冻结公开 URL 投影. 含图像请求和纯文本请求都须通过
OpenRouter 的图像支持与内容筛查; 调用方先探测少量成对条件，探测成功后将同一批的
已终态结果计入逻辑 round. 剩余任务按任务键顺序、在同一套题内分块提交; 子 Batch
的提交受账户可用余额约束，不自动重提普通技术失败.

Terra 的 $16384$ 上限使 $150$ 条子 Batch 的预留金额较高; 实际编排中若提供方预检因
单条内容审核拒绝整批，则该批没有生成结果且未扣费. 调用方只把被指出的请求留作
未作答，释放同一失败批中其他未运行请求到新的子 Batch，绝不重提被指出的请求.
原始多 Batch 记录应保留成功、失败、被隔离任务和逐批用量，不能把预检拦截当成模型
拒答或零分. GPT-$6.1$ Terra 的课程项目记录和完整审计见 `evaluation_results/README.md`.
