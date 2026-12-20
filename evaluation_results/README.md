# 评测记录

本目录保存经 `benchmark.records.publish` 校验并发布的正式评测记录. 它不属于 `benchmark/` 数据包，不参与数据包清单; 文件由 Git 追踪.

## 结构

```text
evaluation_results/
├── cfff_api/
│   └── <模型>/
│       ├── batch_1/
│       │   ├── run_manifest.json
│       │   ├── report.json
│       │   ├── round_1/
│       │   │   ├── results.json
│       │   │   └── report.json
│       │   ├── round_2/
│       │   └── round_3/
│       └── batch_2/
├── local_vlm/
│   └── <模型>/
│       └── batch_1/
└── openrouter_api/
    └── gemini-4-hydrogen/
        └── batch_1/
```

`cfff_api/` 与 `local_vlm/` 下的模型目录直接使用服务端模型名；`openrouter_api/gemini-4-hydrogen/` 是用户指定的短目录名，实际请求的是 `google/gemini-4-hydrogen:batch`. `batch_n` 是该模型的第 $n$ 次完整正式评测; 不同批次不混合汇总，`round_n` 是同一批次内的一次完整作答。CFFF 与本地 VLM 为三轮共享身份；OpenRouter 因 API 成本只运行一轮，且一轮就是完整批次.

每个批次包含:

- `run_manifest.json`: 本批次全部轮次的完整身份、数据与代码绑定、推理参数、管理历史和检查点.
- `report.json`: 本批次完整指标报告，含逐轮结果、均值、样本标准差、极差、覆盖率和失败率.
- `round_n/results.json`: 第 $n$ 轮的逐任务结果，沿用运行状态目录的结果格式.
- `round_n/report.json`: 与批次报告相同 schema 的单轮报告，只含该轮指标，`expected_rounds` 为 $1$.

CFFF API、Local VLM 与 OpenRouter 使用同一套结果和报告格式. 单轮及批次报告都不连接模型，也不修改原始结果.
新协议下的逐任务结果行包含 `raw_output` 与 `parse_mode`: `raw_output` 保留模型原始
assistant message 和 finish_reason，`parse_mode` 记录严格 JSON、包装归一化、文本内唯一
JSON 抽取、无歧义裸答案或 reasoning 回退. 完整的模型原始回答不会只存在于工作目录；
`results.json` 随批次一起发布. 发布的 JSON 使用 UTF-8、两空格缩进和键排序，便于直接阅读和
文本 diff；旧严格协议下已发布的批次可能不含这两个字段.

## 发布

评测先写入被忽略的工作目录，完成后再执行:

```sh
python -m benchmark.records.publish \
  --dataset benchmark --manifest-sha256 <已接受的数据包摘要> \
  --run <运行身份目录> --channel cfff_api
```

`--channel` 取 `cfff_api`、`local_vlm` 或 `openrouter_api`. 省略 `--batch` 时追加该模型的下一个 `batch_n`; 也可显式指定尚未使用的批次名. 发布要求运行已完整结束（前两渠道三轮，OpenRouter 一轮）、非合成评测，且运行身份记录的 `git.dirty=false`. 已有批次不会被覆盖，未完成运行只留在本地工作目录.

`openrouter_api` 批次另有 `openrouter_job.json`，其 `adapter_identity` 明示模型 ID、提供方、推理强度和图像提交；`round_1/openrouter_results.json` 保留全部原始 Batch 行。发布前逐项核对 `custom_id` 与运行身份的绑定以及原始结果的身份摘要。OpenRouter 的一轮结果是单次观察，报告里的 `std_sample=null` 不代表三次重复评价.

### `gemini-4-hydrogen/batch_1` 的课程项目特例

该目录经人工整理，形式和报告 schema 与正式批次一致，但不满足上面的自动发布门槛，不能称为通过 `benchmark.records.publish` 校验的记录。实际协议是：输出上限由 8192 下调为 **4096**；运行第一、二套题共计划 **1,375** 条（第一套 641 条，按约定排除试跑已成功回答的 `item-0001` 两条请求；第二套全部 734 条）；受余额限制，将同一逻辑 round 按完整题目／主张切成 6 个顺序提交的子 Batch。第一套 641 条全部成功；第二套 734 条中 732 条成功、2 条带影像回答到 4096 上限截断并按模型终态计零，无技术失败。因两条第一套排除项按设计未作答，原 1,377 槽位口径的 `report.json` 为 `complete:false`；全部 1,375 个计划任务均有终态结果，见该目录的 `completion_audit.json`。详细协议、Batch ID、实际费用、原始结果与使用限制见 [该批次的 README](openrouter_api/gemini-4-hydrogen/batch_1/README.md).
