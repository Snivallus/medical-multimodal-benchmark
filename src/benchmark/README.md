# `benchmark`：冻结数据的加载、评测与报告

三个子包按功能划分；各子包的 `__init__.py` 只导出下面列出的稳定入口。其余带下划线的模块和函数是实现细节，不保证兼容。代码不读取 dotenv，不把来源、金标、审核或原响应写入模型请求和运行日志。

## `benchmark.data`

```python
from benchmark.data import (
    Dataset, IntegrityError, load_dataset, rebuild_manifest, validate_dataset, verify_manifest,
)
```

- `verify_manifest(data_dir)`：按当前磁盘清单核验完整文件集合与字节，返回 `manifest_verified` 与清单 SHA-256。它不声称独立可信，只检查自身一致。
- `validate_dataset(data_dir, expected_manifest_sha256=None)`：核验目录/清单、两套记录和组契约、图片解码、来源证据及 15 份审核引用，返回计数摘要。省略摘要时使用当前磁盘清单，仅适合本地排查；评测应显式传入外部接受的摘要。
- `load_dataset(data_dir, expected_manifest_sha256, *, modes=None, preprocessing=None)`：先执行完整校验，再从相同字节准备安全输入和评分元数据。`modes` 可按 `first_set` / `second_set` 选择整组条件（`clinical_only`、`clinical_image`、仅诊断题的 `clinical_findings`），不能选择单条记录。省略的集合不产生请求但仍完整绑定运行身份。
- `rebuild_manifest(data_dir)`：显式重新生成覆盖全部数据文件的 `MANIFEST.json`；会使先前接受的摘要失效。先定稿所有会被清单覆盖的文件，再重建并记录新 SHA-256；重建函数在写入前也执行数据校验。
- `Dataset` 属性：`first_set`、`second_set`、`source_index`、`reviewed_excerpts` 返回评分/来源元数据，`inputs` 保存不含金标的安全任务。金标和来源只给离线汇总使用。

CLI：

```sh
python -m benchmark.data --data data/benchmark --manifest-sha256 <哈希>
python -m benchmark.data --data data/benchmark --rebuild-manifest
```

## `benchmark.evaluation`

```python
from benchmark.evaluation import (
    ChatTransport, Response, RetryableError, RunBusyError, RunStore, ServiceError,
    execute_simulated, make_spec, parse_response, run, run_synthetic,
    synthesize_spec, validate_binding,
)
```

- `make_spec(dataset, transport_identity=..., experiment_id=..., model=..., inference=..., git_commit=..., git_dirty=..., repeats=...)` 绑定完整数据、安全任务、模型身份、推理参数、提示词、代码和轮次数；`run(root, dataset, spec, transport, *, management, ...)` 串行调度在线模型并按持久结果生成汇总。
- `synthesize_spec` / `run_synthetic` 使用固定的 `offline-simulation` 端点和无网络合成响应。它们只用于机制验证，报告含 `synthetic_only=true`、`formal_model_evaluation=false`。合成运行按场景生成确定结果，可用于成功、拒答、格式错误、截断和技术错误路径。
- `execute_simulated(root, spec, dataset.inputs.tasks, transport, *, management, pause=..., should_stop=...)` 是带锁的离线执行核心：只重试标记为可重试的技术故障；终态拒答、格式失败和已提交答案不再抽样。技术失败保留待续槽位，`RunStore` 逐轮写入结果与检查点。
- `RunStore` 保存 `run_manifest.json` 和每轮 `results.json`；`run_manifest.json` 绑定规范身份的 SHA-256、管理参数历史和进度。管理调整不改变身份；请求、模型、参数、提示词、数据或代码变化必须创建新身份目录。
- `parse_response(Response(...), "first_set" | "second_set")` 严格解析完整 JSON；`Response` 有 `content`、`finish_reason`、`refused`。`ChatTransport` 只做一次显式 HTTPS Chat Completions 调用（明文 HTTP 需显式选择），不跟随代理/重定向，不把错误响应正文写入日志。`ServiceError` 为不可重试协议/服务错误，`RetryableError` 为可重试分类。
- `management` 只接受正整数 `workers`（当前串行调度实际固定为 1）、`retries`（每次调用的最大尝试数）和 `timeout_s`。

在线入口示例（真实调用前请先获得授权并确认服务环境）：

```sh
python -m benchmark.evaluation.runner \
  --dataset data/benchmark --manifest-sha256 <哈希> --output .tmp/eval-run \
  --experiment-id example --set first_set --repeats 3 \
  --base-url https://服务.主机/v1 --model 模型名 --endpoint-id 非秘密端点标识
```

`--validate-only` 只做数据/身份验证，不读凭据，不联网。`--help` 列出全部参数、密钥环境变量（默认 `CFFF_API_KEY`）和停止文件入口。合成 CLI 的默认参数只写指定 `--output`；`--scenario mixed` 必含技术失败待续，退出码 2 表示不完整，并不代表模型成绩。

## `benchmark.reporting`

```python
from benchmark.reporting import (
    DEFAULT_SAMPLES, DEFAULT_SEED, analyze_run, analyze_saved, scoring_catalog,
    selection_score, summarize_run,
)
```

- `selection_score(gold, prediction)` 实现完全匹配与部分分惩罚 `max(0, TP/|G| - FP/(5-|G|))`，全选五项为零。
- `scoring_catalog(first_set=..., second_set=...)` 从记录验证并投影评分元数据，要求组内病例文本和主张逐字一致、组内至少两种标签。`summarize_run(spec, documents, first_set=..., second_set=...)` 只接受同一身份绑定的轮次结果，产出每题/每类/每组的逐轮与均值、样本标准差、极差、覆盖和失败率。缺失真类的 F1 为 N/A；技术/未尝试记录暂不计，终态错误计零。
- `analyze_run(spec, documents, first_set=..., second_set=..., samples=10000, seed=...)` 在 `summarize_run` 之上做病例/完整组重抽样区间与来源复用敏感性。默认 10,000 次、固定种子；第一套以源病例为单位，第二套以 `group_id` 完整组和独立记录组为单位，保留每轮和重复抽样权重；区间不足时明确报告 valid/undefined。
- `analyze_saved(dataset_root, digest, run_dir, *, samples=..., seed=...)` 重新验证数据、Run Manifest、逐轮结果和检查点后离线重算；不导入别的实验，不连接模型，不修改已提交答案。

CLI：

```sh
python -m benchmark.reporting.report \
  --dataset data/benchmark --manifest-sha256 <哈希> \
  --run .tmp/eval-run/<experiment-id>/<运行身份SHA-256> \
  --bootstrap-samples 10000 --bootstrap-seed 20261218
```

退出 0 表示完整，2 表示不完整但已生成可检查的暂定报告，1 表示输入或身份错误。模拟运行生成的 `synthetic-*.json` 是合成报告，不是正式模型结果。
