# `benchmark`: 冻结数据的加载、评测与报告

四个子包按功能划分; 各子包的 `__init__.py` 只导出下面列出的稳定入口. 其余带下划线的模块和函数是实现细节，不保证兼容. 代码不读取 dotenv，也不把来源、金标、审核记录或原始响应写入模型请求和运行日志.

## 环境与测试

基线为 Python $3.13$，直接依赖为 `requests==2.34.2`、`beautifulsoup4==4.15.0`、`Pillow==12.3.0`. 在仓库根目录执行:

```sh
python -m pip install -e .
python -m compileall -q src
python -m unittest discover -s tests -t . -v
```

测试只使用标准库 `unittest`，不需要模型服务. 完整校验会实际解码并重新编码 $261$ 张成品图. 本地 GPU 托管是独立可选包 `local_vlm_eval`，不属于这里的安装依赖.

## `benchmark.data`

```python
from benchmark.data import (
    Dataset, IntegrityError, load_dataset, rebuild_manifest, validate_dataset, verify_manifest,
)
```

- `verify_manifest(data_dir)`: 按当前磁盘上的清单核验完整文件集合与字节，返回 `manifest_verified` 和清单 `SHA-256`. 它只证明自身一致，不代表独立可信.
- `validate_dataset(data_dir, expected_manifest_sha256=None)`: 核验目录与清单、记录与组契约、图片解码、来源证据和逐条审核记录，返回计数摘要. 省略摘要时使用当前磁盘清单，仅适合本地排查; 评测应显式传入外部接受的摘要.
- `load_dataset(data_dir, expected_manifest_sha256, *, modes=None, preprocessing=None)`: 先完整校验，再从同一份字节准备安全输入与评分元数据. `modes` 可按 `first_set` / `second_set` 选择整组条件 (`clinical_only`、`clinical_image`、仅诊断题的 `clinical_findings`)，不能选择单条记录. 未选集合不产生请求，但仍完整绑定运行身份.
- `rebuild_manifest(data_dir)`: 显式重建覆盖全部数据文件的 `MANIFEST.json`，使旧的已接受摘要失效. 写入前执行数据校验; 应先定稿所有被覆盖文件，再重建并记录新 `SHA-256`.
- `Dataset` 的 `first_set`、`second_set`、`source_index`、`reviewed_excerpts` 属性返回评分或来源元数据，`inputs` 保存不含金标的安全任务. 金标和来源只供离线汇总使用.

CLI:

```sh
python -m benchmark.data --data benchmark --manifest-sha256 <哈希>
python -m benchmark.data --data benchmark --rebuild-manifest
```

## `benchmark.evaluation`

```python
from benchmark.evaluation import (
    ChatTransport, Response, RetryableError, RunBusyError, RunStore, ServiceError,
    execute_simulated, make_spec, parse_response, run, run_synthetic,
    synthesize_spec, validate_binding,
)
```

- `make_spec(dataset, transport_identity=..., experiment_id=..., model=..., inference=..., git_commit=..., git_dirty=..., repeats=...)` 绑定完整数据、安全任务、模型身份、推理参数、提示词、代码和轮次数. `run(root, dataset, spec, transport, *, management, ...)` 调度在线模型 (默认串行)，并从持久结果生成汇总.
- `synthesize_spec` / `run_synthetic` 使用固定的 `offline-simulation` 端点和无网络合成响应，只用于机制验证. 报告含 `synthetic_only=true` 和 `formal_model_evaluation=false`; 场景覆盖成功、拒答、格式错误、截断和技术错误.
- `execute_simulated(root, spec, dataset.inputs.tasks, transport, *, management, pause=..., should_stop=...)` 是带锁的离线执行核心. 它只重试可重试的技术故障; 终态拒答、格式失败和已提交答案不再抽样. 技术失败保留待续槽位，`RunStore` 逐轮写入结果与检查点.
- `RunStore` 保存 `run_manifest.json` 和每轮 `results.json`. `run_manifest.json` 绑定规范身份的 `SHA-256`、管理参数历史和进度; 调整管理参数不改变身份，请求、模型、参数、提示词、数据或代码变化必须创建新身份目录. 新的结果行同时保存 `raw_output` (原始 assistant message 与 finish_reason) 和 `parse_mode`.
- `parse_response(Response(...), "first_set" | "second_set")` 对常见输出包装做确定性容错后校验回答字段; `parse_response_detailed` 额外返回解析方式. 恢复规则包括 Markdown 围栏、`<answer>`/`<think>` 标签、说明文字中唯一回答 JSON 对象、无歧义裸答案、常见中文判断短语、数字选项、别名键，以及最终内容为空时的 reasoning 回退. 回答值域仍严格校验; `first_set` 的空 `selected` 会保留为有效答错 (计零)，不再被判成解析失败. `Response` 有 `content`、`finish_reason`、`refused`、`reasoning_content` 和原始 message 字段. `ChatTransport` 只发一次显式 HTTPS Chat Completions 请求 (明文 HTTP 需显式允许)，不跟随代理或重定向，也不把错误响应正文写入日志. `ServiceError` 表示不可重试的协议或服务错误，`RetryableError` 表示可重试错误.
- `management` 只接受正整数 `workers`、`retries` (每次调用的最大尝试数) 和 `timeout_s`. 生产 `run()` 默认 `workers=1` 保持串行调度; `workers>1` 时使用有界并发请求，但主线程仍是 `RunStore` 的唯一写者，响应解析、终态不可重抽、技术失败续评和检查点语义不变. 离线 `execute_simulated()` 仍为串行执行.

在线入口示例 (真实调用前须获授权并确认服务环境):

```sh
python -m benchmark.evaluation.runner \
  --dataset benchmark --manifest-sha256 <哈希> --output .tmp/eval-run \
  --experiment-id example --set first_set --repeats 3 \
  --base-url https://服务.主机/v1 --model 模型名 --endpoint-id 非秘密端点标识 \
  --workers 1
```

`--validate-only` 只做数据与身份验证，不读凭据，不联网. `--help` 列出全部参数、密钥环境变量 (默认 `CFFF_API_KEY`) 和停止文件入口. 合成 CLI 默认只写指定的 `--output`; `--scenario mixed` 必含技术失败待续，退出码 $2$ 表示不完整，不代表模型成绩.

## `benchmark.reporting`

```python
from benchmark.reporting import (
    analyze_saved, scoring_catalog, selection_score, summarize_run,
)
```

- `selection_score(gold, prediction)` 实现完全匹配与部分分惩罚 $\max(0, \mathrm{TP}/|G_{\mathrm{gold}}| - \mathrm{FP}/(5-|G_{\mathrm{gold}}|))$，其中 $G_{\mathrm{gold}}$ 为金标正确项集合，$|G_{\mathrm{gold}}|$ 为其元素个数. 全选五项得零分.
- `scoring_catalog(first_set=..., second_set=...)` 从记录验证并投影评分元数据，要求组内病例文本和主张逐字一致、组内至少两种标签. `summarize_run(spec, documents, first_set=..., second_set=...)` 只接受同一身份绑定的轮次结果，产出每题、每类、每组的逐轮与汇总均值、样本标准差、极差、覆盖和失败率. 缺失真类的 $F_1$ 为 N/A; 技术和未尝试记录暂不计，终态错误计零.
- `analyze_saved(dataset_root, digest, run_dir)` 重新验证数据、Run Manifest、逐轮结果和检查点，再离线重算汇总. 它不导入其他实验，不连接模型，也不修改已提交答案.

CLI:

```sh
python -m benchmark.reporting.report \
  --dataset benchmark --manifest-sha256 <哈希> \
  --run .tmp/eval-run/<experiment-id>/<运行身份SHA-256>
```

退出码 $0$ 表示完整，$2$ 表示不完整但已生成可检查的暂定报告，$1$ 表示输入或身份错误. 模拟运行生成的 `synthetic-*.json` 是合成报告，不是正式模型结果.

## `benchmark.records`

```python
from benchmark.records import publish_run
```

`publish_run(dataset_root, expected_manifest_sha256, run, *, channel, batch=None, results_root=Path("evaluation_results"))` 重新校验一次已结束的本地运行，并一次写入可追踪的批次目录. `cfff_api` 与 `local_vlm` 只接受完整三轮，`openrouter_api` 只接受完整一轮; 均须非合成，且运行身份记录 `git.dirty=false`. 省略 `batch` 时选择下一个 `batch_n`，已有批次拒绝覆盖，失败不会留下半成品.

每个 `<results_root>/<channel>/<model>/batch_n/` 含 `run_manifest.json`、批次 `report.json`，以及 `round_n/results.json` 和 `round_n/report.json`. `channel` 为 `cfff_api`、`local_vlm` 或 `openrouter_api`; 单轮报告沿用完整报告 schema，但只含该轮且 `expected_rounds` 为 $1$. OpenRouter 渠道另保留异步请求与原始 Batch 结果证据. 格式与使用规则见 [评测记录说明](../../evaluation_results/README.md).

CLI:

```sh
python -m benchmark.records.publish \
  --dataset benchmark --manifest-sha256 <哈希> \
  --run <运行身份目录> --channel cfff_api
```
