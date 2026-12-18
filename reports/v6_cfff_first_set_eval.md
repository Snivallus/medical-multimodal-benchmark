# v6 第一套题 CFFF 评测（进行中）

2026-12-19。本报告只记录负责人授权的第一套正式 API 评测；第二套扩题和第一套医学质量均不因模型分数改变。

## 运行设置

- 数据：冻结第一套快照，`MANIFEST.json` SHA-256 `1fa06a321f8e3c045f75231800897c7f313f52e35e99129ac4414aa5bf15f3ec`；包含 256 题、261 图。只选 `items`，三种适用模式全部运行。
- 每题每轮 3 个任务：`clinical_only` 256、`clinical_image` 256、诊断 `clinical_findings` 131，共 643 个任务；`repeats=3`，每模型共 1,929 次作答。
- 公共推理参数：temperature 0、top_p 1、seed 0、max_tokens 128（DeepSeek；GLM/Qwen 后续单独使用更高预算）、单线程、无图像缩放（`max_pixels=null`）。端点 `cfff-console`，通过 CFFF 的显式 HTTP 兼容开关。API 密钥只从进程环境读取，不写入日志。
- 每个模型使用独立的运行身份目录和 Run Manifest；每轮结果、技术失败、格式失败及可续评状态分列保存。
- 评分按 v6 决议：第一套主指标为 `clinical_image` 完全匹配准确率及同题同轮 `clinical_image − clinical_only` 图像增益；诊断题另报 `clinical_findings` 对照。格式失败按决议记零并在分母中；本轮无技术失败、无拒答。
- 评测进程由 Windows 任务计划程序启动，不依赖本次 SSH/工具会话；停止文件`.tmp/cfff_eval/STOP`。运行清单和原始结果在 `.tmp/cfff_eval/runs/`，不进入题库 MANIFEST。

## DeepSeek V4 Flash

- 模型 `deepseek-v4-flash`，运行身份 `0c5061b4cf425d2e605ef05017c386b42e45f680d286b5d8088c960edcce50a0`。
- 三轮全部覆盖 643/643 个任务：格式失败分别 4、3、5（共 12/1,929＝0.622%），技术失败 0，拒答 0；`complete=true`。计算报告：`.tmp/cfff_eval/report-deepseek.json`（运行目录内另有原始报告）。
- 推理参数：temperature 0、top_p 1、seed 0、max_tokens 128、max_pixels null，三轮同配置。

| 层 | 模式 | 完全匹配准确率 | 95% CI |
| --- | --- | ---: | ---: |
| Overall (256) | clinical_only | 41.28% | — |
| Overall (256) | clinical_image | 40.89% | 35.15–46.87% |
| Diagnosis (131) | clinical_only | 45.55% | — |
| Diagnosis (131) | clinical_image | 45.29% | 37.15–53.69% |
| Diagnosis (131) | clinical_findings | 97.71% | — |
| Finding (125) | clinical_only | 36.80% | — |
| Finding (125) | clinical_image | 36.27% | 28.27–44.53% |

| 对比（百分点） | Overall | Diagnosis | Finding |
| --- | ---: | ---: | ---: |
| 图像增益：image − clinical_only | −0.39（CI −1.95–1.30） | −0.25（CI −2.80–2.54） | −0.53（CI −2.40–1.33） |
| 所见增益：findings − clinical_only | 不适用 | +52.16（CI +43.51–60.56） | 不适用 |
| findings − clinical_image | 不适用 | +52.42（CI +43.77–60.81） | 不适用 |

这些是该快照、该提示词、该采样预算下的观测，不是临床有效性结论。`clinical_findings` 在本例中接近答案提示，不能当作纯视觉能力上界；图像增益的区间跨零。`Finding` 无 `clinical_findings` 条件。完整指标、分层、复用敏感性、异常率及计算设置见运行报告。

## 其他模型状态

- **GLM-5.3-Flash**：首轮已完成 643/643（格式失败 59、技术失败 0）；第二轮持续进行。已改为隔离 worktree 中的兼容性修复：`max_tokens=8192`（该模型会消耗大量 reasoning tokens）、接受 CFFF 实际返回的模型别名 `glm`、单任务非重试服务错误不终止整轮。当前进度见 `.tmp/cfff_eval/status/glm-5.3-flash.json` 及 `runs/cfff-firstset-glm-5-3-flash/bf3ee90e…/run_manifest.json`。此前进度是运行试验，不计正式三轮结果。
- **Qwen3.8-27B**：CFFF 部署不稳定，低预算运行时大量 `truncated_unparseable`/技术失败，且单次响应可超过 300 秒；重启后以 `max_tokens=4096` 重试到 06:12，第一轮仍只有 35/643 条已处理（格式失败 19、技术失败 7、待处理 608），随后因持续停滞停止本轮尝试。尚无完整三轮结果，不能给出该模型分数；运行目录可续评，待服务恢复后再试。
- 其他模型的每轮、均值和极差、全部 CI 及失败率在完成三轮后另行补入；本页当前不是三模型比较结论。
