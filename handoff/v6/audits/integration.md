# v6 正式目录集成进度

2026-12-18 完成 `integration_004` 工作单元：把锁定第一套与已审核第二套装入唯一 `data/benchmark/`，替换当前主目录的 v5 文件；旧文件逐字节备份在本地忽略区，历史标签未改动。G2 和最终复核尚未通过，未写完成收据，未作 Git 提交。

第一套仍为 256 题、261 图，`items.jsonl`、`sources.jsonl` 和图片共 263 个公开文件与当前 G1 完全相同，[逐文件证明](../../../data/benchmark/audits/g1_unchanged.json)涵盖全部复制内容。G1 两份收据与私有快照仍有效。第二套仍为 74 条、34 组及 1 条独立记录，未新增题目或医学盲审。无储备审核、无时间放弃病例使用。

公开审计保留第一套逐题证据与历史盲审、80 次第二套真实审阅（含 3 次被后续版本替代的旧轮）、组级复核及 3 条删除候选。导出时发现原覆盖汇总只读 `deleted.json`，漏掉 batch_013 的 `deleted.jsonl`，公开计数由 2 更正为 3，原封存证据未改。删除任务不进入评分，也没有改动第一套。第一套早期盲审字段缺失与第二遍覆盖限制继续如实披露，未补造审阅身份或输入哈希。

2395 条来源全部保留处置。为避免由编号补集重建单条隐私排除映射，1709 条未审查及 269 条储备同样使用无来源映射的内部 ID；隐私排除也仅有内部 ID、风险及依据。完整行政映射仅留本地。入选及非隐私医学排除仍保留原始 URL。公开审计中的本地收据/封存清单逻辑引用只作追溯，不是患者原始文件清单。原始网页、报告、未清洗 OCR、原始会话均未复制进正式目录。

`data/crawl/sources.jsonl` 是从已有去标识化审核字段整理的临床节选，不是完整原文。其实际字节哈希由 benchmark 清单内的来源档案说明绑定。逐项所见出处仍见第一套审计。所有来源类型为 original 不等于每条所见都是逐字原文；Agent 阅图补充单独记录。

评测旧入口 `evaluate.py`/`run_eval.py` 转到 v6；报告旧入口 `report_eval.py`/`pool_repeats.py` 转到新的身份绑定离线汇总。默认 3 轮与 10,000 次 Bootstrap 保留，汇总输出包含模型/端点及合成标记，不把模拟成绩当正式结果。汇总不改答案或运行清单，但需取得运行锁，可能创建锁文件。旧的重答终态答案与按模型分数筛题命令已停用。旧本地 GPU 批跑脚本尚未迁移，不适用于 v6。

## 实际验证

以下命令均在仓库根目录，以 `.tmp/v6_build/venv/Scripts/python.exe -X utf8` 执行。完整 argv、stdout、stderr、耗时及退出码在本地 `.tmp/v6_build/gates/g2_work/integration_004/validation_final.json`；首轮失败保存在 `validation_discovery_initial.json`，合成测试首轮失败在 `validation_synthetic_initial.json`。

| 命令参数 | 实际输出摘要 | 退出码 |
| --- | --- | --- |
| `src/cfff_eval/freeze_data.py --verify` | manifest_verified，278 文件 | 0 |
| `src/cfff_eval/check_conflict_pairs.py` | public_v6_verified，256 题、261 图、74 条、34 组、1 独立记录、2395 处置，来源覆盖 100% | 0 |
| `-m unittest discover -s src/cfff_eval -p "test*.py"` | Ran 153 tests in 58.195s；OK | 0 |
| `-m compileall -q src` | stdout/stderr 均为空 | 0 |
| `-m src.crawl.v6_g1 --verify` | snapshot_verified，未审查 1709、储备 269、待补 0 | 0 |
| `.tmp/v6_build/gates/g2_work/check_batch_032_package.py` | batch_package_verified，32 批，G1 未变，G2 收据未写 | 0 |

首轮合成新增测试把两个相同标签错误标成对照组，4 项测试中 1 项报错；修正为双标签、三记录且允许标签重复的有效组，未放宽校验。规定全量测试首跑 138 项、1 个加载错误，原因是既有传输测试仅支持模块运行的相对导入；只将 5 个导入改为绝对导入，原文件按入口 SHA 复原保存。该测试文件在此前单元清单中的旧哈希有明确替代记录，不声称所有旧单元文件未变。

新增导出和汇总由一名隔离上下文子 Agent 做代码与公开文本复核，初审发现隐私补集、历史审阅/删除遗漏、模拟标记丢失，修复后定向复核无剩余阻断。该复核未运行测试、未访问原始患者材料、未重新阅图，不计为医学盲审或临床专家审核。主 Agent 实际执行上述测试与隐私映射扫描。

本轮未读取密钥、未调用正式模型、未运行本地 GPU、未启动后台进程，未推送、合并或打标签。仍需独立的 G2 验收工作单元、之后的最终全面复核及必要返修，再作获授权的本地 Git 提交并交付干净分支。不得仅凭本页或清单通过写 G2/最终收据。
