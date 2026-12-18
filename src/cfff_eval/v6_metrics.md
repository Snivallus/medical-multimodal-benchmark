# v6 离线计分与多轮汇总

> 当前集成状态见[最终复核](../../handoff/v6/audits/final.md)。下文的“本单元”指最初实现单元；历史测试记录继续保留。正式入口已接入唯一 v6 目录，G2 已验收，尚未运行模型评测。

`v6_metrics.py` 接续安全请求和模拟执行模块，仅计算指标，不调用模型、不读取凭据、不提供正式评测 CLI。原有入口已切换到 v6，历史实现由 `benchmark-v5` 取回。本单元用合成病例、合成图片和模拟响应验证，不产生实际模型分数，不代表 G2 验收。

使用 `make_scored_spec(inputs, items=..., conflicts=..., **conditions)` 创建运行身份，再交给 `execute_simulated`。评分目录从第一套记录投影 `item_id/type/correct_ids/source_case_idx`；第二套投影标签、组别、图文来源键及背景/主张哈希。它检查来源唯一性、标签与答案一致、同组背景和主张完全相同、文本来源一致，禁止隔离记录。背景及主张正文不会进入评分目录、运行清单或汇总。单条剩余 `pair_id` 按独立记录计，多个成员的对照组须覆盖至少两类，不固定条数或标签配额。

评分目录、核心模块及评分模块源码/已加载实现均绑定到运行身份。金标、组别、代码改变须新建身份，不混用既有结果。评分模块的已加载指纹使用字节码与递归常量结构，避免 Python `marshal` 的字符串驻留标志因执行而改变；核心两个模块保留已有封存逻辑。本边界不能对抗任意主动篡改，也不取代可信冻结目录加载：调用者当前仍须传入经审核、与冻结输入对应的评分记录。正式集成时应从可信清单校验后的同一 JSONL 构造安全请求及评分目录，并绑定未来运输适配器及其配置。

`summarize_run(spec, documents, items=..., conflicts=...)` 接受整数轮号到已校验 `results.json` 对象的映射，每轮必须保留 `identity_sha256` 和 `rows`。也可用 `result_documents(store)` 从已验证 RunStore 取得带身份的内存快照；若仍有写入者须持有同一运行锁。裸 `store.rows` 会被拒绝。它检查每轮完整身份，避免相同请求但不同模型、seed 或实验的旧结果误归新运行，再复核请求哈希、轮次、状态、预测类型和尝试历史，不读写结果、不恢复调用。某模式一旦选用，须涵盖评分目录的全部适用记录，避免静默缩小对照组；未选择的模式为 N/A。无结果的轮次仍显示完整预期分母及未答数。`complete` 仅表示本次清单中选定任务均到终态，不代表全数据、所有模式或正式验收完成。身份包络仍依赖可信运行存储，不提供对抗主动重写身份与结果的签名保证。

计分和分母约定：

- 第一套主指标为完全匹配，辅助分为 `max(0, TP/|G| - FP/(5-|G|))`；全选五项合法且得零分。Overall 每题等权，另报 Diagnosis/Finding。`clinical_findings` 及其差值只在 Diagnosis 报告，Overall/Finding 显示不适用。
- 三种差值均在同题同轮、两条件都有终态调用时配对，以百分点报告。正常答错、拒答、格式错误和不可解析截断均在分母中计零分；不可跨题或跨轮补配。
- 第二套报告 Accuracy、Macro-F1、每类 Precision/Recall/F1/样本数及混淆矩阵。矩阵有 `invalid` 列承载拒答及解析失败，计入真实类别的假阴性。真实类别样本数为零时 F1/Recall 为 `null`（N/A），不进 Macro-F1；无预测的 Precision 约定为零。无任何可计分记录时 Accuracy/Macro-F1 为 N/A。
- Group Accuracy 对完整对照组等权：组内全部终态且全部答对才全对。任一技术故障或未答使整组临时排除；拒答、格式错误和不可解析截断使该组计分且不全对。分别报双/三标签组、记录数分层及交叉分层，保留正确组数、有效组数和临时排除数。独立记录参加两项核心指标，不参加 Group Accuracy。
- 技术故障和未答临时从点估计分母排除，但记录预期数、实际数并标记不完整；补齐后重新计算。覆盖率为终态数/预期数，技术失败率为当前未解决技术故障数/预期数，格式失败率为解析错误及不可解析截断数/终态数。`recovered_technical_attempts` 只累计当前已到终态记录的历史技术失败尝试，仍在失败的不算已恢复；它不能替代当前技术失败率。
- 第二套 `clinical_only` 为偏差和泄漏对照，汇总不生成“视觉增益”。

轮数沿用运行身份默认三轮，可指定正整数。每轮保留指标和实际分母；汇总列出各轮值、可用轮数、均值、样本标准差（ddof=1，单轮 N/A）和极差。均值对轮次等权，仅使用非 N/A 值；不完整轮仍是临时结果，必须结合覆盖率解释。不得把轮次当成独立病例来构造置信区间。10,000 次病例/组级 Bootstrap 及病例复用敏感性现由 `v6_uncertainty` 实现，统计机制采用合成测试验证。

测试命令：

```powershell
.tmp/v6_build/venv/Scripts/python.exe -X utf8 -m unittest src.cfff_eval.test_v6_metrics src.cfff_eval.test_v6_execution src.cfff_eval.test_v6_runtime -v
.tmp/v6_build/venv/Scripts/python.exe -X utf8 -m compileall -q src/cfff_eval/v6_metrics.py src/cfff_eval/test_v6_metrics.py
```

实际输出、失败及修复、独立代码复核、冻结数据不变证明和接续记录位于 `.tmp/v6_build/gates/g2_work/framework_003/`。本单元不改已封存 framework_001/002 或医学材料，不新增医学盲审，不写 G2/最终验收收据；`expert_adjudicated=false`。
