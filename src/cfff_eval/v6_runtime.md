# v6 安全请求与运行状态

> 当前集成状态见[最终复核](../../handoff/v6/audits/final.md)。下文的“本单元”指最初实现单元；历史测试记录继续保留。正式入口已接入唯一 v6 目录，G2 已验收，尚未运行模型评测。

`v6_runtime.py` 只实现离线请求准备和单写入者的运行状态持久化，不导入 API 客户端、不读取凭据、不运行模型。`evaluate.py`、`run_eval.py` 已转到使用本模块的 `v6_eval` 入口。v6 尚未正式评测。

## 输入边界

`prepare_task(record, task, mode, image_root, preprocessing=None)` 从冻结记录中显式选字段。第一套使用 `stem`、按 A–E 排列的 `options` 和题型；仅诊断题的 `clinical_findings` 模式增加已清洗的客观所见。第二套只使用 `clinical_text`、`claim`。不回退读取来源正文。题型和模式不兼容、缺少必要文本均报错。

`clinical_image` 读取冻结成品图，将完整图转为无元数据的 RGB PNG data URL，不发送文件名。默认不缩放；可显式指定 `max_pixels`，处理参数、原文件哈希和发送字节哈希均进入运行身份。路径必须位于图像根目录内；缺失、损坏、多帧、非正向 EXIF、alpha 通道或透明色输入均停止准备，不静默改变几何朝向或显示隐藏像素。这些图须先在素材阶段显式处理并复核。此转换不替代医学、隐私和泄漏审核。

`SafeTask.messages()` 每次返回新的 system/user 两条消息。`RunStore.messages(task, repeat)` 还核对任务是否与运行身份一致。不附带来源、记录 ID、`pair_id`、标签、金标、理由、审计、轮次或调度编号，不拼接其他病例或历史回答。内部任务键只用于状态映射；未来调用层只能发送返回的消息，不能附加该键或文件路径。病例字符串中的外来指令按数据处理；白名单无法自行证明自由文本已经去标识化、没有内容泄漏，仍以冻结审核为前置条件。

## 运行身份与续评

`make_spec` 要求实际冻结文件的 SHA-256 映射、实验 ID、模型名称/可获版本/非秘密服务标识、显式 temperature/top_p/max_tokens/seed、Git 提交和工作区修改状态。默认 `repeats=3`，只接受正整数。请求、提示词、图像处理及模块源码均记录哈希；版本不可得时明确填 `None`。不传 endpoint URL、凭据、请求头或任意客户端配置。其他影响输入输出的参数目前不支持；后续接入需要扩展白名单及身份契约。

`RunStore(root, spec, management=...)` 使用 `<root>/<experiment_id>/<完整身份哈希>/`。条件变化生成另一目录，不迁移旧回答。每轮独立保存 `rN/results.json`，运行清单为 `run_manifest.json`。`workers/retries/timeout_s` 是可调整的运行管理字段，每次变更留时间记录，不改变实验身份。未使用本模块的 v5 结果不能导入续评。

成功解析的回答、拒答、解析错误和截断后不可解析均为终态，不能重采样以替换错误答案；全选五项也是有效已解析回答，后续按评分规则处理。技术失败保留待续评状态及此前失败时间/状态历史。模块不实现网络重试或解析器，也不推断错误类型；调用层必须按实际调用结果分类，不能把答错或拒答改记技术故障。

写入先原子替换轮次结果，再保存清单校验点。恢复时允许结果先落盘、清单尚未更新的中断情形，但拒绝已校验结果丢失、被替换、历史回退、外来轮次/请求及无法解析文件。清单进度从结果重新计算。一个实验目录仅允许一个写入者；未来并发请求需由同一主线程串行落盘，正式入口接入前还须实现跨进程排他。它不提供对抗主动同时篡改结果和清单的签名保证。

## 当前验证与后续

仅用合成病例、合成 PNG/JPEG/GIF 和模拟结果验证：

```powershell
.tmp/v6_build/venv/Scripts/python.exe -X utf8 -m unittest src.cfff_eval.test_v6_runtime -v
.tmp/v6_build/venv/Scripts/python.exe -X utf8 -m compileall -q src/cfff_eval/v6_runtime.py src/cfff_eval/test_v6_runtime.py
```

本模块通过 `v6_eval` 接入正式 CLI，支持 `--repeats`；默认三轮仅作机制测试，未运行三轮模型评测。严格解析、调用错误与重试调度、两套指标/轮次汇总、10,000 次 Bootstrap、组级分母、病例复用敏感性和完整目录加载已由对应 v6 模块接入。运行身份同时绑定调用、解析、评分代码，不能仅凭 Git dirty 布尔值混用执行逻辑。

本次工作单元的实际命令、失败及修复日志和接续位置仅保存在 `.tmp/v6_build/gates/g2_work/framework_001/`。没有医学盲审或专家签字；本模块单元完成不代表 G2 或最终复核通过。
