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
└── local_vlm/
    └── <模型>/
        └── batch_1/
```

`cfff_api/` 与 `local_vlm/` 下的模型目录直接使用服务端模型名. `batch_n`
是该模型已发布批次中的第 $n$ 个完整正式评测; 未发布的完整运行不占用批次号.
不同批次不混合汇总，`round_n` 是同一批次内的一次完整作答，三轮共享一个运行身份.

每个批次包含:

- `run_manifest.json`: 本次三轮运行的完整身份、数据与代码绑定、推理参数、管理历史和检查点.
- `report.json`: 当前三轮的完整指标报告，含逐轮结果、均值、样本标准差、极差、覆盖率和失败率.
- `round_n/results.json`: 第 $n$ 轮的逐任务结果，沿用运行状态目录的结果格式.
- `round_n/report.json`: 与批次报告相同 schema 的单轮报告，只含该轮指标，`expected_rounds` 为 $1$.

CFFF API 与 Local VLM 使用同一套结果和报告格式. 单轮及批次报告都不连接模型，也不修改原始结果.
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

`--channel` 取 `cfff_api` 或 `local_vlm`. 省略 `--batch` 时追加该模型的下一个 `batch_n`; 也可显式指定尚未使用的批次名. 发布要求运行已完整结束三轮、非合成评测，且运行身份记录的 `git.dirty=false`. 已有批次不会被覆盖，未完成或未发布的运行只留在本地工作目录，不占用批次号.
