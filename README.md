# 中文真实病例医学多模态基准

本仓库公开一份冻结的中文医学多模态评测数据包及可复现的校验、评测和离线汇总代码。第一套为 256 个不同源病例的 256 道选择题（诊断 131、征象 125）；后继第二套为 367 条主张判定记录（支持 211、反驳 152、信息不足 4；136 个对照组和 49 条独立记录）。两套共享 261 张成品图。逐条来源、审核与限制说明见 [数据说明](benchmark/README.md)。

第二套的 74 条初始记录由负责人原样接受并保留既有独立盲审证据。新增 469 条完成独立 AI 盲审；停止追加审阅后，负责人确认按严格规则收口：只纳入最终版本适用独立审阅为 `clear` 且标签一致的记录，不能保留的旧对照组整组撤回。原 543 条初审记录中，最终计分 367 条、撤回 176 条，逐条处置和证据见 [审核索引](benchmark/audits/README.md)。所有审核均为 AI Agent 执行，`expert_adjudicated=false`；不能把未完成第二遍审阅的候选或旧 543 条快照当作当前版本。复审原始工作底稿和过程脚本已移出仓库，保存在本地 `.tmp/archive/2026-12-20-audit-handoff/`；Git 历史仍可追溯移出前的版本。外部验收摘要尚未登记，最终值待负责人定稿后单独接受。

## 目录

- [benchmark](benchmark/README.md)：唯一正式数据入口，含两套题、共享图片、来源索引、已审核来源节选、11 份审核证据及覆盖完整数据包的 `MANIFEST.json`。
- [src/benchmark](src/benchmark/README.md)：`data`（加载、校验、清单冻结）、`evaluation`（运行状态、执行、传输）、`reporting`（指标、不确定性、离线重算）三个功能子包。
- [src/crawler](src/crawler/README.md)：独立的原始网页、图片字节重抓器，只按来源索引写入显式输出目录。
- [tests/benchmark](tests/benchmark)：真实数据契约、篡改检测、指标 oracle、模拟端到端与续评、离线重算的最小测试。
- [tests/crawler](tests/crawler)：本地假会话下的回退、重试/限速、续跑和变更保留测试。

## 环境与测试

基线为 Python 3.13，精确直接依赖为 `requests==2.34.2`、`beautifulsoup4==4.15.0`、`Pillow==12.3.0`。在仓库根目录：

```sh
python -m pip install -e .
python -m compileall -q src
python -m unittest discover -s tests -t . -v
```

测试只用标准库 `unittest`，不需要真实模型服务。完整校验会实际解码并重编码 261 张图，测试需要数分钟。

## 校验、模拟与分析

所有入口都需要明确的数据目录；正式评测和离线重算还要求调用者显式提供独立接受的清单 SHA-256。自行读取清单得到的摘要只能证明本地一致，不能替代外部验收。

```sh
python -m benchmark.data --data benchmark --manifest-sha256 <清单哈希>
python -m benchmark.evaluation.simulation --help
python -m benchmark.evaluation.runner --help
python -m benchmark.reporting.report --help
```

- `benchmark.data` 校验完整目录、清单、结构、标签、组、图片、来源与审核引用。清单重建是显式维护动作，会使旧验收哈希失效；见 [源码说明](src/benchmark/README.md)。
- `benchmark.evaluation.simulation` 只生成合成分数，用于验证请求、执行、重试、断点续评和汇总机制。`formal_model_evaluation=false`，其输出不是模型成绩。
- `benchmark.evaluation.runner` 是需要显式端点、模型和 API 密钥环境变量的在线评测入口；不读取 dotenv，不记录密钥或响应正文。
- `benchmark.reporting.report` 只重算同一 Run Manifest 内各轮结果，不连接模型；退出 0 表示完整，2 表示不完整，1 表示输入或身份错误。

## 重抓原始证据

```sh
python -m crawler fetch --index benchmark/sources/index.jsonl --output .tmp/raw-evidence
```

爬虫优先请求索引的 `retrieved_url`，失败时回退 `source_url`，把 HTTP 内容解码后的页面和图片字节写入独立的内容寻址目录，并保存抓取清单。它支持同主机限速、每次请求尝试的总墙钟截止与重试、流式大小上限、基于页面文案/登录控件的 HTTP 200 软 404 拒绝，以及断点续跑；续跑前会重新核对已完成证据的哈希，页面哈希不同会记录 `changed=true`，不覆盖旧证据或伪造同一字节。它不修改 `benchmark`，不做筛选或造题。软 404 是启发式而非绝对保证；详细字段、限制与选项见 [爬虫说明](src/crawler/README.md)。

接口、指标和运行身份的细节见 [源码说明](src/benchmark/README.md) 与 [格式说明](benchmark/format.md)。默认 3 轮，Bootstrap 默认 10,000 次；真实缺类 F1 为 N/A，技术缺失不缩组、不冒充终态错误。

## 评测状态与边界

当前工作树尚未用新冻结包重跑正式评测，**没有当前包的正式成绩**。此前获得授权并完成的旧第一套 CFFF 评测（DeepSeek 与 GLM 各三轮）及 Qwen 未完成停点仅属于旧清单快照，已从当前工作树移除并保留在 Git 历史及本地归档；清单改变后不能当作当前包的结果。Qwen 评测推迟到负责人确认服务恢复后再按新包重新运行，不自动重试、不复用旧任务。

旧网页、未清洗报告、原始图片和逐条运行日志不入库。来源 URL 可能关联原帖答案或身份信息，不进入模型输入或审核之外的模型上下文。复用与选择偏差限制见 [数据说明](benchmark/README.md)。
