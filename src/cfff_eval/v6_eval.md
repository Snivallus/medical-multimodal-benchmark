# v6 HTTPS 评测入口

`python -m src.cfff_eval.v6_eval --help` 是新的 v6 入口。它使用完整 v6 清单加载器、安全字段投影、系统运行锁、严格解析、续评状态、评分和 Bootstrap。默认 3 轮、10,000 次抽样。`--validate-only` 仅验证本地目录和运行身份，不读取凭据、不建立连接、不生成成绩。当前只有合成数据和模拟 HTTPS 的验证；尚未运行正式模型评测。目录集成和 G2 已完成，当前验收与限制见[最终复核](../../handoff/v6/audits/final.md)。

必填参数为 `--dataset`、验收提供的 `--manifest-sha256`、`--output`、`--experiment-id`、`--base-url`、`--model`、非秘密服务名 `--endpoint-id`。输入与输出目录必须分离。不提供 v5 的固定数量、固定三条配对、隔离计分或旧结果导入。旧 `evaluate.py`、`run_eval.py` 已转到此入口，报告入口已转到 `v6_report`；旧结果不能当成 v6。

`--base-url` 为含 `/v1` 的明确 HTTPS 基址，禁止 URL 认证信息、查询及片段。不读 dotenv，不自动发现代理，不跟随重定向。仅在实际执行路径通过校验后，才从 `--api-key-env` 指定的环境变量取得凭据（默认 `CFFF_API_KEY`）；不保存凭据、请求头、原响应正文或服务错误正文。此次开发未读取真实凭据，也未向服务发送病例。

适配器使用串行、非流式 Chat Completions，发送安全 messages、模型名、temperature、top_p、seed、token 上限，以及固定的 `n=1`、`stream=false`、`store=false`。token 字段由 `--token-parameter max_tokens|max_completion_tokens` 显式选择；不根据错误静默删除参数或切换模型。模型不支持参数时应修正配置另建运行。实现参照 [Chat Completions API 文档](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)，但没有验证任何实际提供商或模型的兼容性。

`--model-version` 是预期响应中的 model 字段；未能独立获得时为 null，此时要求响应 model 等于请求名称。响应型号不符立即停止，不能在同一身份中混用部署版本。提供商仅返回别名时，此检查无法识别别名背后的部署变化，须在结果限制中披露。接口返回不可解析的协议包装也停止；已收到的正常模型正文解析失败、拒答、内容过滤及不可解析截断均为终态，不重答。

HTTP 408/429/5xx、超时、连接和 HTTP 传输异常记技术失败并重试；每次接续每条最多 `--retries` 次（含首次），用有上限的指数间隔。认证/其他 4xx、重定向、证书校验和协议/型号错误保存本次技术失败后直接停止，不自动重试；已有结果保留，未完成槽位仍待答，接续累计此前尝试历史。当前不采用服务 Retry-After 标头，服务端限流要求需要在正式启用前核对。图片损坏在加载阶段停止。成功但答错、拒答和解析失败不因续评而重新抽样。

身份额外绑定规范化端点哈希、token 字段、适配器和入口的磁盘及已加载代码、Python/Pillow/编解码器、OpenSSL 及核心 stdlib 网络模块文件。端点、参数、数据、图片、模型/版本或执行逻辑改变均生成新目录。凭据轮换不改变运行身份。此记录不是完整操作系统、系统证书库或所有传递依赖的认证。每次执行写运行上下文，分析写按身份命名的锁定快照，保留早期不完整报告。

STOP/RESTART 及 `--stop-file` 在开始和每次调用前检查；已发出的请求等待适配器超时或返回。socket timeout约束单次阻塞操作，不是整个请求的硬截止时间。执行时不启动后台进程。并发尚未实现，串行使用同一写入者系统锁。实际素材审核、独立盲审、隐私和来源资格仍是数据验收前置条件，入口不能代替医学审核。

本单元验证只用自行生成的小图、病例与模拟 HTTPS 连接。命令、原始输出、退出码、独立代码复核、初次失败与返修均保存在 `.tmp/v6_build/gates/g2_work/integration_003/`。没有新增医学盲审或专家签字；`expert_adjudicated=false`。本地工作单元完成不代表 G2 验收，不生成 `g2.json` 或 `final.json`。
