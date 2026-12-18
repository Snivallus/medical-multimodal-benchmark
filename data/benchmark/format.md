# v6 文件与评测契约

`MANIFEST.json` 为相对路径到实际字节 SHA-256 的映射，覆盖本目录除清单自身外的所有文件。Git 固定文本 LF，校验不规范化换行。清单更新不代表医学、隐私或 G2 验收。

| 文件 | 内容 |
| --- | --- |
| items.jsonl | item_id、source_case_idx/source_url、type、stem、A–E options 字典、correct_ids、images；诊断题有 clinical_findings，征象题无此条件 |
| conflict_items.jsonl | conflict_id、可空 pair_id、clinical_text、claim、label/answer、rationale、图文双方来源及 images；所有记录参与评分 |
| sources.jsonl | 入选病例原始 URL、检索 URL、日期、原网页哈希和 original/rewritten_fallback 类型；目前全部 original |
| images/ | 实际引用的无身份元数据 RGB PNG；路径已含 images/，不得再次拼接 images/ |
| audits/ | 去标识化逐题、盲审、组级、删除、处置及覆盖记录，与模型输入隔离 |

第一套 `clinical_only` 为基础题干和选项；`clinical_image` 加图；仅诊断题的 `clinical_findings` 加去诊断化的客观所见、无图。三条件共享题干和选项顺序。所见不进入基础题干。双核心指标为图文完全匹配准确率、同题同轮图文减纯文本增益；另报诊断题所见减纯文本、所见减图文。后者不是纯视觉能力。报告 Overall/Diagnosis/Finding，各层逐题等权。辅助部分分 `max(0, TP/|G| - FP/(5-|G|))`，全选五项为零。

第二套判断当前图像对主张：支持须正面证据，反驳须直接矛盾，信息不足须证据不充分且无直接矛盾。不能按同源或跨源判标签。图文/纯文本两条件文本完全相同，纯文本只作偏差分析，差值不直接解释为视觉增益。核心为 Accuracy、Macro-F1；报各类 Precision/Recall/F1/support、混淆矩阵。真实缺类 F1 为 N/A、不进宏平均。辅助 Group Accuracy 按完整对照组全对计，列双/三标签与组大小分层，独立记录只参加两项核心指标。

默认 3 轮，允许 `--repeats` 正整数。分别保存各轮与汇总均值、标准差、极差。默认固定种子 10,000 次 Bootstrap：第一套以独立源病例为单位、先同题同轮配对再跨轮平均；第二套以完整 pair_id 组及独立单记录组为单位、抽中重复保留权重和各轮记录。跨组共享病例可能令区间偏窄，报告复用关联及高频复用敏感性，不把多轮当新病例。

拒答、格式错误及不可解析截断是终态、计零并留在分母；技术故障重试，仍失败则保留续评槽位。图像缺失/损坏停止。技术缺失时配对仅用共同成功调用题，Group Accuracy 整组暂不纳入、不缩组；报告覆盖率、技术失败率、解析失败率和不完整状态。恢复时终态答错不重答。

Run Manifest 与冻结清单分开，绑定数据、题图、模型/可得版本、参数、提示词、预处理、代码、Git、轮次及运行身份。输入或输出条件变化须新目录；并发/重试管理调整留痕。不记录密钥、原响应正文或服务错误正文。当前仅用合成结果与模拟 HTTPS 测试，未进行正式模型评测。
