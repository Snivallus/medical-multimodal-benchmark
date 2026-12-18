# v6 离线合成入口

> 当前集成状态见[最终复核](../../handoff/v6/audits/final.md)。下文的“本单元”指最初实现单元；历史测试记录继续保留。正式入口已接入唯一 v6 目录，G2 已验收，尚未运行模型评测。

`python -m src.cfff_eval.v6_offline --help` 提供完整目录加载、合成响应、续评、计分和 Bootstrap 的本地接入。运输端固定为不读金标的合成响应生成器，无网络客户端、模型后端或凭据配置。现有入口和正式目录已切换；最初合成入口单元不代表 G2 或最终验收。

入口必须指定 `--dataset`、独立验收提供的 `--manifest-sha256`、`--output`、`--experiment-id`。目录须符合 [完整目录契约](v6_dataset.md)，不能直接使用旧 v5 清单或私有 G1 快照。输入目录与输出目录不得互相包含；清单不会在运行时自动重新接受。测试只用自行生成的合成病例和图片，不将真实病例送入此入口以生成模型成绩。

默认 `--repeats 3 --bootstrap-samples 10000 --bootstrap-seed 20261218`。`--set all|items|conflicts` 和可重复的 `--mode` 选择完整题集/条件；征象题不进入所见条件。第一套条件为基础临床、图文和诊断题的客观所见，第二套为图文和同文本对照。`--max-pixels`、推理参数、重复轮数及选定条件均参与运行身份，变化后另建哈希目录。

`--scenario` 可指定 `success`、`mixed`、`refusal`、`parse_error`、`truncated_unparseable`、`technical_error`。`success` 只表示合成响应可解析，答案由安全请求的哈希确定，可能答错。`mixed` 按请求内容固定分配成功或故障；不依据病例来源、金标、轮次或组别。固定的技术故障在同条件续跑仍会失败，不能更换运输策略冒充故障恢复。底层执行机制的瞬时故障恢复由另外的合成运输测试覆盖。

`--retries` 是每次接续中每条待答记录的最大尝试数，含首次；当前默认 3。`--timeout-s` 是接口管理参数，合成端不进行真实等待或超时测量。实现串行执行；库级 `workers` 变动只记管理历史，不代表并发功能。终态回答不重答，技术失败保存完整尝试历史并留待续跑。

运行身份额外绑定本入口和运输规则的磁盘源码、已加载代码、场景、Python 构建/解释器哈希、Pillow 版本及加载模块的源文件/扩展哈希、可用编解码器版本和 zlib 构建/运行版本。Pillow 插件和特性探测先初始化，再记录身份，确保首次调用与新解释器续跑一致。上下文不记录机器名、解释器路径、环境变量或配置文件。它是可复现性记录，不是完整的操作系统/所有传递依赖清单、已加载第三方代码认证或抵御主动篡改的签名。

运行目录按 `experiment_id/运行身份SHA256/` 保存每轮结果和 Run Manifest。相邻的 `运行身份SHA256.context.json` 保存被身份哈希覆盖的可读依赖信息；与已有上下文不一致即报错。模拟执行和读取/报告各自持有原执行器的系统锁，读取的是一个锁定结果快照。报告用分析身份命名，保留不完整快照和不同 Bootstrap 设置；各报告显式标注 `synthetic_only=true`、`formal_model_evaluation=false`。管理变动留痕，同条件新解释器续跑不改已完成回答。

仓库 `.tmp/v6_build/batch/STOP`、`RESTART` 及 `--stop-file` 指定的文件均触发收尾。调用前发现标记则不创建运行输出；执行中在每次模拟调用前检查，已完成结果保留。退出 0 表示合成调用全部终结，2 表示停止/仍有技术缺失（参数解析错误也沿用 argparse 的 2），1 表示输入或运行校验失败。标准输出只给运行身份、进度、合成标记和报告名；错误不回显题面、原文或异常内容。

验证命令以本地虚拟环境 Python 为前缀：

```powershell
.tmp/v6_build/venv/Scripts/python.exe -X utf8 -m unittest src.cfff_eval.test_v6_offline src.cfff_eval.test_v6_dataset src.cfff_eval.test_v6_uncertainty src.cfff_eval.test_v6_metrics src.cfff_eval.test_v6_execution src.cfff_eval.test_v6_runtime -v
```

本单元的真实输出、失败修复、代码复核和接续记录在 `.tmp/v6_build/gates/g2_work/integration_002/`。没有新增医学盲审或专家审核，`expert_adjudicated=false`；不生成 G2 或最终收据。这些后续步骤现已完成唯一目录集成及 G2；最终独立复核和 G1 不变证明见当前交接记录。
